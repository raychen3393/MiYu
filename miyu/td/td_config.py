"""
《🥕 萌宠保卫战 3.0》集中数值配置（严格零 Qt 依赖）。
所有炮塔、3 级分支进化、8 组相邻羁绊、难度、波次、宝箱、控制与评分参数均在此文件集中定义。
"""
from __future__ import annotations

import math

from ..arcade_common.determinism import canonical_json, seed_hex, seed_u64
from ..arcade_common.mutators import (
    MutatorSpec,
    daily_challenge_seed,
    day_key,
    iso_week_key,
    select_mutators,
    weekly_challenge_seed,
)

TILE = 48
COLS, ROWS = 12, 7
HUD_H = 34
TICK_RATE = 30
MAX_WAVES = 10

# ---------------------------------------------------------------- 3 档难度配置
# 注意：保持 nightmare 初始金 200 与 2.0 兼容；经无头平衡模拟器校准 3.0 血量/金币/节奏曲线
TD_DIFF_CFG: dict[str, dict] = {
    "normal": {
        "gold": 280, "hearts": 10, "hp_mul": 1.25, "spd_mul": 1.00,
        "spawn_mul": 1.00, "wave_gap": 3.5, "mul": 1.0, "kill_gold_mul": 1.00,
    },
    "hard": {
        "gold": 230, "hearts": 5, "hp_mul": 1.80, "spd_mul": 1.12,
        "spawn_mul": 0.86, "wave_gap": 2.8, "mul": 1.5, "kill_gold_mul": 1.12,
    },
    "nightmare": {
        "gold": 200, "hearts": 3, "hp_mul": 2.48, "spd_mul": 1.22,
        "spawn_mul": 0.76, "wave_gap": 2.4, "mul": 2.0, "kill_gold_mul": 1.22,
    },
}

# ---------------------------------------------------------------- 3 张 2.5D 地图定义
TD_MAPS: list[dict] = [
    {
        "id": "meadow",
        "name": "🌿 阳光草坪",
        "bg0": "#C6F6B2", "bg1": "#8CE99A", "dark0": "#1C2E24", "dark1": "#15231C",
        "path_col": "#F6DFB5", "path_edge": "#D4AE74",
        "waypoints": [(0, 1), (9, 1), (9, 3), (2, 3), (2, 5), (11, 5)],
        "obstacles": [
            (4, 2, "carrot"), (7, 2, "cookie"), (5, 4, "chest"), (8, 4, "carrot"),
            (1, 4, "cookie"), (10, 2, "chest"), (6, 0, "carrot"), (4, 6, "cookie"),
        ],
    },
    {
        "id": "beach",
        "name": "🏖️ 奶油海滩",
        "bg0": "#FFF3BF", "bg1": "#FFD8A8", "dark0": "#2D251C", "dark1": "#221C15",
        "path_col": "#A5D8FF", "path_edge": "#4DABF7",
        "waypoints": [(0, 5), (3, 5), (3, 1), (8, 1), (8, 5), (11, 5)],
        "obstacles": [
            (1, 2, "chest"), (5, 3, "carrot"), (6, 3, "chest"), (5, 5, "cookie"),
            (6, 5, "carrot"), (10, 2, "cookie"), (1, 3, "carrot"), (10, 3, "chest"),
        ],
    },
    {
        "id": "star",
        "name": "🌌 星空花园",
        "bg0": "#D0BFFF", "bg1": "#9775FA", "dark0": "#1A1833", "dark1": "#121024",
        "path_col": "#FFE066", "path_edge": "#F08C00",
        "waypoints": [(0, 3), (2, 3), (2, 1), (10, 1), (10, 5), (4, 5), (4, 3), (8, 3)],
        "obstacles": [
            (6, 2, "chest"), (7, 4, "chest"), (1, 1, "carrot"), (1, 5, "cookie"),
            (6, 0, "cookie"), (8, 6, "carrot"), (11, 3, "chest"), (3, 6, "cookie"),
        ],
    },
]

OBSTACLE_CFG: dict[str, dict] = {
    "carrot": {"hp": 130, "gold": 65, "name": "大萝卜"},
    "cookie": {"hp": 170, "gold": 95, "name": "曲奇饼"},
    "chest":  {"hp": 220, "gold": 140, "name": "神秘宝箱"},
}

# ---------------------------------------------------------------- 平衡修正核心常量
# 1. Boss 冰封破冰：无金币，给予 3s 解冻怒气(+30%攻速)
BOSS_FREEZE_DURATION = 8.0
UNFREEZE_RAGE_SECS = 3.0
UNFREEZE_RAGE_RATE = 1.30

# 2. 水豚经济递减与无尽波次上限
CAPY_DECAY: tuple[float, ...] = (1.00, 0.75, 0.55, 0.40)
CAPY_ENDLESS_WAVE_CAP = 220

# 3. 宝箱奖励池（降低开局强度方差）
CHEST_REWARD_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("tower", 25),   # 隐藏 Lv.1 炮塔（不含水豚）
    ("gold", 35),    # 额外金币 +110
    ("ult_cd", 20),  # 双大招冷却 -10s
    ("haste", 20),   # 全场炮塔 8s 攻速 +20%
)
CHEST_TOWER_POOL: tuple[str, ...] = ("cat", "penguin", "fox", "shiba", "owl", "bunny")
CHEST_EXTRA_GOLD = 110
CHEST_ULT_REDUCE = 10.0
CHEST_HASTE_SECS = 8.0
CHEST_HASTE_RATE = 1.20

# 4. 控制效果规范（减速取高不叠加；硬控递减；Boss 受控减半）
CC_DIMINISH: tuple[float, ...] = (1.00, 0.60, 0.35, 0.00)
CC_IMMUNE_SECS = 5.0
BOSS_CC_SCALE = 0.50

