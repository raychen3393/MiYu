"""
《🌻 萌宠大战捣蛋怪 3.0》纯数值配置与规则定义（严格零 Qt 依赖、零内置 hash()）。
包含：
  · 14 种防线单位（8 种经典 + 6 种 3.0 新增：棉花糖投手兔/三胞胎仓鼠/地鼠炸弹/高个长颈鹿/萤火猫头鹰/夜光蘑菇兔）
  · 12 种捣蛋怪（6 种经典 + 6 种 3.0 新增：气球/铁门盾/挖地/火焰/袋鼠跳跳/投掷），每种至少 2 种单位克制
  · 3 种场景（白天草坪 / 夜晚草坪 / 浓雾沼泽）+ 2 种特殊关（传送带 / 砸罐子）
  · 16 条每日/每周规则词条 + 20 张无尽 Roguelike 强化卡 + 10 项成就
  · 「我是捣蛋怪」异步对战布阵校验与捣蛋币价目表
"""
from __future__ import annotations

from typing import Any

from ..arcade_common.determinism import canonical_json, seed_hex, seed_u64
from ..arcade_common.mutators import (
    MutatorSpec,
    daily_challenge_seed,
    day_key,
    iso_week_key,
    select_mutators,
    weekly_challenge_seed,
)

TICK_RATE = 30
FIXED_DT = 1.0 / TICK_RATE

LANES, COLS = 5, 9
MOWER_W = 54
CELL_W, CELL_H = 70, 68
HUD_H = 38
MAX_WAVES = 10

# ---------------------------------------------------------------- 3 档难度配置（平衡修正 1 & 6）
PVZ_DIFF_CFG: dict[str, dict[str, Any]] = {
    "normal": {
        "mowers": (0, 1, 2, 3, 4), "sun": 125, "sky_lo": 5.8, "sky_hi": 7.6,
        "hp_mul": 1.00, "spd_mul": 1.00, "mul": 1.0, "slots": 8, "free_chili": 0,
    },
    "hard": {
        "mowers": (0, 2, 4), "sun": 100, "sky_lo": 6.8, "sky_hi": 8.8,
        "hp_mul": 1.18, "spd_mul": 1.08, "mul": 1.5, "slots": 7, "free_chili": 0,
    },
    "nightmare": {
        "mowers": (), "sun": 100, "sky_lo": 7.6, "sky_hi": 9.6,
        "hp_mul": 1.30, "spd_mul": 1.12, "mul": 2.0, "slots": 7, "free_chili": 1,
    },
}

LEGACY_V2_DIFF_CFG: dict[str, dict[str, Any]] = {
    "normal":    {"mowers": (0, 1, 2, 3, 4), "sun": 150, "sky_lo": 6.2, "sky_hi": 8.2,  "hp_mul": 1.00, "spd_mul": 1.00, "mul": 1.0},
    "hard":      {"mowers": (0, 2, 4),       "sun": 125, "sky_lo": 7.8, "sky_hi": 10.2, "hp_mul": 1.22, "spd_mul": 1.12, "mul": 1.5},
    "nightmare": {"mowers": (),              "sun": 100, "sky_lo": 9.2, "sky_hi": 11.8, "hp_mul": 1.42, "spd_mul": 1.20, "mul": 2.0},
}

