"""
「🌱 萌宠小农场 2.0」集中数值配置（严格零 Qt 依赖）。
复用 miyu.arcade_common.determinism.seed_u64（禁止 Python 内置 hash()），
所有共享内容（每日天象、行情、每周限定作物、节日作物、合作订单）均为日期/ISO 周的纯函数。
"""
from __future__ import annotations

import datetime as _dt
import math
import random
from dataclasses import dataclass

from ..arcade_common.determinism import seed_u64

SAVE_VERSION = 2

# ---------------------------------------------------------------- 农场等级与核心参数
FARM_MAX_LEVEL = 40
START_GOLD = 220                        # 初始金币（足够种满 9 块普通土快熟作物并留余量）
BANKRUPTCY_THRESHOLD = 25               # 低于此值且无存活作物/空仓库时，Lv.1 快熟种子免费救济
NORMAL_HARVEST_QTY = 10                 # 普通收获固定 10 份
GIANT_VALUE_MULT = 10                   # 默认巨型倍数（普通土 / 沃土）
# 4.5.3 按土地划分巨型基础倍数：配合黑土/金壤/星辉土降租金，经 farm_sim 校准使各画像 30 天净收入维持在 ±3% 内
GIANT_MULT_BY_SOIL: dict[str, float] = {
    "normal": 10.0,
    "fertile": 10.0,
    "black": 9.1,
    "gold": 6.55,
    "starlight": 7.15,
}


def giant_mult(soil_id: str | None) -> float:
    """按收获时所种土地返回巨型售价基础倍数（未知土地回退普通土 10.0）。"""
    return float(GIANT_MULT_BY_SOIL.get(str(soil_id or "normal"), float(GIANT_VALUE_MULT)))
MUTATION_CHANCE_OF_GIANT = 0.05         # 巨型中有 5% 升级为稀有变异
MUTATION_VALUE_MULT = 3                 # 单词条变异售价 = 3 × 巨型（即 300 份）；4.4 起按下方倍率相加
# 4.4 变异词条：原 3 种 + 新 4 种；一株最多叠 2 个词条，可再叠「巨大化」体型
LEGACY_MUTATION_FORMS: tuple[str, ...] = ("rainbow", "twin", "glow")
MUTATION_FORMS: tuple[str, ...] = ("rainbow", "twin", "glow", "frost", "lava", "gold", "star")
MUTATION_SECOND_TRAIT_CHANCE = 0.10     # 变异作物有 10% 概率再多一个词条（最多 2 个）
MUTATION_GIANT_BODY_CHANCE = 0.25       # 变异作物有 25% 概率保留巨大化体型（「巨型 + 彩虹」）
MUTATION_TRAIT_MULT_FIRST = 3           # 倍率相加（单位 = 巨型售价）：第 1 个词条 3 倍
MUTATION_TRAIT_MULT_EXTRA = 2           # 第 2 个词条 +2 倍
MUTATION_GIANT_BODY_MULT = 1            # 巨大化体型 +1 倍
MUTATION_MULT_CAP = 5                   # 封顶 5 倍巨型
# 图鉴：展示 9 种形态；「集齐」仍按原 5 种计算，老玩家已集齐的不受影响
ALL_CODEX_FORMS: tuple[str, ...] = ("normal", "giant") + MUTATION_FORMS
CODEX_REQUIRED_FORMS: tuple[str, ...] = ("normal", "giant") + LEGACY_MUTATION_FORMS

FORM_NAMES: dict[str, str] = {
    "normal": "普通",
    "giant": "巨型",
    "rainbow": "彩虹变异",
    "twin": "双生变异",
    "glow": "发光变异",
    "frost": "冰晶变异",
    "lava": "熔岩变异",
    "gold": "黄金变异",
    "star": "星月变异",
}
TRAIT_SHORT: dict[str, str] = {
    "rainbow": "彩虹", "twin": "双生", "glow": "发光", "frost": "冰晶", "lava": "熔岩", "gold": "黄金", "star": "星月",
}
TRAIT_ICONS: dict[str, str] = {
    "rainbow": "🌈", "twin": "👯", "glow": "✨", "frost": "❄️", "lava": "🔥", "gold": "🪙", "star": "🌙",
}


def clean_traits(traits) -> list[str]:
    """校验并去重词条（最多 2 个，只认识的词条）。"""
    out: list[str] = []
    if isinstance(traits, (list, tuple)):
        for t in traits:
            if isinstance(t, str) and t in MUTATION_FORMS and t not in out:
                out.append(t)
            if len(out) >= 2:
                break
    return out


def special_value_mult(giant_body: bool, traits) -> int:
    """特殊收成售价倍率（单位 = 巨型售价）：巨型 1；词条 3 / +2；巨大化 +1；封顶 5。"""
    tr = clean_traits(traits)
    if not tr:
        return 1
    m = MUTATION_TRAIT_MULT_FIRST + MUTATION_TRAIT_MULT_EXTRA * (len(tr) - 1)
    if giant_body:
        m += MUTATION_GIANT_BODY_MULT
    return min(MUTATION_MULT_CAP, m)


def variant_name(giant_body: bool, traits) -> str:
    """「巨型 + 彩虹 + 冰晶」样式的形态名。"""
    parts = (["巨型"] if giant_body else []) + [TRAIT_SHORT[t] for t in clean_traits(traits)]
    return " + ".join(parts) if parts else "普通"


def item_variant(item: dict) -> tuple[bool, list[str]]:
    """特殊收成（新旧格式）→ (是否巨大化体型, 词条列表)。旧格式：form = giant / 单个词条。"""
    traits = clean_traits(item.get("traits"))
    form = str(item.get("form") or "")
    if not traits and form in MUTATION_FORMS:
        traits = [form]
    if "size" in item:
        giant = item.get("size") == "giant"
    else:
        giant = form == "giant"
    if not traits:
        giant = True
    return giant, traits


RARITIES: tuple[tuple[str, str, str, int], ...] = (
    ("common",    "普通", "#868E96", 0),
    ("uncommon",  "优良", "#40C057", 1),
    ("rare",      "稀有", "#339AF0", 2),
    ("epic",      "史诗", "#9775FA", 3),
    ("legendary", "传说", "#F59F00", 4),
    ("mythic",    "神话", "#FF6B9D", 5),
)
RARITY_BY_ID: dict[str, tuple[str, str, str, int]] = {r[0]: r for r in RARITIES}

# 6 档时长与收益效率系数: (id, 中文名, 金币系数 k, 经验系数 j, 适合时机)
DURATION_TIERS: tuple[tuple[str, str, float, float, str], ...] = (
    ("quick",     "⚡快熟", 0.55, 1.15, "30秒~2分钟 · 新手上手/冲经验"),
    ("short",     "⏱短时", 0.85, 1.08, "3~8分钟 · 回个消息的间隙"),
    ("standard",  "🌟标准", 1.00, 1.00, "10~20分钟 · 平时摸鱼主力(每分钟金币最高)"),
    ("long",      "📘长时", 0.94, 0.94, "25~40分钟 · 开会/专注工作"),
    ("idle",      "☕挂机", 0.84, 0.80, "40~60分钟 · 午休时段"),
    ("overnight", "🌙过夜", 0.25, 0.30, "8小时 · 下班前种、明早收"),
)
TIER_BY_ID: dict[str, tuple[str, str, float, float, str]] = {t[0]: t for t in DURATION_TIERS}

# 地块数量按等级解锁: 9 块 (3×3) → 16 块 (4×4，完全保持 4.4.5 免费规则) → 25 块 (5×5，第 17~25 块需 Lv.26+ 且花金币开垦)
LEGACY_MAX_PLOTS = 16
PLOT_UNLOCK_LEVELS: tuple[int, ...] = (
    1, 1, 1, 1, 1, 1, 1, 1, 1,
    4, 8, 12, 16, 22, 28, 34,
    26, 28, 30, 31, 33, 35, 36, 38, 40,
)
FREE_PLOT_UNLOCK_LEVELS: tuple[int, ...] = PLOT_UNLOCK_LEVELS[:LEGACY_MAX_PLOTS]
# 第 17~25 块（索引 16~24）需等级达标 + 金币逐块开垦；开垦第 17 块（索引 16，Lv.26 / 35,000）即触发大浮岛扩建
# 第 18~25 块开垦费经 farm_sim 校准，确保 15m ≥ 4.5 周、30m ≥ 6 周、狂点效率 ≤ 1.30×（不改 xp_for_next_level）
PLOT_RECLAIM_SPECS: dict[int, tuple[int, int]] = {
    16: (26,    35_000),
    17: (28,   500_000),
    18: (30, 1_000_000),
    19: (31, 1_600_000),
    20: (33, 2_400_000),
    21: (35, 3_400_000),
    22: (36, 4_600_000),
    23: (38, 6_000_000),
    24: (40, 7_500_000),
}
RECLAIM_PLOT_UNLOCK_LEVELS: tuple[int, ...] = tuple(
    PLOT_RECLAIM_SPECS[i][0] for i in range(LEGACY_MAX_PLOTS, len(PLOT_UNLOCK_LEVELS))
)
MAX_PLOTS = len(PLOT_UNLOCK_LEVELS)


def plots_for_level(level: int) -> int:
    """仅靠等级免费解锁的基础地块数（9~16 块）；第 17~25 块需另行花金币开垦。"""
    lv = max(1, min(FARM_MAX_LEVEL, int(level)))
    return sum(1 for req in PLOT_UNLOCK_LEVELS[:LEGACY_MAX_PLOTS] if lv >= req)


def xp_for_next_level(level: int) -> int:
    """从 level 升到 level + 1 所需经验（经 5 画像 farm_sim 校准：15~30 分钟看一眼约 5~7 周满级）。"""
    lv = int(level)
    if lv < 1 or lv >= FARM_MAX_LEVEL:
        return 0
    return int(round(35 + 106.0 * ((lv - 1) ** 1.95)))


def total_xp_for_level(level: int) -> int:
    lv = max(1, min(FARM_MAX_LEVEL, int(level)))
    return sum(xp_for_next_level(i) for i in range(1, lv))


# 熟练度 Lv.0 ~ Lv.10 累计收获次数门槛（巨型/变异计 3 次）
MASTERY_THRESHOLDS: tuple[int, ...] = (0, 5, 15, 30, 55, 90, 135, 190, 260, 350, 460)
MASTERY_MAX_LEVEL = len(MASTERY_THRESHOLDS) - 1
MASTERY_TIME_REDUCTION_PER_LV = 0.01    # 每级成长时间 -1%（上限 -10%）
MASTERY_PRICE_BONUS_PER_LV = 0.01       # 每级售价 +1%（上限 +10%）

# 图鉴解锁一次性奖励
CODEX_FIRST_GIANT_GOLD = 500
CODEX_FIRST_MUTATION_GOLD = 2_000
CODEX_COMPLETE_CROP_GOLD = 15_000
CODEX_COMPLETE_CROP_TICKETS = 2

# ---------------------------------------------------------------- 加速手段与总下限（第四节）
WATER_SELF_BONUS = 0.10                 # 免费浇水：剩余时间 -10%（每阶段限 1 次，共 3 阶段）
WATER_FRIEND_BONUS = 0.05               # 好友帮浇：剩余时间 -5%（每块地每茬最多 2 次，同好友限 1 次）
MAX_FRIEND_WATER_PER_PLOT = 2
FRIEND_WATER_XP_RATIO = 0.10            # 4.5.3 帮浇经验 = max(1, round(被浇作物收获经验 × 10%))，取消每日上限


def friend_water_xp(crop_id: str | None) -> int:
    """帮好友浇水单次农场经验 = max(1, round(crop.xp × 10%))；不认识的作物按 1。"""
    cr = CROP_BY_ID.get(str(crop_id or ""))
    if cr is None:
        return 1
    return max(1, int(round(cr.xp * FRIEND_WATER_XP_RATIO)))

