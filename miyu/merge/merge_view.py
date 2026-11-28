"""
《🍉 合成大萌宠 3.0》纯 QPainter 2.5D 黏土渲染层与主窗口（UI 层只读取 MergeSim 状态与事件流）。
特性：
  · 固定步长 FixedTickRunner(60Hz) 驱动 MergeSim；全部球休眠时自动降频、暂停/隐藏时彻底停表零 CPU
  · 挤压拉伸（Squash & Stretch）软弹形变 + 动态微表情（下落惊讶 / 合成开心 / 委屈流汗 / Fever 星星眼）+ 1% 闪光形态
  · 4 种容器几何渲染（经典方缸 / 宽口花盆 / 沙漏窄颈 / 摇摆小船实时倾斜坐标系）
  · Fever 能量槽 + 冷却 + 1.2s 平滑回弹 + 2.5s 红线宽限期清晰可视化
  · 标准配额（魔法锤1 / 摇一摇左·右1 / 换一颗2 / 彩虹万能球1）与纯净零道具模式一键切换
  · 局域网同种对决（0.5s 缩略快照侧边栏 + 捣蛋模式送冰球）、2 分钟限时冲分、20 关谜题模式、回放挑战卡
  · 完整 2.0 API 向后兼容（属性/方法委托至 sim）
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTextOption
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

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
from ..fun import OUTLINE, PetGrowth
from ..pet3d import clay_brush, contour_pen
from ..sound import play_game_sfx
from ..theme import T, is_dark
from ..ui import button, label
from . import merge_config as CFG
from .merge_dialogs import MergeCodexDialog, MergeLeaderboardDialog, MergePuzzleDialog
from .merge_sim import MergeBall, MergeSim

MERGE_TIERS = CFG.MERGE_TIERS
MERGE_DIFF_CFG = CFG.MERGE_DIFF_CFG


def paint_merge_ball(
    p: QPainter,
    x: float,
    y: float,
    tier: int,
    angle: float = 0.0,
    scale: float = 1.0,
    frozen: bool = False,
    wardrobe_badge: str | None = None,
    *,
    rainbow: bool = False,
    squash: float = 0.0,
    mood: str = "idle",   # idle | fall | happy | stress | fever
    shiny: bool = False,
) -> None:
    """2.5D 黏土萌宠圆球绘制（支持软弹挤压拉伸、微表情、闪光形态、彩虹万能球与冰冻层）。"""
    _lv, sp, _name, r0, _pts, body_hex, accent_hex = MERGE_TIERS[min(tier, len(MERGE_TIERS) - 1)]
    r = r0 * scale
    body = QColor("#FF8FAB" if rainbow else body_hex)
    acc = QColor("#FFF3BF" if rainbow else accent_hex)
    p.save()
    p.translate(x, y)
    if squash > 0.01:
        sq = math.sin(squash * math.pi) * 0.14
        p.scale(1.0 + sq, 1.0 - sq)
    p.rotate(math.degrees(angle))

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 24))
    p.drawEllipse(QPointF(0, r * 0.08), r * 1.02, r * 0.98)

    if rainbow:
        grad = QLinearGradient(-r, -r, r, r)
        grad.setColorAt(0.0, QColor("#FF6B6B"))
        grad.setColorAt(0.28, QColor("#FFD43B"))
        grad.setColorAt(0.55, QColor("#51CF66"))
        grad.setColorAt(0.80, QColor("#4DABF7"))
        grad.setColorAt(1.0, QColor("#B197FC"))
        p.setPen(QPen(QColor("#FFFFFF"), max(1.6, r * 0.06)))
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(0, 0), r, r)
        rf = QFont()
        rf.setPixelSize(max(10, int(r * 0.78)))
        p.setFont(rf)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(-r, -r, r * 2, r * 2), "🌈", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()
        return

    pen = contour_pen(body, max(1.1, r * 0.042))
    p.setPen(pen)
    if sp in ("cat", "fox", "shiba"):
        for s in (-1, 1):
            ear = QPainterPath(QPointF(s * r * 0.68, -r * 0.54))
            ear.lineTo(s * r * 0.87, -r * 0.96)
            ear.lineTo(s * r * 0.27, -r * 0.85)
            ear.closeSubpath()
            p.setBrush(clay_brush(s * r * 0.55, -r * 0.78, r * 0.3, r * 0.3, body))
            p.drawPath(ear)
    elif sp == "bunny":
        for s in (-1, 1):
            p.setBrush(clay_brush(s * r * 0.36, -r * 0.88, r * 0.24, r * 0.42, body))
            p.drawEllipse(QPointF(s * r * 0.36, -r * 0.85), r * 0.22, r * 0.36)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(acc)
            p.drawEllipse(QPointF(s * r * 0.36, -r * 0.84), r * 0.11, r * 0.22)
            p.setPen(pen)
    elif sp in ("bear", "capy"):
        for s in (-1, 1):
            p.setBrush(clay_brush(s * r * 0.62, -r * 0.72, r * 0.26, r * 0.26, body))
            p.drawEllipse(QPointF(s * r * 0.62, -r * 0.70), r * 0.24, r * 0.24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(acc if sp == "bear" else body.darker(118))
            p.drawEllipse(QPointF(s * r * 0.62, -r * 0.70), r * 0.12, r * 0.12)
            p.setPen(pen)

    p.setPen(pen)
    p.setBrush(clay_brush(0, 0, r, r, body))
    p.drawEllipse(QPointF(0, 0), r, r)

    if sp == "penguin":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(0, r * 0.14), r * 0.72, r * 0.68)
    elif sp in ("fox", "shiba"):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(acc)
        p.drawEllipse(QPointF(0, r * 0.28), r * 0.68, r * 0.48)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 95))
    p.drawEllipse(QPointF(-r * 0.32, -r * 0.42), r * 0.22, r * 0.12)

    # 动态微表情（idle / fall / happy / stress / fever）
    ey = -r * 0.04
    ex = r * 0.32
    if mood == "fever":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFD43B"))
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * ex, ey), max(2.2, r * 0.14), max(2.2, r * 0.14))
    elif mood == "happy" or sp == "capy":
        p.setPen(QPen(QColor("#232026"), max(1.4, r * 0.055), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for s in (-1, 1):
            p.drawLine(QPointF(s * ex - r * 0.12, ey), QPointF(s * ex + r * 0.12, ey))
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232026"))
        er = max(1.8, r * (0.13 if mood == "fall" else 0.11))
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * ex, ey), er, er * 1.08)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(s * ex - er * 0.28, ey - er * 0.28), er * 0.34, er * 0.34)
            p.setBrush(QColor("#232026"))

    for s in (-1, 1):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 130, 155, 125))
        p.drawEllipse(QPointF(s * r * 0.48, ey + r * 0.22), r * 0.15, r * 0.09)

    if mood == "stress":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#74C0FC"))
        p.drawEllipse(QPointF(r * 0.56, -r * 0.26), max(2.0, r * 0.09), max(3.0, r * 0.15))

    if mood == "fall":
        p.setPen(QPen(QColor(OUTLINE), max(1.1, r * 0.045)))
        p.setBrush(QColor("#FFB8A8"))
        p.drawEllipse(QPointF(0, ey + r * 0.24), max(1.8, r * 0.09), max(1.8, r * 0.10))
    elif sp == "penguin":
        p.setPen(QPen(QColor("#C87D00"), max(1.0, r * 0.03)))
        p.setBrush(QColor("#FFB703"))
        p.drawPolygon([QPointF(-r * 0.16, ey + r * 0.14), QPointF(r * 0.16, ey + r * 0.14), QPointF(0, ey + r * 0.34)])
    else:
        p.setPen(QPen(QColor(OUTLINE), max(1.1, r * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        my = ey + r * 0.20
        for s in (-1, 1):
            m = QPainterPath(QPointF(0, my))
            m.quadTo(s * r * 0.08, my + r * 0.12, s * r * 0.16, my)
            p.drawPath(m)

    if tier == 6:
        p.setPen(QPen(QColor("#C85A00"), 1.1))
        p.setBrush(QColor("#FF922B"))
        p.drawEllipse(QPointF(0, -r * 0.68), r * 0.17, r * 0.13)
    elif tier == 7:
        p.setPen(QPen(QColor("#D98200"), 1.3))
        p.setBrush(QColor("#FFE066"))
        cr = QPainterPath(QPointF(-r * 0.28, -r * 0.56))
        cr.lineTo(-r * 0.34, -r * 0.84)
        cr.lineTo(-r * 0.12, -r * 0.70)
        cr.lineTo(0, -r * 0.90)
        cr.lineTo(r * 0.12, -r * 0.70)
        cr.lineTo(r * 0.34, -r * 0.84)
        cr.lineTo(r * 0.28, -r * 0.56)
        cr.closeSubpath()
        p.drawPath(cr)
    elif wardrobe_badge:
        hc = QColor(wardrobe_badge)
        p.setPen(QPen(hc.darker(130), max(1.0, r * 0.04)))
        p.setBrush(clay_brush(0, -r * 0.64, r * 0.34, r * 0.18, hc))
        p.drawEllipse(QPointF(0, -r * 0.66), r * 0.34, r * 0.17)

    if shiny:
        p.setPen(QPen(QColor("#FFE066"), max(1.4, r * 0.06), Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), r * 1.07, r * 1.07)

    if frozen:
        p.setPen(QPen(QColor("#E7F5FF"), max(1.6, r * 0.07)))
        p.setBrush(QColor(116, 192, 252, 130))
        p.drawEllipse(QPointF(0, 0), r * 1.03, r * 1.03)
        p.setPen(QPen(QColor(255, 255, 255, 210), max(1.2, r * 0.05)))
        p.drawLine(QPointF(-r * 0.45, -r * 0.45), QPointF(r * 0.45, r * 0.45))
        p.drawLine(QPointF(-r * 0.45, r * 0.45), QPointF(r * 0.45, -r * 0.45))
    p.restore()


class _TierStrip(QWidget):
    H = 38

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(self.H)
        self.max_tier = 0

    def set_max_tier(self, t: int) -> None:
        if t != self.max_tier:
            self.max_tier = t
            self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        dark = is_dark()
        p.setPen(QPen(QColor(255, 255, 255, 36) if dark else QColor(120, 130, 170, 45), 1.0))
        p.setBrush(QColor(255, 255, 255, 16) if dark else QColor(255, 255, 255, 180))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, self.H - 1), 12, 12)
        n = len(MERGE_TIERS)
        step = (w - 28) / max(1, n)
        for i in range(n):
            cx = 14 + step * (i + 0.5)
            cy = self.H * 0.5
            r0 = MERGE_TIERS[i][3]
            sc = min(0.52, (9.5 + i * 0.55) / r0)
            p.save()
            if i > self.max_tier + 1:
                p.setOpacity(0.50)
            paint_merge_ball(p, cx, cy, i, 0.0, sc)
            p.restore()
            if i < n - 1:
                ax = cx + step * 0.5
                p.setPen(QPen(QColor(T["sub"]), 1.2))
                p.drawLine(QPointF(ax - 3, cy - 2.5), QPointF(ax + 1.5, cy))
                p.drawLine(QPointF(ax - 3, cy + 2.5), QPointF(ax + 1.5, cy))
        p.end()


class _MergePetStage(QWidget):
    """合成大萌宠 3.0 物理画布（逻辑全部委托给 MergeSim，完整兼容 2.0 测试属性）。"""
    score_changed = Signal(int, int)
    finished = Signal(int, int)
    tools_changed = Signal()

    W, H = CFG.W, CFG.H
    LEFT, RIGHT, BOTTOM = CFG.LEFT, CFG.RIGHT, CFG.BOTTOM
    DANGER_Y = 88.0
    DROP_Y = CFG.DROP_Y
    GRAVITY = CFG.GRAVITY

    def __init__(self, parent=None, win=None, *, replay_mode: bool = False) -> None:
        super().__init__(parent)
        self.win = win
        self.replay_mode = bool(replay_mode)
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(not self.replay_mode)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.hammer_mode = False
        self.paused = False
        self._shake_t = 0.0
        self._shake_amp = 0.0
        self._keys: set[int] = set()
        self.fx: list[list] = []
        self._vfx_rng = random.Random()  # 独立视觉 RNG（粒子与 1% 闪光形态，绝不碰物理随机流）
        self._shiny_ids: set[int] = set()
        self._finish_emitted = False
        self._sleep_skip = 0

        self._runner = FixedTickRunner(tick_rate=CFG.TICK_RATE)
        self.sim = MergeSim("init", diff="normal")
        self._last_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._step)
        if not self.replay_mode:
            self.reset()

    # ---- 2.0 向后兼容属性委托
    @property
    def diff(self) -> str: return self.sim.diff
    @property
    def daily_mode(self) -> bool: return self.sim.daily_mode
    @property
    def balls(self) -> list[MergeBall]: return self.sim.balls
    @property
    def aim_x(self) -> float: return self.sim.aim_x
    @aim_x.setter
    def aim_x(self, v: float) -> None: self.sim.aim_x = float(v)
    @property
    def cur_tier(self) -> int: return self.sim.cur_tier
    @property
    def next_tier(self) -> int: return self.sim.next_tier
    @property
    def next2_tier(self) -> int: return self.sim.next2_tier
    @property
    def score(self) -> int: return self.sim.score
    @score.setter
    def score(self, v: int) -> None: self.sim.score = int(v)
    @property
    def max_tier(self) -> int: return self.sim.max_tier
    @property
    def fever_s(self) -> float: return self.sim.fever_s
    @fever_s.setter
    def fever_s(self, v: float) -> None: self.sim.fever_s = float(v)
    @property
    def hammer_left(self) -> int: return self.sim.hammer_left
    @property
    def shake_left(self) -> int: return self.sim.shake_left
    @property
    def swap_left(self) -> int: return self.sim.swap_left
    @property
    def running(self) -> bool: return self.sim.running
    @running.setter
    def running(self, v: bool) -> None: self.sim.running = bool(v)
    @property
    def game_over(self) -> bool: return self.sim.game_over

    def _danger_y(self) -> float:
        return self.sim.danger_y()

    def _shrink_factor(self) -> float:
        return self.sim.shrink_factor()

    def compute_landing_y(self, ax: float, r: float) -> float:
        return self.sim.compute_landing_y(ax, r)

    def thaw_nearby(self, mx: float, my: float, merge_r: float) -> int:
        n = self.sim.thaw_nearby(mx, my, merge_r)
        self._drain_events()
        return n

    def _my_wardrobe_info(self) -> tuple[str, str | None]:
        if self.win is None:
            return "", None
        sp = str((getattr(self.win, "fun", None) or {}).get("pet") or "cat")
        g = getattr(self.win, "pet_growth", None)
        if g is None:
            return sp, "#FF922B"
        dye_head = (getattr(g, "dye", None) or {}).get("head")
        if dye_head:
            return sp, str(dye_head)
        wear = getattr(g, "wear", []) or []
        return sp, ("#FF6B8A" if wear else "#FFD43B")

    def _make_seed(self, diff: str, cont: str, daily: bool) -> str:
        if daily:
            return f"daily:{daily_seed_int(f'merge:{cont}:{diff}')}"
        return f"free:{time.time_ns()}:{self._vfx_rng.randrange(1 << 32)}"

    def reset(
        self,
        diff: str | None = None,
        daily_mode: bool | None = None,
        *,
        container: str | None = None,
        pure_mode: bool | None = None,
        timed_mode: bool = False,
        mutators: list[str] | tuple[str, ...] = (),
        puzzle_idx: int | None = None,
        seed_override: str | None = None,
        mode: str | None = None,
    ) -> None:
        d = diff if (diff is not None and diff in MERGE_DIFF_CFG) else self.sim.diff
        dm = bool(daily_mode) if daily_mode is not None else self.sim.daily_mode
        ct = container if (container is not None and container in CFG.MERGE_CONTAINER_BY_ID) else self.sim.container
        pm = self.sim.pure_mode if pure_mode is None else bool(pure_mode)
        seed = seed_override or self._make_seed(d, ct, dm)
        self.sim = MergeSim(
            seed_str=seed, diff=d, daily_mode=dm, container=ct, pure_mode=pm,
            timed_mode=timed_mode, mutators=list(mutators or ()), puzzle_idx=puzzle_idx, mode=mode,
        )
        self._runner.reset()
        self.fx.clear()
        self._shiny_ids.clear()
        self.hammer_mode = False
        self.paused = False
        self._shake_t = 0.0
        self._finish_emitted = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._last_t = time.monotonic()
        if not self.replay_mode:
            self._timer.start()
        self.score_changed.emit(0, 0)
        self.tools_changed.emit()
        self.update()

    def attach_sim(self, sim: MergeSim) -> None:
        self.sim = sim
        self.fx.clear()
        self._finish_emitted = True
        self.update()

    def step_replay_fx(self, raw_dt: float) -> None:
        self._drain_events(silent_sfx=True)
        self._advance_fx(raw_dt)
        self.update()

    def stop(self) -> None:
        self.sim.running = False
        self._timer.stop()

    def pause_if_running(self) -> None:
        if self.sim.running and not self.paused and not self.sim.game_over:
            self.paused = True
            self._timer.stop()
            self._runner.reset()
            self.tools_changed.emit()
            self.update()

    def hideEvent(self, e) -> None:
        self._timer.stop()
        super().hideEvent(e)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if not self.replay_mode and self.sim.running and not self.paused and not self.sim.game_over and not self.sim.victory:
            self._last_t = time.monotonic()
            self._timer.start()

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
        self.tools_changed.emit()
        self.update()

    def toggle_hammer(self) -> None:
        if not self.sim.running or self.sim.game_over or self.paused or self.sim.hammer_left <= 0:
            return
        self.hammer_mode = not self.hammer_mode
        self.setCursor(Qt.CursorShape.CrossCursor if self.hammer_mode else Qt.CursorShape.ArrowCursor)
        play_game_sfx(self.win, "click", 0.65)
        self.tools_changed.emit()
        self.update()

    def use_shake(self, direction: int = 1) -> bool:
        if self.paused:
            return False
        ok = self.sim.use_shake(direction)
        self._drain_events()
        if ok:
            self.hammer_mode = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.tools_changed.emit()
            self.update()
        return ok

    def use_swap(self) -> bool:
        if self.paused:
            return False
        ok = self.sim.use_swap()
        self._drain_events()
        if ok:
            self.hammer_mode = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.tools_changed.emit()
            self.update()
        return ok

    def use_rainbow(self) -> bool:
        if self.paused:
            return False
        ok = self.sim.arm_rainbow()
        self._drain_events()
        if ok:
            self.tools_changed.emit()
            self.update()
        return ok

    def drop(self, force: bool = False) -> None:
        if self.paused or self.replay_mode:
            return
        ok = self.sim.drop_at(self.sim.aim_x, force=force)
        self._drain_events()
        if ok:
            self.tools_changed.emit()
            self.update()

    def mouseMoveEvent(self, e) -> None:
        if self.replay_mode:
            return
        r = MERGE_TIERS[2 if self.sim.cur_rainbow else self.sim.cur_tier][3]
        px, _py = stage_pos(self, e)
        self.sim.aim_x = self.sim.clamp_drop_x(px, r)
        self.update()

    def mousePressEvent(self, e) -> None:
        if self.replay_mode or self.paused:
            return
        if e.button() == Qt.MouseButton.RightButton:
            if self.sim.swap_left > 0:
                self.use_swap()
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        px, py = stage_pos(self, e)
        if self.hammer_mode and self.sim.hammer_left > 0 and self.sim.running and not self.sim.game_over:
            hit_b = None
            best_d = 1e9
            for b in self.sim.balls:
                d = math.hypot(px - b.x, py - b.y)
                if d <= b.r + 8 and d < best_d:
                    best_d = d
                    hit_b = b
            if hit_b is not None and self.sim.use_hammer_ball(hit_b.ball_id):
                self.hammer_mode = False
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self._drain_events()
                self.tools_changed.emit()
                self.update()
            return
        r = MERGE_TIERS[2 if self.sim.cur_rainbow else self.sim.cur_tier][3]
        self.sim.aim_x = self.sim.clamp_drop_x(px, r)
        self.drop()

    def keyPressEvent(self, e) -> None:
        k = e.key()
        self._keys.add(k)
        if k in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Down, Qt.Key.Key_S):
            self.drop()
        elif k in (Qt.Key.Key_W, Qt.Key.Key_Up):
            if self.sim.rainbow_ready > 0:
                self.use_rainbow()
            elif self.sim.swap_left > 0:
                self.use_swap()
        elif k == Qt.Key.Key_P:
            self.toggle_pause()
        elif k == Qt.Key.Key_Escape and self.hammer_mode:
            self.hammer_mode = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.tools_changed.emit()
            self.update()
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e) -> None:
        self._keys.discard(e.key())
        super().keyReleaseEvent(e)

    def _drain_events(self, *, silent_sfx: bool = False) -> None:
        evs = self.sim.drain_events()
        if not evs:
            return
        budget = vfx_budget(self.win)
        p_mul = float(budget["particles"])
        for ev in evs:
            t = ev["type"]
            if t == "sfx":
                if not silent_sfx:
                    play_game_sfx(self.win, ev["kind"], float(ev.get("vol", 0.6)))
            elif t == "shake":
                if budget["shake"]:
                    self._shake_amp = max(self._shake_amp, float(ev.get("amp", 4.0)) * 0.65)
                    self._shake_t = max(self._shake_t, float(ev.get("dur", 0.2)))
            elif t == "ball_drop":
                # 纯视觉 1% 闪光形态（独立 _vfx_rng，绝不影响物理模拟！）
                if self._vfx_rng.random() < 0.01:
                    bid = int(ev["ball_id"])
                    self._shiny_ids.add(bid)
                    g = getattr(self.win, "pet_growth", None)
                    if g is not None and hasattr(g, "merge_shinies"):
                        g.merge_shinies.add(int(ev["tier"]))
            elif t == "hammer_hit":
                col = MERGE_TIERS[min(ev["tier"], 7)][5]
                for i in range(int(round(12 * p_mul))):
                    a = i / 12.0 * math.tau
                    sp = self._vfx_rng.uniform(70, 175)
                    self.fx.append([ev["x"], ev["y"], math.cos(a) * sp, math.sin(a) * sp - 20, col, 4.2, 0.48, 0.48, "", False])
                self.fx.append([ev["x"], ev["y"] - 8, 0.0, -48.0, "#FF922B", 0.0, 0.8, 0.8, "🪄 破冰!" if ev["frozen"] else "🪄 砰!", True])
            elif t == "thaw":
                for i in range(int(round(8 * p_mul))):
                    a = i / 8.0 * math.tau
                    self.fx.append([ev["x"], ev["y"], math.cos(a) * 110, math.sin(a) * 110 - 20, "#A5D8FF", 3.6, 0.42, 0.42, "", False])
                self.fx.append([ev["x"], ev["y"] - 10, 0.0, -46.0, "#74C0FC", 0.0, 0.85, 0.85, f"💥 解冻 +{ev['bonus']}!", False])
            elif t == "merge":
                col = MERGE_TIERS[min(ev["tier"], 7)][5]
                cnt = int(round((22 if ev["cosmic"] else (14 if ev["combo"] >= 2 else 10)) * p_mul))
                for i in range(cnt):
                    a = i / max(1, cnt) * math.tau + self._vfx_rng.uniform(-0.2, 0.2)
                    sp = self._vfx_rng.uniform(60, 190 if ev["cosmic"] else 160)
                    self.fx.append([ev["x"], ev["y"], math.cos(a) * sp, math.sin(a) * sp - 25, col, self._vfx_rng.uniform(3.2, 6.0), 0.55, 0.55, "", False])
                if ev["cosmic"]:
                    self.fx.append([self.W * 0.5, self.H * 0.34, 0.0, -35.0, "#FFD43B", 0.0, 1.8, 1.8, f"🌌 宇宙大团圆! +{ev['pts']}", True])
                elif ev["fever_just"]:
                    self.fx.append([self.W * 0.5, self.H * 0.36, 0.0, -40.0, "#FFD43B", 0.0, 1.35, 1.35, "🔥 狂热 FEVER ×2 · 微缩8%!", True])
                    if not silent_sfx:
                        play_game_sfx(self.win, "fever", 0.85)
                elif ev["combo"] >= 2:
                    self.fx.append([ev["x"], ev["y"] - 16, 0.0, -56.0, "#FF922B", 0.0, 0.9, 0.9, f"COMBO ×{ev['combo']}! +{ev['pts']}", True])
                    if not silent_sfx:
                        play_game_sfx(self.win, "combo", 0.78)
                else:
                    self.fx.append([ev["x"], ev["y"] - 10, 0.0, -48.0, "#FFD43B", 0.0, 0.72, 0.72, f"+{ev['pts']}", False])
                    if not silent_sfx:
                        play_game_sfx(self.win, "merge", 0.7)
                self.score_changed.emit(self.sim.score, self.sim.max_tier)
                self.tools_changed.emit()
            elif t == "text":
                self.fx.append([ev["x"], ev["y"], 0.0, -42.0, ev["col"], 0.0, 0.9, 0.9, ev["t"], bool(ev.get("big"))])
            elif t in ("gameover", "victory") and not self._finish_emitted:
                self._finish_emitted = True
                self._timer.stop()
                self.finished.emit(int(ev["score"]), int(ev["max_tier"]))

    def _advance_fx(self, raw_dt: float) -> None:
        if self._shake_t > 0.0:
            self._shake_t = max(0.0, self._shake_t - raw_dt)
        nxt = []
        for f in self.fx:
            f[6] -= raw_dt
            if f[6] <= 0:
                continue
            f[0] += f[2] * raw_dt
            f[1] += f[3] * raw_dt
            if not f[8]:
                f[3] += 260.0 * raw_dt
            nxt.append(f)
        self.fx = nxt

    def _step(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.04, max(0.004, now - self._last_t))
        self._last_t = now
        if self.replay_mode or not self.sim.running or self.paused:
            self._timer.stop()
            return
        r_cur = MERGE_TIERS[2 if self.sim.cur_rainbow else self.sim.cur_tier][3]
        if Qt.Key.Key_Left in self._keys or Qt.Key.Key_A in self._keys:
            self.sim.aim_x = self.sim.clamp_drop_x(self.sim.aim_x - 280.0 * raw_dt, r_cur)
        if Qt.Key.Key_Right in self._keys or Qt.Key.Key_D in self._keys:
            self.sim.aim_x = self.sim.clamp_drop_x(self.sim.aim_x + 280.0 * raw_dt, r_cur)

        self._runner.advance(raw_dt, 1, self.sim.step_tick)
        self._drain_events()
        self._advance_fx(raw_dt)
        # 休眠降频省电：所有球完全静止且无特效时跳过每 2 帧重绘
        if self.sim.all_asleep and not self.fx and not self._keys:
            self._sleep_skip = (self._sleep_skip + 1) % 3
            if self._sleep_skip != 0:
                return
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        dark = is_dark()
        sim = self.sim
        dy_line = sim.danger_y()
        sf = sim.shrink_factor()
        my_sp, my_badge = self._my_wardrobe_info()
        cont = CFG.MERGE_CONTAINER_BY_ID[sim.container]

        if self._shake_t > 0.0 and vfx_budget(self.win)["shake"]:
            amp = self._shake_amp * min(1.0, self._shake_t / 0.25)
            p.translate(math.sin(self._shake_t * 62.0) * amp, math.cos(self._shake_t * 53.0) * amp * 0.5)

        bg = QLinearGradient(0, 0, 0, self.H)
        if sim.fever_s > 0:
            bg.setColorAt(0.0, QColor("#362618") if dark else QColor("#FFF3BF"))
            bg.setColorAt(1.0, QColor("#24182E") if dark else QColor("#FFE8CC"))
        elif dark:
            bg.setColorAt(0.0, QColor("#1D2234"))
            bg.setColorAt(1.0, QColor("#151927"))
        else:
            bg.setColorAt(0.0, QColor("#FFF9F2"))
            bg.setColorAt(1.0, QColor("#F3F6FF"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)

        # 摇摆小船围绕底中点做视觉倾斜
        p.save()
        if cont["tiltable"] and sim.boat_tilt_idx != 0:
            p.translate(self.W * 0.5, self.BOTTOM - 60.0)
            p.rotate(sim.boat_tilt_idx * CFG.TILT_STEP_DEG)
            p.translate(-self.W * 0.5, -(self.BOTTOM - 60.0))

        # 容器多边形填充与内壁轮廓（经典/花盆/沙漏/小船）
        segs = cont["segments"]
        poly = QPolygonF([QPointF(segs[0][0], segs[0][1])] + [QPointF(s[2], s[3]) for s in segs])
        border_col = (QColor("#FFD43B") if sim.fever_s > 0 else
                      QColor("#FF922B") if self.hammer_mode else
                      (QColor(255, 255, 255, 55) if dark else QColor(120, 130, 170, 75)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 10) if dark else QColor(255, 255, 255, 140))
        p.drawPolygon(poly)
        p.setPen(QPen(border_col, 3.0 if (sim.fever_s > 0 or self.hammer_mode) else 2.2))
        for x1, y1, x2, y2 in segs:
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # 红线 & Fever 恢复/宽限期提示
        in_grace = (sim.fever_recover_t > 0.0 or sim.fever_grace_t > 0.0)
        danger_cd = sim.danger_countdown_s()
        line_col = QColor("#FCC419") if in_grace else (QColor("#FF5C5C") if danger_cd > 0 else QColor(255, 130, 130, 125))
        p.setPen(QPen(line_col, 2.0 if (danger_cd > 0 or in_grace) else 1.3, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(self.LEFT + 6, dy_line), QPointF(self.RIGHT - 6, dy_line))

        status_txt = ""
        status_col = "#F08C00"
        if self.hammer_mode:
            status_txt, status_col = "🪄 点击任意球敲碎(含冰冻球 · ESC取消)", "#FF922B"
        elif sim.fever_s > 0:
            status_txt, status_col = f"🔥 FEVER ×2 · 微缩8% ({sim.fever_s:.1f}s)", "#F08C00"
        elif sim.fever_recover_t > 0:
            status_txt, status_col = f"🛡️ 平滑恢复中 ({sim.fever_recover_t:.1f}s 安全保护)", "#40C057"
        elif sim.fever_grace_t > 0:
            status_txt, status_col = f"🛡️ 红线宽限保护 ({sim.fever_grace_t:.1f}s 不判负)", "#40C057"
        elif danger_cd > 0:
            status_txt, status_col = f"⚠ 快满啦! {danger_cd:.1f}s", "#FF5C5C"
        if status_txt:
            p.setFont(QFont(self.font().family(), 9, QFont.Weight.Bold))
            p.setPen(QColor(status_col))
            p.drawText(QRectF(self.LEFT, dy_line - 22, self.RIGHT - self.LEFT, 18), status_txt, QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 瞄准虚线与当前球
        if sim.running and not sim.game_over and not sim.victory and not self.hammer_mode and not self.paused and not self.replay_mode:
            tier_c = 2 if sim.cur_rainbow else sim.cur_tier
            r = MERGE_TIERS[tier_c][3]
            ax = sim.clamp_drop_x(sim.aim_x, r)
            land_y = sim.compute_landing_y(ax, r)
            er = r * sf
            p.setPen(QPen(QColor("#74C0FC") if sim.cur_frozen else QColor(T["accent"]).lighter(115), 1.4, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(ax, self.DROP_Y + er), QPointF(ax, land_y))
            p.setBrush(QColor(116, 192, 252, 26) if sim.cur_frozen else QColor(255, 212, 59, 28))
            p.drawEllipse(QPointF(ax, land_y), er, er)
            if (sim.tick - sim._last_drop_tick) >= 18:
                sp_cur = MERGE_TIERS[tier_c][1]
                wb = my_badge if sp_cur == my_sp else None
                paint_merge_ball(p, ax, self.DROP_Y, tier_c, 0.0, sf, frozen=sim.cur_frozen, wardrobe_badge=wb, rainbow=sim.cur_rainbow)
                auto_drop = float(MERGE_DIFF_CFG[sim.diff]["auto_drop"])
                if "auto_drop_all" in sim._mut_set and auto_drop <= 0:
                    auto_drop = 4.0
                if auto_drop > 0 and sim.puzzle_idx is None:
                    rem_r = max(0.0, 1.0 - sim._drop_wait / auto_drop)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(0, 0, 0, 80))
                    p.drawRoundedRect(QRectF(ax - 22, self.DROP_Y + er + 4, 44, 4.5), 2, 2)
                    p.setBrush(QColor("#FF6B6B") if rem_r < 0.35 else QColor("#FFD43B"))
                    p.drawRoundedRect(QRectF(ax - 22, self.DROP_Y + er + 4, 44 * rem_r, 4.5), 2, 2)

        # 绘制所有球（含软弹形变 + 微表情 + 闪光）
        for b in sim.balls:
            sc = sf * (1.0 + 0.16 * math.sin(b.pop * math.pi) if b.pop > 0 else 1.0)
            sp_b = MERGE_TIERS[b.tier][1]
            wb = my_badge if sp_b == my_sp else None
            if sim.fever_s > 0:
                mood = "fever"
            elif b.pop > 0.2:
                mood = "happy"
            elif b.vy > 180.0:
                mood = "fall"
            elif (b.y - b.r * sf) < dy_line + 26.0:
                mood = "stress"
            else:
                mood = "idle"
            paint_merge_ball(
                p, b.x, b.y, b.tier, b.angle, sc, frozen=b.frozen, wardrobe_badge=wb,
                rainbow=b.rainbow, squash=b.squash_t, mood=mood, shiny=(b.ball_id in self._shiny_ids),
            )
        p.restore()

        # 左上角 Fever 能量槽 / 计时器 / 谜题剩余球
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 28, 42, 175) if dark else QColor(255, 255, 255, 218))
        p.drawRoundedRect(QRectF(8, 6, 124, 34), 10, 10)
        ff = QFont(self.font())
        ff.setPixelSize(9)
        ff.setWeight(QFont.Weight.Bold)
        p.setFont(ff)
        if sim.timed_mode:
            p.setPen(QColor("#FA5252" if sim.time_left < 20 else "#F59F00"))
            p.drawText(QRectF(14, 7, 112, 15), f"⏱️ 剩余 {sim.time_left:.1f}s")
        elif sim.puzzle_idx is not None:
            rem_q = max(0, len(CFG.MERGE_PUZZLES[sim.puzzle_idx]["queue"]) - sim.drop_count)
            p.setPen(QColor("#7950F2"))
            p.drawText(QRectF(14, 7, 112, 15), f"🧩 剩{rem_q}球 · 目标Lv.{sim.puzzle_target + 1}")
        else:
            p.setPen(QColor("#F08C00" if sim.fever_s > 0 else T["sub"]))
            ftxt = f"🔥 狂热 {sim.fever_s:.1f}s" if sim.fever_s > 0 else (f"❄️ 冷却 {sim.fever_cd:.0f}s" if sim.fever_cd > 0 else f"⚡ Fever {int(sim.fever_energy)}%")
            p.drawText(QRectF(14, 7, 112, 15), ftxt)
        p.setBrush(QColor(128, 128, 128, 65))
        p.drawRoundedRect(QRectF(14, 24, 110, 9), 4.5, 4.5)
        frac = (sim.fever_s / CFG.FEVER_CFG["duration"]) if sim.fever_s > 0 else (sim.fever_energy / CFG.FEVER_CFG["max_energy"])
        p.setBrush(QColor("#FF922B") if sim.fever_s > 0 else QColor("#FFD43B"))
        p.drawRoundedRect(QRectF(14, 24, 110 * max(0.0, min(1.0, frac)), 9), 4.5, 4.5)

        # 右上角未来 1~2 颗预告卡
        one_prev = "one_preview" in sim._mut_set
        p.setPen(QPen(QColor(255, 255, 255, 55), 1.0))
        p.setBrush(QColor(24, 28, 42, 175) if dark else QColor(255, 255, 255, 218))
        pw = 66 if one_prev else 108
        p.drawRoundedRect(QRectF(self.W - pw - 8, 6, pw, 48), 12, 12)
        p.setFont(ff)
        p.setPen(QColor(T["sub"]))
        p.drawText(QRectF(self.W - pw - 4, 8, 52, 14), "接下来", QTextOption(Qt.AlignmentFlag.AlignCenter))
        nr1 = MERGE_TIERS[sim.next_tier][3]
        paint_merge_ball(p, self.W - pw + 24, 34, sim.next_tier, 0.0, min(0.60, 13.0 / nr1), frozen=sim.next_frozen)
        if not one_prev:
            nr2 = MERGE_TIERS[sim.next2_tier][3]
            p.save()
            p.setOpacity(0.75)
            paint_merge_ball(p, self.W - 34, 34, sim.next2_tier, 0.0, min(0.48, 10.2 / nr2), frozen=sim.next2_frozen)
            p.restore()

        # 粒子与飘字
        for fx_x, fx_y, _vx, _vy, col, r, life, max_l, txt, big in self.fx:
            alpha = max(0.0, min(1.0, life / max(0.01, max_l)))
            p.save()
            p.setOpacity(alpha)
            if txt:
                f = QFont(self.font())
                f.setPixelSize(16 if big else 13)
                f.setWeight(QFont.Weight.Black)
                p.setFont(f)
                rect = QRectF(fx_x - 105, fx_y - 12, 210, 26)
                p.setPen(QColor(OUTLINE))
                p.drawText(rect.translated(0, 1.2), txt, QTextOption(Qt.AlignmentFlag.AlignCenter))
                p.setPen(QColor(col))
                p.drawText(rect, txt, QTextOption(Qt.AlignmentFlag.AlignCenter))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(col))
                p.drawEllipse(QPointF(fx_x, fx_y), r, r)
            p.restore()

        if (not self.replay_mode) and (self.paused or sim.game_over or sim.victory):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(15, 18, 28, 165))
            p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)
            f2 = QFont(self.font())
            f2.setPixelSize(22)
            f2.setWeight(QFont.Weight.Black)
            p.setFont(f2)
            p.setPen(QColor("#FFD43B" if sim.victory else "#FFFFFF"))
            if sim.victory:
                p.drawText(QRectF(0, self.H * 0.36, self.W, 34), "🧩 谜题通关成功!", QTextOption(Qt.AlignmentFlag.AlignCenter))
            elif sim.game_over:
                p.drawText(QRectF(0, self.H * 0.36, self.W, 34), "⏱️ 时间到!" if sim.timed_mode else "🍉 本局结束!", QTextOption(Qt.AlignmentFlag.AlignCenter))
            else:
                p.drawText(QRectF(0, self.H * 0.40, self.W, 34), "⏸ 已暂停合成", QTextOption(Qt.AlignmentFlag.AlignCenter))
            f2.setPixelSize(15)
            p.setFont(f2)
            p.setPen(QColor("#FFD43B"))
            best_name = MERGE_TIERS[min(sim.max_tier, len(MERGE_TIERS) - 1)][2]
            p.drawText(QRectF(0, self.H * 0.47, self.W, 28), f"得分 {sim.score:,} · 最高「{best_name}」", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class _DuelMiniView(QWidget):
    """局域网同种对决：对手容器实时缩略图（0.5s 快照同步，纯 QPainter）。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(62)
        self._snap: dict | None = None
        self._nick = ""

    def set_snapshot(self, nick: str, snap: dict) -> None:
        self._nick = str(nick or "对手")[:10]
        self._snap = dict(snap)
        self.update()

    def clear_snapshot(self) -> None:
        self._nick = ""
        self._snap = None
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = is_dark()
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#FA5252" if self._snap else T["line"]), 1.2))
        p.setBrush(QColor(30, 34, 52, 220) if dark else QColor(255, 245, 245, 235))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 10, 10)
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        if not self._snap:
            p.setPen(QColor(T["sub"]))
            p.drawText(QRectF(10, 0, w - 20, h), "⚔️ 同种对决等待局域网同种好友加入…（点「📤晒卡」发同种挑战给好友即可同步！）",
                       QTextOption(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft))
            p.end()
            return
        sc = int(self._snap.get("score", 0) or 0)
        mt = min(len(MERGE_TIERS) - 1, max(0, int(self._snap.get("max_tier", 0) or 0)))
        over = bool(self._snap.get("over", False))
        p.setPen(QColor("#FA5252" if over else "#FF922B"))
        p.drawText(QRectF(12, 8, w - 108, 22), f"⚔️ 对手 {self._nick}{' (已结束)' if over else ''}")
        p.setPen(QColor(T["text"]))
        p.drawText(QRectF(12, 32, w - 108, 22), f"得分 {sc:,} · 最高 {MERGE_TIERS[mt][2]}")
        # 右侧微型容器缩略图
        bx, by, bw, bh = w - 84, 6, 72, 50
        p.setPen(QPen(QColor(T["line"]), 1.0))
        p.setBrush(QColor(20, 24, 38) if dark else QColor("#FFF9F2"))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 6, 6)
        sx, sy = bw / CFG.W, bh / CFG.H
        p.setPen(Qt.PenStyle.NoPen)
        for item in (self._snap.get("balls") or [])[:28]:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                cx, cy, tier = float(item[0]), float(item[1]), max(0, min(len(MERGE_TIERS) - 1, int(item[2])))
                r = max(2.2, MERGE_TIERS[tier][3] * sx)
                p.setBrush(QColor(MERGE_TIERS[tier][5]))
                p.drawEllipse(QPointF(bx + cx * sx, by + cy * sy), r, r)
        p.end()


