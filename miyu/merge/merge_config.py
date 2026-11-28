"""
《🍉 合成大萌宠 3.0》纯数值、多容器碰撞几何、预计算三角查找表、词条与谜题配置（严格零 Qt 依赖、零内置 hash()）。
"""
from __future__ import annotations

import math
from typing import Any

from ..arcade_common.determinism import seed_u64
from ..arcade_common.mutators import (
    MutatorSpec,
    daily_challenge_seed,
    day_key,
    iso_week_key,
    select_mutators,
    weekly_challenge_seed,
)

TICK_RATE = 60
FIXED_DT = 1.0 / TICK_RATE

W, H = 400, 480
LEFT, RIGHT, BOTTOM = 18.0, 382.0, 466.0
DROP_Y = 44.0
GRAVITY = 1080.0

# 8 阶萌宠合成进化链: (阶数 0..7, 物种键, 显示名, 半径, 合成基础分, 主色, 辅色)
MERGE_TIERS: list[tuple[int, str, str, float, int, str, str]] = [
    (0, "cat",     "奶团猫",     19.0, 2,   "#FFE3B3", "#FFB3C6"),
    (1, "bunny",   "糯米兔",     25.0, 6,   "#FFFFFF", "#FFC2D1"),
    (2, "penguin", "胖企鹅",     31.0, 14,  "#4A5A78", "#FFB703"),
    (3, "fox",     "赤焰狐",     38.0, 28,  "#F28B50", "#FFF3E0"),
    (4, "shiba",   "柴犬君",     46.0, 56,  "#E8A857", "#FFF8EC"),
    (5, "bear",    "蜜糖熊",     55.0, 110, "#B8845A", "#F2D0A9"),
    (6, "capy",    "水豚兄",     65.0, 220, "#B58D67", "#FF922B"),
    (7, "capy",    "至臻金豚王", 76.0, 500, "#FFD43B", "#FFF3BF"),
]

MERGE_DIFF_CFG: dict[str, dict[str, Any]] = {
    "normal":    {"danger_y": 88.0,  "ice_every": 0, "auto_drop": 0.0, "mul": 1.0},
    "hard":      {"danger_y": 106.0, "ice_every": 8, "auto_drop": 4.0, "mul": 1.5},
    "nightmare": {"danger_y": 122.0, "ice_every": 6, "auto_drop": 3.5, "mul": 2.0},
}

# Fever 能量槽 + 冷却 + 防暴毙保护参数（经无头模拟校准覆盖率 12%~18%）
FEVER_CFG = {
    "max_energy": 100.0,
    "charge_base": 6.2,
    "charge_combo": 5.8,
    "charge_cap": 18.0,
    "decay_delay": 2.4,
    "decay_per_s": 5.0,
    "duration": 5.2,
    "cooldown": 24.0,
    "shrink": 0.92,
    "recover_s": 1.2,      # Fever 结束平滑恢复半径时长
    "grace_s": 2.5,        # 恢复完成后红线判负宽限期
}

# 固定道具配额（标准模式 vs 纯净零道具模式）
STANDARD_QUOTAS = {"hammer": 1, "shake": 1, "swap": 2, "rainbow_max": 1, "rainbow_unlock_score": 450}
PURE_QUOTAS = {"hammer": 0, "shake": 0, "swap": 0, "rainbow_max": 0, "rainbow_unlock_score": 999999}

# 预计算摇摆小船三角查表（步进 0.1°，覆盖 -15.0° .. +15.0°，确保跨 CPU 100% 确定性）
TILT_STEP_DEG = 0.1
TILT_MAX_IDX = 150  # ±15.0°
SIN_LUT: dict[int, float] = {i: round(math.sin(math.radians(i * TILT_STEP_DEG)), 6) for i in range(-TILT_MAX_IDX, TILT_MAX_IDX + 1)}
COS_LUT: dict[int, float] = {i: round(math.cos(math.radians(i * TILT_STEP_DEG)), 6) for i in range(-TILT_MAX_IDX, TILT_MAX_IDX + 1)}