FERT_NORMAL_BONUS = 0.25                # 普通化肥：剩余时间 -25%
FERT_NORMAL_MULT = 0.15                 # 普通化肥价格 = 种子价 × 0.15（4.4 由 0.30 降价）
FERT_SUPER_BONUS = 0.50                 # 高级化肥：剩余时间 -50%
FERT_SUPER_MULT = 0.40                  # 高级化肥价格 = 种子价 × 0.40（4.4 由 0.80 降价）
FERT_SUPER_UNLOCK_LV = 15               # Lv.15 解锁高级化肥

MIN_DURATION_FLOOR_RATIO = 0.40         # 无论怎么叠加加速，成熟时刻绝不早于 播种 + 40% × 基础时长

# ---------------------------------------------------------------- 协议、动态保护期与偷菜参数
P2P_PROTOCOL_VERSION = 1
RATE_LIMIT_WINDOW_S = 10.0
RATE_LIMIT_MAX_SNAP = 10
RATE_LIMIT_MAX_STEAL = 14
RATE_LIMIT_MAX_WATER = 30
RATE_LIMIT_MAX_PRES = 12

PROTECT_MIN_SECS = 15.0                 # 动态保护期下限 15 秒
PROTECT_MAX_SECS = 120.0                # 动态保护期上限 2 分钟
PROTECT_RATIO = 0.10                    # 动态保护期 = 基础时长 × 10%
PROTECT_SECS = 120                      # 兼容常量（最大保护期）

MAX_STOLEN_PER_PLOT = 5                 # 每块地每茬最多被偷 5 份（主人保底 50%）/ 巨型露珠最多被采 5 次
# 4.4 偷菜全面放开：不再限制每天次数、每天同一主人次数、每人每块地份数；
# 仍保留：主人保底 50%（每块地每茬最多被偷 5 份）、成熟后动态保护期 15 秒～2 分钟、请求频率限制 14 次 / 10 秒
MAX_STEAL_PER_PLOT_PER_THIEF = MAX_STOLEN_PER_PLOT   # 只受主人保底约束
MAX_STEAL_PER_HOST_DAILY = 0            # 0 = 不限
MAX_STEAL_DAILY_TOTAL = 0               # 0 = 不限
STEAL_UNLIMITED_REMAINING = 9999        # 不限次数时「剩余次数」返回这个数（界面不再显示次数）
PENDING_MAX_OUTSTANDING = 40            # 已发出、还没等到回执的偷菜请求最多 40 条（防连点刷屏；回执到了或 60 秒超时即释放）
PENDING_REQ_TIMEOUT_S = 60.0            # 偷菜 / 帮浇请求发出后等待主人回执的最长时间，超时的回执一律忽略
STEAL_XP_DAILY_CAP = 200                # 每日偷菜经验上限
STEAL_XP_REWARD = 6
DEW_XP_REWARD = 8
# ---------------------------------------------------------------- 4.4 个人展览馆 / 游戏内昼夜
GALLERY_SLOTS = 24                      # 最多 24 个展位；收藏时从仓库拿出 1 份收成，撤展时放回仓库
GAME_DAY_REAL_SECS = 24 * 60            # 1 个游戏日 = 现实 24 分钟（按 Unix 时间换算，局域网每台电脑天色一致）


def game_hour(ts: float) -> float:
    """游戏内时刻 0~24（与 3D 画面 sky.js 的 gameHour 完全一致）。"""
    return (float(ts) * (24 * 3600 / GAME_DAY_REAL_SECS) / 3600.0) % 24.0


def game_phase(ts: float) -> str:
    h = game_hour(ts)
    if 5.0 <= h < 7.0:
        return "清晨"
    if 7.0 <= h < 17.3:
        return "白天"
    if 17.3 <= h < 19.8:
        return "黄昏"
    return "黑夜"


def is_game_night(ts: float) -> bool:
    h = game_hour(ts)
    return h >= 19.8 or h < 5.0


# 农场等级 → 庄园档位（房子、围栏、小路、路灯随等级变豪华）
ESTATE_TIERS: tuple[tuple[int, str], ...] = (
    (1, "开荒小院"), (6, "田园木屋"), (13, "红砖农舍"), (21, "花园洋房"), (31, "梦幻庄园"),
)


def estate_tier(level: int) -> int:
    lv = int(level or 1)
    t = 0
    for i, (need, _name) in enumerate(ESTATE_TIERS):
        if lv >= need:
            t = i
    return t


def estate_tier_name(level: int) -> str:
    return ESTATE_TIERS[estate_tier(level)][1]


CLOCK_BACKWARD_TOLERANCE = 120.0
CLOCK_FORWARD_TOLERANCE = 300.0


def guard_catch_prob(pet_level: int) -> float:
    """萌宠看家抓贼概率 = min(35%, 5% + 宠物等级 × 0.3%)。"""
    lv = max(1, int(pet_level))
    return min(0.35, 0.05 + lv * 0.003)


GUARD_FINE_CAP = 450                    # 单次偷菜被抓的最高罚款
MAX_DEBT = GUARD_FINE_CAP               # 4.5.6：金币最低只能到 -450（欠款期间不能再偷菜，所以最多欠一次罚款）


def gold_text(gold: int) -> str:
    """金币显示：欠款时写成「欠款 450💰」。"""
    g = int(gold)
    return f"欠款 {-g:,}💰" if g < 0 else f"💰 {g:,}"


DEBT_STYLE = "color: #E03131;"          # 欠款时金币标签用红色


def guard_fine_amount(crop_id: str) -> int:
    cr = CROP_BY_ID.get(crop_id)
    if cr is None:
        return 20
    return max(12, min(GUARD_FINE_CAP, cr.unit_price * 2))


# ---------------------------------------------------------------- 5 档土地与租金（含土地加速）
@dataclass(frozen=True)
class SoilSpec:
    id: str
    name: str
    unlock_lv: int
    rent_mult: float                    # 每茬租金 = 种子价 × rent_mult（播种时一次性预付）
    survival: float                     # 基础存活率
    giant_rate: float                   # 存活后基础巨型率
    speed_bonus: float                  # 土地自带基础时长缩减（0% ~ 20%）
    max_rarity_rank: int
    top_hex: str
    side_hex: str
    accent_hex: str
    desc: str


SOILS: tuple[SoilSpec, ...] = (
    SoilSpec("normal",    "普通土地", 1,  0.0, 0.75, 0.00, 0.00, 1, "#D8B37B", "#AD8552", "#8F6A3B",
             "免费使用 · 仅限普通/优良非过夜作物"),
    SoilSpec("fertile",   "沃土",     5,  0.5, 0.85, 0.05, 0.05, 2, "#C4744F", "#945033", "#E09A74",
             "租金 0.5× 种子价 · 加速 -5% · 解锁稀有/过夜与 5% 巨型（巨型售价 10 倍）"),
    SoilSpec("black",     "黑土",     12, 1.0, 0.92, 0.10, 0.10, 3, "#5B483E", "#3B2D26", "#876F61",
             "租金 1.0× 种子价 · 加速 -10% · 解锁史诗作物与 10% 巨型（巨型售价 9.1 倍）"),
    SoilSpec("gold",      "金壤",     20, 1.0, 0.96, 0.18, 0.15, 4, "#E9B949", "#B8861E", "#FFF3BF",
             "租金 1.0× 种子价 · 加速 -15% · 解锁传说作物与 18% 巨型（巨型售价 6.55 倍）"),
    SoilSpec("starlight", "星辉土",   30, 1.5, 0.99, 0.28, 0.20, 5, "#5E5CE6", "#3B399E", "#D0BFFF",
             "租金 1.5× 种子价 · 加速 -20% · 99% 存活 + 28% 巨型（巨型售价 7.15 倍）· 专属解锁神话作物"),
)
SOIL_BY_ID: dict[str, SoilSpec] = {s.id: s for s in SOILS}
SOIL_ORDER: tuple[str, ...] = tuple(s.id for s in SOILS)
SOIL_RANK: dict[str, int] = {s.id: i for i, s in enumerate(SOILS)}


# ---------------------------------------------------------------- 作物定义（16 基础 + 2 过夜 + 6 周轮换 + 5 节日）
@dataclass(frozen=True)
class CropSpec:
    id: str
    name: str
    ico: str
    rarity: str                         # common / uncommon / rare / epic / legendary
    unlock_lv: int
    min_soil: str                       # 最低土地要求 ID
    tier: str                           # quick / short / standard / long / idle / overnight
    grow_secs: int                      # 基础成长时长（秒）
    seed_price: int                     # 种子价（保证为 5 的倍数，普通 10 份总价精确 = 2 × seed_price）
    unit_price: int                     # 每份单价（= seed_price * 2 // 10）
    xp: int                             # 收获基础经验
    body_hex: str
    leaf_hex: str
    shape: str                          # root / leafy / berry / round / ear / cluster / star / flower
    pool: str = "base"                  # base / overnight / weekly / festival
    fest_key: str = ""                  # spring / lantern / dragon / midautumn / xmas


def _mk_crop(
    cid: str, name: str, ico: str, rarity: str, unlock_lv: int, min_soil: str,
    tier: str, mins: float, v_per_min: float, x_per_min: float,
    body_hex: str, leaf_hex: str, shape: str, *, pool: str = "base", fest_key: str = "",
) -> CropSpec:
    """按等级基准 v(L)/x(L) × 时长 T × 档位系数 (k, j) 精确生成作物属性。"""
    _, _, k, j, _ = TIER_BY_ID[tier]
    raw_seed = max(10.0, v_per_min * mins * k)
    seed_price = max(10, int(round(raw_seed / 5.0)) * 5)
    unit_price = (seed_price * 2) // NORMAL_HARVEST_QTY
    xp = max(1, int(round(x_per_min * mins * j)))
    return CropSpec(
        id=cid, name=name, ico=ico, rarity=rarity, unlock_lv=unlock_lv, min_soil=min_soil,
        tier=tier, grow_secs=max(30, int(round(mins * 60.0))),
        seed_price=seed_price, unit_price=unit_price, xp=xp,
        body_hex=body_hex, leaf_hex=leaf_hex, shape=shape, pool=pool, fest_key=fest_key,
    )