class MergePetDialog(Dialog):
    """《🍉 合成大萌宠 3.0》全功能物理合成窗口。"""

    def __init__(self, win, *, challenge_seed: str = "", challenge_cfg: dict | None = None) -> None:
        super().__init__(win, "合成大萌宠 3.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self._settled = False
        self._challenge: dict | None = None
        self._shake_dir = 1
        self._duel_on = False
        self._duel_mischief = False
        self._duel_last_fever = 0
        self._duel_last_t6 = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(5)
        top.addWidget(label("🍉 合成大萌宠 3.0", "dialogTitle"))
        top.addStretch(1)
        self.score_lab = label(f"0 · 最高 {self.g.merge_best}", "cardTitle")
        top.addWidget(self.score_lab)
        self.vfx_btn = QPushButton("", self)
        self.vfx_btn.setObjectName("tab")
        self.vfx_btn.clicked.connect(self._cycle_vfx)
        top.addWidget(self.vfx_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        top.addWidget(self.mute_btn)
        lay.addLayout(top)

        # 4 种容器切换行
        cont_row = QHBoxLayout()
        cont_row.setSpacing(4)
        self.cont_btns: dict[str, QPushButton] = {}
        for c in CFG.MERGE_CONTAINERS:
            b = QPushButton(f"{c['ico']}{c['name'][:2]}", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(c["id"] == "classic")
            b.setToolTip(f"{c['name']}：{c['desc']}" + (f"（自由模式需最高分≥{c['unlock_best']}解锁）" if c["unlock_best"] else ""))
            b.clicked.connect(lambda _=False, cid=c["id"]: self._switch_container(cid))
            cont_row.addWidget(b)
            self.cont_btns[c["id"]] = b
        self.pure_btn = QPushButton("✨纯净", self)
        self.pure_btn.setObjectName("tab")
        self.pure_btn.setCheckable(True)
        self.pure_btn.setToolTip("纯净零道具模式：独立冲刺纯净排行榜")
        self.pure_btn.clicked.connect(self._toggle_pure)
        cont_row.addWidget(self.pure_btn)
        cont_row.addWidget(button("⏱️2分", "", self._start_timed))
        cont_row.addWidget(button("🧩谜题", "", self._open_puzzles))
        cont_row.addStretch(1)
        lay.addLayout(cont_row)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        diff_lay, self.diff_btns = make_diff_buttons(self, self._switch_diff, "normal")
        mode_row.addLayout(diff_lay)
        self.daily_btn = make_daily_btn(self, self._toggle_daily, False)
        mode_row.addWidget(self.daily_btn)
        mode_row.addStretch(1)
        lay.addLayout(mode_row)

        ch_row = QHBoxLayout()
        ch_row.setSpacing(4)
        ch_row.addWidget(button("📅每日挑战", "", lambda: self._start_challenge("daily")))
        ch_row.addWidget(button("🏆每周周赛", "", lambda: self._start_challenge("weekly")))
        self.duel_btn = QPushButton("⚔️同种对决", self)
        self.duel_btn.setObjectName("tab")
        self.duel_btn.setCheckable(True)
        self.duel_btn.setToolTip("开启局域网同种对决：每0.5s同步对手缩略图（可选开启🧊捣蛋模式互相送冰球）")
        self.duel_btn.clicked.connect(self._toggle_duel)
        ch_row.addWidget(self.duel_btn)
        self.ice_btn = QPushButton("🧊捣蛋", self)
        self.ice_btn.setObjectName("tab")
        self.ice_btn.setCheckable(True)
        self.ice_btn.setVisible(False)
        self.ice_btn.setToolTip("开启后触发 Fever 或合出 6 阶大球时给对手送 1 颗冰冻球（关闭则纯同种比拼）")
        self.ice_btn.clicked.connect(self._toggle_mischief)
        ch_row.addWidget(self.ice_btn)
        ch_row.addStretch(1)
        lay.addLayout(ch_row)

        self.duel_view = _DuelMiniView(self)
        self.duel_view.setVisible(False)
        lay.addWidget(self.duel_view)

        self._duel_timer = QTimer(self)
        self._duel_timer.setInterval(500)
        self._duel_timer.timeout.connect(self._broadcast_duel)
        self._live_cb = self._on_live_event
        if hasattr(win, "_arcade_live_listeners"):
            win._arcade_live_listeners.append(self._live_cb)

        self.strip = _TierStrip(self)
        lay.addWidget(self.strip)

        self.stage = _MergePetStage(self, win=win)
        self.stage.score_changed.connect(self._on_score)
        self.stage.finished.connect(self._on_finish)
        self.stage.tools_changed.connect(self._sync_tools)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        tools = QHBoxLayout()
        tools.setSpacing(4)
        self.btn_hammer = button("🪄锤(1)", "", self.stage.toggle_hammer)
        self.btn_shake_l = button("🌪️左摇", "", lambda: self.stage.use_shake(-1))
        self.btn_shake_r = button("右摇🌪️", "", lambda: self.stage.use_shake(1))
        self.btn_swap = button("🔄换(2)", "", self.stage.use_swap)
        self.btn_rainbow = button("🌈彩虹(0)", "", self.stage.use_rainbow)
        self.pause_btn = button("⏸", "", self.stage.toggle_pause)
        self.pause_btn.setStyleSheet("padding: 4px 8px;")
        for b in (self.btn_hammer, self.btn_shake_l, self.btn_shake_r, self.btn_swap, self.btn_rainbow):
            b.setMinimumHeight(28)
            tools.addWidget(b, 1)
        tools.addWidget(self.pause_btn)
        lay.addLayout(tools)

        self.result_lab = label("Fever 能量槽满触发 6s 狂热 + 3.7s 结束防暴毙保护！双金豚王触发宇宙大团圆！", "faint", wrap=True)
        lay.addWidget(self.result_lab)

        foot = QHBoxLayout()
        foot.setSpacing(4)
        foot.addWidget(button("🔄重开", "", self._restart))
        foot.addWidget(button("📖图鉴", "", self._open_codex))
        foot.addWidget(button("📊3.0榜", "", self._open_lb))
        foot.addWidget(button("📤晒卡", "", self._share))
        foot.addWidget(button("🏆全榜", "", lambda: (self._settle_if_needed(), self.win.open_pet_rank())))
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept))
        lay.addLayout(foot)

        self._sync_vfx()
        self._arcade_tools = install_arcade_window_tools(self, self.stage, win, top)
        if challenge_seed:
            cfg = challenge_cfg if isinstance(challenge_cfg, dict) else {}
            self.stage.reset(
                diff=str(cfg.get("diff") or "normal"),
                daily_mode=bool(cfg.get("daily_mode", False)),
                container=str(cfg.get("container") or "classic"),
                pure_mode=bool(cfg.get("pure_mode", False)),
                timed_mode=bool(cfg.get("timed_mode", False)),
                mutators=list(cfg.get("mutators") or ()),
                seed_override=str(challenge_seed),
            )
            self.result_lab.setText("🔥 已载入好友同种物理挑战，一模一样的出球序列等你破纪录！")
        self._sync_tools()

    def boss_pause(self) -> None:
        self.stage.pause_if_running()

    def _sync_vfx(self) -> None:
        self.vfx_btn.setText({"full": "✨全", "simple": "✨简", "off": "✨关"}[get_vfx_level(self.win)])

    def _cycle_vfx(self) -> None:
        order = [k for k, _ in VFX_LEVELS]
        set_vfx_level(self.win, order[(order.index(get_vfx_level(self.win)) + 1) % len(order)])
        self._sync_vfx()

    def _switch_container(self, cid: str) -> None:
        need = CFG.MERGE_CONTAINER_BY_ID[cid]["unlock_best"]
        if need > 0 and self.g.merge_best < need:
            self.result_lab.setText(f"🔒 自由模式解锁「{CFG.MERGE_CONTAINER_BY_ID[cid]['name']}」需要历史最高分 ≥ {need}（每日/每周挑战可免费体验！）")
            for k, b in self.cont_btns.items():
                b.setChecked(k == self.stage.sim.container)
            return
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        for k, b in self.cont_btns.items():
            b.setChecked(k == cid)
        self.strip.set_max_tier(0)
        self.stage.reset(container=cid)

    def _toggle_pure(self) -> None:
        self._settle_if_needed()
        self._settled = False
        self.strip.set_max_tier(0)
        self.stage.reset(pure_mode=self.pure_btn.isChecked())

    def _switch_diff(self, diff: str) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.strip.set_max_tier(0)
        self.stage.reset(diff=diff)

    def _toggle_daily(self, on: bool) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.strip.set_max_tier(0)
        self.stage.reset(daily_mode=on)

    def _start_timed(self) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.strip.set_max_tier(0)
        self.stage.reset(timed_mode=True)
        self.result_lab.setText("⏱️ 2 分钟限时冲分模式：溢出不判负仅扣 120 分，冲刺最高分！")

    def _start_challenge(self, kind: str) -> None:
        self._settle_if_needed()
        self._settled = False
        ch = CFG.daily_merge_challenge() if kind == "daily" else CFG.weekly_merge_challenge()
        self._challenge = ch
        for k, b in self.cont_btns.items():
            b.setChecked(k == ch["container"])
        for k, b in self.diff_btns.items():
            b.setChecked(k == ch["diff"])
        self.daily_btn.setChecked(True)
        self.strip.set_max_tier(0)
        self.stage.reset(
            diff=ch["diff"], daily_mode=True, container=ch["container"],
            mutators=ch["mutators"], seed_override=ch["seed"], mode=kind,
        )
        m_txt = " · ".join(f"{m.ico}{m.name}({m.desc})" for m in ch["mutator_specs"])
        self.result_lab.setText(f"📜 {'每日' if kind == 'daily' else '每周'}挑战：{CFG.MERGE_CONTAINER_BY_ID[ch['container']]['name']} · {m_txt}")

    def _open_puzzles(self) -> None:
        self.stage.pause_if_running()
        dlg = MergePuzzleDialog(self, getattr(self.g, "merge_puzzles", {}))
        if dlg.exec() and dlg.picked_idx is not None:
            self._settle_if_needed()
            self._settled = False
            self._challenge = None
            self.strip.set_max_tier(0)
            self.stage.reset(puzzle_idx=dlg.picked_idx)
            pz = CFG.MERGE_PUZZLES[dlg.picked_idx]
            self.result_lab.setText(f"🧩 谜题 #{pz['num']}「{pz['name']}」：目标合成「{CFG.MERGE_TIERS[pz['target_tier']][2]}」！")

    def _open_codex(self) -> None:
        MergeCodexDialog(self, self.g).exec()

    def _open_lb(self) -> None:
        MergeLeaderboardDialog(self, self.win).exec()

    def _sync_tools(self) -> None:
        st = self.stage
        sim = st.sim
        ok = sim.running and not st.paused and not sim.game_over and not sim.victory
        self.pause_btn.setText("▶" if st.paused else "⏸")
        self.btn_hammer.setText("取消" if st.hammer_mode else f"🪄锤({sim.hammer_left})")
        self.btn_hammer.setEnabled(ok and sim.hammer_left > 0)
        self.btn_shake_l.setEnabled(ok and sim.shake_left > 0)
        self.btn_shake_r.setEnabled(ok and sim.shake_left > 0)
        self.btn_swap.setText(f"🔄换({sim.swap_left})")
        self.btn_swap.setEnabled(ok and sim.swap_left > 0 and not sim.cur_rainbow)
        self.btn_rainbow.setText("🌈就绪!" if sim.cur_rainbow else f"🌈彩({sim.rainbow_ready})")
        self.btn_rainbow.setEnabled(ok and sim.rainbow_ready > 0 and not sim.cur_rainbow)

    def _on_score(self, score: int, max_tier: int) -> None:
        self.score_lab.setText(f"{score:,} · 最高 {max(self.g.merge_best, score):,}")
        self.strip.set_max_tier(max_tier)
        if max_tier == len(MERGE_TIERS) - 1:
            acc = self.g.unlock_arcade_acc("capy_crown")
            if acc:
                self.result_lab.setText(f"👑 合成「至臻金豚王」！🎁 解锁「👑{acc}」!")

    def _on_finish(self, score: int, _max_tier: int) -> None:
        self._settle_if_needed(score)
        self._sync_tools()

    def _settle_if_needed(self, score: int | None = None) -> None:
        sim = self.stage.sim
        # 累计图鉴合成次数
        if hasattr(self.g, "merge_counts"):
            for t_i, cnt in sim.merge_counts.items():
                if cnt > 0:
                    k = str(t_i)
                    self.g.merge_counts[k] = int(self.g.merge_counts.get(k, 0)) + cnt
            sim.merge_counts = {i: 0 for i in range(len(MERGE_TIERS))}
        if sim.cosmic_reunions > 0 and hasattr(self.g, "merge_cosmic"):
            self.g.merge_cosmic += sim.cosmic_reunions
            sim.cosmic_reunions = 0

        sc = sim.score if score is None else score
        if self._settled or (sc <= 0 and not sim.victory):
            return
        self._settled = True
        mul = MERGE_DIFF_CFG[sim.diff]["mul"]
        gain, ups = self.g.record_merge_score(sc, diff_mul=mul)
        first = self.g.claim_daily_game_bonus()

        if hasattr(self.g, "merge_container_bests"):
            prev_cb = int(self.g.merge_container_bests.get(sim.container, 0) or 0)
            if sc > prev_cb:
                self.g.merge_container_bests[sim.container] = sc

        if sim.puzzle_idx is not None and sim.victory and hasattr(self.g, "merge_puzzles"):
            pz = CFG.MERGE_PUZZLES[sim.puzzle_idx]
            rem = max(0, len(pz["queue"]) - sim.drop_count)
            st_n = 3 if rem >= pz["star3_left"] else (2 if rem >= 1 else 1)
            self.g.merge_puzzles[pz["id"]] = max(int(self.g.merge_puzzles.get(pz["id"], 0) or 0), st_n)

        # 成就与 3 款限定装扮（保留 金豚王冠 + 新增 宇宙光环 / 钻豚徽章）
        achs = getattr(self.g, "merge_achievements", set())
        if sim.max_tier >= 7 or sc >= 1200:
            achs.add("mg_capy_king")
            self.g.unlock_arcade_acc("capy_crown")
        if int(getattr(self.g, "merge_cosmic", 0) or 0) >= 1:
            achs.add("mg_cosmic")
            self.g.unlock_arcade_acc("cosmic_halo")
        if sim.diff == "nightmare" and sc >= 1500:
            achs.add("mg_nm_1500")
            self.g.unlock_arcade_acc("diamond_capy")
        if sim.pure_mode and sc >= 1000:
            achs.add("mg_pure_1000")
        if all(int(getattr(self.g, "merge_container_bests", {}).get(c["id"], 0) or 0) >= 500 for c in CFG.MERGE_CONTAINERS):
            achs.add("mg_all_cont")
        if sim.timed_mode and sc >= 800:
            achs.add("mg_timed_800")
        if sum(1 for v in getattr(self.g, "merge_puzzles", {}).values() if int(v or 0) > 0) >= 10:
            achs.add("mg_puzzle_10")
        if len(getattr(self.g, "merge_shinies", set())) >= 1:
            achs.add("mg_shiny_1")

        # 局域网验分榜提交（区分标准/纯净）
        if sim.puzzle_idx is None and hasattr(self.win, "submit_arcade_score"):
            base_bk = self._challenge["board_key"] if self._challenge else ("timed" if sim.timed_mode else f"cont:{sim.container}")
            bkey = f"{base_bk}:{'pure' if sim.pure_mode else 'std'}"
            rep_blob = export_replay(sim, meta={"container": sim.container, "pure": sim.pure_mode}).encode_compact()
            mode_tag = "纯净0道具" if sim.pure_mode else f"道具×{sim.items_used}"
            det = f"{CFG.MERGE_CONTAINER_BY_ID[sim.container]['ico']}Lv.{sim.max_tier + 1} · {mode_tag}"
            self.win.submit_arcade_score("merge", bkey, sc, detail=det, replay_blob=rep_blob, verified="verified")

        self.score_lab.setText(f"{sc:,} · 最高 {self.g.merge_best:,}")
        self.result_lab.setText(f"🎉 结算：{sc:,} 分，+{gain} 经验！" + (" · 🌟今日首胜!" if first else ""))
        if ups > 0 and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()

    def _share(self) -> None:
        sim = self.stage.sim
        sc = max(sim.score, self.g.merge_best) if sim.tick == 0 else sim.score
        best_name = MERGE_TIERS[min(sim.max_tier, len(MERGE_TIERS) - 1)][2]
        qtag = "纯净0道具" if sim.pure_mode else f"道具×{sim.items_used}"
        detail = f"{CFG.MERGE_CONTAINER_BY_ID[sim.container]['ico']}{best_name} · {qtag}"
        rep_blob = export_replay(sim).encode_compact() if sim.tick > 0 else ""
        if hasattr(self.win, "share_game_score"):
            try:
                ok = self.win.share_game_score("merge", sc, detail, replay_blob=rep_blob, seed=sim.seed_str, mode_cfg=dict(sim.cfg))
            except TypeError:
                ok = self.win.share_game_score("merge", sc, detail)
            if ok:
                self.result_lab.setText("📤 回放挑战卡已发送到当前聊天，群友可先看回放再同种应战！")

    def _restart(self) -> None:
        self._settle_if_needed()
        self._settled = False
        self._challenge = None
        self.strip.set_max_tier(0)
        self.stage.reset()

    def _toggle_duel(self) -> None:
        self._duel_on = self.duel_btn.isChecked()
        self.duel_view.setVisible(self._duel_on)
        self.ice_btn.setVisible(self._duel_on)
        if self._duel_on:
            self._duel_last_fever = int(self.stage.sim.fever_ticks_total > 0)
            self._duel_last_t6 = int(self.stage.sim.merge_counts.get(5, 0) + self.stage.sim.merge_counts.get(6, 0))
            self._duel_timer.start()
            self._broadcast_duel()
            self.result_lab.setText("⚔️ 已开启局域网同种对决！点击「📤晒卡」把当前种子发到聊天即可与好友实时同步！")
        else:
            self._duel_timer.stop()
            self._duel_mischief = False
            self.ice_btn.setChecked(False)
            self.duel_view.clear_snapshot()

    def _toggle_mischief(self) -> None:
        self._duel_mischief = self.ice_btn.isChecked()
        self.result_lab.setText("🧊 捣蛋模式已开启：触发 Fever 或合出 6 阶大球时将给对手塞 1 颗冰冻球！" if self._duel_mischief else "⚔️ 已切换为纯同种公平对决（无干扰）。")

    def _broadcast_duel(self) -> None:
        if not self._duel_on or not hasattr(self.win, "broadcast_arcade_live"):
            return
        sim = self.stage.sim
        self.win.broadcast_arcade_live("mg_duel_snap", {
            "seed": sim.seed_str,
            "snap": sim.duel_snapshot(),
        })
        if self._duel_mischief and sim.running and not sim.game_over:
            cur_t6 = int(sim.merge_counts.get(5, 0) + sim.merge_counts.get(6, 0))
            fever_now = 1 if sim.fever_s > 0 else 0
            send_ice = (cur_t6 > self._duel_last_t6) or (fever_now == 1 and self._duel_last_fever == 0)
            self._duel_last_t6 = cur_t6
            self._duel_last_fever = fever_now
            if send_ice:
                self.win.broadcast_arcade_live("mg_duel_ice", {"seed": sim.seed_str})

    def _on_live_event(self, _pid: str, name: str, data: dict) -> None:
        if not self._duel_on or not isinstance(data, dict):
            return
        if str(data.get("seed") or "") != self.stage.sim.seed_str:
            return
        if name == "mg_duel_snap" and isinstance(data.get("snap"), dict):
            self.duel_view.set_snapshot(str(data.get("nick") or "好友"), data["snap"])
        elif name == "mg_duel_ice" and self._duel_mischief:
            self.stage.sim.inject_duel_ice(str(data.get("nick") or "对手"))

    def _cleanup_duel(self) -> None:
        self._duel_timer.stop()
        lst = getattr(self.win, "_arcade_live_listeners", None)
        if isinstance(lst, list) and self._live_cb in lst:
            lst.remove(self._live_cb)

    def closeEvent(self, e) -> None:
        self._cleanup_duel()
        self.stage.stop()
        self._settle_if_needed()
        super().closeEvent(e)

    def accept(self) -> None:
        self._cleanup_duel()
        self.stage.stop()
        self._settle_if_needed()
        super().accept()

    def reject(self) -> None:
        self._cleanup_duel()
        self.stage.stop()
        self._settle_if_needed()
        super().reject()
