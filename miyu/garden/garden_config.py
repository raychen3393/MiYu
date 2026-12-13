"""
「🌸 萌宠花园岛」规则与数值表（纯数据，零 Qt，零网络）。

和 web/farm3d/src/garden3d/plants.js 里的品种 / 颜色一一对应；改数值只改这里。
玩法说明见 README「萌宠花园岛」一节，策划依据是《萌宠花园岛 · 游戏策划案（初版）》。
"""
from __future__ import annotations

import colorsys

# ---------------------------------------------------------------- 联机协议
P2P_PROTOCOL_VERSION = 1          # 所有花园事件都带 pv，版本不同直接忽略
PRESENCE_EVERY = 20.0             # 秒：广播一次「我在不在岛上」
PRESENCE_STALE = 70.0             # 秒：超过这么久没收到对方的存在感，就当他离岛了
POS_HZ = 8.0                      # 角色位置每秒最多发 8 次（站着不动时 1 秒 1 次）
SNAP_PUSH_DEBOUNCE = 0.8
PRES_MIN_GAP = 0.55              # 秒：给同一个人发「我在不在岛上」至少隔这么久，太密的由心跳补发最新状态（对方每秒最多收 2 条）
SNAP_MIN_GAP = 0.45              # 秒：两次群发快照至少隔这么久，太密的合并到下一次心跳再发（对方每秒最多收 3 份）          # 秒：自己花圃变了，最快这么久推一次快照
MAX_BEDS = 8                      # 一座岛最多同时摆 8 块花圃（在线的人优先）
MAX_CACHE = 16                    # 最多缓存 16 位不在线好友的花圃样子

RATE_LIMIT_WINDOW_S = 1.0
RATE_LIMITS = {                   # 每位好友每秒最多收这么多条，超出的直接丢弃
    "gd_pres": 2, "gd_pos": 16, "gd_emo": 3, "gd_snap_req": 2, "gd_snap": 3,
    "gd_water_req": 6, "gd_water_resp": 8, "gd_pollen_req": 4, "gd_pollen_resp": 6,
}
REQUEST_TIMEOUT = 6.0             # 秒：发给花圃主人的请求这么久没回音就算失败

# ---------------------------------------------------------------- 经济与成长
START_DEW = 100                   # 新人送 100 花露
START_SEEDS = (("daisy", "white", 3),)
FIRST_PLANT_SECS = 30             # 第一株 30 秒开花，马上体验完整一轮
NEWBIE_DAYS = 3                   # 前 3 天生长速度 +50%
NEWBIE_SPEED = 1.5
STAGES = 4                        # 种子 → 嫩芽 → 幼苗 → 花苞 → 盛开（第 4 阶段 = 盛开）
STAGE_NAMES = ("种子", "嫩芽", "幼苗", "花苞", "盛开")
SELF_WATER_PCT = 0.20             # 自己浇：这一阶段生长 +20%
FRIEND_WATER_PCT = 0.30           # 朋友浇：这一阶段生长 +30%
MAX_LEVEL = 20
BASE_PLOTS = 6
MAX_LEVEL_PLOTS = 18
EXPAND_PRICES = (500, 800, 1200, 1800, 2500, 3500)   # 第 19～24 格
GRID_COLS = 6                     # 花圃每行 6 格


def exp_to_next(level: int) -> int:
    """从第 n 级升到下一级需要 60 × n 经验。"""
    return 60 * max(1, int(level))


