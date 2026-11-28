"""
游乐厅 3.0 通用确定性底座（严格零 Qt 依赖）：
  · 所有随机种子一律通过 hashlib.sha256 派生，彻底禁止使用 Python 内置 hash()
  · 固定时间步长 FixedTickRunner：1×/2× 倍速仅通过每帧推进整数 tick 数实现
  · 浮点量化与 canonical JSON 状态哈希：消除跨进程/跨机器末位浮点与字典顺序差异
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Any, Callable


def seed_hex(*parts: Any) -> str:
    """用 SHA-256 将任意参数序列派生为稳定十六进制摘要（跨进程、跨平台完全一致）。"""
    joined = "|".join(str(p) for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def seed_u64(*parts: Any) -> int:
    """用 SHA-256 派生 64 位无符号整数种子（严禁使用内置 hash()）。"""
    joined = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(joined.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def q6(val: float) -> float:
    """将浮点数稳定量化到 6 位小数（同时消除 -0.0）。"""
    r = round(float(val), 6)
    return 0.0 if r == 0.0 else r


def q4(val: float) -> float:
    """将浮点数稳定量化到 4 位小数（同时消除 -0.0）。"""
    r = round(float(val), 4)
    return 0.0 if r == 0.0 else r


def canonical_json(obj: Any) -> bytes:
    """确定性紧凑 JSON 编码（按 key 排序、无多余空白）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def state_hash(obj: Any) -> str:
    """计算任意可 JSON 序列化状态的 SHA-256 摘要（取前 16 字节 32 hex）。"""
    return hashlib.sha256(canonical_json(obj)).hexdigest()[:32]


class DeterministicRNG:
    """隔离的确定性随机数流，不触碰全局 random 状态，支持按标签派生互不干扰的子流。"""

    def __init__(self, *seed_parts: Any) -> None:
        self.seed_key: str = "|".join(str(p) for p in seed_parts)
        self.seed_int: int = seed_u64(*seed_parts)
        self._rng = random.Random(self.seed_int)

    def fork(self, *sub_parts: Any) -> DeterministicRNG:
        """派生独立子随机流（如纯视觉粒子流、区块生成流），不影响父流状态。"""
        return DeterministicRNG(self.seed_key, *sub_parts)

    def random(self) -> float:
        return self._rng.random()

    def uniform(self, a: float, b: float) -> float:
        return self._rng.uniform(a, b)

    def randint(self, a: int, b: int) -> int:
        return self._rng.randint(a, b)

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        if stop is None:
            return self._rng.randrange(start)
        return self._rng.randrange(start, stop, step)

    def choice(self, seq):
        return self._rng.choice(seq)

    def choices(self, population, weights=None, *, k: int = 1):
        return self._rng.choices(population, weights=weights, k=k)

    def sample(self, population, k: int):
        return self._rng.sample(population, k)

    def shuffle(self, seq: list) -> None:
        self._rng.shuffle(seq)


class FixedTickRunner:
    """固定步长推进器：把可变帧间隔 real_dt 累积为整数个固定逻辑 tick。"""

    def __init__(self, tick_rate: int = 30, max_ticks_per_frame: int = 10) -> None:
        self.tick_rate = max(1, int(tick_rate))
        self.dt = 1.0 / self.tick_rate
        self.max_ticks_per_frame = max(1, int(max_ticks_per_frame))
        self._accum: float = 0.0

    def reset(self) -> None:
        self._accum = 0.0

    def advance(
        self,
        real_dt: float,
        speed_mul: int,
        step_fn: Callable[[], bool | None],
    ) -> tuple[int, float]:
        """推进模拟。step_fn() 返回 False 时提前中止循环。返回 (本次执行的 tick 数, 渲染插值 alpha)。"""
        clamped = max(0.0, min(0.10, float(real_dt)))
        mul = max(1, int(speed_mul))
        self._accum += clamped * mul
        ran = 0
        limit = self.max_ticks_per_frame * mul
        while self._accum >= self.dt - 1e-12 and ran < limit:
            self._accum = max(0.0, self._accum - self.dt)
            ran += 1
            cont = step_fn()
            if cont is False:
                self._accum = 0.0
                break
        if self._accum > self.dt * 2.0:
            self._accum = self.dt
        alpha = max(0.0, min(1.0, self._accum / self.dt))
        return ran, alpha


class DeterministicSimBase:
    """游乐厅 3.0 纯逻辑模拟核心基类（零 Qt）。子类只需实现 _step_one_tick / _handle_action / snapshot_for_hash。"""

    GAME_KEY: str = "generic"

    def __init__(self, seed_str: str, tick_rate: int = 30, mode: str = "standard", cfg: dict | None = None) -> None:
        self.seed_str = str(seed_str)
        self.tick_rate = max(1, int(tick_rate))
        self.dt = 1.0 / self.tick_rate
        self.mode = str(mode)
        self.cfg: dict[str, Any] = dict(cfg or {})
        self.rng = DeterministicRNG(self.GAME_KEY, self.seed_str)
        self.tick: int = 0
        self.score: int = 0
        self.finished: bool = False
        self.actions_log: list[list[Any]] = []
        self._recording: bool = True

    def apply_action(self, op: str, args: Any = None, *, record: bool = True) -> bool:
        """执行一次玩家操作；成功时自动记录到当前 tick 的操作日志。"""
        ok = self._handle_action(op, args)
        if ok and record and self._recording:
            self.actions_log.append([self.tick, op, args])
        return bool(ok)

    def _handle_action(self, op: str, args: Any) -> bool:
        raise NotImplementedError

    def step_tick(self) -> bool:
        """推进 1 个确定性逻辑 tick；返回是否仍在运行。"""
        if self.finished:
            return False
        self.tick += 1
        self._step_one_tick()
        return not self.finished

    def _step_one_tick(self) -> None:
        raise NotImplementedError

    def snapshot_for_hash(self) -> dict[str, Any]:
        """返回用于确定性状态哈希的关键状态字典（不含视觉特效）。"""
        return {"tick": self.tick, "score": self.score, "finished": self.finished}

    def state_digest(self) -> str:
        return state_hash(self.snapshot_for_hash())
