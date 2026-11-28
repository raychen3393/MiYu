"""
《☁️ 云端跳跳乐 3.0》辅助弹窗集合：
  · CloudCodexDialog: 8 项天空奇观图鉴 + 生涯总海拔里程碑 + 云朵皮肤切换 + 每日 3 个小任务进度
  · CloudTowerDialog: 30 关挑战塔选择弹窗（含星级评价与关卡目标）
  · CloudReplayDialog: 确定性回放播放器（1× / 2× / 4× 倍速 + 暂停）
  · CloudLeaderboardDialog: 局域网多榜（每日 / 每周 / 90s限时 / 无尽）+ 验分徽章 + 看回放 + 👻 幽灵赛
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..arcade_common.mutators import day_key, iso_week_key
from ..arcade_common.replay import ReplayData, ReplayPlayer
from ..cloud_core import (
    CLOUD_CAREER_MILESTONES,
    CLOUD_SKINS,
    CLOUD_TOWER_LEVELS,
    SKY_WONDERS,
    daily_cloud_quests,
    make_cloud_sim,
)
from ..dialogs import Dialog, info
from ..ui import button, label


class CloudCodexDialog(Dialog):
    """天空奇观图鉴（8项）+ 生涯总海拔里程碑（纯外观皮肤/尾迹/装扮）+ 每日 3 任务。"""

    def __init__(self, parent, growth, on_skin_changed=None) -> None:
        super().__init__(parent, "云端跳跳乐 3.0 · 奇观图鉴与生涯")
        self.g = growth
        self._on_skin_changed = on_skin_changed
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        wonders = getattr(growth, "cloud_wonders", set())
        career_alt = int(getattr(growth, "cloud_career_alt", 0) or 0)
        lay.addWidget(label(f"🌌 天空奇观图鉴 ({len(wonders)}/{len(SKY_WONDERS)}) · 生涯总海拔 {career_alt:,} m", "dialogTitle"))

        grid = QGridLayout()
        grid.setSpacing(6)
        for idx, w in enumerate(SKY_WONDERS):
            seen = w["id"] in wonders
            card = QFrame(self)
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(8, 6, 8, 6)
            cl.setSpacing(2)
            cl.addWidget(label(f"{w['ico'] if seen else '❔'} {w['name'] if seen else '未知奇观'}", "cardTitle"))
            cl.addWidget(label(w["desc"] if seen else f"出没高度：第 {w['min_chunk']}~{w['max_chunk']} 云区", "faint", wrap=True))
            grid.addWidget(card, idx // 2, idx % 2)
        lay.addLayout(grid)

        # 云朵皮肤切换（纯外观）
        skin_row = QHBoxLayout()
        skin_row.setSpacing(6)
        skin_row.addWidget(label("🎨 云朵外观：", "cardTitle"))
        cur_skin = str(getattr(growth, "cloud_skin", "classic") or "classic")
        self._skin_btns: dict[str, QPushButton] = {}
        for sid, sname, need_alt in CLOUD_SKINS:
            unlocked = career_alt >= need_alt
            b = QPushButton(sname if unlocked else f"🔒{sname}({need_alt // 1000}km)", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(sid == cur_skin)
            b.setEnabled(unlocked)
            b.clicked.connect(lambda _=False, k=sid: self._pick_skin(k))
            skin_row.addWidget(b)
            self._skin_btns[sid] = b
        skin_row.addStretch(1)
        lay.addLayout(skin_row)

        # 生涯总海拔里程碑
        ms_txt = " · ".join(
            f"{'✅' if career_alt >= m['alt'] else '⬜'}{m['alt'] // 1000}km:{m['reward']}"
            for m in CLOUD_CAREER_MILESTONES
        )
        lay.addWidget(label(f"🏅 生涯里程碑（纯外观）：{ms_txt}", "faint", wrap=True))

        # 每日 3 任务
        today = day_key()
        done_q = getattr(growth, "cloud_quests_done", {})
        today_done = set(done_q.get(today) or []) if isinstance(done_q, dict) else set()
        quests = daily_cloud_quests(today)
        q_txt = "  |  ".join(
            f"{'✅' if q['id'] in today_done else '🎯'} {q['title']} (+{q['xp']}XP)"
            for q in quests
        )
        lay.addWidget(label(f"📋 今日 3 项小任务：{q_txt}", "hint", wrap=True))

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 84))
        lay.addLayout(foot)

    def _pick_skin(self, sid: str) -> None:
        self.g.cloud_skin = sid
        for k, b in self._skin_btns.items():
            b.setChecked(k == sid)
        if callable(self._on_skin_changed):
            self._on_skin_changed(sid)


class CloudTowerDialog(Dialog):
    """《云端跳跳乐 3.0》30 关挑战塔选择器。"""

    def __init__(self, parent, tower_stars: dict[str, int]) -> None:
        super().__init__(parent, "☁️ 30 关高空挑战塔")
        self.picked_idx: int | None = None
        self.setFixedWidth(540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        cleared = sum(1 for v in (tower_stars or {}).values() if int(v or 0) > 0)
        tot_s = sum(int(v or 0) for v in (tower_stars or {}).values())
        lay.addWidget(label(f"🗼 高空挑战塔（已通 {cleared}/30 关 · ⭐ {tot_s}/90）", "dialogTitle"))

        box = QWidget(self)
        gl = QGridLayout(box)
        gl.setSpacing(6)
        gl.setContentsMargins(0, 0, 4, 0)
        goal_lbl = {"height": "高度", "stars": "摘星", "stomp": "踩鸟"}
        for idx, lv in enumerate(CLOUD_TOWER_LEVELS):
            st = int((tower_stars or {}).get(lv["id"], 0) or 0)
            star_s = "⭐" * st + "☆" * (3 - st)
            gt = f"{goal_lbl.get(lv['goal_type'], lv['goal_type'])}{lv['goal_val']}"
            tag = " 🚫扑腾" if lv["no_flap"] else ""
            btn = button(f"#{lv['num']:02d} {lv['name']}\n{gt}{tag} · {star_s}", "", lambda _=False, i=idx: self._pick(i))
            btn.setMinimumHeight(48)
            gl.addWidget(btn, idx // 3, idx % 3)

        sc = QScrollArea(self)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setFixedHeight(340)
        sc.setWidget(box)
        lay.addWidget(sc)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("取消", "", self.reject, 80))
        lay.addLayout(foot)

    def _pick(self, idx: int) -> None:
        self.picked_idx = idx
        self.accept()


class CloudReplayDialog(Dialog):
    """《云端跳跳乐 3.0》确定性回放播放器（1× / 2× / 4× 倍速）。"""

    def __init__(self, parent, replay: ReplayData, *, title_note: str = "", win=None) -> None:
        super().__init__(parent, f"☁️ 跳跳乐回放 {title_note}")
        from .cloud_view import _CloudJumpStage
        self.replay = replay
        self.speed = 1
        self.paused = False
        self.setFixedWidth(506)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(6)

        self.info_lab = label(
            f"🎬 回放 · {replay.mode} · 目标分 {replay.score:,} · {replay.ticks / 60.0:.1f}s",
            "cardTitle",
        )
        lay.addWidget(self.info_lab)

        g = getattr(win, "pet_growth", None)
        sp = (getattr(win, "fun", {}) or {}).get("pet") or "cat"
        self.stage = _CloudJumpStage(self, g, sp, lambda _s: None, win=win, replay_mode=True)
        self.sim = make_cloud_sim(replay.seed, dict(replay.cfg))
        self.player = ReplayPlayer(self.sim, replay)
        self.stage.attach_sim(self.sim)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self.btn_pause = button("⏸ 暂停", "", self._toggle_pause, 76)
        ctrl.addWidget(self.btn_pause)
        self.spd_btns: dict[int, QPushButton] = {}
        for sp_v in (1, 2, 4):
            b = QPushButton(f"{sp_v}×", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(sp_v == 1)
            b.clicked.connect(lambda _=False, s=sp_v: self._set_speed(s))
            ctrl.addWidget(b)
            self.spd_btns[sp_v] = b
        ctrl.addWidget(button("🔄 重播", "", self._restart, 70))
        ctrl.addStretch(1)
        ctrl.addWidget(button("关闭", "primary", self.accept, 74))
        lay.addLayout(ctrl)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _set_speed(self, sp: int) -> None:
        self.speed = sp
        for k, b in self.spd_btns.items():
            b.setChecked(k == sp)

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.btn_pause.setText("▶ 继续" if self.paused else "⏸ 暂停")

    def _restart(self) -> None:
        self.sim = make_cloud_sim(self.replay.seed, dict(self.replay.cfg))
        self.player = ReplayPlayer(self.sim, self.replay)
        self.stage.attach_sim(self.sim)
        self.paused = False
        self.btn_pause.setText("⏸ 暂停")
        if not self._timer.isActive():
            self._timer.start()

    def _tick(self) -> None:
        if self.paused:
            return
        for _ in range(self.speed):
            if self.player.done:
                self._timer.stop()
                self.info_lab.setText(f"✅ 回放完成 · 复现分 {self.sim.score:,} / 目标 {self.replay.score:,}")
                break
            self.player.step_one_tick()
            self.stage.drain_sim_events(silent_sfx=(self.speed > 1))
        self.stage.update()

    def closeEvent(self, e) -> None:
        self._timer.stop()
        super().closeEvent(e)

    def accept(self) -> None:
        self._timer.stop()
        super().accept()

    def reject(self) -> None:
        self._timer.stop()
        super().reject()


class CloudLeaderboardDialog(Dialog):
    """《云端跳跳乐 3.0》局域网四榜（每日 / 每周 / 90s限时 / 无尽）+ 验分 + 观看回放 + 👻 幽灵赛。"""

    def __init__(self, parent, win, on_ghost_race=None) -> None:
        super().__init__(parent, "📊 云端跳跳乐 3.0 · 局域网验分榜")
        self.win = win
        self._on_ghost_race = on_ghost_race
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("📊 局域网高空榜单（支持回放验分与 👻 同屏幽灵赛）", "dialogTitle"))
        head.addStretch(1)
        head.addWidget(button("🔄 同步", "", self._sync_now, 66))
        lay.addLayout(head)

        dk = day_key()
        wk = iso_week_key()
        self._boards: list[tuple[str, str]] = [
            (f"daily:{dk}", "📅 每日挑战"),
            (f"weekly:{wk}", "🏆 每周词条"),
            ("timed", "⏱️ 90s 限时"),
            ("endless", "♾️ 无尽爬升"),
        ]
        self._cur_board = self._boards[0][0]
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self._tab_btns: dict[str, QPushButton] = {}
        for bk, lbl in self._boards:
            b = QPushButton(lbl, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(bk == self._cur_board)
            b.clicked.connect(lambda _=False, k=bk: self._switch(k))
            tabs.addWidget(b)
            self._tab_btns[bk] = b
        tabs.addStretch(1)
        lay.addLayout(tabs)

        self.list_box = QWidget(self)
        self.list_lay = QVBoxLayout(self.list_box)
        self.list_lay.setContentsMargins(0, 0, 4, 0)
        self.list_lay.setSpacing(6)
        sc = QScrollArea(self)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setFixedHeight(270)
        sc.setWidget(self.list_box)
        lay.addWidget(sc)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 84))
        lay.addLayout(foot)
        self._refresh()

    def _sync_now(self) -> None:
        if hasattr(self.win, "request_arcade_sync"):
            self.win.request_arcade_sync()
        self._refresh()

    def _switch(self, bk: str) -> None:
        self._cur_board = bk
        for k, b in self._tab_btns.items():
            b.setChecked(k == bk)
        self._refresh()

    def _refresh(self) -> None:
        if hasattr(self.win, "verify_arcade_board"):
            self.win.verify_arcade_board("cloud", self._cur_board, limit=8)
        rows = self.win.arcade_board_rows("cloud", self._cur_board) if hasattr(self.win, "arcade_board_rows") else []
        while self.list_lay.count():
            it = self.list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if not rows:
            self.list_lay.addWidget(label("暂无记录，完成一局即可上榜并供群友发起 👻 幽灵赛！", "hint", center=True))
            self.list_lay.addStretch(1)
            return
        for idx, r in enumerate(rows):
            card = QFrame(self.list_box)
            card.setObjectName("card")
            hl = QHBoxLayout(card)
            hl.setContentsMargins(10, 7, 10, 7)
            hl.setSpacing(6)
            v_badge = "✅ 已验证" if r.get("verified") == "verified" else ("❌ 异常" if r.get("verified") == "invalid" else "⏳ 待验")
            hl.addWidget(label(f"#{idx + 1}  {r.get('nick', '好友')}", "cardTitle"))
            hl.addWidget(label(f"{int(r.get('score', 0)):,} 分 · {r.get('detail', '')} · {v_badge}", "faint"))
            hl.addStretch(1)
            blob = str(r.get("replay") or "")
            if blob:
                hl.addWidget(button("▶ 回放", "", lambda _=False, row=r: self._watch(row), 62))
                if callable(self._on_ghost_race):
                    hl.addWidget(button("👻 幽灵赛", "primary", lambda _=False, row=r: self._ghost(row), 76))
            self.list_lay.addWidget(card)
        self.list_lay.addStretch(1)

    def _watch(self, row: dict) -> None:
        rep = ReplayData.decode_compact(str(row.get("replay") or ""))
        if rep is None:
            info(self, "回放不可用", "该条榜单记录的回放数据已损坏。")
            return
        CloudReplayDialog(self, rep, title_note=f"· {row.get('nick', '好友')}", win=self.win).exec()

    def _ghost(self, row: dict) -> None:
        rep = ReplayData.decode_compact(str(row.get("replay") or ""))
        if rep is None:
            info(self, "无法开启幽灵赛", "该记录缺少有效回放。")
            return
        self.accept()
        if callable(self._on_ghost_race):
            self._on_ghost_race(rep, str(row.get("nick") or "好友"))
