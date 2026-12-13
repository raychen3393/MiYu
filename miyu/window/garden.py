"""
密语 · 「🌸 萌宠花园岛」主窗口混入模块（挂在现有局域网加密事件通道与加密存档上，零新 socket）。
  · 软件启动就加载存档和联机服务：花园窗口关着时，好友来帮浇水 / 采花粉照样由本机裁判。
  · 花园窗口不阻塞聊天；打开时广播「我在岛上」，关上时广播离岛。
"""
from __future__ import annotations

import random
import time

from PySide6.QtCore import QTimer

from ..garden import garden_config as C
from ..garden.garden_model import GardenModel
from ..garden.garden_p2p import GardenNetworkAdapter, GardenP2PService


class _MiYuGardenAdapter(GardenNetworkAdapter):
    def __init__(self, win) -> None:
        self.win = win

    def my_id(self) -> str:
        return str(self.win.me.get("id") or "")

    def my_nick(self) -> str:
        return str(self.win.me.get("nick") or "我")[:20]

    def my_pet(self) -> str:
        pet = getattr(self.win, "pet", None)
        fun = getattr(self.win, "fun", None) or {}
        return str(getattr(pet, "species", None) or fun.get("pet") or "cat")[:12]

    def online_peers(self) -> dict[str, dict]:
        peers = getattr(self.win, "peers", None) or {}
        return {pid: {"nick": str(p.get("nick") or "好友")[:20]}
                for pid, p in peers.items() if isinstance(p, dict) and p.get("online")}

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        core = getattr(self.win, "core", None)
        if core is None or not peer_id or peer_id == self.my_id():
            return False
        try:
            return bool(core.send_event("dm", peer_id, msg_type, payload))
        except Exception:                               # noqa: BLE001
            return False

    def save_debounced(self) -> None:
        self.win.garden_mark_dirty()

    def on_ui_event(self, kind: str, payload: dict) -> None:
        self.win._garden_ui_event(kind, payload)


