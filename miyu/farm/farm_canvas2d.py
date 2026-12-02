"""
「🌱 萌宠小农场」2D 绘本画布（QPainter 程序化 2.5D 黏土渲染）。
  · 3D 画面不可用或关闭时使用；与 3D 共用 farm_scene3d 里的画面状态和文案
  · 功耗：空闲 1 Hz / 动画 30 FPS / 隐藏或老板键时停表
"""

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QTextOption
from PySide6.QtWidgets import (
    QWidget,
)

from ..arcade import begin_scaled_paint, stage_pos
from ..fun import OUTLINE, SPECIES
from ..pet3d import clay_brush, contour_pen
from ..theme import is_dark
from . import farm_config as CFG
from .farm_model import FarmModel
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
    def _ensure_backdrop(self, dark: bool, active_decors: frozenset[str], sign: str, grid_dim: int):
        key = (dark, tuple(sorted(active_decors)), sign, grid_dim, self.W, self.H)
        if self._bg_cache_key != key or self._bg_pixmap is None:
            oy = self.ORIGIN_Y + (26.0 if grid_dim == 3 else 0.0)
            self._bg_pixmap = build_scenic_backdrop(
                self.W, self.H, dark, active_decors, sign,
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

        if self.visit_snap is not None:
            raw_active = self.visit_snap.get("decor_active") if "decor_active" in self.visit_snap else None
            active_decors = frozenset(CFG.active_decor_set(decor_active=raw_active, decor_eq=self.visit_snap.get("decor_eq")))
        else:
            active_decors = frozenset(CFG.active_decor_set(decor_active=self.model.decor_active))
        sign = sign_text(self.visit_snap, fc)
        if self.visit_snap is not None:
            guard_pet = self.visit_snap.get("pet") if isinstance(self.visit_snap.get("pet"), dict) else {"species": "cat", "name": "萌宠", "level": 1}
        else:
            guard_pet = self.my_pet_info

        # 1) 离屏缓存静态田园全景背景
        dim = self.grid_dim()
        bg_pm = self._ensure_backdrop(dark, active_decors, sign, dim)
        p.drawPixmap(0, 0, bg_pm)

        # 2) 动态轻盈田园点缀（青烟、游鱼、风车、摩天轮、孔明灯、萤火罐、窝边守田萌宠）
        paint_live_scenic_fx(p, self._phase, active_decors, guard_pet, dark, chase_active=(self._chase is not None))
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
