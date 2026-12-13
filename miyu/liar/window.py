"""
萌宠骗子酒馆 · 游戏窗口:大厅(房间列表、创建房间、玩法)、房间(座位上的宠物、房主改思考时间、邀请、开始)、
牌桌(围坐的宠物、桌牌、桌上那一手、每人的杯子、手牌、相信 / 骗子按钮、倒计时、记录、表情)、
翻牌和喝杯的演出、结算(冠军、每人喝了几杯、辣椒藏在第几杯、牌序核对)、
4.7.1 排行榜(六个榜单 + 段位,数据在 liar/rank.py,名片收发在 window/liar_rank.py)。
联网和裁判在 window/liar.py(主窗口的 LiarMixin)。
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient, QTextOption
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..dialogs import Dialog
from ..fun import pet_pixmap
from ..gomoku.widgets import Segmented, elide
from ..gomoku.window import avatar_label, clear_layout, scroll_list
from ..spy.window import TimerRing
from ..ui import button, label, make_menu
from . import bots as BOTS
from . import canvas3d as C3
from . import rank as RK
from . import rules as R

HOW_TO = ("· 2~4 人。一副牌 26 张:K、Q、A、10 各 6 张,大王 2 张(大王是万能牌)。每人一把 6 发左轮,里面藏着 1 发实弹。\n"
          "· 每轮每人发 5 张,系统翻一张「桌牌」(比如 Q)。轮到你时扣着出 1~3 张,声称都是桌牌——可以说真话,也可以骗。\n"
          "· 下一位可以相信(接着出自己的牌),也可以喊「骗子」翻开上一手:有一张不是桌牌(大王算桌牌),出牌的人输;"
          "全是真的,喊的人输。\n"
          "· 输的人扣动左轮轮盘 1 次,空弹逃过一劫,中弹立刻出局。最后活下来的人获胜。\n"
          "· 手里没牌的人轮到时只能喊骗子;思考超时会自动帮你出 1 张。\n"
          "· 😈 恶魔牌模式(房主可开):每轮有一张恶魔牌混在某人手里。打出恶魔牌被喊骗子时,出牌的人没事,"
          "其他人全部依次开枪。\n"
          "· 🤖 人不够可以让房主加机器人(简单 / 普通 / 困难);正在玩的桌子可以 👀 观战(看不到任何人的手牌)。")
CARD_COL = {R.K: "#4C6EF5", R.Q: "#E64980", R.A: "#0CA678", R.T: "#7048E8", R.JOKER: "#F59F00", R.DEVIL: "#1A1A1A"}
LEVEL_OPTS = [(k, BOTS.LEVEL_NAME[k]) for k in BOTS.LEVELS]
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
    if card == R.DEVIL:                                  # 4.7.0 恶魔牌:黑底红字
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1A1012"))
        p.drawRoundedRect(r.adjusted(3, 3, -3, -3), rad * 0.8, rad * 0.8)
        p.setPen(QColor("#FF6B6B"))
        p.setFont(_font(f, max(14, int(r.height() * 0.30)), QFont.Weight.Black))
        p.drawText(r.adjusted(0, -r.height() * 0.1, 0, 0), "😈", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.setFont(_font(f, max(8, int(r.height() * 0.13))))
        p.drawText(QRectF(r.left(), r.bottom() - r.height() * 0.3, r.width(), r.height() * 0.22), "恶魔",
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
        sl.addWidget(label("我的战绩", "cardTitle"))
        self.career = label("", "faint", wrap=True)
        sl.addWidget(self.career)
        sl.addSpacing(4)
        sl.addWidget(label("画面兼容模式", "cardTitle"))
        self.compat_seg = Segmented([("off", "关(默认)"), ("on", "开")])
        self.compat_seg.changed.connect(self._set_compat)
        sl.addWidget(self.compat_seg)
        sl.addWidget(label("3D 酒馆整屏闪烁时打开:关掉多重采样抗锯齿、泛光和软阴影。下次进牌桌生效。", "faint", wrap=True))
        sl.addSpacing(4)
        sl.addWidget(label("怎么玩", "cardTitle"))
        sl.addWidget(label(HOW_TO, "faint", wrap=True))
        sl.addStretch(1)
        root.addWidget(side, 2)
        self._sig = None

    def _set_compat(self, key: str) -> None:
        on = key == "on"
        if hasattr(self.w, "set_fun"):
            self.w.set_fun("liar_compat", on)
        elif isinstance(getattr(self.w, "fun", None), dict):
            self.w.fun["liar_compat"] = on
        if hasattr(self.w, "save_account"):
            try:
                self.w.save_account()
            except Exception:                            # noqa: BLE001
                pass
        self.lw.toast("已打开画面兼容模式,下次进牌桌生效。" if on else "已关闭画面兼容模式。")

    def _career_text(self) -> str:
        g = getattr(self.w, "pet_growth", None)
        st = getattr(g, "liar_stats", None)
        if not isinstance(st, dict):
            return "还没有记录。"
        from ..fun import LIAR_HAT_WINS
        hat = g.is_unlocked("tavern_hat") if hasattr(g, "is_unlocked") else False
        t = RK.tier_of(int(st.get("rating", RK.START_RATING)), int(st.get("games", 0)))
        lines = [f"段位 {t['ico']} {t['name']}" + (f" · 积分 {st.get('rating', RK.START_RATING)}" if t["placed"] else ""),
                 f"真人局 {st.get('games', 0)} 局 · 赢 {st.get('wins', 0)} 场",
                 f"人机局 {st.get('bot_games', 0)} 局 · 赢 {st.get('bot_wins', 0)} 场",
                 f"🦊×{st.get('t_bluffs', 0)}  👁×{st.get('t_calls_ok', 0)}  🍀×{st.get('t_dodges', 0)}  😈×{st.get('t_devils', 0)}",
                 "🎩 酒馆之王礼帽:已解锁" if hat else
                 f"🎩 酒馆之王礼帽:真人局赢 {min(st.get('wins', 0), LIAR_HAT_WINS)} / {LIAR_HAT_WINS} 场"]
        return "\n".join(lines)

    def refresh(self, force: bool = False) -> None:
        fun = getattr(self.w, "fun", None)
        self.compat_seg.select("on" if isinstance(fun, dict) and fun.get("liar_compat") is True else "off", emit=False)
        self.career.setText(self._career_text())
        rooms = self.w.lr_rooms_list()
        sig = tuple((r["id"], r["n"], r["st"], r["name"], r.get("w", 0), r.get("devil"), r.get("gt")) for r in rooms)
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
            extra = ((" · 😈 恶魔牌" if r.get("devil") else "") + (" · 🛡 保底发牌" if r.get("gt") else "")
                     + (f" · 👀 {r['w']} 人观战" if r.get("w") else ""))
            col.addWidget(label(f"房主 {r['host_nick']} · {r['n']} / {R.MAX_PLAYERS} 人 · {st}{extra}", "gmRowSub"))
            lay.addLayout(col, 1)
            if r["st"] == "play" and r.get("watch"):
                b = button("👀 观战", "", lambda _=False, rid=r["id"]: self.w.lr_watch(rid), 86)
            else:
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
        sl.addWidget(label("😈 恶魔牌模式", "gmSub"))
        self.devil_seg = Segmented([("off", "关"), ("on", "开")])
        self.devil_seg.changed.connect(lambda k: self.w.lr_set_setting("devil", k == "on"))
        sl.addWidget(self.devil_seg)
        sl.addWidget(label("开了以后每轮有一张恶魔牌:它被喊骗子翻开时,出牌的人没事,其他人全部开枪。需要大家都是 4.7.0 以上。",
                           "faint", wrap=True))
        sl.addWidget(label("🛡 保底发牌", "gmSub"))
        self.gt_seg = Segmented([("off", "关"), ("on", "开")])
        self.gt_seg.changed.connect(lambda k: self.w.lr_set_setting("gt", k == "on"))
        sl.addWidget(self.gt_seg)
        sl.addWidget(label("开了以后每人每轮至少发到 1 张桌牌或王,不会一张真牌都没有。需要大家都是 4.7.2 以上。",
                           "faint", wrap=True))
        sl.addSpacing(4)
        sl.addWidget(label("🤖 人机", "gmSub"))
        self.bot_seg = Segmented(LEVEL_OPTS)
        self.bot_seg.select("normal", emit=False)
        sl.addWidget(self.bot_seg)
        self.bot_btn = button("🤖 添加机器人", "", lambda: self.w.lr_add_bot(self.bot_seg.current or "normal"))
        sl.addWidget(self.bot_btn)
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
                         f" · {n} / {R.MAX_PLAYERS} 人 · 房主 {self.w.lr_nick(room['host'])}"
                         + (" · 5~6 人局用 35 张牌(各 8 张 + 3 张王)" if n > R.BASE_SEATS else ""))
        sig = (tuple((m["id"], m["nick"], tuple(sorted((m.get("pet") or {}).items(), key=str)), m.get("bot"))
                     for m in members),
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
            if BOTS.is_bot_id(m["id"]):
                lv = BOTS.LEVEL_NAME.get(BOTS.clean_level(m.get("bot")), "普通")
                if host:
                    rb = button(f"{lv} · 移除", "", lambda _=False, pid=m["id"]: self.w.lr_remove_bot(pid), 110)
                    cl.addWidget(rb, 0, Qt.AlignmentFlag.AlignCenter)
                else:
                    sub = label(f"机器人 · {lv}", "gmRowSub")
                    sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    cl.addWidget(sub)
            else:
                pn = (m.get("pet") or {}).get("pn") or ""
                sub = label(pn, "gmRowSub")
                sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cl.addWidget(sub)
            self.grid.addWidget(card, i // 3, i % 3)            # 4.7.3 最多 6 人:每排 3 个
        for j in range(n, R.MAX_PLAYERS):
            empty = QFrame()
            empty.setObjectName("dkSlot")
            empty.setFixedSize(150, 150)
            self.grid.addWidget(empty, j // 3, j % 3)
        self.think_seg.select(str(room["s"].get("think", 30)), emit=False)
        self.think_seg.setEnabled(host)
        self.devil_seg.select("on" if room["s"].get("devil") else "off", emit=False)
        self.devil_seg.setEnabled(host)
        self.gt_seg.select("on" if room["s"].get("gt") else "off", emit=False)
        self.gt_seg.setEnabled(host)
        self.bot_seg.setVisible(host)
        self.bot_btn.setVisible(host)
        self.bot_btn.setEnabled(host and n < R.MAX_PLAYERS)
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
        self._react_seen: dict[int, float] = {}
        self._lw_seen: dict[int, float] = {}          # 4.7.3 遗言字幕

    def set_client(self, c) -> None:
        self.c = c
        self._phase_key = None
        self._emo_seen = {}
        self._react_seen = {}
        self._lw_seen = {}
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
        for e in c.reacts:
            if e["n"] not in self._react_seen:
                self._react_seen[e["n"]] = now
        for x in getattr(c, "lastwords", []):
            if x["n"] not in self._lw_seen:
                self._lw_seen[x["n"]] = now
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
        # 座位(4.7.0:枪响之前不透露谁中弹)
        pts = self.seat_points()
        drink = c.drink if c.phase == "drink" else None
        shown_alive = c.shown_alive(now)
        shown_drunk = c.shown_drunk(now)
        outs = {o.get("id"): o.get("why") for o in c.shown_out(now)}
        shots = c.shots()
        d_el = c.drink_elapsed(now)
        cur_shot = None
        for x in shots:
            if d_el >= x["at"] - R.SHOT_AT:
                cur_shot = x
        for pid, (sx, sy, idx) in pts.items():
            alive = pid in shown_alive
            p.save()
            if not alive:
                p.setOpacity(0.45)
            if c.phase == "play" and c.turn == pid:              # 轮到谁:金色光圈
                pulse = 0.5 + 0.5 * math.sin(now * 5)
                p.setPen(QPen(QColor(255, 212, 59, int(150 + 90 * pulse)), 3))
                p.setBrush(QColor(255, 212, 59, 40))
                p.drawEllipse(QPointF(sx, sy + 6), 58, 26)
            if cur_shot and cur_shot["who"] == pid and cur_shot["chili"] and d_el >= cur_shot["at"]:
                k = 0.5 + 0.5 * math.sin(now * 14)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(224, 49, 49, int(60 + 80 * k)))
                p.drawEllipse(QPointF(sx, sy - 6), 62, 48)
            pm = pet_pm(c.pet(pid), 108, 72)
            bob = math.sin(now * 2 + idx) * 1.5
            p.drawPixmap(QRectF(sx - 54, sy - 62 + bob, 108, 72), pm, QRectF(pm.rect()))
            # 名牌
            tint = QColor(SEAT_TINT[idx % len(SEAT_TINT)])
            name = c.nick(pid) + ("(我)" if pid == c.me else "") + (" 🤖" if pid in c.bots and "🤖" not in c.nick(pid) else "")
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
                info = "离开了" if outs.get(pid) == "left" else "👻 出局"
            p.drawText(QRectF(sx - 70, sy + 36, 140, 16), info, QTextOption(Qt.AlignmentFlag.AlignCenter))
            # 杯子
            drunk = shown_drunk.get(pid, 0)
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
            elif c.rev.get("devil"):
                banner, col = f"😈 恶魔牌!除了 {c.nick(c.rev.get('by'))},所有人都要开枪", QColor("#FF6B6B")
            elif c.rev.get("lie"):
                banner, col = f"{c.nick(c.rev.get('by'))} 撒谎了!要喝一杯", QColor("#FF6B6B")
            else:
                banner, col = f"全是真的!{c.nick(c.rev.get('caller'))} 喊错了,要喝一杯", QColor("#FFA94D")
        elif drink and cur_shot:
            who = c.nick(cur_shot["who"])
            if d_el < cur_shot["at"]:
                beat = "💓" if int(d_el * 3) % 2 == 0 else "  "
                banner, col = f"{beat} {who} 扣动第 {cur_shot['n']} / 6 发……", QColor("#F1D3A1")
            elif cur_shot["chili"]:
                banner, col = f"💥 砰!{who} 中弹出局", QColor("#FF6B6B")
            else:
                banner, col = f"😮‍💨 咔哒,空弹!{who} 逃过一劫", QColor("#8CE99A")
        elif c.phase == "over" and c.over:
            win = c.over.get("win")
            banner, col = (f"🏆 {c.nick(win)} 是最后的赢家!" if win else "这局中断了"), QColor("#FFD43B")
        # 4.7.0 观战的人扔的表情:从桌子上方飘起
        reacts = [e for e in c.reacts if now - self._react_seen.get(e["n"], -99) < 2.6]
        for k, e in enumerate(reacts[-6:]):
            age = now - self._react_seen.get(e["n"], now)
            text = R.EMOTES[e["e"]].split(" ")[0] + " " + str(e.get("nick") or "")[:6]
            p.setOpacity(max(0.0, 1.0 - age / 2.6))
            p.setPen(QColor("#FFF3D6"))
            p.setFont(_font(base, 13))
            p.drawText(QRectF(14, h - 40 - age * 40 - k * 4, 220, 22), text, QTextOption(Qt.AlignmentFlag.AlignLeft))
            p.setOpacity(1.0)
        if c.watchers:
            p.setPen(QColor(248, 240, 227, 170))
            p.setFont(_font(base, 12, QFont.Weight.DemiBold))
            p.drawText(QRectF(w - 150, 8, 140, 20), f"👀 {c.watchers} 人观战", QTextOption(Qt.AlignmentFlag.AlignRight))
        # 4.7.3 遗言:大字幕 3.5 秒
        lws = [x for x in getattr(c, "lastwords", []) if now - self._lw_seen.get(x["n"], -99) < 3.5]
        if lws:
            x = lws[-1]
            age = now - self._lw_seen.get(x["n"], now)
            text = f"💀 {c.nick(x['by'])} 的遗言:「{R.LAST_WORDS[x['w']]}」"
            p.setOpacity(min(1.0, age / 0.25, (3.5 - age) / 0.5))
            p.setFont(_font(base, 20, QFont.Weight.Black))
            bw = p.fontMetrics().horizontalAdvance(text) + 44
            br = QRectF(cx - bw / 2, 12, bw, 42)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(10, 6, 6, 225))
            p.drawRoundedRect(br, 21, 21)
            p.setPen(QColor("#FFE1A8"))
            p.drawText(br, text, QTextOption(Qt.AlignmentFlag.AlignCenter))
            p.setOpacity(1.0)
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
            b = button(text, "", lambda _=False, e=i: self._emote(e))
            b.setMinimumHeight(26)
            eg.addWidget(b, i // 2, i % 2)
            self.emo_btns.append(b)
        sl.addLayout(eg)
        mid.addWidget(side)
        root.addLayout(mid, 1)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.hand = HandBar()
        self.hand.changed.connect(self.frame)
        # 4.7.2 手牌旁的「😀」快捷表情:点一下弹出全部表情
        self.emo_quick = QToolButton()
        self.emo_quick.setText("😀")
        self.emo_quick.setToolTip("快捷表情")
        self.emo_quick.setFixedSize(46, 46)
        self.emo_menu = make_menu(self)
        self.emo_menu.aboutToShow.connect(self._fill_emo_menu)
        self.emo_quick.setMenu(self.emo_menu)
        self.emo_quick.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bottom.addWidget(self.emo_quick, 0, Qt.AlignmentFlag.AlignBottom)
        self._emo_cool = 0.0
        # 4.7.3 被打中出局后:「💀 留遗言」
        self.lw_btn = QToolButton()
        self.lw_btn.setText("💀 留遗言")
        self.lw_btn.setToolTip("选一句遗言,全桌都会看到大字幕(每局一次)")
        self.lw_btn.setMinimumHeight(46)
        self.lw_menu = make_menu(self)
        for i, text in enumerate(R.LAST_WORDS):
            self.lw_menu.addAction(text, lambda w=i: self.w.lr_lastword(w))
        self.lw_btn.setMenu(self.lw_menu)
        self.lw_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.lw_btn.setVisible(False)
        bottom.addWidget(self.lw_btn, 0, Qt.AlignmentFlag.AlignBottom)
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
        self.res_awards = label("", "gmRowSub", wrap=True, center=True)
        rl.addWidget(self.res_awards)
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
        if hasattr(st3, "lastword_requested"):
            st3.lastword_requested.connect(lambda w: self.w.lr_lastword(w))
        st3.quit_requested.connect(lambda: self.w.lr_quit_game())
        st3.fell_back.connect(self._on_3d_fallback)
        st3.bgm_toggled.connect(self._on_bgm)
        self._stage3d = st3
        self._stack.addWidget(st3)
        self._use3d = True
        self._stack.setCurrentWidget(st3)

    def _on_bgm(self, on: bool) -> None:
        fun = getattr(self.w, "fun", None)
        if isinstance(fun, dict):
            if hasattr(self.w, "set_fun"):
                self.w.set_fun("liar_bgm", bool(on))
            else:
                fun["liar_bgm"] = bool(on)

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

    def _emote(self, e: int) -> None:
        """2D 牌桌发表情:发完 1.2 秒内按钮变灰(以前连点第二次会被悄悄丢掉)。"""
        if time.monotonic() < self._emo_cool:
            return
        self._emo_cool = time.monotonic() + R.EMOTE_GAP
        self.w.lr_emote(e)
        self.frame()

    def _fill_emo_menu(self) -> None:
        self.emo_menu.clear()
        c = self.w.lr_client
        n = getattr(c, "emote_n", len(R.EMOTES)) if c is not None else len(R.EMOTES)
        for i, text in enumerate(R.EMOTES):
            act = self.emo_menu.addAction(text, lambda e=i: self._emote(e))
            if i >= n:
                act.setEnabled(False)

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
            fun = getattr(self.w, "fun", None)
            fun = fun if isinstance(fun, dict) else {}
            self._stage3d.push_state(C3.liar_scene_state(c, now, muted=bool(fun.get("arcade_muted")),
                                                         bgm=fun.get("liar_bgm") is True))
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
        if c.watch and c.phase != "over":
            hint = "👀 你在观战(看不到任何人的手牌),可以用右边的表情给大家打气。"
        elif c.me not in c.shown_alive(now) and c.phase != "over":
            hint = "你已经出局了,变成小幽灵看大家继续吹牛吧。"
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
        self.hand.setVisible(not c.watch)
        self.play_btn.setVisible(not c.watch)
        self.liar_btn.setVisible(not c.watch)
        self.hand.set_hand(c.hand, (c.gid, c.round), my_turn and has_cards)
        k = len(self.hand.selected())
        if c.last and my_turn:
            self.play_btn.setText(f"相信,出这 {k} 张" if k else "相信,先选牌")
        else:
            self.play_btn.setText(f"出这 {k} 张" if k else "选 1~3 张出牌")
        self.play_btn.setEnabled(my_turn and has_cards and 1 <= k <= R.MAX_PLAY)
        self.liar_btn.setEnabled(my_turn and c.last is not None)
        can_emo = c.phase != "over" and c.me not in c.gone and time.monotonic() >= self._emo_cool
        n_emo = getattr(c, "emote_n", len(R.EMOTES))
        for i, b in enumerate(self.emo_btns):
            b.setEnabled(can_emo and i < n_emo)
        self.emo_quick.setEnabled(can_emo)
        can_lw = c.can_lastword(time.monotonic()) if hasattr(c, "can_lastword") else False
        if self.lw_btn.isVisible() != can_lw:
            self.lw_btn.setVisible(can_lw)
        # 记录(4.7.0:枪响之前只写「扣下第 n 枪……」)
        shown_log = c.shown_log(now)
        key = (len(shown_log), shown_log[-1].get("k") if shown_log else None, shown_log[-1].get("r") if shown_log else None)
        if key != self._log_key:
            self._log_key = key
            clear_layout(self.log_list)
            for e in shown_log[-40:]:
                kind = e.get("k")
                if kind == "round":
                    self.log_list.addWidget(label(f"—— 第 {e.get('r')} 轮 · 桌牌 {R.CARD_NAME.get(e.get('t'), e.get('t'))} ——", "spRound",
                                                  center=True))
                elif kind in LOG_FMT:
                    try:
                        text = LOG_FMT[kind](c, e)
                    except Exception:                    # noqa: BLE001
                        continue
                    self.log_list.addWidget(label(text, "spSay" if kind in ("liar", "reveal", "drink", "aim") else "spChat",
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
        # 4.7.0 结算颁奖 + 生涯进度
        awards = R.awards_from_stats(o.get("stats") if isinstance(o.get("stats"), dict) else {}, c.seats)
        parts = [f"{a['ico']} {a['title']}:{'、'.join(c.nick(p) for p in a['who'])}({a['text']})" for a in awards]
        extra = ""
        g = getattr(self.w, "pet_growth", None)
        st = getattr(g, "liar_stats", None)
        if not c.watch and isinstance(st, dict):
            from ..fun import LIAR_HAT_WINS
            if g.is_unlocked("tavern_hat"):
                extra = "🎩 酒馆之王礼帽已解锁"
            else:
                extra = f"🎩 酒馆之王礼帽:真人局赢 {min(st.get('wins', 0), LIAR_HAT_WINS)} / {LIAR_HAT_WINS} 场"
        rank_line = "" if c.watch else rank_change_text(getattr(self.w, "lr_last_rank", None), c.gid)
        if rank_line:
            parts.append(rank_line)
        self.res_awards.setText("\n".join(parts + ([extra] if extra else [])))
        self.res_awards.setVisible(bool(parts or extra))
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
        self.back_btn.setVisible(self.w.lr_room is not None and not c.watch)
        self.result.show()
        self.result.raise_()


# ====================================================================== 4.7.1 排行榜
def rank_change_text(lr, gid: str) -> str:
    """结算界面的段位变化:「🥇 黄金老狐狸 · 积分 1083(+14)⬆ 升段!」;定级赛显示进度。"""
    if not isinstance(lr, dict) or lr.get("gid") != gid:
        return ""
    t0, t1, d = lr["tier0"], lr["tier1"], lr["delta"]
    if not t1["placed"]:
        return f"🎲 定级赛 {lr['games']}/{RK.PLACEMENT_GAMES}(积分 {d:+d})"
    text = f"{t1['ico']} {t1['name']} · 积分 {lr['after']}({d:+d})"
    if not t0["placed"]:
        return text + "  定级完成!"
    if t1["name"] != t0["name"]:
        return text + ("  ⬆ 升段!" if lr["after"] > lr["before"] else "  ⬇ 掉段了")
    return text


TIER_LADDER = "  ".join(f"{ico}{name} {floor}+" if floor else f"{ico}{name}" for floor, ico, name in reversed(RK.TIERS))


class LiarRankPage(QWidget):
    """六个榜单:胜场 / 胜率 / 骗术 / 火眼 / 命硬 / 本周;每行带段位徽章,自己那一行高亮。"""

    def __init__(self, lw: "LiarWindow") -> None:
        super().__init__()
        self.lw, self.w = lw, lw.w
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 12, 22, 16)
        root.setSpacing(10)
        top = QHBoxLayout()
        self.tier = label("", "gmHello")
        top.addWidget(self.tier, 1)
        root.addLayout(top)
        self.ladder = label("段位(真人局,前 5 局定级):" + TIER_LADDER, "faint", wrap=True)
        root.addWidget(self.ladder)
        self.tabs = Segmented([(k, t) for k, t, _r in RK.BOARDS])
        self.tabs.changed.connect(lambda _k: self.refresh(force=True))
        root.addWidget(self.tabs)
        self.rule = label("", "faint", wrap=True)
        root.addWidget(self.rule)
        self.area, self.list = scroll_list()
        root.addWidget(self.area, 1)
        self.me_bar = QFrame()
        self.me_bar.setObjectName("gmMeBar")
        ml = QHBoxLayout(self.me_bar)
        ml.setContentsMargins(16, 10, 16, 10)
        self.me_text = label("", "gmMeText", wrap=True)
        ml.addWidget(self.me_text, 1)
        root.addWidget(self.me_bar)
        self._sig = None

    def refresh(self, force: bool = False) -> None:
        kind = self.tabs.current
        st = self.w.lrk_my_stats() if hasattr(self.w, "lrk_my_stats") else {}
        games, rating = int(st.get("games", 0)), int(st.get("rating", RK.START_RATING))
        t = RK.tier_of(rating, games)
        self.tier.setText(f"我的段位:{t['ico']} {t['name']}" + (f" · 积分 {rating}" if t["placed"] else "")
                          + f" · 真人局 {games} 局 · 赢 {st.get('wins', 0)} 场")
        rows = self.w.lrk_rows(kind)
        sus = self.w.lrk_sus_count()
        rule = dict((k, r) for k, _t, r in RK.BOARDS)[kind]
        self.rule.setText(rule + " 只算真人局;名片都用本人身份签名,不在线的人显示最后一次的战绩。"
                          + (f"  ⚠ 有 {sus} 人的战绩和你亲眼见过的对局对不上,已不参与排名。" if sus else ""))
        sig = (kind, tuple((r["id"], r["value"], r["rating"], r["games"], r["online"], r["nick"], r["hat"],
                            r["ts"] // 60000) for r in rows))
        if sig != self._sig or force:
            self._sig = sig
            clear_layout(self.list)
            if not rows:
                empty = {"rate": f"还没有人打满 {RK.MIN_RATE_GAMES} 局真人局。",
                         "week": "这周还没有人打过真人局,快开一桌抢本周榜一!"}.get(
                    kind, "还没有人的酒馆战绩。和好友打完一局真人局,大家就会互相交换名片。")
                self.list.addWidget(label(empty, "gmEmpty", wrap=True, center=True))
            for r in rows[:100]:
                self.list.addWidget(self._row(r, kind))
            self.list.addStretch(1)
        me = self.w.me.get("id", "")
        mine = next((r for r in rows if r["id"] == me), None)
        if mine is None:
            if kind == "rate":
                self.me_text.setText(f"真人局打满 {RK.MIN_RATE_GAMES} 局才上胜率榜(你现在 {games} 局)。")
            elif games <= 0:
                self.me_text.setText("你还没上榜:和好友打一局真人局(人机局不算)就能上榜!")
            else:
                self.me_text.setText("你还没上这个榜,继续加油!")
            return
        above = next((r for r in reversed(rows[:rows.index(mine)]) if r["rank"] < mine["rank"]), None)
        text = f"你排第 {mine['rank']} 名 · {RK.fmt_value(mine, kind)}"
        if above is None:
            text += " —— 全场第一!" if mine["rank"] == 1 else ""
        elif kind != "rate":
            gap = int(above["value"] - mine["value"])
            if gap > 0:
                text += f" · 距第 {above['rank']} 名「{above['nick']}」还差 {gap}"
        self.me_text.setText(text)

    def _row(self, r: dict, kind: str) -> QFrame:
        row = QFrame()
        row.setObjectName("gmRankMe" if r["me"] else "gmRankRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 7, 16, 7)
        lay.setSpacing(10)
        rk = label({1: "🥇", 2: "🥈", 3: "🥉"}.get(r["rank"], str(r["rank"])), "gmRank")
        rk.setFixedWidth(44)
        rk.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(rk)
        lay.addWidget(avatar_label(r["id"], r["nick"], 34))
        col = QVBoxLayout()
        col.setSpacing(0)
        name = label("", "gmRowTitle")
        elide(name, r["nick"] + ("(我)" if r["me"] else "") + ("  🎩" if r["hat"] else ""), 220)
        col.addWidget(name)
        t = r["tier"]
        sub = f"{t['ico']} {t['name']}" + (f" · {r['rating']}" if t["placed"] else "") + (f" · {r['pet']}" if r["pet"] else "")
        if not r["online"]:
            sub += f" · {RK.ago(r['ts'])}"
        subl = label("", "gmRowSub")
        elide(subl, sub, 260)
        col.addWidget(subl)
        lay.addLayout(col, 1)
        if kind == "rate":
            small = f"赢 {r['wins']} / {r['games']} 局"
        elif kind == "week":
            small = f"本周 {r['wg']} 局"
        else:
            small = f"{r['games']} 局 · 赢 {r['wins']}"
        right = QVBoxLayout()
        right.setSpacing(0)
        b = label(RK.fmt_value(r, kind), "gmNum")
        b.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        s = label(small, "gmRowSub")
        s.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        right.addWidget(b)
        right.addWidget(s)
        lay.addLayout(right)
        if r["hat"]:
            row.setToolTip("戴着「酒馆之王礼帽」:真人局赢满 10 场解锁。")
        return row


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
        self.rank_btn = button("🏆 排行榜", "", self.toggle_rank, 112)
        hl.addWidget(self.rank_btn)
        self.head = head
        root.addWidget(head)
        self.stack = QStackedWidget()
        self.pages = {"lobby": LiarLobby(self), "room": LiarRoom(self), "game": LiarGame(self),
                      "rank": LiarRankPage(self)}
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
        self.rank_btn.setText("← 返回" if key == "rank" else "🏆 排行榜")
        if key in ("lobby", "room", "rank"):
            page.refresh(force=True)

    def toggle_rank(self) -> None:
        """头部的「🏆 排行榜」/「← 返回」。"""
        if self.current() == "rank":
            self.go("room" if self.w.lr_room is not None else "lobby")
        else:
            self.go("rank")

    def start_game(self, c) -> None:
        self.go("game")
        self.pages["game"].start(c)

    def tick(self) -> None:
        cur = self.current()
        if cur in ("lobby", "room", "rank"):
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
