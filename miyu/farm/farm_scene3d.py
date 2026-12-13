"""
「🌱 萌宠小农场」画面状态（2D 画布与 3D 卡通画布共用，零 Qt）。
  · 头顶气泡 / 底部一键按钮 / 悬停提示 / 木牌文字的计算只在这里写一份，两套渲染显示完全一致
  · scene_state() 把农场当前画面整理成可 JSON 序列化的字典，交给 3D 网页端绘制
  · 网页端回传的消息先经 parse_bridge_message() 白名单校验，非法内容一律丢弃
"""
from __future__ import annotations

import json
import math

from . import farm_config as CFG

# 3D 网页端 → Python 的消息白名单
BRIDGE_PREFIX = "MIYU3D:"
QUICK_ACTS = ("harvest", "steal_all", "water_all_friend")
_MSG_TYPES = ("ready", "error", "lost", "hover", "click", "showcase_click", "quick", "wheel", "decor_layout")
FARM_AA_MODES: tuple[str, ...] = ("auto", "smaa", "off")
_ACTIVE_AA_MODES: frozenset[str] = frozenset(("msaa", "smaa", "off"))


def clean_farm_aa(val) -> str:
    """规范化 fun['farm_aa'] 设置值；旧存档缺省或非法值一律按 'auto' 处理。"""
    return val if isinstance(val, str) and val in FARM_AA_MODES else "auto"


# 4.6.4：3D 农场画质档位（高 / 中 / 低）与移轴开关
FARM_QUALITY_MODES: tuple[str, ...] = ("high", "medium", "low")


def clean_farm_quality(val) -> str:
    """规范化 fun['farm_quality']；旧存档缺省或非法值一律按 'high' 处理。"""
    return val if isinstance(val, str) and val in FARM_QUALITY_MODES else "high"


def clean_farm_tilt(val) -> bool:
    """规范化 fun['farm_tilt']；只有明确的 False 才关闭移轴，缺省或其它值都按开启处理。"""
    return val is not False

# farm_config.WEATHER_SPECS 的 id，3D 端按此切换灯光与天气粒子
WEATHER_IDS = ("sunny", "bright", "dew", "drought")
HOUSE_IDS = ("", "cottage", "fountain", "gold_mill", "star_house")
PROP_IDS = ("", "scarecrow", "waterwheel")


def fmt_secs(sec: float) -> str:
    s = max(0, int(math.ceil(sec)))
    if s <= 0:
        return "已成熟"
    if s >= 3600:
        return f"{s // 3600}h{(s % 3600) // 60:02d}m"
    if s >= 60:
        return f"{s // 60}m{s % 60:02d}s"
    return f"{s}s"


def plot_rc(idx: int) -> tuple[int, int]:
    """地块序号 → 行列：前 9 块是 3×3，第 10~16 块扩成 4×4，第 17~25 块扩成 5×5。"""
    if idx < 9:
        return idx // 3, idx % 3
    if idx < 16:
        ring4 = ((0, 3), (1, 3), (2, 3), (3, 0), (3, 1), (3, 2), (3, 3))
        return ring4[idx - 9]
    ring5 = ((0, 4), (1, 4), (2, 4), (3, 4), (4, 0), (4, 1), (4, 2), (4, 3), (4, 4))
    return ring5[idx - 16]


def active_unlocked(model, visit_snap: dict | None) -> int:
    if visit_snap is not None:
        try:
            n = int(visit_snap.get("unlocked", 9) or 9)
        except (TypeError, ValueError):
            n = 9
        return max(9, min(CFG.MAX_PLOTS, n))
    return model.unlocked_plots()


def shown_plots(unlocked: int) -> int:
    if unlocked > 16:
        return min(CFG.MAX_PLOTS, 25)
    return min(CFG.MAX_PLOTS, 16 if unlocked > 9 else 9)


