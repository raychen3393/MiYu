"""
「🌸 萌宠花园岛」窗口：3D 花园舞台（不可用时换成提示面板），不阻塞聊天，可以一边聊一边种花。
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from ..dialogs import Dialog
from ..ui import button, label
from . import garden_config as C
from .garden_canvas3d import create_garden_stage, garden3d_available
from .garden_scene import build_state, peers_list

STATE_MS = 1000         # 整份状态最多 1 秒推一次（有变化时立刻推）
PEERS_MS = 100          # 别人的位置 10 Hz


class _Unavailable(QWidget):
    """3D 花园打不开时的提示面板：照样能一键浇水 / 收获 / 卖出，好友照样能来帮浇水、采花粉。"""

    def __init__(self, gw: "GardenWindow", reason: str) -> None:
        super().__init__(gw)
        self.gw = gw
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.addStretch(1)
        card = QFrame(self)
        card.setObjectName("plainCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(26, 22, 26, 22)
        cl.setSpacing(10)
        t = label("🌸 这台电脑暂时打不开 3D 花园岛", "dialogTitle", wrap=True)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(t)
        r = label(f"原因：{reason}", "cardTitle", wrap=True)
        r.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(r)
        self.summary = label("", "faint", wrap=True)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.summary)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("🔄 重试 3D", "primary", gw.retry_3d))
        row.addWidget(button("💧 一键浇水", "", lambda: gw.act({"t": "act", "op": "water_all"})))
        row.addWidget(button("🧺 一键收获", "", lambda: gw.act({"t": "act", "op": "harvest_all"})))
        row.addWidget(button("💰 一键卖出", "", lambda: gw.act({"t": "act", "op": "sell_all"})))
        row.addStretch(1)
        cl.addLayout(row)
        self.note = label("", "faint", wrap=True)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.note)
        outer.addWidget(card)
        outer.addStretch(1)

    def refresh(self) -> None:
        m = self.gw.w.garden_model
        now = time.time()
        from .garden_model import plant_stage
        grown = sum(1 for p in m.plots if p is not None and plant_stage(p, now) >= C.STAGES)
        growing = sum(1 for p in m.plots if p is not None) - grown
        self.summary.setText(f"Lv.{m.level} · 💧{m.dew} 花露 · 花圃 {m.plot_count} 格：{growing} 株在长，{grown} 株开花了 · "
                             f"花篮 {sum(m.basket.values())} 件")

    def toast(self, text: str, tone: str = "") -> None:
        self.note.setText(text)


class GardenWindow(Dialog):
    def __init__(self, w) -> None:
        super().__init__(w, "萌宠花园岛 · 密语")
        self.w = w
        self.setModal(False)
        self.resize(1180, 760)
        self.setMinimumSize(860, 560)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stage = None
        self.fallback: _Unavailable | None = None
        self._state_dirty = True
        self._peers_dirty = True
        self._last_push = 0.0
        self._build_view()
        self.state_timer = QTimer(self)
        self.state_timer.timeout.connect(self._tick_state)
        self.state_timer.start(250)
        self.peers_timer = QTimer(self)
        self.peers_timer.timeout.connect(self._tick_peers)
        self.peers_timer.start(PEERS_MS)

    # ---------------------------------------------------------------- 画面
    def _build_view(self) -> None:
        stage = create_garden_stage(self.w, self)
        if stage is None:
            _ok, why = garden3d_available(self.w)
            self._show_fallback(why or "3D 画面暂不可用")
            return
        self.stage = stage
        stage.act_requested.connect(self.act)
        stage.move_requested.connect(self.w.garden_move)
        stage.emote_requested.connect(self.w.garden_emote)
        stage.fell_back.connect(self._show_fallback)
        stage.ready.connect(self.mark_dirty)
        self.stack.addWidget(stage)
        self.stack.setCurrentWidget(stage)

    def _show_fallback(self, reason: str) -> None:
        if self.stage is not None:
            self.stack.removeWidget(self.stage)
            self.stage.deleteLater()
            self.stage = None
        if self.fallback is None:
            self.fallback = _Unavailable(self, reason)
            self.stack.addWidget(self.fallback)
        self.stack.setCurrentWidget(self.fallback)
        self.fallback.refresh()

    def retry_3d(self) -> None:
        if self.fallback is not None:
            self.stack.removeWidget(self.fallback)
            self.fallback.deleteLater()
            self.fallback = None
        self._build_view()
        self.mark_dirty()

    # ---------------------------------------------------------------- 推送
    def mark_dirty(self) -> None:
        self._state_dirty = True

    def mark_peers(self) -> None:
        self._peers_dirty = True

    def _tick_state(self) -> None:
        now = time.monotonic()
        if not (self._state_dirty or now - self._last_push >= STATE_MS / 1000):
            return
        self._state_dirty = False
        self._last_push = now
        if self.stage is not None:
            first = not getattr(self, "_sent_catalog", False)
            st = build_state(self.w.garden_model, self.w.garden_p2p, me=self.w.garden_adapter.my_id(),
                             nick=self.w.garden_adapter.my_nick(), pet=self.w.garden_adapter.my_pet(),
                             with_catalog=True)
            self.stage.push_state(st, force=first)
            self._sent_catalog = True
        elif self.fallback is not None:
            self.fallback.refresh()

    def _tick_peers(self) -> None:
        if self._peers_dirty and self.stage is not None:
            self._peers_dirty = False
            self.stage.push_peers(peers_list(self.w.garden_p2p))

    def toast(self, text: str, tone: str = "") -> None:
        if self.stage is not None:
            self.stage.toast(text, tone)
        elif self.fallback is not None:
            self.fallback.toast(text, tone)

    def fx(self, e: dict) -> None:
        if self.stage is not None:
            self.stage.fx(e)

    def emote(self, pid: str, e: int) -> None:
        if self.stage is not None:
            self.stage.emote(pid, e)

    def act(self, msg: dict) -> None:
        self.w.garden_act(msg)
        self.mark_dirty()

    # ---------------------------------------------------------------- 窗口
    def set_paused(self, paused: bool) -> None:
        if self.stage is not None:
            self.stage.set_paused(paused)

    def boss_pause(self) -> None:
        """老板键藏窗口时停止 3D 渲染（人还算在岛上，好友照样能来帮浇水）。"""
        self.set_paused(True)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.set_paused(False)

    def closeEvent(self, e) -> None:
        self.state_timer.stop()
        self.peers_timer.stop()
        self.w.garden_window_closed()
        super().closeEvent(e)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            return                                   # Esc 留给网页关菜单，不关窗口
        super().keyPressEvent(e)

    def reject(self) -> None:
        self.close()
