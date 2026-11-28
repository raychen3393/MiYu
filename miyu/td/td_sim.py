"""
《🥕 萌宠保卫战 3.0》纯确定性模拟核心（严格零 Qt 依赖、零全局 random、零墙钟时间）。
特性：
  · 固定步长 TICK_RATE = 30 tick/s；1×/2× 倍速仅通过每帧推进整数 tick 实现
  · 所有实体按稳定整数 id / 网格坐标排序迭代，位置与数值经 q6/q4 量化，跨进程/跨电脑 100% 一致
  · 支持 legacy_v2=True 回归测试模式（完整还原 2.0 规则）与 3.0 完整规则：
      8 项平衡修正、8 种炮塔 × 16 个 Lv.3 分支进化、8 组相邻羁绊（每塔上限 2 个）、
      控制递减 & Boss 受控减半、路径蜂蜜熊陷阱与补充、效率导向综合评分
  · 向渲染层输出结构化 events 队列（伤害数字、暴击、闪白、连杀、Boss 慢动作、金币飞入、震屏、音效）
"""
from __future__ import annotations

import math
from typing import Any

from ..arcade_common.determinism import DeterministicSimBase, q4, q6
from . import td_config as CFG


class TDSim(DeterministicSimBase):
    """《萌宠保卫战 3.0》无界面确定性塔防模拟核心。"""

    GAME_KEY = "td"
    W = CFG.COLS * CFG.TILE
    H = CFG.HUD_H + CFG.ROWS * CFG.TILE

    def __init__(
        self,
        seed_str: str = "default",
        *,
        map_idx: int = 0,
        diff: str = "normal",
        endless: bool = False,
        daily_mode: bool = False,
        legacy_v2: bool = False,
        mutators: list[str] | tuple[str, ...] | None = None,
        mode: str | None = None,
        custom_map: dict[str, Any] | None = None,
    ) -> None:
        self.map_idx = int(map_idx) % len(CFG.TD_MAPS)
        self.diff = diff if diff in CFG.TD_DIFF_CFG else "normal"
        self.endless = bool(endless)
        self.daily_mode = bool(daily_mode)
        self.legacy_v2 = bool(legacy_v2)
        self.mutators: list[str] = [str(m) for m in (mutators or []) if str(m) in CFG.TD_MUTATOR_BY_ID]
        self._mut_set: set[str] = set(self.mutators)
        self.custom_map: dict[str, Any] | None = None
        if isinstance(custom_map, dict):
            ok_cm, _err_cm, norm_cm = CFG.validate_custom_map(custom_map)
            if ok_cm and norm_cm is not None:
                self.custom_map = norm_cm
        run_mode = mode or ("custom" if self.custom_map else ("daily" if self.daily_mode else ("endless" if self.endless else "standard")))
        cfg_dict: dict[str, Any] = {
            "map_idx": self.map_idx,
            "diff": self.diff,
            "endless": self.endless,
            "daily_mode": self.daily_mode,
            "legacy_v2": self.legacy_v2,
            "mutators": list(self.mutators),
        }
        if self.custom_map is not None:
            cfg_dict["custom_map"] = {
                "v": 1,
                "name": self.custom_map["name"],
                "theme": self.custom_map["theme"],
                "waypoints": self.custom_map["waypoints"],
                "obstacles": self.custom_map["obstacles"],
            }
        super().__init__(
            seed_str=seed_str,
            tick_rate=CFG.TICK_RATE,
            mode=run_mode,
            cfg=cfg_dict,
        )
        self._next_eid: int = 1
        self.events: list[dict[str, Any]] = []
        self.collect_events: bool = True

        self.victory: bool = False
        self.game_over: bool = False
        self.running: bool = True

        self.gold: int = 0
        self.hearts: int = 10
        self.max_hearts: int = 10
        self.wave: int = 0
        self.max_waves: int = CFG.MAX_WAVES
        self.kills: int = 0
        self.normal_kills: int = 0
        self.elite_kills: int = 0
        self.boss_kills: int = 0
        self.cleared_obs: int = 0
        self.ult_uses: int = 0
        self.kill_streak: int = 0
        self.max_kill_streak: int = 0
        self._streak_timer: float = 0.0

        self.path_pts: list[tuple[float, float]] = []
        self.path_tiles: set[tuple[int, int]] = set()
        self.spawn_tile: tuple[int, int] = (0, 0)
        self.home_tile: tuple[int, int] = (0, 0)

        self.towers: dict[tuple[int, int], dict[str, Any]] = {}
        self.synergy_links: list[tuple[tuple[int, int], tuple[int, int], str]] = []
        self.synergies_activated: set[str] = set()
        self.obstacles: dict[tuple[int, int], dict[str, Any]] = {}
        self.enemies: list[dict[str, Any]] = []
        self.bullets: list[dict[str, Any]] = []
        self.zones: list[dict[str, Any]] = []  # 熔岩狐留下的持续火圈
        self._spawn_q: list[dict[str, Any]] = []
        self._spawn_cd: float = 0.0
        self._wave_gap: float = 1.6

        self.focus_id: int | None = None
        self.freeze_cd: float = 0.0
        self.freeze_left: float = 0.0
        self.rage_cd: float = 0.0
        self.rage_left: float = 0.0
        self.chest_haste_left: float = 0.0

        # 第二期：无尽 Roguelike 强化卡与怪物图鉴遭遇记录
        self.roguelike_cards: list[str] = []
        self.pending_cards: list[str] = []
        self._card_counts: dict[str, int] = {}
        self.monsters_seen: set[str] = set()

        # 平衡模拟器遥测数据
        self.damage_by_tower: dict[str, float] = {t["id"]: 0.0 for t in CFG.TD_TOWERS}
        self.built_by_tower: dict[str, int] = {t["id"]: 0 for t in CFG.TD_TOWERS}
        self.capy_gold_total: int = 0

        self._init_map_state()

    def card_count(self, cid: str) -> int:
        return self._card_counts.get(cid, 0)

    def is_tower_banned(self, tid: str) -> bool:
        return f"ban_{tid}" in self._mut_set

    def build_cost(self, tid: str) -> int:
        base = CFG.TD_TOWER_BY_ID[tid]["cost"]
        disc = min(0.36, 0.12 * self.card_count("discount_up"))
        return max(10, int(round(base * (1.0 - disc))))

    def upgrade_cost(self, tw: dict[str, Any]) -> int:
        spec = CFG.TD_TOWER_BY_ID[tw["id"]]
        base = spec["up"][tw["lv"] - 1]
        mul = 1.15 if "overclock" in self._mut_set else 1.0
        disc = min(0.36, 0.12 * self.card_count("discount_up"))
        return max(10, int(round(base * mul * (1.0 - disc))))

    def refill_cost(self, tw: dict[str, Any]) -> int:
        base = int(CFG.tower_stat(tw, "refill", 35))
        if self.card_count("bear_master") > 0:
            base = max(10, base // 2)
        return base

    def _alloc_id(self) -> int:
        eid = self._next_eid
        self._next_eid += 1
        return eid

    def _emit(self, _ev_type: str, /, **kw: Any) -> None:
        if self.collect_events:
            ev = {"type": _ev_type}
            ev.update(kw)
            self.events.append(ev)

    def drain_events(self) -> list[dict[str, Any]]:
        if not self.events:
            return []
        out = self.events
        self.events = []
        return out

    def active_map_spec(self) -> dict[str, Any]:
        return self.custom_map if self.custom_map is not None else CFG.TD_MAPS[self.map_idx]

    def _init_map_state(self) -> None:
        dcfg = CFG.TD_DIFF_CFG[self.diff]
        mp = self.active_map_spec()
        raw_wps = [(int(c), int(r)) for c, r in mp["waypoints"]]
        wps = list(reversed(raw_wps)) if "mirror_day" in self._mut_set else raw_wps
        self.path_pts = [CFG.tile_center(c, r) for c, r in wps]
        self.path_tiles = CFG.expand_path_tiles(wps)
        self.spawn_tile = tuple(wps[0])
        self.home_tile = tuple(wps[-1])

        self.towers.clear()
        self.synergy_links.clear()
        self.obstacles.clear()
        for c, r, orig_kind in mp["obstacles"]:
            if (c, r) in self.path_tiles:
                continue
            kind = "chest" if "chest_rain" in self._mut_set else orig_kind
            oc = CFG.OBSTACLE_CFG[kind]
            hp = float(oc["hp"]) * (1.30 if "chest_rain" in self._mut_set else 1.0)
            x, y = CFG.tile_center(c, r)
            self.obstacles[(c, r)] = {
                "eid": self._alloc_id(), "col": c, "row": r, "kind": kind,
                "hp": hp, "max_hp": hp, "gold": int(oc["gold"]),
                "x": x, "y": y, "is_obs": True, "flash_t": 0.0,
            }

        gold0 = int(dcfg["gold"])
        if "poor_day" in self._mut_set:
            gold0 = max(80, int(round(gold0 * 0.70)))
        if "rich_start" in self._mut_set:
            gold0 += 140
        self.gold = gold0
        hearts0 = 1 if "glass_cannon" in self._mut_set else int(dcfg["hearts"])
        self.hearts = self.max_hearts = hearts0
        self._wave_gap = 1.6
        self.score = 0

    # ---------------------------------------------------------------- 合法建造 / 羁绊预览
    def can_build_at(self, tile: tuple[int, int], tid: str) -> bool:
        if not self.running or self.game_over or self.victory:
            return False
        if self.is_tower_banned(tid):
            return False
        spec = CFG.TD_TOWER_BY_ID.get(tid)
        if spec is None:
            return False
        c, r = tile
        if not (0 <= c < CFG.COLS and 0 <= r < CFG.ROWS):
            return False
        if tile in self.towers or tile in self.obstacles:
            return False
        place = spec.get("place", "grass")
        if place == "path":
            if tile not in self.path_tiles:
                return False
            if tile == self.spawn_tile or tile == self.home_tile:
                return False
        else:
            if tile in self.path_tiles:
                return False
        return True

    def preview_synergies(self, tile: tuple[int, int], tid: str) -> list[tuple[tuple[int, int], str]]:
        """预览在 tile 建造 tid 时会与哪些已有炮塔激活羁绊（遵守每塔最多 2 个羁绊上限）。"""
        if not self.can_build_at(tile, tid):
            return []
        c, r = tile
        out: list[tuple[tuple[int, int], str]] = []
        seen_ids: set[str] = set()
        for t2 in sorted(self.towers.keys()):
            if max(abs(c - t2[0]), abs(r - t2[1])) > 1:
                continue
            w2 = self.towers[t2]
            syn = CFG.TD_SYNERGY_BY_PAIR.get(frozenset((tid, w2["id"])))
            if syn is None:
                continue
            sid = syn["id"]
            if self.legacy_v2 and sid not in ("superconduct", "scorch"):
                continue
            if sid in seen_ids:
                continue
            # 对方已达上限且未包含该羁绊时无法新增
            if sid not in w2["synergies"] and len(w2["synergies"]) >= CFG.MAX_SYNERGIES_PER_TOWER:
                continue
            if len(seen_ids) >= CFG.MAX_SYNERGIES_PER_TOWER:
                break
            seen_ids.add(sid)
            out.append((t2, sid))
        return out

    def _recompute_synergies(self) -> None:
        ordered = sorted(self.towers.keys(), key=lambda t: (self.towers[t]["eid"], t))
        for t in ordered:
            self.towers[t]["synergies"] = set()
        links: list[tuple[tuple[int, int], tuple[int, int], str]] = []
        n = len(ordered)
        for i in range(n):
            t1 = ordered[i]
            w1 = self.towers[t1]
            for j in range(i + 1, n):
                t2 = ordered[j]
                if max(abs(t1[0] - t2[0]), abs(t1[1] - t2[1])) > 1:
                    continue
                w2 = self.towers[t2]
                syn = CFG.TD_SYNERGY_BY_PAIR.get(frozenset((w1["id"], w2["id"])))
                if syn is None:
                    continue
                sid = syn["id"]
                if self.legacy_v2 and sid not in ("superconduct", "scorch"):
                    continue
                can1 = (sid in w1["synergies"]) or (len(w1["synergies"]) < CFG.MAX_SYNERGIES_PER_TOWER)
                can2 = (sid in w2["synergies"]) or (len(w2["synergies"]) < CFG.MAX_SYNERGIES_PER_TOWER)
                if not (can1 and can2):
                    continue
                w1["synergies"].add(sid)
                w2["synergies"].add(sid)
                self.synergies_activated.add(sid)
                links.append((t1, t2, sid))
        self.synergy_links = links

    def _make_tower(self, tile: tuple[int, int], tid: str, *, lv: int = 1, branch: str = "", spent: int | None = None) -> dict[str, Any]:
        c, r = tile
        x, y = CFG.tile_center(c, r)
        spec = CFG.TD_TOWER_BY_ID[tid]
        charges = CFG.tower_stat({"id": tid, "lv": lv, "branch": branch}, "charges", 0)
        return {
            "eid": self._alloc_id(),
            "id": tid,
            "lv": int(lv),
            "branch": branch if lv >= 3 else "",
            "col": c, "row": r, "x": x, "y": y,
            "cd": 0.0, "angle": 0.0,
            "spent": int(spec["cost"] if spent is None else spent),
            "recoil": 0.0,
            "frozen_t": 0.0,
            "unfreeze_rage_t": 0.0,
            "shot_count": 0,
            "beat_cd": 10.0,
            "beat_left": 0.0,
            "aura_mark_cd": 0.0,
            "charges": int(charges),
            "max_charges": int(charges),
            "synergies": set(),
            "hit_cds": {},  # 蜂蜜熊对同一敌人的触发间隔记录 {eid: remaining_s}
        }

    # ---------------------------------------------------------------- 玩家操作分发（供回放与 UI 共用）
    def _handle_action(self, op: str, args: Any) -> bool:
        if op == "build":
            tile = (int(args[0]), int(args[1]))
            tid = str(args[2])
            return self._do_build(tile, tid)
        if op == "upgrade":
            tile = (int(args[0]), int(args[1]))
            branch = str(args[2]) if len(args) > 2 and args[2] else "a"
            return self._do_upgrade(tile, branch)
        if op == "sell":
            tile = (int(args[0]), int(args[1]))
            return self._do_sell(tile)
        if op == "refill":
            tile = (int(args[0]), int(args[1]))
            return self._do_refill(tile)
        if op == "unfreeze":
            tile = (int(args[0]), int(args[1]))
            return self._do_unfreeze(tile)
        if op == "freeze":
            return self._do_cast_freeze()
        if op == "rage":
            return self._do_cast_rage()
        if op == "focus":
            eid = None if args is None else int(args)
            self.focus_id = None if self.focus_id == eid else eid
            return True
        if op == "endless":
            return self._do_continue_endless()
        if op == "pick_card":
            return self._do_pick_card(str(args or ""))
        return False

    # 便捷操作 API（直接调用自动记入回放日志）
    def build_at(self, tile: tuple[int, int], tid: str) -> bool:
        return self.apply_action("build", [tile[0], tile[1], tid])

    def upgrade_at(self, tile: tuple[int, int], branch: str = "a") -> bool:
        return self.apply_action("upgrade", [tile[0], tile[1], branch])

    def sell_at(self, tile: tuple[int, int]) -> bool:
        return self.apply_action("sell", [tile[0], tile[1]])

    def refill_at(self, tile: tuple[int, int]) -> bool:
        return self.apply_action("refill", [tile[0], tile[1]])

    def unfreeze_tower(self, tile: tuple[int, int]) -> bool:
        return self.apply_action("unfreeze", [tile[0], tile[1]])

    def cast_freeze(self) -> bool:
        return self.apply_action("freeze", None)

    def cast_rage(self) -> bool:
        return self.apply_action("rage", None)

    def toggle_focus(self, target_eid: int | None) -> bool:
        return self.apply_action("focus", target_eid)

    def continue_endless(self) -> bool:
        return self.apply_action("endless", None)

    def pick_card(self, card_id: str) -> bool:
        return self.apply_action("pick_card", str(card_id))

    def _offer_roguelike_cards(self) -> None:
        """无尽模式每 5 波确定性抽取 3 张强化卡供玩家三选一。"""
        pool = [c["id"] for c in CFG.TD_ROGUELIKE_CARDS]
        picked = self.rng.sample(pool, min(3, len(pool)))
        self.pending_cards = list(picked)
        self._emit("card_offer", cards=list(picked), wave=self.wave)

    def _do_pick_card(self, card_id: str) -> bool:
        if card_id not in self.pending_cards or card_id not in CFG.TD_CARD_BY_ID:
            return False
        self.pending_cards.clear()
        self.roguelike_cards.append(card_id)
        self._card_counts[card_id] = self._card_counts.get(card_id, 0) + 1
        card = CFG.TD_CARD_BY_ID[card_id]
        if card_id == "heart_heal":
            self.max_hearts += 1
            self.hearts = min(self.max_hearts, self.hearts + 2)
        elif card_id == "bear_master":
            for tw in self.towers.values():
                if tw["id"] == "bear":
                    tw["max_charges"] += 6
                    tw["charges"] += 6
        self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 54, t=f"🃏 强化生效：{card['ico']} {card['name']}!", col=card["col"], life=1.6)
        self._emit("sfx", kind="combo", vol=0.8)
        return True

    def _do_build(self, tile: tuple[int, int], tid: str) -> bool:
        if not self.can_build_at(tile, tid):
            return False
        spec = CFG.TD_TOWER_BY_ID[tid]
        cost = self.build_cost(tid)
        if self.gold < cost:
            self._emit("sfx", kind="hurt", vol=0.5)
            return False
        self.gold -= cost
        prev_links = {(a, b, s) for a, b, s in self.synergy_links}
        tw = self._make_tower(tile, tid, spent=cost)
        if tid == "bear" and self.card_count("bear_master") > 0:
            bonus = 6 * self.card_count("bear_master")
            tw["max_charges"] += bonus
            tw["charges"] += bonus
        self.towers[tile] = tw
        self.built_by_tower[tid] = self.built_by_tower.get(tid, 0) + 1
        self._recompute_synergies()
        new_syns = [s for a, b, s in self.synergy_links if (a, b, s) not in prev_links]
        self._emit("ring", x=tw["x"], y=tw["y"], r=12.0, max_r=38.0, col=spec["col"], life=0.35)
        if new_syns:
            s_spec = CFG.TD_SYNERGY_BY_ID[new_syns[0]]
            self._emit("text", x=tw["x"], y=tw["y"] - 22, t=f"{s_spec['ico']} {s_spec['name']}激活!", col="#FFD43B", life=1.35)
            self._emit("synergy_on", sid=new_syns[0], tile=tile)
            self._emit("sfx", kind="combo", vol=0.8)
        else:
            self._emit("sfx", kind="build", vol=0.75)
        return True

    def _do_upgrade(self, tile: tuple[int, int], branch: str = "a") -> bool:
        if not self.running or self.game_over or self.victory:
            return False
        tw = self.towers.get(tile)
        if tw is None or tw["lv"] >= 3:
            return False
        spec = CFG.TD_TOWER_BY_ID[tw["id"]]
        cost = self.upgrade_cost(tw)
        if self.gold < cost:
            self._emit("sfx", kind="hurt", vol=0.5)
            return False
        self.gold -= cost
        tw["lv"] += 1
        tw["spent"] += cost
        if tw["lv"] == 3:
            br = branch if branch in ("a", "b") else "a"
            tw["branch"] = br
            bname = spec["branches"][br]["name"]
            txt = f"🌟 进化·{bname}!"
        else:
            txt = f"⬆️ Lv.{tw['lv']}!"
        if tw["id"] == "bear":
            mx = int(CFG.tower_stat(tw, "charges", 16)) + 6 * self.card_count("bear_master")
            tw["max_charges"] = mx
            tw["charges"] = mx
        self._emit("text", x=tw["x"], y=tw["y"] - 18, t=txt, col="#FFD43B", life=1.05)
        self._emit("ring", x=tw["x"], y=tw["y"], r=10.0, max_r=48.0, col="#FFD43B", life=0.4)
        self._emit("sfx", kind="combo", vol=0.75)
        return True

    def _do_sell(self, tile: tuple[int, int]) -> bool:
        tw = self.towers.pop(tile, None)
        if tw is None:
            return False
        self._recompute_synergies()
        refund = int(tw["spent"] * CFG.SELL_REFUND_RATIO)
        self.gold += refund
        self._emit("text", x=tw["x"], y=tw["y"] - 14, t=f"+{refund}💰", col="#FFD43B", life=0.85)
        self._emit("coin_fly", x=tw["x"], y=tw["y"], amt=refund)
        self._emit("sfx", kind="coin", vol=0.7)
        return True

    def _do_refill(self, tile: tuple[int, int]) -> bool:
        if not self.running or self.game_over or self.victory:
            return False
        tw = self.towers.get(tile)
        if tw is None or tw["id"] != "bear" or tw["charges"] >= tw["max_charges"]:
            return False
        cost = self.refill_cost(tw)
        if self.gold < cost:
            self._emit("sfx", kind="hurt", vol=0.5)
            return False
        self.gold -= cost
        tw["charges"] = tw["max_charges"]
        self._emit("text", x=tw["x"], y=tw["y"] - 16, t="🍯 蜂蜜已补满!", col="#FFD43B", life=0.9)
        self._emit("ring", x=tw["x"], y=tw["y"], r=8.0, max_r=36.0, col="#F59F00", life=0.32)
        self._emit("sfx", kind="build", vol=0.7)
        return True

    def _do_unfreeze(self, tile: tuple[int, int]) -> bool:
        tw = self.towers.get(tile)
        if tw is None or tw.get("frozen_t", 0.0) <= 0.0:
            return False
        tw["frozen_t"] = 0.0
        if self.legacy_v2:
            self.gold += CFG.LEGACY_V2_CFG["unfreeze_gold"]
            self._emit("text", x=tw["x"], y=tw["y"] - 18, t="💥 破冰成功 +15💰", col="#74C0FC", life=1.0)
        else:
            # 3.0 平衡修正 1：不给金币，改为 3s 解冻怒气(+30%攻速)
            tw["unfreeze_rage_t"] = CFG.UNFREEZE_RAGE_SECS
            self._emit("text", x=tw["x"], y=tw["y"] - 18, t="🔥 破冰怒气 +30%攻速!", col="#FF922B", life=1.1)
        self._emit("ring", x=tw["x"], y=tw["y"], r=10.0, max_r=40.0, col="#A5D8FF", life=0.35)
        self._emit("sfx", kind="shatter", vol=0.85)
        return True

    def _do_cast_freeze(self) -> bool:
        if not self.running or self.game_over or self.victory or self.freeze_cd > 0.0 or "no_ult" in self._mut_set:
            return False
        self.ult_uses += 1
        if self.legacy_v2:
            self.freeze_cd = CFG.LEGACY_V2_CFG["freeze_cd"]
            self.freeze_left = CFG.LEGACY_V2_CFG["freeze_dur"]
            slow_pct = CFG.LEGACY_V2_CFG["freeze_slow"]
            for e in self.enemies:
                e["slow_t"] = max(e["slow_t"], self.freeze_left)
                e["slow_pct"] = max(e["slow_pct"], slow_pct)
                e["dodge_t"] = 0.0
        else:
            cd_mul = (0.65 if "swift_ult" in self._mut_set else 1.0) * (0.80 ** self.card_count("ult_cd"))
            dur_mul = 1.0 + 0.25 * self.card_count("ult_dur")
            self.freeze_cd = q6(CFG.ULT_FREEZE_CD * cd_mul)
            self.freeze_left = q6(CFG.ULT_FREEZE_DUR * dur_mul)
            for e in self.enemies:
                self._apply_slow(e, CFG.ULT_FREEZE_SLOW, self.freeze_left)
        self._emit("text", x=self.W * 0.5, y=self.H * 0.45, t="❄️ 全局冰冻!", col="#74C0FC", life=1.2)
        self._emit("shake", amp=3.0, dur=0.22)
        self._emit("sfx", kind="freeze", vol=0.85)
        return True

    def _do_cast_rage(self) -> bool:
        if not self.running or self.game_over or self.victory or self.rage_cd > 0.0 or "no_ult" in self._mut_set:
            return False
        self.ult_uses += 1
        if self.legacy_v2:
            self.rage_cd = CFG.LEGACY_V2_CFG["rage_cd"]
            self.rage_left = CFG.LEGACY_V2_CFG["rage_dur"]
            txt = "⚡ 萌宠狂暴 2×攻速!"
        else:
            cd_mul = (0.65 if "swift_ult" in self._mut_set else 1.0) * (0.80 ** self.card_count("ult_cd"))
            dur_mul = 1.0 + 0.25 * self.card_count("ult_dur")
            self.rage_cd = q6(CFG.ULT_RAGE_CD * cd_mul)
            self.rage_left = q6(CFG.ULT_RAGE_DUR * dur_mul)
            txt = f"⚡ 萌宠狂暴 {CFG.ULT_RAGE_RATE:.2g}×攻速!"
        self._emit("text", x=self.W * 0.5, y=self.H * 0.45, t=txt, col="#FFD43B", life=1.2)
        self._emit("shake", amp=2.8, dur=0.20)
        self._emit("sfx", kind="boost", vol=0.85)
        return True

    def _do_continue_endless(self) -> bool:
        if not self.victory:
            return False
        self.endless = True
        self.victory = False
        self.finished = False
        self.running = True
        self._wave_gap = 2.0
        return True

    # ---------------------------------------------------------------- 控制效果规范（平衡修正 6）
    def _apply_slow(self, en: dict[str, Any], pct: float, dur: float) -> None:
        if en.get("is_obs") or pct <= 0.0 or dur <= 0.0:
            return
        if not self.legacy_v2:
            if "frozen_land" in self._mut_set:
                pct += 0.10
            if self.card_count("slow_deep") > 0:
                pct += 0.08 * self.card_count("slow_deep")
            pct = min(0.82, pct)
        eff_dur = dur * (CFG.BOSS_CC_SCALE if (not self.legacy_v2 and en["kind"] == "boss") else 1.0)
        # 减速不叠加，取最高值；若新减速更强则覆盖比例与时长，若更弱但现有已快过期则不降档
        if pct >= en["slow_pct"] - 1e-6 or en["slow_t"] <= 0.0:
            en["slow_pct"] = max(en["slow_pct"] if en["slow_t"] > 0.0 else 0.0, pct)
            en["slow_t"] = max(en["slow_t"], eff_dur)
        else:
            # 较弱减速记作备用尾流（主减速结束后生效）
            if pct >= en["slow_back_pct"]:
                en["slow_back_pct"] = pct
                en["slow_back_t"] = max(en["slow_back_t"], eff_dur)
        # 平衡修正 3：任意减速立刻破除疾风幽灵闪避
        en["dodge_t"] = 0.0

    def _apply_stun(self, en: dict[str, Any], dur: float, label_txt: str = "🧊 冻结!") -> bool:
        """施加冻结/定身：遵守同目标递减（100% -> 60% -> 35% -> 5s免疫）与 Boss 减半。"""
        if en.get("is_obs") or dur <= 0.0 or en.get("cc_immune_t", 0.0) > 0.0:
            return False
        cnt = int(en.get("cc_count", 0))
        scale = CFG.CC_DIMINISH[min(cnt, len(CFG.CC_DIMINISH) - 1)]
        if scale <= 0.0:
            en["cc_immune_t"] = CFG.CC_IMMUNE_SECS
            en["cc_count"] = 0
            return False
        dur_bonus = 1.0 + 0.25 * self.card_count("stun_long")
        eff_dur = dur * dur_bonus * scale * (CFG.BOSS_CC_SCALE if en["kind"] == "boss" else 1.0)
        if eff_dur <= 0.05:
            return False
        en["stun_t"] = max(en.get("stun_t", 0.0), eff_dur)
        en["cc_count"] = cnt + 1
        if en["cc_count"] >= 3:
            en["cc_immune_t"] = CFG.CC_IMMUNE_SECS
            en["cc_count"] = 0
        en["dodge_t"] = 0.0
        self._emit("text", x=en["x"], y=en["y"] - 16, t=label_txt, col="#99E9F2", life=0.6)
        return True

    # ---------------------------------------------------------------- 辅助光环计算（鼓手兔 / 烈日水豚 / 猫头鹰）
    def _tower_buffs(self, tw: dict[str, Any]) -> tuple[float, float, float, float]:
        """返回某炮塔从周围光环获得的 (攻速加成, 射程加成, 伤害加成, 暴击率加成)。"""
        c, r = tw["col"], tw["row"]
        best_bunny_spd = 0.0
        best_bunny_rng = 0.0
        best_bunny_dmg = 0.0
        best_bunny_crit = 0.0
        solaris_spd = 0.0
        for t2, w2 in self.towers.items():
            if w2 is tw or w2.get("frozen_t", 0.0) > 0.0:
                continue
            d = max(abs(c - t2[0]), abs(r - t2[1]))
            if w2["id"] == "bunny":
                rad = 2 if "sunparty" in w2["synergies"] else 1
                if d <= rad:
                    sp = float(CFG.tower_stat(w2, "aura_speed", 0.15))
                    if sp > best_bunny_spd:
                        best_bunny_spd = sp
                    best_bunny_rng = max(best_bunny_rng, float(CFG.tower_stat(w2, "aura_rng", 0.0)))
                    best_bunny_dmg = max(best_bunny_dmg, float(CFG.tower_stat(w2, "aura_dmg", 0.0)))
                    if w2.get("beat_left", 0.0) > 0.0:
                        best_bunny_crit = max(best_bunny_crit, float(CFG.tower_stat(w2, "beat_crit", 0.0)))
            elif w2["id"] == "capy" and w2["lv"] >= 3 and w2.get("branch") == "b":
                if d <= 1:
                    solaris_spd = max(solaris_spd, float(CFG.tower_stat(w2, "aura_speed", 0.10)))
        return best_bunny_spd + solaris_spd, best_bunny_rng, best_bunny_dmg, best_bunny_crit

    def _is_detected_by_owl(self, en: dict[str, Any]) -> bool:
        if en.get("mark_t", 0.0) > 0.0:
            return True
        ex, ey = en["x"], en["y"]
        for tw in self.towers.values():
            if tw["id"] == "owl" and tw.get("frozen_t", 0.0) <= 0.0:
                rng = float(CFG.tower_stat(tw, "rng", 150.0))
                if CFG.dist_sq(ex, ey, tw["x"], tw["y"]) <= rng * rng:
                    return True
        return False

    # ---------------------------------------------------------------- 波次启动 & 水豚产金（平衡修正 2）
    def _start_next_wave(self) -> None:
        self.wave += 1
        self._spawn_q = CFG.build_wave(self.wave, self.diff, legacy_v2=self.legacy_v2, mutator_ids=self._mut_set)
        self._spawn_cd = 0.25

        # 无尽强化卡：每波补贴
        wave_sub = 65 * self.card_count("gold_wave")
        if wave_sub > 0:
            self.gold += wave_sub
            self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 54, t=f"🪙 强化补贴 +{wave_sub}💰", col="#FFD43B", life=1.1)

        # 水豚太阳每波产金（3.0：按座次递减 + 无尽每波上限 + 狂风日/强化卡加成）
        capys = sorted(
            (tw for tw in self.towers.values() if tw["id"] == "capy"),
            key=lambda t: (-t["lv"], t["eid"]),
        )
        wave_capy_gold = 0
        capy_cap = CFG.CAPY_ENDLESS_WAVE_CAP + 60 * self.card_count("capy_boost")
        capy_mul = (2.0 if "gale_day" in self._mut_set else 1.0) * (1.0 + 0.25 * self.card_count("capy_boost"))
        for idx, tw in enumerate(capys):
            if self.legacy_v2:
                base_g = (25, 42, 65)[tw["lv"] - 1] + (10 if "scorch" in tw["synergies"] else 0)
                g = base_g
            else:
                base_g = int(CFG.tower_stat(tw, "wave_gold", 24))
                if "scorch" in tw["synergies"]:
                    base_g += 8
                if "sunparty" in tw["synergies"]:
                    base_g += 6
                g = max(1, int(round(base_g * CFG.capy_decay_factor(idx) * capy_mul)))
                if self.endless:
                    rem_cap = max(0, capy_cap - wave_capy_gold)
                    g = min(g, rem_cap)
            if g > 0:
                wave_capy_gold += g
                self._emit("text", x=tw["x"], y=tw["y"] - 18, t=f"+{g}☀️", col="#FFD43B", life=1.0)
                self._emit("coin_fly", x=tw["x"], y=tw["y"], amt=g)
        if wave_capy_gold > 0:
            self.gold += wave_capy_gold
            self.capy_gold_total += wave_capy_gold
            self._emit("sfx", kind="coin", vol=0.65)
        self._emit(
            "text", x=self.W * 0.5, y=CFG.HUD_H + 34,
            t=f"🌊 第 {self.wave} 波来袭!" + (" (❄️冰封BOSS!)" if self.wave % 5 == 0 else (" (🛡️组合精英!)" if self.wave >= 30 else "")),
            col="#FF922B" if (self.wave % 5 == 0 or self.wave >= 30) else "#FFFFFF", life=1.5,
        )

    # ---------------------------------------------------------------- 宝箱奖励池（平衡修正 5）
    def _open_chest(self, obs: dict[str, Any], tile: tuple[int, int]) -> None:
        if self.legacy_v2:
            if self.rng.random() < CFG.LEGACY_V2_CFG["chest_tower_prob"]:
                tid = self.rng.choice(["cat", "penguin", "fox", "shiba"])
                self.towers[tile] = self._make_tower(tile, tid)
                self._recompute_synergies()
                self._emit("text", x=obs["x"], y=obs["y"] - 26, t=f"🎁 隐藏{CFG.TD_TOWER_BY_ID[tid]['name']}!", col="#51CF66", life=1.3)
            return

        if "poor_day" in self._mut_set:
            pick = "tower"
        else:
            kinds = [k for k, _ in CFG.CHEST_REWARD_WEIGHTS]
            weights = [w for _, w in CFG.CHEST_REWARD_WEIGHTS]
            pick = self.rng.choices(kinds, weights=weights, k=1)[0]
        if pick == "tower":
            pool = [t for t in CFG.CHEST_TOWER_POOL if not self.is_tower_banned(t)] or ["penguin", "owl", "bunny"]
            tid = self.rng.choice(pool)
            self.towers[tile] = self._make_tower(tile, tid)
            self._recompute_synergies()
            self._emit("text", x=obs["x"], y=obs["y"] - 26, t=f"🎁 隐藏{CFG.TD_TOWER_BY_ID[tid]['name']}!", col="#51CF66", life=1.35)
        elif pick == "gold":
            self.gold += CFG.CHEST_EXTRA_GOLD
            self._emit("text", x=obs["x"], y=obs["y"] - 26, t=f"🎁 宝藏 +{CFG.CHEST_EXTRA_GOLD}💰!", col="#FFD43B", life=1.3)
            self._emit("coin_fly", x=obs["x"], y=obs["y"], amt=CFG.CHEST_EXTRA_GOLD)
        elif pick == "ult_cd":
            self.freeze_cd = max(0.0, self.freeze_cd - CFG.CHEST_ULT_REDUCE)
            self.rage_cd = max(0.0, self.rage_cd - CFG.CHEST_ULT_REDUCE)
            self._emit("text", x=obs["x"], y=obs["y"] - 26, t="🎁 充能! 大招冷却 -10s", col="#74C0FC", life=1.3)
        else:
            self.chest_haste_left = max(self.chest_haste_left, CFG.CHEST_HASTE_SECS)
            self._emit("text", x=obs["x"], y=obs["y"] - 26, t="🎁 疾速祝福 +20%攻速(8s)!", col="#FF922B", life=1.3)

    # ---------------------------------------------------------------- 伤害结算
    def _damage_target(
        self,
        target: dict[str, Any],
        dmg: float,
        *,
        source_tid: str = "",
        slow: float = 0.0,
        slow_dur: float = 2.4,
        burn_dps: float = 0.0,
        crit: bool = False,
        shield_mul: float = 1.0,
        shield_lock: float = 0.0,
        ignore_dodge: bool = False,
        emit_num: bool = True,
    ) -> float:
        if target["hp"] <= 0.0 or dmg <= 0.0:
            return 0.0
        is_obs = bool(target.get("is_obs"))

        # 疾风幽灵闪避判定（任意减速或猫头鹰侦测/标记均可破除）
        if not is_obs and not ignore_dodge and target.get("dodge_t", 0.0) > 0.0:
            has_slow = slow > 0.0 or target.get("slow_t", 0.0) > 0.0 or self.freeze_left > 0.0
            detected = (not self.legacy_v2) and self._is_detected_by_owl(target)
            if not has_slow and not detected:
                self._emit("text", x=target["x"], y=target["y"] - 14, t="💨 闪避!", col="#99E9F2", life=0.55)
                return 0.0
            target["dodge_t"] = 0.0

        if slow > 0.0 and not is_obs:
            self._apply_slow(target, slow, slow_dur)
        if burn_dps > 0.0 and not is_obs:
            target["burn_t"] = max(target.get("burn_t", 0.0), 3.0)
            target["burn_dps"] = max(target.get("burn_dps", 0.0), burn_dps)
            if source_tid:
                target["burn_src"] = source_tid
        if shield_lock > 0.0 and not is_obs:
            target["shield_lock_t"] = max(target.get("shield_lock_t", 0.0), shield_lock)

        # 猫头鹰标记易伤加成 + 无尽强化卡加成（魔王克星 / 破盾重击 / 会心一击）
        eff_dmg = float(dmg)
        if not is_obs and target.get("mark_t", 0.0) > 0.0:
            vuln = float(target.get("mark_vuln", 0.15)) + 0.12 * self.card_count("syn_owl")
            eff_dmg *= 1.0 + vuln
        if not is_obs and target.get("elite") and self.card_count("boss_slayer") > 0:
            eff_dmg *= 1.0 + 0.22 * self.card_count("boss_slayer")
        if not is_obs and not crit and emit_num and self.card_count("crit_all") > 0:
            if self.rng.random() < min(0.60, 0.12 * self.card_count("crit_all")):
                eff_dmg *= 1.50
                crit = True

        eff_shield_mul = max(1.0, shield_mul) * (1.0 + 0.45 * self.card_count("shield_breaker"))
        dealt_total = 0.0
        sh = float(target.get("shield", 0.0))
        if sh > 0.0:
            sh_dmg = eff_dmg * eff_shield_mul
            absorb = min(sh, sh_dmg)
            target["shield"] = q4(sh - absorb)
            dealt_total += absorb
            rem_ratio = max(0.0, (sh_dmg - absorb) / max(1e-6, sh_dmg))
            eff_dmg = eff_dmg * rem_ratio
            if target["shield"] <= 0.0 and absorb > 0.0:
                self._emit("text", x=target["x"], y=target["y"] - 18, t="🛡️ 破盾!", col="#66D9E8", life=0.7)
        if eff_dmg > 0.0:
            actual = min(target["hp"], eff_dmg)
            target["hp"] = q4(target["hp"] - eff_dmg)
            dealt_total += actual

        target["flash_t"] = 0.09
        if source_tid and source_tid in self.damage_by_tower:
            self.damage_by_tower[source_tid] += dealt_total
        if emit_num and dealt_total >= 1.0:
            self._emit("dmg_num", x=target["x"], y=target["y"] - 10, val=int(round(dealt_total)), crit=bool(crit))

        if target["hp"] <= 0.0:
            if self.focus_id == target["eid"]:
                self.focus_id = None
            if is_obs:
                tile = (target["col"], target["row"])
                self.obstacles.pop(tile, None)
                self.cleared_obs += 1
                self.gold += target["gold"]
                self._emit("text", x=target["x"], y=target["y"] - 10, t=f"+{target['gold']}💰", col="#FFD43B", life=0.95)
                self._emit("coin_fly", x=target["x"], y=target["y"], amt=target["gold"])
                if target["kind"] == "chest":
                    self._open_chest(target, tile)
                self._emit("sfx", kind="coin", vol=0.75)
            else:
                self.kills += 1
                if target["kind"] == "boss":
                    self.boss_kills += 1
                    self._emit("boss_kill", x=target["x"], y=target["y"])
                    self._emit("shake", amp=5.0, dur=0.35)
                elif target.get("elite"):
                    self.elite_kills += 1
                    # W30+ 寒甲巨龟阵亡时寒气爆发冰封最近 1 座炮塔 3s
                    if target["kind"] == "frost_turtle":
                        cands = [tw for tw in self.towers.values() if tw.get("frozen_t", 0.0) <= 0.0]
                        if cands:
                            near = min(cands, key=lambda t: (CFG.dist_sq(t["x"], t["y"], target["x"], target["y"]), t["eid"]))
                            near["frozen_t"] = 3.0
                            self._emit("bolt", pts=[(target["x"], target["y"]), (near["x"], near["y"])], col="#74C0FC", life=0.38)
                            self._emit("text", x=near["x"], y=near["y"] - 20, t="❄️ 寒甲冰封(3s)!", col="#A5D8FF", life=1.1)
                else:
                    self.normal_kills += 1
                kgold = int(round(target["gold"] * (1.0 + 0.20 * self.card_count("gold_kill"))))
                self.gold += kgold
                self.kill_streak += 1
                self.max_kill_streak = max(self.max_kill_streak, self.kill_streak)
                self._streak_timer = 2.2
                if self.kill_streak in (5, 10, 15, 20, 30, 50):
                    self._emit("kill_streak", count=self.kill_streak, x=target["x"], y=target["y"] - 22)
                self._emit("text", x=target["x"], y=target["y"] - 10, t=f"+{kgold}💰", col="#FFD43B", life=0.75)
                self._emit("coin_fly", x=target["x"], y=target["y"], amt=kgold)
                self._emit("sfx", kind="pop", vol=0.55)
            self.score = self.compute_score()
        return dealt_total

    # ---------------------------------------------------------------- 效率导向综合评分
    def compute_score(self) -> int:
        if self.legacy_v2:
            mul = CFG.TD_DIFF_CFG[self.diff]["mul"]
            base = (self.normal_kills * 72 + self.elite_kills * 110 + self.boss_kills * 960 + self.cleared_obs * 90)
            if self.victory:
                base += self.hearts * 120 + self.gold * 2
            return max(0, int(base * mul))

        sc = CFG.SCORE_CFG
        completed_waves = self.wave if self.victory else max(0, self.wave - (1 if (self._spawn_q or self.enemies) else 0))
        normal_w = min(completed_waves, self.max_waves)
        endless_w = max(0, completed_waves - self.max_waves)

        clear_base = sc["clear_base"] if (self.victory or completed_waves >= self.max_waves) else 0
        wave_score = normal_w * sc["wave_pts"] + endless_w * sc["endless_wave_pts"]
        kill_score = (
            self.normal_kills * sc["kill_normal"]
            + self.elite_kills * sc["kill_elite"]
            + self.boss_kills * sc["kill_boss"]
            + self.cleared_obs * sc["obs_pts"]
        )
        heart_bonus = self.hearts * sc["heart_pts"] + (sc["perfect_bonus"] if (clear_base > 0 and self.hearts >= self.max_hearts) else 0)
        gold_bonus = min(sc["gold_cap"], int(self.gold * sc["gold_ratio"]))
        elapsed_s = self.tick * self.dt
        time_bonus = max(0, sc["time_cap"] - int(elapsed_s * sc["time_decay_per_s"])) if clear_base > 0 else 0
        ult_penalty = self.ult_uses * sc["ult_penalty"]

        raw = max(0, clear_base + wave_score + kill_score + heart_bonus + gold_bonus + time_bonus - ult_penalty)
        return int(round(raw * CFG.TD_DIFF_CFG[self.diff]["mul"]))

    def score_breakdown(self) -> dict[str, int]:
        sc = CFG.SCORE_CFG
        completed_waves = self.wave if self.victory else max(0, self.wave - (1 if (self._spawn_q or self.enemies) else 0))
        normal_w = min(completed_waves, self.max_waves)
        endless_w = max(0, completed_waves - self.max_waves)
        clear_base = sc["clear_base"] if (self.victory or completed_waves >= self.max_waves) else 0
        return {
            "clear_base": clear_base,
            "wave_score": normal_w * sc["wave_pts"] + endless_w * sc["endless_wave_pts"],
            "kill_score": self.normal_kills * sc["kill_normal"] + self.elite_kills * sc["kill_elite"] + self.boss_kills * sc["kill_boss"] + self.cleared_obs * sc["obs_pts"],
            "heart_bonus": self.hearts * sc["heart_pts"] + (sc["perfect_bonus"] if (clear_base > 0 and self.hearts >= self.max_hearts) else 0),
            "gold_bonus": min(sc["gold_cap"], int(self.gold * sc["gold_ratio"])),
            "time_bonus": max(0, sc["time_cap"] - int(self.tick * self.dt * sc["time_decay_per_s"])) if clear_base > 0 else 0,
            "ult_penalty": self.ult_uses * sc["ult_penalty"],
            "total": self.compute_score(),
        }

    def _find_focus_target(self) -> dict[str, Any] | None:
        if self.focus_id is None:
            return None
        for e in self.enemies:
            if e["eid"] == self.focus_id and e["hp"] > 0.0:
                return e
        for o in self.obstacles.values():
            if o["eid"] == self.focus_id and o["hp"] > 0.0:
                return o
        self.focus_id = None
        return None

    # ---------------------------------------------------------------- 主模拟步进（固定 1/30s）
    def _step_one_tick(self) -> None:
        if not self.running or self.game_over or self.victory:
            return
        dt = self.dt
        dcfg = CFG.TD_DIFF_CFG[self.diff]

        self.freeze_cd = max(0.0, q6(self.freeze_cd - dt))
        self.freeze_left = max(0.0, q6(self.freeze_left - dt))
        self.rage_cd = max(0.0, q6(self.rage_cd - dt))
        self.rage_left = max(0.0, q6(self.rage_left - dt))
        self.chest_haste_left = max(0.0, q6(self.chest_haste_left - dt))
        if self._streak_timer > 0.0:
            self._streak_timer = max(0.0, q6(self._streak_timer - dt))
            if self._streak_timer <= 0.0:
                self.kill_streak = 0

        for o in self.obstacles.values():
            if o.get("flash_t", 0.0) > 0.0:
                o["flash_t"] = max(0.0, q6(o["flash_t"] - dt))

        # 无尽 Roguelike 选卡期间暂停波次倒计时，等待玩家做出 3 选 1 决策
        if self.pending_cards:
            return

        # 1) 波次刷怪与胜负判定
        if self._spawn_q:
            self._spawn_cd = q6(self._spawn_cd - dt)
            if self._spawn_cd <= 0.0:
                if self.legacy_v2:
                    base_cd = 0.78 if self.wave < 6 else 0.58
                elif self.wave > CFG.MAX_WAVES:
                    base_cd = 0.62
                else:
                    base_cd = 1.32 if self.wave < 6 else 0.98
                swift_mul = 0.85 if "swift_ult" in self._mut_set else 1.0
                self._spawn_cd = q6(base_cd * dcfg["spawn_mul"] * swift_mul)
                spec = self._spawn_q.pop(0)
                self.monsters_seen.add(spec["kind"])
                sx, sy = self.path_pts[0]
                self.enemies.append({
                    **spec,
                    "eid": self._alloc_id(),
                    "hp": float(spec["hp"]),
                    "max_hp": float(spec["max_hp"]),
                    "shield": float(spec["shield"]),
                    "max_shield": float(spec["max_shield"]),
                    "x": q6(sx), "y": q6(sy), "seg": 0, "prog": 0.0,
                    "slow_t": 0.0, "slow_pct": 0.0, "slow_back_t": 0.0, "slow_back_pct": 0.0,
                    "stun_t": 0.0, "cc_count": 0, "cc_immune_t": 0.0,
                    "burn_t": 0.0, "burn_dps": 0.0, "burn_src": "",
                    "mark_t": 0.0, "mark_vuln": 0.0,
                    "honey_t": 0.0, "honey_dps": 0.0, "honey_smul": 1.0,
                    "candy_cd": 0.0, "caramel_cd": 0.0, "shield_lock_t": 0.0,
                    "flash_t": 0.0, "is_obs": False,
                    "wob": q4(self.rng.uniform(0.0, 6.28)),
                })
        elif not self.enemies:
            if not self.endless and self.wave >= self.max_waves:
                self.victory = True
                self.finished = True
                self.running = False
                self.score = self.compute_score()
                self._emit("sfx", kind="win", vol=0.85)
                self._emit("victory", score=self.score, wave=self.wave)
                return
            # 无尽模式每清完 5 波（5/10/15/...）弹出 3 选 1 强化卡
            if self.endless and not self.legacy_v2 and self.wave > 0 and self.wave % 5 == 0 and len(self.roguelike_cards) < self.wave // 5:
                self._offer_roguelike_cards()
                return
            self._wave_gap = q6(self._wave_gap - dt)
            if self._wave_gap <= 0.0:
                self._wave_gap = float(dcfg["wave_gap"])
                self._start_next_wave()

        # 2) 熔岩火圈持续步进（熔岩狐分支）
        if self.zones:
            kept_z = []
            for z in self.zones:
                z["life"] = q6(z["life"] - dt)
                if z["life"] <= 0.0:
                    continue
                r2 = z["rad"] * z["rad"]
                for en in self.enemies:
                    if en["hp"] > 0.0 and CFG.dist_sq(en["x"], en["y"], z["x"], z["y"]) <= r2:
                        self._damage_target(en, z["dps"] * dt, source_tid="fox", burn_dps=z["dps"] * 0.5, emit_num=False)
                kept_z.append(z)
            self.zones = kept_z

        # 3) 怪物移动、状态衰减、蜂蜜熊路径陷阱触发、精英/Boss 技能
        kept_e: list[dict[str, Any]] = []
        honey_bears = [tw for tw in sorted(self.towers.values(), key=lambda t: t["eid"]) if tw["id"] == "bear"]

        for en in self.enemies:
            if en["hp"] <= 0.0:
                continue
            if en["flash_t"] > 0.0:
                en["flash_t"] = max(0.0, q6(en["flash_t"] - dt))
            for k in ("candy_cd", "caramel_cd", "shield_lock_t", "cc_immune_t", "mark_t"):
                if en[k] > 0.0:
                    en[k] = max(0.0, q6(en[k] - dt))
            if en["mark_t"] <= 0.0:
                en["mark_vuln"] = 0.0

            # 灼烧 DoT（受焦糖炼狱强化卡 +30% 加成）
            if en["burn_t"] > 0.0:
                en["burn_t"] = max(0.0, q6(en["burn_t"] - dt))
                burn_mul = 1.0 + 0.30 * self.card_count("syn_scorch")
                self._damage_target(en, en["burn_dps"] * burn_mul * dt, source_tid=en.get("burn_src") or "fox", emit_num=False)
                if en["hp"] <= 0.0:
                    continue
            # 蜂蜜腐蚀 DoT
            if en["honey_t"] > 0.0:
                en["honey_t"] = max(0.0, q6(en["honey_t"] - dt))
                self._damage_target(en, en["honey_dps"] * dt, source_tid="bear", shield_mul=en["honey_smul"], emit_num=False)
                if en["hp"] <= 0.0:
                    continue

            # 减速衰减（取高不叠加 + 尾流接力）
            if en["slow_t"] > 0.0:
                en["slow_t"] = max(0.0, q6(en["slow_t"] - dt))
                if en["slow_t"] <= 0.0:
                    if en["slow_back_t"] > 0.0:
                        en["slow_pct"] = en["slow_back_pct"]
                        en["slow_t"] = en["slow_back_t"]
                        en["slow_back_pct"] = 0.0
                        en["slow_back_t"] = 0.0
                    else:
                        en["slow_pct"] = 0.0
            elif en["slow_back_t"] > 0.0:
                en["slow_back_t"] = max(0.0, q6(en["slow_back_t"] - dt))

            # 蜂蜜熊路径陷阱触发
            for hb in honey_bears:
                if hb["charges"] <= 0 or hb.get("frozen_t", 0.0) > 0.0:
                    continue
                rad = float(CFG.tower_stat(hb, "rng", 36.0))
                if CFG.dist_sq(en["x"], en["y"], hb["x"], hb["y"]) <= rad * rad:
                    if hb["hit_cds"].get(en["eid"], 0.0) <= 0.0:
                        hb["hit_cds"][en["eid"]] = 1.0
                        hb["charges"] = max(0, hb["charges"] - 1)
                        hb_slow = float(CFG.tower_stat(hb, "slow", 0.35))
                        hb_dps = float(CFG.tower_stat(hb, "dot_dps", 14.0))
                        hb_linger = float(CFG.tower_stat(hb, "linger", 0.6)) if hb["lv"] >= 3 else 0.5
                        hb_smul = float(CFG.tower_stat(hb, "shield_mul", 1.0)) if hb["lv"] >= 3 else 1.0
                        self._apply_slow(en, hb_slow, 1.0 + hb_linger)
                        en["honey_t"] = max(en["honey_t"], 1.0 + hb_linger)
                        en["honey_dps"] = max(en["honey_dps"], hb_dps)
                        en["honey_smul"] = max(en["honey_smul"], hb_smul)
                        # 羁绊 🍯 焦糖爆炸：着火敌人踩到蜂蜜引发范围爆炸
                        if "caramel" in hb["synergies"] and en["burn_t"] > 0.0 and en["caramel_cd"] <= 0.0:
                            en["caramel_cd"] = 2.0
                            boom_dmg = (75.0 + 32.0 * hb["lv"]) * (1.0 + 0.30 * self.card_count("syn_scorch"))
                            self._emit("ring", x=en["x"], y=en["y"], r=10.0, max_r=56.0, col="#F59F00", life=0.35)
                            self._emit("text", x=en["x"], y=en["y"] - 20, t="🍯 焦糖爆炸!", col="#FF922B", life=0.85)
                            self._emit("shake", amp=2.2, dur=0.14)
                            self._emit("sfx", kind="boom", vol=0.6)
                            for oe in self.enemies:
                                if oe["hp"] > 0.0 and CFG.dist_sq(oe["x"], oe["y"], en["x"], en["y"]) <= 56.0 * 56.0:
                                    self._damage_target(oe, boom_dmg, source_tid="bear", crit=True)
                        if hb["charges"] == 0:
                            self._emit("text", x=hb["x"], y=hb["y"] - 18, t="🍯 蜂蜜用完! 点击补充", col="#FFD43B", life=1.4)
            if en["hp"] <= 0.0:
                continue

            # 回盾甲壳怪 / 护盾幽灵 / 寒甲巨龟 周期回盾（受电磁柴犬禁盾影响）
            if en["kind"] in ("turtle", "shield_ghost", "frost_turtle") and en["max_shield"] > 0.0:
                en["shield_cd"] = q6(en.get("shield_cd", 6.5) - dt)
                if en["shield_cd"] <= 0.0:
                    en["shield_cd"] = 5.2 if self.diff == "nightmare" else 6.8
                    if en["shield_lock_t"] <= 0.0:
                        en["shield"] = q4(min(en["max_shield"], en["shield"] + en["max_shield"] * 0.65))
                        self._emit("ring", x=en["x"], y=en["y"], r=10.0, max_r=26.0, col="#66D9E8", life=0.3)

            # 疾风幽灵 / 护盾幽灵 周期闪避（减速或猫头鹰侦测时无法开启）
            if (en["kind"] == "ghost" and self.diff != "normal") or en["kind"] == "shield_ghost":
                if en.get("dodge_t", 0.0) > 0.0:
                    en["dodge_t"] = max(0.0, q6(en["dodge_t"] - dt))
                    if (not self.legacy_v2) and self._is_detected_by_owl(en):
                        en["dodge_t"] = 0.0
                else:
                    en["dodge_cd"] = q6(en.get("dodge_cd", 3.8) - dt)
                    if en["dodge_cd"] <= 0.0 and en["slow_t"] <= 0.0 and self.freeze_left <= 0.0:
                        if self.legacy_v2 or not self._is_detected_by_owl(en):
                            en["dodge_cd"] = 4.2
                            en["dodge_t"] = 0.65

            # 冰封大魔王 Boss 定时冰封炮塔
            if en["kind"] == "boss" and en.get("stun_t", 0.0) <= 0.0:
                en["boss_freeze_cd"] = q6(en.get("boss_freeze_cd", 8.0) - dt)
                if en["boss_freeze_cd"] <= 0.0:
                    en["boss_freeze_cd"] = 6.5 if self.diff == "nightmare" else 8.0
                    cands = [tw for tw in self.towers.values() if tw.get("frozen_t", 0.0) <= 0.0]
                    if cands:
                        pick = max(cands, key=lambda t: (t["lv"], -CFG.dist2d(t["x"], t["y"], en["x"], en["y"]), -t["eid"]))
                        pick["frozen_t"] = 9.0 if self.legacy_v2 else CFG.BOSS_FREEZE_DURATION
                        self._emit("bolt", pts=[(en["x"], en["y"]), (pick["x"], pick["y"])], col="#74C0FC", life=0.45)
                        self._emit("text", x=pick["x"], y=pick["y"] - 22, t="❄️ 被冰封! 点我破冰!", col="#A5D8FF", life=1.6)
                        self._emit("sfx", kind="freeze", vol=0.85)

            # 硬控冻结/定身判定
            if en.get("stun_t", 0.0) > 0.0:
                en["stun_t"] = max(0.0, q6(en["stun_t"] - dt))
                kept_e.append(en)
                continue

            # 有效移速（减速取最高不叠加）
            active_slow = en["slow_pct"] if en["slow_t"] > 0.0 else 0.0
            if self.freeze_left > 0.0:
                f_slow = CFG.LEGACY_V2_CFG["freeze_slow"] if self.legacy_v2 else CFG.ULT_FREEZE_SLOW
                if self.legacy_v2 or en["kind"] != "boss" or self.freeze_left > CFG.ULT_FREEZE_DUR * 0.5:
                    active_slow = max(active_slow, f_slow)
            spd = en["spd"] * max(0.15, 1.0 - active_slow)
            rem = spd * dt
            reached = False
            while rem > 0.0 and en["seg"] < len(self.path_pts) - 1:
                x1, y1 = self.path_pts[en["seg"] + 1]
                dx, dy = x1 - en["x"], y1 - en["y"]
                dist = math.sqrt(dx * dx + dy * dy)
                if dist <= rem:
                    en["x"], en["y"] = q6(x1), q6(y1)
                    en["seg"] += 1
                    rem -= dist
                    if en["seg"] >= len(self.path_pts) - 1:
                        reached = True
                        break
                else:
                    en["x"] = q6(en["x"] + dx / dist * rem)
                    en["y"] = q6(en["y"] + dy / dist * rem)
                    rem = 0.0
            pseg = self.path_pts[min(en["seg"], len(self.path_pts) - 1)]
            en["prog"] = q6(en["seg"] + 0.001 * CFG.dist2d(en["x"], en["y"], pseg[0], pseg[1]))

            if reached:
                if self.focus_id == en["eid"]:
                    self.focus_id = None
                dmg_h = 3 if en["kind"] == "boss" else 1
                self.hearts = max(0, self.hearts - dmg_h)
                ex, ey = self.path_pts[-1]
                self._emit("pet_hurt", dmg=dmg_h)
                self._emit("text", x=ex, y=ey - 24, t=f"💔 -{dmg_h}", col="#FF6B6B", life=1.0)
                self._emit("shake", amp=4.0, dur=0.22)
                self._emit("sfx", kind="hurt", vol=0.85)
                if self.hearts <= 0:
                    self.game_over = True
                    self.finished = True
                    self.running = False
                    self.score = self.compute_score()
                    self._emit("sfx", kind="lose", vol=0.8)
                    self._emit("gameover", score=self.score, wave=max(0, self.wave - 1))
                    return
                continue
            kept_e.append(en)
        self.enemies = kept_e

        # 4) 炮塔计时、索敌与开火（按固定 eid 顺序遍历）
        rage_rate = (CFG.LEGACY_V2_CFG["rage_rate"] if self.legacy_v2 else CFG.ULT_RAGE_RATE) if self.rage_left > 0.0 else 1.0
        chest_rate = CFG.CHEST_HASTE_RATE if self.chest_haste_left > 0.0 else 1.0
        focus_target = self._find_focus_target()

        for tw in sorted(self.towers.values(), key=lambda t: t["eid"]):
            tw["recoil"] = max(0.0, q6(tw["recoil"] - dt * 5.0))
            if tw["unfreeze_rage_t"] > 0.0:
                tw["unfreeze_rage_t"] = max(0.0, q6(tw["unfreeze_rage_t"] - dt))
            if tw["frozen_t"] > 0.0:
                tw["frozen_t"] = max(0.0, q6(tw["frozen_t"] - dt))
                continue

            # 蜂蜜熊仅更新每敌冷却，不发射子弹
            if tw["id"] == "bear":
                if tw["hit_cds"]:
                    tw["hit_cds"] = {k: q6(v - dt) for k, v in tw["hit_cds"].items() if v - dt > 0.0}
                continue

            # 鼓手兔不攻击，仅更新狂欢鼓点节拍
            if tw["id"] == "bunny":
                if tw["lv"] >= 3 and tw.get("branch") == "a":
                    if tw["beat_left"] > 0.0:
                        tw["beat_left"] = max(0.0, q6(tw["beat_left"] - dt))
                    else:
                        tw["beat_cd"] = q6(tw["beat_cd"] - dt)
                        if tw["beat_cd"] <= 0.0:
                            tw["beat_cd"] = 10.0
                            tw["beat_left"] = 2.0
                            tw["recoil"] = 1.0
                            self._emit("ring", x=tw["x"], y=tw["y"], r=14.0, max_r=82.0, col="#F783AC", life=0.45)
                continue

            # 夜枭先知（owl 分支 A）：周期性群体标记范围内最多 4 怪
            if tw["id"] == "owl" and tw["lv"] >= 3 and tw.get("branch") == "a":
                tw["aura_mark_cd"] = q6(tw["aura_mark_cd"] - dt)
                if tw["aura_mark_cd"] <= 0.0:
                    tw["aura_mark_cd"] = 1.5
                    rng_o = float(CFG.tower_stat(tw, "rng", 210.0))
                    in_r = [e for e in self.enemies if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tw["x"], tw["y"]) <= rng_o * rng_o]
                    if in_r:
                        in_r.sort(key=lambda e: (-e["prog"], e["eid"]))
                        vuln = float(CFG.tower_stat(tw, "mark_vuln", 0.28))
                        mdur = float(CFG.tower_stat(tw, "mark_dur", 4.2))
                        for e in in_r[:4]:
                            e["mark_t"] = max(e["mark_t"], mdur)
                            e["mark_vuln"] = max(e["mark_vuln"], vuln)
                            e["dodge_t"] = 0.0
                        self._emit("ring", x=tw["x"], y=tw["y"], r=16.0, max_r=rng_o, col="#63E6BE", life=0.35)

            aura_spd, aura_rng, aura_dmg, aura_crit = (0.0, 0.0, 0.0, 0.0) if self.legacy_v2 else self._tower_buffs(tw)
            syns = tw["synergies"]
            rhythm_spd = 0.15 if ("rhythm" in syns and tw["id"] == "cat") else 0.0
            unfreeze_mul = CFG.UNFREEZE_RAGE_RATE if tw["unfreeze_rage_t"] > 0.0 else 1.0
            mut_spd = 0.20 if "overclock" in self._mut_set else 0.0
            card_spd = 0.12 * self.card_count("spd_all")
            total_rate = rage_rate * chest_rate * unfreeze_mul * (1.0 + aura_spd + rhythm_spd + mut_spd + card_spd)

            tw["cd"] = q6(tw["cd"] - dt * total_rate)
            if tw["cd"] > 0.0:
                continue

            spec = CFG.TD_TOWER_BY_ID[tw["id"]]
            base_rng = float(CFG.tower_stat(tw, "rng", 120.0))
            if "scorch" in syns and tw["id"] == "capy":
                base_rng += 16.0
            mut_rng = 0.12 if "no_ult" in self._mut_set else 0.0
            card_rng = 0.12 * self.card_count("rng_all")
            rng = base_rng * (1.0 + aura_rng + mut_rng + card_rng)

            if self.legacy_v2 and tw["id"] == "cat":
                base_dmg = (22.0, 38.0, 44.0)[tw["lv"] - 1]
                base_cd = (0.46, 0.38, 0.34)[tw["lv"] - 1]
            elif self.legacy_v2 and tw["id"] == "shiba":
                base_dmg = (30.0, 52.0, 82.0)[tw["lv"] - 1]
                base_cd = (1.05, 0.92, 0.80)[tw["lv"] - 1]
            elif self.legacy_v2 and tw["id"] == "fox":
                base_dmg = (34.0, 56.0, 86.0)[tw["lv"] - 1]
                base_cd = (1.15, 1.02, 0.90)[tw["lv"] - 1]
            elif self.legacy_v2 and tw["id"] == "capy":
                base_dmg = (18.0, 30.0, 46.0)[tw["lv"] - 1]
                base_cd = (1.10, 0.98, 0.86)[tw["lv"] - 1]
            else:
                base_dmg = float(CFG.tower_stat(tw, "dmg", 20.0))
                base_cd = float(CFG.tower_stat(tw, "cd", 0.8))

            mut_dmg = 0.50 if "glass_cannon" in self._mut_set else 0.0
            if "synergy_feast" in self._mut_set:
                mut_dmg += 0.15 if syns else -0.10
            card_dmg = 0.12 * self.card_count("atk_all")
            dmg = base_dmg * max(0.3, 1.0 + aura_dmg + mut_dmg + card_dmg)
            if "superconduct" in syns and tw["id"] == "shiba":
                dmg *= (1.35 if self.legacy_v2 else 1.20) * (1.0 + 0.20 * self.card_count("syn_super"))
            elif "superconduct" in syns and tw["id"] == "penguin":
                dmg *= 1.20 * (1.0 + 0.20 * self.card_count("syn_super"))

            # 水豚太阳：360° 光波
            if tw["id"] == "capy":
                r2 = rng * rng
                hits = [e for e in self.enemies if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tw["x"], tw["y"]) <= r2]
                obs_hits = [o for o in self.obstacles.values() if CFG.dist_sq(o["x"], o["y"], tw["x"], tw["y"]) <= r2]
                if focus_target and focus_target.get("is_obs") and CFG.dist_sq(focus_target["x"], focus_target["y"], tw["x"], tw["y"]) <= r2:
                    if focus_target not in obs_hits:
                        obs_hits.insert(0, focus_target)
                if hits or (focus_target and focus_target in obs_hits):
                    tw["cd"] = base_cd
                    tw["recoil"] = 1.0
                    burn = (10.0 if self.legacy_v2 else 8.0) * tw["lv"] if "scorch" in syns else 0.0
                    for e in hits:
                        self._damage_target(e, dmg, source_tid="capy", burn_dps=burn)
                    for o in obs_hits[:2]:
                        self._damage_target(o, dmg * 0.85, source_tid="capy")
                    self._emit("ring", x=tw["x"], y=tw["y"], r=14.0, max_r=rng,
                               col="#FF922B" if "scorch" in syns else "#FFD43B", life=0.34)
                    self._emit("sfx", kind="pop", vol=0.45)
                continue

            # 选择目标
            target = None
            if focus_target is not None and focus_target["hp"] > 0.0:
                if CFG.dist_sq(focus_target["x"], focus_target["y"], tw["x"], tw["y"]) <= rng * rng:
                    target = focus_target
            if target is None:
                in_rng = [e for e in self.enemies if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tw["x"], tw["y"]) <= rng * rng]
                if in_rng:
                    # 🕸️ 天网羁绊：柴犬优先锁定被猫头鹰标记的目标
                    if tw["id"] == "shiba" and "skynet" in syns:
                        marked = [e for e in in_rng if e["mark_t"] > 0.0]
                        pool = marked if marked else in_rng
                    else:
                        pool = in_rng
                    target = max(pool, key=lambda e: (e["prog"], -e["eid"]))
            if target is None:
                continue

            tw["cd"] = base_cd
            tw["recoil"] = 1.0
            tw["angle"] = q4(math.atan2(target["y"] - tw["y"], target["x"] - tw["x"]))
            tw["shot_count"] += 1

            # 🐕 雷电柴犬：瞬发连锁闪电
            if tw["id"] == "shiba":
                chain = [target]
                last = target
                base_jumps = (1 + tw["lv"]) if self.legacy_v2 else int(CFG.tower_stat(tw, "jumps", 2))
                jumps = base_jumps + (1 if "superconduct" in syns else 0)
                j_decay = float(CFG.tower_stat(tw, "jump_decay", 0.82))
                sh_mul = float(CFG.tower_stat(tw, "shield_mul", 1.0)) if (tw["lv"] >= 3 and tw.get("branch") == "b") else 1.0
                sh_lock = float(CFG.tower_stat(tw, "shield_lock", 0.0)) if (tw["lv"] >= 3 and tw.get("branch") == "b") else 0.0
                for _ in range(jumps - 1):
                    nxt = [
                        e for e in self.enemies
                        if e not in chain and e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], last["x"], last["y"]) <= 110.0 * 110.0
                    ]
                    if not nxt:
                        break
                    if "skynet" in syns:
                        last = min(nxt, key=lambda e: (0 if e["mark_t"] > 0.0 else 1, CFG.dist_sq(e["x"], e["y"], last["x"], last["y"]), e["eid"]))
                    else:
                        last = min(nxt, key=lambda e: (CFG.dist_sq(e["x"], e["y"], last["x"], last["y"]), e["eid"]))
                    chain.append(last)
                pts = [(tw["x"], tw["y"])] + [(c["x"], c["y"]) for c in chain]
                bolt_col = "#66D9E8" if "superconduct" in syns else ("#7950F2" if tw.get("branch") == "b" else "#D0BFFF")
                self._emit("bolt", pts=pts, col=bolt_col, life=0.24)
                for idx_c, c in enumerate(chain):
                    crit_mul = 1.0
                    is_crit = False
                    if "superconduct" in syns and (c.get("slow_t", 0.0) > 0.0 or (not c.get("is_obs") and self.freeze_left > 0.0)):
                        crit_mul *= 1.25 if self.legacy_v2 else 1.20
                        is_crit = True
                    if "skynet" in syns and c.get("mark_t", 0.0) > 0.0:
                        crit_mul *= 1.40
                        is_crit = True
                    if aura_crit > 0.0 and not is_crit and self.rng.random() < aura_crit:
                        crit_mul *= 1.40
                        is_crit = True
                    self._damage_target(
                        c, dmg * (j_decay ** idx_c) * crit_mul,
                        source_tid="shiba", crit=is_crit, shield_mul=sh_mul, shield_lock=sh_lock,
                    )
                self._emit("sfx", kind="shoot", vol=0.55)
                continue

            # 🦊 九尾狐分支：一次发射 3 枚火球锁定多目标
            if tw["id"] == "fox" and tw["lv"] >= 3 and tw.get("branch") == "b":
                in_r = [e for e in self.enemies if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tw["x"], tw["y"]) <= rng * rng]
                in_r.sort(key=lambda e: (-e["prog"], e["eid"]))
                targets = [target]
                for e in in_r:
                    if e is not target and len(targets) < 3:
                        targets.append(e)
                while len(targets) < 3:
                    targets.append(target)
                for ti, tg in enumerate(targets):
                    off = (ti - 1) * 7.0
                    self.bullets.append({
                        "kind": "fox", "branch": "b", "x": q6(tw["x"] + off), "y": q6(tw["y"] - 4),
                        "target_eid": tg["eid"], "dmg": dmg, "lv": tw["lv"],
                        "scorch": "scorch" in syns, "spd": 310.0, "col": "#FF6B6B",
                        "crit": False, "pierce": 0, "hit_eids": [],
                    })
                self._emit("sfx", kind="shoot", vol=0.52)
                continue

            # 🐱 狙击猫分支：超远穿透弹（最多穿透 2 怪，对精英/Boss 必暴击）
            if tw["id"] == "cat" and tw["lv"] >= 3 and tw.get("branch") == "b":
                ang = math.atan2(target["y"] - tw["y"], target["x"] - tw["x"])
                self.bullets.append({
                    "kind": "cat_sniper", "branch": "b", "x": q6(tw["x"]), "y": q6(tw["y"] - 4),
                    "vx": q6(math.cos(ang) * 560.0), "vy": q6(math.sin(ang) * 560.0),
                    "rem_dist": rng + 24.0, "dmg": dmg, "lv": 3,
                    "hawkeye": "hawkeye" in syns, "rhythm_crit": ("rhythm" in syns and tw["shot_count"] % 5 == 0),
                    "aura_crit": aura_crit, "pierce": 2, "hit_eids": [], "col": "#E64980",
                    "target_eid": target["eid"],
                })
                self._emit("sfx", kind="shoot", vol=0.55)
                continue

            # 常规追踪弹（cat / penguin / fox / owl）
            if tw["id"] == "cat":
                if self.legacy_v2:
                    shots = 2 if tw["lv"] == 3 else 1
                else:
                    shots = 3 if (tw["lv"] >= 3 and tw.get("branch") == "a") else 1
            else:
                shots = 1
            for s_i in range(shots):
                off = (s_i - (shots - 1) * 0.5) * 7.0 if shots > 1 else 0.0
                rhythm_crit = (tw["id"] == "cat" and "rhythm" in syns and (tw["shot_count"] * shots + s_i) % 5 == 0)
                self.bullets.append({
                    "kind": tw["id"], "branch": tw.get("branch") or "",
                    "x": q6(tw["x"] + off), "y": q6(tw["y"] - 4),
                    "target_eid": target["eid"], "dmg": dmg, "lv": tw["lv"],
                    "scorch": "scorch" in syns,
                    "candied": "candied" in syns,
                    "hawkeye": "hawkeye" in syns,
                    "rhythm_crit": rhythm_crit,
                    "aura_crit": aura_crit,
                    "spd": 390.0 if tw["id"] in ("cat", "owl") else 305.0,
                    "col": spec["col"],
                })
            self._emit("sfx", kind="freeze" if tw["id"] == "penguin" else "shoot", vol=0.48)

        # 5) 子弹飞行与命中
        enemy_by_id = {e["eid"]: e for e in self.enemies if e["hp"] > 0.0}
        obs_by_id = {o["eid"]: o for o in self.obstacles.values() if o["hp"] > 0.0}
        kept_b: list[dict[str, Any]] = []

        for b in self.bullets:
            if b["kind"] == "cat_sniper":
                step_x = b["vx"] * dt
                step_y = b["vy"] * dt
                b["x"] = q6(b["x"] + step_x)
                b["y"] = q6(b["y"] + step_y)
                b["rem_dist"] = q6(b["rem_dist"] - math.sqrt(step_x * step_x + step_y * step_y))
                hit_done = False
                # 优先检查是否命中障碍集火目标
                tg_obs = obs_by_id.get(b.get("target_eid"))
                if tg_obs is not None and tg_obs["eid"] not in b["hit_eids"]:
                    if CFG.dist_sq(b["x"], b["y"], tg_obs["x"], tg_obs["y"]) <= 22.0 * 22.0:
                        self._damage_target(tg_obs, b["dmg"], source_tid="cat")
                        b["hit_eids"].append(tg_obs["eid"])
                        b["pierce"] -= 1
                        if b["pierce"] <= 0:
                            hit_done = True
                if not hit_done:
                    for en in self.enemies:
                        if en["hp"] <= 0.0 or en["eid"] in b["hit_eids"]:
                            continue
                        hit_r = en["r"] + 10.0
                        if CFG.dist_sq(b["x"], b["y"], en["x"], en["y"]) <= hit_r * hit_r:
                            is_crit = bool(en.get("elite") or b.get("rhythm_crit"))
                            if not is_crit and b.get("aura_crit", 0.0) > 0.0 and self.rng.random() < b["aura_crit"]:
                                is_crit = True
                            cmul = 1.60 if is_crit else 1.0
                            if is_crit and b.get("hawkeye") and en["mark_t"] > 0.0:
                                cmul += 0.50  # 🎯 鹰眼锁定：对标记目标暴击伤害 +50%
                            self._damage_target(en, b["dmg"] * cmul, source_tid="cat", crit=is_crit)
                            b["hit_eids"].append(en["eid"])
                            b["pierce"] -= 1
                            if b["pierce"] <= 0:
                                hit_done = True
                                break
                if not hit_done and b["rem_dist"] > 0.0 and 0 <= b["x"] <= self.W and CFG.HUD_H <= b["y"] <= self.H:
                    kept_b.append(b)
                continue

            tg = enemy_by_id.get(b["target_eid"]) or obs_by_id.get(b["target_eid"])
            if tg is None or tg["hp"] <= 0.0:
                continue
            dx, dy = tg["x"] - b["x"], tg["y"] - b["y"]
            dist = math.sqrt(dx * dx + dy * dy)
            step = b["spd"] * dt
            if dist <= step + 8.0:
                self._resolve_bullet_hit(b, tg)
                continue
            b["x"] = q6(b["x"] + dx / dist * step)
            b["y"] = q6(b["y"] + dy / dist * step)
            kept_b.append(b)
        self.bullets = kept_b

        # 6) 清理已阵亡怪物
        self.enemies = [e for e in self.enemies if e["hp"] > 0.0]

    def _resolve_bullet_hit(self, b: dict[str, Any], tg: dict[str, Any]) -> None:
        kind = b["kind"]
        lv = int(b["lv"])
        br = b.get("branch") or ""
        if kind == "fox":
            if lv >= 3 and br in ("a", "b"):
                rad = float(CFG.TD_TOWER_BY_ID["fox"]["branches"][br]["splash"])
            else:
                rad = (48.0 + lv * 10.0) if self.legacy_v2 else float(CFG.TD_TOWER_BY_ID["fox"]["splash"][lv - 1])
            if b.get("scorch"):
                rad += 22.0 if self.legacy_v2 else 20.0
            burn = (14.0 if self.legacy_v2 else 12.0) * lv if b.get("scorch") else 0.0
            self._emit("ring", x=tg["x"], y=tg["y"], r=8.0, max_r=rad, col="#FF6B6B" if b.get("scorch") else "#FF922B", life=0.34)
            r2 = rad * rad
            for e in list(self.enemies):
                if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tg["x"], tg["y"]) <= r2:
                    self._damage_target(e, b["dmg"], source_tid="fox", burn_dps=burn)
            if tg.get("is_obs"):
                self._damage_target(tg, b["dmg"], source_tid="fox")
            # 熔岩狐分支 A：留下 3s 持续火圈（场上最多同时保留 8 个防堆叠溢出）
            if lv >= 3 and br == "a":
                bcfg = CFG.TD_TOWER_BY_ID["fox"]["branches"]["a"]
                self.zones.append({
                    "x": tg["x"], "y": tg["y"], "rad": float(bcfg["lava_rad"]),
                    "dps": float(bcfg["lava_dps"]), "life": float(bcfg["lava_dur"]), "max_life": float(bcfg["lava_dur"]),
                })
                if len(self.zones) > 8:
                    self.zones.pop(0)
            self._emit("sfx", kind="boom", vol=0.52)
        elif kind == "penguin":
            if self.legacy_v2:
                rad = 46.0 + lv * 8.0
                slow = 0.38 + lv * 0.07
                sdur = 2.4
            elif lv >= 3 and br in ("a", "b"):
                bcfg = CFG.TD_TOWER_BY_ID["penguin"]["branches"][br]
                rad, slow, sdur = float(bcfg["splash"]), float(bcfg["slow"]), float(bcfg["slow_dur"])
            else:
                spec = CFG.TD_TOWER_BY_ID["penguin"]
                rad, slow, sdur = float(spec["splash"][lv - 1]), float(spec["slow"][lv - 1]), float(spec["slow_dur"][lv - 1])
            self._emit("ring", x=tg["x"], y=tg["y"], r=8.0, max_r=rad, col="#74C0FC", life=0.30)
            r2 = rad * rad
            for e in list(self.enemies):
                if e["hp"] > 0.0 and CFG.dist_sq(e["x"], e["y"], tg["x"], tg["y"]) <= r2:
                    self._damage_target(e, b["dmg"], source_tid="penguin", slow=slow, slow_dur=sdur)
                    if e["hp"] > 0.0:
                        # 冰晶企鹅分支 B：概率冻结 0.8s
                        if lv >= 3 and br == "b":
                            bcfg = CFG.TD_TOWER_BY_ID["penguin"]["branches"]["b"]
                            if self.rng.random() < float(bcfg["freeze_chance"]):
                                self._apply_stun(e, float(bcfg["freeze_dur"]), "🧊 冰晶冻结!")
                        # 🍬 冰糖陷阱羁绊：蜂蜜中的敌人受企鹅减速时定身 0.7s
                        if b.get("candied") and e["honey_t"] > 0.0 and e["candy_cd"] <= 0.0:
                            e["candy_cd"] = 2.6
                            self._apply_stun(e, 0.7, "🍬 冰糖定身!")
            if tg.get("is_obs"):
                self._damage_target(tg, b["dmg"], source_tid="penguin")
        elif kind == "owl":
            vuln = float(CFG.tower_stat({"id": "owl", "lv": lv, "branch": br}, "mark_vuln", 0.15))
            mdur = float(CFG.tower_stat({"id": "owl", "lv": lv, "branch": br}, "mark_dur", 3.2))
            was_marked = (not tg.get("is_obs")) and tg.get("mark_t", 0.0) > 0.0
            if not tg.get("is_obs"):
                tg["mark_t"] = max(tg["mark_t"], mdur)
                tg["mark_vuln"] = max(tg["mark_vuln"], vuln)
                tg["dodge_t"] = 0.0
            extra = float(CFG.TD_TOWER_BY_ID["owl"]["branches"]["b"]["marked_bonus"]) if (lv >= 3 and br == "b" and was_marked) else 0.0
            self._damage_target(tg, b["dmg"] + extra, source_tid="owl", crit=(extra > 0.0), ignore_dodge=True)
        else:
            # 🐱 泡泡猫（含节奏连射第 5 发必暴 + 鹰眼锁定暴伤 +50%）
            is_crit = bool(b.get("rhythm_crit"))
            if not is_crit and b.get("aura_crit", 0.0) > 0.0 and self.rng.random() < b["aura_crit"]:
                is_crit = True
            cmul = (1.65 + 0.35 * self.card_count("syn_rhythm")) if is_crit else 1.0
            if is_crit and b.get("hawkeye") and (not tg.get("is_obs")) and tg.get("mark_t", 0.0) > 0.0:
                cmul += 0.50 + 0.35 * self.card_count("syn_rhythm")
            self._damage_target(tg, b["dmg"] * cmul, source_tid="cat", crit=is_crit)

    # ---------------------------------------------------------------- 断局存档与向后兼容读档
    def export_endless_state(self) -> dict[str, Any] | None:
        if not self.endless or not self.running or self.game_over or self.wave < 1:
            return None
        return {
            "v": 3,
            "map_idx": self.map_idx,
            "diff": self.diff,
            "daily_mode": self.daily_mode,
            "seed": self.seed_str,
            "mutators": list(self.mutators),
            "roguelike_cards": list(self.roguelike_cards),
            "pending_cards": list(self.pending_cards),
            "monsters_seen": sorted(self.monsters_seen),
            "wave": max(1, self.wave - (1 if (self._spawn_q or self.enemies) else 0)),
            "gold": int(self.gold),
            "hearts": int(self.hearts),
            "max_hearts": int(self.max_hearts),
            "score": int(self.score),
            "kills": int(self.kills),
            "normal_kills": int(self.normal_kills),
            "elite_kills": int(self.elite_kills),
            "boss_kills": int(self.boss_kills),
            "cleared_obs": int(self.cleared_obs),
            "ult_uses": int(self.ult_uses),
            "towers": [
                {
                    "c": tw["col"], "r": tw["row"], "id": tw["id"], "lv": tw["lv"],
                    "branch": tw.get("branch", ""), "spent": tw["spent"],
                    "charges": tw.get("charges", 0),
                }
                for tw in sorted(self.towers.values(), key=lambda t: t["eid"])
            ],
            "obstacles": [
                {
                    "c": ob["col"], "r": ob["row"], "kind": ob["kind"],
                    "hp": int(ob["hp"]), "max_hp": int(ob["max_hp"]), "gold": int(ob["gold"]),
                }
                for ob in sorted(self.obstacles.values(), key=lambda o: o["eid"])
            ],
        }

    def load_endless_state(self, st: dict[str, Any]) -> bool:
        """向后兼容 2.0 存档（无 v/branch/charges/normal_kills/roguelike_cards 字段时安全兜底）。"""
        if not isinstance(st, dict) or not st.get("wave"):
            return False
        self.map_idx = int(st.get("map_idx", 0)) % len(CFG.TD_MAPS)
        self.diff = st.get("diff") if st.get("diff") in CFG.TD_DIFF_CFG else "normal"
        self.daily_mode = bool(st.get("daily_mode", False))
        self.mutators = [str(m) for m in (st.get("mutators") or []) if str(m) in CFG.TD_MUTATOR_BY_ID]
        self._mut_set = set(self.mutators)
        self.roguelike_cards = [str(c) for c in (st.get("roguelike_cards") or []) if str(c) in CFG.TD_CARD_BY_ID]
        self._card_counts = {}
        for cid in self.roguelike_cards:
            self._card_counts[cid] = self._card_counts.get(cid, 0) + 1
        self.pending_cards = [str(c) for c in (st.get("pending_cards") or []) if str(c) in CFG.TD_CARD_BY_ID]
        self.monsters_seen = {str(m) for m in (st.get("monsters_seen") or []) if str(m) in CFG.TD_MONSTER_BY_ID}
        self.endless = True
        self._init_map_state()
        self.wave = max(0, int(st.get("wave", 1)))
        self.gold = max(0, int(st.get("gold", 260)))
        self.max_hearts = max(1, int(st.get("max_hearts", 10)))
        self.hearts = max(1, min(self.max_hearts, int(st.get("hearts", self.max_hearts))))
        self.score = max(0, int(st.get("score", 0)))
        self.kills = max(0, int(st.get("kills", 0)))
        self.normal_kills = max(0, int(st.get("normal_kills", self.kills)))
        self.elite_kills = max(0, int(st.get("elite_kills", 0)))
        self.boss_kills = max(0, int(st.get("boss_kills", 0)))
        self.cleared_obs = max(0, int(st.get("cleared_obs", 0)))
        self.ult_uses = max(0, int(st.get("ult_uses", 0)))
        self.towers.clear()
        for td in st.get("towers") or []:
            tid = td.get("id")
            if tid not in CFG.TD_TOWER_BY_ID:
                continue
            c, r = int(td.get("c", 0)), int(td.get("r", 0))
            if not (0 <= c < CFG.COLS and 0 <= r < CFG.ROWS):
                continue
            place = CFG.TD_TOWER_BY_ID[tid].get("place", "grass")
            if place == "path" and (c, r) not in self.path_tiles:
                continue
            if place == "grass" and (c, r) in self.path_tiles:
                continue
            lv = max(1, min(3, int(td.get("lv", 1))))
            br = str(td.get("branch") or ("a" if lv >= 3 else ""))
            tw = self._make_tower((c, r), tid, lv=lv, branch=br, spent=int(td.get("spent", CFG.TD_TOWER_BY_ID[tid]["cost"])))
            if tid == "bear" and "charges" in td:
                tw["charges"] = max(0, min(tw["max_charges"], int(td["charges"])))
            self.towers[(c, r)] = tw
        self.obstacles.clear()
        for ob in st.get("obstacles") or []:
            c, r, kind = int(ob.get("c", 0)), int(ob.get("r", 0)), str(ob.get("kind", "carrot"))
            if (c, r) in self.path_tiles or (c, r) in self.towers or kind not in CFG.OBSTACLE_CFG:
                continue
            x, y = CFG.tile_center(c, r)
            mhp = max(1, int(ob.get("max_hp", 150)))
            hp = max(1, min(mhp, int(ob.get("hp", mhp))))
            self.obstacles[(c, r)] = {
                "eid": self._alloc_id(), "col": c, "row": r, "kind": kind,
                "hp": float(hp), "max_hp": float(mhp), "gold": int(ob.get("gold", 80)),
                "x": x, "y": y, "is_obs": True, "flash_t": 0.0,
            }
        self._recompute_synergies()
        self._wave_gap = 2.0
        self.enemies.clear()
        self.bullets.clear()
        self.zones.clear()
        self._spawn_q.clear()
        self.game_over = False
        self.victory = False
        self.finished = False
        self.running = True
        self._emit("text", x=self.W * 0.5, y=self.H * 0.44, t=f"▶ 已恢复无尽第 {self.wave + 1} 波阵型!", col="#51CF66", life=1.6)
        return True

    # ---------------------------------------------------------------- 确定性状态哈希快照
    def snapshot_for_hash(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "wave": self.wave,
            "gold": self.gold,
            "hearts": self.hearts,
            "score": self.score,
            "kills": self.kills,
            "victory": self.victory,
            "game_over": self.game_over,
            "mutators": list(self.mutators),
            "cards": list(self.roguelike_cards),
            "towers": [
                [tw["col"], tw["row"], tw["id"], tw["lv"], tw["branch"], tw["charges"], sorted(tw["synergies"])]
                for tw in sorted(self.towers.values(), key=lambda t: (t["col"], t["row"]))
            ],
            "enemies": [
                [e["eid"], e["kind"], round(e["hp"], 2), round(e["shield"], 2), round(e["x"], 2), round(e["y"], 2)]
                for e in self.enemies
            ],
        }


