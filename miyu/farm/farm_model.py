"""
「🌱 萌宠小农场 2.0」纯逻辑状态机与存档模型（严格零 Qt 依赖）。
  · 成长进度模型（0~100%）：土地/天象/熟练度折算有效时长，浇水/帮浇/化肥折算进度推进，总上限 ≥ 40% 基础时长
  · 独立存档 RNG（rng_seed + rng_step 经 SHA-256 派生），不触碰全局 random
  · 动态保护期 + 离线成熟上线顺延保护
  · 收获 / 偷菜 / 好友帮浇共用同一串行锁，按节点 ID 原子记录
"""
from __future__ import annotations

import os
import random
import threading
import time
import uuid

from ..arcade_common.determinism import seed_u64
from . import farm_config as CFG
from .farm_season import SeasonMixin, _day_from_ts
from .farm_social import SocialMixin


def mastery_level_of(count: int) -> int:
    cnt = max(0, int(count))
    lv = 0
    for i, need in enumerate(CFG.MASTERY_THRESHOLDS):
        if cnt >= need:
            lv = i
    return min(CFG.MASTERY_MAX_LEVEL, lv)


class FarmPlot:
    """单块农田状态（成长进度模型 + 加速状态 + 偷菜/帮浇原子记录）。"""
    __slots__ = (
        "idx", "soil", "last_soil", "crop_id", "planted_at", "base_duration_s", "duration_s",
        "bonus_prog", "time_penalty_s", "outcome", "mutation", "mutation2", "giant_body",
        "watered_stages", "watered_by", "fertilized",
        "stolen_qty", "stolen_by", "protect_start_at",
        "is_mystery", "mystery_seed_price", "mystery_unit_price", "mystery_xp", "mystery_revealed",
    )

    def __init__(self, idx: int) -> None:
        self.idx = int(idx)
        self.soil: str = "normal"
        self.last_soil: str = "normal"
        self.crop_id: str | None = None
        self.planted_at: float = 0.0
        self.base_duration_s: float = 0.0
        self.duration_s: float = 0.0         # 播种时折算土地/艳阳天/熟练度后的有效时长
        self.bonus_prog: float = 0.0         # 浇水/帮浇/化肥累计折算的进度增幅 (0..1)
        self.time_penalty_s: float = 0.0
        self.outcome: str = ""               # "", "dead", "normal", "giant", "mutation"
        self.mutation: str = ""              # "", 或 7 种词条之一（rainbow / twin / glow / frost / lava / gold / star）
        self.mutation2: str = ""             # 4.4：第二个词条（10% 概率），没有则为 ""
        self.giant_body: bool = False        # 4.4：变异作物是否保留巨大化体型（「巨型 + 彩虹」）
        self.watered_stages: list[int] = []  # 已自行浇水的阶段序号 (0=种子, 1=发芽, 2=长大)
        self.watered_by: list[str] = []      # 帮浇过的好友节点 ID（每茬最多 2 人、同人限 1 次）
        self.fertilized: str = ""            # "", "normal", "super"
        self.stolen_qty: int = 0             # 本茬已被偷份数 / 露珠采集次数（<= 3）
        self.stolen_by: list[str] = []       # 偷过本茬的好友节点 ID
        self.protect_start_at: float = 0.0   # 离线成熟时由主人上线时刻顺延的保护起点
        self.is_mystery: bool = False        # 4.5.1 / 4.5.4：是否由神秘种子种下（成熟前隐藏，成熟时揭晓）
        self.mystery_seed_price: int = 0
        self.mystery_unit_price: int = 0
        self.mystery_xp: int = 0
        self.mystery_revealed: bool = False  # 4.5.4：成熟后是否已播放过揭晓演出

    @property
    def empty(self) -> bool:
        return not self.crop_id

    def is_mystery_hidden(self, now: float) -> bool:
        """神秘种子播种后、成熟前处于隐藏状态（不暴露真实作物编号、名称与稀有度）。"""
        return bool(self.is_mystery and (not self.empty) and (not self.is_mature(now)))

    def floor_mature_at(self) -> float:
        """总加速下限：成熟时刻绝不早于 播种时刻 + 40% × 基础时长 + 时钟罚时。"""
        if self.empty:
            return 0.0
        return self.planted_at + self.base_duration_s * CFG.MIN_DURATION_FLOOR_RATIO + self.time_penalty_s

    def matured_at(self) -> float:
        if self.empty:
            return 0.0
        raw_mat = self.planted_at + self.time_penalty_s + max(0.0, (1.0 - self.bonus_prog) * self.duration_s)
        return max(self.floor_mature_at(), raw_mat)

    def remaining_secs(self, now: float) -> float:
        if self.empty:
            return 0.0
        return max(0.0, self.matured_at() - now)

    def is_mature(self, now: float) -> bool:
        return (not self.empty) and now >= self.matured_at()

    def progress(self, now: float) -> float:
        if self.empty or self.duration_s <= 0:
            return 0.0
        if now >= self.matured_at():
            return 1.0
        elapsed = max(0.0, (now - self.planted_at) - self.time_penalty_s)
        raw_p = elapsed / self.duration_s + self.bonus_prog
        return max(0.0, min(0.999, raw_p))

    def stage_index(self, now: float) -> int:
        """成长阶段序号：0=种子 (<1/3), 1=发芽 (1/3..2/3), 2=长大 (2/3..1), 3=成熟, -1=空地。"""
        if self.empty:
            return -1
        p = self.progress(now)
        if p >= 1.0:
            return 3
        if p < 1.0 / 3.0:
            return 0
        if p < 2.0 / 3.0:
            return 1
        return 2

    def stage(self, now: float) -> str:
        """视觉阶段：empty / seed / sprout / growing / mature / dead（成熟前隐藏结果）。"""
        si = self.stage_index(now)
        if si < 0:
            return "empty"
        if si == 3:
            return "dead" if self.outcome == "dead" else "mature"
        return ("seed", "sprout", "growing")[si]

    def visible_outcome(self, now: float) -> str:
        if not self.is_mature(now):
            return ""
        return self.outcome

    def apply_remaining_reduction(self, frac: float, now: float) -> float:
        """将当前剩余时间缩减 frac（例如浇水 0.10、帮浇 0.05、化肥 0.25/0.50），严格受 40% 总下限约束。
        返回实际缩短的秒数。"""
        if self.empty or self.is_mature(now) or frac <= 0:
            return 0.0
        old_mat = self.matured_at()
        cur_rem = max(0.0, old_mat - now)
        if cur_rem <= 0:
            return 0.0
        target_mat = max(self.floor_mature_at(), now + cur_rem * (1.0 - frac))
        saved_s = max(0.0, old_mat - target_mat)
        if saved_s > 0 and self.duration_s > 0:
            self.bonus_prog = min(1.0, self.bonus_prog + saved_s / self.duration_s)
        return saved_s

    def protect_remaining(self, now: float) -> float:
        """返回成熟后当前剩余防偷保护秒数（支持动态保护期与离线成熟顺延）。"""
        if self.empty or not self.is_mature(now) or not self.crop_id:
            return 0.0
        prot_dur = CFG.protect_secs_for(self.crop_id)
        start = max(self.matured_at(), self.protect_start_at)
        return max(0.0, prot_dur - max(0.0, now - start))

    def traits(self) -> list[str]:
        if self.outcome != "mutation":
            return []
        return CFG.clean_traits([self.mutation, self.mutation2])

    def clear_crop(self) -> None:
        self.crop_id = None
        self.planted_at = 0.0
        self.base_duration_s = 0.0
        self.duration_s = 0.0
        self.bonus_prog = 0.0
        self.time_penalty_s = 0.0
        self.outcome = ""
        self.mutation = ""
        self.mutation2 = ""
        self.giant_body = False
        self.watered_stages.clear()
        self.watered_by.clear()
        self.fertilized = ""
        self.stolen_qty = 0
        self.stolen_by.clear()
        self.protect_start_at = 0.0
        self.soil = "normal"
        self.is_mystery = False
        self.mystery_seed_price = 0
        self.mystery_unit_price = 0
        self.mystery_xp = 0
        self.mystery_revealed = False

    def to_dict(self) -> dict:
        d = {"i": self.idx, "ls": self.last_soil}
        if self.crop_id:
            d.update({
                "s": self.soil,
                "c": self.crop_id,
                "t": round(self.planted_at, 2),
                "bd": round(self.base_duration_s, 2),
                "d": round(self.duration_s, 2),
                "bp": round(self.bonus_prog, 6),
                "p": round(self.time_penalty_s, 2),
                "o": self.outcome,
                "m": self.mutation,
                "m2": self.mutation2,
                "mg": self.giant_body,
                "ws": list(self.watered_stages[:3]),
                "wb": list(self.watered_by[:CFG.MAX_FRIEND_WATER_PER_PLOT]),
                "ft": self.fertilized,
                "sq": self.stolen_qty,
                "sb": list(self.stolen_by[:CFG.MAX_STOLEN_PER_PLOT]),
                "ps": round(self.protect_start_at, 2),
            })
            if self.is_mystery:
                d["ms"] = True
                d["msp"] = self.mystery_seed_price
                d["mup"] = self.mystery_unit_price
                d["mxp"] = self.mystery_xp
                if self.mystery_revealed:
                    d["mr"] = True
        return d

    @classmethod
    def from_dict(cls, idx: int, raw: dict | None) -> "FarmPlot":
        pl = cls(idx)
        if not isinstance(raw, dict):
            return pl
        ls = raw.get("ls")
        if ls in CFG.SOIL_BY_ID:
            pl.last_soil = ls
        cid = raw.get("c")
        if cid in CFG.CROP_BY_ID:
            cr = CFG.CROP_BY_ID[cid]
            pl.crop_id = cid
            soil = raw.get("s")
            pl.soil = soil if soil in CFG.SOIL_BY_ID else "normal"
            pl.planted_at = max(0.0, float(raw.get("t", 0.0) or 0.0))
            pl.base_duration_s = max(1.0, float(raw.get("bd", cr.grow_secs) or cr.grow_secs))
            pl.duration_s = max(1.0, float(raw.get("d", pl.base_duration_s) or pl.base_duration_s))
            pl.bonus_prog = max(0.0, min(1.0, float(raw.get("bp", 0.0) or 0.0)))
            pl.time_penalty_s = max(0.0, float(raw.get("p", 0.0) or 0.0))
            oc = raw.get("o")
            pl.outcome = oc if oc in ("dead", "normal", "giant", "mutation") else "normal"
            mt = raw.get("m")
            pl.mutation = mt if mt in CFG.MUTATION_FORMS else (CFG.MUTATION_FORMS[0] if pl.outcome == "mutation" else "")
            m2 = raw.get("m2")
            pl.mutation2 = m2 if (pl.outcome == "mutation" and m2 in CFG.MUTATION_FORMS and m2 != pl.mutation) else ""
            pl.giant_body = bool(raw.get("mg")) and pl.outcome == "mutation"
            ws = raw.get("ws")
            pl.watered_stages = sorted({int(x) for x in ws if type(x) is int and 0 <= x <= 2}) if isinstance(ws, list) else []
            wb = raw.get("wb")
            pl.watered_by = [str(x)[:64] for x in wb if isinstance(x, str)][:CFG.MAX_FRIEND_WATER_PER_PLOT] if isinstance(wb, list) else []
            ft = raw.get("ft")
            pl.fertilized = ft if ft in ("normal", "super") else ""
            pl.stolen_qty = max(0, min(CFG.MAX_STOLEN_PER_PLOT, int(raw.get("sq", 0) or 0)))
            sb = raw.get("sb")
            pl.stolen_by = [str(x)[:64] for x in sb if isinstance(x, str)][:CFG.MAX_STOLEN_PER_PLOT] if isinstance(sb, list) else []
            pl.protect_start_at = max(0.0, float(raw.get("ps", 0.0) or 0.0))
            if raw.get("ms"):
                pl.is_mystery = True
                pl.mystery_seed_price = max(10, int(raw.get("msp", cr.seed_price) or cr.seed_price))
                pl.mystery_unit_price = max(1, int(raw.get("mup", cr.unit_price) or cr.unit_price))
                pl.mystery_xp = max(1, int(raw.get("mxp", cr.xp) or cr.xp))
                pl.mystery_revealed = bool(raw.get("mr", False))
        return pl