# 5. 双大招冷却与持续（3.0 校准，避免与超导爆发过强）
ULT_FREEZE_CD = 28.0
ULT_FREEZE_DUR = 4.5
ULT_FREEZE_SLOW = 0.70

ULT_RAGE_CD = 32.0
ULT_RAGE_DUR = 6.0
ULT_RAGE_RATE = 1.65

# 6. 2.0 回归兼容参数（仅用于 legacy_v2 回归测试）
LEGACY_V2_CFG = {
    "freeze_cd": 24.0, "freeze_dur": 5.0, "freeze_slow": 0.75,
    "rage_cd": 28.0, "rage_dur": 7.0, "rage_rate": 2.00,
    "unfreeze_gold": 15, "chest_tower_prob": 0.38,
}

# 7. 炮塔出售返还比例
SELL_REFUND_RATIO = 0.75

# ---------------------------------------------------------------- 8 种炮塔与 16 个 3 级分支
# place: "grass" (空地) | "path" (路径格，蜂蜜熊专属)
TD_TOWERS: list[dict] = [
    {
        "id": "cat", "ico": "🐱", "name": "泡泡猫", "place": "grass", "col": "#FFB3C6",
        "desc": "高速单体 · 3级可选连珠三发或穿透狙击",
        "cost": 80, "up": (110, 170),
        "rng": (122, 140, 155), "dmg": (20, 34, 26), "cd": (0.48, 0.40, 0.42),
        "branches": {
            "a": {
                "id": "rapid", "name": "连珠猫", "ico": "🫧", "col": "#FF8FAB",
                "desc": "攻速大幅提升，满级三连发（高频率吃鼓手/暴击）",
                "rng": 155, "dmg": 26, "cd": 0.42, "shots": 3,
            },
            "b": {
                "id": "sniper", "name": "狙击猫", "ico": "🎯", "col": "#E64980",
                "desc": "245 超远射程，子弹穿透 2 怪，对精英/Boss 必暴击 1.6×",
                "rng": 245, "dmg": 125, "cd": 0.85, "pierce": 2, "elite_crit": 1.60,
            },
        },
    },
    {
        "id": "penguin", "ico": "🐧", "name": "冰霜企鹅", "place": "grass", "col": "#74C0FC",
        "desc": "范围雪花减速 · 3级可选强减速暴风雪或概率冻结冰晶",
        "cost": 100, "up": (130, 180),
        "rng": (118, 136, 160), "dmg": (14, 24, 38), "cd": (0.95, 0.85, 0.78),
        "splash": (54, 62, 88), "slow": (0.38, 0.46, 0.58), "slow_dur": (2.2, 2.4, 2.8),
        "branches": {
            "a": {
                "id": "blizzard", "name": "暴风雪企鹅", "ico": "🌨️", "col": "#4DABF7",
                "desc": "超大减速范围(88px)与 58% 强力减速(2.8s)",
                "rng": 162, "dmg": 38, "cd": 0.78, "splash": 88, "slow": 0.58, "slow_dur": 2.8,
            },
            "b": {
                "id": "crystal", "name": "冰晶企鹅", "ico": "🧊", "col": "#3BC9DB",
                "desc": "更高伤害，命中 28% 概率冻结敌人 0.8s（遵守递减）",
                "rng": 156, "dmg": 44, "cd": 0.76, "splash": 66, "slow": 0.48, "slow_dur": 2.4,
                "freeze_chance": 0.28, "freeze_dur": 0.8,
            },
        },
    },
    {
        "id": "fox", "ico": "🦊", "name": "烈焰狐", "place": "grass", "col": "#FF922B",
        "desc": "火球溅射 · 3级可选熔岩火圈或三火球九尾",
        "cost": 130, "up": (160, 220),
        "rng": (128, 146, 164), "dmg": (32, 54, 84), "cd": (1.15, 1.02, 0.92),
        "splash": (56, 66, 76),
        "branches": {
            "a": {
                "id": "lava", "name": "熔岩狐", "ico": "🌋", "col": "#E8590C",
                "desc": "爆炸处留下 3s 熔岩火圈（半径54，32 DPS 持续灼烧）",
                "rng": 164, "dmg": 84, "cd": 0.92, "splash": 74,
                "lava_dur": 3.0, "lava_rad": 54.0, "lava_dps": 32.0,
            },
            "b": {
                "id": "ninetail", "name": "九尾狐", "ico": "🔥", "col": "#FF6B6B",
                "desc": "一次齐射 3 枚火球（锁定多目标并分别溅射）",
                "rng": 168, "dmg": 42, "cd": 0.95, "splash": 48, "multi": 3,
            },
        },
    },
    {
        "id": "capy", "ico": "🍊", "name": "水豚太阳", "place": "grass", "col": "#FFD43B",
        "desc": "360°光波+每波产金（多座递减）· 3级可选招财或烈日光环",
        "cost": 120, "up": (150, 210),
        "rng": (108, 124, 146), "dmg": (16, 28, 46), "cd": (1.10, 0.98, 0.86),
        "wave_gold": (24, 40, 72),
        "branches": {
            "a": {
                "id": "fortune", "name": "招财水豚", "ico": "🪙", "col": "#FCC419",
                "desc": "每波基础产金提至 72 金（攻击力偏低，专注运营）",
                "rng": 138, "dmg": 34, "cd": 0.92, "wave_gold": 72,
            },
            "b": {
                "id": "solaris", "name": "烈日水豚", "ico": "☀️", "col": "#FFA94D",
                "desc": "大范围高伤光波(62)，并给相邻炮塔 +10% 攻速",
                "rng": 156, "dmg": 62, "cd": 0.82, "wave_gold": 46, "aura_speed": 0.10,
            },
        },
    },
    {
        "id": "shiba", "ico": "🐕", "name": "雷电柴犬", "place": "grass", "col": "#B197FC",
        "desc": "超远连锁闪电 · 3级可选 6 跳雷暴或 2× 破盾电磁",
        "cost": 150, "up": (190, 260),
        "rng": (168, 192, 220), "dmg": (28, 48, 74), "cd": (1.05, 0.92, 0.82),
        "jumps": (2, 3, 6), "jump_decay": 0.82,
        "branches": {
            "a": {
                "id": "storm", "name": "雷暴柴犬", "ico": "⛈️", "col": "#9775FA",
                "desc": "链跳次数 +3（共 6 跳），衰减更低，群体清怪利器",
                "rng": 220, "dmg": 74, "cd": 0.82, "jumps": 6, "jump_decay": 0.85,
            },
            "b": {
                "id": "emp", "name": "电磁柴犬", "ico": "🧲", "col": "#7950F2",
                "desc": "对护盾伤害 ×2.0，命中后目标 3s 内无法回盾",
                "rng": 225, "dmg": 82, "cd": 0.84, "jumps": 3, "jump_decay": 0.84,
                "shield_mul": 2.0, "shield_lock": 3.0,
            },
        },
    },
    {
        "id": "bunny", "ico": "🐰", "name": "鼓手兔", "place": "grass", "col": "#F783AC",
        "desc": "纯辅助：相邻炮塔攻速 +15%/+20% · 配水豚可扩至 2 格",
        "cost": 110, "up": (140, 190),
        "rng": (68, 68, 68), "dmg": (0, 0, 0), "cd": (1.0, 1.0, 1.0),
        "aura_speed": (0.15, 0.20, 0.28),
        "branches": {
            "a": {
                "id": "carnival", "name": "狂欢鼓手兔", "ico": "🥁", "col": "#F06595",
                "desc": "相邻攻速 +28%，且每 10s 敲响 2s 狂欢鼓点(+10% 暴击率)",
                "aura_speed": 0.28, "aura_rng": 0.0, "aura_dmg": 0.0, "beat_crit": 0.10,
            },
            "b": {
                "id": "commander", "name": "战鼓指挥兔", "ico": "🎺", "col": "#E64980",
                "desc": "全能光环：相邻攻速 +22%、射程 +15%、伤害 +10%",
                "aura_speed": 0.22, "aura_rng": 0.15, "aura_dmg": 0.10, "beat_crit": 0.0,
            },
        },
    },
    {
        "id": "owl", "ico": "🦉", "name": "猫头鹰哨兵", "place": "grass", "col": "#63E6BE",
        "desc": "侦测破闪避 + 易伤标记(+15%/+20%) · 克制疾风幽灵",
        "cost": 100, "up": (130, 180),
        "rng": (150, 172, 200), "dmg": (14, 24, 34), "cd": (0.90, 0.82, 0.72),
        "mark_vuln": (0.15, 0.20, 0.28), "mark_dur": (3.2, 3.6, 4.2),
        "branches": {
            "a": {
                "id": "oracle", "name": "夜枭先知", "ico": "🔮", "col": "#20C997",
                "desc": "210 超大侦测范围，每 1.5s 群体标记至多 4 怪，易伤提至 +28%",
                "rng": 210, "dmg": 28, "cd": 0.80, "mark_vuln": 0.28, "mark_dur": 4.2, "multi_mark": 4,
            },
            "b": {
                "id": "falcon", "name": "猎隼猫头鹰", "ico": "🦅", "col": "#12B886",
                "desc": "高伤害单点(58)，对已标记目标额外附加 35 真实穿透伤",
                "rng": 195, "dmg": 58, "cd": 0.70, "mark_vuln": 0.20, "mark_dur": 3.6, "marked_bonus": 35.0,
            },
        },
    },
    {
        "id": "bear", "ico": "🐻", "name": "蜂蜜熊", "place": "path", "col": "#E6A23C",
        "desc": "路径陷阱：减速+持续掉血（需放路径格，用完可点补充）",
        "cost": 90, "up": (120, 160),
        "rng": (42, 46, 50), "dmg": (22, 38, 52), "cd": (1.0, 1.0, 1.0),
        "slow": (0.38, 0.45, 0.54), "dot_dps": (24.0, 42.0, 56.0),
        "charges": (14, 18, 24), "refill": (35, 45, 50),
        "branches": {
            "a": {
                "id": "amber", "name": "琥珀粘蜜熊", "ico": "🍯", "col": "#F59F00",
                "desc": "54% 强力减速 + 56 DPS，24 次耐久，离开后粘滞残余 1.8s",
                "rng": 50, "slow": 0.54, "dot_dps": 56.0, "charges": 24, "refill": 50,
                "linger": 1.8, "shield_mul": 1.0,
            },
            "b": {
                "id": "hornet", "name": "毒蜜黄蜂熊", "ico": "🐝", "col": "#D9480F",
                "desc": "40% 减速 + 88 DPS 高腐蚀，22 次耐久，对护盾伤害 ×1.4",
                "rng": 48, "slow": 0.40, "dot_dps": 88.0, "charges": 22, "refill": 50,
                "linger": 1.2, "shield_mul": 1.40,
            },
        },
    },
]
TD_TOWER_BY_ID: dict[str, dict] = {t["id"]: t for t in TD_TOWERS}

