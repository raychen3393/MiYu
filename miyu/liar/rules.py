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
恶魔牌(4.7.0 房间选项,规则版本 rv=3) 每轮发牌后把其中一个人的一张牌换成「恶魔牌」。恶魔牌照样算假牌;
      但出了恶魔牌被喊骗子时,出牌的人不用开枪,桌上其他还活着的人轮流各扣一枪。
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

K, Q, A, T, JOKER, DEVIL = "K", "Q", "A", "T", "J", "D"
RULE_VERSION = 5                                         # 5 = 5~6 人局 35 张(4.7.3);4 = 保底发牌(4.7.2);3 = 恶魔牌(4.7.0);2 = 26 张(4.6.2 起);1 = 旧的 20 张
BASE_RULE_VERSION = 2                                    # 普通房间仍按 rv=2 发开局信息:4.6.2~4.6.5 照常同桌、照常核对
RANKS = (K, Q, A, T)
DECK = (K,) * 6 + (Q,) * 6 + (A,) * 6 + (T,) * 6 + (JOKER,) * 2
# 4.7.3:5~6 人的局用 35 张(各 8 张 + 3 张王,发掉 30 张剩 5 张);桌牌 + 王占整副牌的比例和 26 张时差不多(31%)
BIG_DECK = (K,) * 8 + (Q,) * 8 + (A,) * 8 + (T,) * 8 + (JOKER,) * 3
BASE_SEATS = 4                                           # 26 张牌堆最多 4 人;再多就换 BIG_DECK
LEGACY_RANKS = (K, Q, A)
LEGACY_DECK = (K,) * 6 + (Q,) * 6 + (A,) * 6 + (JOKER,) * 2
CARD_ORDER = {K: 0, Q: 1, A: 2, T: 3, JOKER: 4, DEVIL: 5}
CARD_NAME = {K: "K", Q: "Q", A: "A", T: "10", JOKER: "王", DEVIL: "恶魔"}
HAND = 5
CUPS = 6
MAX_PLAY = 3
MIN_PLAYERS, MAX_PLAYERS = 2, 6
THINK_CHOICES = (20, 30, 45)
DEFAULTS = {"think": 30}
REVEAL_SECS = 3.6
# 4.7.0 开枪悬念:扣扳机后第 SHOT_AT 秒才响枪(心跳 + 慢推镜头),在这之前所有画面都不透露是不是中弹;
# 恶魔牌一次要好几个人开枪时,后面的人每隔 SHOT_GAP 秒依次扣一枪。
SHOT_AT = 2.5
SHOT_GAP = 2.2
DRINK_SECS = SHOT_AT + 1.6
EMOTES = ("😏 我从不骗人", "🤨 你确定?", "😂 哈哈哈", "😰 好紧张", "🍺 干杯!", "👀 我看穿你了",
          # 4.7.2 新增 10 个(房主是旧版本时只能用前 6 个,见 LEGACY_EMOTES)
          "🙏 放我一马", "😎 稳如老狗", "🤫 嘘……", "😭 我太难了", "🔫 来啊开枪!", "👏 漂亮!",
          "🥶 手在抖", "🤡 我是小丑", "💀 我完了", "🤝 合作愉快")
LEGACY_EMOTES = 6                                        # 4.7.1 及以前的房主只认前 6 个
# 4.7.3 遗言:被淘汰的人可以选一句,大字幕显示给全桌(每局每人一次)
LAST_WORDS = ("😤 我会回来的!", "🤥 你们都是骗子!", "🥲 告诉我妈我爱她", "🙅 这把不算!",
              "🍺 替我喝完这杯", "👋 我先走一步了", "😈 做鬼也不放过你们", "🤡 下辈子还当骗子")
