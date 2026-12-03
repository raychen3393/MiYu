r"""
「🌱 萌宠小农场 2.0」5 画像独立经济模拟脚本（不打包进 MiYu.exe）。
直接调用 miyu.farm.farm_model 模拟 5 类办公室玩家画像（8 小时工作日 + 过夜，连续多周）：
  1) 每 15 分钟看一眼（主力摸鱼）
  2) 每 30 分钟看一眼（稳健上班）
  3) 每 60 分钟看一眼（开会党）
  4) 一直挂着狂点（每 3 分钟检查一次，校验效率 <= 15 分钟党的 1.3 倍）
  5) 只在午休和下班前看（12:00 + 18:00 + 次日 09:00 过夜流）
计入：6 档时长、浇水/好友帮浇、普通/高级化肥、土地加速、艳阳天/甘露/旱灾、熟练度、巨型/稀有变异、
     动态保护期偷菜/看门宠、合作订单、宠物商店、8 件装饰与满级星辉荣誉消耗。
运行方式：
  D:\000MiYu000\.venv\Scripts\python.exe tools\farm_sim.py
"""
from __future__ import annotations

import datetime as _dt
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402


def _best_plan(fm: FarmModel, day: str, next_gap_s: float, *, overnight: bool = False) -> tuple[str, str, str]:
    """理性玩家决策：根据下次上线间隔与预算，选 (crop_id, soil_id, fert_kind)。"""
    fc = CFG.daily_forecast(day)
    avail = [CFG.CROP_BY_ID[cid] for cid in CFG.available_crop_ids(day) if CFG.CROP_BY_ID[cid].unlock_lv <= fm.level]
    if overnight:
        ov = [c for c in avail if c.tier == "overnight"]
        if ov:
            avail = ov
    else:
        avail = [c for c in avail if c.tier != "overnight"]

    reserve = fm.gold * 0.84
    n_empty = max(1, sum(1 for i in fm.unlocked_plot_indices() if fm.plots[i].empty))
    budget = max(15.0, reserve / n_empty)

    best = ("radish", "normal", "")
    best_score = -1e18

    for crop in avail:
        for soil in CFG.SOILS:
            if fm.level < soil.unlock_lv or CFG.SOIL_RANK[soil.id] < CFG.SOIL_RANK[crop.min_soil]:
                continue
            eff_dur = fm.crop_grow_secs(crop.id, soil.id, day=day)
            base_cost = crop.seed_price + int(round(crop.seed_price * soil.rent_mult))
            if base_cost > budget and not (crop.id == "radish" and soil.id == "normal"):
                continue

            # 尝试不施肥 / 普通化肥 / 高级化肥（仅比较理性化肥净收益/分钟）
            fert_opts = [""]
            if not overnight and eff_dur >= 600:
                fert_opts.append("normal")
                if fm.level >= CFG.FERT_SUPER_UNLOCK_LV:
                    fert_opts.append("super")

            for fk in fert_opts:
                fcost = CFG.fertilizer_cost(crop.id, fk) if fk else 0
                if base_cost + fcost > budget and fk:
                    continue
                ev = CFG.expected_profit_per_plot(
                    crop.id, soil.id,
                    giant_bonus=fc["giant_bonus"],
                    normal_surv_delta=fc["normal_surv_delta"],
                    fert_kind=fk,
                )
                if ev <= 0 and fk:
                    continue
                # 估算实际周期时长（含免费浇水/化肥与 40% 下限，按巡检间隔向上对齐到真实收菜窗口）
                red = CFG.FERT_SUPER_BONUS if fk == "super" else (CFG.FERT_NORMAL_BONUS if fk == "normal" else 0.0)
                est_dur = max(crop.grow_secs * CFG.MIN_DURATION_FLOOR_RATIO, eff_dur * (1.0 - red) * 0.88)
                if overnight:
                    cycle_s = max(est_dur, 8 * 3600.0)
                else:
                    cycle_s = max(next_gap_s, math.ceil(est_dur / next_gap_s) * next_gap_s)
                gold_pm = ev / (cycle_s / 60.0)
                xp_pm = crop.xp / (cycle_s / 60.0)
                score = gold_pm + xp_pm * 2.0
                if score > best_score:
                    best_score = score
                    best = (crop.id, soil.id, fk)
    return best


