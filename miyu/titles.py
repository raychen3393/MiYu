"""
可佩戴称号(4.7.2):名字旁边的称号以前只能挂「成就墙」里的,现在把各处拿到的称号统一起来,
在宠物菜单「🏷️ 佩戴称号」里挑一个,群聊 / 公开大厅里别人会在你名字旁边看到。

称号键(存在 PetGrowth.title 里)
  <id>                成就墙(和 4.7.1 以前一样,直接存成就 id;写成 badge:<id> 也认)
  farm:season         农场每周赛季前 3 名的本周限定称号(比如「🌾 丰收大亨」),下周一到期自动摘下
  farm:mystery        农场集齐神秘专属植物的「神秘园丁」
  liar:tier           骗子酒馆段位(定级后才有,升段 / 掉段后自动跟着变)
  liar:award:<k>      骗子酒馆结算颁奖,真人局里拿过一次就能戴(🦊 最佳骗子 / 👁 火眼金睛 / 🤡 冤种 / 🍀 命硬 / 😈 恶魔之手 /
                      💀 最搞笑出局)

消息里发的仍是称号文字(字段 ttl,最多 8 个字),所以旧版本的人也能看到。称号没法防伪:改过软件的人可以随便写。
"""
from __future__ import annotations

import datetime as _dt

from .fun import BADGE_BY_ID, BADGES

MAX_KEY = 40
LIAR_AWARDS = (("bluffs", "🦊", "最佳骗子"), ("calls_ok", "👁", "火眼金睛"), ("calls_bad", "🤡", "冤种"),
               ("dodges", "🍀", "命硬"), ("devils", "😈", "恶魔之手"), ("funny", "💀", "最搞笑出局"))
_PREFIXES = ("badge:", "farm:", "liar:")


def valid_key(k) -> bool:
    """存档里的称号键格式对不对(拿没拿到要另外判断)。"""
    if not isinstance(k, str) or not k or len(k) > MAX_KEY:
        return False
    return k in BADGE_BY_ID or k.startswith(_PREFIXES)


def _week_key(today: _dt.date | None = None) -> str:
    y, w, _ = (today or _dt.date.today()).isocalendar()
    return f"{y}-W{w:02d}"


def _farm_season(farm, today: _dt.date | None = None) -> str:
    if farm is None:
        return ""
    t, wk = getattr(farm, "season_title", ""), getattr(farm, "season_title_week", "")
    return t if isinstance(t, str) and t and wk == _week_key(today) else ""


def _farm_mystery(farm) -> str:
    if farm is None or not getattr(farm, "mystery_codex_rewarded", False):
        return ""
    from .farm import farm_config as CFG
    return CFG.MYSTERY_CODEX_TITLE


def _liar_tier(stats: dict) -> str:
    from .liar import rank as RK
    if not isinstance(stats, dict):
        return ""
    t = RK.tier_of(int(stats.get("rating", RK.START_RATING)), int(stats.get("games", 0)))
    return f"{t['ico']}{t['name']}" if t["placed"] else ""


def owned(growth, farm=None, today: _dt.date | None = None) -> list[tuple[str, list[tuple[str, str, str]]]]:
    """拥有的称号,按来源分组:[(分组名, [(键, 称号文字, 说明), ...]), ...];没有的分组不出现。"""
    groups: list[tuple[str, list[tuple[str, str, str]]]] = []
    badges = getattr(growth, "badges", {}) or {}
    rows = [(bid, title, desc) for bid, title, desc, _ok in BADGES if bid in badges]
    if rows:
        groups.append(("🏅 成就墙", rows))
    rows = []
    t = _farm_season(farm, today)
    if t:
        rows.append(("farm:season", t, "本周农场赛季前 3 名的限定称号,下周一到期"))
    t = _farm_mystery(farm)
    if t:
        rows.append(("farm:mystery", t, "集齐全部神秘专属植物"))
    if rows:
        groups.append(("🌱 萌宠小农场", rows))
    stats = getattr(growth, "liar_stats", None)
    stats = stats if isinstance(stats, dict) else {}
    rows = []
    t = _liar_tier(stats)
    if t:
        rows.append(("liar:tier", t, "骗子酒馆段位,升段后自动跟着变"))
    for k, ico, name in LIAR_AWARDS:
        n = stats.get("t_" + k, 0)
        if type(n) is int and n > 0:
            rows.append((f"liar:award:{k}", f"{ico}{name}", f"真人局拿过 {n} 次"))
    if rows:
        groups.append(("🍺 萌宠骗子酒馆", rows))
    return groups


def resolve(key, growth, farm=None, today: _dt.date | None = None) -> str:
    """称号键 → 现在能戴的称号文字;已经过期 / 没拿到 / 不认识的返回空串(相当于没戴)。"""
    if not valid_key(key):
        return ""
    key = normalize(key)
    for _g, rows in owned(growth, farm, today):
        for k, text, _d in rows:
            if k == key:
                return text
    return ""


def normalize(key) -> str:
    """badge:<id> → <id>(成就墙的称号统一按成就 id 存)。"""
    if not isinstance(key, str):
        return ""
    return key[len("badge:"):] if key.startswith("badge:") else key
