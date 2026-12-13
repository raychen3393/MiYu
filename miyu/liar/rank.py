"""
萌宠骗子酒馆 · 局域网排行榜与段位(4.7.1,纯数据,不依赖界面)。

名片  每个人把自己的酒馆战绩用身份私钥签名后发给在线的人(lr_card):
      {"v":1, "id":身份公钥, "n":昵称, "sp":宠物种类, "pn":宠物名, "hat":有没有酒馆之王礼帽,
       "g":真人局数, "w":胜场, "bl":骗过去, "co":喊对, "cb":喊错, "dg":空枪, "dv":恶魔牌坑到人,
       "r":段位积分, "wk":本周编号, "wg":本周局数, "ww":本周胜场, "rc":[[局号, 赢了没, 几人局], ...最近 30 局], "ts":毫秒}
      有人上线时把手上的名片转给他,所以不在线的人也上榜(标注多久前)。
防作弊 签名保证名片是本人发的、内容没被别人改过;另外每局结束时房主公开洗牌种子、大家都核对过,
      所以我自己记的「这局谁赢了」是可靠的:别人名片里出现我也在场的局,输赢和我的记录对不上就标成可疑。
      再加上合理性检查(胜场不超过局数、积分一局最多变 40 分等)。可疑的名片不参与排名。
段位  只算真人局(人机局不上榜)。按名次两两比较的多人 Elo:K = 32,起始 1000;前 5 局是定级赛。
"""
from __future__ import annotations

import time

from .. import crypto as C
from ..fun import SPECIES
from ..petrank import ago, week_key  # noqa: F401  (ago 给界面用)

MAX_CARDS = 400
FUTURE_MS = 10 * 60 * 1000
RECENT_MAX = 30
START_RATING = 1000
K_FACTOR = 32
MAX_STEP = 40                     # 一局最多变化的积分(多人 Elo 的理论上限是 K)
PLACEMENT_GAMES = 5
MIN_RATE_GAMES = 10
TIERS = ((1250, "🎩", "酒馆之王"), (1150, "💎", "钻石赌神"), (1050, "🥇", "黄金老狐狸"),
         (950, "🥈", "白银老千"), (0, "🥉", "青铜骗子"))
BOARDS = (
    ("wins", "👑 胜场", "按真人局总胜场排,同胜场比段位积分。"),
    ("rate", "📈 胜率", f"按胜率排,至少打满 {MIN_RATE_GAMES} 局真人局才上榜。"),
    ("bluff", "🦊 骗术", "按「骗过去」的总次数排:扣下的假牌没被人喊破。"),
    ("eye", "👁 火眼", "按「喊骗子喊对」的总次数排。"),
    ("lucky", "🍀 命硬", "按「扣扳机空枪活下来」的总次数排。"),
    ("week", "📅 本周", "按本周(本机时间周一 0:00 起)的真人局胜场排,每周一清零。"),
)
_INT_KEYS = ("g", "w", "bl", "co", "cb", "dg", "dv", "r", "wg", "ww")


def tier_of(rating: int, games: int) -> dict:
    """段位:前 5 局是定级赛。"""
    if games < PLACEMENT_GAMES:
        return {"ico": "🎲", "name": f"定级中 {games}/{PLACEMENT_GAMES}", "placed": False}
    for floor, ico, name in TIERS:
        if rating >= floor:
            return {"ico": ico, "name": name, "placed": True}
    return {"ico": TIERS[-1][1], "name": TIERS[-1][2], "placed": True}


def placement(win, out: list, seats: list[str]) -> list[str]:
    """这一局的名次:赢家第一,然后按出局顺序倒着排(最后出局的是第二名)。"""
    order = [win] if isinstance(win, str) and win in seats else []
    for o in reversed(out or []):
        pid = o.get("id") if isinstance(o, dict) else None
        if isinstance(pid, str) and pid in seats and pid not in order:
            order.append(pid)
    order += [p for p in seats if p not in order]
    return order