# 8 个解锁等级段（Lv.1 / 5 / 10 / 15 / 20 / 25 / 30 / 35），每段 2 款（Lv.1 两款全快熟，其余每段 1 短 ≤20m + 1 长 ≥25m）
BASE_CROPS: tuple[CropSpec, ...] = (
    # Tier 1: Lv.1 普通(白) — 双快熟（30 秒 & 2 分钟），打开 1 分钟内完成首次收获
    _mk_crop("radish",      "脆白萝卜",   "🌱", "common",    1,  "normal",  "quick",    0.5,  4.8, 1.9, "#F8F9FA", "#51CF66", "root"),
    _mk_crop("bokchoy",     "嫩小白菜",   "🥬", "common",    1,  "normal",  "quick",    2.0,  4.8, 1.9, "#A9E34B", "#2F9E44", "leafy"),
    # Tier 2: Lv.5 普通(白) — 短时 6m + 长时 25m
    _mk_crop("carrot",      "甜脆胡萝卜", "🥕", "common",    5,  "normal",  "short",    6.0,  5.5, 2.2, "#FF922B", "#40C057", "root"),
    _mk_crop("turnip",      "蜜香洋葱",   "🧅", "common",    5,  "normal",  "long",    25.0,  5.5, 2.2, "#E599F7", "#51CF66", "round"),
    # Tier 3: Lv.10 优良(绿) — 标准 15m + 长时 35m
    _mk_crop("tomato",      "樱桃番茄",   "🍅", "uncommon", 10,  "normal",  "standard", 15.0,  6.2, 2.5, "#FA5252", "#40C057", "round"),
    _mk_crop("corn",        "奶油甜玉米", "🌽", "uncommon", 10,  "normal",  "long",    35.0,  6.2, 2.5, "#FFD43B", "#51CF66", "ear"),
    # Tier 4: Lv.15 稀有(蓝) — 标准 16m + 长时 36m
    _mk_crop("strawberry",  "奶香草莓",   "🍓", "rare",     15,  "fertile", "standard", 16.0,  7.0, 2.9, "#FF6B8A", "#40C057", "berry"),
    _mk_crop("blueberry",   "雾蓝莓果",   "🫐", "rare",     15,  "fertile", "long",    36.0,  7.0, 2.9, "#4DABF7", "#2B8A3E", "cluster"),
    # Tier 5: Lv.20 稀有(蓝) — 标准 18m + 挂机 45m
    _mk_crop("cherry",      "绯红车厘子", "🍒", "rare",     20,  "fertile", "standard", 18.0,  7.8, 3.3, "#E03131", "#40C057", "cluster"),
    _mk_crop("pumpkin",     "蜜糖南瓜",   "🎃", "rare",     20,  "fertile", "idle",    45.0,  7.8, 3.3, "#FD7E14", "#2F9E44", "round"),
    # Tier 6: Lv.25 史诗(紫) — 标准 20m + 长时 37m
    _mk_crop("grape",       "紫晶葡萄",   "🍇", "epic",     25,  "black",   "standard", 20.0,  8.6, 3.7, "#9775FA", "#37B24D", "cluster"),
    _mk_crop("melon",       "翡翠甜瓜",   "🍈", "epic",     25,  "black",   "long",    37.0,  8.6, 3.7, "#63E6BE", "#2B8A3E", "round"),
    # Tier 7: Lv.30 史诗(紫) — 标准 20m + 长时 37m
    _mk_crop("fig",         "琥珀无花果", "🫒", "epic",     30,  "black",   "standard", 20.0,  9.5, 4.2, "#9C36B5", "#51CF66", "berry"),
    _mk_crop("dragonfruit", "霞光火龙果", "🐉", "epic",     30,  "black",   "long",     37.0,  9.5, 4.2, "#F06595", "#69DB7C", "round"),
    # Tier 8: Lv.35 传说(金) — 标准 20m + 挂机 60m
    _mk_crop("peach",           "琉璃仙桃",   "🍑", "legendary", 35, "gold",      "standard", 20.0, 10.5, 4.7, "#FFA8A8", "#51CF66", "round"),
    _mk_crop("starfruit",       "星辉杨桃",   "⭐", "legendary", 35, "gold",      "idle",     60.0, 10.5, 4.7, "#FFE066", "#74C0FC", "star"),
    # 4.5.0 新增 9 款常驻作物（4 款亲民日常 + 5 款高阶/星辉土神话；全部经 EV 校准 ≤ +5%）
    _mk_crop("potato",          "奶香土豆",   "🥔", "common",     1, "normal",    "quick",     1.5,  4.8, 1.9, "#E6B87D", "#51CF66", "root"),
    _mk_crop("pea",             "翠绿豌豆",   "🫛", "common",     5, "normal",    "standard", 12.0,  5.2, 2.1, "#69DB7C", "#2F9E44", "cluster"),
    _mk_crop("pineapple",       "蜜糖菠萝",   "🍍", "uncommon",  12, "normal",    "long",     30.0,  6.2, 2.5, "#FCC419", "#37B24D", "ear"),
    _mk_crop("avocado",         "奶油牛油果", "🥑", "rare",      18, "fertile",   "standard", 18.0,  7.0, 2.9, "#82C91E", "#2B8A3E", "berry"),
    _mk_crop("mango",           "黄金芒果",   "🥭", "epic",      28, "black",     "standard", 20.0,  8.6, 3.7, "#FFB020", "#40C057", "berry"),
    _mk_crop("clover_gold",     "黄金四叶草", "🍀", "mythic",    30, "starlight", "standard", 20.0,  9.8, 4.3, "#FFE066", "#51CF66", "flower"),
    _mk_crop("crystal_cherry",  "水晶蓝樱",   "💎", "legendary", 35, "gold",      "long",     35.0, 10.5, 4.7, "#74C0FC", "#38D9A9", "cluster"),
    _mk_crop("celestial_peony", "琉璃牡丹",   "🌸", "mythic",    38, "starlight", "standard", 22.0, 10.9, 4.9, "#FF9EC7", "#FFE066", "flower"),
    _mk_crop("galaxy_fruit",    "银河星辰果", "🪐", "mythic",    40, "starlight", "idle",     50.0, 11.0, 5.0, "#9775FA", "#66D9E8", "star"),
)

# 过夜作物 3 种（Lv.10 / Lv.25 沃土 + Lv.36 星辉土神话，8 小时）
OVERNIGHT_CROPS: tuple[CropSpec, ...] = (
    _mk_crop("moonbean",   "月光魔豆",   "🫘", "uncommon", 10, "fertile",   "overnight", 480.0, 6.2, 2.5, "#74C0FC", "#38D9A9", "cluster", pool="overnight"),
    _mk_crop("starbloom",  "梦境星兰",   "🌌", "epic",     25, "fertile",   "overnight", 480.0, 8.6, 3.7, "#B197FC", "#FFE066", "flower",  pool="overnight"),
    _mk_crop("moon_lotus", "永夜月光莲", "🌙", "mythic",   36, "starlight", "overnight", 480.0, 8.9, 3.9, "#A5D8FF", "#B197FC", "flower",  pool="overnight"),
)

WEEKLY_POOL_CROPS: tuple[CropSpec, ...] = (
    _mk_crop("mint",      "冰爽薄荷",   "🌿", "uncommon",   5,  "normal",  "short",    6.0, 5.8, 2.3, "#38D9A9", "#0CA678", "leafy",  pool="weekly"),
    _mk_crop("sunflower", "蜜语向日葵", "🌻", "rare",      10,  "fertile", "standard", 15.0, 6.5, 2.6, "#FCC419", "#5C3D2E", "flower", pool="weekly"),
    _mk_crop("lavender",  "薰衣草束",   "🪻", "rare",      15,  "fertile", "standard", 18.0, 7.2, 3.0, "#B197FC", "#40C057", "flower", pool="weekly"),
    _mk_crop("rose",      "绒光玫瑰",   "🌹", "epic",      20,  "black",   "long",    30.0, 8.0, 3.4, "#F06595", "#2F9E44", "flower", pool="weekly"),
    _mk_crop("truffle",   "森林松露",   "🍄", "epic",      25,  "black",   "idle",    45.0, 8.8, 3.8, "#A67C52", "#5C3D2E", "round",  pool="weekly"),
    _mk_crop("lotus",     "冰心雪莲",   "🪷", "legendary", 30,  "gold",    "idle",    50.0, 9.8, 4.3, "#E5DBFF", "#74C0FC", "flower", pool="weekly"),
)

FESTIVAL_CROPS: tuple[CropSpec, ...] = (
    _mk_crop("kumquat",   "年糕金桔",   "🏮", "rare",       1, "fertile", "standard", 15.0, 6.8, 2.7, "#FF922B", "#2F9E44", "round",   pool="festival", fest_key="spring"),
    _mk_crop("tangyuan",  "糯米汤圆果", "🍡", "rare",       1, "fertile", "short",     8.0, 6.5, 2.6, "#FFF0F6", "#FF8787", "cluster", pool="festival", fest_key="lantern"),
    _mk_crop("zongzi",    "粽香糯米",   "🍙", "rare",       5, "fertile", "standard", 16.0, 7.0, 2.9, "#40C057", "#2B8A3E", "root",    pool="festival", fest_key="dragon"),
    _mk_crop("moonmelon", "桂花月饼瓜", "🥮", "epic",       5, "black",   "long",     25.0, 8.2, 3.5, "#F08C00", "#FFD43B", "round",   pool="festival", fest_key="midautumn"),
    _mk_crop("pinecone",  "糖霜松果",   "🎄", "legendary", 10, "gold",    "long",     30.0, 9.2, 4.0, "#2F9E44", "#FA5252", "star",    pool="festival", fest_key="xmas"),
)

PERMANENT_CROPS: tuple[CropSpec, ...] = BASE_CROPS + OVERNIGHT_CROPS
ALL_CROPS: tuple[CropSpec, ...] = PERMANENT_CROPS + WEEKLY_POOL_CROPS + FESTIVAL_CROPS

# 4.5.4：8 种神秘专属植物（仅能从神秘种子盲盒开出，不进 BASE_CROPS / 周轮换池 / 合作订单，但可由 CROP_BY_ID 查询）
# 参照等级：稀有 Lv.12 / 史诗 Lv.20 / 传说 Lv.30 / 神话 Lv.38，时长统一标准档（20 分钟），按 _mk_crop 公式定价
MYSTERY_CROPS: tuple[CropSpec, ...] = (
    _mk_crop("marshmallow_shroom", "棉花糖蘑菇", "🍬", "rare",      12, "fertile",   "standard", 20.0,  6.52, 2.66, "#FFA6C9", "#FFEEF6", "round",   pool="mystery"),
    _mk_crop("bubble_lily",        "泡泡铃兰",   "🫧", "rare",      12, "fertile",   "standard", 20.0,  6.52, 2.66, "#F7FBFF", "#52C46B", "flower",  pool="mystery"),
    _mk_crop("windchime_gourd",    "风铃葫芦",   "🎐", "epic",      20, "black",     "standard", 20.0,  7.80, 3.30, "#F5BE4F", "#55B85C", "cluster", pool="mystery"),
    _mk_crop("catpaw_berry",       "猫爪莓",     "🐾", "epic",      20, "black",     "standard", 20.0,  7.80, 3.30, "#FF7DA8", "#45B357", "berry",   pool="mystery"),
    _mk_crop("hourglass_flower",   "时光沙漏花", "⏳", "legendary", 30, "gold",      "standard", 20.0,  9.50, 4.20, "#FFBE55", "#3B8F5C", "flower",  pool="mystery"),
    _mk_crop("balloon_fruit",      "气球果",     "🎈", "legendary", 30, "gold",      "standard", 20.0,  9.50, 4.20, "#FF7EB6", "#48B860", "cluster", pool="mystery"),
    _mk_crop("firework_cactus",    "烟花仙人掌", "🎆", "mythic",    38, "starlight", "standard", 20.0, 10.80, 4.88, "#56C26E", "#FF5A6E", "ear",     pool="mystery"),
    _mk_crop("moon_rabbit",        "月兔果",     "🌙", "mythic",    38, "starlight", "standard", 20.0, 10.80, 4.88, "#FFE89E", "#DCE6F5", "flower",  pool="mystery"),
)
MYSTERY_CROP_IDS: frozenset[str] = frozenset(c.id for c in MYSTERY_CROPS)
CROP_BY_ID: dict[str, CropSpec] = {c.id: c for c in (ALL_CROPS + MYSTERY_CROPS)}

# 4.5.4：神秘作物仓库后缀、农场展台与神秘图鉴集齐称号
MYSTERY_INV_SUFFIX = "~ms"
FARM_SHOWCASE_SLOTS = 3
MYSTERY_CODEX_TITLE = "神秘园丁"


def is_mystery_inv_key(key: str) -> bool:
    return isinstance(key, str) and key.endswith(MYSTERY_INV_SUFFIX) and key[:-len(MYSTERY_INV_SUFFIX)] in CROP_BY_ID


def is_valid_normal_inv_key(key: str) -> bool:
    return isinstance(key, str) and (key in CROP_BY_ID or is_mystery_inv_key(key))


def base_crop_id(key: str) -> str:
    if isinstance(key, str) and key.endswith(MYSTERY_INV_SUFFIX):
        return key[:-len(MYSTERY_INV_SUFFIX)]
    return str(key or "")


def mystery_inv_key(crop_id: str) -> str:
    return f"{crop_id}{MYSTERY_INV_SUFFIX}"

