"""
《🌻 萌宠大战捣蛋怪 3.0》全套交互弹窗：
  · DeckSelectDialog       : 选卡阶段（显示本关出现怪物与推荐克制提示，自由选满 5~8 张卡）
  · PvZMonsterCodexDialog  : 12 种捣蛋怪图鉴（特性与克制单位）
  · PvZRoguelikeCardDialog : 无尽每 5 波 3 选 1 强化卡弹窗
  · PvZAchievementsDialog  : 10 项成就与 3 款纯外观里程碑装扮展示
  · PvZReplayDialog        : 确定性回放播放器（1×/2×/4×、暂停、重播、验分）
  · PvZLeaderboardDialog   : 局域网 3.0 多榜（每日 / 每周 / 无尽 / 我是捣蛋怪布阵守住率榜）
  · PvZDefenseEditorDialog : 「😈 我是捣蛋怪」异步对战 1200 阳光布阵编辑器（发防守卡 / 立即试攻）
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextOption
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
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
from . import pvz_config as CFG
from .pvz_sim import make_pvz_sim


class DeckSelectDialog(Dialog):
    """开局选卡界面：展示本场景可能出现的捣蛋怪与推荐克制提示，玩家自由勾选卡组。"""

    def __init__(self, parent, scene_id: str, max_slots: int, initial_deck: list[str], *, banned: set[str] | None = None) -> None:
        sc = CFG.PVZ_SCENE_BY_ID.get(scene_id, CFG.PVZ_SCENES[0])
        super().__init__(parent, f"选卡布阵 · {sc['name']}")
        self.max_slots = max(4, min(8, int(max_slots)))
        self.banned = set(banned or ())
        self.selected: list[str] = [p for p in initial_deck if p in CFG.PVZ_BY_ID and p not in self.banned][:self.max_slots]
        self.setFixedWidth(640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)

        lay.addWidget(label(f"{sc['ico']} {sc['name']} · 战前选卡（最多 {self.max_slots} 张）", "dialogTitle"))
        m_txt = "  ".join(f"{CFG.PVZ_ZOMBIE_BY_ID[m]['ico']}{CFG.PVZ_ZOMBIE_BY_ID[m]['name']}" for m in sc["monsters"] if m in CFG.PVZ_ZOMBIE_BY_ID)
        lay.addWidget(label(f"👾 本关出没：{m_txt}", "hint", wrap=True))
        recs = CFG.recommend_counters(scene_id)
        r_txt = " · ".join(f"{CFG.PVZ_BY_ID[r]['ico']}{CFG.PVZ_BY_ID[r]['name']}" for r in recs if r not in self.banned)
        lay.addWidget(label(f"💡 推荐克制提示（仅供参考，自由搭配）：{r_txt}", "faint", wrap=True))

        self.count_lab = label("", "section")
        lay.addWidget(self.count_lab)

        grid = QGridLayout()
        grid.setSpacing(6)
        self._btns: dict[str, QPushButton] = {}
        qss = (
            "QPushButton { padding: 5px; border-radius: 10px; font-size: 11px; text-align: left; }"
            "QPushButton:checked { border: 2px solid #40C057; background: rgba(64,192,87,0.14); }"
        )
        for idx, pl in enumerate(CFG.PVZ_PLANTS):
            pid = pl["id"]
            is_rec = pid in recs
            b = QPushButton(f"{pl['ico']} {pl['name']} (☀️{pl['cost']})" + (" ★" if is_rec else "") + f"\n{pl['role']} · {pl['desc'][:14]}", self)
            b.setCheckable(True)
            b.setChecked(pid in self.selected)
            b.setEnabled(pid not in self.banned)
            b.setFixedHeight(48)
            b.setStyleSheet(qss)
            b.setToolTip(f"{pl['ico']} {pl['name']}（☀️{pl['cost']} · CD {pl['cd']}s）\n{pl['desc']}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=pid: self._toggle(k))
            grid.addWidget(b, idx // 4, idx % 4)
            self._btns[pid] = b
        lay.addLayout(grid)

        foot = QHBoxLayout()
        foot.addWidget(button("恢复默认", "", self._reset_default, 88))
        foot.addStretch(1)
        foot.addWidget(button("取消", "", self.reject, 72))
        self.ok_btn = button("⚔️ 确认出战", "primary", self.accept, 108)
        foot.addWidget(self.ok_btn)
        lay.addLayout(foot)
        self._sync()

    def _toggle(self, pid: str) -> None:
        if pid in self.selected:
            self.selected.remove(pid)
        elif len(self.selected) < self.max_slots:
            self.selected.append(pid)
        else:
            self._btns[pid].setChecked(False)
        self._sync()

    def _reset_default(self) -> None:
        self.selected = [p for p in CFG.PVZ_DEFAULT_DECK if p not in self.banned][:self.max_slots]
        self._sync()

    def _sync(self) -> None:
        for pid, b in self._btns.items():
            b.setChecked(pid in self.selected)
        names = " ".join(CFG.PVZ_BY_ID[p]["ico"] for p in self.selected)
        self.count_lab.setText(f"已选 {len(self.selected)} / {self.max_slots} 张：{names or '（请至少选 1 张）'}")
        self.ok_btn.setEnabled(len(self.selected) >= 1)


class PvZMonsterCodexDialog(Dialog):
    """12 种捣蛋怪图鉴（展示特性与推荐克制兵种）。"""

    def __init__(self, parent, seen: set[str] | list[str]) -> None:
        super().__init__(parent, "捣蛋怪图鉴 · 兵种克制")
        seen_set = set(seen or ())
        self.setFixedWidth(590)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        got = sum(1 for z in CFG.PVZ_ZOMBIES if z["id"] in seen_set)
        lay.addWidget(label(f"👾 捣蛋怪图鉴  ·  已收录 {got} / {len(CFG.PVZ_ZOMBIES)}", "dialogTitle"))
        lay.addWidget(label("每种捣蛋怪均至少有 2 种以上克制单位，针对场景选卡即可从容破阵！", "hint", wrap=True))

        box = QWidget(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setSpacing(8)
        for idx, z in enumerate(CFG.PVZ_ZOMBIES):
            lit = z["id"] in seen_set
            card = QFrame(box)
            card.setObjectName("plainCard")
            card.setStyleSheet(f"QFrame#plainCard {{ border: 1.5px solid {z['col'] if lit else '#868E96'}; border-radius: 10px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(3)
            cl.addWidget(label(f"{z['ico']} {z['name']} [{z['tier']}]  ({'✅' if lit else '🔒'})", "section"))
            cl.addWidget(label(z["trait"], "hint", wrap=True))
            ctrs = " / ".join(f"{CFG.PVZ_BY_ID[c]['ico']}{CFG.PVZ_BY_ID[c]['name']}" for c in z["counters"] if c in CFG.PVZ_BY_ID)
            cl.addWidget(label(f"克制：{ctrs}", "faint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)

        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(box)
        area.setFixedHeight(360)
        lay.addWidget(area)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 82))
        lay.addLayout(foot)


class PvZRoguelikeCardDialog(Dialog):
    """无尽模式每 5 波 3 选 1 强化卡弹窗。"""

    def __init__(self, parent, card_ids: list[str], counts: dict[str, int] | None = None, wave: int = 5) -> None:
        super().__init__(parent, f"无尽第 {wave} 波 · 强化卡 3 选 1")
        self.cards = [c for c in card_ids if c in CFG.PVZ_CARD_BY_ID]
        self.choice = self.cards[0] if self.cards else ""
        cnt = counts or {}
        self.setFixedWidth(590)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        lay.addWidget(label(f"🃏 无尽第 {wave} 波通关奖励 · 3 选 1 强化", "dialogTitle", center=True))
        row = QHBoxLayout()
        row.setSpacing(10)
        for cid in self.cards:
            c = CFG.PVZ_CARD_BY_ID[cid]
            card = QFrame(self)
            card.setObjectName("plainCard")
            card.setStyleSheet(f"QFrame#plainCard {{ border: 2px solid {c['col']}; border-radius: 12px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)
            have = int(cnt.get(cid, 0))
            cl.addWidget(label(f"[{c['cat']}]" + (f" · 已持×{have}" if have else ""), "faint", center=True))
            cl.addWidget(label(f"{c['ico']} {c['name']}", "section", center=True))
            d = label(c["desc"], "hint", wrap=True, center=True)
            d.setMinimumHeight(54)
            cl.addWidget(d)
            cl.addStretch(1)
            btn = QPushButton(f"选择 {c['name']}", card)
            btn.setObjectName("primary")
            btn.setFixedHeight(34)
            btn.clicked.connect(lambda _=False, k=cid: self._pick(k))
            cl.addWidget(btn)
            row.addWidget(card, 1)
        lay.addLayout(row)

    def _pick(self, cid: str) -> None:
        self.choice = cid
        self.accept()


class PvZAchievementsDialog(Dialog):
    """10 项大战捣蛋怪成就与 3 款纯外观里程碑装扮展示。"""

    def __init__(self, parent, growth) -> None:
        super().__init__(parent, "大战捣蛋怪 · 成就与装扮")
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        done = set(getattr(growth, "pvz_achievements", set()) or ())
        lay.addWidget(label(f"🏅 大战捣蛋怪成就  ·  已达成 {sum(1 for a in CFG.PVZ_ACHIEVEMENTS if a['id'] in done)} / {len(CFG.PVZ_ACHIEVEMENTS)}", "dialogTitle"))

        ms = (
            ("owl_lantern", "🏮 萤火提灯", "通关浓雾沼泽"),
            ("pvz_helmet", "🪖 坚果头盔", "噩梦全 3 场景通关"),
            ("trouble_crown", "😈 捣蛋霸主冠", "我是捣蛋怪守住 20 次"),
        )
        parts = [f"{'✅' if (hasattr(growth, 'is_unlocked') and growth.is_unlocked(a)) else '🔒'}{n}({c})" for a, n, c in ms]
        lay.addWidget(label("🎁 3.0 里程碑装扮（纯外观）：" + " · ".join(parts), "hint", wrap=True))

        box = QWidget(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setSpacing(8)
        for idx, ach in enumerate(CFG.PVZ_ACHIEVEMENTS):
            ok = ach["id"] in done
            card = QFrame(box)
            card.setObjectName("plainCard")
            card.setStyleSheet(f"QFrame#plainCard {{ border: 1.5px solid {'#51CF66' if ok else '#868E96'}; border-radius: 10px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(3)
            cl.addWidget(label(f"{ach['ico']} {ach['name']}  ({'✅' if ok else '○'})", "section"))
            cl.addWidget(label(ach["desc"], "hint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(box)
        area.setFixedHeight(320)
        lay.addWidget(area)

        foot = QHBoxLayout()
        foot.addWidget(label(f"我是捣蛋怪累计守住：{int(getattr(growth, 'pvz_defends_won', 0) or 0)} 次", "faint"))
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 82))
        lay.addLayout(foot)


class PvZReplayDialog(Dialog):
    """确定性回放播放器（1× / 2× / 4×）。"""

    def __init__(self, parent, replay: ReplayData, *, title_note: str = "", win=None) -> None:
        super().__init__(parent, "大战捣蛋怪 3.0 · 确定性回放")
        from .pvz_view import _PvZStage

        self.win = win
        self.replay = replay
        self.speed_mul = 2
        self.paused = False
        self._last_t = time.monotonic()
        self._acc = 0.0
        self.setFixedWidth(_PvZStage.W + 36)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label(f"🎬 确定性回放  {title_note}".strip(), "dialogTitle"))
        head.addStretch(1)
        self.verify_lab = label("🔍 待核验", "faint")
        head.addWidget(self.verify_lab)
        lay.addLayout(head)

        self.stage = _PvZStage(self, win=win, replay_mode=True)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self.play_btn = button("⏸ 暂停", "primary", self._toggle_pause, 80)
        self.spd_btn = button("⏩ 2×", "", self._cycle_speed, 70)
        self.stat_lab = label("", "faint")
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(self.spd_btn)
        ctrl.addWidget(button("🔄 重播", "", self._restart, 72))
        ctrl.addWidget(button("✅ 验分", "", self._verify, 76))
        ctrl.addWidget(self.stat_lab, 1)
        ctrl.addWidget(button("关闭", "", self.accept, 68))
        lay.addLayout(ctrl)

        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._restart()

    def _restart(self) -> None:
        sim = make_pvz_sim(self.replay.seed, dict(self.replay.cfg))
        self.player = ReplayPlayer(sim, self.replay)
        self.stage.attach_sim(sim)
        self.paused = False
        self._acc = 0.0
        self._last_t = time.monotonic()
        self.play_btn.setText("⏸ 暂停")
        self._sync()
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

    def _verify(self) -> None:
        res = verify_replay(make_pvz_sim, self.replay)
        self.verify_lab.setText(f"✅ 一致 ({res['replayed_score']:,})" if res.get("verified") else f"⚠️ 异常 ({res.get('reason')})")

    def _sync(self) -> None:
        self.bar.setValue(int(self.player.progress * 1000))
        s = self.player.sim
        self.stat_lab.setText(f"帧 {s.tick}/{self.replay.ticks} · 波次 {s.wave} · 分数 {s.score:,}")

    def _tick(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.05, max(0.004, now - self._last_t))
        self._last_t = now
        if self.paused or self.player.done:
            self._timer.stop()
            self._sync()
            return
        self._acc += raw_dt * self.speed_mul
        dt = 1.0 / CFG.TICK_RATE
        n = 0
        while self._acc >= dt and n < 12 and not self.player.done:
            self.player.step_one_tick()
            self._acc -= dt
            n += 1
        self.stage.step_replay_fx(raw_dt)
        self._sync()

    def closeEvent(self, e) -> None:
        self._timer.stop()
        super().closeEvent(e)

    def accept(self) -> None:
        self._timer.stop()
        super().accept()

    def reject(self) -> None:
        self._timer.stop()
        super().reject()


class PvZLeaderboardDialog(Dialog):
    """局域网 3.0 验分榜（每日挑战 / 每周周赛 / 无尽模式 / 我是捣蛋怪布阵榜）。"""

    def __init__(self, parent, win, *, defense_layout: dict | None = None) -> None:
        super().__init__(parent, "萌宠大战捣蛋怪 3.0 · 局域网排行榜")
        self.win = win
        self.daily = CFG.daily_pvz_challenge()
        self.weekly = CFG.weekly_pvz_challenge()
        self.board_specs = [
            ("daily", f"📅 每日 ({self.daily['period']})", self.daily["board_key"], self._desc(self.daily)),
            ("weekly", f"🏆 周赛 ({self.weekly['period']})", self.weekly["board_key"], self._desc(self.weekly)),
            ("endless", "♾ 无尽模式", "endless", "无尽生存 + 每5波强化卡 + 每10波场景轮换！"),
        ]
        default_tab = 0
        if isinstance(defense_layout, dict):
            ok, _e, norm = CFG.validate_pvz_defense(defense_layout)
            if ok and norm is not None:
                self.board_specs.append(("def", f"😈 {norm['name'][:8]}", norm["id"], f"异步防守阵型「{norm['name']}」攻防记录与回放"))
                default_tab = len(self.board_specs) - 1

        self.setFixedWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(label("📊 大战捣蛋怪 3.0 · 局域网验分榜", "dialogTitle"))
        head.addStretch(1)
        head.addWidget(button("🔄 同步", "", self._sync_peers, 76))
        head.addWidget(button("🔍 验分", "primary", self._verify_cur, 76))
        lay.addLayout(head)

        self.tabs = QTabWidget(self)
        self._hosts: dict[str, QVBoxLayout] = {}
        for k, title, _bk, desc in self.board_specs:
            page = QWidget(self)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(8, 8, 8, 8)
            pl.addWidget(label(desc, "hint", wrap=True))
            inner = QWidget(page)
            il = QVBoxLayout(inner)
            il.setContentsMargins(2, 2, 4, 2)
            il.setSpacing(6)
            area = QScrollArea(page)
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(inner)
            area.setFixedHeight(300)
            pl.addWidget(area)
            self._hosts[k] = il
            self.tabs.addTab(page, title)
        self.tabs.currentChanged.connect(lambda _i: self._verify_cur())
        if default_tab > 0:
            self.tabs.setCurrentIndex(default_tab)
        lay.addWidget(self.tabs)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 82))
        lay.addLayout(foot)
        self._verify_cur()

    def _desc(self, ch: dict) -> str:
        sc = CFG.PVZ_SCENE_BY_ID[ch["scene"]]["name"]
        muts = " · ".join(f"{m.ico}{m.name}({m.desc})" for m in ch["mutator_specs"])
        return f"场景：{sc}  |  词条：{muts}"

    def _sync_peers(self) -> None:
        if hasattr(self.win, "request_arcade_sync"):
            self.win.request_arcade_sync()
        self._render()

    def _verify_cur(self) -> None:
        idx = max(0, min(len(self.board_specs) - 1, self.tabs.currentIndex()))
        bkey = self.board_specs[idx][2]
        if hasattr(self.win, "verify_arcade_board"):
            self.win.verify_arcade_board("pvz", bkey, make_pvz_sim, limit=8)
        self._render()

    def _render(self) -> None:
        for k, _t, bkey, _d in self.board_specs:
            host = self._hosts[k]
            while host.count():
                w = host.takeAt(0).widget()
                if w is not None:
                    w.deleteLater()
            rows = self.win.arcade_board_rows("pvz", bkey) if hasattr(self.win, "arcade_board_rows") else []
            if k == "def" and rows:
                held = sum(1 for r in rows if not r.get("meta", {}).get("attacker_won"))
                host.addWidget(label(f"🛡️ 被挑战 {len(rows)} 次 · 防守守住率 {held}/{len(rows)} ({held/len(rows)*100:.0f}%)", "section"))
            if not rows:
                host.addWidget(label("暂无记录，快来拿下榜首！", "hint", center=True))
                host.addStretch(1)
                continue
            for idx, r in enumerate(rows):
                card = QFrame(self)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 6, 10, 6)
                rl.setSpacing(8)
                rk = {0: "🥇", 1: "🥈", 2: "🥉"}.get(idx, f"#{idx + 1}")
                vb = {"verified": "✅", "failed": "⚠️"}.get(r.get("verified"), "⏳")
                rl.addWidget(label(f"{rk} {r['nick']}", "section"))
                rl.addWidget(label(f"🏆 {int(r['score']):,}", "cardTitle"))
                rl.addWidget(label(r.get("detail") or "", "faint"), 1)
                rl.addWidget(label(vb, "faint"))
                if r.get("replay"):
                    rl.addWidget(button("▶ 回放", "", lambda _=False, b=r["replay"], row=r: self._watch(b, row), 68))
                host.addWidget(card)
            host.addStretch(1)

    def _watch(self, blob: str, row: dict) -> None:
        rep = ReplayData.decode_compact(blob)
        if rep is not None:
            PvZReplayDialog(self, rep, title_note=f"· {row.get('nick', '')}", win=self.win).exec()


class _DefenseGrid(QWidget):
    """「我是捣蛋怪」左侧 5×5 防守布阵交互网格。"""
    CELL = 50

    def __init__(self, parent, on_change) -> None:
        super().__init__(parent)
        self.on_change = on_change
        self.setFixedSize(CFG.COLS * self.CELL, CFG.LANES * self.CELL)
        self.scene = "day"
        self.tool = "pea"
        self.plants: dict[tuple[int, int], str] = {
            (0, 0): "pea", (0, 2): "melon", (0, 4): "pea",
            (1, 1): "ice", (1, 3): "owl", (2, 2): "nut", (3, 1): "giraffe", (3, 3): "mine",
        }

    def spent_sun(self) -> int:
        return sum(175 if pid == "shiba" else int(CFG.PVZ_BY_ID[pid]["cost"]) for pid in self.plants.values())

    def mousePressEvent(self, e) -> None:
        c = int(e.position().x() // self.CELL)
        r = int(e.position().y() // self.CELL)
        if not (0 <= c <= CFG.I_ZOMBIE_DEFENSE_MAX_COL and 0 <= r < CFG.LANES):
            return
        if e.button() == Qt.MouseButton.RightButton or self.tool == "erase":
            self.plants.pop((c, r), None)
        else:
            cost_add = 175 if self.tool == "shiba" else int(CFG.PVZ_BY_ID[self.tool]["cost"])
            old = self.plants.get((c, r))
            old_cost = (175 if old == "shiba" else int(CFG.PVZ_BY_ID[old]["cost"])) if old else 0
            if self.spent_sun() - old_cost + cost_add <= CFG.I_ZOMBIE_DEFENSE_BUDGET:
                self.plants[(c, r)] = self.tool
        self.update()
        self.on_change()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sc = CFG.PVZ_SCENE_BY_ID[self.scene]
        cs = self.CELL
        f = QFont(self.font())
        f.setPixelSize(20)
        p.setFont(f)
        for r in range(CFG.LANES):
            for c in range(CFG.COLS):
                rect = QRectF(c * cs, r * cs, cs, cs)
                col = QColor(sc["bg_a"] if (r + c) % 2 == 0 else sc["bg_b"])
                if c > CFG.I_ZOMBIE_DEFENSE_MAX_COL:
                    col = col.darker(135)
                p.setPen(QPen(QColor(0, 0, 0, 35), 1.0))
                p.setBrush(col)
                p.drawRect(rect)
                pid = self.plants.get((c, r))
                if pid:
                    p.setPen(QColor("#1D1D1F"))
                    p.drawText(rect, CFG.PVZ_BY_ID[pid]["ico"], QTextOption(Qt.AlignmentFlag.AlignCenter))
        # 分界红虚线
        lx = (CFG.I_ZOMBIE_DEFENSE_MAX_COL + 1) * cs
        p.setPen(QPen(QColor("#FA5252"), 2.4, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(lx, 0), QPointF(lx, self.height()))
        p.end()


class PvZDefenseEditorDialog(Dialog):
    """「😈 我是捣蛋怪」异步对战布阵编辑器：1200 阳光布置左侧防线，发防守卡让群友用 900 捣蛋币来攻！"""

    DEF_UNITS = ("pea", "ice", "nut", "shiba", "magnet", "melon", "tri", "mine", "giraffe", "owl")

    def __init__(self, parent, win=None) -> None:
        super().__init__(parent, "我是捣蛋怪 · 异步防守布阵")
        self.win = win
        self.attack_layout: dict | None = None
        self.setFixedWidth(_DefenseGrid.CELL * CFG.COLS + 40)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("😈 我是捣蛋怪 · 布置你的防守草坪", "dialogTitle"))
        head.addStretch(1)
        self.name_edit = QLineEdit(self)
        self.name_edit.setText("铁壁草坪阵")
        self.name_edit.setMaxLength(16)
        self.name_edit.setFixedWidth(150)
        head.addWidget(self.name_edit)
        lay.addLayout(head)

        trow = QGridLayout()
        trow.setSpacing(4)
        self._tbtns: dict[str, QPushButton] = {}
        for idx, pid in enumerate(self.DEF_UNITS + ("erase",)):
            if pid == "erase":
                txt = "🧹 铲除"
            else:
                sp = CFG.PVZ_BY_ID[pid]
                c = 175 if pid == "shiba" else sp["cost"]
                txt = f"{sp['ico']}{sp['name'][:3]} {c}"
            b = QPushButton(txt, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(pid == "pea")
            b.clicked.connect(lambda _=False, k=pid: self._pick_tool(k))
            trow.addWidget(b, idx // 6, idx % 6)
            self._tbtns[pid] = b
        lay.addLayout(trow)

        self.grid = _DefenseGrid(self, self._sync)
        lay.addWidget(self.grid, 0, Qt.AlignmentFlag.AlignHCenter)

        self.stat_lab = label("", "hint", wrap=True)
        lay.addWidget(self.stat_lab)

        foot = QHBoxLayout()
        foot.addWidget(button("📤 发防守卡到群聊", "", self._share_def, 128))
        foot.addStretch(1)
        foot.addWidget(button("😈 自己试攻此阵", "primary", self._attack_now, 122))
        foot.addWidget(button("关闭", "", self.reject, 66))
        lay.addLayout(foot)
        self._sync()

    def _pick_tool(self, pid: str) -> None:
        self.grid.tool = pid
        for k, b in self._tbtns.items():
            b.setChecked(k == pid)

    def _validated(self):
        raw = {
            "v": 1, "name": self.name_edit.text(), "scene": self.grid.scene,
            "plants": [[c, r, pid] for (c, r), pid in sorted(self.grid.plants.items())],
        }
        return CFG.validate_pvz_defense(raw)

    def _sync(self) -> None:
        ok, err, norm = self._validated()
        spent = self.grid.spent_sun()
        rem = CFG.I_ZOMBIE_DEFENSE_BUDGET - spent
        if ok and norm is not None:
            self.stat_lab.setText(f"✅ 有效防线 · 已用 {spent}/{CFG.I_ZOMBIE_DEFENSE_BUDGET} 阳光（剩余 {rem}） · 阵型 ID: {norm['id']}（右键格子快速铲除）")
        else:
            self.stat_lab.setText(f"⚠️ {err}")

    def _share_def(self) -> None:
        ok, err, norm = self._validated()
        if not ok or norm is None:
            self.stat_lab.setText(f"⚠️ {err}")
            return
        if self.win is not None and hasattr(self.win, "share_pvz_defense"):
            if self.win.share_pvz_defense(norm):
                self.stat_lab.setText(f"📤 防守阵型「{norm['name']}」已发送到群聊，坐等群友来攻！")

    def _attack_now(self) -> None:
        ok, _err, norm = self._validated()
        if ok and norm is not None:
            self.attack_layout = norm
            self.accept()