class FarmModel(SocialMixin, SeasonMixin):
    """萌宠小农场 2.0 核心逻辑引擎（纯 Python，零 Qt）。"""

    def __init__(self, data: dict | None = None, *, now: float | None = None,
                 rng: random.Random | None = None) -> None:
        self._injected_rng = rng
        self.rng_seed: str = os.urandom(16).hex()
        self.rng_step: int = 0
        # 兼容外部单测直接赋值 model.rng
        self.rng = rng if rng is not None else self

        t_now = time.time() if now is None else float(now)
        self.level: int = 1
        self.xp: int = 0
        self.total_xp: int = 0
        self.gold: int = CFG.START_GOLD
        self.total_gold_earned: int = 0
        self.total_gold_spent: int = 0
        self.plots: list[FarmPlot] = [FarmPlot(i) for i in range(CFG.MAX_PLOTS)]
        self.reclaimed_plots: set[int] = set()     # 4.5.0：第 17~25 块（索引 16~24）需等级 + 金币逐块开垦

        self.normal_inv: dict[str, int] = {}
        self.special_inv: list[dict] = []
        self.gallery: list[dict] = []        # 4.4 个人展览馆：最多 24 件展品
        self.farm_showcase: list[str] = []   # 4.5.4 农场展台：最多 3 个（存已展出展品的 uid，不另占库存）
        self.mastery_counts: dict[str, int] = {}
        self.codex: dict[str, set[str]] = {}
        self.codex_completed: set[str] = set()
        self.mystery_codex_rewarded: bool = False  # 4.5.4 集齐 8 种神秘专属植物的一次性奖励标记

        self.stats: dict[str, int] = {
            "planted": 0, "harvested": 0, "dead": 0, "giants": 0, "mutations": 0,
            "stolen_from_me": 0, "steal_ok": 0, "caught_thieves": 0,
            "water_self": 0, "water_help_ok": 0, "watered_by_friends": 0,
            "fert_normal": 0, "fert_super": 0,
            "orders_done": 0, "pending_tickets": 0,
        }
        self.decor_owned: set[str] = set()
        self.decor_active: set[str] = set()        # 4.4.6：按件独立摆出/收起，互不顶替
        self.decor_equipped: dict[str, str] = {}   # 向旧版联机/存档保留的槽位兼容视图
        self.decor_pos: dict[str, list] = {}       # 4.6.3：玩家自定义摆放坐标 {did: [bx, bz, deg]}
        self._layout_adjust_notice: str = ""       # 换档/扩建冲突自动避让的一次性界面提示
        self.shop_limits: dict[str, dict] = {}
        self.prestige_level: int = 0
        self.achievements: dict[str, str] = {}
        self.activity_log: list[dict] = []

        # 收获 / 偷菜 / 帮浇共用同一串行锁
        self._op_lock = threading.Lock()
        self._steal_lock = self._op_lock  # 向后兼容别名
        # 访客端「已发出、等待主人回执」的请求表（只存在内存里，不写存档）：
        # kind -> {(主人节点 ID, 地块号): [发出时间戳, ...]}。
        # 只接受能在这里对上号的回执，防止有人伪造「被抓罚款」回执清空别人的金币。
        self._pending_lock = threading.Lock()
        self._pending_reqs: dict[str, dict[tuple[str, int], list[float]]] = {"steal": {}, "water": {}}

        day0 = _day_from_ts(t_now)
        wk0 = CFG.iso_week_key(day0)
        self.daily_steal_xp_day: str = day0
        self.daily_steal_xp: int = 0
        self.daily_steal_total_day: str = day0
        self.daily_steal_total: int = 0
        self.daily_water_xp_day: str = day0
        self.daily_water_xp: int = 0
        self.daily_thief_day: str = day0
        self.daily_thief_counts: dict[str, int] = {}

        # 4.5.1 神秘种子状态（保底计数、防改时间最晚购买日、未播种袋子）
        self.mystery_day: str = ""
        self.mystery_bought_today: int = 0
        self.mystery_latest_day: str = ""
        self.mystery_total_bought: int = 0
        self.mystery_pity: int = 0
        self.mystery_bag: list[dict] = []

        # 每周赛季 5 榜（含热心园丁 water）与合作订单
        self.season_week: str = wk0
        self.season: dict[str, int] = {"gold": 0, "giant": 0, "steal": 0, "guard": 0, "water": 0}
        self.season_title: str = ""
        self.season_title_week: str = ""
        self.season_top3_earned: bool = False
        self.season_settled_weeks: list[str] = []

        self.coop_week: str = wk0
        self.coop_contribs: dict[str, dict[str, int]] = {}
        self.coop_claimed_weeks: list[str] = []

        self.last_wall_ts: float = t_now
        self._mono_ref: float = time.monotonic()
        self._wall_ref: float = t_now
        self.clock_anomaly_msg: str = ""

        if isinstance(data, dict):
            self._load_dict(data, t_now)

    # ---------------------------------------------------------------- 独立存档 RNG（零全局 random）
    def random(self) -> float:
        if self._injected_rng is not None:
            return self._injected_rng.random()
        self.rng_step += 1
        u = seed_u64(self.rng_seed, self.rng_step)
        return (u >> 11) * (1.0 / (1 << 53))

    def choice(self, seq):
        if self._injected_rng is not None:
            return self._injected_rng.choice(seq)
        idx = int(self.random() * len(seq)) % len(seq)
        return seq[idx]

    def _next_rand(self) -> float:
        if self.rng is self:
            return self.random()
        return self.rng.random()

    def _next_choice(self, seq):
        if self.rng is self:
            return self.choice(seq)
        return self.rng.choice(seq)

    # ---------------------------------------------------------------- 存档序列化（兼容 v1 / v2）
    def _load_dict(self, d: dict, now: float) -> None:
        rs = d.get("rng_seed")
        if isinstance(rs, str) and len(rs) >= 8:
            self.rng_seed = rs[:64]
        self.rng_step = max(0, int(d.get("rng_step", 0) or 0))

        self.level = max(1, min(CFG.FARM_MAX_LEVEL, int(d.get("level", 1) or 1)))
        self.xp = max(0, int(d.get("xp", 0) or 0))
        self.total_xp = max(0, int(d.get("total_xp", CFG.total_xp_for_level(self.level) + self.xp) or 0))
        self.gold = max(-CFG.MAX_DEBT, int(d.get("gold", CFG.START_GOLD) or 0))   # 4.5.6：允许欠款
        self.total_gold_earned = max(0, int(d.get("earned", 0) or 0))
        self.total_gold_spent = max(0, int(d.get("spent", 0) or 0))

        raw_plots = d.get("plots")
        if isinstance(raw_plots, list):
            by_idx = {int(p.get("i", idx)): p for idx, p in enumerate(raw_plots) if isinstance(p, dict)}
            self.plots = [FarmPlot.from_dict(i, by_idx.get(i)) for i in range(CFG.MAX_PLOTS)]

        raw_rec = d.get("reclaimed")
        if isinstance(raw_rec, list):
            valid_rec = sorted({int(x) for x in raw_rec if isinstance(x, int) and not isinstance(x, bool) and x in CFG.PLOT_RECLAIM_SPECS})
            # 保持连续前缀（16, 17, ...），避免存档被手改出现空洞
            self.reclaimed_plots = set()
            expected = CFG.LEGACY_MAX_PLOTS
            for i in valid_rec:
                if i == expected:
                    self.reclaimed_plots.add(i)
                    expected += 1
        else:
            self.reclaimed_plots = set()

        raw_ni = d.get("normal_inv")
        if isinstance(raw_ni, dict):
            self.normal_inv = {
                k: max(0, int(v)) for k, v in raw_ni.items()
                if CFG.is_valid_normal_inv_key(k) and int(v) > 0
            }

        raw_si = d.get("special_inv")
        if isinstance(raw_si, list):
            self.special_inv = []
            for it in raw_si[:300]:
                if not (isinstance(it, dict) and it.get("crop") in CFG.CROP_BY_ID):
                    continue
                if it.get("form") not in ("giant",) + CFG.MUTATION_FORMS and not CFG.clean_traits(it.get("traits")):
                    continue
                giant, traits = CFG.item_variant(it)
                sp_item = {
                    "uid": str(it.get("uid") or uuid.uuid4().hex[:10])[:20],
                    "crop": it["crop"],
                    "form": traits[0] if traits else "giant",
                    "size": "giant" if giant else "normal",
                    "traits": traits,
                    "base_value": max(1, int(it.get("base_value", 1))),
                    "ts": float(it.get("ts", now) or now),
                }
                if it.get("mystery"):
                    sp_item["mystery"] = True
                self.special_inv.append(sp_item)

        raw_gal = d.get("gallery")
        if isinstance(raw_gal, list):
            self.gallery = []
            for it in raw_gal[:CFG.GALLERY_SLOTS]:
                ex = self._clean_exhibit(it, now)
                if ex is not None:
                    self.gallery.append(ex)

        # 4.5.4：农场展台（旧存档无 showcase 字段时为空；仅保留展览馆里实际存在的 uid，最多 3 个）
        raw_sc = d.get("showcase")
        self.farm_showcase = []
        if isinstance(raw_sc, list):
            gal_uids = {e["uid"] for e in self.gallery}
            for u in raw_sc:
                if isinstance(u, str) and u in gal_uids and u not in self.farm_showcase:
                    self.farm_showcase.append(u)
                    if len(self.farm_showcase) >= CFG.FARM_SHOWCASE_SLOTS:
                        break

        raw_mc = d.get("mastery")
        if isinstance(raw_mc, dict):
            self.mastery_counts = {k: max(0, int(v)) for k, v in raw_mc.items() if k in CFG.CROP_BY_ID and int(v) > 0}

        raw_cx = d.get("codex")
        if isinstance(raw_cx, dict):
            for k, forms in raw_cx.items():
                if k in CFG.CROP_BY_ID and isinstance(forms, list):
                    valid = {f for f in forms if f in CFG.ALL_CODEX_FORMS}
                    if valid:
                        self.codex[k] = valid
        raw_cc = d.get("codex_done")
        if isinstance(raw_cc, list):
            self.codex_completed = {k for k in raw_cc if k in CFG.CROP_BY_ID}
        self.mystery_codex_rewarded = bool(d.get("ms_codex_done", False))

        raw_st = d.get("stats")
        if isinstance(raw_st, dict):
            for k in self.stats:
                if k in raw_st:
                    self.stats[k] = max(0, int(raw_st[k] or 0))

        raw_owned = d.get("decor_owned")
        self.decor_owned = {
            x for x in (raw_owned if isinstance(raw_owned, list) else [])
            if isinstance(x, str) and x in CFG.FARM_DECOR_BY_ID
        }
        # 4.4.6：优先读取按件开关 decor_active；旧存档只有 decor_eq 时自动迁移保留已摆放装饰
        if "decor_active" in d:
            cand = CFG.active_decor_set(decor_active=d.get("decor_active"))
        else:
            cand = CFG.active_decor_set(decor_eq=d.get("decor_eq"))
        # 已摆放的合法装饰必须属于已拥有集合（若极老存档缺 decor_owned 但有 decor_eq，也一并补回不丢装饰）
        if not raw_owned and cand:
            self.decor_owned |= cand
        self.decor_active = {x for x in cand if x in self.decor_owned}
        self._sync_legacy_decor_eq()
        # 4.6.3：逐项校验自定义摆放坐标，非法/未拥有/越界条目安全丢弃回退默认
        raw_dpos = CFG.clean_decor_pos_map(d.get("decor_pos"), owned=self.decor_owned)
        is_exp = self.is_island_expanded()
        sx_l = CFG.EXPAND_SX if is_exp else 1.0
        sz_l = CFG.EXPAND_SZ if is_exp else 1.0
        self.decor_pos = {}
        for did, coords in raw_dpos.items():
            r_item = float(CFG.DECOR_LAYOUT_SPECS[did]["r"])
            if CFG.inside_island_world(coords[0] * sx_l, coords[1] * sz_l, r_item + 0.25, is_exp):
                self.decor_pos[did] = coords
        if isinstance(d.get("shop_limits"), dict):
            self.shop_limits = dict(d["shop_limits"])
        self.prestige_level = max(0, int(d.get("prestige", 0) or 0))
        if isinstance(d.get("ach"), dict):
            self.achievements = {str(k): str(v) for k, v in d["ach"].items()}
        if isinstance(d.get("log"), list):
            self.activity_log = [dict(x) for x in d["log"][-80:] if isinstance(x, dict)]

        day_now = _day_from_ts(now)
        wk_now = CFG.iso_week_key(day_now)
        self.daily_steal_xp_day = str(d.get("steal_xp_day") or day_now)
        self.daily_steal_xp = max(0, int(d.get("steal_xp", 0) or 0)) if self.daily_steal_xp_day == day_now else 0
        self.daily_steal_total_day = str(d.get("steal_total_day") or day_now)
        self.daily_steal_total = max(0, int(d.get("steal_total", 0) or 0)) if self.daily_steal_total_day == day_now else 0
        self.daily_water_xp_day = str(d.get("water_xp_day") or day_now)
        self.daily_water_xp = max(0, int(d.get("water_xp", 0) or 0)) if self.daily_water_xp_day == day_now else 0
        self.daily_thief_day = str(d.get("thief_day") or day_now)
        raw_tc = d.get("thief_cnt")
        if self.daily_thief_day == day_now and isinstance(raw_tc, dict):
            self.daily_thief_counts = {str(k)[:64]: max(0, int(v or 0)) for k, v in raw_tc.items()}
        else:
            self.daily_thief_day = day_now
            self.daily_thief_counts = {}

        self.season_week = str(d.get("season_wk") or wk_now)
        raw_ss = d.get("season")
        if isinstance(raw_ss, dict):
            for k in ("gold", "giant", "steal", "guard", "water"):
                self.season[k] = max(0, int(raw_ss.get(k, 0) or 0))
        self.season_title = str(d.get("season_title") or "")[:16]
        self.season_title_week = str(d.get("season_title_wk") or "")[:12]
        self.season_top3_earned = bool(d.get("season_top3", False))
        if isinstance(d.get("season_settled"), list):
            self.season_settled_weeks = [str(x)[:12] for x in d["season_settled"][-16:] if isinstance(x, str)]

        self.coop_week = str(d.get("coop_wk") or wk_now)
        raw_cc2 = d.get("coop_contribs")
        if self.coop_week == wk_now and isinstance(raw_cc2, dict):
            self.coop_contribs = {}
            for pid, mp in raw_cc2.items():
                if isinstance(pid, str) and isinstance(mp, dict):
                    clean_mp = {str(c): max(0, int(q or 0)) for c, q in mp.items() if c in CFG.CROP_BY_ID and int(q or 0) > 0}
                    if clean_mp:
                        self.coop_contribs[pid[:64]] = clean_mp
        else:
            self.coop_week = wk_now
            self.coop_contribs = {}
        if isinstance(d.get("coop_claimed"), list):
            self.coop_claimed_weeks = [str(x)[:12] for x in d["coop_claimed"][-16:] if isinstance(x, str)]

        # 4.5.1 神秘种子存档字段（旧存档缺省时安全补默认值）
        ms_day = str(d.get("ms_day") or "")[:10]
        ms_latest = str(d.get("ms_latest") or "")[:10]
        self.mystery_day = ms_day
        self.mystery_bought_today = max(0, min(CFG.MYSTERY_SEED_DAILY_LIMIT, int(d.get("ms_bought", 0) or 0)))
        self.mystery_latest_day = ms_latest
        self.mystery_total_bought = max(0, int(d.get("ms_total", 0) or 0))
        self.mystery_pity = max(0, int(d.get("ms_pity", 0) or 0))
        raw_bag = d.get("ms_bag")
        self.mystery_bag = []
        if isinstance(raw_bag, list):
            for it in raw_bag[:20]:
                if isinstance(it, dict) and it.get("crop") in CFG.CROP_BY_ID:
                    cr = CFG.CROP_BY_ID[it["crop"]]
                    self.mystery_bag.append({
                        "uid": str(it.get("uid") or uuid.uuid4().hex[:10])[:20],
                        "crop": cr.id,
                        "rarity": str(it.get("rarity") or cr.rarity),
                        "pity": bool(it.get("pity", False)),
                        "seed_price": max(10, int(it.get("seed_price", cr.seed_price) or cr.seed_price)),
                        "unit_price": max(1, int(it.get("unit_price", cr.unit_price) or cr.unit_price)),
                        "xp": max(1, int(it.get("xp", cr.xp) or cr.xp)),
                        "buy_lv": max(1, min(CFG.FARM_MAX_LEVEL, int(it.get("buy_lv", self.level) or self.level))),
                        "day": str(it.get("day") or day_now)[:10],
                    })

        saved_ts = float(d.get("last_ts", now) or now)
        self.last_wall_ts = saved_ts
        self._wall_ref = now
        self._mono_ref = time.monotonic()
        if now < saved_ts - CFG.CLOCK_BACKWARD_TOLERANCE:
            self._apply_clock_penalty(saved_ts - now, "检测到系统时间被倒退，异常时段未计入作物成长")
        else:
            # 离线成熟保护：对离线期间（last_ts < matured_at <= now）成熟的作物，从主人本次上线时刻起算保护期
            self.on_host_online(now, prev_seen_ts=saved_ts)
            self.last_wall_ts = max(saved_ts, now)

    def on_host_online(self, now: float | None = None, *, prev_seen_ts: float | None = None) -> None:
        """主人上线时检查是否有作物在离线期间成熟：若是，则从上线时刻起算动态保护期（过夜作物防秒偷）。"""
        t_now = time.time() if now is None else float(now)
        prev = self.last_wall_ts if prev_seen_ts is None else float(prev_seen_ts)
        with self._op_lock:
            for pl in self.plots:
                if pl.empty or pl.outcome == "dead":
                    continue
                mat = pl.matured_at()
                if mat <= t_now and pl.protect_start_at <= 0.0:
                    if prev < mat:
                        pl.protect_start_at = max(mat, t_now)
                    else:
                        pl.protect_start_at = mat

    def to_dict(self, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        self.last_wall_ts = max(self.last_wall_ts, t_now)
        return {
            "v": CFG.SAVE_VERSION,
            "rng_seed": self.rng_seed,
            "rng_step": self.rng_step,
            "level": self.level,
            "xp": self.xp,
            "total_xp": self.total_xp,
            "gold": self.gold,
            "earned": self.total_gold_earned,
            "spent": self.total_gold_spent,
            "plots": [p.to_dict() for p in self.plots],
            "reclaimed": sorted(self.reclaimed_plots),
            "normal_inv": dict(self.normal_inv),
            "special_inv": list(self.special_inv),
            "gallery": list(self.gallery),
            "showcase": list(self.farm_showcase[:CFG.FARM_SHOWCASE_SLOTS]),
            "mastery": dict(self.mastery_counts),
            "codex": {k: sorted(v) for k, v in self.codex.items()},
            "codex_done": sorted(self.codex_completed),
            "ms_codex_done": bool(self.mystery_codex_rewarded),
            "stats": dict(self.stats),
            "decor_owned": sorted(self.decor_owned),
            "decor_active": sorted(self.decor_active),
            "decor_eq": dict(self.decor_equipped),
            "decor_pos": {k: list(v) for k, v in sorted(self.decor_pos.items())},
            "shop_limits": dict(self.shop_limits),
            "prestige": self.prestige_level,
            "ach": dict(self.achievements),
            "log": list(self.activity_log[-80:]),
            "steal_xp_day": self.daily_steal_xp_day,
            "steal_xp": self.daily_steal_xp,
            "steal_total_day": self.daily_steal_total_day,
            "steal_total": self.daily_steal_total,
            "water_xp_day": self.daily_water_xp_day,
            "water_xp": self.daily_water_xp,
            "thief_day": self.daily_thief_day,
            "thief_cnt": dict(self.daily_thief_counts),
            "season_wk": self.season_week,
            "season": dict(self.season),
            "season_title": self.season_title,
            "season_title_wk": self.season_title_week,
            "season_top3": self.season_top3_earned,
            "season_settled": list(self.season_settled_weeks[-16:]),
            "coop_wk": self.coop_week,
            "coop_contribs": {k: dict(v) for k, v in self.coop_contribs.items()},
            "coop_claimed": list(self.coop_claimed_weeks[-16:]),
            "ms_day": self.mystery_day,
            "ms_bought": self.mystery_bought_today,
            "ms_latest": self.mystery_latest_day,
            "ms_total": self.mystery_total_bought,
            "ms_pity": self.mystery_pity,
            "ms_bag": list(self.mystery_bag[:20]),
            "last_ts": round(self.last_wall_ts, 2),
        }

    # ---------------------------------------------------------------- 时钟防作弊
    def _apply_clock_penalty(self, penalty_s: float, reason: str) -> None:
        if penalty_s <= 0:
            return
        for pl in self.plots:
            if not pl.empty:
                pl.time_penalty_s += penalty_s
        self.clock_anomaly_msg = reason

    def check_runtime_clock(self, now: float | None = None, mono: float | None = None) -> bool:
        t_now = time.time() if now is None else float(now)
        m_now = time.monotonic() if mono is None else float(mono)
        wall_dt = t_now - self._wall_ref
        mono_dt = max(0.0, m_now - self._mono_ref)
        anomaly = False
        if wall_dt < -CFG.CLOCK_BACKWARD_TOLERANCE:
            self._apply_clock_penalty(abs(wall_dt), "检测到系统时间倒退，异常时段不计入成长")
            anomaly = True
        elif wall_dt - mono_dt > CFG.CLOCK_FORWARD_TOLERANCE:
            self._apply_clock_penalty(wall_dt - mono_dt, "检测到系统时间异常调快，跳变时段不计入成长")
            anomaly = True
        self._wall_ref = t_now
        self._mono_ref = m_now
        if not anomaly:
            self.last_wall_ts = max(self.last_wall_ts, t_now)
        return anomaly

    def check_peer_clock(self, peer_timestamps: list[float], now: float | None = None) -> bool:
        valid = sorted(float(t) for t in peer_timestamps if t and t > 1_600_000_000)
        if not valid:
            return False
        t_now = time.time() if now is None else float(now)
        med = valid[len(valid) // 2]
        if t_now - med > CFG.CLOCK_FORWARD_TOLERANCE:
            self._apply_clock_penalty(t_now - med, "本机时间领先局域网节点过多，异常时段未计入成长")
            return True
        return False

    # ---------------------------------------------------------------- 查询、扩建开垦与播种前时长计算
    def is_plot_unlocked(self, plot_idx: int) -> bool:
        """判断单个地块是否已解锁：0..15 严格按 4.4.5 免费等级表，16..24 需已开垦。"""
        idx = int(plot_idx)
        if idx < 0 or idx >= CFG.MAX_PLOTS:
            return False
        if idx < CFG.LEGACY_MAX_PLOTS:
            return self.level >= CFG.FREE_PLOT_UNLOCK_LEVELS[idx]
        return idx in self.reclaimed_plots

    def unlocked_plot_indices(self) -> list[int]:
        """返回当前所有已解锁地块的索引列表（支持 Lv.26 先开垦第 17 块而不提前送第 15/16 块）。"""
        return [i for i in range(CFG.MAX_PLOTS) if self.is_plot_unlocked(i)]

    def unlocked_plots(self) -> int:
        return CFG.plots_for_level(self.level) + len(self.reclaimed_plots)

    def is_island_expanded(self) -> bool:
        """开垦第 17 块地（索引 16）后触发 5×5 大浮岛扩建。"""
        return CFG.LEGACY_MAX_PLOTS in self.reclaimed_plots

    def next_reclaim_plot(self) -> tuple[int, int, int] | None:
        """返回下一块可开垦地块 (idx, req_lv, cost)；全部 25 块开满后返回 None。"""
        nxt = CFG.LEGACY_MAX_PLOTS + len(self.reclaimed_plots)
        spec = CFG.PLOT_RECLAIM_SPECS.get(nxt)
        if spec is None:
            return None
        return nxt, spec[0], spec[1]

    def reclaim_plot(self, plot_idx: int | None = None, *, now: float | None = None) -> tuple[bool, str, dict]:
        """等级达标 + 花费金币逐块开垦第 17~25 块农田；开垦第 17 块即触发大浮岛扩建。"""
        t_now = time.time() if now is None else float(now)
        nxt = self.next_reclaim_plot()
        if nxt is None:
            return False, "全部 25 块农田均已开垦完毕！", {}
        exp_idx, req_lv, cost = nxt
        target = exp_idx if plot_idx is None else int(plot_idx)
        if target in self.reclaimed_plots or target < CFG.LEGACY_MAX_PLOTS:
            return False, "该地块已解锁，无需开垦", {}
        if target != exp_idx:
            return False, f"请先按顺序开垦第 {exp_idx + 1} 块地", {}
        if self.level < req_lv:
            return False, f"开垦第 {exp_idx + 1} 块地需农场达到 Lv.{req_lv}", {}
        if self.gold < cost:
            return False, f"金币不足（开垦第 {exp_idx + 1} 块地需 {cost:,} 💰）", {}
        with self._op_lock:
            self.gold -= cost
            self.total_gold_spent += cost
            self.reclaimed_plots.add(exp_idx)
        expanded_now = exp_idx == CFG.LEGACY_MAX_PLOTS
        if expanded_now:
            self.reconcile_decor_layout("浮岛扩建")
        msg = (
            f"🏝️ 浮空岛扩建成功！已开垦第 {exp_idx + 1} 块农田，正式步入 5×5 大庄园！（-{cost:,} 💰）"
            if expanded_now else f"🌱 成功开垦第 {exp_idx + 1} 块农田！（-{cost:,} 💰）"
        )
        self.add_log("reclaim", msg, now=t_now)
        return True, msg, {"plot": exp_idx, "cost": cost, "expanded": expanded_now}

    def mastery_level(self, crop_id: str) -> int:
        return mastery_level_of(self.mastery_counts.get(crop_id, 0))

    def crop_grow_secs(self, crop_id: str, soil_id: str = "normal", day: str | None = None) -> float:
        """播种时折算土地加速 + 艳阳天 + 熟练度后的有效成长时长（受 40% 下限保护）。"""
        crop = CFG.CROP_BY_ID[crop_id]
        soil = CFG.SOIL_BY_ID.get(soil_id, CFG.SOIL_BY_ID["normal"])
        fc = CFG.daily_forecast(day) if day is not None else CFG.daily_forecast()
        mlv = self.mastery_level(crop_id)
        base = float(crop.grow_secs)
        eff = base * (1.0 - soil.speed_bonus) * (1.0 - fc["speed_bonus"]) * (1.0 - mlv * CFG.MASTERY_TIME_REDUCTION_PER_LV)
        return max(base * CFG.MIN_DURATION_FLOOR_RATIO, eff)

    def is_bankrupt(self) -> bool:
        if self.gold >= CFG.BANKRUPTCY_THRESHOLD:
            return False
        if self.normal_inv or self.special_inv or self.mystery_bag:
            return False
        for i in self.unlocked_plot_indices():
            pl = self.plots[i]
            if not pl.empty and pl.outcome != "dead":
                return False
        return True

    def rent_cost(self, crop_id: str, soil_id: str) -> int:
        crop = CFG.CROP_BY_ID[crop_id]
        soil = CFG.SOIL_BY_ID[soil_id]
        return int(round(crop.seed_price * soil.rent_mult))

    def can_plant(self, plot_idx: int, crop_id: str, soil_id: str | None = None,
                  day: str | None = None) -> tuple[bool, str, int, str]:
        if not self.is_plot_unlocked(plot_idx):
            return False, "该地块尚未解锁", 0, "normal"
        pl = self.plots[plot_idx]
        if not pl.empty:
            return False, "地块上已有作物", 0, pl.soil
        crop = CFG.CROP_BY_ID.get(crop_id)
        if crop is None:
            return False, "未知作物", 0, "normal"
        if crop_id not in CFG.available_crop_ids(day):
            return False, "该限定作物当前未开放", 0, "normal"
        if self.level < crop.unlock_lv:
            return False, f"需要农场 Lv.{crop.unlock_lv} 解锁", 0, "normal"

        chosen = soil_id if soil_id in CFG.SOIL_BY_ID else pl.last_soil
        min_soil = crop.min_soil
        if CFG.SOIL_RANK[chosen] < CFG.SOIL_RANK[min_soil]:
            if soil_id is None and self.level >= CFG.SOIL_BY_ID[min_soil].unlock_lv:
                chosen = min_soil
            else:
                return False, f"「{crop.name}」至少需要租用【{CFG.SOIL_BY_ID[min_soil].name}】", 0, chosen
        soil = CFG.SOIL_BY_ID[chosen]
        if self.level < soil.unlock_lv:
            return False, f"【{soil.name}】需 Lv.{soil.unlock_lv} 解锁", 0, chosen

        free_relief = (crop_id == "radish" and chosen == "normal" and self.is_bankrupt())
        total_cost = 0 if free_relief else (crop.seed_price + self.rent_cost(crop_id, chosen))
        if total_cost > 0 and self.gold < total_cost:           # 免费救济（cost 0）欠款时也能种
            return False, f"金币不足（需 {total_cost:,} 💰，当前 {self.gold:,} 💰）", total_cost, chosen
        return True, "", total_cost, chosen

    # ---------------------------------------------------------------- 播种 / 浇水 / 施肥 / 收获 / 铲除
    def plant(self, plot_idx: int, crop_id: str, soil_id: str | None = None,
              *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        with self._op_lock:
            ok, msg, cost, chosen = self.can_plant(plot_idx, crop_id, soil_id, day=day)
            if not ok:
                return False, msg, {}
            crop = CFG.CROP_BY_ID[crop_id]
            soil = CFG.SOIL_BY_ID[chosen]
            fc = CFG.daily_forecast(day)

            self.gold -= cost
            self.total_gold_spent += cost

            surv = max(0.05, min(1.0, soil.survival + (fc["normal_surv_delta"] if soil.id == "normal" else 0.0)))
            giant_rate = max(0.0, min(1.0, soil.giant_rate + fc["giant_bonus"]))

            mut2 = ""
            giant_body = False
            if self._next_rand() >= surv:
                outcome, mut = "dead", ""
            elif self._next_rand() < giant_rate:
                if self._next_rand() < CFG.MUTATION_CHANCE_OF_GIANT:
                    outcome = "mutation"
                    mut = self._next_choice(CFG.MUTATION_FORMS)
                    if self._next_rand() < CFG.MUTATION_SECOND_TRAIT_CHANCE:
                        mut2 = self._next_choice(tuple(f for f in CFG.MUTATION_FORMS if f != mut))
                    giant_body = self._next_rand() < CFG.MUTATION_GIANT_BODY_CHANCE
                else:
                    outcome, mut = "giant", ""
            else:
                outcome, mut = "normal", ""

            pl = self.plots[plot_idx]
            pl.clear_crop()
            pl.soil = chosen
            pl.last_soil = chosen
            pl.crop_id = crop_id
            pl.planted_at = t_now
            pl.base_duration_s = float(crop.grow_secs)
            pl.duration_s = self.crop_grow_secs(crop_id, chosen, day=day)
            pl.outcome = outcome
            pl.mutation = mut
            pl.mutation2 = mut2
            pl.giant_body = giant_body
            self.stats["planted"] += 1

        return True, f"已种下 {crop.ico}{crop.name}（{soil.name}）", {
            "plot": plot_idx, "crop": crop_id, "soil": chosen,
            "cost": cost, "free_relief": (cost == 0), "duration_s": pl.duration_s,
        }

    # ---------------------------------------------------------------- 4.5.1 神秘种子盲盒（Lv.5，每日限 2，防改时间）
    def mystery_remaining_today(self, *, now: float | None = None) -> tuple[int, str]:
        """返回 (今日剩余可购次数, 不可购原因)；满额或系统日期早于最晚购买日时返回 0。"""
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        if self.level < CFG.MYSTERY_SEED_UNLOCK_LV:
            return 0, f"神秘种子需农场 Lv.{CFG.MYSTERY_SEED_UNLOCK_LV} 解锁"
        if self.mystery_latest_day and day < self.mystery_latest_day:
            return 0, f"检测到系统日期早于上次购买记录（{self.mystery_latest_day}），待真实日期追上后再购买"
        used = self.mystery_bought_today if self.mystery_day == day else 0
        rem = max(0, CFG.MYSTERY_SEED_DAILY_LIMIT - used)
        if rem <= 0:
            return 0, f"今日神秘种子已限购 {CFG.MYSTERY_SEED_DAILY_LIMIT} 颗，明天再来吧！"
        return rem, ""

    def warehouse_count(self) -> int:
        """仓库总件数（含普通果实、神秘果实 ~ms 与巨型/变异藏品）。"""
        return sum(self.normal_inv.values()) + len(self.special_inv)

    def owned_mystery_crop_ids(self) -> set[str]:
        """已开出/持有过的神秘专属植物编号集合（用于抽签时优先出未开出过的品种）。"""
        owned: set[str] = {cid for cid in CFG.MYSTERY_CROP_IDS if cid in self.codex}
        for s in self.mystery_bag:
            if s.get("crop") in CFG.MYSTERY_CROP_IDS:
                owned.add(s["crop"])
        for pl in self.plots:
            if not pl.empty and pl.crop_id in CFG.MYSTERY_CROP_IDS:
                owned.add(pl.crop_id)
        for k in self.normal_inv:
            bc = CFG.base_crop_id(k)
            if bc in CFG.MYSTERY_CROP_IDS:
                owned.add(bc)
        for it in self.special_inv:
            if it.get("crop") in CFG.MYSTERY_CROP_IDS:
                owned.add(it["crop"])
        for e in self.gallery:
            if e.get("crop") in CFG.MYSTERY_CROP_IDS:
                owned.add(e["crop"])
        return owned

    def mystery_codex_collected(self) -> list[str]:
        """神秘图鉴中已收集到的专属植物编号列表。"""
        return [c.id for c in CFG.MYSTERY_CROPS if c.id in self.codex]

    def has_golden_showcase(self) -> bool:
        """是否已解锁农场展台的金色玻璃罩外观（集齐 8 种神秘专属植物）。"""
        return bool(self.mystery_codex_rewarded)

    def mystery_title(self) -> str:
        """是否已解锁专属称号「神秘园丁」。"""
        return CFG.MYSTERY_CODEX_TITLE if self.mystery_codex_rewarded else ""

    def collect_unrevealed_mystery_plots(self, *, now: float | None = None) -> list[dict]:
        """找出所有刚成熟、尚未揭晓演出的神秘地块并标记为已揭晓，返回揭晓信息列表。"""
        t_now = time.time() if now is None else float(now)
        out: list[dict] = []
        with self._op_lock:
            for i in self.unlocked_plot_indices():
                pl = self.plots[i]
                if pl.empty or not pl.is_mystery or not pl.is_mature(t_now) or pl.mystery_revealed:
                    continue
                pl.mystery_revealed = True
                cr = CFG.CROP_BY_ID.get(pl.crop_id or "")
                if cr is None:
                    continue
                out.append({
                    "plot": i,
                    "crop": cr.id,
                    "name": cr.name,
                    "ico": cr.ico,
                    "rarity": cr.rarity,
                    "rname": CFG.RARITY_BY_ID[cr.rarity][1],
                    "outcome": pl.outcome,
                })
        return out

    def buy_mystery_seed(self, player_id: str, *, now: float | None = None) -> tuple[bool, str, dict]:
        """购买 1 颗神秘种子：购买瞬间即按 (player_id|date|seq) 确定开出的作物与当前等级折算数值，但对玩家隐藏到成熟才揭晓。"""
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        pid = str(player_id or "local")[:64]
        with self._op_lock:
            rem, reason = self.mystery_remaining_today(now=t_now)
            if rem <= 0:
                return False, reason, {}
            used = self.mystery_bought_today if self.mystery_day == day else 0
            seq = used + 1
            crop_id, rarity, was_pity = CFG.draw_mystery_crop(
                pid, day, seq,
                player_level=self.level,
                total_bought=self.mystery_total_bought,
                pity_count=self.mystery_pity,
                owned_mystery_crops=self.owned_mystery_crop_ids(),
            )
            stats = CFG.mystery_scaled_stats(crop_id, self.level)
            cost = stats["seed_price"]
            if self.gold < cost:
                return False, f"金币不足（本次神秘种子需 {cost:,} 💰，当前 {self.gold:,} 💰）", {}
            self.gold -= cost
            self.total_gold_spent += cost
            self.mystery_day = day
            self.mystery_bought_today = seq
            if not self.mystery_latest_day or day > self.mystery_latest_day:
                self.mystery_latest_day = day
            self.mystery_total_bought += 1
            self.mystery_pity = 0 if rarity == "mythic" else (self.mystery_pity + 1)
            seed = {
                "uid": uuid.uuid4().hex[:10],
                "crop": crop_id,
                "rarity": rarity,
                "pity": was_pity,
                "seed_price": cost,
                "unit_price": stats["unit_price"],
                "xp": stats["xp"],
                "buy_lv": self.level,
                "day": day,
            }
            self.mystery_bag.append(seed)
        msg = f"🎁 获得 1 颗神秘种子（花费 {cost:,}💰，任意土地可种，成熟时揭晓）"
        self.add_log("mystery_buy", msg, now=t_now)
        return True, msg, dict(seed)

    def plant_mystery_seed(self, plot_idx: int, soil_id: str | None = None, *, bag_idx: int = 0,
                           now: float | None = None) -> tuple[bool, str, dict]:
        """将神秘种子袋里的种子种到任意已解锁空地（无视作物等级/最低土质；巨型率按所种土地计算，普通土为 0%）。"""
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return False, "该地块尚未解锁", {}
            pl = self.plots[plot_idx]
            if not pl.empty:
                return False, "地块上已有作物", {}
            if not (0 <= bag_idx < len(self.mystery_bag)):
                return False, "神秘种子袋里没有可播种的种子", {}
            seed = self.mystery_bag[bag_idx]
            crop_id = seed["crop"]
            crop = CFG.CROP_BY_ID[crop_id]
            chosen = soil_id if soil_id in CFG.SOIL_BY_ID else pl.last_soil
            soil = CFG.SOIL_BY_ID[chosen]
            if self.level < soil.unlock_lv:
                return False, f"【{soil.name}】需 Lv.{soil.unlock_lv} 解锁", {}
            rent = int(round(seed["seed_price"] * soil.rent_mult))
            if self.gold < rent:
                return False, f"金币不足（租用【{soil.name}】需 {rent:,} 💰）", {}

            fc = CFG.daily_forecast(day)
            self.gold -= rent
            self.total_gold_spent += rent
            self.mystery_bag.pop(bag_idx)

            surv = max(0.05, min(1.0, soil.survival + (fc["normal_surv_delta"] if soil.id == "normal" else 0.0)))
            # 普通土种神秘作物巨型率严格为 0；其余土地按所种土地计算
            giant_rate = 0.0 if soil.giant_rate <= 0.0 else max(0.0, min(1.0, soil.giant_rate + fc["giant_bonus"]))

            mut2 = ""
            giant_body = False
            if self._next_rand() >= surv:
                outcome, mut = "dead", ""
            elif self._next_rand() < giant_rate:
                if self._next_rand() < CFG.MUTATION_CHANCE_OF_GIANT:
                    outcome = "mutation"
                    mut = self._next_choice(CFG.MUTATION_FORMS)
                    if self._next_rand() < CFG.MUTATION_SECOND_TRAIT_CHANCE:
                        mut2 = self._next_choice(tuple(f for f in CFG.MUTATION_FORMS if f != mut))
                    giant_body = self._next_rand() < CFG.MUTATION_GIANT_BODY_CHANCE
                else:
                    outcome, mut = "giant", ""
            else:
                outcome, mut = "normal", ""

            base_dur = float(crop.grow_secs)
            # 神秘作物不计熟练度加速，仅吃土地加速与天象加速（受 40% 下限约束）
            eff_dur = max(base_dur * CFG.MIN_DURATION_FLOOR_RATIO,
                          base_dur * (1.0 - soil.speed_bonus) * (1.0 - fc["speed_bonus"]))

            pl.clear_crop()
            pl.soil = chosen
            pl.last_soil = chosen
            pl.crop_id = crop_id
            pl.planted_at = t_now
            pl.base_duration_s = base_dur
            pl.duration_s = eff_dur
            pl.outcome = outcome
            pl.mutation = mut
            pl.mutation2 = mut2
            pl.giant_body = giant_body
            pl.is_mystery = True
            pl.mystery_seed_price = int(seed["seed_price"])
            pl.mystery_unit_price = int(seed["unit_price"])
            pl.mystery_xp = int(seed["xp"])
            pl.mystery_revealed = False
            self.stats["planted"] += 1

        return True, f"🎁 已种下神秘植株（{soil.name}），成熟后揭晓惊喜！", {
            "plot": plot_idx, "crop": crop_id, "soil": chosen,
            "rent": rent, "mystery": True, "duration_s": pl.duration_s,
            "unit_price": pl.mystery_unit_price, "xp": pl.mystery_xp,
        }

    def buy_and_plant_mystery_seed(self, plot_idx: int, player_id: str, soil_id: str | None = None,
                                   *, now: float | None = None) -> tuple[bool, str, dict]:
        """便捷方法：若袋子为空则先购买 1 颗，再立刻种到指定空地。"""
        t_now = time.time() if now is None else float(now)
        if not self.is_plot_unlocked(plot_idx):
            return False, "该地块尚未解锁", {}
        if not self.plots[plot_idx].empty:
            return False, "地块上已有作物", {}
        bought = None
        if not self.mystery_bag:
            ok, msg, bought = self.buy_mystery_seed(player_id, now=t_now)
            if not ok:
                return False, msg, {}
        ok, msg, info = self.plant_mystery_seed(plot_idx, soil_id, bag_idx=0, now=t_now)
        if not ok:
            return False, msg, {"bought": bought} if bought else {}
        if bought:
            info["bought"] = bought
        return True, msg, info

    def water_plot(self, plot_idx: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        """免费浇水：当前成长阶段（0/1/2）限 1 次，缩短剩余时间 10%（受 40% 总下限约束）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return False, "无效地块", {}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return False, "空地无需浇水", {}
            if pl.is_mature(t_now):
                return False, "作物已经成熟，直接收获吧！", {}
            si = pl.stage_index(t_now)
            if si in pl.watered_stages:
                stage_names = ("种子期", "发芽期", "生长期")
                return False, f"当前{stage_names[si]}已经浇过水啦，下一阶段再浇！", {}
            saved = pl.apply_remaining_reduction(CFG.WATER_SELF_BONUS, t_now)
            pl.watered_stages.append(si)
            self.stats["water_self"] += 1
        return True, f"💧 浇水成功！剩余时间缩短 {int(round(saved))} 秒", {
            "plot": plot_idx, "stage": si, "saved_s": saved, "rem_s": pl.remaining_secs(t_now),
        }

    def water_all(self, *, now: float | None = None) -> list[dict]:
        """一键浇水：给所有当前阶段尚未浇水的成长中地块免费浇水。"""
        t_now = time.time() if now is None else float(now)
        out: list[dict] = []
        for i in self.unlocked_plot_indices():
            ok, msg, info = self.water_plot(i, now=t_now)
            if ok:
                info["msg"] = msg
                out.append(info)
        return out

    def _fert_cost_for_plot(self, pl: FarmPlot, kind: str) -> int:
        if pl.is_mystery and pl.mystery_seed_price > 0:
            mult = CFG.FERT_SUPER_MULT if kind == "super" else CFG.FERT_NORMAL_MULT
            return max(4 if kind == "super" else 2, int(round(pl.mystery_seed_price * mult)))
        return CFG.fertilizer_cost(pl.crop_id or "radish", kind)

    def fertilize_plot(self, plot_idx: int, kind: str = "normal", *, now: float | None = None) -> tuple[bool, str, dict]:
        """使用化肥（normal -25% / super -50%），每茬限 1 次。"""
        t_now = time.time() if now is None else float(now)
        if kind not in ("normal", "super"):
            return False, "未知化肥类型", {}
        if kind == "super" and self.level < CFG.FERT_SUPER_UNLOCK_LV:
            return False, f"高级化肥需要农场 Lv.{CFG.FERT_SUPER_UNLOCK_LV} 解锁", {}
        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return False, "无效地块", {}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return False, "空地无法施肥", {}
            if pl.is_mature(t_now):
                return False, "作物已成熟，无需施肥", {}
            if pl.fertilized:
                return False, "这一茬已经施过化肥啦（每茬限 1 次）", {}
            cost = self._fert_cost_for_plot(pl, kind)
            if self.gold < cost:
                return False, f"金币不足（需 {cost:,} 💰）", {}
            self.gold -= cost
            self.total_gold_spent += cost
            frac = CFG.FERT_SUPER_BONUS if kind == "super" else CFG.FERT_NORMAL_BONUS
            saved = pl.apply_remaining_reduction(frac, t_now)
            pl.fertilized = kind
            self.stats["fert_super" if kind == "super" else "fert_normal"] += 1
        fname = "高级化肥" if kind == "super" else "普通化肥"
        return True, f"🧪 施用{fname}（-{cost:,}💰），剩余时间缩短 {int(round(saved))} 秒！", {
            "plot": plot_idx, "kind": kind, "cost": cost, "saved_s": saved, "rem_s": pl.remaining_secs(t_now),
        }

    def fertilize_all_plan(self, kind: str = "normal", *, now: float | None = None) -> dict:
        """一键施肥预览：列出成长中且这一茬还没施过肥的地块，按剩余时间从长到短；
        金币不够全部施肥时，按这个顺序挑出买得起的（不扣钱，只算账）。"""
        t_now = time.time() if now is None else float(now)
        items: list[dict] = []
        for i in self.unlocked_plot_indices():
            pl = self.plots[i]
            if pl.empty or not pl.crop_id or pl.fertilized or pl.is_mature(t_now):
                continue
            items.append({"plot": i, "cost": self._fert_cost_for_plot(pl, kind), "rem_s": pl.remaining_secs(t_now)})
        items.sort(key=lambda x: (-x["rem_s"], x["plot"]))
        budget = self.gold
        afford: list[dict] = []
        for it in items:
            if it["cost"] <= budget:
                afford.append(it)
                budget -= it["cost"]
        return {
            "kind": kind, "all": items, "afford": afford,
            "total": sum(x["cost"] for x in items), "afford_total": sum(x["cost"] for x in afford),
        }

    def fertilize_all(self, kind: str = "normal", *, plots: list[int] | None = None,
                      now: float | None = None) -> list[dict]:
        """一键施肥：逐块走 fertilize_plot（同样的扣费、每茬限 1 次与金币校验），返回成功的地块信息。"""
        t_now = time.time() if now is None else float(now)
        if plots is None:
            plots = [x["plot"] for x in self.fertilize_all_plan(kind, now=t_now)["afford"]]
        res: list[dict] = []
        for idx in plots:
            ok, _msg, info = self.fertilize_plot(int(idx), kind, now=t_now)
            if ok:
                res.append(info)
        return res

    def _add_xp(self, amount: int) -> int:
        gain = max(0, int(amount))
        if gain <= 0:
            return 0
        self.total_xp += gain
        ups = 0
        if self.level >= CFG.FARM_MAX_LEVEL:
            return 0
        old_tier = CFG.estate_tier_of(self.level)
        self.xp += gain
        while self.level < CFG.FARM_MAX_LEVEL:
            need = CFG.xp_for_next_level(self.level)
            if self.xp < need:
                break
            self.xp -= need
            self.level += 1
            ups += 1
        if self.level >= CFG.FARM_MAX_LEVEL:
            self.xp = 0
        if CFG.estate_tier_of(self.level) != old_tier:
            self.reconcile_decor_layout("庄园升档")
        return ups

    def _record_codex(self, crop_id: str, form: str, *, now: float | None = None) -> dict:
        forms = self.codex.setdefault(crop_id, set())
        first_new = form not in forms
        forms.add(form)
        bonus_gold = 0
        bonus_tickets = 0
        completed_now = False
        mystery_codex_done_now = False
        if first_new:
            if form == "giant":
                bonus_gold += CFG.CODEX_FIRST_GIANT_GOLD
            elif form in CFG.MUTATION_FORMS:
                bonus_gold += CFG.CODEX_FIRST_MUTATION_GOLD
        if (crop_id not in CFG.MYSTERY_CROP_IDS
                and crop_id not in self.codex_completed
                and all(f in forms for f in CFG.CODEX_REQUIRED_FORMS)):
            self.codex_completed.add(crop_id)
            bonus_gold += CFG.CODEX_COMPLETE_CROP_GOLD
            bonus_tickets += CFG.CODEX_COMPLETE_CROP_TICKETS
            completed_now = True
        if (crop_id in CFG.MYSTERY_CROP_IDS
                and not self.mystery_codex_rewarded
                and all(c.id in self.codex for c in CFG.MYSTERY_CROPS)):
            self.mystery_codex_rewarded = True
            mystery_codex_done_now = True
            self.add_log(
                "mystery_codex",
                f"🏆 集齐全部 {len(CFG.MYSTERY_CROPS)} 种神秘专属植物！获得专属称号「{CFG.MYSTERY_CODEX_TITLE}」与农场展台金色玻璃罩！",
                now=now,
            )
        if bonus_gold > 0:
            self.gold += bonus_gold
            self.total_gold_earned += bonus_gold
            self.season["gold"] += bonus_gold
        if bonus_tickets > 0:
            self.stats["pending_tickets"] += bonus_tickets
        return {"new_codex": first_new, "codex_gold": bonus_gold,
                "codex_tickets": bonus_tickets, "codex_completed": completed_now,
                "mystery_codex_completed": mystery_codex_done_now}

    def harvest(self, plot_idx: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        """收获成熟作物或铲除枯死作物（与偷菜/帮浇共用同一串行锁）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return False, "无效地块", {}
            pl = self.plots[plot_idx]
            if pl.empty:
                return False, "地块是空的", {}
            if not pl.is_mature(t_now):
                return False, f"还需 {int(pl.remaining_secs(t_now))} 秒成熟", {}

            crop_id = pl.crop_id
            assert crop_id is not None
            crop = CFG.CROP_BY_ID[crop_id]
            outcome = pl.outcome
            mut = pl.mutation
            traits = pl.traits()
            giant_body = pl.giant_body
            stolen = pl.stolen_qty
            is_ms = pl.is_mystery
            ms_unit = pl.mystery_unit_price if is_ms else crop.unit_price
            ms_xp = pl.mystery_xp if is_ms else crop.xp
            soil_at_harvest = pl.soil
            pl.clear_crop()

        if outcome == "dead":
            self.stats["dead"] += 1
            comfort_xp = max(2, int(round(ms_xp * 0.20)))
            ups = self._add_xp(comfort_xp)
            achs = self.check_achievements(t_now)
            return True, f"🥀 铲除枯死的 {crop.name}，获得安慰经验 +{comfort_xp}", {
                "crop": crop_id, "outcome": "dead", "xp": comfort_xp, "level_ups": ups,
                "new_achs": achs, "mystery": is_ms,
            }

        self.stats["harvested"] += 1
        mlv_before = self.mastery_level(crop_id)
        if outcome == "normal":
            qty = max(CFG.NORMAL_HARVEST_QTY - CFG.MAX_STOLEN_PER_PLOT, CFG.NORMAL_HARVEST_QTY - stolen)
            if is_ms:
                # 4.5.4：神秘作物普通收获放入仓库（带 ~ms 后缀），不直接给金币；卖价按原作物正常价 + 当日行情，经验仍按折算 ×1.3
                inv_key = CFG.mystery_inv_key(crop_id)
                self.normal_inv[inv_key] = self.normal_inv.get(inv_key, 0) + qty
                xp_gain = ms_xp
                cx = self._record_codex(crop_id, "normal", now=t_now)
                ups = self._add_xp(xp_gain)
                achs = self.check_achievements(t_now)
                stolen_note = f"（被偷 {stolen} 份）" if stolen > 0 else ""
                return True, f"🎁 收获神秘 {crop.ico}{crop.name} ×{qty}{stolen_note}（已入仓库 · +{xp_gain} XP）", {
                    "crop": crop_id, "inv_key": inv_key, "outcome": "normal", "form": "normal", "qty": qty, "stolen": stolen,
                    "gold": 0, "xp": xp_gain, "level_ups": ups, "mystery": True,
                    "mastery_up": False, "new_achs": achs, **cx,
                }
            self.normal_inv[crop_id] = self.normal_inv.get(crop_id, 0) + qty
            self.mastery_counts[crop_id] = self.mastery_counts.get(crop_id, 0) + 1
            xp_gain = crop.xp
            cx = self._record_codex(crop_id, "normal", now=t_now)
            ups = self._add_xp(xp_gain)
            achs = self.check_achievements(t_now)
            stolen_note = f"（被偷 {stolen} 份）" if stolen > 0 else ""
            return True, f"收获 {crop.ico}{crop.name} ×{qty}{stolen_note} (+{xp_gain} XP)", {
                "crop": crop_id, "outcome": "normal", "form": "normal", "qty": qty, "stolen": stolen,
                "xp": xp_gain, "level_ups": ups,
                "mastery_up": self.mastery_level(crop_id) > mlv_before, "new_achs": achs, **cx,
            }

        # 巨型 / 稀有变异（4.5.4：神秘作物价格按原作物巨型/变异正常算法计算，经验仍按玩家当前等级折算 ×1.3）
        unit_for_price = crop.unit_price
        base_normal_total = unit_for_price * CFG.NORMAL_HARVEST_QTY
        dew_deduct = stolen * unit_for_price
        gm = CFG.giant_mult(soil_at_harvest)
        if outcome == "giant":
            self.stats["giants"] += 1
            self.season["giant"] += 1
            form = "giant"
            base_val = max(unit_for_price, int(round(base_normal_total * gm)) - dew_deduct)
            xp_gain = int(round(ms_xp * 2.0))
        else:
            self.stats["giants"] += 1
            self.stats["mutations"] += 1
            self.season["giant"] += 1
            if not traits:
                traits = [mut if mut in CFG.MUTATION_FORMS else CFG.MUTATION_FORMS[0]]
            form = traits[0]
            mult = CFG.special_value_mult(giant_body, traits)
            base_val = max(unit_for_price, int(round(base_normal_total * gm * mult)) - dew_deduct)
            xp_gain = int(round(ms_xp * (3.0 + 0.5 * (mult - 3))))

        is_giant_body = outcome == "giant" or giant_body
        item_traits = traits if outcome != "giant" else []
        item = {"uid": uuid.uuid4().hex[:10], "crop": crop_id, "form": form,
                "size": "giant" if is_giant_body else "normal", "traits": list(item_traits),
                "base_value": base_val, "ts": t_now}
        if is_ms:
            item["mystery"] = True
        self.special_inv.append(item)
        if not is_ms:
            self.mastery_counts[crop_id] = self.mastery_counts.get(crop_id, 0) + 3
        cx = self._record_codex(crop_id, form, now=t_now)
        for extra in ((["giant"] if (is_giant_body and form != "giant") else []) + item_traits[1:]):
            more = self._record_codex(crop_id, extra, now=t_now)
            cx["codex_gold"] += more["codex_gold"]
            cx["codex_tickets"] += more["codex_tickets"]
            cx["new_codex"] = cx["new_codex"] or more["new_codex"]
            cx["codex_completed"] = cx["codex_completed"] or more["codex_completed"]
            cx["mystery_codex_completed"] = cx["mystery_codex_completed"] or more["mystery_codex_completed"]
        ups = self._add_xp(xp_gain)
        fname = CFG.FORM_NAMES[form] if not item_traits else CFG.variant_name(is_giant_body, item_traits)
        dew_note = f"（被采露珠 {stolen} 滴）" if stolen > 0 else ""
        self.add_log("giant_harvest", f"收获了【{fname}】{crop.ico}{crop.name}（基础估值 {base_val:,}💰）", now=t_now)
        achs = self.check_achievements(t_now)
        return True, f"✨ 收获【{fname}】{crop.ico}{crop.name}{dew_note}！(基础估值 {base_val:,} 💰)", {
            "crop": crop_id, "outcome": outcome, "form": form, "traits": list(item_traits),
            "size": item["size"], "fname": fname, "item": item, "stolen": stolen,
            "xp": xp_gain, "level_ups": ups, "mystery": is_ms,
            "mastery_up": (not is_ms) and (self.mastery_level(crop_id) > mlv_before), "new_achs": achs, **cx,
        }

    def harvest_all(self, *, now: float | None = None) -> list[dict]:
        t_now = time.time() if now is None else float(now)
        results: list[dict] = []
        for i in self.unlocked_plot_indices():
            pl = self.plots[i]
            if not pl.empty and pl.is_mature(t_now):
                ok, msg, info = self.harvest(i, now=t_now)
                if ok:
                    info["plot"] = i
                    info["msg"] = msg
                    results.append(info)
        return results

    def uproot(self, plot_idx: int, *, now: float | None = None) -> tuple[bool, str]:
        t_now = time.time() if now is None else float(now)
        if not self.is_plot_unlocked(plot_idx):
            return False, "无效地块"
        pl = self.plots[plot_idx]
        if pl.empty:
            return False, "地块本来就是空的"
        if pl.is_mature(t_now) and pl.outcome == "dead":
            ok, msg, _ = self.harvest(plot_idx, now=t_now)
            return ok, msg
        with self._op_lock:
            if pl.is_mystery_hidden(t_now):
                cname = "🎁 神秘植株"
            else:
                cname = CFG.CROP_BY_ID[pl.crop_id].name if pl.crop_id else "作物"
            pl.clear_crop()
        return True, f"🧹 已铲除 {cname}"

    # ---------------------------------------------------------------- 价格与出售
    def price_multiplier(self, crop_id: str, day: str | None = None) -> float:
        base_cid = CFG.base_crop_id(crop_id)
        fc = CFG.daily_forecast(day)
        mkt = fc["market"].get(base_cid, 1.0)
        return mkt * (1.0 + self.mastery_level(base_cid) * CFG.MASTERY_PRICE_BONUS_PER_LV)

    def sell_normal(self, crop_id: str, qty: int | None = None, *, day: str | None = None, now: float | None = None) -> int:
        have = self.normal_inv.get(crop_id, 0)
        if have <= 0:
            return 0
        cnt = have if qty is None else max(0, min(have, int(qty)))
        if cnt <= 0:
            return 0
        base_cid = CFG.base_crop_id(crop_id)
        crop = CFG.CROP_BY_ID[base_cid]
        gold = int(round(crop.unit_price * cnt * self.price_multiplier(base_cid, day)))
        left = have - cnt
        if left > 0:
            self.normal_inv[crop_id] = left
        else:
            self.normal_inv.pop(crop_id, None)
        self.gold += gold
        self.total_gold_earned += gold
        self._roll_day_and_week(now)
        self.season["gold"] += gold
        return gold

    def sell_special(self, uid: str, *, day: str | None = None, now: float | None = None) -> int:
        for i, it in enumerate(self.special_inv):
            if it["uid"] == uid:
                self.special_inv.pop(i)
                # 4.5.4：神秘特殊收成同样按原作物正常价格算法与当日行情出售
                gold = int(round(it["base_value"] * self.price_multiplier(it["crop"], day)))
                self.gold += gold
                self.total_gold_earned += gold
                self._roll_day_and_week(now)
                self.season["gold"] += gold
                return gold
        return 0

    def sell_all(self, *, day: str | None = None, include_special: bool = True) -> dict:
        normal_gold = special_gold = normal_cnt = special_cnt = 0
        for cid in list(self.normal_inv.keys()):
            q = self.normal_inv[cid]
            normal_cnt += q
            normal_gold += self.sell_normal(cid, q, day=day)
        if include_special:
            for it in list(self.special_inv):
                special_cnt += 1
                special_gold += self.sell_special(it["uid"], day=day)
        return {
            "total_gold": normal_gold + special_gold,
            "normal_gold": normal_gold, "special_gold": special_gold,
            "normal_cnt": normal_cnt, "special_cnt": special_cnt,
        }

    # ---------------------------------------------------------------- 长期消耗（装饰 / 商店 / 星辉礼盒）
    def _sync_legacy_decor_eq(self) -> None:
        self.decor_equipped = CFG.legacy_decor_eq(self.decor_active)

    def is_decor_active(self, decor_id: str) -> bool:
        return decor_id in self.decor_active

    def buy_decor(self, decor_id: str, *, now: float | None = None) -> tuple[bool, str]:
        spec = CFG.FARM_DECOR_BY_ID.get(decor_id)
        if spec is None:
            return False, "未知装饰"
        if decor_id in self.decor_owned:
            return False, "已经拥有该装饰"
        req_lv = int(spec.get("unlock_lv", 1) or 1)
        if self.level < req_lv:
            return False, f"「{spec['name']}」需农场 Lv.{req_lv} 解锁"
        if self.gold < spec["price"]:
            return False, f"金币不足（需 {spec['price']:,} 💰）"
        self.gold -= spec["price"]
        self.total_gold_spent += spec["price"]
        self.decor_owned.add(decor_id)
        self.decor_active.add(decor_id)
        self._sync_legacy_decor_eq()
        self.check_achievements(now)
        return True, f"🎉 已购买并摆出「{spec['name']}」!"

    def toggle_decor(self, decor_id: str) -> tuple[bool, str]:
        spec = CFG.FARM_DECOR_BY_ID.get(decor_id)
        if spec is None or decor_id not in self.decor_owned:
            return False, "尚未拥有该装饰"
        if decor_id in self.decor_active:
            self.decor_active.discard(decor_id)
            self._sync_legacy_decor_eq()
            return True, f"已收起「{spec['name']}」"
        self.decor_active.add(decor_id)
        self._sync_legacy_decor_eq()
        self.reconcile_decor_layout("摆出装饰")
        return True, f"✨ 已在田园摆出「{spec['name']}」"

    def set_decor_layout(self, pos_map: dict) -> tuple[bool, str]:
        """4.6.3：保存玩家装修提交的自定义摆放方案（全量校验合法且零碰撞后落盘）。"""
        is_exp = self.is_island_expanded()
        dim = 5 if is_exp else 4
        tier = CFG.estate_tier_of(self.level)
        with self._op_lock:
            ok, reason, cleaned = CFG.validate_decor_layout(
                pos_map, owned=self.decor_owned, active=self.decor_active,
                tier=tier, expanded=is_exp, dim=dim,
            )
            if not ok:
                return False, f"⚠️ 无法保存布局：{reason}"
            self.decor_pos = cleaned
        return True, ("✨ 已恢复默认布局" if not cleaned else "✨ 已保存自定义庄园布局！")

    def reconcile_decor_layout(self, reason: str = "") -> list[str]:
        """换档、扩建或新摆出装饰导致自定义位冲突时，自动将冲突件挪到最近合法空位并记一次性提示。"""
        if not self.decor_pos:
            return []
        is_exp = self.is_island_expanded()
        dim = 5 if is_exp else 4
        tier = CFG.estate_tier_of(self.level)
        new_map, moved = CFG.resolve_layout_conflicts(
            self.decor_pos, active=self.decor_active, tier=tier, expanded=is_exp, dim=dim,
        )
        if moved:
            self.decor_pos = new_map
            names = "、".join(CFG.FARM_DECOR_BY_ID.get(x, {}).get("name", x) for x in moved[:3])
            more = f"等 {len(moved)} 件" if len(moved) > 3 else ""
            prefix = f"{reason}后，" if reason else ""
            self._layout_adjust_notice = f"🛠️ {prefix}「{names}」{more}已自动挪到附近空位避免重叠"
        return moved

    def pop_layout_adjust_notice(self) -> str:
        msg = self._layout_adjust_notice
        self._layout_adjust_notice = ""
        return msg

    def prestige_box_cost(self) -> int:
        return min(80_000, int(round(18_000 * (1.15 ** min(self.prestige_level, 12)))))

    def buy_prestige_box(self, *, now: float | None = None) -> tuple[bool, str, int]:
        cost = self.prestige_box_cost()
        if self.gold < cost:
            return False, f"金币不足（需 {cost:,} 💰）", cost
        self.gold -= cost
        self.total_gold_spent += cost
        self.prestige_level += 1
        self.check_achievements(now)
        return True, f"🌟 星辉荣誉升至 +{self.prestige_level}！", cost

    def shop_remaining(self, item_id: str, *, now: float | None = None) -> int | None:
        spec = CFG.PET_SHOP_BY_ID.get(item_id)
        if spec is None:
            return 0
        kind, cap = spec["limit"]
        if kind == "none" or cap <= 0:
            return None
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        wk = CFG.iso_week_key(day)
        rec = self.shop_limits.get(item_id)
        if not isinstance(rec, dict):
            return cap
        period = "once" if kind == "once" else (day if kind == "day" else wk)
        used = int(rec.get("n", 0) or 0) if rec.get("p") == period else 0
        return max(0, cap - used)

    def buy_shop_item(self, item_id: str, *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        spec = CFG.PET_SHOP_BY_ID.get(item_id)
        if spec is None:
            return False, "未知商品", {}
        if spec["kind"] == "prestige":
            ok, msg, cost = self.buy_prestige_box(now=t_now)
            return ok, msg, {"kind": "prestige", "cost": cost, "prestige": self.prestige_level} if ok else {}

        rem = self.shop_remaining(item_id, now=t_now)
        if rem is not None and rem <= 0:
            lim_kind = spec["limit"][0]
            hint = {"day": "今日", "week": "本周", "once": "仅限一次，已拥有"}.get(lim_kind, "本周期")
            return False, f"「{spec['name']}」{hint}已达限购上限", {}

        price = int(spec["price"])
        if self.gold < price:
            return False, f"金币不足（需 {price:,} 💰，当前 {self.gold:,} 💰）", {}

        self.gold -= price
        self.total_gold_spent += price

        lim_kind, _cap = spec["limit"]
        if lim_kind != "none":
            day = _day_from_ts(t_now)
            period = "once" if lim_kind == "once" else (day if lim_kind == "day" else CFG.iso_week_key(day))
            rec = self.shop_limits.get(item_id)
            used = int(rec.get("n", 0) or 0) if isinstance(rec, dict) and rec.get("p") == period else 0
            self.shop_limits[item_id] = {"p": period, "n": used + 1}

        effect = {"kind": spec["kind"], "item_id": item_id, "name": spec["name"], "cost": price}
        if "acc_id" in spec:
            effect["acc_id"] = spec["acc_id"]
        self.add_log("shop", f"在农场商店购买了 {spec['ico']}{spec['name']}（-{price:,}💰）", now=t_now)
        self.check_achievements(t_now)
        return True, f"🎉 成功购买 {spec['ico']}{spec['name']}！", effect

    # ---------------------------------------------------------------- 社交权威裁决：偷菜 & 好友帮浇
    def _roll_day_and_week(self, now: float | None = None) -> tuple[bool, str]:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        wk = CFG.iso_week_key(day)
        if self.daily_steal_xp_day != day:
            self.daily_steal_xp_day = day
            self.daily_steal_xp = 0
        if self.daily_steal_total_day != day:
            self.daily_steal_total_day = day
            self.daily_steal_total = 0
        if self.daily_water_xp_day != day:
            self.daily_water_xp_day = day
            self.daily_water_xp = 0
        if self.daily_thief_day != day:
            self.daily_thief_day = day
            self.daily_thief_counts = {}
        rolled_week = False
        prev_wk = self.season_week
        if self.season_week != wk:
            rolled_week = True
            self.season_week = wk
            self.season = {"gold": 0, "giant": 0, "steal": 0, "guard": 0, "water": 0}
        if self.coop_week != wk:
            self.coop_week = wk
            self.coop_contribs = {}
        return rolled_week, prev_wk

    def add_log(self, kind: str, text: str, *, peer_id: str = "", nick: str = "", now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        entry = {
            "ts": round(t_now, 1), "k": str(kind)[:24], "t": str(text)[:120],
            "pid": str(peer_id)[:64], "nick": str(nick)[:20],
        }
        self.activity_log.append(entry)
        if len(self.activity_log) > 80:
            self.activity_log = self.activity_log[-80:]
        return entry