# ---------------------------------------------------------------- 4 种可配置容器（线段集合定义内壁碰撞体）
# 每条线段为 (x1, y1, x2, y2)，从墙体外侧指向容器内部的单位法向量在 sim 中以确定性四则+sqrt 计算
MERGE_CONTAINERS: tuple[dict[str, Any], ...] = (
    {
        "id": "classic", "ico": "🏺", "name": "经典方缸", "unlock_best": 0,
        "desc": "标准直壁方缸，手感稳健均衡，适合冲击双金豚王",
        "segments": (
            (18.0, 60.0, 18.0, 466.0),
            (18.0, 466.0, 382.0, 466.0),
            (382.0, 466.0, 382.0, 60.0),
        ),
        "tiltable": False,
        "drop_min_x": 38.0, "drop_max_x": 362.0,
    },
    {
        "id": "pot", "ico": "🪴", "name": "宽口花盆", "unlock_best": 300,
        "desc": "上宽下窄斜壁花盆，前期易聚球、后期大球易滚滑",
        "segments": (
            (14.0, 60.0, 62.0, 466.0),
            (62.0, 466.0, 338.0, 466.0),
            (338.0, 466.0, 386.0, 60.0),
        ),
        "tiltable": False,
        "drop_min_x": 42.0, "drop_max_x": 358.0,
    },
    {
        "id": "hourglass", "ico": "⏳", "name": "沙漏窄颈", "unlock_best": 700,
        "desc": "中段双侧收腰，极度考验卡位落点与连锁爆破",
        "segments": (
            (18.0, 60.0, 68.0, 278.0),
            (68.0, 278.0, 26.0, 466.0),
            (26.0, 466.0, 374.0, 466.0),
            (374.0, 466.0, 332.0, 278.0),
            (332.0, 278.0, 382.0, 60.0),
        ),
        "tiltable": False,
        "drop_min_x": 42.0, "drop_max_x": 358.0,
    },
    {
        "id": "boat", "ico": "⛵", "name": "摇摆小船", "unlock_best": 1200,
        "desc": "船体随球群重心实时倾斜摇摆，红线随船身坐标系判定",
        "segments": (
            (22.0, 72.0, 42.0, 428.0),
            (42.0, 428.0, 108.0, 466.0),
            (108.0, 466.0, 292.0, 466.0),
            (292.0, 466.0, 358.0, 428.0),
            (358.0, 428.0, 378.0, 72.0),
        ),
        "tiltable": True,
        "drop_min_x": 52.0, "drop_max_x": 348.0,
    },
)
MERGE_CONTAINER_BY_ID: dict[str, dict[str, Any]] = {c["id"]: c for c in MERGE_CONTAINERS}

# ---------------------------------------------------------------- 12 条每日/每周词条池
MERGE_MUTATORS: tuple[MutatorSpec, ...] = (
    MutatorSpec("low_grav",      "低重力漂浮", "🪶", "重力降至 62%，球体轻盈漂落", tags=("exclusive:grav",)),
    MutatorSpec("heavy_grav",    "重压磁力",   "🪨", "重力提至 138%，碰撞紧实沉稳", tags=("exclusive:grav",)),
    MutatorSpec("high_bounce",   "高弹果冻",   "🍮", "球体弹性大幅提升，容易弹跳连锁", tags=("exclusive:phys",)),
    MutatorSpec("sticky_day",    "黏黏蜂蜜日", "🍯", "表面摩擦加大，球体几乎不乱滚", tags=("exclusive:phys",)),
    MutatorSpec("tier4_only",    "精选四阶",   "🎯", "开局即可掉落 0~3 阶球，节奏骤然提速"),
    MutatorSpec("ice_day",       "极速冰川",   "🧊", "每 5 颗球混入 1 颗冰冻球，合成震碎得双倍分"),
    MutatorSpec("mini_dense",    "迷你高密",   "🔬", "所有球半径缩小 12%，容器更宽敞但更易堆积"),
    MutatorSpec("one_preview",   "盲盒预告",   "🙈", "仅预告下 1 颗球，考验即时布局应变"),
    MutatorSpec("auto_drop_all", "限时落球",   "⏱️", "普通难度也启用 4 秒自动下落倒计时"),
    MutatorSpec("fast_fever",    "狂热加速",   "🔥", "Fever 充能 +35%，狂热持续延长至 7.5 秒"),
    MutatorSpec("tiny_danger",   "高压红线",   "⚠️", "溢出红线下移 18px，空间紧张但得分 +20%"),
    MutatorSpec("giant_start",   "巨兽开局",   "🐻", "开局底部预置 2 颗赤焰狐，立刻展开高阶连携"),
)
MERGE_MUTATOR_BY_ID: dict[str, MutatorSpec] = {m.id: m for m in MERGE_MUTATORS}


