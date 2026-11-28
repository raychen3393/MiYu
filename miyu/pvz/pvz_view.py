"""
《🌻 萌宠大战捣蛋怪 3.0》纯 QPainter 2.5D 黏土渲染层与主窗口（UI 层只读取 PvZSim 状态与事件流）。
特性：
  · 固定步长 FixedTickRunner(30Hz) 驱动 PvZSim；暂停/隐藏/关闭自动停表零后台 CPU
  · 14 种防线单位 + 12 种捣蛋怪全 2.5D 黏土绘制（含浓雾视野、铁门盾、空中气球、地下挖地、火焰光环、袋鼠连跳、投石）
  · 爽感反馈：卡片扇形冷却遮罩、Shift+点击连种、非法格标红、大波红光预警、小推车 0.3s 慢动作、
    75 阳金色大阳光手动点击、伤害飘字与暴击、连杀角标、Boss 击杀慢动作与彩带、衣橱纯外观同步
  · 完整 2.0 API 向后兼容（属性/方法委托至 sim），兼容 test_v30.py 与 window/petlife.py
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QTextOption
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
from ..arcade_common.replay import export_replay
from ..arcade_common.vfx import VFX_LEVELS, get_vfx_level, set_vfx_level, vfx_budget
from ..dialogs import Dialog
from ..fun import ACC_BY_ID, OUTLINE, PetGrowth
from ..pet3d import clay_brush, contour_pen
from ..sound import play_game_sfx
from ..theme import is_dark
from ..ui import button, label
from . import pvz_config as CFG
from .pvz_dialogs import (
    DeckSelectDialog,
    PvZAchievementsDialog,
    PvZDefenseEditorDialog,
    PvZLeaderboardDialog,
    PvZMonsterCodexDialog,
    PvZRoguelikeCardDialog,
)
from .pvz_sim import PvZSim, evaluate_pvz_achievements

LANES, COLS = CFG.LANES, CFG.COLS
MOWER_W = CFG.MOWER_W
CELL_W, CELL_H = CFG.CELL_W, CFG.CELL_H
HUD_H = CFG.HUD_H


class _CooldownCardBtn(QPushButton):
    """带扇形冷却进度遮罩的选卡按钮。"""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.cd_frac = 0.0  # 0.0 = 就绪, 1.0 = 刚进冷却

    def set_cd_frac(self, frac: float) -> None:
        f = max(0.0, min(1.0, float(frac)))
        if abs(f - self.cd_frac) > 0.01:
            self.cd_frac = f
            self.update()

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        if self.cd_frac > 0.005:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(15, 20, 32, 130))
            r = QRectF(2, 2, self.width() - 4, self.height() - 4)
            p.drawPie(r, 90 * 16, int(-360 * 16 * self.cd_frac))
            p.end()


class _PvZStage(QWidget):
    """《🌻 萌宠大战捣蛋怪 3.0》2.5D 5 路草坪核心画布。"""
    state_changed = Signal()
    finished = Signal(bool, int, int)

    W = MOWER_W + COLS * CELL_W
    H = HUD_H + LANES * CELL_H

    def __init__(self, parent, win=None, *, replay_mode: bool = False) -> None:
        super().__init__(parent)
        self.win = win
        self.replay_mode = bool(replay_mode)
        self.growth: PetGrowth | None = getattr(win, "pet_growth", None)
        self.species: str = str((getattr(win, "fun", None) or {}).get("pet") or "cat")
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(not self.replay_mode)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.selected_card: str | None = "sun"
        self.selected_atk_zombie: str = "normal"
        self.free_chili_armed = False
        self.shovel_mode = False
        self.speed_mul = 1
        self.paused = False
        self._hover_cell: tuple[int, int] | None = None
        self._mouse_pos: tuple[float, float] | None = None
        self._slowmo_t = 0.0
        self._shake_t = 0.0
        self._shake_amp = 0.0
        self._surge_flash_t = 0.0
        self._streak_banner: tuple[int, float] | None = None
        self._vfx_rng = random.Random()
        self.fx: list[dict] = []
        self._confetti: list[dict] = []
        self._finish_emitted = False

        self._runner = FixedTickRunner(tick_rate=CFG.TICK_RATE)
        self.sim = PvZSim("init", diff="normal", scene="day")
        self._last_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._step)
        if not self.replay_mode:
            self.reset(endless=False)

    # ---- 2.0 兼容属性与方法委托
    @property
    def diff(self) -> str: return self.sim.diff
    @property
    def scene(self) -> str: return self.sim.scene
    @property
    def daily_mode(self) -> bool: return self.sim.daily_mode
    @property
    def endless(self) -> bool: return self.sim.endless
    @property
    def running(self) -> bool: return self.sim.running
    @running.setter
    def running(self, v: bool) -> None: self.sim.running = bool(v)
    @property
    def game_over(self) -> bool: return self.sim.game_over
    @property
    def victory(self) -> bool: return self.sim.victory
    @property
    def sun(self) -> int: return self.sim.sun
    @sun.setter
    def sun(self, v: int) -> None: self.sim.sun = int(v)
    @property
    def score(self) -> int: return self.sim.score
    @score.setter
    def score(self, v: int) -> None: self.sim.score = int(v)
    @property
    def wave(self) -> int: return self.sim.wave
    @property
    def max_waves(self) -> int: return self.sim.max_waves
    @property
    def kills(self) -> int: return self.sim.kills
    @property
    def card_cds(self): return self.sim.card_cds
    @property
    def plants(self): return self.sim.plants
    @property
    def zombies(self): return self.sim.zombies
    @property
    def bullets(self): return self.sim.bullets
    @property
    def suns(self): return self.sim.suns
    @property
    def mowers(self): return self.sim.mowers

    def _trigger_magnet(self, pl: dict) -> bool:
        ok = self.sim._trigger_magnet(pl)
        self._drain_events()
        return ok

    def _trigger_chili(self, pl: dict) -> None:
        self.sim._trigger_chili(pl)
        self._drain_events()

    def _make_seed(self, diff: str, scene: str, daily: bool) -> str:
        if daily:
            return f"daily:{daily_seed_int(f'pvz:{scene}:{diff}')}"
        return f"free:{time.time_ns()}:{self._vfx_rng.randrange(1 << 32)}"

    def reset(
        self,
        endless: bool = False,
        diff: str | None = None,
        daily_mode: bool | None = None,
        *,
        scene: str | None = None,
        special_mode: str = "",
        deck: list[str] | None = None,
        mutators: list[str] | tuple[str, ...] = (),
        defense_layout: dict | None = None,
        seed_override: str | None = None,
        mode: str | None = None,
    ) -> None:
        d = diff if (diff is not None and diff in CFG.PVZ_DIFF_CFG) else self.sim.diff
        sc = scene if (scene is not None and scene in CFG.PVZ_SCENE_BY_ID) else self.sim.scene
        dm = bool(daily_mode) if daily_mode is not None else self.sim.daily_mode
        seed = seed_override or self._make_seed(d, sc, dm)
        self.sim = PvZSim(
            seed_str=seed, diff=d, scene=sc, endless=endless, daily_mode=dm,
            special_mode=special_mode, deck=deck, mutators=list(mutators or ()),
            defense_layout=defense_layout, mode=mode,
        )
        self._runner.reset()
        self.fx.clear()
        self._confetti.clear()
        self.shovel_mode = False
        self.free_chili_armed = False
        self.selected_card = self.sim.deck[0] if self.sim.deck else "sun"
        self.paused = False
        self._slowmo_t = 0.0
        self._shake_t = 0.0
        self._surge_flash_t = 0.0
        self._streak_banner = None
        self._finish_emitted = False
        self._last_t = time.monotonic()
        if not self.replay_mode:
            self._timer.start()
        self.state_changed.emit()
        self.update()

    def attach_sim(self, sim: PvZSim) -> None:
        self.sim = sim
        self.fx.clear()
        self._confetti.clear()
        self._finish_emitted = True
        self.update()

    def step_replay_fx(self, raw_dt: float) -> None:
        self._drain_events(silent_sfx=True)
        self._advance_fx(raw_dt)
        self.update()

    def load_endless_state(self, st: dict) -> bool:
        seed = str(st.get("seed") or self._make_seed("normal", "day", False))
        self.sim = PvZSim(seed_str=seed, endless=True)
        if not self.sim.load_endless_state(st):
            return False
        self._runner.reset()
        self.fx.clear()
        self._finish_emitted = False
        self.paused = False
        self._last_t = time.monotonic()
        self._timer.start()
        self.state_changed.emit()
        self.update()
        return True

    def stop(self) -> None:
        self.sim.running = False
        self._timer.stop()

    def pause_if_running(self) -> None:
        if self.sim.running and not self.paused and not self.sim.game_over and not self.sim.victory:
            self.paused = True
            self._timer.stop()
            self._runner.reset()
            self.state_changed.emit()
            self.update()

    def hideEvent(self, e) -> None:
        self._timer.stop()
        super().hideEvent(e)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if not self.replay_mode and self.sim.running and not self.paused and not self.sim.game_over and not self.sim.victory:
            self._last_t = time.monotonic()
            self._timer.start()

    def continue_endless(self) -> None:
        if self.sim.continue_endless():
            self._finish_emitted = False
            self._last_t = time.monotonic()
            self._timer.start()
            self.state_changed.emit()
            self.update()

    def toggle_speed(self) -> None:
        self.speed_mul = 2 if self.speed_mul == 1 else 1
        play_game_sfx(self.win, "click", 0.6)
        self.state_changed.emit()

    def toggle_pause(self) -> None:
        if self.sim.game_over or self.sim.victory:
            return
        self.paused = not self.paused
        if self.paused:
            self._timer.stop()
            self._runner.reset()
        else:
            self._last_t = time.monotonic()
            self._timer.start()
        play_game_sfx(self.win, "click", 0.6)
        self.state_changed.emit()
        self.update()

    def plant_at(self, col: int, lane: int, pid: str) -> bool:
        ok = self.sim.plant_at(col, lane, pid)
        self._drain_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def _cell_at(self, px: float, py: float) -> tuple[int, int] | None:
        if px < MOWER_W or py < HUD_H:
            return None
        c = int((px - MOWER_W) // CELL_W)
        r = int((py - HUD_H) // CELL_H)
        return (c, r) if (0 <= c < COLS and 0 <= r < LANES) else None

    def mouseMoveEvent(self, e) -> None:
        if self.replay_mode:
            return
        px, py = stage_pos(self, e)
        self._mouse_pos = (px, py)
        self._hover_cell = self._cell_at(px, py)
        if self.sim.running and not self.paused:
            # 悬停磁吸普通阳光（不磁吸 75 阳金色大阳光，金色需主动点击！）
            for s in self.sim.suns:
                if not s["fly"] and not s.get("golden") and math.hypot(px - s["x"], py - s["y"]) <= 48.0:
                    self.sim.collect_sun(s["eid"])
                    self._drain_events()
                    self.state_changed.emit()
        self.update()

    def leaveEvent(self, _e) -> None:
        self._mouse_pos = None
        self._hover_cell = None

    def mousePressEvent(self, e) -> None:
        if self.replay_mode or e.button() != Qt.MouseButton.LeftButton or not self.sim.running or self.sim.game_over or self.sim.victory:
            return
        px, py = stage_pos(self, e)
        # 1) 优先点击收取阳光（含手动点击 75 阳金色大阳光）
        if self.sim.collect_suns_near(px, py, radius=36.0):
            self._drain_events()
            self.state_changed.emit()
            self.update()
            return
        cell = self._cell_at(px, py)
        if cell is None:
            return
        # 2) 「我是捣蛋怪」模式：点击任意行投放选中的捣蛋怪
        if self.sim.special_mode == "i_zombie":
            self.sim.spawn_attacker_zombie(cell[1], self.selected_atk_zombie)
            self._drain_events()
            self.state_changed.emit()
            self.update()
            return
        # 3) 砸罐子模式：点陶罐直接砸开
        if self.sim.special_mode == "vase" and cell in self.sim.vases:
            self.sim.smash_vase(cell[0], cell[1])
            self._drain_events()
            self.state_changed.emit()
            self.update()
            return
        # 4) 铲子
        if self.shovel_mode:
            if self.sim.shovel_at(cell[0], cell[1]):
                self._drain_events()
                if not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                    self.shovel_mode = False
                self.state_changed.emit()
                self.update()
            return
        # 5) 噩梦应急免费辣椒
        if self.free_chili_armed:
            if self.sim.use_free_chili(cell[0], cell[1]):
                self.free_chili_armed = False
                self._drain_events()
                self.state_changed.emit()
                self.update()
            return
        # 6) 种植（按住 Shift 连续种植不取消选中）
        pid = self.selected_card
        if self.sim.special_mode == "conveyor" and (pid not in self.sim.conveyor_queue):
            pid = self.sim.conveyor_queue[0] if self.sim.conveyor_queue else None
        elif self.sim.special_mode == "vase" and (pid not in self.sim.vase_hand):
            pid = self.sim.vase_hand[0] if self.sim.vase_hand else None
        if pid:
            self.plant_at(cell[0], cell[1], pid)

    def _drain_events(self, *, silent_sfx: bool = False) -> None:
        evs = self.sim.drain_events()
        if not evs:
            return
        budget = vfx_budget(self.win)
        p_mul = float(budget["particles"])
        pending_offer = None
        for ev in evs:
            t = ev["type"]
            if t == "sfx":
                if not silent_sfx:
                    play_game_sfx(self.win, ev["kind"], float(ev.get("vol", 0.6)))
            elif t == "shake":
                if budget["shake"]:
                    self._shake_amp = max(self._shake_amp, float(ev.get("amp", 2.5)) * 0.55)
                    self._shake_t = max(self._shake_t, float(ev.get("dur", 0.2)))
            elif t == "surge_warn":
                self._surge_flash_t = 3.0
            elif t == "mower_go":
                if budget["slowmo"] and not self.replay_mode:
                    self._slowmo_t = max(self._slowmo_t, 0.30)
            elif t == "kill_streak":
                if budget["level"] != "off":
                    self._streak_banner = (int(ev["count"]), 1.5)
            elif t == "dmg_num":
                if budget["damage_nums"] and len(self.fx) < 85:
                    crit = bool(ev.get("crit"))
                    self.fx.append({
                        "type": "dmg", "x": ev["x"] + self._vfx_rng.uniform(-6, 6), "y": ev["y"],
                        "t": f"{ev['val']}!" if crit else str(ev["val"]),
                        "col": "#FFD43B" if crit else "#FFFFFF", "big": crit,
                        "life": 0.62 if crit else 0.45, "max_l": 0.62 if crit else 0.45,
                    })
            elif t == "boss_kill":
                if budget["slowmo"] and not self.replay_mode:
                    self._slowmo_t = 0.50
                if budget["confetti"]:
                    cols = ("#FF6B6B", "#FFD43B", "#51CF66", "#4DABF7", "#F783AC", "#9775FA")
                    for _ in range(int(round(28 * p_mul))):
                        ang = self._vfx_rng.uniform(0, 6.28)
                        spd = self._vfx_rng.uniform(55, 175)
                        self._confetti.append({
                            "x": float(ev["x"]), "y": float(ev["y"]),
                            "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd - 60,
                            "col": self._vfx_rng.choice(cols), "sz": self._vfx_rng.uniform(3.2, 6.0),
                            "life": self._vfx_rng.uniform(0.8, 1.4),
                        })
            elif t == "card_offer":
                if not self.replay_mode:
                    pending_offer = (list(ev.get("cards") or []), int(ev.get("wave", self.sim.wave)))
            elif t in ("ring", "bolt", "text", "lane_fire"):
                if budget["level"] == "off" and t in ("ring", "bolt"):
                    continue
                if len(self.fx) < 100:
                    ev2 = dict(ev)
                    ev2["max_l"] = float(ev2.get("life", 0.5))
                    self.fx.append(ev2)
            elif t == "victory" and not self._finish_emitted:
                self._finish_emitted = True
                self._timer.stop()
                self.state_changed.emit()
                self.finished.emit(True, int(ev["score"]), int(ev["wave"]))
            elif t == "gameover" and not self._finish_emitted:
                self._finish_emitted = True
                self._timer.stop()
                self.state_changed.emit()
                self.finished.emit(False, int(ev["score"]), int(ev["wave"]))

        if pending_offer and self.sim.pending_cards and not self.replay_mode:
            cards, wv = pending_offer
            was_paused = self.paused
            self._timer.stop()
            dlg = PvZRoguelikeCardDialog(self, cards, self.sim._card_counts, wv)
            dlg.exec()
            chosen = dlg.choice if dlg.choice in self.sim.pending_cards else self.sim.pending_cards[0]
            self.sim.pick_card(chosen)
            self._drain_events()
            self.state_changed.emit()
            if not was_paused and self.sim.running and not self.sim.game_over and not self.sim.victory:
                self._last_t = time.monotonic()
                self._timer.start()

    def _advance_fx(self, raw_dt: float) -> None:
        if self._shake_t > 0.0:
            self._shake_t = max(0.0, self._shake_t - raw_dt)
            if self._shake_t <= 0.0:
                self._shake_amp = 0.0
        if self._surge_flash_t > 0.0:
            self._surge_flash_t = max(0.0, self._surge_flash_t - raw_dt)
        if self._streak_banner is not None:
            cnt, rem = self._streak_banner
            self._streak_banner = (cnt, rem - raw_dt) if rem - raw_dt > 0 else None
        nxt = []
        for f in self.fx:
            f["life"] -= raw_dt
            if f["life"] <= 0.0:
                continue
            if f["type"] in ("text", "dmg"):
                f["y"] -= (34.0 if f["type"] == "dmg" else 24.0) * raw_dt
            elif f["type"] == "ring":
                f["r"] += (f["max_r"] - f["r"]) * min(1.0, raw_dt * 12.0)
            nxt.append(f)
        self.fx = nxt
        nxt_c = []
        for cf in self._confetti:
            cf["life"] -= raw_dt
            if cf["life"] <= 0.0:
                continue
            cf["x"] += cf["vx"] * raw_dt
            cf["y"] += cf["vy"] * raw_dt
            cf["vy"] += 240.0 * raw_dt
            nxt_c.append(cf)
        self._confetti = nxt_c

    def _step(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.05, max(0.004, now - self._last_t))
        self._last_t = now
        if self.replay_mode or not self.sim.running or self.paused:
            self._timer.stop()
            return
        eff_dt = raw_dt
        if self._slowmo_t > 0.0:
            self._slowmo_t = max(0.0, self._slowmo_t - raw_dt)
            eff_dt = raw_dt * 0.30
        self._runner.advance(eff_dt, self.speed_mul, self.sim.step_tick)
        self._drain_events()
        self._advance_fx(raw_dt)
        self.state_changed.emit()
        self.update()

    # ---- 2.5D 黏土绘制（14 单位 + 12 怪 + 浓雾 + 陶罐 + 金阳 + 衣橱外观同步）
    def _paint_plant(self, p: QPainter, pl: dict, now: float) -> None:
        spec = CFG.PVZ_BY_ID[pl["id"]]
        x, y, pid = pl["x"], pl["y"], pl["id"]
        col = QColor(spec["col"])
        bob = math.sin(now * 4.5 + pl["col"]) * 2.0
        p.save()
        p.translate(x, y + bob)
        sc = 1.0 + pl["recoil"] * 0.14
        p.scale(sc, sc)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 38))
        p.drawEllipse(QPointF(0, 18), 20, 7)

        if pid == "nut":
            ratio = pl["hp"] / max(1.0, pl["max_hp"])
            p.setPen(contour_pen(col, 1.8))
            p.setBrush(clay_brush(0, 0, 20, 22, col))
            p.drawEllipse(QPointF(0, 0), 20, 21)
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 14, -15), 6, 6)
            if ratio < 0.65:
                p.setPen(QPen(QColor("#5C3D2E"), 1.6))
                p.drawLine(QPointF(-14, -6), QPointF(-8, -1))
                p.drawLine(QPointF(-8, -1), QPointF(-11, 5))
            if ratio < 0.35:
                p.setPen(QPen(QColor("#5C3D2E"), 1.8))
                p.drawLine(QPointF(13, -8), QPointF(7, 0))
                p.drawLine(QPointF(7, 0), QPointF(12, 8))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#232026"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 6, -4), 2.5, 2.5)
        elif pid == "giraffe":
            p.setPen(contour_pen(col, 1.7))
            p.setBrush(clay_brush(0, -6, 15, 26, col))
            p.drawRoundedRect(QRectF(-13, -27, 26, 44), 11, 11)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#D98200"))
            for dx, dy in ((-5, -14), (4, -6), (-4, 4), (5, 10)):
                p.drawEllipse(QPointF(dx, dy), 3.2, 2.6)
            p.setBrush(QColor("#232026"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 4.8, -20), 2.1, 2.3)
        elif pid == "mine":
            armed = bool(pl.get("armed"))
            p.setPen(contour_pen(col, 1.4))
            p.setBrush(clay_brush(0, 8, 16, 10, col))
            p.drawChord(QRectF(-16, -2, 32, 24), 0, 180 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FA5252" if (armed and int(now * 6) % 2 == 0) else ("#51CF66" if armed else "#868E96")))
            p.drawEllipse(QPointF(0, -4), 4.5, 4.5)
        elif pid == "owl":
            # 照明柔光晕
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(99, 230, 190, 48))
            p.drawEllipse(QPointF(0, 0), 34, 30)
            p.setPen(contour_pen(col, 1.5))
            p.setBrush(clay_brush(0, 0, 16, 16, col))
            p.drawEllipse(QPointF(0, 0), 16, 15.5)
            p.setBrush(QColor("#FFF9DB"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 5.5, -2.5), 4.8, 4.8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#232026"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 5.5, -2.5), 2.1, 2.2)
        elif pid == "shroom":
            p.setPen(contour_pen(QColor("#F8F9FA"), 1.2))
            p.setBrush(QColor("#F3F0FF"))
            p.drawRoundedRect(QRectF(-7, 2, 14, 14), 5, 5)
            p.setPen(contour_pen(col, 1.5))
            p.setBrush(clay_brush(0, -4, 18, 12, col))
            p.drawChord(QRectF(-18, -16, 36, 24), 0, 180 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFF3BF"))
            for dx, dy in ((-8, -8), (0, -11), (8, -7)):
                p.drawEllipse(QPointF(dx, dy), 2.6, 2.6)
        elif pid == "chili":
            p.setPen(contour_pen(col, 1.6))
            p.setBrush(clay_brush(0, 0, 14, 20, col))
            p.drawEllipse(QPointF(0, 0), 13.5, 19.5)
            p.setPen(QPen(QColor("#2B8A3E"), 2.4))
            p.drawLine(QPointF(0, -19), QPointF(4, -25))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFD43B"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 4.5, -4), 2.6, 2.6)
        elif pid == "magnet":
            p.setPen(contour_pen(col, 1.5))
            p.setBrush(clay_brush(0, 2, 16, 15, col))
            p.drawEllipse(QPointF(0, 2), 16, 15)
            p.setPen(QPen(QColor("#FA5252"), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-11, -22, 22, 20), 0, 180 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#232026"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 5.2, 1), 2.2, 2.4)
        else:
            p.setPen(contour_pen(col, 1.5))
            p.setBrush(clay_brush(0, 0, 18, 16, col))
            p.drawEllipse(QPointF(0, 0), 17.5, 16)
            if pid == "sun":
                p.setBrush(QColor("#FF922B"))
                p.drawEllipse(QPointF(0, -16), 6.5, 5.0)
            elif pid == "melon":
                for s in (-1, 1):
                    p.drawEllipse(QPointF(s * 6, -18), 4.0, 9.0)
            elif pid == "tri":
                for s in (-10, 0, 10):
                    p.drawEllipse(QPointF(s, -13), 5.5, 5.5)
            elif pid in ("pea", "shiba", "bomb"):
                for s in (-1, 1):
                    ear = QPainterPath(QPointF(s * 10, -10))
                    ear.lineTo(s * 15, -21)
                    ear.lineTo(s * 3, -15)
                    ear.closeSubpath()
                    p.drawPath(ear)
            elif pid == "ice":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(0, 2), 11, 10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#232026"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 5.5, -2), 2.2, 2.5)

        # 衣橱外观同步（纯视觉，零数值加成）
        wear = getattr(self.growth, "wear", ()) if self.growth is not None else ()
        if wear and spec.get("species") == self.species:
            wset = set(wear)
            if wset & {"pvz_helmet", "td_crown", "crown", "capy_crown", "trouble_crown"}:
                p.setPen(QPen(QColor("#C87D00"), 1.0))
                p.setBrush(QColor("#FFD43B"))
                p.drawPolygon([QPointF(-7, -15), QPointF(-8, -22), QPointF(0, -25), QPointF(8, -22), QPointF(7, -15)])
            elif wset & {"sun_shades", "owl_goggles", "glasses"}:
                p.setPen(QPen(QColor("#232026"), 1.2))
                p.setBrush(QColor("#FCC419" if "sun_shades" in wset else "#20C997"))
                p.drawEllipse(QPointF(-5.5, -2), 3.4, 3.4)
                p.drawEllipse(QPointF(5.5, -2), 3.4, 3.4)
            elif any(ACC_BY_ID.get(w, ("", "", 0, ""))[3] in ("head", "top", "face") for w in wear):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFD43B"))
                p.drawEllipse(QPointF(0, -19), 3.2, 3.2)

        if pl["hp"] < pl["max_hp"]:
            r = max(0.0, pl["hp"] / max(1.0, pl["max_hp"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 110))
            p.drawRoundedRect(QRectF(-16, -25, 32, 4), 2, 2)
            p.setBrush(QColor("#51CF66") if r > 0.4 else QColor("#FF6B6B"))
            p.drawRoundedRect(QRectF(-16, -25, 32 * r, 4), 2, 2)
        p.restore()

    def _paint_zombie(self, p: QPainter, z: dict, now: float, hit_flash: bool) -> None:
        x, y, kind = z["x"], z["y"], z["kind"]
        # 挖地怪潜行态：只画翻涌土包
        if z.get("digging"):
            p.save()
            p.translate(x, y + 12)
            p.setPen(contour_pen(QColor("#8D5B34"), 1.4))
            p.setBrush(clay_brush(0, 0, 18, 9, QColor("#A67449")))
            p.drawChord(QRectF(-18, -8, 36, 18), 0, 180 * 16)
            p.restore()
            return

        r = 22.0 if kind == "boss" else (12.0 if kind == "mini" else (18.5 if kind == "football" else 16.5))
        fly_y = (-18.0 + math.sin(now * 5.0 + z["wob"]) * 4.0) if z.get("flying") else 0.0
        jump_y = -24.0 * math.sin(min(1.0, z["vault_t"] / 0.46) * math.pi) if z["vault_t"] > 0 else 0.0
        bob = math.sin(now * 6.5 + z["wob"]) * 2.2 + jump_y + fly_y
        p.save()
        p.translate(x, y + bob)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QPointF(0, r + 2 - jump_y - fly_y), r * 0.9, 6.2)

        spec = CFG.PVZ_ZOMBIE_BY_ID.get(kind)
        col = QColor("#74C0FC") if z["slow_t"] > 0 else QColor(spec["col"] if spec else "#DA77F2")
        p.setPen(contour_pen(col, 1.5))
        p.setBrush(clay_brush(0, 0, r, r, col))
        p.drawEllipse(QPointF(0, 0), r, r * 1.04)

        if kind == "balloon":
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.drawLine(QPointF(0, -r), QPointF(0, -r - 12))
            p.setBrush(clay_brush(0, -r - 20, 10, 12, QColor("#FA5252")))
            p.drawEllipse(QPointF(0, -r - 20), 9.5, 11.5)
        elif kind == "shield_door" and z.get("shield", 0.0) > 0.0:
            p.setPen(contour_pen(QColor("#495057"), 1.5))
            p.setBrush(clay_brush(-12, 0, 8, 18, QColor("#ADB5BD")))
            p.drawRoundedRect(QRectF(-20, -18, 12, 36), 3, 3)
        elif kind == "bucket" and z.get("has_metal") and z["hp"] > z["max_hp"] * 0.40:
            p.setPen(contour_pen(QColor("#868E96"), 1.3))
            p.setBrush(clay_brush(0, -14, 13, 9, QColor("#CED4DA")))
            p.drawRoundedRect(QRectF(-12, -23, 24, 15), 4, 4)
        elif kind == "football" and z.get("has_metal"):
            p.setPen(contour_pen(QColor("#A61E4D"), 1.4))
            p.setBrush(clay_brush(0, -10, 18, 12, QColor("#C92A2A")))
            p.drawChord(QRectF(-18, -22, 36, 24), 0, 180 * 16)
        elif kind == "magician":
            p.setPen(contour_pen(QColor("#212529"), 1.3))
            p.setBrush(QColor("#2B2D42"))
            p.drawRoundedRect(QRectF(-15, -18, 30, 4.5), 2, 2)
            p.drawRoundedRect(QRectF(-9, -31, 18, 14), 3, 3)
        elif kind == "flame":
            p.setPen(QPen(QColor("#FFD43B"), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), r + 3.5, r + 3.5)
        elif kind == "boss":
            p.setBrush(QColor("#FFD43B"))
            p.drawPolygon([QPointF(-11, -r + 2), QPointF(-13, -r - 10), QPointF(0, -r - 14), QPointF(13, -r - 10), QPointF(11, -r + 2)])

        if hit_flash and z.get("flash_t", 0.0) > 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 135))
            p.drawEllipse(QPointF(0, 0), r * 0.96, r * 0.96)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232026"))
        for s in (-1, 1):
            p.drawEllipse(QPointF(-3 + s * (r * 0.30), -3), max(1.8, r * 0.14), max(1.8, r * 0.15))

        ratio = max(0.0, z["hp"] / max(1.0, z["max_hp"]))
        bw = r * 2.1
        p.setBrush(QColor(0, 0, 0, 115))
        p.drawRoundedRect(QRectF(-bw / 2, -r - 10, bw, 4.5), 2, 2)
        p.setBrush(QColor("#51CF66") if ratio > 0.45 else QColor("#FF6B6B"))
        p.drawRoundedRect(QRectF(-bw / 2, -r - 10, bw * ratio, 4.5), 2, 2)
        if z.get("max_shield", 0.0) > 0.0 and z.get("shield", 0.0) > 0.0:
            sr = max(0.0, z["shield"] / max(1.0, z["max_shield"]))
            p.setBrush(QColor("#74C0FC"))
            p.drawRoundedRect(QRectF(-bw / 2, -r - 15, bw * sr, 3.5), 1.5, 1.5)
        p.restore()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        now = time.monotonic()
        dark = is_dark()
        budget = vfx_budget(self.win)
        sc = CFG.PVZ_SCENE_BY_ID[self.sim.scene]

        if self._shake_t > 0.0 and budget["shake"]:
            amp = self._shake_amp * min(1.0, self._shake_t / 0.22)
            p.translate(math.sin(now * 66.0) * amp, math.cos(now * 54.0) * amp * 0.5)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(sc["dark_b"] if dark else sc["bg_b"]))
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)

        # 顶部 HUD
        p.setBrush(QColor(20, 24, 34, 220) if dark else QColor(255, 255, 255, 232))
        p.drawRoundedRect(QRectF(0, 0, self.W, HUD_H), 14, 14)
        hf = QFont(self.font())
        hf.setPixelSize(12)
        hf.setWeight(QFont.Weight.Bold)
        p.setFont(hf)
        p.setPen(QColor("#F59F00"))
        res_txt = f"😈 捣蛋币 {self.sim.attacker_coins}" if self.sim.special_mode == "i_zombie" else (
            f"🏺 剩罐 {len(self.sim.vases)}" if self.sim.special_mode == "vase" else (
                f"🏭 传送带" if self.sim.special_mode == "conveyor" else f"☀️ 阳光 {self.sim.sun}"
            )
        )
        p.drawText(QRectF(12, 0, 120, HUD_H), res_txt, QTextOption(Qt.AlignmentFlag.AlignVCenter))
        p.setPen(QColor("#FFFFFF" if dark else "#1D1D1F"))
        w_txt = f"🧟 第{self.sim.wave}波(无尽)" if self.sim.endless else f"🚩 波次 {self.sim.wave}/{self.sim.max_waves}"
        p.drawText(QRectF(132, 0, 140, HUD_H), w_txt, QTextOption(Qt.AlignmentFlag.AlignVCenter))

        bar_x, bar_w = 276.0, 152.0
        prog = min(1.0, self.sim.wave / max(1, self.sim.max_waves)) if not self.sim.endless else (self.sim.wave % 10) / 10.0
        p.setBrush(QColor(128, 128, 128, 60))
        p.drawRoundedRect(QRectF(bar_x, 14, bar_w, 11), 5.5, 5.5)
        p.setBrush(QColor("#51CF66"))
        p.drawRoundedRect(QRectF(bar_x, 14, bar_w * prog, 11), 5.5, 5.5)
        for frac in (0.5, 1.0):
            fx = bar_x + bar_w * frac
            p.setPen(QPen(QColor("#FA5252"), 1.6))
            p.drawLine(QPointF(fx, 8), QPointF(fx, 25))
            p.setBrush(QColor("#FA5252"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon([QPointF(fx, 8), QPointF(fx + 8, 11), QPointF(fx, 14)])

        d_short = DIFF_BY_ID[self.sim.diff][3]
        tag = "[🎬回放]" if self.replay_mode else f"[{sc['ico']}{d_short}]"
        p.setPen(QColor("#7950F2" if not dark else "#B197FC"))
        p.drawText(QRectF(434, 0, self.W - 446, HUD_H), f"🏆 {self.sim.score:,} {tag} {self.speed_mul}×",
                   QTextOption(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))

        # 小推车道 + 5×9 草坪
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(sc["dark_a"] if dark else "#D8F5A2"))
        p.drawRect(QRectF(0, HUD_H, MOWER_W, self.H - HUD_H))
        for r in range(LANES):
            for c in range(COLS):
                rect = QRectF(MOWER_W + c * CELL_W, HUD_H + r * CELL_H, CELL_W, CELL_H)
                col = QColor(sc["dark_a"] if (r + c) % 2 == 0 else sc["dark_b"]) if dark else QColor(sc["bg_a"] if (r + c) % 2 == 0 else sc["bg_b"])
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawRect(rect)
                if (c, r) in self.sim.graves:
                    p.setBrush(QColor("#495057"))
                    p.drawRoundedRect(rect.adjusted(14, 14, -14, -10), 8, 8)
                if (c, r) in self.sim.vases:
                    p.setPen(contour_pen(QColor("#B07D3E"), 1.4))
                    p.setBrush(clay_brush(rect.center().x(), rect.center().y(), 18, 22, QColor("#E6A23C")))
                    p.drawEllipse(rect.center(), 18, 21)
                    vf = QFont(self.font())
                    vf.setPixelSize(16)
                    p.setFont(vf)
                    p.setPen(QColor("#FFF9DB"))
                    p.drawText(rect, "?", QTextOption(Qt.AlignmentFlag.AlignCenter))
                # 悬停格子合法性高亮（非法标红）
                if self._hover_cell == (c, r) and not self.replay_mode:
                    if self.shovel_mode:
                        ok_h = (c, r) in self.sim.plants
                    elif self.sim.special_mode == "i_zombie":
                        ok_h = True
                    elif self.sim.special_mode == "vase" and (c, r) in self.sim.vases:
                        ok_h = True
                    elif self.free_chili_armed:
                        ok_h = (c, r) not in self.sim.plants
                    else:
                        ok_h = bool(self.selected_card and self.sim.can_plant_at(c, r, self.selected_card))
                    hcol = QColor("#51CF66") if ok_h else QColor("#FA5252")
                    p.setPen(QPen(hcol, 2.2, Qt.PenStyle.DashLine))
                    p.setBrush(QColor(hcol.red(), hcol.green(), hcol.blue(), 46))
                    p.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 8, 8)

        for mw in self.sim.mowers:
            if mw["used"]:
                continue
            p.save()
            p.translate(mw["x"], mw["y"])
            p.setPen(contour_pen(QColor("#FA5252"), 1.3))
            p.setBrush(clay_brush(0, 0, 16, 12, QColor("#FA5252")))
            p.drawRoundedRect(QRectF(-15, -10, 30, 18), 6, 6)
            p.setBrush(QColor("#343A40"))
            p.drawEllipse(QPointF(-8, 10), 5, 5)
            p.drawEllipse(QPointF(8, 10), 5, 5)
            p.restore()

        for pl in self.sim.plants.values():
            self._paint_plant(p, pl, now)
        for z in self.sim.zombies:
            col_z = max(0, min(COLS - 1, int((z["x"] - MOWER_W) // CELL_W)))
            if not self.sim.is_cell_foggy(col_z, z["lane"]):
                self._paint_zombie(p, z, now, bool(budget["hit_flash"]))
        for b in self.sim.bullets:
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.setBrush(QColor(b["col"]))
            br = 7.5 if b.get("lob") else 6.0
            p.drawEllipse(QPointF(b["x"], b["y"]), br, br)

        # 浓雾遮罩（未照明的右侧列覆盖半透明浓雾）
        if sc["fog_cols"] > 0:
            p.setPen(Qt.PenStyle.NoPen)
            for r in range(LANES):
                for c in range(COLS - sc["fog_cols"], COLS):
                    if self.sim.is_cell_foggy(c, r):
                        rect = QRectF(MOWER_W + c * CELL_W, HUD_H + r * CELL_H, CELL_W, CELL_H)
                        p.setBrush(QColor(210, 228, 224, 212) if not dark else QColor(34, 50, 52, 228))
                        p.drawRect(rect)

        # 阳光与 75 阳金色大阳光
        for s in self.sim.suns:
            pulse = 1.0 + 0.08 * math.sin(now * 6.0)
            p.save()
            p.translate(s["x"], s["y"])
            p.scale(pulse, pulse)
            is_g = bool(s.get("golden"))
            rad = 18.0 if is_g else 13.5
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 196, 25, 120 if is_g else 90))
            p.drawEllipse(QPointF(0, 0), rad + 7, rad + 7)
            p.setPen(contour_pen(QColor("#E67700" if is_g else "#F08C00"), 1.6))
            p.setBrush(clay_brush(0, 0, rad, rad, QColor("#FFE066" if is_g else "#FFD43B")))
            p.drawEllipse(QPointF(0, 0), rad, rad)
            if is_g:
                gf = QFont(self.font())
                gf.setPixelSize(10)
                gf.setWeight(QFont.Weight.Black)
                p.setFont(gf)
                p.setPen(QColor("#8C4A00"))
                p.drawText(QRectF(-16, -8, 32, 16), "75", QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        # 特效与彩带
        for f in self.fx:
            alpha = max(0.0, min(1.0, f["life"] / max(0.05, f.get("max_l", 0.5))))
            p.save()
            p.setOpacity(alpha)
            if f["type"] == "lane_fire":
                y0 = f["y"] - CELL_H * 0.42
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 87, 34, 195))
                p.drawRoundedRect(QRectF(MOWER_W, y0, self.W - MOWER_W, CELL_H * 0.84), 12, 12)
            elif f["type"] == "bolt":
                p.setPen(QPen(QColor(f["col"]), 3.2))
                pts = f["pts"]
                for i in range(len(pts) - 1):
                    p.drawLine(QPointF(*pts[i]), QPointF(*pts[i + 1]))
            elif f["type"] == "ring":
                p.setPen(QPen(QColor(f["col"]), 2.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(f["x"], f["y"]), f["r"], f["r"])
            elif f["type"] in ("text", "dmg"):
                tf = QFont(self.font())
                tf.setPixelSize(16 if f.get("big") else (11 if f["type"] == "dmg" else 13))
                tf.setWeight(QFont.Weight.Black)
                p.setFont(tf)
                r = QRectF(f["x"] - 125, f["y"] - 12, 250, 24)
                p.setPen(QColor(OUTLINE))
                p.drawText(r.translated(0, 1.1), f["t"], QTextOption(Qt.AlignmentFlag.AlignCenter))
                p.setPen(QColor(f["col"]))
                p.drawText(r, f["t"], QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        for cf in self._confetti:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(cf["col"]))
            p.drawRoundedRect(QRectF(cf["x"], cf["y"], cf["sz"], cf["sz"] * 0.6), 1.5, 1.5)

        if self._surge_flash_t > 0.0:
            p.setPen(QPen(QColor(250, 82, 82, int(130 + 80 * math.sin(now * 10.0))), 5.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(3, HUD_H + 3, self.W - 6, self.H - HUD_H - 6), 14, 14)

        if self._streak_banner is not None:
            cnt, rem = self._streak_banner
            p.save()
            p.setOpacity(min(1.0, rem * 1.5))
            p.setPen(QPen(QColor("#FFD43B"), 1.6))
            p.setBrush(QColor(224, 49, 49, 215))
            p.drawRoundedRect(QRectF(self.W - 122, HUD_H + 8, 110, 26), 13, 13)
            sf = QFont(self.font())
            sf.setPixelSize(12)
            sf.setWeight(QFont.Weight.Black)
            p.setFont(sf)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(self.W - 122, HUD_H + 8, 110, 26), f"🔥 ×{cnt} 连杀!", QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        if (not self.replay_mode) and (self.paused or self.sim.game_over or self.sim.victory):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(14, 18, 30, 165))
            p.drawRoundedRect(QRectF(0, HUD_H, self.W, self.H - HUD_H), 14, 14)
            bf = QFont(self.font())
            bf.setPixelSize(24)
            bf.setWeight(QFont.Weight.Black)
            p.setFont(bf)
            p.setPen(QColor("#FFD43B" if self.sim.victory else "#FFFFFF"))
            if self.sim.victory:
                title = "😈 进攻破阵成功!" if self.sim.special_mode == "i_zombie" else "🌻🏆 草坪守卫大胜利!"
                sub = f"得分 {self.sim.score:,} · 击退 {self.sim.kills} 只捣蛋怪"
            elif self.sim.game_over:
                title = "🛡️ 防线固若金汤!" if self.sim.special_mode == "i_zombie" else "😱 捣蛋怪冲进小窝啦!"
                sub = f"守至第 {self.sim.wave} 波 · 最终得分 {self.sim.score:,}"
            else:
                title = "⏸ 已暂停布阵"
                sub = "按空格或点击「继续」恢复守卫"
            p.drawText(QRectF(0, self.H * 0.38, self.W, 38), title, QTextOption(Qt.AlignmentFlag.AlignCenter))
            bf.setPixelSize(14)
            p.setFont(bf)
            p.setPen(QColor("#F8F9FA"))
            p.drawText(QRectF(0, self.H * 0.50, self.W, 28), sub, QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class PetPvZDialog(Dialog):
    """《🌻 萌宠大战捣蛋怪 3.0》全功能策略塔防窗口。"""

    def __init__(self, win, *, defense_layout: dict | None = None, challenge_seed: str = "",
                 challenge_cfg: dict | None = None) -> None:
        super().__init__(win, "萌宠大战捣蛋怪 3.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self._settled = False
        self._challenge: dict | None = None
        self._deck: list[str] = list(CFG.PVZ_DEFAULT_DECK)
        self._defense_layout: dict | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(5)
        top.addWidget(label("🌻 萌宠大战捣蛋怪 3.0", "dialogTitle"))
        top.addStretch(1)
        self.scene_btns: dict[str, QPushButton] = {}
        for sc in CFG.PVZ_SCENES:
            b = QPushButton(f"{sc['ico']}{sc['name'][:2]}", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(sc["id"] == "day")
            b.clicked.connect(lambda _=False, sid=sc["id"]: self._switch_scene(sid))
            top.addWidget(b)
            self.scene_btns[sc["id"]] = b
        self.vfx_btn = QPushButton("", self)
        self.vfx_btn.setObjectName("tab")
        self.vfx_btn.clicked.connect(self._cycle_vfx)
        top.addWidget(self.vfx_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        top.addWidget(self.mute_btn)
        lay.addLayout(top)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        diff_lay, self.diff_btns = make_diff_buttons(self, self._switch_diff, "normal")
        mode_row.addLayout(diff_lay)
        self.daily_btn = make_daily_btn(self, self._toggle_daily, False)
        mode_row.addWidget(self.daily_btn)
        self.daily_ch_btn = button("📅每日", "", lambda: self._start_challenge("daily"))
        self.weekly_ch_btn = button("🏆周赛", "", lambda: self._start_challenge("weekly"))
        mode_row.addWidget(self.daily_ch_btn)
        mode_row.addWidget(self.weekly_ch_btn)
        mode_row.addWidget(button("🏭传送带", "", lambda: self._start_special("conveyor")))
        mode_row.addWidget(button("🏺砸罐", "", lambda: self._start_special("vase")))
        mode_row.addWidget(button("🃏选卡", "", self._open_deck))
        mode_row.addStretch(1)
        lay.addLayout(mode_row)

        self.preview_lab = label("", "faint", wrap=True)
        lay.addWidget(self.preview_lab)

        self.stage = _PvZStage(self, win=win)
        self.stage.state_changed.connect(self._sync_ui)
        self.stage.finished.connect(self._on_finish)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        # 卡槽（最多 8 张动态切换：普通选卡 / 传送带 / 砸罐子手牌 / 我是捣蛋怪进攻商店）
        self.dock = QHBoxLayout()
        self.dock.setSpacing(4)
        self.slot_btns: list[_CooldownCardBtn] = []
        card_qss = (
            "QPushButton { padding: 3px 2px; border-radius: 10px; font-size: 10px; font-weight: 600; }"
            "QPushButton:checked { border: 2px solid #40C057; }"
        )
        for i in range(8):
            b = _CooldownCardBtn("", self)
            b.setCheckable(True)
            b.setFixedHeight(44)
            b.setStyleSheet(card_qss)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self._click_slot(idx))
            self.dock.addWidget(b, 1)
            self.slot_btns.append(b)
        self.chili_free_btn = QPushButton("🌶️救场\n免费×1", self)
        self.chili_free_btn.setCheckable(True)
        self.chili_free_btn.setFixedHeight(44)
        self.chili_free_btn.setMinimumWidth(64)
        self.chili_free_btn.setStyleSheet(card_qss)
        self.chili_free_btn.clicked.connect(self._toggle_free_chili)
        self.chili_free_btn.setVisible(False)
        self.dock.addWidget(self.chili_free_btn)
        self.shovel_btn = QPushButton("🧹 铲子\n[X]", self)
        self.shovel_btn.setCheckable(True)
        self.shovel_btn.setFixedHeight(44)
        self.shovel_btn.setMinimumWidth(62)
        self.shovel_btn.setStyleSheet(card_qss)
        self.shovel_btn.clicked.connect(self._toggle_shovel)
        self.dock.addWidget(self.shovel_btn)
        lay.addLayout(self.dock)

        self.info_lab = label("双发柴犬种在豌豆小猫上差价进化 · Shift+点击连种 · 75阳金色大阳光手动点击！", "faint", wrap=True)
        lay.addWidget(self.info_lab)

        foot1 = QHBoxLayout()
        foot1.setSpacing(5)
        self.spd_btn = button("⏩1×", "", self.stage.toggle_speed)
        self.pause_btn = button("⏸暂停", "", self.stage.toggle_pause)
        self.endless_btn = button("♾续无尽", "primary", self._go_endless)
        self.endless_btn.setVisible(False)
        self.resume_btn = button("▶续玩", "primary", self._resume_endless)
        foot1.addWidget(self.spd_btn)
        foot1.addWidget(self.pause_btn)
        foot1.addWidget(self.endless_btn)
        foot1.addWidget(self.resume_btn)
        foot1.addWidget(button("🔄闯关", "", lambda: self._restart(False)))
        foot1.addWidget(button("♾无尽", "", lambda: self._restart(True)))
        foot1.addStretch(1)
        lay.addLayout(foot1)

        foot2 = QHBoxLayout()
        foot2.setSpacing(5)
        foot2.addWidget(button("👾图鉴", "", self._open_codex))
        foot2.addWidget(button("🏅成就", "", self._open_ach))
        foot2.addWidget(button("😈捣蛋", "", self._open_i_zombie))
        foot2.addWidget(button("📊3.0榜", "", self._open_lb))
        foot2.addWidget(button("📤晒卡", "", self._share))
        foot2.addStretch(1)
        foot2.addWidget(button("关闭", "primary", self.accept))
        lay.addLayout(foot2)

        self._sync_vfx()
        self._arcade_tools = install_arcade_window_tools(self, self.stage, win, top)
        if isinstance(defense_layout, dict):
            self._start_i_zombie(defense_layout)
        elif challenge_seed:
            cfg = challenge_cfg if isinstance(challenge_cfg, dict) else {}
            self.stage.reset(
                endless=bool(cfg.get("endless", False)),
                diff=str(cfg.get("diff") or "normal"),
                daily_mode=bool(cfg.get("daily_mode", False)),
                scene=str(cfg.get("scene") or "day"),
                special_mode=str(cfg.get("special_mode") or ""),
                deck=list(cfg.get("deck") or ()) or self._deck,
                mutators=list(cfg.get("mutators") or ()),
                defense_layout=cfg.get("defense_layout") if isinstance(cfg.get("defense_layout"), dict) else None,
                seed_override=str(challenge_seed),
            )
            self.info_lab.setText("🔥 已载入好友同种挑战，快看看谁守得更好！")
        self._sync_ui()

    def boss_pause(self) -> None:
        self.stage.pause_if_running()

    def _sync_vfx(self) -> None:
        lv = get_vfx_level(self.win)
        self.vfx_btn.setText({"full": "✨完整", "simple": "✨简洁", "off": "✨关"}[lv])

    def _cycle_vfx(self) -> None:
        order = [k for k, _ in VFX_LEVELS]
        nxt = order[(order.index(get_vfx_level(self.win)) + 1) % len(order)]
        set_vfx_level(self.win, nxt)
        self._sync_vfx()

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if Qt.Key.Key_1 <= k <= Qt.Key.Key_8:
            self._click_slot(int(k - Qt.Key.Key_1))
            return
        if k == Qt.Key.Key_Space:
            self.stage.toggle_pause()
            return
        if k in (Qt.Key.Key_X, Qt.Key.Key_S):
            self._toggle_shovel()
            return
        super().keyPressEvent(e)

    def _active_slot_items(self) -> list[str]:
        sim = self.stage.sim
        if sim.special_mode == "i_zombie":
            return ["normal", "bucket", "vaulter", "balloon", "shield_door", "digger", "football", "kangaroo"]
        if sim.special_mode == "conveyor":
            return list(sim.conveyor_queue[:8])
        if sim.special_mode == "vase":
            return list(sim.vase_hand[:8])
        return list(sim.deck[:8])

    def _click_slot(self, idx: int) -> None:
        items = self._active_slot_items()
        if idx >= len(items):
            return
        key = items[idx]
        if self.stage.sim.special_mode == "i_zombie":
            self.stage.selected_atk_zombie = key
        else:
            self.stage.shovel_mode = False
            self.stage.free_chili_armed = False
            self.stage.selected_card = key
        play_game_sfx(self.win, "click", 0.5)
        self._sync_ui()

    def _toggle_free_chili(self) -> None:
        self.stage.free_chili_armed = not self.stage.free_chili_armed
        if self.stage.free_chili_armed:
            self.stage.shovel_mode = False
        self._sync_ui()

    def _toggle_shovel(self) -> None:
        self.stage.shovel_mode = not self.stage.shovel_mode
        if self.stage.shovel_mode:
            self.stage.free_chili_armed = False
        self._sync_ui()

    def _switch_scene(self, sid: str) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._defense_layout = None
        for k, b in self.scene_btns.items():
            b.setChecked(k == sid)
        self.stage.reset(endless=self.stage.endless, diff=self.stage.diff, daily_mode=self.stage.daily_mode, scene=sid, deck=self._deck)

    def _switch_diff(self, diff: str) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.stage.reset(endless=self.stage.endless, diff=diff, daily_mode=self.stage.daily_mode, scene=self.stage.scene, deck=self._deck)

    def _toggle_daily(self, on: bool) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.stage.reset(endless=self.stage.endless, diff=self.stage.diff, daily_mode=on, scene=self.stage.scene, deck=self._deck)

    def _start_special(self, mode_key: str) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._defense_layout = None
        self.stage.reset(endless=False, diff=self.stage.diff, scene=self.stage.scene, special_mode=mode_key, deck=self._deck)

    def _start_challenge(self, kind: str) -> None:
        self._settle_if_needed()
        self._settled = False
        ch = CFG.daily_pvz_challenge() if kind == "daily" else CFG.weekly_pvz_challenge()
        self._challenge = ch
        self._defense_layout = None
        for k, b in self.scene_btns.items():
            b.setChecked(k == ch["scene"])
        for k, b in self.diff_btns.items():
            b.setChecked(k == ch["diff"])
        self.daily_btn.setChecked(True)
        self.stage.reset(
            endless=False, diff=ch["diff"], daily_mode=True, scene=ch["scene"],
            deck=self._deck, mutators=ch["mutators"], seed_override=ch["seed"], mode=kind,
        )

    def _open_deck(self) -> None:
        self.stage.pause_if_running()
        sim = self.stage.sim
        max_slots = 5 if "five_cards" in sim._mut_set else int(CFG.PVZ_DIFF_CFG[sim.diff]["slots"])
        banned = {"bomb", "chili"} if "no_bomb" in sim._mut_set else set()
        dlg = DeckSelectDialog(self, sim.scene, max_slots, self._deck, banned=banned)
        if dlg.exec() and dlg.selected:
            self._deck = list(dlg.selected)
            self._restart(sim.endless)

    def _open_codex(self) -> None:
        seen = set(getattr(self.g, "pvz_monsters", set())) | set(self.stage.sim.monsters_seen)
        PvZMonsterCodexDialog(self, seen).exec()

    def _open_ach(self) -> None:
        PvZAchievementsDialog(self, self.g).exec()

    def _open_lb(self) -> None:
        PvZLeaderboardDialog(self, self.win, defense_layout=self._defense_layout).exec()

    def _open_i_zombie(self) -> None:
        self.stage.pause_if_running()
        dlg = PvZDefenseEditorDialog(self, win=self.win)
        if dlg.exec() and dlg.attack_layout is not None:
            self._start_i_zombie(dlg.attack_layout)

    def _start_i_zombie(self, layout: dict) -> None:
        ok, _e, norm = CFG.validate_pvz_defense(layout)
        if not ok or norm is None:
            return
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._defense_layout = norm
        self.stage.reset(endless=False, diff="normal", scene=norm["scene"], special_mode="i_zombie", defense_layout=norm)
        self.info_lab.setText(f"😈 进攻阵型「{norm['name']}」：选择下方捣蛋怪并点击草坪行投放，冲破最左端即获胜！")

    def _resume_endless(self) -> None:
        sv = getattr(self.g, "pvz_save", None)
        if sv:
            self._settled = False
            self.stage.load_endless_state(sv)

    def _go_endless(self) -> None:
        self._settle_if_needed()
        self._settled = False
        self.stage.continue_endless()

    def _restart(self, endless: bool) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._defense_layout = None
        if endless and hasattr(self.g, "pvz_save"):
            self.g.pvz_save = None
        self.stage.reset(endless=endless, diff=self.stage.diff, daily_mode=self.stage.daily_mode, scene=self.stage.scene, deck=self._deck)

    def _sync_ui(self) -> None:
        st = self.stage
        sim = st.sim
        self.spd_btn.setText(f"⏩{st.speed_mul}×")
        self.pause_btn.setText("▶继续" if st.paused else "⏸暂停")
        self.endless_btn.setVisible(st.victory and not st.endless and not sim.special_mode and self._challenge is None)
        self.resume_btn.setVisible(bool(getattr(self.g, "pvz_save", None)) and not st.endless)
        self.shovel_btn.setChecked(st.shovel_mode)
        self.shovel_btn.setVisible(sim.special_mode != "i_zombie")
        self.chili_free_btn.setVisible(sim.free_chili_left > 0)
        self.chili_free_btn.setChecked(st.free_chili_armed)

        # 预告与词条条
        parts = []
        if sim.special_mode == "i_zombie":
            parts.append(f"😈 我是捣蛋怪模式 · 剩余 {sim.attacker_coins} 捣蛋币 · 点击底部兵种再点草坪行投放")
        elif sim.special_mode == "vase":
            parts.append(f"🏺 砸罐子关：点击右侧陶罐（剩 {len(sim.vases)} 个），砸出免费单位或怪物，全部清空即胜")
        else:
            nxt = sim.next_wave_summary()
            if nxt["kinds"]:
                k_icos = "".join(CFG.PVZ_ZOMBIE_BY_ID[k]["ico"] for k in nxt["kinds"] if k in CFG.PVZ_ZOMBIE_BY_ID)
                l_txt = ",".join(str(l + 1) for l in nxt["lanes"])
                parts.append(f"🔭 第{nxt['wave']}波预告：{k_icos}（{l_txt}路）")
        if sim.mutators:
            parts.append("📜 " + "·".join(f"{CFG.PVZ_MUTATOR_BY_ID[m].ico}{CFG.PVZ_MUTATOR_BY_ID[m].name}" for m in sim.mutators if m in CFG.PVZ_MUTATOR_BY_ID))
        if sim.roguelike_cards:
            parts.append(f"🃏 强化×{len(sim.roguelike_cards)}")
        self.preview_lab.setText("  |  ".join(parts))

        items = self._active_slot_items()
        for idx, b in enumerate(self.slot_btns):
            if idx >= len(items):
                b.setVisible(False)
                continue
            b.setVisible(True)
            k = items[idx]
            if sim.special_mode == "i_zombie":
                sp = CFG.PVZ_ZOMBIE_BY_ID[k]
                cost = int(sp["atk_cost"])
                b.setText(f"{sp['ico']}{sp['name'][:3]}\n😈{cost}")
                b.set_cd_frac(0.0)
                b.setEnabled(sim.attacker_coins >= cost)
                b.setChecked(st.selected_atk_zombie == k)
            else:
                pl = CFG.PVZ_BY_ID[k]
                cost = sim.plant_cost(k)
                cd = sim.card_cds.get(k, 0.0)
                full_cd = max(0.1, sim.plant_cd(k))
                if cd > 0.1 and sim.special_mode not in ("conveyor", "vase"):
                    b.setText(f"{pl['ico']}{pl['name'][:3]}\n⏳{cd:.1f}s")
                    b.set_cd_frac(cd / full_cd)
                    b.setEnabled(False)
                else:
                    b.setText(f"{pl['ico']}{pl['name'][:3]}\n" + ("免费" if cost == 0 else f"☀️{cost}"))
                    b.set_cd_frac(0.0)
                    b.setEnabled(sim.sun >= cost)
                b.setChecked(not st.shovel_mode and not st.free_chili_armed and st.selected_card == k)

    def _on_finish(self, win_flag: bool, score: int, waves: int) -> None:
        if not win_flag and hasattr(self.g, "pvz_save"):
            self.g.pvz_save = None
        self._settle_if_needed(score, waves, won=win_flag)
        self._sync_ui()

    def _settle_if_needed(self, score: int | None = None, waves: int | None = None, won: bool = False) -> None:
        sim = self.stage.sim
        if hasattr(self.g, "pvz_monsters"):
            self.g.pvz_monsters.update(sim.monsters_seen)
        sc = self.stage.score if score is None else score
        wv = self.stage.wave if waves is None else waves
        if self._settled or (sc <= 0 and sim.special_mode != "i_zombie"):
            return
        self._settled = True
        mul = CFG.PVZ_DIFF_CFG[sim.diff]["mul"]
        gain, ups = self.g.record_pvz_score(sc, wv, diff_mul=mul)
        first = self.g.claim_daily_game_bonus()
        if self._challenge and (won or sim.victory):
            self.g.pvz_challenges_done = int(getattr(self.g, "pvz_challenges_done", 0) or 0) + 1
        if (won or sim.victory) and sim.diff == "nightmare" and not sim.special_mode and hasattr(self.g, "pvz_nm_scenes"):
            self.g.pvz_nm_scenes.add(sim.scene)
        if sim.special_mode == "i_zombie" and not (won or sim.victory):
            self.g.pvz_defends_won = int(getattr(self.g, "pvz_defends_won", 0) or 0) + 1

        new_a, accs = evaluate_pvz_achievements(
            sim, won=won, prev_achievements=getattr(self.g, "pvz_achievements", set()),
            nm_scenes_cleared=getattr(self.g, "pvz_nm_scenes", set()),
            challenges_done=int(getattr(self.g, "pvz_challenges_done", 0) or 0),
            defends_won=int(getattr(self.g, "pvz_defends_won", 0) or 0),
        )
        if hasattr(self.g, "pvz_achievements"):
            self.g.pvz_achievements.update(new_a)
        got_accs = [n for a in accs if (n := self.g.unlock_arcade_acc(a))]

        board_key = ""
        if self._challenge:
            board_key = self._challenge["board_key"]
        elif self._defense_layout is not None:
            board_key = self._defense_layout["id"]
        elif sim.endless:
            board_key = "endless"
        if board_key and hasattr(self.win, "submit_arcade_score"):
            rep_blob = export_replay(sim, meta={"wave": wv, "scene": sim.scene}).encode_compact()
            det = ("😈攻破" if (won or sim.victory) else "🛡️未破") if sim.special_mode == "i_zombie" else f"{CFG.PVZ_SCENE_BY_ID[sim.scene]['ico']}第{wv}波"
            self.win.submit_arcade_score(
                "pvz", board_key, sc, detail=det, replay_blob=rep_blob,
                meta={"wave": wv, "scene": sim.scene, "attacker_won": bool(won or sim.victory)},
                verified="verified",
            )

        extra = (" · 🌟首胜+30!" if first else "") + (f" · 🏅新成就×{len(new_a)}" if new_a else "") + (f" · 🎁{'/'.join(got_accs)}" if got_accs else "")
        self.info_lab.setText(f"🎉 结算：{sc:,} 分（第 {wv} 波），+{gain} 经验！" + extra)
        if ups > 0 and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()

    def _share(self) -> None:
        sim = self.stage.sim
        sc = max(self.stage.score, self.g.pvz_best) if sim.tick == 0 else self.stage.score
        wv = self.stage.wave if sim.tick > 0 else max(self.stage.wave, self.g.pvz_waves)
        rep_blob = export_replay(sim, meta={"wave": wv}).encode_compact() if sim.tick > 0 else ""
        detail = f"{CFG.PVZ_SCENE_BY_ID[sim.scene]['ico']}{DIFF_BY_ID[sim.diff][3]} · 第{wv}波"
        if hasattr(self.win, "share_game_score"):
            try:
                ok = self.win.share_game_score("pvz", sc, detail, replay_blob=rep_blob, seed=sim.seed_str, mode_cfg=dict(sim.cfg))
            except TypeError:
                ok = self.win.share_game_score("pvz", sc, detail)
            if ok:
                self.info_lab.setText("📤 「萌宠大战捣蛋怪 3.0」回放挑战卡已发送到当前聊天！")

    def _save_endless(self) -> None:
        snap = self.stage.sim.export_endless_state()
        if snap is not None and hasattr(self.g, "pvz_save"):
            self.g.pvz_save = snap

    def closeEvent(self, e) -> None:
        self._save_endless()
        self.stage.stop()
        self._settle_if_needed()
        super().closeEvent(e)

    def accept(self) -> None:
        self._save_endless()
        self.stage.stop()
        self._settle_if_needed()
        super().accept()

    def reject(self) -> None:
        self._save_endless()
        self.stage.stop()
        self._settle_if_needed()
        super().reject()