DEATH_STYLES = 8                                         # 4.7.3 淘汰动作:0~6 普通,7 是稀有的礼花(约 5%)
RARE_DEATH = 7
SURVIVE_STYLES = 4                                       # 4.7.3 空枪庆祝:擦汗 / 比耶 / 亲一下枪 / 瘫椅背喘气
EMOTE_GAP = 1.2
LOG_MAX = 400


def clean_settings(d) -> dict:
    """房间设置。恶魔牌 / 保底发牌只有打开时才出现 "devil": True / "gt": True(关着时和 4.6.x 的设置一模一样)。"""
    out = dict(DEFAULTS)
    if isinstance(d, dict) and d.get("think") in THINK_CHOICES and type(d.get("think")) is int:
        out["think"] = d["think"]
    if isinstance(d, dict) and d.get("devil") is True:
        out["devil"] = True
    if isinstance(d, dict) and d.get("gt") is True:
        out["gt"] = True
    return out


def rule_version_for(settings, players: int = 0) -> int:
    """这局需要的最低规则版本:5~6 人 5,保底发牌房间 4,恶魔牌房间 3,其它 2。"""
    if players > BASE_SEATS:
        return 5
    s = clean_settings(settings)
    if s.get("gt"):
        return 4
    return 3 if s.get("devil") else BASE_RULE_VERSION


def version_text(rv: int) -> str:
    """这个规则版本最低要哪个密语版本(提示文字用)。"""
    return {5: "4.7.3", 4: "4.7.2", 3: "4.7.0"}.get(rv, "4.6.2")


def deck_for(big: bool) -> tuple:
    return BIG_DECK if big else DECK


def _hash_int(*parts) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12], 16)


