"""萌宠骗子酒馆 · 每个玩家自己这边的状态(纯逻辑)。房主每次有变化就把这个人能看到的局面发过来,结算时核对房主有没有改牌。"""
from __future__ import annotations

from . import rules as R

PHASES = ("play", "reveal", "drink", "over")


class LiarClient:
    def __init__(self, info: dict, me: str, host: str, now: float = 0.0) -> None:
        self.me, self.host = me, host
        self.gid = str(info.get("gid") or "")[:24]
        self.s = R.clean_settings(info.get("s"))
        self.commit = str(info.get("commit") or "")[:64]
        rv = info.get("rv")
        self.rv = rv if type(rv) is int and 1 <= rv <= R.RULE_VERSION else 1   # 旧房主没有 rv:旧牌堆
        self.roster: list[dict] = []
        for r in info.get("roster") or []:
            if isinstance(r, dict) and isinstance(r.get("id"), str):
                pet = r.get("pet") if isinstance(r.get("pet"), dict) else {}
                self.roster.append({"id": r["id"], "nick": str(r.get("nick", "?"))[:20], "pet": pet})
        self.nicks = {r["id"]: r["nick"] for r in self.roster}
        self.seats = [r["id"] for r in self.roster]
        self.phase = "play"
        self.round = 0
        self.table = ""
        self.left = 0.0
        self.recv_at = now
        self.turn: str | None = None
        self.alive: set[str] = set(self.seats)
        self.gone: set[str] = set()
        self.cards: dict[str, int] = {}
        self.drunk: dict[str, int] = {p: 0 for p in self.seats}
        self.last: dict | None = None
        self.hand: list[str] = []
        self.log: list[dict] = []
        self.emo: list[dict] = []
        self.out: list[dict] = []
        self.rev: dict | None = None
        self.drink: dict | None = None
        self.over: dict | None = None
        self.verified: bool | None = None
        self.version = -1
        self.last_state = now
        self.states = 0
        # 核对用:每轮的出牌顺序和桌牌、自己发到的牌、翻开过的牌、喝过的杯
        self._rounds: dict[int, dict] = {}
        self._dealt: dict[int, list[str]] = {}
        self._reveals: dict[int, dict] = {}
        self._drinks: dict[tuple, dict] = {}

    def nick(self, pid) -> str:
        return self.nicks.get(pid, "?") if pid else "?"

    def pet(self, pid) -> dict:
        for r in self.roster:
            if r["id"] == pid:
                return r["pet"]
        return {}

    def apply_state(self, st: dict, now: float) -> bool:
        if not isinstance(st, dict):
            return False
        v = st.get("v")
        self.last_state = now
        if type(v) is not int or v < self.version:
            return False
        self.states += 1
        self.version = v
        if st.get("ph") in PHASES:
            self.phase = st["ph"]
        self.round = int(st.get("rd") or 0) if type(st.get("rd")) is int else self.round
        self.table = st.get("t") if st.get("t") in R.RANKS else self.table
        self.left = float(st.get("left") or 0)
        self.recv_at = now
        self.turn = st.get("turn") if isinstance(st.get("turn"), str) else None
        self.alive = {p for p in st.get("alive") or [] if isinstance(p, str)}
        self.gone = {p for p in st.get("gone") or [] if isinstance(p, str)}
        cards = st.get("cards") if isinstance(st.get("cards"), dict) else {}
        self.cards = {p: int(n) for p, n in cards.items() if isinstance(p, str) and type(n) is int}
        drunk = st.get("drunk") if isinstance(st.get("drunk"), dict) else {}
        self.drunk = {p: int(n) for p, n in drunk.items() if isinstance(p, str) and type(n) is int}
        last = st.get("last")
        self.last = last if isinstance(last, dict) and isinstance(last.get("by"), str) else None
        self.hand = [c for c in st.get("hand") or [] if c in R.CARD_ORDER][:R.HAND]
        self.log = [e for e in st.get("log") or [] if isinstance(e, dict)]
        self.emo = [e for e in st.get("emo") or [] if isinstance(e, dict) and isinstance(e.get("by"), str)]
        self.out = [o for o in st.get("out") or [] if isinstance(o, dict)]
        self.rev = st.get("rev") if isinstance(st.get("rev"), dict) else None
        self.drink = st.get("drink") if isinstance(st.get("drink"), dict) else None
        self._remember(st)
        if isinstance(st.get("over"), dict) and self.over is None:
            self.over = st["over"]
            self.verified = self.verify(str(self.over.get("seed") or ""))
        return True

    def phase_left(self, now: float) -> float:
        return max(0.0, self.left - (now - self.recv_at))

    # ---------------------------------------------------------------- 核对房主
    def _remember(self, st: dict) -> None:
        for e in self.log:
            k, r = e.get("k"), e.get("r")
            if type(r) is not int:
                continue
            if k == "round" and isinstance(e.get("o"), list) and e.get("t") in R.RANKS:
                self._rounds[r] = {"t": e["t"], "o": [p for p in e["o"] if isinstance(p, str)]}
            elif k == "reveal" and isinstance(e.get("by"), str) and isinstance(e.get("cards"), list):
                self._reveals[r] = e
            elif k == "drink" and isinstance(e.get("by"), str) and type(e.get("n")) is int:
                self._drinks[(r, e["by"])] = e
        if self.phase == "play" and len(self.hand) == R.HAND and self.round not in self._dealt:
            self._dealt[self.round] = list(self.hand)

    def verify(self, seed: str) -> bool | None:
        """结算时公开的种子能不能对上:开局指纹、每轮的牌和桌牌、翻开的牌、谁喝到辣椒。"""
        if not seed or not self.commit:
            return None
        if R.commit_of(self.gid, seed) != self.commit:
            return False
        for rd, info in self._rounds.items():
            hands, table = R.deal_round(seed, rd, info["o"], self.rv)
            if table != info["t"]:
                return False
            if rd in self._dealt and hands.get(self.me) != self._dealt[rd]:
                return False
            rev = self._reveals.get(rd)
            if rev is not None and not R.is_sub_multiset(rev["cards"], hands.get(rev["by"], [])):
                return False
        for (_rd, pid), d in self._drinks.items():
            if bool(d.get("chili")) != (d["n"] == R.chili_cup(seed, pid)):
                return False
        chili = (self.over or {}).get("chili")
        if isinstance(chili, dict):
            for pid, n in chili.items():
                if pid in self.seats and n != R.chili_cup(seed, pid):
                    return False
        return True
