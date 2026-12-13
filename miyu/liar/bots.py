"""
萌宠骗子酒馆 · 人机(4.7.0,纯逻辑,不依赖界面)。

机器人跑在房主的电脑上,但每一步只看 Game.state_for(自己) 给出的局面——和真人玩家收到的一模一样:
自己的手牌、桌牌、谁扣了几张、公开的翻牌记录、每人开过几枪。看不到别人的暗牌,也不知道谁的子弹在第几发。

三档难度:
  简单  随缘出牌,很少喊骗子
  普通  按「桌牌 6 张 + 大王 2 张」和自己手里的牌估算上一手是真话的概率,再决定信不信
  困难  在普通的基础上记住每个人被翻牌时骗过几次,算这一轮大家一共声称了多少张桌牌,
        自己弹巢越危险越不敢乱喊,手里没真牌时更愿意喊骗子
另有三种性格(老实人 / 老狐狸 / 疯狂赌徒)影响骗人和喊骗子的胆量;思考 1~4 秒,偶尔发表情。
"""
from __future__ import annotations

import math
import random
import uuid

from . import rules as R

LEVELS = ("easy", "normal", "hard")
LEVEL_NAME = {"easy": "简单", "normal": "普通", "hard": "困难"}
BOT_PREFIX = "bot:"
PERSONAS = (
    {"key": "honest", "title": "老实人", "bluff": 0.22, "call": 0.85},
    {"key": "fox", "title": "老狐狸", "bluff": 0.55, "call": 1.0},
    {"key": "gambler", "title": "疯狂赌徒", "bluff": 0.85, "call": 1.25},
)
NAMES = ("阿银", "豆包", "糯米", "团子", "可乐", "布丁", "芝麻", "栗子", "年糕", "奶盖", "汤圆", "麻薯")
GENUINE_TOTAL = 8                                   # 每一轮能当桌牌的:同点 6 张 + 大王 2 张


def is_bot_id(pid) -> bool:
    return isinstance(pid, str) and pid.startswith(BOT_PREFIX) and 5 <= len(pid) <= 24


def clean_level(v) -> str:
    return v if v in LEVELS else "normal"


def make_bot_member(level: str, taken_nicks=(), rng: random.Random | None = None) -> dict:
    """房间里的一个机器人座位:{id, nick, pet, bot: 难度, persona, rv}。"""
    from ..fun import ACCESSORIES, COAT_BY_ID, EYE_BY_ID, SPECIES
    rng = rng or random.Random()
    level = clean_level(level)
    persona = rng.choice(PERSONAS)
    taken = set(taken_nicks)
    names = [n for n in NAMES if not any(n in t for t in taken)] or list(NAMES)
    nick = f"🤖{persona['title']}·{rng.choice(names)}"[:20]
    basic = [a[0] for a in ACCESSORIES if 1 <= a[2] <= 30]
    pet = {
        "sp": rng.choice(list(SPECIES)),
        "lv": rng.randint(6, 45),
        "wear": rng.sample(basic, k=min(len(basic), rng.choice((0, 1, 1, 2)))),
        "coat": rng.choice(list(COAT_BY_ID)),
        "eyes": rng.choice(list(EYE_BY_ID)),
        "pn": nick[1:][-4:],
    }
    return {"id": BOT_PREFIX + uuid.uuid4().hex[:10], "nick": nick, "pet": pet, "bot": level,
            "persona": persona["key"], "rv": R.RULE_VERSION}


def _comb(n: int, k: int) -> int:
    return math.comb(n, k) if 0 <= k <= n else 0


def p_can_be_true(n_played: int, held_before: int, genuine_left: int, unknown: int) -> float:
    """对方出牌前手里有 held_before 张(从 unknown 张未知牌里来,其中 genuine_left 张是真牌),
    他手里至少有 n_played 张真牌(也就是这一手「有可能」全是真的)的概率。"""
    held_before = max(n_played, min(held_before, unknown))
    total = _comb(unknown, held_before)
    if total <= 0:
        return 0.5
    ok = sum(_comb(genuine_left, x) * _comb(unknown - genuine_left, held_before - x)
             for x in range(n_played, held_before + 1))
    return max(0.0, min(1.0, ok / total))