def make_td_sim(seed_str: str, cfg: dict[str, Any]) -> TDSim:
    """供回放验分与 ReplayPlayer 使用的标准工厂函数。"""
    c = cfg if isinstance(cfg, dict) else {}
    return TDSim(
        seed_str=str(seed_str),
        map_idx=int(c.get("map_idx", 0) or 0),
        diff=str(c.get("diff") or "normal"),
        endless=bool(c.get("endless", False)),
        daily_mode=bool(c.get("daily_mode", False)),
        legacy_v2=bool(c.get("legacy_v2", False)),
        mutators=list(c.get("mutators") or ()),
        mode=str(c.get("mode") or "") or None,
        custom_map=c.get("custom_map") if isinstance(c.get("custom_map"), dict) else None,
    )


def evaluate_td_achievements(
    sim: TDSim,
    *,
    won: bool = False,
    prev_achievements: set[str] | None = None,
    synergies_unlocked: set[str] | None = None,
    challenges_done: int = 0,
    challenge_kind: str = "",
) -> tuple[list[str], list[str]]:
    """
    判定本局新达成的保卫战成就与里程碑装扮。
    返回 (newly_unlocked_achievement_ids, eligible_accessory_ids)。
    """
    have = set(prev_achievements or ())
    syns = set(synergies_unlocked or ()) | set(sim.synergies_activated)
    completed_wave = sim.wave if (won or sim.victory) else max(0, sim.wave - (1 if (sim._spawn_q or sim.enemies) else 0))
    newly: list[str] = []

    def _chk(aid: str, cond: bool) -> None:
        if cond and aid not in have:
            have.add(aid)
            newly.append(aid)

    is_clear = bool(won or sim.victory or (not sim.endless and completed_wave >= sim.max_waves))
    _chk("first_clear", is_clear)
    _chk("gold_carrot", is_clear and sim.hearts >= sim.max_hearts)
    _chk("nightmare_clear", is_clear and sim.diff == "nightmare")
    _chk("all_synergies", len(syns) >= len(CFG.TD_SYNERGIES))
    _chk("streak_20", sim.max_kill_streak >= 20)
    _chk("daily_1", challenge_kind == "daily" and is_clear)
    _chk("challenge_3", challenges_done >= 3)
    _chk("endless_20", sim.endless and completed_wave >= 20)
    _chk("endless_30", sim.endless and (completed_wave >= 30 or sim.wave >= 30))
    _chk("endless_50", sim.endless and completed_wave >= 50)

    accs: list[str] = []
    if is_clear or completed_wave >= 10:
        accs.append("carrot_hat")
    if "endless_50" in have:
        accs.append("td_crown")
    if "all_synergies" in have:
        accs.append("syn_halo")
    if "nightmare_clear" in have or "challenge_3" in have:
        accs.append("owl_goggles")
    return newly, accs