def _pub_by_idx(visit_snap: dict) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for pl in visit_snap.get("plots") or []:
        if isinstance(pl, dict):
            try:
                out[int(pl.get("i"))] = pl
            except (TypeError, ValueError):
                continue
    return out


# ---------------------------------------------------------------- 头顶气泡
def plot_badge(model, idx: int, now: float, visit_snap: dict | None, rem_daily_steal: int,
               pub_plot: dict | None = None) -> dict | None:
    """单块地头顶气泡：{"kind", "text", "giant"}；无气泡返回 None（调用方自行排除未解锁地块）。"""
    if visit_snap is not None:
        if pub_plot is None:
            pub_plot = _pub_by_idx(visit_snap).get(idx, {"i": idx, "st": "empty", "s": "normal"})
        st = str(pub_plot.get("st") or "empty")
        cid = str(pub_plot.get("c") or "")
        if st == "empty" or (cid != "mystery" and cid not in CFG.CROP_BY_ID):
            return None
        oc = str(pub_plot.get("vo") or "normal")
        if st == "mature" and oc != "dead":
            is_giant = oc in ("giant", "mutation")
            prot = float(pub_plot.get("prot", 0.0) or 0.0)
            left = int(pub_plot.get("left", 0) or 0)
            can_s = bool(pub_plot.get("can", False))
            mine = bool(pub_plot.get("mine", False))
            if prot > 0.0:
                return {"kind": "protect", "text": f"🛡️{fmt_secs(prot)}", "giant": is_giant}
            if can_s:
                if rem_daily_steal <= 0:
                    return {"kind": "empty_steal", "text": "今日已偷满", "giant": is_giant}
                return {"kind": "dew" if is_giant else "steal", "text": "采露珠" if is_giant else "可偷", "giant": is_giant}
            if left <= 0:
                return {"kind": "empty_steal", "text": "🚫已偷光", "giant": is_giant}
            if mine:
                return {"kind": "empty_steal", "text": "✓已顺满", "giant": is_giant}
            return None
        if st == "mature" and oc == "dead":
            return {"kind": "dead", "text": "🥀枯死", "giant": False}
        if pub_plot.get("can_w"):
            return {"kind": "water", "text": "帮浇", "giant": False}
        rem_s = float(pub_plot.get("rem", 0.0) or 0.0)
        return {"kind": "timer", "text": fmt_secs(rem_s), "giant": False}

    pl = model.plots[idx]
    if pl.empty:
        return None
    st = pl.stage(now)
    if st == "mature" or st == "dead":
        if pl.outcome == "dead":
            return {"kind": "dead", "text": "🥀铲除", "giant": False}
        is_giant = pl.outcome in ("giant", "mutation")
        lbl = "可摘" if pl.stolen_qty <= 0 else f"摘(-{pl.stolen_qty})"
        return {"kind": "harvest", "text": lbl, "giant": is_giant}
    rem_s = pl.remaining_secs(now)
    cur_si = pl.stage_index(now)
    need_w = cur_si not in pl.watered_stages
    txt = f"💧{fmt_secs(rem_s)}" if need_w else fmt_secs(rem_s)
    return {"kind": "timer", "text": txt, "giant": False}


# ---------------------------------------------------------------- 底部一键按钮
def quick_action(model, visit_snap: dict | None, now: float, rem_daily_steal: int) -> dict | None:
    """底部圆润主按钮：{"act", "ico", "label", "kind", "disabled"}；无按钮返回 None。"""
    if visit_snap is not None:
        plots = visit_snap.get("plots") or []
        n_steal = sum(1 for x in plots if isinstance(x, dict) and x.get("st") == "mature" and x.get("can"))
        n_water = sum(1 for x in plots if isinstance(x, dict) and x.get("can_w"))
        if n_steal > 0:
            if rem_daily_steal <= 0:
                return {"act": "", "ico": "🚫", "label": "今日已偷满", "kind": "disabled", "disabled": True}
            return {"act": "steal_all", "ico": "🖐", "label": f"一键偷菜({n_steal})", "kind": "steal", "disabled": False}
        if n_water > 0:
            return {"act": "water_all_friend", "ico": "💧", "label": f"一键帮浇({n_water})", "kind": "water", "disabled": False}
        return None
    unlocked = model.unlocked_plot_indices()
    n_mat = sum(1 for i in unlocked if not model.plots[i].empty and model.plots[i].is_mature(now))
    if n_mat > 0:
        return {"act": "harvest", "ico": "⭐", "label": f"一键收获({n_mat})", "kind": "harvest", "disabled": False}
    return None