# ---------------------------------------------------------------- 14 种防线单位
PVZ_PLANTS: list[dict[str, Any]] = [
    # 8 种经典单位（平衡修正 3/4/5：豌豆75、双发柴犬需升级在豌豆小猫上差价100、樱桃20s/辣椒22s、磁力8.5s）
    {"id": "sun",     "ico": "🍊", "name": "向日水豚",   "cost": 50,  "cd": 4.5,  "hp": 120, "col": "#FFD43B",
     "role": "产阳", "species": "capy", "desc": "每 6.5s 产出 25 阳光，白天核心经济"},
    {"id": "pea",     "ico": "🐱", "name": "豌豆小猫",   "cost": 75,  "cd": 3.8,  "hp": 140, "col": "#8CE99A",
     "role": "输出", "species": "cat", "dmg": 30, "rate": 1.15, "desc": "低价快冷却直线射手；可原地进化为双发柴犬"},
    {"id": "ice",     "ico": "🐧", "name": "寒冰企鹅",   "cost": 150, "cd": 5.5,  "hp": 140, "col": "#74C0FC",
     "role": "控场", "species": "penguin", "dmg": 28, "rate": 1.18, "desc": "寒冰豆减速 45%(3.5s)，有效拖延重甲与快怪"},
    {"id": "nut",     "ico": "🐻", "name": "坚果大熊",   "cost": 50,  "cd": 10.0, "hp": 600, "col": "#D99B66",
     "role": "前排", "species": "bear", "desc": "高血量前排坦克，三档啃痕清晰可见"},
    {"id": "shiba",   "ico": "🐕", "name": "双发柴犬",   "cost": 100, "v2_cost": 175, "cd": 6.0, "hp": 180, "col": "#FFB3C6",
     "role": "进阶输出", "species": "shiba", "upgrade_from": "pea", "dmg": 29, "rate": 1.08,
     "desc": "需种在豌豆小猫上升级(仅差价100阳)，每次连发2弹"},
    {"id": "bomb",    "ico": "🦊", "name": "樱桃狐",     "cost": 150, "cd": 18.0, "hp": 200, "col": "#FF6B6B",
     "role": "爆发", "species": "fox", "dmg": 620, "desc": "3×3 高爆清场(命中空中气球、秒杀魔术怪不召唤)"},
    {"id": "chili",   "ico": "🌶️", "name": "辣椒猫",     "cost": 125, "cd": 20.0, "hp": 200, "col": "#FF5722",
     "role": "清行", "species": "cat", "dmg": 720, "desc": "整行烈焰清屏救场(秒杀魔术怪不触发召唤)"},
    {"id": "magnet",  "ico": "🧲", "name": "磁力小熊",   "cost": 100, "cd": 8.0,  "hp": 180, "col": "#4DABF7",
     "role": "破甲", "species": "bear", "desc": "吸走3×3内铁桶/橄榄球盔/铁门盾/挖地镐(削血递减)"},
    # 6 种 3.0 新增克制单位
    {"id": "melon",   "ico": "🐰", "name": "棉花糖投手兔", "cost": 125, "cd": 5.0, "hp": 140, "col": "#F783AC",
     "role": "抛射", "species": "bunny", "dmg": 46, "rate": 1.25, "lob": True,
     "desc": "抛物线越过铁门盾牌直接命中本体，专克铁门盾怪"},
    {"id": "tri",     "ico": "🐹", "name": "三胞胎仓鼠", "cost": 200, "cd": 6.0, "hp": 150, "col": "#FFA94D",
     "role": "三路", "species": "capy", "dmg": 28, "rate": 1.18, "tri": True,
     "desc": "同时攻击本路与上下相邻两路，高效压制投掷怪与群怪"},
    {"id": "mine",    "ico": "🐭", "name": "地鼠炸弹",   "cost": 25,  "cd": 12.0, "hp": 100, "col": "#C28B5B",
     "role": "陷阱", "species": "bear", "dmg": 560, "arm_s": 3.5,
     "desc": "25阳超低价陷阱，3.5s就绪后踩中爆破，专克挖地/火焰/袋鼠"},
    {"id": "giraffe", "ico": "🦒", "name": "高个长颈鹿", "cost": 100, "cd": 11.0, "hp": 480, "col": "#FCC419",
     "role": "高墙", "species": "shiba", "tall": True,
     "desc": "高个前排墙，彻底挡下撑杆跳与袋鼠跳跳怪的跃过"},
    {"id": "owl",     "ico": "🦉", "name": "萤火猫头鹰", "cost": 75,  "cd": 4.5,  "hp": 130, "col": "#63E6BE",
     "role": "对空照明", "species": "penguin", "dmg": 30, "rate": 1.05, "anti_air": True, "light_r": 2,
     "desc": "驱散 3×3 浓雾并破隐，发射萤火弹专击空中气球怪"},
    {"id": "shroom",  "ico": "🍄", "name": "夜光蘑菇兔", "cost": 25,  "cd": 4.0,  "hp": 100, "col": "#B197FC",
     "role": "夜产阳", "species": "bunny", "desc": "仅需 25 阳，每 5.8s 产 20 阳（夜晚/浓雾核心经济）"},
]
PVZ_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in PVZ_PLANTS}
PVZ_DEFAULT_DECK: tuple[str, ...] = ("sun", "pea", "ice", "nut", "shiba", "melon", "owl", "chili")

