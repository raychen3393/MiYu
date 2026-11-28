"""
《🥕 萌宠保卫战 3.0》纯 QPainter 2.5D 黏土渲染与主窗口（UI 层只读取 TDSim 状态与事件流）。
特性：
  · 固定步长 FixedTickRunner(30Hz) 驱动 TDSim，1×/2× 倍速仅调节每帧 tick 数
  · 暂停 / 窗口隐藏 / 关闭时彻底停掉 QTimer，零后台 CPU 占用
  · 建造悬停实时预览发光羁绊连线 + 有效/非法格反馈（蜂蜜熊高亮路径格、草地塔高亮草地）
  · 爽感反馈（遵循 arcade_common.vfx 特效强度与微震设置）：
      伤害飘字与暴击放大、受击闪白、连杀角标、Boss 击杀 0.5s 慢动作+彩带、金币飞向计数动画、熔岩火圈
  · 完整 2.0 API 向后兼容（属性委托至 sim），无缝对接 arcade.py、window/games.py 与 test_v30.py
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QTextOption
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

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
from ..fun import ACC_BY_ID, OUTLINE, PetGrowth, TypingPet
from ..pet3d import clay_brush, contour_pen
from ..sound import play_game_sfx
from ..theme import is_dark
from ..ui import button, label
from . import td_config as CFG
from .td_dialogs import (
    BranchChoiceDialog,
    MonsterCodexDialog,
    RoguelikeCardDialog,
    SynergyCodexDialog,
    TDAchievementsDialog,
    TDLeaderboardDialog,
    TDMapEditorDialog,
)
from .td_sim import TDSim, evaluate_td_achievements

TILE = CFG.TILE
COLS, ROWS = CFG.COLS, CFG.ROWS
HUD_H = CFG.HUD_H


class _TDStage(QWidget):
    """《🥕 萌宠保卫战 3.0》2.5D 路径塔防核心画布（逻辑完全委托给 TDSim）。"""
    state_changed = Signal()
    finished = Signal(bool, int, int)       # (是否通关, 分数, 完成波次)

    W = COLS * TILE
    H = HUD_H + ROWS * TILE

    def __init__(self, parent, growth: PetGrowth | None, species: str, win=None, *, replay_mode: bool = False) -> None:
        super().__init__(parent)
        self.growth = growth if growth is not None else PetGrowth()
        self.species = species
        self.win = win
        self.replay_mode = bool(replay_mode)
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(not self.replay_mode)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.pet = TypingPet(None)
        self.pet.bare = True
        self.pet.centered = True
        self.pet.visitor = True
        self.pet.growth = self.growth
        self.pet.set_species(species)
        self.pet.resize(TypingPet.W, TypingPet.H)

        self.armed_tower: str | None = "cat"
        self.selected_tile: tuple[int, int] | None = None
        self.speed_mul = 1
        self.paused = False
        self._hover_tile: tuple[int, int] | None = None
        self._pet_hurt_t = 0.0
        self._slowmo_t = 0.0
        self._shake_t = 0.0
        self._shake_amp = 0.0
        self._streak_banner: tuple[int, float] | None = None  # (count, remaining_s)
        self._vfx_rng = random.Random()  # 纯视觉特效独立 RNG，不碰模拟核心

        self.fx: list[dict] = []
        self._coins: list[dict] = []     # 金币飞向 HUD 动画
        self._confetti: list[dict] = []  # Boss 击杀彩带粒子

        self._runner = FixedTickRunner(tick_rate=CFG.TICK_RATE)
        self.sim = TDSim(seed_str="init", map_idx=0, diff="normal", endless=False)
        self._finish_emitted = False

        self._last_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._step)
        if not self.replay_mode:
            self.load_map(0, endless=False)

    # ---- 2.0 兼容属性委托（确保外部读写 st.gold / st.towers / st.wave 等零破坏）
    @property
    def map_idx(self) -> int:
        return self.sim.map_idx

    @property
    def diff(self) -> str:
        return self.sim.diff

    @property
    def daily_mode(self) -> bool:
        return self.sim.daily_mode

    @property
    def endless(self) -> bool:
        return self.sim.endless

    @property
    def running(self) -> bool:
        return self.sim.running

    @running.setter
    def running(self, v: bool) -> None:
        self.sim.running = bool(v)

    @property
    def game_over(self) -> bool:
        return self.sim.game_over

    @game_over.setter
    def game_over(self, v: bool) -> None:
        self.sim.game_over = bool(v)

    @property
    def victory(self) -> bool:
        return self.sim.victory

    @victory.setter
    def victory(self, v: bool) -> None:
        self.sim.victory = bool(v)

    @property
    def gold(self) -> int:
        return self.sim.gold

    @gold.setter
    def gold(self, v: int) -> None:
        self.sim.gold = int(v)

    @property
    def hearts(self) -> int:
        return self.sim.hearts

    @property
    def max_hearts(self) -> int:
        return self.sim.max_hearts

    @property
    def score(self) -> int:
        return self.sim.score

    @score.setter
    def score(self, v: int) -> None:
        self.sim.score = int(v)

    @property
    def wave(self) -> int:
        return self.sim.wave

    @wave.setter
    def wave(self, v: int) -> None:
        self.sim.wave = int(v)

    @property
    def max_waves(self) -> int:
        return self.sim.max_waves

    @property
    def kills(self) -> int:
        return self.sim.kills

    @property
    def cleared_obs(self) -> int:
        return self.sim.cleared_obs

    @property
    def path_pts(self):
        return self.sim.path_pts

    @property
    def path_tiles(self):
        return self.sim.path_tiles

    @property
    def towers(self):
        return self.sim.towers

    @property
    def synergy_links(self):
        return self.sim.synergy_links

    @property
    def obstacles(self):
        return self.sim.obstacles

    @property
    def enemies(self):
        return self.sim.enemies

    @property
    def bullets(self):
        return self.sim.bullets

    @property
    def freeze_cd(self) -> float:
        return self.sim.freeze_cd

    @property
    def freeze_left(self) -> float:
        return self.sim.freeze_left

    @property
    def rage_cd(self) -> float:
        return self.sim.rage_cd

    @property
    def rage_left(self) -> float:
        return self.sim.rage_left

    # ---- 加载 / 重置 / 存档
    def _make_seed(self, idx: int, diff: str, daily_mode: bool) -> str:
        if daily_mode:
            return f"daily:{daily_seed_int(f'td:{idx}:{diff}')}"
        return f"free:{time.time_ns()}:{self._vfx_rng.randrange(1 << 32)}"

    def load_map(self, idx: int, endless: bool = False, diff: str | None = None,
                 daily_mode: bool | None = None, *,
                 mutators: tuple[str, ...] | list[str] = (),
                 mode: str | None = None,
                 seed_override: str | None = None,
                 custom_map: dict | None = None) -> None:
        m_idx = idx % len(CFG.TD_MAPS)
        d = diff if (diff is not None and diff in CFG.TD_DIFF_CFG) else self.sim.diff
        dm = bool(daily_mode) if daily_mode is not None else self.sim.daily_mode
        seed = seed_override or self._make_seed(m_idx, d, dm)
        self.sim = TDSim(
            seed_str=seed, map_idx=m_idx, diff=d, endless=endless,
            daily_mode=dm, mutators=list(mutators or ()), mode=mode,
            custom_map=custom_map,
        )
        self._runner.reset()
        self.fx.clear()
        self._coins.clear()
        self._confetti.clear()
        self.selected_tile = None
        if self.armed_tower and self.sim.is_tower_banned(self.armed_tower):
            self.armed_tower = next((t["id"] for t in CFG.TD_TOWERS if not self.sim.is_tower_banned(t["id"])), "penguin")
        self._pet_hurt_t = 0.0
        self._slowmo_t = 0.0
        self._shake_t = 0.0
        self._streak_banner = None
        self._finish_emitted = False
        self.paused = False
        self._last_t = time.monotonic()
        if not self.replay_mode:
            self._timer.start()
        self.state_changed.emit()
        self.update()

    def attach_sim(self, sim: TDSim) -> None:
        """回放模式挂载外部确定性 TDSim。"""
        self.sim = sim
        self.fx.clear()
        self._coins.clear()
        self._confetti.clear()
        self.selected_tile = None
        self._pet_hurt_t = 0.0
        self._slowmo_t = 0.0
        self._shake_t = 0.0
        self._streak_banner = None
        self._finish_emitted = True
        self.update()

    def step_replay_fx(self, raw_dt: float) -> None:
        """回放模式消费模拟事件并推进纯视觉粒子。"""
        self._drain_sim_events(silent_sfx=True)
        self._advance_fx(raw_dt)
        self.update()

    def export_endless_state(self) -> dict | None:
        return self.sim.export_endless_state()

    def load_endless_state(self, st: dict) -> bool:
        if not isinstance(st, dict) or not st.get("wave"):
            return False
        m_idx = int(st.get("map_idx", 0)) % len(CFG.TD_MAPS)
        d = st.get("diff") if st.get("diff") in CFG.TD_DIFF_CFG else "normal"
        dm = bool(st.get("daily_mode", False))
        seed = str(st.get("seed") or self._make_seed(m_idx, d, dm))
        self.sim = TDSim(seed_str=seed, map_idx=m_idx, diff=d, endless=True, daily_mode=dm)
        ok = self.sim.load_endless_state(st)
        if not ok:
            return False
        self._runner.reset()
        self.fx.clear()
        self._coins.clear()
        self._confetti.clear()
        self._finish_emitted = False
        self.paused = False
        self._drain_sim_events()
        self._last_t = time.monotonic()
        self._timer.start()
        self.state_changed.emit()
        self.update()
        return True

    # ---- 低功耗定时器控制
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
        if self.sim.running and not self.paused and not self.sim.game_over and not self.sim.victory:
            self._last_t = time.monotonic()
            self._timer.start()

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

    # ---- 操作接口
    def cast_freeze(self) -> bool:
        if self.paused:
            return False
        ok = self.sim.cast_freeze()
        self._drain_sim_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def cast_rage(self) -> bool:
        if self.paused:
            return False
        ok = self.sim.cast_rage()
        self._drain_sim_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def continue_endless(self) -> None:
        if self.sim.continue_endless():
            self._finish_emitted = False
            self._last_t = time.monotonic()
            self._timer.start()
            self.state_changed.emit()
            self.update()

    def unfreeze_tower(self, tile: tuple[int, int]) -> bool:
        ok = self.sim.unfreeze_tower(tile)
        self._drain_sim_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def build_at(self, tile: tuple[int, int], tid: str) -> bool:
        ok = self.sim.build_at(tile, tid)
        self._drain_sim_events()
        if ok:
            self.selected_tile = tile
            self._sync_synergies_to_growth()
            self.state_changed.emit()
            self.update()
        return ok

    def upgrade_selected(self, branch: str | None = None) -> bool:
        if self.selected_tile is None or self.selected_tile not in self.sim.towers:
            return False
        tw = self.sim.towers[self.selected_tile]
        if tw["lv"] >= 3:
            return False
        br = branch or "a"
        if tw["lv"] == 2 and branch is None:
            cost = self.sim.upgrade_cost(tw)
            if self.sim.gold < cost:
                play_game_sfx(self.win, "hurt", 0.5)
                return False
            was_paused = self.paused
            if not was_paused:
                self._timer.stop()
            dlg = BranchChoiceDialog(self, tw["id"], cost)
            res = dlg.exec()
            if not was_paused and self.sim.running and not self.sim.game_over and not self.sim.victory:
                self._last_t = time.monotonic()
                self._timer.start()
            if not res or dlg.choice not in ("a", "b"):
                return False
            br = dlg.choice
        ok = self.sim.upgrade_at(self.selected_tile, br)
        self._drain_sim_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def sell_selected(self) -> bool:
        if self.selected_tile is None or self.selected_tile not in self.sim.towers:
            return False
        ok = self.sim.sell_at(self.selected_tile)
        self._drain_sim_events()
        if ok:
            self.selected_tile = None
            self.state_changed.emit()
            self.update()
        return ok

    def refill_selected(self) -> bool:
        if self.selected_tile is None or self.selected_tile not in self.sim.towers:
            return False
        ok = self.sim.refill_at(self.selected_tile)
        self._drain_sim_events()
        if ok:
            self.state_changed.emit()
            self.update()
        return ok

    def _sync_synergies_to_growth(self) -> None:
        if self.growth is not None and hasattr(self.growth, "td_synergies"):
            self.growth.td_synergies.update(self.sim.synergies_activated)

    # ---- 鼠标与键盘交互
    def _tile_at(self, px: float, py: float) -> tuple[int, int] | None:
        if py < HUD_H:
            return None
        c = int(px // TILE)
        r = int((py - HUD_H) // TILE)
        if 0 <= c < COLS and 0 <= r < ROWS:
            return (c, r)
        return None

    def mouseMoveEvent(self, e) -> None:
        px, py = stage_pos(self, e)
        self._hover_tile = self._tile_at(px, py)
        self.update()

    def leaveEvent(self, _e) -> None:
        self._hover_tile = None
        self.update()

    def mousePressEvent(self, e) -> None:
        if self.replay_mode:
            return
        if e.button() != Qt.MouseButton.LeftButton or not self.sim.running or self.sim.game_over or self.sim.victory:
            return
        px, py = stage_pos(self, e)
        tile = self._tile_at(px, py)
        # 0) 优先检测点击被 Boss 冰封的炮塔 -> 破冰获得解冻怒气
        if tile is not None and tile in self.sim.towers and self.sim.towers[tile].get("frozen_t", 0.0) > 0.0:
            self.unfreeze_tower(tile)
            return
        # 0.5) 点击已用完的蜂蜜熊 -> 直接一键补充
        if tile is not None and tile in self.sim.towers:
            tw0 = self.sim.towers[tile]
            if tw0["id"] == "bear" and tw0["charges"] == 0:
                if self.sim.refill_at(tile):
                    self._drain_sim_events()
                    self.selected_tile = tile
                    self.state_changed.emit()
                    self.update()
                    return
        # 1) 检测点击敌人 -> 集火
        for en in self.sim.enemies:
            if math.hypot(px - en["x"], py - en["y"]) <= en["r"] + 10.0:
                self.sim.toggle_focus(en["eid"])
                play_game_sfx(self.win, "click", 0.65)
                self.update()
                return
        if tile is None:
            return
        # 2) 点击障碍物 -> 集火
        if tile in self.sim.obstacles:
            self.sim.toggle_focus(self.sim.obstacles[tile]["eid"])
            play_game_sfx(self.win, "click", 0.65)
            self.update()
            return
        # 3) 点击已有炮塔 -> 选中
        if tile in self.sim.towers:
            self.selected_tile = None if self.selected_tile == tile else tile
            play_game_sfx(self.win, "click", 0.6)
            self.state_changed.emit()
            self.update()
            return
        # 4) 点击合法建造格 -> 建造选中炮塔（路径格仅允许蜂蜜熊，草地仅允许草地塔）
        if self.armed_tower and self.sim.can_build_at(tile, self.armed_tower):
            if not self.build_at(tile, self.armed_tower):
                self.selected_tile = tile
                self.state_changed.emit()
        else:
            self.selected_tile = tile
            self.state_changed.emit()
        self.update()

    # ---- 模拟事件消费 -> 视觉粒子与音效
    def _drain_sim_events(self, *, silent_sfx: bool = False) -> None:
        evs = self.sim.drain_events()
        if not evs:
            return
        budget = vfx_budget(self.win)
        p_mul = float(budget["particles"])
        pending_offer: tuple[list[str], int] | None = None
        for ev in evs:
            t = ev["type"]
            if t == "sfx":
                if not silent_sfx:
                    play_game_sfx(self.win, ev["kind"], float(ev.get("vol", 0.6)))
            elif t == "pet_hurt":
                self._pet_hurt_t = 0.65
                self.pet.pose3d.impulse(-0.30)
            elif t == "shake":
                if budget["shake"]:
                    self._shake_amp = max(self._shake_amp, float(ev.get("amp", 2.5)) * 0.55)
                    self._shake_t = max(self._shake_t, float(ev.get("dur", 0.2)))
            elif t == "dmg_num":
                if budget["damage_nums"] and len(self.fx) < 95:
                    crit = bool(ev.get("crit"))
                    self.fx.append({
                        "type": "dmg",
                        "x": ev["x"] + self._vfx_rng.uniform(-7.0, 7.0),
                        "y": ev["y"],
                        "t": f"{ev['val']}!" if crit else str(ev["val"]),
                        "col": "#FFD43B" if crit else "#FFFFFF",
                        "big": crit,
                        "life": 0.65 if crit else 0.48,
                        "max_l": 0.65 if crit else 0.48,
                    })
            elif t == "coin_fly":
                if budget["coin_fly"] and len(self._coins) < 32:
                    self._coins.append({
                        "x": float(ev["x"]), "y": float(ev["y"]),
                        "sx": float(ev["x"]), "sy": float(ev["y"]),
                        "t": 0.0, "dur": 0.52,
                    })
            elif t == "kill_streak":
                if budget["level"] != "off":
                    self._streak_banner = (int(ev["count"]), 1.5)
            elif t == "boss_kill":
                if budget["slowmo"] and not self.replay_mode:
                    self._slowmo_t = 0.50
                if budget["confetti"]:
                    cols = ("#FF6B6B", "#FFD43B", "#51CF66", "#4DABF7", "#F783AC", "#9775FA")
                    n_cf = int(round(30 * p_mul))
                    for _ in range(n_cf):
                        ang = self._vfx_rng.uniform(0, 6.28)
                        spd = self._vfx_rng.uniform(55.0, 175.0)
                        self._confetti.append({
                            "x": float(ev["x"]), "y": float(ev["y"]),
                            "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd - 65.0,
                            "col": self._vfx_rng.choice(cols),
                            "sz": self._vfx_rng.uniform(3.2, 6.0),
                            "life": self._vfx_rng.uniform(0.8, 1.5),
                        })
            elif t == "synergy_on":
                if not self.replay_mode:
                    self._sync_synergies_to_growth()
            elif t == "card_offer":
                if not self.replay_mode:
                    pending_offer = (list(ev.get("cards") or []), int(ev.get("wave", self.sim.wave)))
            elif t in ("ring", "bolt", "text"):
                if budget["level"] == "off" and t in ("ring", "bolt"):
                    continue
                if len(self.fx) < 110:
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
            cards, wave = pending_offer
            was_paused = self.paused
            self._timer.stop()
            dlg = RoguelikeCardDialog(self, cards, self.sim._card_counts, wave)
            dlg.exec()
            chosen = dlg.choice if dlg.choice in self.sim.pending_cards else self.sim.pending_cards[0]
            self.sim.pick_card(chosen)
            self._drain_sim_events()
            self.state_changed.emit()
            if not was_paused and self.sim.running and not self.sim.game_over and not self.sim.victory:
                self._last_t = time.monotonic()
                self._timer.start()

    def _advance_fx(self, raw_dt: float) -> None:
        now = time.monotonic()
        self.pet.pose3d.step(now, sleeping=False)
        self._pet_hurt_t = max(0.0, self._pet_hurt_t - raw_dt)
        if self._shake_t > 0.0:
            self._shake_t = max(0.0, self._shake_t - raw_dt)
            if self._shake_t <= 0.0:
                self._shake_amp = 0.0
        if self._streak_banner is not None:
            cnt, rem = self._streak_banner
            self._streak_banner = (cnt, rem - raw_dt) if rem - raw_dt > 0.0 else None

        nxt_fx = []
        for f in self.fx:
            f["life"] -= raw_dt
            if f["life"] <= 0.0:
                continue
            if f["type"] in ("text", "dmg"):
                f["y"] -= (36.0 if f["type"] == "dmg" else 26.0) * raw_dt
            elif f["type"] == "ring":
                f["r"] += (f["max_r"] - f["r"]) * min(1.0, raw_dt * 12.0)
            nxt_fx.append(f)
        self.fx = nxt_fx

        nxt_coins = []
        tx, ty = 175.0, 17.0
        for c in self._coins:
            c["t"] += raw_dt
            u = min(1.0, c["t"] / c["dur"])
            ease = 1.0 - (1.0 - u) ** 3
            c["x"] = c["sx"] + (tx - c["sx"]) * ease
            c["y"] = c["sy"] + (ty - c["sy"]) * ease - math.sin(u * math.pi) * 28.0
            if u < 1.0:
                nxt_coins.append(c)
        self._coins = nxt_coins

        nxt_cf = []
        for cf in self._confetti:
            cf["life"] -= raw_dt
            if cf["life"] <= 0.0:
                continue
            cf["x"] += cf["vx"] * raw_dt
            cf["y"] += cf["vy"] * raw_dt
            cf["vy"] += 240.0 * raw_dt
            nxt_cf.append(cf)
        self._confetti = nxt_cf

    # ---- 主帧步进（固定步长推进模拟 + 独立步进视觉特效）
    def _step(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.05, max(0.004, now - self._last_t))
        self._last_t = now
        if self.replay_mode or not self.sim.running or self.paused:
            self._timer.stop()
            return

        # Boss 击杀 0.5s 演出慢动作（仅调慢表现推进节奏，绝不改变确定性逻辑 tick 内部行为）
        eff_real_dt = raw_dt
        if self._slowmo_t > 0.0:
            self._slowmo_t = max(0.0, self._slowmo_t - raw_dt)
            eff_real_dt = raw_dt * 0.28

        prev_wave = self.sim.wave
        prev_gold = self.sim.gold
        prev_hearts = self.sim.hearts
        self._runner.advance(eff_real_dt, self.speed_mul, self.sim.step_tick)
        self._drain_sim_events()

        if self.sim.wave != prev_wave or self.sim.gold != prev_gold or self.sim.hearts != prev_hearts:
            self.state_changed.emit()

        self._advance_fx(raw_dt)
        self.update()

    # ---- 绘制 8 种炮塔 + 16 分支
    def _paint_tower(self, p: QPainter, tw: dict, now: float) -> None:
        spec = CFG.TD_TOWER_BY_ID[tw["id"]]
        x, y, lv = tw["x"], tw["y"], tw["lv"]
        br = tw.get("branch") or ""
        col_hex = spec["branches"][br]["col"] if (lv >= 3 and br in spec.get("branches", {})) else spec["col"]
        col = QColor(col_hex)

        p.save()
        p.translate(x, y)

        # 蜂蜜熊路径黏蜜底池
        if tw["id"] == "bear":
            p.setPen(Qt.PenStyle.NoPen)
            pool_alpha = 145 if tw["charges"] > 0 else 45
            p.setBrush(QColor(245, 159, 0, pool_alpha))
            p.drawEllipse(QPointF(0, 4), 21, 14)
            p.setBrush(QColor(255, 224, 102, pool_alpha))
            p.drawEllipse(QPointF(-4, 2), 12, 7)

        sc = 1.0 + 0.08 * (lv - 1) - tw["recoil"] * 0.08
        p.scale(sc, sc)

        # 2.5D 底座
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QPointF(0, 14), 19, 6.5)
        p.setPen(contour_pen(QColor("#F8F9FA"), 1.3))
        base_col = QColor("#FFF3BF") if lv == 3 else QColor("#F1F3F5")
        if tw.get("unfreeze_rage_t", 0.0) > 0.0:
            base_col = QColor("#FFC078")
        p.setBrush(clay_brush(0, 8, 18, 10, base_col))
        p.drawRoundedRect(QRectF(-17, 2, 34, 13), 7, 7)

        # 萌宠本体
        p.setPen(contour_pen(col, 1.5))
        p.setBrush(clay_brush(0, -4, 15, 14, col))
        p.drawEllipse(QPointF(0, -4), 14.5, 13.0)

        tid = tw["id"]
        if tid in ("cat", "fox", "shiba"):
            for s in (-1, 1):
                ear = QPainterPath(QPointF(s * 8, -12))
                ear.lineTo(s * 12.5, -21)
                ear.lineTo(s * 3, -15.5)
                ear.closeSubpath()
                p.drawPath(ear)
        elif tid == "bunny":
            for s in (-1, 1):
                p.setBrush(clay_brush(s * 6, -18, 4.5, 9, col))
                p.drawEllipse(QPointF(s * 6, -18), 4.0, 8.5)
            # 小鼓
            p.setBrush(QColor("#FFD43B"))
            p.drawRoundedRect(QRectF(-8, 1, 16, 8), 3, 3)
        elif tid == "owl":
            # 耳羽 + 发光侦测眼
            for s in (-1, 1):
                p.drawLine(QPointF(s * 7, -14), QPointF(s * 12, -20))
            p.setBrush(QColor("#FFF9DB"))
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 5.2, -5.5), 4.6, 4.6)
        elif tid == "bear":
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * 10, -13), 4.5, 4.5)
        elif tid == "capy":
            p.setBrush(QColor("#FF922B"))
            p.drawEllipse(QPointF(0, -18), 5.5, 4.0)
        elif tid == "penguin":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(0, -2), 10, 8.8)

        # 眼睛
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232026"))
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * 5.0, -5.2), 2.0, 2.2)

        # 衣橱外观同步（纯视觉，零数值加成）：同物种炮塔同步佩戴玩家的头饰/星环/目镜微缩件
        wear = getattr(self.growth, "wear", ()) if self.growth is not None else ()
        if wear and tid == self.species:
            wset = set(wear)
            if wset & {"td_crown", "crown", "capy_crown", "star_crown", "eternal_crown"}:
                p.setPen(QPen(QColor("#C87D00"), 1.0))
                p.setBrush(QColor("#FFD43B"))
                p.drawPolygon([QPointF(-7, -15), QPointF(-8, -22), QPointF(-3, -18), QPointF(0, -24),
                               QPointF(3, -18), QPointF(8, -22), QPointF(7, -15)])
            elif wset & {"carrot_hat", "straw_hat", "strawhat", "bunny_hood"}:
                p.setPen(QPen(QColor("#2B8A3E"), 1.0))
                p.setBrush(QColor("#51CF66"))
                p.drawEllipse(QPointF(-2.5, -19.5), 3.0, 4.0)
                p.drawEllipse(QPointF(2.5, -19.5), 3.0, 4.0)
            if wset & {"syn_halo", "halo", "cyber_halo", "orbit_halo", "gold_orbit"}:
                p.setPen(QPen(QColor("#74C0FC"), 1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(0, -23.0 + math.sin(now * 4.0) * 1.2), 10.5, 3.2)
            if wset & {"owl_goggles", "glasses", "sun_shades", "pixel_shades", "star_glasses"}:
                gcol = QColor("#20C997") if "owl_goggles" in wset else QColor("#2B2D42")
                p.setPen(QPen(QColor("#232026"), 1.2))
                p.setBrush(gcol)
                p.drawEllipse(QPointF(-5.0, -5.2), 3.3, 3.3)
                p.drawEllipse(QPointF(5.0, -5.2), 3.3, 3.3)
                p.drawLine(QPointF(-1.7, -5.2), QPointF(1.7, -5.2))
            elif any(ACC_BY_ID.get(w, ("", "", 0, ""))[3] in ("head", "top", "face") for w in wear):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFD43B"))
                p.drawEllipse(QPointF(0, -18.5), 3.2, 3.2)

        # 星级 + 3级分支徽标
        for i in range(lv):
            sx = (i - (lv - 1) * 0.5) * 8.5
            p.setBrush(QColor("#FF6B6B") if (lv == 3 and br == "b") else QColor("#FFD43B"))
            p.drawEllipse(QPointF(sx, 9.2), 2.9, 2.9)

        # 羁绊角标（最多显示 2 个激活圆点）
        for idx_s, sid in enumerate(sorted(tw.get("synergies", ()))[:2]):
            scol = CFG.TD_SYNERGY_BY_ID.get(sid, {}).get("col", "#FFD43B")
            p.setBrush(QColor(scol))
            p.setPen(QPen(QColor("#FFFFFF"), 1.0))
            p.drawEllipse(QPointF(14 - idx_s * 8.5, -15.5), 4.5, 4.5)

        # 蜂蜜熊剩余耐久角标
        if tid == "bear":
            p.setPen(Qt.PenStyle.NoPen)
            empty = tw["charges"] <= 0
            p.setBrush(QColor("#FA5252") if empty else QColor(20, 24, 34, 185))
            p.drawRoundedRect(QRectF(-17, -25, 34, 12), 5, 5)
            f_c = QFont(self.font())
            f_c.setPixelSize(9)
            f_c.setWeight(QFont.Weight.Bold)
            p.setFont(f_c)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(-17, -25, 34, 12), "点补充" if empty else f"🍯{tw['charges']}", QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 解冻怒气光圈
        if tw.get("unfreeze_rage_t", 0.0) > 0.0:
            p.setPen(QPen(QColor("#FF922B"), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, -2), 18.0 + math.sin(now * 14.0) * 1.5, 18.0)

        # Boss 冰封覆盖层
        if tw.get("frozen_t", 0.0) > 0.0:
            p.setPen(QPen(QColor("#E7F5FF"), 2.0))
            p.setBrush(QColor(116, 192, 252, 165))
            p.drawRoundedRect(QRectF(-20, -21, 40, 38), 9, 9)
            p.setPen(QColor("#FFFFFF"))
            f_ice = QFont(self.font())
            f_ice.setPixelSize(11)
            f_ice.setWeight(QFont.Weight.Black)
            p.setFont(f_ice)
            p.drawText(QRectF(-20, -16, 40, 26), "❄️点破", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()

    def _paint_obstacle(self, p: QPainter, ob: dict) -> None:
        x, y, kind = ob["x"], ob["y"], ob["kind"]
        p.save()
        p.translate(x, y)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 36))
        p.drawEllipse(QPointF(0, 14), 18, 6.5)
        if kind == "carrot":
            p.setPen(contour_pen(QColor("#FF922B"), 1.4))
            p.setBrush(clay_brush(0, 2, 12, 14, QColor("#FF922B")))
            p.drawPolygon([QPointF(-10, -6), QPointF(10, -6), QPointF(0, 16)])
            p.setBrush(QColor("#51CF66"))
            p.drawEllipse(QPointF(-4, -12), 5, 6)
            p.drawEllipse(QPointF(4, -12), 5, 6)
        elif kind == "cookie":
            p.setPen(contour_pen(QColor("#D99B66"), 1.4))
            p.setBrush(clay_brush(0, 0, 15, 13, QColor("#E8B47E")))
            p.drawRoundedRect(QRectF(-15, -12, 30, 24), 7, 7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#5C3D2E"))
            for dx, dy in ((-6, -4), (5, -2), (-2, 5), (6, 5)):
                p.drawEllipse(QPointF(dx, dy), 2.3, 2.3)
        else:
            p.setPen(contour_pen(QColor("#C87D00"), 1.5))
            p.setBrush(clay_brush(0, 2, 16, 12, QColor("#E6A23C")))
            p.drawRoundedRect(QRectF(-16, -10, 32, 22), 5, 5)
            p.setBrush(QColor("#FFD43B"))
            p.drawRect(QRectF(-16, -2, 32, 4))
            p.drawRoundedRect(QRectF(-4, -4, 8, 8), 2, 2)
        if ob.get("flash_t", 0.0) > 0.0 and vfx_budget(self.win)["hit_flash"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 115))
            p.drawRoundedRect(QRectF(-16, -12, 32, 26), 7, 7)
        if ob["hp"] < ob["max_hp"]:
            r = max(0.0, ob["hp"] / ob["max_hp"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 110))
            p.drawRoundedRect(QRectF(-16, -22, 32, 5), 2, 2)
            p.setBrush(QColor("#FFD43B"))
            p.drawRoundedRect(QRectF(-16, -22, 32 * r, 5), 2, 2)
        p.restore()

    def _paint_enemy(self, p: QPainter, en: dict, now: float, hit_flash: bool) -> None:
        x, y, r, kind = en["x"], en["y"], en["r"], en["kind"]
        bob = 0.0 if en.get("stun_t", 0.0) > 0.0 else math.sin(now * 8.0 + en["wob"]) * 2.5
        p.save()
        p.translate(x, y + bob)
        if en.get("dodge_t", 0.0) > 0.0:
            p.setOpacity(0.45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QPointF(0, r * 0.72), r * 0.9, r * 0.34)
        col = {
            "slime": QColor("#9775FA"),
            "duck": QColor("#FCC419"),
            "turtle": QColor("#37B24D"),
            "ghost": QColor("#66D9E8"),
            "boss": QColor("#FA5252"),
            "shield_ghost": QColor("#3BC9DB"),
            "frost_turtle": QColor("#4DABF7"),
        }.get(kind, QColor("#9775FA"))
        if en.get("slow_t", 0.0) > 0.0 or self.sim.freeze_left > 0.0:
            col = QColor("#74C0FC")
        p.setPen(contour_pen(col, 1.5))
        p.setBrush(clay_brush(0, 0, r, r, col))
        p.drawEllipse(QPointF(0, 0), r, r * 0.92)
        if kind == "boss":
            p.setBrush(QColor("#74C0FC"))
            p.drawPolygon([QPointF(-10, -r + 2), QPointF(-12, -r - 10), QPointF(-4, -r - 4),
                           QPointF(0, -r - 13), QPointF(4, -r - 4), QPointF(12, -r - 10), QPointF(10, -r + 2)])
        elif kind == "frost_turtle":
            p.setBrush(QColor("#A5D8FF"))
            p.drawPolygon([QPointF(-7, -r + 2), QPointF(-4, -r - 7), QPointF(0, -r - 2),
                           QPointF(4, -r - 7), QPointF(7, -r + 2)])
        elif kind == "shield_ghost":
            p.setPen(QPen(QColor("#E3FAFC"), 1.5, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), r + 5.2, r + 4.4)
        # 受击闪白
        if hit_flash and en.get("flash_t", 0.0) > 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 145))
            p.drawEllipse(QPointF(0, 0), r * 0.96, r * 0.88)
        # 冻结/定身冰块罩
        if en.get("stun_t", 0.0) > 0.0:
            p.setPen(QPen(QColor("#E7F5FF"), 1.8))
            p.setBrush(QColor(116, 192, 252, 115))
            p.drawRoundedRect(QRectF(-r - 2, -r - 2, (r + 2) * 2, (r + 2) * 2), 6, 6)
        # 护盾外圈
        if en.get("shield", 0.0) > 0.0:
            p.setPen(QPen(QColor("#66D9E8"), 2.4))
            p.setBrush(QColor(102, 217, 232, 46))
            p.drawEllipse(QPointF(0, 0), r + 3.5, r + 3.0)
        # 灼烧 / 蜂蜜 / 猫头鹰标记角标
        if en.get("burn_t", 0.0) > 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FF922B"))
            p.drawEllipse(QPointF(r * 0.75, -r * 0.55), 3.6, 4.5)
        if en.get("honey_t", 0.0) > 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#F59F00"))
            p.drawEllipse(QPointF(-r * 0.72, r * 0.45), 3.8, 3.2)
        if en.get("mark_t", 0.0) > 0.0:
            p.setPen(QPen(QColor("#20C997"), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), r + 6.0, r + 6.0)
        # 表情
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232026"))
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * r * 0.34, -r * 0.10), max(2.0, r * 0.14), max(2.0, r * 0.15))
        p.setPen(QPen(QColor("#232026"), 1.6))
        p.drawLine(QPointF(-r * 0.46, -r * 0.34), QPointF(-r * 0.15, -r * 0.22))
        p.drawLine(QPointF(r * 0.46, -r * 0.34), QPointF(r * 0.15, -r * 0.22))
        # 血条 + 护盾条
        ratio = max(0.0, en["hp"] / max(1.0, en["max_hp"]))
        bw = r * 2.1
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(QRectF(-bw / 2, -r - 9, bw, 4.5), 2, 2)
        p.setBrush(QColor("#51CF66") if ratio > 0.45 else QColor("#FF6B6B"))
        p.drawRoundedRect(QRectF(-bw / 2, -r - 9, bw * ratio, 4.5), 2, 2)
        if en.get("max_shield", 0.0) > 0.0 and en.get("shield", 0.0) > 0.0:
            srat = max(0.0, en["shield"] / max(1.0, en["max_shield"]))
            p.setBrush(QColor("#66D9E8"))
            p.drawRoundedRect(QRectF(-bw / 2, -r - 14, bw * srat, 3.5), 1.5, 1.5)
        p.restore()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        now = time.monotonic()
        dark = is_dark()
        budget = vfx_budget(self.win)
        mp = self.sim.active_map_spec()

        # 轻微屏幕震动
        if self._shake_t > 0.0 and budget["shake"]:
            amp = self._shake_amp * min(1.0, self._shake_t / 0.22)
            p.translate(math.sin(now * 68.0) * amp, math.cos(now * 57.0) * amp * 0.5)

        bg = QLinearGradient(0, HUD_H, 0, self.H)
        bg.setColorAt(0, QColor(mp["dark0"] if dark else mp["bg0"]))
        bg.setColorAt(1, QColor(mp["dark1"] if dark else mp["bg1"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)

        # 顶部 HUD 玻璃条
        p.setBrush(QColor(18, 22, 34, 215) if dark else QColor(255, 255, 255, 225))
        p.drawRoundedRect(QRectF(0, 0, self.W, HUD_H), 14, 14)
        hud_f = QFont(self.font())
        hud_f.setPixelSize(12)
        hud_f.setWeight(QFont.Weight.Bold)
        p.setFont(hud_f)
        p.setPen(QColor("#FFFFFF" if dark else "#1D1D1F"))
        w_txt = f"🌊 第{self.sim.wave}波(无尽)" if self.sim.endless else f"🌊 波次 {self.sim.wave}/{self.sim.max_waves}"
        p.drawText(QRectF(10, 0, 134, HUD_H), w_txt, QTextOption(Qt.AlignmentFlag.AlignVCenter))
        p.setPen(QColor("#F59F00"))
        p.drawText(QRectF(146, 0, 90, HUD_H), f"💰 {self.sim.gold}", QTextOption(Qt.AlignmentFlag.AlignVCenter))
        p.setPen(QColor("#FA5252"))
        p.drawText(QRectF(238, 0, 96, HUD_H), f"❤️ {self.sim.hearts}/{self.sim.max_hearts}", QTextOption(Qt.AlignmentFlag.AlignVCenter))
        d_short = DIFF_BY_ID[self.sim.diff][3]
        if self.replay_mode:
            tag = f"[🎬回放·{d_short}]"
        elif self.sim.custom_map is not None:
            tag = f"[🗺️{self.sim.custom_map['name'][:6]}]"
        elif self.sim.mode == "daily" and self.sim.mutators:
            tag = "[📅每日挑战]"
        elif self.sim.mode == "weekly" and self.sim.mutators:
            tag = "[🏆每周周赛]"
        else:
            tag = f"[{d_short}{'·同种' if self.sim.daily_mode else ''}]"
        p.setPen(QColor("#7950F2" if not dark else "#B197FC"))
        p.drawText(QRectF(336, 0, self.W - 346, HUD_H), f"🏆 {self.sim.score:,} {tag} {self.speed_mul}×",
                   QTextOption(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))

        # 网格绘制 + 悬停放置合法性高亮
        for r in range(ROWS):
            for c in range(COLS):
                rect = QRectF(c * TILE + 2, HUD_H + r * TILE + 2, TILE - 4, TILE - 4)
                if (c, r) in self.sim.path_tiles:
                    p.setPen(QPen(QColor(mp["path_edge"]), 1.2))
                    p.setBrush(QColor(mp["path_col"]))
                    p.drawRoundedRect(rect, 10, 10)
                else:
                    if (c + r) % 2 == 0:
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(QColor(255, 255, 255, 16 if dark else 34))
                        p.drawRoundedRect(rect, 8, 8)
                if self._hover_tile == (c, r) and self.armed_tower and (c, r) not in self.sim.towers:
                    ok_place = self.sim.can_build_at((c, r), self.armed_tower)
                    hcol = QColor("#51CF66") if ok_place else QColor("#FF6B6B")
                    p.setPen(QPen(hcol, 2.0, Qt.PenStyle.DashLine))
                    p.setBrush(QColor(hcol.red(), hcol.green(), hcol.blue(), 46))
                    p.drawRoundedRect(rect, 10, 10)

        # 熔岩火圈绘制
        for z in self.sim.zones:
            alpha = max(0.15, min(0.75, z["life"] / max(0.1, z["max_life"])))
            p.save()
            p.setOpacity(alpha)
            p.setPen(QPen(QColor("#FF6B6B"), 2.0))
            p.setBrush(QColor(255, 107, 43, 85))
            p.drawEllipse(QPointF(z["x"], z["y"]), z["rad"], z["rad"] * 0.72)
            p.restore()

        # 已激活炮塔羁绊发光连线
        pulse = 0.65 + 0.35 * math.sin(now * 5.0)
        for t1, t2, sid in self.sim.synergy_links:
            w1, w2 = self.sim.towers.get(t1), self.sim.towers.get(t2)
            if not w1 or not w2:
                continue
            scol = QColor(CFG.TD_SYNERGY_BY_ID.get(sid, {}).get("col", "#FFD43B"))
            if budget["level"] == "full":
                glow = QColor(scol)
                glow.setAlphaF(0.28 * pulse)
                p.setPen(QPen(glow, 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(w1["x"], w1["y"]), QPointF(w2["x"], w2["y"]))
            p.setPen(QPen(scol, 2.4, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(w1["x"], w1["y"]), QPointF(w2["x"], w2["y"]))

        # 放置炮塔时实时羁绊预览发光连线
        if self._hover_tile is not None and self.armed_tower and self.sim.can_build_at(self._hover_tile, self.armed_tower):
            hx, hy = CFG.tile_center(*self._hover_tile)
            previews = self.sim.preview_synergies(self._hover_tile, self.armed_tower)
            for partner_tile, sid in previews:
                pw = self.sim.towers.get(partner_tile)
                if pw is None:
                    continue
                s_spec = CFG.TD_SYNERGY_BY_ID[sid]
                scol = QColor(s_spec["col"])
                p.setPen(QPen(scol, 3.0, Qt.PenStyle.SolidLine))
                p.drawLine(QPointF(hx, hy), QPointF(pw["x"], pw["y"]))
                mx, my = (hx + pw["x"]) * 0.5, (hy + pw["y"]) * 0.5
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(20, 24, 38, 210))
                p.drawRoundedRect(QRectF(mx - 38, my - 10, 76, 20), 9, 9)
                pf = QFont(self.font())
                pf.setPixelSize(10)
                pf.setWeight(QFont.Weight.Bold)
                p.setFont(pf)
                p.setPen(scol)
                p.drawText(QRectF(mx - 38, my - 10, 76, 20), f"{s_spec['ico']}{s_spec['name'][:4]}", QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 入口 & 终点小窝
        sx, sy = self.sim.path_pts[0]
        p.setPen(QPen(QColor("#FA5252"), 1.5))
        p.setBrush(QColor("#FFE3E3"))
        p.drawRoundedRect(QRectF(sx - 20, sy - 14, 40, 28), 8, 8)
        p.setPen(QColor("#C92A2A"))
        p.drawText(QRectF(sx - 20, sy - 14, 40, 28), "入口", QTextOption(Qt.AlignmentFlag.AlignCenter))

        ex, ey = self.sim.path_pts[-1]
        p.setPen(QPen(QColor("#FF6B6B" if self._pet_hurt_t > 0 else "#FFD43B"), 2.4))
        p.setBrush(QColor("#FFE3E3" if self._pet_hurt_t > 0 else "#FFF9DB"))
        p.drawEllipse(QPointF(ex, ey), 26, 20)
        p.save()
        p.translate(ex, ey + 6)
        p.scale(0.46, 0.46)
        p.translate(-TypingPet.W / 2, -TypingPet.EDGE)
        self.pet._paint_pet(p, now, "happy" if self.sim.victory else "idle")
        p.restore()

        # 选中炮塔射程/光环圈
        if self.selected_tile is not None and self.selected_tile in self.sim.towers:
            tw = self.sim.towers[self.selected_tile]
            if tw["id"] == "bunny":
                rad_tiles = 2 if "sunparty" in tw["synergies"] else 1
                rng = rad_tiles * TILE + TILE * 0.45
            else:
                rng = float(CFG.tower_stat(tw, "rng", 120.0))
            p.setPen(QPen(QColor(255, 255, 255, 195), 1.6, Qt.PenStyle.DashLine))
            p.setBrush(QColor(116, 192, 252, 34))
            p.drawEllipse(QPointF(tw["x"], tw["y"]), rng, rng)

        for ob in self.sim.obstacles.values():
            self._paint_obstacle(p, ob)
        for tw in self.sim.towers.values():
            self._paint_tower(p, tw, now)
        for en in self.sim.enemies:
            self._paint_enemy(p, en, now, bool(budget["hit_flash"]))

        # 集火准星
        ft = self.sim._find_focus_target()
        if ft is not None:
            fx, fy = ft["x"], ft["y"]
            rad = 18.0 + 3.0 * math.sin(now * 10.0)
            p.setPen(QPen(QColor("#FA5252"), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(fx, fy), rad, rad)
            p.drawLine(QPointF(fx - rad - 5, fy), QPointF(fx + rad + 5, fy))
            p.drawLine(QPointF(fx, fy - rad - 5), QPointF(fx, fy + rad + 5))

        # 子弹
        for b in self.sim.bullets:
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.setBrush(QColor(b["col"]))
            br = 7.0 if b["kind"] == "cat_sniper" else 5.5
            p.drawEllipse(QPointF(b["x"], b["y"]), br, br)

        # 视觉特效（环/闪电/伤害字/提示字）
        for f in self.fx:
            alpha = max(0.0, min(1.0, f["life"] / max(0.05, f.get("max_l", 0.5))))
            p.save()
            p.setOpacity(alpha)
            if f["type"] == "ring":
                p.setPen(QPen(QColor(f["col"]), 2.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(f["x"], f["y"]), f["r"], f["r"])
            elif f["type"] == "bolt":
                p.setPen(QPen(QColor(f["col"]), 3.2))
                pts = f["pts"]
                for i in range(len(pts) - 1):
                    p.drawLine(QPointF(*pts[i]), QPointF(*pts[i + 1]))
            elif f["type"] in ("text", "dmg"):
                tf = QFont(self.font())
                big = bool(f.get("big"))
                tf.setPixelSize(16 if big else (11 if f["type"] == "dmg" else 13))
                tf.setWeight(QFont.Weight.Black)
                p.setFont(tf)
                r = QRectF(f["x"] - 105, f["y"] - 12, 210, 24)
                p.setPen(QColor(OUTLINE))
                p.drawText(r.translated(0, 1.1), f["t"], QTextOption(Qt.AlignmentFlag.AlignCenter))
                p.setPen(QColor(f["col"]))
                p.drawText(r, f["t"], QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        # 金币飞向 HUD 动画
        for c in self._coins:
            p.setPen(QPen(QColor("#D98200"), 1.2))
            p.setBrush(QColor("#FFD43B"))
            p.drawEllipse(QPointF(c["x"], c["y"]), 5.2, 5.2)

        # Boss 击杀彩带
        for cf in self._confetti:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(cf["col"]))
            p.drawRoundedRect(QRectF(cf["x"], cf["y"], cf["sz"], cf["sz"] * 0.6), 1.5, 1.5)

        # 连杀角标
        if self._streak_banner is not None:
            cnt, rem = self._streak_banner
            p.save()
            p.setOpacity(min(1.0, rem * 1.5))
            p.setPen(QPen(QColor("#FFD43B"), 1.8))
            p.setBrush(QColor(224, 49, 49, 215))
            p.drawRoundedRect(QRectF(self.W - 126, HUD_H + 8, 114, 28), 14, 14)
            sf = QFont(self.font())
            sf.setPixelSize(13)
            sf.setWeight(QFont.Weight.Black)
            p.setFont(sf)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(self.W - 126, HUD_H + 8, 114, 28), f"🔥 ×{cnt} 连杀!", QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        if self.sim.freeze_left > 0.0:
            p.setPen(QPen(QColor("#74C0FC"), 4.0))
            p.setBrush(QColor(116, 192, 252, 26))
            p.drawRoundedRect(QRectF(2, HUD_H + 2, self.W - 4, self.H - HUD_H - 4), 14, 14)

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
                medal = "🥕🏆 金萝卜完美通关!" if self.sim.hearts >= self.sim.max_hearts else "🥈 银萝卜防守成功!"
                sub = f"得分 {self.sim.score:,} · 击退 {self.sim.kills} 只捣蛋怪 · 点下方「♾ 无尽」继续冲榜!"
            elif self.sim.game_over:
                medal = "💔 防线失守啦!"
                sub = f"坚持到第 {self.sim.wave} 波 · 最终得分 {self.sim.score:,}"
            else:
                medal = "⏸ 已暂停布阵"
                sub = "点击「继续」恢复战斗"
            p.drawText(QRectF(0, self.H * 0.38, self.W, 38), medal, QTextOption(Qt.AlignmentFlag.AlignCenter))
            bf.setPixelSize(14)
            p.setFont(bf)
            p.setPen(QColor("#F8F9FA"))
            p.drawText(QRectF(0, self.H * 0.50, self.W, 28), sub, QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class PetTDDialog(Dialog):
    """《🥕 萌宠保卫战 3.0》保卫萝卜风 2.5D 策略塔防窗口。"""

    def __init__(self, win, *, custom_map: dict | None = None, challenge_seed: str = "",
                 challenge_cfg: dict | None = None) -> None:
        super().__init__(win, "萌宠保卫战 3.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self._settled = False
        self._challenge: dict | None = None
        self._custom_map: dict | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(5)
        top.addWidget(label("🥕 萌宠保卫战 3.0", "dialogTitle"))
        top.addStretch(1)
        self.map_btns: list[QPushButton] = []
        for idx, mp in enumerate(CFG.TD_MAPS):
            b = QPushButton(mp["name"], self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(idx == 0)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self._switch_map(i))
            top.addWidget(b)
            self.map_btns.append(b)
        self.vfx_btn = QPushButton("", self)
        self.vfx_btn.setObjectName("tab")
        self.vfx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.vfx_btn.setToolTip("切换游乐厅全局特效强度：完整 / 简洁 / 关闭")
        self.vfx_btn.clicked.connect(self._cycle_vfx)
        top.addWidget(self.vfx_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        top.addWidget(self.mute_btn)
        lay.addLayout(top)

        # 难度 & 每日同种 & 每日/每周词条挑战 & 续玩无尽
        mode_row = QHBoxLayout()
        mode_row.setSpacing(5)
        diff_lay, self.diff_btns = make_diff_buttons(self, self._switch_diff, "normal")
        mode_row.addLayout(diff_lay)
        self.daily_btn = make_daily_btn(self, self._toggle_daily, False)
        mode_row.addWidget(self.daily_btn)
        self.daily_ch_btn = QPushButton("📅 每日挑战", self)
        self.daily_ch_btn.setObjectName("tab")
        self.daily_ch_btn.setCheckable(True)
        self.daily_ch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.daily_ch_btn.setToolTip("今日固定地图 + 2 条不冲突词条，冲局域网每日榜并自动带回放验分")
        self.daily_ch_btn.clicked.connect(lambda _=False: self._start_challenge("daily"))
        mode_row.addWidget(self.daily_ch_btn)
        self.weekly_ch_btn = QPushButton("🏆 每周周赛", self)
        self.weekly_ch_btn.setObjectName("tab")
        self.weekly_ch_btn.setCheckable(True)
        self.weekly_ch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.weekly_ch_btn.setToolTip("本周固定困难地图 + 3 条词条，冲局域网每周周赛榜并带回放验分")
        self.weekly_ch_btn.clicked.connect(lambda _=False: self._start_challenge("weekly"))
        mode_row.addWidget(self.weekly_ch_btn)
        mode_row.addStretch(1)
        self.resume_btn = button("▶ 续玩无尽", "primary", self._resume_endless, 102)
        mode_row.addWidget(self.resume_btn)
        lay.addLayout(mode_row)

        self.mut_lab = label("", "hint", wrap=True)
        self.mut_lab.setVisible(False)
        lay.addWidget(self.mut_lab)

        self.stage = _TDStage(self, self.g, win.fun.get("pet") or "cat", win=win)
        self.stage.state_changed.connect(self._sync_ui)
        self.stage.finished.connect(self._on_finish)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        # 8 种炮塔网格（2 行 × 4 列，含快捷键 [1]~[8]）
        dock = QGridLayout()
        dock.setSpacing(5)
        self.tower_btns: dict[str, QPushButton] = {}
        card_qss = (
            "QPushButton { padding: 3px 4px; border-radius: 9px; font-size: 11px; font-weight: 600; }"
            "QPushButton:checked { border: 2px solid #FF922B; }"
        )
        for idx, tw in enumerate(CFG.TD_TOWERS):
            tag = "·路径" if tw.get("place") == "path" else ""
            b = QPushButton(f"{tw['ico']} {tw['name']}{tag} [{idx + 1}]  💰{tw['cost']}", self)
            b.setCheckable(True)
            b.setChecked(tw["id"] == "cat")
            b.setFixedHeight(32)
            b.setStyleSheet(card_qss)
            syns_txt = " / ".join(f"{s['ico']}{s['name']}" for s in CFG.tower_synergy_list(tw["id"]))
            b.setToolTip(f"{tw['name']}（{tw['cost']}金币）：{tw['desc']}\n羁绊：{syns_txt}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, tid=tw["id"]: self._pick_tower(tid))
            dock.addWidget(b, idx // 4, idx % 4)
            self.tower_btns[tw["id"]] = b
        lay.addLayout(dock)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(5)
        self.up_btn = button("⬆️ 升级", "primary", self.stage.upgrade_selected)
        self.refill_btn = button("🍯 补充", "", self.stage.refill_selected)
        self.refill_btn.setVisible(False)
        self.sell_btn = button("💰 出售", "", self.stage.sell_selected)
        self.freeze_btn = button("❄️ 冰冻", "", self.stage.cast_freeze)
        self.rage_btn = button("⚡ 狂暴", "", self.stage.cast_rage)
        self.spd_btn = button("⏩ 1×", "", self.stage.toggle_speed)
        self.pause_btn = button("⏸ 暂停", "", self.stage.toggle_pause)
        self.endless_btn = button("♾ 无尽", "primary", self._go_endless)
        self.endless_btn.setVisible(False)
        for b in (self.up_btn, self.refill_btn, self.sell_btn, self.freeze_btn, self.rage_btn, self.spd_btn, self.pause_btn, self.endless_btn):
            ctrl.addWidget(b)
        ctrl.addStretch(1)
        lay.addLayout(ctrl)

        self.info_lab = label("", "faint", wrap=True)
        lay.addWidget(self.info_lab)

        foot1 = QHBoxLayout()
        foot1.setSpacing(5)
        foot1.addWidget(button("🔄 闯关", "", lambda: self._restart(False)))
        foot1.addWidget(button("♾ 无尽", "", lambda: self._restart(True)))
        self.codex_btn = button("✨ 羁绊", "", self._open_codex)
        foot1.addWidget(self.codex_btn)
        foot1.addWidget(button("👾 图鉴", "", self._open_monsters))
        foot1.addWidget(button("🏅 成就", "", self._open_achievements))
        foot1.addWidget(button("🗺️ 制图", "", self._open_editor))
        foot1.addStretch(1)
        lay.addLayout(foot1)

        foot2 = QHBoxLayout()
        foot2.setSpacing(5)
        foot2.addWidget(button("📊 3.0榜", "", self._open_leaderboard))
        foot2.addWidget(button("📤 晒卡", "", self._share))
        foot2.addWidget(button("🏆 全榜", "", lambda: (self._settle_if_needed(), self.win.open_pet_rank())))
        foot2.addStretch(1)
        foot2.addWidget(button("关闭", "primary", self.accept))
        lay.addLayout(foot2)
        self._sync_vfx_btn()
        self._arcade_tools = install_arcade_window_tools(self, self.stage, win, top)
        if isinstance(custom_map, dict):
            self._load_custom_map(custom_map)
        elif challenge_seed:
            cfg = challenge_cfg if isinstance(challenge_cfg, dict) else {}
            cm = cfg.get("custom_map") if isinstance(cfg.get("custom_map"), dict) else None
            if cm is not None:
                ok_cm, _e, norm = CFG.validate_custom_map(cm)
                self._custom_map = norm if ok_cm else None
            self.stage.load_map(
                int(cfg.get("map_idx", 0) or 0),
                endless=bool(cfg.get("endless", False)),
                diff=str(cfg.get("diff") or "normal"),
                daily_mode=bool(cfg.get("daily_mode", False)),
                mutators=list(cfg.get("mutators") or ()),
                seed_override=str(challenge_seed),
                custom_map=self._custom_map,
            )
            self.info_lab.setText("🔥 已载入好友同种挑战，快看看谁分数更高！")
        self._sync_ui()

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if Qt.Key.Key_1 <= k <= Qt.Key.Key_8:
            idx = int(k - Qt.Key.Key_1)
            if idx < len(CFG.TD_TOWERS):
                self._pick_tower(CFG.TD_TOWERS[idx]["id"])
                return
        elif k == Qt.Key.Key_Space:
            self.stage.toggle_pause()
            return
        elif k == Qt.Key.Key_U:
            self.stage.upgrade_selected()
            return
        elif k == Qt.Key.Key_R:
            self.stage.refill_selected()
            return
        elif k == Qt.Key.Key_Q:
            self.stage.cast_freeze()
            return
        elif k == Qt.Key.Key_E:
            self.stage.cast_rage()
            return
        super().keyPressEvent(e)

    def _sync_vfx_btn(self) -> None:
        lv = get_vfx_level(self.win)
        short = {"full": "✨完整", "simple": "✨简洁", "off": "✨关"}[lv]
        self.vfx_btn.setText(short)

    def _cycle_vfx(self) -> None:
        order = [k for k, _ in VFX_LEVELS]
        cur = get_vfx_level(self.win)
        nxt = order[(order.index(cur) + 1) % len(order)]
        set_vfx_level(self.win, nxt)
        self._sync_vfx_btn()
        play_game_sfx(self.win, "click", 0.55)

    def _open_codex(self) -> None:
        seen = set(getattr(self.g, "td_synergies", set())) | set(self.stage.sim.synergies_activated)
        SynergyCodexDialog(self, seen).exec()

    def _open_monsters(self) -> None:
        seen = set(getattr(self.g, "td_monsters", set())) | set(self.stage.sim.monsters_seen)
        MonsterCodexDialog(self, seen).exec()

    def _open_achievements(self) -> None:
        TDAchievementsDialog(self, self.g).exec()

    def _open_leaderboard(self) -> None:
        TDLeaderboardDialog(self, self.win, custom_map=self._custom_map).exec()

    def _open_editor(self) -> None:
        self.stage.pause_if_running()
        dlg = TDMapEditorDialog(self, win=self.win)
        if dlg.exec() and dlg.play_map_spec is not None:
            self._load_custom_map(dlg.play_map_spec)

    def _load_custom_map(self, spec: dict) -> None:
        ok, _err, norm = CFG.validate_custom_map(spec)
        if not ok or norm is None:
            return
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._custom_map = norm
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        for b in self.map_btns:
            b.setChecked(False)
        self.stage.load_map(0, endless=False, diff=self.stage.diff, daily_mode=False, custom_map=norm)
        self.info_lab.setText(f"🗺️ 已进入自制地图「{norm['name']}」（路径 {norm['path_len']} 格 · 拥有独立局域网排行榜）！")

    def _start_challenge(self, kind: str) -> None:
        self._settle_if_needed()
        self._settled = False
        ch = CFG.daily_td_challenge() if kind == "daily" else CFG.weekly_td_challenge()
        self._challenge = ch
        self.daily_ch_btn.setChecked(kind == "daily")
        self.weekly_ch_btn.setChecked(kind == "weekly")
        self.daily_btn.setChecked(True)
        for i, b in enumerate(self.map_btns):
            b.setChecked(i == ch["map_idx"])
        for k, b in self.diff_btns.items():
            b.setChecked(k == ch["diff"])
        self.stage.load_map(
            ch["map_idx"], endless=False, diff=ch["diff"], daily_mode=True,
            mutators=ch["mutators"], mode=kind, seed_override=ch["seed"],
        )

    def boss_pause(self) -> None:
        self.stage.pause_if_running()

    def _switch_map(self, idx: int) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self._custom_map = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        for i, b in enumerate(self.map_btns):
            b.setChecked(i == idx)
        self.stage.load_map(idx, endless=self.stage.endless, diff=self.stage.diff, daily_mode=self.stage.daily_mode)

    def _switch_diff(self, diff: str) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        self.stage.load_map(self.stage.map_idx, endless=self.stage.endless, diff=diff, daily_mode=self.stage.daily_mode)

    def _toggle_daily(self, on: bool) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        self.stage.load_map(self.stage.map_idx, endless=self.stage.endless, diff=self.stage.diff, daily_mode=on)

    def _resume_endless(self) -> None:
        if not self.g.td_save:
            return
        self._settled = False
        self._challenge = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        st = self.g.td_save
        if self.stage.load_endless_state(st):
            for i, b in enumerate(self.map_btns):
                b.setChecked(i == self.stage.map_idx)
            for k, b in self.diff_btns.items():
                b.setChecked(k == self.stage.diff)
            self.daily_btn.setChecked(self.stage.daily_mode)
            self.info_lab.setText(f"▶ 已续玩上次无尽存档（第 {self.stage.wave + 1} 波 · 💰{self.stage.gold}）！")

    def _pick_tower(self, tid: str) -> None:
        if self.stage.sim.is_tower_banned(tid):
            play_game_sfx(self.win, "hurt", 0.5)
            return
        self.stage.armed_tower = tid
        for k, b in self.tower_btns.items():
            b.setChecked(k == tid)
        if self.stage.selected_tile is not None and self.stage.sim.can_build_at(self.stage.selected_tile, tid):
            self.stage.build_at(self.stage.selected_tile, tid)
        self._sync_ui()

    def _go_endless(self) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        self.stage.continue_endless()

    def _restart(self, endless: bool) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.daily_ch_btn.setChecked(False)
        self.weekly_ch_btn.setChecked(False)
        if endless:
            self.g.td_save = None
        self.stage.load_map(self.stage.map_idx, endless=endless, diff=self.stage.diff, daily_mode=self.stage.daily_mode)

    def _tower_info_text(self) -> str:
        st = self.stage
        sel = st.selected_tile
        if sel is not None and sel in st.towers:
            tw = st.towers[sel]
            spec = CFG.TD_TOWER_BY_ID[tw["id"]]
            title = f"{spec['ico']} {spec['name']} Lv.{tw['lv']}"
            if tw["lv"] >= 3 and tw.get("branch") in spec.get("branches", {}):
                br = spec["branches"][tw["branch"]]
                title = f"{br['ico']} {br['name']} (Lv.3)"
            syn_parts = []
            for s in CFG.tower_synergy_list(tw["id"]):
                on = s["id"] in tw["synergies"]
                syn_parts.append(f"{'✅' if on else '○'}{s['ico']}{s['name']}")
            extra = f" · 耐久 {tw['charges']}/{tw['max_charges']}" if tw["id"] == "bear" else ""
            return f"{title}{extra}  |  羁绊：{'  '.join(syn_parts)}  |  最高:{self.g.td_best:,} 分 ({self.g.td_waves} 波)"
        tid = st.armed_tower or "cat"
        spec = CFG.TD_TOWER_BY_ID[tid]
        syn_parts = [f"{s['ico']}{s['name']}" for s in CFG.tower_synergy_list(tid)]
        return f"待建 {spec['ico']}{spec['name']}：{spec['desc']}  |  羁绊：{' / '.join(syn_parts)}"

    def _sync_ui(self) -> None:
        st = self.stage
        sim = st.sim
        self.spd_btn.setText(f"⏩ {st.speed_mul}×")
        self.pause_btn.setText("▶️ 继续" if st.paused else "⏸ 暂停")
        self.endless_btn.setVisible(st.victory and not st.endless and self._challenge is None)

        no_ult = "no_ult" in sim._mut_set
        self.freeze_btn.setEnabled((not no_ult) and st.running and not st.paused and st.freeze_cd <= 0.0)
        self.freeze_btn.setText("🔒 禁用" if no_ult else (f"❄️ {int(math.ceil(st.freeze_cd))}s" if st.freeze_cd > 0.0 else "❄️ 冰冻"))
        self.rage_btn.setEnabled((not no_ult) and st.running and not st.paused and st.rage_cd <= 0.0)
        self.rage_btn.setText("🔒 禁用" if no_ult else (f"⚡ {int(math.ceil(st.rage_cd))}s" if st.rage_cd > 0.0 else "⚡ 狂暴"))

        # 词条 & 无尽强化卡横幅
        banner_parts = []
        if sim.mutators:
            m_txts = [f"{CFG.TD_MUTATOR_BY_ID[m].ico}{CFG.TD_MUTATOR_BY_ID[m].name}({CFG.TD_MUTATOR_BY_ID[m].desc})"
                      for m in sim.mutators if m in CFG.TD_MUTATOR_BY_ID]
            if m_txts:
                banner_parts.append("📜 词条：" + " · ".join(m_txts))
        if sim.roguelike_cards:
            counts = sim._card_counts
            c_txts = [f"{CFG.TD_CARD_BY_ID[cid]['ico']}{CFG.TD_CARD_BY_ID[cid]['name']}" + (f"×{n}" if n > 1 else "")
                      for cid, n in counts.items() if cid in CFG.TD_CARD_BY_ID]
            if c_txts:
                banner_parts.append("🃏 强化：" + " · ".join(c_txts[:6]) + (f" (+{len(c_txts) - 6})" if len(c_txts) > 6 else ""))
        if banner_parts:
            self.mut_lab.setText("  |  ".join(banner_parts))
            self.mut_lab.setVisible(True)
        else:
            self.mut_lab.setVisible(False)

        # 8 种炮塔按钮（动态折扣费用 + 禁用词条高亮）
        for idx, tw_spec in enumerate(CFG.TD_TOWERS):
            tid = tw_spec["id"]
            btn = self.tower_btns[tid]
            banned = sim.is_tower_banned(tid)
            btn.setEnabled(not banned)
            tag = "·路径" if tw_spec.get("place") == "path" else ""
            if banned:
                btn.setText(f"🚫 {tw_spec['name']} (禁用)")
                btn.setChecked(False)
            else:
                cost_now = sim.build_cost(tid)
                btn.setText(f"{tw_spec['ico']} {tw_spec['name']}{tag} [{idx + 1}]  💰{cost_now}")
                btn.setChecked(st.armed_tower == tid)

        has_save = bool(self.g.td_save and not st.endless)
        self.resume_btn.setVisible(has_save)
        if has_save:
            self.resume_btn.setText(f"▶ 续玩(第{int(self.g.td_save.get('wave', 1)) + 1}波)")

        sel = st.selected_tile
        if sel is not None and sel in st.towers:
            tw = st.towers[sel]
            if tw["lv"] < 3:
                uc = sim.upgrade_cost(tw)
                lbl = f"🌟 进化(💰{uc})" if tw["lv"] == 2 else f"⬆️ Lv.2(💰{uc})"
                self.up_btn.setText(lbl)
                self.up_btn.setEnabled(st.gold >= uc)
            else:
                self.up_btn.setText("⭐ 已满级")
                self.up_btn.setEnabled(False)
            self.sell_btn.setText(f"💰 出售(+{int(tw['spent'] * CFG.SELL_REFUND_RATIO)})")
            self.sell_btn.setEnabled(True)
            is_bear = tw["id"] == "bear"
            self.refill_btn.setVisible(is_bear)
            if is_bear:
                rc = sim.refill_cost(tw)
                self.refill_btn.setText(f"🍯 补(💰{rc})")
                self.refill_btn.setEnabled(tw["charges"] < tw["max_charges"] and st.gold >= rc)
        else:
            self.up_btn.setText("⬆️ 升级")
            self.up_btn.setEnabled(False)
            self.sell_btn.setText("💰 出售")
            self.sell_btn.setEnabled(False)
            self.refill_btn.setVisible(False)
        if not self._settled:
            self.info_lab.setText(self._tower_info_text())

    def _on_finish(self, win_flag: bool, score: int, waves: int) -> None:
        if not win_flag:
            self.g.td_save = None
        self._settle_if_needed(score, waves, won=win_flag)
        self._sync_ui()

    def _settle_if_needed(self, score: int | None = None, waves: int | None = None, won: bool = False) -> None:
        sim = self.stage.sim
        # 始终同步本局见过的怪物与激活的羁绊到图鉴
        if hasattr(self.g, "td_monsters"):
            self.g.td_monsters.update(sim.monsters_seen)
        if hasattr(self.g, "td_synergies"):
            self.g.td_synergies.update(sim.synergies_activated)

        sc = self.stage.score if score is None else score
        wv = self.stage.wave if waves is None else waves
        if self._settled or sc <= 0:
            return
        self._settled = True
        mul = CFG.TD_DIFF_CFG[self.stage.diff]["mul"]
        gain, ups = self.g.record_td_score(sc, wv, diff_mul=mul)
        first = self.g.claim_daily_game_bonus()

        ch_kind = self._challenge["kind"] if self._challenge else ""
        if ch_kind and (won or sim.victory):
            self.g.td_challenges_done = int(getattr(self.g, "td_challenges_done", 0) or 0) + 1

        new_achs, eligible_accs = evaluate_td_achievements(
            sim,
            won=won,
            prev_achievements=getattr(self.g, "td_achievements", set()),
            synergies_unlocked=getattr(self.g, "td_synergies", set()),
            challenges_done=int(getattr(self.g, "td_challenges_done", 0) or 0),
            challenge_kind=ch_kind,
        )
        if hasattr(self.g, "td_achievements"):
            self.g.td_achievements.update(new_achs)

        unlocked_acc_names: list[str] = []
        for aid in eligible_accs:
            aname = self.g.unlock_arcade_acc(aid)
            if aname:
                unlocked_acc_names.append(aname)

        # 向局域网 3.0 验分榜提交带紧凑回放包的成绩（每日 / 每周 / 无尽 / 自制图独立榜）
        board_key = ""
        if self._challenge:
            board_key = self._challenge["board_key"]
        elif sim.custom_map is not None:
            board_key = sim.custom_map["id"]
        elif sim.endless:
            board_key = "endless"
        if board_key and hasattr(self.win, "submit_arcade_score"):
            rep_blob = export_replay(sim, meta={"wave": wv, "diff": sim.diff}).encode_compact()
            d_tag = DIFF_BY_ID[sim.diff][3]
            det = f"第{wv}波 · {d_tag}" + (f" · 🃏{len(sim.roguelike_cards)}卡" if sim.roguelike_cards else "")
            self.win.submit_arcade_score(
                "td", board_key, sc, detail=det, replay_blob=rep_blob,
                meta={"wave": wv, "diff": sim.diff, "map_idx": sim.map_idx},
                verified="verified",
            )

        extra = " · 🌟今日首胜+30积分!" if first else ""
        if new_achs:
            extra += f" · 🏅新成就×{len(new_achs)}!"
        if unlocked_acc_names:
            extra += " · 🎁解锁装扮「" + " / ".join(unlocked_acc_names) + "」!"
        self.info_lab.setText(
            f"🎉 结算：得分 {sc:,}（第 {wv} 波 · {DIFF_BY_ID[self.stage.diff][3]}），+{gain} 经验与通行证积分！"
            + (f"（升 {ups} 级!）" if ups > 0 else "") + extra
        )
        if ups > 0 and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()

    def _save_endless_if_active(self) -> None:
        snap = self.stage.export_endless_state()
        if snap is not None:
            self.g.td_save = snap

    def _share(self) -> None:
        sim = self.stage.sim
        sc = max(self.stage.score, self.g.td_best) if sim.tick == 0 else self.stage.score
        wv = self.stage.wave if sim.tick > 0 else max(self.stage.wave, self.g.td_waves)
        d_tag = DIFF_BY_ID[self.stage.diff][1]
        extra_tag = f" · 🗺️{sim.custom_map['name'][:6]}" if sim.custom_map else (" · 每日同种" if self.stage.daily_mode else "")
        medal = "金萝卜通关" if self.stage.victory and self.stage.hearts >= self.stage.max_hearts else f"守至第 {wv} 波"
        rep_blob = export_replay(sim, meta={"wave": wv, "diff": sim.diff}).encode_compact() if sim.tick > 0 else ""
        if hasattr(self.win, "share_game_score"):
            try:
                ok = self.win.share_game_score(
                    "td", sc, f"{d_tag}{extra_tag} · {medal}",
                    replay_blob=rep_blob, seed=sim.seed_str, mode_cfg=dict(sim.cfg),
                )
            except TypeError:
                ok = self.win.share_game_score("td", sc, f"{d_tag}{extra_tag} · {medal}")
            if ok:
                self.info_lab.setText("📤 「萌宠保卫战 3.0」回放挑战卡已发送到当前聊天（群友可先看回放再挑战同种）！")

    def closeEvent(self, e) -> None:
        self._save_endless_if_active()
        self.stage.stop()
        self._settle_if_needed()
        super().closeEvent(e)

    def accept(self) -> None:
        self._save_endless_if_active()
        self.stage.stop()
        self._settle_if_needed()
        super().accept()

    def reject(self) -> None:
        self._save_endless_if_active()
        self.stage.stop()
        self._settle_if_needed()
        super().reject()
