"""
《🍉 合成大萌宠 3.0》纯确定性 60Hz 物理模拟核心（严格零 Qt 依赖、零全局 random、零内置 hash()）。
特性：
  · FIXED_DT = 1/60s，每颗球分配递增整数 ball_id，所有碰撞/合成按 (id_a, id_b) 严格确定性顺序执行
  · 跨电脑一致性：物理核心仅使用四则运算与 math.sqrt；摇摆小船使用预计算 SIN_LUT/COS_LUT；每 tick 末 q6 量化
  · Fever 能量槽 + 冷却（校准覆盖率 12%~18%）+ 1.2s 平滑恢复半径 + 2.5s 红线宽限期（彻底杜绝结束暴毙）
  · 固定道具配额（标准：魔法锤1 / 摇一摇1左右定向 / 换一颗2 / 彩虹万能球1；纯净：全 0）
  · 4 种线段定义容器（经典方缸 / 宽口花盆 / 沙漏窄颈 / 摇摆小船重心倾斜）
  · 双至臻金豚王「🌟 宇宙大团圆」消融爆发 + 冰冻球震碎解冻 + 2 分钟限时冲分 + 20 关谜题模式 + 12 条词条
"""
from __future__ import annotations

import math
from typing import Any

from ..arcade_common.determinism import DeterministicSimBase, q4, q6
from . import merge_config as CFG


class MergeBall:
    """确定性物理球实体（兼容 2.0 `_MergeBall` 属性读写）。"""
    __slots__ = (
        "ball_id", "x", "y", "vx", "vy", "tier", "r", "angle", "av",
        "born_tick", "pop", "frozen", "rainbow", "squash_t", "squash_dir",
        "shiny", "asleep",
    )

    def __init__(
        self,
        x: float,
        y: float,
        tier: int,
        *,
        ball_id: int = 0,
        born_tick: int = 0,
        pop: float = 0.0,
        frozen: bool = False,
        rainbow: bool = False,
        shiny: bool = False,
    ) -> None:
        self.ball_id = int(ball_id)
        self.x = q6(x)
        self.y = q6(y)
        self.vx = 0.0
        self.vy = 0.0
        self.tier = int(tier)
        self.r = float(CFG.MERGE_TIERS[min(self.tier, len(CFG.MERGE_TIERS) - 1)][3])
        self.angle = 0.0
        self.av = 0.0
        self.born_tick = int(born_tick)
        self.pop = float(pop)
        self.frozen = bool(frozen)
        self.rainbow = bool(rainbow)
        self.squash_t = 0.0
        self.squash_dir = 0.0
        self.shiny = bool(shiny)
        self.asleep = False