# 2026~2035 年农历节日精准公历日期表（正月初一春节 / 正月十五元宵 / 五月初五端午 / 八月十五中秋）
# 开放窗口：节日当天前 3 天 ~ 后 7 天（春节延长至前 5 天 ~ 后 10 天）
LUNAR_FESTIVAL_DATES: dict[int, dict[str, tuple[int, int]]] = {
    2026: {"spring": (2, 17), "lantern": (3, 3),  "dragon": (6, 19), "midautumn": (9, 25)},
    2027: {"spring": (2, 6),  "lantern": (2, 20), "dragon": (6, 9),  "midautumn": (9, 15)},
    2028: {"spring": (1, 26), "lantern": (2, 9),  "dragon": (5, 28), "midautumn": (10, 3)},
    2029: {"spring": (2, 13), "lantern": (2, 27), "dragon": (6, 16), "midautumn": (9, 22)},
    2030: {"spring": (2, 3),  "lantern": (2, 17), "dragon": (6, 5),  "midautumn": (9, 12)},
    2031: {"spring": (1, 23), "lantern": (2, 6),  "dragon": (6, 24), "midautumn": (10, 1)},
    2032: {"spring": (2, 11), "lantern": (2, 25), "dragon": (6, 12), "midautumn": (9, 19)},
    2033: {"spring": (1, 31), "lantern": (2, 14), "dragon": (6, 1),  "midautumn": (9, 8)},
    2034: {"spring": (2, 19), "lantern": (3, 5),  "dragon": (6, 20), "midautumn": (9, 27)},
    2035: {"spring": (2, 8),  "lantern": (2, 22), "dragon": (6, 10), "midautumn": (9, 16)},
}


def protect_secs_for(crop_id: str) -> float:
    """动态防偷保护期 = 基础时长 × 20%，最短 30 秒，最长 5 分钟（300 秒）。"""
    cr = CROP_BY_ID.get(crop_id)
    if cr is None:
        return PROTECT_MIN_SECS
    return max(PROTECT_MIN_SECS, min(PROTECT_MAX_SECS, cr.grow_secs * PROTECT_RATIO))


def fertilizer_cost(crop_id: str, kind: str) -> int:
    cr = CROP_BY_ID[crop_id]
    if kind == "normal":
        return max(2, int(round(cr.seed_price * FERT_NORMAL_MULT)))
    if kind == "super":
        return max(4, int(round(cr.seed_price * FERT_SUPER_MULT)))
    return 0


# ---------------------------------------------------------------- 长期金币消耗配置
# 4.6.3：27 件农田可见装饰（按价位升序；全部支持按件独立摆出/收起，其中 19 件地面摆件支持玩家自由拖动与旋转）
FARM_DECORS: tuple[dict, ...] = (
    {"id": "fence_wood",     "name": "原木栅栏",       "ico": "🪵", "price": 6_000,   "slot": "fence", "legacy": True,
     "desc": "提前解锁下一档庄园围栏；满级时额外点缀花藤"},
    {"id": "path_stone",     "name": "石板小路",       "ico": "🪨", "price": 12_000,  "slot": "path",  "legacy": True,
     "desc": "提前铺设下一档石板步道；满级时点缀金边饰石"},
    {"id": "pinwheel_bed",   "name": "彩虹风车花圃",   "ico": "🌷", "price": 18_000,  "slot": "yard",
     "desc": "前院彩色小花圃，3 支彩虹风车迎风轻转"},
    {"id": "scarecrow",      "name": "呆萌稻草人",     "ico": "🧸", "price": 20_000,  "slot": "prop",  "legacy": True,
     "desc": "守在右田边的暖萌草帽稻草人，全等级可见"},
    {"id": "bunting",        "name": "庆典三角彩旗",   "ico": "🚩", "price": 24_000,  "slot": "yard",
     "desc": "横跨菜田后方的彩色三角旗绳，夜晚亮起柔光灯珠"},
    {"id": "beehive",        "name": "蜂蜜养蜂箱",     "ico": "🐝", "price": 35_000,  "slot": "yard",
     "desc": "左前草坪的鹅黄蜂箱，3 只小蜜蜂绕箱飞舞"},
    {"id": "mini_bubble",    "name": "迷你泡泡机",     "ico": "🫧", "price": 40_000,  "slot": "yard", "unlock_lv": 8,
     "desc": "Lv.8 解锁的新人入门特效摆件，前院左畔轻轻吐出彩光小肥皂泡"},
    {"id": "cottage",        "name": "田园小屋",       "ico": "🏡", "price": 45_000,  "slot": "house", "legacy": True,
     "desc": "红瓦白墙软陶小花园屋，可与其它地标同时摆出"},
    {"id": "sakura_tea",     "name": "樱花茶亭桌",     "ico": "🍵", "price": 55_000,  "slot": "yard",
     "desc": "右前庭院的粉红和伞茶座，樱花瓣随风飘落"},
    {"id": "mushroom_lamps", "name": "发光蘑菇灯阵",   "ico": "🍄", "price": 68_000,  "slot": "yard",
     "desc": "田前右角的软陶小蘑菇丛，夜晚散发暖色呼吸微光"},
    {"id": "waterwheel",     "name": "花园水车",       "ico": "🎡", "price": 80_000,  "slot": "prop",  "legacy": True,
     "desc": "左侧溪畔缓缓旋转的木质水车"},
    {"id": "camp_tent",      "name": "露营小帐篷",     "ico": "⛺", "price": 85_000,  "slot": "yard",
     "desc": "前院奶油尖顶帐篷与圆石小篝火，夜晚火光跃动"},
    {"id": "firefly_jars",   "name": "萤火玻璃罐灯",   "ico": "✨", "price": 110_000, "slot": "yard",
     "desc": "环绕菜田四角的萤火虫玻璃罐，夜里星火闪烁"},
    {"id": "fountain",       "name": "喷泉花坛",       "ico": "⛲", "price": 135_000, "slot": "house", "legacy": True,
     "desc": "水柱欢跃的软陶花园喷泉，全等级清晰可见"},
    {"id": "lucky_cat",      "name": "招财猫摆件",     "ico": "🐱", "price": 140_000, "slot": "yard",
     "desc": "前院红垫圆润招财猫，左爪循环招手送财运"},
    {"id": "onsen_pool",     "name": "露天温泉石池",   "ico": "♨️", "price": 180_000, "slot": "yard",
     "desc": "屋侧石砌汤池，热气袅袅、夜晚泉水泛微蓝柔光"},
    {"id": "gold_mill",      "name": "黄金风车",       "ico": "🌬️", "price": 210_000, "slot": "house", "legacy": True,
     "desc": "后院巍峨转动的大风车，夜晚翼梢微光"},
    {"id": "hot_balloon",    "name": "彩虹热气球",     "ico": "🎈", "price": 240_000, "slot": "sky",
     "desc": "悬浮在右后云海上空的彩虹热气球，夜晚喷火暖亮"},
    {"id": "carousel",       "name": "旋转木马音乐盒", "ico": "🎠", "price": 290_000, "slot": "yard",
     "desc": "右后草坪的粉顶旋转木马，4 匹小马起伏转圈"},
    {"id": "star_house",     "name": "星空温室",       "ico": "🌌", "price": 320_000, "slot": "house", "legacy": True,
     "desc": "璀璨蓝紫条纹穹顶温室，夜晚星光透窗而出"},
    {"id": "sky_lanterns",   "name": "祈福孔明灯阵",   "ico": "🏮", "price": 360_000, "slot": "sky",
     "desc": "7 盏暖金孔明灯绕浮岛后空缓缓飘升闪烁"},
    {"id": "ferris_wheel",   "name": "迷你摩天轮",     "ico": "🎡", "price": 480_000,   "slot": "yard",
     "desc": "后院正中压轴地标，8 座彩色轿厢匀速转动、夜亮星环"},
    # 4.5.0 新增 5 件高阶温馨特效奇观装饰（零真光源，全自发光 + 粒子柔光）
    {"id": "sakura_tree",    "name": "千年樱花许愿树", "ico": "🌸", "price": 680_000,   "slot": "yard",
     "desc": "挂满暖金许愿签的大樱花树，全院飘洒柔和粉色花瓣雨"},
    {"id": "rainbow_arch",   "name": "彩虹云桥光拱",   "ico": "🌈", "price": 950_000,   "slot": "yard",
     "desc": "横跨田后的七彩柔光云朵彩虹桥，夜晚化作微光星彩带"},
    {"id": "bubble_machine", "name": "复古泡泡花园机", "ico": "🫧", "price": 1_200_000, "slot": "yard",
     "desc": "软陶铜色泡泡风车机，持续吐出七彩反光大肥皂泡飘向空中"},
    {"id": "observatory",    "name": "星愿流星观测台", "ico": "🔭", "price": 1_600_000, "slot": "yard",
     "desc": "圆顶黄铜望远镜小屋，夜晚定时划过温柔金色小流星"},
    {"id": "fairy_treehouse","name": "浮空精灵树屋岛", "ico": "✨", "price": 2_200_000, "slot": "sky",
     "desc": "悬浮在侧边云海的发光迷你精灵树屋与吊桥，飘出星光音符"},
)
FARM_DECOR_BY_ID: dict[str, dict] = {d["id"]: d for d in FARM_DECORS}
LEGACY_DECOR_IDS: frozenset[str] = frozenset(d["id"] for d in FARM_DECORS if d.get("legacy"))


def active_decor_set(decor_active=None, decor_eq=None) -> set[str]:
    """统一提取当前生效的合法装饰编号集合：
    - 优先读取新版 decor_active（支持全 27 件同时摆出）；
    - 旧存档或旧好友快照仅有 decor_eq 时自动兼容提取；
    - 任何认不出的装饰编号或非法类型一律安全忽略。
    """
    out: set[str] = set()
    if decor_active is not None:
        if isinstance(decor_active, (list, tuple, set, frozenset)):
            for x in decor_active:
                if isinstance(x, str) and x in FARM_DECOR_BY_ID:
                    out.add(x)
        return out
    if isinstance(decor_eq, dict):
        for v in decor_eq.values():
            if isinstance(v, str) and v in FARM_DECOR_BY_ID:
                out.add(v)
    return out


def legacy_decor_eq(active_ids) -> dict[str, str]:
    """从按件开关集合生成旧版 decor_eq 兼容映射（只填旧版认识的 8 件，避免旧客户端看到陌生编号）。"""
    active = {x for x in (active_ids or ()) if isinstance(x, str) and x in LEGACY_DECOR_IDS}
    eq: dict[str, str] = {}
    # FARM_DECORS 已按价位升序排列，后覆盖前意味着同旧槽位优先保留更高阶的给旧版客户端展示
    for d in FARM_DECORS:
        did = d["id"]
        if did in active:
            eq[d["slot"]] = did
    return eq


# ---------------------------------------------------------------- 4.6.3 3D 装饰布局单一数据源与零穿插几何校验
ISLAND_STD: dict[str, float] = {"cx": 0.0, "cz": 0.3, "rx": 6.85, "rz_back": 5.5, "rz_front": 6.5, "p": 5.0}
ISLAND_BIG: dict[str, float] = {"cx": 0.0, "cz": 0.3, "rx": 8.6, "rz_back": 7.0, "rz_front": 7.8, "p": 5.0}
EXPAND_SX: float = ISLAND_BIG["rx"] / ISLAND_STD["rx"]
EXPAND_SZ: float = ISLAND_BIG["rz_back"] / ISLAND_STD["rz_back"]
FIELD_Z0: float = 0.3