def _is_unlocked_in_view(model, visit_snap: dict | None, idx: int) -> bool:
    if visit_snap is not None:
        ul_ids = visit_snap.get("unlocked_ids")
        if isinstance(ul_ids, list):
            return idx in ul_ids
        return 0 <= idx < active_unlocked(model, visit_snap)
    return model.is_plot_unlocked(idx)


# ---------------------------------------------------------------- 悬停提示条
def hover_tip(model, visit_snap: dict | None, idx: int, now: float, rem_daily_steal: int, fc: dict) -> str:
    if not _is_unlocked_in_view(model, visit_snap, idx):
        return ""
    if visit_snap is not None:
        pub = next((x for x in (visit_snap.get("plots") or []) if isinstance(x, dict) and x.get("i") == idx), None)
        if not pub or pub.get("st") == "empty":
            return f"#{idx + 1} 好友空地"
        pub_cid = str(pub.get("c") or "")
        if pub_cid == "mystery" or (pub.get("ms") and pub.get("st") != "mature"):
            w_hint = " · 点击可💧帮浇(-5%)" if pub.get("can_w") else ""
            return f"#{idx + 1} 🎁 神秘植株 成长中 · 剩余 {fmt_secs(float(pub.get('rem', 0) or 0))}{w_hint}"
        cr = CFG.CROP_BY_ID.get(pub_cid)
        cname = f"{cr.ico}{cr.name}" if cr else "作物"
        ms_tag = "🎁神秘 " if pub.get("ms") else ""
        if pub.get("st") == "mature":
            sq = int(pub.get("sq", max(0, CFG.MAX_STOLEN_PER_PLOT - int(pub.get("left", 0) or 0))) or 0)
            max_sq = int(pub.get("max_sq", CFG.MAX_STOLEN_PER_PLOT) or CFG.MAX_STOLEN_PER_PLOT)
            my_sq = int(pub.get("my_sq", 0) or 0)
            if pub.get("can"):
                if rem_daily_steal <= 0:
                    return f"#{idx + 1} {ms_tag}{cname} · 🚫 今日已偷满 {CFG.MAX_STEAL_DAILY_TOTAL} 次（已被偷 {sq}/{max_sq} 份）"
                if CFG.MAX_STEAL_DAILY_TOTAL <= 0:
                    return f"#{idx + 1} {ms_tag}{cname} · 点击顺走 1 份（已被偷 {sq}/{max_sq} 份，主人保底 50%）"
                return (f"#{idx + 1} {ms_tag}{cname} · 点击顺走 1 份（已被偷 {sq}/{max_sq} 份 · "
                        f"你已顺 {my_sq}/{CFG.MAX_STEAL_PER_PLOT_PER_THIEF} · 今日剩 {rem_daily_steal} 次）")
            if float(pub.get("prot", 0) or 0) > 0:
                return f"#{idx + 1} {ms_tag}{cname} · 🛡️ 保护期中（剩余 {fmt_secs(float(pub.get('prot', 0) or 0))}）"
            return f"#{idx + 1} {ms_tag}{cname} · 已被偷 {sq}/{max_sq} 份（被偷光了，主人保底 50%）"
        w_hint = " · 点击可💧帮浇(-5%)" if pub.get("can_w") else ""
        return f"#{idx + 1} {ms_tag}{cname} 成长中 · 剩余 {fmt_secs(float(pub.get('rem', 0) or 0))}{w_hint}"

    pl = model.plots[idx]
    soil_id = pl.soil if not pl.empty else pl.last_soil
    soil = CFG.SOIL_BY_ID[soil_id]
    surv = int(round((soil.survival + (fc["normal_surv_delta"] if soil.id == "normal" else 0.0)) * 100))
    giant = int(round((soil.giant_rate + fc["giant_bonus"]) * 100))
    if pl.empty:
        return f"#{pl.idx + 1} 空地 · 下次默认:{soil.name} | 存活 {surv}% · 巨型 {giant}%"
    rem = fmt_secs(pl.remaining_secs(now))
    ft_s = {"normal": "普通肥", "super": "高级肥"}.get(pl.fertilized, "未施肥")
    if pl.is_mystery_hidden(now):
        return (f"#{pl.idx + 1} 🎁 神秘植株({rem}) · {soil.name} · 💧{len(pl.watered_stages)}/3 友{len(pl.watered_by)}/2 "
                f"· {ft_s} · 成熟时揭晓")
    cr = CFG.CROP_BY_ID[pl.crop_id]
    mlv = model.mastery_level(cr.id)
    st_s = f" · 已被偷 {pl.stolen_qty}/{CFG.MAX_STOLEN_PER_PLOT} 份" if pl.stolen_qty > 0 else ""
    ms_s = "🎁神秘 · " if pl.is_mystery else ""
    return (f"#{pl.idx + 1} {ms_s}{cr.ico}{cr.name}({rem}) · {soil.name} · 💧{len(pl.watered_stages)}/3 友{len(pl.watered_by)}/2 "
            f"· {ft_s} · 熟练Lv.{mlv}{st_s}")


