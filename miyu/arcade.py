"""
密语 4.1 · 「🎮 萌宠游乐厅 2.0」统一小游戏大厅与共享系统
  · 集中展示全部 4 款 2.5D 萌宠单人小游戏（合成大萌宠 / 接零食 / 云端跳跳乐 / 🌱 萌宠小农场）
  · 统一提供：3 档难度倍率（🟢普通 / 🟠困难 / 🔴噩梦）、🌱每日同种挑战（Daily Seed）、
    🔇独立游戏静音开关、Boss 老板键自动暂停联动、以及 6 款游乐厅专属限定宠物装扮展示
"""
from __future__ import annotations

import hashlib
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QTextOption
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QSlider, QVBoxLayout, QWidget

from .dialogs import Dialog
from .fun import PetGrowth
from .pet3d import clay_brush, contour_pen
from .sound import play_game_sfx
from .theme import T, is_dark
from .ui import button, label

# 统一 3 档难度配置: (id, 显示标签, 奖励倍率, 徽章短名)
DIFFICULTIES: tuple[tuple[str, str, float, str], ...] = (
    ("normal", "🟢 普通", 1.0, "普通"),
    ("hard", "🟠 困难", 1.5, "困难×1.5"),
    ("nightmare", "🔴 噩梦", 2.0, "噩梦×2.0"),
)
DIFF_BY_ID: dict[str, tuple[str, str, float, str]] = {d[0]: d for d in DIFFICULTIES}

# 游乐厅专属限定宠物装扮: (accessory_id, emoji, 中文名, 解锁条件说明)
# 4.5.6：「萌宠保卫战」「萌宠大战捣蛋怪」下线，它们的 8 件装扮变成绝版：
# 已拥有的照常佩戴；没拥有的灰色显示、不再给获取方式。定义（fun.ACCESSORIES）必须保留：
# 好友排行卡验签时会检查对方戴的饰品都认识，删了会让戴这些饰品的好友整张卡被拒。
RETIRED_ACC_HINT = "🏛️ 绝版（小游戏已下线）"
ARCADE_EXCLUSIVE_ACCS: tuple[tuple[str, str, str, str], ...] = (
    ("carrot_hat", "🥕", "萝卜头套", RETIRED_ACC_HINT),
    ("td_crown", "👑", "守卫金冠", RETIRED_ACC_HINT),
    ("syn_halo", "✨", "羁绊星环", RETIRED_ACC_HINT),
    ("owl_goggles", "🦉", "哨兵夜视镜", RETIRED_ACC_HINT),
    ("sun_shades", "🌻", "向日葵墨镜", RETIRED_ACC_HINT),
    ("owl_lantern", "🏮", "萤火提灯", RETIRED_ACC_HINT),
    ("pvz_helmet", "🪖", "坚果头盔", RETIRED_ACC_HINT),
    ("trouble_crown", "😈", "捣蛋霸主冠", RETIRED_ACC_HINT),
    ("capy_crown", "👑", "金豚王冠", "合出金豚王 / ≥1200分"),
    ("cosmic_halo", "🌌", "宇宙光环", "合成大萌宠双金豚大团圆"),
    ("diamond_capy", "💎", "钻豚徽章", "合成大萌宠噩梦≥1500分"),
    ("cloud_wings", "🪽", "云端小翅膀", "跳跳乐≥900 / 接零食≥600"),
    ("nebula_cloak", "🌈", "星云披风", "云端跳跳乐累计60km海拔"),
    ("sky_crown", "👑", "天穹星冠", "云端跳跳乐累计100km海拔"),
    ("straw_hat", "👒", "稻草人草帽", "农场种出稀有变异"),
    ("wheat_pin", "🌾", "丰收麦穗", "农场升到Lv.10"),
    ("harvest_ribbon", "🎀", "丰收丝带", "农场赛季任意榜前3"),
    ("tavern_hat", "🎩", "酒馆之王礼帽", "骗子酒馆真人局赢10场"),
)
RETIRED_ACCS: frozenset[str] = frozenset(a[0] for a in ARCADE_EXCLUSIVE_ACCS if a[3] == RETIRED_ACC_HINT)


