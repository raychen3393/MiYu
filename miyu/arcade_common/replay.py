"""
游乐厅 3.0 通用回放录制、RLE 压缩、倍速播放与确定性验分（零 Qt 依赖）。
"""
from __future__ import annotations

import json
import zlib
import base64
from dataclasses import dataclass, field
from typing import Any, Callable

from .determinism import DeterministicSimBase

REPLAY_VERSION = 1


def compress_rle_actions(actions: list[list[Any]]) -> list[list[Any]]:
    """对连续重复按键类操作做轻量游程编码（普通稀疏操作保持 [tick, op, args] 原样）。"""
    out: list[list[Any]] = []
    for item in actions:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        tick = int(item[0])
        op = str(item[1])
        args = item[2] if len(item) > 2 else None
        if out and out[-1][1] == op and out[-1][2] == args and op.startswith("hold_"):
            prev = out[-1]
            span = prev[3] if len(prev) > 3 else 1
            if prev[0] + span == tick:
                if len(prev) == 3:
                    prev.append(2)
                else:
                    prev[3] = span + 1
                continue
        out.append([tick, op, args])
    return out


def expand_rle_actions(actions: list[list[Any]]) -> list[list[Any]]:
    """展开 RLE 压缩的操作日志，保证按 tick 升序。"""
    out: list[list[Any]] = []
    for item in actions or []:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        tick = int(item[0])
        op = str(item[1])
        args = item[2] if len(item) > 2 else None
        span = int(item[3]) if len(item) > 3 else 1
        for i in range(max(1, span)):
            out.append([tick + i, op, args])
    out.sort(key=lambda x: x[0])
    return out


@dataclass
class ReplayData:
    game: str
    mode: str
    seed: str
    cfg: dict[str, Any] = field(default_factory=dict)
    actions: list[list[Any]] = field(default_factory=list)
    score: int = 0
    ticks: int = 0
    state_hash: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
    v: int = REPLAY_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": int(self.v),
            "game": str(self.game),
            "mode": str(self.mode),
            "seed": str(self.seed),
            "cfg": dict(self.cfg),
            "actions": compress_rle_actions(self.actions),
            "score": int(self.score),
            "ticks": int(self.ticks),
            "hash": str(self.state_hash),
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ReplayData | None:
        if not isinstance(d, dict):
            return None
        v = int(d.get("v", 0) or 0)
        if v != REPLAY_VERSION:
            return None
        game = str(d.get("game") or "")
        seed = str(d.get("seed") or "")
        if not game or not seed:
            return None
        return cls(
            v=v,
            game=game,
            mode=str(d.get("mode") or "standard"),
            seed=seed,
            cfg=dict(d.get("cfg") or {}) if isinstance(d.get("cfg"), dict) else {},
            actions=expand_rle_actions(d.get("actions") or []),
            score=max(0, int(d.get("score", 0) or 0)),
            ticks=max(0, int(d.get("ticks", 0) or 0)),
            state_hash=str(d.get("hash") or ""),
            meta=dict(d.get("meta") or {}) if isinstance(d.get("meta"), dict) else {},
        )

    def encode_compact(self) -> str:
        """zlib + base64 紧凑编码（供局域网排行榜/战绩卡携带）。"""
        raw = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return base64.b64encode(zlib.compress(raw, level=6)).decode("ascii")

    @classmethod
    def decode_compact(cls, blob: str, *, max_bytes: int = 256 * 1024) -> ReplayData | None:
        try:
            comp = base64.b64decode(blob.encode("ascii"), validate=True)
            if len(comp) > max_bytes:
                return None
            raw = zlib.decompress(comp)
            if len(raw) > max_bytes * 4:
                return None
            return cls.from_dict(json.loads(raw.decode("utf-8")))
        except Exception:
            return None


