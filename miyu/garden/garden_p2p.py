"""
「🌸 萌宠花园岛」局域网联机（去中心化：不设主机，谁的花圃谁做主；零 Qt、零新 socket）。

· 所有消息都走 MiYu 现有的端到端加密私聊事件（适配器 GardenNetworkAdapter），旧版本遇到不认识的事件自动忽略。
· 进岛的人互相直连：角色位置每秒最多 8 次、只发给也在岛上的人；花圃变化时推快照。
· 别人对你花圃的操作（帮浇水、采花粉）都发请求到你的电脑，由你的电脑判定后回复；先到先得。
· 每条消息都带 pv 协议版本号并按好友限频，非法或超频的直接丢弃。
"""
from __future__ import annotations

import collections
import math
import time
from typing import Any

from . import garden_config as C
from .garden_model import GardenModel, clean_snapshot

EV_PRES = "gd_pres"                 # 我在不在岛上 + 等级 / 宠物 / 首位培育者
EV_POS = "gd_pos"                   # 角色位置（锚定在最近的花圃上）
EV_EMOTE = "gd_emo"                 # 头顶表情
EV_SNAP_REQ = "gd_snap_req"         # 请对方发一份花圃快照
EV_SNAP = "gd_snap"                 # 花圃快照（主动推送或应请求）
EV_WATER_REQ = "gd_water_req"       # 请求帮对方浇水（对方电脑裁判）
EV_WATER_RESP = "gd_water_resp"
EV_POLLEN_REQ = "gd_pollen_req"     # 请求采对方一株花的花粉（对方电脑裁判）
EV_POLLEN_RESP = "gd_pollen_resp"

ALL_GARDEN_EVENTS: tuple[str, ...] = (EV_PRES, EV_POS, EV_EMOTE, EV_SNAP_REQ, EV_SNAP,
                                      EV_WATER_REQ, EV_WATER_RESP, EV_POLLEN_REQ, EV_POLLEN_RESP)
POS_LIMIT = 40.0                    # 坐标绝对值上限（岛半径约 11）


class GardenNetworkAdapter:
    """挂到 MiYu 现有加密通道的适配器（测试里可以换成假的）。"""

    def my_id(self) -> str:
        return ""

    def my_nick(self) -> str:
        return "我"

    def my_pet(self) -> str:
        return "cat"

    def online_peers(self) -> dict[str, dict]:
        """{peer_id: {"nick": str}}，只含在线的人。"""
        return {}

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        return False

    def save_debounced(self) -> None:
        """花园存档有变化，防抖保存。"""

    def on_ui_event(self, kind: str, payload: dict) -> None:
        """通知打开着的花园窗口（toast / roster / pos / emote / snap / fx）。"""


class _RateLimiter:
    def __init__(self, window: float = C.RATE_LIMIT_WINDOW_S) -> None:
        self.window = float(window)
        self._hits: dict[tuple[str, str], collections.deque] = {}

    def allow(self, pid: str, ev: str, limit: int, now: float) -> bool:
        dq = self._hits.setdefault((pid, ev), collections.deque())
        while dq and dq[0] < now - self.window:
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        return True


def _finite(v: Any, lim: float = POS_LIMIT) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    x = float(v)
    if not math.isfinite(x) or abs(x) > lim:
        return None
    return x


def clean_pos(data: Any) -> dict | None:
    """校验角色位置：a = 锚点（某块花圃主人的 id，空串 = 岛中心），x / z = 相对锚点的坐标，ry 朝向，mv 是否在走。"""
    if not isinstance(data, dict):
        return None
    x, z = _finite(data.get("x")), _finite(data.get("z"))
    ry = _finite(data.get("ry"), 100.0)
    if x is None or z is None or ry is None:
        return None
    a = data.get("a")
    if not isinstance(a, str) or len(a) > 80:
        a = ""
    return {"a": a, "x": round(x, 3), "z": round(z, 3), "ry": round(ry, 3), "mv": 1 if data.get("mv") else 0}