# ---------------------------------------------------------------- 木牌 / 看家萌宠
def sign_text(visit_snap: dict | None, fc: dict) -> str:
    if visit_snap is not None:
        return f"{str(visit_snap.get('nick') or '好友')[:5]}农庄"
    return {"bright": "艳阳高照", "dew": "甘露降临", "drought": "防旱护苗"}.get(fc.get("weather_id"), "勤劳致富")


def guard_pet(visit_snap: dict | None, my_pet_info: dict) -> dict:
    if visit_snap is not None:
        pet = visit_snap.get("pet")
        if isinstance(pet, dict):
            return pet
        return {"species": "cat", "name": "萌宠", "level": 1}
    return my_pet_info


def guard_tag(pet_info: dict) -> str:
    name = str(pet_info.get("name") or "守护宠")[:8]
    try:
        lv = max(1, int(pet_info.get("level", 1) or 1))
    except (TypeError, ValueError):
        lv = 1
    prob = int(round(CFG.guard_catch_prob(lv) * 100))
    return f"🐾{name} 抓贼{prob}%"


# ---------------------------------------------------------------- 3D 画面状态
def _visual(stage: str, outcome: str, mutation: str, mutation2: str = "", giant_body: bool = False):
    """农场阶段字符串 → 3D 阶段序号、形态（兼容旧字段）、是否枯萎、体型、词条。"""
    st_i = {"seed": 0, "sprout": 1, "growing": 2, "mature": 3, "dead": 3}.get(stage, -1)
    if stage == "dead" or (stage == "mature" and outcome == "dead"):
        return 3, "normal", True, "normal", []
    if st_i == 3:
        if outcome == "giant":
            return 3, "giant", False, "giant", []
        if outcome == "mutation":
            traits = CFG.clean_traits([mutation, mutation2]) or ["rainbow"]
            form = traits[0] if traits[0] in CFG.LEGACY_MUTATION_FORMS else "rainbow"
            return 3, form, False, "giant" if giant_body else "normal", traits
    return st_i, "normal", False, "normal", []


