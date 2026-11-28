"""
《☁️ 云端跳跳乐 3.0》纯确定性物理与区块生成核心（严格零 Qt 依赖、零全局 random、零内置 hash()）。
特性：
  · 垂直天空按 CHUNK_H = 600px 划分区块，每个区块及交界锚点云仅由 sha256(seed|diff|salt|idx) 决定，
    与玩家操作/吃星顺序/跳跃时机 100% 无关（真·每日同种，跨进程 PYTHONHASHSEED 逐项一致）
  · 跨区块锚点云 + 区块内静态安全主干路径（每跳 <= 离散裸跳上限的 86% 且水平直距 <= 132px），
    不靠扑腾/喷气/护盾即可 0 死局通行
  · 60Hz 固定步长纯四则运算（物理零三角函数）+ 每 tick 末 q6 量化；移动云/雷云/干扰鸟相位严格按 tick 计算
  · 克制救命机制：小翅膀扑腾随空域收紧且噩梦减半；泡泡护盾上限 1 层；仅普通难度允许每局 1 次掉底托举；
    喷气背包期间不刷新护盾不涨连击；星海狂热仅加分+磁铁，不叠无敌
  · 5 层空域平滑收紧难度 + 踩头反杀 + 3 种新云（彩虹加速/泡泡护盾/蓄力弹射）+ 8 项天空奇观图鉴
    + 12 条每日/每周词条 + 90s 限时冲刺 + 30 关挑战塔 + 3 项每日小任务 + 幽灵赛轨迹
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from .arcade_common.determinism import (
    DeterministicRNG, DeterministicSimBase, q6, seed_u64,
)
from .arcade_common.mutators import (
    MutatorSpec, daily_challenge_seed, day_key, iso_week_key, select_mutators, weekly_challenge_seed,
)

# ---------------------------------------------------------------- 核心物理常数（供 UI 与校验器共用）
W: float = 460.0
H: float = 400.0
TICK_RATE: int = 60
FIXED_DT: float = 1.0 / TICK_RATE
CHUNK_H: float = 600.0

# 保持与 2.0 兼容的符号约定（UI/测试中的向下为正 vy 常数），模拟内部采用向上为正 world_y（alt_px）
GRAVITY: float = 900.0
JUMP_VY: float = -490.0          # 兼容 2.0: (-490)^2 / (2*900) = 133.39px > 120px
SPRING_VY: float = -790.0
STORM_VY: float = -425.0         # 兼容 2.0: (-425)^2 / (2*900) = 100.35px > 90px
STOMP_VY: float = -660.0
RAINBOW_VY: float = -690.0
CATAPULT_VY: float = -1080.0
JET_VY: float = -780.0

# 离散 60Hz 欧拉积分下的真实裸跳最大净升高度（实测 129.33px），安全主干严格 <= 86% (111.0px)
DISCRETE_BARE_JUMP_H: float = 129.0
MAX_BACKBONE_DY: float = 111.0
MAX_BACKBONE_DX: float = 132.0
MOVE_VX: float = 390.0
COYOTE_TICKS: int = 5            # ~83ms 土狼时间

CLOUD_DIFF_CFG: dict[str, dict[str, Any]] = {
    "normal":    {"mul": 1.0, "label": "🟢 普通", "storm_lethal": False, "mov_mul": 1.00, "bird_mul": 0.85,
                  "width_mul": 1.00, "gap_bias": 0.0,  "flap_mul": 1.0, "bottom_rescue": 1},
    "hard":      {"mul": 1.5, "label": "🟠 困难", "storm_lethal": True,  "mov_mul": 1.24, "bird_mul": 1.20,
                  "width_mul": 0.90, "gap_bias": 8.0,  "flap_mul": 0.85, "bottom_rescue": 0},
    "nightmare": {"mul": 2.0, "label": "🔴 噩梦", "storm_lethal": True,  "mov_mul": 1.48, "bird_mul": 1.55,
                  "width_mul": 0.82, "gap_bias": 14.0, "flap_mul": 0.50, "bottom_rescue": 0},
}

# ---------------------------------------------------------------- 5 层空域与随高度收紧难度表
SKY_BIOMES: tuple[dict[str, Any], ...] = (
    {
        "id": "morning", "name": "🌤️ 晨曦蓝天", "min_alt": 0, "bonus": 0,
        "top_col": "#66B8FF", "bot_col": "#FFF1F6", "star_alpha": 0.0,
        "gap_lo": 60.0, "gap_hi": 76.0, "cloud_w": 88.0,
        "mov_spd": 88.0, "bird_p": 0.16, "item_mul": 1.00,
        "flap_cd": 1.0, "flap_vy": 230.0, "hazard_p": 0.14,
    },
    {
        "id": "peach", "name": "🍑 蜜桃晚霞", "min_alt": 3000, "bonus": 120,
        "top_col": "#FF7E79", "bot_col": "#FFE380", "star_alpha": 0.20,
        "gap_lo": 70.0, "gap_hi": 86.0, "cloud_w": 80.0,
        "mov_spd": 112.0, "bird_p": 0.34, "item_mul": 0.78,
        "flap_cd": 1.35, "flap_vy": 205.0, "hazard_p": 0.24,
    },
    {
        "id": "aurora", "name": "🌌 极光平流层", "min_alt": 7500, "bonus": 220,
        "top_col": "#172342", "bot_col": "#2EC4B6", "star_alpha": 0.72,
        "gap_lo": 80.0, "gap_hi": 96.0, "cloud_w": 72.0,
        "mov_spd": 136.0, "bird_p": 0.55, "item_mul": 0.54,
        "flap_cd": 1.75, "flap_vy": 180.0, "hazard_p": 0.34,
    },
    {
        "id": "galaxy", "name": "✨ 璀璨银河", "min_alt": 13500, "bonus": 360,
        "top_col": "#0E102E", "bot_col": "#3E2F7A", "star_alpha": 0.96,
        "gap_lo": 88.0, "gap_hi": 103.0, "cloud_w": 64.0,
        "mov_spd": 162.0, "bird_p": 0.78, "item_mul": 0.34,
        "flap_cd": 2.20, "flap_vy": 155.0, "hazard_p": 0.44,
    },
    {
        "id": "nebula", "name": "🌈 彩虹星云", "min_alt": 21000, "bonus": 520,
        "top_col": "#13072B", "bot_col": "#70288D", "star_alpha": 1.00,
        "gap_lo": 95.0, "gap_hi": 108.0, "cloud_w": 58.0,
        "mov_spd": 186.0, "bird_p": 1.00, "item_mul": 0.16,
        "flap_cd": 2.75, "flap_vy": 135.0, "hazard_p": 0.52,
    },
)


def biome_index_for_alt(alt_px: float) -> int:
    idx = 0
    for i, b in enumerate(SKY_BIOMES):
        if alt_px >= b["min_alt"]:
            idx = i
    return idx


def altitude_params(alt_px: float, diff: str = "normal") -> dict[str, float]:
    """根据海拔与难度计算平滑收紧的参数（第 5 空域后继续缓慢收紧至安全下限/上限）。"""
    dcfg = CLOUD_DIFF_CFG.get(diff, CLOUD_DIFF_CFG["normal"])
    bi = biome_index_for_alt(alt_px)
    b = SKY_BIOMES[bi]
    extra = max(0.0, (alt_px - 21000.0) / 15000.0) if alt_px > 21000.0 else 0.0
    extra = min(1.0, extra)
    # 主干垂直间距绝对不超过 MAX_BACKBONE_DY (111.0px = 离散裸跳的 86.0%)
    gap_lo = min(MAX_BACKBONE_DY - 10.0, b["gap_lo"] + dcfg["gap_bias"] * 0.55 + extra * 7.0)
    gap_hi = min(MAX_BACKBONE_DY, b["gap_hi"] + dcfg["gap_bias"] * 0.65 + extra * 3.0)
    if gap_lo > gap_hi - 4.0:
        gap_lo = gap_hi - 4.0
    cloud_w = max(48.0, (b["cloud_w"] - extra * 6.0) * dcfg["width_mul"])
    mov_spd = (b["mov_spd"] + extra * 48.0) * dcfg["mov_mul"]
    bird_p = min(1.35, (b["bird_p"] + extra * 0.30) * dcfg["bird_mul"])
    item_mul = max(0.10, b["item_mul"] * (1.0 - extra * 0.35))
    flap_cd = b["flap_cd"] + extra * 0.55
    flap_vy = max(70.0, (b["flap_vy"] - extra * 15.0) * dcfg["flap_mul"])
    hazard_p = min(0.68, b["hazard_p"] + extra * 0.14)
    return {
        "biome_idx": float(bi),
        "gap_lo": gap_lo, "gap_hi": gap_hi, "cloud_w": cloud_w,
        "mov_spd": mov_spd, "bird_p": bird_p, "item_mul": item_mul,
        "flap_cd": flap_cd, "flap_vy": flap_vy, "hazard_p": hazard_p,
    }


# ---------------------------------------------------------------- 12 条每日/每周词条池
CLOUD_MUTATORS: tuple[MutatorSpec, ...] = (
    MutatorSpec("low_grav",      "低重力漫步", "🪶", "重力降至 76%，起跳更高但落点节奏变慢", tags=("exclusive:grav",)),
    MutatorSpec("crosswind",     "高空侧风",   "💨", "高空周期性左右侧风吹偏，需逆风修正", tags=("exclusive:wind",)),
    MutatorSpec("fragile_day",   "碎云狂欢日", "🫧", "非主干云大量变为一次性碎云，切勿回头"),
    MutatorSpec("moving_day",    "飘移云海",   "🌊", "非主干云全部变为高速移动云，考验预判"),
    MutatorSpec("no_wrap",       "边界护栏",   "🧱", "关闭左右穿屏，撞墙反弹，走位更严谨"),
    MutatorSpec("storm_day",     "闪电风暴",   "⛈️", "闪电乌云大幅增多且雷击频率加快"),
    MutatorSpec("no_items",      "纯粹攀登",   "🚫", "不生成喷气背包与磁铁，全靠纯操作上分"),
    MutatorSpec("double_stars",  "双倍星雨",   "⭐", "星星数量与分值翻倍，冲刺连击狂热"),
    MutatorSpec("night_vision",  "夜空微光",   "🔦", "进入深邃夜空，仅主角周围保持清晰视野"),
    MutatorSpec("bird_flock",    "淘气鸟群",   "🐦", "干扰鸟巡逻翻倍，踩头反杀爽感拉满"),
    MutatorSpec("all_spring",    "全弹簧高塔", "🚀", "额外云大量变为弹簧蹦床，极速直冲云霄"),
    MutatorSpec("meteor_shower", "流星雨周",   "☄️", "高空密布星星与彩虹加速云，狂热触发更快"),
)
CLOUD_MUTATOR_BY_ID: dict[str, MutatorSpec] = {m.id: m for m in CLOUD_MUTATORS}


def daily_cloud_challenge(day: str | None = None) -> dict[str, Any]:
    dk = day or day_key()
    muts = select_mutators("cloud", dk, CLOUD_MUTATORS, 2, salt="daily")
    return {
        "kind": "daily", "period": dk, "board_key": f"daily:{dk}",
        "seed": daily_challenge_seed("cloud", dk), "diff": "normal",
        "mutators": [m.id for m in muts], "mutator_specs": muts,
    }


def weekly_cloud_challenge(week: str | None = None) -> dict[str, Any]:
    wk = week or iso_week_key()
    muts = select_mutators("cloud", wk, CLOUD_MUTATORS, 3, salt="weekly")
    return {
        "kind": "weekly", "period": wk, "board_key": f"weekly:{wk}",
        "seed": weekly_challenge_seed("cloud", wk), "diff": "hard",
        "mutators": [m.id for m in muts], "mutator_specs": muts,
    }


# ---------------------------------------------------------------- 8 项天空奇观图鉴
SKY_WONDERS: tuple[dict[str, Any], ...] = (
    {"id": "balloon",    "ico": "🎈", "name": "晴空热气球", "min_chunk": 2,  "max_chunk": 5,  "col": "#FF6B6B", "bonus": 80,  "desc": "漂浮在晨曦蓝天的彩色热气球"},
    {"id": "paperplane", "ico": "✈️", "name": "晚霞纸飞机", "min_chunk": 6,  "max_chunk": 10, "col": "#FFA94D", "bonus": 110, "desc": "乘着蜜桃晚霞滑翔的童年纸飞机"},
    {"id": "meteor",     "ico": "☄️", "name": "流星碎片",   "min_chunk": 9,  "max_chunk": 15, "col": "#FFD43B", "bonus": 140, "desc": "划破平流层的炽热金色流星碎片"},
    {"id": "butterfly",  "ico": "🦋", "name": "极光水晶蝶", "min_chunk": 13, "max_chunk": 20, "col": "#20C997", "bonus": 170, "desc": "沐浴极光飞舞的半透明水晶蝶"},
    {"id": "zodiac",     "ico": "♈", "name": "星座徽章",   "min_chunk": 18, "max_chunk": 26, "col": "#74C0FC", "bonus": 200, "desc": "银河深处闪耀的远古星座纹章"},
    {"id": "whale",      "ico": "🐋", "name": "彩虹鲸鱼",   "min_chunk": 23, "max_chunk": 32, "col": "#B197FC", "bonus": 240, "desc": "游弋于璀璨星河的梦幻鲸鱼剪影"},
    {"id": "station",    "ico": "🛰️", "name": "轨道空间站", "min_chunk": 29, "max_chunk": 40, "col": "#CED4DA", "bonus": 280, "desc": "环绕星海运转的萌宠空间打卡站"},
    {"id": "beacon",     "ico": "🗼", "name": "星云灯塔",   "min_chunk": 36, "max_chunk": 50, "col": "#F783AC", "bonus": 350, "desc": "屹立彩虹星云尽头的永恒指引灯塔"},
)
SKY_WONDER_BY_ID: dict[str, dict[str, Any]] = {w["id"]: w for w in SKY_WONDERS}

# 生涯总海拔里程碑（纯外观奖励：云朵皮肤/流星尾迹/新游乐厅装扮，绝不改动 cloud_wings ≥900 规则）
CLOUD_CAREER_MILESTONES: tuple[dict[str, Any], ...] = (
    {"id": "cm_5k",   "alt": 5000,   "ico": "☁️", "reward": "棉花糖粉云皮肤",  "kind": "skin",  "val": "cotton"},
    {"id": "cm_15k",  "alt": 15000,  "ico": "🌠", "reward": "星尘流星尾迹",    "kind": "trail", "val": "stardust"},
    {"id": "cm_35k",  "alt": 35000,  "ico": "🌌", "reward": "极光玻璃云皮肤",  "kind": "skin",  "val": "aurora"},
    {"id": "cm_60k",  "alt": 60000,  "ico": "🌈", "reward": "限定装扮「星云披风」", "kind": "acc", "val": "nebula_cloak"},
    {"id": "cm_100k", "alt": 100000, "ico": "👑", "reward": "限定装扮「天穹星冠」", "kind": "acc", "val": "sky_crown"},
)

CLOUD_SKINS: tuple[tuple[str, str, int], ...] = (
    ("classic", "☁️ 经典白云", 0),
    ("cotton",  "🩷 棉花糖云", 5000),
    ("aurora",  "💎 极光晶云", 35000),
)

# ---------------------------------------------------------------- 每日 3 个小任务池
_DAILY_QUEST_POOL: tuple[dict[str, Any], ...] = (
    {"id": "q_peach",   "title": "飞抵蜜桃晚霞",   "metric": "max_alt",       "target": 3000, "xp": 30, "pts": 12},
    {"id": "q_aurora",  "title": "冲上极光平流层", "metric": "max_alt",       "target": 7500, "xp": 45, "pts": 18},
    {"id": "q_stars15", "title": "单局收集15颗星", "metric": "stars_got",     "target": 15,   "xp": 30, "pts": 12},
    {"id": "q_stomp2",  "title": "踩晕2只干扰鸟",  "metric": "birds_stomped", "target": 2,    "xp": 35, "pts": 14},
    {"id": "q_combo12", "title": "触发星海狂热",   "metric": "fever_count",   "target": 1,    "xp": 35, "pts": 14},
    {"id": "q_wonder1", "title": "发现1项天空奇观","metric": "wonders_found", "target": 1,    "xp": 40, "pts": 16},
    {"id": "q_score800","title": "单局达到800分",  "metric": "score",         "target": 800,  "xp": 35, "pts": 14},
)


def daily_cloud_quests(day: str | None = None) -> list[dict[str, Any]]:
    dk = day or day_key()
    rng = DeterministicRNG("cloud-quests", dk)
    idxs = list(range(len(_DAILY_QUEST_POOL)))
    rng.shuffle(idxs)
    return [dict(_DAILY_QUEST_POOL[i]) for i in idxs[:3]]


# ---------------------------------------------------------------- 30 关挑战塔（第三期）
CLOUD_TOWER_LEVELS: tuple[dict[str, Any], ...] = tuple(
    {
        "id": f"tw_{i + 1:02d}",
        "num": i + 1,
        "name": name,
        "diff": diff,
        "seed": f"cloud-tower-v3-{i + 1:02d}",
        "goal_type": gtype,
        "goal_val": gval,
        "mutators": list(muts),
        "no_flap": bool(no_flap),
        "time_limit": float(tlim),
        "star3_time": float(s3t),
    }
    for i, (name, diff, gtype, gval, muts, no_flap, tlim, s3t) in enumerate((
        ("晨曦起步",   "normal",    "height", 1200, (),                 False, 60,  22),
        ("摘星入门",   "normal",    "stars",  8,    ("double_stars",),  False, 75,  28),
        ("无扑腾试炼", "normal",    "height", 1500, (),                 True,  75,  26),
        ("弹簧初体验", "normal",    "height", 2400, ("all_spring",),    False, 70,  24),
        ("碎云微步",   "normal",    "height", 1800, ("fragile_day",),   False, 80,  32),
        ("晚霞边界",   "normal",    "height", 3200, (),                 False, 95,  42),
        ("高空逆风",   "normal",    "height", 2200, ("crosswind",),     False, 85,  36),
        ("护栏禁飞",   "normal",    "height", 2000, ("no_wrap",),       False, 85,  34),
        ("踩鸟高手",   "normal",    "stomp",  2,    ("bird_flock",),    False, 90,  40),
        ("蜜桃冲刺",   "normal",    "height", 4000, ("meteor_shower",), False, 95,  45),
        ("低重漂浮",   "hard",      "height", 3000, ("low_grav",),      False, 95,  42),
        ("飘移舞步",   "hard",      "height", 2800, ("moving_day",),    False, 95,  42),
        ("星辰采集者", "hard",      "stars",  16,   ("double_stars",),  False, 100, 48),
        ("夜空探照",   "hard",      "height", 3200, ("night_vision",),  False, 105, 48),
        ("纯粹攀登",   "hard",      "height", 3500, ("no_items",),      True,  110, 52),
        ("雷暴前线",   "hard",      "height", 3600, ("storm_day",),     False, 110, 52),
        ("极速弹簧塔", "hard",      "height", 5500, ("all_spring",),    False, 100, 44),
        ("鸟群突围",   "hard",      "stomp",  4,    ("bird_flock",),    False, 115, 55),
        ("极光登顶",   "hard",      "height", 7600, (),                 False, 145, 82),
        ("碎云无风",   "hard",      "height", 4500, ("fragile_day", "no_wrap"), False, 120, 62),
        ("噩梦启程",   "nightmare", "height", 3200, (),                 False, 110, 52),
        ("风暴孤翼",   "nightmare", "height", 3600, ("storm_day", "no_items"), False, 120, 58),
        ("暗夜星雨",   "nightmare", "stars",  22,   ("night_vision", "double_stars"), False, 125, 62),
        ("侧风窄路",   "nightmare", "height", 4200, ("crosswind", "no_wrap"), False, 130, 66),
        ("纯粹极光",   "nightmare", "height", 7600, ("no_items",),      True,  160, 92),
        ("空战王牌",   "nightmare", "stomp",  6,    ("bird_flock", "low_grav"), False, 140, 72),
        ("流星极速",   "nightmare", "height", 9500, ("meteor_shower", "all_spring"), False, 140, 72),
        ("璀璨银河",   "nightmare", "height", 13600,(),                 False, 210, 125),
        ("双重极限",   "nightmare", "height", 8500, ("fragile_day", "storm_day"), False, 165, 95),
        ("彩虹星云巅", "nightmare", "height", 21200,(),                 False, 300, 185),
    ))
)


# ---------------------------------------------------------------- 确定性区块生成器（严格玩家无关！）
def _chunk_rng(seed_str: str, diff: str, salt: str, idx: int) -> DeterministicRNG:
    # 明确使用 hashlib.sha256，绝不使用 Python 内置 hash()
    digest = hashlib.sha256(f"{seed_str}|{diff}|{salt}|{idx}".encode("utf-8")).hexdigest()
    return DeterministicRNG("cloud-chunk", digest)


def anchor_cloud(seed_str: str, diff: str, boundary_idx: int) -> dict[str, Any]:
    """区块 boundary_idx 底部的静态锚点云：完全仅由 (seed, diff, boundary_idx) 决定。"""
    y = q6(boundary_idx * CHUNK_H + 42.0)
    if boundary_idx <= 0:
        return {
            "cid": 1, "x": q6(W * 0.5), "y": y, "w": 116.0, "kind": "normal",
            "backbone": True, "vx": 0.0, "x_min": 56.0, "x_max": W - 56.0,
            "phase": 0, "broken": False, "used_catapult": False,
        }
    rng = _chunk_rng(seed_str, diff, "anchor", boundary_idx)
    p = altitude_params(y, diff)
    margin = max(78.0, p["cloud_w"] * 0.5 + 32.0)
    ax = q6(rng.uniform(margin, W - margin))
    return {
        "cid": boundary_idx * 1000 + 1,
        "x": ax, "y": y, "w": q6(max(54.0, p["cloud_w"])), "kind": "normal",
        "backbone": True, "vx": 0.0, "x_min": margin, "x_max": W - margin,
        "phase": 0, "broken": False, "used_catapult": False,
    }


def generate_chunk(
    seed_str: str,
    diff: str,
    chunk_idx: int,
    mutators: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    """
    独立生成第 chunk_idx 个 600px 高度区块（[chunk_idx*600+42, (chunk_idx+1)*600+42)）。
    性质：
      1. 严格仅依赖 (seed_str, diff, chunk_idx, mutators)，与玩家状态完全无关
      2. 读取本区块底部锚点 A0 与顶部锚点 A1，在其间构造 100% 静态不碎无危险的「安全主干路径」
         （每一步 dy <= MAX_BACKBONE_DY = 111.0px，且水平直距 |dx| <= MAX_BACKBONE_DX = 132.0px）
      3. 移动云、碎云、弹簧云、雷云、彩虹云、泡泡云、弹射云、道具、干扰鸟与奇观全部布置在主干外
    """
    mut_set = set(mutators)
    rng = _chunk_rng(seed_str, diff, "chunk", chunk_idx)
    a0 = anchor_cloud(seed_str, diff, chunk_idx)
    a1 = anchor_cloud(seed_str, diff, chunk_idx + 1)

    y_start = float(a0["y"])
    y_end = float(a1["y"])
    span_y = y_end - y_start          # 600.0
    mid_alt = y_start + span_y * 0.5
    p = altitude_params(mid_alt, diff)

    # 1) 计算主干跳数 N，确保每步都严格落在 [gap_lo, MAX_BACKBONE_DY]
    avg_gap = (p["gap_lo"] + p["gap_hi"]) * 0.5
    n_hops = max(6, min(10, int(round(span_y / max(58.0, avg_gap)))))
    while span_y / n_hops > MAX_BACKBONE_DY - 4.0:
        n_hops += 1

    # 生成主干垂直高度（每步都在安全范围内，最后一步精准接上顶部锚点 a1）
    ys: list[float] = [y_start]
    rem = span_y
    for step in range(1, n_hops):
        steps_left = n_hops - step
        lo_s = max(50.0, rem - steps_left * (MAX_BACKBONE_DY - 2.0))
        hi_s = min(MAX_BACKBONE_DY - 2.0, rem - steps_left * 50.0)
        if lo_s > hi_s:
            dy = rem / (steps_left + 1)
        else:
            t_lo = max(lo_s, min(hi_s, p["gap_lo"]))
            t_hi = max(t_lo, min(hi_s, p["gap_hi"]))
            dy = rng.uniform(t_lo, t_hi)
        ys.append(q6(ys[-1] + dy))
        rem = y_end - ys[-1]

    # 生成主干水平坐标（从 a0.x 平滑过渡到 a1.x，每步直距严格 <= MAX_BACKBONE_DX = 132.0）
    margin = max(62.0, p["cloud_w"] * 0.5 + 16.0)
    xs: list[float] = [float(a0["x"])]
    for step in range(1, n_hops):
        steps_left = n_hops - step
        prev_x = xs[-1]
        # 既要从 prev_x 一步可达 (<= 128px)，又要剩余 steps_left 步能到达 a1.x
        max_step = MAX_BACKBONE_DX - 4.0
        lo_x = max(margin, prev_x - max_step, float(a1["x"]) - steps_left * max_step)
        hi_x = min(W - margin, prev_x + max_step, float(a1["x"]) + steps_left * max_step)
        if lo_x > hi_x:
            nx = (lo_x + hi_x) * 0.5
        else:
            nx = rng.uniform(lo_x, hi_x)
        xs.append(q6(nx))

    clouds: list[dict[str, Any]] = [dict(a0)]
    cid_base = chunk_idx * 1000 + 2
    for step in range(1, n_hops):
        cy = ys[step]
        cx = xs[step]
        cp = altitude_params(cy, diff)
        clouds.append({
            "cid": cid_base,
            "x": cx, "y": cy, "w": q6(cp["cloud_w"]), "kind": "normal",
            "backbone": True, "vx": 0.0, "x_min": margin, "x_max": W - margin,
            "phase": 0, "broken": False, "used_catapult": False,
        })
        cid_base += 1

    stars: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    birds: list[dict[str, Any]] = []
    wonders: list[dict[str, Any]] = []

    # 2) 主干之外的丰富变化云与捷径云（每 1~2 层穿插 1 朵）
    no_items = "no_items" in mut_set
    star_mul = 2 if ("double_stars" in mut_set or "meteor_shower" in mut_set) else 1
    catapult_spawned = False

    for step in range(1, n_hops):
        cy = ys[step]
        bx = xs[step]
        cp = altitude_params(cy, diff)

        # 在主干云上方撒星星或道具
        if rng.random() < (0.52 if star_mul == 1 else 0.80):
            stars.append({"sid": cid_base * 10 + 1, "x": bx, "y": q6(cy + 30.0), "val": 25 * star_mul, "taken": False})
            if star_mul > 1 and rng.random() < 0.55:
                stars.append({"sid": cid_base * 10 + 2, "x": q6(max(24.0, min(W - 24.0, bx + rng.uniform(-24.0, 24.0)))),
                              "y": q6(cy + 56.0), "val": 25 * star_mul, "taken": False})

        if not no_items and chunk_idx >= 1:
            roll_it = rng.random()
            jet_p = 0.042 * cp["item_mul"]
            mag_p = 0.055 * cp["item_mul"]
            if roll_it < jet_p:
                items.append({"iid": cid_base * 10 + 3, "kind": "jetpack", "x": bx, "y": q6(cy + 28.0), "taken": False})
            elif roll_it < jet_p + mag_p:
                items.append({"iid": cid_base * 10 + 4, "kind": "magnet", "x": bx, "y": q6(cy + 28.0), "taken": False})

        # 在与主干错开的横向位置放变化云（不重叠、不破坏主干）
        side_x = bx + (145.0 if bx < W * 0.5 else -145.0) + rng.uniform(-35.0, 35.0)
        side_x = q6(max(56.0, min(W - 56.0, side_x)))
        side_y = q6(cy + rng.uniform(-16.0, 18.0))
        if abs(side_x - bx) < 74.0:
            side_x = q6(W - bx)

        # 挑选变化云类型
        if "all_spring" in mut_set and rng.random() < 0.72:
            kind = "spring"
        elif "fragile_day" in mut_set and rng.random() < 0.68:
            kind = "fragile"
        elif "moving_day" in mut_set and rng.random() < 0.72:
            kind = "moving"
        elif "storm_day" in mut_set and rng.random() < 0.48:
            kind = "storm"
        else:
            w_spr = 22
            w_mov = 24 + int(cp["hazard_p"] * 18)
            w_frg = 18 + int(cp["hazard_p"] * 22)
            w_stm = 8 + int(cp["hazard_p"] * 28) if chunk_idx >= 1 else 0
            w_rnb = 12 if "meteor_shower" in mut_set else 6
            w_bub = 5 if not no_items else 0
            w_cat = 3 if (not catapult_spawned and chunk_idx >= 4) else 0
            pool = (
                ("spring", w_spr), ("moving", w_mov), ("fragile", w_frg), ("storm", w_stm),
                ("rainbow", w_rnb), ("bubble", w_bub), ("catapult", w_cat),
            )
            tot_w = sum(w for _, w in pool)
            rpick = rng.uniform(0.0, float(tot_w))
            acc = 0.0
            kind = "spring"
            for kn, kw in pool:
                acc += kw
                if rpick <= acc:
                    kind = kn
                    break
        if kind == "catapult":
            catapult_spawned = True

        cw = q6(max(46.0, cp["cloud_w"] * (0.90 if kind in ("storm", "fragile") else 1.0)))
        vx = q6(cp["mov_spd"] * (1.0 if rng.random() < 0.5 else -1.0)) if kind == "moving" else 0.0
        clouds.append({
            "cid": cid_base,
            "x": side_x, "y": side_y, "w": cw, "kind": kind,
            "backbone": False, "vx": vx,
            "x_min": 52.0, "x_max": W - 52.0,
            "phase": rng.randint(0, 359),
            "broken": False, "used_catapult": False,
        })
        cid_base += 1

    # 3) 干扰鸟巡逻轨道（相位完全按 tick 计算，仅由区块种子决定）
    bird_chance = p["bird_p"] * (1.85 if "bird_flock" in mut_set else 1.0)
    max_birds = 3 if "bird_flock" in mut_set else 2
    if chunk_idx >= 1:
        for bslot in range(max_birds):
            if rng.random() < min(0.95, bird_chance * 0.52):
                by = q6(y_start + 120.0 + bslot * 210.0 + rng.uniform(-40.0, 40.0))
                spd = q6((108.0 + p["biome_idx"] * 18.0) * (1.22 if diff == "nightmare" else 1.0))
                dir_s = 1 if rng.random() < 0.5 else -1
                birds.append({
                    "bid": chunk_idx * 100 + bslot + 1,
                    "y": by, "spd": spd, "dir": dir_s,
                    "phase": rng.randint(0, 480),
                    "stunned": False,
                })

    # 4) 天空奇观图鉴（确定性刷新）
    for w_spec in SKY_WONDERS:
        if w_spec["min_chunk"] <= chunk_idx <= w_spec["max_chunk"]:
            wrng = _chunk_rng(seed_str, diff, f"wonder:{w_spec['id']}", 0)
            target_ck = wrng.randint(w_spec["min_chunk"], w_spec["max_chunk"])
            if target_ck == chunk_idx:
                wx = q6(wrng.uniform(76.0, W - 76.0))
                wy = q6(y_start + wrng.uniform(140.0, CHUNK_H - 120.0))
                wonders.append({
                    "wid": w_spec["id"], "x": wx, "y": wy,
                    "ico": w_spec["ico"], "name": w_spec["name"],
                    "col": w_spec["col"], "bonus": w_spec["bonus"], "taken": False,
                })

    return {
        "chunk_idx": chunk_idx,
        "clouds": clouds,
        "stars": stars,
        "items": items,
        "birds": birds,
        "wonders": wonders,
    }


def cloud_x_at_tick(c: dict[str, Any], tick: int) -> float:
    """移动云按 tick 计算的纯四则运算确定性三角波坐标（零三角函数、零漂移）。"""
    vx = float(c.get("vx", 0.0))
    if vx == 0.0:
        return float(c["x"])
    x_min = float(c.get("x_min", 52.0))
    x_max = float(c.get("x_max", W - 52.0))
    span = max(1.0, x_max - x_min)
    period = span * 2.0
    dist = (float(c["x"]) - x_min) + vx * (tick * FIXED_DT)
    rem = dist % period
    if rem <= span:
        return q6(x_min + rem)
    return q6(x_max - (rem - span))


def bird_pos_at_tick(bd: dict[str, Any], tick: int) -> tuple[float, float]:
    """干扰鸟按 tick 计算的纯四则运算水平巡逻坐标与方向。"""
    span = W + 64.0
    t_s = (tick + int(bd["phase"])) * FIXED_DT
    raw = (float(bd["spd"]) * t_s) % (span * 2.0)
    if bd["dir"] < 0:
        raw = (span * 2.0 - raw) % (span * 2.0)
    if raw <= span:
        return q6(-32.0 + raw), 1.0
    return q6(W + 32.0 - (raw - span)), -1.0


def storm_is_charged(c: dict[str, Any], tick: int, fast: bool = False) -> bool:
    """闪电乌云按 tick 计算的充能/雷击相位（纯整数取模）。"""
    cycle = 140 if fast else 200
    on_win = 92 if fast else 108
    return ((tick + int(c.get("phase", 0))) % cycle) < on_win


def crosswind_vx_at_tick(tick: int) -> float:
    """侧风词条周期性风向偏移（纯四则运算三角波，±78 px/s）。"""
    cycle = 480   # 8 秒一周期
    m = tick % cycle
    half = cycle // 2
    # -1.0 .. +1.0 .. -1.0
    if m < half:
        u = -1.0 + 2.0 * (m / half)
    else:
        u = 1.0 - 2.0 * ((m - half) / half)
    return q6(u * 78.0)


# ---------------------------------------------------------------- 云端跳跳乐 3.0 纯确定性核心
class CloudSim(DeterministicSimBase):
    """《云端跳跳乐 3.0》严格确定性 60Hz 物理核心（零 Qt）。"""

    GAME_KEY = "cloud"
    W, H = W, H
    GRAVITY = GRAVITY
    JUMP_VY = JUMP_VY
    SPRING_VY = SPRING_VY
    STORM_VY = STORM_VY

    def __init__(
        self,
        seed_str: str = "default",
        *,
        diff: str = "normal",
        daily_mode: bool = False,
        timed_mode: bool = False,
        mutators: list[str] | tuple[str, ...] | None = None,
        tower_idx: int | None = None,
        mode: str | None = None,
    ) -> None:
        self.diff = diff if diff in CLOUD_DIFF_CFG else "normal"
        self.daily_mode = bool(daily_mode)
        self.timed_mode = bool(timed_mode)
        self.mutators: list[str] = [str(m) for m in (mutators or []) if str(m) in CLOUD_MUTATOR_BY_ID]
        self._mut_set: set[str] = set(self.mutators)
        self.tower_idx: int | None = (
            int(tower_idx) if (tower_idx is not None and 0 <= int(tower_idx) < len(CLOUD_TOWER_LEVELS)) else None
        )
        self.no_flap = False
        self.time_left = 90.0 if self.timed_mode else 0.0
        if self.tower_idx is not None:
            lv = CLOUD_TOWER_LEVELS[self.tower_idx]
            self.diff = lv["diff"]
            seed_str = lv["seed"]
            self.mutators = list(lv["mutators"])
            self._mut_set = set(self.mutators)
            self.no_flap = bool(lv["no_flap"])
            self.timed_mode = False
            self.time_left = float(lv["time_limit"])

        run_mode = mode or ("tower" if self.tower_idx is not None else ("timed" if self.timed_mode else ("daily" if self.daily_mode else "endless")))
        cfg_dict: dict[str, Any] = {
            "diff": self.diff, "daily_mode": self.daily_mode, "timed_mode": self.timed_mode,
            "mutators": list(self.mutators), "tower_idx": self.tower_idx,
        }
        super().__init__(seed_str=seed_str, tick_rate=TICK_RATE, mode=run_mode, cfg=cfg_dict)

        dcfg = CLOUD_DIFF_CFG[self.diff]
        self.dcfg = dcfg
        self.running = True
        self.game_over = False
        self.victory = False
        self.death_cause = ""
        self.events: list[dict[str, Any]] = []
        self.collect_events = True

        # 玩家物理状态（world_y 向上为正；vy 向上为正）
        self.px = q6(W * 0.5)
        self.py = q6(68.0)             # 脚底高度（位于初始锚点云 y=42 上方）
        self.vx = 0.0
        self.vy = q6(-JUMP_VY)         # 向上初速 +490
        self.cam_y = 0.0               # 视口底部对应的 world_y
        self.max_alt = 0.0             # 历史最高海拔（px）
        self.biome_idx = 0

        # 实时按键状态（按 tick 确定性推进）
        self.hold_l = False
        self.hold_r = False
        self.aim_target_x: float | None = None

        # 救命手段与手感状态
        self.coyote_ticks = 0
        self.flap_ready = not self.no_flap
        self.flap_cd = 0.0
        self.flap_used = 0
        self.shield = 0                # 最多 1 层泡泡护盾
        self.bottom_rescue_left = int(dcfg["bottom_rescue"])
        self.bottom_rescues_used = 0
        self.jet_s = 0.0
        self.rainbow_s = 0.0
        self.mag_s = 0.0
        self.fever_s = 0.0
        self.fever_count = 0
        self.combo = 0
        self.max_combo = 0
        self._last_cloud_cid = 1
        self.squash_t = 0.0            # 视觉挤压拉伸计时
        self.wrap_flash_t = 0.0        # 穿屏残影计时

        # 分数细项（与 2.0 record_cloud_score 完全兼容）
        self.height_pts = 0
        self.star_pts = 0
        self.bonus_pts = 0
        self.stars_got = 0
        self.birds_stomped = 0
        self.wonders_found: list[str] = []
        self.score = 0

        # 幽灵轨迹（每 3 tick 记一次 [tick, int(px), int(py)]）
        self.ghost_trace: list[list[int]] = [[0, int(self.px), int(self.py)]]

        # 区块缓存：chunk_idx -> chunk dict
        self.chunks: dict[int, dict[str, Any]] = {}
        self._ensure_chunks_around(0.0)

    def _emit(self, ev_type: str, **kw: Any) -> None:
        if self.collect_events:
            kw["type"] = ev_type
            self.events.append(kw)

    def drain_events(self) -> list[dict[str, Any]]:
        out = self.events
        self.events = []
        return out

    def _ensure_chunks_around(self, ref_y: float) -> None:
        lo_ck = max(0, int((ref_y - 120.0) // CHUNK_H))
        hi_ck = int((ref_y + H + 900.0) // CHUNK_H)
        for ck in range(lo_ck, hi_ck + 1):
            if ck not in self.chunks:
                self.chunks[ck] = generate_chunk(self.seed_str, self.diff, ck, self.mutators)
        # 清理远低于视口的旧区块以节省内存
        drop_below = max(0, lo_ck - 2)
        for ck in list(self.chunks.keys()):
            if ck < drop_below:
                self.chunks.pop(ck, None)

    def active_chunks(self) -> list[dict[str, Any]]:
        return [self.chunks[k] for k in sorted(self.chunks.keys())]

    # ---------------------------------------------------------------- 玩家操作（记入回放）
    def _handle_action(self, op: str, args: Any) -> bool:
        if op == "in":
            # args = int bitmask: bit0=hold_l, bit1=hold_r
            mask = int(args or 0)
            self.hold_l = bool(mask & 1)
            self.hold_r = bool(mask & 2)
            self.aim_target_x = None
            return True
        if op == "aim":
            self.aim_target_x = None if args is None else max(8.0, min(W - 8.0, float(args)))
            return True
        if op == "flap":
            return self._do_flap()
        return False

    def set_move_input(self, hold_l: bool, hold_r: bool) -> bool:
        mask = (1 if hold_l else 0) | (2 if hold_r else 0)
        cur_mask = (1 if self.hold_l else 0) | (2 if self.hold_r else 0)
        if mask == cur_mask and self.aim_target_x is None:
            return False
        return self.apply_action("in", mask)

    def set_aim_x(self, x: float | None) -> bool:
        qv = None if x is None else int(round(max(8.0, min(W - 8.0, float(x)))))
        if qv == self.aim_target_x:
            return False
        return self.apply_action("aim", qv)

    def trigger_flap(self) -> bool:
        return self.apply_action("flap", None)

    def _do_flap(self) -> bool:
        if not self.running or self.finished or self.no_flap:
            return False
        if not self.flap_ready or self.flap_cd > 0.0 or self.jet_s > 0.0 or self.rainbow_s > 0.0:
            return False
        p = altitude_params(self.py, self.diff)
        self.flap_ready = False
        self.flap_cd = p["flap_cd"]
        self.flap_used += 1
        # 小幅微升/止坠，不能替代正常踩云
        self.vy = q6(max(self.vy + p["flap_vy"] * 0.65, p["flap_vy"]))
        if self.hold_l and not self.hold_r:
            self.px = q6(self.px - 18.0)
        elif self.hold_r and not self.hold_l:
            self.px = q6(self.px + 18.0)
        self._wrap_or_clamp_x()
        self.squash_t = 0.85
        self._emit("flap", x=self.px, y=self.py)
        self._emit("sfx", kind="jump", vol=0.45)
        return True

    def _wrap_or_clamp_x(self) -> None:
        if "no_wrap" in self._mut_set:
            if self.px < 14.0:
                self.px = 14.0
                if self.vx < 0:
                    self.vx = -self.vx * 0.4
            elif self.px > W - 14.0:
                self.px = W - 14.0
                if self.vx > 0:
                    self.vx = -self.vx * 0.4
        else:
            if self.px < 0.0:
                self.px = q6(self.px + W)
                self.wrap_flash_t = 0.25
                if self.aim_target_x is not None:
                    self.aim_target_x = self.px
            elif self.px > W:
                self.px = q6(self.px - W)
                self.wrap_flash_t = 0.25
                if self.aim_target_x is not None:
                    self.aim_target_x = self.px

    def _bump_combo(self, inc: int = 1) -> None:
        if self.jet_s > 0.0:
            return
        self.combo += inc
        if self.combo > self.max_combo:
            self.max_combo = self.combo
        if self.combo >= 12 and self.fever_s <= 0.0:
            self.fever_s = 5.0
            self.fever_count += 1
            self.mag_s = max(self.mag_s, 4.5)
            self._emit("text", x=W * 0.5, y=self.cam_y + H * 0.62, t="🌟 星海狂热 FEVER ×1.6!", col="#FFD43B", big=True)
            self._emit("sfx", kind="fever", vol=0.85)

    def _update_score(self) -> None:
        self.height_pts = int(self.max_alt * 0.35)
        self.score = int(self.height_pts * self.dcfg["mul"]) + self.star_pts + self.bonus_pts

    def _check_tower_goal(self) -> None:
        if self.tower_idx is None or self.finished:
            return
        lv = CLOUD_TOWER_LEVELS[self.tower_idx]
        gt, gv = lv["goal_type"], lv["goal_val"]
        won = (
            (gt == "height" and self.max_alt >= gv)
            or (gt == "stars" and self.stars_got >= gv)
            or (gt == "stomp" and self.birds_stomped >= gv)
        )
        if won:
            self.victory = True
            self.finished = True
            self.running = False
            self._update_score()
            self._emit("sfx", kind="win", vol=0.9)
            self._emit("victory", score=self.score, alt=int(self.max_alt))

    def _finish_gameover(self, cause: str) -> None:
        self.death_cause = cause
        self.game_over = True
        self.finished = True
        self.running = False
        self._update_score()
        self._emit("sfx", kind="lose", vol=0.75)
        self._emit("gameover", score=self.score, alt=int(self.max_alt), cause=cause)

    # ---------------------------------------------------------------- 单帧 60Hz 物理步进
    def _step_one_tick(self) -> None:
        if not self.running or self.finished:
            return
        dt = FIXED_DT
        if self.flap_cd > 0.0:
            self.flap_cd = max(0.0, q6(self.flap_cd - dt))
        if self.mag_s > 0.0:
            self.mag_s = max(0.0, q6(self.mag_s - dt))
        if self.fever_s > 0.0:
            self.fever_s = max(0.0, q6(self.fever_s - dt))
        if self.squash_t > 0.0:
            self.squash_t = max(0.0, q6(self.squash_t - dt * 4.5))
        if self.wrap_flash_t > 0.0:
            self.wrap_flash_t = max(0.0, q6(self.wrap_flash_t - dt))
        if self.coyote_ticks > 0:
            self.coyote_ticks -= 1

        # 计时器（限时冲刺 90s / 挑战塔限时）
        if self.timed_mode or self.tower_idx is not None:
            self.time_left = max(0.0, q6(self.time_left - dt))
            if self.time_left <= 0.0:
                if self.timed_mode:
                    self._finish_gameover("timeout")
                else:
                    self._finish_gameover("tower_timeout")
                return

        # 水平移动（键盘左右 或 鼠标目标跟随 + 侧风词条）
        dir_x = (1.0 if self.hold_r else 0.0) - (1.0 if self.hold_l else 0.0)
        if dir_x != 0.0:
            self.vx = q6(dir_x * MOVE_VX)
        elif self.aim_target_x is not None:
            dx_aim = self.aim_target_x - self.px
            if "no_wrap" not in self._mut_set:
                if dx_aim > W * 0.5:
                    dx_aim -= W
                elif dx_aim < -W * 0.5:
                    dx_aim += W
            self.vx = q6(max(-MOVE_VX, min(MOVE_VX, dx_aim * 15.0)))
        else:
            self.vx = q6(self.vx * 0.78)

        wind_vx = crosswind_vx_at_tick(self.tick) if "crosswind" in self._mut_set else 0.0
        self.px = q6(self.px + (self.vx + wind_vx) * dt)
        self._wrap_or_clamp_x()

        # 垂直运动（喷气 / 彩虹冲刺 / 重力下落）
        prev_y = self.py
        grav = GRAVITY * (0.76 if "low_grav" in self._mut_set else 1.0)
        if self.jet_s > 0.0:
            self.jet_s = max(0.0, q6(self.jet_s - dt))
            self.vy = q6(-JET_VY)
            self.py = q6(self.py + self.vy * dt)
        elif self.rainbow_s > 0.0:
            self.rainbow_s = max(0.0, q6(self.rainbow_s - dt))
            self.vy = q6(-RAINBOW_VY)
            self.py = q6(self.py + self.vy * dt)
        else:
            self.vy = q6(self.vy - grav * dt)
            self.py = q6(self.py + self.vy * dt)

        self._ensure_chunks_around(max(self.cam_y, self.py))

        # 仅扫描视口附近区块
        min_ck = max(0, int((self.cam_y - 80.0) // CHUNK_H))
        max_ck = int((self.cam_y + H + 140.0) // CHUNK_H)
        near_chunks = [self.chunks[k] for k in range(min_ck, max_ck + 1) if k in self.chunks]

        # 1) 下落踩云判定（vy <= 0，含土狼微容错）
        if self.vy <= 0.0 and self.jet_s <= 0.0 and self.rainbow_s <= 0.0:
            hit_c = None
            hit_cx = 0.0
            for ch in near_chunks:
                for c in ch["clouds"]:
                    if c["broken"]:
                        continue
                    cy = float(c["y"])
                    # 从云上方穿过云面
                    if prev_y >= cy - 10.0 and self.py <= cy + 8.0:
                        cx = cloud_x_at_tick(c, self.tick)
                        if abs(self.px - cx) <= float(c["w"]) * 0.5 + 14.0:
                            hit_c = c
                            hit_cx = cx
                            break
                if hit_c is not None:
                    break

            if hit_c is not None:
                kind = hit_c["kind"]
                cid = int(hit_c["cid"])
                is_new_cloud = (cid != self._last_cloud_cid)
                self._last_cloud_cid = cid
                self.coyote_ticks = COYOTE_TICKS

                if kind == "storm" and storm_is_charged(hit_c, self.tick, fast=("storm_day" in self._mut_set)):
                    if self.shield > 0:
                        self.shield = 0
                        self.py = q6(float(hit_c["y"]) + 4.0)
                        self.vy = q6(-JUMP_VY)
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 16.0, t="🫧 护盾挡下雷击!", col="#66D9E8", big=True)
                        self._emit("sfx", kind="pop", vol=0.75)
                    elif self.dcfg["storm_lethal"]:
                        self.combo = 0
                        self.vy = q6(-220.0)
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 16.0, t="⛈️ 雷击坠落!", col="#FF6B6B", big=True)
                        self._emit("sfx", kind="hurt", vol=0.85)
                    else:
                        self.combo = 0
                        self.py = q6(float(hit_c["y"]) + 4.0)
                        self.vy = q6(-STORM_VY)
                        self.star_pts = max(0, self.star_pts - 15)
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 16.0, t="⚡ -15", col="#FF6B6B")
                        self._emit("sfx", kind="hurt", vol=0.7)
                else:
                    self.py = q6(float(hit_c["y"]) + 4.0)
                    self.squash_t = 1.0
                    if is_new_cloud:
                        if not self.no_flap:
                            self.flap_ready = True
                        self._bump_combo(1)
                    if kind == "spring":
                        self.vy = q6(-SPRING_VY)
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 18.0, t="🚀 蹦床冲4层!", col="#FFD43B")
                        self._emit("sfx", kind="boost", vol=0.78)
                    elif kind == "fragile":
                        self.vy = q6(-JUMP_VY)
                        hit_c["broken"] = True
                        self._emit("break", x=hit_cx, y=hit_c["y"])
                        self._emit("sfx", kind="pop", vol=0.68)
                    elif kind == "rainbow":
                        self.rainbow_s = 0.85
                        self.vy = q6(-RAINBOW_VY)
                        self.bonus_pts += int(45 * self.dcfg["mul"])
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 20.0, t="🌈 彩虹加速!", col="#F783AC", big=True)
                        self._emit("sfx", kind="boost", vol=0.82)
                    elif kind == "bubble":
                        self.vy = q6(-JUMP_VY)
                        if self.shield < 1:
                            self.shield = 1
                            self._emit("text", x=hit_cx, y=hit_c["y"] + 18.0, t="🫧 获得泡泡护盾!", col="#66D9E8")
                        self._emit("sfx", kind="coin", vol=0.7)
                    elif kind == "catapult" and not hit_c["used_catapult"]:
                        hit_c["used_catapult"] = True
                        self.vy = q6(-CATAPULT_VY)
                        self.bonus_pts += int(60 * self.dcfg["mul"])
                        self._emit("text", x=hit_cx, y=hit_c["y"] + 20.0, t="☁️ 蓄力直冲云霄!", col="#74C0FC", big=True)
                        self._emit("sfx", kind="fever", vol=0.88)
                    else:
                        self.vy = q6(-JUMP_VY)
                        self._emit("sfx", kind="jump", vol=0.52)

        # 2) 干扰鸟碰撞与踩头反杀
        pet_cy = self.py + 18.0
        for ch in near_chunks:
            for bd in ch["birds"]:
                if bd["stunned"]:
                    continue
                bx, _bdir = bird_pos_at_tick(bd, self.tick)
                by = float(bd["y"])
                dx_b, dy_b = self.px - bx, pet_cy - by
                if dx_b * dx_b + dy_b * dy_b < 30.0 * 30.0:
                    if self.jet_s > 0.0 or self.rainbow_s > 0.0:
                        bd["stunned"] = True
                        pts = int(40 * self.dcfg["mul"])
                        self.bonus_pts += pts
                        self.birds_stomped += 1
                        self._emit("text", x=bx, y=by + 12.0, t=f"🐦 撞飞 +{pts}!", col="#FFD43B")
                        self._emit("sfx", kind="pop", vol=0.75)
                    elif self.vy < 0.0 and prev_y >= by - 4.0:
                        # 踩头反杀！超高二段弹跳 + 额外加分
                        bd["stunned"] = True
                        self.vy = q6(-STOMP_VY)
                        if not self.no_flap:
                            self.flap_ready = True
                        f_mul = 1.6 if self.fever_s > 0.0 else 1.0
                        pts = int(round(65 * self.dcfg["mul"] * f_mul))
                        self.bonus_pts += pts
                        self.birds_stomped += 1
                        self._bump_combo(2)
                        self.squash_t = 1.0
                        self._emit("text", x=bx, y=by + 16.0, t=f"💥 踩头反杀 +{pts}!", col="#FFD43B", big=True)
                        self._emit("sfx", kind="combo", vol=0.85)
                    elif self.shield > 0:
                        bd["stunned"] = True
                        self.shield = 0
                        self._emit("text", x=bx, y=by + 14.0, t="🫧 护盾挡下干扰鸟!", col="#66D9E8")
                        self._emit("sfx", kind="pop", vol=0.75)
                    else:
                        bd["stunned"] = True
                        self.combo = 0
                        self.vy = q6(min(self.vy, -195.0))
                        self.star_pts = max(0, self.star_pts - 20)
                        self._emit("text", x=bx, y=by + 14.0, t="🐦 被撞晕!", col="#FF6B6B")
                        self._emit("sfx", kind="hurt", vol=0.8)

        # 3) 道具与星星与奇观收集
        star_rad = 68.0 if (self.jet_s > 0.0 or self.rainbow_s > 0.0) else 32.0
        mag_active = (self.mag_s > 0.0 or self.fever_s > 0.0)
        f_mul = 1.6 if self.fever_s > 0.0 else 1.0
        for ch in near_chunks:
            for it in ch["items"]:
                if it["taken"]:
                    continue
                dx_i, dy_i = self.px - float(it["x"]), pet_cy - float(it["y"])
                if dx_i * dx_i + dy_i * dy_i < 36.0 * 36.0:
                    it["taken"] = True
                    if it["kind"] == "jetpack":
                        self.jet_s = 1.55
                        self._emit("text", x=it["x"], y=it["y"] + 12.0, t="🪽 喷气冲天!", col="#FFD43B", big=True)
                        self._emit("sfx", kind="boost", vol=0.85)
                    elif it["kind"] == "magnet":
                        self.mag_s = 6.0
                        self._emit("text", x=it["x"], y=it["y"] + 12.0, t="🧲 星星磁铁!", col="#FF6B8A")
                        self._emit("sfx", kind="magnet", vol=0.8)

            for s in ch["stars"]:
                if s["taken"]:
                    continue
                sx, sy = float(s["x"]), float(s["y"])
                dx_s, dy_s = self.px - sx, pet_cy - sy
                d2 = dx_s * dx_s + dy_s * dy_s
                if mag_active and 4.0 < d2 < 185.0 * 185.0:
                    # 纯四则近似吸附（用牛顿 1 步或按 L1 归一化保持零三角函数）
                    inv = 1.0 / (abs(dx_s) + abs(dy_s) + 1e-6)
                    s["x"] = q6(sx + dx_s * inv * 360.0 * dt)
                    s["y"] = q6(sy + dy_s * inv * 360.0 * dt)
                    dx_s, dy_s = self.px - float(s["x"]), pet_cy - float(s["y"])
                    d2 = dx_s * dx_s + dy_s * dy_s
                if d2 < star_rad * star_rad:
                    s["taken"] = True
                    pts = int(round(int(s["val"]) * self.dcfg["mul"] * f_mul))
                    self.star_pts += pts
                    self.stars_got += 1
                    self._bump_combo(1)
                    self._emit("text", x=s["x"], y=s["y"] + 10.0, t=f"⭐ +{pts}", col="#FFD43B")
                    self._emit("sfx", kind="coin", vol=0.62)

            for wd in ch["wonders"]:
                if wd["taken"]:
                    continue
                dx_w, dy_w = self.px - float(wd["x"]), pet_cy - float(wd["y"])
                if dx_w * dx_w + dy_w * dy_w < 44.0 * 44.0:
                    wd["taken"] = True
                    wid = str(wd["wid"])
                    if wid not in self.wonders_found:
                        self.wonders_found.append(wid)
                    pts = int(round(int(wd["bonus"]) * self.dcfg["mul"]))
                    self.bonus_pts += pts
                    self._emit("wonder", wid=wid, name=wd["name"], ico=wd["ico"], bonus=pts)
                    self._emit("text", x=wd["x"], y=wd["y"] + 16.0, t=f"{wd['ico']} 奇观「{wd['name']}」 +{pts}!", col=wd["col"], big=True)
                    self._emit("sfx", kind="fever", vol=0.9)

        # 4) 镜头上移与空域突破奖励
        target_cam = self.py - H * 0.54
        if target_cam > self.cam_y:
            self.cam_y = q6(target_cam)
        if self.py > self.max_alt:
            self.max_alt = q6(self.py)
            new_bi = biome_index_for_alt(self.max_alt)
            if new_bi > self.biome_idx:
                for bstep in range(self.biome_idx + 1, new_bi + 1):
                    b_info = SKY_BIOMES[bstep]
                    b_pts = int(round(int(b_info["bonus"]) * self.dcfg["mul"]))
                    self.bonus_pts += b_pts
                    self._emit("biome", idx=bstep, name=b_info["name"], bonus=b_pts)
                    self._emit("sfx", kind="win", vol=0.82)
                self.biome_idx = new_bi

        self._update_score()
        if self.tick % 3 == 0:
            self.ghost_trace.append([self.tick, int(self.px), int(self.py)])

        self._check_tower_goal()
        if self.finished:
            return

        # 5) 掉底判定（仅普通难度且持有护盾/托举额度允许 1 次不可刷新掉底托举；困难/噩梦 = 0）
        if self.py < self.cam_y - 46.0:
            if self.bottom_rescue_left > 0:
                self.bottom_rescue_left -= 1
                self.bottom_rescues_used += 1
                self.py = q6(self.cam_y + 24.0)
                self.vy = q6(-SPRING_VY * 0.92)
                self.combo = 0
                self._emit("text", x=self.px, y=self.cam_y + 70.0, t="🫧 泡泡托举救命! (每局仅1次)", col="#66D9E8", big=True)
                self._emit("sfx", kind="boost", vol=0.85)
            else:
                self._finish_gameover("fall")

    def race_snapshot(self) -> dict[str, Any]:
        return {
            "x": int(self.px), "y": int(self.py), "alt": int(self.max_alt),
            "score": int(self.score), "over": bool(self.game_over),
        }

    def snapshot_for_hash(self) -> dict[str, Any]:
        return {
            "tick": self.tick, "score": self.score, "max_alt": round(self.max_alt, 2),
            "px": round(self.px, 3), "py": round(self.py, 3), "vy": round(self.vy, 3),
            "stars": self.stars_got, "stomps": self.birds_stomped,
            "shield": self.shield, "over": self.game_over, "win": self.victory,
        }


def make_cloud_sim(seed_str: str, cfg: dict[str, Any]) -> CloudSim:
    c = cfg if isinstance(cfg, dict) else {}
    return CloudSim(
        seed_str=str(seed_str),
        diff=str(c.get("diff") or "normal"),
        daily_mode=bool(c.get("daily_mode", False)),
        timed_mode=bool(c.get("timed_mode", False)),
        mutators=list(c.get("mutators") or ()),
        tower_idx=c.get("tower_idx"),
        mode=str(c.get("mode") or "") or None,
    )


def build_ghost_trace_from_replay(replay_obj) -> list[list[int]]:
    """将任意一条云端跳跳乐回放复现为幽灵轨迹 [[tick, x, world_y], ...]。"""
    from .arcade_common.replay import ReplayData, ReplayPlayer
    rep = replay_obj if isinstance(replay_obj, ReplayData) else ReplayData.from_dict(replay_obj)
    if rep is None or rep.game != "cloud":
        return []
    sim = make_cloud_sim(rep.seed, dict(rep.cfg))
    sim.collect_events = False
    player = ReplayPlayer(sim, rep)
    player.run_to_end()
    return sim.ghost_trace
