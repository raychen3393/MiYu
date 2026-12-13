"""
密语 · 萌宠骗子酒馆的排行榜与段位(主窗口的功能模块,4.7.1)。数据格式、验签、段位和榜单在 liar/rank.py。

名片  每局真人局结束后,把自己签好名的酒馆名片(lr_card)发给在线的好友;有人上线时把我的名片和我手上
      别人的名片一起转给他,所以不在线的人也上榜(标注多久前)。旧版本不认识 lr_card,直接忽略,不影响同桌。
段位  每局真人局结束时在自己电脑上算:名次 = 赢家第一,然后按出局顺序倒着排;对手的积分取他们名片上的(没有按 1000)。
      人机局、观战、牌序校验失败的局、和房主断开的局都不算。
防作弊 名片里有我也在场的局,赢没赢和我自己记的对不上 → 标可疑,不参与排名(见 liar/rank.py)。
"""
from __future__ import annotations

import time

from ..liar import rank as RK

BATCH = 60                    # 上线同步一次最多转 60 张名片
STALE_DAYS = 30               # 不在线、超过 30 天没更新的名片不上榜


class LiarRankMixin:
    """骗子酒馆排行榜:名片收发、段位结算、榜单数据。由 LiarMixin 的钩子调用。"""

    # ---------------------------------------------------------------- 钩子(LiarMixin 里调用)
    def _lrk_init(self) -> None:
        self.lr_cards: dict[str, dict] = {}
        self.lr_flags: dict[str, bool] = {}
        self.lr_last_rank: dict | None = None             # 刚结束那局的段位变化,结算界面显示
        self._lrk_pre: tuple[str, dict[str, int]] = ("", {})   # (局号, 开局时每个真人的积分)

    def _lrk_restore(self, acct: dict) -> None:
        d = acct.get("lrank") if isinstance(acct, dict) else None
        if not isinstance(d, dict):
            return
        now_ms = int(time.time() * 1000)
        me = self.me.get("id", "")
        for raw in (d.get("cards") or [])[:RK.MAX_CARDS]:
            if isinstance(raw, dict) and raw.get("id") != me:
                RK.accept(self.lr_cards, self.lr_flags, raw, now_ms)
        for pid in d.get("sus") or []:
            if isinstance(pid, str) and pid in self.lr_cards:
                self.lr_flags[pid] = True

    def _lrk_save(self) -> dict:
        me = self.me.get("id", "")
        return {"lrank": {"cards": [c for pid, c in self.lr_cards.items() if pid != me],
                          "sus": [pid for pid, v in self.lr_flags.items() if v and pid in self.lr_cards]}}

    def _lrk_peer_online(self, pid: str) -> None:
        """有人上线:把我的名片和我手上别人的名片转给他。"""
        cs = []
        mine = self.lrk_my_card()
        if mine is not None:
            cs.append(mine)
        others = sorted((c for k, c in self.lr_cards.items() if k != pid and not self.lr_flags.get(k)),
                        key=lambda c: -c["ts"])[:BATCH]
        cs += others
        if cs:
            self._lr_send(pid, "lr_card", {"cs": cs})

    # ---------------------------------------------------------------- 我的名片
    def _lrk_growth(self):
        g = getattr(self, "pet_growth", None)
        return g if g is not None and isinstance(getattr(g, "liar_stats", None), dict) else None

    def lrk_my_stats(self) -> dict:
        g = self._lrk_growth()
        return dict(g.liar_stats) if g is not None else {}

    def lrk_my_card(self, sign: bool = True) -> dict | None:
        """我的酒馆名片;没打过真人局返回 None。"""
        g = self._lrk_growth()
        me = self.me.get("id", "")
        if g is None or not me or g.liar_stats.get("games", 0) <= 0:
            return None
        hat = bool(g.is_unlocked("tavern_hat")) if hasattr(g, "is_unlocked") else False
        pet = getattr(self, "pet", None)
        card = RK.make_card(me, self.me.get("nick", ""), getattr(pet, "species", "cat"), getattr(g, "name", ""),
                            hat, g.liar_stats, getattr(g, "liar_week", ""), getattr(g, "liar_recent", []))
        if sign:
            try:
                card = RK.sign_card(card, self.core.identity)
            except Exception:                            # noqa: BLE001
                pass
        return card

    def lrk_broadcast(self) -> None:
        """打完一局:把新名片发给所有在线的好友。"""
        card = self.lrk_my_card()
        if card is None:
            return
        me = self.me.get("id", "")
        for pid, p in list(self.peers.items())[:200]:
            if pid != me and p.get("online"):
                self._lr_send(pid, "lr_card", {"cs": [card]})

    def lrk_witness(self) -> dict[str, str]:
        """我自己在场的局:{局号: 赢家 id}(结算时房主公开了种子,大家都核对过)。"""
        g = self._lrk_growth()
        out = {}
        for x in getattr(g, "liar_recent", []) or []:
            if x.get("g") and x.get("wi"):
                out[x["g"]] = x["wi"]
        return out

    # ---------------------------------------------------------------- 收名片
    def _lr_ev_card(self, pid: str, data: dict) -> None:
        cs = data.get("cs")
        if not isinstance(cs, list):
            return
        me = self.me.get("id", "")
        witness = self.lrk_witness()
        got = False
        for raw in cs[:BATCH + 1]:
            if not isinstance(raw, dict) or raw.get("id") == me:
                continue
            if RK.accept(self.lr_cards, self.lr_flags, raw, witness=witness) is not None:
                got = True
        if got:
            win = getattr(self, "lr_win", None)
            if win is not None and self._lr_win_alive() and win.current() == "rank":
                win.pages["rank"].refresh()

    # ---------------------------------------------------------------- 段位结算
    def lrk_rating_of(self, pid: str) -> int:
        if pid == self.me.get("id", ""):
            return int(self.lrk_my_stats().get("rating", RK.START_RATING))
        c = self.lr_cards.get(pid)
        if c is None or self.lr_flags.get(pid):
            return RK.START_RATING
        return c["r"]

    def _lrk_snapshot(self, c) -> None:
        """开局时记下每个真人的积分。结算时用这份,不受打完后先到的别人新名片影响(大家算的才对得上)。"""
        if c is None or c.watch:
            return
        self._lrk_pre = (c.gid, {p: self.lrk_rating_of(p) for p in c.seats if p not in c.bots})

    def lrk_game_result(self, c) -> dict:
        """一局真人局结束:按开局时的积分算出这局的积分变化(还没写进战绩)。"""
        humans = [p for p in c.seats if p not in c.bots]
        o = c.over or {}
        order = RK.placement(o.get("win"), c.out, humans)
        pre = self._lrk_pre[1] if self._lrk_pre[0] == c.gid else {}
        ratings = {p: pre[p] if p in pre else self.lrk_rating_of(p) for p in humans}
        return {"order": order, "delta": RK.elo_delta(c.me, order, ratings) if len(humans) >= 2 else 0}

    # ---------------------------------------------------------------- 榜单
    def lrk_rows(self, kind: str) -> list[dict]:
        me = self.me.get("id", "")
        cards = dict(self.lr_cards)
        mine = self.lrk_my_card(sign=False)
        if mine is not None:
            cards[me] = mine
        else:
            cards.pop(me, None)
        online = {pid for pid, p in self.peers.items() if p.get("online")} | {me}
        cut = int((time.time() - STALE_DAYS * 86400) * 1000)
        keep = {pid: c for pid, c in cards.items() if pid in online or c["ts"] >= cut}
        rows = RK.standings(keep, kind, flags=self.lr_flags)
        for r in rows:
            r["online"] = r["id"] in online
            r["me"] = r["id"] == me
        return rows

    def lrk_sus_count(self) -> int:
        return sum(1 for pid, v in self.lr_flags.items() if v and pid in self.lr_cards)
