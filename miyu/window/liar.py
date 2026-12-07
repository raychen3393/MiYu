"""
密语 · 萌宠骗子酒馆的联网(主窗口的功能模块,4.6.0)。规则在 liar/rules.py,界面在 liar/window.py。

全部走密语原有的加密私聊事件(lr_*),房主当裁判,和「谁是卧底」同一套做法:
  房间   房主每 5 秒告诉在线的人一次(lr_room);点「加入」发 lr_join(带上自己宠物的样子),
         房主把名单(lr_roster)发给房间里所有人
  邀请   lr_inv:对方弹窗问要不要来
  开局   房主给每个人单独发 lr_start(含开局指纹);手牌在局面里,每个人只收到自己的
  游戏中 每个人的操作发 lr_act(出牌、喊骗子、表情);局面一变,房主就把每个人能看到的局面发过去(lr_st),
         平时每 2 秒补发一次(防丢)
  掉线   玩家掉线时由房主按超时规则托管,掉线超过 60 秒算离局;房主掉线超过 15 秒,本局作废
"""
from __future__ import annotations

import random
import time
import uuid

from PySide6.QtCore import QTimer

from ..dialogs import ask
from ..liar.client import LiarClient
from ..liar.rules import DEFAULTS, MAX_PLAYERS, MIN_PLAYERS, RULE_VERSION, Game, clean_settings

ROOM_EVERY = 5.0
ROOM_TTL = 16.0
STATE_EVERY = 2.0
HOST_GONE = 15.0
STATE_TIMEOUT = 25.0
JOIN_TTL = 8.0
INVITE_TTL = 40.0
OFFLINE_OUT = 60.0
MAX_NAME = 16


def clean_pet(d) -> dict:
    """好友发来的宠物样子:只留认识的品种、饰品、毛色、眼睛。"""
    from ..fun import ACC_BY_ID, COAT_BY_ID, EYE_BY_ID, PET_MAX_LEVEL, SPECIES
    d = d if isinstance(d, dict) else {}
    lv = d.get("lv")
    return {
        "sp": d.get("sp") if d.get("sp") in SPECIES else "cat",
        "lv": max(1, min(PET_MAX_LEVEL, lv)) if type(lv) is int else 1,
        "wear": [w for w in (d.get("wear") or []) if isinstance(w, str) and w in ACC_BY_ID][:8]
        if isinstance(d.get("wear"), list) else [],
        "coat": d.get("coat") if d.get("coat") in COAT_BY_ID else "classic",
        "eyes": d.get("eyes") if d.get("eyes") in EYE_BY_ID else "obsidian",
        "pn": str(d.get("pn") or "")[:10],
    }