ESTATE_TIER_LEVELS: tuple[int, ...] = (1, 6, 13, 21, 31)
ESTATE_PATH_PTS: tuple[tuple[float, float], ...] = (
    (-3.35, -1.85), (-3.2, -1.25), (-3.05, -0.65), (-2.98, 0.0),
    (-2.98, 0.65), (-2.95, 1.3), (-2.88, 1.95), (-2.7, 2.55),
    (-2.3, 3.05), (-1.65, 3.3), (-0.95, 3.4), (-0.2, 3.45), (0.6, 3.45),
)
ESTATE_FENCE_LINES: tuple[tuple[tuple[float, float], tuple[float, float]], ...] = (
    ((-5.35, -4.35), (5.35, -4.35)),
    ((-5.35, -4.35), (-5.35, 3.55)),
    ((5.35, -4.35), (5.35, 3.55)),
)
ESTATE_LAMP_SPOTS: tuple[tuple[float, float], ...] = (
    (-3.45, -1.30), (-3.15, 3.35), (2.88, 3.25), (-2.88, 0.62),
    (2.85, -1.25), (-5.02, -1.65), (1.35, -3.95), (5.05, 0.92),
)

# 27 件装饰布局单一数据源（基准小岛坐标，扩建时自动乘 EXPAND_SX/EXPAND_SZ；rot 为 0~359 整数角度）
DECOR_LAYOUT_SPECS: dict[str, dict] = {
    # 升级类（不占独立位置）
    "fence_wood":      {"x": 0.0,   "z": 0.0,   "rot": 0,   "scale": 1.0,  "r": 0.0,  "movable": False, "kind": "upgrade",  "grade": 1},
    "path_stone":      {"x": 0.0,   "z": 0.0,   "rot": 0,   "scale": 1.0,  "r": 0.0,  "movable": False, "kind": "upgrade",  "grade": 1},
    # 田边 / 田后自适应类（随 3×3 / 4×4 / 5×5 动态贴合）
    "bunting":         {"x": 0.0,   "z": -2.22, "rot": 0,   "scale": 1.0,  "r": 0.10, "movable": False, "kind": "adaptive", "grade": 1},
    "firefly_jars":    {"x": 0.0,   "z": 0.0,   "rot": 0,   "scale": 1.0,  "r": 0.12, "movable": False, "kind": "adaptive", "grade": 2},
    "rainbow_arch":    {"x": 0.0,   "z": -2.84, "rot": 0,   "scale": 1.0,  "r": 0.36, "movable": False, "kind": "adaptive", "grade": 4},
    # 天空悬浮类（浮岛云海外空）
    "hot_balloon":     {"x": 3.55,  "z": -4.75, "y": 1.35,  "rot": 340, "scale": 0.96, "r": 0.0, "movable": False, "kind": "sky", "grade": 3},
    "sky_lanterns":    {"x": 1.65,  "z": -5.05, "y": 0.0,   "rot": 0,   "scale": 1.0,  "r": 0.0, "movable": False, "kind": "sky", "grade": 3},
    "fairy_treehouse": {"x": 5.65,  "z": -5.15, "y": 0.65,  "rot": 129, "scale": 0.96, "r": 0.0, "movable": False, "kind": "sky", "grade": 4},
    # 19 件可自由拖动 & 旋转的地面摆件（5 档 × 2 岛型全开 0 穿插）
    "pinwheel_bed":    {"x": -0.92, "z": 4.14,  "rot": 6,   "scale": 0.85, "r": 0.34, "movable": True,  "kind": "ground",   "grade": 1},
    "scarecrow":       {"x": 3.22,  "z": 1.05,  "rot": 336, "scale": 0.82, "r": 0.36, "movable": True,  "kind": "ground",   "grade": 1},
    "beehive":         {"x": -3.28, "z": 4.45,  "rot": 20,  "scale": 0.95, "r": 0.36, "movable": True,  "kind": "ground",   "grade": 1},
    "mini_bubble":     {"x": -3.02, "z": 5.55,  "rot": 17,  "scale": 0.92, "r": 0.34, "movable": True,  "kind": "ground",   "grade": 1},
    "cottage":         {"x": 4.46,  "z": 0.18,  "rot": 334, "scale": 0.48, "r": 0.52, "movable": True,  "kind": "ground",   "grade": 1},
    "sakura_tea":      {"x": 3.45,  "z": 2.42,  "rot": 343, "scale": 0.84, "r": 0.48, "movable": True,  "kind": "ground",   "grade": 2},
    "mushroom_lamps":  {"x": 2.28,  "z": 3.68,  "rot": 346, "scale": 0.90, "r": 0.38, "movable": True,  "kind": "ground",   "grade": 2},
    "waterwheel":      {"x": -4.62, "z": 0.42,  "rot": 38,  "scale": 0.90, "r": 0.44, "movable": True,  "kind": "ground",   "grade": 2},
    "camp_tent":       {"x": 3.05,  "z": 4.85,  "rot": 340, "scale": 0.85, "r": 0.56, "movable": True,  "kind": "ground",   "grade": 2},
    "fountain":        {"x": -0.52, "z": 5.12,  "rot": 0,   "scale": 0.68, "r": 0.54, "movable": True,  "kind": "ground",   "grade": 2},
    "lucky_cat":       {"x": 0.55,  "z": 4.25,  "rot": 7,   "scale": 0.92, "r": 0.34, "movable": True,  "kind": "ground",   "grade": 2},
    "onsen_pool":      {"x": -4.48, "z": -0.92, "rot": 16,  "scale": 0.84, "r": 0.56, "movable": True,  "kind": "ground",   "grade": 3},
    "gold_mill":       {"x": 0.62,  "z": -3.64, "rot": 13,  "scale": 0.72, "r": 0.48, "movable": True,  "kind": "ground",   "grade": 3},
    "carousel":        {"x": 3.15,  "z": -2.28, "rot": 347, "scale": 0.74, "r": 0.54, "movable": True,  "kind": "ground",   "grade": 3},
    "star_house":      {"x": 4.42,  "z": 1.52,  "rot": 332, "scale": 0.62, "r": 0.52, "movable": True,  "kind": "ground",   "grade": 3},
    "ferris_wheel":    {"x": -0.55, "z": -3.65, "rot": 6,   "scale": 0.80, "r": 0.48, "movable": True,  "kind": "ground",   "grade": 3},
    "sakura_tree":     {"x": 4.42,  "z": -1.42, "rot": 340, "scale": 0.86, "r": 0.60, "movable": True,  "kind": "ground",   "grade": 4},
    "bubble_machine":  {"x": 1.68,  "z": 4.95,  "rot": 349, "scale": 0.96, "r": 0.54, "movable": True,  "kind": "ground",   "grade": 4},
    "observatory":     {"x": -4.25, "z": 5.25,  "rot": 16,  "scale": 0.94, "r": 0.62, "movable": True,  "kind": "ground",   "grade": 4},
}
MOVABLE_DECOR_IDS: frozenset[str] = frozenset(k for k, v in DECOR_LAYOUT_SPECS.items() if v["movable"])
WONDER_DECOR_IDS: frozenset[str] = frozenset(k for k, v in DECOR_LAYOUT_SPECS.items() if v["grade"] >= 4)


def estate_tier_of(level: int) -> int:
    lv = max(1, int(level or 1))
    tier = 0
    for i, req in enumerate(ESTATE_TIER_LEVELS):
        if lv >= req:
            tier = i
    return tier


def field_half_world(dim: int) -> float:
    return (int(dim) * (1.06 if int(dim) >= 5 else 1.12)) / 2.0


def inside_island_world(x: float, z: float, margin: float, expanded: bool) -> bool:
    isl = ISLAND_BIG if expanded else ISLAND_STD
    rx = isl["rx"] - margin
    rz = (isl["rz_back"] if z < isl["cz"] else isl["rz_front"]) - margin
    if rx <= 1e-6 or rz <= 1e-6:
        return False
    u = abs((x - isl["cx"]) / rx)
    v = abs((z - isl["cz"]) / rz)
    return (u ** isl["p"] + v ** isl["p"]) < 0.96


def _seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    vx, vz = bx - ax, bz - az
    l2 = vx * vx + vz * vz
    if l2 <= 1e-9:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / l2))
    return math.hypot(px - (ax + vx * t), pz - (az + vz * t))


def dist_to_path_world(x: float, z: float, expanded: bool) -> float:
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    pts = [(px * sx, pz * sz) for px, pz in ESTATE_PATH_PTS]
    return min(_seg_dist(x, z, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1))


def dist_to_fence_world(x: float, z: float, expanded: bool) -> float:
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    return min(
        _seg_dist(x, z, a[0] * sx, a[1] * sz, b[0] * sx, b[1] * sz)
        for a, b in ESTATE_FENCE_LINES
    )


def dist_to_creek_world(x: float, z: float, expanded: bool) -> float:
    isl = ISLAND_BIG if expanded else ISLAND_STD
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    cx1, cz1 = -4.85 * sx, 3.6 * sz
    a = math.atan2(0.82, -1.0)
    c, s = math.cos(a), math.sin(a)
    k = 2.0 / isl["p"]
    rz = isl["rz_back"] if s < 0 else isl["rz_front"]
    fx = isl["cx"] + isl["rx"] * math.copysign(abs(c) ** k, c)
    fz = isl["cz"] + rz * math.copysign(abs(s) ** k, s)
    return _seg_dist(x, z, cx1, cz1, fx, fz)


def field_rect_dist(x: float, z: float, dim: int) -> float:
    fh = field_half_world(dim) + 0.16
    dx = max(0.0, abs(x) - fh)
    dz = max(0.0, abs(z - FIELD_Z0) - fh)
    return math.hypot(dx, dz)


def showcase_obstacles(expanded: bool) -> list[dict]:
    sx = EXPAND_SX if expanded else 1.0
    zb = -3.12 if expanded else -2.56
    return [
        {"id": "showcase_0", "x": round(-1.05 * sx, 3), "z": round(zb, 3), "r": 0.44},
        {"id": "showcase_1", "x": 0.0, "z": round(zb - 0.08, 3), "r": 0.44},
        {"id": "showcase_2", "x": round(1.05 * sx, 3), "z": round(zb, 3), "r": 0.44},
    ]


def adaptive_decor_params(did: str, expanded: bool, dim: int) -> dict:
    """返回自适应固定装饰（彩旗/萤火罐/彩虹云桥）的几何跨度与贴地锚点圆列表。"""
    fh = field_half_world(dim)
    if did == "bunting":
        bx = round(fh + 0.14, 3)
        bz = round(FIELD_Z0 - fh - 0.28, 3)
        return {"half": bx, "z": bz, "anchors": [
            {"id": "bunting_L", "x": -bx, "z": bz, "r": 0.10, "ignore_path": False},
            {"id": "bunting_R", "x": bx, "z": bz, "r": 0.10, "ignore_path": False},
        ]}
    if did == "rainbow_arch":
        span = 2.52 if expanded else 1.98
        rz = -3.44 if expanded else -2.84
        return {"span": span, "z": rz, "anchors": [
            {"id": "rainbow_L", "x": -span, "z": rz, "r": 0.36, "ignore_path": False},
            {"id": "rainbow_R", "x": span, "z": rz, "r": 0.36, "ignore_path": False},
        ]}
    if did == "firefly_jars":
        fx = round(fh + 0.30, 3)
        zb = round(FIELD_Z0 - fh + 0.28, 3)
        zf = round(FIELD_Z0 + fh - 0.24, 3)
        return {"span_x": fx, "z_back": zb, "z_front": zf, "anchors": [
            {"id": "ff_TL", "x": -fx, "z": zb, "r": 0.12, "ignore_path": True},
            {"id": "ff_TR", "x": fx, "z": zb, "r": 0.12, "ignore_path": False},
            {"id": "ff_BL", "x": -fx, "z": zf, "r": 0.12, "ignore_path": True},
            {"id": "ff_BR", "x": fx, "z": zf, "r": 0.12, "ignore_path": False},
        ]}
    return {"anchors": []}