# ---------------------------------------------------------------- 8 组相邻羁绊（每塔恰好 2 组，最多生效 2 个）
TD_SYNERGIES: list[dict] = [
    {
        "id": "superconduct", "pair": ("penguin", "shiba"),
        "ico": "⚡❄️", "name": "超导连锁", "col": "#66D9E8",
        "desc": "柴犬链跳 +1、伤害 +20% 且打减速目标暴击 1.2×；企鹅伤害 +20%",
    },
    {
        "id": "scorch", "pair": ("fox", "capy"),
        "ico": "🔥☀️", "name": "灼烧扩域", "col": "#FF922B",
        "desc": "烈焰狐溅射 +20 并附加灼烧；水豚射程 +16、光波灼烧、每波额外 +8 金",
    },
    {
        "id": "rhythm", "pair": ("cat", "bunny"),
        "ico": "🥁", "name": "节奏连射", "col": "#F783AC",
        "desc": "泡泡猫攻速 +15%，且每第 5 发必定暴击 (1.65×)",
    },
    {
        "id": "hawkeye", "pair": ("cat", "owl"),
        "ico": "🎯", "name": "鹰眼锁定", "col": "#63E6BE",
        "desc": "泡泡猫对被猫头鹰标记的目标暴击伤害额外 +50%",
    },
    {
        "id": "skynet", "pair": ("shiba", "owl"),
        "ico": "🕸️", "name": "天网", "col": "#9775FA",
        "desc": "柴犬链跳优先锁定被标记目标，且对被标记目标必定暴击 (1.40×)",
    },
    {
        "id": "candied", "pair": ("penguin", "bear"),
        "ico": "🍬", "name": "冰糖陷阱", "col": "#74C0FC",
        "desc": "蜂蜜中的敌人再受企鹅减速时，触发 0.7s 短暂定身（遵守递减）",
    },
    {
        "id": "caramel", "pair": ("fox", "bear"),
        "ico": "🍯", "name": "焦糖爆炸", "col": "#F59F00",
        "desc": "着火敌人踩到蜂蜜时引发焦糖溅射爆炸（45+22×Lv 范围伤害）",
    },
    {
        "id": "sunparty", "pair": ("capy", "bunny"),
        "ico": "🎉", "name": "日光派对", "col": "#FFD43B",
        "desc": "鼓手兔光环范围扩大到 2 格，且水豚每波额外 +6 金",
    },
]
TD_SYNERGY_BY_ID: dict[str, dict] = {s["id"]: s for s in TD_SYNERGIES}
TD_SYNERGY_BY_PAIR: dict[frozenset[str], dict] = {frozenset(s["pair"]): s for s in TD_SYNERGIES}
MAX_SYNERGIES_PER_TOWER = 2

