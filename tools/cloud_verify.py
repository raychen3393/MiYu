r"""
《☁️ 云端跳跳乐 3.0》硬验收千种子防死局可达性校验器（不打包进 MiYu.exe）。
直接导入 miyu.cloud_core 的真实物理参数（GRAVITY、JUMP_VY、MOVE_VX、W、CHUNK_H、generate_chunk），
在完全不使用扑腾、喷气背包、护盾的纯裸跳前提下，扫描 >= 1,000 个随机种子 × 3 档难度 × 0~30,000px，
验证每个区块内部与跨区块锚点衔接全部可达（0 死局），并输出安全裕度、最大间距占比与道具密度统计。
"""
from __future__ import annotations

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.cloud_core import (  # noqa: E402
    CHUNK_H,
    CLOUD_MUTATORS,
    DISCRETE_BARE_JUMP_H,
    FIXED_DT,
    GRAVITY,
    JUMP_VY,
    MOVE_VX,
    W,
    generate_chunk,
)


def discrete_bare_jump_reach(dy: float, *, no_wrap: bool = False, wind_vx: float = 0.0) -> tuple[bool, float, float]:
    """用与 CloudSim 完全相同的 60Hz 离散欧拉步进计算纯裸跳垂直可达性与水平最大直距。"""
    # 从下云表面 y0 = +4.0 起跳，vy0 = -JUMP_VY = +490.0，判断下落阶段能否到达目标云面 dy
    y = 4.0
    vy = -JUMP_VY
    apex = y
    land_tick = -1
    for t in range(1, 120):
        prev_y = y
        vy -= GRAVITY * FIXED_DT
        y += vy * FIXED_DT
        if y > apex:
            apex = y
        if vy <= 0.0 and prev_y >= dy - 10.0 and y <= dy + 8.0:
            land_tick = t
            break
    if land_tick < 0:
        return False, apex - dy, 0.0
    eff_vx = max(50.0, MOVE_VX - abs(wind_vx))
    max_dx = eff_vx * (land_tick * FIXED_DT)
    return True, apex - dy, max_dx


def verify_seed_diff(seed: str, diff: str, max_alt: float = 30000.0, mutators: tuple[str, ...] = ()) -> dict:
    n_chunks = int(math.ceil(max_alt / CHUNK_H))
    no_wrap = "no_wrap" in mutators
    wind = 78.0 if "crosswind" in mutators else 0.0

    dead_ends = 0
    min_margin = 999.0
    max_gap_ratio = 0.0
    items_by_band = [0, 0, 0, 0, 0]   # 5 个空域段道具计数
    chunks_by_band = [0, 0, 0, 0, 0]

    prev_top_cloud = None
    for ck in range(n_chunks):
        ch = generate_chunk(seed, diff, ck, mutators)
        # 仅保留安全主干云（静态、不碎、非危险）
        bb = sorted(
            [c for c in ch["clouds"] if c["backbone"] and c["kind"] == "normal" and not c["broken"] and c["vx"] == 0.0],
            key=lambda c: float(c["y"]),
        )
        if not bb:
            dead_ends += 1
            continue

        # 按空域段统计道具密度
        mid_alt = (ck + 0.5) * CHUNK_H
        bi = 0 if mid_alt < 3000 else (1 if mid_alt < 7500 else (2 if mid_alt < 13500 else (3 if mid_alt < 21000 else 4)))
        items_by_band[bi] += len(ch["items"])
        chunks_by_band[bi] += 1

        chain = ([prev_top_cloud] if prev_top_cloud is not None else []) + bb
        for i in range(len(chain) - 1):
            c0, c1 = chain[i], chain[i + 1]
            dy = float(c1["y"]) - float(c0["y"])
            if dy <= 0.0:
                continue
            dx_direct = abs(float(c1["x"]) - float(c0["x"]))
            dx_need = dx_direct if no_wrap else min(dx_direct, W - dx_direct)
            # 有效水平容错包含云宽半幅 + 脚底判定 14px
            dx_gap = max(0.0, dx_need - (float(c1["w"]) * 0.5 + 14.0))
            ok_y, margin_y, max_dx = discrete_bare_jump_reach(dy, no_wrap=no_wrap, wind_vx=wind)
            ratio = dy / DISCRETE_BARE_JUMP_H
            if ratio > max_gap_ratio:
                max_gap_ratio = ratio
            if margin_y < min_margin:
                min_margin = margin_y
            if not ok_y or dx_gap > max_dx:
                dead_ends += 1
        prev_top_cloud = bb[-1]

    return {
        "dead_ends": dead_ends,
        "min_margin": min_margin,
        "max_gap_ratio": max_gap_ratio,
        "items_by_band": items_by_band,
        "chunks_by_band": chunks_by_band,
    }


def main() -> None:
    n_seeds = 1000
    print(f"=== ☁️ 云端跳跳乐 3.0 千种子防死局可达性校验报告 ({n_seeds} 种子 × 3 难度 × 0~30,000px) ===\n")
    total_dead = 0
    for diff in ("normal", "hard", "nightmare"):
        d_dead = 0
        margins = []
        max_ratio = 0.0
        tot_items = [0] * 5
        tot_chunks = [0] * 5
        for si in range(n_seeds):
            res = verify_seed_diff(f"verify-seed-{si:04d}", diff, max_alt=30000.0)
            d_dead += res["dead_ends"]
            margins.append(res["min_margin"])
            if res["max_gap_ratio"] > max_ratio:
                max_ratio = res["max_gap_ratio"]
            for bi in range(5):
                tot_items[bi] += res["items_by_band"][bi]
                tot_chunks[bi] += res["chunks_by_band"][bi]
        total_dead += d_dead
        avg_m = sum(margins) / max(1, len(margins))
        dens = [tot_items[i] / max(1, tot_chunks[i]) for i in range(5)]
        print(
            f"  [{diff:<9}] 死局={d_dead} | 平均最小安全裕度={avg_m:5.2f}px | 最高间距占比={max_ratio * 100:5.2f}% (上限<=88%)\n"
            f"              5空域道具密度(个/600px区块): "
            f"蓝天 {dens[0]:.2f} → 晚霞 {dens[1]:.2f} → 极光 {dens[2]:.2f} → 银河 {dens[3]:.2f} → 星云 {dens[4]:.2f}"
        )

    print("\n--- 12 条每日/每周词条单项可达性抽验 (各 30 种子 × hard × 0~18,000px) ---")
    mut_dead = 0
    for m in CLOUD_MUTATORS:
        md = sum(verify_seed_diff(f"mut-{m.id}-{i}", "hard", max_alt=18000.0, mutators=(m.id,))["dead_ends"] for i in range(30))
        mut_dead += md
        print(f"  {m.ico} {m.id:<14} ({m.name:<6}): 死局={md}")

    total_dead += mut_dead
    print(f"\n总结: 全部扫描死局总数 = {total_dead} ({'✅ PASS' if total_dead == 0 else '❌ FAIL'})")
    if total_dead > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