# ---------------------------------------------------------------- 12 种捣蛋怪（+ 魔术小怪 mini）
PVZ_ZOMBIES: tuple[dict[str, Any], ...] = (
    {"id": "normal",      "ico": "👾", "name": "普通捣蛋怪",   "tier": "普通", "col": "#9775FA", "hp": 105, "spd": 20.0, "pts": 25, "atk_cost": 60,
     "trait": "基础前排步兵，数量众多", "counters": ("pea", "melon", "tri")},
    {"id": "bucket",      "ico": "🪣", "name": "铁桶捣蛋怪",   "tier": "重甲", "col": "#845EF7", "hp": 250, "spd": 18.5, "pts": 45, "atk_cost": 110, "metal": True,
     "trait": "头戴金属铁桶，防御力极高", "counters": ("magnet", "shiba", "mine")},
    {"id": "vaulter",     "ico": "🤸", "name": "撑杆跳怪",     "tier": "突进", "col": "#FF922B", "hp": 145, "spd": 35.0, "pts": 48, "atk_cost": 90,
     "trait": "高速冲刺并撑杆跳过第一株普通单位", "counters": ("giraffe", "mine", "ice")},
    {"id": "football",    "ico": "🏈", "name": "橄榄球狂暴怪", "tier": "精英", "col": "#E03131", "hp": 320, "spd": 31.0, "pts": 75, "atk_cost": 160, "metal": True,
     "trait": "高速高甲强啃，压力极大", "counters": ("magnet", "ice", "bomb")},
    {"id": "magician",    "ico": "🎩", "name": "魔术召唤怪",   "tier": "精英", "col": "#AE3EC9", "hp": 185, "spd": 19.0, "pts": 70, "atk_cost": 150,
     "trait": "跌破 55% 血量时上下路各召唤 1 只小怪（半血以上一击秒杀不触发！）", "counters": ("bomb", "chili", "mine")},
    {"id": "boss",        "ico": "👑", "name": "巨型捣蛋王",   "tier": "首领", "col": "#FA5252", "hp": 740, "spd": 15.0, "pts": 280, "atk_cost": 360,
     "trait": "红旗大波压阵首领，超高血量与强啃", "counters": ("shiba", "ice", "bomb")},
    # 6 种 3.0 新增机制怪
    {"id": "balloon",     "ico": "🎈", "name": "气球怪",       "tier": "飞行", "col": "#FF8787", "hp": 120, "spd": 26.0, "pts": 55, "atk_cost": 120, "flying": True,
     "trait": "悬浮飞行越过地面单位与地鼠陷阱", "counters": ("owl", "bomb", "chili")},
    {"id": "shield_door", "ico": "🚪", "name": "铁门盾怪",     "tier": "持盾", "col": "#5C7CFA", "hp": 150, "shield": 190, "spd": 18.0, "pts": 60, "atk_cost": 130, "metal": True,
     "trait": "正面铁门吸收直线子弹，直击极难突破", "counters": ("melon", "magnet", "chili")},
    {"id": "digger",      "ico": "⛏️", "name": "挖地怪",       "tier": "绕后", "col": "#D99B66", "hp": 160, "spd": 32.0, "pts": 68, "atk_cost": 130, "metal": True,
     "trait": "地下潜行至最左列破土反啃后排，极度危险", "counters": ("mine", "magnet", "bomb")},
    {"id": "flame",       "ico": "🔥", "name": "火焰怪",       "tier": "免疫", "col": "#FF6B2B", "hp": 220, "spd": 23.0, "pts": 65, "atk_cost": 130, "immune_slow": True,
     "trait": "免疫减速且清除周围寒意，接触灼烧防线", "counters": ("shiba", "mine", "tri")},
    {"id": "kangaroo",    "ico": "🦘", "name": "袋鼠跳跳怪",   "tier": "连跳", "col": "#FAB005", "hp": 175, "spd": 28.0, "pts": 62, "atk_cost": 120,
     "trait": "连续跳跃越过最多两株普通前排单位", "counters": ("giraffe", "mine", "ice")},
    {"id": "thrower",     "ico": "🎯", "name": "投掷怪",       "tier": "远程", "col": "#20C997", "hp": 210, "spd": 16.0, "pts": 72, "atk_cost": 140,
     "trait": "驻留最右侧远程投石砸毁前排防线", "counters": ("tri", "chili", "bomb")},
)
PVZ_ZOMBIE_BY_ID: dict[str, dict[str, Any]] = {z["id"]: z for z in PVZ_ZOMBIES}

