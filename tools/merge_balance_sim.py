r"""
《🍉 合成大萌宠 3.0》独立无头模拟与 Fever 覆盖率校准脚本（不打包进 MiYu.exe）。
使用 4 套脚本化策略（随机落点 / 贪心贴近同阶 / 角落堆叠 / 优先用道具）对比：
  · 2.0 规则（legacy_v2=True）vs 3.0 能量槽+冷却规则的 Fever 覆盖率（目标 12%~18%）
  · 4 种容器（经典方缸 / 宽口花盆 / 沙漏窄颈 / 摇摆小船）的均分与单局时长
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.merge import merge_config as CFG  # noqa: E402
from miyu.merge.merge_sim import MergeSim  # noqa: E402


def _pick_x(sim: MergeSim, strategy: str, step_i: int) -> float:
    r = CFG.MERGE_TIERS[2 if sim.cur_rainbow else sim.cur_tier][3]
    lo = sim.clamp_drop_x(0.0, r)
    hi = sim.clamp_drop_x(sim.W, r)
    if strategy == "random":
        return lo + ((step_i * 73 + sim.tick * 19) % 1000) / 1000.0 * (hi - lo)
    if strategy == "corner":
        return lo + (sim.cur_tier / 6.0) * (hi - lo) * 0.55
    # greedy / items：寻找同阶球上方落点
    same = [b for b in sim.balls if b.tier == sim.cur_tier and not b.frozen]
    if same:
        best = min(same, key=lambda b: b.y)
        return sim.clamp_drop_x(best.x, r)
    near = [b for b in sim.balls if abs(b.tier - sim.cur_tier) == 1 and not b.frozen]
    if near:
        best = min(near, key=lambda b: b.y)
        return sim.clamp_drop_x(best.x, r)
    return lo + ((step_i * 97) % 100) / 100.0 * (hi - lo)


def run_one(strategy: str, *, container: str = "classic", diff: str = "normal", legacy_v2: bool = False, seed_i: int = 0) -> dict:
    sim = MergeSim(f"mgbal:{strategy}:{container}:{diff}:{seed_i}", diff=diff, container=container, legacy_v2=legacy_v2)
    sim.collect_events = False
    drops = 0
    max_ticks = 60 * 320
    while not sim.finished and sim.tick < max_ticks:
        if sim.tick % 48 == 0:
            if strategy == "items":
                if sim.rainbow_ready > 0 and not sim.cur_rainbow:
                    sim.arm_rainbow()
                elif sim.swap_left > 0 and drops in (12, 24):
                    sim.use_swap()
                elif sim.shake_left > 0 and sim._danger_ticks > 30:
                    sim.use_shake(1)
                elif sim.hammer_left > 0 and sim._danger_ticks > 40 and sim.balls:
                    top_b = min(sim.balls, key=lambda b: b.y)
                    sim.use_hammer_ball(top_b.ball_id)
            x = _pick_x(sim, strategy, drops)
            if sim.drop_at(x):
                drops += 1
        sim.step_tick()
    fever_cov = (sim.fever_ticks_total / max(1, sim.tick)) * 100.0
    return {
        "score": sim.score, "max_tier": sim.max_tier, "drops": drops,
        "dur_s": round(sim.tick * sim.dt, 1), "fever_cov": round(fever_cov, 2),
    }


def main() -> None:
    print("=== 🍉 合成大萌宠 3.0 物理与 Fever 覆盖率模拟报告 ===\n")
    for label_m, lv2 in (("2.0 旧规则 (legacy_v2)", True), ("3.0 能量槽+冷却规则", False)):
        covs, scores, durs = [], [], []
        for st in ("random", "greedy", "corner", "items"):
            for si in range(3):
                r = run_one(st, container="classic", diff="normal", legacy_v2=lv2, seed_i=si)
                covs.append(r["fever_cov"])
                scores.append(r["score"])
                durs.append(r["dur_s"])
        print(f"  {label_m:<22} | Fever覆盖率均 {sum(covs)/len(covs):5.2f}% | 均分 {sum(scores)/len(scores):6.0f} | 均时 {sum(durs)/len(durs):5.1f}s")

    print("\n--- 4 种容器对比 (3.0 greedy 策略 × 3 种子) ---")
    for c in CFG.MERGE_CONTAINERS:
        rs = [run_one("greedy", container=c["id"], diff="normal", seed_i=i) for i in range(3)]
        print(f"  {c['ico']} {c['name']:<6} | 均分 {sum(x['score'] for x in rs)/3:6.0f} | 最高阶 Lv.{max(x['max_tier'] for x in rs)+1} | 均Fever {sum(x['fever_cov'] for x in rs)/3:5.2f}% | 均时 {sum(x['dur_s'] for x in rs)/3:5.1f}s")


if __name__ == "__main__":
    main()