# ---------------------------------------------------------------- 评分系统配置
SCORE_CFG = {
    "clear_base": 1000,
    "wave_pts": 120,
    "endless_wave_pts": 160,
    "kill_normal": 15,
    "kill_elite": 35,
    "kill_boss": 240,
    "obs_pts": 30,
    "heart_pts": 140,
    "perfect_bonus": 300,
    "gold_ratio": 0.5,
    "gold_cap": 600,
    "time_cap": 600,
    "time_decay_per_s": 1.2,
    "ult_penalty": 90,
}


def tile_center(col: int, row: int) -> tuple[float, float]:
    return col * TILE + TILE * 0.5, HUD_H + row * TILE + TILE * 0.5


def expand_path_tiles(waypoints: list[tuple[int, int]]) -> set[tuple[int, int]]:
    tiles: set[tuple[int, int]] = set()
    for i in range(len(waypoints) - 1):
        c0, r0 = waypoints[i]
        c1, r1 = waypoints[i + 1]
        dc = 0 if c0 == c1 else (1 if c1 > c0 else -1)
        dr = 0 if r0 == r1 else (1 if r1 > r0 else -1)
        c, r = c0, r0
        tiles.add((c, r))
        while (c, r) != (c1, r1):
            c += dc
            r += dr
            tiles.add((c, r))
    return tiles