# ---------------------------------------------------------------- 3 种场景（白天 / 夜晚 / 浓雾）
PVZ_SCENES: tuple[dict[str, Any], ...] = (
    {
        "id": "day", "ico": "☀️", "name": "白天草坪", "sky_sun": True, "fog_cols": 0, "graves": 0,
        "bg_a": "#A9E34B", "bg_b": "#94D82D", "dark_a": "#213829", "dark_b": "#1B2E22",
        "desc": "经典阳光草坪，天降自然阳光，全兵种正面交锋",
        "monsters": ("normal", "bucket", "vaulter", "football", "magician", "shield_door", "kangaroo", "thrower", "boss"),
    },
    {
        "id": "night", "ico": "🌙", "name": "夜晚草坪", "sky_sun": False, "fog_cols": 0, "graves": 3,
        "bg_a": "#3B5B6E", "bg_b": "#324D5E", "dark_a": "#172230", "dark_b": "#121B26",
        "desc": "无自然阳光，夜光蘑菇兔核心产阳；大波时草坪暗影处冒出伏兵",
        "monsters": ("normal", "bucket", "magician", "digger", "flame", "shield_door", "balloon", "boss"),
    },
    {
        "id": "fog", "ico": "🌫️", "name": "浓雾沼泽", "sky_sun": False, "fog_cols": 4, "graves": 2,
        "bg_a": "#4E6E66", "bg_b": "#415D56", "dark_a": "#1A2926", "dark_b": "#14211E",
        "desc": "右侧 4 列被浓雾笼罩，急需萤火猫头鹰照明与防气球偷家",
        "monsters": ("normal", "balloon", "digger", "shield_door", "football", "kangaroo", "thrower", "boss"),
    },
)
PVZ_SCENE_BY_ID: dict[str, dict[str, Any]] = {s["id"]: s for s in PVZ_SCENES}

# ---------------------------------------------------------------- 16 条每日/每周词条池
PVZ_MUTATORS: tuple[MutatorSpec, ...] = (
    MutatorSpec("half_sun_x2_capy", "勤劳水豚", "🍊", "天降阳光减半，但向日水豚/蘑菇产阳 ×2", tags=("exclusive:sun",)),
    MutatorSpec("conveyor_only", "传送带日", "🏭", "零阳光消耗，完全依靠随机传送带布防", tags=("exclusive:mode",)),
    MutatorSpec("fast_zombies", "疾风冲锋", "💨", "所有捣蛋怪移速 +25%", tags=("speed",)),
    MutatorSpec("cannon_mowers", "重炮推车", "💥", "小推车威力翻倍并留 2s 烈焰余波", tags=("mower",)),
    MutatorSpec("five_cards", "精兵简政", "🃏", "本局仅可携带 5 张防线卡", tags=("exclusive:deck",)),
    MutatorSpec("double_metal", "钢铁狂潮", "🛡️", "铁桶与铁门盾怪出现频率大幅提升"),
    MutatorSpec("golden_rain", "金色太阳雨", "✨", "频繁出现 75 阳金色大阳光，但怪物血量 +22%", tags=("exclusive:sun",)),
    MutatorSpec("fast_cd", "极速补员", "⚡", "所有卡片冷却 -30%，刷怪间隔 -18%"),
    MutatorSpec("no_bomb", "禁爆破日", "🚫", "禁用樱桃狐与辣椒猫，射手伤害 +15%", incompatible=("conveyor_only",)),
    MutatorSpec("balloon_sky", "气球派对", "🎈", "空中气球怪显著增多，务必带上猫头鹰"),
    MutatorSpec("digger_raid", "地下奇袭", "⛏️", "挖地怪频繁偷袭后排，推荐携带地鼠炸弹"),
    MutatorSpec("rich_sun", "丰沛开局", "☀️", "开局额外 +125 阳光，怪物血量 +25%", tags=("exclusive:sun",)),
    MutatorSpec("glass_line", "脆皮防线", "💢", "防线单位血量 -30%，但攻击力 +25%"),
    MutatorSpec("mini_swarm", "魔术狂欢", "🎩", "魔术召唤怪增多，击杀得分 +20%"),
    MutatorSpec("flame_march", "烈焰行军", "🔥", "火焰怪与袋鼠怪增多，免疫减速压力拉满"),
    MutatorSpec("night_ambush", "夜幕突袭", "🌙", "红旗大波必定从草坪中段额外冒出伏兵"),
)
PVZ_MUTATOR_BY_ID: dict[str, MutatorSpec] = {m.id: m for m in PVZ_MUTATORS}