def elo_delta(me: str, order: list[str], ratings: dict[str, int]) -> int:
    """多人 Elo:和每个对手两两比较(名次在前算赢),总变化 = K/(n-1) × Σ(实际 - 期望)。"""
    if me not in order or len(order) < 2:
        return 0
    mine = ratings.get(me, START_RATING)
    my_pos = order.index(me)
    total = 0.0
    for pos, q in enumerate(order):
        if q == me:
            continue
        exp = 1.0 / (1.0 + 10 ** ((ratings.get(q, START_RATING) - mine) / 400.0))
        total += (1.0 if my_pos < pos else 0.0) - exp
    d = round(K_FACTOR / (len(order) - 1) * total)
    return max(-MAX_STEP, min(MAX_STEP, int(d)))


# ---------------------------------------------------------------- 名片
def make_card(pid: str, nick: str, species: str, pet_name: str, hat: bool, stats: dict, week: str,
              recent: list, ts_ms: int | None = None) -> dict:
    st = stats if isinstance(stats, dict) else {}

    def gi(k: str, default: int = 0) -> int:
        v = st.get(k, default)
        return max(0, int(v)) if type(v) is int else default
    wk_now = week_key()
    same_week = week == wk_now
    card = {"v": 1, "id": pid, "n": str(nick)[:24], "sp": species if species in SPECIES else "cat",
            "pn": str(pet_name)[:8], "hat": bool(hat),
            "g": gi("games"), "w": gi("wins"), "bl": gi("n_bluffs"), "co": gi("n_calls_ok"),
            "cb": gi("n_calls_bad"), "dg": gi("n_dodges"), "dv": gi("n_devils"),
            "r": min(4000, gi("rating", START_RATING)),
            "wk": wk_now, "wg": gi("wk_games") if same_week else 0, "ww": gi("wk_wins") if same_week else 0,
            # 4.7.3:几人局封顶写 4(4.7.1/4.7.2 只认 2~4,写 5、6 会把整张名片当成不合格)
            "rc": [[str(x.get("g"))[:24], 1 if x.get("w") else 0, max(2, min(4, int(x.get("n") or 2)))]
                   for x in (recent or [])[-RECENT_MAX:] if isinstance(x, dict) and x.get("g")],
            "ts": int(time.time() * 1000) if ts_ms is None else ts_ms}
    card["w"] = min(card["w"], card["g"])
    card["wg"] = min(card["wg"], card["g"])
    card["ww"] = min(card["ww"], card["wg"], card["w"])
    return card


def _body(card: dict) -> bytes:
    return C.canonical({k: v for k, v in card.items() if k != "sig"})


def sign_card(card: dict, identity) -> dict:
    out = dict(card)
    out["sig"] = C.b64e(identity.sign(_body(card)))
    return out


def clean_card(raw, now_ms: int | None = None) -> dict | None:
    """检查格式、签名和数字是否对得上。不合格返回 None。"""
    if not isinstance(raw, dict) or raw.get("v") != 1:
        return None
    try:
        pid = raw["id"]
        pub = bytes.fromhex(pid)
        if len(pub) != 32 or pid != pub.hex():
            return None
        sig = C.b64d(raw["sig"])
        n, pn, sp, wk, rc, ts, hat = raw["n"], raw["pn"], raw["sp"], raw["wk"], raw["rc"], raw["ts"], raw["hat"]
        nums = {k: raw[k] for k in _INT_KEYS}
    except (KeyError, TypeError, ValueError):
        return None
    if not (isinstance(n, str) and isinstance(pn, str) and isinstance(wk, str) and isinstance(rc, list)
            and type(ts) is int and type(hat) is bool):
        return None
    if len(n) > 24 or len(pn) > 8 or len(wk) > 10 or sp not in SPECIES or len(rc) > RECENT_MAX:
        return None
    if not all(type(v) is int and v >= 0 for v in nums.values()):
        return None
    g = nums["g"]
    if not (nums["w"] <= g and nums["wg"] <= g and nums["ww"] <= nums["wg"] and nums["ww"] <= nums["w"]
            and nums["r"] <= 4000 and len(rc) <= g):
        return None
    if any(nums[k] > g * 40 for k in ("bl", "co", "cb", "dg", "dv")):
        return None
    if abs(nums["r"] - START_RATING) > MAX_STEP * g:
        return None
    for item in rc:
        if not (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str) and 0 < len(item[0]) <= 24
                and item[1] in (0, 1) and type(item[1]) is int and type(item[2]) is int and 2 <= item[2] <= 4):
            return None
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    if ts > now_ms + FUTURE_MS or ts <= 0:
        return None
    card = {"v": 1, "id": pid, "n": n, "sp": sp, "pn": pn, "hat": hat, **nums, "wk": wk,
            "rc": [list(x) for x in rc], "ts": ts}
    if not C.verify(pub, sig, _body(card)):
        return None
    card["sig"] = raw["sig"]
    return card