def daily_seed_int(game_key: str, day: str | None = None) -> int:
    """每日同种挑战（Daily Seed）：局域网全群好友当天获得完全一致的确定性随机种子。"""
    d = day or time.strftime("%Y-%m-%d")
    raw = hashlib.sha256(f"miyu-arcade-daily-v4:{d}:{game_key}".encode("utf-8")).digest()
    return int.from_bytes(raw[:8], "big")


def is_game_muted(win) -> bool:
    if win is None:
        return False
    fun_cfg = getattr(win, "fun", None)
    return bool(getattr(win, "game_muted", False) or (isinstance(fun_cfg, dict) and fun_cfg.get("game_muted")))


def toggle_game_mute(win) -> bool:
    """切换游乐厅独立静音状态（不影响聊天提示音），返回切换后的 muted 状态。"""
    muted = not is_game_muted(win)
    if win is not None:
        win.game_muted = muted
        fun_cfg = getattr(win, "fun", None)
        if isinstance(fun_cfg, dict):
            fun_cfg["game_muted"] = muted
    return muted


def make_game_mute_btn(win, parent=None) -> QPushButton:
    """创建统一的游乐厅独立静音按钮 🔊 / 🔇（紧凑内边距，绝不裁切图标）。"""
    btn = QPushButton("🔇" if is_game_muted(win) else "🔊", parent)
    btn.setObjectName("tab")
    btn.setStyleSheet("padding: 3px 4px;")
    btn.setFixedWidth(34)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setToolTip("小游戏独立静音开关（不影响聊天消息提示音）")

    def _sync() -> None:
        m = is_game_muted(win)
        btn.setText("🔇" if m else "🔊")
        btn.setChecked(m)

    def _flip() -> None:
        m = toggle_game_mute(win)
        _sync()
        if not m:
            play_game_sfx(win, "click", 0.6)

    btn.setCheckable(True)
    _sync()
    btn.clicked.connect(_flip)
    btn._sync_mute = _sync  # type: ignore[attr-defined]
    return btn


def stage_pos(stage, e) -> tuple[float, float]:
    """将同比例缩放后画布上的鼠标事件坐标精确反投影回逻辑坐标 (0..W, 0..H)。"""
    pos = e.position() if hasattr(e, "position") else e.pos()
    s = max(0.1, float(getattr(stage, "_scale", 1.0) or 1.0))
    return float(pos.x()) / s, float(pos.y()) / s


def begin_scaled_paint(stage, painter: QPainter) -> None:
    """在游戏画布 paintEvent 开头应用同比例矢量缩放，任意缩放下字体与线条保持清晰。"""
    s = float(getattr(stage, "_scale", 1.0) or 1.0)
    if abs(s - 1.0) > 1e-4:
        painter.scale(s, s)


def polish_arcade_buttons(dialog: QWidget) -> None:
    """防文字裁切自检：把所有过窄的固定宽度按钮自动放宽至完整容纳文字与内边距。"""
    try:
        btns = dialog.findChildren(QPushButton)
    except Exception:
        return
    for b in btns:
        txt = b.text() or ""
        if not txt or "\n" in txt:
            continue
        try:
            fm = b.fontMetrics()
            tw = fm.horizontalAdvance(txt)
        except Exception:
            continue
        if not isinstance(tw, (int, float)) or tw <= 0:
            continue
        # 图标单键（如 🔊 / ⏸ / 🔄）留 12px 边距，普通文字按钮留 20px 边距
        pad = 12 if len(txt) <= 2 else 20
        need = int(tw + pad)
        min_w = b.minimumWidth()
        max_w = b.maximumWidth()
        if max_w < 16777215 and max_w < need:
            b.setMinimumWidth(max(min_w, need))
            b.setMaximumWidth(16777215)
        elif min_w > 0 and min_w < need:
            b.setMinimumWidth(need)


