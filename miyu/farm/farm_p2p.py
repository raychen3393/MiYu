"""
「🌱 萌宠小农场」局域网 P2P 偷菜、好友状态、每周赛季榜与合作订单协议层（严格零 Qt、零新建 socket）。

所有网络收发均通过抽象适配器 FarmNetworkAdapter 挂载到 MiYu 现有的端到端加密事件通道，
不新增 socket、不新增密钥、不改动自动更新 Ed25519 签名代码。
"""
from __future__ import annotations

import collections
import threading
import time
from typing import Any

from . import farm_config as CFG
from .farm_model import FarmModel

# 协议事件名（全部走 MiYu 现有 DM 加密事件，旧客户端遇到不认识事件自动忽略）
EV_PRES = "farm_pres"               # 轻量农场存在感 + 可偷红点数 + 本周赛季/合作进度
EV_SNAP_REQ = "farm_snap_req"       # 请求查看对方农场脱敏快照
EV_SNAP_RESP = "farm_snap_resp"     # 回传脱敏快照
EV_STEAL_REQ = "farm_steal_req"     # 请求偷菜/采露珠（主人端串行原子裁判）
EV_STEAL_RESP = "farm_steal_resp"   # 主人端回传偷菜结果或被看门宠抓获赔偿
EV_WATER_REQ = "farm_water_req"     # 请求帮好友浇水（主人端串行原子裁判）
EV_WATER_RESP = "farm_water_resp"   # 主人端回传帮浇结果
EV_NEWS = "farm_news"               # 巨型/稀有变异/合作达成等动态推送
EV_COOP_PUSH = "farm_coop_push"     # 提交办公室合作订单后立即同步贡献

ALL_FARM_EVENTS: tuple[str, ...] = (
    EV_PRES, EV_SNAP_REQ, EV_SNAP_RESP, EV_STEAL_REQ, EV_STEAL_RESP,
    EV_WATER_REQ, EV_WATER_RESP, EV_NEWS, EV_COOP_PUSH,
)


class FarmNetworkAdapter:
    """挂载到 MiYu 现有局域网消息通道的抽象适配器（零 socket，方便单元测试 mock）。"""

    def my_id(self) -> str:
        return ""

    def my_nick(self) -> str:
        return "我"

    def my_pet_info(self) -> dict:
        return {"species": "cat", "name": "萌宠", "level": 1, "wear": []}

    def online_peers(self) -> dict[str, dict]:
        """返回 {peer_id: {"nick": str, "online": True}}。"""
        return {}

    def peer_nick(self, peer_id: str) -> str:
        p = self.online_peers().get(peer_id)
        return str(p.get("nick") or "好友")[:20] if isinstance(p, dict) else "好友"

    def is_peer_online(self, peer_id: str) -> bool:
        p = self.online_peers().get(peer_id)
        return bool(isinstance(p, dict) and p.get("online", True))

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        return False

    def broadcast(self, msg_type: str, payload: dict) -> int:
        sent = 0
        me = self.my_id()
        for pid in list(self.online_peers().keys()):
            if pid != me and self.send_to_peer(pid, msg_type, payload):
                sent += 1
        return sent

    def notify_chat(self, category: str, text: str) -> None:
        """向聊天区推送系统消息；category ∈ ('stolen', 'catch', 'giant', 'coop', 'season')。"""

    def save_farm_debounced(self) -> None:
        """触发防抖加密存档。"""

    def on_ui_event(self, event_kind: str, payload: dict) -> None:
        """通知当前打开的农场窗口刷新或播放动画。"""