class LiarMixin:
    """萌宠骗子酒馆:房间、邀请、开局、房主裁判、局面同步、掉线托管。"""

    def _init_liar(self) -> None:
        self.lr_rooms: dict[str, dict] = {}
        self.lr_room: dict | None = None
        self.lr_game: Game | None = None
        self.lr_client: LiarClient | None = None
        self.lr_win = None
        self._lr_timer: QTimer | None = None
        self._lr_sent: dict[str, tuple[int, float]] = {}
        self._lr_room_t = 0.0
        self._lr_joining: tuple[str, float] | None = None
        self._lr_invites: dict[str, float] = {}
        self._lr_host_seen = 0.0
        self._lr_over_t: float | None = None
        self._lr_offline: dict[str, float] = {}
        self._lr_said_drink: tuple | None = None

    def _tick_liar(self, now: float) -> None:
        mono = time.monotonic()
        room = self.lr_room
        me = self.lr_my_id()
        if room is not None and room["host"] == me:
            if mono - self._lr_room_t >= ROOM_EVERY:
                self._lr_broadcast_room()
            if room["st"] == "wait":
                gone = [m for m in room["members"] if m["id"] != me and not self._lr_online(m["id"])]
                if gone:
                    room["members"] = [m for m in room["members"] if m not in gone]
                    self._lr_send_roster()
            g = self.lr_game
            if g is not None:                              # 掉线的人先托管,超过 60 秒算离局
                for pid in list(g.seats):
                    if pid == me or pid in g.left:
                        continue
                    if self._lr_online(pid):
                        self._lr_offline.pop(pid, None)
                        continue
                    since = self._lr_offline.setdefault(pid, mono)
                    if mono - since > OFFLINE_OUT:
                        self._lr_offline.pop(pid, None)
                        g.leave(pid, mono)
                        self._lr_host_step()
        elif room is not None:
            if self._lr_online(room["host"]):
                self._lr_host_seen = mono
            elif mono - self._lr_host_seen > HOST_GONE:
                self._lr_drop_room("房主下线了,这局作废了。")
        c = self.lr_client
        if c is not None and self.lr_game is None and c.phase != "over" and mono - c.last_state > STATE_TIMEOUT:
            c.over = {"win": None, "why": "和房主断开了"}
            c.phase = "over"
        for rid in [k for k, r in self.lr_rooms.items() if mono - r["seen"] > ROOM_TTL]:
            self.lr_rooms.pop(rid, None)
        if self._lr_joining and mono > self._lr_joining[1]:
            self._lr_joining = None
            self._lr_toast("房主没有回应,没加进去。")

    def _peer_online_liar(self, pid: str) -> None:
        room = self.lr_room
        if room is not None and room["host"] == self.lr_my_id():
            self._lr_broadcast_room(only=pid)

    # ---------------------------------------------------------------- 小工具
    def lr_my_id(self) -> str:
        return self.me.get("id", "")

    def lr_nick(self, pid: str) -> str:
        if pid == self.lr_my_id():
            return self.me.get("nick", "我")
        return (self.peers.get(pid) or {}).get("nick") or "?"

    def lr_my_pet(self) -> dict:
        g = getattr(self, "pet_growth", None)
        pet = getattr(self, "pet", None)
        if g is None:
            return clean_pet({})
        return clean_pet({"sp": getattr(pet, "species", "cat"), "lv": int(getattr(g, "level", 1)),
                          "wear": list(getattr(g, "wear", []))[:8], "coat": getattr(g, "coat", "classic"),
                          "eyes": getattr(g, "eyes", "obsidian"), "pn": getattr(g, "name", "")})

    def _lr_online(self, pid: str) -> bool:
        return pid == self.lr_my_id() or bool((self.peers.get(pid) or {}).get("online"))

    def _lr_send(self, pid: str, name: str, data: dict) -> bool:
        if pid == self.lr_my_id():
            return False
        try:
            return bool(self.core.send_event("dm", pid, name, data))
        except Exception:                                # noqa: BLE001
            return False

    def _lr_win_alive(self) -> bool:
        try:
            return self.lr_win is not None and self.lr_win.isVisible()
        except RuntimeError:
            self.lr_win = None
            return False

    def _lr_toast(self, text: str) -> None:
        if self._lr_win_alive():
            self.lr_win.toast(text)
        elif self.window_visible() and self.current is not None:
            self._system(self.current, f"🍺 骗子酒馆:{text}")

    def _lr_go(self, page: str) -> None:
        if self._lr_win_alive():
            self.lr_win.go(page)

    def lr_friends(self) -> list[dict]:
        me = self.lr_my_id()
        return [{"id": pid, "nick": p.get("nick", "?")} for pid, p in self.peers.items() if p.get("online") and pid != me]

    def lr_rooms_list(self) -> list[dict]:
        out = [dict(r) for r in self.lr_rooms.values() if self._lr_online(r["host"])]
        return sorted(out, key=lambda r: (r["st"] != "wait", -r["n"], r["name"]))

    def open_liar(self) -> None:
        from ..liar.window import LiarWindow
        win = self.lr_win
        if win is not None:
            try:
                win.isVisible()
            except RuntimeError:
                win = None
        if win is None:
            win = LiarWindow(self)
            self.lr_win = win
        if self.lr_client is not None and self.lr_client.phase != "over":
            win.go("game")
        elif self.lr_room is not None:
            win.go("room")
        else:
            win.go("lobby")
        win.show()
        win.raise_()
        win.activateWindow()

    # ---------------------------------------------------------------- 房间
    def _lr_broadcast_room(self, only: str | None = None, closed: bool = False) -> None:
        r = self.lr_room
        if r is None:
            return
        self._lr_room_t = time.monotonic()
        data = {"id": r["id"], "closed": True} if closed else {
            "id": r["id"], "name": r["name"], "n": len(r["members"]), "st": r["st"], "host_nick": self.me.get("nick", "")}
        for pid in ([only] if only else [p["id"] for p in self.lr_friends()]):
            self._lr_send(pid, "lr_room", data)

    def _lr_send_roster(self) -> None:
        r = self.lr_room
        if r is None:
            return
        data = {"id": r["id"], "name": r["name"], "host": r["host"], "members": r["members"], "s": r["s"], "st": r["st"]}
        for m in r["members"]:
            self._lr_send(m["id"], "lr_roster", data)
        self._lr_broadcast_room()
        if self._lr_win_alive():
            self.lr_win.tick()

    def lr_create_room(self, name: str = "") -> bool:
        if self.lr_client is not None and self.lr_client.phase != "over":
            self._lr_toast("先退出正在进行的游戏。")
            return False
        if self.lr_room is not None:
            self.lr_leave_room(quiet=True)
        me = self.lr_my_id()
        self.lr_room = {"id": uuid.uuid4().hex[:12], "name": (name or f"{self.me.get('nick', '我')}的酒馆")[:MAX_NAME],
                        "host": me, "members": [{"id": me, "nick": self.me.get("nick", ""), "pet": self.lr_my_pet()}],
                        "s": dict(DEFAULTS), "st": "wait"}
        self._lr_broadcast_room()
        self._lr_go("room")
        return True

    def lr_join(self, rid: str) -> bool:
        info = self.lr_rooms.get(rid)
        if info is None or not self._lr_online(info["host"]):
            self._lr_toast("这个房间已经没了。")
            return False
        if self.lr_room is not None:
            if self.lr_room["id"] == rid:
                self._lr_go("room")
                return True
            self.lr_leave_room(quiet=True)
        self._lr_joining = (rid, time.monotonic() + JOIN_TTL)
        return self._lr_send(info["host"], "lr_join", {"id": rid, "pet": self.lr_my_pet(), "rv": RULE_VERSION})

    def lr_leave_room(self, quiet: bool = False) -> None:
        r = self.lr_room
        if r is not None:
            if r["host"] == self.lr_my_id():
                for m in r["members"]:
                    self._lr_send(m["id"], "lr_end", {"id": r["id"]})
                self._lr_broadcast_room(closed=True)
            else:
                self._lr_send(r["host"], "lr_leave", {"id": r["id"]})
        self.lr_room = None
        self._lr_end_game()
        self._lr_go("lobby")
        if not quiet and r is not None:
            self._lr_toast("已离开房间。")

    def _lr_drop_room(self, why: str) -> None:
        self.lr_room = None
        self._lr_end_game()
        self._lr_go("lobby")
        self._lr_toast(why)

    def lr_set_setting(self, key: str, value) -> None:
        r = self.lr_room
        if r is None or r["host"] != self.lr_my_id() or r["st"] != "wait":
            return
        r["s"] = clean_settings({**r["s"], key: value})
        self._lr_send_roster()

    def lr_invite(self, pid: str) -> None:
        r = self.lr_room
        if r is None:
            self._lr_toast("先创建或加入一个房间,再邀请别人。")
            return
        if self._lr_send(pid, "lr_inv", {"id": r["id"], "name": r["name"], "host": r["host"]}):
            self._lr_toast(f"已邀请 {self.lr_nick(pid)}。")

    # ---------------------------------------------------------------- 开局 / 裁判
    def lr_start(self) -> bool:
        r = self.lr_room
        me = self.lr_my_id()
        if r is None or r["host"] != me or r["st"] != "wait":
            return False
        r["members"] = [m for m in r["members"] if self._lr_online(m["id"])]
        if not (MIN_PLAYERS <= len(r["members"]) <= MAX_PLAYERS):
            self._lr_toast(f"要 {MIN_PLAYERS}~{MAX_PLAYERS} 个人才能开始。")
            self._lr_send_roster()
            return False
        now = time.monotonic()
        g = Game(r["members"], r["s"], seed=random.SystemRandom().getrandbits(128), now=now)
        self.lr_game = g
        self._lr_sent = {}
        self._lr_offline = {}
        r["st"] = "play"
        for m in r["members"]:
            info = g.start_info_for(m["id"])
            if m["id"] == me:
                self._lr_begin(info, me)
            else:
                self._lr_send(m["id"], "lr_start", {"rid": r["id"], "info": info})
        self._lr_send_roster()
        if self._lr_timer is None:
            self._lr_timer = QTimer(self)
            self._lr_timer.setInterval(250)
            self._lr_timer.timeout.connect(self._lr_host_step)
        self._lr_timer.start()
        self._lr_host_step()
        return True

    def _lr_begin(self, info: dict, host: str) -> None:
        self.lr_client = LiarClient(info, self.lr_my_id(), host, time.monotonic())
        self._lr_host_seen = time.monotonic()
        self._lr_said_drink = None
        if not self._lr_win_alive():
            self.open_liar()
        self.lr_win.start_game(self.lr_client)

    def _lr_host_step(self, force: bool = False) -> None:
        g = self.lr_game
        if g is None:
            return
        now = time.monotonic()
        g.tick(now)
        me = self.lr_my_id()
        for pid in g.seats:
            if pid in g.left:
                continue
            last = self._lr_sent.get(pid)
            if not force and last is not None and last[0] == g.version and now - last[1] < STATE_EVERY:
                continue
            st = g.state_for(pid, now)
            self._lr_sent[pid] = (g.version, now)
            if pid == me:
                if self.lr_client is not None:
                    self.lr_client.apply_state(st, now)
                    self._lr_after_state()
            else:
                self._lr_send(pid, "lr_st", st)
        if g.over:
            if self._lr_over_t is None:
                self._lr_over_t = now
            elif now - self._lr_over_t > 2.5:
                self._lr_finish_host()

    def _lr_after_state(self) -> None:
        """自己喝到辣椒时,桌面上的宠物也辣一下。"""
        c = self.lr_client
        if c is None or not c.drink or c.drink.get("who") != c.me:
            return
        key = (c.gid, c.round, c.drink.get("n"))
        if key == self._lr_said_drink:
            return
        self._lr_said_drink = key
        pet = getattr(self, "pet", None)
        try:
            if c.drink.get("chili"):
                pet.say("🌶️ 辣死我了!", 3.2)
            else:
                pet.say("😮‍💨 是甜的,好险……", 2.6)
        except Exception:                                # noqa: BLE001
            pass

    def _lr_finish_host(self) -> None:
        if self._lr_timer is not None:
            self._lr_timer.stop()
        self._lr_over_t = None
        self.lr_game = None
        r = self.lr_room
        if r is not None and r["host"] == self.lr_my_id():
            r["st"] = "wait"
            r["members"] = [m for m in r["members"] if self._lr_online(m["id"])]
            self._lr_send_roster()

    def _lr_end_game(self) -> None:
        if self._lr_timer is not None:
            self._lr_timer.stop()
        self.lr_game = None
        self.lr_client = None
        self._lr_over_t = None
        if self._lr_win_alive():
            self.lr_win.pages["game"].stop()

    def lr_action(self, a: str, data: dict) -> None:
        c = self.lr_client
        if c is None:
            return
        g = self.lr_game
        if g is not None:
            err = g.act(self.lr_my_id(), a, data, time.monotonic())
            if err:
                self._lr_on_error(a, err)
            self._lr_host_step()
        else:
            self._lr_send(c.host, "lr_act", {"a": a, "d": data})

    def lr_play(self, idx: list[int]) -> None:
        c = self.lr_client
        if c is None or c.phase != "play" or c.turn != c.me or not idx:
            return
        self.lr_action("play", {"c": [int(i) for i in idx]})

    def lr_call_liar(self) -> None:
        c = self.lr_client
        if c is None or c.phase != "play" or c.turn != c.me or c.last is None:
            return
        self.lr_action("liar", {})

    def lr_emote(self, e: int) -> None:
        if self.lr_client is not None and self.lr_client.phase != "over":
            self.lr_action("emote", {"e": int(e)})

    def _lr_on_error(self, a: str, err: str) -> None:
        if a != "emote":
            self._lr_toast(err)

    def lr_back_to_room(self) -> None:
        self._lr_end_game()
        self._lr_go("room" if self.lr_room is not None else "lobby")

    def lr_quit_game(self) -> None:
        c = self.lr_client
        if c is None or c.phase == "over":
            self.lr_back_to_room()
            return
        host = self.lr_room is not None and self.lr_room["host"] == self.lr_my_id()
        text = "你是房主,退出会让这局结束、房间解散。" if host else "退出后你就离开这局了(算出局)。"
        if not ask(self.lr_win, "退出游戏?", text, "退出", "继续玩"):
            return
        self.lr_leave_room()

    def lr_can_close(self) -> bool:
        c = self.lr_client
        if c is not None and c.phase != "over":
            if not ask(self.lr_win, "游戏还在进行", "关掉窗口会退出这局。确定吗?", "退出", "继续玩"):
                return False
        if self.lr_room is not None or self.lr_client is not None:
            self.lr_leave_room(quiet=True)
        return True

    # ---------------------------------------------------------------- 收事件
    def _ev_lr(self, d: dict, name: str, data: dict) -> None:
        fn = getattr(self, "_lr_ev_" + name[3:], None)
        if fn is not None and isinstance(data, dict):
            fn(d["peer"], data)

    def _lr_ev_room(self, pid: str, data: dict) -> None:
        rid = data.get("id")
        if not isinstance(rid, str) or len(rid) > 16:
            return
        if data.get("closed"):
            self.lr_rooms.pop(rid, None)
            return
        n, st, name = data.get("n"), data.get("st"), data.get("name")
        if type(n) is not int or st not in ("wait", "play") or not isinstance(name, str):
            return
        self.lr_rooms[rid] = {"id": rid, "name": name[:MAX_NAME], "host": pid, "n": max(1, min(MAX_PLAYERS, n)),
                              "st": st, "host_nick": self.lr_nick(pid), "seen": time.monotonic()}

    def _lr_ev_join(self, pid: str, data: dict) -> None:
        r = self.lr_room
        if r is None or r["host"] != self.lr_my_id() or data.get("id") != r["id"]:
            self._lr_send(pid, "lr_err", {"text": "这个房间已经没了。", "join": True})
            return
        if any(m["id"] == pid for m in r["members"]):
            self._lr_send_roster()
            return
        rv = data.get("rv")
        if type(rv) is not int or rv < RULE_VERSION:                # 4.6.0/4.6.1:牌堆不一样,不能同桌
            self._lr_send(pid, "lr_err", {"text": "你的密语版本太旧(骗子酒馆换了 26 张的新牌堆),升级到最新版再来吧。",
                                          "join": True})
            self._lr_toast(f"{self.lr_nick(pid)} 的密语版本太旧,进不了房间。")
            return
        if r["st"] != "wait":
            self._lr_send(pid, "lr_err", {"text": "这个房间已经开始游戏了。", "join": True})
            return
        if len(r["members"]) >= MAX_PLAYERS:
            self._lr_send(pid, "lr_err", {"text": "房间满了。", "join": True})
            return
        r["members"].append({"id": pid, "nick": self.lr_nick(pid)[:20], "pet": clean_pet(data.get("pet"))})
        self._lr_send_roster()
        self._lr_toast(f"{self.lr_nick(pid)} 进房间了。")

    def _lr_ev_roster(self, pid: str, data: dict) -> None:
        me = self.lr_my_id()
        rid, members = data.get("id"), data.get("members")
        if data.get("host") != pid or not isinstance(members, list) or not isinstance(rid, str):
            return
        joining = self._lr_joining is not None and self._lr_joining[0] == rid
        if self.lr_room is not None and self.lr_room["id"] != rid:
            return
        if self.lr_room is None and not joining:
            return
        clean = [{"id": m["id"], "nick": str(m.get("nick", "?"))[:20], "pet": clean_pet(m.get("pet"))}
                 for m in members[:MAX_PLAYERS] if isinstance(m, dict) and isinstance(m.get("id"), str)]
        if not any(m["id"] == me for m in clean):
            if self.lr_room is not None:
                self._lr_drop_room("你已经不在这个房间里了。")
            return
        first = self.lr_room is None
        self.lr_room = {"id": rid, "name": str(data.get("name", "房间"))[:MAX_NAME], "host": pid, "members": clean,
                        "s": clean_settings(data.get("s")), "st": "play" if data.get("st") == "play" else "wait"}
        self._lr_joining = None
        self._lr_host_seen = time.monotonic()
        if first:
            if not self._lr_win_alive():
                self.open_liar()
            self._lr_go("room")
        elif self._lr_win_alive() and self.lr_win.current() == "room":
            self.lr_win.pages["room"].refresh()

    def _lr_ev_leave(self, pid: str, data: dict) -> None:
        r = self.lr_room
        if r is None or r["host"] != self.lr_my_id() or data.get("id") != r["id"]:
            return
        if not any(m["id"] == pid for m in r["members"]):
            return
        r["members"] = [m for m in r["members"] if m["id"] != pid]
        if self.lr_game is not None:
            self.lr_game.leave(pid, time.monotonic())
            self._lr_host_step()
        self._lr_send_roster()
        self._lr_toast(f"{self.lr_nick(pid)} 离开了房间。")

    def _lr_ev_end(self, pid: str, data: dict) -> None:
        r = self.lr_room
        if r is not None and r["host"] == pid and data.get("id") == r["id"]:
            self._lr_drop_room("房主解散了房间。")

    def _lr_ev_inv(self, pid: str, data: dict) -> None:
        rid, host = data.get("id"), data.get("host")
        if not isinstance(rid, str) or not isinstance(host, str) or len(rid) > 16:
            return
        if self.lr_room is not None and self.lr_room["id"] == rid:
            return
        now = time.monotonic()
        if now - self._lr_invites.get(pid, -1e9) < 10:
            return
        self._lr_invites[pid] = now
        name = str(data.get("name", "房间"))[:MAX_NAME]
        if rid not in self.lr_rooms and self._lr_online(host):
            self.lr_rooms[rid] = {"id": rid, "name": name, "host": host, "n": 1, "st": "wait",
                                  "host_nick": self.lr_nick(host), "seen": now}
        QTimer.singleShot(0, lambda: self._lr_ask_invite(pid, rid, name, now))

    def _lr_ask_invite(self, pid: str, rid: str, name: str, t: float) -> None:
        if time.monotonic() - t > INVITE_TTL:
            return
        if self.lr_client is not None and self.lr_client.phase != "over":
            return
        parent = self.lr_win if self._lr_win_alive() else self
        if ask(parent, "🍺 萌宠骗子酒馆", f"{self.lr_nick(pid)} 邀请你来酒馆玩骗子牌局(房间「{name}」),去吗?",
               "去!", "不了"):
            if not self._lr_win_alive():
                self.open_liar()
            self.lr_join(rid)

    def _lr_ev_err(self, pid: str, data: dict) -> None:
        text = data.get("text")
        if not isinstance(text, str):
            return
        if data.get("join"):
            if self._lr_joining is not None:
                self._lr_joining = None
                self._lr_toast(text[:60])
            return
        c = self.lr_client
        if c is not None and pid == c.host:
            self._lr_on_error(str(data.get("a", "")), text[:60])

    def _lr_ev_start(self, pid: str, data: dict) -> None:
        r = self.lr_room
        info = data.get("info")
        if r is None or r["host"] != pid or data.get("rid") != r["id"] or not isinstance(info, dict):
            return
        r["st"] = "play"
        self._lr_begin(info, pid)

    def _lr_ev_st(self, pid: str, data: dict) -> None:
        c = self.lr_client
        if c is not None and pid == c.host and self.lr_game is None:
            c.apply_state(data, time.monotonic())
            self._lr_after_state()

    def _lr_ev_act(self, pid: str, data: dict) -> None:
        g = self.lr_game
        if g is None or pid not in g.seats:
            return
        a = data.get("a")
        d = data.get("d") if isinstance(data.get("d"), dict) else {}
        err = g.act(pid, a if isinstance(a, str) else "", d, time.monotonic())
        if err and a != "emote":
            self._lr_send(pid, "lr_err", {"text": err, "a": a if isinstance(a, str) else ""})
        self._lr_host_step()
