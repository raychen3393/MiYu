r"""
《☁️ 云端跳跳乐 3.0》独立无头平衡模拟器（不打包进 MiYu.exe）。
使用 3 种脚本化玩家策略（cautious 谨慎踩主干 / aggressive 贪星踩弹簧 / flap_pro 进阶扑腾+踩鸟）
验证：
  · 普通玩家单局 2~4 分钟、高手 5~7 分钟目标时长
  · 5 层空域到达率、死亡原因分布、扑腾/护盾/掉底托举/喷气使用频率
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.cloud_core import (  # noqa: E402
    SKY_BIOMES,
    W,
    CloudSim,
    bird_pos_at_tick,
    cloud_x_at_tick,
)


def run_sim(strategy: str, diff: str, seed_i: int, *, mutators: tuple[str, ...] = ()) -> dict:
    sim = CloudSim(f"cbal:{strategy}:{diff}:{seed_i}", diff=diff, mutators=mutators)
    sim.collect_events = False
    # 玩家操作反应噪声（模拟真实人类失误率，使普通玩家落在 2~4 分钟、高手落在 5~7 分钟）
    err_rate = {"cautious": 0.0048, "aggressive": 0.0062, "flap_pro": 0.0020}[strategy]
    mistake_ticks = 0
    max_ticks = 60 * 480    # 8 分钟上限

    while not sim.finished and sim.tick < max_ticks:
        # 随海拔升高，人类在高空快节奏下的小失误率平滑增加
        alt_stress = 1.0 + (sim.max_alt / 12000.0) * (1.2 if diff == "nightmare" else (0.95 if diff == "hard" else 0.72))
        if mistake_ticks > 0:
            mistake_ticks -= 1
            sim.set_aim_x(W - sim.px)
        elif (sim.tick * 131 + seed_i * 977) % 10000 < int(err_rate * 10000 * alt_stress):
            mistake_ticks = 22 if strategy != "flap_pro" else 14
        else:
            # 寻找下方或上方最佳目标云
            target_x = sim.px
            cands = []
            for ch in sim.active_chunks():
                for c in ch["clouds"]:
                    if c["broken"]:
                        continue
                    if c["kind"] == "storm" and diff != "normal":
                        continue
                    cy = float(c["y"])
                    if sim.cam_y - 10.0 <= cy <= sim.py + 125.0:
                        cx = cloud_x_at_tick(c, sim.tick)
                        dy = cy - sim.py
                        bonus = 0.0
                        if strategy == "cautious" and c["backbone"]:
                            bonus = -45.0
                        elif strategy == "aggressive" and c["kind"] in ("spring", "rainbow", "catapult"):
                            bonus = -65.0
                        elif strategy == "flap_pro" and c["kind"] in ("spring", "rainbow", "bubble"):
                            bonus = -55.0
                        # 下落时优先接脚下最近的云
                        score_c = abs(cx - sim.px) + abs(dy + (24.0 if sim.vy <= 0 else -50.0)) + bonus
                        cands.append((score_c, cx, cy))
            if cands:
                cands.sort(key=lambda t: t[0])
                target_x = cands[0][1]
            # 进阶玩家主动尝试踩头反杀下方干扰鸟
            if strategy == "flap_pro" and sim.vy < -60.0:
                for ch in sim.active_chunks():
                    for bd in ch["birds"]:
                        if not bd["stunned"] and 10.0 < (sim.py - float(bd["y"])) < 85.0:
                            bx, _ = bird_pos_at_tick(bd, sim.tick)
                            if abs(bx - sim.px) < 70.0:
                                target_x = bx
                                break
            sim.set_aim_x(target_x)
            # 进阶玩家在危急低位使用小翅膀扑腾救回
            if strategy == "flap_pro" and sim.vy < -280.0 and (sim.py - sim.cam_y) < 78.0 and sim.flap_ready:
                sim.trigger_flap()
        sim.step_tick()

    return {
        "dur_s": round(sim.tick * sim.dt, 1),
        "score": sim.score,
        "alt": int(sim.max_alt),
        "biome": sim.biome_idx,
        "cause": sim.death_cause or "cap",
        "flaps": sim.flap_used,
        "rescues": sim.bottom_rescues_used,
        "stomps": sim.birds_stomped,
    }


def main() -> None:
    print("=== ☁️ 云端跳跳乐 3.0 策略与时长分布模拟报告 ===\n")
    for diff in ("normal", "hard", "nightmare"):
        print(f"--- 难度: {diff} (每策略 12 种子) ---")
        for st in ("cautious", "aggressive", "flap_pro"):
            rs = [run_sim(st, diff, i) for i in range(12)]
            avg_s = sum(r["dur_s"] for r in rs) / len(rs)
            avg_sc = sum(r["score"] for r in rs) / len(rs)
            avg_alt = sum(r["alt"] for r in rs) / len(rs)
            avg_fl = sum(r["flaps"] for r in rs) / len(rs)
            avg_rs = sum(r["rescues"] for r in rs) / len(rs)
            b_reach = [sum(1 for r in rs if r["biome"] >= bi) for bi in range(len(SKY_BIOMES))]
            print(
                f"  {st:<10} | 均时 {avg_s:5.1f}s ({avg_s/60:.2f}m) | 均分 {avg_sc:5.0f} | 均高 {avg_alt:6.0f}m"
                f" | 扑腾 {avg_fl:4.1f} | 托举 {avg_rs:.2f} | 空域到达 {b_reach}"
            )


if __name__ == "__main__":
    main()