def estate_fixed_objects(tier: int, expanded: bool, *, active_decors=None) -> list[dict]:
    """返回指定等级档与岛型下的全部庄园固定物件（世界坐标、旋转、缩放与占地圆）。
    当玩家摆出商店版豪华喷泉（fountain）或呆萌稻草人（scarecrow）时，自动隐藏同槽位免费素款。
    """
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    act = set(active_decors or ())
    t = max(0, min(4, int(tier)))
    out: list[dict] = []

    def _add(oid: str, kind: str, bx: float, bz: float, r: float, *,
             rot: float = 0.0, scale: float = 1.0, ignore_path: bool = False, ignore_fence: bool = False,
             extra: dict | None = None) -> None:
        row: dict = {
            "id": oid, "kind": kind,
            "x": round(bx * sx, 3), "z": round(bz * sz, 3),
            "rot": round(rot, 3), "scale": scale, "r": r,
            "ignore_path": ignore_path, "ignore_fence": ignore_fence,
        }
        if extra:
            row.update(extra)
        out.append(row)

    house_r = (0.92, 1.05, 1.12, 1.22, 1.32)[t]
    _add("main_house", "main_house", -3.82, -2.86 if t >= 3 else -2.82, house_r, rot=0.5)
    _add("sign", "sign", -2.55, 3.92, 0.44, rot=0.62)
    if t >= 1:
        _add("mailbox", "mailbox", -1.85, 4.18, 0.22, rot=0.4)
    _add("pet_house", "pet_house", 3.25, -0.15, 0.50, rot=-0.64)
    # 3 棵装饰果树位于左右外草坪（围墙外侧安全区，不挤占院内）
    _add("tree_ne", "tree", 5.82, -2.65, 0.50, extra={"seed": 1, "treeScale": 1.0, "fruit": 0xff6b6b}, ignore_fence=True)
    _add("tree_nw", "tree", -5.85, -2.45, 0.48, extra={"seed": 2, "treeScale": 0.8}, ignore_fence=True)
    _add("tree_se", "tree", 5.82, 2.55, 0.48, extra={"seed": 3, "treeScale": 0.72, "fruit": 0xffa94d}, ignore_fence=True)
    _add("bush_1", "bush", 4.55, 4.85, 0.34, extra={"seed": 1, "flowers": 0xff8fa3})
    _add("bush_2", "bush", 5.45, 4.05, 0.34, rot=0.4, extra={"seed": 2, "flowers": 0xffd43b})

    if t == 0:
        _add("haystack", "haystack", 4.45, -2.72, 0.48, rot=-0.45, scale=0.78)
        _add("stump", "stump", -4.48, 1.68, 0.25)
        if "scarecrow" not in act:
            _add("free_scarecrow", "free_scarecrow", -3.88, 0.85, 0.28, rot=0.6, scale=0.9)
    if t >= 1:
        _add("pond", "bridge_pond" if t >= 4 else "pond", -4.25, 2.75, 0.80)
        _add("haystack", "haystack", 4.45, -2.72, 0.48, rot=-0.45, scale=0.78)
    if t >= 2:
        _add("arch", "arch", -2.97, -0.30, 0.44, ignore_path=True)
        _add("well", "well", 2.24, -3.70, 0.44, rot=0.3)
        _add("bench", "bench", -3.90, 1.48, 0.40, rot=round(math.pi / 2 + 0.15, 3))
    if t >= 3:
        if "fountain" not in act:
            _add("free_fountain", "free_fountain", -1.92, 5.18, 0.54, scale=0.74)
        _add("bush_3", "bush", 2.38, 5.72, 0.32, rot=-0.2, extra={"seed": 4, "flowers": 0xffffff})
    if t >= 4:
        _add("gazebo", "gazebo", 3.45, -3.55, 0.62, scale=0.72)
        _add("statue", "statue", 0.35, 5.78, 0.34, rot=0.6)

    n_lamps = (0, 2, 4, 6, 8)[t]
    for i in range(n_lamps):
        lx, lz = ESTATE_LAMP_SPOTS[i]
        _add(f"lamp_{i}", "lamp", lx, lz, 0.13, ignore_path=True, extra={"withLight": i < 4})
    return out


def clean_decor_pos_entry(did: str, raw) -> list | None:
    """校验单件自定义摆放坐标 [x, z, deg]（基准小岛坐标，保留 2 位小数，deg 为 0~359 整数角度）。"""
    spec = DECOR_LAYOUT_SPECS.get(did)
    if not spec or not spec["movable"]:
        return None
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    rx, rz, rdeg = raw
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (rx, rz, rdeg)):
        return None
    fx, fz, fd = float(rx), float(rz), float(rdeg)
    if not (math.isfinite(fx) and math.isfinite(fz) and math.isfinite(fd)):
        return None
    if not (-8.0 <= fx <= 8.0 and -7.0 <= fz <= 8.0):
        return None
    deg = int(round(fd)) % 360
    return [round(fx, 2), round(fz, 2), deg]


def clean_decor_pos_map(raw, *, owned=None, active=None) -> dict[str, list]:
    """清洗自定义坐标表：只保留合法、可拖、在拥有/激活集合内且数值有限的项。"""
    if not isinstance(raw, dict):
        return {}
    allow = set(MOVABLE_DECOR_IDS)
    if owned is not None:
        allow &= set(owned)
    if active is not None:
        allow &= set(active)
    out: dict[str, list] = {}
    for did, val in raw.items():
        if not isinstance(did, str) or did not in allow:
            continue
        cleaned = clean_decor_pos_entry(did, val)
        if cleaned is not None:
            out[did] = cleaned
        if len(out) >= len(MOVABLE_DECOR_IDS):
            break
    return out


def check_decor_placement(
    did: str,
    bx: float,
    bz: float,
    *,
    tier: int,
    expanded: bool,
    dim: int,
    active_decors=None,
    other_circles: list[tuple[str, float, float, float]] | None = None,
    fixed_objs: list[dict] | None = None,
) -> tuple[bool, str]:
    """校验单件可拖装饰放在基准坐标 (bx, bz) 时在当前岛型/档位下是否完全合法（零碰撞、不出界）。"""
    spec = DECOR_LAYOUT_SPECS.get(did)
    if not spec or not spec["movable"]:
        return False, "该装饰不支持拖动"
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    wx, wz = bx * sx, bz * sz
    r = float(spec["r"])

    if not inside_island_world(wx, wz, r + 0.25, expanded):
        return False, "超出浮岛边缘"
    if field_rect_dist(wx, wz, dim) < r:
        return False, "不能压在菜田上"
    for sc in showcase_obstacles(expanded):
        if math.hypot(wx - sc["x"], wz - sc["z"]) < r + sc["r"] + 0.05:
            return False, "与展台重叠"
    if dist_to_path_world(wx, wz, expanded) < r + 0.34:
        return False, "不能挡住石板小路"
    if dist_to_fence_world(wx, wz, expanded) < r + 0.16:
        return False, "不能压在围栏上"
    if dist_to_creek_world(wx, wz, expanded) < r + 0.36:
        return False, "不能压在小溪上"

    act = set(active_decors or ())
    fobjs = fixed_objs if fixed_objs is not None else estate_fixed_objects(tier, expanded, active_decors=act)
    for fo in fobjs:
        if math.hypot(wx - fo["x"], wz - fo["z"]) < r + fo["r"] + 0.05:
            return False, "与庄园建筑重叠"
    for adid in ("bunting", "rainbow_arch", "firefly_jars"):
        if adid in act:
            for anc in adaptive_decor_params(adid, expanded, dim)["anchors"]:
                if math.hypot(wx - anc["x"], wz - anc["z"]) < r + anc["r"] + 0.05:
                    return False, "与田边装饰重叠"
    for oid, ox, oz, orad in (other_circles or ()):
        if oid != did and math.hypot(wx - ox, wz - oz) < r + orad + 0.05:
            return False, "与其它装饰重叠"
    return True, ""


def validate_decor_layout(
    pos_map: dict,
    *,
    owned,
    active,
    tier: int,
    expanded: bool,
    dim: int,
) -> tuple[bool, str, dict[str, list]]:
    """整表校验玩家提交的自定义摆放方案（基准坐标），返回 (是否合法, 错误提示, 清洗后的 pos_map)。"""
    if not isinstance(pos_map, dict):
        return False, "布局格式错误", {}
    if len(pos_map) > len(MOVABLE_DECOR_IDS):
        return False, "布局条目过多", {}
    own = set(owned or ())
    act = set(active or ())
    cleaned: dict[str, list] = {}
    for did, val in pos_map.items():
        if not isinstance(did, str) or did not in MOVABLE_DECOR_IDS or did not in own:
            return False, f"无效或未拥有的装饰：{did}", {}
        c = clean_decor_pos_entry(did, val)
        if c is None:
            return False, f"坐标数值非法：{did}", {}
        cleaned[did] = c

    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    fobjs = estate_fixed_objects(tier, expanded, active_decors=act)
    # 构造全部已摆出可拖装饰的世界圆，检查所有自定义件（以及它们与默认位已摆出件）之间均无碰撞
    placed: list[tuple[str, float, float, float]] = []
    for did in sorted(act & MOVABLE_DECOR_IDS):
        sp = DECOR_LAYOUT_SPECS[did]
        bx, bz = (cleaned[did][0], cleaned[did][1]) if did in cleaned else (sp["x"], sp["z"])
        placed.append((did, bx * sx, bz * sz, float(sp["r"])))

    for did in sorted(cleaned):
        if did not in act:
            # 未摆出的已拥有件只校验浮岛基本边界，摆出时若冲突会自动避让
            sp = DECOR_LAYOUT_SPECS[did]
            if not inside_island_world(cleaned[did][0] * sx, cleaned[did][1] * sz, float(sp["r"]) + 0.25, expanded):
                return False, "超出浮岛边缘", {}
            continue
        ok, reason = check_decor_placement(
            did, cleaned[did][0], cleaned[did][1],
            tier=tier, expanded=expanded, dim=dim,
            active_decors=act, other_circles=placed, fixed_objs=fobjs,
        )
        if not ok:
            name = FARM_DECOR_BY_ID.get(did, {}).get("name", did)
            return False, f"「{name}」{reason}", {}
    return True, "ok", cleaned


def resolve_layout_conflicts(
    pos_map: dict[str, list],
    *,
    active,
    tier: int,
    expanded: bool,
    dim: int,
) -> tuple[dict[str, list], list[str]]:
    """换档或扩建后自动检查并避让冲突的自定义装饰，返回 (新布局, 被挪动的装饰 ID 列表)。"""
    act = set(active or ())
    new_map = {k: list(v) for k, v in (pos_map or {}).items()}
    moved: list[str] = []
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    fobjs = estate_fixed_objects(tier, expanded, active_decors=act)

    # 先固定未自定义件的位置
    occupied: list[tuple[str, float, float, float]] = []
    for did in sorted(act & MOVABLE_DECOR_IDS):
        if did not in new_map:
            sp = DECOR_LAYOUT_SPECS[did]
            occupied.append((did, sp["x"] * sx, sp["z"] * sz, float(sp["r"])))

    # 逐件校验自定义件，冲突则螺旋搜索最近合法空位，不行则回退默认位
    for did in sorted(k for k in new_map if k in act and k in MOVABLE_DECOR_IDS):
        bx, bz, deg = new_map[did]
        sp = DECOR_LAYOUT_SPECS[did]
        ok, _ = check_decor_placement(
            did, bx, bz, tier=tier, expanded=expanded, dim=dim,
            active_decors=act, other_circles=occupied, fixed_objs=fobjs,
        )
        if ok:
            occupied.append((did, bx * sx, bz * sz, float(sp["r"])))
            continue

        found = None
        for ring in range(1, 28):
            rad = ring * 0.25
            steps = max(12, ring * 8)
            for s in range(steps):
                ang = (s / steps) * math.tau
                cx = round(bx + math.cos(ang) * rad, 2)
                cz = round(bz + math.sin(ang) * rad, 2)
                ok2, _ = check_decor_placement(
                    did, cx, cz, tier=tier, expanded=expanded, dim=dim,
                    active_decors=act, other_circles=occupied, fixed_objs=fobjs,
                )
                if ok2:
                    found = [cx, cz, deg]
                    break
            if found is not None:
                break
        if found is not None:
            new_map[did] = found
            occupied.append((did, found[0] * sx, found[1] * sz, float(sp["r"])))
        else:
            # 极端拥挤时回退到保证无冲突的默认坐标
            new_map.pop(did, None)
            occupied.append((did, sp["x"] * sx, sp["z"] * sz, float(sp["r"])))
        moved.append(did)
    return new_map, moved


