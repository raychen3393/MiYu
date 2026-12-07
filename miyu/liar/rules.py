"""
萌宠骗子酒馆 · 规则和房主裁判(纯逻辑,不依赖界面)。

一副牌 26 张:K、Q、A、10 各 6 张,大王 2 张(大王是万能牌,永远算桌牌)。每人 6 次惩罚机会里藏 1 次「中招」
(代码里沿用 4.6.0 的「辣椒杯」叫法:drink / chili;4.6.1 起界面演成 6 发左轮)。
4.6.2 起加了 10,桌牌不那么好凑,更要骗;4.6.0/4.6.1 的旧牌堆是 20 张(没有 10),开局信息里的规则版本 rv
区分两者,新客户端也能核对旧房主的牌。
每一轮  1) 洗牌,每人发 5 张;从 K、Q、A、10 里随机翻一张当「桌牌」;
        2) 轮到的人扣着出 1~3 张,声称都是桌牌(可以说真话,也可以混假牌);
        3) 下一位二选一:相信(接着自己出牌),或者喊「骗子」翻开上一手;
        4) 翻开后只要有一张既不是桌牌也不是大王,出牌的人输;全是真的,喊骗子的人输;
        5) 输的人喝下一杯,喝到辣椒就出局。然后重新洗牌开新一轮。
胜负  最后一个没出局的人获胜。
边界  手里没牌的人轮到时只能喊骗子(所以每轮一定会结束);思考超时就托管:有上一手就相信并随机出 1 张,没牌就喊骗子。
防作弊  开局时房主公布「洗牌种子」的指纹(sha256),结束时公开种子。每一轮的牌、桌牌、每人的辣椒在第几杯
      都由种子算出来,大家的软件在结算时自动核对:房主中途改牌会被发现。
房主的电脑当裁判,每个人只收到自己的手牌;房主的软件知道所有牌(界面上不显示)。
"""
from __future__ import annotations

import hashlib
import os
import random
from collections import Counter

K, Q, A, T, JOKER = "K", "Q", "A", "T", "J"
RULE_VERSION = 2                                         # 2 = 26 张(4.6.2 起);1 = 旧的 20 张
RANKS = (K, Q, A, T)
DECK = (K,) * 6 + (Q,) * 6 + (A,) * 6 + (T,) * 6 + (JOKER,) * 2
LEGACY_RANKS = (K, Q, A)
LEGACY_DECK = (K,) * 6 + (Q,) * 6 + (A,) * 6 + (JOKER,) * 2
CARD_ORDER = {K: 0, Q: 1, A: 2, T: 3, JOKER: 4}
CARD_NAME = {K: "K", Q: "Q", A: "A", T: "10", JOKER: "王"}
HAND = 5
CUPS = 6
MAX_PLAY = 3
MIN_PLAYERS, MAX_PLAYERS = 2, 4
THINK_CHOICES = (20, 30, 45)
DEFAULTS = {"think": 30}
REVEAL_SECS = 3.6
DRINK_SECS = 3.6
EMOTES = ("😏 我从不骗人", "🤨 你确定?", "😂 哈哈哈", "😰 好紧张", "🍺 干杯!", "👀 我看穿你了")
EMOTE_GAP = 1.2
LOG_MAX = 400


def clean_settings(d) -> dict:
    out = dict(DEFAULTS)
    if isinstance(d, dict) and d.get("think") in THINK_CHOICES and type(d.get("think")) is int:
        out["think"] = d["think"]
    return out


# ---------------------------------------------------------------- 由种子决定的一切(客户端结算时用来核对)
def _rng(seed_hex: str, *tags) -> random.Random:
    h = hashlib.sha256("|".join([seed_hex, *map(str, tags)]).encode()).digest()
    return random.Random(int.from_bytes(h, "big"))


def commit_of(gid: str, seed_hex: str) -> str:
    """开局公布的指纹:看不出种子,结束时公开种子后谁都能核对。"""
    return hashlib.sha256(f"miyu-liar|{gid}|{seed_hex}".encode()).hexdigest()