# ---------------------------------------------------------------- 20 张无尽 Roguelike 强化卡
PVZ_ROGUELIKE_CARDS: tuple[dict[str, Any], ...] = (
    {"id": "dmg_all",    "ico": "⚔️", "name": "火力全开",   "cat": "通用", "col": "#FF6B6B", "desc": "所有防线单位伤害 +15%"},
    {"id": "rate_all",   "ico": "⚡", "name": "连射加速",   "cat": "通用", "col": "#FFD43B", "desc": "所有防线单位攻击速度 +15%"},
    {"id": "hp_wall",    "ico": "🛡️", "name": "铁壁加固",   "cat": "防守", "col": "#D99B66", "desc": "坚果大熊与高个长颈鹿血量 +35%并回满"},
    {"id": "cd_fast",    "ico": "⏱️", "name": "极速换弹",   "cat": "战术", "col": "#4DABF7", "desc": "所有卡片冷却时间 -18%"},
    {"id": "sun_more",   "ico": "☀️", "name": "阳光普照",   "cat": "经济", "col": "#FCC419", "desc": "向日水豚与夜光蘑菇每次额外 +10 阳光"},
    {"id": "sun_drop",   "ico": "✨", "name": "金色馈赠",   "cat": "经济", "col": "#FAB005", "desc": "立刻获得 +150 阳光，金色大阳光更常见"},
    {"id": "ice_deep",   "ico": "❄️", "name": "深度冻伤",   "cat": "控场", "col": "#74C0FC", "desc": "寒冰企鹅减速提升至 60% 且额外 +10 伤"},
    {"id": "mine_fast",  "ico": "🐭", "name": "速埋地鼠",   "cat": "陷阱", "col": "#C28B5B", "desc": "地鼠炸弹就绪时间减半且爆炸范围扩大"},
    {"id": "melon_aoe",  "ico": "🐰", "name": "糖霜溅射",   "cat": "专精", "col": "#F783AC", "desc": "棉花糖投手兔命中附带 40% 小范围溅射"},
    {"id": "owl_pierce", "ico": "🦉", "name": "穿透萤火",   "cat": "专精", "col": "#63E6BE", "desc": "萤火猫头鹰伤害 +35% 且照明范围 +1 格"},
    {"id": "tri_boost",  "ico": "🐹", "name": "三胞狂潮",   "cat": "专精", "col": "#FFA94D", "desc": "三胞胎仓鼠子弹伤害 +30%"},
    {"id": "shiba_crit", "ico": "🐕", "name": "暴击双发",   "cat": "专精", "col": "#FFB3C6", "desc": "双发柴犬 25% 概率触发 1.8× 暴击"},
    {"id": "mag_swift",  "ico": "🧲", "name": "超导磁极",   "cat": "破甲", "col": "#339AF0", "desc": "磁力小熊冷却 -35% 且每次可多吸 1 件金属"},
    {"id": "boom_cd",    "ico": "🦊", "name": "爆破专家",   "cat": "爆发", "col": "#FA5252", "desc": "樱桃狐与辣椒猫冷却 -25%，伤害 +25%"},
    {"id": "mower_ref",  "ico": "🚜", "name": "推车维修",   "cat": "生存", "col": "#51CF66", "desc": "立刻修复最多 2 台已消耗的小推车"},
    {"id": "heal_all",   "ico": "💚", "name": "草坪复苏",   "cat": "生存", "col": "#40C057", "desc": "场上所有防线单位回复 60% 最大血量"},
    {"id": "boss_hunt",  "ico": "👑", "name": "首领猎手",   "cat": "专精", "col": "#AE3EC9", "desc": "对精英与巨型 Boss 伤害 +25%"},
    {"id": "gold_kill",  "ico": "🪙", "name": "击杀返阳",   "cat": "经济", "col": "#FFD43B", "desc": "每击杀 5 只捣蛋怪自动返还 +15 阳光"},
    {"id": "discount",   "ico": "🏷️", "name": "防线折扣",   "cat": "经济", "col": "#20C997", "desc": "全部单位消耗阳光 -15%（向下取整5的倍数）"},
    {"id": "crit_all",   "ico": "💥", "name": "幸运暴击",   "cat": "通用", "col": "#F06595", "desc": "全体单位获得 15% 暴击率 (1.6×伤害)"},
)
PVZ_CARD_BY_ID: dict[str, dict[str, Any]] = {c["id"]: c for c in PVZ_ROGUELIKE_CARDS}