def plots_for_level(level: int, expand: int = 0) -> int:
    """1 级 6 格，每 3 级 +2 格，19 级 18 格；再加花钱扩建的格子（最多 +6）。"""
    lv = max(1, min(MAX_LEVEL, int(level)))
    base = min(MAX_LEVEL_PLOTS, BASE_PLOTS + 2 * ((lv - 1) // 3))
    return base + max(0, min(len(EXPAND_PRICES), int(expand)))


# ---------------------------------------------------------------- 社交
HELP_WATER_MAX = 20               # 每天最多帮别人浇 20 次
HELP_WATER_REWARD = 2             # 帮浇一次得 2 花露
POLLEN_MAX = 10                   # 每天最多采 10 份花粉
POLLEN_OWNER_REWARD = 3           # 有人来采花粉，花的主人得 3 花露
POLLEN_KEEP = 12                  # 花粉袋最多装 12 份
POLLEN_TTL = 24 * 3600            # 花粉 24 小时后失效

# ---------------------------------------------------------------- 杂交与变异
ADJ_HYBRID_RATE = 0.10            # 相邻自然杂交
POLLEN_HYBRID_RATE = 0.40         # 跨玩家授粉
HYBRID_PITY = 10                  # 连续失败 10 次，第 11 次必成
SAME_COLOR_DEEPER = 0.30          # 同色 + 同色：30% 得到更深的同色系
COLOR_MUTATION = 0.05             # 另有 5% 随机突变成任意颜色
TRAIT_BASE = 0.02                 # 稀有特性基础几率
TRAIT_PER_FRIEND_WATER = 0.01     # 每被朋友浇一次 +1%
TRAIT_FRIEND_MAX = 0.05           # 最多 +5%
TRAIT_SELL_MULT = 3               # 带特性的卖价 ×3
TRAITS = ("glow", "rainbow", "frost")
TRAIT_NAMES = {"glow": "发光", "rainbow": "彩虹", "frost": "水晶"}
TRAIT_ICONS = {"glow": "✨", "rainbow": "🌈", "frost": "❄️"}
HYBRID_SEEDS_MAX = 40

# ---------------------------------------------------------------- 颜色（17 色，沿用感谢花园的色板）
COLORS: dict[str, tuple[str, str]] = {
    "coral": ("珊瑚", "#ff7f6e"),
    "rose": ("玫瑰红", "#e8456b"),
    "blush": ("粉红", "#ffb3c6"),
    "magenta": ("洋红", "#d6336c"),
    "plum": ("梅紫", "#9c36b5"),
    "lilac": ("淡紫", "#c5a3ff"),
    "violet": ("紫罗兰", "#7950f2"),
    "cornflower": ("矢车菊蓝", "#4c6ef5"),
    "sky": ("天蓝", "#74c0fc"),
    "mint": ("薄荷绿", "#63e6be"),
    "butter": ("奶油黄", "#ffe066"),
    "marigold": ("金盏黄", "#fcc419"),
    "tangerine": ("橘", "#ff922b"),
    "poppy": ("虞美人红", "#fa5252"),
    "peach": ("蜜桃", "#ffc9a8"),
    "cream": ("米白", "#fff4d6"),
    "white": ("白", "#ffffff"),
}
COLOR_IDS: tuple[str, ...] = tuple(COLORS)
LIGHTER = {
    "rose": "blush", "magenta": "blush", "plum": "lilac", "violet": "lilac", "cornflower": "sky", "poppy": "coral",
    "coral": "peach", "tangerine": "peach", "marigold": "butter", "butter": "cream", "mint": "white", "sky": "white",
    "blush": "white", "lilac": "white", "peach": "cream", "cream": "white", "white": "white",
}
DEEPER = {
    "blush": "rose", "rose": "magenta", "magenta": "plum", "plum": "plum", "lilac": "violet", "violet": "violet",
    "sky": "cornflower", "cornflower": "violet", "mint": "sky", "cream": "butter", "butter": "marigold",
    "marigold": "tangerine", "tangerine": "poppy", "peach": "coral", "coral": "poppy", "poppy": "rose", "white": "cream",
}


def color_name(cid: str | None) -> str:
    return COLORS[cid][0] if cid in COLORS else ""


def _hsv(cid: str) -> tuple[float, float, float]:
    h = COLORS[cid][1].lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hsv(r, g, b)


def _nearest(h: float, s: float, v: float, exclude: tuple[str, ...] = ()) -> str:
    best, best_d = "white", 9.0
    for cid in COLOR_IDS:
        if cid in exclude:
            continue
        h2, s2, v2 = _hsv(cid)
        dh = min(abs(h - h2), 1 - abs(h - h2)) * 2           # 色相按圆周算
        d = dh * dh * (1.6 * min(s, s2) + 0.2) + (s - s2) ** 2 * 0.9 + (v - v2) ** 2 * 0.6
        if d < best_d:
            best, best_d = cid, d
    return best


def mix_colors(a: str, b: str, rng) -> str:
    """杂交时决定子代颜色：两色按色相走近的那一边混合；配白色 / 米白变浅；同色有机会更深；5% 随机突变。"""
    a = a if a in COLORS else "white"
    b = b if b in COLORS else "white"
    if rng.random() < COLOR_MUTATION:
        return rng.choice(COLOR_IDS)
    if a == b:
        return DEEPER[a] if rng.random() < SAME_COLOR_DEEPER else a
    pair = {a, b}
    if pair & {"butter", "marigold", "cream"} and pair & {"sky", "cornflower"}:
        return "mint"                                      # 黄 + 蓝 → 薄荷绿
    ha, sa, va = _hsv(a)
    hb, sb, vb = _hsv(b)
    if sa < 0.2 or sb < 0.2:                               # 白 / 米白 + 任意色 → 浅色版
        other = b if sa < 0.2 else a
        if (sa < 0.2) and (sb < 0.2):
            return "cream" if "cream" in (a, b) else "white"
        return LIGHTER[other]
    d = hb - ha
    if d > 0.5:
        d -= 1
    elif d < -0.5:
        d += 1
    h = (ha + d / 2) % 1.0
    return _nearest(h, (sa + sb) / 2 + 0.08, (va + vb) / 2)


# ---------------------------------------------------------------- 品种
# id: (名字, 图标, 种类, 解锁等级, 种子价, 生长秒数, 卖价, 经验, 商店颜色)
#   种类 flower = 会杂交的花；veg = 果蔬（不分颜色、不杂交）；magic = 魔法植物（只能杂交得到）
_T1 = (10, 3 * 60, 15, 2)
_VEG = (60, 20 * 60, 110, 8)
_T2 = (40, 15 * 60, 80, 6)
_T3 = (120, 45 * 60, 260, 15)
_BIG = (200, 60 * 60, 420, 22)
_MAGIC = (0, 2 * 3600, 1200, 60)

SPECIES: dict[str, dict] = {}


def _sp(sid: str, name: str, ico: str, kind: str, unlock: int, nums: tuple[int, int, int, int],
        colors: tuple[str, ...] = (), tier: str = "") -> None:
    price, grow, sell, exp = nums
    SPECIES[sid] = {"id": sid, "name": name, "ico": ico, "kind": kind, "unlock": unlock, "price": price,
                    "grow": grow, "sell": sell, "exp": exp, "colors": colors, "tier": tier}


for _sid, _n, _i, _c in (("daisy", "雏菊", "🌼", ("white", "butter", "blush")),
                         ("forgetmenot", "勿忘我", "💠", ("sky", "cornflower")),
                         ("marigold", "万寿菊", "🏵️", ("marigold", "tangerine")),
                         ("tulip", "郁金香", "🌷", ("poppy", "butter", "blush")),
                         ("aster", "紫菀", "🪻", ("lilac", "violet"))):
    _sp(_sid, _n, _i, "flower", 1, _T1, _c, "小花")
for _sid, _n, _i in (("strawberry", "草莓", "🍓"), ("carrot", "胡萝卜", "🥕"), ("tomato", "番茄", "🍅"),
                     ("pepper", "甜椒", "🫑"), ("blueberry", "蓝莓", "🫐")):
    _sp(_sid, _n, _i, "veg", 3, _VEG, (), "果蔬")
for _sid, _n, _i, _c in (("poppy", "虞美人", "🌺", ("poppy", "coral")),
                         ("rose", "玫瑰", "🌹", ("rose", "white")),
                         ("lavender", "薰衣草", "🪻", ("lilac", "violet")),
                         ("peony", "牡丹", "🌸", ("blush", "magenta")),
                         ("hydrangea", "绣球", "💐", ("sky", "lilac")),
                         ("cosmos", "波斯菊", "🌸", ("magenta", "blush")),
                         ("lily", "百合", "🤍", ("white", "peach"))):
    _sp(_sid, _n, _i, "flower", 5, _T2, _c, "中花")
for _sid, _n, _i, _c in (("allium", "大花葱", "🟣", ("plum", "lilac")),
                         ("foxglove", "毛地黄", "🔔", ("magenta", "lilac")),
                         ("hollyhock", "蜀葵", "🌺", ("rose", "cream")),
                         ("sunflower", "向日葵", "🌻", ("marigold", "butter"))):
    _sp(_sid, _n, _i, "flower", 8, _T3, _c, "高花")
for _sid, _n, _i in (("pumpkin", "南瓜", "🎃"), ("watermelon", "西瓜", "🍉"), ("corn", "玉米", "🌽"),
                     ("cabbage", "卷心菜", "🥬"), ("eggplant", "茄子", "🍆"), ("pineapple", "菠萝", "🍍")):
    _sp(_sid, _n, _i, "veg", 10, _BIG, (), "大果蔬")
for _sid, _n, _i, _c in (("starflower", "星星花", "⭐", ("butter",)), ("moonflower", "月光花", "🌙", ("white",)),
                         ("lantern", "灯笼草", "🏮", ("tangerine",)), ("crystal", "水晶花", "💎", ("sky",))):
    _sp(_sid, _n, _i, "magic", 99, _MAGIC, _c, "魔法植物")

MAGIC_COLOR = {"starflower": "butter", "moonflower": "white", "lantern": "tangerine", "crystal": "sky"}

# 配方：{亲本 A, 亲本 B} → (魔法植物, 额外条件)；条件 "" 无，"night" 游戏内夜晚，"cross" 必须是跨玩家授粉
RECIPES: dict[frozenset, tuple[str, str]] = {
    frozenset({"sunflower", "forgetmenot"}): ("starflower", ""),
    frozenset({"lavender", "lily"}): ("moonflower", "night"),
    frozenset({"marigold", "foxglove"}): ("lantern", "cross"),
    frozenset({"starflower", "moonflower"}): ("crystal", "cross"),
}
RECIPE_HINTS = {
    "starflower": "向日葵 × 勿忘我",
    "moonflower": "薰衣草 × 百合 · 游戏内夜晚授粉",
    "lantern": "万寿菊 × 毛地黄 · 必须跨玩家授粉",
    "crystal": "星星花 × 月光花 · 两株来自不同玩家",
}


def species(sid: str | None) -> dict | None:
    return SPECIES.get(sid or "")


def is_breedable(sid: str | None) -> bool:
    sp = SPECIES.get(sid or "")
    return bool(sp) and sp["kind"] in ("flower", "magic")


def seed_key(sid: str, col: str | None) -> str:
    """种子 / 图鉴的键：花是「品种|颜色」，果蔬只有品种（「品种|」）。"""
    sp = SPECIES.get(sid)
    if sp is None:
        return ""
    if sp["kind"] == "veg":
        return f"{sid}|"
    if sp["kind"] == "magic":
        col = MAGIC_COLOR[sid]
    return f"{sid}|{col if col in COLORS else ''}"


def split_key(key: str) -> tuple[str, str]:
    sid, _, col = str(key or "").partition("|")
    return sid, col


def display_name(sid: str, col: str | None = "", trait: str | None = "") -> str:
    sp = SPECIES.get(sid)
    if sp is None:
        return "神秘植物"
    base = sp["name"]
    if sp["kind"] == "flower" and col in COLORS:
        base = f"{COLORS[col][0]}{base}"
    if trait in TRAIT_NAMES:
        base = f"{TRAIT_NAMES[trait]}·{base}"
    return base


def game_hour(unix: float) -> float:
    """与 3D 画面的 sky.js gameHour 一致：1 游戏日 = 现实 24 分钟（局域网天色一致）。"""
    return (float(unix) / 60.0) % 24.0


def is_night(unix: float) -> bool:
    h = game_hour(unix)
    return h >= 19.5 or h < 5.5


EMOTES = ("👋", "😄", "🥰", "👏", "😂", "😮", "🌸", "💧")