def daily_merge_challenge(day: str | None = None) -> dict[str, Any]:
    dk = day or day_key()
    cont = MERGE_CONTAINERS[seed_u64("merge-daily-cont", dk) % len(MERGE_CONTAINERS)]["id"]
    muts = select_mutators("merge", dk, MERGE_MUTATORS, 1, salt="daily")
    return {
        "kind": "daily", "period": dk, "board_key": f"daily:{dk}",
        "seed": daily_challenge_seed("merge", dk),
        "container": cont, "diff": "normal",
        "mutators": [m.id for m in muts], "mutator_specs": muts,
    }


def weekly_merge_challenge(week: str | None = None) -> dict[str, Any]:
    wk = week or iso_week_key()
    cont = MERGE_CONTAINERS[seed_u64("merge-weekly-cont", wk) % len(MERGE_CONTAINERS)]["id"]
    muts = select_mutators("merge", wk, MERGE_MUTATORS, 2, salt="weekly")
    return {
        "kind": "weekly", "period": wk, "board_key": f"weekly:{wk}",
        "seed": weekly_challenge_seed("merge", wk),
        "container": cont, "diff": "hard",
        "mutators": [m.id for m in muts], "mutator_specs": muts,
    }


# ---------------------------------------------------------------- 20 关预设谜题模式（第三期）
# (id, 标题, 容器, 目标最高阶, 初始球[(x,y,tier,frozen)], 限定出球队列[tier,...], 3星剩余球阈值)
MERGE_PUZZLES: tuple[dict[str, Any], ...] = tuple(
    {
        "id": f"pz_{i + 1:02d}",
        "num": i + 1,
        "name": name,
        "container": cont,
        "target_tier": tgt,
        "init_balls": init_b,
        "queue": q,
        "star3_left": s3,
    }
    for i, (name, cont, tgt, init_b, q, s3) in enumerate((
        ("初试连锁", "classic", 2, [(200, 440, 1, False), (165, 446, 0, False)], [0, 1, 0, 1, 0], 3),
        ("赤焰初燃", "classic", 3, [(200, 434, 2, False), (150, 440, 1, False), (250, 446, 0, False)], [0, 1, 2, 0, 1, 1], 3),
        ("左右逢源", "classic", 3, [(130, 434, 2, False), (270, 434, 2, False)], [2, 1, 1, 0, 0, 2], 4),
        ("柴犬觉醒", "classic", 4, [(200, 425, 3, False), (140, 434, 2, False), (260, 440, 1, False)], [1, 2, 0, 0, 3, 1], 3),
        ("破冰奇缘", "classic", 3, [(200, 434, 2, True), (145, 446, 0, False)], [0, 2, 1, 1, 2, 0], 2),
        ("花盆滚落", "pot",     3, [(200, 434, 2, False), (140, 440, 1, False)], [1, 0, 0, 2, 1, 1], 3),
        ("蜜糖风暴", "classic", 5, [(200, 418, 4, False), (130, 428, 3, False), (275, 434, 2, False)], [2, 1, 1, 3, 2, 0, 0], 3),
        ("双冰解冻", "classic", 4, [(160, 428, 3, True), (240, 428, 3, False), (110, 446, 0, False)], [0, 1, 1, 2, 2, 3], 3),
        ("窄颈精准", "hourglass", 3, [(200, 434, 2, False), (145, 440, 1, False)], [1, 0, 0, 1, 2, 0], 3),
        ("水豚之路", "classic", 6, [(200, 408, 5, False), (115, 420, 4, False), (290, 428, 3, False)], [3, 2, 2, 1, 1, 4, 2], 3),
        ("花盆四连", "pot",     4, [(200, 428, 3, False), (135, 434, 2, False), (265, 440, 1, False)], [1, 0, 0, 2, 1, 2, 3], 3),
        ("小船平衡", "boat",    3, [(160, 434, 2, False), (240, 440, 1, False)], [1, 0, 0, 2, 1, 2], 3),
        ("沙漏破冰", "hourglass", 4, [(200, 428, 3, True), (145, 434, 2, False), (255, 446, 0, False)], [0, 2, 1, 1, 3, 2], 2),
        ("蜜糖花盆", "pot",     5, [(200, 418, 4, False), (135, 428, 3, False), (265, 434, 2, False)], [2, 1, 1, 3, 2, 1, 1], 3),
        ("摇摆柴犬", "boat",    4, [(150, 428, 3, False), (250, 434, 2, False), (200, 440, 1, False)], [1, 2, 0, 0, 3, 1, 2], 3),
        ("金豚黎明", "classic", 7, [(200, 398, 6, False), (105, 410, 5, False), (300, 420, 4, False)], [4, 3, 3, 2, 2, 5, 3], 3),
        ("冰封水豚", "classic", 6, [(200, 408, 5, True), (115, 420, 4, False), (285, 428, 3, False), (160, 446, 0, False)], [0, 3, 2, 2, 4, 3, 5], 2),
        ("沙漏蜜糖", "hourglass", 5, [(200, 418, 4, False), (125, 428, 3, False), (275, 434, 2, False)], [2, 1, 1, 3, 2, 4, 2], 3),
        ("船上水豚", "boat",    6, [(200, 408, 5, False), (110, 420, 4, False), (290, 428, 3, False)], [3, 2, 2, 4, 1, 1, 3], 3),
        ("终极金豚", "pot",     7, [(200, 398, 6, False), (110, 410, 5, False), (290, 420, 4, False)], [4, 3, 3, 2, 2, 5, 4], 3),
    ))
)