# ---------------------------------------------------------------- 10 项成就与 3 款新里程碑装扮
PVZ_ACHIEVEMENTS: tuple[dict[str, str], ...] = (
    {"id": "pvz_day_clear",   "ico": "☀️", "name": "阳光卫士",   "desc": "通关白天草坪 10 波闯关"},
    {"id": "pvz_night_clear", "ico": "🌙", "name": "暗夜守望",   "desc": "通关夜晚草坪 10 波闯关"},
    {"id": "pvz_fog_clear",   "ico": "🌫️", "name": "破雾先锋",   "desc": "通关浓雾沼泽 10 波闯关（解锁 🏮 萤火提灯）"},
    {"id": "pvz_nm_all",      "ico": "🔥", "name": "噩梦大满贯", "desc": "以噩梦难度通关全部 3 个场景（解锁 🪖 坚果头盔）"},
    {"id": "pvz_conveyor",    "ico": "🏭", "name": "流水线大师", "desc": "通关特殊玩法「传送带关」"},
    {"id": "pvz_vase",        "ico": "🏺", "name": "砸罐高手",   "desc": "通关特殊玩法「砸罐子关」"},
    {"id": "pvz_close_5",     "ico": "😱", "name": "刀尖舞者",   "desc": "单局触发至少 5 次惊险救场"},
    {"id": "pvz_endless_20",  "ico": "♾️", "name": "无尽防线",   "desc": "无尽模式坚持至第 20 波并历经场景轮换"},
    {"id": "pvz_challenge_3", "ico": "📅", "name": "词条征服者", "desc": "累计完成 3 次每日/每周挑战"},
    {"id": "pvz_defend_20",   "ico": "😈", "name": "铜墙铁壁",   "desc": "「我是捣蛋怪」累计守住 20 次（解锁 😈 捣蛋霸主冠）"},
)

PVZ_SCORE_CFG = {
    "clear_base": 1000,
    "wave_pts": 100,
    "endless_wave_pts": 145,
    "mower_pts": 140,
    "sun_ratio": 0.5,
    "sun_cap": 500,
    "close_save_pts": 80,
    "close_save_cap": 400,
    "time_cap": 500,
    "time_decay_per_s": 0.8,
}

# 「我是捣蛋怪」异步对战预算
I_ZOMBIE_DEFENSE_BUDGET = 1200
I_ZOMBIE_ATTACK_COINS = 900
I_ZOMBIE_DEFENSE_MAX_COL = 4  # 防守方布置在左侧 0~4 列


def cell_center(col: int, lane: int) -> tuple[float, float]:
    return MOWER_W + col * CELL_W + CELL_W * 0.5, HUD_H + lane * CELL_H + CELL_H * 0.5


def recommend_counters(scene_id: str) -> list[str]:
    """根据本关会出现的怪物，给出推荐克制单位（仅作选卡提示，绝不自动强制选择）。"""
    sc = PVZ_SCENE_BY_ID.get(scene_id, PVZ_SCENES[0])
    recs: list[str] = []
    if not sc["sky_sun"]:
        recs.append("shroom")
    else:
        recs.append("sun")
    if sc["fog_cols"] > 0 or "balloon" in sc["monsters"]:
        recs.append("owl")
    if "shield_door" in sc["monsters"]:
        recs.append("melon")
    if "digger" in sc["monsters"] or "flame" in sc["monsters"]:
        recs.append("mine")
    if "kangaroo" in sc["monsters"] or "vaulter" in sc["monsters"]:
        recs.append("giraffe")
    if "bucket" in sc["monsters"] or "football" in sc["monsters"]:
        recs.append("magnet")
    if "thrower" in sc["monsters"]:
        recs.append("tri")
    return recs[:6]