class _SliderPopup(QFrame):
    """游乐厅顶栏轻量浮层：用于同比例缩放比例与窗口透明度调节。"""

    def __init__(self, parent, title: str, lo: int, hi: int, cur: int, presets: tuple[int, ...],
                 hint: str, on_change) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("bentoPopup")
        self._on_change = on_change
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.addWidget(label(title, "cardTitle"))
        head.addStretch(1)
        self.val_lab = label(f"{cur}%", "cardTitle")
        head.addWidget(self.val_lab)
        lay.addLayout(head)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(lo, hi)
        self.slider.setSingleStep(5)
        self.slider.setValue(cur)
        self.slider.setFixedWidth(210)
        self.slider.valueChanged.connect(self._emit)
        lay.addWidget(self.slider)

        row = QHBoxLayout()
        row.setSpacing(4)
        for pv in presets:
            pb = QPushButton(f"{pv}%", self)
            pb.setObjectName("tab")
            pb.setStyleSheet("padding: 3px 6px;")
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.clicked.connect(lambda _=False, v=pv: self.slider.setValue(v))
            row.addWidget(pb)
        lay.addLayout(row)
        if hint:
            lay.addWidget(label(hint, "faint"))

    def _emit(self, v: int) -> None:
        self.val_lab.setText(f"{v}%")
        self._on_change(v)


class _ArcadeChromeFilter(QObject):
    """事件过滤器：支持 Ctrl+滚轮 与 拖拽窗口边缘 实时同比例缩放游戏画布。"""

    def __init__(self, dialog, stage, apply_scale_fn, parent=None) -> None:
        super().__init__(parent)
        self.dialog = dialog
        self.stage = stage
        self.apply_scale = apply_scale_fn
        self._in_resize = False
        self._last_prog_ts = 0.0
        self._base_extra_w = 40
        self._base_extra_h = 180

    def mark_prog_resize(self) -> None:
        import time as _t
        self._last_prog_ts = _t.monotonic()

    def capture_chrome_size(self) -> None:
        try:
            dw, dh = self.dialog.width(), self.dialog.height()
            sw, sh = self.stage.width(), self.stage.height()
            if dw > sw >= 100 and dh > sh >= 100:
                self._base_extra_w = dw - sw
                self._base_extra_h = dh - sh
        except Exception:
            pass

    def eventFilter(self, obj, ev) -> bool:
        if obj is not self.dialog:
            return False
        et = ev.type()
        if et == QEvent.Type.Wheel:
            try:
                mods = ev.modifiers()
                if mods & Qt.KeyboardModifier.ControlModifier:
                    delta = ev.angleDelta().y()
                    cur = float(getattr(self.stage, "_scale", 1.0) or 1.0)
                    nxt = round((cur + (0.05 if delta > 0 else -0.05)) * 20) / 20.0
                    self.apply_scale(nxt, resize_win=True)
                    return True
            except Exception:
                pass
        elif et == QEvent.Type.Resize and not self._in_resize:
            try:
                import time as _t
                if getattr(self.dialog, "_arcade_prog_resize", False):
                    return False
                if not ev.spontaneous() or (_t.monotonic() - self._last_prog_ts) < 0.25:
                    return False
                if not self.dialog.isVisible():
                    return False
                avail_w = max(180.0, float(self.dialog.width() - self._base_extra_w))
                avail_h = max(160.0, float(self.dialog.height() - self._base_extra_h))
                w0 = max(1.0, float(getattr(self.stage, "W", 400)))
                h0 = max(1.0, float(getattr(self.stage, "H", 300)))
                target = max(0.65, min(1.60, min(avail_w / w0, avail_h / h0)))
                cur = float(getattr(self.stage, "_scale", 1.0) or 1.0)
                if abs(target - cur) >= 0.025:
                    self._in_resize = True
                    try:
                        self.apply_scale(target, resize_win=False)
                    finally:
                        self._in_resize = False
            except Exception:
                pass
        return False