def export_replay(sim: DeterministicSimBase, meta: dict[str, Any] | None = None) -> ReplayData:
    """从已完成或进行中的确定性模拟核心导出标准回放包。"""
    return ReplayData(
        game=sim.GAME_KEY,
        mode=sim.mode,
        seed=sim.seed_str,
        cfg=dict(sim.cfg),
        actions=[list(a) for a in sim.actions_log],
        score=int(sim.score),
        ticks=int(sim.tick),
        state_hash=sim.state_digest(),
        meta=dict(meta or {}),
    )


class ReplayPlayer:
    """确定性回放播放器（支持 1× / 2× / 4× 倍速与暂停，供任意游戏画布渲染）。"""

    def __init__(self, sim: DeterministicSimBase, replay: ReplayData) -> None:
        self.sim = sim
        self.sim._recording = False
        self.replay = replay
        self.actions = expand_rle_actions(replay.actions)
        self._cursor = 0
        self.speed_mul = 1
        self.paused = False

    @property
    def done(self) -> bool:
        return self.sim.finished or (self.replay.ticks > 0 and self.sim.tick >= self.replay.ticks)

    @property
    def progress(self) -> float:
        if self.replay.ticks <= 0:
            return 1.0 if self.done else 0.0
        return max(0.0, min(1.0, self.sim.tick / self.replay.ticks))

    def step_one_tick(self) -> bool:
        """推进 1 帧回放：先应用当前 tick 之前的所有操作，再步进模拟。"""
        if self.done:
            return False
        cur_t = self.sim.tick
        while self._cursor < len(self.actions) and self.actions[self._cursor][0] <= cur_t:
            _t, op, args = self.actions[self._cursor]
            self.sim.apply_action(op, args, record=False)
            self._cursor += 1
        if self.sim.finished:
            return False
        self.sim.step_tick()
        # 消费恰好落在新 tick 上的尾部指令
        if self.replay.ticks > 0 and self.sim.tick >= self.replay.ticks:
            while self._cursor < len(self.actions) and self.actions[self._cursor][0] <= self.sim.tick:
                _t, op, args = self.actions[self._cursor]
                self.sim.apply_action(op, args, record=False)
                self._cursor += 1
        return not self.done

    def run_to_end(self, *, max_ticks: int = 180_000) -> dict[str, Any]:
        cap = min(max_ticks, max(self.replay.ticks + 60, 1)) if self.replay.ticks > 0 else max_ticks
        steps = 0
        while not self.done and steps < cap:
            self.step_one_tick()
            steps += 1
        return {
            "ticks": self.sim.tick,
            "score": int(self.sim.score),
            "hash": self.sim.state_digest(),
            "finished": self.sim.finished,
        }


def verify_replay(
    sim_factory: Callable[[str, dict[str, Any]], DeterministicSimBase],
    replay_obj: ReplayData | dict[str, Any],
    *,
    max_ticks: int = 180_000,
) -> dict[str, Any]:
    """用本地纯逻辑模拟核心复现回放并核验分数与终态哈希。"""
    rep = replay_obj if isinstance(replay_obj, ReplayData) else ReplayData.from_dict(replay_obj)
    if rep is None:
        return {"ok": False, "verified": False, "reason": "invalid_replay_format", "replayed_score": 0, "replayed_hash": ""}
    if rep.ticks > max_ticks:
        return {"ok": False, "verified": False, "reason": "replay_too_long", "replayed_score": 0, "replayed_hash": ""}
    try:
        sim = sim_factory(rep.seed, dict(rep.cfg))
        player = ReplayPlayer(sim, rep)
        res = player.run_to_end(max_ticks=max_ticks)
    except Exception as exc:
        return {"ok": False, "verified": False, "reason": f"sim_error:{exc}", "replayed_score": 0, "replayed_hash": ""}

    score_ok = (res["score"] == rep.score)
    hash_ok = (not rep.state_hash) or (res["hash"] == rep.state_hash)
    verified = bool(score_ok and hash_ok)
    reason = "ok" if verified else ("score_mismatch" if not score_ok else "hash_mismatch")
    return {
        "ok": True,
        "verified": verified,
        "reason": reason,
        "replayed_score": res["score"],
        "replayed_hash": res["hash"],
    }