def death_style(gid: str, rd: int, pid: str) -> int:
    """4.7.3 这个人这一轮被淘汰时用哪个动作(大家按同样的局号 / 轮数 / id 算,看到的是同一个;约 5% 是稀有礼花)。"""
    v = _hash_int("death", gid, rd, pid)
    return RARE_DEATH if v % 100 < 5 else (v // 100) % RARE_DEATH


def survive_style(gid: str, rd: int, pid: str, n: int) -> int:
    """4.7.3 空枪活下来时的庆祝动作。"""
    return _hash_int("survive", gid, rd, pid, n) % SURVIVE_STYLES


def drink_secs(shooters: int) -> float:
    """一次开枪惩罚的演出时长(恶魔牌时好几个人依次开枪)。"""
    return DRINK_SECS + max(0, int(shooters) - 1) * SHOT_GAP


# ---------------------------------------------------------------- 由种子决定的一切(客户端结算时用来核对)
def _rng(seed_hex: str, *tags) -> random.Random:
    h = hashlib.sha256("|".join([seed_hex, *map(str, tags)]).encode()).digest()
    return random.Random(int.from_bytes(h, "big"))


def commit_of(gid: str, seed_hex: str) -> str:
    """开局公布的指纹:看不出种子,结束时公开种子后谁都能核对。"""
    return hashlib.sha256(f"miyu-liar|{gid}|{seed_hex}".encode()).hexdigest()


def sort_hand(cards) -> list[str]:
    return sorted(cards, key=lambda c: CARD_ORDER.get(c, 9))


def deal_round(seed_hex: str, rd: int, order: list[str], rv: int = RULE_VERSION,
               devil: bool = False, guarantee: bool = False, big: bool = False) -> tuple[dict[str, list[str]], str]:
    """第 rd 轮:按 order(本轮还活着的人,座位顺序)发牌,并翻出桌牌。rv=1 是 4.6.0/4.6.1 的旧牌堆。
    devil=True(且 rv>=3)时,再用单独的随机序列把某个人的一张牌换成恶魔牌:普通牌和桌牌与不开恶魔牌时完全一样。
    guarantee=True(且 rv>=4,4.7.2 保底发牌)时,最后再保证每人至少有 1 张桌牌或王(见 _guarantee)。
    big=True(且 rv>=5,4.7.3 开局时 5~6 人)时整局都用 35 张的 BIG_DECK(后面人少了也不换)。"""
    rng = _rng(seed_hex, "deal", rd)
    deck = list(BIG_DECK if big and rv >= 5 else DECK if rv >= 2 else LEGACY_DECK)
    rng.shuffle(deck)
    n = len(order[:MAX_PLAYERS])
    hands = {pid: sort_hand(deck[i * HAND:(i + 1) * HAND]) for i, pid in enumerate(order[:MAX_PLAYERS])}
    table = rng.choice(RANKS if rv >= 2 else LEGACY_RANKS)
    if devil and rv >= 3 and hands:
        drng = _rng(seed_hex, "devil", rd)
        holder = drng.choice(list(hands))
        h = list(hands[holder])
        h[drng.randrange(len(h))] = DEVIL
        hands[holder] = sort_hand(h)
    if guarantee and rv >= 4 and hands:
        _guarantee(hands, deck[n * HAND:], table, _rng(seed_hex, "guarantee", rd))
    return hands, table


def _good(c: str, table: str) -> bool:
    return c == table or c == JOKER


def _guarantee(hands: dict[str, list[str]], rest: list[str], table: str, grng: random.Random) -> None:
    """4.7.2 保底发牌:谁手里一张桌牌和王都没有,就用没发出去的牌里第一张桌牌 / 王换掉他一张牌;
    没发出去的牌里也没有了,就从手里有 2 张以上的人那里换一张过来(给他换回一张普通牌)。恶魔牌不会被换走。"""
    rest = list(rest)
    for pid in list(hands):
        h = list(hands[pid])
        if any(_good(c, table) for c in h):
            continue
        swap = [i for i, c in enumerate(h) if c != DEVIL]
        if not swap:
            continue
        k = swap[grng.randrange(len(swap))]
        j = next((i for i, c in enumerate(rest) if _good(c, table)), None)
        if j is not None:
            h[k], rest[j] = rest[j], h[k]
        else:
            donor = next((q for q in hands if q != pid and sum(_good(c, table) for c in hands[q]) >= 2), None)
            if donor is None:
                continue
            d = list(hands[donor])
            gi = next(i for i, c in enumerate(d) if _good(c, table))
            h[k], d[gi] = d[gi], h[k]
            hands[donor] = sort_hand(d)
        hands[pid] = sort_hand(h)


def chili_cup(seed_hex: str, pid: str) -> int:
    """这个人的魔鬼辣椒藏在第几杯(1~6)。"""
    return _rng(seed_hex, "cup", pid).randint(1, CUPS)


def first_starter(seed_hex: str, n: int) -> int:
    return _rng(seed_hex, "start").randrange(max(1, n))


def is_lie(cards, table: str) -> bool:
    return any(c != table and c != JOKER for c in cards)        # 恶魔牌也算假牌


STAT_KEYS = ("lies", "bluffs", "caught", "calls_ok", "calls_bad", "pulls", "dodges", "devils", "funny")


def awards_from_stats(stats: dict, seats: list[str]) -> list[dict]:
    """4.7.0 结算颁奖:由房主结算时公开的每人统计算出来(并列就都给)。
    🦊 最佳骗子(骗过去最多) 👁 火眼金睛(喊对最多) 🤡 冤种(喊错最多) 🍀 命硬(空枪最多) 😈 恶魔之手(恶魔牌坑到人)
    💀 最搞笑出局(4.7.3:抽到稀有的礼花淘汰动作)。"""
    defs = (("bluffs", "🦊", "最佳骗子", "骗过去 {n} 次"), ("calls_ok", "👁", "火眼金睛", "喊对 {n} 次"),
            ("calls_bad", "🤡", "冤种", "喊错 {n} 次"), ("dodges", "🍀", "命硬", "空枪 {n} 次"),
            ("devils", "😈", "恶魔之手", "恶魔牌坑到 {n} 次"), ("funny", "💀", "最搞笑出局", "被礼花炸出局"))
    out = []
    if not isinstance(stats, dict):
        return out
    for key, ico, title, fmt in defs:
        vals = {}
        for pid in seats:
            st = stats.get(pid)
            v = st.get(key) if isinstance(st, dict) else None
            if type(v) is int and v > 0:
                vals[pid] = v
        if not vals:
            continue
        best = max(vals.values())
        out.append({"k": key, "ico": ico, "title": title, "text": fmt.format(n=best),
                    "who": [p for p in seats if vals.get(p) == best]})
    return out


def is_sub_multiset(part, whole) -> bool:
    need, have = Counter(part), Counter(whole)
    return all(have[c] >= n for c, n in need.items())


class Game:
    def __init__(self, roster: list[dict], settings: dict | None = None, seed: int | None = None,
                 now: float = 0.0) -> None:
        if not (MIN_PLAYERS <= len(roster) <= MAX_PLAYERS):
            raise ValueError("人数不对")
        self.s = clean_settings(settings)
        self.devil = bool(self.s.get("devil"))
        self.guarantee = bool(self.s.get("gt"))
        self.big = len(roster) > BASE_SEATS                     # 4.7.3:开局时 5~6 人,整局用 35 张
        self.rv = rule_version_for(self.s, len(roster))
        self.lastwords: list[dict] = []                         # 4.7.3 遗言 [{"by", "w", "n"}]
        self._lw_n = 0
        raw = seed if seed is not None else int.from_bytes(os.urandom(16), "big")
        self.seed_hex = "%032x" % (int(raw) & ((1 << 128) - 1))
        self.gid = "%012x" % _rng(self.seed_hex, "gid").getrandbits(48)
        self.commit = commit_of(self.gid, self.seed_hex)
        self.seats = [r["id"] for r in roster]           # 座位顺序 = 进房间的顺序 = 出牌顺序
        self.nick = {r["id"]: str(r.get("nick", "?"))[:20] for r in roster}
        self.pets = {r["id"]: r["pet"] for r in roster if isinstance(r.get("pet"), dict)}
        self.bots = {r["id"] for r in roster if r.get("bot")}          # 4.7.0 人机座位(房主替它们出手)
        self.alive = set(self.seats)
        self.left: set[str] = set()
        self.out: list[dict] = []                         # [{id, r, why: chili / left}]
        self.drunk = {pid: 0 for pid in self.seats}
        self.chili = {pid: chili_cup(self.seed_hex, pid) for pid in self.seats}
        self.stats = {pid: {k: 0 for k in STAT_KEYS} for pid in self.seats}     # 4.7.0 结算颁奖用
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
        self.hands, self.table = deal_round(self.seed_hex, self.round, order, self.rv, self.devil, self.guarantee,
                                            self.big)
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
        rev = self.reveal or {}
        loser = rev.get("loser")
        losers = rev.get("losers") if isinstance(rev.get("losers"), list) else [loser]
        shots = []
        for who in losers:
            if who not in self.alive:                    # 翻牌的时候输的人跑了:不用开枪了
                continue
            self.drunk[who] += 1
            n = self.drunk[who]
            chili = n >= self.chili[who]
            self.stats[who]["pulls"] += 1
            if chili:
                self.alive.discard(who)
                self.out.append({"id": who, "r": self.round, "why": "chili"})
                if death_style(self.gid, self.round, who) == RARE_DEATH:
                    self.stats[who]["funny"] += 1            # 4.7.3 稀有礼花淘汰 → 💀 最搞笑出局
            else:
                self.stats[who]["dodges"] += 1
            shots.append({"who": who, "n": n, "chili": chili})
            self._log({"k": "drink", "r": self.round, "by": who, "n": n, "chili": chili})
        if not shots:
            self._next_round_or_finish(now, loser or self.seats[0])
            return
        self.drink = dict(shots[0])
        if len(shots) > 1:
            self.drink["multi"] = shots                  # 4.7.0 恶魔牌:好几个人依次开枪(旧客户端只看第一个)
        self.phase = "drink"
        self.phase_end = now + drink_secs(len(shots))
        self.bump()

    # ---------------------------------------------------------------- 操作
    def act(self, pid: str, a: str, data: dict, now: float) -> str | None:
        if pid not in self.seats or pid in self.left:
            return "不在游戏中"
        data = data if isinstance(data, dict) else {}
        if a == "lastword":                              # 4.7.3 遗言:结束以后(最后一枪)也能留
            return self._lastword(pid, data.get("w"))
        if self.over:
            return "不在游戏中"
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
            prev = self.last_play
            if is_lie(prev["cards"], self.table) and prev["by"] in self.stats:
                self.stats[prev["by"]]["bluffs"] += 1          # 骗过去了:下一个人信了
        if is_lie(cards, self.table):
            self.stats[pid]["lies"] += 1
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
        devil = DEVIL in lp["cards"]
        loser = lp["by"] if lie else pid
        losers = None
        if devil:                                          # 恶魔牌:出牌的人没事,其他活着的人从喊骗子的人起依次开枪
            n = len(self.seats)
            k = self.seats.index(pid)
            losers = [q for q in (self.seats[(k + i) % n] for i in range(n)) if q in self.alive and q != lp["by"]]
            loser = losers[0] if losers else lp["by"]
            self.stats[lp["by"]]["devils"] += 1
            self.stats[pid]["calls_bad"] += 1
        elif lie:
            self.stats[pid]["calls_ok"] += 1
            self.stats[lp["by"]]["caught"] += 1
        else:
            self.stats[pid]["calls_bad"] += 1
        self.reveal = {"by": lp["by"], "caller": pid, "cards": list(lp["cards"]), "lie": lie, "loser": loser,
                       "t": self.table}
        rev_log = {"k": "reveal", "r": self.round, "by": lp["by"], "cards": list(lp["cards"]), "lie": lie,
                   "loser": loser}
        if losers is not None:
            self.reveal["devil"] = True
            self.reveal["losers"] = list(losers)
            rev_log["devil"] = True
            rev_log["losers"] = list(losers)
        self._log({"k": "liar", "r": self.round, "by": pid})
        self._log(rev_log)
        self.turn = None
        self.phase = "reveal"
        self.phase_end = now + REVEAL_SECS
        self.bump()
        return None

    def _lastword(self, pid: str, w) -> str | None:
        if type(w) is not int or not 0 <= w < len(LAST_WORDS):
            return "没有这句遗言"
        if not any(o.get("id") == pid and o.get("why") == "chili" for o in self.out):
            return "还没出局"
        if any(x["by"] == pid for x in self.lastwords):
            return "遗言只能留一次"
        self._lw_n += 1
        self.lastwords.append({"by": pid, "w": w, "n": self._lw_n})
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
        return {"gid": self.gid, "s": self.s, "commit": self.commit, "rv": self.rv, "ne": len(EMOTES), "lw": 1,
                "roster": [{"id": p, "nick": self.nick[p], "pet": self.pets.get(p) or {}, **({"bot": True} if p in self.bots else {})}
                           for p in self.seats]}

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
        if self.lastwords:
            st["lw"] = list(self.lastwords)
        if self.phase in ("reveal", "drink") and self.reveal is not None:
            st["rev"] = dict(self.reveal)
        if self.phase == "drink" and self.drink is not None:
            st["drink"] = dict(self.drink)
        if self.over:
            st["over"] = {"win": self.winner, "why": self.win_reason, "seed": self.seed_hex,
                          "chili": dict(self.chili), "drunk": dict(self.drunk),
                          "stats": {p: dict(v) for p, v in self.stats.items()}}
        return st