def install_arcade_window_tools(dialog: QWidget, stage: QWidget, win, top_layout: QHBoxLayout,
                                *, extra_min_w: int = 44) -> dict:
    """
    为任意游乐厅小游戏窗口统一安装：
      1) 紧凑防裁切游戏样式 + 自动按钮防截断检查（彻底修复字只显示一半）
      2) 同比例画布缩放（🔍 按钮滑块/预设 + Ctrl+滚轮 + 拖拽窗口边缘同比例缩放）
      3) 游戏面板透明度调节（👁 30%~100% 滑块/预设，实时生效并持久化到 win.fun）
    """
    dialog.setProperty("arcadeGame", True)
    dialog._no_fade = True
    try:
        dialog.setSizeGripEnabled(True)
    except Exception:
        pass

    fun_cfg = getattr(win, "fun", None)
    init_scale = 1.0
    init_opacity = 100
    if isinstance(fun_cfg, dict):
        raw_s = fun_cfg.get("game_scale", 1.0)
        if not isinstance(raw_s, bool):
            try:
                init_scale = max(0.70, min(1.50, float(raw_s or 1.0)))
            except (TypeError, ValueError):
                init_scale = 1.0
        raw_o = fun_cfg.get("game_opacity", 100)
        if not isinstance(raw_o, bool):
            try:
                init_opacity = max(30, min(100, int(raw_o or 100)))
            except (TypeError, ValueError):
                init_opacity = 100

    scale_btn = QPushButton(f"🔍{int(round(init_scale * 100))}%", dialog)
    scale_btn.setObjectName("tab")
    scale_btn.setStyleSheet("padding: 3px 6px;")
    scale_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    scale_btn.setToolTip("同比例缩放游戏画面（70%~150%，也可按住 Ctrl+滚轮 或直接拖窗口边缘）")

    op_btn = QPushButton(f"👁{init_opacity}%", dialog)
    op_btn.setObjectName("tab")
    op_btn.setStyleSheet("padding: 3px 6px;")
    op_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    op_btn.setToolTip("调节游戏面板透明度（30%~100%，摸鱼更隐蔽）")

    # 尽量插在静音按钮前，否则追加到顶栏末尾
    mute_btn = getattr(dialog, "mute_btn", None)
    insert_idx = -1
    if mute_btn is not None and hasattr(top_layout, "indexOf"):
        try:
            idx = top_layout.indexOf(mute_btn)
            if isinstance(idx, int) and idx >= 0:
                insert_idx = idx
        except Exception:
            insert_idx = -1
    if insert_idx >= 0 and hasattr(top_layout, "insertWidget"):
        top_layout.insertWidget(insert_idx, op_btn)
        top_layout.insertWidget(insert_idx, scale_btn)
    else:
        top_layout.addWidget(scale_btn)
        top_layout.addWidget(op_btn)

    def _apply_scale(scale: float, *, resize_win: bool = True) -> None:
        s = max(0.65, min(1.60, float(scale)))
        stage._scale = s
        w0 = int(getattr(stage, "W", stage.width() or 400))
        h0 = int(getattr(stage, "H", stage.height() or 300))
        stage.setFixedSize(int(round(w0 * s)), int(round(h0 * s)))
        stage.update()
        scale_btn.setText(f"🔍{int(round(s * 100))}%")
        if isinstance(fun_cfg, dict):
            fun_cfg["game_scale"] = round(s, 2)
        if resize_win:
            dialog._arcade_prog_resize = True
            flt.mark_prog_resize()
            try:
                dialog.setMinimumWidth(0)
                dialog.setMaximumWidth(16777215)
                dialog.setMinimumHeight(0)
                dialog.setMaximumHeight(16777215)
                dialog.adjustSize()
            except Exception:
                pass
            finally:
                dialog._arcade_prog_resize = False
                flt.mark_prog_resize()
            flt.capture_chrome_size()

    def _apply_opacity(pct: int, *, persist: bool = True) -> None:
        v = max(30, min(100, int(pct)))
        op_btn.setText(f"👁{v}%")
        dialog._target_opacity = v / 100.0
        try:
            # 停止可能尚未结束的窗口淡入动画，确保自定义透明度不被覆盖
            from PySide6.QtCore import QPropertyAnimation
            for anim in dialog.findChildren(QPropertyAnimation):
                if anim.propertyName() == b"windowOpacity":
                    anim.stop()
            dialog.setWindowOpacity(v / 100.0)
        except Exception:
            pass
        if persist and isinstance(fun_cfg, dict):
            fun_cfg["game_opacity"] = v
            fun_cfg["game_opacity_saved"] = True

    def _open_scale_popup() -> None:
        cur = int(round(float(getattr(stage, "_scale", 1.0) or 1.0) * 100))
        pop = _SliderPopup(
            dialog, "🔍 画布同比例缩放", 70, 150, cur, (75, 90, 100, 120, 140),
            "提示：按住 Ctrl+滚轮 或拖动窗口边缘也可实时缩放",
            lambda v: _apply_scale(v / 100.0, resize_win=True),
        )
        pos = scale_btn.mapToGlobal(QPoint(0, scale_btn.height() + 4))
        pop.move(pos)
        pop.show()
        dialog._arcade_pop = pop

    def _open_opacity_popup() -> None:
        cur = int(fun_cfg.get("game_opacity", 100)) if isinstance(fun_cfg, dict) else 100
        pop = _SliderPopup(
            dialog, "👁 游戏面板透明度", 30, 100, cur, (45, 65, 85, 100),
            "调低透明度可半透明悬浮在桌面办公窗口上方",
            _apply_opacity,
        )
        pos = op_btn.mapToGlobal(QPoint(0, op_btn.height() + 4))
        pop.move(pos)
        pop.show()
        dialog._arcade_pop = pop

    scale_btn.clicked.connect(_open_scale_popup)
    op_btn.clicked.connect(_open_opacity_popup)

    flt = _ArcadeChromeFilter(dialog, stage, _apply_scale, dialog)
    dialog._arcade_chrome_filter = flt
    try:
        dialog.installEventFilter(flt)
    except Exception:
        pass

    polish_arcade_buttons(dialog)
    _apply_scale(init_scale, resize_win=True)
    _apply_opacity(init_opacity, persist=False)
    return {"scale_btn": scale_btn, "opacity_btn": op_btn, "apply_scale": _apply_scale, "apply_opacity": _apply_opacity}


