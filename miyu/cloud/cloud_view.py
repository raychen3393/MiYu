"""
《☁️ 云端跳跳乐 3.0》2.5D QPainter 渲染与主窗口（UI 层只做渲染与输入转发，所有物理与区块生成位于 miyu/cloud_core.py）。
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QTextOption
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..arcade import (
    DIFF_BY_ID,
    begin_scaled_paint,
    daily_seed_int,
    install_arcade_window_tools,
    make_daily_btn,
    make_diff_buttons,
    make_game_mute_btn,
    stage_pos,
)
from ..arcade_common.determinism import FixedTickRunner
from ..arcade_common.mutators import day_key
from ..arcade_common.replay import ReplayData, export_replay
from ..arcade_common.vfx import VFX_LEVELS, get_vfx_level, set_vfx_level, vfx_budget
from ..cloud_core import (
    CLOUD_CAREER_MILESTONES,
    CLOUD_DIFF_CFG,
    CLOUD_TOWER_LEVELS,
    GRAVITY,
    JUMP_VY,
    SKY_BIOMES,
    SPRING_VY,
    STORM_VY,
    CloudSim,
    bird_pos_at_tick,
    build_ghost_trace_from_replay,
    cloud_x_at_tick,
    crosswind_vx_at_tick,
    daily_cloud_challenge,
    daily_cloud_quests,
    storm_is_charged,
    weekly_cloud_challenge,
)
from ..dialogs import Dialog
from ..fun import PetGrowth, TypingPet
from ..pet3d import clay_brush, contour_pen
from ..sound import play_game_sfx
from ..theme import T, is_dark
from ..ui import button, label
from .cloud_dialogs import CloudCodexDialog, CloudLeaderboardDialog, CloudTowerDialog


def _lerp_color(c1: QColor, c2: QColor, u: float) -> QColor:
    u = max(0.0, min(1.0, u))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * u),
        int(c1.green() + (c2.green() - c1.green()) * u),
        int(c1.blue() + (c2.blue() - c1.blue()) * u),
    )


class _CloudJumpStage(QWidget):
    """《☁️ 云端跳跳乐 3.0》2.5D 渲染画布（完全兼容 2.0 构造签名与属性）。"""
    W, H = 460, 400
    GRAVITY = GRAVITY
    JUMP_VY = JUMP_VY
    SPRING_VY = SPRING_VY
    STORM_VY = STORM_VY

    score_changed = Signal(int, int)

    def __init__(self, parent, growth: PetGrowth | None, species: str, on_finish, win=None, *, replay_mode: bool = False) -> None:
        super().__init__(parent)
        self.growth = growth or PetGrowth()
        self.species = species or "cat"
        self.on_finish = on_finish
        self.win = win
        self.replay_mode = bool(replay_mode)
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.pet = TypingPet(None)
        self.pet.bare = True
        self.pet.centered = True
        self.pet.visitor = True
        self.pet.growth = self.growth
        self.pet.set_species(self.species)
        self.pet.resize(TypingPet.W, TypingPet.H)

        # 纯视觉独立 RNG（绝不污染物理模拟！）
        self._vfx_rng = random.Random()
        self._bg_stars = [
            (self._vfx_rng.uniform(10, self.W - 10), self._vfx_rng.uniform(16, self.H - 24),
             self._vfx_rng.uniform(1.0, 2.3), self._vfx_rng.uniform(0.0, math.tau))
            for _ in range(42)
        ]

        self.diff = "normal"
        self.daily_mode = False
        self.keys: set[int] = set()
        self.paused = False
        self._finish_emitted = False
        self.cloud_skin = str(getattr(self.growth, "cloud_skin", "classic") or "classic")

        # 标线 / 幽灵赛 / 局域网实时竞速
        self.pb_alt: float = float(getattr(self.growth, "cloud_best_alt", 0) or 0)
        self.lan_top_alt: float = 0.0
        self.lan_top_nick: str = ""
        self._pb_passed = False
        self._lan_passed = False
        self.ghost_trace: list[list[int]] = []
        self.ghost_nick: str = ""
        self._ghost_passed = False
        self.race_peers: dict[str, dict] = {}

        # 纯视觉粒子、飘字与横幅
        self.puffs: list[dict] = []
        self.pops: list[dict] = []
        self._banner_txt: str = ""
        self._banner_t: float = 0.0

        self.sim = CloudSim(seed_str="init", diff="normal")
        self.sim.running = False
        self._runner = FixedTickRunner(tick_rate=60, max_ticks_per_frame=6)
        self._last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._step)

    # ---- 兼容 2.0 属性代理
    @property
    def px(self) -> float:
        return self.sim.px

    @px.setter
    def px(self, v: float) -> None:
        self.sim.px = float(v)

    @property
    def py(self) -> float:
        return self.sim.py

    @py.setter
    def py(self, v: float) -> None:
        self.sim.py = float(v)

    @property
    def running(self) -> bool:
        return self.sim.running

    @running.setter
    def running(self, v: bool) -> None:
        self.sim.running = bool(v)

    @property
    def score(self) -> int:
        return self.sim.score

    @property
    def height_pts(self) -> int:
        return self.sim.height_pts

    def _wrap_x(self) -> None:
        self.sim._wrap_or_clamp_x()

    def attach_sim(self, sim: CloudSim) -> None:
        self.sim = sim
        self.puffs.clear()
        self.pops.clear()
        self._banner_txt = ""
        self._banner_t = 0.0
        self.update()

    def set_ghost(self, trace: list[list[int]], nick: str = "") -> None:
        self.ghost_trace = list(trace or [])
        self.ghost_nick = str(nick or "")[:12]
        self._ghost_passed = False

    def set_lan_leader(self, alt: float, nick: str) -> None:
        self.lan_top_alt = max(0.0, float(alt))
        self.lan_top_nick = str(nick or "")[:10]

    def start_game(
        self,
        diff: str | None = None,
        daily_mode: bool | None = None,
        *,
        timed_mode: bool = False,
        mutators: list[str] | tuple[str, ...] = (),
        seed_override: str = "",
        tower_idx: int | None = None,
        mode: str | None = None,
    ) -> None:
        if diff is not None and diff in CLOUD_DIFF_CFG:
            self.diff = diff
        if daily_mode is not None:
            self.daily_mode = bool(daily_mode)
        if seed_override:
            seed_s = str(seed_override)
        elif self.daily_mode:
            seed_s = f"daily-{daily_seed_int(f'cloud:{self.diff}')}"
        else:
            seed_s = f"free-{int(time.time() * 1000)}-{self._vfx_rng.randint(1000, 9999)}"
        self.sim = CloudSim(
            seed_str=seed_s,
            diff=self.diff,
            daily_mode=self.daily_mode,
            timed_mode=timed_mode,
            mutators=list(mutators),
            tower_idx=tower_idx,
            mode=mode,
        )
        self.paused = False
        self._finish_emitted = False
        self.keys.clear()
        self.puffs.clear()
        self.pops.clear()
        self._banner_txt = ""
        self._banner_t = 0.0
        self._pb_passed = False
        self._lan_passed = False
        self._ghost_passed = False
        self.pb_alt = float(getattr(self.growth, "cloud_best_alt", 0) or 0)
        self._runner.reset()
        self._last = time.monotonic()
        if not self.replay_mode:
            self.timer.start()
        self.setFocus()
        self.update()

    def pause_if_running(self) -> None:
        if self.sim.running and not self.paused:
            self.paused = True
            self.timer.stop()
            self.update()

    def toggle_pause(self) -> None:
        if not self.sim.running or self.replay_mode:
            return
        self.paused = not self.paused
        if self.paused:
            self.timer.stop()
        else:
            self._last = time.monotonic()
            self._runner.reset()
            self.timer.start()
        play_game_sfx(self.win, "click", 0.6)
        self.update()

    def hideEvent(self, e) -> None:
        self.pause_if_running()
        super().hideEvent(e)

    def _sky_zone(self) -> tuple[str, QColor, QColor, float]:
        alt = self.sim.max_alt
        if is_dark() and alt < 3000.0:
            return "🌙 静谧夜空", QColor("#141933"), QColor("#2B244D"), 0.65
        for i in range(len(SKY_BIOMES) - 1):
            b0, b1 = SKY_BIOMES[i], SKY_BIOMES[i + 1]
            if alt < b1["min_alt"]:
                u = max(0.0, min(1.0, (alt - b0["min_alt"]) / max(1.0, b1["min_alt"] - b0["min_alt"])))
                return (
                    b0["name"],
                    _lerp_color(QColor(b0["top_col"]), QColor(b1["top_col"]), u),
                    _lerp_color(QColor(b0["bot_col"]), QColor(b1["bot_col"]), u),
                    b0["star_alpha"] + (b1["star_alpha"] - b0["star_alpha"]) * u,
                )
        last = SKY_BIOMES[-1]
        return last["name"], QColor(last["top_col"]), QColor(last["bot_col"]), float(last["star_alpha"])

    def _world_to_screen_y(self, wy: float) -> float:
        return self.H - (wy - self.sim.cam_y)

    # ---- 输入转发（仅将离散输入转发给 sim，绝不直接改物理状态）
    def mouseMoveEvent(self, e) -> None:
        if self.replay_mode or not self.sim.running or self.paused:
            return
        px, _py = stage_pos(self, e)
        self.sim.set_aim_x(px)

    def mousePressEvent(self, e) -> None:
        if self.replay_mode or not self.sim.running or self.paused:
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.sim.trigger_flap()

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k == Qt.Key.Key_P:
            self.toggle_pause()
            return
        if self.replay_mode or not self.sim.running or self.paused:
            return
        self.keys.add(k)
        if k in (Qt.Key.Key_Space, Qt.Key.Key_Up, Qt.Key.Key_W):
            self.sim.trigger_flap()
        self._sync_key_input()

    def keyReleaseEvent(self, e) -> None:
        self.keys.discard(e.key())
        if not self.replay_mode and self.sim.running:
            self._sync_key_input()

    def _sync_key_input(self) -> None:
        hl = (Qt.Key.Key_Left in self.keys) or (Qt.Key.Key_A in self.keys)
        hr = (Qt.Key.Key_Right in self.keys) or (Qt.Key.Key_D in self.keys)
        self.sim.set_move_input(hl, hr)

    def drain_sim_events(self, *, silent_sfx: bool = False) -> None:
        evs = self.sim.drain_events()
        budget = vfx_budget(self.win)
        p_mul = budget["particles"]
        for ev in evs:
            t = ev["type"]
            if t == "sfx":
                if not silent_sfx:
                    play_game_sfx(self.win, ev["kind"], float(ev.get("vol", 0.6)))
            elif t == "text":
                self.pops.append({
                    "t": ev["t"], "x": float(ev["x"]), "wy": float(ev["y"]),
                    "life": 1.15 if ev.get("big") else 0.85, "col": ev.get("col", "#FFD43B"), "big": bool(ev.get("big")),
                })
            elif t == "break":
                for _ in range(int(round(8 * p_mul))):
                    self.puffs.append({
                        "x": float(ev["x"]) + self._vfx_rng.uniform(-20, 20), "wy": float(ev["y"]),
                        "vx": self._vfx_rng.uniform(-65, 65), "vy": self._vfx_rng.uniform(-50, 40),
                        "r": self._vfx_rng.uniform(3.5, 7.0), "col": "#E5DBFF", "life": 0.45,
                    })
            elif t == "flap":
                for _ in range(int(round(6 * p_mul))):
                    self.puffs.append({
                        "x": float(ev["x"]) + self._vfx_rng.uniform(-14, 14), "wy": float(ev["y"]) - 4.0,
                        "vx": self._vfx_rng.uniform(-45, 45), "vy": self._vfx_rng.uniform(-90, -25),
                        "r": self._vfx_rng.uniform(3.0, 5.5), "col": "#E7F5FF", "life": 0.35,
                    })
            elif t == "biome":
                self._banner_txt = f"✨ 突破新空域：{ev['name']} (+{ev['bonus']}分)"
                self._banner_t = 2.6
            elif t == "wonder":
                self._banner_txt = f"{ev['ico']} 发现天空奇观「{ev['name']}」!"
                self._banner_t = 2.5
            elif t in ("gameover", "victory") and not self._finish_emitted:
                self._finish_emitted = True
                self.timer.stop()
                if callable(self.on_finish):
                    self.on_finish(int(ev["score"]))

    def _step(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.04, max(0.004, now - self._last))
        self._last = now
        if self.replay_mode or not self.sim.running or self.paused:
            self.timer.stop()
            return

        self._runner.advance(raw_dt, 1, self.sim.step_tick)
        self.drain_sim_events()

        # 高度标线 & 幽灵超越烟花庆祝
        if self.pb_alt >= 300.0 and not self._pb_passed and self.sim.max_alt > self.pb_alt:
            self._pb_passed = True
            self._spawn_firework(self.sim.px, self.sim.py + 20.0, "#FFD43B")
            self.pops.append({"t": "🎉 打破个人最高高度!", "x": self.W * 0.5, "wy": self.sim.py + 45.0, "life": 1.6, "col": "#FFD43B", "big": True})
            play_game_sfx(self.win, "win", 0.78)
        if self.lan_top_alt >= 300.0 and not self._lan_passed and self.sim.max_alt > self.lan_top_alt:
            self._lan_passed = True
            self._spawn_firework(self.sim.px, self.sim.py + 20.0, "#FF6B8A")
            self.pops.append({"t": f"👑 超越群榜首 {self.lan_top_nick}!", "x": self.W * 0.5, "wy": self.sim.py + 62.0, "life": 1.8, "col": "#FF6B8A", "big": True})
            play_game_sfx(self.win, "fever", 0.85)
        if self.ghost_trace and not self._ghost_passed:
            gy = self._ghost_pos_at_tick(self.sim.tick)[1]
            if self.sim.tick > 180 and self.sim.py > gy + 40.0:
                self._ghost_passed = True
                self._spawn_firework(self.sim.px, self.sim.py + 16.0, "#66D9E8")
                self.pops.append({"t": f"👻 甩开幽灵 {self.ghost_nick}!", "x": self.W * 0.5, "wy": self.sim.py + 45.0, "life": 1.4, "col": "#66D9E8", "big": True})

        # 喷气/彩虹/星海狂热尾迹粒子
        budget = vfx_budget(self.win)
        if budget["particles"] > 0 and (self.sim.jet_s > 0 or self.sim.rainbow_s > 0 or self.sim.fever_s > 0):
            cols = ("#FF6B6B", "#FFD43B", "#51CF66", "#74C0FC", "#CC5DE8") if (self.sim.jet_s > 0 or self.sim.rainbow_s > 0) else ("#FFD43B", "#FFF3BF", "#74C0FC")
            self.puffs.append({
                "x": self.sim.px + self._vfx_rng.uniform(-9, 9), "wy": self.sim.py - 6.0,
                "vx": self._vfx_rng.uniform(-24, 24), "vy": self._vfx_rng.uniform(-110, -50),
                "r": self._vfx_rng.uniform(3.5, 6.5), "col": self._vfx_rng.choice(cols), "life": 0.36,
            })

        # 更新纯视觉动画
        self.pet.pose3d.yaw = max(-0.42, min(0.42, self.sim.vx * 0.0012))
        self.pet.pose3d.step(now, sleeping=False)
        if self._banner_t > 0.0:
            self._banner_t = max(0.0, self._banner_t - raw_dt)
        for pf in self.puffs:
            pf["x"] += pf["vx"] * raw_dt
            pf["wy"] += pf["vy"] * raw_dt
            pf["life"] -= raw_dt
        self.puffs = [pf for pf in self.puffs if pf["life"] > 0]
        for pop in self.pops:
            pop["wy"] += 34.0 * raw_dt
            pop["life"] -= raw_dt
        self.pops = [pop for pop in self.pops if pop["life"] > 0]
        self.score_changed.emit(self.sim.score, int(self.sim.max_alt))
        self.update()

    def _spawn_firework(self, x: float, wy: float, col: str) -> None:
        for i in range(14):
            ang = i / 14.0 * math.tau
            sp = self._vfx_rng.uniform(60, 145)
            self.puffs.append({
                "x": x, "wy": wy, "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp,
                "r": self._vfx_rng.uniform(3.2, 5.5), "col": col, "life": 0.55,
            })

    def _ghost_pos_at_tick(self, tick: int) -> tuple[float, float]:
        if not self.ghost_trace:
            return -999.0, -999.0
        idx = min(len(self.ghost_trace) - 1, tick // 3)
        pt = self.ghost_trace[idx]
        return float(pt[1]), float(pt[2])

    def _paint_cloud(self, p: QPainter, c: dict, cx: float, sy: float) -> None:
        w, kind = float(c["w"]), c["kind"]
        skin = self.cloud_skin
        if kind == "spring":
            col = QColor("#FFD43B")
        elif kind == "storm":
            charged = storm_is_charged(c, self.sim.tick, fast=("storm_day" in self.sim._mut_set))
            col = QColor("#343A40") if charged else QColor("#868E96")
        elif kind == "fragile":
            col = QColor("#E5DBFF")
        elif kind == "moving":
            col = QColor("#A5D8FF")
        elif kind == "rainbow":
            col = QColor("#F783AC")
        elif kind == "bubble":
            col = QColor("#66D9E8")
        elif kind == "catapult":
            col = QColor("#748FFC")
        else:
            col = QColor("#FFE3EC") if skin == "cotton" else (QColor("#C5F6FA") if skin == "aurora" else QColor("#FFFFFF"))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 34))
        p.drawEllipse(QPointF(cx, sy + 8), w * 0.45, 7.0)
        pen = contour_pen(col, 1.3)
        if kind == "fragile":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(clay_brush(cx, sy, w * 0.5, 13, col))
        p.drawRoundedRect(QRectF(cx - w * 0.5, sy - 8, w, 16), 8, 8)
        p.drawEllipse(QPointF(cx - w * 0.22, sy - 7), 13.5, 10.0)
        p.drawEllipse(QPointF(cx + w * 0.16, sy - 8), 15.0, 11.0)

        if kind == "spring":
            p.setPen(QPen(QColor("#E8590C"), 2.3))
            p.drawLine(QPointF(cx - 11, sy - 11), QPointF(cx + 11, sy - 11))
            p.drawLine(QPointF(cx - 8, sy - 7), QPointF(cx + 8, sy - 7))
        elif kind == "storm" and storm_is_charged(c, self.sim.tick, fast=("storm_day" in self.sim._mut_set)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFD43B"))
            p.drawPolygon(QPolygonF([QPointF(cx - 2, sy + 6), QPointF(cx + 4, sy + 6), QPointF(cx - 1, sy + 17), QPointF(cx - 5, sy + 11)]))
        elif kind == "rainbow":
            for idx_r, rcol in enumerate(("#FF6B6B", "#FFD43B", "#51CF66", "#74C0FC")):
                p.setPen(QPen(QColor(rcol), 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(cx - 14 + idx_r * 2, sy - 16 + idx_r * 2, 28 - idx_r * 4, 18 - idx_r * 2), 0, 180 * 16)
        elif kind == "bubble":
            p.setPen(QPen(QColor("#E3FAFC"), 1.5))
            p.setBrush(QColor(102, 217, 232, 85))
            p.drawEllipse(QPointF(cx, sy - 13), 8.5, 8.5)
        elif kind == "catapult":
            p.setPen(QPen(QColor("#FFF3BF"), 2.0))
            p.drawLine(QPointF(cx, sy - 4), QPointF(cx, sy - 18))
            p.drawLine(QPointF(cx - 6, sy - 12), QPointF(cx, sy - 18))
            p.drawLine(QPointF(cx + 6, sy - 12), QPointF(cx, sy - 18))

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        now = time.monotonic()
        sim = self.sim
        zone_name, c_top, c_bot, star_alpha = self._sky_zone()

        bg = QLinearGradient(0, 0, 0, self.H)
        bg.setColorAt(0, c_top)
        bg.setColorAt(1, c_bot)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)

        # 远景视差星海 / 漂浮雾层
        if star_alpha > 0.02:
            for sx, sy, sr, ph in self._bg_stars:
                py_s = (sy + sim.cam_y * 0.12) % (self.H - 20) + 10
                a = int(255 * star_alpha * (0.45 + 0.55 * math.sin(now * 2.5 + ph)))
                p.setBrush(QColor(255, 250, 220, max(10, min(255, a))))
                p.drawEllipse(QPointF(sx, py_s), sr, sr)

        # 高度标线：个人最高 & 群榜首
        for line_alt, line_col, line_lbl in (
            (self.pb_alt, "#FFD43B", f"★ 个人最高 {int(self.pb_alt)}m"),
            (self.lan_top_alt, "#FF6B8A", f"👑 群榜首 {self.lan_top_nick} {int(self.lan_top_alt)}m"),
        ):
            if line_alt >= 200.0:
                ly = self._world_to_screen_y(line_alt)
                if 32 <= ly <= self.H - 12:
                    p.setPen(QPen(QColor(line_col), 1.5, Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(12, ly), QPointF(self.W - 12, ly))
                    f_l = QFont(self.font())
                    f_l.setPixelSize(10)
                    f_l.setWeight(QFont.Weight.Bold)
                    p.setFont(f_l)
                    p.setPen(QColor(line_col))
                    p.drawText(QRectF(16, ly - 16, self.W - 32, 15), line_lbl)

        # 区块内的云、道具、星星、奇观、干扰鸟
        for ch in sim.active_chunks():
            for c in ch["clouds"]:
                if c["broken"]:
                    continue
                sy = self._world_to_screen_y(float(c["y"]))
                if -24 <= sy <= self.H + 24:
                    self._paint_cloud(p, c, cloud_x_at_tick(c, sim.tick), sy)

            for it in ch["items"]:
                if it["taken"]:
                    continue
                sy = self._world_to_screen_y(float(it["y"]))
                if -24 <= sy <= self.H + 24:
                    p.save()
                    p.translate(float(it["x"]), sy)
                    if it["kind"] == "jetpack":
                        p.setPen(QPen(QColor("#4A3B32"), 1.3))
                        p.setBrush(clay_brush(0, 0, 9, 12, QColor("#FF6B6B")))
                        p.drawRoundedRect(QRectF(-7, -11, 14, 20), 6, 6)
                        p.setBrush(QColor("#74C0FC"))
                        p.drawEllipse(QPointF(0, -3), 4, 4)
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(QColor("#FFD43B"))
                        p.drawPolygon(QPolygonF([QPointF(-5, 9), QPointF(5, 9), QPointF(0, 16)]))
                    else:
                        p.setPen(QPen(QColor("#FF6B8A"), 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawArc(QRectF(-8, -8, 16, 16), 0, 180 * 16)
                        p.drawLine(QPointF(-8, 0), QPointF(-8, 6))
                        p.drawLine(QPointF(8, 0), QPointF(8, 6))
                    p.restore()

            for s in ch["stars"]:
                if s["taken"]:
                    continue
                sy = self._world_to_screen_y(float(s["y"]))
                if -20 <= sy <= self.H + 20:
                    p.save()
                    p.translate(float(s["x"]), sy)
                    p.setPen(QPen(QColor("#4A3B32"), 1.2))
                    p.setBrush(clay_brush(0, 0, 9.5, 9.5, QColor("#FFD43B")))
                    pts = [QPointF(math.cos(math.radians(-90 + i * 36)) * (10.0 if i % 2 == 0 else 4.6),
                                   math.sin(math.radians(-90 + i * 36)) * (10.0 if i % 2 == 0 else 4.6)) for i in range(10)]
                    p.drawPolygon(QPolygonF(pts))
                    p.restore()

            for wd in ch["wonders"]:
                if wd["taken"]:
                    continue
                sy = self._world_to_screen_y(float(wd["y"]))
                if -36 <= sy <= self.H + 36:
                    wx = float(wd["x"])
                    glow = 18.0 + 3.0 * math.sin(now * 4.0)
                    p.setPen(Qt.PenStyle.NoPen)
                    gc = QColor(wd["col"])
                    gc.setAlpha(95)
                    p.setBrush(gc)
                    p.drawEllipse(QPointF(wx, sy), glow, glow)
                    fw = QFont(self.font())
                    fw.setPixelSize(22)
                    p.setFont(fw)
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(QRectF(wx - 18, sy - 18, 36, 36), wd["ico"], QTextOption(Qt.AlignmentFlag.AlignCenter))

            for bd in ch["birds"]:
                if bd["stunned"]:
                    continue
                sy = self._world_to_screen_y(float(bd["y"]))
                if -28 <= sy <= self.H + 28:
                    bx, bdir = bird_pos_at_tick(bd, sim.tick)
                    p.save()
                    p.translate(bx, sy)
                    if bdir < 0:
                        p.scale(-1, 1)
                    flap = math.sin(now * 16.0 + bd["bid"]) * 5.5
                    p.setPen(contour_pen(QColor("#FA5252"), 1.4))
                    p.setBrush(clay_brush(0, 0, 13, 9, QColor("#FF6B6B")))
                    p.drawEllipse(QPointF(0, 0), 13, 9)
                    p.setBrush(QColor("#FFE066"))
                    p.drawPolygon(QPolygonF([QPointF(11, -2), QPointF(18, 1), QPointF(11, 4)]))
                    p.setBrush(QColor("#FF8787"))
                    p.drawPolygon(QPolygonF([QPointF(-4, 0), QPointF(-12, -10 + flap), QPointF(3, -3)]))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor("#1D1D1F"))
                    p.drawEllipse(QPointF(5, -2.5), 2.0, 2.0)
                    p.restore()

        # 幽灵赛半透明幽灵 & 局域网实时竞速幽灵
        ghosts: list[tuple[float, float, str, str]] = []
        if self.ghost_trace:
            gx, gwy = self._ghost_pos_at_tick(sim.tick)
            ghosts.append((gx, gwy, f"👻{self.ghost_nick or '幽灵'}", "#66D9E8"))
        for _pid, rp in list(self.race_peers.items())[:4]:
            ghosts.append((float(rp.get("x", 230)), float(rp.get("y", 60)), f"🏁{rp.get('nick', '好友')[:6]}", "#FFD43B"))
        for gx, gwy, gname, gcol in ghosts:
            gsy = self._world_to_screen_y(gwy)
            if -32 <= gsy <= self.H + 32:
                p.save()
                p.setOpacity(0.55)
                p.setPen(QPen(QColor(gcol), 2.0, Qt.PenStyle.DashLine))
                p.setBrush(QColor(gcol))
                p.drawEllipse(QPointF(gx, gsy - 16), 15, 13)
                fg = QFont(self.font())
                fg.setPixelSize(9)
                fg.setWeight(QFont.Weight.Bold)
                p.setFont(fg)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(QRectF(gx - 38, gsy - 40, 76, 14), gname, QTextOption(Qt.AlignmentFlag.AlignCenter))
                p.restore()

        # 粒子
        for pf in self.puffs:
            c = QColor(pf["col"])
            c.setAlphaF(max(0.0, min(1.0, pf["life"] * 2.1)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(pf["x"], self._world_to_screen_y(pf["wy"])), pf["r"], pf["r"])

        # 主角 TypingPet（含挤压拉伸 Squash & Stretch + 穿屏残影 + 泡泡护盾圈）
        pet_sy = self._world_to_screen_y(sim.py)
        if sim.wrap_flash_t > 0.0:
            p.save()
            p.setOpacity(0.28 * (sim.wrap_flash_t / 0.25))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(sim.px - (22 if sim.vx >= 0 else -22), pet_sy - 18), 18, 14)
            p.restore()

        p.save()
        p.translate(sim.px, pet_sy)
        # 挤压拉伸
        sx_sc, sy_sc = 1.0, 1.0
        if sim.squash_t > 0.0:
            st = math.sin(sim.squash_t * math.pi)
            sx_sc = 1.0 + 0.16 * st
            sy_sc = 1.0 - 0.14 * st
        elif sim.vy > 280.0:
            sx_sc, sy_sc = 0.92, 1.10
        elif sim.vy < -320.0:
            sx_sc, sy_sc = 0.94, 1.08
        p.scale(sx_sc, sy_sc)
        p.translate(-TypingPet.W * 0.5, -TypingPet.EDGE)
        mood = "happy" if (sim.vy > 240.0 or sim.jet_s > 0 or sim.rainbow_s > 0 or sim.fever_s > 0) else "idle"
        self.pet._paint_pet(p, now, mood)
        p.restore()

        if sim.shield > 0:
            p.setPen(QPen(QColor(102, 217, 232, 220), 2.2))
            p.setBrush(QColor(102, 217, 232, 42))
            p.drawEllipse(QPointF(sim.px, pet_sy - 20), 28, 26)
        if sim.mag_s > 0 or sim.fever_s > 0:
            p.setPen(QPen(QColor(255, 107, 138, 175), 1.8, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(sim.px, pet_sy - 18), 44, 34)

        # 夜空微光词条（聚焦视野圈）
        if "night_vision" in sim._mut_set:
            rad = QRadialGradient(QPointF(sim.px, pet_sy - 16), 155.0)
            rad.setColorAt(0.0, QColor(0, 0, 0, 0))
            rad.setColorAt(0.65, QColor(8, 12, 26, 95))
            rad.setColorAt(1.0, QColor(6, 10, 22, 228))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(rad))
            p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)

        # 侧风指示箭头
        if "crosswind" in sim._mut_set:
            wvx = crosswind_vx_at_tick(sim.tick)
            p.setFont(QFont(self.font().family(), 9, QFont.Weight.Bold))
            p.setPen(QColor("#74C0FC"))
            p.drawText(QRectF(12, 36, 120, 16), f"💨 侧风 {'→' if wvx >= 0 else '←'} {abs(int(wvx))}")

        # 飘字
        pf_font = QFont(self.font())
        pf_font.setPointSizeF(10.0)
        pf_font.setBold(True)
        p.setFont(pf_font)
        for pop in self.pops:
            c = QColor(pop["col"])
            c.setAlphaF(max(0.0, min(1.0, pop["life"])))
            p.setPen(c)
            p.drawText(QRectF(pop["x"] - 86, self._world_to_screen_y(pop["wy"]) - 12, 172, 24), pop["t"], QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 空域突破横幅
        if self._banner_t > 0.0 and self._banner_txt:
            p.save()
            p.setOpacity(min(1.0, self._banner_t / 0.5))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 24, 42, 195))
            p.drawRoundedRect(QRectF(48, 44, self.W - 96, 30), 15, 15)
            p.setPen(QColor("#FFD43B"))
            p.drawText(QRectF(48, 44, self.W - 96, 30), self._banner_txt, QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        # 顶部 HUD
        light_hud = star_alpha > 0.45 or is_dark() or ("night_vision" in sim._mut_set)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(14, 18, 32, 150) if light_hud else QColor(255, 255, 255, 190))
        p.drawRoundedRect(QRectF(8, 6, self.W - 16, 26), 13, 13)
        p.setPen(QColor("#FFFFFF" if light_hud else "#1D1D1F"))
        f_hud = QFont(self.font())
        f_hud.setPixelSize(11)
        f_hud.setWeight(QFont.Weight.Bold)
        p.setFont(f_hud)
        extra = ""
        if sim.timed_mode or sim.tower_idx is not None:
            extra += f" ⏱{sim.time_left:.0f}s"
        if sim.flap_ready and not sim.no_flap:
            extra += " 🪽就绪"
        if sim.shield > 0:
            extra += " 🫧"
        if sim.fever_s > 0:
            extra += f" 🌟{sim.fever_s:.1f}s"
        p.drawText(QRectF(15, 7, 332, 24), f"{zone_name} {int(sim.max_alt)}m ⭐{sim.stars_got}{extra}")
        p.drawText(QRectF(self.W - 118, 7, 102, 24), f"分:{sim.score:,}", QTextOption(Qt.AlignmentFlag.AlignRight))

        if (not self.replay_mode) and (self.paused or sim.game_over or sim.victory):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(14, 18, 30, 165))
            p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)
            f2 = QFont(self.font())
            f2.setPixelSize(19)
            f2.setWeight(QFont.Weight.Black)
            p.setFont(f2)
            p.setPen(QColor("#FFD43B" if sim.victory else "#FFFFFF"))
            if sim.victory:
                msg = "🗼 挑战塔通关成功!"
            elif sim.game_over:
                msg = "⏱️ 冲刺时间到!" if sim.timed_mode else "☁️ 本局结束!"
            else:
                msg = "⏸ 已暂停 · 按 P 继续"
            p.drawText(QRectF(0, self.H * 0.37, self.W, 34), msg, QTextOption(Qt.AlignmentFlag.AlignCenter))
            f2.setPixelSize(13)
            p.setFont(f2)
            p.setPen(QColor("#FFD43B"))
            p.drawText(QRectF(0, self.H * 0.47, self.W, 24), f"得分 {sim.score:,} · 最高海拔 {int(sim.max_alt):,}m · 踩鸟 {sim.birds_stomped}", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class CloudJumpDialog(Dialog):
    """《☁️ 云端跳跳乐 3.0》区块确定性与高空爬塔进化版主窗口。"""

    def __init__(self, win, *, challenge_seed: str = "", challenge_cfg: dict | None = None, ghost_replay: str = "") -> None:
        super().__init__(win, "云端跳跳乐 3.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self._challenge: dict | None = None
        self._race_on = False
        self._race_seed = ""
        self._race_left = 180.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(5)
        head.addWidget(label("☁️ 2.5D 云端跳跳乐 3.0", "dialogTitle"))
        head.addStretch(1)
        self.vfx_btn = QPushButton("", self)
        self.vfx_btn.setObjectName("tab")
        self.vfx_btn.clicked.connect(self._cycle_vfx)
        head.addWidget(self.vfx_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        head.addWidget(self.mute_btn)
        lay.addLayout(head)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        diff_lay, self.diff_btns = make_diff_buttons(self, self._switch_diff, "normal")
        mode_row.addLayout(diff_lay)
        self.daily_btn = make_daily_btn(self, self._toggle_daily, False)
        mode_row.addWidget(self.daily_btn)
        mode_row.addStretch(1)
        lay.addLayout(mode_row)

        mode_row2 = QHBoxLayout()
        mode_row2.setSpacing(4)
        mode_row2.addWidget(button("📅 每日挑战", "", lambda: self._start_challenge("daily")))
        mode_row2.addWidget(button("🏆 每周词条", "", lambda: self._start_challenge("weekly")))
        mode_row2.addWidget(button("⏱️ 90s冲刺", "", self._start_timed))
        mode_row2.addWidget(button("🗼 挑战塔", "", self._open_tower))
        self.race_btn = QPushButton("🏁 3分竞速", self)
        self.race_btn.setObjectName("tab")
        self.race_btn.setCheckable(True)
        self.race_btn.setToolTip("局域网 2~4 人同种 3 分钟实时竞速（每 100ms 同步幽灵位置）")
        self.race_btn.clicked.connect(self._toggle_race)
        mode_row2.addWidget(self.race_btn)
        mode_row2.addStretch(1)
        lay.addLayout(mode_row2)

        self.sub = label(
            f"空格/左键小翅膀扑腾微调 · 踩干扰鸟头顶反杀二段跳！历史最高:{self.g.cloud_best:,} 分",
            "hint", center=True, wrap=True,
        )
        lay.addWidget(self.sub)

        self.stage = _CloudJumpStage(self, self.g, win.fun.get("pet") or "cat", self._on_finish, win=win)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.start_btn = button("▶ 开始", "primary", self._start)
        row.addWidget(self.start_btn)
        self.pause_btn = button("⏸", "", self._toggle_pause)
        self.pause_btn.setStyleSheet("padding: 4px 8px;")
        row.addWidget(self.pause_btn)
        row.addWidget(button("🌌图鉴", "", self._open_codex))
        row.addWidget(button("📊榜单/幽灵", "", self._open_lb))
        self.share_btn = button("📤晒卡", "", self._share)
        row.addWidget(self.share_btn)
        row.addStretch(1)
        row.addWidget(button("关闭", "", self.accept))
        lay.addLayout(row)

        self._race_timer = QTimer(self)
        self._race_timer.setInterval(100)
        self._race_timer.timeout.connect(self._broadcast_race)
        self._live_cb = self._on_live_event
        if hasattr(win, "_arcade_live_listeners"):
            win._arcade_live_listeners.append(self._live_cb)

        self._sync_vfx()
        self._arcade_tools = install_arcade_window_tools(self, self.stage, win, head)
        self._load_lan_leader()

        if ghost_replay:
            rep = ReplayData.decode_compact(ghost_replay)
            if rep is not None and rep.game == "cloud":
                self._start_ghost_race(rep, "好友")
        elif challenge_seed:
            cfg = challenge_cfg if isinstance(challenge_cfg, dict) else {}
            self.stage.start_game(
                diff=str(cfg.get("diff") or "normal"),
                daily_mode=bool(cfg.get("daily_mode", False)),
                timed_mode=bool(cfg.get("timed_mode", False)),
                mutators=list(cfg.get("mutators") or ()),
                seed_override=str(challenge_seed),
            )
            self.start_btn.setText("🔄 重开")
            self.sub.setText("🔥 已载入好友同种云层挑战，一模一样的 600px 区块等你刷新纪录！")

    def boss_pause(self) -> None:
        self.stage.pause_if_running()
        self.pause_btn.setText("▶" if self.stage.paused else "⏸")

    def _sync_vfx(self) -> None:
        self.vfx_btn.setText({"full": "✨全", "simple": "✨简", "off": "✨关"}[get_vfx_level(self.win)])

    def _cycle_vfx(self) -> None:
        order = [k for k, _ in VFX_LEVELS]
        set_vfx_level(self.win, order[(order.index(get_vfx_level(self.win)) + 1) % len(order)])
        self._sync_vfx()

    def _load_lan_leader(self) -> None:
        if hasattr(self.win, "arcade_board_rows"):
            rows = self.win.arcade_board_rows("cloud", "endless")
            if rows:
                top_r = rows[0]
                alt = int((top_r.get("meta") or {}).get("max_alt", 0) or 0)
                if alt > 0:
                    self.stage.set_lan_leader(alt, str(top_r.get("nick") or "群榜首"))

    def _toggle_pause(self) -> None:
        self.stage.toggle_pause()
        self.pause_btn.setText("▶" if self.stage.paused else "⏸")

    def _switch_diff(self, diff: str) -> None:
        self.stage.diff = diff
        self._challenge = None
        if self.stage.running:
            self._start()

    def _toggle_daily(self, on: bool) -> None:
        self.stage.daily_mode = on
        self._challenge = None
        if self.stage.running:
            self._start()

    def _start(self) -> None:
        self._challenge = None
        self.stage.set_ghost([], "")
        self.start_btn.setText("🔄 重开")
        self.pause_btn.setText("⏸")
        self.stage.start_game(diff=self.stage.diff, daily_mode=self.stage.daily_mode)

    def _start_timed(self) -> None:
        self._challenge = None
        self.stage.set_ghost([], "")
        self.start_btn.setText("🔄 重开")
        self.stage.start_game(diff=self.stage.diff, daily_mode=self.stage.daily_mode, timed_mode=True, mode="timed")
        self.sub.setText("⏱️ 90 秒限时冲刺：全力踩弹簧与吃星冲击最高分！")

    def _start_challenge(self, kind: str) -> None:
        ch = daily_cloud_challenge() if kind == "daily" else weekly_cloud_challenge()
        self._challenge = ch
        self.stage.set_ghost([], "")
        for k, b in self.diff_btns.items():
            b.setChecked(k == ch["diff"])
        self.daily_btn.setChecked(True)
        self.start_btn.setText("🔄 重开")
        self.stage.start_game(
            diff=ch["diff"], daily_mode=True, mutators=ch["mutators"], seed_override=ch["seed"], mode=kind,
        )
        m_txt = " · ".join(f"{m.ico}{m.name}" for m in ch["mutator_specs"])
        self.sub.setText(f"📜 {'每日' if kind == 'daily' else '每周'}高空挑战：{m_txt}")

    def _start_ghost_race(self, rep: ReplayData, nick: str) -> None:
        trace = build_ghost_trace_from_replay(rep)
        self._challenge = None
        self.stage.set_ghost(trace, nick)
        cfg = dict(rep.cfg)
        self.start_btn.setText("🔄 重开")
        self.stage.start_game(
            diff=str(cfg.get("diff") or "normal"),
            daily_mode=bool(cfg.get("daily_mode", False)),
            timed_mode=bool(cfg.get("timed_mode", False)),
            mutators=list(cfg.get("mutators") or ()),
            seed_override=rep.seed,
            mode=rep.mode,
        )
        self.sub.setText(f"👻 幽灵赛已开始！与「{nick}」({rep.score:,}分) 同种同屏比拼，超越即可触发庆祝！")

    def _open_tower(self) -> None:
        self.stage.pause_if_running()
        dlg = CloudTowerDialog(self, getattr(self.g, "cloud_tower", {}))
        if dlg.exec() and dlg.picked_idx is not None:
            self._challenge = None
            self.stage.set_ghost([], "")
            lv = CLOUD_TOWER_LEVELS[dlg.picked_idx]
            self.start_btn.setText("🔄 重开")
            self.stage.start_game(tower_idx=dlg.picked_idx)
            self.sub.setText(f"🗼 挑战塔 #{lv['num']}「{lv['name']}」：限时 {int(lv['time_limit'])}s 达成目标！")

    def _open_codex(self) -> None:
        self.stage.pause_if_running()
        CloudCodexDialog(self, self.g, on_skin_changed=self._on_skin_changed).exec()

    def _on_skin_changed(self, sid: str) -> None:
        self.stage.cloud_skin = sid
        self.stage.update()

    def _open_lb(self) -> None:
        self.stage.pause_if_running()
        CloudLeaderboardDialog(self, self.win, on_ghost_race=self._start_ghost_race).exec()

    def _toggle_race(self) -> None:
        self._race_on = self.race_btn.isChecked()
        if self._race_on:
            self._race_seed = f"race-{day_key()}-{int(time.time()) // 180}"
            self.stage.race_peers.clear()
            self.stage.start_game(diff="normal", daily_mode=True, timed_mode=True, seed_override=self._race_seed, mode="race")
            self.stage.sim.time_left = 180.0
            self._race_timer.start()
            self.sub.setText("🏁 局域网 3 分钟实时竞速已开跑！在线好友点开「🏁 3分竞速」即可同屏追逐！")
        else:
            self._race_timer.stop()
            self.stage.race_peers.clear()

    def _broadcast_race(self) -> None:
        if not self._race_on or not hasattr(self.win, "broadcast_arcade_live"):
            return
        self.win.broadcast_arcade_live("cl_race_pos", {
            "seed": self._race_seed,
            "pos": self.stage.sim.race_snapshot(),
        })

    def _on_live_event(self, pid: str, name: str, data: dict) -> None:
        if not self._race_on or name != "cl_race_pos" or not isinstance(data, dict):
            return
        if str(data.get("seed") or "") != self._race_seed:
            return
        pos = data.get("pos")
        if isinstance(pos, dict) and pid:
            entry = dict(pos)
            entry["nick"] = str(data.get("nick") or "好友")[:12]
            self.stage.race_peers[pid] = entry

    def _share(self) -> None:
        sim = self.stage.sim
        sc = max(sim.score, self.g.cloud_best) if sim.tick == 0 else sim.score
        zone = self.stage._sky_zone()[0] if sim.max_alt > 0 else "云端冲刺"
        d_tag = DIFF_BY_ID[sim.diff][1]
        detail = f"{d_tag} · {int(sim.max_alt):,}m {zone}"
        rep_blob = export_replay(sim, meta={"max_alt": int(sim.max_alt)}).encode_compact() if sim.tick > 0 else ""
        if hasattr(self.win, "share_game_score"):
            try:
                ok = self.win.share_game_score("cloud", sc, detail, replay_blob=rep_blob, seed=sim.seed_str, mode_cfg=dict(sim.cfg))
            except TypeError:
                ok = self.win.share_game_score("cloud", sc, detail)
            if ok:
                self.sub.setText("📤 幽灵战绩卡已发送到聊天！群友点「🔥 挑战同种」即可把你的轨迹作为幽灵应战！")

    def _on_finish(self, score: int) -> None:
        sim = self.stage.sim
        mul = CLOUD_DIFF_CFG[sim.diff]["mul"]
        gain, ups = self.g.record_cloud_score(score, diff_mul=mul)
        first = self.g.claim_daily_game_bonus()

        # 生涯总海拔、历史最高海拔、奇观收集、挑战塔星级、每日 3 小任务
        alt_int = int(sim.max_alt)
        if hasattr(self.g, "cloud_career_alt"):
            self.g.cloud_career_alt += alt_int
        if hasattr(self.g, "cloud_best_alt") and alt_int > self.g.cloud_best_alt:
            self.g.cloud_best_alt = alt_int
        if hasattr(self.g, "cloud_wonders"):
            for wid in sim.wonders_found:
                self.g.cloud_wonders.add(wid)

        if sim.tower_idx is not None and sim.victory and hasattr(self.g, "cloud_tower"):
            lv = CLOUD_TOWER_LEVELS[sim.tower_idx]
            used_t = max(0.0, lv["time_limit"] - sim.time_left)
            st_n = 3 if used_t <= lv["star3_time"] else (2 if used_t <= lv["time_limit"] * 0.78 else 1)
            self.g.cloud_tower[lv["id"]] = max(int(self.g.cloud_tower.get(lv["id"], 0) or 0), st_n)

        # 每日 3 小任务结算
        q_bonus_txt = ""
        today = day_key()
        if hasattr(self.g, "cloud_quests_done"):
            done_list = list(self.g.cloud_quests_done.get(today) or [])
            metrics = {
                "max_alt": alt_int, "stars_got": sim.stars_got, "birds_stomped": sim.birds_stomped,
                "fever_count": sim.fever_count, "wonders_found": len(sim.wonders_found), "score": score,
            }
            for q in daily_cloud_quests(today):
                if q["id"] not in done_list and metrics.get(q["metric"], 0) >= q["target"]:
                    done_list.append(q["id"])
                    self.g.xp += int(q["xp"])
                    self.g.pass_pts += int(q["pts"])
                    q_bonus_txt += f" · 🎯任务「{q['title']}」+{q['xp']}XP"
            self.g.cloud_quests_done[today] = done_list

        # 保留 2.0 规则不变：🪽 云端小翅膀单局 ≥ 900 分自动解锁！
        acc_note = ""
        if score >= 900:
            acc = self.g.unlock_arcade_acc("cloud_wings")
            if acc:
                acc_note += f" · 🎁解锁「🪽{acc}」!"
        career_alt = int(getattr(self.g, "cloud_career_alt", 0) or 0)
        for ms in CLOUD_CAREER_MILESTONES:
            if ms["kind"] == "acc" and career_alt >= ms["alt"]:
                an = self.g.unlock_arcade_acc(ms["val"])
                if an:
                    acc_note += f" · 🎁里程碑解锁「{ms['ico']}{an}」!"

        # 提交局域网验分榜（每日 / 每周 / 90s限时 / 无尽）
        if sim.tower_idx is None and hasattr(self.win, "submit_arcade_score"):
            bkey = self._challenge["board_key"] if self._challenge else ("timed" if sim.timed_mode else "endless")
            rep_blob = export_replay(sim, meta={"max_alt": alt_int}).encode_compact()
            det = f"{DIFF_BY_ID[sim.diff][3]} · {alt_int:,}m"
            self.win.submit_arcade_score("cloud", bkey, score, detail=det, replay_blob=rep_blob, meta={"max_alt": alt_int}, verified="verified")

        self.start_btn.setText("再来一局")
        self.sub.setText(
            f"得分 {score:,}（{alt_int:,}m）+{gain} XP"
            + (" · 🌟今日首胜" if first else "")
            + q_bonus_txt + acc_note
        )
        if ups > 0 and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()

    def _stop(self) -> None:
        self._race_timer.stop()
        lst = getattr(self.win, "_arcade_live_listeners", None)
        if isinstance(lst, list) and self._live_cb in lst:
            lst.remove(self._live_cb)
        self.stage.running = False
        self.stage.timer.stop()

    def closeEvent(self, e) -> None:
        self._stop()
        super().closeEvent(e)

    def reject(self) -> None:
        self._stop()
        super().reject()

    def accept(self) -> None:
        self._stop()
        super().accept()