def _point_seg_closest(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
    """计算点 (px, py) 到线段 (x1,y1)-(x2,y2) 的最近点（纯四则运算）。"""
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return x1, y1
    t = ((px - x1) * dx + (py - y1) * dy) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return x1 + t * dx, y1 + t * dy


class MergeSim(DeterministicSimBase):
    """《合成大萌宠 3.0》严格确定性物理核心。"""

    GAME_KEY = "merge"
    W, H = CFG.W, CFG.H
    LEFT, RIGHT, BOTTOM = CFG.LEFT, CFG.RIGHT, CFG.BOTTOM
    DROP_Y = CFG.DROP_Y
    GRAVITY = CFG.GRAVITY

    def __init__(
        self,
        seed_str: str = "default",
        *,
        diff: str = "normal",
        daily_mode: bool = False,
        container: str = "classic",
        pure_mode: bool = False,
        timed_mode: bool = False,
        legacy_v2: bool = False,
        mutators: list[str] | tuple[str, ...] | None = None,
        puzzle_idx: int | None = None,
        mode: str | None = None,
    ) -> None:
        self.diff = diff if diff in CFG.MERGE_DIFF_CFG else "normal"
        self.daily_mode = bool(daily_mode)
        self.container = container if container in CFG.MERGE_CONTAINER_BY_ID else "classic"
        self.pure_mode = bool(pure_mode)
        self.timed_mode = bool(timed_mode)
        self.legacy_v2 = bool(legacy_v2)
        self.mutators: list[str] = [str(m) for m in (mutators or []) if str(m) in CFG.MERGE_MUTATOR_BY_ID]
        self._mut_set: set[str] = set(self.mutators)
        self.puzzle_idx: int | None = int(puzzle_idx) if (puzzle_idx is not None and 0 <= int(puzzle_idx) < len(CFG.MERGE_PUZZLES)) else None
        if self.puzzle_idx is not None:
            pz = CFG.MERGE_PUZZLES[self.puzzle_idx]
            self.container = pz["container"]
            self.pure_mode = True
            self.timed_mode = False

        run_mode = mode or ("puzzle" if self.puzzle_idx is not None else ("timed" if self.timed_mode else ("daily" if self.daily_mode else "standard")))
        cfg_dict: dict[str, Any] = {
            "diff": self.diff, "daily_mode": self.daily_mode, "container": self.container,
            "pure_mode": self.pure_mode, "timed_mode": self.timed_mode, "legacy_v2": self.legacy_v2,
            "mutators": list(self.mutators), "puzzle_idx": self.puzzle_idx,
        }
        super().__init__(seed_str=seed_str, tick_rate=CFG.TICK_RATE, mode=run_mode, cfg=cfg_dict)

        self._next_ball_id = 1
        self.events: list[dict[str, Any]] = []
        self.collect_events = True

        self.balls: list[MergeBall] = []
        self.aim_x = self.W * 0.5
        self.cur_tier = 0
        self.next_tier = 1
        self.next2_tier = 0
        self.cur_frozen = False
        self.next_frozen = False
        self.next2_frozen = False
        self.cur_rainbow = False

        self.drop_count = 0
        self.max_tier = 0
        self.combo = 0
        self.max_combo = 0
        self.cosmic_reunions = 0
        self.merge_counts: dict[int, int] = {i: 0 for i in range(len(CFG.MERGE_TIERS))}

        # Fever 能量槽 + 冷却 + 平滑恢复 + 宽限期
        self.fever_energy = 0.0
        self.fever_s = 0.0
        self.fever_cd = 0.0
        self.fever_recover_t = 0.0   # 1.2s -> 0.0s 平滑恢复半径
        self.fever_grace_t = 0.0     # 2.5s -> 0.0s 恢复后判负宽限期
        self.fever_ticks_total = 0
        self._last_merge_tick = -9999
        self._last_drop_tick = -9999
        self._drop_wait = 0.0
        self._danger_ticks = 0

        # 摇摆小船倾斜（以 0.1° 整数索引存储，确保查表确定性）
        self.boat_tilt_idx = 0
        self._boat_tilt_f = 0.0
        self._boat_tilt_v = 0.0

        # 限时冲分 120s
        self.time_left = 120.0 if self.timed_mode else 0.0
        self.puzzle_queue: list[int] = []
        self.puzzle_target = 0
        self.victory = False

        # 道具配额与使用统计
        q = CFG.PURE_QUOTAS if self.pure_mode else CFG.STANDARD_QUOTAS
        self.hammer_left = 1 if self.legacy_v2 else int(q["hammer"])
        self.shake_left = 1 if self.legacy_v2 else int(q["shake"])
        self.swap_left = 1 if self.legacy_v2 else int(q["swap"])
        self.rainbow_ready = 0
        self.rainbow_earned = 0
        self.items_used = 0

        self.running = True
        self.game_over = False
        self.all_asleep = False

        self._init_board()

    def _emit(self, _ev: str, /, **kw: Any) -> None:
        if self.collect_events:
            d = {"type": _ev}
            d.update(kw)
            self.events.append(d)

    def drain_events(self) -> list[dict[str, Any]]:
        if not self.events:
            return []
        out = self.events
        self.events = []
        return out

    def _alloc_ball_id(self) -> int:
        bid = self._next_ball_id
        self._next_ball_id += 1
        return bid

    def danger_y(self) -> float:
        base = float(CFG.MERGE_DIFF_CFG[self.diff]["danger_y"])
        if not self.legacy_v2 and "tiny_danger" in self._mut_set:
            base += 18.0
        return base

    def shrink_factor(self) -> float:
        """当前实时球体缩放因子（含 Fever 8% 微缩、1.2s 平滑恢复插值、以及迷你词条）。"""
        mini = 0.88 if (not self.legacy_v2 and "mini_dense" in self._mut_set) else 1.0
        if self.fever_s > 0.0:
            return q6(CFG.FEVER_CFG["shrink"] * mini)
        if self.fever_recover_t > 0.0:
            u = self.fever_recover_t / CFG.FEVER_CFG["recover_s"]  # 1.0 -> 0.0
            f = 1.0 - (1.0 - CFG.FEVER_CFG["shrink"]) * u
            return q6(f * mini)
        return q6(mini)

    def _will_be_frozen(self, drop_idx_1based: int) -> bool:
        if self.puzzle_idx is not None:
            return False
        if not self.legacy_v2 and "ice_day" in self._mut_set:
            every = 5
        else:
            every = int(CFG.MERGE_DIFF_CFG[self.diff]["ice_every"])
        return every > 0 and drop_idx_1based > 0 and (drop_idx_1based % every == 0)

    def _pick_drop_tier(self) -> int:
        if self.puzzle_idx is not None:
            return self.puzzle_queue.pop(0) if self.puzzle_queue else 0
        hi = 3 if (self.max_tier >= 4 or (not self.legacy_v2 and "tier4_only" in self._mut_set)) else 2
        return int(self.rng.choices(range(hi + 1), weights=[38, 32, 20, 10][:hi + 1], k=1)[0])

    def _init_board(self) -> None:
        self.balls.clear()
        if self.puzzle_idx is not None:
            pz = CFG.MERGE_PUZZLES[self.puzzle_idx]
            self.puzzle_target = int(pz["target_tier"])
            self.puzzle_queue = list(pz["queue"])
            for bx, by, bt, bf in pz["init_balls"]:
                self.balls.append(MergeBall(bx, by, bt, ball_id=self._alloc_ball_id(), born_tick=-120, frozen=bf))
            self.cur_tier = self.puzzle_queue.pop(0) if self.puzzle_queue else 0
            self.next_tier = self.puzzle_queue.pop(0) if self.puzzle_queue else 0
            self.next2_tier = self.puzzle_queue.pop(0) if self.puzzle_queue else 0
            return

        self.cur_tier = int(self.rng.randint(0, 1))
        self.next_tier = int(self.rng.randint(0, 2))
        self.next2_tier = int(self.rng.randint(0, 2))
        self.cur_frozen = self._will_be_frozen(1)
        self.next_frozen = self._will_be_frozen(2)
        self.next2_frozen = self._will_be_frozen(3)
        if not self.legacy_v2 and "giant_start" in self._mut_set:
            self.balls.append(MergeBall(148.0, self.BOTTOM - 38.0, 3, ball_id=self._alloc_ball_id(), born_tick=-120))
            self.balls.append(MergeBall(252.0, self.BOTTOM - 38.0, 3, ball_id=self._alloc_ball_id(), born_tick=-120))

    # ---------------------------------------------------------------- 玩家操作（统一记录到回放日志）
    def _handle_action(self, op: str, args: Any) -> bool:
        if op == "drop":
            x_val = float(args[0]) if isinstance(args, (list, tuple)) else float(args)
            force = bool(args[1]) if isinstance(args, (list, tuple)) and len(args) > 1 else False
            return self._do_drop(x_val, force=force)
        if op == "hammer":
            return self._do_hammer(int(args))
        if op == "shake":
            return self._do_shake(int(args))
        if op == "swap":
            return self._do_swap()
        if op == "arm_rainbow":
            return self._do_arm_rainbow()
        if op == "inject_frozen":
            return self._do_inject_frozen(float(args))
        return False

    def drop_at(self, x: float, *, force: bool = False) -> bool:
        return self.apply_action("drop", [int(round(x)), bool(force)])

    def use_hammer_ball(self, ball_id: int) -> bool:
        return self.apply_action("hammer", int(ball_id))

    def use_shake(self, direction: int = 1) -> bool:
        return self.apply_action("shake", 1 if direction >= 0 else -1)

    def use_swap(self) -> bool:
        return self.apply_action("swap", None)

    def arm_rainbow(self) -> bool:
        return self.apply_action("arm_rainbow", None)

    def inject_duel_frozen(self, x: float) -> bool:
        return self.apply_action("inject_frozen", int(round(x)))

    def clamp_drop_x(self, x: float, r: float) -> float:
        cont = CFG.MERGE_CONTAINER_BY_ID[self.container]
        lo = max(float(cont["drop_min_x"]), self.LEFT + r + 1.0)
        hi = min(float(cont["drop_max_x"]), self.RIGHT - r - 1.0)
        return max(lo, min(hi, float(x)))

    def compute_landing_y(self, ax: float, r: float) -> float:
        sf = self.shrink_factor()
        er = r * sf
        land_y = self.BOTTOM - er
        for b in self.balls:
            br = b.r * sf
            dx = abs(b.x - ax)
            sum_r = er + br
            if dx < sum_r:
                cy = b.y - math.sqrt(max(0.0, sum_r * sum_r - dx * dx))
                if cy >= self.DROP_Y and cy < land_y:
                    land_y = cy
        return q6(land_y)

    def _do_drop(self, x: float, *, force: bool = False) -> bool:
        if not self.running or self.game_over or self.victory:
            return False
        if not force and (self.tick - self._last_drop_tick) < 20:  # 0.33s 防连点
            return False
        if self.puzzle_idx is not None and self.drop_count >= len(CFG.MERGE_PUZZLES[self.puzzle_idx]["queue"]):
            return False
        self._last_drop_tick = self.tick
        self._drop_wait = 0.0
        self.drop_count += 1
        is_rb = bool(self.cur_rainbow)
        tier = 2 if is_rb else self.cur_tier
        r = CFG.MERGE_TIERS[tier][3]
        ax = self.clamp_drop_x(x, r)
        self.aim_x = ax
        b = MergeBall(
            ax, self.DROP_Y, tier,
            ball_id=self._alloc_ball_id(), born_tick=self.tick,
            frozen=(False if is_rb else self.cur_frozen), rainbow=is_rb,
        )
        b.vx = q6(self.rng.uniform(-5.0, 5.0))
        self.balls.append(b)
        self.all_asleep = False
        if is_rb:
            self.cur_rainbow = False
            self._emit("sfx", kind="combo", vol=0.75)
        else:
            self.cur_tier = self.next_tier
            self.cur_frozen = self.next_frozen
            self.next_tier = self.next2_tier
            self.next_frozen = self.next2_frozen
            self.next2_tier = self._pick_drop_tier()
            self.next2_frozen = self._will_be_frozen(self.drop_count + 3)
            self._emit("sfx", kind="freeze" if b.frozen else "pop", vol=0.6)
        self._emit("ball_drop", ball_id=b.ball_id, tier=b.tier, x=b.x, y=b.y)
        return True

    def _do_hammer(self, ball_id: int) -> bool:
        if not self.running or self.game_over or self.hammer_left <= 0:
            return False
        idx = next((i for i, b in enumerate(self.balls) if b.ball_id == ball_id), -1)
        if idx < 0:
            return False
        popped = self.balls.pop(idx)
        self.hammer_left -= 1
        self.items_used += 1
        self.all_asleep = False
        self._emit("hammer_hit", x=popped.x, y=popped.y, tier=popped.tier, frozen=popped.frozen)
        self._emit("shake", amp=4.0, dur=0.16)
        self._emit("sfx", kind="shatter" if popped.frozen else "boom", vol=0.7)
        return True

    def _do_shake(self, direction: int) -> bool:
        if not self.running or self.game_over or self.shake_left <= 0 or not self.balls:
            return False
        self.shake_left -= 1
        self.items_used += 1
        self.all_asleep = False
        d = 1.0 if direction >= 0 else -1.0
        for b in sorted(self.balls, key=lambda x: x.ball_id):
            b.vx = q6(b.vx + d * 215.0)
            b.vy = q6(b.vy - 235.0)
            b.av = q6(b.av + d * 4.5)
            b.asleep = False
        self._emit("shake", amp=7.5, dur=0.38)
        self._emit("text", x=self.W * 0.5, y=self.H * 0.42, t="🌪️ 向右摇!" if d > 0 else "🌪️ 向左摇!", col="#74C0FC", big=True)
        self._emit("sfx", kind="boost", vol=0.75)
        return True

    def _do_swap(self) -> bool:
        if not self.running or self.game_over or self.swap_left <= 0 or self.cur_rainbow:
            return False
        self.swap_left -= 1
        self.items_used += 1
        if self.legacy_v2:
            old = self.cur_tier
            hi = 3 if self.max_tier >= 4 else 2
            cands = [t for t in range(hi + 1) if t != old] or [0]
            self.cur_tier = int(self.rng.choice(cands))
            self.cur_frozen = False
        else:
            # 3.0 确定性交换当前球与第 1 颗预告球
            self.cur_tier, self.next_tier = self.next_tier, self.cur_tier
            self.cur_frozen, self.next_frozen = self.next_frozen, self.cur_frozen
        self._emit("text", x=self.aim_x, y=self.DROP_Y + 14, t="🔄 已换球!", col="#B197FC", big=False)
        self._emit("sfx", kind="pop", vol=0.72)
        return True

    def _do_arm_rainbow(self) -> bool:
        if not self.running or self.game_over or self.rainbow_ready <= 0 or self.cur_rainbow:
            return False
        self.rainbow_ready -= 1
        self.cur_rainbow = True
        self.items_used += 1
        self._emit("text", x=self.aim_x, y=self.DROP_Y + 14, t="🌈 彩虹万能球就绪!", col="#FFD43B", big=True)
        self._emit("sfx", kind="combo", vol=0.8)
        return True

    def _do_inject_frozen(self, x: float) -> bool:
        if not self.running or self.game_over:
            return False
        ax = self.clamp_drop_x(x, CFG.MERGE_TIERS[1][3])
        b = MergeBall(ax, self.DROP_Y + 8.0, 1, ball_id=self._alloc_ball_id(), born_tick=self.tick, frozen=True)
        self.balls.append(b)
        self.all_asleep = False
        self._emit("text", x=ax, y=self.DROP_Y + 24, t="🧊 对手捣蛋冰球!", col="#74C0FC", big=True)
        self._emit("sfx", kind="freeze", vol=0.75)
        return True

    def thaw_nearby(self, mx: float, my: float, merge_r: float) -> int:
        thawed = 0
        for fb in sorted(self.balls, key=lambda b: b.ball_id):
            if not fb.frozen:
                continue
            dx, dy = fb.x - mx, fb.y - my
            rr = merge_r + fb.r + 54.0
            if dx * dx + dy * dy <= rr * rr:
                fb.frozen = False
                fb.pop = 0.85
                fb.asleep = False
                thawed += 1
                bonus = 25 * (2 if "ice_day" in self._mut_set else 1)
                self.score += bonus
                self._emit("thaw", x=fb.x, y=fb.y, bonus=bonus)
        if thawed > 0:
            self._emit("sfx", kind="shatter", vol=0.8)
        return thawed

    def _on_merge_scored(self, mx: float, my: float, nt: int, *, cosmic: bool = False) -> int:
        if (self.tick - self._last_merge_tick) <= int(1.45 * CFG.TICK_RATE):
            self.combo += 1
        else:
            self.combo = 1
        self.max_combo = max(self.max_combo, self.combo)
        self._last_merge_tick = self.tick

        fever_just = False
        if self.legacy_v2:
            if self.combo >= 3 and self.fever_s <= 0.2:
                self.fever_s = 6.0
                fever_just = True
            elif self.combo >= 3:
                self.fever_s = max(self.fever_s, 6.0)
        else:
            if self.fever_s <= 0.0 and self.fever_cd <= 0.0:
                gain = min(CFG.FEVER_CFG["charge_cap"], CFG.FEVER_CFG["charge_base"] + CFG.FEVER_CFG["charge_combo"] * (self.combo - 1))
                if "fast_fever" in self._mut_set:
                    gain *= 1.35
                self.fever_energy = q4(min(CFG.FEVER_CFG["max_energy"], self.fever_energy + gain))
                if self.fever_energy >= CFG.FEVER_CFG["max_energy"]:
                    self.fever_energy = 0.0
                    self.fever_s = 7.5 if "fast_fever" in self._mut_set else CFG.FEVER_CFG["duration"]
                    self.fever_recover_t = 0.0
                    fever_just = True

        base_pts = 1200 if cosmic else CFG.MERGE_TIERS[nt][4]
        mult = (1.0 + 0.25 * (self.combo - 1)) * (2.0 if self.fever_s > 0.0 else 1.0) * CFG.MERGE_DIFF_CFG[self.diff]["mul"]
        if not self.legacy_v2 and "tiny_danger" in self._mut_set:
            mult *= 1.20
        pts = int(round(base_pts * mult))
        self.score += pts
        self.max_tier = max(self.max_tier, nt)
        self.merge_counts[nt] = self.merge_counts.get(nt, 0) + 1

        # 标准配额模式下达到里程碑自动解锁 1 颗彩虹万能球
        if not self.legacy_v2 and not self.pure_mode and self.rainbow_earned < CFG.STANDARD_QUOTAS["rainbow_max"]:
            if self.score >= CFG.STANDARD_QUOTAS["rainbow_unlock_score"]:
                self.rainbow_earned += 1
                self.rainbow_ready += 1
                self._emit("text", x=self.W * 0.5, y=self.H * 0.30, t="🌈 解锁彩虹万能球!", col="#FFD43B", big=True)

        self._emit("merge", x=mx, y=my, tier=nt, pts=pts, combo=self.combo, fever_just=fever_just, cosmic=cosmic)
        return pts

    # ---------------------------------------------------------------- 60Hz 确定性物理步进
    def _step_one_tick(self) -> None:
        if not self.running or self.game_over or self.victory:
            return
        dt = self.dt

        # Fever 计时 -> 平滑恢复 1.2s -> 宽限期 2.5s -> 冷却 10s
        if self.fever_s > 0.0:
            self.fever_ticks_total += 1
            self.fever_s = max(0.0, q6(self.fever_s - dt))
            if self.fever_s <= 0.0 and not self.legacy_v2:
                self.fever_recover_t = CFG.FEVER_CFG["recover_s"]
                self.fever_cd = CFG.FEVER_CFG["cooldown"]
                self.all_asleep = False
        elif self.fever_recover_t > 0.0:
            self.fever_recover_t = max(0.0, q6(self.fever_recover_t - dt))
            self.all_asleep = False
            if self.fever_recover_t <= 0.0:
                self.fever_grace_t = CFG.FEVER_CFG["grace_s"]
        elif self.fever_grace_t > 0.0:
            self.fever_grace_t = max(0.0, q6(self.fever_grace_t - dt))

        if self.fever_cd > 0.0:
            self.fever_cd = max(0.0, q6(self.fever_cd - dt))
        elif self.fever_s <= 0.0 and self.fever_energy > 0.0:
            if (self.tick - self._last_merge_tick) > int(CFG.FEVER_CFG["decay_delay"] * CFG.TICK_RATE):
                self.fever_energy = max(0.0, q4(self.fever_energy - CFG.FEVER_CFG["decay_per_s"] * dt))

        # 限时冲分倒计时
        if self.timed_mode:
            self.time_left = max(0.0, q6(self.time_left - dt))
            if self.time_left <= 0.0:
                self.game_over = True
                self.finished = True
                self.running = False
                self._emit("sfx", kind="win", vol=0.8)
                self._emit("gameover", score=self.score, max_tier=self.max_tier)
                return

        # 高难/极限/词条：自动下落倒计时
        auto_drop = float(CFG.MERGE_DIFF_CFG[self.diff]["auto_drop"])
        if not self.legacy_v2 and "auto_drop_all" in self._mut_set and auto_drop <= 0.0:
            auto_drop = 4.0
        if auto_drop > 0.0 and self.puzzle_idx is None and (self.tick - self._last_drop_tick) >= 21:
            self._drop_wait = q6(self._drop_wait + dt)
            if self._drop_wait >= auto_drop:
                self._do_drop(self.aim_x, force=True)

        # 摇摆小船重心力矩更新（纯四则运算 + 查表）
        cont = CFG.MERGE_CONTAINER_BY_ID[self.container]
        if cont["tiltable"] and self.balls:
            torque = 0.0
            mass_sum = 0.0
            for b in self.balls:
                m = b.r * b.r
                torque += (b.x - self.W * 0.5) * m
                mass_sum += m
            target_deg = max(-11.0, min(11.0, (torque / max(1.0, mass_sum)) * 0.11))
            self._boat_tilt_v = q6((self._boat_tilt_v + (target_deg - self._boat_tilt_f) * 8.0 * dt) * (1.0 - 3.2 * dt))
            self._boat_tilt_f = q6(max(-12.0, min(12.0, self._boat_tilt_f + self._boat_tilt_v * dt)))
            self.boat_tilt_idx = max(-CFG.TILT_MAX_IDX, min(CFG.TILT_MAX_IDX, int(round(self._boat_tilt_f / CFG.TILT_STEP_DEG))))
        else:
            self.boat_tilt_idx = 0

        grav = self.GRAVITY
        if not self.legacy_v2:
            if "low_grav" in self._mut_set:
                grav *= 0.62
            elif "heavy_grav" in self._mut_set:
                grav *= 1.38
        gx = grav * CFG.SIN_LUT[self.boat_tilt_idx]
        gy = grav * CFG.COS_LUT[self.boat_tilt_idx]
        restitution = 0.56 if (not self.legacy_v2 and "high_bounce" in self._mut_set) else 0.22
        wall_damp = 0.72 if (not self.legacy_v2 and "sticky_day" in self._mut_set) else 0.90
        sf = self.shrink_factor()
        segs = cont["segments"]

        # 1) 固定按 ball_id 排序积分
        self.balls.sort(key=lambda b: b.ball_id)
        for b in self.balls:
            if b.pop > 0.0:
                b.pop = max(0.0, q6(b.pop - dt * 3.8))
            if b.squash_t > 0.0:
                b.squash_t = max(0.0, q6(b.squash_t - dt * 5.2))
            if b.asleep and self.boat_tilt_idx == 0 and self.fever_recover_t <= 0.0:
                continue
            b.vx = q6((b.vx + gx * dt) * (1.0 - 0.35 * dt))
            b.vy = q6((b.vy + gy * dt) * (1.0 - 0.15 * dt))
            b.x = q6(b.x + b.vx * dt)
            b.y = q6(b.y + b.vy * dt)
            b.angle = q6(b.angle + b.av * dt)
            b.av = q6(b.av * (1.0 - 2.2 * dt))

        # 2) 多轮确定性碰撞迭代（球-球 + 球-容器线段）
        merged_ids: set[int] = set()
        new_balls: list[MergeBall] = []
        merge_events: list[tuple[float, float, float]] = []
        cosmic_centers: list[tuple[float, float]] = []
        n = len(self.balls)

        for _it in range(5):
            # 2a) 球-球碰撞与合成（严格按 ball_id 升序配对）
            for i in range(n):
                a = self.balls[i]
                if a.ball_id in merged_ids:
                    continue
                ar = a.r * sf
                for j in range(i + 1, n):
                    b = self.balls[j]
                    if b.ball_id in merged_ids:
                        continue
                    br = b.r * sf
                    dx, dy = b.x - a.x, b.y - a.y
                    dist2 = dx * dx + dy * dy
                    min_d = ar + br
                    if dist2 >= min_d * min_d:
                        continue
                    dist = math.sqrt(dist2) if dist2 > 1e-6 else 0.01

                    # 🌈 彩虹万能球：接触任意非冰冻且 tier < 6 的球立即升一阶！
                    if (a.rainbow ^ b.rainbow):
                        rb_ball, tgt = (a, b) if a.rainbow else (b, a)
                        if not tgt.frozen and tgt.tier < 6:
                            merged_ids.add(rb_ball.ball_id)
                            merged_ids.add(tgt.ball_id)
                            nt = tgt.tier + 1
                            nr = CFG.MERGE_TIERS[nt][3]
                            mx = self.clamp_drop_x(tgt.x, nr)
                            my = min(self.BOTTOM - nr, tgt.y)
                            nb = MergeBall(mx, my, nt, ball_id=self._alloc_ball_id(), born_tick=self.tick, pop=1.0)
                            nb.squash_t = 1.0
                            new_balls.append(nb)
                            merge_events.append((mx, my, nr))
                            self._on_merge_scored(mx, my, nt)
                            break

                    # 🌟 双至臻金豚王相撞 -> 宇宙大团圆！
                    if (not self.legacy_v2) and a.tier == 7 and b.tier == 7 and not a.frozen and not b.frozen:
                        merged_ids.add(a.ball_id)
                        merged_ids.add(b.ball_id)
                        mx, my = q6((a.x + b.x) * 0.5), q6((a.y + b.y) * 0.5)
                        self.cosmic_reunions += 1
                        cosmic_centers.append((mx, my))
                        merge_events.append((mx, my, 120.0))
                        self._on_merge_scored(mx, my, 7, cosmic=True)
                        self._emit("shake", amp=7.0, dur=0.45)
                        self._emit("sfx", kind="fever", vol=0.95)
                        break

                    # 同阶正常合成
                    if a.tier == b.tier and a.tier < len(CFG.MERGE_TIERS) - 1 and not a.frozen and not b.frozen and not a.rainbow and not b.rainbow:
                        merged_ids.add(a.ball_id)
                        merged_ids.add(b.ball_id)
                        nt = a.tier + 1
                        nr = CFG.MERGE_TIERS[nt][3]
                        mx = self.clamp_drop_x((a.x + b.x) * 0.5, nr)
                        my = min(self.BOTTOM - nr, (a.y + b.y) * 0.5)
                        nb = MergeBall(mx, my, nt, ball_id=self._alloc_ball_id(), born_tick=self.tick, pop=1.0)
                        nb.vx = q6((a.vx + b.vx) * 0.35)
                        nb.vy = q6(min(-40.0, (a.vy + b.vy) * 0.35))
                        nb.squash_t = 1.0
                        new_balls.append(nb)
                        merge_events.append((mx, my, nr))
                        self._on_merge_scored(mx, my, nt)
                        break

                    # 弹性位置分离与冲量结算
                    nx, ny = dx / dist, dy / dist
                    overlap = (min_d - dist) * 0.54
                    wa = br / min_d
                    wb = ar / min_d
                    a.x = q6(a.x - nx * overlap * wa)
                    a.y = q6(a.y - ny * overlap * wa)
                    b.x = q6(b.x + nx * overlap * wb)
                    b.y = q6(b.y + ny * overlap * wb)
                    rvx, rvy = b.vx - a.vx, b.vy - a.vy
                    vn = rvx * nx + rvy * ny
                    if vn < 0.0:
                        imp = -(1.0 + restitution) * vn
                        a.vx = q6(a.vx - imp * nx * wa)
                        a.vy = q6(a.vy - imp * ny * wa)
                        b.vx = q6(b.vx + imp * nx * wb)
                        b.vy = q6(b.vy + imp * ny * wb)
                        if abs(vn) > 130.0:
                            a.squash_t = max(a.squash_t, 0.55)
                            b.squash_t = max(b.squash_t, 0.55)
                            a.asleep = False
                            b.asleep = False
                        tx, ty = -ny, nx
                        vt = rvx * tx + rvy * ty
                        a.av = q6(a.av + vt * 0.008)
                        b.av = q6(b.av - vt * 0.008)

            # 2b) 球-容器内壁线段碰撞（支持 4 种容器几何）
            for b in self.balls:
                if b.ball_id in merged_ids:
                    continue
                er = b.r * sf
                for x1, y1, x2, y2 in segs:
                    cx, cy = _point_seg_closest(b.x, b.y, x1, y1, x2, y2)
                    dx, dy = b.x - cx, b.y - cy
                    d2 = dx * dx + dy * dy
                    if d2 < er * er:
                        d = math.sqrt(d2) if d2 > 1e-6 else 0.01
                        nx, ny = dx / d, dy / d
                        # 确保推向容器内部中心方向
                        pen = er - d
                        b.x = q6(b.x + nx * pen)
                        b.y = q6(b.y + ny * pen)
                        vn = b.vx * nx + b.vy * ny
                        if vn < 0.0:
                            if abs(vn) > 140.0:
                                b.squash_t = max(b.squash_t, 0.65)
                            bounce = restitution if abs(vn) > 38.0 else 0.0
                            b.vx = q6(b.vx - (1.0 + bounce) * vn * nx)
                            b.vy = q6(b.vy - (1.0 + bounce) * vn * ny)
                            # 切向滚动摩擦
                            tx, ty = -ny, nx
                            vt = b.vx * tx + b.vy * ty
                            b.vx = q6(b.vx - vt * (1.0 - wall_damp) * tx)
                            b.vy = q6(b.vy - vt * (1.0 - wall_damp) * ty)
                            b.av = q6(vt / max(10.0, er) * 0.55)
                # 硬安全夹紧，杜绝穿底穿壁
                b.x = q6(max(self.LEFT + er, min(self.RIGHT - er, b.x)))
                b.y = q6(min(self.BOTTOM - er, b.y))

        # 宇宙大团圆额外清空附近小球 (tier <= 2)
        if cosmic_centers:
            for cx, cy in cosmic_centers:
                for b in self.balls:
                    if b.ball_id not in merged_ids and b.tier <= 2:
                        if (b.x - cx) ** 2 + (b.y - cy) ** 2 <= 145.0 * 145.0:
                            merged_ids.add(b.ball_id)

        if merged_ids or new_balls:
            self.balls = [b for b in self.balls if b.ball_id not in merged_ids] + new_balls
            self.all_asleep = False
            for mx, my, nr in merge_events:
                self.thaw_nearby(mx, my, nr)

        # 3) 静止休眠检测（零抖动 & 渲染层降频节能）
        awake_any = False
        for b in self.balls:
            spd2 = b.vx * b.vx + b.vy * b.vy
            if spd2 < 16.0 and abs(b.av) < 0.15 and b.pop <= 0.0 and (self.tick - b.born_tick) > 40:
                b.vx = 0.0
                b.vy = 0.0
                b.av = 0.0
                b.asleep = True
            else:
                b.asleep = False
                awake_any = True
        self.all_asleep = (not awake_any) and (self.boat_tilt_idx == 0) and (self.fever_s <= 0.0) and (self.fever_recover_t <= 0.0)

        # 4) 谜题模式胜负判定
        if self.puzzle_idx is not None:
            if self.max_tier >= self.puzzle_target:
                self.victory = True
                self.finished = True
                self.running = False
                self._emit("sfx", kind="win", vol=0.85)
                self._emit("victory", score=self.score, max_tier=self.max_tier)
                return
            total_q = len(CFG.MERGE_PUZZLES[self.puzzle_idx]["queue"])
            if self.drop_count >= total_q and self.all_asleep and (self.tick - self._last_drop_tick) > 90:
                self.game_over = True
                self.finished = True
                self.running = False
                self._emit("sfx", kind="lose", vol=0.75)
                self._emit("gameover", score=self.score, max_tier=self.max_tier)
                return

        # 5) 红线溢出判定（遵守 Fever 平滑恢复 + 2.5s 宽限期保护，绝不因 Fever 结束暴毙！）
        dy_line = self.danger_y()
        over_balls = [b for b in self.balls if (self.tick - b.born_tick) > 57 and (b.y - b.r * sf) < dy_line]
        if over_balls:
            if self.fever_recover_t > 0.0 or self.fever_grace_t > 0.0:
                # 宽限期内只闪警告，不累加判负时间
                self._danger_ticks = min(self._danger_ticks, 30)
            else:
                self._danger_ticks += 1
                if self._danger_ticks >= int(2.2 * CFG.TICK_RATE):
                    if self.timed_mode:
                        # 限时冲分模式：溢出不判负，扣分并弹走最高一颗球继续冲分！
                        top_b = min(over_balls, key=lambda b: (b.y, b.ball_id))
                        self.balls = [b for b in self.balls if b.ball_id != top_b.ball_id]
                        self.score = max(0, self.score - 120)
                        self._danger_ticks = 0
                        self._emit("text", x=top_b.x, y=dy_line + 12, t="⚠️ 溢出 -120分!", col="#FF6B6B", big=True)
                        self._emit("sfx", kind="hurt", vol=0.7)
                    else:
                        self.game_over = True
                        self.finished = True
                        self.running = False
                        self._emit("sfx", kind="lose", vol=0.75)
                        self._emit("gameover", score=self.score, max_tier=self.max_tier)
        else:
            self._danger_ticks = 0

    def danger_countdown_s(self) -> float:
        if self._danger_ticks <= 0:
            return 0.0
        return max(0.0, 2.2 - self._danger_ticks * self.dt)

    def inject_duel_ice(self, sender_nick: str = "对手") -> bool:
        """同种对决捣蛋模式专用：塞入 1 颗小号冰冻球（仅限非排位联机对决调用）。"""
        if not self.running or self.game_over or self.victory:
            return False
        tier = self.rng.randint(0, 1)
        r = CFG.MERGE_TIERS[tier][3]
        x = self.clamp_drop_x(self.rng.uniform(self.LEFT + 40.0, self.RIGHT - 40.0), r)
        b = MergeBall(x, self.DROP_Y + 6.0, tier, ball_id=self._alloc_ball_id(), born_tick=self.tick, frozen=True)
        b.vy = 130.0
        self.balls.append(b)
        for ob in self.balls:
            ob.asleep = False
        self._emit("text", x=x, y=self.DROP_Y + 26.0, t=f"🧊 {sender_nick[:6]}送来冰球!", col="#74C0FC", big=True)
        self._emit("sfx", kind="hurt", vol=0.6)
        return True

    def duel_snapshot(self) -> dict[str, Any]:
        """生成 0.5s 广播一次的轻量化同种对决缩略图快照（不传物理细节）。"""
        return {
            "score": int(self.score),
            "max_tier": int(self.max_tier),
            "over": bool(self.game_over),
            "balls": [[int(b.x), int(b.y), int(b.tier)] for b in self.balls[:28]],
        }

    def snapshot_for_hash(self) -> dict[str, Any]:
        return {
            "tick": self.tick, "score": self.score, "max_tier": self.max_tier,
            "fever_s": round(self.fever_s, 3), "fever_energy": round(self.fever_energy, 2),
            "tilt": self.boat_tilt_idx, "game_over": self.game_over, "victory": self.victory,
            "balls": [[b.ball_id, b.tier, round(b.x, 3), round(b.y, 3), b.frozen]
                      for b in sorted(self.balls, key=lambda x: x.ball_id)],
        }


def make_merge_sim(seed_str: str, cfg: dict[str, Any]) -> MergeSim:
    c = cfg if isinstance(cfg, dict) else {}
    return MergeSim(
        seed_str=str(seed_str),
        diff=str(c.get("diff") or "normal"),
        daily_mode=bool(c.get("daily_mode", False)),
        container=str(c.get("container") or "classic"),
        pure_mode=bool(c.get("pure_mode", False)),
        timed_mode=bool(c.get("timed_mode", False)),
        legacy_v2=bool(c.get("legacy_v2", False)),
        mutators=list(c.get("mutators") or ()),
        puzzle_idx=c.get("puzzle_idx"),
        mode=str(c.get("mode") or "") or None,
    )