def make_diff_buttons(parent, on_change, initial: str = "normal") -> tuple[QHBoxLayout, dict[str, QPushButton]]:
    """创建 3 档难度切换按钮组（🟢普通 / 🟠困难 / 🔴噩梦）。"""
    row = QHBoxLayout()
    row.setSpacing(4)
    btns: dict[str, QPushButton] = {}
    for did, lbl, mul, _short in DIFFICULTIES:
        b = QPushButton(lbl, parent)
        b.setObjectName("tab")
        b.setCheckable(True)
        b.setChecked(did == initial)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(f"{lbl}难度 · 奖励倍率 ×{mul:.1f}")
        b.clicked.connect(lambda _=False, k=did: _pick(k))
        row.addWidget(b)
        btns[did] = b

    def _pick(k: str) -> None:
        for dk, db in btns.items():
            db.setChecked(dk == k)
        on_change(k)

    return row, btns


def make_daily_btn(parent, on_toggle, checked: bool = False) -> QPushButton:
    """创建「🌱 每日同种」开关按钮。"""
    b = QPushButton("🌱 每日同种", parent)
    b.setObjectName("tab")
    b.setCheckable(True)
    b.setChecked(checked)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip("开启后今日局域网全群好友刷到完全相同的掉落顺序或关卡布局，公平比拼当日最高分！")
    b.clicked.connect(lambda _=False: on_toggle(b.isChecked()))
    return b