def effective_decor_layout(
    pos_map: dict[str, list] | None,
    *,
    active,
    tier: int,
    expanded: bool,
    dim: int,
    include_obstacles: bool = False,
) -> dict:
    """汇总发给 3D 网页端的完整庄园与装饰布局数据（单一数据源，前端只按此渲染）。"""
    act = set(active or ())
    pmap = pos_map if isinstance(pos_map, dict) else {}
    sx = EXPAND_SX if expanded else 1.0
    sz = EXPAND_SZ if expanded else 1.0
    fixed_objs = estate_fixed_objects(tier, expanded, active_decors=act)

    decors_out: list[dict] = []
    for d in FARM_DECORS:
        did = d["id"]
        if did not in act:
            continue
        sp = DECOR_LAYOUT_SPECS[did]
        kind = sp["kind"]
        row: dict = {
            "id": did, "name": d["name"], "kind": kind,
            "movable": bool(sp["movable"]), "grade": int(sp["grade"]),
            "scale": float(sp["scale"]), "r": float(sp["r"]),
        }
        if kind == "ground":
            custom = pmap.get(did)
            if isinstance(custom, (list, tuple)) and len(custom) == 3:
                bx, bz, deg = float(custom[0]), float(custom[1]), int(custom[2]) % 360
                row["custom"] = True
            else:
                bx, bz, deg = float(sp["x"]), float(sp["z"]), int(sp["rot"]) % 360
            row["bx"] = round(bx, 2)
            row["bz"] = round(bz, 2)
            row["x"] = round(bx * sx, 3)
            row["z"] = round(bz * sz, 3)
            row["deg"] = deg
            row["defBx"] = float(sp["x"])
            row["defBz"] = float(sp["z"])
            row["defDeg"] = int(sp["rot"]) % 360
        elif kind == "sky":
            bx, bz, deg = float(sp["x"]), float(sp["z"]), int(sp["rot"]) % 360
            row["x"] = round(bx * sx, 3)
            row["z"] = round(bz * sz, 3)
            row["y"] = float(sp.get("y", 0.0))
            row["deg"] = deg
        elif kind == "adaptive":
            row["params"] = adaptive_decor_params(did, expanded, dim)
        decors_out.append(row)

    res: dict = {"decorLayout": decors_out, "fixedLayout": fixed_objs}
    if include_obstacles:
        obs: list[dict] = []
        for fo in fixed_objs:
            obs.append({"id": fo["id"], "x": fo["x"], "z": fo["z"], "r": fo["r"]})
        for sc in showcase_obstacles(expanded):
            obs.append({"id": sc["id"], "x": sc["x"], "z": sc["z"], "r": sc["r"]})
        for adid in ("bunting", "rainbow_arch", "firefly_jars"):
            if adid in act:
                for anc in adaptive_decor_params(adid, expanded, dim)["anchors"]:
                    obs.append({"id": anc["id"], "x": anc["x"], "z": anc["z"], "r": anc["r"]})
        res["obstacles"] = obs
    return res

PET_SHOP_ITEMS: tuple[dict, ...] = (
    {"id": "farm_treat",   "name": "农场特制宠粮", "ico": "🥫", "price": 2_000,  "kind": "care",     "limit": ("day", 2),
     "desc": "立即给萌宠 +30 饱食度、+18 心情、+20 经验（每日限 2）"},
    {"id": "farm_dye",     "name": "田园染色瓶",   "ico": "🎨", "price": 3_500,  "kind": "dye",      "limit": ("day", 3),
     "desc": "为宠物当前部位染上田园限定色或自选色（每日限 3）"},
    {"id": "gacha_ticket", "name": "扭蛋券",       "ico": "🎫", "price": 12_000, "kind": "ticket",   "limit": ("week", 3),
     "desc": "兑换 1 张宠物扭蛋券（每周限 3 张，不破坏扭蛋平衡）"},
    {"id": "pass_bundle",  "name": "通行证积分包", "ico": "⭐", "price": 8_000,  "kind": "pass",     "limit": ("week", 2),
     "desc": "兑换 +50 萌宠通行证积分（每周限 2 份）"},
    {"id": "acc_wreath",   "name": "太阳花环",     "ico": "🌻", "price": 25_000, "kind": "acc",      "acc_id": "sun_wreath",   "limit": ("once", 1),
     "desc": "农场商店限定头饰 · 永久解锁宠物衣橱装扮"},
    {"id": "acc_basket",   "name": "小菜篮",       "ico": "🧺", "price": 38_000, "kind": "acc",      "acc_id": "farm_basket",  "limit": ("once", 1),
     "desc": "农场商店限定手持 · 永久解锁宠物衣橱装扮"},
    {"id": "acc_bee",      "name": "蜜蜂小背包",   "ico": "🐝", "price": 55_000, "kind": "acc",      "acc_id": "bee_pack",     "limit": ("once", 1),
     "desc": "农场商店限定背饰 · 永久解锁宠物衣橱装扮"},
    {"id": "acc_clover",   "name": "幸运四叶草",   "ico": "🍀", "price": 75_000, "kind": "acc",      "acc_id": "lucky_clover", "limit": ("once", 1),
     "desc": "农场商店限定头顶挂件 · 永久解锁宠物衣橱装扮"},
    {"id": "season_bless", "name": "星辉赛季礼盒", "ico": "🌟", "price": 18_000, "kind": "prestige", "limit": ("none", 0),
     "desc": "满级长期荣誉消耗 · 递增定价（封顶 80,000），提升星辉荣誉 +1 并给宠物 +10 心情"},
)
PET_SHOP_BY_ID: dict[str, dict] = {x["id"]: x for x in PET_SHOP_ITEMS}

FARM_DYE_PALETTE: tuple[tuple[str, str], ...] = (
    ("#F2C96B", "麦穗金"),
    ("#69DB7C", "嫩芽绿"),
    ("#FF922B", "南瓜橘"),
    ("#FF6B8A", "草莓粉"),
    ("#4DABF7", "晴空蓝"),
    ("#AE3EC9", "浆果紫"),
)

# ---------------------------------------------------------------- 每周赛季 5 大榜单（含热心园丁榜）
SEASON_BOARDS: tuple[tuple[str, str, str, str], ...] = (
    ("gold",  "💰 资产增长榜", "本周净赚金币",   "🌾 丰收大亨"),
    ("giant", "✨ 巨型榜",     "本周巨型与变异", "✨ 巨物传说"),
    ("steal", "🕵️ 偷菜王",     "本周偷菜/采露珠", "🕵️ 妙手农侠"),
    ("guard", "🐾 看门王",     "本周宠物抓贼",   "🐾 铁面神犬"),
    ("water", "💧 热心园丁榜", "本周帮好友浇水", "💧 甘霖园丁"),
)
SEASON_BOARD_BY_ID: dict[str, tuple[str, str, str, str]] = {b[0]: b for b in SEASON_BOARDS}
SEASON_TOP3_ACC_ID = "harvest_ribbon"

# 办公室每周合作订单（含贡献前 3 名额外加奖）
COOP_REWARD_GOLD = 15_000
COOP_REWARD_TICKETS = 2
COOP_REWARD_PASS_PTS = 80
COOP_TOP3_BONUS_GOLD = 5_000
COOP_CONTRIB_BONUS_MULT = 1.15

# 13 项农场专属成就
FARM_ACHIEVEMENTS: tuple[tuple[str, str, str, str, int, str, int], ...] = (
    ("first_harvest",  "🌱", "初次丰收",   "成功收获第 1 茬作物",           200,    "harvested",      1),
    ("harvest_100",    "🌾", "勤劳农夫",   "累计收获 100 茬作物",           3_000,  "harvested",      100),
    ("first_giant",    "✨", "巨物初现",   "种出第 1 株巨型作物",           1_000,  "giants",         1),
    ("giant_25",       "🏆", "巨型大师",   "累计种出 25 株巨型作物",        8_000,  "giants",         25),
    ("first_mutation", "🌈", "奇迹变异",   "种出第 1 株稀有变异作物",       3_000,  "mutations",      1),
    ("codex_1",        "📖", "图鉴专家",   "集齐任意 1 种作物的全部 5 形态", 5_000,  "codex_done",     1),
    ("steal_20",       "🕵️", "深夜访客",   "累计成功偷菜或采露珠 20 次",     2_500,  "steal_ok",       20),
    ("water_15",       "💧", "甘霖使者",   "累计帮在线好友浇水 15 次",       2_500,  "water_help_ok",  15),
    ("catch_10",       "🐾", "忠犬守田",   "守护萌宠累计抓获小偷 10 次",     3_000,  "caught_thieves", 10),
    ("coop_1",         "🤝", "团队之星",   "参与完成 1 次每周合作订单",      5_000,  "orders_done",    1),
    ("decor_4",        "🏡", "田园设计师", "拥有至少 4 件农田可见装饰",      6_000,  "decor_cnt",      4),
    ("farm_lv40",      "👑", "满级农场主", "农场等级达到满级 Lv.40",         25_000, "level",          40),
    ("prestige_5",     "🌟", "星辉传人",   "星辉荣誉等级达到 +5",            15_000, "prestige",       5),
)
FARM_ACH_BY_ID: dict[str, tuple[str, str, str, str, int, str, int]] = {a[0]: a for a in FARM_ACHIEVEMENTS}

# ---------------------------------------------------------------- 每日天象（含艳阳天 -15% 时长）
WEATHER_SPECS: tuple[dict, ...] = (
    {"id": "sunny",   "name": "🌤️ 晴空万里", "weight": 35, "giant_bonus": 0.0,  "normal_surv_delta": 0.0,   "speed_bonus": 0.0,
     "desc": "风和日丽，一切按常规生长"},
    {"id": "bright",  "name": "☀️ 艳阳天",   "weight": 25, "giant_bonus": 0.0,  "normal_surv_delta": 0.0,   "speed_bonus": 0.15,
     "desc": "今日播种的作物基础成长时长 -15%！冲等级好时机"},
    {"id": "dew",     "name": "💧 甘露日",   "weight": 25, "giant_bonus": 0.03, "normal_surv_delta": 0.0,   "speed_bonus": 0.0,
     "desc": "全员巨型率 +3%！租好地冲巨型变异绝佳时机"},
    {"id": "drought", "name": "🏜️ 旱灾日",   "weight": 15, "giant_bonus": 0.0,  "normal_surv_delta": -0.10, "speed_bonus": 0.0,
     "desc": "普通土地枯死率 +10%（75%→65%），租沃土及以上不受影响"},
)
WEATHER_BY_ID: dict[str, dict] = {w["id"]: w for w in WEATHER_SPECS}


def _seed_int(tag: str) -> int:
    """复用 arcade_common.determinism.seed_u64（SHA-256），绝不依赖 Python 内置 hash()。"""
    return seed_u64("miyu-farm-v2", tag)


def parse_day(day: str | None = None) -> _dt.date:
    if day:
        return _dt.date.fromisoformat(day)
    return _dt.date.today()


def iso_week_key(day: str | None = None) -> str:
    d = parse_day(day)
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


