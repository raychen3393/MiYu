"""
游乐厅 3.0 通用每日 / 每周词条确定性生成器（零 Qt 依赖）。
所有抽选均使用 SHA-256 种子派生，保证局域网全员当天/当周抽到完全一致的规则词条组合。
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any, Sequence

from .determinism import DeterministicRNG, seed_hex


@dataclass(frozen=True)
class MutatorSpec:
    id: str
    name: str
    ico: str
    desc: str
    tags: tuple[str, ...] = ()
    incompatible: tuple[str, ...] = ()
    weight: float = 1.0
    params: dict[str, Any] = field(default_factory=dict)


def day_key(ts: float | None = None) -> str:
    d = _dt.date.today() if ts is None else _dt.date.fromtimestamp(ts)
    return d.isoformat()


def iso_week_key(ts: float | None = None) -> str:
    d = _dt.date.today() if ts is None else _dt.date.fromtimestamp(ts)
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def daily_challenge_seed(game_key: str, day: str | None = None, *, extra: str = "") -> str:
    dk = day or day_key()
    return f"{game_key}:daily:{dk}:{seed_hex('miyu-v3-daily', game_key, dk, extra)[:16]}"


def weekly_challenge_seed(game_key: str, week: str | None = None, *, extra: str = "") -> str:
    wk = week or iso_week_key()
    return f"{game_key}:weekly:{wk}:{seed_hex('miyu-v3-weekly', game_key, wk, extra)[:16]}"


def _conflicts(a: MutatorSpec, b: MutatorSpec) -> bool:
    if a.id == b.id:
        return True
    if b.id in a.incompatible or a.id in b.incompatible:
        return True
    # 带有 "exclusive:<group>" 标签的词条同组互斥
    ex_a = {t for t in a.tags if t.startswith("exclusive:")}
    if ex_a and ex_a.intersection(b.tags):
        return True
    return False


def select_mutators(
    game_key: str,
    period_key: str,
    pool: Sequence[MutatorSpec],
    count: int,
    *,
    salt: str = "default",
) -> list[MutatorSpec]:
    """从词条池中按确定性种子无冲突抽选 count 条词条。"""
    if count <= 0 or not pool:
        return []
    rng = DeterministicRNG("miyu-mutators-v3", game_key, period_key, salt)
    candidates = sorted(pool, key=lambda m: m.id)
    chosen: list[MutatorSpec] = []
    while len(chosen) < count and candidates:
        weights = [max(0.01, float(m.weight)) for m in candidates]
        pick = rng.choices(candidates, weights=weights, k=1)[0]
        chosen.append(pick)
        candidates = [m for m in candidates if not _conflicts(pick, m)]
    return chosen