ARCADE_GAMES: list[dict] = [
    {"key": "merge", "ico": "🍉", "title": "合成大萌宠", "badge": "3.0", "col": "#FA5252",
     "sub": "60Hz确定性物理 / 4种容器 / 20关谜题 / 能量槽Fever / 纯净与标准双榜 / 同种对决"},
    {"key": "snack", "ico": "🐟", "title": "接零食大作战", "badge": "2.0", "col": "#339AF0",
     "sub": "空格右键瞬间滑步冲刺 / 15连击泡泡盾 / 臭鱼骨与密集炸弹"},
    {"key": "cloud", "ico": "☁️", "title": "云端跳跳乐", "badge": "3.0", "col": "#7950F2",
     "sub": "区块确定性0死局 / 5层空域 / 踩鸟反杀 / 30关挑战塔 / 幽灵赛 / 局域网竞速"},
    {"key": "farm", "ico": "🌱", "title": "萌宠小农场", "badge": "2.0", "col": "#2F9E44",
     "sub": "6档时长(30秒~过夜)/浇水帮浇化肥/5档土地/巨型变异/局域网偷菜看家/每周5榜"},
]


class _ArcadeCard(QWidget):
    """2.5D 液态玻璃游乐厅游戏卡片。"""
    clicked = Signal(str)

    def __init__(self, spec: dict, my_best: str, lan_top: str, parent=None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.my_best = my_best
        self.lan_top = lan_top
        self._hover = False
        self.setFixedHeight(114)
        self.setMinimumWidth(298)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_stats(self, my_best: str, lan_top: str) -> None:
        self.my_best = my_best
        self.lan_top = lan_top
        self.update()

    def enterEvent(self, _e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _e) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.spec["key"])

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        dark = is_dark()
        accent = QColor(self.spec["col"])

        bg = QLinearGradient(0, 0, w, h)
        if dark:
            bg.setColorAt(0, QColor(38, 44, 66, 235 if self._hover else 205))
            bg.setColorAt(1, QColor(28, 32, 48, 235 if self._hover else 205))
        else:
            bg.setColorAt(0, QColor(255, 255, 255, 248 if self._hover else 228))
            bg.setColorAt(1, QColor(246, 249, 255, 245 if self._hover else 220))
        border = accent if self._hover else (QColor(255, 255, 255, 38) if dark else QColor(120, 130, 170, 50))
        p.setPen(QPen(border, 2.0 if self._hover else 1.2))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 16, 16)

        # 左侧 2.5D 黏土徽章球
        p.setPen(contour_pen(accent, 1.4))
        p.setBrush(clay_brush(38, h * 0.5, 24, 24, accent))
        p.drawRoundedRect(QRectF(14, h * 0.5 - 24, 48, 48), 15, 15)
        f_ico = QFont(self.font())
        f_ico.setPixelSize(24)
        p.setFont(f_ico)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(14, h * 0.5 - 24, 48, 48), self.spec["ico"], QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 标题 + 2.0 徽标
        ft = QFont(self.font())
        ft.setPixelSize(14)
        ft.setWeight(QFont.Weight.Bold)
        p.setFont(ft)
        p.setPen(QColor("#FFFFFF" if dark else "#1D1D1F"))
        p.drawText(QRectF(72, 12, w - 134, 22), self.spec["title"])

        badge = self.spec.get("badge")
        if badge:
            br = QRectF(w - 56, 12, 44, 19)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            p.drawRoundedRect(br, 9, 9)
            fb = QFont(self.font())
            fb.setPixelSize(10)
            fb.setWeight(QFont.Weight.Black)
            p.setFont(fb)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(br, badge, QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 副标题
        fs = QFont(self.font())
        fs.setPixelSize(11)
        p.setFont(fs)
        p.setPen(QColor(T["sub"]))
        opt = QTextOption(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        opt.setWrapMode(QTextOption.WrapMode.WordWrap)
        p.drawText(QRectF(72, 36, w - 84, 34), self.spec["sub"], opt)

        # 底部个人最高分 + 群榜首
        fm = QFont(self.font())
        fm.setPixelSize(11)
        fm.setWeight(QFont.Weight.DemiBold)
        p.setFont(fm)
        p.setPen(accent)
        p.drawText(QRectF(72, h - 25, (w - 84) * 0.58, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
                   self.my_best)
        p.setPen(QColor(T["sub"]))
        p.drawText(QRectF(72 + (w - 84) * 0.56, h - 25, (w - 84) * 0.44, 20),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
                   self.lan_top)
        p.end()


class ArcadeHubDialog(Dialog):
    """「🎮 萌宠游乐厅 2.0」统一小游戏大厅窗口。"""

    def __init__(self, win) -> None:
        super().__init__(win, "萌宠游乐厅 2.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self.setFixedWidth(688)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label("🎮 萌宠游乐厅 2.0 · 2.5D 全系小游戏", "dialogTitle"))
        head.addStretch(1)
        self.mute_btn = make_game_mute_btn(win, self)
        head.addWidget(self.mute_btn)
        head.addWidget(button("🏆 宠物全榜", "", lambda: self.win.open_pet_rank(), 98))
        head.addWidget(button("🎁 签到/通行证", "", lambda: self._open_after(self.win.show_pet_pass), 112))
        lay.addLayout(head)

        self.bonus_bar = QFrame(self)
        self.bonus_bar.setObjectName("plainCard")
        bl = QVBoxLayout(self.bonus_bar)
        bl.setContentsMargins(14, 8, 14, 8)
        bl.setSpacing(4)
        self.bonus_lab = label("", "cardTitle", wrap=True)
        self.acc_lab = label("", "fileSub", wrap=True)
        bl.addWidget(self.bonus_lab)
        bl.addWidget(self.acc_lab)
        lay.addWidget(self.bonus_bar)

        grid = QGridLayout()
        grid.setSpacing(10)
        self.cards: dict[str, _ArcadeCard] = {}
        for idx, spec in enumerate(ARCADE_GAMES):
            c = _ArcadeCard(spec, "", "", self)
            c.clicked.connect(self._launch)
            self.cards[spec["key"]] = c
            if idx == len(ARCADE_GAMES) - 1 and len(ARCADE_GAMES) % 2 == 1:
                grid.addWidget(c, idx // 2, 0, 1, 2)
            else:
                grid.addWidget(c, idx // 2, idx % 2)
        lay.addLayout(grid)

        party_row = QHBoxLayout()
        party_row.setSpacing(8)
        party_row.addWidget(label("多人派对厅：", "section"))
        party_row.addWidget(button("🏆 五子棋大厅", "", lambda: self._open_after(self.win.open_gomoku), 112))
        party_row.addWidget(button("🦆 谁是坏鸭", "", lambda: self._open_after(self.win.open_duck), 102))
        party_row.addWidget(button("🕵 谁是卧底", "", lambda: self._open_after(self.win.open_spy), 102))
        party_row.addWidget(button("🍺 骗子酒馆", "", lambda: self._open_after(self.win.open_liar), 102))
        if hasattr(self.win, "open_garden"):
            party_row.addWidget(button("🌸 花园岛", "", lambda: self._open_after(self.win.open_garden), 96))
        party_row.addStretch(1)
        party_row.addWidget(button("关闭", "primary", self.accept, 78))
        lay.addLayout(party_row)

        self.refresh()

    def _lan_leader(self, kind: str) -> str:
        if kind == "farm":
            p2p = getattr(self.win, "farm_p2p", None)
            if p2p is not None:
                friends = [f for f in p2p.friends_list() if f.get("online")]
                red = sum(int(f.get("stealable", 0)) for f in friends)
                if friends:
                    return f"👥 {len(friends)}人在线" + (f" · 🔴{red}可偷" if red else "")
            return "🌱 实时养成 · 偷菜/赛季"
        try:
            conv = getattr(self.win, "current", None)
            if conv is None or conv.kind not in ("lobby", "room"):
                conv = self.win.convs.get("lobby")
            if conv is None or not hasattr(self.win, "pr_rows"):
                return "群榜待开荒"
            rows = self.win.pr_rows(conv, kind)
            if not rows:
                return "群榜虚位以待"
            top = rows[0]
            fk = {"merge": "mb", "snack": "sb", "cloud": "cb"}[kind]
            return f"👑 {top['nick'][:6]} {top.get(fk, 0):,}"
        except Exception:
            return ""

    def _farm_summary(self) -> str:
        fm = getattr(self.win, "farm_model", None)
        if fm is not None:
            return f"Lv.{fm.level} · " + (f"欠款{-fm.gold:,}💰" if fm.gold < 0 else f"💰{fm.gold:,}")
        try:
            st = getattr(self.win, "store", None)
            if st is not None and hasattr(st, "load_farm"):
                raw = st.load_farm()
                if isinstance(raw, dict) and raw:
                    lv = int(raw.get("level", 1) or 1)
                    gold = int(raw.get("gold", 0) or 0)
                    return f"Lv.{lv} · " + (f"欠款{-gold:,}💰" if gold < 0 else f"💰{gold:,}")
        except Exception:
            pass
        return "尚未开垦 · 送220💰"

    def refresh(self) -> None:
        g = self.g
        if hasattr(self.mute_btn, "_sync_mute"):
            self.mute_btn._sync_mute()
        today = time.strftime("%Y-%m-%d")
        if getattr(g, "game_first_day", "") == today:
            self.bonus_lab.setText("✅ 今日首胜双倍已领！支持 🟢普通/🟠困难(×1.5)/🔴噩梦(×2.0) + 🌱每日同种 + 老板键自动暂停")
        else:
            self.bonus_lab.setText("🌟 今日首胜双倍待领：任玩一局送 +30 积分 & +25 经验！高难模式额外最高 ×2.0 奖励")
        acc_parts = []
        for aid, ico, name, hint in ARCADE_EXCLUSIVE_ACCS:
            got = g.is_unlocked(aid)
            if got:
                acc_parts.append(f"✅{ico}{name}")
            elif aid in RETIRED_ACCS:                   # 绝版：灰色、不给获取方式
                acc_parts.append(f"<span style='color:#9AA0A6'>🏛️{ico}{name}(绝版)</span>")
            else:
                acc_parts.append(f"🔒{ico}{name}({hint})")
        self.acc_lab.setTextFormat(Qt.TextFormat.RichText)
        self.acc_lab.setText("🎁 游乐厅限定装扮：" + "  ·  ".join(acc_parts))
        bests = {
            "merge": f"最高 {g.merge_best:,} 分" if g.merge_best else "尚未开战",
            "snack": f"最高 {g.snack_best:,} 分" if g.snack_best else "尚未开战",
            "cloud": f"最高 {g.cloud_best:,} 分" if g.cloud_best else "尚未开战",
            "farm": self._farm_summary(),
        }
        for key, card in self.cards.items():
            card.set_stats(bests[key], self._lan_leader(key))

    def _launch(self, key: str) -> None:
        play_game_sfx(self.win, "click", 0.7)
        if hasattr(self.win, "launch_arcade_game"):
            self.win.launch_arcade_game(key)
        self.refresh()

    def _open_after(self, fn) -> None:
        play_game_sfx(self.win, "click", 0.65)
        if callable(fn):
            fn()
        self.refresh()
