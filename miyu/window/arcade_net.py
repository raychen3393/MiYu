"""
密语 · 「🎮 游乐厅 3.0」通用局域网排行榜与回放同步混入模块（挂载到现有局域网加密通道，零新 socket）。
特性：
  · 复用 miyu.arcade_common.leaderboard.ArcadeLeaderboardStore，同时支持合成大萌宠、云端跳跳乐等 3.0 小游戏的多榜存储与合并
  · 落盘至 AccountStore 的独立加密文件 arcade.bin（DPAPI + 可选启动密码），1.5s 防抖自动保存
  · 所有联机事件携带协议版本 pv=1（ac_lb_sub / ac_lb_req / ac_lb_sync），旧版本客户端安全忽略
  · 远端记录接收时标为 pending，打开排行榜时按需用本机纯逻辑模拟器复现回放验分
"""
from __future__ import annotations

import time
from typing import Any, Callable

from PySide6.QtCore import QObject, QTimer

from ..arcade_common.determinism import DeterministicSimBase
from ..arcade_common.leaderboard import ArcadeLeaderboardStore, PROTO_VERSION


# 4.5.6 已下线的小游戏（萌宠保卫战 td / 萌宠大战捣蛋怪 pvz）：本机榜单启动时清掉，好友发来的榜单直接丢弃，也不再发出去
RETIRED_ARCADE_GAMES: frozenset[str] = frozenset({"td", "pvz"})


def _default_sim_factory(game: str) -> Callable[[str, dict[str, Any]], DeterministicSimBase] | None:
    if game == "merge":
        from ..merge.merge_sim import make_merge_sim
        return make_merge_sim
    if game == "cloud":
        from ..cloud_core import make_cloud_sim
        return make_cloud_sim
    return None