# 4.5.0：周限定与合作订单抽签池锁定为 4.4.5 原始编号列表，确保新旧版本局域网同一周结果 100% 一致
WEEKLY_CROP_POOL_IDS: tuple[str, ...] = ("mint", "sunflower", "lavender", "rose", "truffle", "lotus")
COOP_ORDER_T1_IDS: tuple[str, ...] = ("radish", "bokchoy", "carrot", "turnip", "tomato", "corn")
COOP_ORDER_T2_IDS: tuple[str, ...] = ("strawberry", "blueberry", "cherry", "pumpkin")
COOP_ORDER_T3_IDS: tuple[str, ...] = ("grape", "melon", "fig", "dragonfruit", "peach", "starfruit")


def weekly_crop_ids(day: str | None = None) -> tuple[str, str]:
    """按 ISO 周数纯函数轮换 2 种本周限定作物（锁定原始抽签池，跨版本零偏差）。"""
    wk = iso_week_key(day)
    rng = random.Random(_seed_int(f"{wk}:weekly"))
    picks = rng.sample(list(WEEKLY_CROP_POOL_IDS), 2)
    return picks[0], picks[1]


def active_festival_crop_ids(day: str | None = None) -> list[str]:
    """按 2026~2035 农历节日精准公历表 + 圣诞节窗口开放节日限定作物。"""
    d = parse_day(day)
    out: list[str] = []
    # 圣诞节（公历 12/18 ~ 12/31）
    if d.month == 12 and 18 <= d.day <= 31:
        out.append("pinecone")
    # 农历节日查表（支持跨年边界，顺带检查 yr-1 / yr / yr+1）
    fest_to_crop = {"spring": "kumquat", "lantern": "tangyuan", "dragon": "zongzi", "midautumn": "moonmelon"}
    for yr in (d.year - 1, d.year, d.year + 1):
        tbl = LUNAR_FESTIVAL_DATES.get(yr)
        if not tbl:
            continue
        for fkey, (m, dd) in tbl.items():
            target = _dt.date(yr, m, dd)
            pre = 5 if fkey == "spring" else 3
            post = 10 if fkey == "spring" else 7
            if target - _dt.timedelta(days=pre) <= d <= target + _dt.timedelta(days=post):
                cid = fest_to_crop[fkey]
                if cid not in out:
                    out.append(cid)
    return out


def available_crop_ids(day: str | None = None) -> list[str]:
    return [c.id for c in PERMANENT_CROPS] + list(weekly_crop_ids(day)) + active_festival_crop_ids(day)


def daily_forecast(day: str | None = None) -> dict:
    """每日天象（4 种天气 + 3 涨 2 跌行情），纯函数生成，跨进程/跨主机完全一致。"""
    d_str = parse_day(day).isoformat()
    rng = random.Random(_seed_int(f"{d_str}:forecast"))
    weights = [w["weight"] for w in WEATHER_SPECS]
    weather = rng.choices(WEATHER_SPECS, weights=weights, k=1)[0]

    pool = available_crop_ids(d_str)
    picked = rng.sample(pool, min(5, len(pool)))
    market: dict[str, float] = {}
    for cid in picked[:3]:
        market[cid] = round(1.0 + rng.randint(20, 50) / 100.0, 2)
    for cid in picked[3:5]:
        market[cid] = round(1.0 - rng.randint(10, 30) / 100.0, 2)

    return {
        "day": d_str,
        "week": iso_week_key(d_str),
        "weather_id": weather["id"],
        "weather_name": weather["name"],
        "weather_desc": weather["desc"],
        "giant_bonus": weather["giant_bonus"],
        "normal_surv_delta": weather["normal_surv_delta"],
        "speed_bonus": weather["speed_bonus"],
        "market": market,
        "weekly_crops": list(weekly_crop_ids(d_str)),
        "festival_crops": active_festival_crop_ids(d_str),
    }


def weekly_coop_order(day: str | None = None) -> dict:
    """按 ISO 周数纯函数生成本周办公室合作订单（锁定原始抽签池，跨版本 100% 一致）。"""
    wk = iso_week_key(day)
    rng = random.Random(_seed_int(f"{wk}:coop"))
    items = [
        {"crop": rng.choice(COOP_ORDER_T1_IDS), "target": 120},
        {"crop": rng.choice(COOP_ORDER_T2_IDS), "target": 80},
        {"crop": rng.choice(COOP_ORDER_T3_IDS), "target": 50},
    ]
    return {
        "week": wk,
        "title": f"{wk} 办公室丰收大单",
        "items": items,
        "reward_gold": COOP_REWARD_GOLD,
        "reward_tickets": COOP_REWARD_TICKETS,
        "reward_pass_pts": COOP_REWARD_PASS_PTS,
        "top3_bonus_gold": COOP_TOP3_BONUS_GOLD,
    }


def expected_profit_per_plot(crop_id: str, soil_id: str, *, giant_bonus: float = 0.0,
                             normal_surv_delta: float = 0.0, fert_kind: str = "") -> float:
    """理论期望利润 EV = 存活率 × 普通收获价值 × (1 + giant_mult(土地) × 巨型率) - 种子价 - 租金 - 化肥费。"""
    crop = CROP_BY_ID[crop_id]
    soil = SOIL_BY_ID[soil_id]
    surv = max(0.05, min(1.0, soil.survival + (normal_surv_delta if soil.id == "normal" else 0.0)))
    g_rate = max(0.0, min(1.0, soil.giant_rate + giant_bonus))
    v0 = crop.unit_price * NORMAL_HARVEST_QTY
    rent = crop.seed_price * soil.rent_mult
    fert = fertilizer_cost(crop_id, fert_kind) if fert_kind else 0
    return surv * v0 * (1.0 + giant_mult(soil_id) * g_rate) - crop.seed_price - rent - fert


# ---------------------------------------------------------------- 4.5.1 / 4.5.4 神秘种子盲盒（Lv.5 解锁，每日限 2 颗）
MYSTERY_SEED_UNLOCK_LV = 5
MYSTERY_SEED_DAILY_LIMIT = 2
MYSTERY_SEED_PITY_LIMIT = 9             # 4.5.4：连续 9 颗未出神话，第 10 颗必出神话（每日 2 颗 ≈ 5 天保底一次；人生首颗仍必出神话）
MYSTERY_REWARD_MULT = 1.3               # 收获经验在当前等级公式基础上 ×1.3（4.5.4 卖价改为按原作物正常价格 + 行情出售）
MYSTERY_EXCLUSIVE_CHANCE = 0.30         # 4.5.4：抽到各品质时 30% 机会开出该品质的神秘专属植物（未开出过的优先）
MYSTERY_RARITY_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("rare", 50),
    ("epic", 30),
    ("legendary", 15),
    ("mythic", 5),
)

# 各等级基准 (level, v_per_min, x_per_min)，与 BASE_CROPS 定义完全对齐，用于神秘种子按玩家当前等级折算
LEVEL_VX_ANCHORS: tuple[tuple[int, float, float], ...] = (
    (1, 4.8, 1.9),
    (5, 5.5, 2.2),
    (10, 6.2, 2.5),
    (15, 7.0, 2.9),
    (20, 7.8, 3.3),
    (25, 8.6, 3.7),
    (30, 9.5, 4.2),
    (35, 10.5, 4.7),
    (40, 11.0, 5.0),
)


def level_vx_baseline(level: int) -> tuple[float, float]:
    """按玩家当前等级分段线性插值出基准 (v_per_min, x_per_min)。"""
    lv = max(1, min(FARM_MAX_LEVEL, int(level or 1)))
    if lv <= LEVEL_VX_ANCHORS[0][0]:
        return LEVEL_VX_ANCHORS[0][1], LEVEL_VX_ANCHORS[0][2]
    for i in range(len(LEVEL_VX_ANCHORS) - 1):
        l0, v0, x0 = LEVEL_VX_ANCHORS[i]
        l1, v1, x1 = LEVEL_VX_ANCHORS[i + 1]
        if l0 <= lv <= l1:
            t = (lv - l0) / float(l1 - l0)
            return v0 + (v1 - v0) * t, x0 + (x1 - x0) * t
    return LEVEL_VX_ANCHORS[-1][1], LEVEL_VX_ANCHORS[-1][2]


def mystery_scaled_stats(crop_id: str, player_level: int) -> dict:
    """神秘种子折算数值：用开出作物的时长与档位 + 玩家当前等级 v/x 基准走 _mk_crop 同公式，收获价与经验再 ×1.3。"""
    crop = CROP_BY_ID[crop_id]
    v_pm, x_pm = level_vx_baseline(player_level)
    mins = crop.grow_secs / 60.0
    _, _, k, j, _ = TIER_BY_ID[crop.tier]
    raw_seed = max(10.0, v_pm * mins * k)
    seed_price = max(10, int(round(raw_seed / 5.0)) * 5)
    base_unit = (seed_price * 2) // NORMAL_HARVEST_QTY
    base_xp = max(1, int(round(x_pm * mins * j)))
    unit_price = max(1, int(round(base_unit * MYSTERY_REWARD_MULT)))
    xp = max(1, int(round(base_xp * MYSTERY_REWARD_MULT)))
    return {
        "seed_price": seed_price,
        "base_unit": base_unit,
        "unit_price": unit_price,
        "harvest_gold": unit_price * NORMAL_HARVEST_QTY,
        "xp": xp,
    }


MYSTERY_POOLS_BY_RARITY: dict[str, tuple[str, ...]] = {
    rar: tuple(c.id for c in (PERMANENT_CROPS + WEEKLY_POOL_CROPS) if c.rarity == rar)
    for rar, _w in MYSTERY_RARITY_WEIGHTS
}
MYSTERY_EXCLUSIVE_BY_RARITY: dict[str, tuple[str, ...]] = {
    rar: tuple(c.id for c in MYSTERY_CROPS if c.rarity == rar)
    for rar, _w in MYSTERY_RARITY_WEIGHTS
}


def draw_mystery_crop(player_id: str, day: str, seq: int, *, player_level: int,
                      total_bought: int, pity_count: int,
                      owned_mystery_crops: set[str] | frozenset[str] | tuple[str, ...] | list[str] | None = None) -> tuple[str, str, bool]:
    """确定性抽取神秘种子作物（独立 Random，绝不触碰周精选 / 合作订单 RNG）。
    4.5.4：抽到各品质时 30% 机会开出该品质的神秘专属植物（未开出过的优先），70% 照旧从普通池抽（未解锁优先）。
    返回 (crop_id, rarity, was_pity)。
    """
    rng = random.Random(f"{player_id}|{day}|{int(seq)}")
    is_pity = (int(total_bought) == 0) or (int(pity_count) >= MYSTERY_SEED_PITY_LIMIT)
    if is_pity:
        rarity = "mythic"
    else:
        roll = rng.random() * 100.0
        acc = 0.0
        rarity = "mythic"
        for rar, weight in MYSTERY_RARITY_WEIGHTS:
            acc += weight
            if roll < acc:
                rarity = rar
                break

    excl_pool = MYSTERY_EXCLUSIVE_BY_RARITY.get(rarity, ())
    if excl_pool and rng.random() < MYSTERY_EXCLUSIVE_CHANCE:
        owned = set(owned_mystery_crops) if owned_mystery_crops else set()
        unowned = tuple(cid for cid in excl_pool if cid not in owned)
        chosen_excl = unowned if unowned else excl_pool
        return rng.choice(chosen_excl), rarity, is_pity

    pool = MYSTERY_POOLS_BY_RARITY[rarity]
    lv = max(1, min(FARM_MAX_LEVEL, int(player_level or 1)))
    max_soil_rank = max(SOIL_RANK[s.id] for s in SOILS if lv >= s.unlock_lv)
    locked = tuple(
        cid for cid in pool
        if CROP_BY_ID[cid].unlock_lv > lv or SOIL_RANK[CROP_BY_ID[cid].min_soil] > max_soil_rank
    )
    chosen_pool = locked if locked else pool
    return rng.choice(chosen_pool), rarity, is_pity