def build_wave(
    wave: int,
    diff: str = "normal",
    *,
    legacy_v2: bool = False,
    mutator_ids: tuple[str, ...] | set[str] = (),
) -> list[dict]:
    """生成第 wave 波的捣蛋怪队列（确定性、无随机；支持词条与第 30 波起组合精英怪）。"""
    muts = set(mutator_ids or ())
    dcfg = TD_DIFF_CFG.get(diff, TD_DIFF_CFG["normal"])
    if legacy_v2:
        v2_hp_mul = {"normal": 1.00, "hard": 1.24, "nightmare": 1.48}[diff if diff in ("normal", "hard", "nightmare") else "normal"]
        scale = (1.0 + (wave - 1) * 0.28 + (max(0, wave - 10) ** 1.35) * 0.25) * v2_hp_mul
    else:
        scale = (1.0 + (wave - 1) * 0.42 + (max(0, wave - 10) ** 1.65) * 0.52) * dcfg["hp_mul"]
        if "rich_start" in muts:
            scale *= 1.28
        if "frozen_land" in muts:
            scale *= 1.18
    spd_m = dcfg["spd_mul"] * (1.20 if "gale_day" in muts else 1.0)
    g_mul = 1.0 if legacy_v2 else dcfg["kill_gold_mul"]
    if "armored_tide" in muts:
        g_mul *= 1.15
    if "elite_hunt" in muts:
        g_mul *= 1.25

    def _g(base: int) -> int:
        return max(1, int(round(base * g_mul)))

    out: list[dict] = []
    raw_cnt = 6 + wave * 2 + (2 if diff == "nightmare" else (1 if diff == "hard" else 0))
    # 无尽 W11+ 限制单波杂兵总量避免拖沓，通过高血量与 W30+ 组合精英制造紧凑压迫感
    cnt = min(32, raw_cnt) if (not legacy_v2 and wave > MAX_WAVES) else raw_cnt
    elite_mod_t = 4 if "elite_hunt" in muts else 5
    elite_mod_g = 3 if "elite_hunt" in muts else 4

    for i in range(cnt):
        allow_elite_w1 = legacy_v2 or wave >= 2 or i >= 4
        # 第 30 波起加入双属性组合精英怪（护盾幽灵 / 寒甲巨龟）
        if not legacy_v2 and wave >= 30 and i % 6 == 5:
            hp = int(115 * scale)
            sh = int(85 * scale)
            out.append({
                "kind": "shield_ghost", "hp": hp, "max_hp": hp, "shield": sh, "max_shield": sh,
                "shield_cd": 5.8, "dodge_cd": 3.6, "dodge_t": 0.0,
                "spd": 56.0 * 1.55 * spd_m, "gold": _g(44), "r": 14.5, "elite": True,
            })
        elif not legacy_v2 and wave >= 30 and i % 7 == 6:
            hp = int(210 * scale)
            sh = int(110 * scale)
            out.append({
                "kind": "frost_turtle", "hp": hp, "max_hp": hp, "shield": sh, "max_shield": sh,
                "shield_cd": 6.0, "spd": 33.0 * spd_m, "gold": _g(48), "r": 17.5, "elite": True,
            })
        elif (wave >= 3 or (diff != "normal" and allow_elite_w1)) and i % elite_mod_t == (elite_mod_t - 1):
            hp = int(145 * scale)
            sh = int(58 * scale * (1.25 if diff == "nightmare" else 1.0))
            out.append({
                "kind": "turtle", "hp": hp, "max_hp": hp, "shield": sh, "max_shield": sh,
                "shield_cd": 5.2 if diff == "nightmare" else 6.8,
                "spd": 36.0 * spd_m, "gold": _g(30), "r": 16.0, "elite": True,
            })
        elif (wave >= 2 or (diff != "normal" and allow_elite_w1)) and i % elite_mod_g == (elite_mod_g - 1):
            hp = int(68 * scale)
            spd_boost = 1.45 if diff == "normal" else 1.72
            out.append({
                "kind": "ghost", "hp": hp, "max_hp": hp, "shield": 0, "max_shield": 0,
                "dodge_cd": 3.8 if diff != "normal" else 99.0, "dodge_t": 0.0,
                "spd": 56.0 * spd_boost * spd_m, "gold": _g(24), "r": 13.5, "elite": True,
            })
        elif wave >= 2 and i % 3 == 2:
            hp = int(82 * scale)
            sh = int(hp * 0.25) if "armored_tide" in muts else 0
            out.append({
                "kind": "duck", "hp": hp, "max_hp": hp, "shield": sh, "max_shield": sh,
                "spd": 58.0 * spd_m, "gold": _g(20), "r": 14.0, "elite": False,
            })
        else:
            hp = int(70 * scale)
            sh = int(hp * 0.25) if "armored_tide" in muts else 0
            out.append({
                "kind": "slime", "hp": hp, "max_hp": hp, "shield": sh, "max_shield": sh,
                "spd": 46.0 * spd_m, "gold": _g(16), "r": 13.5, "elite": False,
            })
    if wave % 5 == 0:
        bhp = int((650 if legacy_v2 else 780) * scale)
        bsh = int((180 if legacy_v2 else 220) * scale) if (diff != "normal" or "armored_tide" in muts) else 0
        out.append({
            "kind": "boss", "hp": bhp, "max_hp": bhp, "shield": bsh, "max_shield": bsh,
            "boss_freeze_cd": 6.5 if diff == "nightmare" else 8.0,
            "spd": 32.0 * spd_m, "gold": _g(160), "r": 21.5, "elite": True,
        })
    return out


# ---------------------------------------------------------------- 第二期：16 条每日 / 每周词条池
TD_MUTATORS: tuple[MutatorSpec, ...] = (
    MutatorSpec("gale_day", "狂风日", "💨", "怪物移速 +20%，但水豚产金 ×2", tags=("speed",)),
    MutatorSpec("poor_day", "贫穷日", "🪙", "开局金币 -30%，但神秘宝箱必出隐藏炮塔", tags=("exclusive:econ",)),
    MutatorSpec("mirror_day", "镜像日", "🪞", "路径方向完全反转（入口与小窝互换）", tags=("layout",)),
    MutatorSpec("ban_cat", "禁猫日", "🚫", "今日禁用 🐱 泡泡猫", tags=("exclusive:ban",)),
    MutatorSpec("ban_shiba", "禁柴犬日", "🚫", "今日禁用 🐕 雷电柴犬", tags=("exclusive:ban",)),
    MutatorSpec("ban_fox", "禁烈焰狐日", "🚫", "今日禁用 🦊 烈焰狐", tags=("exclusive:ban",)),
    MutatorSpec("glass_cannon", "玻璃大炮", "💥", "全塔伤害 +50%，但小窝生命只有 1 颗", tags=("exclusive:hearts",)),
    MutatorSpec("rich_start", "暴富开局", "💰", "开局额外 +140 金币，但怪物血量 +28%", tags=("exclusive:econ",)),
    MutatorSpec("swift_ult", "极速充能", "⚡", "双大招冷却 -35%，怪物刷新密度提升", incompatible=("no_ult",)),
    MutatorSpec("armored_tide", "铁甲潮汐", "🛡️", "普通怪附带 25% 护盾，击杀金币 +15%"),
    MutatorSpec("chest_rain", "宝箱盛宴", "🎁", "所有障碍升级为神秘宝箱，障碍血量 +30%"),
    MutatorSpec("no_ult", "纯粹塔防", "🔒", "禁用双大招，全塔射程 +12%", incompatible=("swift_ult",)),
    MutatorSpec("overclock", "超频攻速", "⚙️", "全塔攻速 +20%，但升级费用 +15%"),
    MutatorSpec("frozen_land", "严寒雪原", "❄️", "所有减速效果 +10%，怪物血量 +18%"),
    MutatorSpec("elite_hunt", "精英狩猎", "👑", "精英怪出现频率提高，击杀金币 +25%"),
    MutatorSpec("synergy_feast", "羁绊共鸣", "✨", "激活羁绊的炮塔伤害 +15%，未激活羁绊 -10%"),
)
TD_MUTATOR_BY_ID: dict[str, MutatorSpec] = {m.id: m for m in TD_MUTATORS}