class ArcadeNetMixin:
    """挂载在 MainWindow.TOPICS 中的游乐厅 3.0 局域网排行榜同步混入类。"""

    def _init_arcade(self) -> None:
        st = getattr(self, "store", None)
        raw = st.load_arcade() if (st is not None and hasattr(st, "load_arcade")) else {}
        self.arcade_lb = ArcadeLeaderboardStore(raw)
        self._arcade_dirty = False
        purged = False
        for g in RETIRED_ARCADE_GAMES:
            if self.arcade_lb.boards.pop(g, None) is not None:
                purged = True
        self._arcade_sim_factories: dict[str, Callable[[str, dict[str, Any]], DeterministicSimBase]] = {}
        self._arcade_lb_listeners: list[Callable[[str, str], None]] = []
        self._arcade_live_listeners: list[Callable[[str, str, dict[str, Any]], None]] = []
        self._arcade_sync_last: dict[str, float] = {}

        self._arcade_save_timer = QTimer(self if isinstance(self, QObject) else None)
        self._arcade_save_timer.setSingleShot(True)
        self._arcade_save_timer.setInterval(1500)
        self._arcade_save_timer.timeout.connect(self.arcade_flush_save)
        if purged:
            self.arcade_mark_dirty()

    def register_arcade_sim_factory(
        self,
        game: str,
        factory: Callable[[str, dict[str, Any]], DeterministicSimBase],
    ) -> None:
        self._arcade_sim_factories[str(game)] = factory

    def _get_arcade_sim_factory(self, game: str) -> Callable[[str, dict[str, Any]], DeterministicSimBase] | None:
        return self._arcade_sim_factories.get(str(game)) or _default_sim_factory(str(game))

    def arcade_mark_dirty(self, immediate: bool = False) -> None:
        self._arcade_dirty = True
        if immediate:
            self._arcade_save_timer.stop()
            self.arcade_flush_save()
        else:
            self._arcade_save_timer.start()

    def arcade_flush_save(self) -> None:
        if not self._arcade_dirty:
            return
        self._arcade_dirty = False
        st = getattr(self, "store", None)
        if st is not None and hasattr(st, "save_arcade"):
            st.save_arcade(self.arcade_lb.to_dict())

    def _save_arcade(self) -> dict:
        self.arcade_flush_save()
        return {}

    def _arcade_online_peer_ids(self) -> list[str]:
        me_id = str(getattr(self, "me", {}).get("id") or "")
        peers = getattr(self, "peers", None) or {}
        return [
            pid for pid, p in peers.items()
            if isinstance(p, dict) and p.get("online") and pid != me_id
        ]

    def _arcade_send_dm(self, peer_id: str, ev_name: str, payload: dict[str, Any]) -> bool:
        core = getattr(self, "core", None)
        if core is None or not peer_id:
            return False
        try:
            return bool(core.send_event("dm", peer_id, ev_name, payload))
        except Exception:                               # noqa: BLE001
            return False

    def submit_arcade_score(
        self,
        game: str,
        board_key: str,
        score: int,
        *,
        detail: str = "",
        replay_blob: str = "",
        meta: dict[str, Any] | None = None,
        verified: str = "verified",
    ) -> bool:
        """提交本机一局成绩到局域网排行榜并向所有在线好友广播（带 pv=1）。"""
        me = getattr(self, "me", {}) or {}
        pid = str(me.get("id") or "local")
        nick = str(me.get("nick") or "我")[:20]
        entry = {
            "peer_id": pid,
            "nick": nick,
            "score": max(0, int(score)),
            "detail": str(detail)[:48],
            "ts": int(time.time()),
            "verified": verified if replay_blob else "pending",
            "replay": str(replay_blob or "")[:180_000],
            "meta": dict(meta or {}),
        }
        changed = self.arcade_lb.submit_entry(game, board_key, entry)
        if changed:
            self.arcade_mark_dirty()
            payload = self.arcade_lb.make_sync_payload(game, board_key, entry)
            for peer_id in self._arcade_online_peer_ids():
                self._arcade_send_dm(peer_id, "ac_lb_sub", payload)
            self._notify_arcade_lb(game, board_key)
        return changed

    def arcade_board_rows(self, game: str, board_key: str) -> list[dict[str, Any]]:
        return self.arcade_lb.ranked_rows(game, board_key)

    def verify_arcade_board(
        self,
        game: str,
        board_key: str,
        sim_factory: Callable[[str, dict[str, Any]], DeterministicSimBase] | None = None,
        *,
        limit: int = 10,
    ) -> int:
        """按需用确定性模拟核心对榜单前 limit 条待验回放进行验分。"""
        fac = sim_factory or self._get_arcade_sim_factory(game)
        if fac is None:
            return 0
        checked = self.arcade_lb.verify_board(game, board_key, fac, limit=limit)
        if checked > 0:
            self.arcade_mark_dirty()
            self._notify_arcade_lb(game, board_key)
        return checked

    def request_arcade_sync(self, target_peer: str | None = None) -> None:
        peers = [target_peer] if target_peer else self._arcade_online_peer_ids()
        for pid in peers:
            if pid:
                self._arcade_send_dm(pid, "ac_lb_req", {"pv": PROTO_VERSION})

    def _peer_online_arcade(self, pid: str) -> None:
        now = time.monotonic()
        if now - self._arcade_sync_last.get(pid, 0.0) < 15.0:
            return
        self._arcade_sync_last[pid] = now
        self._arcade_send_dm(pid, "ac_lb_req", {"pv": PROTO_VERSION})

    def _collect_sync_items(self, *, max_items: int = 24) -> list[dict[str, Any]]:
        """打包最近活跃的前 max_items 条榜单记录供对等节点增量合并。"""
        raw: list[tuple[int, str, str, dict[str, Any]]] = []
        for game, gmap in self.arcade_lb.boards.items():
            if game in RETIRED_ARCADE_GAMES:
                continue
            for bkey, bmap in gmap.items():
                for entry in bmap.values():
                    raw.append((int(entry.get("ts", 0)), game, bkey, entry))
        raw.sort(key=lambda x: -x[0])
        out: list[dict[str, Any]] = []
        for _ts, game, bkey, entry in raw[:max_items]:
            out.append(self.arcade_lb.make_sync_payload(game, bkey, entry))
        return out

    def broadcast_arcade_live(self, ev_name: str, payload: dict[str, Any]) -> int:
        """向所有在线好友广播轻量联机实时事件（同种对决快照 / 捣蛋冰球 / 云端竞速坐标，强制携带 pv=1）。"""
        pkt = dict(payload)
        pkt["pv"] = PROTO_VERSION
        me = getattr(self, "me", {}) or {}
        pkt.setdefault("nick", str(me.get("nick") or "好友")[:20])
        sent = 0
        for peer_id in self._arcade_online_peer_ids():
            if self._arcade_send_dm(peer_id, ev_name, pkt):
                sent += 1
        return sent

    def _ev_arcade(self, d: dict, name: str, data: dict) -> None:
        if not isinstance(data, dict):
            return
        if int(data.get("pv", 0) or 0) != PROTO_VERSION:
            return
        pid = d.get("peer")
        if name in ("mg_duel_snap", "mg_duel_ice", "cl_race_pos"):
            for cb in list(self._arcade_live_listeners):
                try:
                    cb(str(pid or ""), name, data)
                except Exception:                       # noqa: BLE001
                    pass
            return
        if name == "ac_lb_sub":
            if str(data.get("game") or "") in RETIRED_ARCADE_GAMES:
                return
            if self.arcade_lb.merge_sync_payload(data):
                self.arcade_mark_dirty()
                self._notify_arcade_lb(str(data.get("game") or ""), str(data.get("board") or ""))
        elif name == "ac_lb_req":
            if isinstance(pid, str) and pid:
                items = self._collect_sync_items(max_items=24)
                if items:
                    self._arcade_send_dm(pid, "ac_lb_sync", {"pv": PROTO_VERSION, "items": items})
        elif name == "ac_lb_sync":
            items = data.get("items")
            if not isinstance(items, list):
                return
            touched: set[tuple[str, str]] = set()
            for it in items[:40]:
                if not isinstance(it, dict) or str(it.get("game") or "") in RETIRED_ARCADE_GAMES:
                    continue
                if self.arcade_lb.merge_sync_payload(it):
                    touched.add((str(it.get("game") or ""), str(it.get("board") or "")))
            if touched:
                self.arcade_mark_dirty()
                for g, bk in touched:
                    self._notify_arcade_lb(g, bk)

    def _notify_arcade_lb(self, game: str, board_key: str) -> None:
        for cb in list(self._arcade_lb_listeners):
            try:
                cb(game, board_key)
            except Exception:                           # noqa: BLE001
                pass
