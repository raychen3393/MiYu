"""
「🌸 萌宠花园岛」3D 画面状态构造与网页桥接解析（纯逻辑，零 Qt，方便测试）。

· build_state()：把自己的存档 + 好友快照拼成网页要画的一整份状态（花圃顺序大家一致：在线的人按 id 排，离线缓存的排后面）。
· peers_list()：此刻在岛上的人的位置（单独以 10 Hz 推送，不跟着整份状态走）。
· parse_bridge()：网页只能发这几种消息，逐字段白名单校验，越界的直接丢弃。
"""
from __future__ import annotations

import json
import math
import time

from . import garden_config as C
from .garden_model import GardenModel, plant_progress, plant_stage, plant_trait, snapshot_stage

BRIDGE_PREFIX = "GARDEN3D:"
_CATALOG: list[dict] | None = None


def catalog() -> list[dict]:
    """全部品种（按解锁等级排好），网页的商店 / 图鉴用。"""
    global _CATALOG
    if _CATALOG is None:
        order = {"小花": 0, "果蔬": 1, "中花": 2, "高花": 3, "大果蔬": 4, "魔法植物": 5}
        rows = sorted(C.SPECIES.values(), key=lambda s: (order.get(s["tier"], 9), list(C.SPECIES).index(s["id"])))
        _CATALOG = [{"id": s["id"], "name": s["name"], "ico": s["ico"], "kind": s["kind"], "tier": s["tier"],
                     "unlock": s["unlock"], "price": s["price"], "grow": s["grow"], "sell": s["sell"],
                     "colors": list(s["colors"])} for s in rows]
    return _CATALOG


def _my_cells(model: GardenModel, now: float) -> list[dict | None]:
    out: list[dict | None] = []
    for p in model.plots[:model.plot_count]:
        if p is None:
            out.append(None)
            continue
        st = plant_stage(p, now)
        out.append({"sp": p["sp"], "col": p["col"], "st": st, "pr": round(plant_progress(p, now), 4),
                    "g": round(p["g"], 1), "ws": st in p["w"], "tr": plant_trait(p) if st >= C.STAGES else "",
                    "hy": bool(p.get("hy")), "pol": bool(p.get("pol"))})
    return out


def _snap_cells(snap: dict, now: float) -> list[dict | None]:
    out: list[dict | None] = []
    rx = float(snap.get("rx") or now)
    for p in snap.get("plots") or []:
        if not isinstance(p, dict):
            out.append(None)
            continue
        st = snapshot_stage(p, rx, now)
        pr = min(1.0, float(p.get("pr") or 0) + max(0.0, now - rx) / max(1.0, float(p.get("g") or 60)))
        out.append({"sp": p["sp"], "col": p["col"], "st": st, "pr": round(pr, 4), "g": p["g"],
                    "ws": bool(p.get("ws")) and st == min(C.STAGES - 1, int(float(p.get("pr") or 0) * C.STAGES)),
                    "tr": p.get("tr") if st >= C.STAGES else "", "hy": bool(p.get("hy")), "pol": bool(p.get("pol"))})
    return out


def bed_order(me: str, live: list[str], cached: list[str]) -> list[str]:
    """岛上花圃的摆放顺序：我和在线的人一起按 id 排（每台电脑排出来一样），离线缓存的跟在后面。"""
    first = sorted(set([me] + [p for p in live if p and p != me]))
    rest = sorted(p for p in set(cached) if p not in first and p != me)
    return (first + rest)[:C.MAX_BEDS]


def build_state(model: GardenModel, p2p, *, me: str, nick: str, pet: str, now: float | None = None,
                with_catalog: bool = True) -> dict:
    t = time.time() if now is None else float(now)
    live = p2p.garden_peers() if p2p is not None else []
    snaps = getattr(p2p, "snaps", {}) if p2p is not None else {}
    order = bed_order(me, live, list(model.cache))
    beds = []
    for pid in order:
        if pid == me:
            beds.append({"owner": me, "nick": nick, "lv": model.level, "pet": pet, "mine": True, "online": True,
                         "n": model.plot_count, "cells": _my_cells(model, t)})
            continue
        online = pid in live
        snap = snaps.get(pid) if online else None
        snap = snap or model.cache.get(pid)
        if snap is None:
            info = getattr(p2p, "islanders", {}).get(pid, {}) if p2p is not None else {}
            beds.append({"owner": pid, "nick": str(info.get("nick") or "好友"), "lv": int(info.get("lv") or 1),
                         "pet": str(info.get("pet") or "cat"), "mine": False, "online": online,
                         "n": C.BASE_PLOTS, "cells": [None] * C.BASE_PLOTS})
            continue
        beds.append({"owner": pid, "nick": str(snap.get("nick") or "好友"), "lv": int(snap.get("lv") or 1),
                     "pet": str(snap.get("pet") or "cat"), "mine": False, "online": online,
                     "n": int(snap.get("n") or len(snap.get("plots") or [])), "cells": _snap_cells(snap, t)})

    order_sp = list(C.SPECIES)
    seeds = []
    for key, n in sorted(model.seeds.items(), key=lambda kv: (order_sp.index(C.split_key(kv[0])[0]), kv[0])):
        sid, col = C.split_key(key)
        sp = C.SPECIES[sid]
        seeds.append({"key": key, "sp": sid, "col": col, "n": n, "name": C.display_name(sid, col), "ico": sp["ico"]})
    basket = []
    for item, n in sorted(model.basket.items()):
        sid, col, trait = (item.split("|") + ["", ""])[:3]
        sp = C.SPECIES.get(sid)
        if sp is None:
            continue
        basket.append({"item": item, "n": n, "name": C.display_name(sid, col, trait),
                       "ico": C.TRAIT_ICONS.get(trait, sp["ico"]), "price": model.item_price(item),
                       "keep": bool(C.seed_key(sid, col))})
    pollen = [{"sp": p["sp"], "col": p["col"], "name": C.display_name(p["sp"], p["col"]), "nick": p["nick"]}
              for p in model.pollen]
    magic = {}
    for sid, rec in C.RECIPES.items():
        res = rec[0]
        fb = model.first_breeders.get(res)
        magic[res] = {"known": model.recipe_known(res), "hint": C.RECIPE_HINTS[res],
                      "fb": fb["nick"] if fb else "", "got": C.seed_key(res, "") in model.codex}
    state = {
        "me": me, "meNick": nick, "mePet": pet,
        "hud": {"dew": model.dew, "lv": model.level, "exp": model.exp, "need": C.exp_to_next(model.level),
                "newbie": model.newbie(t), "hw": max(0, C.HELP_WATER_MAX - model.help_water),
                "pl": max(0, C.POLLEN_MAX - model.pollen_taken), "night": C.is_night(t),
                "expandPrice": model.expand_price() if model.expand < len(C.EXPAND_PRICES) else 0,
                "canExpand": model.can_expand() and model.dew >= model.expand_price()},
        "beds": beds,
        "seeds": seeds,
        "hseeds": [{} for _ in model.hseeds],
        "pollen": pollen,
        "basket": basket,
        "codex": {"have": sorted(model.codex), "magic": magic},
        "colors": {k: v[0] for k, v in C.COLORS.items()},
        "emotes": list(C.EMOTES),
    }
    if with_catalog:
        state["catalog"] = catalog()
    return state