def daily_td_challenge(day: str | None = None) -> dict:
    """按日期确定性生成每日挑战：固定地图 + 2 条不冲突词条 + 标准普通基准。"""
    dk = day or day_key()
    map_idx = seed_u64("td-daily-map", dk) % len(TD_MAPS)
    muts = select_mutators("td", dk, TD_MUTATORS, 2, salt="daily")
    return {
        "kind": "daily",
        "period": dk,
        "board_key": f"daily:{dk}",
        "seed": daily_challenge_seed("td", dk),
        "map_idx": map_idx,
        "diff": "normal",
        "mutators": [m.id for m in muts],
        "mutator_specs": muts,
    }


def weekly_td_challenge(week: str | None = None) -> dict:
    """按 ISO 周数确定性生成每周周赛：固定地图 + 3 条不冲突词条 + 困难基准。"""
    wk = week or iso_week_key()
    map_idx = seed_u64("td-weekly-map", wk) % len(TD_MAPS)
    muts = select_mutators("td", wk, TD_MUTATORS, 3, salt="weekly")
    return {
        "kind": "weekly",
        "period": wk,
        "board_key": f"weekly:{wk}",
        "seed": weekly_challenge_seed("td", wk),
        "map_idx": map_idx,
        "diff": "hard",
        "mutators": [m.id for m in muts],
        "mutator_specs": muts,
    }


# ---------------------------------------------------------------- 第二期：无尽 Roguelike 20 张强化卡池
TD_ROGUELIKE_CARDS: tuple[dict, ...] = (
    {"id": "atk_all", "ico": "⚔️", "name": "锋芒强化", "cat": "通用", "col": "#FF6B6B", "desc": "全场炮塔伤害 +12%（可叠加）"},
    {"id": "spd_all", "ico": "⚡", "name": "迅捷节拍", "cat": "通用", "col": "#FFD43B", "desc": "全场炮塔攻速 +12%（可叠加）"},
    {"id": "rng_all", "ico": "🔭", "name": "鹰眼视野", "cat": "通用", "col": "#4DABF7", "desc": "全场炮塔射程 +12%（可叠加）"},
    {"id": "crit_all", "ico": "💥", "name": "会心一击", "cat": "通用", "col": "#F06595", "desc": "全场炮塔暴击率 +12%（1.5× 暴伤）"},
    {"id": "gold_kill", "ico": "💰", "name": "赏金猎人", "cat": "经济", "col": "#FCC419", "desc": "击杀捣蛋怪获得金币 +20%"},
    {"id": "gold_wave", "ico": "🪙", "name": "每波补贴", "cat": "经济", "col": "#FAB005", "desc": "每波开始额外发放 +65 金币"},
    {"id": "discount_up", "ico": "🏷️", "name": "工程折扣", "cat": "经济", "col": "#51CF66", "desc": "炮塔建造与升级费用 -12%（最多 -36%）"},
    {"id": "capy_boost", "ico": "🍊", "name": "水豚丰收", "cat": "经济", "col": "#FF922B", "desc": "水豚产金 +25%，无尽每波产金上限 +60"},
    {"id": "ult_cd", "ico": "❄️", "name": "极速蓄能", "cat": "大招", "col": "#74C0FC", "desc": "冰冻与狂暴大招冷却 -20%"},
    {"id": "ult_dur", "ico": "⏱️", "name": "余韵悠长", "cat": "大招", "col": "#3BC9DB", "desc": "冰冻与狂暴大招持续时间 +25%"},
    {"id": "slow_deep", "ico": "🧊", "name": "刺骨寒意", "cat": "控制", "col": "#339AF0", "desc": "全部减速效果额外 +8%（封顶 82%）"},
    {"id": "stun_long", "ico": "⛓️", "name": "坚冰禁锢", "cat": "控制", "col": "#66D9E8", "desc": "冻结与定身基础时长 +25%"},
    {"id": "syn_super", "ico": "⚡❄️", "name": "超导过载", "cat": "羁绊", "col": "#66D9E8", "desc": "超导连锁羁绊伤害额外 +20%"},
    {"id": "syn_scorch", "ico": "🔥☀️", "name": "焦糖炼狱", "cat": "羁绊", "col": "#FF922B", "desc": "灼烧 DoT 与焦糖爆炸伤害 +30%"},
    {"id": "syn_rhythm", "ico": "🥁", "name": "狂热节拍", "cat": "羁绊", "col": "#F783AC", "desc": "节奏连射与鹰眼锁定暴击伤害 +35%"},
    {"id": "syn_owl", "ico": "🦉", "name": "先知洞察", "cat": "羁绊", "col": "#20C997", "desc": "猫头鹰标记易伤效果额外 +12%"},
    {"id": "bear_master", "ico": "🐻", "name": "满罐蜜源", "cat": "专精", "col": "#F59F00", "desc": "蜂蜜熊耐久上限 +6 且补充费用减半"},
    {"id": "heart_heal", "ico": "❤️", "name": "小窝急救", "cat": "生存", "col": "#FA5252", "desc": "立刻回复 +2 小窝生命（最大生命 +1）"},
    {"id": "boss_slayer", "ico": "👑", "name": "魔王克星", "cat": "专精", "col": "#AE3EC9", "desc": "对精英怪与 Boss 造成伤害 +22%"},
    {"id": "shield_breaker", "ico": "🛡️", "name": "破盾重击", "cat": "专精", "col": "#5C7CFA", "desc": "全塔对护盾伤害 +45%"},
)
TD_CARD_BY_ID: dict[str, dict] = {c["id"]: c for c in TD_ROGUELIKE_CARDS}

