"""
「🌸 萌宠花园岛」本机存档与规则（纯逻辑，零 Qt、零网络，方便单元测试）。

· 自己的花圃只由自己的电脑判定（谁的东西谁做主），别人来浇水 / 采花粉都发请求到这里裁判。
· 生长按真实时间计算，关掉软件也在长；开花后一直保持盛开，不会枯萎。
· 所有随机（杂交、颜色、稀有特性）都可以传入自己的随机数生成器，测试时完全可复现。
"""
from __future__ import annotations

import hashlib
import random
import secrets
import time
from typing import Any

from . import garden_config as C


def _day(now: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(float(now)))


def _int(v: Any, default: int = 0, lo: int | None = None, hi: int | None = None) -> int:
    try:
        x = int(v)
    except (TypeError, ValueError):
        x = default
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def _num(v: Any, default: float = 0.0) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return x if x == x and abs(x) < 1e12 else default


def _hash01(*parts: str) -> float:
    h = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(h[:6], "big") / float(1 << 48)


def plant_progress(p: dict, now: float) -> float:
    g = max(1.0, _num(p.get("g"), 60.0))
    return max(0.0, min(1.0, (float(now) - _num(p.get("at"), now) + _num(p.get("b"))) / g))


def plant_stage(p: dict, now: float) -> int:
    pr = plant_progress(p, now)
    return C.STAGES if pr >= 1.0 else min(C.STAGES - 1, int(pr * C.STAGES))


def plant_trait(p: dict) -> str:
    """稀有特性在开花那一刻就定了：按植株编号算，每台电脑算出来都一样。"""
    sp = C.species(p.get("sp"))
    if sp is None:
        return ""
    fw = _int(p.get("fw"), 0, 0, 99)
    chance = C.TRAIT_BASE + min(C.TRAIT_FRIEND_MAX, C.TRAIT_PER_FRIEND_WATER * fw)
    if _hash01("trait", str(p.get("id") or "")) >= chance:
        return ""
    return C.TRAITS[int(_hash01("kind", str(p.get("id") or "")) * len(C.TRAITS)) % len(C.TRAITS)]


def new_plant_id() -> str:
    return secrets.token_hex(5)


