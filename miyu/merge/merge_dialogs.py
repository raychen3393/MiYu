"""
《🍉 合成大萌宠 3.0》交互弹窗：
  · MergeCodexDialog       : 8 阶萌宠合成图鉴（累计合成次数、闪光形态记录、宇宙大团圆、4 容器勋章与成就）
  · MergePuzzleDialog      : 20 关谜题模式选关弹窗（显示星级与目标阶数）
  · MergeReplayDialog      : 确定性回放播放器（1×/2×/4×、暂停、重播、验分）
  · MergeLeaderboardDialog : 局域网多榜（每日 / 每周 / 限时 / 4 容器无尽）+ 标准配额/纯净零道具切换
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..arcade_common.replay import ReplayData, ReplayPlayer, verify_replay
from ..dialogs import Dialog
from ..ui import button, label
from . import merge_config as CFG
from .merge_sim import make_merge_sim


class MergeCodexDialog(Dialog):
    """8 阶合成图鉴、闪光形态、容器最高分与里程碑成就弹窗。"""

    def __init__(self, parent, growth) -> None:
        super().__init__(parent, "合成大萌宠 3.0 · 图鉴与成就")
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)

        counts = getattr(growth, "merge_counts", {}) or {}
        shinies = set(getattr(growth, "merge_shinies", set()) or ())
        cont_bests = getattr(growth, "merge_container_bests", {}) or {}
        cosmic = int(getattr(growth, "merge_cosmic", 0) or 0)
        achs = set(getattr(growth, "merge_achievements", set()) or ())

        lay.addWidget(label(f"📖 萌宠合成图鉴  ·  🌟 闪光 {len(shinies)}/8  ·  🌌 宇宙大团圆 ×{cosmic}", "dialogTitle"))

        # 4 容器最高分勋章条
        c_parts = [f"{c['ico']}{c['name']} {int(cont_bests.get(c['id'], 0)):,}分" for c in CFG.MERGE_CONTAINERS]
        lay.addWidget(label("容器纪录：" + "  ·  ".join(c_parts), "hint", wrap=True))

        # 8 阶合成次数表
        grid = QGridLayout()
        grid.setSpacing(6)
        for idx, (_lv, _sp, name, _r, pts, col, _acc) in enumerate(CFG.MERGE_TIERS):
            n = int(counts.get(str(idx), counts.get(idx, 0)) or 0)
            sh = idx in shinies or str(idx) in shinies
            card = QFrame(self)
            card.setObjectName("plainCard")
            card.setStyleSheet(f"QFrame#plainCard {{ border: 1.5px solid {col}; border-radius: 9px; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(8, 6, 8, 6)
            cl.setSpacing(2)
            cl.addWidget(label(f"Lv.{idx + 1} {name}" + (" ✨" if sh else ""), "section"))
            cl.addWidget(label(f"合成 {n} 次 · 基础 {pts} 分", "faint"))
            grid.addWidget(card, idx // 4, idx % 4)
        lay.addLayout(grid)

        lay.addWidget(label(f"🏅 里程碑成就 ({len(achs)}/{len(CFG.MERGE_ACHIEVEMENTS)})", "section"))
        ach_box = QWidget(self)
        ag = QGridLayout(ach_box)
        ag.setContentsMargins(2, 2, 4, 2)
        ag.setSpacing(6)
        for idx, a in enumerate(CFG.MERGE_ACHIEVEMENTS):
            ok = a["id"] in achs
            f = QFrame(ach_box)
            f.setObjectName("plainCard")
            f.setStyleSheet(f"QFrame#plainCard {{ border: 1.4px solid {'#51CF66' if ok else '#868E96'}; border-radius: 8px; }}")
            fl = QVBoxLayout(f)
            fl.setContentsMargins(8, 5, 8, 5)
            fl.addWidget(label(f"{a['ico']} {a['name']} ({'✅' if ok else '○'})", "section"))
            fl.addWidget(label(a["desc"], "faint", wrap=True))
            ag.addWidget(f, idx // 2, idx % 2)
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(ach_box)
        area.setFixedHeight(210)
        lay.addWidget(area)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 82))
        lay.addLayout(foot)


class MergePuzzleDialog(Dialog):
    """20 关谜题模式选关弹窗（带 1~3 星评价）。"""

    def __init__(self, parent, stars_map: dict[str, int] | None = None) -> None:
        super().__init__(parent, "合成大萌宠 3.0 · 20 关谜题挑战")
        self.picked_idx: int | None = None
        stars = stars_map or {}
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        cleared = sum(1 for v in stars.values() if int(v or 0) > 0)
        lay.addWidget(label(f"🧩 20 关精妙谜题  ·  已通关 {cleared} / {len(CFG.MERGE_PUZZLES)}", "dialogTitle"))
        lay.addWidget(label("用有限球序达成指定目标萌宠，剩余球越多星级越高！", "hint"))

        grid = QGridLayout()
        grid.setSpacing(6)
        for idx, pz in enumerate(CFG.MERGE_PUZZLES):
            st = int(stars.get(pz["id"], 0) or 0)
            st_txt = ("⭐" * st + "☆" * (3 - st)) if st else "未通关"
            tgt_name = CFG.MERGE_TIERS[pz["target_tier"]][2]
            c_ico = CFG.MERGE_CONTAINER_BY_ID[pz["container"]]["ico"]
            b = QPushButton(f"#{pz['num']} {pz['name']}\n{c_ico}目标:{tgt_name[:3]} · {st_txt}", self)
            b.setFixedHeight(48)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self._pick(i))
            grid.addWidget(b, idx // 4, idx % 4)
        lay.addLayout(grid)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "", self.reject, 78))
        lay.addLayout(foot)

    def _pick(self, idx: int) -> None:
        self.picked_idx = idx
        self.accept()


class MergeReplayDialog(Dialog):
    """确定性回放播放器（1×/2×/4× 倍速）。"""

    def __init__(self, parent, replay: ReplayData, *, title_note: str = "", win=None) -> None:
        super().__init__(parent, "合成大萌宠 3.0 · 确定性回放")
        from .merge_view import _MergePetStage

        self.win = win
        self.replay = replay
        self.speed_mul = 2
        self.paused = False
        self._acc = 0.0
        self._last_t = time.monotonic()
        self.setFixedWidth(_MergePetStage.W + 40)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label(f"🎬 回放 {title_note}".strip(), "dialogTitle"))
        head.addStretch(1)
        self.verify_lab = label("🔍 待核验", "faint")
        head.addWidget(self.verify_lab)
        lay.addLayout(head)

        self.stage = _MergePetStage(self, win=win, replay_mode=True)
        lay.addWidget(self.stage, 0, Qt.AlignmentFlag.AlignHCenter)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(5)
        self.play_btn = button("⏸暂停", "primary", self._toggle_pause, 68)
        self.spd_btn = button("⏩2×", "", self._cycle_speed, 56)
        self.stat_lab = label("", "faint")
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(self.spd_btn)
        ctrl.addWidget(button("🔄重播", "", self._restart, 60))
        ctrl.addWidget(button("✅验分", "", self._verify, 60))
        ctrl.addWidget(self.stat_lab, 1)
        ctrl.addWidget(button("关闭", "", self.accept, 54))
        lay.addLayout(ctrl)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._restart()

    def _restart(self) -> None:
        sim = make_merge_sim(self.replay.seed, dict(self.replay.cfg))
        self.player = ReplayPlayer(sim, self.replay)
        self.stage.attach_sim(sim)
        self.paused = False
        self._acc = 0.0
        self._last_t = time.monotonic()
        self.play_btn.setText("⏸暂停")
        self._sync()
        self._timer.start()

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.play_btn.setText("▶继续" if self.paused else "⏸暂停")
        if self.paused:
            self._timer.stop()
        else:
            self._last_t = time.monotonic()
            self._timer.start()

    def _cycle_speed(self) -> None:
        self.speed_mul = {1: 2, 2: 4, 4: 1}[self.speed_mul]
        self.spd_btn.setText(f"⏩{self.speed_mul}×")

    def _verify(self) -> None:
        res = verify_replay(make_merge_sim, self.replay)
        self.verify_lab.setText(f"✅ 一致({res['replayed_score']:,})" if res.get("verified") else f"⚠️ 异常({res.get('reason')})")

    def _sync(self) -> None:
        self.bar.setValue(int(self.player.progress * 1000))
        s = self.player.sim
        self.stat_lab.setText(f"{s.tick}/{self.replay.ticks} · {s.score:,}分")

    def _tick(self) -> None:
        now = time.monotonic()
        raw_dt = min(0.04, max(0.004, now - self._last_t))
        self._last_t = now
        if self.paused or self.player.done:
            self._timer.stop()
            self._sync()
            return
        self._acc += raw_dt * self.speed_mul
        n = 0
        while self._acc >= CFG.FIXED_DT and n < 16 and not self.player.done:
            self.player.step_one_tick()
            self._acc -= CFG.FIXED_DT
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


class MergeLeaderboardDialog(Dialog):
    """局域网多榜（每日 / 每周 / 限时 / 4容器）+ 标准配额 / 纯净零道具分榜切换。"""

    def __init__(self, parent, win) -> None:
        super().__init__(parent, "合成大萌宠 3.0 · 局域网验分榜")
        self.win = win
        self.pure_filter = False
        self.daily = CFG.daily_merge_challenge()
        self.weekly = CFG.weekly_merge_challenge()
        self.base_specs = [
            ("daily",   "📅每日", self.daily["board_key"]),
            ("weekly",  "🏆周赛", self.weekly["board_key"]),
            ("timed",   "⏱️限时", "timed"),
            ("classic", "🏺方缸", "cont:classic"),
            ("pot",     "🪴花盆", "cont:pot"),
            ("hourglass", "⏳沙漏", "cont:hourglass"),
            ("boat",    "⛵小船", "cont:boat"),
        ]
        self.setFixedWidth(610)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("📊 合成大萌宠 3.0 · 局域网排行榜", "dialogTitle"))
        head.addStretch(1)
        self.quota_btn = QPushButton("📦 标准配额榜", self)
        self.quota_btn.setObjectName("tab")
        self.quota_btn.setCheckable(True)
        self.quota_btn.clicked.connect(self._toggle_quota)
        head.addWidget(self.quota_btn)
        head.addWidget(button("🔍验分", "primary", self._verify_cur, 70))
        lay.addLayout(head)

        self.tabs = QTabWidget(self)
        self._hosts: dict[str, QVBoxLayout] = {}
        for k, title, _bk in self.base_specs:
            page = QWidget(self)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(6, 6, 6, 6)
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
        lay.addWidget(self.tabs)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)
        self._verify_cur()

    def _board_key(self, base: str) -> str:
        return f"{base}:{'pure' if self.pure_filter else 'std'}"

    def _toggle_quota(self) -> None:
        self.pure_filter = self.quota_btn.isChecked()
        self.quota_btn.setText("✨ 纯净零道具榜" if self.pure_filter else "📦 标准配额榜")
        self._verify_cur()

    def _verify_cur(self) -> None:
        idx = max(0, min(len(self.base_specs) - 1, self.tabs.currentIndex()))
        bk = self._board_key(self.base_specs[idx][2])
        if hasattr(self.win, "verify_arcade_board"):
            self.win.verify_arcade_board("merge", bk, make_merge_sim, limit=8)
        self._render()

    def _render(self) -> None:
        for k, _t, base_bk in self.base_specs:
            bk = self._board_key(base_bk)
            host = self._hosts[k]
            while host.count():
                w = host.takeAt(0).widget()
                if w is not None:
                    w.deleteLater()
            rows = self.win.arcade_board_rows("merge", bk) if hasattr(self.win, "arcade_board_rows") else []
            if not rows:
                host.addWidget(label("暂无记录，快去合出金豚王抢占榜首！", "hint", center=True))
                host.addStretch(1)
                continue
            for idx, r in enumerate(rows):
                card = QFrame(self)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 6, 10, 6)
                rk = {0: "🥇", 1: "🥈", 2: "🥉"}.get(idx, f"#{idx + 1}")
                vb = {"verified": "✅", "failed": "⚠️"}.get(r.get("verified"), "⏳")
                rl.addWidget(label(f"{rk} {r['nick']}", "section"))
                rl.addWidget(label(f"🏆 {int(r['score']):,}", "cardTitle"))
                rl.addWidget(label(r.get("detail") or "", "faint"), 1)
                rl.addWidget(label(vb, "faint"))
                if r.get("replay"):
                    rl.addWidget(button("▶回放", "", lambda _=False, b=r["replay"], row=r: self._watch(b, row), 62))
                host.addWidget(card)
            host.addStretch(1)

    def _watch(self, blob: str, row: dict) -> None:
        rep = ReplayData.decode_compact(blob)
        if rep is not None:
            MergeReplayDialog(self, rep, title_note=f"· {row.get('nick', '')}", win=self.win).exec()
