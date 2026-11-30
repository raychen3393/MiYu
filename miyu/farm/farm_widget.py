"""
「🌱 萌宠小农场」2.5D 等距黏土画布与完整交互主窗口（第一~三期完整版）。
  · 纯 QPainter 程序化 45° 等距 2.5D 黏土渲染，零外部图片/音频文件
  · 5 种视觉辨识度极高的土地质感 + 8 件农田可见 2.5D 装饰实景绘制
  · 4 阶段生长（种子→发芽→长大→成熟）+ 枯死灰垂 + 巨型 1.6× 光环 + 彩虹/双生/发光稀有变异
  · 第二期局域网社交：拜访好友农场、10 分钟保护盾、偷菜/采露珠、萌宠看家追贼搞笑动画、好友农场抽屉红点
  · 第三期长期内容：农场商店（宠物装扮/染色/道具/装饰/星辉礼盒）、每周赛季 4 榜、办公室合作订单、12 项成就
  · 功耗优化：空闲 1 Hz / 动画 30 FPS / 隐藏或老板键 boss_pause() 立即停表（CPU ≈ 0%）
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTextOption
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..arcade import begin_scaled_paint, install_arcade_window_tools, make_game_mute_btn, stage_pos
from ..dialogs import Dialog, ask
from ..fun import OUTLINE, SPECIES, PetGrowth
from ..pet3d import clay_brush, contour_pen
from ..sound import play_game_sfx
from ..theme import T, is_dark
from ..ui import button, label
from . import farm_config as CFG
from .farm_dialogs import (
    AchievementsDialog, ActivityLogDialog, CodexDialog, CoopOrderDialog, FarmShopDialog, GalleryDialog, SeasonDialog,
    WarehouseDialog,
)
from .farm_model import FarmModel, FarmPlot
from .farm_p2p import FarmP2PService
from .farm_render_crops import paint_crop_on_mound, paint_plot_floating_badge
from .farm_render_scene import build_scenic_backdrop, paint_live_scenic_fx, paint_soil_mound
from .farm_scene3d import fmt_secs, hover_tip, plot_badge, quick_action, sign_text


_fmt_secs = fmt_secs   # 与 3D 画布共用同一份格式化


class _FarmCanvas(QWidget):
    """45° 绘本田园风 2.5D 农田核心画布（静态背景离屏缓存；空闲 1 Hz / 特效 30 FPS / 隐藏 0 Hz）。"""
    plot_clicked = Signal(int)
    plot_hovered = Signal(int)
    quick_action_clicked = Signal(str)

    W, H = 680, 436
    TILE_W = 104.0
    TILE_H = 52.0
    STEP_X = 52.5
    STEP_Y = 26.3
    ORIGIN_X = W * 0.50
    ORIGIN_Y = 178.0

    def __init__(self, model: FarmModel, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self.visit_snap: dict | None = None     # None = 我的农场；dict = 正在拜访的在线好友农场脱敏快照
        self.my_pet_info: dict = {"species": "cat", "name": "萌宠", "level": 1}
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.selected_plot: int | None = None
        self.hover_plot: int = -1
        self.pops: list[dict] = []
        self.particles: list[dict] = []
        self._bounce: dict[int, float] = {}
        self._chase: dict | None = None         # 萌宠看家追贼搞笑动画状态
        self._last_fx_t = time.monotonic()
        self._phase = 0.0
        self._bg_cache_key: tuple | None = None
        self._bg_pixmap = None
        self._quick_btn_rect: QRectF | None = None
        self._quick_btn_act: str = ""
        self._quick_btn_hover: bool = False

        # 空闲 1 Hz 定时器（倒计时与轻微呼吸）
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._on_idle_tick)

        # 交互/特效 30 FPS 定时器（按需启动，动画播完自动回落 1 Hz）
        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(33)
        self._fx_timer.timeout.connect(self._on_fx_tick)

    def start_idle(self) -> None:
        if not self._idle_timer.isActive():
            self._idle_timer.start()

    def stop_timers(self) -> None:
        self._idle_timer.stop()
        self._fx_timer.stop()

    def _wake_fx(self) -> None:
        self._last_fx_t = time.monotonic()
        if not self._fx_timer.isActive():
            self._fx_timer.start()

    def _on_idle_tick(self) -> None:
        self._phase = (self._phase + 0.55) % math.tau
        self.model.check_runtime_clock()
        self.update()

    def _on_fx_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.06, max(0.01, now - self._last_fx_t))
        self._last_fx_t = now
        self._phase = (self._phase + dt * 3.4) % math.tau

        for k in list(self._bounce.keys()):
            self._bounce[k] -= dt
            if self._bounce[k] <= 0:
                self._bounce.pop(k, None)

        kept_p = []
        for pop in self.pops:
            pop["life"] -= dt
            pop["y"] -= 34.0 * dt
            if pop["life"] > 0:
                kept_p.append(pop)
        self.pops = kept_p

        kept_pt = []
        for pt in self.particles:
            pt["life"] -= dt
            pt["x"] += pt["vx"] * dt
            pt["y"] += pt["vy"] * dt
            pt["vy"] += 220.0 * dt
            if pt["life"] > 0:
                kept_pt.append(pt)
        self.particles = kept_pt

        if self._chase is not None:
            self._chase["t"] += dt
            if self._chase["t"] >= self._chase["dur"]:
                self._chase = None

        self.update()
        if not self.pops and not self.particles and not self._bounce and self._chase is None:
            self._fx_timer.stop()

    def _active_unlocked(self) -> int:
        if self.visit_snap is not None:
            return max(9, min(CFG.MAX_PLOTS, int(self.visit_snap.get("unlocked", 9) or 9)))
        return self.model.unlocked_plots()

    def grid_dim(self) -> int:
        return 4 if self._active_unlocked() > 9 else 3

    def _plot_rc(self, idx: int) -> tuple[int, int]:
        if idx < 9:
            return idx // 3, idx % 3
        ring = ((0, 3), (1, 3), (2, 3), (3, 0), (3, 1), (3, 2), (3, 3))
        return ring[idx - 9]

    def plot_center(self, idx: int) -> tuple[float, float]:
        r, c = self._plot_rc(idx)
        dim = self.grid_dim()
        oy = self.ORIGIN_Y + (26.0 if dim == 3 else 0.0)
        sx = self.ORIGIN_X + (c - r) * self.STEP_X
        sy = oy + (c + r) * self.STEP_Y
        return sx, sy

    def _plot_at(self, px: float, py: float) -> int:
        unlocked = self._active_unlocked()
        n_show = 16 if unlocked > 9 else 9
        hw, hh = self.TILE_W * 0.5, self.TILE_H * 0.5
        for idx in range(min(CFG.MAX_PLOTS, n_show) - 1, -1, -1):
            cx, cy = self.plot_center(idx)
            if abs(px - cx) / hw + abs(py - cy) / hh <= 1.02:
                return idx
        return -1

    def trigger_plot_fx(self, idx: int, text: str, col: str = "#FFD43B", *, burst: bool = False,
                        big: bool = False) -> None:
        cx, cy = self.plot_center(idx)
        self._bounce[idx] = 0.28
        self.pops.append({"x": cx, "y": cy - 22.0, "text": text, "col": col,
                          "life": 1.45 if big else 1.05, "max_life": 1.45 if big else 1.05, "big": big})
        if burst:
            cols = ("#FFD43B", "#FF6B8A", "#51CF66", "#74C0FC", "#CC5DE8") if big else (col, "#FFF3BF", "#FFFFFF")
            cnt = 18 if big else 9
            for i in range(cnt):
                a = i / cnt * math.tau
                sp = 95.0 if big else 65.0
                self.particles.append({
                    "x": cx, "y": cy - 10.0,
                    "vx": math.cos(a) * sp, "vy": math.sin(a) * sp - 55.0,
                    "col": cols[i % len(cols)], "r": 4.2 if big else 3.0,
                    "life": 0.65 if big else 0.45, "max_life": 0.65 if big else 0.45,
                })
        self._wake_fx()

    def trigger_chase_fx(self, guard_species: str, guard_name: str, thief_nick: str, fine: int) -> None:
        """播放萌宠看家追赶小偷的搞笑动画（30 FPS，持续 2.6 秒后自动回落 1 Hz）。"""
        self._chase = {
            "t": 0.0,
            "dur": 2.6,
            "sp": guard_species if guard_species in SPECIES else "cat",
            "gname": str(guard_name or "守护宠")[:10],
            "thief": str(thief_nick or "小偷")[:10],
            "fine": int(fine),
        }
        self._wake_fx()

    def mouseMoveEvent(self, e) -> None:
        px, py = stage_pos(self, e)
        qb_h = bool(self._quick_btn_rect is not None and self._quick_btn_rect.contains(QPointF(px, py)))
        if qb_h != self._quick_btn_hover:
            self._quick_btn_hover = qb_h
            self.update()
        hit = -1 if qb_h else self._plot_at(px, py)
        if hit != self.hover_plot:
            self.hover_plot = hit
            self.plot_hovered.emit(hit)
            self.update()

    def leaveEvent(self, _e) -> None:
        changed = False
        if self._quick_btn_hover:
            self._quick_btn_hover = False
            changed = True
        if self.hover_plot != -1:
            self.hover_plot = -1
            self.plot_hovered.emit(-1)
            changed = True
        if changed:
            self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            return
        px, py = stage_pos(self, e)
        if self._quick_btn_rect is not None and self._quick_btn_act and self._quick_btn_rect.contains(QPointF(px, py)):
            self.quick_action_clicked.emit(self._quick_btn_act)
            return
        hit = self._plot_at(px, py)
        if hit >= 0:
            self.selected_plot = hit
            self.plot_clicked.emit(hit)
            self.update()

    # ---------------------------------------------------------------- 绘本田园全景缓存与守护宠铭牌
    def _ensure_backdrop(self, dark: bool, decor_eq: dict[str, str], sign: str, grid_dim: int):
        key = (dark, tuple(sorted(decor_eq.items())), sign, grid_dim, self.W, self.H)
        if self._bg_cache_key != key or self._bg_pixmap is None:
            oy = self.ORIGIN_Y + (26.0 if grid_dim == 3 else 0.0)
            self._bg_pixmap = build_scenic_backdrop(
                self.W, self.H, dark, decor_eq, sign,
                grid_dim, self.ORIGIN_X, oy, self.STEP_X, self.STEP_Y, self.TILE_W, self.TILE_H,
                base_font=self.font(),
            )
            self._bg_cache_key = key
        return self._bg_pixmap

    def _paint_guard_pet_tag(self, p: QPainter, pet_info: dict) -> None:
        """拜访好友时在萌宠小窝上方显示看门宠抓贼率小铭牌。"""
        name = str(pet_info.get("name") or "守护宠")[:8]
        lv = max(1, int(pet_info.get("level", 1) or 1))
        prob = int(round(CFG.guard_catch_prob(lv) * 100))
        tag_r = QRectF(330, 88, 114, 20)
        p.save()
        p.setPen(QPen(QColor(255, 255, 255, 160), 1.0))
        p.setBrush(QColor(28, 34, 48, 205))
        p.drawRoundedRect(tag_r, 9, 9)
        f = QFont(self.font())
        f.setPixelSize(9)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#FFD43B"))
        p.drawText(tag_r, f"🐾{name} 抓贼{prob}%", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()

    def _paint_chase_anim(self, p: QPainter) -> None:
        """萌宠追赶小偷的搞笑过场动画（30 FPS）：小偷抱头鼠窜 + 2.5D 守护宠狂追 + 尘土 + 搞笑气泡。"""
        ch = self._chase
        if ch is None:
            return
        k = min(1.0, ch["t"] / max(0.1, ch["dur"]))
        y_base = self.H * 0.56
        thief_x = 120.0 + k * (self.W - 140.0)
        pet_x = thief_x - 68.0 + math.sin(ch["t"] * 18.0) * 6.0
        hop = abs(math.sin(ch["t"] * 14.0)) * 14.0

        p.save()
        # 半透明高光幕布条
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 243, 191, 175) if not is_dark() else QColor(36, 28, 18, 195))
        p.drawRoundedRect(QRectF(24, y_base - 48, self.W - 48, 84), 18, 18)

        # 脚底尘土云
        for i in range(4):
            dx = pet_x - 26 - i * 16
            p.setBrush(QColor(255, 255, 255, max(40, 180 - i * 40)))
            p.drawEllipse(QPointF(dx, y_base + 14), 8 - i, 5 - i * 0.6)

        # 守护宠本体（2.5D 黏土飞奔）
        spec = SPECIES.get(ch["sp"], SPECIES["cat"])
        col = QColor(spec["body"])
        py = y_base - hop
        p.setPen(contour_pen(col, 1.6))
        p.setBrush(clay_brush(pet_x, py, 19, 17, col))
        p.drawEllipse(QPointF(pet_x, py), 19, 16.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232026"))
        p.drawEllipse(QPointF(pet_x + 4, py - 3), 2.5, 2.8)
        p.drawEllipse(QPointF(pet_x + 11, py - 3), 2.5, 2.8)
        # 怒气眉毛
        p.setPen(QPen(QColor("#FA5252"), 2.2))
        p.drawLine(QPointF(pet_x + 2, py - 8), QPointF(pet_x + 8, py - 6))
        p.drawLine(QPointF(pet_x + 13, py - 8), QPointF(pet_x + 9, py - 6))

        # 宠物台词气泡
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.Black)
        p.setFont(f)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FA5252"))
        r1 = QRectF(pet_x - 54, py - 42, 108, 22)
        p.drawRoundedRect(r1, 9, 9)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r1, f"💢 {ch['gname']}:站住!", QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 逃跑的小偷
        ty = y_base - abs(math.cos(ch["t"] * 16.0)) * 10.0
        f_emo = QFont(self.font())
        f_emo.setPixelSize(26)
        p.setFont(f_emo)
        p.setPen(QColor("#1D1D1F"))
        p.drawText(QRectF(thief_x - 20, ty - 20, 40, 40), "🏃", QTextOption(Qt.AlignmentFlag.AlignCenter))

        p.setFont(f)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#343A40"))
        r2 = QRectF(thief_x - 58, ty - 42, 118, 22)
        p.drawRoundedRect(r2, 9, 9)
        p.setPen(QColor("#FFD43B"))
        p.drawText(r2, f"💦 救命 -{ch['fine']}💰!", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()

    # ---------------------------------------------------------------- 饱满土包 + 绘本作物的分层渲染
    def _paint_plot(self, p: QPainter, idx: int, now: float, locked: bool,
                    pub_plot: dict | None, rem_daily_steal: int, dark: bool) -> dict | None:
        """绘制单块饱满土包与作物，返回需滞后绘制到最顶层的悬浮气泡信息。"""
        cx, cy = self.plot_center(idx)
        bounce = self._bounce.get(idx, 0.0)
        hovered = (idx == self.hover_plot)
        selected = (idx == self.selected_plot)

        if locked:
            paint_soil_mound(
                p, cx, cy, self.TILE_W, self.TILE_H, "normal",
                locked=True, unlock_lv=CFG.PLOT_UNLOCK_LEVELS[idx],
                hovered=hovered, selected=selected, phase=self._phase, dark=dark,
            )
            return None

        if pub_plot is not None:
            st = str(pub_plot.get("st") or "empty")
            soil_id = str(pub_plot.get("s") or "normal")
            cid = str(pub_plot.get("c") or "")
            wb_n = int(pub_plot.get("wb_n", 0) or 0)
            ft = str(pub_plot.get("ft") or "")
            paint_soil_mound(
                p, cx, cy, self.TILE_W, self.TILE_H, soil_id,
                hovered=hovered, selected=selected, watered=(wb_n > 0), fertilized=ft,
                phase=self._phase, dark=dark,
            )
            if st == "empty" or cid not in CFG.CROP_BY_ID:
                return None
            oc = str(pub_plot.get("vo") or "normal")
            mut = str(pub_plot.get("vm") or "")
            paint_crop_on_mound(p, cx, cy, cid, st, oc, mut, self._phase, bounce=bounce)

            b = plot_badge(self.model, idx, now, self.visit_snap, rem_daily_steal, pub_plot=pub_plot)
            if b is not None:
                b.update({"cx": cx, "cy": cy})
            return b

        # 自家农场
        pl = self.model.plots[idx]
        soil_id = pl.soil if not pl.empty else pl.last_soil
        watered = (not pl.empty) and (len(pl.watered_stages) > 0 or len(pl.watered_by) > 0)
        paint_soil_mound(
            p, cx, cy, self.TILE_W, self.TILE_H, soil_id,
            hovered=hovered, selected=selected, watered=watered, fertilized=pl.fertilized,
            phase=self._phase, dark=dark,
        )
        if pl.empty:
            return None
        st = pl.stage(now)
        paint_crop_on_mound(p, cx, cy, pl.crop_id, st, pl.outcome, pl.mutation, self._phase, bounce=bounce)

        b = plot_badge(self.model, idx, now, None, rem_daily_steal)
        if b is not None:
            b.update({"cx": cx, "cy": cy})
        return b

    def _paint_quick_action_button(self, p: QPainter, now: float, rem_daily_steal: int) -> None:
        """绘制图二底部的圆润主操作大按钮（⭐一键收获 / 🖐一键偷菜 / 🚫今日已偷满 / 💧一键帮浇）。"""
        q = quick_action(self.model, self.visit_snap, now, rem_daily_steal)
        act = q["act"] if q else ""
        ico = q["ico"] if q else ""
        label_txt = q["label"] if q else ""
        disabled = bool(q and q["disabled"])
        col_top, col_bot = {
            "harvest": (QColor("#8CE99A"), QColor("#2F9E44")),
            "steal": (QColor("#FF922B"), QColor("#E03131")),
            "water": (QColor("#4DABF7"), QColor("#1971C2")),
            "disabled": (QColor("#ADB5BD"), QColor("#6C757D")),
        }.get(q["kind"] if q else "", (QColor("#FFE066"), QColor("#F08C00")))

        if not label_txt:
            self._quick_btn_rect = None
            self._quick_btn_act = ""
            return

        bw, bh = 132.0, 34.0
        rect = QRectF((self.W - bw) * 0.5, self.H - 42.0, bw, bh)
        self._quick_btn_rect = rect
        self._quick_btn_act = act

        p.save()
        if self._quick_btn_hover and not disabled:
            rect = rect.adjusted(-2, -1.5, 2, 1.5)
        # 外发光底影
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 75))
        p.drawRoundedRect(rect.translated(0, 3), 17, 17)

        g = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
        g.setColorAt(0.0, col_top)
        g.setColorAt(1.0, col_bot)
        p.setPen(QPen(QColor("#FFF9DB") if not disabled else QColor("#DEE2E6"), 2.2))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(rect, 17, 17)

        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Black)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect, f"{ico} {label_txt}", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()

    def _paint_day_tint(self, p: QPainter, now: float) -> None:
        """2D 画面不逐个重画作物，只叠一层随游戏时刻变化的天色。"""
        h = CFG.game_hour(now)
        # (时刻, r, g, b, alpha)：清晨粉、正午无、黄昏橙紫、夜里深蓝
        keys = ((0.0, 24, 32, 86, 96), (4.8, 24, 32, 86, 96), (6.0, 255, 176, 160, 46), (7.6, 255, 230, 200, 0),
                (16.4, 255, 230, 200, 0), (18.0, 255, 132, 84, 58), (19.3, 120, 90, 190, 70), (21.0, 24, 32, 86, 96),
                (24.0, 24, 32, 86, 96))
        for i in range(len(keys) - 1):
            a, b = keys[i], keys[i + 1]
            if a[0] <= h <= b[0]:
                u = (h - a[0]) / max(1e-6, b[0] - a[0])
                u = u * u * (3 - 2 * u)
                c = [a[k] + (b[k] - a[k]) * u for k in range(1, 5)]
                break
        else:
            c = [0, 0, 0, 0]
        if c[3] < 2:
            return
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(int(c[0]), int(c[1]), int(c[2]), int(c[3])))
        p.drawRect(QRectF(0, 0, self.W, self.H))
        p.restore()

    def _paint_tier_chip(self, p: QPainter, now: float) -> None:
        lv = int(self.visit_snap.get("level", 1) or 1) if self.visit_snap is not None else self.model.level
        h = CFG.game_hour(now)
        txt = f"Lv.{lv} {CFG.estate_tier_name(lv)} · {CFG.game_phase(now)} {int(h):02d}:{int((h % 1) * 60):02d}"
        p.save()
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(txt) + 18
        r = QRectF(8, 8, w, 20)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 18, 16, 150))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(QColor("#FFE8A3"))
        p.drawText(r, txt, QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        now = time.time()
        dark = is_dark()
        fc = CFG.daily_forecast()

        decor_eq = (self.visit_snap.get("decor_eq") or {}) if self.visit_snap is not None else self.model.decor_equipped
        sign = sign_text(self.visit_snap, fc)
        if self.visit_snap is not None:
            guard_pet = self.visit_snap.get("pet") if isinstance(self.visit_snap.get("pet"), dict) else {"species": "cat", "name": "萌宠", "level": 1}
        else:
            guard_pet = self.my_pet_info

        # 1) 离屏缓存静态田园全景背景
        dim = self.grid_dim()
        bg_pm = self._ensure_backdrop(dark, decor_eq, sign, dim)
        p.drawPixmap(0, 0, bg_pm)

        # 2) 动态轻盈田园点缀（青烟、游鱼、风车、萤火虫、窝边守田萌宠）
        paint_live_scenic_fx(p, self._phase, decor_eq, guard_pet, dark, chase_active=(self._chase is not None))
        if self.visit_snap is not None:
            self._paint_guard_pet_tag(p, guard_pet)

        # 2.5) 4.4 游戏内昼夜（与 3D 同一时钟，局域网天色一致）+ 庄园档位小标签
        self._paint_day_tint(p, now)
        self._paint_tier_chip(p, now)

        # 3) 按等距深度（从后向前）绘制饱满土包与分层作物，收集悬浮气泡稍后统一置顶绘制
        unlocked = self._active_unlocked()
        rem_daily_steal = self.model.remaining_daily_steal_total(now=now)
        badges: list[dict] = []
        if self.visit_snap is not None:
            pub_by_idx = {int(pl["i"]): pl for pl in (self.visit_snap.get("plots") or []) if isinstance(pl, dict)}
            n_show = 16 if unlocked > 9 else 9
            order = sorted(range(n_show), key=lambda i: (sum(self._plot_rc(i)), i))
            for idx in order:
                b = self._paint_plot(
                    p, idx, now, locked=(idx >= unlocked),
                    pub_plot=pub_by_idx.get(idx, {"i": idx, "st": "empty", "s": "normal"}) if idx < unlocked else None,
                    rem_daily_steal=rem_daily_steal, dark=dark,
                )
                if b:
                    badges.append(b)
        else:
            n_show = 16 if unlocked > 9 else 9
            order = sorted(range(min(CFG.MAX_PLOTS, n_show)), key=lambda i: (sum(self._plot_rc(i)), i))
            for idx in order:
                b = self._paint_plot(
                    p, idx, now, locked=(idx >= unlocked), pub_plot=None,
                    rem_daily_steal=rem_daily_steal, dark=dark,
                )
                if b:
                    badges.append(b)

        # 4) 统一置顶绘制头顶发光气泡（⭐可摘 / 🖐可偷 / 💧帮浇 / 倒计时），永不被前排高作物遮挡
        for b in badges:
            paint_plot_floating_badge(p, b["cx"], b["cy"], b["kind"], b["text"], self._phase, giant=b["giant"])

        # 5) 底部圆润一键大按钮（图二同款）
        self._paint_quick_action_button(p, now, rem_daily_steal)

        # 6) 粒子与飘字特效
        for pt in self.particles:
            p.save()
            p.setOpacity(max(0.0, min(1.0, pt["life"] / max(0.01, pt["max_life"]))))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pt["col"]))
            p.drawEllipse(QPointF(pt["x"], pt["y"]), pt["r"], pt["r"])
            p.restore()

        for pop in self.pops:
            p.save()
            p.setOpacity(max(0.0, min(1.0, pop["life"] / max(0.01, pop["max_life"]))))
            f = QFont(self.font())
            f.setPixelSize(15 if pop["big"] else 12)
            f.setWeight(QFont.Weight.Black)
            p.setFont(f)
            r = QRectF(pop["x"] - 110, pop["y"] - 12, 220, 24)
            p.setPen(QColor(OUTLINE))
            p.drawText(r.translated(0, 1.1), pop["text"], QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.setPen(QColor(pop["col"]))
            p.drawText(r, pop["text"], QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.restore()

        # 7) 萌宠看家追贼搞笑动画浮层
        if self._chase is not None:
            self._paint_chase_anim(p)

        # 8) 悬停信息浮条（置于天空顶部，绝不遮挡农田和底部按钮）
        tip = hover_tip(self.model, self.visit_snap, self.hover_plot, now, rem_daily_steal, fc)
        if tip:
            p.setPen(QPen(QColor(255, 255, 255, 130), 1.0))
            p.setBrush(QColor(18, 24, 38, 212) if dark else QColor(255, 255, 255, 236))
            p.drawRoundedRect(QRectF(14, 10, self.W - 28, 25), 11, 11)
            ft = QFont(self.font())
            ft.setPixelSize(11)
            ft.setWeight(QFont.Weight.DemiBold)
            p.setFont(ft)
            p.setPen(QColor("#F8F9FA") if dark else QColor("#212529"))
            p.drawText(QRectF(22, 10, self.W - 44, 25), tip,
                       QTextOption(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter))
        p.end()


def _make_canvas(model, win, parent):
    """优先使用 3D 卡通画布（本机支持且未关闭时），否则使用 2D 绘本画布；3D 运行中出错会在原位自动切回 2D。"""
    try:
        from .farm_canvas3d import FarmStage3D, farm3d_available
        ok, _why = farm3d_available(win)
        if ok:
            return FarmStage3D(model, win, _FarmCanvas, parent)
    except Exception:                                   # noqa: BLE001
        pass
    return _FarmCanvas(model, parent)


class FarmDialog(Dialog):
    """「🌱 萌宠小农场」主窗口（完整单机 + 局域网社交偷菜 + 商店/赛季/合作订单/成就）。"""

    def __init__(self, win, visit_peer: str | None = None) -> None:
        super().__init__(win, "萌宠小农场")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        # 优先共享 MainWindow 常驻 farm_model / farm_p2p（单测/独立调用时安全回退）
        if getattr(win, "farm_model", None) is not None:
            self.model: FarmModel = win.farm_model
        else:
            raw = win.store.load_farm() if getattr(win, "store", None) is not None else {}
            self.model = FarmModel(raw)
        self.p2p: FarmP2PService | None = getattr(win, "farm_p2p", None)

        self.selected_crop: str = "radish"
        self.selected_soil: str | None = None
        self.selected_tier: str = "all"
        self.visiting_pid: str | None = None
        self._dirty = False
        self._drawer_open = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(1500)
        self._save_timer.timeout.connect(self._flush_save)

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(10)

        # ================================ 左侧主农田区域
        main_col = QWidget(self)
        lay = QVBoxLayout(main_col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # ---- 顶栏：等级/经验、金币、天象、好友抽屉、缩放/透明度/静音
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(label("🌱 萌宠小农场 2.0", "dialogTitle"))
        self.lv_lab = label("", "cardTitle")
        top.addWidget(self.lv_lab)
        self.xp_bar = QProgressBar(self)
        self.xp_bar.setObjectName("fileProgress")
        self.xp_bar.setFixedSize(72, 10)
        self.xp_bar.setTextVisible(False)
        top.addWidget(self.xp_bar)
        self.gold_lab = label("", "cardTitle")
        top.addWidget(self.gold_lab)
        top.addStretch(1)
        self.weather_lab = label("", "fileSub")
        top.addWidget(self.weather_lab)
        self.btn_3d = button("🎨3D", "", self._toggle_3d)
        top.addWidget(self.btn_3d)
        self.friends_btn = button("👥 好友", "", self._toggle_drawer)
        top.addWidget(self.friends_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        top.addWidget(self.mute_btn)
        lay.addLayout(top)

        self.forecast_lab = label("", "faint", wrap=True)
        lay.addWidget(self.forecast_lab)

        # ---- 拜访模式横幅（默认隐藏）
        self.visit_bar = QFrame(self)
        self.visit_bar.setObjectName("plainCard")
        vbl = QHBoxLayout(self.visit_bar)
        vbl.setContentsMargins(10, 5, 10, 5)
        vbl.setSpacing(6)
        self.visit_lab = label("", "cardTitle")
        vbl.addWidget(self.visit_lab, 1)
        self.visit_quota_lab = label("", "fileSub")
        vbl.addWidget(self.visit_quota_lab)
        self.btn_visit_steal = button("🖐 一键偷菜", "primary", self._steal_all_visible)
        vbl.addWidget(self.btn_visit_steal)
        vbl.addWidget(button("🔄 刷新", "", self._refresh_visit))
        vbl.addWidget(button("🏠 返回我的农场", "", self._leave_visit))
        self.visit_bar.setVisible(False)
        lay.addWidget(self.visit_bar)

        # ---- 45° 绘本田园风 2.5D 画布
        self.canvas = _make_canvas(self.model, win, self)
        self.canvas.my_pet_info = self._my_pet_info()
        if hasattr(self.canvas, "fell_back"):
            self.canvas.fell_back.connect(self._on_3d_fell_back)
        self.canvas.plot_clicked.connect(self._on_plot_click)
        self.canvas.quick_action_clicked.connect(self._on_canvas_quick_action)
        lay.addWidget(self.canvas, 0, Qt.AlignmentFlag.AlignHCenter)

        # ---- 自家农场专属：土地选择条 + 时长档位筛选 + 种子选购条
        self.own_controls = QWidget(self)
        oc_lay = QVBoxLayout(self.own_controls)
        oc_lay.setContentsMargins(0, 0, 0, 0)
        oc_lay.setSpacing(4)

        soil_row = QHBoxLayout()
        soil_row.setSpacing(4)
        self.soil_btns: dict[str | None, QPushButton] = {}
        auto_b = QPushButton("🔄 续租上次", self)
        auto_b.setObjectName("tab")
        auto_b.setCheckable(True)
        auto_b.setChecked(True)
        auto_b.setCursor(Qt.CursorShape.PointingHandCursor)
        auto_b.setToolTip("重播时自动沿用该地块上次租用的土地等级")
        auto_b.clicked.connect(lambda: self._pick_soil(None))
        soil_row.addWidget(auto_b)
        self.soil_btns[None] = auto_b
        for s in CFG.SOILS:
            b = QPushButton(f"{s.name}", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"Lv.{s.unlock_lv} 解锁 · {s.desc}")
            b.clicked.connect(lambda _=False, sid=s.id: self._pick_soil(sid))
            soil_row.addWidget(b)
            self.soil_btns[s.id] = b
        soil_row.addStretch(1)
        oc_lay.addLayout(soil_row)

        # 6 档时长分组筛选条（方便按当前时间安排选种子）
        tier_row = QHBoxLayout()
        tier_row.setSpacing(3)
        self.tier_btns: dict[str, QPushButton] = {}
        for tid, tlbl in (("all", "全部"),) + tuple((t[0], t[1]) for t in CFG.DURATION_TIERS) + (("special", "🎁限定"),):
            tb = QPushButton(tlbl, self)
            tb.setObjectName("tab")
            tb.setCheckable(True)
            tb.setChecked(tid == self.selected_tier)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            if tid in CFG.TIER_BY_ID:
                tb.setToolTip(CFG.TIER_BY_ID[tid][4])
            tb.clicked.connect(lambda _=False, k=tid: self._pick_tier(k))
            tier_row.addWidget(tb)
            self.tier_btns[tid] = tb
        tier_row.addStretch(1)
        oc_lay.addLayout(tier_row)

        seed_scroll = QScrollArea(self)
        seed_scroll.setWidgetResizable(True)
        seed_scroll.setFixedHeight(62)
        seed_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        seed_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        seed_wrap = QWidget()
        self.seed_lay = QHBoxLayout(seed_wrap)
        self.seed_lay.setContentsMargins(4, 2, 4, 2)
        self.seed_lay.setSpacing(5)
        seed_scroll.setWidget(seed_wrap)
        self.seed_btns: dict[str, QPushButton] = {}
        oc_lay.addWidget(seed_scroll)
        lay.addWidget(self.own_controls)

        # ---- 操作栏第 1 行：核心种收 + 浇水/化肥加速 + 铲除
        act1 = QHBoxLayout()
        act1.setSpacing(5)
        self.btn_harvest_all = button("🧺 一键收获", "primary", self._harvest_all)
        self.btn_water_all = button("💧 一键浇水", "", self._water_all)
        self.btn_fert_all = button("🧪 一键施肥", "", self._fertilize_all)
        self.btn_fert_all.setToolTip("给所有成长中、这一茬还没施过肥的作物施用普通化肥（剩余时间各 -25%），先显示总价再确认")
        self.btn_fert_n = button("🧪 普通化肥", "", lambda: self._fertilize_selected("normal"))
        self.btn_fert_s = button("✨ 高级化肥", "", lambda: self._fertilize_selected("super"))
        self.btn_uproot = button("🧹 铲除", "", self._uproot_selected)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
            act1.addWidget(b)
        act1.addStretch(1)
        lay.addLayout(act1)

        # ---- 操作栏第 2 行：仓库/商店/图鉴/赛季/合作/日志/成就/晒卡/关闭
        act2 = QHBoxLayout()
        act2.setSpacing(5)
        self.btn_warehouse = button("📦 仓库", "", self._open_warehouse)
        self.btn_shop = button("🛒 商店", "", self._open_shop)
        self.btn_codex = button("📖 图鉴", "", self._open_codex)
        act2.addWidget(self.btn_warehouse)
        act2.addWidget(self.btn_shop)
        act2.addWidget(self.btn_codex)
        self.btn_gallery = button("🏛️ 展览馆", "", self._open_gallery)
        self.btn_gallery.setToolTip("个人展览馆：把巨型、变异和高级作物摆出来，好友串门时能看到（最多 24 个展位）")
        act2.addWidget(self.btn_gallery)
        act2.addWidget(button("🏆 赛季", "", self._open_season))
        act2.addWidget(button("🤝 合作", "", self._open_coop))
        act2.addWidget(button("📜 日志", "", self._open_log))
        act2.addWidget(button("🏅 成就", "", self._open_achievements))
        self.btn_share = button("📤 晒卡", "", self._share)
        act2.addWidget(self.btn_share)
        act2.addStretch(1)
        act2.addWidget(button("关闭", "primary", self.accept))
        lay.addLayout(act2)

        self.status_lab = label("Lv.1 脆白萝卜仅需 30 秒即可收获！支持免费浇水、好友帮浇与化肥加速（最快 40% 保底）~", "faint", wrap=True)
        lay.addWidget(self.status_lab)
        root.addWidget(main_col)

        # ================================ 右侧可折叠「好友农场抽屉」
        self.drawer = QFrame(self)
        self.drawer.setObjectName("plainCard")
        self.drawer.setFixedWidth(226)
        dlay = QVBoxLayout(self.drawer)
        dlay.setContentsMargins(10, 10, 10, 10)
        dlay.setSpacing(6)
        dh = QHBoxLayout()
        dh.addWidget(label("👥 好友农场", "cardTitle"), 1)
        dh.addWidget(button("🔄", "", self._refresh_friends, 34))
        dlay.addLayout(dh)
        dlay.addWidget(label("🔴可偷熟菜  ·  💧可帮浇加速(-5%)", "faint", wrap=True))

        f_scroll = QScrollArea(self.drawer)
        f_scroll.setWidgetResizable(True)
        self.f_box = QWidget()
        self.f_lay = QVBoxLayout(self.f_box)
        self.f_lay.setContentsMargins(2, 2, 2, 2)
        self.f_lay.setSpacing(5)
        f_scroll.setWidget(self.f_box)
        dlay.addWidget(f_scroll, 1)

        self.drawer.setVisible(False)
        root.addWidget(self.drawer)

        self._rebuild_seeds()
        self._sync_hud()
        self._rebuild_friends()
        self._arcade_tools = install_arcade_window_tools(self, self.canvas, win, top)
        self._sync_3d_btn()
        if getattr(self.canvas, "fallback_reason", ""):
            self._on_3d_fell_back(self.canvas.fallback_reason)
        self.canvas.start_idle()

        if visit_peer:
            self.visit_friend(visit_peer)

    # ---------------------------------------------------------------- 3D 卡通画面开关
    def _sync_3d_btn(self) -> None:
        try:
            from .farm_canvas3d import farm3d_available
            capable, why = farm3d_available(None)
        except Exception:                               # noqa: BLE001
            capable, why = False, "3D 模块加载失败"
        fun = getattr(self.win, "fun", None)
        wants = not (isinstance(fun, dict) and (fun.get("farm_3d") is False or fun.get("farm_3d_failed")))
        showing = bool(getattr(self.canvas, "is_3d", False))
        self.btn_3d.setEnabled(capable)
        self.btn_3d.setText("🎨3D" if wants and capable else "🎨2D")
        if not capable:
            self.btn_3d.setToolTip(f"3D 卡通画面不可用：{why}（当前使用 2D 绘本画面）")
        elif showing:
            self.btn_3d.setToolTip("当前：3D 卡通画面 · 点击改用 2D 绘本画面（重新打开农场后生效）")
        elif wants:
            self.btn_3d.setToolTip("已选择 3D 卡通画面 · 重新打开农场后生效")
        else:
            self.btn_3d.setToolTip("当前：2D 绘本画面 · 点击改用 3D 卡通画面（重新打开农场后生效）")

    def _toggle_3d(self) -> None:
        fun = getattr(self.win, "fun", None)
        if not isinstance(fun, dict):
            return
        wants = not (fun.get("farm_3d") is False or fun.get("farm_3d_failed"))
        if wants:
            fun["farm_3d"] = False
            self.status_lab.setText("🎨 已改用 2D 绘本画面，关掉农场再打开即可生效~")
        else:
            fun["farm_3d"] = True
            fun.pop("farm_3d_failed", None)
            self.status_lab.setText("🎨 已改用 3D 卡通画面，关掉农场再打开即可生效~")
        self._sync_3d_btn()

    def _on_3d_fell_back(self, reason: str) -> None:
        self.status_lab.setText(f"🎨 3D 画面暂不可用（{reason}），已自动换成 2D 绘本画面，可点顶栏「🎨」重试~")
        if hasattr(self, "btn_3d"):
            self._sync_3d_btn()

    # ---------------------------------------------------------------- 功耗与老板键接口
    def boss_pause(self) -> None:
        """老板键隐藏时停止所有定时器（CPU≈0%），作物按真实时间戳继续成长。"""
        self.canvas.stop_timers()
        self._flush_save()

    def hideEvent(self, e) -> None:
        self.canvas.stop_timers()
        super().hideEvent(e)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.model.check_runtime_clock()
        self._sync_hud()
        self.canvas.start_idle()
        self.canvas.update()

    # ---------------------------------------------------------------- 防抖存档与里程碑联动
    def _mark_dirty(self, immediate: bool = False) -> None:
        self._dirty = True
        self._sync_milestones_to_pet()
        if hasattr(self.win, "farm_mark_dirty"):
            self.win.farm_mark_dirty(immediate=immediate)
            if immediate:
                self._dirty = False
            return
        if immediate:
            self._save_timer.stop()
            self._flush_save()
        else:
            self._save_timer.start()

    def _flush_save(self) -> None:
        if hasattr(self.win, "farm_flush_save"):
            self.win.farm_flush_save()
            self._dirty = False
            return
        if not self._dirty:
            return
        self._dirty = False
        st = getattr(self.win, "store", None)
        if st is not None and hasattr(st, "save_farm"):
            st.save_farm(self.model.to_dict())

    def _sync_milestones_to_pet(self) -> None:
        tk = self.model.stats.get("pending_tickets", 0)
        if tk > 0:
            self.g.tickets += tk
            self.model.stats["pending_tickets"] = 0
        for aid in self.model.unlocked_milestones():
            unlocked = self.g.unlock_arcade_acc(aid)
            if unlocked:
                self.status_lab.setText(f"🎁 恭喜达成农场里程碑！解锁限定装扮「{unlocked}」，快去衣橱试穿吧~")
                if hasattr(self.win, "pr_broadcast"):
                    self.win.pr_broadcast()

    # ---------------------------------------------------------------- P2P 实时事件回调
    def on_p2p_event(self, event_kind: str, payload: dict) -> None:
        if event_kind == "presence":
            self._rebuild_friends()
        elif event_kind == "snapshot":
            if payload.get("pid") == self.visiting_pid:
                self.canvas.visit_snap = payload
                self._sync_visit_banner()
                self.canvas.update()
            self._rebuild_friends()
        elif event_kind == "steal_result":
            msg = str(payload.get("msg") or "")
            self.status_lab.setText(msg)
            if payload.get("caught"):
                self.canvas.trigger_chase_fx(
                    str(payload.get("guard_sp") or "cat"),
                    str(payload.get("guard_name") or "守护宠"),
                    self.p2p.adapter.my_nick() if self.p2p else "我",
                    int(payload.get("paid", payload.get("fine", 0)) or 0),
                )
                play_game_sfx(self.win, "hurt", 0.85)
            elif payload.get("ok"):
                idx = int(payload.get("plot", 0) or 0)
                col = "#E64980" if payload.get("kind") == "dew" else "#51CF66"
                pop_t = "💧 采得露珠!" if payload.get("kind") == "dew" else "🕵️ 顺手+1!"
                self.canvas.trigger_plot_fx(idx, pop_t, col, burst=True)
                play_game_sfx(self.win, "coin", 0.8)
            else:
                play_game_sfx(self.win, "hurt", 0.45)
            self._sync_milestones_to_pet()
            self._sync_visit_banner()
            self._sync_hud()
            self.canvas.update()
        elif event_kind == "host_caught_thief":
            # 有人来偷我家菜被我的守护宠抓住了：若正在自家画面直接播放搞笑追赶动画！
            if self.visiting_pid is None:
                self.canvas.trigger_chase_fx(
                    str(payload.get("guard_sp") or "cat"),
                    str(payload.get("guard_name") or "守护宠"),
                    str(payload.get("thief_nick") or "小偷"),
                    int(payload.get("fine", 0) or 0),
                )
                play_game_sfx(self.win, "combo", 0.75)
            self.status_lab.setText(
                f"🐾 守护宠抓住了来偷菜的 {payload.get('thief_nick', '好友')}，赔偿 +{payload.get('fine', 0)}💰！"
            )
            self._sync_hud()
        elif event_kind == "host_stolen":
            self.status_lab.setText(f"👀 {payload.get('thief_nick', '好友')} 刚从你的农场顺走了一点收获！")
            self.canvas.update()
        elif event_kind == "water_result":
            self.status_lab.setText(str(payload.get("msg") or ""))
            if payload.get("ok"):
                idx = int(payload.get("plot", 0) or 0)
                self.canvas.trigger_plot_fx(idx, f"💧帮浇 +{payload.get('xp', 0)}XP", "#22B8CF", burst=True)
                play_game_sfx(self.win, "coin", 0.7)
            else:
                play_game_sfx(self.win, "hurt", 0.45)
            self._sync_milestones_to_pet()
            self._sync_visit_banner()
            self._sync_hud()
            self.canvas.update()
        elif event_kind == "host_watered":
            idx = int(payload.get("plot", 0) or 0)
            if self.visiting_pid is None:
                self.canvas.trigger_plot_fx(idx, f"💧{payload.get('helper_nick', '好友')}帮浇!", "#22B8CF")
            self.status_lab.setText(f"💧 {payload.get('helper_nick', '好友')} 刚刚帮你浇了水，加速成长！")
            self.canvas.update()
        elif event_kind == "coop_updated":
            self._sync_hud()

    # ---------------------------------------------------------------- 好友农场抽屉与拜访模式
    def _toggle_drawer(self) -> None:
        self._drawer_open = not self._drawer_open
        self.drawer.setVisible(self._drawer_open)
        if self._drawer_open:
            self._refresh_friends()
        self.adjustSize()

    def _refresh_friends(self) -> None:
        if self.p2p is not None:
            self.p2p.announce_presence()
        self._rebuild_friends()

    def _rebuild_friends(self) -> None:
        while self.f_lay.count():
            it = self.f_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        friends = self.p2p.friends_list() if self.p2p is not None else []
        total_red = sum(f["stealable"] for f in friends if f["online"])
        total_wat = sum(f.get("waterable", 0) for f in friends if f["online"])
        badge = ""
        if total_red > 0:
            badge += f" 🔴{total_red}"
        if total_wat > 0:
            badge += f" 💧{total_wat}"
        self.friends_btn.setText(f"👥 好友{badge}" if badge else "👥 好友")

        if not friends:
            self.f_lay.addWidget(label("暂无局域网在线好友开启农场。\n对方打开密语后会自动出现在这里~", "faint", wrap=True))
        else:
            for f in friends:
                card = QFrame(self.f_box)
                card.setObjectName("plainCard")
                vl = QVBoxLayout(card)
                vl.setContentsMargins(8, 6, 8, 6)
                vl.setSpacing(3)
                if f["online"]:
                    marks = ""
                    if f["stealable"] > 0:
                        marks += f" 🔴偷{f['stealable']}"
                    if f.get("waterable", 0) > 0:
                        marks += f" 💧浇{f['waterable']}"
                    vl.addWidget(label(f"🟢 {f['nick']} (Lv.{f['lv']}){marks}", "cardTitle"))
                    if f.get("title"):
                        vl.addWidget(label(f"称号: {f['title']}", "faint"))
                    b = button("🏃 去串门（偷菜/帮浇）", "primary" if (f["stealable"] > 0 or f.get("waterable", 0) > 0) else "",
                               lambda _=False, p=f["pid"]: self.visit_friend(p))
                else:
                    vl.addWidget(label(f"⚫ {f['nick']} (Lv.{f['lv']})", "fileSub"))
                    b = button("🌙 已打烊（离线不可访）", "", lambda: None)
                    b.setEnabled(False)
                vl.addWidget(b)
                self.f_lay.addWidget(card)
        self.f_lay.addStretch(1)

    def visit_friend(self, peer_id: str) -> None:
        if self.p2p is None:
            self.status_lab.setText("⚠️ 当前处于离线测试环境，无法拜访局域网好友。")
            return
        if not self.p2p.adapter.is_peer_online(peer_id):
            self.status_lab.setText("🌙 对方已离线，农场「已打烊」，不能偷菜哦！")
            return
        self.visiting_pid = peer_id
        cached = self.p2p.snapshots.get(peer_id)
        self.canvas.visit_snap = cached
        self.visit_bar.setVisible(True)
        self.own_controls.setVisible(False)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
            b.setEnabled(False)
        self._sync_visit_banner()
        self.p2p.request_snapshot(peer_id)
        self.status_lab.setText("🏃 正在同步好友农场…点击成熟红标可偷菜/采露珠，点击成长中水滴可帮浇水！")
        self.canvas.update()

    def _refresh_visit(self) -> None:
        if self.visiting_pid and self.p2p is not None:
            self.p2p.request_snapshot(self.visiting_pid)

    def _leave_visit(self) -> None:
        self.visiting_pid = None
        self.canvas.visit_snap = None
        self.visit_bar.setVisible(False)
        self.own_controls.setVisible(True)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
            b.setEnabled(True)
        self._sync_hud()
        self.status_lab.setText("🏠 已回到自己的农场！")
        self.canvas.update()

    def _my_pet_info(self) -> dict:
        fun = getattr(self.win, "fun", None)
        sp = fun.get("pet") if isinstance(fun, dict) else "cat"
        return {
            "species": sp if sp in SPECIES else "cat",
            "name": getattr(self.g, "name", "萌宠"),
            "level": max(1, int(getattr(self.g, "level", 1) or 1)),
        }

    def _sync_visit_banner(self) -> None:
        rem_total = self.model.remaining_daily_steal_total()
        if rem_total <= 0:
            self.visit_quota_lab.setText("🚫 今日已偷满")
            self.btn_visit_steal.setText("今日已偷满")
            self.btn_visit_steal.setEnabled(False)
        else:
            self.visit_quota_lab.setText("偷菜不限次数 · 主人保底 50%" if CFG.MAX_STEAL_DAILY_TOTAL <= 0 else f"今日还可偷 {rem_total} 次")
            self.btn_visit_steal.setText("🖐 一键偷菜")
            self.btn_visit_steal.setEnabled(True)
        snap = self.canvas.visit_snap
        if snap is None:
            nick = self.p2p.adapter.peer_nick(self.visiting_pid or "") if self.p2p else "好友"
            self.visit_lab.setText(f"🏃 正在进入 {nick} 的农场…")
            return
        ttl = f" · 「{snap['title']}」" if snap.get("title") else ""
        pr = f" · 🌟+{snap['prestige']}" if int(snap.get("prestige", 0) or 0) > 0 else ""
        self.visit_lab.setText(f"🏡 {snap.get('nick', '好友')} 的农场 (Lv.{snap.get('level', 1)}{ttl}{pr})")

    def _on_canvas_quick_action(self, act: str) -> None:
        if act == "harvest":
            self._harvest_all()
        elif act == "steal_all":
            self._steal_all_visible()
        elif act == "water_all_friend":
            self._water_all_friend()

    def _steal_all_visible(self) -> None:
        if self.visiting_pid is None or self.p2p is None:
            return
        if not self.p2p.adapter.is_peer_online(self.visiting_pid):
            self.status_lab.setText("🌙 好友已离线，农场已打烊，不能偷菜了~")
            return
        ok_cap, cap_msg = self.model.can_attempt_steal()
        if not ok_cap:
            self._sync_visit_banner()
            self.status_lab.setText(f"🚫 {cap_msg}")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        snap = self.canvas.visit_snap or {}
        rem = self.model.remaining_daily_steal_total()
        sent = 0
        for pl in (snap.get("plots") or []):
            if sent >= rem:
                break
            if isinstance(pl, dict) and pl.get("st") == "mature" and pl.get("can"):
                if self.p2p.request_steal(self.visiting_pid, int(pl["i"])):
                    sent += 1
        if sent > 0:
            tail = "" if CFG.MAX_STEAL_DAILY_TOTAL <= 0 else f"（今日剩余 {max(0, rem - sent)} 次）"
            self.status_lab.setText(f"🖐 已向 {sent} 块成熟菜地伸出援手{tail}…")
        else:
            self.status_lab.setText("当前没有可直接偷取的成熟作物（可能在保护期内或已顺满）~")

    def _water_all_friend(self) -> None:
        if self.visiting_pid is None or self.p2p is None:
            return
        if not self.p2p.adapter.is_peer_online(self.visiting_pid):
            self.status_lab.setText("🌙 好友已离线，不能帮浇了~")
            return
        snap = self.canvas.visit_snap or {}
        sent = 0
        for pl in (snap.get("plots") or []):
            if isinstance(pl, dict) and pl.get("can_w"):
                if self.p2p.request_water(self.visiting_pid, int(pl["i"])):
                    sent += 1
        if sent > 0:
            self.status_lab.setText(f"💧 正在帮好友给 {sent} 块农田浇水加速…")
        else:
            self.status_lab.setText("好友当前没有可帮浇的地块啦~")

    # ---------------------------------------------------------------- 界面刷新
    def _pick_soil(self, sid: str | None) -> None:
        self.selected_soil = sid
        for k, b in self.soil_btns.items():
            b.setChecked(k == sid)
        play_game_sfx(self.win, "click", 0.55)

    def _pick_tier(self, tid: str) -> None:
        self.selected_tier = tid
        for k, b in self.tier_btns.items():
            b.setChecked(k == tid)
        self._rebuild_seeds()
        play_game_sfx(self.win, "click", 0.5)

    def _pick_crop(self, cid: str) -> None:
        self.selected_crop = cid
        for k, b in self.seed_btns.items():
            b.setChecked(k == cid)
        cr = CFG.CROP_BY_ID[cid]
        min_s = CFG.SOIL_BY_ID[cr.min_soil]
        mins = max(0.5, cr.grow_secs / 60.0)
        ev_pm = CFG.expected_profit_per_plot(cid, cr.min_soil) / mins
        xp_pm = cr.xp / mins
        self.status_lab.setText(
            f"已选 {cr.ico}{cr.name}（{CFG.TIER_BY_ID[cr.tier][1]} · {_fmt_secs(self.model.crop_grow_secs(cid, self.selected_soil or cr.min_soil))} · "
            f"约 {ev_pm:.1f}💰/分 · {xp_pm:.1f}XP/分 · 最低:{min_s.name}），点空地批量播种！"
        )
        play_game_sfx(self.win, "click", 0.55)

    def _rebuild_seeds(self) -> None:
        while self.seed_lay.count():
            it = self.seed_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.seed_btns.clear()
        fc = CFG.daily_forecast()
        avail = CFG.available_crop_ids(fc["day"])
        card_qss = (
            "QPushButton { padding: 3px 6px; border-radius: 9px; font-size: 11px; font-weight: 600; }"
            "QPushButton:checked { border: 2px solid #40C057; }"
        )
        bankrupt = self.model.is_bankrupt()
        for cid in avail:
            cr = CFG.CROP_BY_ID[cid]
            if self.selected_tier == "special":
                if cr.pool not in ("weekly", "festival"):
                    continue
            elif self.selected_tier != "all" and cr.tier != self.selected_tier:
                continue
            locked = self.model.level < cr.unlock_lv
            mkt = fc["market"].get(cid, 1.0)
            m_ico = "📈" if mkt > 1.0 else ("📉" if mkt < 1.0 else "")
            tag = "免费" if (cid == "radish" and bankrupt) else f"{cr.seed_price}💰·{_fmt_secs(cr.grow_secs)}"
            b = QPushButton(f"{cr.ico}{cr.name}{m_ico}\n{'🔒Lv.' + str(cr.unlock_lv) if locked else tag}", self)
            b.setCheckable(True)
            b.setEnabled(not locked)
            b.setChecked(cid == self.selected_crop)
            b.setFixedHeight(44)
            b.setStyleSheet(card_qss)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            mins = max(0.5, cr.grow_secs / 60.0)
            ev_pm = CFG.expected_profit_per_plot(cid, cr.min_soil) / mins
            b.setToolTip(
                f"{cr.name}（{CFG.RARITY_BY_ID[cr.rarity][1]} · {CFG.TIER_BY_ID[cr.tier][1]}）· "
                f"基础时长 {_fmt_secs(cr.grow_secs)} · 约 {ev_pm:.1f}💰/分 · {cr.xp / mins:.1f}XP/分 · "
                f"最低土地:{CFG.SOIL_BY_ID[cr.min_soil].name} · 熟练Lv.{self.model.mastery_level(cid)}"
            )
            b.clicked.connect(lambda _=False, c=cid: self._pick_crop(c))
            self.seed_lay.addWidget(b)
            self.seed_btns[cid] = b
        self.seed_lay.addStretch(1)

    def _sync_hud(self) -> None:
        m = self.model
        need = CFG.xp_for_next_level(m.level)
        pr_s = f" 🌟+{m.prestige_level}" if m.prestige_level > 0 else ""
        self.lv_lab.setText(f"Lv.{m.level}{pr_s}" + (" (满级)" if m.level >= CFG.FARM_MAX_LEVEL else ""))
        self.xp_bar.setRange(0, max(1, need))
        self.xp_bar.setValue(need if m.level >= CFG.FARM_MAX_LEVEL else min(need, m.xp))
        self.gold_lab.setText(f"💰 {m.gold:,}")

        fc = CFG.daily_forecast()
        self.weather_lab.setText(f"{fc['weather_name']}")
        self.weather_lab.setToolTip(fc["weather_desc"])
        wk_names = "、".join(f"{CFG.CROP_BY_ID[c].ico}{CFG.CROP_BY_ID[c].name}" for c in fc["weekly_crops"])
        up_names = " ".join(f"{CFG.CROP_BY_ID[c].ico}+{int((v - 1) * 100)}%" for c, v in fc["market"].items() if v > 1.0)
        dn_names = " ".join(f"{CFG.CROP_BY_ID[c].ico}{int((v - 1) * 100)}%" for c, v in fc["market"].items() if v < 1.0)
        fest_txt = ""
        if fc["festival_crops"]:
            fn = "、".join(f"{CFG.CROP_BY_ID[c].ico}{CFG.CROP_BY_ID[c].name}" for c in fc["festival_crops"])
            fest_txt = f" · 🎊节日:{fn}"
        ttl = m.active_season_title()
        ttl_txt = f" · 🏆{ttl}" if ttl else ""
        self.forecast_lab.setText(f"📅 本周限定:{wk_names}{fest_txt}{ttl_txt}  |  行情 涨:{up_names} 跌:{dn_names}")

        for s in CFG.SOILS:
            b = self.soil_btns[s.id]
            unlocked = m.level >= s.unlock_lv
            b.setEnabled(unlocked)
            b.setText(s.name if unlocked else f"🔒{s.name}(Lv.{s.unlock_lv})")

        inv_cnt = sum(m.normal_inv.values()) + len(m.special_inv)
        self.btn_warehouse.setText(f"📦 仓库({inv_cnt})" if inv_cnt else "📦 仓库")
        if self.visiting_pid is None:
            self.btn_fert_s.setEnabled(m.level >= CFG.FERT_SUPER_UNLOCK_LV)
            self.btn_fert_s.setText("✨ 高级化肥" if m.level >= CFG.FERT_SUPER_UNLOCK_LV else f"🔒高级肥(Lv.{CFG.FERT_SUPER_UNLOCK_LV})")

    # ---------------------------------------------------------------- 交互动作（自家种收/浇水/施肥 / 好友偷菜/帮浇）
    def _on_plot_click(self, idx: int) -> None:
        if self.visiting_pid is not None:
            if self.p2p is None:
                return
            if not self.p2p.adapter.is_peer_online(self.visiting_pid):
                self.status_lab.setText("🌙 好友刚刚下线，农场已打烊，不能偷菜或帮浇了~")
                return
            snap = self.canvas.visit_snap
            pub = next((x for x in (snap.get("plots") or []) if x.get("i") == idx), None) if snap else None
            if pub and pub.get("st") in ("seed", "sprout", "growing"):
                self.p2p.request_water(self.visiting_pid, idx)
                self.status_lab.setText(f"💧 正在帮好友给 #{idx + 1} 地块浇水…")
            else:
                ok_cap, cap_msg = self.model.can_attempt_steal()
                if not ok_cap:
                    self._sync_visit_banner()
                    self.status_lab.setText(f"🚫 {cap_msg}")
                    play_game_sfx(self.win, "hurt", 0.45)
                    return
                self.p2p.request_steal(self.visiting_pid, idx)
                self.status_lab.setText(f"🕵️ 悄悄伸手摸向 #{idx + 1} 地块…")
            return

        now = time.time()
        if idx >= self.model.unlocked_plots():
            req = CFG.PLOT_UNLOCK_LEVELS[idx]
            self.status_lab.setText(f"🔒 第 {idx + 1} 块地需农场达到 Lv.{req} 自动解锁！")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        pl = self.model.plots[idx]
        if pl.empty:
            ok, msg, info = self.model.plant(idx, self.selected_crop, self.selected_soil, now=now)
            if ok:
                cost_txt = "免费救济!" if info["free_relief"] else f"-{info['cost']}💰"
                self.canvas.trigger_plot_fx(idx, cost_txt, "#74C0FC")
                play_game_sfx(self.win, "build", 0.65)
                self.status_lab.setText(msg)
                self._mark_dirty()
                self._rebuild_seeds()
                self._sync_hud()
            else:
                self.status_lab.setText(f"⚠️ {msg}")
                play_game_sfx(self.win, "hurt", 0.5)
        elif pl.is_mature(now):
            ok, msg, info = self.model.harvest(idx, now=now)
            if ok:
                oc = info.get("outcome")
                big = oc in ("giant", "mutation")
                col = "#CC5DE8" if oc == "mutation" else ("#FFD43B" if oc == "giant" else "#51CF66")
                pop_t = f"🌈 {info.get('fname') or CFG.FORM_NAMES.get(info['form'], '变异')}!" if oc == "mutation" else (
                    "✨ 巨型大丰收!" if oc == "giant" else (f"+{info['xp']} XP" if oc == "dead" else f"+{info['qty']} 果实")
                )
                self.canvas.trigger_plot_fx(idx, pop_t, col, burst=(oc != "dead"), big=big)
                play_game_sfx(self.win, "fever" if oc == "mutation" else ("combo" if oc == "giant" else "coin"), 0.8)
                if big and self.p2p is not None:
                    self.p2p.broadcast_giant_news(info["crop"], info["form"], now=now)
                first = self.g.claim_daily_game_bonus()
                bonus_txt = " · 🌟今日首胜+30积分!" if first else ""
                ach_txt = ""
                if info.get("new_achs"):
                    ach_txt = " · 🏅达成:" + "、".join(a["name"] for a in info["new_achs"])
                self.status_lab.setText(
                    msg + (f" 🎉 升至 Lv.{self.model.level}!" if info.get("level_ups") else "") + bonus_txt + ach_txt
                )
                self._mark_dirty()
                self._rebuild_seeds()
                self._sync_hud()
        else:
            # 点击自家成长中地块：若当前阶段还没浇水，直接免费浇水加速；否则显示剩余时间提示
            ok_w, msg_w, _info_w = self.model.water_plot(idx, now=now)
            if ok_w:
                self.canvas.trigger_plot_fx(idx, "💧 -10%!", "#339AF0", burst=True)
                play_game_sfx(self.win, "pop", 0.7)
                self.status_lab.setText(msg_w)
                self._mark_dirty()
                self._sync_hud()
            else:
                cr = CFG.CROP_BY_ID[pl.crop_id]
                self.status_lab.setText(
                    f"#{idx + 1} {cr.ico}{cr.name} 成长中，剩余 {_fmt_secs(pl.remaining_secs(now))}（可点「🧪 普通/高级化肥」或「🧹 铲除」）"
                )
                play_game_sfx(self.win, "click", 0.45)

    def _water_all(self) -> None:
        res = self.model.water_all()
        if not res:
            self.status_lab.setText("当前所有成长中的地块本阶段都已浇过水啦~")
            return
        for info in res:
            self.canvas.trigger_plot_fx(info["plot"], "💧 -10%", "#339AF0")
        play_game_sfx(self.win, "pop", 0.75)
        self.status_lab.setText(f"💧 一键为 {len(res)} 块农田免费浇水，全部加速 10%！")
        self._mark_dirty()
        self._sync_hud()

    def _fertilize_all(self) -> None:
        """一键施普通化肥：先算总价并弹窗确认，金币不够时按剩余时间从长到短挑买得起的地块。"""
        plan = self.model.fertilize_all_plan("normal")
        if not plan["all"]:
            self.status_lab.setText("没有需要施肥的作物（成长中、且这一茬还没施过肥的地块才能施肥）~")
            return
        if not plan["afford"]:
            cheapest = min(x["cost"] for x in plan["all"])
            self.status_lab.setText(f"⚠️ 金币不足：最便宜的一块也要 {cheapest:,} 💰")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        n_all, n = len(plan["all"]), len(plan["afford"])
        cost = plan["afford_total"]
        text = f"给 {n} 块成长中的作物施用普通化肥（剩余时间各缩短 25%），共花费 {cost:,} 💰。"
        if n < n_all:
            text += (f"\n\n金币不够全部施肥（{n_all} 块共需 {plan['total']:,} 💰），"
                     f"已按剩余时间从长到短挑出买得起的 {n} 块。")
        text += f"\n\n当前金币：{self.model.gold:,} 💰"
        if not ask(self, "🧪 一键施肥", text, yes=f"施肥（-{cost:,}💰）"):
            return
        res = self.model.fertilize_all("normal", plots=[x["plot"] for x in plan["afford"]])
        if not res:
            self.status_lab.setText("⚠️ 施肥没有成功，请刷新后重试（可能作物刚好成熟或金币有变动）")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        for info in res:
            self.canvas.trigger_plot_fx(info["plot"], "🧪 -25%!", "#FFD43B", burst=True)
        spent = sum(int(x["cost"]) for x in res)
        play_game_sfx(self.win, "build", 0.75)
        self.status_lab.setText(f"🧪 一键为 {len(res)} 块农田施用普通化肥，花费 {spent:,} 💰，剩余时间全部缩短 25%！")
        self._mark_dirty()
        self._sync_hud()

    def _fertilize_selected(self, kind: str) -> None:
        idx = self.canvas.selected_plot
        if idx is None:
            self.status_lab.setText("请先点击选中一块正在成长的地块，再点击施肥。")
            return
        ok, msg, info = self.model.fertilize_plot(idx, kind)
        self.status_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok:
            self.canvas.trigger_plot_fx(idx, "✨ -50%!" if kind == "super" else "🧪 -25%!", "#FFD43B", burst=True)
            play_game_sfx(self.win, "combo" if kind == "super" else "build", 0.75)
            self._mark_dirty()
            self._sync_hud()
        else:
            play_game_sfx(self.win, "hurt", 0.45)

    def _harvest_all(self) -> None:
        now = time.time()
        res = self.model.harvest_all(now=now)
        if not res:
            self.status_lab.setText("当前还没有成熟的作物，耐心等一会儿再收吧~")
            return
        big_any = False
        for info in res:
            oc = info.get("outcome")
            big = oc in ("giant", "mutation")
            big_any = big_any or big
            col = "#CC5DE8" if oc == "mutation" else ("#FFD43B" if oc == "giant" else "#51CF66")
            self.canvas.trigger_plot_fx(info["plot"], "✨丰收!" if big else f"+{info.get('qty', 0) or info['xp']}",
                                        col, burst=(oc != "dead"), big=big)
            if big and self.p2p is not None:
                self.p2p.broadcast_giant_news(info["crop"], info["form"], now=now)
        play_game_sfx(self.win, "win" if big_any else "coin", 0.8)
        first = self.g.claim_daily_game_bonus()
        bonus_txt = " · 🌟今日首胜+30积分!" if first else ""
        self.status_lab.setText(f"🧺 一键收获了 {len(res)} 块农田！快去仓库看今日涨价行情出货吧~{bonus_txt}")
        self._mark_dirty()
        self._rebuild_seeds()
        self._sync_hud()

    def _uproot_selected(self) -> None:
        idx = self.canvas.selected_plot
        if idx is None:
            self.status_lab.setText("请先点击选中要铲除的地块。")
            return
        ok, msg = self.model.uproot(idx)
        self.status_lab.setText(msg)
        if ok:
            self.canvas.trigger_plot_fx(idx, "🧹 清空", "#ADB5BD")
            play_game_sfx(self.win, "pop", 0.65)
            self._mark_dirty()
            self._sync_hud()

    # ---------------------------------------------------------------- 子弹窗入口
    def _on_sub_changed(self) -> None:
        self._mark_dirty()
        self._rebuild_seeds()
        self._sync_hud()
        self.canvas.update()

    def _open_warehouse(self) -> None:
        def _on_sold(gold: int) -> None:
            play_game_sfx(self.win, "coin", 0.8)
            self.status_lab.setText(f"💰 卖出收获入账 +{gold:,} 金币！")
            self._on_sub_changed()
        WarehouseDialog(self, self.model, _on_sold).exec()

    def _open_shop(self) -> None:
        FarmShopDialog(self, self.win, self.model, self._on_sub_changed).exec()

    def _open_codex(self) -> None:
        CodexDialog(self, self.model).exec()

    def _open_gallery(self) -> None:
        snap = self.canvas.visit_snap
        if snap is not None:
            nick = self.p2p.adapter.peer_nick(self.visiting_pid or "") if self.p2p else "好友"
            gal = snap.get("gal") if isinstance(snap.get("gal"), list) else []
            GalleryDialog(self, self.model, readonly_list=gal, owner=nick or "好友").exec()
            return

        def _on_change(msg: str) -> None:
            self.status_lab.setText(msg)
            self._on_sub_changed()
        GalleryDialog(self, self.model, _on_change).exec()

    def _open_season(self) -> None:
        if self.p2p is not None:
            self.p2p.announce_presence()
        SeasonDialog(self, self.model, self.p2p).exec()

    def _open_coop(self) -> None:
        CoopOrderDialog(self, self.win, self.model, self.p2p, self._on_sub_changed).exec()

    def _open_log(self) -> None:
        ActivityLogDialog(self, self.model, self.p2p, self.visit_friend).exec()

    def _open_achievements(self) -> None:
        AchievementsDialog(self, self.model).exec()

    def _share(self) -> None:
        detail = f"Lv.{self.model.level} · 巨型 {self.model.stats['giants']} · 变异 {self.model.stats['mutations']}"
        if hasattr(self.win, "share_game_score") and self.win.share_game_score("farm", self.model.gold, detail):
            self.status_lab.setText("📤 「萌宠小农场」成果卡已发送到当前聊天！")

    def closeEvent(self, e) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().closeEvent(e)

    def accept(self) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().accept()

    def reject(self) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().reject()