class GardenModel:
    """一个人的花圃、背包、等级和图鉴。所有修改方法都返回 (成功?, 说明文字, 额外数据)。"""

    def __init__(self, raw: dict | None = None, *, now: float | None = None) -> None:
        t = time.time() if now is None else float(now)
        d = raw if isinstance(raw, dict) else {}
        fresh = not d
        self.dew: int = _int(d.get("dew"), C.START_DEW, -10**9, 10**9)
        self.level: int = _int(d.get("lv"), 1, 1, C.MAX_LEVEL)
        self.exp: int = _int(d.get("exp"), 0, 0, 10**9)
        self.expand: int = _int(d.get("expand"), 0, 0, len(C.EXPAND_PRICES))
        self.start: float = _num(d.get("start"), t) or t
        self.planted_any: bool = bool(d.get("first", False))
        self.pity: int = _int(d.get("pity"), 0, 0, 999)
        self.seeds: dict[str, int] = {}
        for k, n in (d.get("seeds") or {}).items() if isinstance(d.get("seeds"), dict) else ():
            sid, col = C.split_key(k)
            key = C.seed_key(sid, col)
            if key and _int(n) > 0:
                self.seeds[key] = self.seeds.get(key, 0) + _int(n, 0, 0, 9999)
        self.hseeds: list[dict] = []
        for it in (d.get("hseeds") or [])[:C.HYBRID_SEEDS_MAX] if isinstance(d.get("hseeds"), list) else ():
            if isinstance(it, dict) and C.seed_key(str(it.get("sp")), str(it.get("col") or "")):
                self.hseeds.append({"sp": str(it["sp"]), "col": str(it.get("col") or "")})
        self.basket: dict[str, int] = {}
        for k, n in (d.get("basket") or {}).items() if isinstance(d.get("basket"), dict) else ():
            if isinstance(k, str) and C.species(k.split("|")[0]) and _int(n) > 0:
                self.basket[k] = _int(n, 0, 0, 9999)
        self.pollen: list[dict] = []
        for it in (d.get("pollen") or [])[:C.POLLEN_KEEP] if isinstance(d.get("pollen"), list) else ():
            if isinstance(it, dict) and C.is_breedable(it.get("sp")):
                self.pollen.append({"sp": str(it["sp"]), "col": str(it.get("col") or ""),
                                    "by": str(it.get("by") or "")[:80], "nick": str(it.get("nick") or "好友")[:20],
                                    "at": _num(it.get("at"), t)})
        self.codex: set[str] = {str(k) for k in (d.get("codex") or []) if isinstance(k, str)} \
            if isinstance(d.get("codex"), list) else set()
        self.first_breeders: dict[str, dict] = {}
        for sid, rec in (d.get("fb") or {}).items() if isinstance(d.get("fb"), dict) else ():
            self.merge_first_breeder(sid, rec)
        self.day: str = str(d.get("day") or _day(t))
        daily = d.get("daily") if isinstance(d.get("daily"), dict) else {}
        self.help_water: int = _int(daily.get("hw"), 0, 0, 999)
        self.pollen_taken: int = _int(daily.get("pl"), 0, 0, 999)
        self.pollen_given: set[str] = {str(x) for x in (daily.get("given") or []) if isinstance(x, str)}
        self.cache: dict[str, dict] = {}
        for pid, snap in (d.get("cache") or {}).items() if isinstance(d.get("cache"), dict) else ():
            if isinstance(pid, str) and isinstance(snap, dict):
                self.cache[pid] = snap
        self.stats: dict[str, int] = {k: _int(v, 0, 0, 10**9) for k, v in (d.get("stats") or {}).items()} \
            if isinstance(d.get("stats"), dict) else {}
        n = self.plot_count
        plots = d.get("plots") if isinstance(d.get("plots"), list) else []
        self.plots: list[dict | None] = []
        for i in range(n):
            p = plots[i] if i < len(plots) else None
            self.plots.append(self._clean_plant(p, t) if isinstance(p, dict) else None)
        if fresh:
            for sid, col, k in C.START_SEEDS:
                key = C.seed_key(sid, col)
                self.seeds[key] = self.seeds.get(key, 0) + k
        self._roll_day(t)

    # ---------------------------------------------------------------- 存档
    @staticmethod
    def _clean_plant(p: dict, now: float) -> dict | None:
        sp = C.species(p.get("sp"))
        if sp is None:
            return None
        col = str(p.get("col") or "")
        if sp["kind"] == "flower" and col not in C.COLORS:
            col = sp["colors"][0]
        if sp["kind"] == "magic":
            col = C.MAGIC_COLOR[sp["id"]]
        if sp["kind"] == "veg":
            col = ""
        w = [x for x in (p.get("w") or []) if isinstance(x, int) and 0 <= x < C.STAGES][:C.STAGES]
        hy = p.get("hy")
        if isinstance(hy, dict) and C.is_breedable(hy.get("sp")):
            hy = {"sp": str(hy["sp"]), "col": str(hy.get("col") or ""), "x": bool(hy.get("x"))}
        else:
            hy = None
        return {
            "id": str(p.get("id") or new_plant_id())[:16],
            "sp": sp["id"], "col": col,
            "at": _num(p.get("at"), now), "g": max(1.0, _num(p.get("g"), float(sp["grow"]))),
            "b": max(0.0, _num(p.get("b"))), "w": sorted(set(w)), "fw": _int(p.get("fw"), 0, 0, 99),
            "hy": hy, "pol": bool(p.get("pol")),
        }

    def to_dict(self) -> dict:
        return {
            "v": 1, "dew": self.dew, "lv": self.level, "exp": self.exp, "expand": self.expand,
            "start": self.start, "first": self.planted_any, "pity": self.pity,
            "plots": [dict(p) if p else None for p in self.plots],
            "seeds": dict(self.seeds), "hseeds": [dict(x) for x in self.hseeds], "basket": dict(self.basket),
            "pollen": [dict(x) for x in self.pollen], "codex": sorted(self.codex),
            "fb": {k: dict(v) for k, v in self.first_breeders.items()},
            "day": self.day, "daily": {"hw": self.help_water, "pl": self.pollen_taken, "given": sorted(self.pollen_given)},
            "cache": {k: v for k, v in list(self.cache.items())[-C.MAX_CACHE:]}, "stats": dict(self.stats),
        }

    # ---------------------------------------------------------------- 基本信息
    @property
    def plot_count(self) -> int:
        return C.plots_for_level(self.level, self.expand)

    def _sync_plot_slots(self) -> None:
        n = self.plot_count
        if len(self.plots) < n:
            self.plots.extend([None] * (n - len(self.plots)))

    def _roll_day(self, now: float) -> None:
        d = _day(now)
        if d != self.day:
            self.day = d
            self.help_water = 0
            self.pollen_taken = 0
            self.pollen_given = set()
        self.pollen = [p for p in self.pollen if now - p["at"] < C.POLLEN_TTL]

    def speed(self, now: float) -> float:
        return C.NEWBIE_SPEED if now - self.start < C.NEWBIE_DAYS * 86400 else 1.0

    def newbie(self, now: float) -> bool:
        return self.speed(now) > 1.0

    def _stat(self, key: str, n: int = 1) -> None:
        self.stats[key] = self.stats.get(key, 0) + n

    def _gain_exp(self, n: int) -> list[int]:
        """加经验，返回升到的新等级（可能连升）。"""
        ups: list[int] = []
        self.exp += max(0, int(n))
        while self.level < C.MAX_LEVEL and self.exp >= C.exp_to_next(self.level):
            self.exp -= C.exp_to_next(self.level)
            self.level += 1
            ups.append(self.level)
        if self.level >= C.MAX_LEVEL:
            self.exp = min(self.exp, C.exp_to_next(C.MAX_LEVEL))
        self._sync_plot_slots()
        return ups

    def plot(self, cell: int) -> dict | None:
        return self.plots[cell] if isinstance(cell, int) and 0 <= cell < len(self.plots) else None

    # ---------------------------------------------------------------- 商店
    def can_buy(self, sid: str) -> tuple[bool, str]:
        sp = C.species(sid)
        if sp is None or sp["kind"] == "magic":
            return False, "这个种子商店里买不到"
        if self.level < sp["unlock"]:
            return False, f"{sp['name']}要 {sp['unlock']} 级才解锁"
        return True, ""

    def buy(self, sid: str, col: str = "", n: int = 1) -> tuple[bool, str, dict]:
        ok, why = self.can_buy(sid)
        if not ok:
            return False, why, {}
        sp = C.SPECIES[sid]
        n = max(1, min(99, int(n)))
        if sp["kind"] == "flower" and col not in sp["colors"]:
            col = sp["colors"][0]
        cost = sp["price"] * n
        if self.dew < cost:
            return False, f"花露不够（要 {cost}，还有 {self.dew}）", {}
        self.dew -= cost
        key = C.seed_key(sid, col)
        self.seeds[key] = self.seeds.get(key, 0) + n
        self._stat("bought", n)
        return True, f"买了 {n} 颗{C.display_name(sid, col)}种子", {"key": key, "cost": cost}

    def expand_price(self) -> int:
        return C.EXPAND_PRICES[self.expand] if self.expand < len(C.EXPAND_PRICES) else 0

    def can_expand(self) -> bool:
        return self.level >= C.MAX_LEVEL - 1 and self.expand < len(C.EXPAND_PRICES)

    def buy_expand(self) -> tuple[bool, str, dict]:
        if not self.can_expand():
            return False, "19 级以后才能扩建花圃" if self.expand < len(C.EXPAND_PRICES) else "花圃已经扩到最大", {}
        price = self.expand_price()
        if self.dew < price:
            return False, f"花露不够（要 {price}）", {}
        self.dew -= price
        self.expand += 1
        self._sync_plot_slots()
        return True, f"花圃扩建到 {self.plot_count} 格", {}

    # ---------------------------------------------------------------- 种植
    def plant(self, cell: int, key: str = "", hybrid: int = -1, *, now: float | None = None) -> tuple[bool, str, dict]:
        t = time.time() if now is None else float(now)
        if not (isinstance(cell, int) and 0 <= cell < self.plot_count):
            return False, "这块地还没开垦", {}
        self._sync_plot_slots()
        if self.plots[cell] is not None:
            return False, "这块地上已经种了东西", {}
        if isinstance(hybrid, int) and hybrid >= 0:
            if hybrid >= len(self.hseeds):
                return False, "没有这颗杂交种子了", {}
            item = self.hseeds.pop(hybrid)
            sid, col = item["sp"], item["col"]
        else:
            if self.seeds.get(key, 0) <= 0:
                return False, "背包里没有这种种子", {}
            sid, col = C.split_key(key)
            self.seeds[key] -= 1
            if self.seeds[key] <= 0:
                del self.seeds[key]
        sp = C.SPECIES[sid]
        g = float(sp["grow"]) / self.speed(t)
        if not self.planted_any:
            g = float(C.FIRST_PLANT_SECS)
            self.planted_any = True
        p = self._clean_plant({"sp": sid, "col": col, "at": t, "g": g}, t)
        self.plots[cell] = p
        self._stat("planted")
        return True, f"种下了{C.display_name(sid, col)}", {"cell": cell, "hybrid": hybrid >= 0}

    def remove(self, cell: int) -> tuple[bool, str, dict]:
        p = self.plot(cell)
        if p is None:
            return False, "这块地是空的", {}
        self.plots[cell] = None
        return True, "铲掉了", {}

    def _water(self, p: dict, pct: float, now: float) -> bool:
        st = plant_stage(p, now)
        if st >= C.STAGES or st in p["w"]:
            return False
        p["w"] = sorted(set(p["w"]) | {st})
        p["b"] = _num(p.get("b")) + pct * (p["g"] / C.STAGES)
        return True

    def water(self, cell: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        t = time.time() if now is None else float(now)
        p = self.plot(cell)
        if p is None:
            return False, "这块地是空的", {}
        if plant_stage(p, t) >= C.STAGES:
            return False, "已经开花了，可以收获", {}
        if not self._water(p, C.SELF_WATER_PCT, t):
            return False, "这一阶段已经浇过水了", {}
        self._stat("watered")
        return True, "浇好水了，这一阶段长得快 20%", {"cell": cell}

    def water_all(self, *, now: float | None = None) -> int:
        t = time.time() if now is None else float(now)
        n = 0
        for p in self.plots:
            if p is not None and self._water(p, C.SELF_WATER_PCT, t):
                n += 1
        if n:
            self._stat("watered", n)
        return n

    # ---------------------------------------------------------------- 杂交
    def breed(self, a: tuple[str, str], b: tuple[str, str], *, cross: bool, night: bool, rng) -> tuple[str, str, bool]:
        """两株花杂交出的子代：(品种, 颜色, 是否魔法配方)。"""
        (sa, ca), (sb, cb) = a, b
        if sa != sb:
            rec = C.RECIPES.get(frozenset({sa, sb}))
            if rec is not None:
                res, cond = rec
                if cond == "" or (cond == "night" and night) or (cond == "cross" and cross):
                    return res, C.MAGIC_COLOR[res], True
        child = sa if sa == sb else rng.choice((sa, sb))
        if C.SPECIES[child]["kind"] == "magic":
            return child, C.MAGIC_COLOR[child], False
        return child, C.mix_colors(ca or "white", cb or "white", rng), False

    def _hybrid_roll(self, rate: float, rng) -> bool:
        if self.pity >= C.HYBRID_PITY or rng.random() < rate:
            self.pity = 0
            return True
        self.pity += 1
        return False

    def _neighbors(self, cell: int) -> list[int]:
        cols = C.GRID_COLS
        r, c = divmod(cell, cols)
        out = []
        for dr, dc in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            rr, cc = r + dr, c + dc
            if 0 <= cc < cols and rr >= 0:
                j = rr * cols + cc
                if 0 <= j < len(self.plots):
                    out.append(j)
        return out

    def _add_hybrid(self, sid: str, col: str) -> bool:
        if len(self.hseeds) >= C.HYBRID_SEEDS_MAX:
            return False
        self.hseeds.append({"sp": sid, "col": col})
        return True

    # ---------------------------------------------------------------- 收获
    def harvest(self, cell: int, *, now: float | None = None, rng=None, me: str = "", nick: str = "") -> tuple[bool, str, dict]:
        t = time.time() if now is None else float(now)
        rng = rng or random.Random()
        p = self.plot(cell)
        if p is None:
            return False, "这块地是空的", {}
        if plant_stage(p, t) < C.STAGES:
            return False, "还没开花呢", {}
        sp = C.SPECIES[p["sp"]]
        trait = plant_trait(p)
        item = f"{p['sp']}|{p['col']}|{trait}"
        self.basket[item] = self.basket.get(item, 0) + 1
        self.codex.add(C.seed_key(p["sp"], p["col"]))
        extra: dict = {"cell": cell, "item": item, "trait": trait, "hybrids": [], "magic": []}
        if sp["kind"] == "magic":
            extra["magic"].append(p["sp"])
            self._claim_first(p["sp"], me, nick, t)
        # 授粉成功的那一颗
        if p.get("hy"):
            hy = p["hy"]
            if self._add_hybrid(hy["sp"], hy["col"]):
                extra["hybrids"].append({"sp": hy["sp"], "col": hy["col"], "how": "pollen"})
        # 相邻自然杂交：和旁边一株已经开花的花
        if sp["kind"] in ("flower", "magic"):
            mates = [j for j in self._neighbors(cell)
                     if self.plots[j] is not None and j != cell and C.is_breedable(self.plots[j]["sp"])
                     and plant_stage(self.plots[j], t) >= C.STAGES]
            if mates and self._hybrid_roll(C.ADJ_HYBRID_RATE, rng):
                mate = self.plots[rng.choice(mates)]
                csp, ccol, magic = self.breed((p["sp"], p["col"]), (mate["sp"], mate["col"]),
                                              cross=False, night=C.is_night(t), rng=rng)
                if self._add_hybrid(csp, ccol):
                    extra["hybrids"].append({"sp": csp, "col": ccol, "how": "adjacent", "magic": magic})
        self.plots[cell] = None
        ups = self._gain_exp(sp["exp"])
        extra["levels"] = ups
        self._stat("harvested")
        name = C.display_name(p["sp"], p["col"], trait)
        msg = f"收获了{name}" + (f"，还得到 {len(extra['hybrids'])} 颗杂交种子" if extra["hybrids"] else "")
        return True, msg, extra

    def harvest_all(self, *, now: float | None = None, rng=None, me: str = "", nick: str = "") -> list[tuple[str, dict]]:
        t = time.time() if now is None else float(now)
        rng = rng or random.Random()
        out = []
        for i, p in enumerate(self.plots):
            if p is not None and plant_stage(p, t) >= C.STAGES:
                ok, msg, extra = self.harvest(i, now=t, rng=rng, me=me, nick=nick)
                if ok:
                    out.append((msg, extra))
        return out

    # ---------------------------------------------------------------- 花篮
    def item_price(self, item: str) -> int:
        sid, col, trait = (item.split("|") + ["", ""])[:3]
        sp = C.species(sid)
        if sp is None:
            return 0
        return sp["sell"] * (C.TRAIT_SELL_MULT if trait in C.TRAITS else 1)

    def sell(self, item: str, n: int = 1) -> tuple[bool, str, dict]:
        have = self.basket.get(item, 0)
        if have <= 0:
            return False, "花篮里没有这个", {}
        n = max(1, min(have, int(n)))
        price = self.item_price(item) * n
        self.basket[item] = have - n
        if self.basket[item] <= 0:
            del self.basket[item]
        self.dew += price
        self._stat("sold", n)
        return True, f"卖出 {n} 件，得到 {price} 花露", {"dew": price}

    def sell_all(self, keep_rare: bool = True) -> tuple[int, int]:
        """一键卖出（默认留着带稀有特性的）。返回 (件数, 花露)。"""
        cnt = total = 0
        for item in list(self.basket):
            if keep_rare and item.split("|")[2:3] and item.split("|")[2] in C.TRAITS:
                continue
            n = self.basket[item]
            ok, _msg, extra = self.sell(item, n)
            if ok:
                cnt += n
                total += extra["dew"]
        return cnt, total

    def keep_seed(self, item: str) -> tuple[bool, str, dict]:
        """把花篮里的一件留成一颗同品种同颜色的种子（稀有特性不遗传）。"""
        if self.basket.get(item, 0) <= 0:
            return False, "花篮里没有这个", {}
        sid, col = item.split("|")[:2]
        key = C.seed_key(sid, col)
        if not key:
            return False, "这个留不了种", {}
        self.basket[item] -= 1
        if self.basket[item] <= 0:
            del self.basket[item]
        self.seeds[key] = self.seeds.get(key, 0) + 1
        return True, f"留了 1 颗{C.display_name(sid, col)}种子", {"key": key}

    # ---------------------------------------------------------------- 花粉（自己这边）
    def can_take_pollen(self, now: float | None = None) -> tuple[bool, str]:
        self._roll_day(time.time() if now is None else float(now))
        if self.pollen_taken >= C.POLLEN_MAX:
            return False, f"今天已经采了 {C.POLLEN_MAX} 份花粉，明天再来"
        if len(self.pollen) >= C.POLLEN_KEEP:
            return False, "花粉袋满了，先去给自己的花授粉吧"
        return True, ""

    def add_pollen(self, sid: str, col: str, by: str, nick: str, *, now: float | None = None) -> bool:
        t = time.time() if now is None else float(now)
        if not C.is_breedable(sid) or not self.can_take_pollen(t)[0]:
            return False
        self.pollen_taken += 1
        self.pollen.append({"sp": sid, "col": col if col in C.COLORS else C.MAGIC_COLOR.get(sid, "white"),
                            "by": str(by)[:80], "nick": str(nick or "好友")[:20], "at": t})
        return True

    def pollinate(self, cell: int, pollen_idx: int, *, now: float | None = None, rng=None) -> tuple[bool, str, dict]:
        """用花粉袋里的一份花粉给自己一株开花的花授粉。每株只能授粉一次。"""
        t = time.time() if now is None else float(now)
        rng = rng or random.Random()
        self._roll_day(t)
        p = self.plot(cell)
        if p is None or not C.is_breedable(p["sp"]):
            return False, "只有花才能授粉", {}
        if plant_stage(p, t) < C.STAGES:
            return False, "要等它开花才能授粉", {}
        if p.get("pol"):
            return False, "这株已经授过粉了", {}
        if not (isinstance(pollen_idx, int) and 0 <= pollen_idx < len(self.pollen)):
            return False, "花粉袋里没有这份花粉", {}
        pol = self.pollen.pop(pollen_idx)
        p["pol"] = True
        if not self._hybrid_roll(C.POLLEN_HYBRID_RATE, rng):
            self._stat("pollen_fail")
            return True, "这次没结出杂交种子，下次运气会更好", {"ok": False, "pity": self.pity}
        csp, ccol, magic = self.breed((p["sp"], p["col"]), (pol["sp"], pol["col"]),
                                      cross=True, night=C.is_night(t), rng=rng)
        p["hy"] = {"sp": csp, "col": ccol, "x": True}
        self._stat("pollen_ok")
        return True, f"授粉成功！收获时会多得 1 颗杂交种子（来自{pol['nick']}的花粉）", \
            {"ok": True, "magic": magic, "sp": csp, "col": ccol}

    # ---------------------------------------------------------------- 别人的请求（自己当裁判）
    def apply_friend_water(self, cell: int, sid: str, *, now: float | None = None) -> tuple[bool, str]:
        t = time.time() if now is None else float(now)
        p = self.plot(cell)
        if p is None or p.get("id") != sid:
            return False, "那株已经不在了"
        if plant_stage(p, t) >= C.STAGES:
            return False, "已经开花了"
        if not self._water(p, C.FRIEND_WATER_PCT, t):
            return False, "这一阶段刚刚有人浇过啦"
        p["fw"] = _int(p.get("fw"), 0, 0, 98) + 1
        self._stat("got_water")
        return True, ""

    def give_pollen(self, cell: int, sid: str, requester: str, *, now: float | None = None) -> tuple[bool, str, dict]:
        t = time.time() if now is None else float(now)
        self._roll_day(t)
        p = self.plot(cell)
        if p is None or p.get("id") != sid:
            return False, "那株已经不在了", {}
        if not C.is_breedable(p["sp"]):
            return False, "果蔬没有花粉", {}
        if plant_stage(p, t) < C.STAGES:
            return False, "还没开花", {}
        tag = f"{requester}|{sid}"
        if tag in self.pollen_given:
            return False, "今天已经采过这株的花粉了", {}
        self.pollen_given.add(tag)
        self.dew += C.POLLEN_OWNER_REWARD
        self._stat("gave_pollen")
        return True, "", {"sp": p["sp"], "col": p["col"]}

    def note_help_water(self, *, now: float | None = None) -> bool:
        """帮别人浇水成功后（对方电脑确认了）领奖励；超过每天上限就不再给。"""
        self._roll_day(time.time() if now is None else float(now))
        if self.help_water >= C.HELP_WATER_MAX:
            return False
        self.help_water += 1
        self.dew += C.HELP_WATER_REWARD
        self._stat("helped")
        return True

    def can_help_water(self, now: float | None = None) -> bool:
        self._roll_day(time.time() if now is None else float(now))
        return self.help_water < C.HELP_WATER_MAX

    # ---------------------------------------------------------------- 首位培育者
    def _claim_first(self, sid: str, me: str, nick: str, now: float) -> None:
        if not me:
            return
        self.merge_first_breeder(sid, {"pid": me, "nick": nick, "ts": now})

    def merge_first_breeder(self, sid: Any, rec: Any) -> bool:
        """合并「首位培育者」：最早的为准；时间相同按 id 排序。返回是否有变化。"""
        if not isinstance(sid, str) or C.species(sid) is None or C.SPECIES[sid]["kind"] != "magic":
            return False
        if not isinstance(rec, dict) or not isinstance(rec.get("pid"), str) or not rec.get("pid"):
            return False
        new = {"pid": str(rec["pid"])[:80], "nick": str(rec.get("nick") or "好友")[:20], "ts": _num(rec.get("ts"))}
        if new["ts"] <= 0:
            return False
        old = self.first_breeders.get(sid)
        if old is None or (new["ts"], new["pid"]) < (old["ts"], old["pid"]):
            self.first_breeders[sid] = new
            return True
        return False

    def recipe_known(self, sid: str) -> bool:
        return sid in self.first_breeders or C.seed_key(sid, "") in self.codex

    # ---------------------------------------------------------------- 给好友看的快照
    def snapshot(self, *, now: float | None = None, nick: str = "", pet: str = "cat") -> dict:
        t = time.time() if now is None else float(now)
        plots = []
        for p in self.plots[:self.plot_count]:
            if p is None:
                plots.append(None)
                continue
            st = plant_stage(p, t)
            plots.append({
                "id": p["id"], "sp": p["sp"], "col": p["col"], "pr": round(plant_progress(p, t), 4),
                "g": round(p["g"], 1), "ws": st in p["w"], "tr": plant_trait(p) if st >= C.STAGES else "",
                "hy": bool(p.get("hy")), "pol": bool(p.get("pol")),
            })
        return {"pv": C.P2P_PROTOCOL_VERSION, "ts": t, "nick": str(nick)[:20], "lv": self.level,
                "pet": str(pet or "cat")[:12], "n": self.plot_count, "plots": plots}

    def remember_snapshot(self, pid: str, snap: dict) -> None:
        if not isinstance(pid, str) or not pid:
            return
        self.cache.pop(pid, None)
        self.cache[pid] = snap
        while len(self.cache) > C.MAX_CACHE:
            self.cache.pop(next(iter(self.cache)))


def clean_snapshot(raw: Any, *, now: float | None = None) -> dict | None:
    """校验好友发来的花圃快照，只留认识的字段。"""
    if not isinstance(raw, dict):
        return None
    t = time.time() if now is None else float(now)
    plots_in = raw.get("plots")
    if not isinstance(plots_in, list):
        return None
    n = _int(raw.get("n"), len(plots_in), 0, C.MAX_LEVEL_PLOTS + len(C.EXPAND_PRICES))
    plots: list[dict | None] = []
    for p in plots_in[:n]:
        if not isinstance(p, dict) or C.species(p.get("sp")) is None:
            plots.append(None)
            continue
        sp = C.SPECIES[p["sp"]]
        col = str(p.get("col") or "")
        if sp["kind"] == "flower" and col not in C.COLORS:
            col = sp["colors"][0]
        tr = p.get("tr") if p.get("tr") in C.TRAITS else ""
        plots.append({
            "id": str(p.get("id") or "")[:16], "sp": sp["id"], "col": col if sp["kind"] != "veg" else "",
            "pr": max(0.0, min(1.0, _num(p.get("pr")))), "g": max(1.0, min(86400.0, _num(p.get("g"), 60.0))),
            "ws": bool(p.get("ws")), "tr": tr, "hy": bool(p.get("hy")), "pol": bool(p.get("pol")),
        })
    while len(plots) < n:
        plots.append(None)
    ts = _num(raw.get("ts"), t)
    return {"ts": min(ts, t + 5), "rx": t, "nick": str(raw.get("nick") or "好友")[:20],
            "lv": _int(raw.get("lv"), 1, 1, C.MAX_LEVEL), "pet": str(raw.get("pet") or "cat")[:12],
            "n": n, "plots": plots}


def snapshot_stage(p: dict, snap_rx: float, now: float) -> int:
    """按收到快照的时刻往后推算好友那株现在长到第几阶段（只用于显示）。"""
    pr = _num(p.get("pr")) + max(0.0, now - snap_rx) / max(1.0, _num(p.get("g"), 60.0))
    return C.STAGES if pr >= 1.0 else min(C.STAGES - 1, int(pr * C.STAGES))