# ---------------------------------------------------------------- 第二期：怪物图鉴（含 W30+ 组合精英）
TD_MONSTERS: tuple[dict, ...] = (
    {"id": "slime", "ico": "🟣", "name": "软糖史莱姆", "tier": "普通", "col": "#9775FA",
     "trait": "基础杂兵，成群推进", "counter": "任意范围塔（烈焰狐 / 水豚太阳）轻松清理"},
    {"id": "duck", "ico": "🟡", "name": "淘气快鸭", "tier": "普通", "col": "#FCC419",
     "trait": "移动速度较快，容易钻防线空档", "counter": "泡泡猫连发 + 冰霜企鹅/蜂蜜熊减速"},
    {"id": "turtle", "ico": "🛡️", "name": "回盾甲壳怪", "tier": "精英", "col": "#37B24D",
     "trait": "高血量并周期性再生能量护盾", "counter": "电磁柴犬（2×破盾+3s禁回盾）/ 毒蜜黄蜂熊"},
    {"id": "ghost", "ico": "💨", "name": "疾风幽灵", "tier": "精英", "col": "#66D9E8",
     "trait": "高速突进并周期性闪避攻击", "counter": "猫头鹰哨兵光环破闪避 / 任意减速立即现形"},
    {"id": "boss", "ico": "❄️", "name": "冰封大魔王", "tier": "首领", "col": "#FA5252",
     "trait": "超高血量与护盾，每 6.5~8s 冰封主力炮塔（点击破冰获怒气）", "counter": "狙击猫必暴 + 猫头鹰标记 + 及时点击破冰"},
    {"id": "shield_ghost", "ico": "🛡️💨", "name": "护盾幽灵", "tier": "无尽W30+组合精英", "col": "#3BC9DB",
     "trait": "兼具高速周期闪避与再生护盾的噩梦组合", "counter": "天网（柴犬+猫头鹰）+ 电磁破盾"},
    {"id": "frost_turtle", "ico": "❄️🛡️", "name": "寒甲巨龟", "tier": "无尽W30+组合精英", "col": "#4DABF7",
     "trait": "厚重护甲与护盾，阵亡时寒气爆发冰封最近 1 座炮塔 3s", "counter": "狙击猫远程击杀 + 及时点击破冰触发怒气"},
)
TD_MONSTER_BY_ID: dict[str, dict] = {m["id"]: m for m in TD_MONSTERS}

# ---------------------------------------------------------------- 第二期：保卫战成就 & 3 款里程碑限定装扮
TD_ACHIEVEMENTS: tuple[dict, ...] = (
    {"id": "first_clear", "ico": "🥕", "name": "防线守护者", "desc": "首次通关 10 波闯关模式"},
    {"id": "gold_carrot", "ico": "🏆", "name": "金萝卜大师", "desc": "满血完美通关 10 波闯关模式"},
    {"id": "nightmare_clear", "ico": "🔥", "name": "噩梦征服者", "desc": "通关任意地图的 🔴 噩梦难度"},
    {"id": "all_synergies", "ico": "✨", "name": "羁绊大师", "desc": "累计点亮全部 8 组炮塔羁绊（解锁 ✨ 羁绊星环）"},
    {"id": "streak_20", "ico": "⚡", "name": "连杀风暴", "desc": "单局内达成 20 连杀"},
    {"id": "daily_1", "ico": "📅", "name": "每日打卡", "desc": "完成 1 次每日挑战"},
    {"id": "challenge_3", "ico": "🦉", "name": "词条猎手", "desc": "累计完成 3 次每日/每周挑战（解锁 🦉 哨兵夜视镜）"},
    {"id": "endless_20", "ico": "♾️", "name": "无尽试炼", "desc": "无尽模式防守至第 20 波"},
    {"id": "endless_30", "ico": "🛡️", "name": "组合破局", "desc": "无尽模式抵达第 30 波并直面组合精英"},
    {"id": "endless_50", "ico": "👑", "name": "守卫传说", "desc": "无尽模式达到第 50 波（解锁 👑 守卫金冠）"},
)
TD_ACH_BY_ID: dict[str, dict] = {a["id"]: a for a in TD_ACHIEVEMENTS}


def capy_decay_factor(index: int) -> float:
    """第 index 座水豚（0-based）的产金效率系数。"""
    if index < len(CAPY_DECAY):
        return CAPY_DECAY[index]
    return CAPY_DECAY[-1]


def tower_synergy_list(tid: str) -> list[dict]:
    """返回指定炮塔参与的全部羁绊规格（按固定顺序）。"""
    return [s for s in TD_SYNERGIES if tid in s["pair"]]


def tower_stat(tw: dict, key: str, default=0.0):
    """读取炮塔在当前等级（含 3 级分支 A/B）下的指定基础属性。"""
    spec = TD_TOWER_BY_ID[tw["id"]]
    lv = int(tw["lv"])
    if lv >= 3:
        br = tw.get("branch") or "a"
        bcfg = spec.get("branches", {}).get(br)
        if bcfg and key in bcfg:
            return bcfg[key]
    val = spec.get(key, default)
    if isinstance(val, (tuple, list)):
        idx = max(0, min(len(val) - 1, lv - 1))
        return val[idx]
    return val


def dist_sq(x1: float, y1: float, x2: float, y2: float) -> float:
    dx = x2 - x1
    dy = y2 - y1
    return dx * dx + dy * dy


