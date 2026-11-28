"""
《🌻 萌宠大战捣蛋怪 3.0》纯确定性模拟核心（严格零 Qt 依赖、零全局 random、零墙钟时间）。
特性：
  · 固定步长 TICK_RATE = 30Hz，完整支持回放录制、验证与跨进程一致
  · 兼容 2.0 回归模式 (legacy_v2=True) 与 3.0 完整规则：
      - 6 项平衡修正（噩梦下波预告+1张应急辣椒、魔术怪半血以上秒杀不召唤、磁力小熊冷却+削血递减、
        双发柴犬种在豌豆小猫上差价升级、樱桃/辣椒冷却校准、普通初始阳光125）
      - 14 种防线单位 + 12 种捣蛋怪全克制交互（抛射越盾、三路射击、地鼠埋伏、长颈鹿挡跳、猫头鹰照明对空、夜光蘑菇）
      - 3 种场景（白天/夜晚含墓碑伏兵/浓雾含照明视野）+ 2 种特殊玩法关（传送带/砸罐子）
      - 16 条每日/每周词条 + 20 张无尽强化卡 + 无尽每10波轮换场景
      - 节奏爽感事件：大波3s预警、惊险救场加分、小推车慢动作、金色75大阳光、连杀/暴击/Boss慢动作
      - 「我是捣蛋怪」异步对战模式（进攻者花捣蛋币投放怪物，确定性模拟胜负与回放）
"""
from __future__ import annotations

import math
from typing import Any

from ..arcade_common.determinism import DeterministicSimBase, q4, q6
from . import pvz_config as CFG


