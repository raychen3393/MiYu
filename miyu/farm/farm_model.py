"""
「🌱 萌宠小农场 2.0」纯逻辑状态机与存档模型（严格零 Qt 依赖）。
  · 成长进度模型（0~100%）：土地/天象/熟练度折算有效时长，浇水/帮浇/化肥折算进度推进，总上限 ≥ 40% 基础时长
  · 独立存档 RNG（rng_seed + rng_step 经 SHA-256 派生），不触碰全局 random
  · 动态保护期 + 离线成熟上线顺延保护
  · 收获 / 偷菜 / 好友帮浇共用同一串行锁，按节点 ID 原子记录
"""
from __future__ import annotations

import datetime as _dt
import os
import random
import threading
import time
import uuid

from ..arcade_common.determinism import seed_u64
from . import farm_config as CFG


def mastery_level_of(count: int) -> int:
    cnt = max(0, int(count))
    lv = 0
    for i, need in enumerate(CFG.MASTERY_THRESHOLDS):
        if cnt >= need:
            lv = i
    return min(CFG.MASTERY_MAX_LEVEL, lv)


def _day_from_ts(ts: float) -> str:
    return _dt.date.fromtimestamp(ts).isoformat()


class FarmPlot:
    """单块农田状态（成长进度模型 + 加速状态 + 偷菜/帮浇原子记录）。"""
    __slots__ = (
        "idx", "soil", "last_soil", "crop_id", "planted_at", "base_duration_s", "duration_s",
        "bonus_prog", "time_penalty_s", "outcome", "mutation", "mutation2", "giant_body",
        "watered_stages", "watered_by", "fertilized",
        "stolen_qty", "stolen_by", "protect_start_at",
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

    @property
    def empty(self) -> bool:
        return not self.crop_id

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
        return pl


class FarmModel:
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

        self.normal_inv: dict[str, int] = {}
        self.special_inv: list[dict] = []
        self.gallery: list[dict] = []        # 4.4 个人展览馆：最多 24 件展品
        self.mastery_counts: dict[str, int] = {}
        self.codex: dict[str, set[str]] = {}
        self.codex_completed: set[str] = set()

        self.stats: dict[str, int] = {
            "planted": 0, "harvested": 0, "dead": 0, "giants": 0, "mutations": 0,
            "stolen_from_me": 0, "steal_ok": 0, "caught_thieves": 0,
            "water_self": 0, "water_help_ok": 0, "watered_by_friends": 0,
            "fert_normal": 0, "fert_super": 0,
            "orders_done": 0, "pending_tickets": 0,
        }
        self.decor_owned: set[str] = set()
        self.decor_equipped: dict[str, str] = {}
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
        self.gold = max(0, int(d.get("gold", CFG.START_GOLD) or 0))
        self.total_gold_earned = max(0, int(d.get("earned", 0) or 0))
        self.total_gold_spent = max(0, int(d.get("spent", 0) or 0))

        raw_plots = d.get("plots")
        if isinstance(raw_plots, list):
            by_idx = {int(p.get("i", idx)): p for idx, p in enumerate(raw_plots) if isinstance(p, dict)}
            self.plots = [FarmPlot.from_dict(i, by_idx.get(i)) for i in range(CFG.MAX_PLOTS)]

        raw_ni = d.get("normal_inv")
        if isinstance(raw_ni, dict):
            self.normal_inv = {k: max(0, int(v)) for k, v in raw_ni.items() if k in CFG.CROP_BY_ID and int(v) > 0}

        raw_si = d.get("special_inv")
        if isinstance(raw_si, list):
            self.special_inv = []
            for it in raw_si[:300]:
                if not (isinstance(it, dict) and it.get("crop") in CFG.CROP_BY_ID):
                    continue
                if it.get("form") not in ("giant",) + CFG.MUTATION_FORMS and not CFG.clean_traits(it.get("traits")):
                    continue
                giant, traits = CFG.item_variant(it)
                self.special_inv.append({
                    "uid": str(it.get("uid") or uuid.uuid4().hex[:10])[:20],
                    "crop": it["crop"],
                    "form": traits[0] if traits else "giant",
                    "size": "giant" if giant else "normal",
                    "traits": traits,
                    "base_value": max(1, int(it.get("base_value", 1))),
                    "ts": float(it.get("ts", now) or now),
                })

        raw_gal = d.get("gallery")
        if isinstance(raw_gal, list):
            self.gallery = []
            for it in raw_gal[:CFG.GALLERY_SLOTS]:
                ex = self._clean_exhibit(it, now)
                if ex is not None:
                    self.gallery.append(ex)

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

        raw_st = d.get("stats")
        if isinstance(raw_st, dict):
            for k in self.stats:
                if k in raw_st:
                    self.stats[k] = max(0, int(raw_st[k] or 0))

        self.decor_owned = {str(x) for x in (d.get("decor_owned") or []) if isinstance(x, str)}
        if isinstance(d.get("decor_eq"), dict):
            self.decor_equipped = {str(k): str(v) for k, v in d["decor_eq"].items() if isinstance(k, str) and isinstance(v, str)}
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
            "normal_inv": dict(self.normal_inv),
            "special_inv": list(self.special_inv),
            "gallery": list(self.gallery),
            "mastery": dict(self.mastery_counts),
            "codex": {k: sorted(v) for k, v in self.codex.items()},
            "codex_done": sorted(self.codex_completed),
            "stats": dict(self.stats),
            "decor_owned": sorted(self.decor_owned),
            "decor_eq": dict(self.decor_equipped),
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

    # ---------------------------------------------------------------- 查询与播种前时长计算
    def unlocked_plots(self) -> int:
        return CFG.plots_for_level(self.level)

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
        if self.normal_inv or self.special_inv:
            return False
        for i in range(self.unlocked_plots()):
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
        if not (0 <= plot_idx < self.unlocked_plots()):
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
        if self.gold < total_cost:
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

    def water_plot(self, plot_idx: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        """免费浇水：当前成长阶段（0/1/2）限 1 次，缩短剩余时间 10%（受 40% 总下限约束）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if not (0 <= plot_idx < self.unlocked_plots()):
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
        for i in range(self.unlocked_plots()):
            ok, msg, info = self.water_plot(i, now=t_now)
            if ok:
                info["msg"] = msg
                out.append(info)
        return out

    def fertilize_plot(self, plot_idx: int, kind: str = "normal", *, now: float | None = None) -> tuple[bool, str, dict]:
        """使用化肥（normal -25% / super -50%），每茬限 1 次。"""
        t_now = time.time() if now is None else float(now)
        if kind not in ("normal", "super"):
            return False, "未知化肥类型", {}
        if kind == "super" and self.level < CFG.FERT_SUPER_UNLOCK_LV:
            return False, f"高级化肥需要农场 Lv.{CFG.FERT_SUPER_UNLOCK_LV} 解锁", {}
        with self._op_lock:
            if not (0 <= plot_idx < self.unlocked_plots()):
                return False, "无效地块", {}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return False, "空地无法施肥", {}
            if pl.is_mature(t_now):
                return False, "作物已成熟，无需施肥", {}
            if pl.fertilized:
                return False, "这一茬已经施过化肥啦（每茬限 1 次）", {}
            cost = CFG.fertilizer_cost(pl.crop_id, kind)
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
        for i in range(self.unlocked_plots()):
            pl = self.plots[i]
            if pl.empty or not pl.crop_id or pl.fertilized or pl.is_mature(t_now):
                continue
            items.append({"plot": i, "cost": CFG.fertilizer_cost(pl.crop_id, kind), "rem_s": pl.remaining_secs(t_now)})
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
        return ups

    def _record_codex(self, crop_id: str, form: str) -> dict:
        forms = self.codex.setdefault(crop_id, set())
        first_new = form not in forms
        forms.add(form)
        bonus_gold = 0
        bonus_tickets = 0
        completed_now = False
        if first_new:
            if form == "giant":
                bonus_gold += CFG.CODEX_FIRST_GIANT_GOLD
            elif form in CFG.MUTATION_FORMS:
                bonus_gold += CFG.CODEX_FIRST_MUTATION_GOLD
        if crop_id not in self.codex_completed and all(f in forms for f in CFG.CODEX_REQUIRED_FORMS):
            self.codex_completed.add(crop_id)
            bonus_gold += CFG.CODEX_COMPLETE_CROP_GOLD
            bonus_tickets += CFG.CODEX_COMPLETE_CROP_TICKETS
            completed_now = True
        if bonus_gold > 0:
            self.gold += bonus_gold
            self.total_gold_earned += bonus_gold
            self.season["gold"] += bonus_gold
        if bonus_tickets > 0:
            self.stats["pending_tickets"] += bonus_tickets
        return {"new_codex": first_new, "codex_gold": bonus_gold,
                "codex_tickets": bonus_tickets, "codex_completed": completed_now}

    def harvest(self, plot_idx: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        """收获成熟作物或铲除枯死作物（与偷菜/帮浇共用同一串行锁）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        with self._op_lock:
            if not (0 <= plot_idx < self.unlocked_plots()):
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
            pl.clear_crop()

        if outcome == "dead":
            self.stats["dead"] += 1
            comfort_xp = max(2, int(round(crop.xp * 0.20)))
            ups = self._add_xp(comfort_xp)
            achs = self.check_achievements(t_now)
            return True, f"🥀 铲除枯死的 {crop.name}，获得安慰经验 +{comfort_xp}", {
                "crop": crop_id, "outcome": "dead", "xp": comfort_xp, "level_ups": ups, "new_achs": achs,
            }

        self.stats["harvested"] += 1
        mlv_before = self.mastery_level(crop_id)
        if outcome == "normal":
            qty = max(CFG.NORMAL_HARVEST_QTY - CFG.MAX_STOLEN_PER_PLOT, CFG.NORMAL_HARVEST_QTY - stolen)
            self.normal_inv[crop_id] = self.normal_inv.get(crop_id, 0) + qty
            self.mastery_counts[crop_id] = self.mastery_counts.get(crop_id, 0) + 1
            xp_gain = crop.xp
            cx = self._record_codex(crop_id, "normal")
            ups = self._add_xp(xp_gain)
            achs = self.check_achievements(t_now)
            stolen_note = f"（被偷 {stolen} 份）" if stolen > 0 else ""
            return True, f"收获 {crop.ico}{crop.name} ×{qty}{stolen_note} (+{xp_gain} XP)", {
                "crop": crop_id, "outcome": "normal", "form": "normal", "qty": qty, "stolen": stolen,
                "xp": xp_gain, "level_ups": ups,
                "mastery_up": self.mastery_level(crop_id) > mlv_before, "new_achs": achs, **cx,
            }

        # 巨型 / 稀有变异（扣除被采走的巨型露珠对应价值，保底 ≥ 97%）
        base_normal_total = crop.unit_price * CFG.NORMAL_HARVEST_QTY
        dew_deduct = stolen * crop.unit_price
        if outcome == "giant":
            self.stats["giants"] += 1
            self.season["giant"] += 1
            form = "giant"
            base_val = max(crop.unit_price, base_normal_total * CFG.GIANT_VALUE_MULT - dew_deduct)
            xp_gain = int(round(crop.xp * 2.0))
        else:
            self.stats["giants"] += 1
            self.stats["mutations"] += 1
            self.season["giant"] += 1
            if not traits:
                traits = [mut if mut in CFG.MUTATION_FORMS else CFG.MUTATION_FORMS[0]]
            form = traits[0]
            mult = CFG.special_value_mult(giant_body, traits)
            base_val = max(crop.unit_price, base_normal_total * CFG.GIANT_VALUE_MULT * mult - dew_deduct)
            xp_gain = int(round(crop.xp * (3.0 + 0.5 * (mult - 3))))

        is_giant_body = outcome == "giant" or giant_body
        item_traits = traits if outcome != "giant" else []
        item = {"uid": uuid.uuid4().hex[:10], "crop": crop_id, "form": form,
                "size": "giant" if is_giant_body else "normal", "traits": list(item_traits),
                "base_value": base_val, "ts": t_now}
        self.special_inv.append(item)
        self.mastery_counts[crop_id] = self.mastery_counts.get(crop_id, 0) + 3
        cx = self._record_codex(crop_id, form)
        for extra in ((["giant"] if (is_giant_body and form != "giant") else []) + item_traits[1:]):
            more = self._record_codex(crop_id, extra)
            cx["codex_gold"] += more["codex_gold"]
            cx["codex_tickets"] += more["codex_tickets"]
            cx["new_codex"] = cx["new_codex"] or more["new_codex"]
            cx["codex_completed"] = cx["codex_completed"] or more["codex_completed"]
        ups = self._add_xp(xp_gain)
        fname = CFG.FORM_NAMES[form] if not item_traits else CFG.variant_name(is_giant_body, item_traits)
        dew_note = f"（被采露珠 {stolen} 滴）" if stolen > 0 else ""
        self.add_log("giant_harvest", f"收获了【{fname}】{crop.ico}{crop.name}（基础估值 {base_val:,}💰）", now=t_now)
        achs = self.check_achievements(t_now)
        return True, f"✨ 收获【{fname}】{crop.ico}{crop.name}{dew_note}！(基础估值 {base_val:,} 💰)", {
            "crop": crop_id, "outcome": outcome, "form": form, "traits": list(item_traits),
            "size": item["size"], "fname": fname, "item": item, "stolen": stolen,
            "xp": xp_gain, "level_ups": ups,
            "mastery_up": self.mastery_level(crop_id) > mlv_before, "new_achs": achs, **cx,
        }

    def harvest_all(self, *, now: float | None = None) -> list[dict]:
        t_now = time.time() if now is None else float(now)
        results: list[dict] = []
        for i in range(self.unlocked_plots()):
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
        if not (0 <= plot_idx < self.unlocked_plots()):
            return False, "无效地块"
        pl = self.plots[plot_idx]
        if pl.empty:
            return False, "地块本来就是空的"
        if pl.is_mature(t_now) and pl.outcome == "dead":
            ok, msg, _ = self.harvest(plot_idx, now=t_now)
            return ok, msg
        with self._op_lock:
            cname = CFG.CROP_BY_ID[pl.crop_id].name if pl.crop_id else "作物"
            pl.clear_crop()
        return True, f"🧹 已铲除 {cname}"

    # ---------------------------------------------------------------- 价格与出售
    def price_multiplier(self, crop_id: str, day: str | None = None) -> float:
        fc = CFG.daily_forecast(day)
        mkt = fc["market"].get(crop_id, 1.0)
        return mkt * (1.0 + self.mastery_level(crop_id) * CFG.MASTERY_PRICE_BONUS_PER_LV)

    def sell_normal(self, crop_id: str, qty: int | None = None, *, day: str | None = None, now: float | None = None) -> int:
        have = self.normal_inv.get(crop_id, 0)
        if have <= 0:
            return 0
        cnt = have if qty is None else max(0, min(have, int(qty)))
        if cnt <= 0:
            return 0
        crop = CFG.CROP_BY_ID[crop_id]
        gold = int(round(crop.unit_price * cnt * self.price_multiplier(crop_id, day)))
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
    def buy_decor(self, decor_id: str, *, now: float | None = None) -> tuple[bool, str]:
        spec = next((x for x in CFG.FARM_DECORS if x["id"] == decor_id), None)
        if spec is None:
            return False, "未知装饰"
        if decor_id in self.decor_owned:
            return False, "已经拥有该装饰"
        if self.gold < spec["price"]:
            return False, f"金币不足（需 {spec['price']:,} 💰）"
        self.gold -= spec["price"]
        self.total_gold_spent += spec["price"]
        self.decor_owned.add(decor_id)
        self.decor_equipped[spec["slot"]] = decor_id
        self.check_achievements(now)
        return True, f"🎉 已购买并装扮「{spec['name']}」!"

    def toggle_decor(self, decor_id: str) -> tuple[bool, str]:
        spec = next((x for x in CFG.FARM_DECORS if x["id"] == decor_id), None)
        if spec is None or decor_id not in self.decor_owned:
            return False, "尚未拥有该装饰"
        slot = spec["slot"]
        if self.decor_equipped.get(slot) == decor_id:
            self.decor_equipped.pop(slot, None)
            return True, f"已收起「{spec['name']}」"
        self.decor_equipped[slot] = decor_id
        return True, f"✨ 已在田园摆放「{spec['name']}」"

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

    # ---------------------------------------------------------------- 访客端待回执请求表
    def _purge_pending(self, kind: str, now: float) -> None:
        cutoff = now - CFG.PENDING_REQ_TIMEOUT_S
        tbl = self._pending_reqs[kind]
        for key in list(tbl):
            alive = [ts for ts in tbl[key] if ts >= cutoff]
            if alive:
                tbl[key] = alive
            else:
                del tbl[key]

    def pending_count(self, kind: str, *, now: float | None = None) -> int:
        """还在等主人回执的请求数（超时的不算）。"""
        t_now = time.time() if now is None else float(now)
        with self._pending_lock:
            self._purge_pending(kind, t_now)
            return sum(len(v) for v in self._pending_reqs[kind].values())

    def reserve_request(self, kind: str, host_id: str, plot_idx: int,
                        *, now: float | None = None) -> tuple[bool, str]:
        """发出偷菜 / 帮浇请求前先登记。偷菜在登记时就占用每日总次数名额，连点也不会超过上限。"""
        t_now = time.time() if now is None else float(now)
        if kind == "steal":
            ok, msg = self.can_attempt_steal(now=t_now)
            if not ok:
                return False, msg
        key = (str(host_id)[:64], int(plot_idx))
        with self._pending_lock:
            self._purge_pending(kind, t_now)
            if kind == "steal":
                outstanding = sum(len(v) for v in self._pending_reqs[kind].values())
                if outstanding >= CFG.PENDING_MAX_OUTSTANDING:
                    return False, "手太快啦，等主人回应几个再继续顺菜吧"
            self._pending_reqs[kind].setdefault(key, []).append(t_now)
        return True, "ok"

    def release_request(self, kind: str, host_id: str, plot_idx: int) -> None:
        """请求没能发出去时退回登记（和名额）。"""
        key = (str(host_id)[:64], int(plot_idx))
        with self._pending_lock:
            lst = self._pending_reqs[kind].get(key)
            if lst:
                lst.pop()
                if not lst:
                    del self._pending_reqs[kind][key]

    def _consume_pending(self, kind: str, host_id: str, resp: dict, now: float) -> bool:
        """回执必须对上一条自己发出过、还没超时的请求，否则一律忽略。"""
        hid = str(host_id)[:64]
        plot = resp.get("plot")
        with self._pending_lock:
            self._purge_pending(kind, now)
            tbl = self._pending_reqs[kind]
            key: tuple[str, int] | None = None
            if isinstance(plot, int) and not isinstance(plot, bool):
                if (hid, plot) in tbl:
                    key = (hid, plot)
            elif plot is None:
                # 兼容不带地块号的旧回执：取这位主人最早的一条待回执请求
                cands = [k for k in tbl if k[0] == hid]
                if cands:
                    key = min(cands, key=lambda k: tbl[k][0])
            if key is None:
                return False
            tbl[key].pop(0)
            if not tbl[key]:
                del tbl[key]
            return True

    def remaining_daily_steal_total(self, *, now: float | None = None) -> int:
        """偷菜者本机今日剩余偷菜总次数（每日 0 点重置，上限 40 次；已发出未回执的请求也占名额）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if CFG.MAX_STEAL_DAILY_TOTAL <= 0:      # 4.4 起不限次数
            return CFG.STEAL_UNLIMITED_REMAINING
        used = self.daily_steal_total + self.pending_count("steal", now=t_now)
        return max(0, CFG.MAX_STEAL_DAILY_TOTAL - used)

    def can_attempt_steal(self, *, now: float | None = None) -> tuple[bool, str]:
        """偷菜前本机检查每日总次数上限。"""
        rem = self.remaining_daily_steal_total(now=now)
        if rem <= 0:
            return False, f"今日已偷满 {CFG.MAX_STEAL_DAILY_TOTAL} 次啦，明天再来顺菜吧！"
        if CFG.MAX_STEAL_DAILY_TOTAL <= 0:
            return True, "偷菜不限次数"
        return True, f"今日还可偷 {rem} 次"

    def stealable_count(self, viewer_id: str = "", *, now: float | None = None) -> int:
        t_now = time.time() if now is None else float(now)
        cnt = 0
        for i in range(self.unlocked_plots()):
            pl = self.plots[i]
            if pl.empty or not pl.is_mature(t_now) or pl.outcome == "dead":
                continue
            if pl.protect_remaining(t_now) > 0.0:
                continue
            if pl.stolen_qty >= CFG.MAX_STOLEN_PER_PLOT:
                continue
            if viewer_id and pl.stolen_by.count(viewer_id) >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF:
                continue
            cnt += 1
        return cnt

    def waterable_count(self, viewer_id: str = "", *, now: float | None = None) -> int:
        """当前有多少块成长中且还能被 viewer_id 帮浇水的地块。"""
        t_now = time.time() if now is None else float(now)
        cnt = 0
        for i in range(self.unlocked_plots()):
            pl = self.plots[i]
            if pl.empty or pl.is_mature(t_now):
                continue
            if len(pl.watered_by) >= CFG.MAX_FRIEND_WATER_PER_PLOT:
                continue
            if viewer_id and viewer_id in pl.watered_by:
                continue
            cnt += 1
        return cnt

    def public_snapshot(self, viewer_id: str, host_nick: str, pet_info: dict | None = None,
                        *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        unlocked = self.unlocked_plots()
        plots_pub: list[dict] = []
        stealable = 0
        waterable = 0
        with self._op_lock:
            for i in range(unlocked):
                pl = self.plots[i]
                if pl.empty:
                    plots_pub.append({"i": i, "s": pl.soil, "st": "empty"})
                    continue
                mature = pl.is_mature(t_now)
                st = pl.stage(t_now)
                prot_rem = pl.protect_remaining(t_now) if mature else 0.0
                left = max(0, CFG.MAX_STOLEN_PER_PLOT - pl.stolen_qty)
                mine_cnt = pl.stolen_by.count(viewer_id) if viewer_id else 0
                mine_stole = bool(viewer_id and mine_cnt >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF)
                can_steal = bool(mature and pl.outcome != "dead" and prot_rem <= 0.0 and left > 0 and not mine_stole)
                mine_watered = bool(viewer_id and viewer_id in pl.watered_by)
                water_left = max(0, CFG.MAX_FRIEND_WATER_PER_PLOT - len(pl.watered_by))
                can_water = bool((not mature) and water_left > 0 and not mine_watered)
                if can_steal:
                    stealable += 1
                if can_water:
                    waterable += 1
                row = {
                    "i": i, "s": pl.soil, "c": pl.crop_id, "st": st,
                    "rem": round(pl.remaining_secs(t_now), 1),
                    "prog": round(pl.progress(t_now), 3),
                    "wb_n": len(pl.watered_by),
                    "w_mine": mine_watered,
                    "can_w": can_water,
                    "ft": pl.fertilized,
                }
                if mature:
                    row["vo"] = pl.outcome
                    if pl.outcome == "mutation":
                        row["vm"] = pl.mutation
                        if pl.mutation2:
                            row["vm2"] = pl.mutation2
                        if pl.giant_body:
                            row["vg"] = True
                    row["prot"] = round(prot_rem, 1)
                    row["left"] = left
                    row["sq"] = pl.stolen_qty
                    row["max_sq"] = CFG.MAX_STOLEN_PER_PLOT
                    row["my_sq"] = mine_cnt
                    row["mine"] = mine_stole
                    row["can"] = can_steal
                plots_pub.append(row)
        pinfo = pet_info or {}
        return {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "nick": str(host_nick)[:20],
            "level": self.level,
            "unlocked": unlocked,
            "decor_eq": dict(self.decor_equipped),
            "prestige": self.prestige_level,
            "title": self.active_season_title(t_now),
            "pet": {
                "species": str(pinfo.get("species") or "cat")[:16],
                "name": str(pinfo.get("name") or "萌宠")[:10],
                "level": max(1, min(100, int(pinfo.get("level", 1) or 1))),
                "wear": [str(x)[:20] for x in (pinfo.get("wear") or []) if isinstance(x, str)][:8],
            },
            "stealable": stealable,
            "waterable": waterable,
            "ts": round(t_now, 2),
            "plots": plots_pub,
            "gal": [self._exhibit_pub(e) for e in self.gallery[:CFG.GALLERY_SLOTS]],
        }

    # ---------------------------------------------------------------- 4.4 个人展览馆
    def _clean_exhibit(self, it, now: float) -> dict | None:
        if not isinstance(it, dict) or it.get("crop") not in CFG.CROP_BY_ID:
            return None
        traits = CFG.clean_traits(it.get("traits"))
        size = "giant" if it.get("size") == "giant" else "normal"
        ex = {
            "uid": str(it.get("uid") or uuid.uuid4().hex[:10])[:20],
            "crop": it["crop"], "size": size, "traits": traits,
            "src": "special" if it.get("src") == "special" else "normal",
            "ts": float(it.get("ts", now) or now),
        }
        if ex["src"] == "special":
            ex["base_value"] = max(1, int(it.get("base_value", 1) or 1))
        return ex

    @staticmethod
    def _exhibit_pub(e: dict) -> dict:
        return {"c": e["crop"], "z": "g" if e.get("size") == "giant" else "n", "t": list(e.get("traits") or [])[:2]}

    def gallery_full(self) -> bool:
        return len(self.gallery) >= CFG.GALLERY_SLOTS

    def add_exhibit_normal(self, crop_id: str, *, now: float | None = None) -> tuple[bool, str]:
        """把 1 份普通收成摆进展览馆（从仓库拿出 1 份）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if self.gallery_full():
                return False, f"展览馆已经摆满 {CFG.GALLERY_SLOTS} 个展位啦，先撤下一件吧"
            if crop_id not in CFG.CROP_BY_ID or self.normal_inv.get(crop_id, 0) <= 0:
                return False, "仓库里没有这种收成"
            self.normal_inv[crop_id] -= 1
            if self.normal_inv[crop_id] <= 0:
                del self.normal_inv[crop_id]
            self.gallery.append({"uid": uuid.uuid4().hex[:10], "crop": crop_id, "size": "normal", "traits": [],
                                 "src": "normal", "ts": t_now})
        crop = CFG.CROP_BY_ID[crop_id]
        return True, f"🏛️ {crop.ico}{crop.name} 已摆进展览馆"

    def add_exhibit_special(self, uid: str, *, now: float | None = None) -> tuple[bool, str]:
        """把一件巨型 / 变异收成摆进展览馆（从仓库拿出这一件）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if self.gallery_full():
                return False, f"展览馆已经摆满 {CFG.GALLERY_SLOTS} 个展位啦，先撤下一件吧"
            idx = next((i for i, it in enumerate(self.special_inv) if it.get("uid") == uid), -1)
            if idx < 0:
                return False, "仓库里找不到这件收成"
            it = self.special_inv.pop(idx)
            giant, traits = CFG.item_variant(it)
            self.gallery.append({"uid": it["uid"], "crop": it["crop"], "size": "giant" if giant else "normal",
                                 "traits": traits, "src": "special", "base_value": int(it.get("base_value", 1)),
                                 "ts": t_now})
        crop = CFG.CROP_BY_ID[it["crop"]]
        return True, f"🏛️ 【{CFG.variant_name(giant, traits)}】{crop.ico}{crop.name} 已摆进展览馆"

    def remove_exhibit(self, uid: str, *, now: float | None = None) -> tuple[bool, str]:
        """撤展：展品原样放回仓库（不会丢失，也不会变多）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            idx = next((i for i, e in enumerate(self.gallery) if e.get("uid") == uid), -1)
            if idx < 0:
                return False, "没有这件展品"
            e = self.gallery.pop(idx)
            crop = CFG.CROP_BY_ID[e["crop"]]
            if e.get("src") == "special":
                traits = list(e.get("traits") or [])
                self.special_inv.append({
                    "uid": e["uid"], "crop": e["crop"], "form": traits[0] if traits else "giant",
                    "size": e.get("size", "giant"), "traits": traits,
                    "base_value": max(1, int(e.get("base_value", 1) or 1)), "ts": t_now,
                })
            else:
                self.normal_inv[e["crop"]] = self.normal_inv.get(e["crop"], 0) + 1
        return True, f"已把 {crop.ico}{crop.name} 放回仓库"

    def handle_steal_request(self, thief_id: str, thief_nick: str, plot_idx: int,
                             *, guard_pet: dict | None = None, now: float | None = None) -> dict:
        """农场主本机权威：串行、原子地裁决一次偷菜/采露珠请求（按节点 ID 记录，改昵称不能重复偷）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        tid = str(thief_id)[:64]
        tnick = str(thief_nick or "好友")[:20]
        pinfo = guard_pet or {}
        guard_lv = max(1, min(100, int(pinfo.get("level", 1) or 1)))
        guard_sp = str(pinfo.get("species") or "cat")[:16]
        guard_name = str(pinfo.get("name") or "守护宠")[:10]

        with self._op_lock:
            if not (0 <= plot_idx < self.unlocked_plots()):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "invalid_plot", "plot": plot_idx,
                        "msg": "这块地还没有开垦哦"}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "empty", "plot": plot_idx,
                        "msg": "来晚一步，主人已经收获啦！"}
            if not pl.is_mature(t_now):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "not_mature", "plot": plot_idx,
                        "msg": "作物还没熟，可以先帮好友浇浇水哦"}
            if pl.outcome == "dead":
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "dead", "plot": plot_idx,
                        "msg": "这株作物已经枯死了"}
            prot_left = pl.protect_remaining(t_now)
            if prot_left > 0:
                mm, ss = int(prot_left // 60), int(prot_left % 60)
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "protected", "plot": plot_idx,
                        "prot_left": round(prot_left, 1), "msg": f"🛡️ 保护期内（剩余 {mm}分{ss:02d}秒）"}
            if pl.stolen_qty >= CFG.MAX_STOLEN_PER_PLOT:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "plot_limit", "plot": plot_idx,
                        "msg": "🚫 已被偷光（主人保留 50% 保底）"}
            if pl.stolen_by.count(tid) >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "already_stolen", "plot": plot_idx,
                        "msg": f"这块地你已经顺手牵羊满 {CFG.MAX_STEAL_PER_PLOT_PER_THIEF} 次啦"}
            if CFG.MAX_STEAL_PER_HOST_DAILY > 0 and self.daily_thief_counts.get(tid, 0) >= CFG.MAX_STEAL_PER_HOST_DAILY:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "daily_limit", "plot": plot_idx,
                        "msg": f"今天来这位主人家已经偷满 {CFG.MAX_STEAL_PER_HOST_DAILY} 次啦，明天再来！"}

            crop_id = pl.crop_id
            crop = CFG.CROP_BY_ID[crop_id]
            if self._next_rand() < CFG.guard_catch_prob(guard_lv):
                fine = CFG.guard_fine_amount(crop_id)
                self.daily_thief_counts[tid] = self.daily_thief_counts.get(tid, 0) + 1
                self.stats["caught_thieves"] += 1
                self.season["guard"] += 1
                self.gold += fine
                self.total_gold_earned += fine
                self.season["gold"] += fine
                self.add_log("caught_thief",
                             f"🐾 {guard_name} 抓住了来偷 {crop.ico}{crop.name} 的 {tnick}，赔偿 +{fine}💰",
                             peer_id=tid, nick=tnick, now=t_now)
                self.check_achievements(t_now)
                return {
                    "pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "caught": True, "code": "caught",
                    "plot": plot_idx, "crop": crop_id, "fine": fine,
                    "guard_sp": guard_sp, "guard_name": guard_name, "guard_lv": guard_lv,
                    "msg": f"🐾 糟糕！被主人的守护宠「{guard_name}」(Lv.{guard_lv}) 抓了个现行，赔了 {fine} 金币！",
                }

            pl.stolen_qty += 1
            pl.stolen_by.append(tid)
            self.daily_thief_counts[tid] = self.daily_thief_counts.get(tid, 0) + 1
            self.stats["stolen_from_me"] += 1
            is_giant = pl.outcome in ("giant", "mutation")
            steal_kind = "dew" if is_giant else "crop"
            val = crop.unit_price
            if is_giant:
                log_txt = f"💧 {tnick} 从你的巨型 {crop.ico}{crop.name} 采走了 1 滴巨型露珠"
                ok_msg = f"💧 采集了 1 滴 {crop.ico}{crop.name}「巨型露珠」（价值 {val} 💰）！"
            else:
                log_txt = f"🥕 {tnick} 从你的农场偷走了 1 份 {crop.ico}{crop.name}"
                ok_msg = f"🕵️ 成功顺走 1 份 {crop.ico}{crop.name}！"
            self.add_log("stolen_dew" if is_giant else "stolen_crop", log_txt, peer_id=tid, nick=tnick, now=t_now)
            return {
                "pv": CFG.P2P_PROTOCOL_VERSION, "ok": True, "caught": False, "code": "ok",
                "plot": plot_idx, "crop": crop_id, "kind": steal_kind, "qty": 1, "value": val,
                "left": max(0, CFG.MAX_STOLEN_PER_PLOT - pl.stolen_qty),
                "msg": ok_msg,
            }

    def handle_water_request(self, helper_id: str, helper_nick: str, plot_idx: int,
                             *, now: float | None = None) -> dict:
        """农场主本机权威：串行、原子地裁决好友帮浇请求（每茬最多 2 次，同节点 ID 限 1 次，剩余时间 -5%）。"""
        t_now = time.time() if now is None else float(now)
        hid = str(helper_id)[:64]
        hnick = str(helper_nick or "好友")[:20]

        with self._op_lock:
            if not (0 <= plot_idx < self.unlocked_plots()):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "invalid_plot", "plot": plot_idx,
                        "msg": "这块地还没有开垦哦"}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "empty", "plot": plot_idx,
                        "msg": "地块已收获或为空，不需要浇水啦"}
            if pl.is_mature(t_now):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "mature", "plot": plot_idx,
                        "msg": "作物已经成熟，不需要浇水啦"}
            if hid in pl.watered_by:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "already_watered", "plot": plot_idx,
                        "msg": "这块地你已经帮浇过 1 次啦"}
            if len(pl.watered_by) >= CFG.MAX_FRIEND_WATER_PER_PLOT:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "water_limit", "plot": plot_idx,
                        "msg": "这块地已被好友浇满 2 次啦"}

            crop = CFG.CROP_BY_ID[pl.crop_id]
            saved = pl.apply_remaining_reduction(CFG.WATER_FRIEND_BONUS, t_now)
            pl.watered_by.append(hid)
            self.stats["watered_by_friends"] += 1
            self.add_log("friend_watered", f"💧 {hnick} 帮你的 {crop.ico}{crop.name} 浇了水（加速 {int(round(saved))}秒）",
                         peer_id=hid, nick=hnick, now=t_now)
            return {
                "pv": CFG.P2P_PROTOCOL_VERSION, "ok": True, "code": "ok",
                "plot": plot_idx, "crop": pl.crop_id, "saved_s": round(saved, 1),
                "rem_s": round(pl.remaining_secs(t_now), 1),
                "msg": f"💧 帮主人给 {crop.ico}{crop.name} 浇了水（缩短 {int(round(saved))} 秒）！",
            }

    def apply_steal_response(self, host_id: str, host_nick: str, resp: dict,
                             *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        hid = str(host_id)[:64]
        hnick = str(host_nick or "好友")[:20]

        if not isinstance(resp, dict) or not self._consume_pending("steal", hid, resp, t_now):
            return {"ok": False, "caught": False, "ignored": True,
                    "msg": "收到一条对不上请求的偷菜回执，已忽略"}

        if resp.get("caught"):
            self.daily_steal_total += 1
            # 罚款按本机标准封顶，不信任对方填的金额
            fine_cap = CFG.guard_fine_amount(str(resp.get("crop") or ""))
            try:
                fine_raw = int(resp.get("fine", 0) or 0)
            except (TypeError, ValueError):
                fine_raw = 0
            fine = max(0, min(fine_raw, fine_cap))
            paid = min(self.gold, fine)
            self.gold -= paid
            self.total_gold_spent += paid
            gname = str(resp.get("guard_name") or "守护宠")[:10]
            self.add_log("caught_by_host", f"🐾 去 {hnick} 家偷菜被「{gname}」抓住，赔付 {paid}💰",
                         peer_id=hid, nick=hnick, now=t_now)
            return {"ok": False, "caught": True, "paid": paid, "msg": str(resp.get("msg") or "被看门宠抓住了！")}

        if not resp.get("ok"):
            return {"ok": False, "caught": False, "msg": str(resp.get("msg") or "没偷成")}

        cid = resp.get("crop")
        if cid not in CFG.CROP_BY_ID:
            return {"ok": False, "caught": False, "msg": "未知作物响应"}
        crop = CFG.CROP_BY_ID[cid]
        kind = "dew" if resp.get("kind") == "dew" else "crop"
        qty = 1  # 主人端每次只给 1 份，不信任对方填的数量
        self.daily_steal_total += 1
        self.stats["steal_ok"] += 1
        self.season["steal"] += 1

        raw_xp = CFG.DEW_XP_REWARD if kind == "dew" else CFG.STEAL_XP_REWARD
        xp_gain = min(raw_xp, max(0, CFG.STEAL_XP_DAILY_CAP - self.daily_steal_xp))
        self.daily_steal_xp += xp_gain
        ups = self._add_xp(xp_gain)

        if kind == "dew":
            try:
                val_raw = int(resp.get("value", crop.unit_price) or crop.unit_price)
            except (TypeError, ValueError):
                val_raw = crop.unit_price
            val = max(1, min(val_raw, crop.unit_price))  # 露珠价值 = 1 份果实，按本机标准封顶
            self.gold += val
            self.total_gold_earned += val
            self.season["gold"] += val
            self.add_log("i_stole", f"💧 在 {hnick} 家采了 {crop.ico}{crop.name} 巨型露珠 (+{val}💰 +{xp_gain}XP)",
                         peer_id=hid, nick=hnick, now=t_now)
        else:
            self.normal_inv[cid] = self.normal_inv.get(cid, 0) + qty
            self.add_log("i_stole", f"🕵️ 在 {hnick} 家顺走 {crop.ico}{crop.name} ×{qty} (+{xp_gain}XP)",
                         peer_id=hid, nick=hnick, now=t_now)
        achs = self.check_achievements(t_now)
        return {"ok": True, "caught": False, "kind": kind, "crop": cid, "qty": qty,
                "xp": xp_gain, "level_ups": ups, "new_achs": achs, "msg": str(resp.get("msg") or "偷菜成功！")}

    def apply_water_response(self, host_id: str, host_nick: str, resp: dict,
                             *, now: float | None = None) -> dict:
        """帮浇者收到主人端确认回执后发放帮浇经验（每日上限保护）并记入热心园丁榜。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if not isinstance(resp, dict) or not self._consume_pending("water", str(host_id)[:64], resp, t_now):
            return {"ok": False, "ignored": True, "msg": "收到一条对不上请求的帮浇回执，已忽略"}
        if not resp.get("ok"):
            return {"ok": False, "msg": str(resp.get("msg") or "未能帮浇")}
        hid = str(host_id)[:64]
        hnick = str(host_nick or "好友")[:20]
        self.stats["water_help_ok"] += 1
        self.season["water"] += 1
        xp_gain = min(CFG.FRIEND_WATER_XP, max(0, CFG.FRIEND_WATER_XP_DAILY_CAP - self.daily_water_xp))
        self.daily_water_xp += xp_gain
        ups = self._add_xp(xp_gain)
        cr = CFG.CROP_BY_ID.get(resp.get("crop", ""))
        cname = f"{cr.ico}{cr.name}" if cr else "作物"
        self.add_log("i_watered", f"💧 帮 {hnick} 给 {cname} 浇了水 (+{xp_gain}XP)", peer_id=hid, nick=hnick, now=t_now)
        achs = self.check_achievements(t_now)
        return {"ok": True, "xp": xp_gain, "level_ups": ups, "new_achs": achs,
                "msg": f"{resp.get('msg', '💧 帮浇成功！')}（+{xp_gain} XP）"}

    # ---------------------------------------------------------------- 每周赛季、办公室合作订单与 13 项成就
    def active_season_title(self, now: float | None = None) -> str:
        t_now = time.time() if now is None else float(now)
        wk = CFG.iso_week_key(_day_from_ts(t_now))
        return self.season_title if (self.season_title and self.season_title_week == wk) else ""

    def season_entry(self, my_pid: str, my_nick: str, *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        return {
            "wk": self.season_week, "pid": str(my_pid)[:64], "nick": str(my_nick)[:20], "lv": self.level,
            "gold": int(self.season.get("gold", 0)),
            "giant": int(self.season.get("giant", 0)),
            "steal": int(self.season.get("steal", 0)),
            "guard": int(self.season.get("guard", 0)),
            "water": int(self.season.get("water", 0)),
            "ts": round(t_now, 1),
        }

    def award_season_top3(self, current_week: str, board_id: str, rank: int, *, now: float | None = None) -> str:
        spec = CFG.SEASON_BOARD_BY_ID.get(board_id)
        if spec is None or rank > 3:
            return ""
        title = spec[3]
        self.season_title = title
        self.season_title_week = current_week
        self.season_top3_earned = True
        if current_week not in self.season_settled_weeks:
            self.season_settled_weeks.append(current_week)
        self.add_log("season", f"🏆 上周赛季「{spec[1]}」第 {rank} 名！获得本周限定称号「{title}」", now=now)
        return title

    def coop_status(self, my_pid: str, *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        self._roll_day_and_week(t_now)
        order = CFG.weekly_coop_order(day)
        totals: dict[str, int] = {it["crop"]: 0 for it in order["items"]}
        peer_totals: list[tuple[str, int]] = []
        for pid, mp in self.coop_contribs.items():
            ps = 0
            for cid in totals:
                v = int(mp.get(cid, 0) or 0)
                totals[cid] += v
                ps += v
            if ps > 0:
                peer_totals.append((pid, ps))
        peer_totals.sort(key=lambda kv: (-kv[1], kv[0]))
        my_rank = next((i + 1 for i, (p, _v) in enumerate(peer_totals) if p == my_pid), 0)

        rows = []
        all_done = True
        for it in order["items"]:
            cid, tgt = it["crop"], it["target"]
            cur = min(tgt, totals.get(cid, 0))
            if cur < tgt:
                all_done = False
            mine = int(self.coop_contribs.get(my_pid, {}).get(cid, 0) or 0)
            rows.append({"crop": cid, "target": tgt, "current": cur, "mine": mine})
        my_total = sum(int(v) for v in self.coop_contribs.get(my_pid, {}).values())
        claimed = order["week"] in self.coop_claimed_weeks
        return {
            **order,
            "rows": rows, "all_done": all_done, "my_total": my_total, "my_rank": my_rank,
            "top_peers": peer_totals[:5], "claimed": claimed,
            "can_claim": bool(all_done and my_total > 0 and not claimed),
            "contributors": len(peer_totals),
        }

    def contribute_coop(self, my_pid: str, crop_id: str, qty: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        st = self.coop_status(my_pid, now=t_now)
        row = next((r for r in st["rows"] if r["crop"] == crop_id), None)
        if row is None:
            return False, "本周合作订单不需要该作物", {}
        need = max(0, row["target"] - row["current"])
        if need <= 0:
            return False, "该项订单需求已满！", {}
        have = self.normal_inv.get(crop_id, 0)
        give = min(have, need, max(0, int(qty)))
        if give <= 0:
            return False, "仓库中没有足够该作物普通果实", {}

        left = have - give
        if left > 0:
            self.normal_inv[crop_id] = left
        else:
            self.normal_inv.pop(crop_id, None)

        mine = self.coop_contribs.setdefault(str(my_pid)[:64], {})
        mine[crop_id] = mine.get(crop_id, 0) + give

        crop = CFG.CROP_BY_ID[crop_id]
        gold = int(round(crop.unit_price * give * CFG.COOP_CONTRIB_BONUS_MULT))
        xp_gain = max(2, int(round(give * 0.6)))
        self.gold += gold
        self.total_gold_earned += gold
        self.season["gold"] += gold
        ups = self._add_xp(xp_gain)
        self.add_log("coop", f"🤝 为本周合作订单提交 {crop.ico}{crop.name} ×{give} (+{gold:,}💰)", now=t_now)
        return True, f"🤝 已提交 {crop.ico}{crop.name} ×{give}，获合作补贴 +{gold:,}💰 (+{xp_gain}XP)", {
            "week": st["week"], "crop": crop_id, "qty": give, "gold": gold, "xp": xp_gain,
            "level_ups": ups, "my_map": dict(mine),
        }

    def merge_coop_contrib(self, peer_id: str, week: str, contrib_map: dict, *, now: float | None = None) -> bool:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if week != self.coop_week or not isinstance(contrib_map, dict):
            return False
        order = CFG.weekly_coop_order(_day_from_ts(t_now))
        allowed = {it["crop"]: it["target"] for it in order["items"]}
        pid = str(peer_id)[:64]
        cur = self.coop_contribs.setdefault(pid, {})
        changed = False
        for cid, q in contrib_map.items():
            if cid not in allowed:
                continue
            val = max(0, min(allowed[cid], int(q or 0)))
            if val > cur.get(cid, 0):
                cur[cid] = val
                changed = True
        return changed

    def claim_coop_reward(self, my_pid: str, *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        st = self.coop_status(my_pid, now=t_now)
        if not st["all_done"]:
            return False, "本周合作订单还未全部达标，再加把劲！", {}
        if st["my_total"] <= 0:
            return False, "至少提交 1 份果实参与合作，即可领取全员共享大奖！", {}
        if st["claimed"]:
            return False, "本周合作订单大奖已经领过啦！", {}
        self.coop_claimed_weeks.append(st["week"])
        self.stats["orders_done"] += 1
        top3_bonus = CFG.COOP_TOP3_BONUS_GOLD if (1 <= st["my_rank"] <= 3) else 0
        total_g = CFG.COOP_REWARD_GOLD + top3_bonus
        self.gold += total_g
        self.total_gold_earned += total_g
        self.season["gold"] += total_g
        self.stats["pending_tickets"] += CFG.COOP_REWARD_TICKETS
        extra = f"（贡献第 {st['my_rank']} 名额外 +{top3_bonus:,}💰）" if top3_bonus else ""
        self.add_log("coop_done", f"🎉 领取 {st['week']} 办公室合作订单大奖 (+{total_g:,}💰 +2扭蛋券)", now=t_now)
        achs = self.check_achievements(t_now)
        return True, f"🎉 领取合作订单奖励：+{total_g:,}💰{extra}、+{CFG.COOP_REWARD_TICKETS} 扭蛋券、+{CFG.COOP_REWARD_PASS_PTS} 通行证积分！", {
            "gold": total_g, "top3_bonus": top3_bonus, "tickets": CFG.COOP_REWARD_TICKETS,
            "pass_pts": CFG.COOP_REWARD_PASS_PTS, "new_achs": achs,
        }

    def _metric_value(self, key: str) -> int:
        if key == "level":
            return self.level
        if key == "prestige":
            return self.prestige_level
        if key == "codex_done":
            return len(self.codex_completed)
        if key == "decor_cnt":
            return len(self.decor_owned)
        return int(self.stats.get(key, 0) or 0)

    def achievement_progress(self) -> list[dict]:
        out = []
        for aid, ico, name, desc, reward, mkey, target in CFG.FARM_ACHIEVEMENTS:
            val = self._metric_value(mkey)
            out.append({
                "id": aid, "ico": ico, "name": name, "desc": desc,
                "reward": reward, "cur": min(target, val), "target": target,
                "done": aid in self.achievements, "date": self.achievements.get(aid, ""),
            })
        return out

    def check_achievements(self, now: float | None = None) -> list[dict]:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        newly: list[dict] = []
        for aid, ico, name, desc, reward, mkey, target in CFG.FARM_ACHIEVEMENTS:
            if aid in self.achievements:
                continue
            if self._metric_value(mkey) >= target:
                self.achievements[aid] = day
                self.gold += reward
                self.total_gold_earned += reward
                self.season["gold"] += reward
                self.add_log("ach", f"🏅 达成农场成就「{ico}{name}」，奖励 +{reward:,}💰", now=t_now)
                newly.append({"id": aid, "ico": ico, "name": name, "reward": reward})
        return newly

    def unlocked_milestones(self) -> list[str]:
        out: list[str] = []
        if self.stats.get("mutations", 0) >= 1:
            out.append("straw_hat")
        base_normal_done = sum(1 for c in CFG.BASE_CROPS if "normal" in self.codex.get(c.id, ()))
        if self.level >= 10 or base_normal_done >= len(CFG.BASE_CROPS):
            out.append("wheat_pin")
        if self.season_top3_earned:
            out.append(CFG.SEASON_TOP3_ACC_ID)
        return out