class _RateLimiter:
    """按 (peer_id, msg_type) 的滑动窗口限频器，防止刷包/洪水攻击。"""

    def __init__(self, window_s: float = CFG.RATE_LIMIT_WINDOW_S) -> None:
        self.window_s = float(window_s)
        self._hits: dict[tuple[str, str], collections.deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, peer_id: str, msg_type: str, max_calls: int, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else float(now)
        key = (peer_id, msg_type)
        with self._lock:
            dq = self._hits.setdefault(key, collections.deque())
            cutoff = t - self.window_s
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= max_calls:
                return False
            dq.append(t)
            return True


class FarmP2PService:
    """萌宠小农场局域网联机协议状态机（本机权威裁判 + 好友抽屉 + 赛季榜 + 合作订单同步）。"""

    def __init__(self, model: FarmModel, adapter: FarmNetworkAdapter) -> None:
        self.model = model
        self.adapter = adapter
        self._rl = _RateLimiter()
        self._state_lock = threading.Lock()

        # peer_id -> {pid, nick, lv, stealable, ts, seen, title, pet, decor_cnt}
        self.peer_farms: dict[str, dict] = {}
        # peer_id -> 最新脱敏快照 (FARM_SNAP_RESP)
        self.snapshots: dict[str, dict] = {}
        # week -> {peer_id: {wk, pid, nick, lv, gold, giant, steal, guard, ts}}
        self.season_records: dict[str, dict[str, dict]] = {}
        self._last_peer_clock_check = 0.0
        self._seen_news: collections.deque[str] = collections.deque(maxlen=64)

    # ---------------------------------------------------------------- 协议版本校验与限频
    @staticmethod
    def _valid_pv(data: Any) -> bool:
        return isinstance(data, dict) and data.get("pv") == CFG.P2P_PROTOCOL_VERSION

    def _rate_limit_for(self, msg_type: str) -> int:
        if msg_type == EV_SNAP_REQ:
            return CFG.RATE_LIMIT_MAX_SNAP
        if msg_type == EV_STEAL_REQ:
            return CFG.RATE_LIMIT_MAX_STEAL
        if msg_type == EV_WATER_REQ:
            return CFG.RATE_LIMIT_MAX_WATER
        return CFG.RATE_LIMIT_MAX_PRES

    # ---------------------------------------------------------------- 主动外发动作
    def build_presence_payload(self, *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        me = self.adapter.my_id()
        nick = self.adapter.my_nick()
        rolled, prev_wk = self.model._roll_day_and_week(t_now)
        if rolled:
            self._settle_week(prev_wk, self.model.season_week, now=t_now)
        entry = self.model.season_entry(me, nick, now=t_now)
        with self._state_lock:
            self.season_records.setdefault(entry["wk"], {})[me] = entry
        pinfo = self.adapter.my_pet_info()
        my_coop = dict(self.model.coop_contribs.get(me, {}))
        return {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "nick": nick[:20],
            "lv": self.model.level,
            "stealable": self.model.stealable_count("", now=t_now),
            "waterable": self.model.waterable_count("", now=t_now),
            "title": self.model.active_season_title(t_now),
            "decor_cnt": len(self.model.decor_owned),
            "pet": {
                "species": str(pinfo.get("species") or "cat")[:16],
                "name": str(pinfo.get("name") or "萌宠")[:10],
                "level": max(1, min(100, int(pinfo.get("level", 1) or 1))),
            },
            "season": entry,
            "coop_wk": self.model.coop_week,
            "coop": my_coop,
            "ts": round(t_now, 2),
        }

    def announce_presence(self, target_peer: str | None = None, *, now: float | None = None) -> int:
        payload = self.build_presence_payload(now=now)
        if target_peer:
            return 1 if self.adapter.send_to_peer(target_peer, EV_PRES, payload) else 0
        return self.adapter.broadcast(EV_PRES, payload)

    def request_snapshot(self, peer_id: str) -> bool:
        if not peer_id or peer_id == self.adapter.my_id():
            return False
        if not self.adapter.is_peer_online(peer_id):
            return False
        # 4.5.0：保持 pv=1 不变，通过 maxp=25 声明支持 5×5 大农田；旧版不带 maxp 时主人自动截断到前 16 块
        return self.adapter.send_to_peer(peer_id, EV_SNAP_REQ, {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "maxp": CFG.MAX_PLOTS,
        })

    def request_steal(self, peer_id: str, plot_idx: int, *, now: float | None = None) -> bool:
        if not peer_id or peer_id == self.adapter.my_id():
            return False
        if not self.adapter.is_peer_online(peer_id):
            return False
        # 先登记再发包：登记时就占用每日总次数名额，回执也必须对得上这条登记
        ok_cap, cap_msg = self.model.reserve_request("steal", peer_id, int(plot_idx), now=now)
        if not ok_cap:
            self.adapter.on_ui_event("steal_result", {
                "ok": False, "caught": False, "code": "daily_total_limit",
                "plot": int(plot_idx), "msg": cap_msg,
            })
            return False
        sent = self.adapter.send_to_peer(peer_id, EV_STEAL_REQ, {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "plot": int(plot_idx),
        })
        if not sent:
            self.model.release_request("steal", peer_id, int(plot_idx))
        return sent

    def request_water(self, peer_id: str, plot_idx: int) -> bool:
        if not peer_id or peer_id == self.adapter.my_id():
            return False
        if not self.adapter.is_peer_online(peer_id):
            return False
        self.model.reserve_request("water", peer_id, int(plot_idx))
        sent = self.adapter.send_to_peer(peer_id, EV_WATER_REQ, {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "plot": int(plot_idx),
        })
        if not sent:
            self.model.release_request("water", peer_id, int(plot_idx))
        return sent

    def broadcast_giant_news(self, crop_id: str, form: str, *, now: float | None = None) -> None:
        if crop_id not in CFG.CROP_BY_ID or form not in ("giant",) + CFG.MUTATION_FORMS:
            return
        cr = CFG.CROP_BY_ID[crop_id]
        nick = self.adapter.my_nick()
        fname = CFG.FORM_NAMES.get(form, "巨型")
        ico = "🌈" if form in CFG.MUTATION_FORMS else "✨"
        text = f"{ico} {nick} 种出了【{fname}】{cr.ico}{cr.name}！"
        nid = f"g:{self.adapter.my_id()[:12]}:{crop_id}:{form}:{int((now or time.time()) * 10)}"
        self.adapter.notify_chat("giant", text)
        self.adapter.broadcast(EV_NEWS, {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "nid": nid,
            "cat": "giant",
            "text": text,
        })

    def broadcast_coop_contrib(self, week: str, my_map: dict, *, completed_now: bool = False) -> None:
        self.adapter.broadcast(EV_COOP_PUSH, {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "wk": str(week)[:12],
            "map": dict(my_map),
        })
        if completed_now:
            text = f"🤝 {self.adapter.my_nick()} 助力完成了本周办公室合作订单，参与同事快去领大奖！"
            self.adapter.notify_chat("coop", text)
            self.adapter.broadcast(EV_NEWS, {
                "pv": CFG.P2P_PROTOCOL_VERSION,
                "nid": f"coop:{week}:{self.adapter.my_id()[:12]}",
                "cat": "coop",
                "text": text,
            })

    # ---------------------------------------------------------------- 收到消息统一分发
    def on_message(self, peer_id: str, msg_type: str, data: dict,
                   *, now: float | None = None, mono: float | None = None) -> dict | None:
        if not peer_id or peer_id == self.adapter.my_id():
            return None
        if msg_type not in ALL_FARM_EVENTS or not self._valid_pv(data):
            return None

        # 对高敏/请求型消息做严格滑动窗口限频
        if msg_type in (EV_SNAP_REQ, EV_STEAL_REQ, EV_WATER_REQ, EV_PRES, EV_NEWS, EV_COOP_PUSH):
            if not self._rl.allow(peer_id, msg_type, self._rate_limit_for(msg_type), now=mono):
                # 4.4.4 / 4.5.0：偷菜或帮浇被限频时回一条「点太快」（每个窗口每人最多回 1 条）
                if msg_type == EV_STEAL_REQ and self._rl.allow(peer_id, "steal_throttle_note", 1, now=mono):
                    try:
                        plot = int(data.get("plot", -1))
                    except (TypeError, ValueError):
                        plot = -1
                    if 0 <= plot < CFG.MAX_PLOTS:
                        self.adapter.send_to_peer(peer_id, EV_STEAL_RESP, {
                            "pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "rate_limited", "plot": plot,
                            "msg": f"✋ 点太快啦，主人家的菜地需要喘口气（每 {int(CFG.RATE_LIMIT_WINDOW_S)} 秒最多 "
                                   f"{CFG.RATE_LIMIT_MAX_STEAL} 次），稍等几秒再来~",
                        })
                elif msg_type == EV_WATER_REQ and self._rl.allow(peer_id, "water_throttle_note", 1, now=mono):
                    try:
                        plot = int(data.get("plot", -1))
                    except (TypeError, ValueError):
                        plot = -1
                    if 0 <= plot < CFG.MAX_PLOTS:
                        self.adapter.send_to_peer(peer_id, EV_WATER_RESP, {
                            "pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "rate_limited", "plot": plot,
                            "msg": f"✋ 帮浇点太快啦，每 {int(CFG.RATE_LIMIT_WINDOW_S)} 秒最多 "
                                   f"{CFG.RATE_LIMIT_MAX_WATER} 次，稍等几秒再继续~",
                        })
                return {"dropped": "rate_limit"}

        t_now = time.time() if now is None else float(now)
        peer_nick = str(data.get("nick") or self.adapter.peer_nick(peer_id) or "好友")[:20]

        if msg_type == EV_PRES:
            return self._handle_presence(peer_id, peer_nick, data, t_now)
        if msg_type == EV_SNAP_REQ:
            return self._handle_snap_req(peer_id, data, t_now)
        if msg_type == EV_SNAP_RESP:
            return self._handle_snap_resp(peer_id, peer_nick, data, t_now)
        if msg_type == EV_STEAL_REQ:
            return self._handle_steal_req(peer_id, peer_nick, data, t_now)
        if msg_type == EV_STEAL_RESP:
            return self._handle_steal_resp(peer_id, peer_nick, data, t_now)
        if msg_type == EV_WATER_REQ:
            return self._handle_water_req(peer_id, peer_nick, data, t_now)
        if msg_type == EV_WATER_RESP:
            return self._handle_water_resp(peer_id, peer_nick, data, t_now)
        if msg_type == EV_NEWS:
            return self._handle_news(peer_id, data)
        if msg_type == EV_COOP_PUSH:
            return self._handle_coop_push(peer_id, data, t_now)
        return None

    def _handle_presence(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        lv = max(1, min(CFG.FARM_MAX_LEVEL, int(data.get("lv", 1) or 1)))
        stealable = max(0, min(CFG.MAX_PLOTS, int(data.get("stealable", 0) or 0)))
        waterable = max(0, min(CFG.MAX_PLOTS, int(data.get("waterable", 0) or 0)))
        peer_ts = float(data.get("ts", 0.0) or 0.0)
        rec = {
            "pid": peer_id,
            "nick": peer_nick,
            "lv": lv,
            "stealable": stealable,
            "waterable": waterable,
            "title": str(data.get("title") or "")[:16],
            "decor_cnt": max(0, min(len(CFG.FARM_DECORS), int(data.get("decor_cnt", 0) or 0))),
            "pet": data.get("pet") if isinstance(data.get("pet"), dict) else {},
            "ts": peer_ts,
            "seen": now,
        }
        with self._state_lock:
            self.peer_farms[peer_id] = rec
            ss = data.get("season")
            if isinstance(ss, dict) and isinstance(ss.get("wk"), str):
                wk = ss["wk"][:12]
                self.season_records.setdefault(wk, {})[peer_id] = {
                    "wk": wk,
                    "pid": peer_id,
                    "nick": peer_nick,
                    "lv": lv,
                    "gold": max(0, int(ss.get("gold", 0) or 0)),
                    "giant": max(0, int(ss.get("giant", 0) or 0)),
                    "steal": max(0, int(ss.get("steal", 0) or 0)),
                    "guard": max(0, int(ss.get("guard", 0) or 0)),
                    "water": max(0, int(ss.get("water", 0) or 0)),
                    "ts": peer_ts or now,
                }

        # 合并对方本周合作订单贡献（CRDT max 幂等）
        c_wk = data.get("coop_wk")
        c_map = data.get("coop")
        if isinstance(c_wk, str) and isinstance(c_map, dict):
            if self.model.merge_coop_contrib(peer_id, c_wk, c_map, now=now):
                self.adapter.save_farm_debounced()

        # 每 60s 结合在线节点中位数做一次轻量的反前调时钟校验
        if now - self._last_peer_clock_check >= 60.0:
            self._last_peer_clock_check = now
            with self._state_lock:
                pts = [r["ts"] for r in self.peer_farms.values()
                       if r.get("ts", 0) > 1_600_000_000 and now - r.get("seen", 0) < 120.0]
            if len(pts) >= 2:
                self.model.check_peer_clock(pts, now=now)

        self.adapter.on_ui_event("presence", rec)
        return rec

    def _handle_snap_req(self, peer_id: str, data: dict, now: float) -> dict:
        # 4.5.0 / 4.5.1：旧版好友请求不带 maxp 时，只发前 16 块地且神秘地块一律 can=False
        raw_maxp = data.get("maxp") if isinstance(data, dict) else None
        has_maxp = isinstance(raw_maxp, int) and not isinstance(raw_maxp, bool)
        if has_maxp:
            max_plots = max(9, min(CFG.MAX_PLOTS, raw_maxp))
        else:
            max_plots = CFG.LEGACY_MAX_PLOTS
        snap = self.model.public_snapshot(
            viewer_id=peer_id,
            host_nick=self.adapter.my_nick(),
            pet_info=self.adapter.my_pet_info(),
            now=now,
            max_plots=max_plots,
            legacy_peer=(not has_maxp),
        )
        self.adapter.send_to_peer(peer_id, EV_SNAP_RESP, snap)
        return snap

    def _handle_snap_resp(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        if not isinstance(data.get("plots"), list):
            return {"ignored": True}
        snap = dict(data)
        snap["pid"] = peer_id
        snap["nick"] = str(data.get("nick") or peer_nick)[:20]
        snap["received_at"] = now
        if "decor_pos" in data:
            peer_act = CFG.active_decor_set(
                decor_active=data.get("decor_active") if "decor_active" in data else None,
                decor_eq=data.get("decor_eq"),
            )
            snap["decor_pos"] = CFG.clean_decor_pos_map(data.get("decor_pos"), active=peer_act)
        with self._state_lock:
            self.snapshots[peer_id] = snap
            cur = self.peer_farms.setdefault(peer_id, {"pid": peer_id})
            cur.update({
                "nick": snap["nick"],
                "lv": max(1, min(CFG.FARM_MAX_LEVEL, int(snap.get("level", 1) or 1))),
                "stealable": max(0, int(snap.get("stealable", 0) or 0)),
                "waterable": max(0, int(snap.get("waterable", 0) or 0)),
                "title": str(snap.get("title") or "")[:16],
                "pet": snap.get("pet") if isinstance(snap.get("pet"), dict) else {},
                "seen": now,
            })
        self.adapter.on_ui_event("snapshot", snap)
        return snap

    def _handle_steal_req(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        try:
            plot_idx = int(data.get("plot", -1))
        except (TypeError, ValueError):
            return {"ignored": True}

        resp = self.model.handle_steal_request(
            thief_id=peer_id,
            thief_nick=peer_nick,
            plot_idx=plot_idx,
            guard_pet=self.adapter.my_pet_info(),
            now=now,
        )
        resp["host_nick"] = self.adapter.my_nick()
        # 无论成功还是被抓，均回传结果；有状态变更时保存并推送聊天提醒
        self.adapter.send_to_peer(peer_id, EV_STEAL_RESP, resp)

        if resp.get("caught"):
            self.adapter.save_farm_debounced()
            cr = CFG.CROP_BY_ID.get(resp.get("crop", ""))
            cname = f"{cr.ico}{cr.name}" if cr else "作物"
            self.adapter.notify_chat(
                "catch",
                f"🐾 你的守护宠「{resp.get('guard_name', '萌宠')}」抓住了来偷 {cname} 的 {peer_nick}，没收赔偿 {resp.get('fine', 0)} 金币！",
            )
            self.adapter.on_ui_event("host_caught_thief", {**resp, "thief_id": peer_id, "thief_nick": peer_nick})
        elif resp.get("ok"):
            self.adapter.save_farm_debounced()
            cr = CFG.CROP_BY_ID.get(resp.get("crop", ""))
            cname = f"{cr.ico}{cr.name}" if cr else "作物"
            if resp.get("kind") == "dew":
                msg = f"💧 {peer_nick} 从你的巨型 {cname} 采走了 1 滴巨型露珠"
            else:
                msg = f"🥕 {peer_nick} 从你的农场偷走了 1 份 {cname}"
            self.adapter.notify_chat("stolen", msg)
            self.adapter.on_ui_event("host_stolen", {**resp, "thief_id": peer_id, "thief_nick": peer_nick})
        return resp

    def _handle_steal_resp(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        host_nick = str(data.get("host_nick") or peer_nick)[:20]
        outcome = self.model.apply_steal_response(peer_id, host_nick, data, now=now)
        if outcome.get("ignored"):
            return outcome  # 对不上请求的回执：不改数据、不弹提示、不回拉快照
        if outcome.get("ok") or outcome.get("caught"):
            self.adapter.save_farm_debounced()
            # 顺便重新拉取主人最新快照以更新可偷剩余数与红点
            self.request_snapshot(peer_id)
        payload = {**data, **outcome, "host_id": peer_id, "host_nick": host_nick}
        self.adapter.on_ui_event("steal_result", payload)
        return payload

    def _handle_water_req(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        try:
            plot_idx = int(data.get("plot", -1))
        except (TypeError, ValueError):
            return {"ignored": True}
        resp = self.model.handle_water_request(helper_id=peer_id, helper_nick=peer_nick, plot_idx=plot_idx, now=now)
        resp["host_nick"] = self.adapter.my_nick()
        self.adapter.send_to_peer(peer_id, EV_WATER_RESP, resp)
        if resp.get("ok"):
            self.adapter.save_farm_debounced()
            cid_w = resp.get("crop", "")
            if cid_w == "mystery":
                cname = "🎁 神秘植株"
            else:
                cr = CFG.CROP_BY_ID.get(cid_w)
                cname = f"{cr.ico}{cr.name}" if cr else "作物"
            self.adapter.notify_chat("watered", f"💧 {peer_nick} 帮你给 {cname} 浇了水，加速 {int(round(resp.get('saved_s', 0)))} 秒！")
            self.adapter.on_ui_event("host_watered", {**resp, "helper_id": peer_id, "helper_nick": peer_nick})
        return resp

    def _handle_water_resp(self, peer_id: str, peer_nick: str, data: dict, now: float) -> dict:
        host_nick = str(data.get("host_nick") or peer_nick)[:20]
        outcome = self.model.apply_water_response(peer_id, host_nick, data, now=now)
        if outcome.get("ignored"):
            return outcome
        if outcome.get("ok"):
            self.adapter.save_farm_debounced()
        # 无论成功或因过期快照失败，立即重新拉取最新快照保持访客界面同步
        self.request_snapshot(peer_id)
        payload = {**data, **outcome, "host_id": peer_id, "host_nick": host_nick}
        self.adapter.on_ui_event("water_result", payload)
        return payload

    def _handle_news(self, peer_id: str, data: dict) -> dict:
        nid = str(data.get("nid") or "")[:64]
        cat = str(data.get("cat") or "giant")
        text = str(data.get("text") or "").strip()[:140]
        if not text or cat not in ("giant", "coop", "season"):
            return {"ignored": True}
        if nid and nid in self._seen_news:
            return {"dup": True}
        if nid:
            self._seen_news.append(nid)
        self.adapter.notify_chat(cat, text)
        return {"ok": True, "cat": cat, "text": text}

    def _handle_coop_push(self, peer_id: str, data: dict, now: float) -> dict:
        wk = str(data.get("wk") or "")[:12]
        mp = data.get("map")
        changed = False
        if isinstance(mp, dict):
            changed = self.model.merge_coop_contrib(peer_id, wk, mp, now=now)
            if changed:
                self.adapter.save_farm_debounced()
                self.adapter.on_ui_event("coop_updated", {"week": wk, "peer_id": peer_id})
        return {"changed": changed}

    # ---------------------------------------------------------------- 好友农场列表 / 赛季排行 / 跨周结算
    def friends_list(self, *, now: float | None = None) -> list[dict]:
        """返回供好友农场抽屉展示的列表：在线优先（有熟菜红点置顶），离线但有记录的标为「已打烊」。"""
        me = self.adapter.my_id()
        online_map = self.adapter.online_peers()
        out: list[dict] = []
        seen_ids: set[str] = set()

        with self._state_lock:
            known = dict(self.peer_farms)

        # 1) 所有当前在线且开启了农场（收到过 farm_pres）或已在线的同事
        for pid, pinfo in online_map.items():
            if pid == me:
                continue
            seen_ids.add(pid)
            f = known.get(pid)
            if f is None:
                continue   # 尚未广播农场存在感（可能未启用或旧版客户端）
            out.append({
                "pid": pid,
                "nick": str(pinfo.get("nick") or f.get("nick") or "好友")[:20],
                "lv": f.get("lv", 1),
                "stealable": f.get("stealable", 0),
                "waterable": f.get("waterable", 0),
                "title": f.get("title", ""),
                "pet": f.get("pet", {}),
                "online": True,
                "closed": False,
            })

        # 2) 离线但曾经有过农场记录的好友显示「已打烊」（不可偷也不可帮浇）
        for pid, f in known.items():
            if pid == me or pid in seen_ids:
                continue
            out.append({
                "pid": pid,
                "nick": str(f.get("nick") or "好友")[:20],
                "lv": f.get("lv", 1),
                "stealable": 0,
                "waterable": 0,
                "title": f.get("title", ""),
                "pet": f.get("pet", {}),
                "online": False,
                "closed": True,
            })

        out.sort(key=lambda r: (0 if r["online"] else 1, -r["stealable"], -r["waterable"], -r["lv"], r["nick"]))
        return out

    def season_leaderboard(self, board_id: str, *, week: str | None = None, now: float | None = None) -> list[dict]:
        """汇总本机与局域网节点在指定 ISO 周的 4 大赛季榜单排名。"""
        if board_id not in CFG.SEASON_BOARD_BY_ID:
            return []
        t_now = time.time() if now is None else float(now)
        me = self.adapter.my_id()
        my_entry = self.model.season_entry(me, self.adapter.my_nick(), now=t_now)
        wk = week or my_entry["wk"]
        with self._state_lock:
            bucket = dict(self.season_records.get(wk, {}))
        if wk == my_entry["wk"]:
            bucket[me] = my_entry
        rows = list(bucket.values())
        rows.sort(key=lambda r: (-int(r.get(board_id, 0)), -int(r.get("lv", 1)), r.get("nick", "")))
        return rows

    def _settle_week(self, prev_week: str, current_week: str, *, now: float | None = None) -> str:
        """若跨周且上周存在榜单记录，前 3 名自动颁发本周限定称号。"""
        if not prev_week or prev_week == current_week or current_week in self.model.season_settled_weeks:
            return ""
        me = self.adapter.my_id()
        with self._state_lock:
            bucket = dict(self.season_records.get(prev_week, {}))
        if me not in bucket:
            return ""
        best_award: tuple[int, str] | None = None
        for bid, _bname, _bdesc, _title in CFG.SEASON_BOARDS:
            rows = sorted(bucket.values(), key=lambda r: (-int(r.get(bid, 0)), -int(r.get("lv", 1))))
            for rank_idx, r in enumerate(rows[:3], start=1):
                if r.get("pid") == me and int(r.get(bid, 0)) > 0:
                    if best_award is None or rank_idx < best_award[0]:
                        best_award = (rank_idx, bid)
                    break
        if best_award is None:
            return ""
        rank_num, win_bid = best_award
        title = self.model.award_season_top3(current_week, win_bid, rank_num, now=now)
        if title:
            self.adapter.save_farm_debounced()
            self.adapter.notify_chat("season", f"🏆 上周农场赛季结算！你荣获第 {rank_num} 名，获得本周限定称号「{title}」！")
        return title
