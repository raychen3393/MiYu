"""
《🥕 萌宠保卫战 3.0》交互弹窗集合：
  · BranchChoiceDialog   : 炮塔升至 Lv.3 时的二选一分支进化窗口（选定后不可更改）
  · SynergyCodexDialog   : 8 组相邻羁绊图鉴（显示已点亮 / 未激活状态与详细效果）
  · RoguelikeCardDialog  : 无尽模式每 5 波弹出的 3 选 1 强化卡弹窗
  · MonsterCodexDialog   : 7 种捣蛋怪图鉴（含 W30+ 双属性组合精英与克制建议）
  · TDAchievementsDialog : 10 项保卫战成就与 3 款里程碑装扮进度弹窗
  · TDReplayDialog       : 确定性回放播放器（1× / 2× / 4× 倍速、暂停、重播、进度条）
  · TDLeaderboardDialog  : 局域网 3.0 多榜（每日挑战 / 每周周赛 / 无尽模式）+ 按需验分 + 一键观看回放
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..arcade_common.replay import ReplayData, ReplayPlayer, verify_replay
from ..dialogs import Dialog
from ..sound import play_game_sfx
from ..ui import button, label
from . import td_config as CFG
from .td_sim import make_td_sim


class BranchChoiceDialog(Dialog):
    """炮塔第 3 级分支进化二选一弹窗。"""

    def __init__(self, parent, tid: str, cost: int) -> None:
        spec = CFG.TD_TOWER_BY_ID[tid]
        super().__init__(parent, f"{spec['name']} · 3 级分支进化")
        self.choice: str | None = None
        self.setFixedWidth(500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        lay.addWidget(label(f"{spec['ico']} {spec['name']} Lv.3 进化分支（💰{cost}）", "dialogTitle", center=True))
        lay.addWidget(label("二选一进化方向，选定后本座炮塔不可更改：", "hint", center=True))

        row = QHBoxLayout()
        row.setSpacing(10)
        for key in ("a", "b"):
            br = spec["branches"][key]
            card = QFrame(self)
            card.setObjectName("plainCard")
            card.setStyleSheet(
                f"QFrame#plainCard {{ border: 2px solid {br['col']}; border-radius: 12px; padding: 6px; }}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(6)
            cl.addWidget(label(f"{br['ico']} {br['name']}", "section", center=True))
            desc = label(br["desc"], "hint", wrap=True, center=True)
            desc.setMinimumHeight(56)
            cl.addWidget(desc)
            parts = []
            if "rng" in br:
                parts.append(f"射程 {br['rng']}")
            if "dmg" in br:
                parts.append(f"伤害 {br['dmg']}")
            if "cd" in br:
                parts.append(f"间隔 {br['cd']}s")
            if "wave_gold" in br:
                parts.append(f"产金 +{br['wave_gold']}/波")
            if "aura_speed" in br:
                parts.append(f"光环 +{int(br['aura_speed']*100)}%攻速")
            if "dot_dps" in br:
                parts.append(f"腐蚀 {int(br['dot_dps'])}/s · {br.get('charges', 20)}次")
            if parts:
                cl.addWidget(label(" · ".join(parts[:3]), "faint", center=True, wrap=True))
            cl.addStretch(1)
            pick_btn = QPushButton(f"进化为 {br['name']}", card)
            pick_btn.setObjectName("primary")
            pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pick_btn.setFixedHeight(34)
            pick_btn.clicked.connect(lambda _=False, k=key: self._pick(k))
            cl.addWidget(pick_btn)
            row.addWidget(card, 1)
        lay.addLayout(row)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("再想想", "", self.reject, 88))
        lay.addLayout(foot)

    def _pick(self, key: str) -> None:
        self.choice = key
        self.accept()


class SynergyCodexDialog(Dialog):
    """《萌宠保卫战 3.0》8 组相邻羁绊图鉴。"""

    def __init__(self, parent, unlocked: set[str] | list[str]) -> None:
        super().__init__(parent, "炮塔羁绊图鉴")
        self.unlocked = set(unlocked or ())
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        got = sum(1 for s in CFG.TD_SYNERGIES if s["id"] in self.unlocked)
        lay.addWidget(label(f"✨ 炮塔羁绊图鉴  ·  已点亮 {got} / {len(CFG.TD_SYNERGIES)}", "dialogTitle"))
        lay.addWidget(
            label("相邻 8 格内的配对炮塔自动激活羁绊；每座炮塔恰好拥有 2 组羁绊，最多同时生效 2 个。点亮全部 8 组解锁「✨羁绊星环」！", "hint", wrap=True)
        )

        box = QWidget(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setSpacing(8)
        for idx, syn in enumerate(CFG.TD_SYNERGIES):
            lit = syn["id"] in self.unlocked
            t1 = CFG.TD_TOWER_BY_ID[syn["pair"][0]]
            t2 = CFG.TD_TOWER_BY_ID[syn["pair"][1]]
            card = QFrame(box)
            card.setObjectName("plainCard")
            border = syn["col"] if lit else "#868E96"
            card.setStyleSheet(
                f"QFrame#plainCard {{ border: 1.5px solid {border}; border-radius: 10px; }}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(4)
            badge = "✅ 已点亮" if lit else "🔒 未激活"
            cl.addWidget(label(f"{syn['ico']} {syn['name']}  ({badge})", "section"))
            cl.addWidget(label(f"组合：{t1['ico']} {t1['name']}  +  {t2['ico']} {t2['name']}", "faint"))
            cl.addWidget(label(syn["desc"], "hint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)

        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(box)
        area.setFixedHeight(350)
        lay.addWidget(area)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 84))
        lay.addLayout(foot)


class RoguelikeCardDialog(Dialog):
    """无尽模式每 5 波弹出的 3 选 1 强化卡弹窗。"""

    def __init__(self, parent, card_ids: list[str], owned_counts: dict[str, int] | None = None, wave: int = 5) -> None:
        super().__init__(parent, f"无尽第 {wave} 波 · 强化卡 3 选 1")
        self.cards = [cid for cid in card_ids if cid in CFG.TD_CARD_BY_ID]
        self.choice: str = self.cards[0] if self.cards else ""
        counts = owned_counts or {}
        self.setFixedWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        lay.addWidget(label(f"🃏 无尽第 {wave} 波通关奖励 · 选择 1 张强化卡", "dialogTitle", center=True))
        lay.addWidget(label("强化效果将持续整局无尽模式（同卡可叠加，计入确定性回放）：", "hint", center=True))

        row = QHBoxLayout()
        row.setSpacing(10)
        for cid in self.cards:
            c = CFG.TD_CARD_BY_ID[cid]
            have = int(counts.get(cid, 0))
            card = QFrame(self)
            card.setObjectName("plainCard")
            card.setStyleSheet(
                f"QFrame#plainCard {{ border: 2px solid {c['col']}; border-radius: 12px; padding: 6px; }}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)
            cl.addWidget(label(f"[{c['cat']}]" + (f" · 已持 ×{have}" if have else ""), "faint", center=True))
            cl.addWidget(label(f"{c['ico']} {c['name']}", "section", center=True))
            desc = label(c["desc"], "hint", wrap=True, center=True)
            desc.setMinimumHeight(56)
            cl.addWidget(desc)
            cl.addStretch(1)
            btn = QPushButton(f"选择 {c['name']}", card)
            btn.setObjectName("primary")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(34)
            btn.clicked.connect(lambda _=False, k=cid: self._pick(k))
            cl.addWidget(btn)
            row.addWidget(card, 1)
        lay.addLayout(row)

    def _pick(self, cid: str) -> None:
        self.choice = cid
        self.accept()


class MonsterCodexDialog(Dialog):
    """《萌宠保卫战 3.0》捣蛋怪图鉴（含 W30+ 双属性组合精英与克制指南）。"""

    def __init__(self, parent, seen: set[str] | list[str]) -> None:
        super().__init__(parent, "捣蛋怪图鉴")
        self.seen = set(seen or ())
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        got = sum(1 for m in CFG.TD_MONSTERS if m["id"] in self.seen)
        lay.addWidget(label(f"👾 捣蛋怪图鉴  ·  已收录 {got} / {len(CFG.TD_MONSTERS)}", "dialogTitle"))
        lay.addWidget(label("第 30 波无尽后将出现双属性组合精英怪（护盾幽灵 / 寒甲巨龟），提前搭配好破盾与侦测防线！", "hint", wrap=True))

        box = QWidget(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setSpacing(8)
        for idx, m in enumerate(CFG.TD_MONSTERS):
            lit = m["id"] in self.seen
            card = QFrame(box)
            card.setObjectName("plainCard")
            border = m["col"] if lit else "#868E96"
            card.setStyleSheet(f"QFrame#plainCard {{ border: 1.5px solid {border}; border-radius: 10px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(4)
            st_txt = "✅ 已收录" if lit else "🔒 未遭遇"
            cl.addWidget(label(f"{m['ico']} {m['name']}  ·  [{m['tier']}] ({st_txt})", "section"))
            cl.addWidget(label(f"特性：{m['trait']}", "hint", wrap=True))
            cl.addWidget(label(f"克制：{m['counter']}", "faint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)

        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(box)
        area.setFixedHeight(350)
        lay.addWidget(area)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 84))
        lay.addLayout(foot)


class TDAchievementsDialog(Dialog):
    """《萌宠保卫战 3.0》10 项成就与 3 款纯外观里程碑装扮展示。"""

    def __init__(self, parent, growth) -> None:
        super().__init__(parent, "保卫战成就与里程碑装扮")
        self.g = growth
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        done_set = set(getattr(growth, "td_achievements", set()) or ())
        got = sum(1 for a in CFG.TD_ACHIEVEMENTS if a["id"] in done_set)
        lay.addWidget(label(f"🏅 保卫战成就  ·  已达成 {got} / {len(CFG.TD_ACHIEVEMENTS)}", "dialogTitle"))

        # 3 款里程碑纯外观装扮条
        acc_card = QFrame(self)
        acc_card.setObjectName("plainCard")
        al = QVBoxLayout(acc_card)
        al.setContentsMargins(12, 8, 12, 8)
        al.setSpacing(3)
        al.addWidget(label("🎁 保卫战 3.0 里程碑限定装扮（纯外观，零数值加成，公平竞技）", "section"))
        milestones = (
            ("td_crown", "👑 守卫金冠", "无尽 50 波"),
            ("syn_halo", "✨ 羁绊星环", "点亮全部 8 组羁绊"),
            ("owl_goggles", "🦉 哨兵夜视镜", "噩梦通关 或 3次每日/每周挑战"),
        )
        parts = []
        for aid, name, cond in milestones:
            ok = growth.is_unlocked(aid) if hasattr(growth, "is_unlocked") else False
            parts.append(f"{'✅' if ok else '🔒'} {name}（{cond}）")
        al.addWidget(label("  ·  ".join(parts), "hint", wrap=True))
        lay.addWidget(acc_card)

        box = QWidget(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setSpacing(8)
        for idx, ach in enumerate(CFG.TD_ACHIEVEMENTS):
            ok = ach["id"] in done_set
            card = QFrame(box)
            card.setObjectName("plainCard")
            border = "#51CF66" if ok else "#868E96"
            card.setStyleSheet(f"QFrame#plainCard {{ border: 1.5px solid {border}; border-radius: 10px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(3)
            cl.addWidget(label(f"{ach['ico']} {ach['name']}  ({'✅ 已达成' if ok else '○ 未达成'})", "section"))
            cl.addWidget(label(ach["desc"], "hint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)

        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(box)
        area.setFixedHeight(300)
        lay.addWidget(area)

        foot = QHBoxLayout()
        ch_n = int(getattr(growth, "td_challenges_done", 0) or 0)
        foot.addWidget(label(f"累计完成每日/每周挑战：{ch_n} 次", "faint"))
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 84))
        lay.addLayout(foot)


class TDReplayDialog(Dialog):
    """《萌宠保卫战 3.0》确定性回放播放器（支持 1× / 2× / 4× 倍速与暂停）。"""

    def __init__(self, parent, replay: ReplayData, *, title_note: str = "", win=None) -> None:
        super().__init__(parent, "保卫战 3.0 · 确定性回放")
        from .td_view import _TDStage  # 延迟导入避免循环依赖

        self.win = win
        self.replay = replay
        self.speed_mul = 2
        self.paused = False
        self._last_t = time.monotonic()

        self.setFixedWidth(_TDStage.W + 36)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label(f"🎬 确定性回放  {title_note}".strip(), "dialogTitle"))
        head.addStretch(1)
        self.verify_lab = label("🔍 待核验", "faint")
        head.addWidget(self.verify_lab)
        lay.addLayout(head)

        g = getattr(win, "pet_growth", None)
        sp = (getattr(win, "fun", None) or {}).get("pet", "cat")
        self.stage = _TDStage(self, g, sp, win=win, replay_mode=True)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self.play_btn = button("⏸ 暂停", "primary", self._toggle_pause, 84)
        self.spd_btn = button("⏩ 2×", "", self._cycle_speed, 72)
        self.restart_btn = button("🔄 重播", "", self._restart, 76)
        self.verify_btn = button("✅ 立即验分", "", self._run_verify, 96)
        self.stat_lab = label("", "faint")
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(self.spd_btn)
        ctrl.addWidget(self.restart_btn)
        ctrl.addWidget(self.verify_btn)
        ctrl.addSpacing(8)
        ctrl.addWidget(self.stat_lab, 1)
        ctrl.addWidget(button("关闭", "", self.accept, 72))
        lay.addLayout(ctrl)

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._acc = 0.0
        self._restart()

    def _restart(self) -> None:
        sim = make_td_sim(self.replay.seed, dict(self.replay.cfg))
        self.player = ReplayPlayer(sim, self.replay)
        self.stage.attach_sim(sim)
        self.paused = False
        self._acc = 0.0
        self._last_t = time.monotonic()
        self.play_btn.setText("⏸ 暂停")
        self._sync_status()
        self._timer.start()

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.play_btn.setText("▶ 继续" if self.paused else "⏸ 暂停")
        if self.paused:
            self._timer.stop()
        else:
            self._last_t = time.monotonic()
            self._timer.start()

    def _cycle_speed(self) -> None:
        self.speed_mul = {1: 2, 2: 4, 4: 1}[self.speed_mul]
        self.spd_btn.setText(f"⏩ {self.speed_mul}×")
        self.stage.speed_mul = self.speed_mul

    def _run_verify(self) -> None:
        res = verify_replay(make_td_sim, self.replay)
        if res.get("verified"):
            self.verify_lab.setText(f"✅ 验分一致 ({res['replayed_score']:,})")
        else:
            self.verify_lab.setText(f"⚠️ 校验异常 ({res.get('reason')})")

    def _sync_status(self) -> None:
        self.bar.setValue(int(self.player.progress * 1000))
        sim = self.player.sim
        self.stat_lab.setText(
            f"帧 {sim.tick}/{self.replay.ticks} · 波次 {sim.wave} · 分数 {sim.score:,}"
            + (" · 回放结束" if self.player.done else "")
        )

    def _tick(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.05, max(0.004, now - self._last_t))
        self._last_t = now
        if self.paused or self.player.done:
            self._timer.stop()
            self._sync_status()
            return
        self._acc += raw_dt * self.speed_mul
        step_dt = 1.0 / CFG.TICK_RATE
        n = 0
        while self._acc >= step_dt and n < 12 and not self.player.done:
            self.player.step_one_tick()
            self._acc -= step_dt
            n += 1
        self.stage.step_replay_fx(raw_dt)
        self._sync_status()
        if self.player.done:
            self._timer.stop()

    def closeEvent(self, e) -> None:
        self._timer.stop()
        super().closeEvent(e)

    def accept(self) -> None:
        self._timer.stop()
        super().accept()

    def reject(self) -> None:
        self._timer.stop()
        super().reject()


class TDLeaderboardDialog(Dialog):
    """《萌宠保卫战 3.0》局域网多榜（每日挑战 / 每周周赛 / 无尽模式）+ 确定性验分 + 回放入口。"""

    def __init__(self, parent, win, *, custom_map: dict | None = None) -> None:
        super().__init__(parent, "萌宠保卫战 3.0 · 局域网排行榜")
        self.win = win
        self.daily = CFG.daily_td_challenge()
        self.weekly = CFG.weekly_td_challenge()
        self.board_specs = [
            ("daily", f"📅 每日挑战 ({self.daily['period']})", self.daily["board_key"], self._challenge_desc(self.daily)),
            ("weekly", f"🏆 每周周赛 ({self.weekly['period']})", self.weekly["board_key"], self._challenge_desc(self.weekly)),
            ("endless", "♾ 无尽模式", "endless", "无尽生存冲榜 · 每 5 波 3 选 1 强化卡，W30+ 组合精英！"),
        ]
        default_tab = 0
        if isinstance(custom_map, dict):
            ok_cm, _err, norm = CFG.validate_custom_map(custom_map)
            if ok_cm and norm is not None:
                self.board_specs.append((
                    "custom",
                    f"🗺️ {norm['name'][:8]}",
                    norm["id"],
                    f"自制图「{norm['name']}」独立排行榜 · 路径 {norm['path_len']} 格 · 障碍/宝箱 {len(norm['obstacles'])} 个",
                ))
                default_tab = len(self.board_specs) - 1
        self.setFixedWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label("📊 保卫战 3.0 · 局域网验分榜", "dialogTitle"))
        head.addStretch(1)
        head.addWidget(button("🔄 同步好友", "", self._sync_peers, 92))
        head.addWidget(button("🔍 立即验分", "primary", self._verify_current, 92))
        lay.addLayout(head)

        self.tabs = QTabWidget(self)
        self._tab_hosts: dict[str, QVBoxLayout] = {}
        for key, title, _bkey, desc in self.board_specs:
            page = QWidget(self)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(8, 8, 8, 8)
            pl.setSpacing(8)
            pl.addWidget(label(desc, "hint", wrap=True))

            inner = QWidget(page)
            il = QVBoxLayout(inner)
            il.setContentsMargins(2, 2, 4, 2)
            il.setSpacing(6)
            area = QScrollArea(page)
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(inner)
            area.setFixedHeight(310)
            pl.addWidget(area)
            self._tab_hosts[key] = il
            self.tabs.addTab(page, title)
        self.tabs.currentChanged.connect(lambda _idx: self._verify_and_render())
        if default_tab > 0:
            self.tabs.setCurrentIndex(default_tab)
        lay.addWidget(self.tabs)

        foot = QHBoxLayout()
        foot.addWidget(label("所有局域网成绩携带紧凑回放包，打开榜单自动按需复现校验并标注 ✅ 已验证。", "faint", wrap=True))
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 82))
        lay.addLayout(foot)

        self._verify_and_render()

    def _challenge_desc(self, ch: dict) -> str:
        mp = CFG.TD_MAPS[ch["map_idx"]]["name"]
        diff_lbl = {"normal": "🟢普通", "hard": "🟠困难", "nightmare": "🔴噩梦"}[ch["diff"]]
        muts = " · ".join(f"{m.ico}{m.name}({m.desc})" for m in ch["mutator_specs"])
        return f"地图：{mp}  |  难度：{diff_lbl}  |  词条：{muts}"

    def _current_spec(self):
        idx = max(0, min(len(self.board_specs) - 1, self.tabs.currentIndex()))
        return self.board_specs[idx]

    def _sync_peers(self) -> None:
        if hasattr(self.win, "request_arcade_sync"):
            self.win.request_arcade_sync()
        play_game_sfx(self.win, "click", 0.6)
        self._render_all()

    def _verify_current(self) -> None:
        _k, _t, bkey, _d = self._current_spec()
        if hasattr(self.win, "verify_arcade_board"):
            self.win.verify_arcade_board("td", bkey, make_td_sim, limit=10)
        self._render_all()

    def _verify_and_render(self) -> None:
        _k, _t, bkey, _d = self._current_spec()
        if hasattr(self.win, "verify_arcade_board"):
            self.win.verify_arcade_board("td", bkey, make_td_sim, limit=6)
        self._render_all()

    def _render_all(self) -> None:
        for key, _title, bkey, _desc in self.board_specs:
            host = self._tab_hosts[key]
            while host.count():
                item = host.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            rows = self.win.arcade_board_rows("td", bkey) if hasattr(self.win, "arcade_board_rows") else []
            if not rows:
                host.addWidget(label("暂无记录，快去挑战一局并冲上局域网榜首吧！", "hint", center=True))
                host.addStretch(1)
                continue
            for idx, row in enumerate(rows):
                card = QFrame(self)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 7, 10, 7)
                rl.setSpacing(8)
                rank_ico = {0: "🥇", 1: "🥈", 2: "🥉"}.get(idx, f"#{idx + 1}")
                v_badge = {"verified": "✅ 已验证", "failed": "⚠️ 异常"}.get(row.get("verified"), "⏳ 待验")
                rl.addWidget(label(f"{rank_ico} {row['nick']}", "section"))
                rl.addWidget(label(f"🏆 {int(row['score']):,}", "cardTitle"))
                rl.addWidget(label(row.get("detail") or "", "faint"), 1)
                rl.addWidget(label(v_badge, "faint"))
                blob = row.get("replay") or ""
                if blob:
                    btn = button("▶ 回放", "", lambda _=False, b=blob, r=row: self._watch_replay(b, r), 72)
                    rl.addWidget(btn)
                host.addWidget(card)
            host.addStretch(1)

    def _watch_replay(self, blob: str, row: dict) -> None:
        rep = ReplayData.decode_compact(blob)
        if rep is None:
            return
        note = f"· {row.get('nick', '')} ({int(row.get('score', 0)):,} 分)"
        TDReplayDialog(self, rep, title_note=note, win=self.win).exec()


class _MapEditorCanvas(QWidget):
    """12×7 网格保卫战地图编辑器交互画布：点击/拖拽相邻格铺设连通路径，放置障碍与宝箱。"""

    CELL = 44

    def __init__(self, parent, on_change) -> None:
        super().__init__(parent)
        self.on_change = on_change
        self.setFixedSize(CFG.COLS * self.CELL, CFG.ROWS * self.CELL)
        self.theme = "lawn"
        self.tool = "path"  # path | carrot | cookie | chest | erase
        self.path_cells: list[tuple[int, int]] = [(0, 3), (1, 3), (2, 3), (3, 3), (3, 2), (3, 1), (4, 1), (5, 1), (6, 1), (6, 2), (6, 3), (6, 4), (7, 4), (8, 4), (9, 4), (10, 4), (11, 4)]
        self.obstacles: dict[tuple[int, int], str] = {(1, 1): "carrot", (5, 3): "chest", (9, 2): "cookie"}
        self._dragging = False

    def clear_all(self) -> None:
        self.path_cells.clear()
        self.obstacles.clear()
        self.update()
        self.on_change()

    def load_norm_spec(self, norm: dict) -> None:
        self.theme = norm["theme"]
        wps = [(int(c), int(r)) for c, r in norm["waypoints"]]
        cells: list[tuple[int, int]] = [wps[0]]
        for i in range(len(wps) - 1):
            c0, r0 = wps[i]
            c1, r1 = wps[i + 1]
            dc = 0 if c0 == c1 else (1 if c1 > c0 else -1)
            dr = 0 if r0 == r1 else (1 if r1 > r0 else -1)
            c, r = c0, r0
            while (c, r) != (c1, r1):
                c += dc
                r += dr
                cells.append((c, r))
        self.path_cells = cells
        self.obstacles = {(int(c), int(r)): str(k) for c, r, k in norm["obstacles"]}
        self.update()
        self.on_change()

    def build_raw_spec(self, name: str) -> dict:
        wps = CFG.path_cells_to_waypoints(self.path_cells)
        return {
            "v": 1,
            "name": name.strip()[:16] or "自制地图",
            "theme": self.theme,
            "waypoints": [[c, r] for c, r in wps],
            "obstacles": [[c, r, k] for (c, r), k in sorted(self.obstacles.items())],
        }

    def _cell_at(self, px: float, py: float) -> tuple[int, int] | None:
        c, r = int(px // self.CELL), int(py // self.CELL)
        if 0 <= c < CFG.COLS and 0 <= r < CFG.ROWS:
            return (c, r)
        return None

    def _apply_cell(self, cell: tuple[int, int]) -> None:
        if self.tool == "path":
            if not self.path_cells:
                self.obstacles.pop(cell, None)
                self.path_cells.append(cell)
            elif cell == self.path_cells[-1]:
                return
            elif len(self.path_cells) >= 2 and cell == self.path_cells[-2]:
                self.path_cells.pop()
            elif cell not in self.path_cells:
                lx, ly = self.path_cells[-1]
                if abs(cell[0] - lx) + abs(cell[1] - ly) == 1:
                    self.obstacles.pop(cell, None)
                    self.path_cells.append(cell)
                else:
                    return
            else:
                return
        elif self.tool == "erase":
            if cell in self.obstacles:
                self.obstacles.pop(cell, None)
            elif self.path_cells and cell == self.path_cells[-1]:
                self.path_cells.pop()
            else:
                return
        else:
            if cell in self.path_cells or len(self.obstacles) >= 24:
                return
            self.obstacles[cell] = self.tool
        self.update()
        self.on_change()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            cell = self._cell_at(float(e.position().x()), float(e.position().y()))
            if cell is not None:
                self._apply_cell(cell)

    def mouseMoveEvent(self, e) -> None:
        if self._dragging:
            cell = self._cell_at(float(e.position().x()), float(e.position().y()))
            if cell is not None:
                self._apply_cell(cell)

    def mouseReleaseEvent(self, _e) -> None:
        self._dragging = False

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tcfg = CFG.TD_THEME_BY_ID.get(self.theme, CFG.TD_MAPS[0])
        bg = QLinearGradient(0, 0, 0, self.height())
        bg.setColorAt(0, QColor(tcfg["bg0"]))
        bg.setColorAt(1, QColor(tcfg["bg1"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 12, 12)

        pset = set(self.path_cells)
        cs = self.CELL
        f = QFont(self.font())
        f.setPixelSize(16)
        p.setFont(f)
        for r in range(CFG.ROWS):
            for c in range(CFG.COLS):
                rect = QRectF(c * cs + 2, r * cs + 2, cs - 4, cs - 4)
                if (c, r) in pset:
                    p.setPen(QPen(QColor(tcfg["path_edge"]), 1.4))
                    p.setBrush(QColor(tcfg["path_col"]))
                    p.drawRoundedRect(rect, 8, 8)
                else:
                    p.setPen(QPen(QColor(0, 0, 0, 28), 1.0))
                    p.setBrush(QColor(255, 255, 255, 42 if (c + r) % 2 == 0 else 14))
                    p.drawRoundedRect(rect, 7, 7)
                if (c, r) in self.obstacles:
                    ico = {"carrot": "🥕", "cookie": "🍪", "chest": "🎁"}[self.obstacles[(c, r)]]
                    p.setPen(QColor("#1D1D1F"))
                    p.drawText(rect, ico, QTextOption(Qt.AlignmentFlag.AlignCenter))

        # 绘制连通指示箭头线、入口与小窝标识
        if len(self.path_cells) >= 2:
            p.setPen(QPen(QColor("#FF922B"), 2.4, Qt.PenStyle.DashLine))
            for i in range(len(self.path_cells) - 1):
                c0, r0 = self.path_cells[i]
                c1, r1 = self.path_cells[i + 1]
                p.drawLine(QPointF((c0 + 0.5) * cs, (r0 + 0.5) * cs), QPointF((c1 + 0.5) * cs, (r1 + 0.5) * cs))
        if self.path_cells:
            sc, sr = self.path_cells[0]
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FA5252"))
            p.drawRoundedRect(QRectF(sc * cs + 4, sr * cs + 9, cs - 8, cs - 18), 6, 6)
            sf = QFont(self.font())
            sf.setPixelSize(11)
            sf.setWeight(QFont.Weight.Bold)
            p.setFont(sf)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(sc * cs + 4, sr * cs + 9, cs - 8, cs - 18), "入口", QTextOption(Qt.AlignmentFlag.AlignCenter))
            if len(self.path_cells) >= 2:
                ec, er = self.path_cells[-1]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#40C057"))
                p.drawRoundedRect(QRectF(ec * cs + 4, er * cs + 9, cs - 8, cs - 18), 6, 6)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(QRectF(ec * cs + 4, er * cs + 9, cs - 8, cs - 18), "小窝", QTextOption(Qt.AlignmentFlag.AlignCenter))
        p.end()


class TDMapEditorDialog(Dialog):
    """《萌宠保卫战 3.0》12×7 地图编辑器：连通性自动校验、导出 JSON、发地图卡到群聊、立即试玩挑战。"""

    def __init__(self, parent, win=None) -> None:
        super().__init__(parent, "萌宠保卫战 3.0 · 地图编辑器")
        self.win = win
        self.play_map_spec: dict | None = None
        self.setFixedWidth(_MapEditorCanvas.CELL * CFG.COLS + 40)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("🗺️ 12×7 自制地图编辑器", "dialogTitle"))
        head.addStretch(1)
        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("输入地图名称（最多16字）")
        self.name_edit.setText("我的创意防线")
        self.name_edit.setMaxLength(16)
        self.name_edit.setFixedWidth(180)
        head.addWidget(self.name_edit)
        lay.addLayout(head)

        tool_row = QHBoxLayout()
        tool_row.setSpacing(5)
        self._tbtns: dict[str, QPushButton] = {}
        for tid, txt in (("path", "🛤️ 画路径"), ("carrot", "🥕 萝卜"), ("cookie", "🍪 曲奇"), ("chest", "🎁 宝箱"), ("erase", "🧹 擦除")):
            b = QPushButton(txt, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(tid == "path")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=tid: self._set_tool(k))
            tool_row.addWidget(b)
            self._tbtns[tid] = b
        tool_row.addStretch(1)
        self.theme_btn = button("🎨 主题:草坪", "", self._cycle_theme, 94)
        tool_row.addWidget(self.theme_btn)
        tool_row.addWidget(button("🗑️ 清空", "", self._clear, 64))
        lay.addLayout(tool_row)

        self.canvas = _MapEditorCanvas(self, self._refresh_status)
        lay.addWidget(self.canvas, 0, Qt.AlignmentFlag.AlignHCenter)

        self.status_lab = label("", "hint", wrap=True)
        lay.addWidget(self.status_lab)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        foot.addWidget(button("📋 复制JSON", "", self._copy_json, 92))
        foot.addWidget(button("📥 导入JSON", "", self._import_json, 92))
        self.share_btn = button("📤 发地图卡", "", self._share_card, 92)
        foot.addWidget(self.share_btn)
        foot.addStretch(1)
        self.play_btn = button("▶ 试玩挑战", "primary", self._play_now, 96)
        foot.addWidget(self.play_btn)
        foot.addWidget(button("关闭", "", self.reject, 64))
        lay.addLayout(foot)
        self._refresh_status()

    def _set_tool(self, tid: str) -> None:
        self.canvas.tool = tid
        for k, b in self._tbtns.items():
            b.setChecked(k == tid)

    def _cycle_theme(self) -> None:
        order = ("lawn", "beach", "star")
        names = {"lawn": "草坪", "beach": "海滩", "star": "星空"}
        nxt = order[(order.index(self.canvas.theme) + 1) % len(order)]
        self.canvas.theme = nxt
        self.theme_btn.setText(f"🎨 主题:{names[nxt]}")
        self.canvas.update()

    def _clear(self) -> None:
        self.canvas.clear_all()

    def _validated(self):
        return CFG.validate_custom_map(self.canvas.build_raw_spec(self.name_edit.text()))

    def _refresh_status(self) -> None:
        ok, err, norm = self._validated()
        self.play_btn.setEnabled(ok)
        self.share_btn.setEnabled(ok)
        if ok and norm is not None:
            self.status_lab.setText(
                f"✅ 连通校验通过！路径 {norm['path_len']} 格（{len(norm['waypoints'])} 拐点） · "
                f"障碍/宝箱 {len(norm['obstacles'])} 个 · 独立榜 ID: {norm['id']}"
            )
        else:
            self.status_lab.setText(f"⚠️ {err}（按住左键从入口逐格拖动即可绘制连通路径，回拖一步可撤销）")

    def _copy_json(self) -> None:
        ok, err, norm = self._validated()
        if not ok or norm is None:
            self.status_lab.setText(f"⚠️ 导出失败：{err}")
            return
        js = CFG.encode_custom_map(norm)
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(js)
        self.status_lab.setText(f"📋 已复制紧凑地图 JSON（{len(js)} 字节）到剪贴板！")

    def _import_json(self) -> None:
        text, ok_in = QInputDialog.getMultiLineText(self, "导入自制地图 JSON", "请粘贴地图 JSON：")
        if not ok_in or not text.strip():
            return
        ok, err, norm = CFG.decode_custom_map(text.strip())
        if not ok or norm is None:
            self.status_lab.setText(f"⚠️ 导入失败：{err}")
            return
        self.name_edit.setText(norm["name"])
        self.canvas.load_norm_spec(norm)
        names = {"lawn": "草坪", "beach": "海滩", "star": "星空"}
        self.theme_btn.setText(f"🎨 主题:{names.get(norm['theme'], '草坪')}")
        self.status_lab.setText(f"✅ 已成功导入自制地图「{norm['name']}」！")

    def _share_card(self) -> None:
        ok, err, norm = self._validated()
        if not ok or norm is None:
            self.status_lab.setText(f"⚠️ {err}")
            return
        if self.win is not None and hasattr(self.win, "share_td_map"):
            if self.win.share_td_map(norm):
                self.status_lab.setText(f"📤 地图卡「{norm['name']}」已发送到当前聊天，群友点开即可挑战！")

    def _play_now(self) -> None:
        ok, _err, norm = self._validated()
        if ok and norm is not None:
            self.play_map_spec = norm
            self.accept()