class GardenMixin:
    """挂在 MainWindow.TOPICS 里的萌宠花园岛联机与存档。"""

    def _init_garden(self) -> None:
        st = getattr(self, "store", None)
        raw = st.load_garden() if (st is not None and hasattr(st, "load_garden")) else {}
        self.garden_model = GardenModel(raw)
        self.garden_adapter = _MiYuGardenAdapter(self)
        self.garden_p2p = GardenP2PService(self.garden_model, self.garden_adapter)
        self.garden_rng = random.Random()
        self.garden_win = None
        self._garden_dirty = False
        self._garden_move_t = 0.0
        self._garden_emote_t = 0.0
        self._garden_save_timer = QTimer(self)
        self._garden_save_timer.setSingleShot(True)
        self._garden_save_timer.setInterval(1500)
        self._garden_save_timer.timeout.connect(self.garden_flush_save)
        self._garden_snap_timer = QTimer(self)
        self._garden_snap_timer.setSingleShot(True)
        self._garden_snap_timer.setInterval(int(C.SNAP_PUSH_DEBOUNCE * 1000))
        self._garden_snap_timer.timeout.connect(lambda: self.garden_p2p.push_snapshot())

    # ---------------------------------------------------------------- 存档
    def garden_mark_dirty(self, immediate: bool = False) -> None:
        self._garden_dirty = True
        if immediate:
            self._garden_save_timer.stop()
            self.garden_flush_save()
        else:
            self._garden_save_timer.start()

    def garden_flush_save(self) -> None:
        if not self._garden_dirty:
            return
        self._garden_dirty = False
        st = getattr(self, "store", None)
        if st is not None and hasattr(st, "save_garden"):
            st.save_garden(self.garden_model.to_dict())

    def _save_garden(self) -> dict:
        self.garden_flush_save()
        return {}

    # ---------------------------------------------------------------- 钩子
    def _tick_garden(self, now: float) -> None:
        self.garden_p2p.tick()

    def _peer_online_garden(self, pid: str) -> None:
        self.garden_p2p.announce_presence(target=pid)

    def _ev_garden(self, d: dict, name: str, data: dict) -> None:
        pid = d.get("peer")
        if isinstance(pid, str):
            self.garden_p2p.on_message(pid, name, data)

    # ---------------------------------------------------------------- 窗口
    def open_garden(self) -> None:
        from ..garden.garden_window import GardenWindow
        win = self.garden_win
        if win is not None:
            try:
                win.isVisible()
            except RuntimeError:
                win = None
        if win is None:
            win = GardenWindow(self)
            self.garden_win = win
        self.garden_p2p.set_in_island(True)
        win.show()
        win.raise_()
        win.activateWindow()
        if self.garden_model.newbie(time.time()) and not self.garden_model.planted_any:
            win.toast("🌸 欢迎来到花园岛！点自己花圃的空地，种下送你的雏菊种子吧", "big")

    def garden_window_closed(self) -> None:
        self.garden_p2p.set_in_island(False)
        self.garden_win = None
        self.garden_mark_dirty(immediate=True)

    def _garden_ui_event(self, kind: str, payload: dict) -> None:
        gw = self.garden_win
        if gw is None:
            return
        if kind == "toast":
            gw.toast(str(payload.get("text") or ""), str(payload.get("tone") or ""))
        elif kind == "pos":
            gw.mark_peers()
        elif kind in ("roster", "snap"):
            gw.mark_dirty()
            gw.mark_peers()
        elif kind == "emote":
            gw.emote(str(payload.get("pid") or ""), int(payload.get("e") or 0))
        elif kind == "fx":
            me = self.garden_adapter.my_id()
            k = payload.get("kind")
            cell = payload.get("cell") if isinstance(payload.get("cell"), int) else -1
            if k == "watered_by":
                gw.fx({"kind": "pop", "owner": me, "cell": cell, "text": "💧", "tone": ""})
            elif k == "helped":
                gw.fx({"kind": "pop", "owner": payload.get("owner"), "cell": cell,
                       "text": f"💧 +{C.HELP_WATER_REWARD}", "tone": "gold"})
            elif k == "pollen_got":
                gw.fx({"kind": "pop", "owner": payload.get("owner"), "cell": cell, "text": "🐝", "tone": "pink"})
            elif k == "pollen_given":
                gw.fx({"kind": "pop", "owner": me, "cell": cell, "text": f"🐝 +{C.POLLEN_OWNER_REWARD}", "tone": "gold"})
            gw.mark_dirty()

    # ---------------------------------------------------------------- 网页发来的操作
    def garden_move(self, msg: dict) -> None:
        now = time.monotonic()
        if msg.get("mv") and now - self._garden_move_t < 1.0 / C.POS_HZ:
            return
        self._garden_move_t = now
        self.garden_p2p.send_pos(msg)

    def garden_emote(self, e: int) -> None:
        now = time.monotonic()
        if now - self._garden_emote_t < 0.6:
            return
        self._garden_emote_t = now
        self.garden_p2p.send_emote(e)

    def _garden_changed(self) -> None:
        self.garden_mark_dirty()
        if self.garden_p2p.in_island:
            self._garden_snap_timer.start()
        if self.garden_win is not None:
            self.garden_win.mark_dirty()

    def _garden_say(self, text: str, tone: str = "") -> None:
        if self.garden_win is not None and text:
            self.garden_win.toast(text, tone)

    def _garden_pop(self, cell: int, text: str, tone: str = "") -> None:
        if self.garden_win is not None:
            self.garden_win.fx({"kind": "pop", "owner": self.garden_adapter.my_id(), "cell": cell, "text": text, "tone": tone})

    def _garden_after_harvest(self, extra: dict) -> None:
        m = self.garden_model
        cell = extra.get("cell", -1)
        sid = extra.get("item", "|").split("|")[0]
        sp = C.SPECIES.get(sid) or {}
        self._garden_pop(cell, f"+{sp.get('exp', 0)} 经验", "")
        for h in extra.get("hybrids") or []:
            how = "相邻的花杂交" if h.get("how") == "adjacent" else "授粉"
            self._garden_say(f"🎁 {how}成功！得到一颗杂交种子，种出来才知道是什么", "big")
        for sid in extra.get("magic") or []:
            fb = m.first_breeders.get(sid)
            first = fb and fb.get("pid") == self.garden_adapter.my_id()
            self._garden_say(f"✨ 收获了魔法植物「{C.SPECIES[sid]['name']}」" + ("，你是全岛第一位培育者！" if first else "！"), "big")
            if first:
                self.garden_p2p.announce_presence()
        for lv in extra.get("levels") or []:
            self._garden_say(f"🎉 升到 Lv.{lv}！花圃现在有 {m.plot_count} 格", "big")
        if extra.get("levels"):
            self.garden_p2p.announce_presence()

    def garden_act(self, msg: dict) -> None:
        m = self.garden_model
        p2p = self.garden_p2p
        op = msg.get("op")
        me = self.garden_adapter.my_id()
        nick = self.garden_adapter.my_nick()
        now = time.time()
        if op == "plant":
            ok, why, _ = m.plant(msg["cell"], msg.get("key", ""), msg.get("h", -1), now=now)
            if ok:
                self._garden_pop(msg["cell"], "🌱")
                self._garden_changed()
            else:
                self._garden_say(why, "warn")
        elif op == "water":
            owner = msg.get("owner")
            if owner == me:
                ok, why, _ = m.water(msg["cell"], now=now)
                if ok:
                    self._garden_pop(msg["cell"], "💧")
                    self._garden_changed()
                else:
                    self._garden_say(why, "warn")
            else:
                ok, why = p2p.request_water(owner, msg["cell"])
                if not ok:
                    self._garden_say(why, "warn")
        elif op == "harvest":
            ok, why, extra = m.harvest(msg["cell"], now=now, rng=self.garden_rng, me=me, nick=nick)
            if ok:
                self._garden_say(why, "good")
                self._garden_after_harvest(extra)
                self._garden_changed()
            else:
                self._garden_say(why, "warn")
        elif op == "harvest_all":
            res = m.harvest_all(now=now, rng=self.garden_rng, me=me, nick=nick)
            if not res:
                self._garden_say("还没有开花的植物", "warn")
                return
            self._garden_say(f"🧺 收获了 {len(res)} 株，去背包的花篮里卖掉或者留种吧", "good")
            for _msg, extra in res:
                self._garden_after_harvest(extra)
            self._garden_changed()
        elif op == "remove":
            ok, why, _ = m.remove(msg["cell"])
            self._garden_say(why, "" if ok else "warn")
            if ok:
                self._garden_changed()
        elif op == "pollen":
            ok, why = p2p.request_pollen(msg["owner"], msg["cell"])
            if not ok:
                self._garden_say(why, "warn")
        elif op == "pollinate":
            ok, why, extra = m.pollinate(msg["cell"], msg["i"], now=now, rng=self.garden_rng)
            if ok:
                self._garden_say(why, "big" if extra.get("ok") else "")
                self._garden_pop(msg["cell"], "🐝✨" if extra.get("ok") else "🐝")
                self._garden_changed()
            else:
                self._garden_say(why, "warn")
        elif op == "water_all":
            n = m.water_all(now=now)
            self._garden_say(f"💧 浇了 {n} 株" if n else "没有需要浇水的植物", "good" if n else "")
            if n:
                self._garden_changed()
        elif op == "sell":
            ok, why, _ = m.sell(msg["item"])
            self._garden_say(why, "good" if ok else "warn")
            if ok:
                self._garden_changed()
        elif op == "sell_all":
            cnt, total = m.sell_all()
            self._garden_say(f"💰 卖出 {cnt} 件，得到 {total} 花露" if cnt else "花篮里没有可以卖的（稀有的会留着）",
                             "good" if cnt else "")
            if cnt:
                self._garden_changed()
        elif op == "keep":
            ok, why, _ = m.keep_seed(msg["item"])
            self._garden_say(why, "good" if ok else "warn")
            if ok:
                self._garden_changed()
        elif op == "buy":
            ok, why, _ = m.buy(msg["sp"], msg.get("col", ""), msg.get("n", 1))
            self._garden_say(why, "good" if ok else "warn")
            if ok:
                self._garden_changed()
        elif op == "expand":
            ok, why, _ = m.buy_expand()
            self._garden_say(why, "good" if ok else "warn")
            if ok:
                self._garden_changed()