class PvZSim(DeterministicSimBase):
    """《萌宠大战捣蛋怪 3.0》零 Qt 确定性模拟核心。"""

    GAME_KEY = "pvz"
    W = CFG.MOWER_W + CFG.COLS * CFG.CELL_W
    H = CFG.HUD_H + CFG.LANES * CFG.CELL_H

    def __init__(
        self,
        seed_str: str = "default",
        *,
        diff: str = "normal",
        scene: str = "day",
        endless: bool = False,
        daily_mode: bool = False,
        legacy_v2: bool = False,
        special_mode: str = "",          # "" | "conveyor" | "vase" | "i_zombie"
        deck: list[str] | tuple[str, ...] | None = None,
        mutators: list[str] | tuple[str, ...] | None = None,
        defense_layout: dict[str, Any] | None = None,
        mode: str | None = None,
    ) -> None:
        self.diff = diff if diff in CFG.PVZ_DIFF_CFG else "normal"
        self.scene = scene if scene in CFG.PVZ_SCENE_BY_ID else "day"
        self.endless = bool(endless)
        self.daily_mode = bool(daily_mode)
        self.legacy_v2 = bool(legacy_v2)
        self.mutators: list[str] = [str(m) for m in (mutators or []) if str(m) in CFG.PVZ_MUTATOR_BY_ID]
        self._mut_set: set[str] = set(self.mutators)
        self.special_mode = str(special_mode or "")
        if "conveyor_only" in self._mut_set and not self.special_mode:
            self.special_mode = "conveyor"
        self.defense_layout: dict[str, Any] | None = None
        if isinstance(defense_layout, dict):
            ok_dl, _e, norm_dl = CFG.validate_pvz_defense(defense_layout)
            if ok_dl and norm_dl is not None:
                self.defense_layout = norm_dl
                self.scene = norm_dl["scene"]
                self.special_mode = "i_zombie"

        if legacy_v2:
            self.deck = ["sun", "pea", "ice", "nut", "shiba", "bomb", "chili", "magnet"]
        else:
            dcfg = CFG.PVZ_DIFF_CFG[self.diff]
            max_slots = 5 if "five_cards" in self._mut_set else int(dcfg["slots"])
            base_deck = list(deck) if deck else list(CFG.PVZ_DEFAULT_DECK)
            clean_d = []
            for pid in base_deck:
                if pid in CFG.PVZ_BY_ID and pid not in clean_d:
                    if "no_bomb" in self._mut_set and pid in ("bomb", "chili"):
                        continue
                    clean_d.append(pid)
            if not clean_d:
                clean_d = ["sun", "pea", "nut", "melon", "owl"]
            self.deck = clean_d[:max_slots]

        run_mode = mode or (self.special_mode if self.special_mode else ("daily" if self.daily_mode else ("endless" if self.endless else "standard")))
        cfg_dict: dict[str, Any] = {
            "diff": self.diff,
            "scene": self.scene,
            "endless": self.endless,
            "daily_mode": self.daily_mode,
            "legacy_v2": self.legacy_v2,
            "special_mode": self.special_mode,
            "deck": list(self.deck),
            "mutators": list(self.mutators),
        }
        if self.defense_layout is not None:
            cfg_dict["defense_layout"] = {
                "v": 1, "name": self.defense_layout["name"],
                "scene": self.defense_layout["scene"], "plants": self.defense_layout["plants"],
            }
        super().__init__(seed_str=seed_str, tick_rate=CFG.TICK_RATE, mode=run_mode, cfg=cfg_dict)

        self._next_eid = 1
        self.events: list[dict[str, Any]] = []
        self.collect_events = True

        self.running = True
        self.game_over = False
        self.victory = False

        self.sun = 125
        self.wave = 0
        self.max_waves = CFG.MAX_WAVES
        self.kills = 0
        self.close_saves = 0
        self.kill_streak = 0
        self.max_kill_streak = 0
        self._streak_t = 0.0
        self.free_chili_left = 0

        self.card_cds: dict[str, float] = {p["id"]: 0.0 for p in CFG.PVZ_PLANTS}
        self.plants: dict[tuple[int, int], dict[str, Any]] = {}
        self.zombies: list[dict[str, Any]] = []
        self.bullets: list[dict[str, Any]] = []
        self.suns: list[dict[str, Any]] = []
        self.mowers: list[dict[str, Any]] = []
        self.graves: set[tuple[int, int]] = set()
        self.conveyor_queue: list[str] = []
        self._conveyor_cd = 1.0
        self.vases: dict[tuple[int, int], dict[str, Any]] = {}
        self.vase_hand: list[str] = []
        self.attacker_coins = CFG.I_ZOMBIE_ATTACK_COINS
        self.attacker_spawned = 0

        self._spawn_q: list[dict[str, Any]] = []
        self._next_wave_preview: list[dict[str, Any]] = []
        self._spawn_cd = 0.0
        self._wave_gap = 2.6 if self.legacy_v2 else 5.5
        self._surge_warn_t = 0.0
        self._sky_sun_cd = 3.2

        self.roguelike_cards: list[str] = []
        self.pending_cards: list[str] = []
        self._card_counts: dict[str, int] = {}
        self.monsters_seen: set[str] = set()
        self.scene_rotations = 0

        # 平衡遥测
        self.damage_by_plant: dict[str, float] = {p["id"]: 0.0 for p in CFG.PVZ_PLANTS}
        self.planted_by_id: dict[str, int] = {p["id"]: 0 for p in CFG.PVZ_PLANTS}
        self.mowers_used = 0
        self.leaks = 0

        self._init_stage()

    def _alloc_id(self) -> int:
        eid = self._next_eid
        self._next_eid += 1
        return eid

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

    def card_count(self, cid: str) -> int:
        return self._card_counts.get(cid, 0)

    def plant_cost(self, pid: str) -> int:
        if self.special_mode in ("conveyor", "vase"):
            return 0
        spec = CFG.PVZ_BY_ID[pid]
        base = int(spec.get("v2_cost", spec["cost"])) if self.legacy_v2 else int(spec["cost"])
        if self.card_count("discount") > 0:
            base = max(25, int((base * (0.85 ** self.card_count("discount"))) // 5) * 5)
        return base

    def plant_cd(self, pid: str) -> float:
        base = float(CFG.PVZ_BY_ID[pid]["cd"])
        if self.legacy_v2:
            return base
        mul = 0.70 if "fast_cd" in self._mut_set else 1.0
        mul *= 0.82 ** self.card_count("cd_fast")
        if pid in ("bomb", "chili"):
            mul *= 0.75 ** self.card_count("boom_cd")
        return max(1.2, q4(base * mul))

    def _init_stage(self) -> None:
        dcfg = (CFG.LEGACY_V2_DIFF_CFG if self.legacy_v2 else CFG.PVZ_DIFF_CFG)[self.diff]
        sun0 = int(dcfg["sun"])
        if not self.legacy_v2 and "rich_sun" in self._mut_set:
            sun0 += 125
        self.sun = 0 if self.special_mode in ("conveyor", "vase", "i_zombie") else sun0
        self.free_chili_left = 0 if (self.legacy_v2 or self.special_mode) else int(dcfg.get("free_chili", 0))
        active_lanes = set() if self.special_mode == "i_zombie" else set(dcfg["mowers"])
        self.mowers = [
            {"lane": r, "x": CFG.MOWER_W * 0.5, "y": CFG.HUD_H + r * CFG.CELL_H + CFG.CELL_H * 0.5,
             "active": False, "used": (r not in active_lanes)}
            for r in range(CFG.LANES)
        ]
        self.plants.clear()
        self.zombies.clear()
        self.bullets.clear()
        self.suns.clear()
        self.graves.clear()
        self.vases.clear()
        self.vase_hand.clear()
        self.conveyor_queue.clear()

        if self.special_mode == "i_zombie" and self.defense_layout is not None:
            for c, r, pid in self.defense_layout["plants"]:
                self._place_plant_raw(int(c), int(r), str(pid))
            self.attacker_coins = CFG.I_ZOMBIE_ATTACK_COINS
            self.attacker_spawned = 0
            return

        if self.special_mode == "vase":
            # 18 个神秘陶罐：10 个隐藏防线单位 + 8 只捣蛋怪
            cells = [(c, r) for r in range(CFG.LANES) for c in range(4, CFG.COLS)]
            self.rng.shuffle(cells)
            chosen = cells[:18]
            plant_pool = ["pea", "ice", "nut", "melon", "mine", "owl", "shiba", "giraffe", "bomb", "chili"]
            z_pool = ["normal", "normal", "bucket", "vaulter", "shield_door", "football", "magician", "kangaroo"]
            contents: list[tuple[str, str]] = [("plant", self.rng.choice(plant_pool)) for _ in range(10)]
            contents += [("zombie", z) for z in z_pool]
            self.rng.shuffle(contents)
            for cell, (kind, val) in zip(chosen, contents):
                x, y = CFG.cell_center(cell[0], cell[1])
                self.vases[cell] = {"col": cell[0], "row": cell[1], "x": x, "y": y, "kind": kind, "val": val}
            return

        if self.special_mode == "conveyor":
            for _ in range(3):
                self._push_conveyor_card()
        # 场景墓碑生成（夜晚 / 浓雾）
        self._init_scene_graves()
        # 预生成第 1 波预览（噩梦与 3.0 下一波预告）
        self._next_wave_preview = self._gen_wave_queue(1)

    def _init_scene_graves(self) -> None:
        self.graves.clear()
        n_g = int(CFG.PVZ_SCENE_BY_ID[self.scene]["graves"])
        if n_g <= 0 or self.legacy_v2:
            return
        cands = [(c, r) for r in range(CFG.LANES) for c in range(5, CFG.COLS) if (c, r) not in self.plants]
        self.rng.shuffle(cands)
        for cell in cands[:n_g]:
            self.graves.add(cell)

    def _push_conveyor_card(self) -> None:
        if len(self.conveyor_queue) >= 8:
            return
        pool = ["pea", "ice", "nut", "melon", "tri", "mine", "giraffe", "owl", "bomb", "chili", "magnet"]
        weights = [18, 12, 12, 12, 8, 10, 8, 10, 6, 5, 8]
        self.conveyor_queue.append(self.rng.choices(pool, weights=weights, k=1)[0])

    def _gen_wave_queue(self, wv: int) -> list[dict[str, Any]]:
        return CFG.build_pvz_wave(
            wv, self.diff, self.rng, scene=self.scene, legacy_v2=self.legacy_v2, mutator_ids=self._mut_set
        )

    def next_wave_summary(self) -> dict[str, Any]:
        """返回下一波预告摘要（怪物种类集合与出现路线集合）。"""
        if not self._next_wave_preview:
            return {"wave": self.wave + 1, "kinds": [], "lanes": []}
        kinds = sorted({z["kind"] for z in self._next_wave_preview})
        lanes = sorted({int(z["lane"]) for z in self._next_wave_preview})
        return {"wave": self.wave + 1, "kinds": kinds, "lanes": lanes}

    def is_cell_foggy(self, col: int, lane: int) -> bool:
        """检查格子是否被浓雾遮挡（萤火猫头鹰驱散周围浓雾）。"""
        fog_cols = int(CFG.PVZ_SCENE_BY_ID[self.scene]["fog_cols"])
        if fog_cols <= 0 or col < CFG.COLS - fog_cols:
            return False
        rad = 2 + self.card_count("owl_pierce")
        for (pc, pr), pl in self.plants.items():
            if pl["id"] == "owl" and max(abs(col - pc), abs(lane - pr)) <= rad:
                return False
        return True

    # ---------------------------------------------------------------- 玩家操作分发（供回放/UI共用）
    def _handle_action(self, op: str, args: Any) -> bool:
        if op == "plant":
            return self._do_plant(int(args[0]), int(args[1]), str(args[2]))
        if op == "shovel":
            return self._do_shovel(int(args[0]), int(args[1]))
        if op == "collect_sun":
            return self._do_collect_sun(int(args))
        if op == "collect_near":
            return self._do_collect_near(float(args[0]), float(args[1]), float(args[2]))
        if op == "free_chili":
            return self._do_free_chili(int(args[0]), int(args[1]))
        if op == "smash_vase":
            return self._do_smash_vase(int(args[0]), int(args[1]))
        if op == "pick_card":
            return self._do_pick_card(str(args or ""))
        if op == "spawn_zombie":
            return self._do_spawn_attacker_zombie(int(args[0]), str(args[1]))
        if op == "endless":
            return self._do_continue_endless()
        return False

    def plant_at(self, col: int, lane: int, pid: str) -> bool:
        return self.apply_action("plant", [int(col), int(lane), str(pid)])

    def shovel_at(self, col: int, lane: int) -> bool:
        return self.apply_action("shovel", [int(col), int(lane)])

    def collect_sun(self, sun_eid: int) -> bool:
        return self.apply_action("collect_sun", int(sun_eid))

    def collect_suns_near(self, px: float, py: float, radius: float = 38.0) -> bool:
        return self.apply_action("collect_near", [round(px, 1), round(py, 1), round(radius, 1)])

    def use_free_chili(self, col: int, lane: int) -> bool:
        return self.apply_action("free_chili", [int(col), int(lane)])

    def smash_vase(self, col: int, lane: int) -> bool:
        return self.apply_action("smash_vase", [int(col), int(lane)])

    def pick_card(self, card_id: str) -> bool:
        return self.apply_action("pick_card", str(card_id))

    def spawn_attacker_zombie(self, lane: int, zkind: str) -> bool:
        return self.apply_action("spawn_zombie", [int(lane), str(zkind)])

    def continue_endless(self) -> bool:
        return self.apply_action("endless", None)

    def can_plant_at(self, col: int, lane: int, pid: str) -> bool:
        if not self.running or self.game_over or self.victory:
            return False
        if not (0 <= col < CFG.COLS and 0 <= lane < CFG.LANES):
            return False
        if (col, lane) in self.graves or (col, lane) in self.vases:
            return False
        spec = CFG.PVZ_BY_ID.get(pid)
        if spec is None:
            return False
        if not self.legacy_v2 and "no_bomb" in self._mut_set and pid in ("bomb", "chili"):
            return False
        existing = self.plants.get((col, lane))
        # 平衡修正 4：3.0 模式下双发柴犬只能种在已有的豌豆小猫上升级（传送带/砸罐子除外）
        if (not self.legacy_v2) and spec.get("upgrade_from") and self.special_mode not in ("conveyor", "vase"):
            return existing is not None and existing["id"] == spec["upgrade_from"]
        return existing is None

    def _place_plant_raw(self, col: int, lane: int, pid: str) -> dict[str, Any]:
        spec = CFG.PVZ_BY_ID[pid]
        x, y = CFG.cell_center(col, lane)
        hp = float(spec["hp"])
        if not self.legacy_v2:
            if "glass_line" in self._mut_set:
                hp = max(40.0, hp * 0.70)
            if pid in ("nut", "giraffe") and self.card_count("hp_wall") > 0:
                hp *= 1.0 + 0.35 * self.card_count("hp_wall")
        if pid in ("bomb", "chili"):
            init_cd = 0.42
        elif pid == "magnet":
            init_cd = 0.30
        elif pid == "mine":
            arm = float(spec.get("arm_s", 4.0)) * (0.5 ** self.card_count("mine_fast"))
            init_cd = arm
        elif pid in ("sun", "shroom"):
            init_cd = 3.0
        else:
            init_cd = 0.65
        pl = {
            "eid": self._alloc_id(),
            "id": pid, "col": col, "lane": lane, "x": q6(x), "y": q6(y),
            "hp": q4(hp), "max_hp": q4(hp),
            "cd": q6(init_cd), "recoil": 0.0,
            "armed": (pid != "mine"),
            "mag_hits": 0,
        }
        self.plants[(col, lane)] = pl
        self.planted_by_id[pid] = self.planted_by_id.get(pid, 0) + 1
        return pl

    def _do_plant(self, col: int, lane: int, pid: str) -> bool:
        if not self.can_plant_at(col, lane, pid):
            return False
        if self.special_mode == "conveyor":
            if pid not in self.conveyor_queue:
                return False
            self.conveyor_queue.remove(pid)
        elif self.special_mode == "vase":
            if pid not in self.vase_hand:
                return False
            self.vase_hand.remove(pid)
        else:
            cost = self.plant_cost(pid)
            if self.sun < cost or self.card_cds.get(pid, 0.0) > 0.0:
                self._emit("sfx", kind="hurt", vol=0.45)
                return False
            self.sun -= cost
            self.card_cds[pid] = self.plant_cd(pid)
        pl = self._place_plant_raw(col, lane, pid)
        self._emit("ring", x=pl["x"], y=pl["y"], r=10.0, max_r=34.0, col=CFG.PVZ_BY_ID[pid]["col"], life=0.30)
        if pid == "shiba" and not self.legacy_v2:
            self._emit("text", x=pl["x"], y=pl["y"] - 16, t="🐕 进化·双发柴犬!", col="#FFD43B", life=0.95)
        self._emit("sfx", kind="build", vol=0.72)
        return True

    def _do_free_chili(self, col: int, lane: int) -> bool:
        if self.free_chili_left <= 0 or not self.running or self.game_over or self.victory:
            return False
        if not (0 <= col < CFG.COLS and 0 <= lane < CFG.LANES) or (col, lane) in self.plants:
            return False
        self.free_chili_left -= 1
        pl = self._place_plant_raw(col, lane, "chili")
        self._emit("text", x=pl["x"], y=pl["y"] - 18, t="🌶️ 应急救场辣椒!", col="#FFD43B", life=1.0)
        self._emit("sfx", kind="build", vol=0.8)
        return True

    def _do_shovel(self, col: int, lane: int) -> bool:
        pl = self.plants.pop((col, lane), None)
        if pl is None:
            return False
        self._emit("text", x=pl["x"], y=pl["y"] - 10, t="🧹 已铲除", col="#ADB5BD", life=0.7)
        self._emit("sfx", kind="pop", vol=0.65)
        return True

    def _do_collect_sun(self, sun_eid: int) -> bool:
        for s in self.suns:
            if s["eid"] == sun_eid and not s["fly"]:
                s["fly"] = True
                self.sun += s["val"]
                self._emit("text", x=s["x"], y=s["y"] - 8, t=f"+{s['val']}☀️", col="#FFD43B", life=0.75)
                self._emit("sfx", kind="coin", vol=0.65)
                return True
        return False

    def _do_collect_near(self, px: float, py: float, radius: float) -> bool:
        hit = False
        r2 = radius * radius
        for s in self.suns:
            if s["fly"]:
                continue
            dx, dy = px - s["x"], py - s["y"]
            # 金色大阳光（75阳）仅允许手动近距点击（不自动大范围磁吸），半径 <= 32 视为精准点击
            if s.get("golden") and radius > 42.0:
                continue
            if dx * dx + dy * dy <= r2:
                s["fly"] = True
                self.sun += s["val"]
                lbl = f"✨+{s['val']}金阳!" if s.get("golden") else f"+{s['val']}☀️"
                self._emit("text", x=s["x"], y=s["y"] - 8, t=lbl, col="#FFD43B", life=0.85)
                self._emit("sfx", kind="coin", vol=0.72)
                hit = True
        return hit

    def _do_smash_vase(self, col: int, lane: int) -> bool:
        v = self.vases.pop((col, lane), None)
        if v is None:
            return False
        self._emit("ring", x=v["x"], y=v["y"], r=8.0, max_r=36.0, col="#E6A23C", life=0.32)
        self._emit("sfx", kind="shatter", vol=0.75)
        if v["kind"] == "plant":
            self.vase_hand.append(v["val"])
            p_spec = CFG.PVZ_BY_ID[v["val"]]
            self._emit("text", x=v["x"], y=v["y"] - 14, t=f"🎁 发现 {p_spec['ico']}{p_spec['name']}!", col="#51CF66", life=1.1)
        else:
            sp = CFG.PVZ_ZOMBIE_BY_ID[v["val"]]
            self._spawn_zombie_obj({
                "kind": v["val"], "hp": sp["hp"], "max_hp": sp["hp"],
                "shield": sp.get("shield", 0), "max_shield": sp.get("shield", 0),
                "spd": sp["spd"], "pts": sp["pts"],
                "vaulted": False, "jumps_left": 2 if v["val"] == "kangaroo" else (1 if v["val"] == "vaulter" else 0),
                "has_metal": bool(sp.get("metal", False)), "flying": bool(sp.get("flying", False)),
                "immune_slow": bool(sp.get("immune_slow", False)), "digging": (v["val"] == "digger"),
                "reverse_walk": False, "summoned": False, "lane": lane,
            }, start_x=v["x"])
            self._emit("text", x=v["x"], y=v["y"] - 14, t=f"👾 蹦出 {sp['ico']}{sp['name']}!", col="#FF6B6B", life=1.0)
        return True

    def _do_spawn_attacker_zombie(self, lane: int, zkind: str) -> bool:
        if self.special_mode != "i_zombie" or not self.running or self.game_over or self.victory:
            return False
        if not (0 <= lane < CFG.LANES) or zkind not in CFG.PVZ_ZOMBIE_BY_ID:
            return False
        sp = CFG.PVZ_ZOMBIE_BY_ID[zkind]
        cost = int(sp.get("atk_cost", 100))
        if self.attacker_coins < cost:
            self._emit("sfx", kind="hurt", vol=0.5)
            return False
        self.attacker_coins -= cost
        self.attacker_spawned += 1
        self._spawn_zombie_obj({
            "kind": zkind, "hp": sp["hp"], "max_hp": sp["hp"],
            "shield": sp.get("shield", 0), "max_shield": sp.get("shield", 0),
            "spd": sp["spd"], "pts": sp["pts"],
            "vaulted": False, "jumps_left": 2 if zkind == "kangaroo" else (1 if zkind == "vaulter" else 0),
            "has_metal": bool(sp.get("metal", False)), "flying": bool(sp.get("flying", False)),
            "immune_slow": bool(sp.get("immune_slow", False)), "digging": (zkind == "digger"),
            "reverse_walk": False, "summoned": False, "lane": lane,
        }, start_x=self.W - 22.0)
        self._emit("sfx", kind="pop", vol=0.6)
        return True

    def _do_pick_card(self, card_id: str) -> bool:
        if card_id not in self.pending_cards or card_id not in CFG.PVZ_CARD_BY_ID:
            return False
        self.pending_cards.clear()
        self.roguelike_cards.append(card_id)
        self._card_counts[card_id] = self._card_counts.get(card_id, 0) + 1
        c = CFG.PVZ_CARD_BY_ID[card_id]
        if card_id == "sun_drop":
            self.sun += 150
        elif card_id == "hp_wall":
            for pl in self.plants.values():
                if pl["id"] in ("nut", "giraffe"):
                    pl["max_hp"] = q4(pl["max_hp"] * 1.35)
                    pl["hp"] = pl["max_hp"]
        elif card_id == "heal_all":
            for pl in self.plants.values():
                pl["hp"] = q4(min(pl["max_hp"], pl["hp"] + pl["max_hp"] * 0.60))
        elif card_id == "mower_ref":
            fixed = 0
            for mw in self.mowers:
                if mw["used"] and not mw["active"] and fixed < 2:
                    mw["used"] = False
                    mw["x"] = CFG.MOWER_W * 0.5
                    fixed += 1
        self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 46, t=f"🃏 强化生效：{c['ico']} {c['name']}!", col=c["col"], life=1.5)
        self._emit("sfx", kind="combo", vol=0.8)
        return True

    def _do_continue_endless(self) -> bool:
        if not self.victory:
            return False
        self.endless = True
        self.victory = False
        self.finished = False
        self.running = True
        self._wave_gap = 2.2
        self._next_wave_preview = self._gen_wave_queue(self.wave + 1)
        return True

    # ---------------------------------------------------------------- 怪物生成 & 爆发技能
    def _spawn_zombie_obj(self, spec: dict[str, Any], *, start_x: float | None = None) -> dict[str, Any]:
        lane = int(spec["lane"])
        z = {
            **spec,
            "eid": self._alloc_id(),
            "hp": float(spec["hp"]),
            "max_hp": float(spec["max_hp"]),
            "shield": float(spec.get("shield", 0.0)),
            "max_shield": float(spec.get("max_shield", 0.0)),
            "x": q6(self.W + 16.0 if start_x is None else start_x),
            "y": q6(CFG.HUD_H + lane * CFG.CELL_H + CFG.CELL_H * 0.5),
            "slow_t": 0.0, "eat_cd": 0.0, "throw_cd": 2.4,
            "vault_t": 0.0, "flash_t": 0.0,
            "wob": q4(self.rng.uniform(0.0, 6.28)),
        }
        self.monsters_seen.add(z["kind"])
        self.zombies.append(z)
        return z

    def _damage_zombie(
        self,
        z: dict[str, Any],
        dmg: float,
        *,
        source_pid: str = "",
        lob: bool = False,
        ice: bool = False,
        burst: bool = False,
        crit: bool = False,
    ) -> float:
        if z["hp"] <= 0.0 or dmg <= 0.0:
            return 0.0
        eff = float(dmg)
        if not self.legacy_v2:
            if "glass_line" in self._mut_set:
                eff *= 1.25
            if "no_bomb" in self._mut_set and source_pid in ("pea", "ice", "shiba", "melon", "tri", "owl"):
                eff *= 1.15
            if self.card_count("dmg_all") > 0:
                eff *= 1.0 + 0.15 * self.card_count("dmg_all")
            if z["kind"] in ("boss", "football", "magician", "thrower") and self.card_count("boss_hunt") > 0:
                eff *= 1.0 + 0.25 * self.card_count("boss_hunt")
            if not crit and not burst and self.card_count("crit_all") > 0:
                if self.rng.random() < min(0.60, 0.15 * self.card_count("crit_all")):
                    eff *= 1.60
                    crit = True

        pre_hp = z["hp"]
        dealt = 0.0
        # 铁门盾牌吸收直线子弹（抛物线 lob 与范围爆发 burst 直接绕过铁门！）
        if (not lob) and (not burst) and z.get("shield", 0.0) > 0.0:
            absorb = min(z["shield"], eff)
            z["shield"] = q4(z["shield"] - absorb)
            eff -= absorb
            dealt += absorb
            if z["shield"] <= 0.0:
                z["has_metal"] = False
                self._emit("text", x=z["x"], y=z["y"] - 18, t="🚪 铁门破碎!", col="#74C0FC", life=0.75)
        if eff > 0.0:
            actual = min(z["hp"], eff)
            z["hp"] = q4(z["hp"] - eff)
            dealt += actual
        z["flash_t"] = 0.09
        if source_pid and source_pid in self.damage_by_plant:
            self.damage_by_plant[source_pid] += dealt
        if dealt >= 1.0:
            self._emit("dmg_num", x=z["x"], y=z["y"] - 10, val=int(round(dealt)), crit=crit)

        # 平衡修正 2：魔术召唤怪从半血(>55%)以上被一次爆发伤害直接击杀时，不触发召唤！
        if z["kind"] == "magician" and z["hp"] <= 0.0 and pre_hp > z["max_hp"] * 0.55 and not self.legacy_v2:
            z["summoned"] = True

        if ice and not z.get("immune_slow") and z["hp"] > 0.0:
            z["slow_t"] = max(z["slow_t"], 3.5)
        return dealt

    def _trigger_chili(self, pl: dict[str, Any]) -> None:
        lane = int(pl["lane"])
        y = CFG.HUD_H + lane * CFG.CELL_H + CFG.CELL_H * 0.5
        dmg = 680.0 * (1.0 + 0.25 * self.card_count("boom_cd"))
        self._emit("lane_fire", lane=lane, y=y, col="#FF5722", life=0.65)
        self._emit("text", x=self.W * 0.55, y=y - 14, t="🌶️ 整行烈焰清屏!", col="#FFD43B", life=1.1)
        self._emit("shake", amp=3.6, dur=0.22)
        for z in self.zombies:
            if z["lane"] == lane and z["hp"] > 0.0:
                self._damage_zombie(z, dmg, source_pid="chili", burst=True, crit=True)
        self._emit("sfx", kind="boom", vol=0.92)

    def _trigger_magnet(self, pl: dict[str, Any]) -> bool:
        """🧲 磁力小熊（平衡修正 3）：吸走 3×3 内铁桶/橄榄球盔/铁门盾/挖地镐，削血比例随触发次数递减。"""
        max_targets = 1 + self.card_count("mag_swift")
        cands = []
        for z in self.zombies:
            if z["hp"] <= 0.0 or not z.get("has_metal"):
                continue
            if abs(z["lane"] - pl["lane"]) <= 1 and abs(z["x"] - pl["x"]) <= CFG.CELL_W * 2.2:
                d = math.hypot(z["x"] - pl["x"], z["y"] - pl["y"])
                cands.append((d, int(z.get("eid", 0)), z))
        if not cands:
            return False
        cands.sort()
        decay_table = (0.28, 0.18, 0.10)
        for _, _, target in cands[:max_targets]:
            target["has_metal"] = False
            if target["kind"] == "shield_door":
                target["shield"] = 0.0
            if target["kind"] == "digger" and target.get("digging"):
                target["digging"] = False
                target["spd"] = 20.0
            if self.legacy_v2:
                strip_ratio = 0.45
            else:
                hits = int(pl.get("mag_hits", 0))
                strip_ratio = decay_table[min(hits, len(decay_table) - 1)]
                pl["mag_hits"] = hits + 1
            strip_dmg = max(1, int(target["max_hp"] * strip_ratio))
            target["hp"] = q4(max(1.0, target["hp"] - strip_dmg))
            self.damage_by_plant["magnet"] += strip_dmg
            if target["kind"] == "football":
                target["spd"] = q4(target["spd"] * 0.80)
            pl["recoil"] = 1.0
            self._emit("bolt", pts=[(target["x"], target["y"] - 12), (pl["x"], pl["y"])], col="#74C0FC", life=0.35)
            self._emit("text", x=target["x"], y=target["y"] - 20, t="🧲 吸走装备!", col="#74C0FC", life=0.95)
        self._emit("sfx", kind="magnet", vol=0.85)
        return True

    def _start_wave(self) -> None:
        self.wave += 1
        # 无尽模式每 10 波轮换场景（白天 -> 夜晚 -> 浓雾）
        if self.endless and not self.legacy_v2 and self.wave > 10 and (self.wave - 1) % 10 == 0:
            order = ("day", "night", "fog")
            self.scene = order[(order.index(self.scene) + 1) % len(order)]
            self.scene_rotations += 1
            self._init_scene_graves()
            sc_name = CFG.PVZ_SCENE_BY_ID[self.scene]["name"]
            self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 62, t=f"🌍 场景轮换：{sc_name}!", col="#63E6BE", life=2.0)

        self._spawn_q = self._next_wave_preview if self._next_wave_preview else self._gen_wave_queue(self.wave)
        self._next_wave_preview = self._gen_wave_queue(self.wave + 1)
        is_surge = (self.wave % 5 == 0)
        if is_surge and not self.legacy_v2:
            self._surge_warn_t = 3.0  # 大波前留 3 秒准备时间
            self._spawn_cd = 3.0
            self._emit("surge_warn", wave=self.wave)
            self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 40,
                       t=f"🚩 一大波捣蛋怪正在接近！(第 {self.wave} 波 · 3秒后冲锋)", col="#FF6B6B", life=2.8)
            # 夜晚/浓雾墓碑伏兵
            if self.graves or "night_ambush" in self._mut_set:
                amb_cells = sorted(self.graves) if self.graves else [(5, 1), (6, 3)]
                for gc, gr in amb_cells[:2]:
                    gx, _gy = CFG.cell_center(gc, gr)
                    sp = CFG.PVZ_ZOMBIE_BY_ID["normal"]
                    hp = int(sp["hp"] * (1.0 + (self.wave - 1) * 0.22))
                    self._spawn_zombie_obj({
                        "kind": "normal", "hp": hp, "max_hp": hp, "shield": 0, "max_shield": 0,
                        "spd": sp["spd"], "pts": 25, "vaulted": True, "jumps_left": 0,
                        "has_metal": False, "flying": False, "immune_slow": False,
                        "digging": False, "reverse_walk": False, "summoned": True, "lane": gr,
                    }, start_x=gx)
        else:
            self._spawn_cd = 0.45
            self._emit("text", x=self.W * 0.5, y=CFG.HUD_H + 34,
                       t=f"🧟 第 {self.wave} 波捣蛋怪逼近!", col="#FFFFFF", life=1.5)

    # ---------------------------------------------------------------- 效率导向综合评分
    def compute_score(self) -> int:
        dcfg = (CFG.LEGACY_V2_DIFF_CFG if self.legacy_v2 else CFG.PVZ_DIFF_CFG)[self.diff]
        if self.legacy_v2:
            return max(0, int(self.score))
        if self.special_mode == "i_zombie":
            return max(0, int(self.attacker_coins + (1000 if self.victory else 0)))
        sc = CFG.PVZ_SCORE_CFG
        completed_w = self.wave if self.victory else max(0, self.wave - (1 if (self._spawn_q or self.zombies) else 0))
        norm_w = min(completed_w, self.max_waves)
        end_w = max(0, completed_w - self.max_waves)
        clear_base = sc["clear_base"] if (self.victory or completed_w >= self.max_waves) else 0
        unused_mowers = sum(1 for m in self.mowers if not m["used"])
        mower_bonus = unused_mowers * sc["mower_pts"] if clear_base > 0 else 0
        sun_bonus = min(sc["sun_cap"], int(self.sun * sc["sun_ratio"]))
        close_bonus = min(sc["close_save_cap"], self.close_saves * sc["close_save_pts"])
        time_bonus = max(0, sc["time_cap"] - int(self.tick * self.dt * sc["time_decay_per_s"])) if clear_base > 0 else 0
        raw = clear_base + norm_w * sc["wave_pts"] + end_w * sc["endless_wave_pts"] + self.kills * 18 + mower_bonus + sun_bonus + close_bonus + time_bonus
        return max(0, int(round(raw * dcfg["mul"])))

    # ---------------------------------------------------------------- 主模拟步进（30Hz）
    def _step_one_tick(self) -> None:
        if not self.running or self.game_over or self.victory:
            return
        dt = self.dt
        dcfg = (CFG.LEGACY_V2_DIFF_CFG if self.legacy_v2 else CFG.PVZ_DIFF_CFG)[self.diff]

        for k in self.card_cds:
            if self.card_cds[k] > 0.0:
                self.card_cds[k] = max(0.0, q6(self.card_cds[k] - dt))
        if self._streak_t > 0.0:
            self._streak_t = max(0.0, q6(self._streak_t - dt))
            if self._streak_t <= 0.0:
                self.kill_streak = 0
        if self._surge_warn_t > 0.0:
            self._surge_warn_t = max(0.0, q6(self._surge_warn_t - dt))
        if self.pending_cards:
            return

        # 1) 天降阳光（白天场景；夜晚/浓雾/特殊关不掉自然阳光）
        sky_on = CFG.PVZ_SCENE_BY_ID[self.scene]["sky_sun"] and self.special_mode not in ("conveyor", "vase", "i_zombie")
        if sky_on:
            self._sky_sun_cd = q6(self._sky_sun_cd - dt)
            if self._sky_sun_cd <= 0.0:
                mul_cd = 1.8 if (not self.legacy_v2 and "half_sun_x2_capy" in self._mut_set) else 1.0
                self._sky_sun_cd = q6(self.rng.uniform(dcfg["sky_lo"], dcfg["sky_hi"]) * mul_cd)
                gold_prob = 0.0 if self.legacy_v2 else (0.36 if "golden_rain" in self._mut_set else (0.14 + 0.10 * self.card_count("sun_drop")))
                is_gold = self.rng.random() < gold_prob
                self.suns.append({
                    "eid": self._alloc_id(),
                    "x": q6(self.rng.uniform(CFG.MOWER_W + 40, self.W - 40)),
                    "y": q6(CFG.HUD_H + 6.0),
                    "target_y": q6(self.rng.uniform(CFG.HUD_H + 75, self.H - 40)),
                    "vy": 52.0, "val": 75 if is_gold else 25,
                    "golden": is_gold, "life": 10.5 if is_gold else 11.5, "fly": False,
                })

        # 1.5) 传送带模式发卡
        if self.special_mode == "conveyor":
            self._conveyor_cd = q6(self._conveyor_cd - dt)
            if self._conveyor_cd <= 0.0:
                self._conveyor_cd = 3.5
                self._push_conveyor_card()

        # 2) 波次刷怪 & 胜负判定
        if self.special_mode == "vase":
            if not self.vases and not self.zombies:
                self.victory = True
                self.finished = True
                self.running = False
                self.score = self.compute_score()
                self._emit("sfx", kind="win", vol=0.85)
                self._emit("victory", score=self.score, wave=1)
                return
        elif self.special_mode == "i_zombie":
            # 进攻方钱花光且场上无怪则防守方胜出（进攻方败北）
            min_cost = min(int(z["atk_cost"]) for z in CFG.PVZ_ZOMBIES)
            if self.attacker_spawned > 0 and self.attacker_coins < min_cost and not self.zombies:
                self.game_over = True
                self.finished = True
                self.running = False
                self.score = self.compute_score()
                self._emit("sfx", kind="lose", vol=0.8)
                self._emit("gameover", score=self.score, wave=0)
                return
        else:
            if self._spawn_q:
                self._spawn_cd = q6(self._spawn_cd - dt)
                if self._spawn_cd <= 0.0:
                    surge_mul = 0.72 if (self.wave % 5 == 0) else 1.0
                    fast_m = 0.82 if (not self.legacy_v2 and "fast_cd" in self._mut_set) else 1.0
                    base_sp = (2.1 - min(10, self.wave) * 0.11) if self.legacy_v2 else (2.45 - min(10, self.wave) * 0.12)
                    min_sp = 0.55 if self.legacy_v2 else 0.90
                    self._spawn_cd = q6(max(min_sp, base_sp * surge_mul * fast_m))
                    spec = self._spawn_q.pop(0)
                    self._spawn_zombie_obj(spec)
            elif not self.zombies:
                if not self.endless and self.wave >= self.max_waves:
                    self.victory = True
                    self.finished = True
                    self.running = False
                    if self.legacy_v2:
                        unused_mowers = sum(1 for m in self.mowers if not m["used"])
                        self.score += int((unused_mowers * 150 + self.sun + 300) * dcfg["mul"])
                    else:
                        self.score = self.compute_score()
                    self._emit("sfx", kind="win", vol=0.85)
                    self._emit("victory", score=self.score, wave=self.wave)
                    return
                # 无尽每清完 5 波弹出 3 选 1 强化卡
                if self.endless and not self.legacy_v2 and self.wave > 0 and self.wave % 5 == 0 and len(self.roguelike_cards) < self.wave // 5:
                    pool = [c["id"] for c in CFG.PVZ_ROGUELIKE_CARDS]
                    picked = self.rng.sample(pool, 3)
                    self.pending_cards = list(picked)
                    self._emit("card_offer", cards=list(picked), wave=self.wave)
                    return
                self._wave_gap = q6(self._wave_gap - dt)
                if self._wave_gap <= 0.0:
                    self._wave_gap = 2.8 if self.diff != "normal" else 3.2
                    self._start_wave()

        # 3) 14 种防线单位行动（按稳定坐标序遍历）
        rate_mul = 1.0 + 0.15 * self.card_count("rate_all")
        dead_plants: list[tuple[int, int]] = []
        for key in sorted(self.plants.keys()):
            pl = self.plants[key]
            pl["recoil"] = max(0.0, q6(pl["recoil"] - dt * 5.0))
            if pl["hp"] <= 0.0:
                dead_plants.append(key)
                continue
            pid = pl["id"]
            pl["cd"] = q6(pl["cd"] - dt * (1.0 if pid in ("sun", "shroom", "mine", "bomb", "chili") else rate_mul))

            if pid in ("sun", "shroom"):
                if pl["cd"] <= 0.0:
                    pl["cd"] = (7.4 if self.legacy_v2 else 6.5) if pid == "sun" else 5.8
                    pl["recoil"] = 1.0
                    base_v = 25 if pid == "sun" else 20
                    val = base_v * (2 if (not self.legacy_v2 and "half_sun_x2_capy" in self._mut_set) else 1)
                    val += 10 * self.card_count("sun_more")
                    self.suns.append({
                        "eid": self._alloc_id(),
                        "x": q6(pl["x"] + self.rng.uniform(-14.0, 14.0)),
                        "y": q6(pl["y"] - 14.0),
                        "target_y": q6(pl["y"] + 10.0),
                        "vy": 38.0, "val": val, "golden": False, "life": 11.0, "fly": False,
                    })
                    self._emit("sfx", kind="pop", vol=0.42)
            elif pid == "mine":
                if not pl["armed"] and pl["cd"] <= 0.0:
                    pl["armed"] = True
                    self._emit("text", x=pl["x"], y=pl["y"] - 14, t="🐭 地雷就绪!", col="#FFD43B", life=0.7)
                if pl["armed"]:
                    trig_r = 34.0 + 18.0 * self.card_count("mine_fast")
                    hit_z = [
                        z for z in self.zombies
                        if z["hp"] > 0.0 and not z.get("flying") and z["lane"] == pl["lane"] and abs(z["x"] - pl["x"]) <= trig_r
                    ]
                    if hit_z:
                        dead_plants.append(key)
                        blast_r = 68.0 + 28.0 * self.card_count("mine_fast")
                        self._emit("ring", x=pl["x"], y=pl["y"], r=10.0, max_r=blast_r, col="#FF922B", life=0.4)
                        self._emit("text", x=pl["x"], y=pl["y"] - 16, t="💥 地鼠爆破!", col="#FFD43B", life=0.9)
                        self._emit("shake", amp=3.0, dur=0.18)
                        for z in self.zombies:
                            if z["hp"] > 0.0 and not z.get("flying") and abs(z["lane"] - pl["lane"]) <= (1 if self.card_count("mine_fast") else 0):
                                if abs(z["x"] - pl["x"]) <= blast_r:
                                    self._damage_zombie(z, 520.0, source_pid="mine", burst=True, crit=True)
                        self._emit("sfx", kind="boom", vol=0.82)
            elif pid == "bomb":
                if pl["cd"] <= 0.0:
                    dead_plants.append(key)
                    dmg_b = (540.0 if self.legacy_v2 else 580.0) * (1.0 + 0.25 * self.card_count("boom_cd"))
                    self._emit("ring", x=pl["x"], y=pl["y"], r=14.0, max_r=118.0, col="#FF6B6B", life=0.45)
                    self._emit("text", x=pl["x"], y=pl["y"] - 14, t="💥 樱桃核爆!", col="#FFD43B", life=1.0)
                    self._emit("shake", amp=4.0, dur=0.25)
                    for z in self.zombies:
                        if z["hp"] > 0.0 and abs(z["lane"] - pl["lane"]) <= 1 and abs(z["x"] - pl["x"]) <= CFG.CELL_W * 1.65:
                            self._damage_zombie(z, dmg_b, source_pid="bomb", burst=True, crit=True)
                    self._emit("sfx", kind="boom", vol=0.9)
            elif pid == "chili":
                if pl["cd"] <= 0.0:
                    dead_plants.append(key)
                    self._trigger_chili(pl)
            elif pid == "magnet":
                if pl["cd"] <= 0.0:
                    if self._trigger_magnet(pl):
                        base_mcd = 5.5 if self.legacy_v2 else 7.5
                        pl["cd"] = q6(base_mcd * (0.65 ** self.card_count("mag_swift")))
                    else:
                        pl["cd"] = 0.4
            elif pid in ("pea", "ice", "shiba", "melon", "tri", "owl"):
                if pl["cd"] > 0.0:
                    continue
                if pid == "tri":
                    lanes_chk = [l for l in (pl["lane"] - 1, pl["lane"], pl["lane"] + 1) if 0 <= l < CFG.LANES]
                    has_z = any(
                        z["lane"] in lanes_chk and z["x"] > pl["x"] - 12 and z["hp"] > 0.0 and not z.get("flying") and not z.get("digging")
                        for z in self.zombies
                    )
                    if has_z:
                        pl["recoil"] = 1.0
                        pl["cd"] = float(CFG.PVZ_BY_ID["tri"]["rate"])
                        tdmg = float(CFG.PVZ_BY_ID["tri"]["dmg"]) * (1.0 + 0.30 * self.card_count("tri_boost"))
                        for ln in lanes_chk:
                            self.bullets.append({
                                "x": q6(pl["x"] + 16), "y": q6(CFG.HUD_H + ln * CFG.CELL_H + CFG.CELL_H * 0.5 - 4),
                                "lane": ln, "dmg": tdmg, "ice": False, "lob": False, "anti_air": False,
                                "col": "#FFA94D", "spd": 330.0, "src": "tri", "crit": False, "hostile": False,
                            })
                        self._emit("sfx", kind="shoot", vol=0.42)
                elif pid == "owl":
                    # 萤火猫头鹰可攻击空中气球与地面目标（优先打气球）
                    has_z = any(
                        z["lane"] == pl["lane"] and z["x"] > pl["x"] - 12 and z["hp"] > 0.0 and not z.get("digging")
                        for z in self.zombies
                    )
                    if has_z:
                        pl["recoil"] = 1.0
                        pl["cd"] = float(CFG.PVZ_BY_ID["owl"]["rate"])
                        odmg = float(CFG.PVZ_BY_ID["owl"]["dmg"]) * (1.0 + 0.35 * self.card_count("owl_pierce"))
                        self.bullets.append({
                            "x": q6(pl["x"] + 14), "y": q6(pl["y"] - 8), "lane": pl["lane"],
                            "dmg": odmg, "ice": False, "lob": False, "anti_air": True,
                            "col": "#63E6BE", "spd": 360.0, "src": "owl", "crit": False, "hostile": False,
                        })
                        self._emit("sfx", kind="shoot", vol=0.40)
                else:
                    has_z = any(
                        z["lane"] == pl["lane"] and z["x"] > pl["x"] - 12 and z["hp"] > 0.0 and not z.get("flying") and not z.get("digging")
                        for z in self.zombies
                    )
                    if has_z:
                        pl["recoil"] = 1.0
                        if pid == "pea":
                            pl["cd"] = 1.25 if self.legacy_v2 else float(CFG.PVZ_BY_ID["pea"]["rate"])
                            self.bullets.append({
                                "x": q6(pl["x"] + 16), "y": q6(pl["y"] - 4), "lane": pl["lane"],
                                "dmg": 26.0 if self.legacy_v2 else float(CFG.PVZ_BY_ID["pea"]["dmg"]),
                                "ice": False, "lob": False, "anti_air": False,
                                "col": "#51CF66", "spd": 320.0, "src": "pea", "crit": False, "hostile": False,
                            })
                        elif pid == "ice":
                            pl["cd"] = 1.35 if self.legacy_v2 else float(CFG.PVZ_BY_ID["ice"]["rate"])
                            idmg = (22.0 if self.legacy_v2 else float(CFG.PVZ_BY_ID["ice"]["dmg"])) + 10.0 * self.card_count("ice_deep")
                            self.bullets.append({
                                "x": q6(pl["x"] + 16), "y": q6(pl["y"] - 4), "lane": pl["lane"],
                                "dmg": idmg, "ice": True, "lob": False, "anti_air": False,
                                "col": "#74C0FC", "spd": 310.0, "src": "ice", "crit": False, "hostile": False,
                            })
                        elif pid == "melon":
                            pl["cd"] = float(CFG.PVZ_BY_ID["melon"]["rate"])
                            self.bullets.append({
                                "x": q6(pl["x"] + 14), "y": q6(pl["y"] - 14), "lane": pl["lane"],
                                "dmg": float(CFG.PVZ_BY_ID["melon"]["dmg"]), "ice": False, "lob": True, "anti_air": False,
                                "col": "#F783AC", "spd": 265.0, "src": "melon", "crit": False, "hostile": False,
                            })
                        else:  # shiba
                            pl["cd"] = 1.20 if self.legacy_v2 else float(CFG.PVZ_BY_ID["shiba"]["rate"])
                            sdmg = 25.0 if self.legacy_v2 else float(CFG.PVZ_BY_ID["shiba"]["dmg"])
                            for dx_o in (12.0, 26.0):
                                is_c = self.card_count("shiba_crit") > 0 and self.rng.random() < min(0.70, 0.25 * self.card_count("shiba_crit"))
                                self.bullets.append({
                                    "x": q6(pl["x"] + dx_o), "y": q6(pl["y"] - 4), "lane": pl["lane"],
                                    "dmg": sdmg * (1.8 if is_c else 1.0), "ice": False, "lob": False, "anti_air": False,
                                    "col": "#FFD43B", "spd": 350.0, "src": "shiba", "crit": is_c, "hostile": False,
                                })
                        self._emit("sfx", kind="freeze" if pid == "ice" else "shoot", vol=0.42)
        for key in dead_plants:
            self.plants.pop(key, None)

        # 4) 子弹飞行与命中（含投掷怪敌方石弹）
        kept_b = []
        for b in self.bullets:
            if b.get("hostile"):
                b["x"] = q6(b["x"] - b["spd"] * dt)
                if b["x"] < CFG.MOWER_W:
                    continue
                col = int((b["x"] - CFG.MOWER_W) // CFG.CELL_W)
                tg_pl = self.plants.get((col, b["lane"]))
                if tg_pl is not None and abs(tg_pl["x"] - b["x"]) <= 20.0:
                    tg_pl["hp"] = q4(tg_pl["hp"] - b["dmg"])
                    self._emit("ring", x=b["x"], y=b["y"], r=4.0, max_r=18.0, col="#ADB5BD", life=0.2)
                    if tg_pl["hp"] <= 0.0:
                        self.plants.pop((col, b["lane"]), None)
                    continue
                kept_b.append(b)
                continue

            b["x"] = q6(b["x"] + b["spd"] * dt)
            if b["x"] > self.W + 20.0:
                continue
            hit = None
            for z in self.zombies:
                if z["lane"] != b["lane"] or z["hp"] <= 0.0 or z.get("digging"):
                    continue
                if z.get("flying") and not b.get("anti_air"):
                    continue
                if abs(z["x"] - b["x"]) <= 18.0:
                    hit = z
                    break
            if hit is not None:
                self._damage_zombie(hit, b["dmg"], source_pid=b["src"], lob=bool(b.get("lob")), ice=bool(b.get("ice")), crit=bool(b.get("crit")))
                if b["src"] == "melon" and self.card_count("melon_aoe") > 0:
                    for oz in self.zombies:
                        if oz is not hit and oz["hp"] > 0.0 and abs(oz["lane"] - hit["lane"]) <= 1 and abs(oz["x"] - hit["x"]) <= 68.0:
                            self._damage_zombie(oz, b["dmg"] * 0.40 * self.card_count("melon_aoe"), source_pid="melon", lob=True)
                self._emit("ring", x=b["x"], y=b["y"], r=4.0, max_r=16.0, col=b["col"], life=0.18)
                continue
            kept_b.append(b)
        self.bullets = kept_b

        # 5) 捣蛋怪前进、技能、啃咬、触发小推车
        new_summons: list[dict[str, Any]] = []
        for z in self.zombies:
            if z["hp"] <= 0.0:
                continue
            if z.get("flash_t", 0.0) > 0.0:
                z["flash_t"] = max(0.0, q6(z["flash_t"] - dt))
            if z["slow_t"] > 0.0:
                z["slow_t"] = max(0.0, q6(z["slow_t"] - dt))

            # 火焰怪清除同格附近寒意
            if z["kind"] == "flame":
                for oz in self.zombies:
                    if oz["lane"] == z["lane"] and abs(oz["x"] - z["x"]) <= 48.0 and oz["slow_t"] > 0.0:
                        oz["slow_t"] = 0.0

            # 魔术召唤怪半血召唤（若仍在场且未召唤）
            if z["kind"] == "magician" and not z.get("summoned") and z["hp"] <= z["max_hp"] * 0.55:
                z["summoned"] = True
                self._emit("text", x=z["x"], y=z["y"] - 22, t="🎩 魔术召唤!", col="#DA77F2", life=1.1)
                self._emit("sfx", kind="combo", vol=0.72)
                for dl in (-1, 1):
                    nl = max(0, min(CFG.LANES - 1, z["lane"] + dl))
                    if nl == z["lane"]:
                        nl = 1 if z["lane"] == 0 else CFG.LANES - 2
                    mhp = max(45.0, float(int(z["max_hp"] * 0.36)))
                    new_summons.append({
                        "eid": self._alloc_id(), "kind": "mini",
                        "hp": mhp, "max_hp": mhp, "shield": 0.0, "max_shield": 0.0,
                        "spd": 26.0 * dcfg["spd_mul"], "pts": 20, "vaulted": True, "jumps_left": 0,
                        "has_metal": False, "flying": False, "immune_slow": False, "digging": False,
                        "reverse_walk": False, "summoned": True, "lane": nl,
                        "x": q6(min(self.W - 20.0, z["x"] + 8.0)),
                        "y": q6(CFG.HUD_H + nl * CFG.CELL_H + CFG.CELL_H * 0.5),
                        "slow_t": 0.0, "eat_cd": 0.0, "throw_cd": 9.0, "vault_t": 0.0, "flash_t": 0.0,
                        "wob": q4(self.rng.uniform(0.0, 6.28)),
                    })

            # 跳跃中
            if z["vault_t"] > 0.0:
                z["vault_t"] = max(0.0, q6(z["vault_t"] - dt))
                z["x"] = q6(z["x"] - 145.0 * dt)
                continue

            # 挖地怪地下潜行到最左列后钻出反向啃咬
            if z.get("digging"):
                z["x"] = q6(z["x"] - z["spd"] * 1.45 * dt)
                if z["x"] <= CFG.MOWER_W + CFG.CELL_W * 0.45:
                    z["digging"] = False
                    z["reverse_walk"] = True
                    z["spd"] = 18.0 * dcfg["spd_mul"]
                    self._emit("text", x=z["x"], y=z["y"] - 20, t="⛏️ 破土反啃!", col="#FF922B", life=1.0)
                continue

            # 投掷怪停在右侧边缘远程投石砸前排
            if z["kind"] == "thrower" and z["x"] <= CFG.MOWER_W + 7.6 * CFG.CELL_W:
                has_target = any(pl["lane"] == z["lane"] for pl in self.plants.values())
                if has_target:
                    z["throw_cd"] = q6(z.get("throw_cd", 3.0) - dt)
                    if z["throw_cd"] <= 0.0:
                        z["throw_cd"] = 3.2
                        self.bullets.append({
                            "x": q6(z["x"] - 14), "y": q6(z["y"] - 12), "lane": z["lane"],
                            "dmg": 42.0, "col": "#868E96", "spd": 240.0, "hostile": True,
                        })
                    continue

            slow_pct = (0.60 if self.card_count("ice_deep") > 0 else 0.45) if z["slow_t"] > 0.0 else 0.0
            eff_spd = z["spd"] * (1.0 - slow_pct)

            # 气球怪无视地面植物直接飞向左端
            if z.get("flying"):
                z["x"] = q6(z["x"] - eff_spd * dt)
            else:
                col = int((z["x"] - CFG.MOWER_W) // CFG.CELL_W)
                blocker = self.plants.get((col, z["lane"]))
                if blocker is not None and blocker["id"] != "mine" and abs(z["x"] - blocker["x"]) <= 28.0:
                    # 撑杆跳 / 袋鼠跳跳怪遇高个长颈鹿会被撞停挡下！
                    if z.get("jumps_left", 0) > 0:
                        if CFG.PVZ_BY_ID[blocker["id"]].get("tall"):
                            z["jumps_left"] = 0
                            z["vaulted"] = True
                            z["spd"] = 20.0 * dcfg["spd_mul"]
                            self._emit("text", x=blocker["x"], y=blocker["y"] - 24, t="🦒 挡住跳跃!", col="#FFD43B", life=0.9)
                        else:
                            z["jumps_left"] -= 1
                            z["vaulted"] = True
                            z["vault_t"] = 0.46
                            if z["kind"] == "vaulter":
                                z["spd"] = 21.0 * dcfg["spd_mul"]
                            self._emit("text", x=z["x"], y=z["y"] - 22, t="🦘 跃过!" if z["kind"] == "kangaroo" else "🤸 撑杆越过!", col="#FFD43B", life=0.8)
                            self._emit("sfx", kind="jump", vol=0.65)
                            continue
                    z["eat_cd"] = q6(z["eat_cd"] - dt)
                    if z["eat_cd"] <= 0.0:
                        z["eat_cd"] = 0.52
                        bite = 60.0 if z["kind"] == "boss" else (42.0 if z["kind"] in ("football", "flame") else 26.0)
                        blocker["hp"] = q4(blocker["hp"] - bite)
                        self._emit("sfx", kind="hurt", vol=0.32)
                        if blocker["hp"] <= 0.0:
                            self.plants.pop((col, z["lane"]), None)
                else:
                    if z.get("reverse_walk"):
                        z["x"] = q6(z["x"] + eff_spd * dt)
                        if z["x"] > self.W - 10.0:
                            z["reverse_walk"] = False
                    else:
                        z["x"] = q6(z["x"] - eff_spd * dt)

            # 到达小窝线 -> 触发小推车或判负（我是捣蛋怪模式下到达最左端即进攻方胜利！）
            if z["x"] <= CFG.MOWER_W + 6.0:
                if self.special_mode == "i_zombie":
                    self.victory = True
                    self.finished = True
                    self.running = False
                    self.score = self.compute_score()
                    self._emit("sfx", kind="win", vol=0.85)
                    self._emit("victory", score=self.score, wave=1)
                    return
                mw = self.mowers[z["lane"]]
                if not mw["used"] and not mw["active"]:
                    mw["active"] = True
                    self.mowers_used += 1
                    self._emit("mower_go", lane=z["lane"])
                    self._emit("text", x=CFG.MOWER_W + 68, y=mw["y"] - 14,
                               t="💥 重炮推车出动!" if "cannon_mowers" in self._mut_set else "🚜 小推车出动!", col="#FFD43B", life=1.1)
                    self._emit("sfx", kind="boom", vol=0.85)
                elif mw["used"]:
                    self.leaks += 1
                    self.game_over = True
                    self.finished = True
                    self.running = False
                    if not self.legacy_v2:
                        self.score = self.compute_score()
                    self._emit("sfx", kind="lose", vol=0.8)
                    self._emit("gameover", score=self.score, wave=max(0, self.wave - 1))
                    return
        if new_summons:
            self.zombies.extend(new_summons)

        # 6) 自动小推车横扫整路
        for mw in self.mowers:
            if not mw["active"]:
                continue
            mw["x"] = q6(mw["x"] + 420.0 * dt)
            for z in self.zombies:
                if z["lane"] == mw["lane"] and z["hp"] > 0.0 and abs(z["x"] - mw["x"]) <= 34.0:
                    z["hp"] = 0.0
            if mw["x"] > self.W + 30.0:
                mw["active"] = False
                mw["used"] = True

        # 7) 清理击杀的捣蛋怪 + 惊险救场判定 + 连杀 + 击杀返阳
        kept_z = []
        for z in self.zombies:
            if z["hp"] <= 0.0:
                self.kills += 1
                self.kill_streak += 1
                self.max_kill_streak = max(self.max_kill_streak, self.kill_streak)
                self._streak_t = 2.4
                if self.kill_streak in (5, 10, 15, 20, 30):
                    self._emit("kill_streak", count=self.kill_streak)
                if z["kind"] == "boss":
                    self._emit("boss_kill", x=z["x"], y=z["y"])
                    self._emit("shake", amp=5.0, dur=0.35)
                # 惊险救场：怪物在距小窝 1 格内被防线击杀（非小推车碾压）
                if not self.legacy_v2 and z["x"] <= CFG.MOWER_W + CFG.CELL_W and not self.mowers[z["lane"]]["active"]:
                    self.close_saves += 1
                    self._emit("text", x=z["x"] + 24, y=z["y"] - 22, t="😱 惊险救场 +80!", col="#FFD43B", life=1.0)
                if self.card_count("gold_kill") > 0 and self.kills % 5 == 0:
                    self.sun += 15 * self.card_count("gold_kill")
                if self.legacy_v2:
                    pts = int(z["pts"] * dcfg["mul"])
                    self.score += pts
                else:
                    self.score = self.compute_score()
                continue
            kept_z.append(z)
        self.zombies = kept_z

        # 8) 阳光飘落与回收
        kept_s = []
        for s in self.suns:
            if s["fly"]:
                dx, dy = 96.0 - s["x"], 18.0 - s["y"]
                d = math.hypot(dx, dy)
                if d < 18.0:
                    continue
                s["x"] = q6(s["x"] + dx / d * 540.0 * dt)
                s["y"] = q6(s["y"] + dy / d * 540.0 * dt)
                kept_s.append(s)
            else:
                s["life"] = q6(s["life"] - dt)
                if s["life"] <= 0.0:
                    continue
                if s["y"] < s["target_y"]:
                    s["y"] = q6(min(s["target_y"], s["y"] + s["vy"] * dt))
                kept_s.append(s)
        self.suns = kept_s

    # ---------------------------------------------------------------- 无尽断局存档 & 状态哈希
    def export_endless_state(self) -> dict[str, Any] | None:
        if not self.endless or not self.running or self.game_over or self.wave < 1:
            return None
        return {
            "v": 3,
            "diff": self.diff, "scene": self.scene, "daily_mode": self.daily_mode,
            "seed": self.seed_str, "deck": list(self.deck), "mutators": list(self.mutators),
            "roguelike_cards": list(self.roguelike_cards), "pending_cards": list(self.pending_cards),
            "wave": max(1, self.wave - (1 if (self._spawn_q or self.zombies) else 0)),
            "sun": int(self.sun), "score": int(self.score), "kills": int(self.kills),
            "close_saves": int(self.close_saves), "free_chili_left": int(self.free_chili_left),
            "mowers_used": [bool(m["used"]) for m in self.mowers],
            "plants": [[pl["col"], pl["lane"], pl["id"], round(pl["hp"], 1)] for pl in self.plants.values()],
        }

    def load_endless_state(self, st: dict[str, Any]) -> bool:
        if not isinstance(st, dict) or not st.get("wave"):
            return False
        self.diff = st.get("diff") if st.get("diff") in CFG.PVZ_DIFF_CFG else "normal"
        self.scene = st.get("scene") if st.get("scene") in CFG.PVZ_SCENE_BY_ID else "day"
        self.daily_mode = bool(st.get("daily_mode", False))
        self.endless = True
        self.mutators = [str(m) for m in (st.get("mutators") or []) if str(m) in CFG.PVZ_MUTATOR_BY_ID]
        self._mut_set = set(self.mutators)
        self.roguelike_cards = [str(c) for c in (st.get("roguelike_cards") or []) if str(c) in CFG.PVZ_CARD_BY_ID]
        self._card_counts = {}
        for cid in self.roguelike_cards:
            self._card_counts[cid] = self._card_counts.get(cid, 0) + 1
        self.pending_cards = [str(c) for c in (st.get("pending_cards") or []) if str(c) in CFG.PVZ_CARD_BY_ID]
        if isinstance(st.get("deck"), list) and st["deck"]:
            self.deck = [str(x) for x in st["deck"] if str(x) in CFG.PVZ_BY_ID][:8]
        self._init_stage()
        self.wave = max(0, int(st.get("wave", 1)))
        self.sun = max(0, int(st.get("sun", 150)))
        self.score = max(0, int(st.get("score", 0)))
        self.kills = max(0, int(st.get("kills", 0)))
        self.close_saves = max(0, int(st.get("close_saves", 0)))
        self.free_chili_left = max(0, int(st.get("free_chili_left", 0)))
        mu = st.get("mowers_used") or []
        for idx, m in enumerate(self.mowers):
            if idx < len(mu):
                m["used"] = bool(mu[idx])
        self.plants.clear()
        for p in st.get("plants") or []:
            if isinstance(p, (list, tuple)) and len(p) >= 3 and str(p[2]) in CFG.PVZ_BY_ID:
                pl = self._place_plant_raw(int(p[0]), int(p[1]), str(p[2]))
                if len(p) >= 4:
                    pl["hp"] = q4(max(1.0, min(pl["max_hp"], float(p[3]))))
        self._next_wave_preview = self._gen_wave_queue(self.wave + 1)
        self._wave_gap = 2.0
        self.running = True
        self.game_over = False
        self.victory = False
        self.finished = False
        return True

    def snapshot_for_hash(self) -> dict[str, Any]:
        return {
            "tick": self.tick, "wave": self.wave, "sun": self.sun, "score": self.score,
            "kills": self.kills, "scene": self.scene, "victory": self.victory, "game_over": self.game_over,
            "cards": list(self.roguelike_cards),
            "plants": [[pl["col"], pl["lane"], pl["id"], round(pl["hp"], 1)]
                       for pl in sorted(self.plants.values(), key=lambda x: (x["lane"], x["col"]))],
            "zombies": [[z["eid"], z["kind"], z["lane"], round(z["hp"], 1), round(z["shield"], 1), round(z["x"], 1)]
                        for z in self.zombies],
        }


def make_pvz_sim(seed_str: str, cfg: dict[str, Any]) -> PvZSim:
    c = cfg if isinstance(cfg, dict) else {}
    return PvZSim(
        seed_str=str(seed_str),
        diff=str(c.get("diff") or "normal"),
        scene=str(c.get("scene") or "day"),
        endless=bool(c.get("endless", False)),
        daily_mode=bool(c.get("daily_mode", False)),
        legacy_v2=bool(c.get("legacy_v2", False)),
        special_mode=str(c.get("special_mode") or ""),
        deck=list(c.get("deck") or ()) or None,
        mutators=list(c.get("mutators") or ()),
        defense_layout=c.get("defense_layout") if isinstance(c.get("defense_layout"), dict) else None,
        mode=str(c.get("mode") or "") or None,
    )


def evaluate_pvz_achievements(
    sim: PvZSim,
    *,
    won: bool = False,
    prev_achievements: set[str] | None = None,
    nm_scenes_cleared: set[str] | None = None,
    challenges_done: int = 0,
    defends_won: int = 0,
) -> tuple[list[str], list[str]]:
    have = set(prev_achievements or ())
    nms = set(nm_scenes_cleared or ())
    is_clear = bool(won or sim.victory)
    if is_clear and sim.diff == "nightmare" and not sim.special_mode:
        nms.add(sim.scene)
    newly: list[str] = []

    def _chk(aid: str, cond: bool) -> None:
        if cond and aid not in have:
            have.add(aid)
            newly.append(aid)

    _chk("pvz_day_clear", is_clear and sim.scene == "day" and not sim.special_mode)
    _chk("pvz_night_clear", is_clear and sim.scene == "night" and not sim.special_mode)
    _chk("pvz_fog_clear", is_clear and sim.scene == "fog" and not sim.special_mode)
    _chk("pvz_nm_all", {"day", "night", "fog"}.issubset(nms))
    _chk("pvz_conveyor", is_clear and sim.special_mode == "conveyor")
    _chk("pvz_vase", is_clear and sim.special_mode == "vase")
    _chk("pvz_close_5", sim.close_saves >= 5)
    _chk("pvz_endless_20", sim.endless and sim.wave >= 20)
    _chk("pvz_challenge_3", challenges_done >= 3)
    _chk("pvz_defend_20", defends_won >= 20)

    accs: list[str] = []
    if is_clear or sim.wave >= 10:
        accs.append("sun_shades")
    if "pvz_fog_clear" in have:
        accs.append("owl_lantern")
    if "pvz_nm_all" in have:
        accs.append("pvz_helmet")
    if "pvz_defend_20" in have:
        accs.append("trouble_crown")
    return newly, accs
