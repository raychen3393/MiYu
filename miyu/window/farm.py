"""
密语 · 「🌱 萌宠小农场」主窗口混入模块（挂载到现有局域网事件通道与加密存档，零新 socket）。
  · 软件启动后即加载 farm_model 与 FarmP2PService：即使农场窗口关闭或老板键隐藏，
    主机依然在线充当本机权威偷菜裁判，并自动防抖保存 farm.bin。
  · 聊天系统消息播报遵循设置里的 3 个独立开关：被偷 / 抓贼 / 巨型变异。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer

from ..farm.farm_model import FarmModel
from ..farm.farm_p2p import FarmNetworkAdapter, FarmP2PService

PRESENCE_EVERY = 25.0


class _MiYuFarmAdapter(FarmNetworkAdapter):
    """把 FarmP2PService 适配到 MiYu 主窗口的现有 Core / Store / UI。"""

    def __init__(self, win) -> None:
        self.win = win

    def my_id(self) -> str:
        return str(self.win.me.get("id") or "")

    def my_nick(self) -> str:
        return str(self.win.me.get("nick") or "我")[:20]

    def my_pet_info(self) -> dict:
        g = getattr(self.win, "pet_growth", None)
        pet = getattr(self.win, "pet", None)
        if g is None:
            return {"species": "cat", "name": "萌宠", "level": 1, "wear": []}
        return {
            "species": str(getattr(pet, "species", None) or self.win.fun.get("pet") or "cat"),
            "name": str(getattr(g, "name", "萌宠"))[:10],
            "level": max(1, int(getattr(g, "level", 1) or 1)),
            "wear": list(getattr(g, "wear", ()))[:8],
        }

    def online_peers(self) -> dict[str, dict]:
        peers = getattr(self.win, "peers", None) or {}
        return {
            pid: {"nick": str(p.get("nick") or "好友")[:20], "online": True}
            for pid, p in peers.items()
            if isinstance(p, dict) and p.get("online")
        }

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        if not peer_id or peer_id == self.my_id():
            return False
        core = getattr(self.win, "core", None)
        if core is None:
            return False
        try:
            return bool(core.send_event("dm", peer_id, msg_type, payload))
        except Exception:                               # noqa: BLE001
            return False

    def notify_chat(self, category: str, text: str) -> None:
        self.win._farm_notify_chat(category, text)

    def save_farm_debounced(self) -> None:
        self.win.farm_mark_dirty()

    def on_ui_event(self, event_kind: str, payload: dict) -> None:
        dlg = getattr(self.win, "_farm_dlg", None)
        if dlg is not None:
            try:
                dlg.on_p2p_event(event_kind, payload)
            except Exception:                           # noqa: BLE001
                pass


class FarmMixin:
    """挂载在 MainWindow.TOPICS 中的萌宠小农场联机与持久化混入类。"""

    def _init_farm(self) -> None:
        raw = self.store.load_farm() if getattr(self, "store", None) is not None else {}
        self.farm_model: FarmModel = FarmModel(raw)
        self.farm_adapter = _MiYuFarmAdapter(self)
        self.farm_p2p = FarmP2PService(self.farm_model, self.farm_adapter)
        self._farm_dlg = None
        self._farm_dirty = False
        self._farm_pres_t = 0.0

        self._farm_save_timer = QTimer(self)
        self._farm_save_timer.setSingleShot(True)
        self._farm_save_timer.setInterval(1500)
        self._farm_save_timer.timeout.connect(self.farm_flush_save)

    def farm_mark_dirty(self, immediate: bool = False) -> None:
        self._farm_dirty = True
        if immediate:
            self._farm_save_timer.stop()
            self.farm_flush_save()
        else:
            self._farm_save_timer.start()

    def farm_flush_save(self) -> None:
        if not self._farm_dirty:
            return
        self._farm_dirty = False
        st = getattr(self, "store", None)
        if st is not None and hasattr(st, "save_farm"):
            st.save_farm(self.farm_model.to_dict())

    def _tick_farm(self, now: float) -> None:
        mono = time.monotonic()
        if mono - self._farm_pres_t >= PRESENCE_EVERY:
            self._farm_pres_t = mono
            self.farm_model.check_runtime_clock()
            if self.farm_adapter.online_peers():
                self.farm_p2p.announce_presence()

    def _peer_online_farm(self, pid: str) -> None:
        self.farm_p2p.announce_presence(target_peer=pid)

    def _ev_farm(self, d: dict, name: str, data: dict) -> None:
        pid = d.get("peer")
        if isinstance(pid, str) and isinstance(data, dict):
            self.farm_p2p.on_message(pid, name, data)

    def _save_farm(self) -> dict:
        """账户保存/退出时顺带将农场防抖脏数据立即落盘。"""
        self.farm_flush_save()
        return {}

    def _farm_notify_chat(self, category: str, text: str) -> None:
        """根据用户在设置中开启的 3 个独立通知开关向聊天区推送系统消息。"""
        fun_cfg = getattr(self, "fun", None) or {}
        key_map = {
            "stolen": "farm_notify_stolen",
            "watered": "farm_notify_watered",
            "catch": "farm_notify_catch",
            "giant": "farm_notify_giant",
            "coop": "farm_notify_giant",
            "season": "farm_notify_giant",
        }
        cfg_key = key_map.get(category)
        if cfg_key and not bool(fun_cfg.get(cfg_key, True)):
            return
        conv = getattr(self, "current", None)
        if conv is None or conv.kind == "self":
            conv = getattr(self, "convs", {}).get("lobby")
        if conv is not None and hasattr(self, "_system"):
            self._system(conv, text)

    def show_farm_game(self, visit_peer: str | None = None) -> None:
        from ..farm.farm_widget import FarmDialog
        self.farm_p2p.announce_presence()
        dlg = FarmDialog(self, visit_peer=visit_peer)
        self._farm_dlg = dlg
        try:
            dlg.exec()
        finally:
            self._farm_dlg = None
            self.farm_flush_save()
        self.pet.update()
        if self.desktop_win is not None:
            self.desktop_win.update()