def gallery_state(model, visit_snap: dict | None) -> list[dict]:
    """展览馆展品（我的 / 正在串门的好友的），逐条校验后交给 3D 画面。"""
    out: list[dict] = []
    if visit_snap is not None:
        raw = visit_snap.get("gal") if isinstance(visit_snap.get("gal"), list) else []
        for e in raw[:CFG.GALLERY_SLOTS]:
            if isinstance(e, dict) and e.get("c") in CFG.CROP_BY_ID:
                row = {"crop": e["c"], "size": "giant" if e.get("z") == "g" else "normal",
                       "traits": CFG.clean_traits(e.get("t"))}
                if e.get("ms"):
                    row["mystery"] = True
                out.append(row)
    else:
        for e in model.gallery[:CFG.GALLERY_SLOTS]:
            row = {"crop": e["crop"], "size": "giant" if e.get("size") == "giant" else "normal",
                   "traits": CFG.clean_traits(e.get("traits"))}
            if e.get("mystery"):
                row["mystery"] = True
            out.append(row)
    return out


def showcase_state(model, visit_snap: dict | None) -> list[dict]:
    """农场浮岛展台（最多 3 个，来源为展览馆已展出展品，串门时展示好友的展台）。"""
    out: list[dict] = []
    if visit_snap is not None:
        raw = visit_snap.get("showcase") if isinstance(visit_snap.get("showcase"), list) else []
        for e in raw[:CFG.FARM_SHOWCASE_SLOTS]:
            if isinstance(e, dict) and e.get("c") in CFG.CROP_BY_ID:
                out.append({"crop": e["c"], "size": "giant" if e.get("z") == "g" else "normal",
                            "traits": CFG.clean_traits(e.get("t")), "mystery": bool(e.get("ms")),
                            "rarity": CFG.CROP_BY_ID[e["c"]].rarity})
    else:
        for e in model.showcase_exhibits()[:CFG.FARM_SHOWCASE_SLOTS]:
            out.append({"crop": e["crop"], "size": "giant" if e.get("size") == "giant" else "normal",
                        "traits": CFG.clean_traits(e.get("traits")), "mystery": bool(e.get("mystery")),
                        "rarity": CFG.CROP_BY_ID[e["crop"]].rarity if e.get("crop") in CFG.CROP_BY_ID else ""})
    return out