class GardenP2PService:
    """花园联机状态机：谁在岛上、角色位置、好友花圃快照、帮浇水 / 采花粉的请求与裁判。"""

    def __init__(self, model: GardenModel, adapter: GardenNetworkAdapter) -> None:
        self.model = model
        self.adapter = adapter
        self.in_island = False                      # 我的花园窗口开着
        self.islanders: dict[str, dict] = {}        # pid -> {nick, lv, pet, in, seen}
        self.positions: dict[str, dict] = {}        # pid -> {a, x, z, ry, mv, t}
        self.snaps: dict[str, dict] = {}            # pid -> 清洗后的快照（在线的人）
        self.pending: dict[tuple[str, str, int], float] = {}   # (类型, 主人, 格) -> 发出时刻
        self._rl = _RateLimiter()
        self._last_pres = 0.0
        self._last_push = -1e9                      # 上次群发快照的时刻
        self._push_due = False                      # 有一份快照因为太密被合并，等心跳补发
        self._pres_sent: dict[str, float] = {}      # pid -> 上次给 TA 发存在感的时刻
        self._pres_due: set[str] = set()            # 因为太密还欠着一条存在感的人

    # ---------------------------------------------------------------- 工具
    def _payload(self, **kw) -> dict:
        return {"pv": C.P2P_PROTOCOL_VERSION, **kw}

    def _ui(self, ev: str, **payload) -> None:
        try:
            self.adapter.on_ui_event(ev, payload)
        except Exception:                               # noqa: BLE001
            pass

    def _toast(self, text: str, tone: str = "") -> None:
        self._ui("toast", text=text, tone=tone)

    def _send(self, pid: str, ev: str, payload: dict) -> bool:
        if not pid or pid == self.adapter.my_id():
            return False
        try:
            return bool(self.adapter.send_to_peer(pid, ev, payload))
        except Exception:                               # noqa: BLE001
            return False

    def online_islanders(self, mono: float | None = None) -> list[str]:
        """此刻也在岛上的在线好友（按 id 排序，大家排出来的顺序一样）。"""
        t = time.monotonic() if mono is None else float(mono)
        online = self.adapter.online_peers()
        me = self.adapter.my_id()
        return sorted(pid for pid, d in self.islanders.items()
                      if pid in online and pid != me and d.get("in") and t - d.get("seen", 0) < C.PRESENCE_STALE)

    def garden_peers(self, mono: float | None = None) -> list[str]:
        """在线、而且在岛上或者种过花的好友（花圃会摆到岛上），按 id 排序。"""
        t = time.monotonic() if mono is None else float(mono)
        online = self.adapter.online_peers()
        me = self.adapter.my_id()
        return sorted(pid for pid, d in self.islanders.items()
                      if pid in online and pid != me and (d.get("in") or d.get("pl"))
                      and t - d.get("seen", 0) < C.PRESENCE_STALE)

    def nick_of(self, pid: str) -> str:
        d = self.islanders.get(pid)
        if d and d.get("nick"):
            return str(d["nick"])
        p = self.adapter.online_peers().get(pid)
        if isinstance(p, dict) and p.get("nick"):
            return str(p["nick"])[:20]
        snap = self.snaps.get(pid) or self.model.cache.get(pid)
        return str((snap or {}).get("nick") or "好友")[:20]

    # ---------------------------------------------------------------- 主动发送
    def presence_payload(self) -> dict:
        return self._payload(**{"in": self.in_island, "pl": self.model.planted_any,
                                "nick": self.adapter.my_nick()[:20], "lv": self.model.level,
                                "pet": self.adapter.my_pet()[:12],
                                "fb": {k: dict(v) for k, v in self.model.first_breeders.items()}})

    def announce_presence(self, target: str | None = None, *, mono: float | None = None) -> int:
        """告诉别人我在不在岛上。给同一个人发得太密时先记下来，由 tick() 补发最新状态——
        对方限频会丢掉太密的消息，「我离岛了」这种状态变化不能丢。"""
        t = time.monotonic() if mono is None else float(mono)
        if target is None:
            self._last_pres = t
        data = self.presence_payload()
        n = 0
        for pid in ([target] if target else list(self.adapter.online_peers())):
            if t - self._pres_sent.get(pid, -1e9) < C.PRES_MIN_GAP:
                self._pres_due.add(pid)
                continue
            self._pres_sent[pid] = t
            self._pres_due.discard(pid)
            n += bool(self._send(pid, EV_PRES, data))
        return n

    def set_in_island(self, on: bool, *, mono: float | None = None) -> None:
        on = bool(on)
        if on == self.in_island:
            return
        self.in_island = on
        if not on:
            self.positions.clear()
        self.announce_presence(mono=mono)
        if on:
            for pid in self.garden_peers(mono):
                self._send(pid, EV_SNAP_REQ, self._payload())
            self.push_snapshot(mono=mono)

    def tick(self, *, mono: float | None = None) -> None:
        t = time.monotonic() if mono is None else float(mono)
        if t - self._last_pres >= C.PRESENCE_EVERY and self.adapter.online_peers():
            self.announce_presence(mono=t)
        for key, t0 in list(self.pending.items()):
            if t - t0 > C.REQUEST_TIMEOUT:
                del self.pending[key]
                self._toast("对方没有回应，可能刚刚离开了", "warn")
        stale = [pid for pid, p in self.positions.items() if t - p.get("t", 0) > C.PRESENCE_STALE]
        for pid in stale:
            del self.positions[pid]
        if self._push_due and t - self._last_push >= C.SNAP_MIN_GAP:
            self.push_snapshot(mono=t)
        online = self.adapter.online_peers() if self._pres_due else {}
        for pid in list(self._pres_due):
            if pid not in online:
                self._pres_due.discard(pid)
            elif t - self._pres_sent.get(pid, -1e9) >= C.PRES_MIN_GAP:
                self.announce_presence(target=pid, mono=t)

    def send_pos(self, pos: dict, *, mono: float | None = None) -> int:
        """把自己的位置发给岛上的人（调用方负责限频）。"""
        if not self.in_island:
            return 0
        p = clean_pos(pos)
        if p is None:
            return 0
        data = self._payload(**p)
        return sum(1 for pid in self.online_islanders(mono) if self._send(pid, EV_POS, data))

    def send_emote(self, e: int, *, mono: float | None = None) -> int:
        if not (isinstance(e, int) and 0 <= e < len(C.EMOTES)) or not self.in_island:
            return 0
        data = self._payload(e=e)
        return sum(1 for pid in self.online_islanders(mono) if self._send(pid, EV_EMOTE, data))

    def push_snapshot(self, target: str | None = None, *, mono: float | None = None) -> int:
        """推一份花圃快照：给指定的人，或者给此刻在岛上的人（只有他们看得到我的花圃变化）。

        群发太密（对方限频每秒 3 份）时不立刻发，记下来由 tick() 在间隔够了之后补发最新的一份，
        这样快照永远不会因为被对方丢弃而停在旧样子。"""
        if target is None:
            t = time.monotonic() if mono is None else float(mono)
            if t - self._last_push < C.SNAP_MIN_GAP:
                self._push_due = True
                return 0
            self._last_push, self._push_due = t, False
        snap = self.model.snapshot(nick=self.adapter.my_nick(), pet=self.adapter.my_pet())
        peers = [target] if target else self.online_islanders(mono)
        return sum(1 for pid in peers if self._send(pid, EV_SNAP, snap))

    def request_water(self, owner: str, cell: int, *, mono: float | None = None) -> tuple[bool, str]:
        t = time.monotonic() if mono is None else float(mono)
        if owner not in self.adapter.online_peers():
            return False, "对方不在线，暂时不能帮浇"
        snap = self.snaps.get(owner)
        plots = (snap or {}).get("plots") or []
        if not (isinstance(cell, int) and 0 <= cell < len(plots)) or plots[cell] is None:
            return False, "那块地是空的"
        if not self.model.can_help_water():
            return False, f"今天已经帮浇 {C.HELP_WATER_MAX} 次了，明天再来"
        key = ("w", owner, cell)
        if key in self.pending:
            return False, "正在等对方回应"
        self.pending[key] = t
        self._send(owner, EV_WATER_REQ, self._payload(cell=cell, sid=plots[cell]["id"]))
        return True, ""

    def request_pollen(self, owner: str, cell: int, *, mono: float | None = None) -> tuple[bool, str]:
        t = time.monotonic() if mono is None else float(mono)
        if owner not in self.adapter.online_peers():
            return False, "对方不在线，暂时不能采花粉"
        snap = self.snaps.get(owner)
        plots = (snap or {}).get("plots") or []
        if not (isinstance(cell, int) and 0 <= cell < len(plots)) or plots[cell] is None:
            return False, "那块地是空的"
        if not C.is_breedable(plots[cell]["sp"]):
            return False, "果蔬没有花粉"
        ok, why = self.model.can_take_pollen()
        if not ok:
            return False, why
        key = ("p", owner, cell)
        if key in self.pending:
            return False, "正在等对方回应"
        self.pending[key] = t
        self._send(owner, EV_POLLEN_REQ, self._payload(cell=cell, sid=plots[cell]["id"]))
        return True, ""

    # ---------------------------------------------------------------- 收消息
    def on_message(self, pid: str, ev: str, data: Any, *, mono: float | None = None, now: float | None = None) -> bool:
        """处理一条花园事件，返回是否被接受。"""
        t = time.monotonic() if mono is None else float(mono)
        wall = time.time() if now is None else float(now)
        if not isinstance(pid, str) or not pid or pid == self.adapter.my_id():
            return False
        if not isinstance(data, dict) or data.get("pv") != C.P2P_PROTOCOL_VERSION:
            return False
        if not self._rl.allow(pid, ev, C.RATE_LIMITS.get(ev, 4), t):
            return False
        fn = {
            EV_PRES: self._on_pres, EV_POS: self._on_pos, EV_EMOTE: self._on_emote,
            EV_SNAP_REQ: self._on_snap_req, EV_SNAP: self._on_snap,
            EV_WATER_REQ: self._on_water_req, EV_WATER_RESP: self._on_water_resp,
            EV_POLLEN_REQ: self._on_pollen_req, EV_POLLEN_RESP: self._on_pollen_resp,
        }.get(ev)
        if fn is None:
            return False
        return bool(fn(pid, data, t, wall))

    def _on_pres(self, pid: str, d: dict, t: float, wall: float) -> bool:
        was_in = bool(self.islanders.get(pid, {}).get("in"))
        now_in = bool(d.get("in"))
        lv = d.get("lv")
        self.islanders[pid] = {
            "nick": str(d.get("nick") or "好友")[:20], "pet": str(d.get("pet") or "cat")[:12],
            "lv": int(lv) if isinstance(lv, int) and 1 <= lv <= C.MAX_LEVEL else 1, "in": now_in, "seen": t,
            "pl": bool(d.get("pl")),
        }
        fb = d.get("fb")
        changed = False
        if isinstance(fb, dict):
            for sid, rec in list(fb.items())[:8]:
                changed |= self.model.merge_first_breeder(sid, rec)
        if changed:
            self.adapter.save_debounced()
        if not now_in:
            self.positions.pop(pid, None)
        if self.in_island and (now_in or d.get("pl")) and pid not in self.snaps:
            self._send(pid, EV_SNAP_REQ, self._payload())
        if now_in and not was_in and self.in_island:
            self.announce_presence(target=pid, mono=t)
            self._toast(f"🌸 {self.islanders[pid]['nick']} 来到了花园岛")
        elif was_in and not now_in and self.in_island:
            self._toast(f"👋 {self.islanders[pid]['nick']} 离开了花园岛")
        self._ui("roster")
        return True

    def _on_pos(self, pid: str, d: dict, t: float, wall: float) -> bool:
        if not self.in_island or not self.islanders.get(pid, {}).get("in"):
            return False
        p = clean_pos(d)
        if p is None:
            return False
        p["t"] = t
        self.positions[pid] = p
        self._ui("pos")
        return True

    def _on_emote(self, pid: str, d: dict, t: float, wall: float) -> bool:
        e = d.get("e")
        if not self.in_island or not (isinstance(e, int) and not isinstance(e, bool) and 0 <= e < len(C.EMOTES)):
            return False
        self._ui("emote", pid=pid, e=e)
        return True

    def _on_snap_req(self, pid: str, d: dict, t: float, wall: float) -> bool:
        if not (self.in_island or self.model.planted_any):
            return False
        self.push_snapshot(pid)
        return True

    def _on_snap(self, pid: str, d: dict, t: float, wall: float) -> bool:
        snap = clean_snapshot(d, now=wall)
        if snap is None:
            return False
        self.snaps[pid] = snap
        self.model.remember_snapshot(pid, snap)
        self.adapter.save_debounced()
        self._ui("snap", pid=pid)
        return True

    def _on_water_req(self, pid: str, d: dict, t: float, wall: float) -> bool:
        cell, sid = d.get("cell"), d.get("sid")
        if not (isinstance(cell, int) and not isinstance(cell, bool) and isinstance(sid, str)):
            return False
        ok, why = self.model.apply_friend_water(cell, sid, now=wall)
        self._send(pid, EV_WATER_RESP, self._payload(cell=cell, ok=ok, why=why[:40]))
        if ok:
            self.adapter.save_debounced()
            self._ui("fx", kind="watered_by", cell=cell, pid=pid)
            self._toast(f"💧 {self.nick_of(pid)} 帮你浇了水，这一阶段长得快 30%")
            self.push_snapshot()
        return True

    def _on_water_resp(self, pid: str, d: dict, t: float, wall: float) -> bool:
        cell = d.get("cell")
        if self.pending.pop(("w", pid, cell), None) is None:
            return False
        if d.get("ok"):
            got = self.model.note_help_water(now=wall)
            self.adapter.save_debounced()
            self._ui("fx", kind="helped", owner=pid, cell=cell)
            self._toast(f"💧 帮 {self.nick_of(pid)} 浇好了水" + (f"，得到 {C.HELP_WATER_REWARD} 花露" if got else ""))
        else:
            self._toast(f"没浇成：{str(d.get('why') or '对方拒绝了')[:40]}", "warn")
        return True

    def _on_pollen_req(self, pid: str, d: dict, t: float, wall: float) -> bool:
        cell, sid = d.get("cell"), d.get("sid")
        if not (isinstance(cell, int) and not isinstance(cell, bool) and isinstance(sid, str)):
            return False
        ok, why, extra = self.model.give_pollen(cell, sid, pid, now=wall)
        self._send(pid, EV_POLLEN_RESP, self._payload(cell=cell, ok=ok, why=why[:40], **extra))
        if ok:
            self.adapter.save_debounced()
            self._toast(f"🐝 {self.nick_of(pid)} 采走了一份花粉，你得到 {C.POLLEN_OWNER_REWARD} 花露")
            self._ui("fx", kind="pollen_given", cell=cell, pid=pid)
        return True

    def _on_pollen_resp(self, pid: str, d: dict, t: float, wall: float) -> bool:
        cell = d.get("cell")
        if self.pending.pop(("p", pid, cell), None) is None:
            return False
        if d.get("ok"):
            sid, col = d.get("sp"), d.get("col")
            if not C.is_breedable(sid):
                return False
            if self.model.add_pollen(sid, str(col or ""), pid, self.nick_of(pid), now=wall):
                self.adapter.save_debounced()
                self._ui("fx", kind="pollen_got", owner=pid, cell=cell)
                self._toast(f"🐝 采到一份{C.display_name(sid, col)}花粉，去给自己开花的花授粉吧")
            else:
                self._toast("花粉袋装不下了", "warn")
        else:
            self._toast(f"没采到：{str(d.get('why') or '对方拒绝了')[:40]}", "warn")
        return True