def daily_pvz_challenge(day: str | None = None) -> dict[str, Any]:
    dk = day or day_key()
    scene = PVZ_SCENES[seed_u64("pvz-daily-scene", dk) % len(PVZ_SCENES)]["id"]
    muts = select_mutators("pvz", dk, PVZ_MUTATORS, 2, salt="daily")
    return {
        "kind": "daily",
        "period": dk,
        "board_key": f"daily:{dk}",
        "seed": daily_challenge_seed("pvz", dk),
        "scene": scene,
        "diff": "normal",
        "mutators": [m.id for m in muts],
        "mutator_specs": muts,
    }


def weekly_pvz_challenge(week: str | None = None) -> dict[str, Any]:
    wk = week or iso_week_key()
    scene = PVZ_SCENES[seed_u64("pvz-weekly-scene", wk) % len(PVZ_SCENES)]["id"]
    muts = select_mutators("pvz", wk, PVZ_MUTATORS, 3, salt="weekly")
    return {
        "kind": "weekly",
        "period": wk,
        "board_key": f"weekly:{wk}",
        "seed": weekly_challenge_seed("pvz", wk),
        "scene": scene,
        "diff": "hard",
        "mutators": [m.id for m in muts],
        "mutator_specs": muts,
    }


def build_pvz_wave(
    wave: int,
    diff: str = "normal",
    rng=None,
    *,
    scene: str = "day",
    legacy_v2: bool = False,
    mutator_ids: tuple[str, ...] | set[str] = (),
) -> list[dict[str, Any]]:
    """确定性生成第 wave 波捣蛋怪队列（支持 3.0 场景机制怪、16 词条与 2.0 回归模式）。"""
    import random as _rnd
    r = rng if rng is not None else _rnd.Random(wave * 1009 + 17)
    muts = set(mutator_ids or ())
    dcfg = (LEGACY_V2_DIFF_CFG if legacy_v2 else PVZ_DIFF_CFG).get(diff, PVZ_DIFF_CFG["normal"])
    if legacy_v2:
        scale = (1.0 + (wave - 1) * 0.24 + (max(0, wave - 10) ** 1.35) * 0.24) * dcfg["hp_mul"]
    else:
        scale = (1.0 + (wave - 1) * 0.14 + (max(0, wave - 10) ** 1.32) * 0.22) * dcfg["hp_mul"]
    if not legacy_v2:
        if "golden_rain" in muts:
            scale *= 1.22
        if "rich_sun" in muts:
            scale *= 1.25
    spd_m = dcfg["spd_mul"] * (1.25 if (not legacy_v2 and "fast_zombies" in muts) else 1.0)
    is_surge = (wave % 5 == 0)
    if legacy_v2:
        raw_cnt = 4 + wave * 2 + (4 if is_surge else 0) + (2 if diff == "nightmare" else (1 if diff == "hard" else 0))
    else:
        raw_cnt = 3 + int(wave * 1.6) + (3 if is_surge else 0) + (2 if diff == "nightmare" else (1 if diff == "hard" else 0))
    cnt = min(26, raw_cnt) if (not legacy_v2 and wave > MAX_WAVES) else raw_cnt

    def _mk(kind: str, lane: int) -> dict[str, Any]:
        sp = PVZ_ZOMBIE_BY_ID[kind]
        hp = int(sp["hp"] * scale)
        sh = int(sp.get("shield", 0) * scale)
        return {
            "kind": kind,
            "hp": hp, "max_hp": hp,
            "shield": sh, "max_shield": sh,
            "spd": sp["spd"] * spd_m,
            "pts": sp["pts"],
            "vaulted": False,
            "jumps_left": 2 if kind == "kangaroo" else (1 if kind == "vaulter" else 0),
            "has_metal": bool(sp.get("metal", False)),
            "flying": bool(sp.get("flying", False)),
            "immune_slow": bool(sp.get("immune_slow", False)),
            "digging": (kind == "digger"),
            "reverse_walk": False,
            "summoned": (kind == "boss"),
            "lane": lane,
        }

    out: list[dict[str, Any]] = []
    for i in range(cnt):
        lane = int(r.randrange(LANES))
        if legacy_v2:
            if (wave >= 4 or (diff != "normal" and wave >= 3)) and i % 7 == 6:
                kind = "magician"
            elif (wave >= 3 or diff != "normal") and i % 6 == 5:
                kind = "football"
            elif wave >= 4 and i % 5 == 4:
                kind = "vaulter"
            elif wave >= 2 and i % 3 == 2:
                kind = "bucket"
            else:
                kind = "normal"
            out.append(_mk(kind, lane))
            continue

        # 3.0 场景 + 词条特化出怪
        if wave >= 3 and ("balloon_sky" in muts or scene == "fog") and i % (4 if "balloon_sky" in muts else 6) == 3:
            kind = "balloon"
        elif wave >= 4 and ("digger_raid" in muts or scene in ("night", "fog")) and i % (5 if "digger_raid" in muts else 8) == 4:
            kind = "digger"
        elif wave >= 3 and ("double_metal" in muts or scene in ("day", "fog")) and i % (4 if "double_metal" in muts else 7) == 5:
            kind = "shield_door"
        elif wave >= 5 and ("flame_march" in muts or scene == "night") and i % (5 if "flame_march" in muts else 8) == 6:
            kind = "flame"
        elif wave >= 4 and ("flame_march" in muts or scene in ("day", "fog")) and i % 7 == 3:
            kind = "kangaroo"
        elif wave >= 6 and scene in ("day", "fog") and i % 9 == 7:
            kind = "thrower"
        elif (wave >= 4 or (diff != "normal" and wave >= 3)) and i % (5 if "mini_swarm" in muts else 7) == 6:
            kind = "magician"
        elif (wave >= 3 or diff != "normal") and i % 6 == 5:
            kind = "football"
        elif wave >= 4 and i % 5 == 4:
            kind = "vaulter"
        elif wave >= 2 and i % (2 if "double_metal" in muts else 3) == 1:
            kind = "bucket"
        else:
            kind = "normal"
        out.append(_mk(kind, lane))

    if is_surge:
        out.append(_mk("boss", int(r.randrange(LANES))))
    return out


