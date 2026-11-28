r"""
《🌻 萌宠大战捣蛋怪 3.0》独立无头平衡模拟器（不打包进 MiYu.exe）。
使用 5 套脚本化 AI 策略测试：
  · 3 个场景（白天/夜晚/浓雾）× 3 档难度（普通/困难/噩梦）
  · 传送带关 + 每日/每周词条 + 无尽模式（含强化卡与场景轮换）
输出通关率、漏怪数、推车消耗、各单位使用率与伤害占比、无尽均波次。
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.pvz import pvz_config as CFG  # noqa: E402
from miyu.pvz.pvz_sim import PvZSim  # noqa: E402

STRATEGIES: list[dict] = [
    {"id": "classic_shiba", "name": "双发控场流", "deck": ["sun", "pea", "shiba", "ice", "nut", "giraffe", "owl", "chili"]},
    {"id": "melon_lob",     "name": "抛射破盾流", "deck": ["sun", "melon", "ice", "giraffe", "mine", "owl", "magnet", "bomb"]},
    {"id": "tri_spread",    "name": "三胞清场流", "deck": ["sun", "pea", "shiba", "tri", "nut", "owl", "mine", "chili"]},
    {"id": "night_shroom",  "name": "暗夜蘑菇流", "deck": ["shroom", "pea", "shiba", "melon", "mine", "owl", "giraffe", "chili"]},
    {"id": "fog_counter",   "name": "浓雾克制流", "deck": ["shroom", "owl", "melon", "magnet", "mine", "giraffe", "tri", "bomb"]},
]


def run_one(
    strat: dict,
    scene: str,
    diff: str,
    *,
    endless: bool = False,
    special_mode: str = "",
    mutators: tuple[str, ...] | list[str] = (),
    seed_str: str | None = None,
    max_waves_endless: int = 24,
) -> dict:
    sim = PvZSim(
        seed_str=seed_str or f"pvzbal:{strat['id']}:{scene}:{diff}:{special_mode}",
        diff=diff, scene=scene, endless=endless, special_mode=special_mode,
        deck=list(strat["deck"]), mutators=list(mutators or ()),
    )
    sim.collect_events = False
    econ_id = "shroom" if ("shroom" in sim.deck and not CFG.PVZ_SCENE_BY_ID[scene]["sky_sun"]) else ("sun" if "sun" in sim.deck else ("shroom" if "shroom" in sim.deck else ""))
    max_ticks = 30 * (960 if endless else 640)

    while not sim.finished and sim.tick < max_ticks:
        if endless and sim.wave > max_waves_endless:
            break
        if sim.pending_cards:
            sim.pick_card(sim.pending_cards[0])

        # 自动收取掉落阳光
        if sim.tick % 8 == 0:
            for s in list(sim.suns):
                if not s["fly"]:
                    sim.collect_sun(s["eid"])

        # 每 12 tick (0.4s) 执行布阵决策
        if sim.tick % 12 == 0:
            if sim.special_mode == "conveyor":
                if sim.conveyor_queue:
                    pid = sim.conveyor_queue[0]
                    lane_counts = [sum(1 for z in sim.zombies if z["lane"] == r) for r in range(CFG.LANES)]
                    lane = max(range(CFG.LANES), key=lambda r: (lane_counts[r], -sum(1 for (c, rr) in sim.plants if rr == r)))
                    cols_try = [5, 4, 3, 2, 1, 0] if pid in ("nut", "giraffe", "mine", "bomb", "chili") else [1, 2, 0, 3, 4]
                    for c in cols_try:
                        if sim.can_plant_at(c, lane, pid):
                            sim.plant_at(c, lane, pid)
                            break
            else:
                # 计算各路火力与威胁
                lane_info = []
                for r in range(CFG.LANES):
                    zs = [z for z in sim.zombies if z["lane"] == r and z["hp"] > 0]
                    min_x = min((z["x"] for z in zs), default=9999.0)
                    atk_n = sum(1 for pl in sim.plants.values() if pl["lane"] == r and pl["id"] in ("pea", "shiba", "ice", "melon", "tri", "owl"))
                    has_air = any(z.get("flying") for z in zs)
                    has_shield = any(z["kind"] == "shield_door" for z in zs)
                    has_dig = any(z["kind"] == "digger" for z in zs)
                    has_jump = any(z["kind"] in ("vaulter", "kangaroo") for z in zs)
                    lane_info.append((len(zs) > 0 and atk_n == 0, len(zs) > 0, -min_x, -atk_n, r, has_air, has_shield, has_dig, has_jump, atk_n))
                lane_info.sort(reverse=True)

                # 1) 若某路有怪逼近且无火力，优先防守；否则稳步铺满 5~6 棵产阳经济
                urgent_undefended = lane_info[0][0] and (-lane_info[0][2] < CFG.MOWER_W + CFG.CELL_W * 7.2)
                econ_cnt = sum(1 for pl in sim.plants.values() if pl["id"] in ("sun", "shroom"))
                econ_goal = 7 if econ_id == "shroom" else 6
                if (not urgent_undefended) and econ_id and econ_cnt < econ_goal and sim.sun >= sim.plant_cost(econ_id) and sim.card_cds[econ_id] <= 0:
                    for cc in (0, 1):
                        placed_e = False
                        for r in range(CFG.LANES):
                            if sim.can_plant_at(cc, r, econ_id) and sim.plant_at(cc, r, econ_id):
                                placed_e = True
                                break
                        if placed_e:
                            break

                # 2) 按威胁路线补火力 / 升级双发 / 克制单位
                for undef, active, neg_x, _na, r, has_air, has_shield, has_dig, has_jump, atk_n in lane_info:
                    if not active and econ_cnt < 4:
                        continue
                    # 危机应急辣椒或樱桃
                    if active and -neg_x < CFG.MOWER_W + CFG.CELL_W * 2.5:
                        if sim.free_chili_left > 0 and sim.use_free_chili(2, r):
                            break
                        if "chili" in sim.deck and sim.sun >= sim.plant_cost("chili") and sim.card_cds["chili"] <= 0:
                            for cc in (4, 3, 2, 5):
                                if sim.can_plant_at(cc, r, "chili") and sim.plant_at(cc, r, "chili"):
                                    break
                        elif "bomb" in sim.deck and sim.sun >= sim.plant_cost("bomb") and sim.card_cds["bomb"] <= 0:
                            for cc in (3, 2, 4):
                                if sim.can_plant_at(cc, r, "bomb") and sim.plant_at(cc, r, "bomb"):
                                    break
                    # 优先把已有豌豆小猫进化为双发柴犬
                    if "shiba" in sim.deck and sim.sun >= sim.plant_cost("shiba") and sim.card_cds["shiba"] <= 0:
                        upgraded = False
                        for cc in (1, 2, 3, 4):
                            if sim.can_plant_at(cc, r, "shiba") and sim.plant_at(cc, r, "shiba"):
                                upgraded = True
                                break
                        if upgraded:
                            break

                    want = []
                    if (has_air or scene == "fog") and "owl" in sim.deck:
                        want.append(("owl", [3, 4, 2]))
                    if has_dig and "mine" in sim.deck:
                        want.append(("mine", [1, 2, 0]))
                    if has_shield and "melon" in sim.deck:
                        want.append(("melon", [2, 3, 1]))
                    if has_jump and "giraffe" in sim.deck:
                        want.append(("giraffe", [5, 4]))
                    for pid in ("pea", "melon", "tri", "ice", "owl", "magnet", "giraffe", "nut", "mine"):
                        if pid in sim.deck:
                            cols_c = [5, 4] if pid in ("nut", "giraffe") else ([4, 3] if pid == "magnet" else ([2, 3, 1, 4] if pid != "mine" else [1, 2, 3]))
                            want.append((pid, cols_c))
                    placed = False
                    for pid, cols_c in want:
                        if sim.sun < sim.plant_cost(pid) or sim.card_cds[pid] > 0:
                            continue
                        if pid in ("nut", "giraffe") and any(pl["lane"] == r and pl["id"] in ("nut", "giraffe") for pl in sim.plants.values()):
                            continue
                        if pid == "owl" and any(pl["lane"] == r and pl["id"] == "owl" for pl in sim.plants.values()):
                            continue
                        if pid == "magnet" and sum(1 for pl in sim.plants.values() if pl["id"] == "magnet") >= 2:
                            continue
                        if pid == "mine" and any(pl["lane"] == r and pl["id"] == "mine" for pl in sim.plants.values()):
                            continue
                        for cc in cols_c:
                            if sim.can_plant_at(cc, r, pid) and sim.plant_at(cc, r, pid):
                                placed = True
                                break
                        if placed:
                            break
                    if placed:
                        break

        sim.step_tick()

    return {
        "strategy": strat["id"], "scene": scene, "diff": diff,
        "victory": sim.victory, "wave": sim.wave if sim.victory else max(0, sim.wave - 1),
        "mowers_used": sim.mowers_used, "leaks": sim.leaks, "score": sim.compute_score(),
        "duration_s": round(sim.tick * sim.dt, 1),
        "dmg": dict(sim.damage_by_plant), "built": dict(sim.planted_by_id),
    }


def main() -> None:
    print("=== 🌻 萌宠大战捣蛋怪 3.0 无头平衡模拟报告 ===\n")
    nm_wins: dict[str, int] = defaultdict(int)
    tot_dmg: dict[str, float] = defaultdict(float)
    tot_built: dict[str, int] = defaultdict(int)
    durs: list[float] = []

    print("--- 1. 场景 × 难度通关率（5 套策略 × 3 场景 × 3 难度）---")
    for st in STRATEGIES:
        res_d = {d: [run_one(st, sc["id"], d) for sc in CFG.PVZ_SCENES] for d in ("normal", "hard", "nightmare")}
        for r in res_d["normal"]:
            durs.append(r["duration_s"])
            for k, v in r["dmg"].items():
                tot_dmg[k] += v
            for k, v in r["built"].items():
                tot_built[k] += v
        for r in res_d["nightmare"]:
            if r["victory"]:
                nm_wins[st["id"]] += 1

        def _fmt(rs):
            w = sum(1 for x in rs if x["victory"])
            mw = sum(x["mowers_used"] for x in rs) / len(rs)
            return f"{w}/{len(rs)} (推车{mw:.1f})"

        print(f"  {st['name']:<8} | 普通:{_fmt(res_d['normal']):<14} | 困难:{_fmt(res_d['hard']):<14} | 噩梦:{_fmt(res_d['nightmare']):<14}")

    print(f"\n  普通难度 1× 均时: {sum(durs)/max(1, len(durs)):.1f}s ({sum(durs)/max(1, len(durs))/60:.2f} 分钟)")
    print(f"  噩梦可通关策略数: {sum(1 for v in nm_wins.values() if v >= 1)}/5 ({dict(nm_wins)})")

    print("\n--- 2. 特殊关 & 每日/每周 & 无尽 ---")
    conv_r = run_one(STRATEGIES[0], "day", "normal", special_mode="conveyor")
    print(f"  传送带关: victory={conv_r['victory']} wave={conv_r['wave']} score={conv_r['score']}")
    end_ws = [run_one(st, "day", "normal", endless=True)["wave"] for st in STRATEGIES[:3]]
    print(f"  无尽模式(3策略): waves={end_ws} -> 均 {sum(end_ws)/len(end_ws):.1f} 波")
    d_ok = sum(1 for d in range(22, 28) if any(run_one(st, CFG.daily_pvz_challenge(f"2026-11-{d:02d}")["scene"], "normal",
               mutators=CFG.daily_pvz_challenge(f"2026-11-{d:02d}")["mutators"],
               seed_str=CFG.daily_pvz_challenge(f"2026-11-{d:02d}")["seed"])["victory"] for st in (STRATEGIES[0], STRATEGIES[4])))
    print(f"  每日挑战(6天): {d_ok}/6 天常规阵容可通关")

    print("\n--- 3. 普通难度各单位伤害与建造占比 ---")
    sd = max(1.0, sum(tot_dmg.values()))
    for pl in CFG.PVZ_PLANTS:
        pid = pl["id"]
        print(f"  {pl['ico']} {pl['name']:<7}: 建造 {tot_built[pid]:3d} | 伤害占比 {tot_dmg[pid]/sd*100:5.1f}%")


if __name__ == "__main__":
    main()