class LiarBot:
    def __init__(self, pid: str, level: str = "normal", persona: str | None = None, seed=None) -> None:
        self.pid = pid
        self.level = clean_level(level)
        self.persona = next((p for p in PERSONAS if p["key"] == persona), PERSONAS[1])
        self.rng = random.Random(seed if seed is not None else pid)
        self._turn_key = None
        self._due = 0.0
        self._dealt: dict[int, list[str]] = {}       # 每轮发到的牌(算概率用)
        self.big = False                             # 4.7.3:5~6 人局用 35 张牌堆(房主开局时设置)
        self._seen_log = 0
        self.lie_seen: dict[str, int] = {}           # 被翻牌时骗人的次数
        self.truth_seen: dict[str, int] = {}         # 被翻牌时说真话的次数
        self._emo_t = -1e9
        self._pending_emo: tuple[float, int] | None = None

    # ---------------------------------------------------------------- 观察公开记录
    def _observe(self, view: dict, now: float) -> None:
        log = view.get("log") or []
        if len(log) < self._seen_log:                # 记录被截短:从头再数一遍也没关系(只多不少地记)
            self._seen_log = 0
        for e in log[self._seen_log:]:
            if not isinstance(e, dict):
                continue
            k, by = e.get("k"), e.get("by")
            if k == "reveal" and isinstance(by, str) and by != self.pid and not e.get("devil"):
                bucket = self.lie_seen if e.get("lie") else self.truth_seen
                bucket[by] = bucket.get(by, 0) + 1
            self._react_to(e, now)
        self._seen_log = len(log)
        rd = view.get("rd")
        hand = view.get("hand") or []
        if type(rd) is int and rd not in self._dealt and len(hand) == R.HAND:
            self._dealt[rd] = list(hand)

    def _react_to(self, e: dict, now: float) -> None:
        """看到公开事件,偶尔发个表情(真人也会这样)。"""
        k, by = e.get("k"), e.get("by")
        pick = None
        if k == "liar" and by == self.pid:
            pick = 5                                  # 👀 我看穿你了
        elif k == "play" and by == self.pid and self.rng.random() < 0.25:
            pick = 0                                  # 😏 我从不骗人
        elif k == "drink" and by == self.pid and not e.get("chili"):
            pick = 3                                  # 😰 好紧张
        elif k == "drink" and by != self.pid and e.get("chili"):
            pick = 4                                  # 🍺 干杯!
        elif k == "reveal" and e.get("lie") and by == self.pid:
            pick = 2                                  # 😂 哈哈哈(被抓也嘴硬)
        if pick is None:
            return
        chance = {"easy": 0.25, "normal": 0.35, "hard": 0.3}[self.level]
        if self.rng.random() < chance and now - self._emo_t > 6.0:
            self._pending_emo = (now + self.rng.uniform(0.6, 2.2), pick)

    def take_emote(self, now: float) -> int | None:
        """该发表情了就返回表情编号(房主替它发)。"""
        if self._pending_emo is None or now < self._pending_emo[0]:
            return None
        e = self._pending_emo[1]
        self._pending_emo = None
        self._emo_t = now
        return e if 0 <= e < len(R.EMOTES) else None

    # ---------------------------------------------------------------- 决策
    def decide(self, view: dict, now: float, think: int = 30) -> dict | None:
        """轮到自己且想好了,返回 {"a": "play"/"liar", "d": {...}};否则 None。"""
        self._observe(view, now)
        if view.get("ph") != "play" or view.get("turn") != self.pid:
            self._turn_key = None
            return None
        key = (view.get("rd"), view.get("v"), (view.get("last") or {}).get("by"))
        if key != self._turn_key:
            self._turn_key = key
            lo, hi = {"easy": (0.8, 2.6), "normal": (1.2, 3.4), "hard": (1.5, 3.9)}[self.level]
            self._due = now + min(self.rng.uniform(lo, hi), max(1.0, think - 3))
        if now < self._due:
            return None
        hand = list(view.get("hand") or [])
        last = view.get("last") if isinstance(view.get("last"), dict) else None
        if not hand:
            return {"a": "liar", "d": {}} if last else None
        if last and self._want_call(view, hand, last):
            return {"a": "liar", "d": {}}
        return {"a": "play", "d": {"c": self._choose_play(view, hand)}}

    def _genuine(self, hand: list[str], table: str) -> list[int]:
        return [i for i, c in enumerate(hand) if c == table or c == R.JOKER]

    def p_truth(self, view: dict, hand: list[str], last: dict) -> float:
        """上一手全是真牌的概率(只用公开信息和自己的牌)。"""
        table = view.get("t") or ""
        n = int(last.get("n") or 1)
        by = last.get("by")
        rd = view.get("rd")
        dealt = self._dealt.get(rd) or hand
        mine_genuine = sum(1 for c in dealt if c == table or c == R.JOKER)
        deck = R.deck_for(self.big)
        total = sum(1 for c in deck if c == table or c == R.JOKER) if table else GENUINE_TOTAL
        genuine_left = max(0, total - mine_genuine)
        unknown = len(deck) - len(dealt)
        cards = view.get("cards") if isinstance(view.get("cards"), dict) else {}
        held_before = int(cards.get(by, 0)) + n
        p = p_can_be_true(n, held_before, genuine_left, unknown)
        if self.level == "easy":
            return 0.5 * p + 0.25
        # 有真牌的人通常会出真牌,但也会骗
        lies = self.lie_seen.get(by, 0)
        truths = self.truth_seen.get(by, 0)
        honesty = (truths + 2.0) / (lies + truths + 3.0)     # 先验 2/3 说真话
        p *= 0.55 + 0.45 * honesty
        if self.level == "hard":
            claimed = 0                                       # 这一轮大家一共声称了几张桌牌
            log = view.get("log") or []
            for e in log:
                if isinstance(e, dict) and e.get("r") == rd and e.get("k") == "play" and e.get("by") != self.pid:
                    claimed += int(e.get("n") or 0)
            if claimed > genuine_left:
                p *= 0.25                                     # 声称的真牌比剩下的还多:肯定有人骗
            elif claimed > genuine_left - 1:
                p *= 0.6
        return max(0.0, min(1.0, p))

    def _want_call(self, view: dict, hand: list[str], last: dict) -> bool:
        table = view.get("t") or ""
        p = self.p_truth(view, hand, last)
        if self.level == "easy":
            n = int(last.get("n") or 1)
            return self.rng.random() < (0.10 + 0.07 * n) * self.persona["call"]
        has_true = bool(self._genuine(hand, table))
        if self.level == "hard" and not has_true and self._next_cards(view) == 0:
            return True                                       # 下家没牌只能喊骗子:我只能骗 → 必输,不如现在喊
        # 相信之后自己要出牌:手里没真牌就只能骗,被抓的风险更大,所以更愿意直接喊
        trust_risk = 0.18 if has_true else 0.5
        thr = trust_risk * self.persona["call"] + 0.12
        if self.level == "hard":
            drunk = view.get("drunk") if isinstance(view.get("drunk"), dict) else {}
            mine = int(drunk.get(self.pid, 0))
            danger = 1.0 / max(1, R.CUPS - mine)              # 下一枪中弹的机会
            thr -= 0.18 * danger                              # 越危险越不敢乱喊
            if R.DEVIL in hand:
                thr -= 0.08                                   # 恶魔牌在自己手里:上一手不可能有恶魔
        thr += self.rng.uniform(-0.06, 0.06)
        return p < thr

    def _next_cards(self, view: dict) -> int | None:
        """下家手里还有几张(从本轮公开的出牌顺序推出来)。"""
        order = None
        for e in reversed(view.get("log") or []):
            if isinstance(e, dict) and e.get("k") == "round" and e.get("r") == view.get("rd"):
                order = [p for p in e.get("o") or [] if isinstance(p, str)]
                break
        alive = set(view.get("alive") or [])
        if not order or self.pid not in order:
            return None
        i = order.index(self.pid)
        for k in range(1, len(order)):
            q = order[(i + k) % len(order)]
            if q in alive:
                cards = view.get("cards") if isinstance(view.get("cards"), dict) else {}
                return int(cards.get(q, 0))
        return None

    def _choose_play(self, view: dict, hand: list[str]) -> list[int]:
        table = view.get("t") or ""
        genuine = self._genuine(hand, table)
        fakes = [i for i, c in enumerate(hand) if i not in genuine and c != R.DEVIL]
        devil = [i for i, c in enumerate(hand) if c == R.DEVIL]
        rng = self.rng
        alive = [p for p in view.get("alive") or [] if p != self.pid]
        if devil and (self.level == "easy" or (len(alive) >= 2 and rng.random() < 0.55)
                      or (len(alive) == 1 and rng.random() < 0.35)):
            extra = genuine[:1] if genuine and rng.random() < 0.5 else []
            return sorted(devil[:1] + extra)
        if self.level == "easy":
            k = min(len(hand), rng.randint(1, 2))
            return sorted(rng.sample(range(len(hand)), k))
        if genuine:
            weights = (78, 18, 4) if self.level == "hard" else (45, 40, 15)   # 困难:省着出真牌,撑得更久
            k = min(len(genuine), rng.choices((1, 2, 3), weights=weights)[0])
            pick = rng.sample(genuine, k)
            bluff_add = self.persona["bluff"] * (0.12 if self.level == "hard" else 0.3)
            if fakes and len(pick) < R.MAX_PLAY and rng.random() < bluff_add:
                pick.append(rng.choice(fakes))                # 夹一张假牌顺手清手牌
            return sorted(pick)
        pool = fakes or devil or list(range(len(hand)))
        k = 2 if len(pool) >= 2 and rng.random() < self.persona["bluff"] * 0.5 else 1
        return sorted(rng.sample(pool, k))
