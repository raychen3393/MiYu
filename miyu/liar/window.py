"""
萌宠骗子酒馆 · 游戏窗口:大厅(房间列表、创建房间、玩法)、房间(座位上的宠物、房主改思考时间、邀请、开始)、
牌桌(围坐的宠物、桌牌、桌上那一手、每人的杯子、手牌、相信 / 骗子按钮、倒计时、记录、表情)、
翻牌和喝杯的演出、结算(冠军、每人喝了几杯、辣椒藏在第几杯、牌序核对)。
联网和裁判在 window/liar.py(主窗口的 LiarMixin)。
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient, QTextOption
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from ..dialogs import Dialog
from ..fun import pet_pixmap
from ..gomoku.widgets import Segmented, elide
from ..gomoku.window import clear_layout, scroll_list
from ..spy.window import TimerRing
from ..ui import button, label
from . import canvas3d as C3
from . import rules as R

HOW_TO = ("· 2~4 人。一副牌 26 张:K、Q、A、10 各 6 张,大王 2 张(大王是万能牌)。每人一把 6 发左轮,里面藏着 1 发实弹。\n"
          "· 每轮每人发 5 张,系统翻一张「桌牌」(比如 Q)。轮到你时扣着出 1~3 张,声称都是桌牌——可以说真话,也可以骗。\n"
          "· 下一位可以相信(接着出自己的牌),也可以喊「骗子」翻开上一手:有一张不是桌牌(大王算桌牌),出牌的人输;"
          "全是真的,喊的人输。\n"
          "· 输的人扣动左轮轮盘 1 次,空弹逃过一劫,中弹立刻出局。最后活下来的人获胜。\n"
          "· 手里没牌的人轮到时只能喊骗子;思考超时会自动帮你出 1 张。")
CARD_COL = {R.K: "#4C6EF5", R.Q: "#E64980", R.A: "#0CA678", R.T: "#7048E8", R.JOKER: "#F59F00"}
SEAT_TINT = ("#FFD43B", "#74C0FC", "#FF8787", "#69DB7C")
THINK_OPTS = [(t, f"{t} 秒") for t in R.THINK_CHOICES]


def _font(base: QFont, px: int, weight=QFont.Weight.Bold) -> QFont:
    f = QFont(base)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def pet_pm(pet: dict, w: int, h: int):
    pet = pet or {}
    return pet_pixmap(str(pet.get("sp") or "cat"), int(pet.get("lv") or 1), tuple(pet.get("wear") or ()), w, h,
                      str(pet.get("coat") or "classic"), str(pet.get("eyes") or "obsidian"))


def draw_card(p: QPainter, r: QRectF, card: str | None, *, bad: bool = False, glow: bool = False,
              dim: bool = False, base_font: QFont | None = None) -> None:
    """画一张牌:card=None 画背面。bad=翻开后不是桌牌(标红),glow=选中。"""
    p.save()
    if dim:
        p.setOpacity(0.55)
    rad = r.width() * 0.14
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 70))
    p.drawRoundedRect(r.translated(0, 3), rad, rad)
    if card is None:                                     # 背面:酒红底 + 菱格
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#9C2F45"))
        g.setColorAt(1, QColor("#5E1828"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#F1D3A1"), 1.6))
        p.drawRoundedRect(r, rad, rad)
        inner = r.adjusted(r.width() * 0.14, r.height() * 0.1, -r.width() * 0.14, -r.height() * 0.1)
        p.setPen(QPen(QColor(241, 211, 161, 150), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(inner, rad * 0.6, rad * 0.6)
        cx, cy = inner.center().x(), inner.center().y()
        s = min(inner.width(), inner.height()) * 0.28
        p.setBrush(QColor(241, 211, 161, 170))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon([QPointF(cx, cy - s), QPointF(cx + s * 0.7, cy), QPointF(cx, cy + s), QPointF(cx - s * 0.7, cy)])
        p.restore()
        return
    col = QColor(CARD_COL.get(card, "#495057"))
    p.setBrush(QColor("#FFFBF2"))
    pen = QColor("#E03131") if bad else (QColor("#FFD43B") if glow else QColor("#D9C8A9"))
    p.setPen(QPen(pen, 3.2 if (bad or glow) else 1.4))
    p.drawRoundedRect(r, rad, rad)
    f = base_font or QFont()
    name = R.CARD_NAME.get(card, card)
    p.setPen(col)
    p.setFont(_font(f, max(10, int(r.height() * 0.17))))
    p.drawText(QRectF(r.left() + 4, r.top() + 2, r.width() * 0.5, r.height() * 0.24), name,
               QTextOption(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter))
    p.setFont(_font(f, max(14, int(r.height() * (0.36 if card != R.JOKER else 0.32))), QFont.Weight.Black))
    p.drawText(r, name, QTextOption(Qt.AlignmentFlag.AlignCenter))
    if card == R.JOKER:
        p.setFont(_font(f, max(8, int(r.height() * 0.12))))
        p.drawText(QRectF(r.left(), r.bottom() - r.height() * 0.28, r.width(), r.height() * 0.22), "万能",
                   QTextOption(Qt.AlignmentFlag.AlignCenter))
    if bad:
        p.setPen(QPen(QColor(224, 49, 49, 220), 3.0))
        p.drawLine(QPointF(r.left() + 6, r.bottom() - 6), QPointF(r.right() - 6, r.top() + 6))
    p.restore()


def draw_cup(p: QPainter, cx: float, cy: float, s: float, full: bool, chili: bool = False) -> None:
    """一只小杯子:满的是琥珀色饮料,喝过的是空杯,喝到的辣椒杯是红的。"""
    p.save()
    top_w, bot_w, h = s, s * 0.72, s * 1.15
    path_pts = [QPointF(cx - top_w / 2, cy - h / 2), QPointF(cx + top_w / 2, cy - h / 2),
                QPointF(cx + bot_w / 2, cy + h / 2), QPointF(cx - bot_w / 2, cy + h / 2)]
    if full or chili:
        liq = QColor("#E03131") if chili else QColor("#F2A93B")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(liq)
        lvl = cy - h / 2 + h * 0.22
        k = (lvl - (cy - h / 2)) / h
        w_at = top_w - (top_w - bot_w) * k
        p.drawPolygon([QPointF(cx - w_at / 2, lvl), QPointF(cx + w_at / 2, lvl), path_pts[2], path_pts[3]])
    p.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
    p.setBrush(Qt.BrushStyle.NoBrush if (full or chili) else QColor(255, 255, 255, 25))
    p.drawPolygon(path_pts)
    p.restore()


# ====================================================================== 大厅 / 房间
class LiarLobby(QWidget):
    def __init__(self, lw: "LiarWindow") -> None:
        super().__init__()
        self.lw, self.w = lw, lw.w
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 14, 22, 18)
        root.setSpacing(16)
        left = QVBoxLayout()
        hero = QFrame()
        hero.setObjectName("gmHero")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(20, 16, 20, 16)
        hl.addWidget(label("🍺 萌宠骗子酒馆", "gmHello"))
        hl.addWidget(label("2~4 人第一人称 3D 酒馆派对游戏 · 扣牌吹牛、互相拆穿，输了扣动 6 发左轮轮盘，中弹即出局", "gmHeroSub", wrap=True))
        left.addWidget(hero)
        left.addWidget(label("房间列表", "section"))
        self.area, self.list = scroll_list()
        left.addWidget(self.area, 1)
        root.addLayout(left, 3)
        side = QFrame()
        side.setObjectName("gmSide")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 16, 18, 16)
        sl.setSpacing(10)
        sl.addWidget(label("开一桌", "cardTitle"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("房间名(可以不填)")
        self.name_edit.setMaxLength(16)
        sl.addWidget(self.name_edit)
        sl.addWidget(button("创建房间", "primary", lambda: self.w.lr_create_room(self.name_edit.text().strip())))
        sl.addSpacing(6)
        sl.addWidget(label("怎么玩", "cardTitle"))
        sl.addWidget(label(HOW_TO, "faint", wrap=True))
        sl.addStretch(1)
        root.addWidget(side, 2)
        self._sig = None

    def refresh(self, force: bool = False) -> None:
        rooms = self.w.lr_rooms_list()
        sig = tuple((r["id"], r["n"], r["st"], r["name"]) for r in rooms)
        if sig == self._sig and not force:
            return
        self._sig = sig
        clear_layout(self.list)
        if not rooms:
            self.list.addWidget(label("现在没有人开酒馆。点右边「创建房间」开一桌,再邀请大家进来!", "gmEmpty",
                                      wrap=True, center=True))
        for r in rooms:
            row = QFrame()
            row.setObjectName("gmRow")
            lay = QHBoxLayout(row)
            lay.setContentsMargins(14, 10, 12, 10)
            col = QVBoxLayout()
            col.setSpacing(1)
            t = label("", "gmRowTitle")
            elide(t, r["name"], 260)
            col.addWidget(t)
            st = "等人中" if r["st"] == "wait" else "游戏中"
            col.addWidget(label(f"房主 {r['host_nick']} · {r['n']} / {R.MAX_PLAYERS} 人 · {st}", "gmRowSub"))
            lay.addLayout(col, 1)
            ok = r["st"] == "wait" and r["n"] < R.MAX_PLAYERS
            b = button("加入" if ok else ("满了" if r["st"] == "wait" else "游戏中"), "primary" if ok else "",
                       lambda _=False, rid=r["id"]: self.w.lr_join(rid), 76)
            b.setEnabled(ok)
            lay.addWidget(b)
            self.list.addWidget(row)
        self.list.addStretch(1)


class LiarRoom(QWidget):
    def __init__(self, lw: "LiarWindow") -> None:
        super().__init__()
        self.lw, self.w = lw, lw.w
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 14, 22, 18)
        root.setSpacing(16)
        left = QVBoxLayout()
        self.title = label("", "gmHello")
        left.addWidget(self.title)
        self.sub = label("", "gmHeroSub", wrap=True)
        left.addWidget(self.sub)
        gw = QWidget()
        self.grid = QGridLayout(gw)
        self.grid.setSpacing(12)
        self.grid.setContentsMargins(0, 6, 0, 0)
        left.addWidget(gw)
        left.addStretch(1)
        btns = QHBoxLayout()
        self.start_btn = button("开始游戏", "primary", lambda: self.w.lr_start(), 140)
        btns.addWidget(self.start_btn)
        btns.addWidget(button("离开房间", "", lambda: self.w.lr_leave_room(), 110))
        btns.addStretch(1)
        left.addLayout(btns)
        root.addLayout(left, 3)
        side = QFrame()
        side.setObjectName("gmSide")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 16, 18, 16)
        sl.setSpacing(6)
        sl.addWidget(label("游戏设置", "cardTitle"))
        self.set_hint = label("", "faint", wrap=True)
        sl.addWidget(self.set_hint)
        sl.addWidget(label("每次思考时间", "gmSub"))
        self.think_seg = Segmented([(str(v), t) for v, t in THINK_OPTS])
        self.think_seg.changed.connect(lambda k: self.w.lr_set_setting("think", int(k)))
        sl.addWidget(self.think_seg)
        sl.addSpacing(8)
        sl.addWidget(label("邀请在线的人", "cardTitle"))
        self.inv_area, self.inv_list = scroll_list()
        sl.addWidget(self.inv_area, 1)
        root.addWidget(side, 2)
        self._sig = None

    def refresh(self, force: bool = False) -> None:
        room = self.w.lr_room
        if room is None:
            return
        me = self.w.lr_my_id()
        host = room["host"] == me
        members = room["members"]
        n = len(members)
        self.title.setText(f"🍺 {room['name']}")
        need = max(0, R.MIN_PLAYERS - n)
        self.sub.setText((f"还差 {need} 个人才能开始" if need else "人够了,房主可以开始游戏") +
                         f" · {n} / {R.MAX_PLAYERS} 人 · 房主 {self.w.lr_nick(room['host'])}")
        sig = (tuple((m["id"], m["nick"], tuple(sorted((m.get("pet") or {}).items(), key=str))) for m in members),
               room["host"], tuple(sorted(room["s"].items())))
        if sig == self._sig and not force:
            return
        self._sig = sig
        clear_layout(self.grid)
        for i, m in enumerate(members):
            card = QFrame()
            card.setObjectName("dkSlotMe" if m["id"] == me else "dkSlotOn")
            card.setFixedSize(150, 150)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(6, 8, 6, 8)
            pic = QLabel()
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pic.setPixmap(pet_pm(m.get("pet") or {}, 120, 80))
            cl.addWidget(pic, 1)
            t = label("", "gmRowTitle")
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            elide(t, m["nick"] + (" 👑" if m["id"] == room["host"] else ""), 130)
            cl.addWidget(t)
            pn = (m.get("pet") or {}).get("pn") or ""
            sub = label(pn, "gmRowSub")
            sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(sub)
            self.grid.addWidget(card, 0, i)
        for j in range(n, R.MAX_PLAYERS):
            empty = QFrame()
            empty.setObjectName("dkSlot")
            empty.setFixedSize(150, 150)
            self.grid.addWidget(empty, 0, j)
        self.think_seg.select(str(room["s"].get("think", 30)), emit=False)
        self.think_seg.setEnabled(host)
        self.set_hint.setText("你是房主,可以改设置。" if host else "只有房主能改设置。")
        self.start_btn.setVisible(host)
        self.start_btn.setEnabled(R.MIN_PLAYERS <= n <= R.MAX_PLAYERS)
        clear_layout(self.inv_list)
        inside = {m["id"] for m in members}
        friends = [f for f in self.w.lr_friends() if f["id"] not in inside]
        if not friends:
            self.inv_list.addWidget(label("没有其他在线的人", "gmEmpty", wrap=True, center=True))
        for f in friends[:30]:
            row = QHBoxLayout()
            t = label("", "gmRowTitle")
            elide(t, f["nick"], 120)
            row.addWidget(t, 1)
            row.addWidget(button("邀请", "", lambda _=False, pid=f["id"]: self.w.lr_invite(pid), 60))
            box = QWidget()
            box.setLayout(row)
            self.inv_list.addWidget(box)
        self.inv_list.addStretch(1)


# ====================================================================== 牌桌(画出来的)
class LiarTable(QWidget):
    """酒馆牌桌:围坐的宠物、桌牌、桌上那一手、每人的杯子,翻牌和喝杯的演出,表情气泡。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 360)
        self.c = None
        self._phase_key = None
        self._phase_t0 = 0.0
        self._emo_seen: dict[int, float] = {}

    def set_client(self, c) -> None:
        self.c = c
        self._phase_key = None
        self._emo_seen = {}
        self.update()

    def tick(self) -> None:
        c = self.c
        if c is None:
            return
        now = time.monotonic()
        key = (c.round, c.phase)
        if key != self._phase_key:
            self._phase_key = key
            self._phase_t0 = now
        for e in c.emo:
            n = e.get("n")
            if type(n) is int and n not in self._emo_seen:
                self._emo_seen[n] = now
        self.update()

    def seat_points(self) -> dict[str, tuple[float, float, int]]:
        """每个座位在画面上的位置:自己在最下面,其他人按出牌顺序顺时针坐(左、上、右)。"""
        c = self.c
        w, h = self.width(), self.height()
        cx, cy = w / 2, h * 0.52
        rx, ry = min(w * 0.33, 300.0), min(h * 0.24, 116.0)
        seats = list(c.seats)
        if c.me in seats:
            i = seats.index(c.me)
            seats = seats[i:] + seats[:i]
        n = max(1, len(seats))
        out = {}
        for k, pid in enumerate(seats):
            a = math.pi / 2 + k * math.tau / n
            out[pid] = (cx + math.cos(a) * (rx + 58), cy + math.sin(a) * (ry + 42), c.seats.index(pid))
        return out

    def paintEvent(self, _e) -> None:
        c = self.c
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        now = time.monotonic()
        # 墙和吊灯
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0, QColor("#3A2620"))
        bg.setColorAt(1, QColor("#1E1412"))
        p.fillRect(QRectF(0, 0, w, h), QBrush(bg))
        for fx in (0.22, 0.5, 0.78):
            rg = QRadialGradient(QPointF(w * fx, 0), h * 0.55)
            rg.setColorAt(0, QColor(255, 196, 120, 70))
            rg.setColorAt(1, QColor(255, 196, 120, 0))
            p.fillRect(QRectF(0, 0, w, h), QBrush(rg))
        cx, cy = w / 2, h * 0.52
        rx, ry = min(w * 0.33, 300.0), min(h * 0.24, 116.0)
        # 桌子:影子、桌沿、桌面
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawEllipse(QPointF(cx, cy + 18), rx + 16, ry + 10)
        p.setBrush(QColor("#5A3521"))
        p.drawEllipse(QPointF(cx, cy + 9), rx + 10, ry + 8)
        top = QRadialGradient(QPointF(cx, cy - ry * 0.4), rx * 1.2)
        top.setColorAt(0, QColor("#B9804F"))
        top.setColorAt(1, QColor("#7C4A2B"))
        p.setBrush(top)
        p.setPen(QPen(QColor("#3E2414"), 2))
        p.drawEllipse(QPointF(cx, cy), rx + 6, ry + 4)
        p.setPen(QPen(QColor(255, 230, 190, 50), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), rx - 16, ry - 12)
        if c is None:
            p.end()
            return
        base = self.font()
        t_phase = now - self._phase_t0
        # 桌牌牌子
        plaque = QRectF(cx - 118, cy - 52, 82, 104)
        p.setPen(QPen(QColor("#F1D3A1"), 2))
        p.setBrush(QColor(30, 18, 12, 200))
        p.drawRoundedRect(plaque, 12, 12)
        p.setPen(QColor("#F1D3A1"))
        p.setFont(_font(base, 12))
        p.drawText(QRectF(plaque.left(), plaque.top() + 6, plaque.width(), 18), "本轮桌牌",
                   QTextOption(Qt.AlignmentFlag.AlignCenter))
        if c.table:
            p.setPen(QColor(CARD_COL.get(c.table, "#FFFFFF")).lighter(150))
            p.setFont(_font(base, 50, QFont.Weight.Black))
            p.drawText(QRectF(plaque.left(), plaque.top() + 22, plaque.width(), 70), R.CARD_NAME.get(c.table, c.table),
                       QTextOption(Qt.AlignmentFlag.AlignCenter))
        # 桌上那一手(扣着)/ 翻开的牌
        pile_x = cx - 14
        if c.phase in ("reveal", "drink") and c.rev:
            cards = [x for x in c.rev.get("cards") or [] if x in R.CARD_ORDER]
            flip = min(1.0, t_phase / 0.6) if c.phase == "reveal" else 1.0
            for i, card in enumerate(cards):
                r = QRectF(pile_x + i * 50, cy - 46, 46, 66)
                shown = flip > (i + 1) / (len(cards) + 1)
                bad = shown and card != c.rev.get("t") and card != R.JOKER
                draw_card(p, r, card if shown else None, bad=bad, base_font=base)
        elif c.last:
            n = int(c.last.get("n") or 0)
            for i in range(n):
                r = QRectF(pile_x + i * 18, cy - 40 + i * 2, 42, 60)
                p.save()
                ctr = r.center()
                p.translate(ctr.x(), ctr.y())
                p.rotate(-8 + i * 7)
                p.translate(-ctr.x(), -ctr.y())
                draw_card(p, r, None)
                p.restore()
            p.setPen(QColor("#F8F0E3"))
            p.setFont(_font(base, 12, QFont.Weight.DemiBold))
            p.drawText(QRectF(pile_x - 20, cy + 26, 160, 20), f"{c.nick(c.last.get('by'))} 扣了 {n} 张",
                       QTextOption(Qt.AlignmentFlag.AlignCenter))
        else:
            p.setPen(QColor(248, 240, 227, 150))
            p.setFont(_font(base, 12, QFont.Weight.DemiBold))
            p.drawText(QRectF(pile_x - 20, cy - 10, 160, 20), "等第一个人出牌",
                       QTextOption(Qt.AlignmentFlag.AlignCenter))
        # 座位
        pts = self.seat_points()
        drink = c.drink if c.phase == "drink" else None
        outs = {o.get("id"): o.get("why") for o in c.out}
        for pid, (sx, sy, idx) in pts.items():
            alive = pid in c.alive
            p.save()
            if not alive:
                p.setOpacity(0.45)
            if c.phase == "play" and c.turn == pid:              # 轮到谁:金色光圈
                pulse = 0.5 + 0.5 * math.sin(now * 5)
                p.setPen(QPen(QColor(255, 212, 59, int(150 + 90 * pulse)), 3))
                p.setBrush(QColor(255, 212, 59, 40))
                p.drawEllipse(QPointF(sx, sy + 6), 58, 26)
            if drink and drink.get("who") == pid and drink.get("chili") and t_phase > 1.3:
                k = 0.5 + 0.5 * math.sin(now * 14)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(224, 49, 49, int(60 + 80 * k)))
                p.drawEllipse(QPointF(sx, sy - 6), 62, 48)
            pm = pet_pm(c.pet(pid), 108, 72)
            bob = math.sin(now * 2 + idx) * 1.5
            p.drawPixmap(QRectF(sx - 54, sy - 62 + bob, 108, 72), pm, QRectF(pm.rect()))
            # 名牌
            tint = QColor(SEAT_TINT[idx % len(SEAT_TINT)])
            name = c.nick(pid) + ("(我)" if pid == c.me else "")
            p.setFont(_font(base, 13))
            plate = QRectF(sx - 70, sy + 12, 140, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 12, 10, 190))
            p.drawRoundedRect(plate, 11, 11)
            p.setPen(tint)
            p.drawText(plate, name[:9], QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.setFont(_font(base, 11, QFont.Weight.DemiBold))
            p.setPen(QColor("#E9DCC9"))
            if alive:
                info = f"剩 {c.cards.get(pid, 0)} 张牌"
            else:
                info = "离开了" if outs.get(pid) == "left" else "🌶️ 出局"
            p.drawText(QRectF(sx - 70, sy + 36, 140, 16), info, QTextOption(Qt.AlignmentFlag.AlignCenter))
            # 杯子
            drunk = c.drunk.get(pid, 0)
            for k in range(R.CUPS):
                ux = sx - (R.CUPS - 1) * 9 + k * 18
                chili_cup = (not alive) and outs.get(pid) == "chili" and k == drunk - 1
                draw_cup(p, ux, sy + 62, 11, k >= drunk, chili=chili_cup)
            p.restore()
            # 表情气泡
            for e in reversed(c.emo):
                if e.get("by") != pid:
                    continue
                n = e.get("n")
                t0 = self._emo_seen.get(n) if type(n) is int else None
                if t0 is None or now - t0 > 3.2:
                    break
                text = R.EMOTES[e["e"]] if type(e.get("e")) is int and 0 <= e["e"] < len(R.EMOTES) else ""
                if text:
                    p.setFont(_font(base, 13))
                    tw = max(70, p.fontMetrics().horizontalAdvance(text) + 22)
                    bub = QRectF(sx - tw / 2, sy - 104, tw, 30)
                    p.setOpacity(min(1.0, (3.2 - (now - t0)) / 0.4))
                    p.setPen(QPen(QColor("#3E2414"), 1.4))
                    p.setBrush(QColor("#FFF8E7"))
                    p.drawRoundedRect(bub, 14, 14)
                    p.drawPolygon([QPointF(sx - 7, bub.bottom()), QPointF(sx + 7, bub.bottom()),
                                   QPointF(sx, bub.bottom() + 8)])
                    p.setPen(QColor("#3E2414"))
                    p.drawText(bub, text, QTextOption(Qt.AlignmentFlag.AlignCenter))
                    p.setOpacity(1.0)
                break
        # 横幅:翻牌结果 / 喝杯结果 / 冠军
        banner, col = "", QColor("#FFFFFF")
        if c.phase == "reveal" and c.rev:
            if t_phase < 0.7:
                banner, col = f"{c.nick(c.rev.get('caller'))}:骗子!翻牌!", QColor("#FFD43B")
            elif c.rev.get("lie"):
                banner, col = f"{c.nick(c.rev.get('by'))} 撒谎了!要喝一杯", QColor("#FF6B6B")
            else:
                banner, col = f"全是真的!{c.nick(c.rev.get('caller'))} 喊错了,要喝一杯", QColor("#FFA94D")
        elif drink:
            who = c.nick(drink.get("who"))
            if t_phase < 1.3:
                banner, col = f"{who} 端起第 {drink.get('n')} 杯……", QColor("#F1D3A1")
            elif drink.get("chili"):
                banner, col = f"🌶️ 魔鬼辣椒!{who} 出局了", QColor("#FF6B6B")
            else:
                banner, col = "😮‍💨 是甜的,逃过一劫", QColor("#8CE99A")
        elif c.phase == "over" and c.over:
            win = c.over.get("win")
            banner, col = (f"🏆 {c.nick(win)} 是最后的赢家!" if win else "这局中断了"), QColor("#FFD43B")
        if banner:
            p.setFont(_font(base, 22, QFont.Weight.Black))
            bw = p.fontMetrics().horizontalAdvance(banner) + 48
            br = QRectF(cx - bw / 2, cy + ry * 0.42, bw, 46)          # 压在桌面下半部分:不挡翻开的牌和头顶的表情
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(15, 8, 6, 210))
            p.drawRoundedRect(br, 23, 23)
            p.setPen(col)
            p.drawText(br, banner, QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class HandBar(QWidget):
    """自己的手牌:点选 1~3 张,选中的会抬起来。"""
    changed = Signal()
    CW, CH, GAP = 70, 100, 14

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(self.CH + 30)
        self.setMinimumWidth(5 * (self.CW + self.GAP))
        self.hand: list[str] = []
        self.sel: set[int] = set()
        self.enabled_pick = False
        self._key = None

    def set_hand(self, hand: list[str], key, can_pick: bool) -> None:
        if key != self._key:
            self._key = key
            self.sel = set()
        self.hand = list(hand)
        self.sel = {i for i in self.sel if i < len(self.hand)}
        if not can_pick and self.sel:
            self.sel = set()
        self.enabled_pick = can_pick
        self.setCursor(Qt.CursorShape.PointingHandCursor if can_pick else Qt.CursorShape.ArrowCursor)
        self.update()

    def selected(self) -> list[int]:
        return sorted(self.sel)

    def _rects(self) -> list[QRectF]:
        n = len(self.hand)
        total = n * self.CW + max(0, n - 1) * self.GAP
        x0 = (self.width() - total) / 2
        out = []
        for i in range(n):
            up = 16 if i in self.sel else 0
            out.append(QRectF(x0 + i * (self.CW + self.GAP), 22 - up, self.CW, self.CH))
        return out

    def mousePressEvent(self, e) -> None:
        if not self.enabled_pick:
            return
        pos = e.position() if hasattr(e, "position") else e.pos()
        for i, r in enumerate(self._rects()):
            if r.adjusted(0, -16, 0, 16).contains(pos):
                if i in self.sel:
                    self.sel.discard(i)
                elif len(self.sel) < R.MAX_PLAY:
                    self.sel.add(i)
                self.update()
                self.changed.emit()
                return

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if not self.hand:
            p.setPen(QColor(150, 150, 150))
            p.setFont(_font(self.font(), 14, QFont.Weight.DemiBold))
            p.drawText(QRectF(0, 0, self.width(), self.height()), "手里没有牌了",
                       QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.end()
            return
        for i, (card, r) in enumerate(zip(self.hand, self._rects())):
            draw_card(p, r, card, glow=i in self.sel, dim=not self.enabled_pick, base_font=self.font())
        p.end()


# ====================================================================== 游戏页
LOG_FMT = C3.LOG_FMT_ROULETTE


class LiarGame(QWidget):
    def __init__(self, lw: "LiarWindow") -> None:
        super().__init__()
        self.lw, self.w = lw, lw.w
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._stack = QStackedWidget(self)
        outer.addWidget(self._stack, 1)
        self._page2d = QWidget(self)
        root = QVBoxLayout(self._page2d)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)
        top = QHBoxLayout()
        self.phase_lab = label("", "gmHello")
        top.addWidget(self.phase_lab)
        top.addStretch(1)
        self.ring = TimerRing()
        top.addWidget(self.ring)
        top.addSpacing(8)
        top.addWidget(button("退出游戏", "", lambda: self.w.lr_quit_game(), 90))
        root.addLayout(top)
        self.hint = label("", "faint", wrap=True)
        root.addWidget(self.hint)
        mid = QHBoxLayout()
        mid.setSpacing(12)
        self.table = LiarTable()
        mid.addWidget(self.table, 1)
        side = QFrame()
        side.setObjectName("gmSide")
        side.setFixedWidth(258)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(6)
        sl.addWidget(label("牌桌记录", "cardTitle"))
        self.log_area, self.log_list = scroll_list()
        sl.addWidget(self.log_area, 1)
        sl.addWidget(label("表情", "cardTitle"))
        eg = QGridLayout()
        eg.setSpacing(6)
        self.emo_btns = []
        for i, text in enumerate(R.EMOTES):
            b = button(text, "", lambda _=False, e=i: self.w.lr_emote(e))
            b.setMinimumHeight(30)
            eg.addWidget(b, i // 2, i % 2)
            self.emo_btns.append(b)
        sl.addLayout(eg)
        mid.addWidget(side)
        root.addLayout(mid, 1)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.hand = HandBar()
        self.hand.changed.connect(self.frame)
        bottom.addWidget(self.hand, 1)
        col = QVBoxLayout()
        col.setSpacing(8)
        self.play_btn = button("出牌", "primary", self._play, 170)
        self.play_btn.setMinimumHeight(44)
        col.addWidget(self.play_btn)
        self.liar_btn = button("骗子!翻牌", "lrLiar", lambda: self.w.lr_call_liar(), 170)
        self.liar_btn.setMinimumHeight(44)
        col.addWidget(self.liar_btn)
        bottom.addLayout(col)
        root.addLayout(bottom)
        self._stack.addWidget(self._page2d)
        self._stage3d = None
        self._use3d = False
        # 结算（悬浮于 3D / 2D 舞台最顶层）
        self.result = QFrame(self)
        self.result.setObjectName("dkPanel")
        rl = QVBoxLayout(self.result)
        rl.setContentsMargins(24, 18, 24, 18)
        rl.setSpacing(10)
        self.res_title = label("", "gmHello")
        self.res_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rl.addWidget(self.res_title)
        self.res_why = label("", "faint", wrap=True, center=True)
        rl.addWidget(self.res_why)
        self.res_check = label("", "faint", wrap=True, center=True)
        rl.addWidget(self.res_check)
        rw = QWidget()
        self.res_grid = QGridLayout(rw)
        self.res_grid.setSpacing(8)
        rl.addWidget(rw, 1)
        rb = QHBoxLayout()
        rb.addStretch(1)
        self.back_btn = button("再来一局", "primary", lambda: self.w.lr_back_to_room(), 140)
        rb.addWidget(self.back_btn)
        rb.addWidget(button("离开", "", lambda: self.w.lr_leave_room(), 100))
        rb.addStretch(1)
        rl.addLayout(rb)
        self.result.hide()
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.frame)
        self._log_key = None
        self._over_key = None

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        rw, rh = min(680, w - 40), min(500, h - 40)
        self.result.setGeometry((w - rw) // 2, (h - rh) // 2, rw, rh)

    def _ensure_3d(self) -> None:
        if self._stage3d is not None:
            return
        st3 = C3.create_liar_3d_stage(self.w, self)
        if st3 is None:
            self._use3d = False
            self._stack.setCurrentWidget(self._page2d)
            return
        st3.play_requested.connect(lambda idx: self.w.lr_play(idx))
        st3.liar_requested.connect(lambda: self.w.lr_call_liar())
        st3.emote_requested.connect(lambda e: self.w.lr_emote(e))
        st3.quit_requested.connect(lambda: self.w.lr_quit_game())
        st3.fell_back.connect(self._on_3d_fallback)
        self._stage3d = st3
        self._stack.addWidget(st3)
        self._use3d = True
        self._stack.setCurrentWidget(st3)

    def _on_3d_fallback(self, reason: str) -> None:
        self._use3d = False
        self._stack.setCurrentWidget(self._page2d)
        if reason:
            self.lw.toast(f"3D 酒馆暂不可用（{reason}），已自动切回 2D 牌桌")

    def start(self, c) -> None:
        self._ensure_3d()
        if self._stage3d is not None and self._use3d:
            self._stage3d.reset_cache()
            self._stage3d.set_paused(False)
            self._stack.setCurrentWidget(self._stage3d)
        else:
            self._stack.setCurrentWidget(self._page2d)
        self.table.set_client(c)
        self._log_key = None
        self._over_key = None
        self.result.hide()
        self.timer.start()
        self.frame()

    def stop(self) -> None:
        self.timer.stop()
        if self._stage3d is not None:
            self._stage3d.set_paused(True)

    def _play(self) -> None:
        idx = self.hand.selected()
        if idx:
            self.w.lr_play(idx)

    def frame(self) -> None:
        c = self.w.lr_client
        if c is None:
            return
        now = time.monotonic()
        if self._use3d and self._stage3d is not None:
            muted = bool(getattr(self.w, "fun", {}).get("arcade_muted")) if isinstance(getattr(self.w, "fun", None), dict) else False
            self._stage3d.push_state(C3.liar_scene_state(c, now, muted=muted))
        else:
            self.table.tick()
        left = c.phase_left(now)
        total = {"play": c.s.get("think", 30), "reveal": R.REVEAL_SECS, "drink": R.DRINK_SECS}.get(c.phase, 1)
        self.ring.set_value(left, total)
        self.ring.setVisible(c.phase == "play")
        title = {"play": f"第 {c.round} 轮 · 桌牌 {R.CARD_NAME.get(c.table, c.table)}", "reveal": f"第 {c.round} 轮 · 翻牌!",
                 "drink": f"第 {c.round} 轮 · 左轮轮盘", "over": "这局结束了"}.get(c.phase, "")
        self.phase_lab.setText(title)
        alive = c.me in c.alive
        my_turn = c.phase == "play" and c.turn == c.me and alive
        has_cards = bool(c.hand)
        k = len(self.hand.selected())
        if not alive and c.phase != "over":
            hint = "你已经出局了,看大家继续吹牛吧。"
        elif c.phase == "play":
            if my_turn:
                if not has_cards:
                    hint = "你手里没牌了,只能喊骗子。"
                elif c.last:
                    hint = (f"轮到你!{c.nick(c.last.get('by'))} 扣了 {c.last.get('n')} 张说是 {R.CARD_NAME.get(c.table, c.table)}。"
                            "信就选 1~3 张接着出,不信就喊骗子。")
                else:
                    hint = f"轮到你先出!选 1~3 张扣下去,说它们都是 {R.CARD_NAME.get(c.table, c.table)}(可以骗人)。"
            else:
                hint = f"等 {c.nick(c.turn)} 出牌……"
        elif c.phase == "reveal":
            hint = "翻牌中……"
        elif c.phase == "drink":
            hint = "左轮轮盘惩罚中……"
        else:
            hint = ""
        self.hint.setText(hint)
        self.hand.set_hand(c.hand, (c.gid, c.round), my_turn and has_cards)
        k = len(self.hand.selected())
        if c.last and my_turn:
            self.play_btn.setText(f"相信,出这 {k} 张" if k else "相信,先选牌")
        else:
            self.play_btn.setText(f"出这 {k} 张" if k else "选 1~3 张出牌")
        self.play_btn.setEnabled(my_turn and has_cards and 1 <= k <= R.MAX_PLAY)
        self.liar_btn.setEnabled(my_turn and c.last is not None)
        for b in self.emo_btns:
            b.setEnabled(c.phase != "over" and c.me not in c.gone)
        # 记录
        key = (len(c.log), c.log[-1].get("k") if c.log else None, c.log[-1].get("r") if c.log else None)
        if key != self._log_key:
            self._log_key = key
            clear_layout(self.log_list)
            for e in c.log[-40:]:
                kind = e.get("k")
                if kind == "round":
                    self.log_list.addWidget(label(f"—— 第 {e.get('r')} 轮 · 桌牌 {R.CARD_NAME.get(e.get('t'), e.get('t'))} ——", "spRound",
                                                  center=True))
                elif kind in LOG_FMT:
                    try:
                        text = LOG_FMT[kind](c, e)
                    except Exception:                    # noqa: BLE001
                        continue
                    self.log_list.addWidget(label(text, "spSay" if kind in ("liar", "reveal", "drink") else "spChat",
                                                  wrap=True))
            self.log_list.addStretch(1)
            QTimer.singleShot(0, lambda: self.log_area.verticalScrollBar().setValue(
                self.log_area.verticalScrollBar().maximum()))
        # 结算
        if c.phase == "over" and c.over:
            okey = (c.gid, c.over.get("win"))
            if okey != self._over_key:
                self._over_key = okey
                self._show_result(c)
        elif self.result.isVisible():
            self.result.hide()

    def _show_result(self, c) -> None:
        o = c.over or {}
        win = o.get("win")
        self.res_title.setText((f"🏆 {c.nick(win)} 赢了!" if win else "这局中断了") + ("  🎉" if win == c.me else ""))
        self.res_why.setText(str(o.get("why") or "") + ("  你是最后的赢家!" if win == c.me else ""))
        if c.verified is True:
            self.res_check.setText("✅ 牌序核对通过:房主没有中途改牌。")
            self.res_check.setStyleSheet("color: #2B8A3E; font-weight: 700;")
        elif c.verified is False:
            self.res_check.setText("⚠️ 本局牌序校验失败:公开的种子和开局指纹对不上。")
            self.res_check.setStyleSheet("color: #E03131; font-weight: 700;")
        else:
            self.res_check.setText("")
            self.res_check.setStyleSheet("")
        clear_layout(self.res_grid)
        drunk = o.get("drunk") if isinstance(o.get("drunk"), dict) else c.drunk
        chili = o.get("chili") if isinstance(o.get("chili"), dict) else {}
        for i, pid in enumerate(c.seats):
            box = QFrame()
            box.setObjectName("gmRow")
            bl = QHBoxLayout(box)
            bl.setContentsMargins(8, 4, 12, 4)
            pic = QLabel()
            pic.setPixmap(pet_pm(c.pet(pid), 66, 44))
            bl.addWidget(pic)
            t = label("", "gmRowTitle")
            elide(t, c.nick(pid) + ("(我)" if pid == c.me else "") + (" 🏆" if pid == win else ""), 120)
            bl.addWidget(t, 1)
            sub = f"扣了 {drunk.get(pid, 0)} 枪"
            if type(chili.get(pid)) is int:
                sub += f" · 子弹在第 {chili[pid]} 发"
            bl.addWidget(label(sub, "gmRowSub"))
            self.res_grid.addWidget(box, i // 2, i % 2)
        self.back_btn.setVisible(self.w.lr_room is not None)
        self.result.show()
        self.result.raise_()


class LiarWindow(Dialog):
    def __init__(self, w) -> None:
        super().__init__(w, "萌宠骗子酒馆 · 密语")
        self.w = w
        self.setModal(False)
        self.resize(1120, 780)
        self.setMinimumSize(900, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QFrame()
        head.setObjectName("gmHeader")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(22, 12, 22, 10)
        hl.addWidget(label("🍺 萌宠骗子酒馆", "dialogTitle"))
        hl.addStretch(1)
        self.status = label("", "gmMeChip")
        hl.addWidget(self.status)
        self.head = head
        root.addWidget(head)
        self.stack = QStackedWidget()
        self.pages = {"lobby": LiarLobby(self), "room": LiarRoom(self), "game": LiarGame(self)}
        for p in self.pages.values():
            self.stack.addWidget(p)
        root.addWidget(self.stack, 1)
        self._toast = label("", "gmToast", wrap=True, center=True)
        self._toast.setParent(self)
        self._toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        self.go("lobby")

    def current(self) -> str:
        for k, p in self.pages.items():
            if self.stack.currentWidget() is p:
                return k
        return "lobby"

    def go(self, key: str) -> None:
        page = self.pages[key]
        if self.stack.currentWidget() is not page:
            if self.current() == "game":
                self.pages["game"].stop()
            self.stack.setCurrentWidget(page)
        self.head.setVisible(key != "game")
        if key in ("lobby", "room"):
            page.refresh(force=True)

    def start_game(self, c) -> None:
        self.go("game")
        self.pages["game"].start(c)

    def tick(self) -> None:
        cur = self.current()
        if cur in ("lobby", "room"):
            self.pages[cur].refresh()
        room = self.w.lr_room
        self.status.setText(f"在房间「{room['name']}」里" if room else "还没进房间")

    def toast(self, text: str, ms: int = 2600) -> None:
        self._toast.setText(text)
        self._toast.setMaximumWidth(max(260, self.width() - 80))
        self._toast.adjustSize()
        self._toast.move((self.width() - self._toast.width()) // 2, 70)
        self._toast.show()
        self._toast.raise_()
        self._toast_timer.start(ms)

    def closeEvent(self, e) -> None:
        if not self.w.lr_can_close():
            e.ignore()
            return
        self.pages["game"].stop()
        super().closeEvent(e)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def reject(self) -> None:
        self.close()