def sort_hand(cards) -> list[str]:
    return sorted(cards, key=lambda c: CARD_ORDER.get(c, 9))


def deal_round(seed_hex: str, rd: int, order: list[str], rv: int = RULE_VERSION) -> tuple[dict[str, list[str]], str]:
    """第 rd 轮:按 order(本轮还活着的人,座位顺序)发牌,并翻出桌牌。rv=1 是 4.6.0/4.6.1 的旧牌堆。"""
    rng = _rng(seed_hex, "deal", rd)
    deck = list(DECK if rv >= 2 else LEGACY_DECK)
    rng.shuffle(deck)
    hands = {pid: sort_hand(deck[i * HAND:(i + 1) * HAND]) for i, pid in enumerate(order[:MAX_PLAYERS])}
    return hands, rng.choice(RANKS if rv >= 2 else LEGACY_RANKS)


def chili_cup(seed_hex: str, pid: str) -> int:
    """这个人的魔鬼辣椒藏在第几杯(1~6)。"""
    return _rng(seed_hex, "cup", pid).randint(1, CUPS)


def first_starter(seed_hex: str, n: int) -> int:
    return _rng(seed_hex, "start").randrange(max(1, n))


def is_lie(cards, table: str) -> bool:
    return any(c != table and c != JOKER for c in cards)


def is_sub_multiset(part, whole) -> bool:
    need, have = Counter(part), Counter(whole)
    return all(have[c] >= n for c, n in need.items())


