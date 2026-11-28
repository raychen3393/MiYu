r"""
《🥕 萌宠保卫战 3.0》独立无头平衡模拟器（不打包进 MiYu.exe）。
直接调用 miyu.td.td_sim.TDSim，用 6 套风格迥异的脚本化 AI 建造策略自动攻打：
  · 全部 3 张地图 × 3 档难度（10 波闯关）
  · 全部 3 张地图无尽模式（最高模拟至 40 波）
输出：通关率、剩余生命、单局 1× 耗时、各炮塔使用率与伤害占比、水豚产金、无尽平均波次，并自动检查平衡验收指标。

运行方式：
  D:\000MiYu000\.venv\Scripts\python.exe tools\td_balance_sim.py
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.td import td_config as CFG  # noqa: E402
from miyu.td.td_sim import TDSim  # noqa: E402


# 6 套不同风格的脚本化 AI 建造策略：(策略ID, 名称, 建造蓝图 [(tid, branch), ...])
STRATEGIES: list[dict] = [
    {
        "id": "rhythm_cat",
        "name": "节奏猫鼓流",
        "plan": [
            ("cat", "a"), ("bunny", "a"), ("owl", "b"), ("cat", "b"),
            ("penguin", "a"), ("cat", "a"), ("bunny", "b"), ("owl", "a"),
            ("shiba", "b"), ("cat", "b"),
        ],
    },
    {
        "id": "superconduct",
        "name": "超导冰雷流",
        "plan": [
            ("penguin", "a"), ("shiba", "a"), ("capy", "a"), ("owl", "a"),
            ("shiba", "b"), ("penguin", "b"), ("shiba", "a"), ("bunny", "b"),
            ("shiba", "b"), ("fox", "b"),
        ],
    },
    {
        "id": "scorch_caramel",
        "name": "灼烧焦糖流",
        "plan": [
            ("fox", "a"), ("capy", "b"), ("bear", "b"), ("bunny", "b"),
            ("fox", "b"), ("bear", "a"), ("owl", "a"), ("fox", "a"),
            ("capy", "a"), ("shiba", "b"),
        ],
    },
    {
        "id": "candied_ctrl",
        "name": "冰糖控场流",
        "plan": [
            ("penguin", "b"), ("bear", "a"), ("cat", "b"), ("shiba", "b"),
            ("bear", "b"), ("penguin", "a"), ("owl", "b"), ("cat", "a"),
            ("fox", "a"), ("shiba", "a"),
        ],
    },
    {
        "id": "owl_sniper",
        "name": "鹰眼天网流",
        "plan": [
            ("owl", "a"), ("cat", "b"), ("shiba", "b"), ("bunny", "b"),
            ("cat", "b"), ("owl", "b"), ("shiba", "a"), ("penguin", "a"),
            ("cat", "a"), ("fox", "b"),
        ],
    },
    {
        "id": "balanced_mix",
        "name": "全能混编流",
        "plan": [
            ("cat", "a"), ("capy", "b"), ("penguin", "a"), ("fox", "a"),
            ("bear", "b"), ("owl", "a"), ("shiba", "b"), ("bunny", "b"),
            ("fox", "b"), ("shiba", "a"),
        ],
    },
]


def _score_grass_tiles(sim: TDSim) -> list[tuple[int, int]]:
    """按路径覆盖密度对空地排序，优先选拐角与多段路径交汇处。"""
    path_centers = [CFG.tile_center(c, r) for c, r in sim.path_tiles]
    scored = []
    for r in range(CFG.ROWS):
        for c in range(CFG.COLS):
            if (c, r) in sim.path_tiles:
                continue
            x, y = CFG.tile_center(c, r)
            cov = sum(1 for px, py in path_centers if CFG.dist_sq(x, y, px, py) <= 135.0 * 135.0)
            scored.append((cov, -abs(c - 5.5), -abs(r - 3.0), (c, r)))
    scored.sort(reverse=True)
    return [t for _, _, _, t in scored]


def _score_path_tiles(sim: TDSim) -> list[tuple[int, int]]:
    """对路径格排序（跳过起点和终点），优先选靠近地图中前段拐角的格子给蜂蜜熊（自动兼容镜像日）。"""
    raw_wps = CFG.TD_MAPS[sim.map_idx]["waypoints"]
    wps = list(reversed(raw_wps)) if "mirror_day" in sim._mut_set else list(raw_wps)
    ordered: list[tuple[int, int]] = []
    seen = set()
    for i in range(len(wps) - 1):
        c0, r0 = wps[i]
        c1, r1 = wps[i + 1]
        dc = 0 if c0 == c1 else (1 if c1 > c0 else -1)
        dr = 0 if r0 == r1 else (1 if r1 > r0 else -1)
        c, r = c0, r0
        while True:
            if (c, r) not in seen and (c, r) != sim.spawn_tile and (c, r) != sim.home_tile:
                seen.add((c, r))
                ordered.append((c, r))
            if (c, r) == (c1, r1):
                break
            c += dc
            r += dr
    # 偏好路径 15%~30% 前中段（怪物刚入火力网就踩中粘蜜与焦糖爆炸）
    n = max(1, len(ordered))
    pos_map = {t: i for i, t in enumerate(ordered)}
    ordered.sort(key=lambda t: abs(pos_map[t] / n - 0.18))
    return ordered


def _pick_best_tile(sim: TDSim, tid: str, grass_order: list[tuple[int, int]], path_order: list[tuple[int, int]]) -> tuple[int, int] | None:
    place = CFG.TD_TOWER_BY_ID[tid].get("place", "grass")
    cands = [t for t in (path_order if place == "path" else grass_order) if sim.can_build_at(t, tid)]
    if not cands:
        return None
    # 优先选能立即激活新羁绊的格子
    best = None
    best_key = (-1, -1)
    for idx, t in enumerate(cands):
        syns = sim.preview_synergies(t, tid)
        # 鼓手兔额外偏好邻近已有炮塔多的位置
        adj_towers = sum(1 for t2 in sim.towers if max(abs(t[0] - t2[0]), abs(t[1] - t2[1])) <= 1) if tid == "bunny" else 0
        key = (len(syns) * 3 + adj_towers, -idx)
        if key > best_key:
            best_key = key
            best = t
    return best


CARD_PRIORITY = (
    "atk_all", "spd_all", "crit_all", "boss_slayer", "shield_breaker",
    "syn_super", "syn_rhythm", "syn_scorch", "syn_owl",
    "gold_kill", "discount_up", "gold_wave", "slow_deep", "stun_long",
    "rng_all", "ult_cd", "ult_dur", "capy_boost", "bear_master", "heart_heal",
)


def run_one(
    strategy: dict,
    map_idx: int,
    diff: str,
    *,
    endless: bool = False,
    seed_idx: int = 0,
    max_waves_endless: int = 40,
    mutators: list[str] | tuple[str, ...] = (),
    seed_override: str | None = None,
) -> dict:
    sim = TDSim(
        seed_str=seed_override or f"bal:{strategy['id']}:m{map_idx}:{diff}:s{seed_idx}",
        map_idx=map_idx, diff=diff, endless=endless, mutators=list(mutators or ()),
    )
    sim.collect_events = False
    grass_order = _score_grass_tiles(sim)
    path_order = _score_path_tiles(sim)
    # 若词条禁用了某炮塔，自动用未禁用的同职能炮塔替代
    fallback = [("owl", "b"), ("penguin", "a"), ("bunny", "b"), ("bear", "b"), ("capy", "b")]
    plan: list[tuple[str, str]] = []
    fb_i = 0
    for tid, br in strategy["plan"]:
        if sim.is_tower_banned(tid):
            while sim.is_tower_banned(fallback[fb_i % len(fallback)][0]):
                fb_i += 1
            plan.append(fallback[fb_i % len(fallback)])
            fb_i += 1
        else:
            plan.append((tid, br))
    plan_idx = 0
    tower_branch_goal: dict[tuple[int, int], str] = {}
    freeze_react: dict[tuple[int, int], int] = {}

    max_ticks = 30 * (1200 if endless else 720)
    while not sim.finished and sim.tick < max_ticks:
        if endless and sim.wave > max_waves_endless:
            break

        # 0) 无尽每 5 波自动从 3 张强化卡中按优先级选取最优卡
        if sim.pending_cards:
            pick = min(sim.pending_cards, key=lambda c: CARD_PRIORITY.index(c) if c in CARD_PRIORITY else 99)
            sim.pick_card(pick)

        # 1) 模拟人类 0.6s 反应后点击破冰
        for tile, tw in list(sim.towers.items()):
            if tw["frozen_t"] > 0.0:
                t0 = freeze_react.setdefault(tile, sim.tick)
                if sim.tick - t0 >= 18:
                    sim.unfreeze_tower(tile)
                    freeze_react.pop(tile, None)
            else:
                freeze_react.pop(tile, None)

        # 2) 每 15 tick（0.5s）执行一次建造/升级/补充/大招决策
        if sim.tick % 15 == 0:
            # 补充用完的蜂蜜熊
            for tile, tw in list(sim.towers.items()):
                if tw["id"] == "bear" and tw["charges"] <= 2:
                    sim.refill_at(tile)

            # 优先铺开前 4 座核心炮塔，随后穿插升级到 Lv.2 / Lv.3
            acted = True
            guard = 0
            while acted and guard < 4:
                acted = False
                guard += 1
                need_base = len(sim.towers) < 4 or (len(sim.towers) < len(plan) and all(t["lv"] >= 2 for t in sim.towers.values()))
                if need_base and plan_idx < len(plan):
                    tid, br = plan[plan_idx]
                    cost = sim.build_cost(tid)
                    if sim.gold >= cost:
                        tile = _pick_best_tile(sim, tid, grass_order, path_order)
                        if tile is not None and sim.build_at(tile, tid):
                            tower_branch_goal[tile] = br
                            plan_idx += 1
                            acted = True
                            continue
                # 升级现有低级塔（优先升级输出/辅助核心）
                upgradable = [
                    (tw["lv"], -tw["eid"], tile, tw)
                    for tile, tw in sim.towers.items()
                    if tw["lv"] < 3 and sim.gold >= sim.upgrade_cost(tw)
                ]
                if upgradable:
                    upgradable.sort()
                    _, _, tile, tw = upgradable[0]
                    br = tower_branch_goal.get(tile, "a")
                    if sim.upgrade_at(tile, br):
                        acted = True
                        continue
                # 若计划表未铺完且余钱充裕，继续铺计划外/下一顺位塔
                if plan_idx < len(plan):
                    tid, br = plan[plan_idx]
                    if sim.gold >= sim.build_cost(tid):
                        tile = _pick_best_tile(sim, tid, grass_order, path_order)
                        if tile is not None and sim.build_at(tile, tid):
                            tower_branch_goal[tile] = br
                            plan_idx += 1
                            acted = True
                            continue
                elif endless and sim.gold >= 260:
                    # 无尽后期补高输出炮塔填补空地
                    extra_tid, extra_br = plan[len(sim.towers) % len(plan)]
                    if extra_tid != "capy":
                        tile = _pick_best_tile(sim, extra_tid, grass_order, path_order)
                        if tile is not None and sim.build_at(tile, extra_tid):
                            tower_branch_goal[tile] = extra_br
                            acted = True

            # 有危险或 Boss 在场时智能开大招
            if sim.enemies:
                max_seg = len(sim.path_pts) - 1
                danger = any(e["seg"] >= max_seg - 2 for e in sim.enemies)
                has_boss = any(e["kind"] == "boss" for e in sim.enemies)
                if (danger or (has_boss and len(sim.enemies) >= 4)) and sim.freeze_cd <= 0.0:
                    sim.cast_freeze()
                if (has_boss or len(sim.enemies) >= 10 or danger) and sim.rage_cd <= 0.0:
                    sim.cast_rage()

            # 间隙集火附近障碍物赚经济（仅当无怪物在场）
            if not sim.enemies and sim.obstacles and sim.focus_id is None:
                cands_o = []
                for o in sim.obstacles.values():
                    if any(
                        tw["id"] not in ("bunny", "bear") and CFG.dist_sq(tw["x"], tw["y"], o["x"], o["y"]) <= (float(CFG.tower_stat(tw, "rng", 120.0)) ** 2)
                        for tw in sim.towers.values()
                    ):
                        cands_o.append(o)
                if cands_o:
                    cands_o.sort(key=lambda o: (0 if o["kind"] == "chest" else 1, o["hp"]))
                    sim.toggle_focus(cands_o[0]["eid"])

        sim.step_tick()

    return {
        "strategy": strategy["id"],
        "map": CFG.TD_MAPS[map_idx]["id"],
        "diff": diff,
        "victory": sim.victory,
        "wave": sim.wave if sim.victory else max(0, sim.wave - 1),
        "hearts": sim.hearts,
        "max_hearts": sim.max_hearts,
        "score": sim.compute_score(),
        "duration_s": round(sim.tick * sim.dt, 1),
        "damage_by_tower": dict(sim.damage_by_tower),
        "built_by_tower": dict(sim.built_by_tower),
        "capy_gold": sim.capy_gold_total,
        "synergies": sorted(sim.synergies_activated),
        "cards": len(sim.roguelike_cards),
        "monsters_seen": sorted(sim.monsters_seen),
    }


def main() -> None:
    print("=== 🥕 萌宠保卫战 3.0 无头平衡模拟报告 ===\n")

    normal_wins_by_strat: dict[str, int] = defaultdict(int)
    nm_wins_by_strat: dict[str, int] = defaultdict(int)
    normal_dmg: dict[str, float] = defaultdict(float)
    normal_built: dict[str, int] = defaultdict(int)
    towers_in_normal_wins: set[str] = set()
    durations_normal: list[float] = []

    print("--- 1. 闯关模式（6 套策略 × 3 张地图 × 3 档难度，每格 2 种子）---")
    header = f"{'策略':<12} | {'普通通关':>8} | {'普通均心':>8} | {'困难通关':>8} | {'噩梦通关':>8} | {'普通均时':>8} | {'普通均分':>8}"
    print(header)
    print("-" * len(header))

    diff_totals: dict[str, list[int]] = {d: [0, 0] for d in ("normal", "hard", "nightmare")}
    map_wins: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])

    for st in STRATEGIES:
        per_d: dict[str, list[dict]] = defaultdict(list)
        for diff in ("normal", "hard", "nightmare"):
            for m_i in range(len(CFG.TD_MAPS)):
                for s_i in range(2):
                    r = run_one(st, m_i, diff, endless=False, seed_idx=s_i)
                    per_d[diff].append(r)
                    diff_totals[diff][1] += 1
                    map_wins[(CFG.TD_MAPS[m_i]["id"], diff)][1] += 1
                    if r["victory"]:
                        diff_totals[diff][0] += 1
                        map_wins[(CFG.TD_MAPS[m_i]["id"], diff)][0] += 1
                        if diff == "normal":
                            normal_wins_by_strat[st["id"]] += 1
                            for tid, cnt in r["built_by_tower"].items():
                                if cnt > 0:
                                    towers_in_normal_wins.add(tid)
                        elif diff == "nightmare":
                            nm_wins_by_strat[st["id"]] += 1
                    if diff == "normal":
                        durations_normal.append(r["duration_s"])
                        for tid, dmg in r["damage_by_tower"].items():
                            normal_dmg[tid] += dmg
                        for tid, cnt in r["built_by_tower"].items():
                            normal_built[tid] += cnt

        def _rate(rs: list[dict]) -> str:
            w = sum(1 for x in rs if x["victory"])
            return f"{w}/{len(rs)} ({w/len(rs)*100:3.0f}%)"

        nr = per_d["normal"]
        avg_h = sum(x["hearts"] for x in nr) / len(nr)
        avg_t = sum(x["duration_s"] for x in nr) / len(nr)
        avg_s = sum(x["score"] for x in nr) / len(nr)
        print(f"{st['name']:<10} | {_rate(nr):>10} | {avg_h:6.1f}/10 | {_rate(per_d['hard']):>10} | {_rate(per_d['nightmare']):>10} | {avg_t:6.1f}s | {avg_s:8.0f}")

    print("\n--- 2. 分地图 × 分难度通关率 ---")
    for mp in CFG.TD_MAPS:
        mid = mp["id"]
        parts = []
        for diff in ("normal", "hard", "nightmare"):
            w, tot = map_wins[(mid, diff)]
            parts.append(f"{diff}={w}/{tot}({w/tot*100:.0f}%)")
        print(f"  {mp['name']:<10}: " + "  |  ".join(parts))

    print("\n--- 3. 普通难度各炮塔使用率与伤害占比 ---")
    tot_dmg = max(1.0, sum(normal_dmg.values()))
    tot_built = max(1, sum(normal_built.values()))
    max_share = 0.0
    for t in CFG.TD_TOWERS:
        tid = t["id"]
        share = normal_dmg[tid] / tot_dmg * 100.0
        b_share = normal_built[tid] / tot_built * 100.0
        max_share = max(max_share, share)
        in_win = "✓" if tid in towers_in_normal_wins else "✗"
        print(f"  {t['ico']} {t['name']:<6} | 建造占比 {b_share:5.1f}% ({normal_built[tid]:3d}座) | 伤害占比 {share:5.1f}% | 通关阵容出现: {in_win}")

    print("\n--- 4. 无尽模式平均到达波次（普通难度 × 3 张地图，含每5波强化卡 + W30+组合精英）---")
    endless_waves = []
    seen_combo_elites = set()
    for st in STRATEGIES:
        res_list = [run_one(st, m_i, "normal", endless=True, seed_idx=0) for m_i in range(len(CFG.TD_MAPS))]
        ws = [r["wave"] for r in res_list]
        for r in res_list:
            for mk in r["monsters_seen"]:
                if mk in ("shield_ghost", "frost_turtle"):
                    seen_combo_elites.add(mk)
        endless_waves.extend(ws)
        print(f"  {st['name']:<10}: 3图波次 {ws} -> 均 {sum(ws)/len(ws):.1f} 波")
    print(f"  总体无尽均波次: {sum(endless_waves)/len(endless_waves):.1f} 波 · W30+组合精英遭遇: {sorted(seen_combo_elites)}")

    print("\n--- 5. 每日/每周词条挑战模拟（10个连续日期 + 4个ISO周）---")
    daily_wins = 0
    daily_days = [f"2026-11-{d:02d}" for d in range(18, 28)]
    for dk in daily_days:
        ch = CFG.daily_td_challenge(dk)
        best_r = max((run_one(st, ch["map_idx"], ch["diff"], mutators=ch["mutators"], seed_override=ch["seed"]) for st in STRATEGIES[:3]),
                     key=lambda x: (1 if x["victory"] else 0, x["score"]))
        if best_r["victory"]:
            daily_wins += 1
    weekly_wins = 0
    for wk in ("2026-W45", "2026-W46", "2026-W47", "2026-W48"):
        ch = CFG.weekly_td_challenge(wk)
        best_r = max((run_one(st, ch["map_idx"], ch["diff"], mutators=ch["mutators"], seed_override=ch["seed"]) for st in STRATEGIES[:3]),
                     key=lambda x: (1 if x["victory"] else 0, x["score"]))
        if best_r["victory"]:
            weekly_wins += 1
    print(f"  每日挑战(10天, 2词条): {daily_wins}/10 天至少1套常规阵容可通关")
    print(f"  每周周赛(4周, 3词条困难): {weekly_wins}/4 周至少1套常规阵容可通关")

    print("\n--- 6. 平衡验收指标核查 ---")
    nm_strats_ok = [k for k, v in nm_wins_by_strat.items() if v >= 1]
    nm_all_maps_ok = [k for k, v in nm_wins_by_strat.items() if v >= 4]
    avg_dur = sum(durations_normal) / max(1, len(durations_normal))
    print(f"  [1] 全部 8 种炮塔均出现在可通关阵容 : {len(towers_in_normal_wins)}/{len(CFG.TD_TOWERS)} {'PASS' if len(towers_in_normal_wins) == len(CFG.TD_TOWERS) else 'NEED_TUNE'}")
    print(f"  [2] 单一炮塔最高伤害占比 ≤ 40%      : {max_share:.1f}% {'PASS' if max_share <= 40.0 else 'NEED_TUNE'}")
    print(f"  [3] 噩梦难度 ≥ 2 套不同阵容通关     : {len(nm_strats_ok)} 套 ({nm_strats_ok}) {'PASS' if len(nm_strats_ok) >= 2 else 'NEED_TUNE'}")
    print(f"  [4] 10 波闯关 1× 均时               : {avg_dur:.1f}s ({avg_dur/60:.2f} 分钟)")
    print(f"  [5] 噩梦多图稳定通关阵容数(≥4/6)    : {len(nm_all_maps_ok)} 套 ({nm_all_maps_ok})")
    print(f"  [6] 无尽强化卡可稳定推进至 W30+     : 均 {sum(endless_waves)/len(endless_waves):.1f} 波, 遭遇组合精英={sorted(seen_combo_elites)}")


if __name__ == "__main__":
    main()