def scene_state(model, visit_snap: dict | None, my_pet_info: dict, *, now: float, hover: int, selected: int,
                dark: bool, fc: dict | None = None, rem_daily_steal: int | None = None) -> dict:
    fc = fc if fc is not None else CFG.daily_forecast()
    if rem_daily_steal is None:
        rem_daily_steal = model.remaining_daily_steal_total(now=now)
    unlocked = active_unlocked(model, visit_snap)
    is_expanded = (bool(visit_snap.get("expanded")) or unlocked > 16) if visit_snap is not None else model.is_island_expanded()
    n_show = 25 if is_expanded else shown_plots(unlocked)
    pubs = _pub_by_idx(visit_snap) if visit_snap is not None else {}
    plots: list[dict] = []
    for idx in range(n_show):
        r, c = plot_rc(idx)
        item: dict = {"i": idx, "r": r, "c": c}
        if not _is_unlocked_in_view(model, visit_snap, idx):
            item.update({"locked": True, "lockLv": int(CFG.PLOT_UNLOCK_LEVELS[idx]), "soil": "normal"})
            if idx in CFG.PLOT_RECLAIM_SPECS:
                item["reclaimCost"] = int(CFG.PLOT_RECLAIM_SPECS[idx][1])
            plots.append(item)
            continue
        if visit_snap is not None:
            pub = pubs.get(idx, {"i": idx, "st": "empty", "s": "normal"})
            soil = str(pub.get("s") or "normal")
            cid = str(pub.get("c") or "")
            stage = str(pub.get("st") or "empty")
            outcome = str(pub.get("vo") or "normal")
            mutation = str(pub.get("vm") or "")
            mutation2 = str(pub.get("vm2") or "")
            giant_body = bool(pub.get("vg"))
            watered = int(pub.get("wb_n", 0) or 0) > 0
            fert = str(pub.get("ft") or "")
            is_ms = bool(pub.get("ms")) or cid == "mystery"
            hidden_ms = is_ms and stage != "mature"
            badge = plot_badge(model, idx, now, visit_snap, rem_daily_steal, pub_plot=pub)
        else:
            pl = model.plots[idx]
            soil = pl.soil if not pl.empty else pl.last_soil
            hidden_ms = pl.is_mystery_hidden(now)
            cid = "mystery" if hidden_ms else (pl.crop_id or "")
            stage = pl.stage(now)
            outcome = pl.outcome
            mutation = pl.mutation
            mutation2 = pl.mutation2
            giant_body = pl.giant_body
            watered = (not pl.empty) and (len(pl.watered_stages) > 0 or len(pl.watered_by) > 0)
            fert = pl.fertilized
            is_ms = pl.is_mystery
            badge = plot_badge(model, idx, now, None, rem_daily_steal)
        if soil not in CFG.SOIL_BY_ID:
            soil = "normal"
        item["soil"] = soil
        if hidden_ms and stage != "empty":
            st_i = {"seed": 0, "sprout": 1, "growing": 2}.get(stage, 1)
            item.update({"crop": "mystery", "stage": st_i, "form": "normal", "withered": False,
                         "size": "normal", "traits": [], "ms": True})
        elif cid in CFG.CROP_BY_ID and stage != "empty":
            st_i, form, withered, size, traits = _visual(stage, outcome, mutation, mutation2, giant_body)
            if st_i >= 0:
                item.update({"crop": cid, "stage": st_i, "form": form, "withered": withered,
                             "size": size, "traits": traits})
                if is_ms:
                    item["ms"] = True
        item["watered"] = bool(watered)
        item["fert"] = fert if fert in ("normal", "super") else ""
        if badge is not None:
            item["badge"] = badge
        plots.append(item)

    if visit_snap is not None:
        raw_active = visit_snap.get("decor_active") if "decor_active" in visit_snap else None
        active_decors = CFG.active_decor_set(decor_active=raw_active, decor_eq=visit_snap.get("decor_eq"))
    else:
        active_decors = CFG.active_decor_set(decor_active=model.decor_active)
    legacy_eq = CFG.legacy_decor_eq(active_decors)
    house = str(legacy_eq.get("house", "") or "")
    prop = str(legacy_eq.get("prop", "") or "")
    pet = guard_pet(visit_snap, my_pet_info)
    weather = str(fc.get("weather_id") or "sunny")
    q = quick_action(model, visit_snap, now, rem_daily_steal)
    cur_level = max(1, min(CFG.FARM_MAX_LEVEL, int((visit_snap or {}).get("level", 1) or 1) if visit_snap is not None else model.level))
    if visit_snap is not None:
        raw_dpos = CFG.clean_decor_pos_map(visit_snap.get("decor_pos"), active=active_decors)
    else:
        raw_dpos = CFG.clean_decor_pos_map(getattr(model, "decor_pos", None), active=active_decors)
    layout_info = CFG.effective_decor_layout(
        raw_dpos, active=active_decors, tier=CFG.estate_tier_of(cur_level),
        expanded=is_expanded, dim=5 if is_expanded else 4,
        include_obstacles=(visit_snap is None),
    )
    out_state = {
        "grid": 5 if is_expanded else (4 if unlocked > 9 else 3),
        "expanded": is_expanded,
        "visit": visit_snap is not None,
        "plots": plots,
        "decor": {
            "house": house if house in HOUSE_IDS else "",
            "prop": prop if prop in PROP_IDS else "",
            "fence": legacy_eq.get("fence") == "fence_wood",
            "path": legacy_eq.get("path") == "path_stone",
        },
        "decors": sorted(active_decors),
        "decorLayout": layout_info["decorLayout"],
        "fixedLayout": layout_info["fixedLayout"],
        "sign": sign_text(visit_snap, fc),
        "pet": {"species": str(pet.get("species") or "cat"), "name": str(pet.get("name") or "萌宠")[:10]},
        "guardTag": guard_tag(pet) if visit_snap is not None else "",
        "night": CFG.is_game_night(now),
        "level": cur_level,
        "gallery": gallery_state(model, visit_snap),
        "galOwner": (str(visit_snap.get("nick") or "好友")[:8] if visit_snap is not None else "我"),
        "showcase": showcase_state(model, visit_snap),
        "showcaseGold": bool(visit_snap.get("showcase_gold")) if visit_snap is not None else model.has_golden_showcase(),
        "weather": weather if weather in WEATHER_IDS else "sunny",
        "quick": q,
        "tip": hover_tip(model, visit_snap, hover, now, rem_daily_steal, fc) if hover >= 0 else "",
        "hover": int(hover),
        "selected": int(selected) if selected is not None else -1,
    }
    if "obstacles" in layout_info:
        out_state["obstacles"] = layout_info["obstacles"]
    return out_state