MERGE_ACHIEVEMENTS: tuple[dict[str, str], ...] = (
    {"id": "mg_capy_king",  "ico": "👑", "name": "金豚诞生",   "desc": "合成至臻金豚王（解锁 👑 金豚王冠）"},
    {"id": "mg_cosmic",     "ico": "🌌", "name": "宇宙大团圆", "desc": "双至臻金豚王相撞触发宇宙大团圆（解锁 🌌 宇宙光环）"},
    {"id": "mg_nm_1500",    "ico": "💎", "name": "极限大宗师", "desc": "噩梦难度单局达到 1,500 分（解锁 💎 钻豚徽章）"},
    {"id": "mg_pure_1000",  "ico": "✨", "name": "纯净大师",   "desc": "纯净零道具模式单局达到 1,000 分"},
    {"id": "mg_all_cont",   "ico": "🏺", "name": "容器收藏家", "desc": "全部 4 种容器均留下 500+ 分纪录"},
    {"id": "mg_timed_800",  "ico": "⏱️", "name": "两分钟狂飙", "desc": "限时冲分模式单局达到 800 分"},
    {"id": "mg_puzzle_10",  "ico": "🧩", "name": "谜题智者",   "desc": "累计通关 10 个谜题关卡"},
    {"id": "mg_shiny_1",    "ico": "🌟", "name": "欧气闪光",   "desc": "合成或掉落遇见 1 只稀有闪光形态萌宠"},
)
