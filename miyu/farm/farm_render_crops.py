"""
「🌱 萌宠小农场」绘本级分层作物与悬浮气泡渲染器（纯 QPainter，零外部图片）。
  · 4 阶段细腻生长（种子窝 → 双子叶嫩芽 → 茂盛枝叶花苞 → 29 种作物专属饱满植株）
  · 巨型作物（1.62× 夸张大尺寸 + 呼吸金光 + 可爱微表情 + 星芒，致敬图二大南瓜风格）
  · 稀有变异（彩虹棱镜 / 双生并蒂 / 发光萤火）与枯死低垂形态
  · 图二同款头顶发光「⭐ 可摘 / 🖐 可偷 / 💧 帮浇 / 🛡️ 保护」悬浮气泡
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
    QRadialGradient, QTextOption,
)

from ..pet3d import clay_brush, contour_pen
from . import farm_config as CFG


def _star5_path(cx: float, cy: float, r_out: float, r_in: float | None = None) -> QPainterPath:
    ri = r_out * 0.46 if r_in is None else r_in
    path = QPainterPath()
    for i in range(10):
        ang = -math.pi / 2.0 + i * math.pi / 5.0
        r = r_out if i % 2 == 0 else ri
        pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _draw_leaf(p: QPainter, x: float, y: float, rx: float, ry: float, angle_deg: float, col: QColor) -> None:
    p.save()
    p.translate(x, y)
    p.rotate(angle_deg)
    g = QLinearGradient(-rx, -ry, rx, ry)
    g.setColorAt(0.0, col.lighter(126))
    g.setColorAt(1.0, col.darker(118))
    p.setPen(QPen(col.darker(145), 1.1))
    p.setBrush(QBrush(g))
    path = QPainterPath(QPointF(-rx, 0))
    path.quadTo(0, -ry * 1.4, rx, 0)
    path.quadTo(0, ry * 1.4, -rx, 0)
    path.closeSubpath()
    p.drawPath(path)
    p.setPen(QPen(col.lighter(142), 0.9))
    p.drawLine(QPointF(-rx * 0.65, 0), QPointF(rx * 0.65, 0))
    p.restore()


def _draw_foliage_bed(p: QPainter, leaf_col: QColor, spread: float = 1.0) -> None:
    """茂盛多层叶丛底座，让每棵成熟作物把土包撑得丰满立体。"""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(25, 45, 18, 68))
    p.drawEllipse(QPointF(0, 3), 24 * spread, 10 * spread)
    dark_l = leaf_col.darker(122)
    lit_l = leaf_col.lighter(115)
    leaves = (
        (-16 * spread, -2, 13 * spread, 6.2, -26, dark_l),
        (16 * spread, -2, 13 * spread, 6.2, 26, dark_l),
        (-10 * spread, -8, 12 * spread, 5.8, -52, leaf_col),
        (10 * spread, -8, 12 * spread, 5.8, 52, leaf_col),
        (0, -11, 11 * spread, 5.6, -90, lit_l),
        (-11 * spread, 3, 10 * spread, 4.8, 18, lit_l),
        (11 * spread, 3, 10 * spread, 4.8, -18, lit_l),
    )
    for lx, ly, rx, ry, ang, col in leaves:
        _draw_leaf(p, lx, ly, rx, ry, ang, col)


def _draw_glossy_orb(p: QPainter, x: float, y: float, rx: float, ry: float, col: QColor) -> None:
    p.setPen(contour_pen(col, 1.25))
    p.setBrush(clay_brush(x, y, rx, ry, col))
    p.drawEllipse(QPointF(x, y), rx, ry)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 175))
    p.drawEllipse(QPointF(x - rx * 0.34, y - ry * 0.34), max(1.4, rx * 0.26), max(1.1, ry * 0.20))


def _draw_cute_giant_face(p: QPainter, cx: float, cy: float, scale: float = 1.0) -> None:
    """图二同款巨型作物 Q 萌开心笑脸（自然点缀在巨型果实正面）。"""
    p.save()
    p.translate(cx, cy)
    p.scale(scale, scale)
    # 弯弯笑眼
    p.setPen(QPen(QColor("#4A2C16"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(-9.5, -5.5, 6.5, 5.5), 15 * 16, 150 * 16)
    p.drawArc(QRectF(3.0, -5.5, 6.5, 5.5), 15 * 16, 150 * 16)
    # 开心大笑嘴
    p.setBrush(QColor("#FFF9F0"))
    p.drawChord(QRectF(-7.5, -0.5, 15.0, 9.5), 185 * 16, 170 * 16)
    # 粉嫩腮红
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 120, 140, 130))
    p.drawEllipse(QPointF(-10.5, 1.0), 3.0, 1.8)
    p.drawEllipse(QPointF(10.5, 1.0), 3.0, 1.8)
    p.restore()


# ---------------------------------------------------------------- 29 种作物专属成熟绘制
def _paint_species_mature(p: QPainter, crop: CFG.CropSpec, body: QColor, leaf: QColor, is_giant: bool) -> None:
    cid = crop.id

    # 1) 根茎类：半埋土中圆润大萝卜 / 胡萝卜 / 粽香糯米
    if cid in ("radish", "carrot", "zongzi"):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(30, 48, 20, 68))
        p.drawEllipse(QPointF(0, 5), 21, 8.5)
        if cid == "zongzi":
            # 翠绿粽叶包裹糯米团 + 红绳
            _draw_foliage_bed(p, leaf, 0.85)
            p.setPen(contour_pen(QColor("#2B8A3E"), 1.4))
            p.setBrush(clay_brush(0, -10, 16, 14, QColor("#51CF66")))
            p.drawPolygon(QPolygonF([QPointF(0, -26), QPointF(16, -2), QPointF(-16, -2)]))
            p.setPen(QPen(QColor("#E03131"), 1.8))
            p.drawLine(QPointF(-9, -11), QPointF(9, -11))
            p.drawLine(QPointF(0, -22), QPointF(0, -3))
        else:
            # 蓬松羽状萝卜缨
            for ang, lx, ly in ((-55, -10, -24), (-22, -4, -29), (18, 5, -28), (52, 11, -23), (0, 0, -31)):
                _draw_leaf(p, lx, ly, 11.5, 4.6, ang - 90, leaf)
            # 半埋在土里的圆润大块根
            p.setPen(contour_pen(body, 1.5))
            p.setBrush(clay_brush(0, -8, 15, 14, body))
            root = QPainterPath(QPointF(-14, -10))
            root.quadTo(-14, -22, 0, -22)
            root.quadTo(14, -22, 14, -10)
            root.quadTo(10, 3, 0, 7)
            root.quadTo(-10, 3, -14, -10)
            root.closeSubpath()
            p.drawPath(root)
            # 萝卜肩部清新渐绿 / 胡萝卜横纹
            if cid == "radish":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(135, 224, 115, 130))
                p.drawChord(QRectF(-13, -22, 26, 12), 0, 180 * 16)
            else:
                p.setPen(QPen(body.darker(130), 1.1))
                p.drawLine(QPointF(-8, -14), QPointF(2, -13))
                p.drawLine(QPointF(-3, -7), QPointF(8, -6))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 165))
            p.drawEllipse(QPointF(-5.5, -14), 3.4, 2.2)
            if is_giant:
                _draw_cute_giant_face(p, 0, -9, 0.88)
        return

    # 2) 包心叶菜：嫩小白菜（图二右上角饱满包心大白菜！）/ 冰爽薄荷
    if cid in ("bokchoy", "mint"):
        _draw_foliage_bed(p, leaf, 1.05)
        if cid == "bokchoy":
            for ang in (-42, 42, -18, 18):
                _draw_leaf(p, math.sin(math.radians(ang)) * 11, -13, 12, 7.5, ang - 90, body)
            _draw_glossy_orb(p, 0, -11, 13, 11.5, body.lighter(116))
            # 白嫩菜帮脉络
            p.setPen(QPen(QColor("#F8FFF0"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(-8, -17, 16, 12), 200 * 16, 140 * 16)
            p.drawLine(QPointF(0, -18), QPointF(0, -3))
            if is_giant:
                _draw_cute_giant_face(p, 0, -11, 0.85)
        else:
            # 冰爽薄荷：清透叠叶 + 冰晶微闪
            for lx, ly, ang in ((-9, -15, -30), (9, -15, 30), (-5, -22, -18), (5, -22, 18), (0, -25, 0)):
                _draw_leaf(p, lx, ly, 10, 5.2, ang - 90, body)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#E6FCF5"))
            p.drawEllipse(QPointF(-3, -24), 2.5, 2.5)
            p.drawEllipse(QPointF(6, -16), 2.0, 2.0)
        return

    # 3) 大圆瓜/球茎类：蜜糖南瓜（图二大笑南瓜！）/ 翡翠甜瓜 / 蜜香洋葱 / 桂花月饼瓜
    if cid in ("pumpkin", "melon", "turnip", "moonmelon"):
        _draw_foliage_bed(p, leaf, 1.08)
        # 卷须瓜藤
        p.setPen(QPen(leaf.darker(115), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(10, -24, 14, 12), 0, 240 * 16)
        # 瓜体
        rx, ry = (18.0, 14.5) if cid in ("pumpkin", "melon", "moonmelon") else (15.5, 13.5)
        _draw_glossy_orb(p, 0, -12, rx, ry, body)
        # 专属纹路
        if cid == "pumpkin":
            p.setPen(QPen(body.darker(128), 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-12, -26, 24, 28), 25 * 16, 130 * 16)
            p.drawArc(QRectF(-6, -26, 12, 28), 0, 360 * 16)
            # 绿色瓜蒂
            p.setPen(QPen(QColor("#2B8A3E"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(0, -26), QPointF(3, -32))
            _draw_leaf(p, -6, -26, 7.5, 3.2, -24, leaf)
            _draw_leaf(p, 7, -25, 7.5, 3.2, 20, leaf)
        elif cid == "melon":
            p.setPen(QPen(QColor("#208A5E"), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for dx in (-8, 0, 8):
                p.drawArc(QRectF(dx - 5, -26, 10, 28), 10 * 16, 160 * 16)
        elif cid == "moonmelon":
            # 桂花月饼花边压纹
            p.setPen(QPen(QColor("#FFF3BF"), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, -12), 11, 8.5)
            p.drawEllipse(QPointF(0, -12), 5.5, 4.2)
        else:
            # 洋葱顶芽
            p.setPen(QPen(leaf, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(0, -25), QPointF(-4, -34))
            p.drawLine(QPointF(0, -25), QPointF(4, -33))
        if is_giant:
            _draw_cute_giant_face(p, 0, -11, 1.0)
        return

    # 4) 玉米：挺拔金黄玉米棒 + 翠绿包叶 + 金丝顶穗
    if cid == "corn":
        _draw_foliage_bed(p, leaf, 0.95)
        for dx, dy, tilt in ((-6, -15, -10), (6, -13, 12)):
            p.save()
            p.translate(dx, dy)
            p.rotate(tilt)
            p.setPen(contour_pen(body, 1.3))
            p.setBrush(clay_brush(0, 0, 7.5, 14, body))
            p.drawEllipse(QPointF(0, 0), 7.0, 13.5)
            # 玉米粒格纹
            p.setPen(QPen(QColor("#E6A100"), 0.85))
            for gy in (-8, -3, 2, 7):
                p.drawLine(QPointF(-5.5, gy), QPointF(5.5, gy))
            p.drawLine(QPointF(0, -12), QPointF(0, 11))
            # 底部包叶
            _draw_leaf(p, -5, 7, 8, 3.6, -55, leaf)
            _draw_leaf(p, 5, 7, 8, 3.6, 55, leaf)
            # 顶穗金丝
            p.setPen(QPen(QColor("#D9822B"), 1.2))
            p.drawLine(QPointF(0, -13), QPointF(-3, -18))
            p.drawLine(QPointF(0, -13), QPointF(2, -18))
            p.restore()
        return

    # 5) 灌木簇果类：番茄 / 草莓 / 蓝莓 / 车厘子 / 无花果 / 金桔 / 汤圆果
    if cid in ("tomato", "strawberry", "blueberry", "cherry", "fig", "kumquat", "tangyuan"):
        _draw_foliage_bed(p, leaf, 1.08)
        # 茂密圆润灌木冠
        p.setPen(QPen(leaf.darker(138), 1.2))
        p.setBrush(clay_brush(0, -14, 19, 13, leaf))
        p.drawEllipse(QPointF(0, -14), 19, 13)
        p.drawEllipse(QPointF(-10, -10), 12, 9)
        p.drawEllipse(QPointF(10, -10), 12, 9)
        # 挂满亮晶晶的小果子 + 小白花
        spots = ((-11, -11, 5.2), (10, -10, 5.2), (0, -19, 5.8), (-4, -6, 5.4), (6, -17, 4.8), (-10, -18, 4.5))
        if cid == "strawberry":
            for fx, fy, fr in spots[:5]:
                p.setPen(contour_pen(body, 1.1))
                p.setBrush(clay_brush(fx, fy, fr, fr * 1.15, body))
                sp = QPainterPath(QPointF(fx - fr, fy - fr * 0.4))
                sp.quadTo(fx, fy - fr * 1.3, fx + fr, fy - fr * 0.4)
                sp.quadTo(fx + fr * 0.6, fy + fr * 1.1, fx, fy + fr * 1.25)
                sp.quadTo(fx - fr * 0.6, fy + fr * 1.1, fx - fr, fy - fr * 0.4)
                p.drawPath(sp)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFF3BF"))
                p.drawEllipse(QPointF(fx - 1.5, fy), 0.9, 0.9)
                p.drawEllipse(QPointF(fx + 1.5, fy + 1.2), 0.9, 0.9)
                p.setBrush(QColor("#51CF66"))
                p.drawEllipse(QPointF(fx, fy - fr * 0.75), fr * 0.65, 2.0)
        elif cid == "tangyuan":
            # 粉白汤圆果集群
            for i, (fx, fy, fr) in enumerate(spots[:5]):
                c = QColor("#FFF5F8") if i % 2 == 0 else QColor("#FFC9DE")
                _draw_glossy_orb(p, fx, fy, fr * 1.05, fr * 0.95, c)
        else:
            for fx, fy, fr in spots:
                _draw_glossy_orb(p, fx, fy, fr, fr * 0.95, body)
        # 点缀 2 朵小白花
        p.setPen(Qt.PenStyle.NoPen)
        for bx, by in ((-15, -14), (14, -15)):
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(bx, by), 2.8, 2.4)
            p.setBrush(QColor("#FFD43B"))
            p.drawEllipse(QPointF(bx, by), 1.1, 1.0)
        if is_giant:
            _draw_glossy_orb(p, 0, -14, 13.5, 12.5, body)
            _draw_cute_giant_face(p, 0, -13, 0.82)
        return

    # 6) 棚架藤蔓类：紫晶葡萄 / 月光魔豆
    if cid in ("grape", "moonbean"):
        _draw_foliage_bed(p, leaf, 1.0)
        # 迷你木质棚架
        p.setPen(QPen(QColor("#8D6239"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(-15, 2), QPointF(-12, -28))
        p.drawLine(QPointF(15, 2), QPointF(12, -28))
        p.drawLine(QPointF(-16, -24), QPointF(16, -24))
        for lx, ly, ang in ((-12, -25, -25), (0, -27, 0), (12, -25, 25)):
            _draw_leaf(p, lx, ly, 10, 5.2, ang, leaf)
        # 倒三角大串葡萄 / 发光魔豆荚
        if cid == "grape":
            for gx, gy in ((-7, -19), (0, -19), (7, -19), (-4, -13), (4, -13), (0, -7)):
                _draw_glossy_orb(p, gx, gy, 4.6, 4.6, body)
        else:
            # 弯月状发光魔豆荚
            for dx, dy, tilt in ((-6, -14, -18), (6, -14, 18), (0, -18, 0)):
                p.save()
                p.translate(dx, dy)
                p.rotate(tilt)
                _draw_glossy_orb(p, 0, 0, 5.2, 10.5, body)
                p.restore()
        return

    # 7) 仙桃 / 火龙果 / 星辉杨桃 / 松露 / 糖霜松果
    if cid in ("peach", "dragonfruit", "starfruit", "truffle", "pinecone"):
        _draw_foliage_bed(p, leaf, 1.02)
        if cid == "peach":
            # 粉嫩尖顶大仙桃
            p.setPen(contour_pen(QColor("#F06595"), 1.4))
            g = QRadialGradient(QPointF(-5, -18), 22)
            g.setColorAt(0.0, QColor("#FFF0F6"))
            g.setColorAt(0.55, QColor("#FFA8A8"))
            g.setColorAt(1.0, QColor("#F06595"))
            p.setBrush(QBrush(g))
            pp = QPainterPath(QPointF(0, -30))
            pp.cubicTo(19, -22, 18, 2, 0, 2)
            pp.cubicTo(-18, 2, -19, -22, 0, -30)
            p.drawPath(pp)
            if is_giant:
                _draw_cute_giant_face(p, 0, -12, 0.88)
        elif cid == "dragonfruit":
            _draw_glossy_orb(p, 0, -13, 14.5, 16.0, body)
            for lx, ly, ang in ((-13, -15, -45), (13, -15, 45), (-11, -5, -70), (11, -5, 70), (0, -28, -90)):
                _draw_leaf(p, lx, ly, 6.5, 2.8, ang, leaf)
            if is_giant:
                _draw_cute_giant_face(p, 0, -12, 0.82)
        elif cid == "starfruit":
            p.setPen(contour_pen(body, 1.5))
            p.setBrush(clay_brush(0, -14, 18, 18, body))
            p.drawPath(_star5_path(0, -14, 18.5, 9.2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 180))
            p.drawEllipse(QPointF(-4, -19), 3.2, 2.2)
            if is_giant:
                _draw_cute_giant_face(p, 0, -13, 0.78)
        elif cid == "truffle":
            for tx, ty, tr in ((-9, -6, 8.5), (9, -5, 8.0), (0, -13, 10.5)):
                _draw_glossy_orb(p, tx, ty, tr, tr * 0.82, body)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFF3BF"))
                p.drawEllipse(QPointF(tx - 2, ty - 2), 1.6, 1.2)
                p.drawEllipse(QPointF(tx + 3, ty), 1.4, 1.1)
        else:
            # 糖霜松果（圣诞松树尖+红浆果）
            p.setPen(contour_pen(QColor("#2B8A3E"), 1.3))
            p.setBrush(clay_brush(0, -15, 14, 16, body))
            p.drawPolygon(QPolygonF([QPointF(0, -32), QPointF(15, -4), QPointF(-15, -4)]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawPolygon(QPolygonF([QPointF(0, -32), QPointF(6.5, -20), QPointF(-6.5, -20)]))
            p.setBrush(QColor("#FA5252"))
            for bx, by in ((-5, -13), (5, -11), (0, -7)):
                p.drawEllipse(QPointF(bx, by), 2.8, 2.8)
        return

    # 8) 精致花卉类：向日葵 / 薰衣草 / 玫瑰 / 冰心雪莲 / 梦境星兰
    _draw_foliage_bed(p, leaf, 1.04)
    if cid == "sunflower":
        p.setPen(QPen(QColor("#37B24D"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0, 2), QPointF(0, -18))
        p.setPen(QPen(QColor("#D98200"), 0.9))
        p.setBrush(QColor("#FFD43B"))
        for i in range(12):
            ang = math.radians(i * 30)
            p.save()
            p.translate(math.cos(ang) * 11, -20 + math.sin(ang) * 9)
            p.rotate(i * 30)
            p.drawEllipse(QPointF(0, 0), 6.2, 3.0)
            p.restore()
        _draw_glossy_orb(p, 0, -20, 8.2, 7.2, QColor("#6E4427"))
        if is_giant:
            _draw_cute_giant_face(p, 0, -20, 0.72)
    elif cid == "lavender":
        for dx, h_off, tilt in ((-9, -24, -14), (0, -29, 0), (9, -24, 14)):
            p.save()
            p.translate(dx, 0)
            p.rotate(tilt)
            p.setPen(QPen(QColor("#37B24D"), 2.0))
            p.drawLine(QPointF(0, 2), QPointF(0, h_off + 8))
            for sy in range(int(h_off), -8, 5):
                _draw_glossy_orb(p, -2.5, sy, 3.2, 2.4, body)
                _draw_glossy_orb(p, 2.5, sy + 1.5, 3.2, 2.4, body.lighter(114))
            p.restore()
    elif cid == "lotus":
        # 冰心雪莲：睡莲底座 + 层层冰雪花瓣
        p.setPen(QPen(QColor("#74C0FC"), 1.2))
        for i in range(8):
            ang = math.radians(i * 45)
            p.setBrush(QColor("#F3F0FF") if i % 2 == 0 else QColor("#D0EBFF"))
            p.drawEllipse(QPointF(math.cos(ang) * 10, -14 + math.sin(ang) * 7), 8.0, 4.6)
        _draw_glossy_orb(p, 0, -15, 6.2, 5.2, QColor("#FFE066"))
    else:
        # 绒光玫瑰 / 梦境星兰
        p.setPen(contour_pen(body, 1.2))
        for i in range(6):
            ang = math.radians(i * 60)
            p.setBrush(clay_brush(math.cos(ang) * 7, -17 + math.sin(ang) * 6, 7.5, 6.5, body))
            p.drawEllipse(QPointF(math.cos(ang) * 7.5, -17 + math.sin(ang) * 6.0), 7.5, 6.2)
        _draw_glossy_orb(p, 0, -17, 6.8, 5.8, body.lighter(124))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFF3BF"))
        p.drawEllipse(QPointF(0, -17), 3.0, 2.6)


# ---------------------------------------------------------------- 4 阶段主入口
def paint_crop_on_mound(
    p: QPainter, cx: float, cy: float, crop_id: str, stage: str,
    outcome: str, mutation: str, phase: float, bounce: float = 0.0,
) -> None:
    crop = CFG.CROP_BY_ID.get(crop_id)
    if crop is None:
        return
    body = QColor(crop.body_hex)
    leaf = QColor(crop.leaf_hex)
    bob = -abs(math.sin(bounce * 12.0)) * 9.0 if bounce > 0 else math.sin(phase + cx * 0.04) * 1.1

    p.save()
    p.translate(cx, cy - 3.0 + bob)

    if stage == "seed":
        # 种子窝：小泥包 + 3 颗饱满种子 + 冒头嫩尖
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(48, 30, 16, 95))
        p.drawEllipse(QPointF(0, 1), 13, 5.5)
        p.setPen(QPen(QColor("#6E4627"), 1.0))
        p.setBrush(QColor("#E9C46A"))
        for sx, sy in ((-5, 0), (5, 1), (0, -2.5)):
            p.drawEllipse(QPointF(sx, sy), 3.6, 2.4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#74C655"))
        p.drawEllipse(QPointF(0, -5), 2.5, 3.8)
        p.restore()
        return

    if stage == "sprout":
        # 发芽：圆润双子叶嫩芽 + 露珠
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(28, 48, 18, 55))
        p.drawEllipse(QPointF(0, 3), 12, 4.5)
        p.setPen(QPen(QColor("#2F9E44"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0, 2), QPointF(0, -10))
        _draw_leaf(p, -8, -12, 8.5, 4.6, -24, QColor("#69DB7C"))
        _draw_leaf(p, 8, -12, 8.5, 4.6, 24, QColor("#51CF66"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#E7F5FF"))
        p.drawEllipse(QPointF(-8, -13), 1.8, 1.5)
        p.restore()
        return

    if stage == "growing":
        # 长大：茂盛灌木叶丛 + 初现花苞
        _draw_foliage_bed(p, leaf, 0.85)
        _draw_glossy_orb(p, -5, -13, 4.2, 4.0, body.lighter(115))
        _draw_glossy_orb(p, 5, -15, 4.5, 4.2, body.lighter(115))
        p.restore()
        return

    if outcome == "dead":
        # 枯死：灰暗低垂枝条 + 干枯蜷叶
        p.setPen(QPen(QColor("#6C757D"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(0, 2))
        path.quadTo(6, -15, 16, -6)
        p.drawPath(path)
        _draw_leaf(p, -8, -5, 7.5, 3.2, 32, QColor("#868E96"))
        _draw_leaf(p, 14, -4, 7.5, 3.2, 138, QColor("#868E96"))
        p.restore()
        return

    # 成熟态（普通 / 巨型 / 稀有变异）
    is_giant = outcome in ("giant", "mutation")
    scale = 1.56 if is_giant else 1.06

    if is_giant:
        pulse = 1.0 + 0.08 * math.sin(phase * 2.2)
        if outcome == "mutation":
            if mutation == "rainbow":
                hue = int((phase * 70.0) % 360)
                glow = QColor.fromHsv(hue, 185, 255, 115)
                body = QColor.fromHsv((hue + 45) % 360, 170, 252)
            elif mutation == "glow":
                glow = QColor(115, 232, 255, 145)
                body = body.lighter(128)
            elif mutation == "frost":
                glow = QColor(150, 220, 255, 150)
                body = QColor(196, 236, 255)
            elif mutation == "lava":
                glow = QColor(255, 110, 40, 150)
                body = QColor(70, 34, 30)
            elif mutation == "gold":
                glow = QColor(255, 205, 70, 155)
                body = QColor(255, 201, 77)
            elif mutation == "star":
                glow = QColor(170, 140, 255, 150)
                body = QColor(92, 72, 170)
            else:
                glow = QColor(255, 155, 215, 135)
        else:
            glow = QColor(255, 218, 72, 125)
        p.setPen(Qt.PenStyle.NoPen)
        rg = QRadialGradient(QPointF(0, -14), 34 * pulse)
        rg.setColorAt(0.0, glow)
        rg.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(0, -14), 34 * pulse, 24 * pulse)

    if outcome == "mutation" and mutation == "twin":
        for dx in (-11.0, 11.0):
            p.save()
            p.translate(dx, 0)
            p.scale(1.14, 1.14)
            _paint_species_mature(p, crop, body, leaf, is_giant=True)
            p.restore()
    else:
        p.save()
        p.scale(scale, scale)
        _paint_species_mature(p, crop, body, leaf, is_giant=is_giant)
        p.restore()

    # 巨型/变异星芒闪烁
    if is_giant:
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(4):
            a = phase * 1.4 + i * math.pi * 0.5
            sx = math.cos(a) * 26.0
            sy = -18.0 + math.sin(a) * 14.0
            sc = QColor.fromHsv(int((phase * 95 + i * 90) % 360), 195, 255) if mutation == "rainbow" else QColor("#FFF3BF")
            p.setBrush(sc)
            p.drawPath(_star5_path(sx, sy, 4.6))

    p.restore()


# ---------------------------------------------------------------- 图二同款悬浮气泡（⭐可摘 / 🖐可偷 / 💧帮浇）
def paint_plot_floating_badge(
    p: QPainter, cx: float, cy: float, kind: str, text: str, phase: float, *, giant: bool = False,
) -> None:
    """绘制图二中标志性的头顶发光圆泡 + 紧凑胶囊标签。"""
    y_off = (-54.0 if giant else (-41.0 if kind in ("harvest", "steal", "dew", "water") else -26.0)) + math.sin(phase * 1.8 + cx * 0.03) * 2.2
    bx, by = cx, cy + y_off

    p.save()
    if kind in ("harvest", "steal", "dew", "water"):
        # 发光半透明珍珠圆泡
        orb_r = 11.2
        orb_g = QRadialGradient(QPointF(bx - 2.6, by - 3.2), orb_r * 1.3)
        if kind == "harvest":
            orb_g.setColorAt(0.0, QColor(255, 255, 245, 245))
            orb_g.setColorAt(0.75, QColor(255, 242, 185, 222))
            orb_g.setColorAt(1.0, QColor(240, 198, 70, 190))
            rim = QColor("#FFF9DB")
            pill_bg = QColor(92, 138, 46, 228)
        elif kind == "steal":
            orb_g.setColorAt(0.0, QColor(255, 250, 240, 245))
            orb_g.setColorAt(0.75, QColor(255, 200, 165, 225))
            orb_g.setColorAt(1.0, QColor(240, 95, 65, 198))
            rim = QColor("#FFE8CC")
            pill_bg = QColor(224, 72, 48, 232)
        elif kind == "dew":
            orb_g.setColorAt(0.0, QColor(255, 245, 255, 245))
            orb_g.setColorAt(0.75, QColor(225, 195, 255, 225))
            orb_g.setColorAt(1.0, QColor(155, 95, 240, 198))
            rim = QColor("#F3D9FA")
            pill_bg = QColor(138, 66, 214, 232)
        else:
            orb_g.setColorAt(0.0, QColor(240, 252, 255, 245))
            orb_g.setColorAt(0.75, QColor(165, 230, 255, 225))
            orb_g.setColorAt(1.0, QColor(50, 165, 235, 198))
            rim = QColor("#D0EBFF")
            pill_bg = QColor(28, 126, 214, 228)

        p.setPen(QPen(rim, 1.6))
        p.setBrush(QBrush(orb_g))
        p.drawEllipse(QPointF(bx, by), orb_r, orb_r)

        # 圆泡内图标
        if kind == "harvest":
            p.setPen(QPen(QColor("#D98200"), 1.0))
            p.setBrush(QColor("#FFD43B"))
            p.drawPath(_star5_path(bx, by, 6.8))
        else:
            fi = QFont(p.font())
            fi.setPixelSize(11)
            p.setFont(fi)
            p.setPen(QColor("#1D1D1F"))
            ico = "🖐" if kind == "steal" else ("✨" if kind == "dew" else "💧")
            p.drawText(QRectF(bx - 11, by - 11, 22, 22), ico, QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 下方胶囊标签（如「可摘」「可偷」「露珠」「帮浇」）
        ft = QFont(p.font())
        ft.setPixelSize(9)
        ft.setWeight(QFont.Weight.Bold)
        p.setFont(ft)
        tw = max(34.0, p.fontMetrics().horizontalAdvance(text[:6]) + 10.0)
        pill_r = QRectF(bx - tw * 0.5, by + 6.5, tw, 13.5)
        p.setPen(QPen(QColor(255, 255, 255, 190), 0.9))
        p.setBrush(pill_bg)
        p.drawRoundedRect(pill_r, 6.5, 6.5)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(pill_r, text[:6], QTextOption(Qt.AlignmentFlag.AlignCenter))
    else:
        # 紧凑文字胶囊（保护期 / 被偷光 / 枯死 / 倒计时）
        col_map = {
            "protect": QColor(25, 113, 194, 218),
            "empty_steal": QColor(73, 80, 87, 215),
            "dead": QColor(108, 117, 125, 220),
            "timer": QColor(20, 26, 36, 182),
        }
        ft = QFont(p.font())
        ft.setPixelSize(9)
        ft.setWeight(QFont.Weight.Bold)
        p.setFont(ft)
        tw = max(40.0, p.fontMetrics().horizontalAdvance(text) + 12.0)
        rect = QRectF(bx - tw * 0.5, by + 2.0, tw, 14.5)
        p.setPen(QPen(QColor(255, 255, 255, 95), 0.9))
        p.setBrush(col_map.get(kind, QColor(20, 26, 36, 180)))
        p.drawRoundedRect(rect, 7.2, 7.2)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect, text, QTextOption(Qt.AlignmentFlag.AlignCenter))
    p.restore()