class Game:
    def __init__(self, roster: list[dict], settings: dict | None = None, seed: int | None = None,
                 now: float = 0.0) -> None:
        if not (MIN_PLAYERS <= len(roster) <= MAX_PLAYERS):
            raise ValueError("人数不对")
        self.s = clean_settings(settings)
        raw = seed if seed is not None else int.from_bytes(os.urandom(16), "big")
        self.seed_hex = "%032x" % (int(raw) & ((1 << 128) - 1))
        self.gid = "%012x" % _rng(self.seed_hex, "gid").getrandbits(48)
        self.commit = commit_of(self.gid, self.seed_hex)
        self.seats = [r["id"] for r in roster]           # 座位顺序 = 进房间的顺序 = 出牌顺序
        self.nick = {r["id"]: str(r.get("nick", "?"))[:20] for r in roster}
        self.pets = {r["id"]: r["pet"] for r in roster if isinstance(r.get("pet"), dict)}
        self.alive = set(self.seats)
        self.left: set[str] = set()
        self.out: list[dict] = []                         # [{id, r, why: chili / left}]
        self.drunk = {pid: 0 for pid in self.seats}
        self.chili = {pid: chili_cup(self.seed_hex, pid) for pid in self.seats}
        self.hands: dict[str, list[str]] = {}
        self.table = ""
        self.round = 0
        self.turn: str | None = None
        self.last_play: dict | None = None                # {by, cards}:桌上等着被判断的那一手
        self.phase = ""
        self.phase_end = 0.0
        self.reveal: dict | None = None
        self.drink: dict | None = None
        self.log: list[dict] = []
        self.emo: list[dict] = []
        self._emo_t: dict[str, float] = {}
        self._emo_n = 0
        self.winner: str | None = None
        self.win_reason = ""
        self.version = 0
        self._auto_rng = _rng(self.seed_hex, "auto")
        self.new_round(now, self.seats[first_starter(self.seed_hex, len(self.seats))])

    # ---------------------------------------------------------------- 小工具
    def bump(self) -> None:
        self.version += 1

    def _log(self, e: dict) -> None:
        self.log.append(e)
        if len(self.log) > LOG_MAX:
            self.log = self.log[-LOG_MAX:]

    def next_alive(self, pid: str) -> str | None:
        """座位上 pid 之后第一个还活着的人(pid 自己出局了也照样往后找)。"""
        if not self.alive:
            return None
        n = len(self.seats)
        i = self.seats.index(pid) if pid in self.seats else -1
        for k in range(1, n + 1):
            q = self.seats[(i + k) % n]
            if q in self.alive:
                return q
        return None

    @property
    def over(self) -> bool:
        return self.phase == "over"

    # ---------------------------------------------------------------- 阶段
    def new_round(self, now: float, starter: str) -> None:
        self.round += 1
        order = [p for p in self.seats if p in self.alive]
        self.hands, self.table = deal_round(self.seed_hex, self.round, order)
        self.last_play = None
        self.reveal = None
        self.drink = None
        self.turn = starter if starter in self.alive else self.next_alive(starter)
        self.phase = "play"
        self.phase_end = now + self.s["think"]
        self._log({"k": "round", "r": self.round, "t": self.table, "o": order})
        self.bump()

    def _advance(self, now: float) -> None:
        self.turn = self.next_alive(self.turn) if self.turn else None
        self.phase_end = now + self.s["think"]
        self.bump()

    def finish(self, winner: str | None, reason: str) -> None:
        self.winner = winner
        self.win_reason = reason
        self.phase = "over"
        self.phase_end = 0.0
        self.turn = None
        self.bump()

    def _next_round_or_finish(self, now: float, loser: str) -> None:
        if len(self.alive) <= 1:
            w = next(iter(self.alive), None)
            self.finish(w, f"{self.nick.get(w, '?')} 撑到了最后" if w else "没有人活下来")
            return
        self.new_round(now, loser if loser in self.alive else (self.next_alive(loser) or loser))

    def _after_reveal(self, now: float) -> None:
        loser = (self.reveal or {}).get("loser")
        if loser not in self.alive:                      # 翻牌的时候输的人跑了:不用喝了
            self._next_round_or_finish(now, loser or self.seats[0])
            return
        self.drunk[loser] += 1
        n = self.drunk[loser]
        chili = n >= self.chili[loser]
        if chili:
            self.alive.discard(loser)
            self.out.append({"id": loser, "r": self.round, "why": "chili"})
        self.drink = {"who": loser, "n": n, "chili": chili}
        self._log({"k": "drink", "r": self.round, "by": loser, "n": n, "chili": chili})
        self.phase = "drink"
        self.phase_end = now + DRINK_SECS
        self.bump()

    # ---------------------------------------------------------------- 操作
    def act(self, pid: str, a: str, data: dict, now: float) -> str | None:
        if pid not in self.seats or pid in self.left or self.over:
            return "不在游戏中"
        data = data if isinstance(data, dict) else {}
        if a == "play":
            return self._play(pid, data.get("c"), now)
        if a == "liar":
            return self._liar(pid, now)
        if a == "emote":
            return self._emote(pid, data.get("e"), now)
        return "不认识的操作"

    def _play(self, pid: str, idx, now: float) -> str | None:
        if self.phase != "play" or self.turn != pid:
            return "还没轮到你"
        hand = self.hands.get(pid) or []
        if not hand:
            return "你没有牌了,只能喊骗子"
        if (not isinstance(idx, list) or not 1 <= len(idx) <= MAX_PLAY or any(type(i) is not int for i in idx)
                or len(set(idx)) != len(idx) or any(i < 0 or i >= len(hand) for i in idx)):
            return f"出 1~{MAX_PLAY} 张牌"
        pick = set(idx)
        cards = [hand[i] for i in sorted(pick)]
        if self.last_play is not None:
            self._log({"k": "trust", "r": self.round, "by": pid})
        self.hands[pid] = [c for i, c in enumerate(hand) if i not in pick]
        self.last_play = {"by": pid, "cards": cards}
        self._log({"k": "play", "r": self.round, "by": pid, "n": len(cards)})
        self._advance(now)
        return None

    def _liar(self, pid: str, now: float) -> str | None:
        if self.phase != "play" or self.turn != pid:
            return "还没轮到你"
        lp = self.last_play
        if lp is None:
            return "这轮还没人出牌"
        lie = is_lie(lp["cards"], self.table)
        loser = lp["by"] if lie else pid
        self.reveal = {"by": lp["by"], "caller": pid, "cards": list(lp["cards"]), "lie": lie, "loser": loser,
                       "t": self.table}
        self._log({"k": "liar", "r": self.round, "by": pid})
        self._log({"k": "reveal", "r": self.round, "by": lp["by"], "cards": list(lp["cards"]), "lie": lie,
                   "loser": loser})
        self.turn = None
        self.phase = "reveal"
        self.phase_end = now + REVEAL_SECS
        self.bump()
        return None

    def _emote(self, pid: str, e, now: float) -> str | None:
        if type(e) is not int or not 0 <= e < len(EMOTES):
            return "没有这个表情"
        if now - self._emo_t.get(pid, -1e9) < EMOTE_GAP:
            return "慢一点"
        self._emo_t[pid] = now
        self._emo_n += 1
        self.emo.append({"by": pid, "e": e, "n": self._emo_n})
        self.emo = self.emo[-12:]
        self.bump()
        return None

    # ---------------------------------------------------------------- 时间流逝
    def tick(self, now: float) -> None:
        if self.over or now < self.phase_end:
            return
        if self.phase == "play":
            self._auto(now)
        elif self.phase == "reveal":
            self._after_reveal(now)
        elif self.phase == "drink":
            self._next_round_or_finish(now, (self.drink or {}).get("who") or self.seats[0])

    def _auto(self, now: float) -> None:
        """思考超时(或掉线托管):有牌就相信并随机出 1 张;没牌就喊骗子。"""
        p = self.turn
        if p is None:
            return
        hand = self.hands.get(p) or []
        self._log({"k": "auto", "r": self.round, "by": p})
        if hand:
            self._play(p, [self._auto_rng.randrange(len(hand))], now)
        elif self.last_play is not None:
            self._liar(p, now)
        else:
            self._advance(now)

    def leave(self, pid: str, now: float) -> None:
        if pid not in self.seats or pid in self.left:
            return
        self.left.add(pid)
        was = pid in self.alive
        self.alive.discard(pid)
        self.hands.pop(pid, None)
        if was:
            self.out.append({"id": pid, "r": self.round, "why": "left"})
            self._log({"k": "leave", "r": self.round, "by": pid})
        if self.over:
            self.bump()
            return
        if was and self.phase == "play":
            if len(self.alive) <= 1:
                self._next_round_or_finish(now, pid)
            else:                                        # 有人跑了:这一轮作废,重新发牌
                self.new_round(now, self.turn if self.turn in self.alive else (self.next_alive(pid) or pid))
            return
        self.bump()

    # ---------------------------------------------------------------- 发给每个人的画面
    def start_info_for(self, pid: str) -> dict:
        return {"gid": self.gid, "s": self.s, "commit": self.commit, "rv": RULE_VERSION,
                "roster": [{"id": p, "nick": self.nick[p], "pet": self.pets.get(p) or {}} for p in self.seats]}

    def state_for(self, pid: str, now: float) -> dict:
        st = {
            "v": self.version, "ph": self.phase, "rd": self.round, "t": self.table,
            "left": round(max(0.0, self.phase_end - now), 1) if self.phase_end else 0,
            "turn": self.turn, "alive": sorted(self.alive), "gone": sorted(self.left),
            "cards": {p: len(self.hands.get(p) or []) for p in self.alive},
            "drunk": dict(self.drunk),
            "last": {"by": self.last_play["by"], "n": len(self.last_play["cards"])} if self.last_play else None,
            "hand": list(self.hands.get(pid) or []),
            "log": self.log[-60:], "emo": list(self.emo), "out": list(self.out),
        }
        if self.phase in ("reveal", "drink") and self.reveal is not None:
            st["rev"] = dict(self.reveal)
        if self.phase == "drink" and self.drink is not None:
            st["drink"] = dict(self.drink)
        if self.over:
            st["over"] = {"win": self.winner, "why": self.win_reason, "seed": self.seed_hex,
                          "chili": dict(self.chili), "drunk": dict(self.drunk)}
        return st