def dumps_state(state: dict) -> str:
    return json.dumps(state, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- 网页端消息校验
def parse_bridge_message(raw: str) -> dict | None:
    """校验网页端 console 通道发来的消息；只接受白名单类型与合法取值，其它一律返回 None。"""
    if not isinstance(raw, str) or not raw.startswith(BRIDGE_PREFIX) or len(raw) > 2048:
        return None
    try:
        msg = json.loads(raw[len(BRIDGE_PREFIX):])
    except (ValueError, TypeError):
        return None
    if not isinstance(msg, dict):
        return None
    kind = msg.get("t")
    if kind not in _MSG_TYPES:
        return None
    if kind in ("hover", "click"):
        i = msg.get("i")
        if isinstance(i, bool) or not isinstance(i, int):
            return None
        lo = -1 if kind == "hover" else 0
        if not (lo <= i < CFG.MAX_PLOTS):
            return None
        return {"t": kind, "i": i}
    if kind == "showcase_click":
        i = msg.get("i")
        if isinstance(i, bool) or not isinstance(i, int):
            return None
        if not (0 <= i < CFG.FARM_SHOWCASE_SLOTS):
            return None
        return {"t": kind, "i": i}
    if kind == "quick":
        act = msg.get("act")
        return {"t": kind, "act": act} if act in QUICK_ACTS else None
    if kind == "wheel":
        d = msg.get("d")
        if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(float(d)):
            return None
        return {"t": kind, "d": 1 if d > 0 else -1}
    if kind == "ready":
        out: dict = {"t": kind, "webgl": bool(msg.get("webgl"))}
        gpu = msg.get("gpu")
        if isinstance(gpu, str) and gpu.strip():
            out["gpu"] = gpu.strip()[:180]
        aa = msg.get("aa")
        if isinstance(aa, str) and aa in _ACTIVE_AA_MODES:
            out["aa"] = aa
        samples = msg.get("samples")
        if not isinstance(samples, bool) and isinstance(samples, int) and 0 <= samples <= 16:
            out["samples"] = samples
        return out
    if kind == "decor_layout":
        raw_pos = msg.get("pos")
        if not isinstance(raw_pos, dict) or len(raw_pos) > len(CFG.MOVABLE_DECOR_IDS):
            return None
        cleaned: dict[str, list] = {}
        for k, v in raw_pos.items():
            if not isinstance(k, str):
                return None
            entry = CFG.clean_decor_pos_entry(k, v)
            if entry is None:
                return None
            cleaned[k] = entry
        return {"t": kind, "pos": cleaned}
    if kind == "error":
        return {"t": kind, "msg": str(msg.get("msg") or "")[:300]}
    return {"t": kind}