def dist2d(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.sqrt(dist_sq(x1, y1, x2, y2))


# ---------------------------------------------------------------- 第三期：12×7 自定义地图校验与编解码
TD_THEME_BY_ID: dict[str, dict] = {
    "lawn": TD_MAPS[0],
    "beach": TD_MAPS[1],
    "star": TD_MAPS[2],
    **{m["id"]: m for m in TD_MAPS},
}


def path_cells_to_waypoints(cells: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """将连续四邻格路径压缩为拐点 waypoints 列表。"""
    if len(cells) < 2:
        return [tuple(c) for c in cells]
    wps: list[tuple[int, int]] = [tuple(cells[0])]
    prev_dir: tuple[int, int] | None = None
    for i in range(1, len(cells)):
        dx = cells[i][0] - cells[i - 1][0]
        dy = cells[i][1] - cells[i - 1][1]
        cur_dir = (dx, dy)
        if prev_dir is not None and cur_dir != prev_dir:
            wps.append(tuple(cells[i - 1]))
        prev_dir = cur_dir
    if tuple(cells[-1]) != wps[-1]:
        wps.append(tuple(cells[-1]))
    return wps


def validate_custom_map(raw: dict) -> tuple[bool, str, dict | None]:
    """
    严格校验 12×7 自定义地图 JSON：
      · 路径必须由正交直线段组成、全部在网格内、无重复自交、起终点不同、总长度 ≥ 8 格
      · 障碍物必须在非路径草地格内，种类合法，最多 24 个
      · 返回 (ok, err_msg, normalized_spec)（含基于 SHA-256 的稳定 map id 供独立榜单使用）
    """
    if not isinstance(raw, dict):
        return False, "地图数据格式无效", None
    name = str(raw.get("name") or "自制地图").strip()[:16] or "自制地图"
    theme = str(raw.get("theme") or "lawn")
    if theme not in TD_THEME_BY_ID:
        theme = "lawn"
    raw_wps = raw.get("waypoints")
    if not isinstance(raw_wps, list) or len(raw_wps) < 2 or len(raw_wps) > 40:
        return False, "路径至少需要 2 个拐点（起点与小窝）", None

    wps: list[tuple[int, int]] = []
    for pt in raw_wps:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            return False, "路径坐标格式错误", None
        try:
            c, r = int(pt[0]), int(pt[1])
        except (TypeError, ValueError):
            return False, "路径坐标必须为整数", None
        if not (0 <= c < COLS and 0 <= r < ROWS):
            return False, f"路径点 ({c},{r}) 超出 12×7 网格范围", None
        if wps and wps[-1] == (c, r):
            continue
        wps.append((c, r))
    if len(wps) < 2 or wps[0] == wps[-1]:
        return False, "起点与小窝不能重合", None

    # 展开并检查严格正交连通且不自交
    ordered_tiles: list[tuple[int, int]] = [wps[0]]
    visited: set[tuple[int, int]] = {wps[0]}
    for i in range(len(wps) - 1):
        c0, r0 = wps[i]
        c1, r1 = wps[i + 1]
        if c0 != c1 and r0 != r1:
            return False, f"路径段 ({c0},{r0})->({c1},{r1}) 必须为水平或垂直连通", None
        dc = 0 if c0 == c1 else (1 if c1 > c0 else -1)
        dr = 0 if r0 == r1 else (1 if r1 > r0 else -1)
        c, r = c0, r0
        while (c, r) != (c1, r1):
            c += dc
            r += dr
            if (c, r) in visited:
                return False, f"路径在 ({c},{r}) 出现自交或回头重复", None
            visited.add((c, r))
            ordered_tiles.append((c, r))
    if len(ordered_tiles) < 8:
        return False, f"路径长度过短（当前 {len(ordered_tiles)} 格，至少需要 8 格）", None

    # 校验障碍物与宝箱
    obs_seen: set[tuple[int, int]] = set()
    obstacles: list[list] = []
    for ob in (raw.get("obstacles") or [])[:24]:
        if not isinstance(ob, (list, tuple)) or len(ob) != 3:
            continue
        try:
            c, r = int(ob[0]), int(ob[1])
        except (TypeError, ValueError):
            continue
        kind = str(ob[2])
        if kind not in OBSTACLE_CFG or not (0 <= c < COLS and 0 <= r < ROWS):
            continue
        if (c, r) in visited or (c, r) in obs_seen:
            continue
        obs_seen.add((c, r))
        obstacles.append([c, r, kind])
    obstacles.sort(key=lambda x: (x[0], x[1]))

    core_payload = {
        "theme": theme,
        "waypoints": [[c, r] for c, r in wps],
        "obstacles": obstacles,
    }
    mid = "cmap:" + seed_hex("td-cmap-v1", canonical_json(core_payload))[:10]
    tcfg = TD_THEME_BY_ID[theme]
    norm = {
        "v": 1,
        "id": mid,
        "name": name,
        "theme": theme,
        "bg0": tcfg["bg0"], "bg1": tcfg["bg1"],
        "dark0": tcfg["dark0"], "dark1": tcfg["dark1"],
        "path_col": tcfg["path_col"], "path_edge": tcfg["path_edge"],
        "waypoints": core_payload["waypoints"],
        "obstacles": obstacles,
        "path_len": len(ordered_tiles),
    }
    return True, "", norm


def encode_custom_map(spec: dict) -> str:
    """将已校验的自定义地图导出为紧凑 JSON（约 0.5~2 KB）。"""
    ok, err, norm = validate_custom_map(spec)
    if not ok or norm is None:
        raise ValueError(err or "invalid custom map")
    slim = {
        "v": 1,
        "name": norm["name"],
        "theme": norm["theme"],
        "waypoints": norm["waypoints"],
        "obstacles": norm["obstacles"],
    }
    raw = canonical_json(slim)
    return raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)


def decode_custom_map(text: str | bytes) -> tuple[bool, str, dict | None]:
    import json
    if isinstance(text, (bytes, bytearray)):
        text = text.decode("utf-8", errors="ignore")
    if not isinstance(text, str) or not text.strip() or len(text) > 16_384:
        return False, "地图文本过长或为空", None
    try:
        raw = json.loads(text)
    except Exception:
        return False, "JSON 解析失败", None
    return validate_custom_map(raw)