def contradicts(card: dict, witness: dict[str, str]) -> bool:
    """名片里有我也在场的局,输赢和我记的赢家对不上。witness = {局号: 赢家 id}。"""
    for gid, w, _n in card.get("rc") or []:
        win = witness.get(gid)
        if win is not None and bool(w) != (win == card["id"]):
            return True
    return False


def suspicious(old: dict | None, new: dict) -> bool:
    """和上一张名片比:胜场比局数涨得多、各项次数涨得离谱、积分变化超过每局上限,都算可疑。
    局数变少(重装 / 存档丢了)只会让数字变小,不算作弊。"""
    if old is None or new["ts"] <= old["ts"]:
        return False
    dg = new["g"] - old["g"]
    if dg < 0:
        return False
    if new["w"] - old["w"] > dg or any(new[k] - old[k] > 40 * dg for k in ("bl", "co", "cb", "dg", "dv")):
        return True
    return abs(new["r"] - old["r"]) > MAX_STEP * dg


def accept(cards: dict[str, dict], flags: dict[str, bool], raw, now_ms: int | None = None,
           witness: dict[str, str] | None = None) -> dict | None:
    """收下一张名片(比手上的新才换)。返回收下的名片,没收下返回 None。"""
    card = clean_card(raw, now_ms)
    if card is None:
        return None
    old = cards.get(card["id"])
    if old is not None and card["ts"] <= old["ts"]:
        return None
    if suspicious(old, card) or (witness and contradicts(card, witness)):
        flags[card["id"]] = True
    elif old is not None:
        flags.pop(card["id"], None)
    cards[card["id"]] = card
    if len(cards) > MAX_CARDS:
        for pid in sorted(cards, key=lambda k: cards[k]["ts"])[:len(cards) - MAX_CARDS]:
            cards.pop(pid, None)
            flags.pop(pid, None)
    return card


# ---------------------------------------------------------------- 榜单
def value_of(card: dict, kind: str, wk: str | None = None) -> float | None:
    """这张名片在某个榜上的数值;不上这个榜返回 None。"""
    g = card["g"]
    if kind == "wins":
        return card["w"] if g > 0 else None
    if kind == "rate":
        return card["w"] / g if g >= MIN_RATE_GAMES else None
    if kind == "bluff":
        return card["bl"] if card["bl"] > 0 else None
    if kind == "eye":
        return card["co"] if card["co"] > 0 else None
    if kind == "lucky":
        return card["dg"] if card["dg"] > 0 else None
    if kind == "week":
        wk = week_key() if wk is None else wk
        return card["ww"] if card["wk"] == wk and card["wg"] > 0 else None
    return None


def standings(cards: dict[str, dict], kind: str, *, flags: dict[str, bool] | None = None,
              wk: str | None = None) -> list[dict]:
    """排好名次的榜单(可疑的名片不参与排名)。同分比段位积分,再比局数少的在前。"""
    flags = flags or {}
    rows = []
    for pid, c in cards.items():
        if flags.get(pid):
            continue
        v = value_of(c, kind, wk)
        if v is None:
            continue
        t = tier_of(c["r"], c["g"])
        rows.append({"id": pid, "nick": c["n"], "species": c["sp"], "pet": c["pn"], "hat": c["hat"],
                     "value": v, "games": c["g"], "wins": c["w"], "rating": c["r"], "tier": t,
                     "wg": c["wg"], "ww": c["ww"], "ts": c["ts"]})
    rows.sort(key=lambda r: (-r["value"], -r["rating"], r["games"], r["nick"]))
    prev, rank = None, 0
    for i, r in enumerate(rows):
        key = (r["value"], r["rating"])
        if key != prev:
            rank, prev = i + 1, key
        r["rank"] = rank
    return rows


def fmt_value(row: dict, kind: str) -> str:
    v = row["value"]
    if kind == "rate":
        return f"{v * 100:.0f}%"
    unit = {"wins": "胜", "bluff": "次", "eye": "次", "lucky": "次", "week": "胜"}.get(kind, "")
    return f"{int(v)} {unit}".strip()
