"""
密语 3.1 · 宠物每日签到、萌宠成长通行证与「接零食大作战」小游戏。
低等级玩家也能通过每日签到、日常聊天与小游戏轻松获得限定服装、特殊动作与大量经验。
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QTextOption
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from .arcade import (
    DIFF_BY_ID,
    begin_scaled_paint,
    daily_seed_int,
    install_arcade_window_tools,
    make_daily_btn,
    make_diff_buttons,
    make_game_mute_btn,
    stage_pos,
)
from .dialogs import Dialog
from .fun import ACC_BY_ID, AURA_BY_ID, PetGrowth, SPECIAL_TRICK_BY_ID, TypingPet, _today
from .pet3d import clay_brush, contour_pen
from .sound import play_game_sfx
from .theme import is_dark
from .ui import button, label


# 7 日循环签到奖励:[(天数, 标题, [(奖励类型, 值, 展示名), ...])]
CHECKIN_REWARDS: list[tuple[int, str, list[tuple[str, object, str]]]] = [
    (1, "第 1 天", [("xp", 120, "经验 +120"), ("acc", "beret", "装扮·画家贝雷帽")]),
    (2, "第 2 天", [("ticket", 2, "扭蛋券 ×2"), ("aura", "sakura", "气泡特效·樱粉流瓣")]),
    (3, "第 3 天", [("trick", "backflip", "特殊动作·后空翻"), ("xp", 150, "经验 +150")]),
    (4, "第 4 天", [("acc", "pixel_shades", "限定·像素墨镜"), ("ticket", 1, "扭蛋券 ×1")]),
    (5, "第 5 天", [("ticket", 3, "扭蛋券 ×3"), ("aura", "frost", "气泡特效·霜雪晶芒")]),
    (6, "第 6 天", [("trick", "moonwalk", "特殊动作·太空步"), ("xp", 200, "经验 +200")]),
    (7, "第 7 天", [("acc", "king_robe", "限定·星穹披风"), ("ticket", 5, "扭蛋券 ×5"), ("xp", 350, "经验 +350")]),
]

# 15 阶免费萌宠成长通行证:[(阶数, 所需积分, 奖励类型, 值, 展示名)]
PASS_TIERS: list[tuple[int, int, str, object, str]] = [
    (1, 30, "xp", 120, "元气经验包 (+120 XP)"),
    (2, 70, "acc", "coffee", "装扮 · 冰美式"),
    (3, 115, "ticket", 2, "扭蛋券 ×2"),
    (4, 165, "trick", "backflip", "特殊动作 · 后空翻"),
    (5, 220, "acc", "gamepad", "装扮 · 复古掌机"),
    (6, 280, "coat", "siamese", "毛色基因 · 暹罗重点色"),
    (7, 345, "ticket", 3, "扭蛋券 ×3"),
    (8, 415, "acc", "pixel_shades", "通行证限定 · 像素墨镜"),
    (9, 490, "eyes", "hetero", "稀有瞳色 · 鸳鸯异瞳"),
    (10, 570, "trick", "moonwalk", "特殊动作 · 太空步"),
    (11, 655, "acc", "guitar", "装扮 · 迷你吉他"),
    (12, 745, "room", "onsen", "2.5D 小窝 · 柚子温泉"),
    (13, 840, "ticket", 4, "扭蛋券 ×4"),
    (14, 940, "trick", "rainbow", "特殊动作 · 吐彩虹"),
    (15, 1050, "acc", "king_robe", "终极限定 · 星穹披风"),
]


def _grant_reward(g: PetGrowth, kind: str, val: object) -> tuple[str, int]:
    """发放单个奖励,返回 (获得说明, 升了几级)。"""
    before = g.level
    if kind == "xp":
        g.xp += int(val)
        desc = f"+{int(val)} 经验"
    elif kind == "ticket":
        g.tickets += int(val)
        desc = f"扭蛋券 ×{int(val)}"
    elif kind == "acc":
        aid = str(val)
        key = f"acc:{aid}"
        name = ACC_BY_ID[aid][1] if aid in ACC_BY_ID else aid
        if key in g.owned:
            g.xp += 120
            desc = f"{name}(已拥有→+120经验)"
        else:
            g.owned.add(key)
            desc = f"装扮「{name}」"
    elif kind == "trick":
        tid = str(val)
        key = f"trick:{tid}"
        name = SPECIAL_TRICK_BY_ID[tid][1] if tid in SPECIAL_TRICK_BY_ID else tid
        if key in g.owned:
            g.xp += 120
            desc = f"动作「{name}」(已拥有→+120经验)"
        else:
            g.owned.add(key)
            desc = f"特殊动作「{name}」"
    elif kind == "aura":
        aid = str(val)
        key = f"aura:{aid}"
        name = AURA_BY_ID[aid][1] if aid in AURA_BY_ID else aid
        if key in g.owned:
            g.xp += 120
            desc = f"气泡特效「{name}」(已拥有→+120经验)"
        else:
            g.owned.add(key)
            desc = f"气泡特效「{name}」"
    elif kind in ("coat", "eyes", "room"):
        key = f"{kind}:{val}"
        if key in g.owned:
            g.xp += 120
            desc = f"{val}(已拥有→+120经验)"
        else:
            g.owned.add(key)
            desc = f"解锁 {val}"
    else:
        desc = ""
    g.check_badges()
    return desc, g.level - before


def can_checkin(g: PetGrowth, today: str | None = None) -> bool:
    return g.checkin_last != (today or _today())


def do_checkin(g: PetGrowth, today: str | None = None) -> tuple[int, list[str], int] | None:
    """每日签到:返回 (第几天 1~7, 奖励文本列表, 升了几级);今天已签过返回 None。"""
    today = today or _today()
    if g.checkin_last == today:
        return None
    day = (g.checkin_days % 7) + 1
    g.checkin_days = day
    g.checkin_last = today
    g.pass_pts += 35                               # 签到自带 +35 通行证活跃分
    _, _, items = CHECKIN_REWARDS[day - 1]
    got: list[str] = []
    ups = 0
    for kind, val, _label in items:
        desc, lv_up = _grant_reward(g, kind, val)
        if desc:
            got.append(desc)
        ups += lv_up
    return day, got, ups


def pass_tier_of(pts: int) -> int:
    tier = 0
    for t, need, *_ in PASS_TIERS:
        if pts >= need:
            tier = t
    return tier


def claim_pass_tier(g: PetGrowth, tier: int) -> tuple[str, int] | None:
    """领取某一阶通行证奖励,返回 (奖励描述, 升了几级) 或 None。"""
    item = next((x for x in PASS_TIERS if x[0] == tier), None)
    if item is None or g.pass_pts < item[1] or tier in g.pass_claimed:
        return None
    g.pass_claimed.add(tier)
    return _grant_reward(g, item[2], item[3])


def claim_all_pass(g: PetGrowth) -> tuple[list[str], int]:
    got: list[str] = []
    ups = 0
    for tier, need, *_ in PASS_TIERS:
        if g.pass_pts >= need and tier not in g.pass_claimed:
            res = claim_pass_tier(g, tier)
            if res:
                got.append(res[0])
                ups += res[1]
    return got, ups


class PassDialog(Dialog):
    """每日签到 + 萌宠成长通行证窗口。"""

    def __init__(self, win) -> None:
        super().__init__(win, "每日签到与萌宠通行证")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self.setFixedWidth(640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label("🎁 每日签到 & 萌宠成长通行证", "dialogTitle"))
        head.addStretch(1)
        self.pts_lab = label("", "hint")
        head.addWidget(self.pts_lab)
        lay.addLayout(head)

        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_btns: list[QPushButton] = []
        self.stack = QStackedWidget(self)
        for i, title in enumerate(("📅 7 日循环签到", "🎫 15 阶成长通行证")):
            b = QPushButton(title, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.show_tab(idx))
            tabs.addWidget(b)
            self.tab_btns.append(b)
        tabs.addStretch(1)
        lay.addLayout(tabs)

        self.stack.addWidget(self._build_checkin_page())
        self.stack.addWidget(self._build_pass_page())
        lay.addWidget(self.stack, 1)

        self.msg_lab = label("打字、发消息、摸宠物、喂食和玩接零食小游戏都能涨通行证积分!", "faint", wrap=True)
        lay.addWidget(self.msg_lab)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("完成", "primary", self.accept, 90))
        lay.addLayout(foot)
        self.show_tab(0)
        self.refresh()

    def _build_checkin_page(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(10)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.day_cards: list[tuple[QFrame, object]] = []
        for idx, (day, title, rewards) in enumerate(CHECKIN_REWARDS):
            card = QFrame(page)
            card.setObjectName("plainCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(3)
            cl.addWidget(label(title, "cardTitle"))
            cl.addWidget(label("\n".join(r[2] for r in rewards), "fileSub", wrap=True))
            st = label("", "faint")
            cl.addWidget(st)
            row, col = (0, idx) if idx < 4 else (1, idx - 4)
            colspan = 2 if idx == 6 else 1
            grid.addWidget(card, row, col, 1, colspan)
            self.day_cards.append((card, st))
        lay.addLayout(grid)

        row = QHBoxLayout()
        self.ci_btn = button("✨ 立即签到领取今日好礼 (+35 通行证积分)", "primary", self._on_checkin)
        self.ci_btn.setMinimumHeight(40)
        row.addWidget(self.ci_btn)
        lay.addLayout(row)
        return page

    def _build_pass_page(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.pass_bar = QProgressBar(page)
        self.pass_bar.setObjectName("fileProgress")
        self.pass_bar.setRange(0, PASS_TIERS[-1][1])
        self.pass_bar.setTextVisible(False)
        top.addWidget(self.pass_bar, 1)
        self.claim_all_btn = button("一键领取全部", "primary", self._on_claim_all, 120)
        top.addWidget(self.claim_all_btn)
        lay.addLayout(top)

        area = QScrollArea(page)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setFixedHeight(285)
        inner = QWidget(area)
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 2, 4, 2)
        il.setSpacing(6)
        self.tier_btns: dict[int, QPushButton] = {}
        for tier, need, _k, _v, desc in PASS_TIERS:
            card = QFrame(inner)
            card.setObjectName("plainCard")
            rl = QHBoxLayout(card)
            rl.setContentsMargins(12, 7, 10, 7)
            rl.setSpacing(8)
            rl.addWidget(label(f"Tier {tier:02d}", "cardTitle"))
            rl.addWidget(label(f"({need} 分)  {desc}", "hint"), 1)
            btn = button("领取", "", lambda _=False, t=tier: self._on_claim(t), 74)
            btn.setMinimumHeight(28)
            rl.addWidget(btn)
            il.addWidget(card)
            self.tier_btns[tier] = btn
        il.addStretch(1)
        area.setWidget(inner)
        lay.addWidget(area)
        return page

    def show_tab(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == idx)

    def _on_checkin(self) -> None:
        res = do_checkin(self.g)
        if res is None:
            return
        day, got, ups = res
        self.msg_lab.setText(f"🎉 第 {day} 天签到成功!获得:{'、'.join(got)}")
        if ups and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pet"):
            self.win.pet.celebrate()
            self.win.pet.say("签到领礼物啦~ 🎁", 2.6)
        self.refresh()

    def _on_claim(self, tier: int) -> None:
        res = claim_pass_tier(self.g, tier)
        if res is None:
            return
        desc, ups = res
        self.msg_lab.setText(f"✨ 领取 Tier {tier} 奖励:{desc}")
        if ups and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        self.refresh()

    def _on_claim_all(self) -> None:
        got, ups = claim_all_pass(self.g)
        if not got:
            return
        self.msg_lab.setText("🎉 已全部领取:" + "、".join(got[:6]) + ("…" if len(got) > 6 else ""))
        if ups and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        self.refresh()

    def refresh(self) -> None:
        g = self.g
        cur_t = pass_tier_of(g.pass_pts)
        self.pts_lab.setText(f"通行证 Tier.{cur_t}  ·  积分 {g.pass_pts}")
        self.pass_bar.setValue(min(PASS_TIERS[-1][1], g.pass_pts))
        can = can_checkin(g)
        self.ci_btn.setEnabled(can)
        self.ci_btn.setText("✨ 立即签到领取今日好礼 (+35 通行证积分)" if can else "✅ 今日已签到,明天再来继续领!")
        done_days = g.checkin_days if not can else (0 if g.checkin_days >= 7 else g.checkin_days)
        for idx, (_card, st) in enumerate(self.day_cards, start=1):
            if idx <= done_days:
                st.setText("✅ 已领取")
            elif idx == done_days + 1 and can:
                st.setText("👉 今日可领")
            else:
                st.setText("待解锁")
        claimable = 0
        for tier, need, *_ in PASS_TIERS:
            btn = self.tier_btns[tier]
            if tier in g.pass_claimed:
                btn.setText("已领")
                btn.setEnabled(False)
            elif g.pass_pts >= need:
                btn.setText("领取")
                btn.setEnabled(True)
                claimable += 1
            else:
                btn.setText("未达成")
                btn.setEnabled(False)
        self.claim_all_btn.setEnabled(claimable > 0)
        self.claim_all_btn.setText(f"一键领取 ({claimable})" if claimable else "暂无可领")


SNACK_DIFF_CFG: dict[str, dict] = {
    "normal":    {"spd_mul": 1.00, "bomb_w": 11, "bone_w": 5,  "spawn_mul": 1.00, "mul": 1.0},
    "hard":      {"spd_mul": 1.22, "bomb_w": 16, "bone_w": 10, "spawn_mul": 0.86, "mul": 1.5},
    "nightmare": {"spd_mul": 1.42, "bomb_w": 22, "bone_w": 15, "spawn_mul": 0.74, "mul": 2.0},
}

CLOUD_DIFF_CFG: dict[str, dict] = {
    "normal":    {"mov_spd": 64.0,  "storm_lethal": False, "bird_rate": 0.0,  "mul": 1.0},
    "hard":      {"mov_spd": 96.0,  "storm_lethal": True,  "bird_rate": 0.22, "mul": 1.5},
    "nightmare": {"mov_spd": 132.0, "storm_lethal": True,  "bird_rate": 0.42, "mul": 2.0},
}


class _SnackStage(QWidget):
    """4.0 升级版「2.5D 接零食大作战 2.0」:空格/右键滑步冲刺 + 15连击泡泡盾 + 臭鱼骨/斜落黄金零食 + 3档难度。"""
    W, H = 480, 340
    ITEMS = [
        ("🐟", 10, 125.0, "snack"),
        ("🍙", 15, 140.0, "snack"),
        ("🍓", 25, 165.0, "snack"),
        ("⭐", 40, 195.0, "star"),
        ("💣", -15, 175.0, "bomb"),
        ("🧲", 0, 145.0, "magnet"),
        ("🛡️", 0, 145.0, "shield"),
        ("⏳", 0, 150.0, "hourglass"),
        ("🎂", 60, 185.0, "cake"),
        ("🦴", 0, 175.0, "bone"),
    ]

    def __init__(self, parent, growth: PetGrowth, species: str, on_finish, win=None) -> None:
        super().__init__(parent)
        self.growth = growth
        self.species = species
        self.on_finish = on_finish
        self.win = win
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.pet = TypingPet(None)
        self.pet.bare = True
        self.pet.centered = True
        self.pet.visitor = True
        self.pet.growth = growth
        self.pet.set_species(species)
        self.pet.resize(TypingPet.W, TypingPet.H)

        self.diff = "normal"
        self.daily_mode = False
        self._rng = random.Random()
        self.px = self.W / 2.0
        self.target_x = self.px
        self.keys: set[int] = set()
        self.running = False
        self.paused = False
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.left_s = 25.0
        self.elapsed_s = 0.0
        self.magnet_s = 0.0
        self.fever_s = 0.0
        self.dash_cd = 0.0
        self.trails: list[dict] = []
        self.shield = False
        self.gold_rain = False
        self.drops: list[dict] = []
        self.pops: list[dict] = []
        self._spawn_cd = 0.0
        self._last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self._step)

    def start_game(self, diff: str | None = None, daily_mode: bool | None = None) -> None:
        if diff is not None and diff in SNACK_DIFF_CFG:
            self.diff = diff
        if daily_mode is not None:
            self.daily_mode = bool(daily_mode)
        self._rng = random.Random(daily_seed_int(f"snack:{self.diff}")) if self.daily_mode else random.Random()
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.left_s = 25.0
        self.elapsed_s = 0.0
        self.magnet_s = 0.0
        self.fever_s = 0.0
        self.dash_cd = 0.0
        self.trails.clear()
        self.shield = False
        self.gold_rain = False
        self.paused = False
        self.drops.clear()
        self.pops.clear()
        self.px = self.target_x = self.W / 2.0
        self.running = True
        self._last = time.monotonic()
        self.timer.start()
        self.setFocus()
        self.update()

    def pause_if_running(self) -> None:
        if self.running and not self.paused:
            self.paused = True
            self.update()

    def toggle_pause(self) -> None:
        if not self.running:
            return
        self.paused = not self.paused
        self._last = time.monotonic()
        play_game_sfx(self.win, "click", 0.6)
        self.update()

    def trigger_dash(self, toward_x: float | None = None) -> bool:
        """空格 / 右键：瞬间滑步冲刺，专抢另一头的黄金零食与续时沙漏！"""
        if not self.running or self.paused or self.dash_cd > 0:
            return False
        if toward_x is not None and abs(toward_x - self.px) > 12:
            d = 1.0 if toward_x > self.px else -1.0
        elif Qt.Key.Key_Left in self.keys or Qt.Key.Key_A in self.keys:
            d = -1.0
        elif Qt.Key.Key_Right in self.keys or Qt.Key.Key_D in self.keys:
            d = 1.0
        else:
            d = 1.0 if self.target_x >= self.px else -1.0
        old_x = self.px
        new_x = max(42.0, min(self.W - 42.0, self.px + d * 140.0))
        for frac in (0.0, 0.35, 0.7):
            self.trails.append({"x": old_x + (new_x - old_x) * frac, "life": 0.24 - frac * 0.06})
        self.px = self.target_x = new_x
        self.dash_cd = 0.85
        self.pet.pose3d.impulse(0.24)
        self.pops.append({"t": "💨 滑步!", "x": new_x, "y": self.H - 78, "life": 0.55, "col": "#74C0FC"})
        play_game_sfx(self.win, "dash", 0.75)
        self.update()
        return True

    def mouseMoveEvent(self, e) -> None:
        px, _py = stage_pos(self, e)
        self.target_x = max(42.0, min(self.W - 42.0, px))

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            px, _py = stage_pos(self, e)
            self.trigger_dash(px)

    def keyPressEvent(self, e) -> None:
        k = e.key()
        self.keys.add(k)
        if k == Qt.Key.Key_Space:
            self.trigger_dash()
        elif k == Qt.Key.Key_P:
            self.toggle_pause()

    def keyReleaseEvent(self, e) -> None:
        self.keys.discard(e.key())

    def _step(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.005, now - self._last))
        self._last = now
        if not self.running or self.paused:
            return
        dcfg = SNACK_DIFF_CFG[self.diff]
        self.left_s -= dt
        self.elapsed_s += dt
        self.magnet_s = max(0.0, self.magnet_s - dt)
        self.fever_s = max(0.0, self.fever_s - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        for tr in self.trails:
            tr["life"] -= dt
        self.trails = [tr for tr in self.trails if tr["life"] > 0]

        if self.left_s <= 8.0 and not self.gold_rain:
            self.gold_rain = True
            self.pops.append({"t": "✨ 黄金零食雨!", "x": self.W / 2.0, "y": self.H * 0.36, "life": 1.4, "col": "#FFD43B"})
            play_game_sfx(self.win, "boost", 0.75)
        if self.left_s <= 0:
            self.left_s = 0.0
            self.running = False
            self.timer.stop()
            play_game_sfx(self.win, "win", 0.75)
            self.update()
            self.on_finish(self.score)
            return

        if Qt.Key.Key_Left in self.keys or Qt.Key.Key_A in self.keys:
            self.target_x = max(42.0, self.target_x - 380 * dt)
        if Qt.Key.Key_Right in self.keys or Qt.Key.Key_D in self.keys:
            self.target_x = min(self.W - 42.0, self.target_x + 380 * dt)
        dx = self.target_x - self.px
        self.px += dx * min(1.0, dt * 16.0)
        self.pet.pose3d.yaw = max(-0.42, min(0.42, dx * 0.012))
        self.pet.pose3d.step(now, sleeping=False)

        self._spawn_cd -= dt
        if self._spawn_cd <= 0:
            late = self.elapsed_s >= 9.0
            bw = dcfg["bomb_w"] + (5 if late else 0)
            bone_w = dcfg["bone_w"] if late or self.diff != "normal" else 0
            if self.gold_rain:
                self._spawn_cd = self._rng.uniform(0.16, 0.28) * dcfg["spawn_mul"]
                weights = (14, 16, 22, 20, bw, 4, 4, 4, 8, bone_w)
            elif self.fever_s > 0:
                self._spawn_cd = self._rng.uniform(0.22, 0.38) * dcfg["spawn_mul"]
                weights = (26, 22, 18, 12, bw, 4, 4, 3, 3, bone_w)
            else:
                self._spawn_cd = self._rng.uniform(0.29, 0.50) * dcfg["spawn_mul"]
                weights = (30, 22, 16, 9, bw, 4, 4, 3, 2, bone_w)
            emo, pts, spd, kind = self._rng.choices(self.ITEMS, weights=weights)[0]
            ramp = 1.0 + min(0.45, self.elapsed_s * 0.018)
            spd_mul = dcfg["spd_mul"] * ramp * (1.15 if self.gold_rain else 1.0)
            # 高分黄金零食在高难/中后期飞速斜落
            vx = 0.0
            if kind in ("star", "cake") and (self.diff != "normal" or late):
                vx = self._rng.choice((-1.0, 1.0)) * self._rng.uniform(75.0, 135.0)
            self.drops.append({"e": emo, "pts": pts, "v": spd * spd_mul * self._rng.uniform(0.9, 1.15),
                               "vx": vx, "kind": kind, "bomb": kind in ("bomb", "bone"),
                               "x": self._rng.uniform(32, self.W - 32), "y": -16.0})

        kept = []
        catch_y = self.H - 54
        for it in self.drops:
            it["y"] += it["v"] * dt
            if it.get("vx"):
                it["x"] += it["vx"] * dt
                if it["x"] < 24 or it["x"] > self.W - 24:
                    it["vx"] = -it["vx"]
                    it["x"] = max(24.0, min(self.W - 24.0, it["x"]))
            if self.magnet_s > 0 and not it["bomb"] and it["y"] > 40:
                mx = self.px - it["x"]
                my = catch_y - it["y"]
                dist = math.hypot(mx, my)
                if 1.0 < dist < 185.0:
                    it["x"] += (mx / dist) * 290 * dt
                    it["y"] += (my / dist) * 155 * dt
            if abs(it["x"] - self.px) < 40 and catch_y - 24 <= it["y"] <= catch_y + 22:
                kind = it["kind"]
                if kind == "bomb":
                    if self.shield:
                        self.shield = False
                        self.pops.append({"t": "🛡️ 格挡!", "x": it["x"], "y": it["y"], "life": 1.0, "col": "#339AF0"})
                        self.pet.pose3d.impulse(0.18)
                        play_game_sfx(self.win, "shield", 0.7)
                    else:
                        self.score = max(0, self.score + it["pts"])
                        self.combo = 0
                        self.fever_s = 0.0
                        self.pops.append({"t": "💥 -15", "x": it["x"], "y": it["y"], "life": 0.9, "col": "#FF6B6B"})
                        self.pet.pose3d.impulse(-0.22)
                        play_game_sfx(self.win, "hurt", 0.75)
                elif kind == "bone":
                    if self.shield:
                        self.shield = False
                        self.pops.append({"t": "🛡️ 挡臭鱼骨!", "x": it["x"], "y": it["y"], "life": 1.0, "col": "#339AF0"})
                        play_game_sfx(self.win, "shield", 0.7)
                    else:
                        self.left_s = max(0.5, self.left_s - 3.0)
                        self.combo = 0
                        self.fever_s = 0.0
                        self.pops.append({"t": "🦴 -3.0s 断连击!", "x": it["x"], "y": it["y"], "life": 1.05, "col": "#ADB5BD"})
                        self.pet.pose3d.impulse(-0.24)
                        play_game_sfx(self.win, "hurt", 0.8)
                elif kind == "magnet":
                    self.magnet_s = 5.5
                    self.pops.append({"t": "🧲 磁铁吸附!", "x": it["x"], "y": it["y"], "life": 1.1, "col": "#FF6B8A"})
                    self.pet.pose3d.impulse(0.24)
                    play_game_sfx(self.win, "coin", 0.75)
                elif kind == "shield":
                    self.shield = True
                    self.pops.append({"t": "🛡️ 护盾!", "x": it["x"], "y": it["y"], "life": 1.1, "col": "#339AF0"})
                    self.pet.pose3d.impulse(0.24)
                    play_game_sfx(self.win, "shield", 0.75)
                elif kind == "hourglass":
                    self.left_s = min(35.0, self.left_s + 4.0)
                    self.pops.append({"t": "⏳ +4.0s!", "x": it["x"], "y": it["y"], "life": 1.15, "col": "#20C997"})
                    self.pet.pose3d.impulse(0.24)
                    play_game_sfx(self.win, "coin", 0.8)
                elif kind == "cake":
                    self.combo += 1
                    self.max_combo = max(self.max_combo, self.combo)
                    self.fever_s = max(self.fever_s, 6.0)
                    bonus = int(120 * dcfg["mul"])
                    self.score += bonus
                    self.pops.append({"t": f"🌈 +{bonus} FEVER!", "x": it["x"], "y": it["y"], "life": 1.25, "col": "#FF6B8A"})
                    self.pet.pose3d.impulse(0.30)
                    play_game_sfx(self.win, "fever", 0.85)
                else:
                    self.combo += 1
                    self.max_combo = max(self.max_combo, self.combo)
                    if self.combo > 0 and self.combo % 15 == 0:
                        self.shield = True
                        self.pops.append({"t": "🫧 15连击泡泡盾!", "x": self.px, "y": catch_y - 36, "life": 1.3, "col": "#339AF0"})
                        play_game_sfx(self.win, "shield", 0.85)
                    if kind == "star" or (self.combo > 0 and self.combo % 8 == 0):
                        self.fever_s = max(self.fever_s, 5.0)
                    mult = 2 if (self.fever_s > 0 or self.gold_rain) else 1
                    if self.fever_s > 0 and self.gold_rain:
                        mult = 3
                    bonus = int((it["pts"] + (5 if self.combo >= 5 else 0)) * mult * dcfg["mul"])
                    self.score += bonus
                    col = "#FF922B" if mult >= 2 else "#FFD43B"
                    sfx = "coin" if kind == "star" else "pop"
                    self.pops.append({"t": f"+{bonus}" + (f" 🔥{mult}x" if mult > 1 else ""), "x": it["x"], "y": it["y"],
                                      "life": 0.9, "col": col})
                    self.pet.pose3d.impulse(0.22)
                    play_game_sfx(self.win, sfx, 0.65)
                continue
            if it["y"] < self.H + 20:
                kept.append(it)
        self.drops = kept
        for pop in self.pops:
            pop["y"] -= 34 * dt
            pop["life"] -= dt
        self.pops = [pop for pop in self.pops if pop["life"] > 0]
        self.update()

    def _paint_drop(self, p: QPainter, it: dict) -> None:
        """2.5D 黏土球面高光零食、炸弹、臭鱼骨与磁铁/护盾/沙漏/彩虹蛋糕道具。"""
        x, y, emo = it["x"], it["y"], it["e"]
        p.save()
        p.translate(x, y)
        p.setPen(Qt.PenStyle.NoPen)
        glow_col = (QColor(173, 181, 189, 85) if it["kind"] == "bone" else
                    QColor(255, 107, 107, 80) if it["bomb"] else
                    QColor(51, 154, 240, 85) if it["kind"] == "shield" else
                    QColor(240, 101, 149, 85) if it["kind"] in ("magnet", "cake") else
                    QColor(32, 201, 151, 90) if it["kind"] == "hourglass" else
                    QColor(255, 224, 102, 85))
        p.setBrush(glow_col)
        p.drawEllipse(QPointF(0, 0), 19, 19)
        out = QPen(QColor("#4A3B32"), 1.5)
        p.setPen(out)
        if emo == "🐟":
            p.setBrush(clay_brush(-2, 0, 12, 8, QColor("#74C0FC")))
            p.drawEllipse(QPointF(-2, 0), 10.5, 6.2)
            p.drawPolygon([QPointF(6, 0), QPointF(13.5, -5.8), QPointF(13.5, 5.8)])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#1D1D1F"))
            p.drawEllipse(QPointF(-6, -1.5), 1.4, 1.4)
        elif emo == "🦴":
            p.setPen(QPen(QColor("#495057"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(-9, 0), QPointF(10, 0))
            for bx in (-3, 1, 5):
                p.drawLine(QPointF(bx, -5), QPointF(bx, 5))
            p.setBrush(QColor("#DEE2E6"))
            p.drawPolygon([QPointF(-12, 0), QPointF(-6, -5), QPointF(-6, 5)])
            p.drawPolygon([QPointF(10, 0), QPointF(14, -4), QPointF(14, 4)])
        elif emo == "🍙":
            p.setBrush(clay_brush(0, 0, 11, 10, QColor("#FFFFFF")))
            p.drawRoundedRect(QRectF(-10, -9, 20, 18), 8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#2B2D42"))
            p.drawRoundedRect(QRectF(-6, 1, 12, 8), 2, 2)
        elif emo == "🍓":
            p.setBrush(clay_brush(0, 3, 11, 7, QColor("#FFF0F6")))
            p.drawRoundedRect(QRectF(-10, -3, 20, 12), 4, 4)
            p.setBrush(clay_brush(0, -6, 7, 6.5, QColor("#FF6B8A")))
            p.drawEllipse(QPointF(0, -6), 6.8, 6.2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#51CF66"))
            p.drawEllipse(QPointF(0, -11.5), 4.5, 2.2)
        elif emo == "⭐":
            p.setBrush(clay_brush(0, 0, 12, 12, QColor("#FFD43B")))
            pts = []
            for i in range(10):
                a = math.radians(-90 + i * 36)
                r = 12.5 if i % 2 == 0 else 5.6
                pts.append(QPointF(math.cos(a) * r, math.sin(a) * r))
            p.drawPolygon(pts)
        elif emo == "🧲":
            p.setPen(QPen(QColor("#FF6B8A"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-8, -8, 16, 16), 0, 180 * 16)
            p.drawLine(QPointF(-8, 0), QPointF(-8, 7))
            p.drawLine(QPointF(8, 0), QPointF(8, 7))
            p.setPen(QPen(QColor("#CED4DA"), 4.2))
            p.drawLine(QPointF(-8, 5), QPointF(-8, 8))
            p.drawLine(QPointF(8, 5), QPointF(8, 8))
        elif emo == "🛡️":
            p.setPen(QPen(QColor("#E7F5FF"), 1.6))
            p.setBrush(clay_brush(0, 0, 11, 12, QColor("#339AF0")))
            p.drawPolygon([QPointF(0, -11), QPointF(10, -6), QPointF(8, 5), QPointF(0, 11), QPointF(-8, 5), QPointF(-10, -6)])
        elif emo == "⏳":
            p.setBrush(clay_brush(0, 0, 9, 11, QColor("#63E6BE")))
            p.drawPolygon([QPointF(-8, -10), QPointF(8, -10), QPointF(0, 0)])
            p.setBrush(clay_brush(0, 4, 9, 8, QColor("#FFD43B")))
            p.drawPolygon([QPointF(0, 0), QPointF(8, 10), QPointF(-8, 10)])
            p.setPen(QPen(QColor("#4A3B32"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(-9, -10), QPointF(9, -10))
            p.drawLine(QPointF(-9, 10), QPointF(9, 10))
        elif emo == "🎂":
            for dy, col in ((4, "#74C0FC"), (0, "#FFD43B"), (-4, "#FF8787")):
                p.setBrush(QColor(col))
                p.drawRoundedRect(QRectF(-11, dy - 2, 22, 6), 3, 3)
            p.setBrush(QColor("#FFF9DB"))
            p.drawRoundedRect(QRectF(-11, -7, 22, 4.5), 2.5, 2.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FF922B"))
            p.drawEllipse(QPointF(0, -11), 2.6, 3.6)
        else:
            p.setBrush(clay_brush(0, 2, 11, 11, QColor("#343A40")))
            p.drawEllipse(QPointF(0, 2), 10.5, 10.5)
            p.setPen(QPen(QColor("#ADB5BD"), 2.0))
            p.drawLine(QPointF(4, -7), QPointF(9, -13))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FF6B6B"))
            p.drawEllipse(QPointF(10, -14), 3.8, 3.8)
            p.setBrush(QColor("#FFD43B"))
            p.drawEllipse(QPointF(10, -14), 1.9, 1.9)
        p.restore()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        begin_scaled_paint(self, p)
        bg = QLinearGradient(0, 0, 0, self.H)
        if self.gold_rain:
            bg.setColorAt(0, QColor("#362618") if is_dark() else QColor("#FFF3BF"))
            bg.setColorAt(1, QColor("#2B1B2E") if is_dark() else QColor("#FFE8CC"))
        elif is_dark():
            bg.setColorAt(0, QColor("#1B1D30"))
            bg.setColorAt(1, QColor("#26223D"))
        else:
            bg.setColorAt(0, QColor("#E7F5FF"))
            bg.setColorAt(1, QColor("#FFF0F6"))
        p.setPen(QPen(QColor("#FFD43B"), 3.0) if (self.fever_s > 0 or self.gold_rain) else Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(1.5, 1.5, self.W - 3, self.H - 3), 16, 16)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 32) if is_dark() else QColor(255, 255, 255, 175))
        p.drawRoundedRect(QRectF(8, self.H - 38, self.W - 16, 30), 12, 12)
        p.setBrush(QColor(0, 0, 0, 50 if is_dark() else 36))
        p.drawEllipse(QPointF(self.px, self.H - 22), 34, 8)

        # 滑步残影
        for tr in self.trails:
            p.save()
            p.setOpacity(max(0.0, min(0.45, tr["life"] * 2.0)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#74C0FC"))
            p.drawEllipse(QPointF(tr["x"], self.H - 46), 28, 22)
            p.restore()

        for it in self.drops:
            self._paint_drop(p, it)

        p.save()
        p.translate(self.px - TypingPet.W / 2, self.H - TypingPet.EDGE - 22)
        self.pet._paint_pet(p, time.monotonic(), "happy" if (self.combo >= 3 or self.fever_s > 0) else "idle")
        p.restore()
        if self.shield:
            p.setPen(QPen(QColor(51, 154, 240, 210), 2.2))
            p.setBrush(QColor(116, 192, 252, 42))
            p.drawEllipse(QPointF(self.px, self.H - 46), 44, 34)
        if self.magnet_s > 0:
            p.setPen(QPen(QColor(255, 107, 138, 170), 1.8, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(self.px, self.H - 46), 54, 42)

        pf = QFont(self.font())
        pf.setPointSizeF(11)
        pf.setBold(True)
        p.setFont(pf)
        for pop in self.pops:
            c = QColor(pop["col"])
            c.setAlphaF(max(0.0, min(1.0, pop["life"])))
            p.setPen(c)
            p.drawText(QRectF(pop["x"] - 72, pop["y"] - 12, 144, 24), pop["t"],
                       QTextOption(Qt.AlignmentFlag.AlignCenter))

        hud_f = QFont(self.font())
        hud_f.setPointSizeF(10.0)
        hud_f.setBold(True)
        p.setFont(hud_f)
        p.setPen(QColor("#FFFFFF" if is_dark() else "#1D1D1F"))
        tags = ""
        if self.gold_rain:
            tags += " ✨黄金雨"
        if self.fever_s > 0:
            tags += f" 🔥{self.fever_s:0.1f}s"
        if self.magnet_s > 0:
            tags += f" 🧲{self.magnet_s:0.1f}s"
        if self.shield:
            tags += " 🛡️"
        dash_txt = " 💨就绪" if self.dash_cd <= 0 else f" 💨{self.dash_cd:0.1f}s"
        p.drawText(QRectF(12, 10, 365, 24), f"得分:{self.score} 连击:×{self.combo}{dash_txt}{tags}")
        p.drawText(QRectF(self.W - 102, 10, 88, 24), f"⏱ {self.left_s:0.1f}s",
                   QTextOption(Qt.AlignmentFlag.AlignRight))

        if self.paused:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(14, 18, 30, 160))
            p.drawRoundedRect(QRectF(0, 0, self.W, self.H), 16, 16)
            p.setPen(QColor("#FFFFFF"))
            pf.setPointSizeF(16)
            p.setFont(pf)
            p.drawText(QRectF(0, self.H * 0.42, self.W, 34), "⏸ 已暂停 · 按 P 或点继续", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class SnackCatchDialog(Dialog):
    """宠物轻互动小游戏 2.0:空格/右键滑步冲刺 + 15连击护盾 + 3档难度与每日同种!"""

    def __init__(self, win) -> None:
        super().__init__(win, "接零食大作战 2.0")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("🐟 接零食大作战 2.0", "dialogTitle"))
        head.addStretch(1)
        self.mute_btn = make_game_mute_btn(win, self)
        head.addWidget(self.mute_btn)
        lay.addLayout(head)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        diff_lay, self.diff_btns = make_diff_buttons(self, self._switch_diff, "normal")
        mode_row.addLayout(diff_lay)
        self.daily_btn = make_daily_btn(self, self._toggle_daily, False)
        mode_row.addWidget(self.daily_btn)
        mode_row.addStretch(1)
        lay.addLayout(mode_row)

        self.sub = label(
            f"空格/右键「瞬间滑步冲刺」！连满 15 个自动送泡泡盾，躲开 💣 和扣时 🦴臭鱼骨！最高:{self.g.snack_best} 分",
            "hint", center=True, wrap=True,
        )
        lay.addWidget(self.sub)

        self.stage = _SnackStage(self, self.g, win.fun.get("pet") or "cat", self._on_finish, win=win)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        row = QHBoxLayout()
        self.start_btn = button("开始游戏", "primary", self._start)
        row.addWidget(self.start_btn)
        self.pause_btn = button("⏸ 暂停", "", self._toggle_pause)
        row.addWidget(self.pause_btn)
        self.share_btn = button("📤 晒战绩", "", self._share)
        row.addWidget(self.share_btn)
        row.addStretch(1)
        row.addWidget(button("关闭", "", self.accept))
        lay.addLayout(row)
        self._arcade_tools = install_arcade_window_tools(self, self.stage, win, head)

    def boss_pause(self) -> None:
        self.stage.pause_if_running()
        self.pause_btn.setText("▶️ 继续" if self.stage.paused else "⏸ 暂停")

    def _toggle_pause(self) -> None:
        self.stage.toggle_pause()
        self.pause_btn.setText("▶️ 继续" if self.stage.paused else "⏸ 暂停")

    def _switch_diff(self, diff: str) -> None:
        self.stage.diff = diff
        if self.stage.running:
            self._start()

    def _toggle_daily(self, on: bool) -> None:
        self.stage.daily_mode = on
        if self.stage.running:
            self._start()

    def closeEvent(self, e) -> None:
        self.stage.running = False
        self.stage.timer.stop()
        super().closeEvent(e)

    def reject(self) -> None:
        self.stage.running = False
        self.stage.timer.stop()
        super().reject()

    def accept(self) -> None:
        self.stage.running = False
        self.stage.timer.stop()
        super().accept()

    def _start(self) -> None:
        self.start_btn.setEnabled(False)
        self.start_btn.setText("进行中…")
        self.pause_btn.setText("⏸ 暂停")
        self.stage.start_game(diff=self.stage.diff, daily_mode=self.stage.daily_mode)

    def _share(self) -> None:
        sc = max(self.stage.score, self.g.snack_best)
        d_tag = DIFF_BY_ID[self.stage.diff][1]
        daily_tag = " · 每日同种" if self.stage.daily_mode else ""
        detail = f"{d_tag}{daily_tag} · 连击×{self.stage.max_combo}" if self.stage.max_combo > 0 else f"{d_tag}{daily_tag}"
        if hasattr(self.win, "share_game_score") and self.win.share_game_score("snack", sc, detail):
            self.sub.setText("📤 战绩挑战卡已发送到当前聊天，看看谁手速更快！")

    def _on_finish(self, score: int) -> None:
        mul = SNACK_DIFF_CFG[self.stage.diff]["mul"]
        gain, ups = self.g.record_snack_score(score, diff_mul=mul)
        first = self.g.claim_daily_game_bonus()
        acc = self.g.unlock_arcade_acc("cloud_wings") if score >= 600 else ""
        extra = " · 🌟今日首胜+30积分!" if first else ""
        if acc:
            extra += f" · 🎁解锁限定装扮「🪽{acc}」!"
        self.sub.setText(f"本局得分 {score} 分（{DIFF_BY_ID[self.stage.diff][3]}）! +{gain} 经验、心情 +15，最高:{self.g.snack_best} 分{extra}")
        self.start_btn.setEnabled(True)
        self.start_btn.setText("再来一局")
        if ups and hasattr(self.win, "_pet_level_up"):
            self.win._pet_level_up()
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()
        if hasattr(self.win, "pet"):
            self.win.pet.celebrate()
            self.win.pet.say(f"接了 {score} 分零食,超满足~", 2.8)


def _lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


# 4.2 升级版《☁️ 云端跳跳乐 3.0》已解耦至 miyu/cloud_core.py + miyu/cloud/，此处保持向后兼容导出
from .cloud.cloud_view import CloudJumpDialog, _CloudJumpStage  # noqa: E402, F401
