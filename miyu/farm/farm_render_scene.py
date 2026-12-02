"""
「🌱 萌宠小农场」绘本田园风全景场景与饱满立体土包渲染器（纯 QPainter，零外部图片）。
  · 静态田园背景（远山/蓝天白云/草坪/荷叶池塘/木牌/田园小屋/宠窝/石板路/前景木栅栏）预渲染进离屏 QPixmap 缓存，
    缩放/换装饰/切换深浅主题时按需重建，空闲 1 Hz 几乎零 CPU 占用。
  · 紧致饱满的“隆起土包”地块（带石砌田埂外框、柔和曲边高光、5 档土地质感与星光/金粒动态粒子）。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
    QRadialGradient, QTextOption,
)

from ..fun import SPECIES
from ..pet3d import clay_brush, contour_pen
from . import farm_config as CFG


# ---------------------------------------------------------------- 通用绘图辅助
def _star4_path(cx: float, cy: float, r_out: float, r_in: float | None = None) -> QPainterPath:
    ri = r_out * 0.34 if r_in is None else r_in
    path = QPainterPath()
    for i in range(8):
        ang = i * math.pi / 4.0
        r = r_out if i % 2 == 0 else ri
        pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _pillowy_diamond(cx: float, cy: float, hw: float, hh: float, roundness: float = 0.22) -> QPainterPath:
    """圆润饱满的等距土包轮廓（用二次贝塞尔圆化菱形四角，避免生硬尖角）。"""
    pts = [
        QPointF(cx, cy - hh),
        QPointF(cx + hw, cy),
        QPointF(cx, cy + hh),
        QPointF(cx - hw, cy),
    ]
    t = max(0.05, min(0.35, roundness))
    path = QPainterPath()
    for i in range(4):
        p_prev = pts[(i - 1) % 4]
        p_cur = pts[i]
        p_next = pts[(i + 1) % 4]
        a = QPointF(p_cur.x() + (p_prev.x() - p_cur.x()) * t, p_cur.y() + (p_prev.y() - p_cur.y()) * t)
        b = QPointF(p_cur.x() + (p_next.x() - p_cur.x()) * t, p_cur.y() + (p_next.y() - p_cur.y()) * t)
        if i == 0:
            path.moveTo(a)
        else:
            path.lineTo(a)
        path.quadTo(p_cur, b)
    path.closeSubpath()
    return path


def _draw_storybook_tree(p: QPainter, x: float, y: float, scale: float, dark: bool) -> None:
    """绘本风圆润层叠松树/阔叶树。"""
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    # 地面软阴影
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(24, 58, 22, 62 if not dark else 95))
    p.drawEllipse(QPointF(2, 16), 22, 7)
    # 树干
    p.setPen(QPen(QColor("#5C4028" if not dark else "#3A291C"), 1.3))
    p.setBrush(QColor("#8C6239" if not dark else "#5E432C"))
    p.drawRoundedRect(QRectF(-4.5, 2, 9, 16), 3, 3)
    # 3 层饱满冠叶（由暗到亮，左侧受光）
    layers = (
        (0.0, -4.0, 21.0, 17.0, "#4B8E42" if not dark else "#295434", "#74B852" if not dark else "#3E784B"),
        (-1.5, -16.0, 16.5, 14.0, "#59A148" if not dark else "#30633D", "#8CD15F" if not dark else "#4C8C57"),
        (-2.5, -26.0, 11.5, 10.5, "#74BA54" if not dark else "#3C7547", "#B4E878" if not dark else "#63A86C"),
    )
    for lx, ly, rx, ry, c_dark, c_lit in layers:
        g = QRadialGradient(QPointF(lx - rx * 0.35, ly - ry * 0.35), max(rx, ry) * 1.45)
        g.setColorAt(0.0, QColor(c_lit))
        g.setColorAt(0.75, QColor(c_dark))
        g.setColorAt(1.0, QColor(c_dark).darker(118))
        p.setPen(QPen(QColor(c_dark).darker(132), 1.1))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(lx, ly), rx, ry)
    p.restore()


def _draw_flower_tuft(p: QPainter, x: float, y: float, col: str, scale: float = 1.0) -> None:
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    p.setPen(QPen(QColor("#4E8E35"), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(0, 4), QPointF(-4, -2))
    p.drawLine(QPointF(0, 4), QPointF(0, -4))
    p.drawLine(QPointF(0, 4), QPointF(4, -2))
    p.setPen(Qt.PenStyle.NoPen)
    c = QColor(col)
    for fx, fy in ((-4.2, -2.6), (0.0, -4.6), (4.2, -2.4)):
        p.setBrush(c)
        p.drawEllipse(QPointF(fx, fy), 2.5, 2.0)
        p.setBrush(QColor("#FFE066"))
        p.drawEllipse(QPointF(fx, fy), 1.0, 0.9)
    p.restore()


def _resolve_active_decors(decors) -> set[str]:
    """兼容新版按件开关集合与旧版 decor_eq 字典，安全忽略未知装饰编号。"""
    if isinstance(decors, dict):
        return CFG.active_decor_set(decor_eq=decors)
    return CFG.active_decor_set(decor_active=decors)


# ---------------------------------------------------------------- 静态田园全景缓存构建
def build_scenic_backdrop(
    w: int, h: int, dark: bool, decor_eq, sign_text: str,
    grid_dim: int, origin_x: float, origin_y: float, step_x: float, step_y: float,
    tile_w: float, tile_h: float, base_font: QFont | None = None,
) -> QPixmap:
    """将全部静态田园背景、池塘、小屋、宠窝、木牌、石板路、田埂外框与 21 件可见装饰预渲染到 QPixmap。"""
    active = _resolve_active_decors(decor_eq)
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    if base_font is not None:
        p.setFont(base_font)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, w, h), 18, 18)
    p.setClipPath(clip)

    # 1) 天空渐变
    sky = QLinearGradient(0, 0, 0, 148)
    if dark:
        sky.setColorAt(0.0, QColor("#182242"))
        sky.setColorAt(0.55, QColor("#24355E"))
        sky.setColorAt(1.0, QColor("#2D4A59"))
    else:
        sky.setColorAt(0.0, QColor("#8BD3F2"))
        sky.setColorAt(0.55, QColor("#C6ECFA"))
        sky.setColorAt(1.0, QColor("#EFF9DE"))
    p.fillRect(QRectF(0, 0, w, 150), QBrush(sky))

    # 夜晚弯月与星点 / 白天蓬松卡通云
    p.setPen(Qt.PenStyle.NoPen)
    if dark:
        p.setBrush(QColor("#FFF3BF"))
        p.drawEllipse(QPointF(94, 34), 14, 14)
        p.setBrush(QColor("#1B274A"))
        p.drawEllipse(QPointF(100, 30), 12, 12)
        for sx, sy, sr in ((46, 22, 1.5), (156, 18, 1.8), (242, 28, 1.3), (336, 16, 1.7),
                           (448, 22, 1.5), (558, 18, 1.4), (624, 30, 1.6)):
            p.setBrush(QColor(255, 248, 210, 210))
            p.drawPath(_star4_path(sx, sy, sr * 2.1, sr * 0.6))
    else:
        for cx, cy, cs in ((92, 32, 1.0), (262, 24, 0.85), (438, 30, 1.1), (602, 22, 0.8)):
            p.setBrush(QColor(255, 255, 255, 215))
            p.drawEllipse(QPointF(cx, cy), 26 * cs, 12 * cs)
            p.drawEllipse(QPointF(cx - 18 * cs, cy + 3 * cs), 16 * cs, 9 * cs)
            p.drawEllipse(QPointF(cx + 18 * cs, cy + 3 * cs), 17 * cs, 9 * cs)
            p.drawEllipse(QPointF(cx - 5 * cs, cy - 6 * cs), 15 * cs, 10 * cs)

    # 2) 三层柔和远山
    hill_specs = (
        (68, 22, "#79B4BA" if not dark else "#243D56", 0.011, 0.4),
        (86, 18, "#6BB08C" if not dark else "#244A4E", 0.014, 1.8),
        (106, 15, "#83C36F" if not dark else "#2B5644", 0.012, 3.3),
    )
    for base_y, amp, col, freq, ph in hill_specs:
        hp = QPainterPath(QPointF(0, h))
        hp.lineTo(0, base_y)
        for xi in range(0, w + 24, 24):
            yy = base_y - math.sin(xi * freq + ph) * amp - math.cos(xi * freq * 0.55) * (amp * 0.45)
            hp.lineTo(xi, yy)
        hp.lineTo(w, h)
        hp.closeSubpath()
        p.setBrush(QColor(col))
        p.drawPath(hp)

    # 3) 阳光草坪主体（多层暖绿渐变）
    meadow = QLinearGradient(0, 108, 0, h)
    if dark:
        meadow.setColorAt(0.0, QColor("#2F5A3D"))
        meadow.setColorAt(0.42, QColor("#274C34"))
        meadow.setColorAt(1.0, QColor("#1D3928"))
    else:
        meadow.setColorAt(0.0, QColor("#B2E06B"))
        meadow.setColorAt(0.38, QColor("#92CE55"))
        meadow.setColorAt(1.0, QColor("#73B43F"))
    mp = QPainterPath(QPointF(0, 118))
    mp.quadTo(w * 0.28, 96, w * 0.54, 110)
    mp.quadTo(w * 0.80, 120, w, 104)
    mp.lineTo(w, h)
    mp.lineTo(0, h)
    mp.closeSubpath()
    p.setBrush(QBrush(meadow))
    p.drawPath(mp)

    # 柔和草地高光带（增加景深起伏感）
    p.setBrush(QColor(235, 255, 165, 50) if not dark else QColor(95, 165, 115, 22))
    p.drawEllipse(QPointF(w * 0.46, 175), 255, 62)
    p.drawEllipse(QPointF(w * 0.16, 260), 130, 44)
    p.drawEllipse(QPointF(w * 0.86, 295), 140, 52)

    # 4) 远景与两侧绘本松树/灌木
    for tx, ty, ts in ((30, 100, 0.92), (76, 94, 0.78), (192, 92, 0.95), (240, 88, 0.72),
                       (452, 86, 0.88), (646, 96, 1.05)):
        _draw_storybook_tree(p, tx, ty, ts, dark)

    # 5) 左侧荷叶小池塘（类似图二左上方清澈池塘）
    pond_cx, pond_cy = 72.0, 148.0
    p.setPen(Qt.PenStyle.NoPen)
    # 鹅卵石与泥岸外圈
    p.setBrush(QColor("#A3B88C" if not dark else "#3C4F43"))
    p.drawEllipse(QPointF(pond_cx, pond_cy + 2), 62, 31)
    water_g = QRadialGradient(QPointF(pond_cx - 12, pond_cy - 6), 58)
    if dark:
        water_g.setColorAt(0.0, QColor("#367D9C"))
        water_g.setColorAt(0.7, QColor("#21516E"))
        water_g.setColorAt(1.0, QColor("#173B52"))
    else:
        water_g.setColorAt(0.0, QColor("#9CE5F9"))
        water_g.setColorAt(0.68, QColor("#53BCE0"))
        water_g.setColorAt(1.0, QColor("#3896BE"))
    p.setPen(QPen(QColor("#D5E9B4" if not dark else "#4C6A5B"), 2.2))
    p.setBrush(QBrush(water_g))
    p.drawEllipse(QPointF(pond_cx, pond_cy), 56, 26)
    # 水面反光波纹
    p.setPen(QPen(QColor(255, 255, 255, 115), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(pond_cx - 38, pond_cy - 14, 34, 14), 20 * 16, 110 * 16)
    p.drawArc(QRectF(pond_cx + 10, pond_cy + 3, 28, 11), 200 * 16, 110 * 16)
    # 荷叶 + 睡莲花
    for lx, ly, lr in ((pond_cx - 16, pond_cy - 3, 12.0), (pond_cx + 16, pond_cy + 5, 9.5)):
        p.setPen(QPen(QColor("#2F7D32"), 1.0))
        p.setBrush(QColor("#52B755" if not dark else "#357D44"))
        p.drawPie(QRectF(lx - lr, ly - lr * 0.56, lr * 2, lr * 1.12), 24 * 16, 315 * 16)
    # 粉色睡莲
    lx0, ly0 = pond_cx - 14, pond_cy - 5
    p.setPen(Qt.PenStyle.NoPen)
    for ang in range(0, 360, 60):
        rad = math.radians(ang)
        p.setBrush(QColor("#FFF0F6" if ang % 120 == 0 else "#FFAFCC"))
        p.drawEllipse(QPointF(lx0 + math.cos(rad) * 3.8, ly0 + math.sin(rad) * 2.2), 3.6, 2.2)
    p.setBrush(QColor("#FFD43B"))
    p.drawEllipse(QPointF(lx0, ly0), 2.2, 1.6)
    # 池塘边小木桩护栏
    p.setPen(QPen(QColor("#7D5231"), 2.4))
    p.drawLine(QPointF(54, 174), QPointF(126, 158))
    p.setPen(QPen(QColor("#5C3A21"), 1.1))
    p.setBrush(QColor("#C68B59"))
    for fx, fy in ((56, 166), (78, 161), (101, 156), (123, 151)):
        p.drawRoundedRect(QRectF(fx - 3.5, fy, 7, 16), 2.2, 2.2)

    # 6) 蜿蜒鹅卵石小路（从农舍门口通向农田与木牌；拥有石板小路装饰时更精致）
    stone_col = QColor("#E9DFC8" if not dark else "#5C686E")
    if "path_stone" in active:
        stone_col = QColor("#F5EEDC" if not dark else "#74838A")
    stones = (
        (518, 148, 11, 5.5), (492, 158, 10, 5.0), (466, 164, 9.5, 4.8),
        (438, 168, 9, 4.5), (275, 162, 9.5, 4.8), (248, 172, 10, 5.0),
        (216, 186, 10.5, 5.2), (192, 202, 9, 4.5), (506, 178, 10, 5.0), (532, 192, 9, 4.6),
    )
    for sx, sy, rx, ry in stones:
        p.setPen(QPen(stone_col.darker(122), 1.0))
        p.setBrush(stone_col)
        p.drawEllipse(QPointF(sx, sy), rx, ry)

    # 6.5) 远空与后排地标装饰（不遮挡农田，21 件可同时摆出）
    if "hot_balloon" in active:
        _draw_hot_balloon_2d(p, 622.0, 44.0, dark)
    if "ferris_wheel" in active:
        _draw_ferris_base_2d(p, 286.0, 90.0, dark)
    if "gold_mill" in active:
        _draw_gold_mill_tower_2d(p, 442.0, 108.0, dark)

    # 7) 左侧田园木牌（类似图二「劳动光荣」木牌，带藤蔓与当日主题字）
    _draw_wooden_sign(p, 158.0, 174.0, sign_text, dark)

    # 8) 中上草坪：萌宠专属小木窝（带骨头/爪印牌 + 食盆，类似图二狗狗小窝）
    _draw_pet_house(p, 350.0, 126.0, dark)

    # 9) 右上角：精致田园农舍 / 星空温室 / 喷泉（4.4.6 支持按件同时摆出）
    if "star_house" in active and "cottage" not in active:
        _draw_cottage_or_house(p, 562.0, 112.0, "star_house", dark)
    else:
        _draw_cottage_or_house(p, 562.0, 112.0, "cottage" if "cottage" in active else "", dark)
        if "star_house" in active:
            _draw_mini_star_house_2d(p, 626.0, 148.0, dark)
    if "fountain" in active:
        _draw_fountain_2d(p, 492.0, 138.0, dark)

    # 10) 外围原有 + 新增庭院可见装饰（全部摆在田地四周，不挡地块与气泡）
    if "fence_wood" in active:
        _draw_back_fence(p, dark)
    if "bunting" in active:
        _draw_bunting_2d(p, dark)
    if "waterwheel" in active:
        _draw_waterwheel_static(p, 122.0, 132.0, dark)
    if "onsen_pool" in active:
        _draw_onsen_pool_2d(p, 50.0, 214.0, dark)
    if "carousel" in active:
        _draw_carousel_2d(p, 616.0, 198.0, dark)
    if "scarecrow" in active:
        _draw_scarecrow(p, 606.0, 252.0, dark)

    # 11) 农田石砌/木楞外围大边框（把所有土包紧致包裹成一块完整菜园）
    _draw_field_frame(p, grid_dim, origin_x, origin_y, step_x, step_y, tile_w, tile_h, dark)

    # 11.5) 前排两侧与田角装饰（位于田埂外侧，完全不遮挡土包）
    if "beehive" in active:
        _draw_beehive_2d(p, 56.0, 286.0, dark)
    if "pinwheel_bed" in active:
        _draw_pinwheel_bed_2d(p, 124.0, 336.0, dark)
    if "lucky_cat" in active:
        _draw_lucky_cat_2d(p, 198.0, 384.0, dark)
    if "sakura_tea" in active:
        _draw_sakura_tea_2d(p, 614.0, 314.0, dark)
    if "camp_tent" in active:
        _draw_camp_tent_2d(p, 538.0, 370.0, dark)
    if "mushroom_lamps" in active:
        _draw_mushroom_lamps_2d(p, 456.0, 396.0, dark)
    if "firefly_jars" in active:
        _draw_firefly_jars_2d(p, grid_dim, origin_x, origin_y, step_x, step_y, tile_w, tile_h, dark)

    # 12) 草地散落小花丛（增加生机）
    flowers = (
        (36, 222, "#FFFFFF", 1.0), (54, 248, "#FFE066", 0.9), (98, 286, "#FFFFFF", 0.95),
        (114, 210, "#FFD43B", 0.85), (222, 154, "#FFFFFF", 0.85), (442, 152, "#FFE066", 0.9),
        (618, 274, "#FFFFFF", 1.0), (636, 312, "#FFAFCC", 0.9), (586, 362, "#FFE066", 0.95),
        (168, 368, "#FFFFFF", 0.9), (234, 398, "#FFE066", 0.85),
    )
    for fx, fy, fcol, fs in flowers:
        _draw_flower_tuft(p, fx, fy, fcol, fs)

    # 13) 前景左下 & 右下厚实木栅栏（图二标志性前景景深框）
    _draw_foreground_fence(p, w, h, dark)

    p.end()
    return pm


def _draw_wooden_sign(p: QPainter, cx: float, cy: float, text: str, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    # 地面影与小石头
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(30, 62, 22, 65))
    p.drawEllipse(QPointF(0, 24), 34, 9)
    # 柱子
    p.setPen(QPen(QColor("#5C3D24"), 1.2))
    p.setBrush(QColor("#9E6B43" if not dark else "#6A472C"))
    p.drawRoundedRect(QRectF(-22, 6, 8, 20), 2.5, 2.5)
    p.drawRoundedRect(QRectF(14, 6, 8, 20), 2.5, 2.5)
    p.drawRoundedRect(QRectF(-4, -22, 8, 8), 2.5, 2.5)
    # 木牌主体
    bg = QLinearGradient(0, -16, 0, 12)
    bg.setColorAt(0.0, QColor("#E2B882" if not dark else "#94704A"))
    bg.setColorAt(1.0, QColor("#C69259" if not dark else "#735334"))
    p.setPen(QPen(QColor("#6E4627"), 1.5))
    p.setBrush(QBrush(bg))
    p.drawRoundedRect(QRectF(-44, -16, 88, 28), 6, 6)
    # 木纹细线
    p.setPen(QPen(QColor(110, 70, 39, 55), 1.0))
    p.drawLine(QPointF(-38, -7), QPointF(38, -7))
    p.drawLine(QPointF(-36, 4), QPointF(34, 4))
    # 绿叶藤蔓缠绕角
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#59B349"))
    for lx, ly in ((-42, -13), (-35, -17), (-28, -14), (34, -15), (41, -11)):
        p.drawEllipse(QPointF(lx, ly), 5.0, 3.0)
    # 牌面文字
    f = QFont(p.font())
    f.setPixelSize(11)
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    p.setPen(QColor("#4F2D15" if not dark else "#FFF3DB"))
    p.drawText(QRectF(-42, -15, 84, 26), text[:8], QTextOption(Qt.AlignmentFlag.AlignCenter))
    # 底座小石块
    p.setPen(QPen(QColor("#788078"), 1.0))
    p.setBrush(QColor("#C8CEC4" if not dark else "#6A7570"))
    p.drawEllipse(QPointF(-18, 24), 7, 4)
    p.drawEllipse(QPointF(-10, 26), 5, 3)
    p.restore()


def _draw_pet_house(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(24, 58, 22, 65))
    p.drawEllipse(QPointF(2, 18), 32, 10)
    # 背后小灌木
    p.setBrush(QColor("#4E9A44" if not dark else "#2B5B37"))
    p.drawEllipse(QPointF(-24, 6), 14, 10)
    p.drawEllipse(QPointF(26, 8), 12, 9)
    # 木屋主体
    p.setPen(QPen(QColor("#6E4627"), 1.3))
    p.setBrush(QColor("#D9A66C" if not dark else "#8A623C"))
    p.drawRoundedRect(QRectF(-20, -4, 40, 22), 4, 4)
    # 拱形门洞
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#472C1A"))
    p.drawChord(QRectF(-9, 1, 18, 20), 0, 180 * 16)
    p.drawRect(QRectF(-9, 10, 18, 8))
    # 茅草屋顶
    rg = QLinearGradient(0, -24, 0, 2)
    rg.setColorAt(0.0, QColor("#FFE07D" if not dark else "#B58D43"))
    rg.setColorAt(1.0, QColor("#E2A945" if not dark else "#876528"))
    p.setPen(QPen(QColor("#8C5D1E"), 1.4))
    p.setBrush(QBrush(rg))
    p.drawPolygon(QPolygonF([QPointF(-27, 0), QPointF(0, -22), QPointF(27, 0)]))
    # 屋顶小骨头徽章
    p.setPen(QPen(QColor("#A68D73"), 0.9))
    p.setBrush(QColor("#FFF9EC"))
    p.drawRoundedRect(QRectF(-6, -13, 12, 4), 2, 2)
    p.drawEllipse(QPointF(-6, -11), 2.5, 2.5)
    p.drawEllipse(QPointF(6, -11), 2.5, 2.5)
    # 门口萌宠小食盆
    p.setPen(QPen(QColor("#6C757D"), 1.0))
    p.setBrush(QColor("#E9ECEF"))
    p.drawRoundedRect(QRectF(-34, 13, 12, 6), 2.5, 2.5)
    p.setBrush(QColor("#74C0FC"))
    p.drawEllipse(QPointF(-28, 13.5), 4.5, 1.8)
    p.restore()


def _draw_cottage_or_house(p: QPainter, cx: float, cy: float, house_id: str, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    # 地面柔和投影
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(22, 56, 20, 72))
    p.drawEllipse(QPointF(0, 34), 68, 22)

    if house_id == "star_house":
        # 星空水晶温室（最高级建筑）
        p.setPen(QPen(QColor("#B197FC"), 2.0))
        dome = QLinearGradient(0, -44, 0, 22)
        dome.setColorAt(0.0, QColor(140, 165, 255, 175))
        dome.setColorAt(1.0, QColor(94, 92, 230, 155))
        p.setBrush(QBrush(dome))
        p.drawChord(QRectF(-56, -42, 112, 88), 0, 180 * 16)
        # 温室金属肋骨线
        p.setPen(QPen(QColor(255, 255, 255, 145), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-32, -42, 64, 88), 0, 180 * 16)
        p.drawLine(QPointF(0, -42), QPointF(0, 2))
        p.setPen(QPen(QColor("#5E5CE6"), 1.6))
        p.setBrush(QColor("#F3F0FF" if not dark else "#3A3768"))
        p.drawRoundedRect(QRectF(-58, 0, 116, 30), 8, 8)
        p.setBrush(QColor("#FFE066" if dark else "#9775FA"))
        p.drawRoundedRect(QRectF(-13, 6, 26, 24), 6, 6)
        p.restore()
        return

    # 经典绘本田园小屋（图二右上角风格：茅草/红瓦屋顶 + 烟囱 + 红灯笼 + 花盆）
    wall_col = "#FFF4DC" if not dark else "#6C6050"
    beam_col = "#9C6644" if not dark else "#4E3424"
    # 屋身墙面
    p.setPen(QPen(QColor(beam_col), 1.6))
    p.setBrush(QColor(wall_col))
    p.drawRoundedRect(QRectF(-50, -6, 100, 42), 6, 6)
    # 木梁立柱装饰
    p.setPen(QPen(QColor(beam_col), 3.0))
    p.drawLine(QPointF(-46, -4), QPointF(-46, 34))
    p.drawLine(QPointF(46, -4), QPointF(46, 34))
    p.drawLine(QPointF(-50, 34), QPointF(50, 34))

    # 烟囱
    p.setPen(QPen(QColor("#78746E"), 1.3))
    p.setBrush(QColor("#D0CCC4" if not dark else "#5C6066"))
    p.drawRoundedRect(QRectF(26, -50, 15, 26), 3, 3)
    p.setBrush(QColor("#A8A29E"))
    p.drawRoundedRect(QRectF(24, -52, 19, 5), 2, 2)

    # 厚实茅草屋顶（装备 cottage 时升级为暖红瓦屋顶）
    rg = QLinearGradient(0, -46, 0, 2)
    if house_id == "cottage":
        rg.setColorAt(0.0, QColor("#FF8787" if not dark else "#A63D3D"))
        rg.setColorAt(1.0, QColor("#E05344" if not dark else "#782828"))
        roof_edge = "#992B22"
    elif house_id == "gold_mill":
        rg.setColorAt(0.0, QColor("#FFE066" if not dark else "#B58D2A"))
        rg.setColorAt(1.0, QColor("#F08C00" if not dark else "#825210"))
        roof_edge = "#8C5208"
    else:
        rg.setColorAt(0.0, QColor("#FFE891" if not dark else "#B89348"))
        rg.setColorAt(1.0, QColor("#E8AE47" if not dark else "#8A6326"))
        roof_edge = "#9C6921"
    p.setPen(QPen(QColor(roof_edge), 1.8))
    p.setBrush(QBrush(rg))
    roof = QPainterPath(QPointF(-62, -2))
    roof.lineTo(-42, -40)
    roof.lineTo(42, -40)
    roof.lineTo(62, -2)
    # 屋檐锯齿稻草波浪边
    for sx in range(54, -62, -16):
        roof.quadTo(sx, 5, sx - 8, -2)
    roof.closeSubpath()
    p.drawPath(roof)

    # 拱形木门 + 福字小红贴
    p.setPen(QPen(QColor("#6E3D1E"), 1.5))
    p.setBrush(QColor("#B8733B" if not dark else "#754622"))
    p.drawRoundedRect(QRectF(-12, 6, 24, 30), 8, 8)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#E03131"))
    p.drawPolygon(QPolygonF([QPointF(0, 13), QPointF(4.5, 17.5), QPointF(0, 22), QPointF(-4.5, 17.5)]))
    # 门把手
    p.setBrush(QColor("#FFD43B"))
    p.drawEllipse(QPointF(7, 22), 2.0, 2.0)

    # 左右窗户（夜晚亮暖黄灯光！）
    win_col = QColor("#FFE066") if dark else QColor("#A5D8FF")
    for wx in (-34, 20):
        p.setPen(QPen(QColor(beam_col), 1.5))
        p.setBrush(win_col)
        p.drawRoundedRect(QRectF(wx, 8, 16, 15), 3, 3)
        p.drawLine(QPointF(wx + 8, 8), QPointF(wx + 8, 23))
        p.drawLine(QPointF(wx, 15.5), QPointF(wx + 16, 15.5))

    # 檐下两个喜庆小红灯笼
    for lx in (-44, 42):
        p.setPen(QPen(QColor("#8C2D19"), 1.0))
        p.setBrush(QColor("#FA5252"))
        p.drawEllipse(QPointF(lx, 8), 5.5, 6.5)
        p.setBrush(QColor("#FFD43B"))
        p.drawRect(QRectF(lx - 2.5, 1.5, 5, 2))
        p.drawLine(QPointF(lx, 14.5), QPointF(lx, 18.5))

    # 门口花盆
    for px in (-26, 26):
        p.setPen(QPen(QColor("#8D4A2A"), 1.0))
        p.setBrush(QColor("#D97742"))
        p.drawRoundedRect(QRectF(px - 5, 28, 10, 8), 2, 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#51CF66"))
        p.drawEllipse(QPointF(px, 26), 6.5, 4.0)
        p.setBrush(QColor("#FF6B8A"))
        p.drawEllipse(QPointF(px - 2, 25), 2.2, 2.0)
        p.drawEllipse(QPointF(px + 2.5, 24.5), 2.2, 2.0)

    # 如果装备喷泉，在屋前绘精致迷你喷泉
    if house_id == "fountain":
        p.setPen(QPen(QColor("#868E96"), 1.2))
        p.setBrush(QColor("#DEE2E6"))
        p.drawEllipse(QPointF(-58, 34), 20, 8.5)
        p.setBrush(QColor("#74C0FC"))
        p.drawEllipse(QPointF(-58, 33), 15, 5.5)
        p.setBrush(QColor("#F8F9FA"))
        p.drawRoundedRect(QRectF(-61, 20, 6, 13), 2, 2)

    p.restore()


def _draw_back_fence(p: QPainter, dark: bool) -> None:
    p.save()
    c_post = QColor("#D29B64" if not dark else "#7C5838")
    c_line = QColor("#7A4E2A")
    for seg in (((210, 152), (288, 128)), ((410, 128), (484, 152))):
        p.setPen(QPen(c_line, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(seg[0][0], seg[0][1] - 8), QPointF(seg[1][0], seg[1][1] - 8))
        p.drawLine(QPointF(seg[0][0], seg[0][1] - 2), QPointF(seg[1][0], seg[1][1] - 2))
        p.setPen(QPen(c_line, 1.1))
        p.setBrush(c_post)
        for i in range(4):
            t = i / 3.0
            px = seg[0][0] + (seg[1][0] - seg[0][0]) * t
            py = seg[0][1] + (seg[1][1] - seg[0][1]) * t
            p.drawRoundedRect(QRectF(px - 3.5, py - 15, 7, 18), 2, 2)
    p.restore()


def _draw_scarecrow(p: QPainter, rx: float, ry: float, dark: bool) -> None:
    p.save()
    p.translate(rx, ry)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(22, 56, 20, 65))
    p.drawEllipse(QPointF(0, 22), 16, 5.5)
    p.setPen(QPen(QColor("#7A4E2A"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(0, 22), QPointF(0, -12))
    p.drawLine(QPointF(-18, -2), QPointF(18, -2))
    p.setPen(contour_pen(QColor("#D96B16"), 1.2))
    p.setBrush(clay_brush(0, 2, 12, 12, QColor("#FF922B")))
    p.drawRoundedRect(QRectF(-9, -6, 18, 17), 5, 5)
    p.setBrush(clay_brush(0, -16, 10, 10, QColor("#FFE8CC")))
    p.drawEllipse(QPointF(0, -16), 9, 9)
    p.setBrush(QColor("#D9A043"))
    p.drawEllipse(QPointF(0, -23), 15, 4.5)
    p.drawPolygon(QPolygonF([QPointF(-9, -23), QPointF(0, -35), QPointF(9, -23)]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#343A40"))
    p.drawEllipse(QPointF(-3, -16), 1.4, 1.4)
    p.drawEllipse(QPointF(3, -16), 1.4, 1.4)
    p.restore()


def _draw_waterwheel_static(p: QPainter, rx: float, ry: float, dark: bool) -> None:
    p.save()
    p.translate(rx, ry)
    p.setPen(QPen(QColor("#6E4627"), 1.6))
    p.setBrush(QColor("#B07D4F" if not dark else "#755132"))
    p.drawRoundedRect(QRectF(-12, 2, 24, 14), 3, 3)
    p.setPen(QPen(QColor("#7A4E2A"), 2.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(0, -2), 14, 14)
    for a in range(0, 180, 45):
        rad = math.radians(a)
        p.drawLine(QPointF(-math.cos(rad) * 14, -2 - math.sin(rad) * 14),
                   QPointF(math.cos(rad) * 14, -2 + math.sin(rad) * 14))
    p.setBrush(QColor("#D9A05B"))
    p.drawEllipse(QPointF(0, -2), 3.6, 3.6)
    p.restore()


def _draw_fountain_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#7F8C8D"), 1.2))
    p.setBrush(QColor("#E9ECEF" if not dark else "#6C757D"))
    p.drawEllipse(QPointF(0, 6), 19, 8)
    p.setBrush(QColor("#74C0FC" if not dark else "#339AF0"))
    p.drawEllipse(QPointF(0, 5), 14, 5.2)
    p.setBrush(QColor("#F8F9FA" if not dark else "#ADB5BD"))
    p.drawRoundedRect(QRectF(-3, -9, 6, 14), 2, 2)
    p.setPen(QPen(QColor("#A5D8FF"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(-10, -14, 10, 12), 10 * 16, 150 * 16)
    p.drawArc(QRectF(0, -14, 10, 12), 20 * 16, 150 * 16)
    p.restore()


def _draw_gold_mill_tower_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#8C5208"), 1.4))
    p.setBrush(QColor("#FFF3BF" if not dark else "#8F7848"))
    p.drawPolygon(QPolygonF([QPointF(-11, 20), QPointF(-7, -14), QPointF(7, -14), QPointF(11, 20)]))
    p.setBrush(QColor("#F08C00" if not dark else "#9E5E12"))
    p.drawChord(QRectF(-9, -22, 18, 16), 0, 180 * 16)
    p.setBrush(QColor("#6E4627"))
    p.drawRoundedRect(QRectF(-3.5, 8, 7, 12), 2, 2)
    p.restore()


def _draw_mini_star_house_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#9775FA"), 1.4))
    p.setBrush(QColor(135, 160, 255, 180))
    p.drawChord(QRectF(-18, -16, 36, 28), 0, 180 * 16)
    p.setBrush(QColor("#F3F0FF" if not dark else "#3E3B70"))
    p.drawRoundedRect(QRectF(-19, -2, 38, 13), 4, 4)
    p.setBrush(QColor("#FFE066" if dark else "#845EF7"))
    p.drawRoundedRect(QRectF(-4, 2, 8, 9), 2, 2)
    p.restore()


def _draw_hot_balloon_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#5C4028"), 1.0))
    p.drawLine(QPointF(-4, 10), QPointF(-3, 21))
    p.drawLine(QPointF(4, 10), QPointF(3, 21))
    p.setBrush(QColor("#B07A4C"))
    p.drawRoundedRect(QRectF(-5.5, 20, 11, 8), 2, 2)
    if dark:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 212, 59, 170))
        p.drawEllipse(QPointF(0, 14), 5, 4)
    cols = ("#FF6B8A", "#FFB347", "#FFE066", "#69DB7C", "#74C0FC")
    p.setPen(QPen(QColor("#6E4627"), 1.1))
    p.setBrush(QColor(cols[0]))
    p.drawEllipse(QPointF(0, -4), 16, 18)
    p.setPen(Qt.PenStyle.NoPen)
    for dx, w_s, col in ((-9, 5, cols[1]), (-3, 5, cols[2]), (3, 5, cols[3]), (9, 4.5, cols[4])):
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(dx * 0.72, -4), w_s, 16)
    p.restore()


def _draw_ferris_base_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#D0C8BE" if not dark else "#7C8594"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(-16, 26), QPointF(0, -4))
    p.drawLine(QPointF(16, 26), QPointF(0, -4))
    p.setPen(QPen(QColor("#8D7B68"), 1.2))
    p.setBrush(QColor("#F1E9DC" if not dark else "#495057"))
    p.drawRoundedRect(QRectF(-20, 23, 40, 6), 2.5, 2.5)
    p.restore()


def _draw_bunting_2d(p: QPainter, dark: bool) -> None:
    p.save()
    cols = ("#FF6B8A", "#FFD43B", "#69DB7C", "#74C0FC", "#C7A4FF")
    for (x1, y1), (x2, y2) in (((224, 152), (308, 134)), ((404, 134), (478, 154))):
        p.setPen(QPen(QColor("#6E4627"), 1.2))
        path = QPainterPath(QPointF(x1, y1))
        path.quadTo((x1 + x2) / 2, (y1 + y2) / 2 + 12, x2, y2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        for i in range(6):
            t = (i + 0.5) / 6.0
            px = x1 + (x2 - x1) * t
            py = y1 + (y2 - y1) * t + math.sin(t * math.pi) * 6.5
            p.setPen(QPen(QColor(255, 255, 255, 130), 0.7))
            p.setBrush(QColor(cols[i % len(cols)]))
            p.drawPolygon(QPolygonF([QPointF(px - 4.5, py), QPointF(px + 4.5, py), QPointF(px, py + 9)]))
            if dark:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFF3BF"))
                p.drawEllipse(QPointF(px, py - 1), 1.8, 1.8)
    p.restore()


def _draw_onsen_pool_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#5C646B"), 1.2))
    p.setBrush(QColor("#A5AEB8" if not dark else "#495057"))
    for i in range(10):
        a = (i / 10.0) * math.tau
        p.drawEllipse(QPointF(math.cos(a) * 20, math.sin(a) * 10), 6.5, 4.8)
    wg = QRadialGradient(QPointF(-3, -2), 18)
    wg.setColorAt(0.0, QColor("#A5F3FC" if dark else "#99E9F2"))
    wg.setColorAt(1.0, QColor("#22B8CF" if not dark else "#15AABF"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(wg))
    p.drawEllipse(QPointF(0, 0), 17, 8.5)
    # 温泉小木牌
    p.setPen(QPen(QColor("#6E4627"), 1.0))
    p.setBrush(QColor("#D9A66C"))
    p.drawRoundedRect(QRectF(14, -18, 12, 11), 2, 2)
    p.setPen(QColor("#C92A2A"))
    f = QFont(p.font())
    f.setPixelSize(8)
    p.setFont(f)
    p.drawText(QRectF(14, -18, 12, 11), "汤", QTextOption(Qt.AlignmentFlag.AlignCenter))
    p.restore()


def _draw_carousel_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(22, 56, 20, 62))
    p.drawEllipse(QPointF(0, 14), 22, 7)
    p.setPen(QPen(QColor("#8C6239"), 1.2))
    p.setBrush(QColor("#FFF4DC" if not dark else "#6C6050"))
    p.drawRoundedRect(QRectF(-18, 6, 36, 9), 4, 4)
    # 柱子 + 迷你彩马点缀
    p.setPen(QPen(QColor("#FFD43B"), 1.6))
    for px, col in ((-10, "#FF8FA3"), (0, "#74C0FC"), (10, "#FFE066")):
        p.drawLine(QPointF(px, -8), QPointF(px, 7))
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(px, 1), 3.6, 2.6)
    # 粉白圆锥顶棚
    p.setPen(QPen(QColor("#C2255C"), 1.2))
    p.setBrush(QColor("#FF85A1" if not dark else "#B84463"))
    p.drawPolygon(QPolygonF([QPointF(-22, -7), QPointF(0, -24), QPointF(22, -7)]))
    p.setBrush(QColor("#FFD43B"))
    p.drawEllipse(QPointF(0, -25), 3.0, 3.0)
    p.restore()


def _draw_beehive_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#6E4627"), 1.2))
    p.setBrush(QColor("#FFD43B" if not dark else "#B58D2A"))
    p.drawRoundedRect(QRectF(-11, -6, 22, 16), 3, 3)
    p.drawLine(QPointF(-11, 2), QPointF(11, 2))
    p.setBrush(QColor("#D9480F"))
    p.drawRoundedRect(QRectF(-13, -11, 26, 6), 2.5, 2.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#3B2D26"))
    p.drawRect(QRectF(-3, 4, 6, 3))
    # 两只小蜜蜂
    for bx, by in ((-14, -14), (13, -10)):
        p.setBrush(QColor("#FFE066"))
        p.drawEllipse(QPointF(bx, by), 3.0, 2.2)
        p.setBrush(QColor("#2B2522"))
        p.drawRect(QRectF(bx - 0.6, by - 2.0, 1.2, 4.0))
    p.restore()


def _draw_pinwheel_bed_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#7A4E2A"), 1.2))
    p.setBrush(QColor("#C68B59" if not dark else "#6E4A2E"))
    p.drawRoundedRect(QRectF(-22, 0, 44, 12), 4, 4)
    p.setBrush(QColor("#5C3D24"))
    p.drawRoundedRect(QRectF(-18, 2, 36, 7), 3, 3)
    p_cols = ("#FF6B8A", "#74C0FC", "#FFE066")
    for i, px in enumerate((-12, 0, 12)):
        p.setPen(QPen(QColor("#5C3D24"), 1.3))
        p.drawLine(QPointF(px, 4), QPointF(px, -11))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(p_cols[i]))
        p.drawEllipse(QPointF(px - 3, -11), 3.2, 2.2)
        p.drawEllipse(QPointF(px + 3, -11), 3.2, 2.2)
        p.drawEllipse(QPointF(px, -14), 2.2, 3.2)
        p.drawEllipse(QPointF(px, -8), 2.2, 3.2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(px, -11), 1.6, 1.6)
    p.restore()


def _draw_lucky_cat_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#992B22"), 1.1))
    p.setBrush(QColor("#E03131"))
    p.drawRoundedRect(QRectF(-13, 4, 26, 8), 3, 3)
    p.setPen(QPen(QColor("#ADB5BD"), 1.2))
    p.setBrush(QColor("#FFFDF8" if not dark else "#CED4DA"))
    p.drawEllipse(QPointF(0, -2), 10, 10)
    p.drawPolygon(QPolygonF([QPointF(-8, -9), QPointF(-6, -16), QPointF(-2, -10)]))
    p.drawPolygon(QPolygonF([QPointF(8, -9), QPointF(6, -16), QPointF(2, -10)]))
    # 举起的招财左爪 + 金色铃铛
    p.drawEllipse(QPointF(-9, -8), 3.2, 4.8)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFD43B"))
    p.drawEllipse(QPointF(0, 3), 3.5, 2.8)
    p.setBrush(QColor("#2B2D42"))
    p.drawEllipse(QPointF(-3.2, -4), 1.3, 1.5)
    p.drawEllipse(QPointF(3.2, -4), 1.3, 1.5)
    p.restore()


def _draw_sakura_tea_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#6E4627"), 1.4))
    p.drawLine(QPointF(0, -14), QPointF(0, 12))
    p.setBrush(QColor("#D9A66C" if not dark else "#8A623C"))
    p.drawEllipse(QPointF(0, 11), 13, 5)
    p.setPen(QPen(QColor("#C2255C"), 1.2))
    p.setBrush(QColor("#FFAFCC" if not dark else "#B55D7E"))
    p.drawChord(QRectF(-20, -22, 40, 26), 0, 180 * 16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFD43B"))
    p.drawEllipse(QPointF(0, -22), 2.5, 2.5)
    p.restore()


def _draw_camp_tent_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(QColor("#A86048"), 1.3))
    p.setBrush(QColor("#FFF5E4" if not dark else "#A89E8E"))
    p.drawPolygon(QPolygonF([QPointF(-18, 12), QPointF(0, -16), QPointF(18, 12)]))
    p.setBrush(QColor("#E07A5F"))
    p.drawRect(QRectF(-16, 7, 32, 5))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#3D302A"))
    p.drawPolygon(QPolygonF([QPointF(-6, 12), QPointF(0, -2), QPointF(6, 12)]))
    # 门口暖橘小篝火
    p.setBrush(QColor("#FF6B2B"))
    p.drawEllipse(QPointF(21, 9), 4.5, 5.5)
    p.setBrush(QColor("#FFE066"))
    p.drawEllipse(QPointF(21, 10), 2.5, 3.2)
    p.restore()


def _draw_mushroom_lamps_2d(p: QPainter, cx: float, cy: float, dark: bool) -> None:
    p.save()
    p.translate(cx, cy)
    for mx, my, s, col in ((-10, 2, 0.85, "#FF6B6B"), (0, -2, 1.1, "#FF922B"), (11, 3, 0.78, "#FFD43B")):
        if dark:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 224, 102, 75))
            p.drawEllipse(QPointF(mx, my - 4 * s), 11 * s, 9 * s)
        p.setPen(QPen(QColor("#6E4627"), 1.0))
        p.setBrush(QColor("#FFF4E6"))
        p.drawRoundedRect(QRectF(mx - 2.5 * s, my - 2 * s, 5 * s, 9 * s), 2, 2)
        p.setBrush(QColor(col))
        p.drawChord(QRectF(mx - 7.5 * s, my - 9 * s, 15 * s, 12 * s), 0, 180 * 16)
    p.restore()


def _draw_firefly_jars_2d(
    p: QPainter, grid_dim: int, ox: float, oy: float,
    step_x: float, step_y: float, tile_w: float, tile_h: float, dark: bool,
) -> None:
    n = grid_dim
    corners = (
        (ox, oy - tile_h * 0.52 - 14),
        (ox + (n - 1) * step_x + tile_w * 0.52 + 20, oy + (n - 1) * step_y),
        (ox, oy + 2 * (n - 1) * step_y + tile_h * 0.52 + 19),
        (ox - (n - 1) * step_x - tile_w * 0.52 - 20, oy + (n - 1) * step_y),
    )
    p.save()
    for jx, jy in corners:
        if dark:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 232, 120, 95))
            p.drawEllipse(QPointF(jx, jy), 10, 10)
        p.setPen(QPen(QColor("#74C0FC"), 1.1))
        p.setBrush(QColor(225, 245, 255, 190))
        p.drawRoundedRect(QRectF(jx - 4, jy - 5, 8, 10), 2.5, 2.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFE066"))
        p.drawEllipse(QPointF(jx, jy), 2.4, 2.4)
    p.restore()


def _draw_field_frame(
    p: QPainter, grid_dim: int, ox: float, oy: float,
    step_x: float, step_y: float, tile_w: float, tile_h: float, dark: bool,
) -> None:
    """绘制整片 3×3 或 4×4 菜园的温润泥土田埂外框，消除散落悬浮感。"""
    n = grid_dim
    # 外框四个顶点（紧贴最外圈地块外缘 + 14px 田埂厚度）
    top = QPointF(ox, oy - tile_h * 0.52 - 10)
    right = QPointF(ox + (n - 1) * step_x + tile_w * 0.52 + 16, oy + (n - 1) * step_y)
    bottom = QPointF(ox, oy + 2 * (n - 1) * step_y + tile_h * 0.52 + 16)
    left = QPointF(ox - (n - 1) * step_x - tile_w * 0.52 - 16, oy + (n - 1) * step_y)

    # 菜园外框投影
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(24, 58, 18, 62 if not dark else 95))
    sh = QPolygonF([QPointF(pt.x(), pt.y() + 6) for pt in (top, right, bottom, left)])
    p.drawPolygon(sh)

    # 田埂石砌厚底（暖浅土黄）
    p.setPen(QPen(QColor("#A37B4E" if not dark else "#4A3A2C"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    fg = QLinearGradient(top.x(), top.y(), bottom.x(), bottom.y())
    if dark:
        fg.setColorAt(0.0, QColor("#544334"))
        fg.setColorAt(1.0, QColor("#3B2E24"))
    else:
        fg.setColorAt(0.0, QColor("#DFC191"))
        fg.setColorAt(1.0, QColor("#C69B66"))
    p.setBrush(QBrush(fg))
    p.drawPolygon(QPolygonF([top, right, bottom, left]))

    # 内部暗泥底槽（凸显饱满土包之间的田沟层次）
    inset_pts = [
        QPointF(top.x(), top.y() + 6),
        QPointF(right.x() - 10, right.y()),
        QPointF(bottom.x(), bottom.y() - 7),
        QPointF(left.x() + 10, left.y()),
    ]
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#8C6239" if not dark else "#2B2019"))
    p.drawPolygon(QPolygonF(inset_pts))
    p.restore()


def _draw_foreground_fence(p: QPainter, w: int, h: int, dark: bool) -> None:
    """左下角厚实木栅栏（图二经典前景景深）。"""
    p.save()
    c_wood = QColor("#C98E56" if not dark else "#7D5634")
    c_top = QColor("#E4B07A" if not dark else "#9E6E44")
    c_out = QColor("#6E4222")
    # 左侧斜向围栏
    pts = [(12, h - 78), (64, h - 46), (118, h - 14)]
    p.setPen(QPen(c_out, 8.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(pts[0][0], pts[0][1] + 8), QPointF(pts[-1][0] + 18, pts[-1][1] + 18))
    p.setPen(QPen(c_wood, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(pts[0][0], pts[0][1] + 8), QPointF(pts[-1][0] + 18, pts[-1][1] + 18))

    p.setPen(QPen(c_out, 8.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(pts[0][0], pts[0][1] + 24), QPointF(pts[-1][0] + 18, pts[-1][1] + 34))
    p.setPen(QPen(c_wood, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(pts[0][0], pts[0][1] + 24), QPointF(pts[-1][0] + 18, pts[-1][1] + 34))

    for px, py in pts:
        p.setPen(QPen(c_out, 1.5))
        p.setBrush(c_wood)
        p.drawRoundedRect(QRectF(px - 6, py - 4, 12, 42), 4, 4)
        p.setBrush(c_top)
        p.drawEllipse(QPointF(px, py - 2), 6, 3.2)
    p.restore()


# ---------------------------------------------------------------- 动态田园微动效（烟囱青烟/游鱼/风车/摩天轮/孔明灯/看家宠）
def paint_live_scenic_fx(
    p: QPainter, phase: float, decor_eq, guard_pet: dict,
    dark: bool, chase_active: bool,
) -> None:
    """在缓存静态背景之上叠加轻盈的动态点缀（青烟、游鱼、风车/摩天轮旋转、孔明灯飘升、温泉热气、门口看家萌宠）。"""
    active = _resolve_active_decors(decor_eq)
    # 1) 烟囱袅袅青烟
    if not ("star_house" in active and "cottage" not in active):
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            prog = ((phase * 0.25 + i * 0.33) % 1.0)
            sx = 595.0 + math.sin(phase + i * 1.4) * 5.0 + prog * 10.0
            sy = 58.0 - prog * 28.0
            alpha = int(155 * (1.0 - prog))
            p.setBrush(QColor(255, 255, 255, max(0, alpha)))
            p.drawEllipse(QPointF(sx, sy), 4.5 + prog * 5.0, 3.5 + prog * 3.5)
        p.restore()

    # 2) 黄金风车旋转叶片
    if "gold_mill" in active:
        p.save()
        p.translate(442.0, 92.0)
        p.rotate(math.degrees(phase * 0.7))
        p.setPen(QPen(QColor("#7A4E2A"), 1.2))
        p.setBrush(QColor("#FFF3BF"))
        for a in (0, 90, 180, 270):
            p.save()
            p.rotate(a)
            p.drawRoundedRect(QRectF(-2.8, -24, 5.6, 21), 2, 2)
            p.restore()
        p.setBrush(QColor("#F08C00"))
        p.drawEllipse(QPointF(0, 0), 4.2, 4.2)
        p.restore()

    # 2.5) 迷你摩天轮缓慢旋转 + 彩色轿厢
    if "ferris_wheel" in active:
        p.save()
        p.translate(286.0, 86.0)
        p.setPen(QPen(QColor("#FFE066" if dark else "#F8F0E3"), 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), 22, 22)
        g_cols = ("#FF6B8A", "#FFB347", "#FFE066", "#69DB7C", "#74C0FC", "#C7A4FF")
        for i in range(6):
            ang = phase * 0.45 + i * (math.tau / 6.0)
            gx, gy = math.cos(ang) * 22.0, math.sin(ang) * 22.0
            p.setPen(QPen(QColor(240, 232, 220, 160), 1.0))
            p.drawLine(QPointF(0, 0), QPointF(gx, gy))
            p.setPen(QPen(QColor("#5C4028"), 0.9))
            p.setBrush(QColor(g_cols[i]))
            p.drawRoundedRect(QRectF(gx - 3.2, gy - 2.4, 6.4, 5.6), 2, 2)
        p.restore()

    # 2.6) 祈福孔明灯阵缓缓飘升
    if "sky_lanterns" in active:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for i, (lx, ly0) in enumerate(((248.0, 42.0), (312.0, 30.0), (378.0, 38.0), (446.0, 26.0), (508.0, 40.0))):
            dy = math.sin(phase * 0.7 + i * 1.4) * 5.0
            if dark:
                p.setBrush(QColor(255, 200, 90, 95))
                p.drawEllipse(QPointF(lx, ly0 + dy), 9.5, 9.5)
            p.setBrush(QColor("#FFB84D" if i % 2 == 0 else "#FFE066"))
            p.drawRoundedRect(QRectF(lx - 4.0, ly0 + dy - 5.5, 8.0, 10.5), 3, 3)
        p.restore()

    # 2.7) 露天温泉袅袅热气
    if "onsen_pool" in active:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            prog = (phase * 0.35 + i * 0.33) % 1.0
            sx = 44.0 + i * 6.0 + math.sin(phase * 1.6 + i) * 3.0
            sy = 208.0 - prog * 18.0
            p.setBrush(QColor(255, 255, 255, int(130 * (1.0 - prog))))
            p.drawEllipse(QPointF(sx, sy), 3.0 + prog * 3.0, 2.2 + prog * 2.2)
        p.restore()

    # 3) 池塘里两条小锦鲤悠闲游动
    p.save()
    for i, (rad_x, rad_y, speed, fcol) in enumerate(((26.0, 11.0, 0.45, "#FF922B"), (18.0, 8.0, -0.35, "#FFE066"))):
        ang = phase * speed + i * 2.4
        fx = 72.0 + math.cos(ang) * rad_x
        fy = 150.0 + math.sin(ang) * rad_y
        dx = -math.sin(ang) * speed
        dy = math.cos(ang) * speed
        p.save()
        p.translate(fx, fy)
        p.rotate(math.degrees(math.atan2(dy, dx)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(fcol))
        p.drawEllipse(QPointF(0, 0), 5.2, 2.4)
        p.drawPolygon(QPolygonF([QPointF(-4.5, 0), QPointF(-8.5, -2.8), QPointF(-8.5, 2.8)]))
        p.restore()
    p.restore()

    # 4) 夜晚星火萤火虫
    if dark:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(6):
            fx = 80.0 + i * 105.0 + math.sin(phase * 0.9 + i * 1.7) * 18.0
            fy = 148.0 + math.cos(phase * 1.1 + i * 2.1) * 26.0 + (i % 2) * 80.0
            a = int(120 + 110 * (0.5 + 0.5 * math.sin(phase * 2.0 + i * 1.3)))
            p.setBrush(QColor(255, 245, 145, a))
            p.drawEllipse(QPointF(fx, fy), 2.3, 2.3)
        p.restore()

    # 5) 窝边忠实守护萌宠（追贼动画进行时暂时离开窝去追贼）
    if not chase_active:
        _paint_guard_pet_at_house(p, 388.0, 134.0, guard_pet, phase)


def _paint_guard_pet_at_house(p: QPainter, x: float, y: float, pet_info: dict, phase: float) -> None:
    sp = str(pet_info.get("species") or "cat")
    spec = SPECIES.get(sp, SPECIES["cat"])
    body = QColor(spec["body"])
    inner = QColor(spec["inner"])
    bob = math.sin(phase * 1.4) * 1.6

    p.save()
    p.translate(x, y + bob)
    # 投影
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(24, 56, 20, 75))
    p.drawEllipse(QPointF(0, 12 - bob), 14, 5)
    # 身体与小圆耳（2.5D 黏土质感）
    p.setPen(contour_pen(body, 1.3))
    p.setBrush(clay_brush(0, 2, 13, 12, body))
    p.drawEllipse(QPointF(0, 3), 12.5, 10.5)
    # 耳朵
    if sp == "bunny":
        for sx in (-5.5, 5.5):
            p.drawEllipse(QPointF(sx, -13), 3.6, 8.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(inner)
            p.drawEllipse(QPointF(sx, -13), 1.8, 5.2)
            p.setPen(contour_pen(body, 1.3))
            p.setBrush(clay_brush(0, 2, 13, 12, body))
    else:
        for sx in (-8.0, 8.0):
            p.drawEllipse(QPointF(sx, -6.5), 4.6, 5.2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(inner)
            p.drawEllipse(QPointF(sx, -6.5), 2.3, 2.7)
            p.setPen(contour_pen(body, 1.3))
            p.setBrush(clay_brush(0, 2, 13, 12, body))
    # 头部
    p.drawEllipse(QPointF(0, -1.5), 11.5, 9.8)
    # 眼睛 + 腮红 + 开心微笑
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#2B2D42"))
    p.drawEllipse(QPointF(-4.2, -2.0), 1.6, 1.9)
    p.drawEllipse(QPointF(4.2, -2.0), 1.6, 1.9)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(-4.7, -2.6), 0.65, 0.65)
    p.drawEllipse(QPointF(3.7, -2.6), 0.65, 0.65)
    p.setBrush(QColor(255, 135, 155, 135))
    p.drawEllipse(QPointF(-7.2, 0.4), 2.3, 1.3)
    p.drawEllipse(QPointF(7.2, 0.4), 2.3, 1.3)
    p.setPen(QPen(QColor("#5C3D2E"), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(-2.6, -0.5, 5.2, 3.6), 200 * 16, 140 * 16)
    p.restore()


# ---------------------------------------------------------------- 饱满隆起“土包”地块绘制
def paint_soil_mound(
    p: QPainter, cx: float, cy: float, tile_w: float, tile_h: float,
    soil_id: str, *, locked: bool = False, unlock_lv: int = 1,
    hovered: bool = False, selected: bool = False,
    watered: bool = False, fertilized: str = "",
    phase: float = 0.0, dark: bool = False,
) -> None:
    """绘制图一/图二风格的饱满圆润立体土包（未解锁地块平滑融入草坪 + 小木桩）。"""
    hw, hh = tile_w * 0.475, tile_h * 0.475

    if locked:
        # 未解锁地块：融入嫩绿草皮 + 小木桩与柔和等级牌
        p.save()
        lawn = _pillowy_diamond(cx, cy, hw * 0.94, hh * 0.94, 0.24)
        p.setPen(QPen(QColor("#6FA843" if not dark else "#3D6644"), 1.2, Qt.PenStyle.DashLine))
        p.setBrush(QColor(152, 208, 92, 175) if not dark else QColor(44, 82, 54, 185))
        p.drawPath(lawn)
        # 四个小木桩
        p.setPen(QPen(QColor("#6E4627"), 1.0))
        p.setBrush(QColor("#C68B59"))
        for dx, dy in ((0, -hh * 0.62), (hw * 0.62, 0), (0, hh * 0.62), (-hw * 0.62, 0)):
            p.drawRoundedRect(QRectF(cx + dx - 2.2, cy + dy - 5, 4.4, 7.5), 1.5, 1.5)
        f = QFont(p.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#3E6324" if not dark else "#B8E0BE"))
        p.drawText(QRectF(cx - 34, cy - 10, 68, 20), f"🔒Lv.{unlock_lv}", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.restore()
        return

    spec = CFG.SOIL_BY_ID.get(soil_id, CFG.SOIL_BY_ID["normal"])
    top_col = QColor(spec.top_hex)
    side_col = QColor(spec.side_hex)
    acc_col = QColor(spec.accent_hex)

    # 1) 饱满土包底部厚阴影与侧面厚度
    p.save()
    base_path = _pillowy_diamond(cx, cy + 4.5, hw * 1.01, hh * 1.01, 0.24)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(side_col.darker(122))
    p.drawPath(base_path)

    # 2) 主土包隆起圆顶（径向渐变：中心高光微凸 → 边缘温润深色）
    mound_path = _pillowy_diamond(cx, cy - 1.0, hw, hh, 0.25)
    mg = QRadialGradient(QPointF(cx - hw * 0.14, cy - hh * 0.22), hw * 1.08)
    mg.setColorAt(0.0, top_col.lighter(124))
    mg.setColorAt(0.55, top_col)
    mg.setColorAt(1.0, side_col)
    border_col = QColor("#FFF3BF") if selected else (QColor("#FFFFFF") if hovered else side_col.darker(135))
    border_w = 2.4 if selected else (1.9 if hovered else 1.2)
    p.setPen(QPen(border_col, border_w))
    p.setBrush(QBrush(mg))
    p.drawPath(mound_path)

    # 3) 土包表面质感（垄沟纹 + 细碎土粒）
    p.setClipPath(mound_path)
    p.setPen(QPen(side_col.darker(118), 1.0))
    for off in (-9.0, 0.0, 9.0):
        p.drawArc(QRectF(cx - hw * 0.56, cy + off - 6.0, hw * 1.12, 11.0), 195 * 16, 150 * 16)

    # 细碎土粒点
    p.setPen(Qt.PenStyle.NoPen)
    specks = ((-18, -3), (15, -4), (-8, 8), (11, 7), (0, -9), (-22, 4), (20, 2))
    for sx, sy in specks:
        p.setBrush(QColor(side_col.darker(130).red(), side_col.darker(130).green(), side_col.darker(130).blue(), 110))
        p.drawEllipse(QPointF(cx + sx, cy + sy), 1.6, 1.1)

    # 4) 湿润浇水光泽（已浇水）
    if watered:
        p.setBrush(QColor(80, 175, 255, 42))
        p.drawEllipse(QPointF(cx, cy - 1), hw * 0.62, hh * 0.56)

    # 5) 金壤闪烁金星 & 星辉土梦幻紫星光（图一标志性高级土光效！）
    if soil_id == "gold":
        for i, (sx, sy) in enumerate(((-28, 0), (0, -14), (28, 0), (0, 14), (-14, -7), (14, 7), (-14, 7), (14, -7))):
            a = int(155 + 95 * math.sin(phase * 1.8 + i * 0.9))
            p.setBrush(QColor(255, 245, 185, max(80, min(255, a))))
            p.drawPath(_star4_path(cx + sx, cy + sy - 1, 3.0))
    elif soil_id == "starlight":
        for i, (sx, sy) in enumerate(((-24, -2), (18, -7), (22, 4), (-12, 9), (4, -12), (-2, 5))):
            a = int(150 + 100 * math.sin(phase * 2.1 + i * 1.1))
            p.setBrush(QColor(232, 212, 255, max(80, min(255, a))))
            p.drawPath(_star4_path(cx + sx, cy + sy - 1, 3.4))
    elif soil_id == "fertile":
        p.setBrush(QColor(acc_col.red(), acc_col.green(), acc_col.blue(), 85))
        p.drawEllipse(QPointF(cx - 10, cy - 4), 10, 4.5)

    # 6) 化肥金边光圈
    if fertilized:
        p.setClipping(False)
        fcol = QColor("#FFD43B") if fertilized == "super" else QColor("#69DB7C")
        p.setPen(QPen(fcol, 1.8, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(_pillowy_diamond(cx, cy - 1.0, hw * 0.92, hh * 0.92, 0.24))

    p.restore()
