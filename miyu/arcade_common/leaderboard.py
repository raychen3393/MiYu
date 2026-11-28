"""
游乐厅 3.0 通用局域网排行榜与回放验分框架（零 Qt 依赖）。
支持每日 / 每周 / 限时 / 无尽 / 自制图多榜管理，所有联机载荷携带协议版本 pv=1，
旧版本客户端遇到不认识事件安全忽略。
"""
from __future__ import annotations

import time
from typing import Any, Callable

from .determinism import DeterministicSimBase
from .replay import ReplayData, verify_replay

PROTO_VERSION = 1
MAX_BOARD_ENTRIES = 60


class ArcadeLeaderboardStore:
    """内存 + 序列化多榜仓库（按 game -> board_key -> peer_id 存每名玩家该榜最高分与回放）。"""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        # boards[game][board_key][peer_id] = entry dict
        self.boards: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
        if isinstance(data, dict):
            self.load_dict(data)

    def load_dict(self, data: dict[str, Any]) -> None:
        raw_b = data.get("boards") if isinstance(data, dict) else None
        if not isinstance(raw_b, dict):
            return
        for game, gmap in raw_b.items():
            if not isinstance(game, str) or not isinstance(gmap, dict):
                continue
            for bkey, bmap in gmap.items():
                if not isinstance(bkey, str) or not isinstance(bmap, dict):
                    continue
                for pid, entry in list(bmap.items())[:MAX_BOARD_ENTRIES]:
                    if isinstance(pid, str) and isinstance(entry, dict):
                        self.submit_entry(game, bkey, entry)

    def to_dict(self) -> dict[str, Any]:
        return {"pv": PROTO_VERSION, "boards": self.boards}

    def submit_entry(
        self,
        game: str,
        board_key: str,
        entry: dict[str, Any],
    ) -> bool:
        """写入/合并一条榜单记录（同一 peer_id 仅保留更高分；同分保留已验证或更早记录）。"""
        pid = str(entry.get("peer_id") or "")[:64]
        if not pid:
            return False
        score = max(0, int(entry.get("score", 0) or 0))
        clean = {
            "peer_id": pid,
            "nick": str(entry.get("nick") or "好友")[:20],
            "score": score,
            "detail": str(entry.get("detail") or "")[:48],
            "ts": int(entry.get("ts") or time.time()),
            "verified": str(entry.get("verified") or "pending"),  # pending | verified | failed
            "replay": str(entry.get("replay") or "")[:180_000],
            "meta": dict(entry.get("meta") or {}) if isinstance(entry.get("meta"), dict) else {},
        }
        gmap = self.boards.setdefault(str(game), {})
        bmap = gmap.setdefault(str(board_key), {})
        old = bmap.get(pid)
        if old is not None:
            if score < old["score"]:
                return False
            if score == old["score"] and old.get("verified") == "verified" and clean["verified"] != "verified":
                return False
        bmap[pid] = clean
        if len(bmap) > MAX_BOARD_ENTRIES:
            ordered = sorted(bmap.items(), key=lambda kv: (-kv[1]["score"], kv[1]["ts"]))[:MAX_BOARD_ENTRIES]
            gmap[str(board_key)] = dict(ordered)
        return True

    def ranked_rows(self, game: str, board_key: str) -> list[dict[str, Any]]:
        bmap = self.boards.get(str(game), {}).get(str(board_key), {})
        return sorted(bmap.values(), key=lambda e: (-e["score"], e["ts"]))

    def verify_board(
        self,
        game: str,
        board_key: str,
        sim_factory: Callable[[str, dict[str, Any]], DeterministicSimBase],
        *,
        limit: int = 10,
    ) -> int:
        """按需对榜单前 limit 条待验证记录执行确定性回放校验，返回本次完成校验的数量。"""
        rows = self.ranked_rows(game, board_key)
        checked = 0
        for row in rows:
            if checked >= limit:
                break
            if row.get("verified") != "pending":
                continue
            blob = row.get("replay") or ""
            if not blob:
                row["verified"] = "failed"
                checked += 1
                continue
            rep = ReplayData.decode_compact(blob)
            if rep is None or rep.game != game or rep.score != row["score"]:
                row["verified"] = "failed"
                checked += 1
                continue
            res = verify_replay(sim_factory, rep)
            row["verified"] = "verified" if res.get("verified") else "failed"
            checked += 1
        return checked

    def make_sync_payload(self, game: str, board_key: str, entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "pv": PROTO_VERSION,
            "game": str(game),
            "board": str(board_key),
            "entry": dict(entry),
        }

    def merge_sync_payload(self, payload: dict[str, Any]) -> bool:
        if not isinstance(payload, dict):
            return False
        pv = int(payload.get("pv", 0) or 0)
        if pv != PROTO_VERSION:
            return False
        game = payload.get("game")
        board = payload.get("board")
        entry = payload.get("entry")
        if not (isinstance(game, str) and isinstance(board, str) and isinstance(entry, dict)):
            return False
        # 收到远端提交一律先标记 pending，由本机按需复现回放后才能显示「✅ 已验证」
        incoming = dict(entry)
        incoming["verified"] = "pending"
        return self.submit_entry(game, board, incoming)