def validate_pvz_defense(raw: dict[str, Any]) -> tuple[bool, str, dict[str, Any] | None]:
    """校验「我是捣蛋怪」异步对战布阵 JSON（限定左侧 0~4 列、总造价 ≤ 1200 阳光、禁用一次性爆破卡）。"""
    if not isinstance(raw, dict):
        return False, "布阵格式无效", None
    name = str(raw.get("name") or "我的防线").strip()[:16] or "我的防线"
    scene = str(raw.get("scene") or "day")
    if scene not in PVZ_SCENE_BY_ID:
        scene = "day"
    raw_plants = raw.get("plants")
    if not isinstance(raw_plants, list) or not raw_plants:
        return False, "请至少放置 1 个防线单位", None
    seen: set[tuple[int, int]] = set()
    clean: list[list[Any]] = []
    spent = 0
    for item in raw_plants[:35]:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            continue
        try:
            c, r = int(item[0]), int(item[1])
        except (TypeError, ValueError):
            continue
        pid = str(item[2])
        if pid not in PVZ_BY_ID or pid in ("bomb", "chili", "sun", "shroom"):
            return False, f"单位 {pid} 不可用于异步布阵防守", None
        if not (0 <= c <= I_ZOMBIE_DEFENSE_MAX_COL and 0 <= r < LANES):
            return False, f"坐标 ({c},{r}) 超出防守区 (0~4 列)", None
        if (c, r) in seen:
            continue
        seen.add((c, r))
        # 双发柴犬按完整造价 175 计算（含前置豌豆75+升级100）
        cost = 175 if pid == "shiba" else int(PVZ_BY_ID[pid]["cost"])
        spent += cost
        clean.append([c, r, pid])
    if not clean:
        return False, "请至少放置 1 个有效防线单位", None
    if spent > I_ZOMBIE_DEFENSE_BUDGET:
        return False, f"总造价 {spent} 超出预算上限 {I_ZOMBIE_DEFENSE_BUDGET} 阳光", None
    clean.sort(key=lambda x: (x[1], x[0]))
    core = {"scene": scene, "plants": clean}
    lid = "pvzd:" + seed_hex("pvz-def-v1", canonical_json(core))[:10]
    return True, "", {"v": 1, "id": lid, "name": name, "scene": scene, "plants": clean, "spent": spent}