def peers_list(p2p) -> list[dict]:
    out = []
    if p2p is None:
        return out
    for pid in p2p.online_islanders():
        pos = p2p.positions.get(pid)
        if not pos:
            continue
        info = p2p.islanders.get(pid, {})
        out.append({"pid": pid, "nick": str(info.get("nick") or "好友")[:20], "pet": str(info.get("pet") or "cat")[:12],
                    "a": pos["a"], "x": pos["x"], "z": pos["z"], "ry": pos["ry"], "mv": pos["mv"]})
    return out


def dumps(obj) -> str:
    """安全序列化成可以直接拼进 JS 的 JSON。"""
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _cell(v) -> int | None:
    return v if type(v) is int and 0 <= v < C.MAX_LEVEL_PLOTS + len(C.EXPAND_PRICES) else None


def _num(v, lim: float) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > lim:
        return None
    return float(v)


ACT_OPS = {"plant", "water", "harvest", "remove", "pollen", "pollinate", "water_all", "harvest_all",
           "sell", "sell_all", "keep", "buy", "expand"}


def parse_bridge(raw) -> dict | None:
    """严格白名单解析网页回传：ready / error / lost / move / emote / act。"""
    if not isinstance(raw, str) or len(raw) > 1024 or not raw.startswith(BRIDGE_PREFIX):
        return None
    try:
        d = json.loads(raw[len(BRIDGE_PREFIX):])
    except Exception:                                       # noqa: BLE001
        return None
    if not isinstance(d, dict):
        return None
    t = d.get("t")
    if t in ("ready", "lost", "quit"):
        return {"t": t}
    if t == "error":
        return {"t": "error", "msg": str(d.get("msg") or "error")[:200]}
    if t == "move":
        x, z, ry = _num(d.get("x"), 40.0), _num(d.get("z"), 40.0), _num(d.get("ry"), 100.0)
        a = d.get("a")
        if x is None or z is None or ry is None or not isinstance(a, str) or len(a) > 80:
            return None
        return {"t": "move", "a": a, "x": x, "z": z, "ry": ry, "mv": 1 if d.get("mv") else 0}
    if t == "emote":
        e = d.get("e")
        return {"t": "emote", "e": e} if type(e) is int and 0 <= e < len(C.EMOTES) else None
    if t != "act":
        return None
    op = d.get("op")
    if op not in ACT_OPS:
        return None
    out: dict = {"t": "act", "op": op}
    if op in ("plant", "water", "harvest", "remove", "pollen", "pollinate"):
        cell = _cell(d.get("cell"))
        if cell is None:
            return None
        out["cell"] = cell
    if op in ("water", "pollen"):
        owner = d.get("owner")
        if not isinstance(owner, str) or not owner or len(owner) > 80:
            return None
        out["owner"] = owner
    if op == "plant":
        h = d.get("h")
        if h is not None:
            if type(h) is not int or not 0 <= h < C.HYBRID_SEEDS_MAX:
                return None
            out["h"] = h
        else:
            key = d.get("key")
            if not isinstance(key, str) or not C.seed_key(*C.split_key(key)) or C.seed_key(*C.split_key(key)) != key:
                return None
            out["key"] = key
    if op == "pollinate":
        i = d.get("i")
        if type(i) is not int or not 0 <= i < C.POLLEN_KEEP:
            return None
        out["i"] = i
    if op in ("sell", "keep"):
        item = d.get("item")
        if not isinstance(item, str) or len(item) > 60 or C.species(item.split("|")[0]) is None:
            return None
        out["item"] = item
    if op == "buy":
        sp, col, n = d.get("sp"), d.get("col"), d.get("n")
        if C.species(sp) is None or type(n) is not int or not 1 <= n <= 99:
            return None
        if col is not None and (not isinstance(col, str) or (col and col not in C.COLORS)):
            return None
        out.update(sp=sp, col=col or "", n=n)
    return out