def _build_day_schedule(persona: str) -> list[tuple[float, bool]]:
    """返回一天内的检查时间点 (小时, 是否下班前过夜播种)。"""
    if persona == "clicker":
        pts = [(9.0 + i * (3.0 / 60.0), False) for i in range(160)]  # 09:00~17:00 每 3 分钟狂点
        pts.append((18.0, True))
        return pts
    if persona == "15m":
        pts = [(9.0 + i * 0.25, False) for i in range(36)]           # 09:00~17:45 每 15 分钟
        pts.append((18.0, True))
        return pts
    if persona == "30m":
        pts = [(9.0 + i * 0.5, False) for i in range(18)]            # 09:00~17:30 每 30 分钟
        pts.append((18.0, True))
        return pts
    if persona == "60m":
        pts = [(9.0 + i * 1.0, False) for i in range(9)]             # 09:00~17:00 每 60 分钟
        pts.append((18.0, True))
        return pts
    # lunch_evening: 09:00 上班收过夜菜 + 12:00 午休 + 18:00 下班前种过夜菜
    return [(9.0, False), (12.0, False), (18.0, True)]


def simulate_persona(persona: str, *, seed: int = 20261127, max_days: int = 84, post_cap_weeks: int = 4) -> dict:
    rng = random.Random(seed)
    start_dt = _dt.datetime(2026, 11, 27, 9, 0)
    fm = FarmModel(now=start_dt.timestamp(), rng=rng)
    my_pid = f"sim_{persona}"
    sched = _build_day_schedule(persona)

    level_day: dict[int, int] = {1: 0}
    soil_uses: dict[str, int] = {s.id: 0 for s in CFG.SOILS}
    tier_uses: dict[str, int] = {t[0]: 0 for t in CFG.DURATION_TIERS}
    fert_uses: dict[str, int] = {"none": 0, "normal": 0, "super": 0}
    weekly_snaps: list[dict] = []
    cap_day: int | None = None
    day_gold_30d = 0
    day_xp_30d = 0
    sell_30d = 0
    seed_30d = 0
    rent_30d = 0
    fert_30d = 0

    post_cap_inflow = 0
    post_cap_rent_seed = 0
    post_cap_sinks = {"pet_shop": 0, "decor": 0, "prestige": 0}

    day_idx = 0
    while day_idx < max_days:
        day_idx += 1
        cur_date = (start_dt + _dt.timedelta(days=day_idx - 1)).date()
        day_str = cur_date.isoformat()
        earned_before = fm.total_gold_earned
        spent_before = fm.total_gold_spent
        guard_pet = {"species": "shiba", "name": "柴柴", "level": min(65, 5 + day_idx)}

        # 模拟上班上线通知（触发过夜作物离线成熟顺延保护期）
        morning_ts = _dt.datetime(cur_date.year, cur_date.month, cur_date.day, 9, 0).timestamp()
        fm.on_host_online(morning_ts)

        day_sched = sched if cur_date.weekday() < 5 else [(10.5, False), (14.5, False), (19.0, True)]
        for idx_s, (hr, is_ov) in enumerate(day_sched):
            now = _dt.datetime(cur_date.year, cur_date.month, cur_date.day).timestamp() + hr * 3600.0
            next_hr = day_sched[idx_s + 1][0] if idx_s + 1 < len(day_sched) else (day_sched[0][0] + 24.0)
            gap_s = max(120.0, (next_hr - hr) * 3600.0)

            # 模拟局域网同事帮浇与偷菜
            for i in fm.unlocked_plot_indices():
                pl = fm.plots[i]
                if pl.empty:
                    continue
                if not pl.is_mature(now) and len(pl.watered_by) < CFG.MAX_FRIEND_WATER_PER_PLOT:
                    if rng.random() < 0.12:
                        fm.handle_water_request(f"buddy_{len(pl.watered_by)}", "好同事", i, now=now)
                elif pl.is_mature(now) and pl.outcome != "dead" and pl.protect_remaining(now) <= 0.0 and pl.stolen_qty == 0:
                    if rng.random() < 0.35:
                        for v_i in range(rng.choices((1, 2), weights=(70, 30))[0]):
                            fm.handle_steal_request(f"col_{v_i}", f"同事{v_i}", i, guard_pet=guard_pet, now=now)

            # 1) 收获成熟作物 + 给成长中的作物一键免费浇水
            hres = fm.harvest_all(now=now)
            if day_idx <= 30:
                for h in hres:
                    if h.get("mystery") and h.get("outcome") == "normal":
                        sell_30d += int(h.get("gold", 0) or 0)
            fm.water_all(now=now)
            for lv in range(2, fm.level + 1):
                level_day.setdefault(lv, day_idx)

            # 1.5) 等级和金币充裕时逐块开垦第 17~25 块农田（保留种子流动资金）
            nxt_r = fm.next_reclaim_plot()
            if nxt_r is not None:
                ridx, rlv, rcost = nxt_r
                if fm.level >= rlv and fm.gold >= rcost + 15_000:
                    fm.reclaim_plot(ridx, now=now)

            # 2) 出售仓库（涨价立即卖，或每 4 次巡检清仓防积压）
            fc = CFG.daily_forecast(day_str)
            flush_inv = (idx_s == len(day_sched) - 1) or (idx_s % 4 == 0)
            for cid in list(fm.normal_inv.keys()):
                if fc["market"].get(CFG.base_crop_id(cid), 1.0) >= 1.0 or flush_inv:
                    sold_g = fm.sell_normal(cid, day=day_str)
                    if day_idx <= 30:
                        sell_30d += sold_g
            for it in list(fm.special_inv):
                if fc["market"].get(it["crop"], 1.0) >= 1.0 or len(fm.special_inv) >= 4:
                    sold_g = fm.sell_special(it["uid"], day=day_str)
                    if day_idx <= 30:
                        sell_30d += sold_g

            # 3) 空地批量播种（Lv.5+ 优先顺手种每日限购 2 颗神秘种子）+ 理性施肥
            ul_idxs = fm.unlocked_plot_indices()
            empty_idxs = [i for i in ul_idxs if fm.plots[i].empty]
            if empty_idxs:
                crop_id, soil_id, fert_k = _best_plan(fm, day_str, gap_s, overnight=is_ov)
                for i in empty_idxs:
                    if not fm.plots[i].empty:
                        continue
                    # 每天最多买 2 颗神秘种子（非过夜巡检优先体验）
                    rem_ms, _ = fm.mystery_remaining_today(now=now)
                    if not is_ov and (fm.mystery_bag or (rem_ms > 0 and fm.gold > 300)):
                        if not fm.mystery_bag:
                            ok_b, _, ms_seed = fm.buy_mystery_seed(my_pid, now=now)
                            if ok_b and day_idx <= 30:
                                seed_30d += int(ms_seed.get("seed_price", 0) or 0)
                        if fm.mystery_bag:
                            ms_ok, _, ms_info = fm.plant_mystery_seed(i, soil_id, now=now)
                            if not ms_ok:
                                ms_ok, _, ms_info = fm.plant_mystery_seed(i, "normal", now=now)
                            if ms_ok:
                                if day_idx <= 30:
                                    rent_30d += int(ms_info.get("rent", 0) or 0)
                                soil_uses[ms_info["soil"]] += 1
                                tier_uses[CFG.CROP_BY_ID[ms_info["crop"]].tier] += 1
                                fert_uses["none"] += 1
                                continue
                    ok, _, info = fm.plant(i, crop_id, soil_id, now=now)
                    if not ok:
                        ok, _, info = fm.plant(i, "radish", "normal", now=now)
                    if ok:
                        if day_idx <= 30 and not info.get("free_relief"):
                            c_obj = CFG.CROP_BY_ID[info["crop"]]
                            s_obj = CFG.SOIL_BY_ID[info["soil"]]
                            seed_30d += c_obj.seed_price
                            rent_30d += int(round(c_obj.seed_price * s_obj.rent_mult))
                        soil_uses[info["soil"]] += 1
                        tier_uses[CFG.CROP_BY_ID[info["crop"]].tier] += 1
                        if fert_k and info["crop"] == crop_id:
                            fok, _, finfo = fm.fertilize_plot(i, fert_k, now=now)
                            if fok and day_idx <= 30:
                                fert_30d += int(finfo.get("cost", 0) or 0)
                            fert_uses[fert_k if fok else "none"] += 1
                        else:
                            fert_uses["none"] += 1

        # 每日社交活动：主动帮好友浇水 + 偷菜
        end_now = _dt.datetime(cur_date.year, cur_date.month, cur_date.day, 21, 30).timestamp()
        avail_c = [c for c in CFG.BASE_CROPS if c.unlock_lv <= fm.level]
        for h_i in range(4 if persona != "lunch_evening" else 2):
            fm.reserve_request("water", f"f_{h_i}", 0, now=end_now)
            w_crop = avail_c[len(avail_c) // 2]
            fm.apply_water_response(f"f_{h_i}", "同事", {"ok": True, "plot": 0, "crop": w_crop.id}, now=end_now)
        for s_i in range(5 if persona != "lunch_evening" else 2):
            cr = rng.choice(avail_c)
            if rng.random() < 0.16:
                resp = {"ok": False, "caught": True, "plot": s_i, "crop": cr.id,
                        "fine": CFG.guard_fine_amount(cr.id), "guard_name": "邻宠"}
            else:
                resp = {"ok": True, "caught": False, "plot": s_i, "crop": cr.id, "kind": "crop", "qty": 1,
                        "value": cr.unit_price}
            if fm.reserve_request("steal", f"n_{s_i % 3}", s_i, now=end_now)[0]:
                fm.apply_steal_response(f"n_{s_i % 3}", "邻友", resp, now=end_now)
        for lv in range(2, fm.level + 1):
            level_day.setdefault(lv, day_idx)

        # 长期金币消耗
        sink_today = 0
        if fm.gold > 8_000:
            ok, _, eff = fm.buy_shop_item("farm_treat", now=end_now)
            if ok:
                sink_today += eff["cost"]
                if cap_day is not None:
                    post_cap_sinks["pet_shop"] += eff["cost"]
        if cur_date.weekday() == 0 and fm.gold > 70_000:
            for iid in ("gacha_ticket", "gacha_ticket", "gacha_ticket", "pass_bundle", "pass_bundle"):
                ok, _, eff = fm.buy_shop_item(iid, now=end_now)
                if ok:
                    sink_today += eff["cost"]
                    if cap_day is not None:
                        post_cap_sinks["pet_shop"] += eff["cost"]
        for dec in CFG.FARM_DECORS:
            if dec["id"] not in fm.decor_owned and fm.gold >= dec["price"] + 35_000:
                ok, _ = fm.buy_decor(dec["id"], now=end_now)
                if ok:
                    sink_today += dec["price"]
                    if cap_day is not None:
                        post_cap_sinks["decor"] += dec["price"]
        if cap_day is not None and fm.gold > 110_000:
            while fm.gold > 85_000:
                ok, _, cost = fm.buy_prestige_box(now=end_now)
                if not ok:
                    break
                sink_today += cost
                post_cap_sinks["prestige"] += cost

        if cap_day is not None:
            post_cap_inflow += (fm.total_gold_earned - earned_before)
            post_cap_rent_seed += max(0, (fm.total_gold_spent - spent_before) - sink_today)

        if day_idx == 30:
            day_gold_30d = fm.total_gold_earned
            day_xp_30d = fm.total_xp

        if fm.level >= CFG.FARM_MAX_LEVEL and cap_day is None:
            cap_day = day_idx

        if day_idx % 7 == 0:
            weekly_snaps.append({
                "week": day_idx // 7, "level": fm.level, "plots": fm.unlocked_plots(),
                "gold": fm.gold, "earned": fm.total_gold_earned,
                "giants": fm.stats["giants"], "mutations": fm.stats["mutations"],
                "decors": len(fm.decor_owned), "prestige": fm.prestige_level,
            })

        if cap_day is not None and day_idx >= cap_day + post_cap_weeks * 7:
            break

    return {
        "persona": persona,
        "cap_day": cap_day,
        "cap_weeks": round(cap_day / 7.0, 2) if cap_day else None,
        "end_level": fm.level,
        "gold_30d": day_gold_30d,
        "sell_30d": sell_30d,
        "seed_30d": seed_30d,
        "rent_30d": rent_30d,
        "fert_30d": fert_30d,
        "net_30d": sell_30d - seed_30d - rent_30d - fert_30d,
        "xp_30d": day_xp_30d,
        "level_day": level_day,
        "soil_uses": soil_uses,
        "tier_uses": tier_uses,
        "fert_uses": fert_uses,
        "weekly_snaps": weekly_snaps,
        "post_cap": {
            "inflow": post_cap_inflow, "rent_seed": post_cap_rent_seed,
            "sinks": post_cap_sinks, "end_gold": fm.gold, "prestige": fm.prestige_level,
        },
        "stats": dict(fm.stats),
    }


def simulate_office_steal(office_size: int, *, days: int = 21, seed: int = 20261128) -> dict:
    """模拟 5 人 / 10 人办公室环境下，放宽偷菜限制后「偷菜收入 vs 种地收入」与「被偷最多玩家收入降幅」。"""
    rng = random.Random(seed + office_size * 31)
    start_dt = _dt.datetime(2026, 11, 28, 9, 0)
    # 混合办公室活跃度：前 20% 积极偷菜党(15m)，中间 50% 正常上班党(30m)，后 30% 开会/轻度党(60m)
    # 同时为每人建立一份零被偷的同种子对照组，精确衡量最惨受害者的总收入降幅
    n_active = max(1, int(round(office_size * 0.25)))
    n_mid = max(1, int(round(office_size * 0.45)))
    roles = ["active"] * n_active + ["mid"] * n_mid + ["casual"] * max(1, office_size - n_active - n_mid)
    roles = roles[:office_size]

    farms = [FarmModel(now=start_dt.timestamp(), rng=random.Random(seed + i * 101)) for i in range(office_size)]
    baselines = [FarmModel(now=start_dt.timestamp(), rng=random.Random(seed + i * 101)) for i in range(office_size)]
    # 从中后期典型状态 Lv.20 启动，能直接观测中高价值作物的偷菜/被偷冲击
    for fm in farms + baselines:
        fm.level = 20
        fm.gold = 30_000

    steal_income = [0 for _ in range(office_size)]
    farm_income = [0 for _ in range(office_size)]
    base_income = [0 for _ in range(office_size)]
    steal_counts = [0 for _ in range(office_size)]
    stolen_from_counts = [0 for _ in range(office_size)]

    # 按 15 分钟步长推进工作日 09:00~18:00 + 过夜
    for d in range(days):
        cur_date = (start_dt + _dt.timedelta(days=d)).date()
        day_str = cur_date.isoformat()
        fc = CFG.daily_forecast(day_str)
        if cur_date.weekday() >= 5:
            steps = [(10.5, False), (14.5, False), (19.0, True)]
        else:
            steps = [(9.0 + i * 0.25, False) for i in range(36)] + [(18.0, True)]

        morning_ts = _dt.datetime(cur_date.year, cur_date.month, cur_date.day, 9, 0).timestamp()
        for idx_p in range(office_size):
            farms[idx_p].on_host_online(morning_ts)
            baselines[idx_p].on_host_online(morning_ts)

        for si, (hr, is_ov) in enumerate(steps):
            now = _dt.datetime(cur_date.year, cur_date.month, cur_date.day).timestamp() + hr * 3600.0
            for idx_p in range(office_size):
                role = roles[idx_p]
                # 决定当前步是否上线检查：active 每 15m，mid 每 30m，casual 每 60m
                if not is_ov and cur_date.weekday() < 5:
                    if role == "mid" and si % 2 != 0:
                        continue
                    if role == "casual" and si % 4 != 0:
                        continue
                gap_s = 900.0 if role == "active" else (1800.0 if role == "mid" else 3600.0)

                # 先让玩家偷其他在线同事的成熟且过保护期的作物（active 积极偷满，mid 偶尔偷，casual 很少偷）
                fm = farms[idx_p]
                steal_prob = 0.85 if role == "active" else (0.30 if role == "mid" else 0.10)
                if not is_ov and rng.random() < steal_prob and fm.can_attempt_steal(now=now)[0]:
                    targets = [j for j in range(office_size) if j != idx_p]
                    rng.shuffle(targets)
                    for tgt in targets:
                        if not fm.can_attempt_steal(now=now)[0]:
                            break
                        h_fm = farms[tgt]
                        g_pet = {"species": "shiba", "name": "护田犬", "level": 30}
                        for pi in range(h_fm.unlocked_plots()):
                            if not fm.can_attempt_steal(now=now)[0]:
                                break
                            pl = h_fm.plots[pi]
                            if pl.empty or not pl.is_mature(now) or pl.outcome == "dead":
                                continue
                            if pl.protect_remaining(now) > 0.0:
                                continue
                            # 同一块地每人最多尝试 2 次（两次分别请求）
                            for _attempt in range(CFG.MAX_STEAL_PER_PLOT_PER_THIEF):
                                if not fm.reserve_request("steal", f"p_{tgt}", pi, now=now)[0]:
                                    break
                                resp = h_fm.handle_steal_request(
                                    f"p_{idx_p}", f"同事{idx_p}", pi, guard_pet=g_pet, now=now,
                                )
                                if resp.get("code") in ("already_stolen", "plot_limit", "daily_limit", "protected", "empty"):
                                    fm.apply_steal_response(f"p_{tgt}", f"同事{tgt}", resp, now=now)  # 消掉登记
                                    break
                                out = fm.apply_steal_response(f"p_{tgt}", f"同事{tgt}", resp, now=now)
                                if out.get("ok"):
                                    steal_counts[idx_p] += 1
                                    stolen_from_counts[tgt] += 1
                                    cr = CFG.CROP_BY_ID[out["crop"]]
                                    mkt = fc["market"].get(cr.id, 1.0)
                                    val = int(round(cr.unit_price * mkt)) * int(out.get("qty", 1))
                                    steal_income[idx_p] += val
                                elif out.get("caught"):
                                    steal_income[idx_p] -= int(out.get("paid", 0))
                                    farm_income[tgt] += int(out.get("paid", 0))

                # 玩家自己收获、出售、播种（同时对无被偷基线执行同样操作）
                for is_base, model in ((False, fm), (True, baselines[idx_p])):
                    before_earned = model.total_gold_earned
                    model.harvest_all(now=now)
                    model.water_all(now=now)
                    for cid in list(model.normal_inv.keys()):
                        model.sell_normal(cid, day=day_str, now=now)
                    for it in list(model.special_inv):
                        model.sell_special(it["uid"], day=day_str, now=now)
                    delta = model.total_gold_earned - before_earned
                    if is_base:
                        base_income[idx_p] += delta
                    else:
                        # 扣除本步通过偷菜入账的露珠/普通果实估算，得到纯种地收入
                        farm_income[idx_p] += delta

                    empty_cnt = sum(1 for i in range(model.unlocked_plots()) if model.plots[i].empty)
                    if empty_cnt > 0:
                        crop_id, soil_id, fert_k = _best_plan(model, day_str, gap_s, overnight=is_ov)
                        for i in range(model.unlocked_plots()):
                            if model.plots[i].empty:
                                ok, _, info = model.plant(i, crop_id, soil_id, now=now)
                                if not ok:
                                    ok, _, info = model.plant(i, "radish", "normal", now=now)
                                if ok and fert_k and info["crop"] == crop_id:
                                    model.fertilize_plot(i, fert_k, now=now)

    # 汇总：积极偷菜者的纯种地收入 = 总入账 - 偷菜收入
    active_ratios = []
    for i in range(office_size):
        pure_farm = max(1, farm_income[i] - max(0, steal_income[i]))
        if roles[i] == "active":
            active_ratios.append((i, steal_income[i], pure_farm, steal_income[i] / pure_farm, steal_counts[i]))

    victim_drops = []
    for i in range(office_size):
        if base_income[i] > 0:
            drop = (base_income[i] - farm_income[i]) / base_income[i]
            victim_drops.append((i, roles[i], drop, stolen_from_counts[i], base_income[i], farm_income[i]))

    worst_thief = max(active_ratios, key=lambda x: x[3])
    worst_victim = max(victim_drops, key=lambda x: x[2])
    return {
        "office_size": office_size,
        "days": days,
        "worst_thief": worst_thief,       # (idx, steal_g, farm_g, ratio, steal_cnt)
        "worst_victim": worst_victim,     # (idx, role, drop_ratio, stolen_cnt, base_g, actual_g)
        "avg_steal_ratio": sum(x[3] for x in active_ratios) / max(1, len(active_ratios)),
    }


def simulate_alt_water_exploit(*, main_level: int = 25, alt_level: int = 1, hours: int = 4,
                               visit_interval_s: float = 120.0, seed: int = 20261203) -> dict:
    """4.5.3「小号刷经验」校验：小号种满最快熟作物（脆白萝卜 30s），大号每 2 分钟帮浇一遍。
    对比大号每小时额外帮浇经验 vs 大号正常 15 分钟种地每小时经验，校验占比 < 10%。
    """
    t0 = _dt.datetime(2026, 12, 3, 9, 0).timestamp()
    day_str = "2026-12-03"
    alt = FarmModel({"v": 2, "level": alt_level, "gold": 500_000, "last_ts": t0}, now=t0, rng=random.Random(seed))
    main_w = FarmModel({"v": 2, "level": main_level, "gold": 500_000, "last_ts": t0}, now=t0, rng=random.Random(seed + 1))
    main_farm = FarmModel({"v": 2, "level": main_level, "gold": 500_000, "last_ts": t0}, now=t0, rng=random.Random(seed + 2))

    fastest = min(CFG.BASE_CROPS, key=lambda c: c.grow_secs)
    total_s = int(hours * 3600)

    # 1) 小号种满最快熟作物，每次成熟立即重种；大号每 visit_interval_s 浇一遍
    xp0 = main_w.total_xp
    step = int(visit_interval_s)
    for sec in range(0, total_s, step):
        now = t0 + sec
        alt.harvest_all(now=now)
        for i in alt.unlocked_plot_indices():
            if alt.plots[i].empty:
                alt.plant(i, fastest.id, "normal", now=now)
        # 大号来帮浇（单块每茬同好友限 1 次，已成熟不可浇）
        for i in alt.unlocked_plot_indices():
            ok_r, _ = main_w.reserve_request("water", "alt", i, now=now)
            if not ok_r:
                continue
            resp = alt.handle_water_request("main", "大号", i, now=now)
            main_w.apply_water_response("alt", "小号", resp, now=now)
    water_xp_per_hr = (main_w.total_xp - xp0) / float(hours)

    # 2) 大号正常 15 分钟种地每小时经验（同等级、同时间段）
    fxp0 = main_farm.total_xp
    gap_s = 900.0
    for sec in range(0, total_s + 1, int(gap_s)):
        now = t0 + sec
        main_farm.harvest_all(now=now)
        main_farm.water_all(now=now)
        empty = [i for i in main_farm.unlocked_plot_indices() if main_farm.plots[i].empty]
        if empty:
            cid, sid, fk = _best_plan(main_farm, day_str, gap_s, overnight=False)
            for i in empty:
                ok, _, info = main_farm.plant(i, cid, sid, now=now)
                if ok and fk:
                    main_farm.fertilize_plot(i, fk, now=now)
    farm_xp_per_hr = (main_farm.total_xp - fxp0) / float(hours)
    ratio = water_xp_per_hr / max(1.0, farm_xp_per_hr)
    return {
        "fastest_crop": fastest.id,
        "alt_plots": alt.unlocked_plots(),
        "main_level": main_level,
        "water_xp_per_hr": round(water_xp_per_hr, 1),
        "farm_xp_per_hr": round(farm_xp_per_hr, 1),
        "ratio": ratio,
    }


def main() -> None:
    names = {
        "15m": "每15分钟看一眼",
        "30m": "每30分钟看一眼",
        "60m": "每60分钟看一眼",
        "clicker": "一直挂着狂点(3m)",
        "lunch_evening": "仅午休+下班过夜",
    }
    print("=== 🌱 萌宠小农场 2.0 · 5 画像经济模拟报告 ===")
    print(f"{'画像':<18} | {'满级天数':>8} | {'满级周数':>6} | {'30天净收入':>11} | {'30天总收入':>11} | {'30天总XP':>9} | {'化肥率':>6}")
    results: dict[str, dict] = {}
    for pk in ("15m", "30m", "60m", "clicker", "lunch_evening"):
        r = simulate_persona(pk)
        results[pk] = r
        ftot = max(1, sum(r["fert_uses"].values()))
        frate = (r["fert_uses"]["normal"] + r["fert_uses"]["super"]) / ftot * 100
        cd = f"{r['cap_day']}天" if r["cap_day"] else f"Lv.{r['end_level']}"
        cw = f"{r['cap_weeks']}w" if r["cap_weeks"] else "-"
        print(f"{names[pk]:<18} | {cd:>8} | {cw:>6} | {r['net_30d']:>11,} | {r['gold_30d']:>11,} | {r['xp_30d']:>9,} | {frate:5.1f}%")

    ratio_net = results["clicker"]["net_30d"] / max(1, results["15m"]["net_30d"])
    ratio_gold = results["clicker"]["gold_30d"] / max(1, results["15m"]["gold_30d"])
    ratio_xp = results["clicker"]["xp_30d"] / max(1, results["15m"]["xp_30d"])
    print(f"\n[反肝校验] 狂点党 / 15分钟党：净收入效率 = {ratio_net:.2f}×，总收入效率 = {ratio_gold:.2f}×，经验效率 = {ratio_xp:.2f}×（目标 <= 1.30×）")

    # 化肥自然分层校验
    c_mid = CFG.CROP_BY_ID["strawberry"]
    print("\n[化肥自然分层校验 - 以奶香草莓为例（每茬净 EV / 种子价）]")
    for s in CFG.SOILS:
        e0 = CFG.expected_profit_per_plot(c_mid.id, s.id) / c_mid.seed_price
        en = CFG.expected_profit_per_plot(c_mid.id, s.id, fert_kind="normal") / c_mid.seed_price
        es = CFG.expected_profit_per_plot(c_mid.id, s.id, fert_kind="super") / c_mid.seed_price
        print(f"  {s.name:<6}: 不施肥 {e0:+.2f}× | 普通肥 {en:+.2f}× | 高级肥 {es:+.2f}×")

    r15 = results["15m"]
    print("\n--- 主力画像「每15分钟看一眼」土地与档位分布 ---")
    tot_s = max(1, sum(r15["soil_uses"].values()))
    print("土地:", "  ".join(f"{CFG.SOIL_BY_ID[k].name} {v / tot_s * 100:.1f}%" for k, v in r15["soil_uses"].items()))
    tot_t = max(1, sum(r15["tier_uses"].values()))
    print("档位:", "  ".join(f"{CFG.TIER_BY_ID[k][1]} {v / tot_t * 100:.1f}%" for k, v in r15["tier_uses"].items() if v > 0))
    pc = r15["post_cap"]
    print(f"满级后4周: 毛收入 {pc['inflow']:,} | 种子+租金 {pc['rent_seed']:,} | 宠物商店 {pc['sinks']['pet_shop']:,} | "
          f"星辉礼盒 {pc['sinks']['prestige']:,} | 结余 {pc['end_gold']:,} (星辉+{pc['prestige']})")

    print("\n=== 🕵️ 办公室规模偷菜影响校验（5 人 / 10 人 · 连续 21 天）===")
    for sz in (5, 10):
        st = simulate_office_steal(sz, days=21)
        wt = st["worst_thief"]
        wv = st["worst_victim"]
        ok_t = "达标" if wt[3] <= 0.40 else "超标"
        ok_v = "达标" if wv[2] <= 0.20 else "超标"
        print(
            f"  [{sz:2d}人办公室] 积极偷菜者(日均{wt[4]/21:.1f}次): 偷菜收入 {wt[1]:,} vs 种地收入 {wt[2]:,} "
            f"({wt[3]*100:.1f}% · 目标<=40% [{ok_t}])"
        )
        print(
            f"              最常被偷玩家({wv[1]}, 共被偷{wv[3]}次): 实际 {wv[5]:,} vs 无偷基线 {wv[4]:,} "
            f"(降幅 {wv[2]*100:+.1f}% · 目标<=20% [{ok_v}])"
        )

    alt = simulate_alt_water_exploit()
    ok_alt = "达标" if alt["ratio"] < 0.10 else "超标"
    print(
        f"\n[小号刷经验校验] 小号({alt['alt_plots']}块{alt['fastest_crop']})每2分钟帮浇："
        f"大号(Lv.{alt['main_level']})额外 {alt['water_xp_per_hr']:.1f} XP/h vs 正常种地 {alt['farm_xp_per_hr']:.1f} XP/h "
        f"({alt['ratio']*100:.2f}% · 目标<10% [{ok_alt}])"
    )


if __name__ == "__main__":
    main()
