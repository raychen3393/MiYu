"""
「🌱 萌宠小农场」长期内容：每周赛季、办公室合作订单、成就与里程碑。
"""
from __future__ import annotations

import datetime as _dt
import time

from . import farm_config as CFG


def _day_from_ts(ts: float) -> str:
    return _dt.date.fromtimestamp(ts).isoformat()


class SeasonMixin:
    """FarmModel 的一部分（4.4.1 从 farm_model.py 拆出），依赖 FarmModel 里的状态字段和串行锁。"""

    # ---------------------------------------------------------------- 每周赛季、办公室合作订单与 13 项成就
    def active_season_title(self, now: float | None = None) -> str:
        t_now = time.time() if now is None else float(now)
        wk = CFG.iso_week_key(_day_from_ts(t_now))
        if self.season_title and self.season_title_week == wk:
            return self.season_title
        if getattr(self, "mystery_codex_rewarded", False):
            return CFG.MYSTERY_CODEX_TITLE
        return ""

    def season_entry(self, my_pid: str, my_nick: str, *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        return {
            "wk": self.season_week, "pid": str(my_pid)[:64], "nick": str(my_nick)[:20], "lv": self.level,
            "gold": int(self.season.get("gold", 0)),
            "giant": int(self.season.get("giant", 0)),
            "steal": int(self.season.get("steal", 0)),
            "guard": int(self.season.get("guard", 0)),
            "water": int(self.season.get("water", 0)),
            "ts": round(t_now, 1),
        }

    def award_season_top3(self, current_week: str, board_id: str, rank: int, *, now: float | None = None) -> str:
        spec = CFG.SEASON_BOARD_BY_ID.get(board_id)
        if spec is None or rank > 3:
            return ""
        title = spec[3]
        self.season_title = title
        self.season_title_week = current_week
        self.season_top3_earned = True
        if current_week not in self.season_settled_weeks:
            self.season_settled_weeks.append(current_week)
        self.add_log("season", f"🏆 上周赛季「{spec[1]}」第 {rank} 名！获得本周限定称号「{title}」", now=now)
        return title

    def coop_status(self, my_pid: str, *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        self._roll_day_and_week(t_now)
        order = CFG.weekly_coop_order(day)
        totals: dict[str, int] = {it["crop"]: 0 for it in order["items"]}
        peer_totals: list[tuple[str, int]] = []
        for pid, mp in self.coop_contribs.items():
            ps = 0
            for cid in totals:
                v = int(mp.get(cid, 0) or 0)
                totals[cid] += v
                ps += v
            if ps > 0:
                peer_totals.append((pid, ps))
        peer_totals.sort(key=lambda kv: (-kv[1], kv[0]))
        my_rank = next((i + 1 for i, (p, _v) in enumerate(peer_totals) if p == my_pid), 0)

        rows = []
        all_done = True
        for it in order["items"]:
            cid, tgt = it["crop"], it["target"]
            cur = min(tgt, totals.get(cid, 0))
            if cur < tgt:
                all_done = False
            mine = int(self.coop_contribs.get(my_pid, {}).get(cid, 0) or 0)
            rows.append({"crop": cid, "target": tgt, "current": cur, "mine": mine})
        my_total = sum(int(v) for v in self.coop_contribs.get(my_pid, {}).values())
        claimed = order["week"] in self.coop_claimed_weeks
        return {
            **order,
            "rows": rows, "all_done": all_done, "my_total": my_total, "my_rank": my_rank,
            "top_peers": peer_totals[:5], "claimed": claimed,
            "can_claim": bool(all_done and my_total > 0 and not claimed),
            "contributors": len(peer_totals),
        }

    def contribute_coop(self, my_pid: str, crop_id: str, qty: int, *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        st = self.coop_status(my_pid, now=t_now)
        row = next((r for r in st["rows"] if r["crop"] == crop_id), None)
        if row is None:
            return False, "本周合作订单不需要该作物", {}
        need = max(0, row["target"] - row["current"])
        if need <= 0:
            return False, "该项订单需求已满！", {}
        have = self.normal_inv.get(crop_id, 0)
        give = min(have, need, max(0, int(qty)))
        if give <= 0:
            return False, "仓库中没有足够该作物普通果实", {}

        left = have - give
        if left > 0:
            self.normal_inv[crop_id] = left
        else:
            self.normal_inv.pop(crop_id, None)

        mine = self.coop_contribs.setdefault(str(my_pid)[:64], {})
        mine[crop_id] = mine.get(crop_id, 0) + give

        crop = CFG.CROP_BY_ID[crop_id]
        gold = int(round(crop.unit_price * give * CFG.COOP_CONTRIB_BONUS_MULT))
        xp_gain = max(2, int(round(give * 0.6)))
        self.gold += gold
        self.total_gold_earned += gold
        self.season["gold"] += gold
        ups = self._add_xp(xp_gain)
        self.add_log("coop", f"🤝 为本周合作订单提交 {crop.ico}{crop.name} ×{give} (+{gold:,}💰)", now=t_now)
        return True, f"🤝 已提交 {crop.ico}{crop.name} ×{give}，获合作补贴 +{gold:,}💰 (+{xp_gain}XP)", {
            "week": st["week"], "crop": crop_id, "qty": give, "gold": gold, "xp": xp_gain,
            "level_ups": ups, "my_map": dict(mine),
        }

    def merge_coop_contrib(self, peer_id: str, week: str, contrib_map: dict, *, now: float | None = None) -> bool:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if week != self.coop_week or not isinstance(contrib_map, dict):
            return False
        order = CFG.weekly_coop_order(_day_from_ts(t_now))
        allowed = {it["crop"]: it["target"] for it in order["items"]}
        pid = str(peer_id)[:64]
        cur = self.coop_contribs.setdefault(pid, {})
        changed = False
        for cid, q in contrib_map.items():
            if cid not in allowed:
                continue
            val = max(0, min(allowed[cid], int(q or 0)))
            if val > cur.get(cid, 0):
                cur[cid] = val
                changed = True
        return changed

    def claim_coop_reward(self, my_pid: str, *, now: float | None = None) -> tuple[bool, str, dict]:
        t_now = time.time() if now is None else float(now)
        st = self.coop_status(my_pid, now=t_now)
        if not st["all_done"]:
            return False, "本周合作订单还未全部达标，再加把劲！", {}
        if st["my_total"] <= 0:
            return False, "至少提交 1 份果实参与合作，即可领取全员共享大奖！", {}
        if st["claimed"]:
            return False, "本周合作订单大奖已经领过啦！", {}
        self.coop_claimed_weeks.append(st["week"])
        self.stats["orders_done"] += 1
        top3_bonus = CFG.COOP_TOP3_BONUS_GOLD if (1 <= st["my_rank"] <= 3) else 0
        total_g = CFG.COOP_REWARD_GOLD + top3_bonus
        self.gold += total_g
        self.total_gold_earned += total_g
        self.season["gold"] += total_g
        self.stats["pending_tickets"] += CFG.COOP_REWARD_TICKETS
        extra = f"（贡献第 {st['my_rank']} 名额外 +{top3_bonus:,}💰）" if top3_bonus else ""
        self.add_log("coop_done", f"🎉 领取 {st['week']} 办公室合作订单大奖 (+{total_g:,}💰 +2扭蛋券)", now=t_now)
        achs = self.check_achievements(t_now)
        return True, f"🎉 领取合作订单奖励：+{total_g:,}💰{extra}、+{CFG.COOP_REWARD_TICKETS} 扭蛋券、+{CFG.COOP_REWARD_PASS_PTS} 通行证积分！", {
            "gold": total_g, "top3_bonus": top3_bonus, "tickets": CFG.COOP_REWARD_TICKETS,
            "pass_pts": CFG.COOP_REWARD_PASS_PTS, "new_achs": achs,
        }

    def _metric_value(self, key: str) -> int:
        if key == "level":
            return self.level
        if key == "prestige":
            return self.prestige_level
        if key == "codex_done":
            return len(self.codex_completed)
        if key == "decor_cnt":
            return len(self.decor_owned)
        return int(self.stats.get(key, 0) or 0)

    def achievement_progress(self) -> list[dict]:
        out = []
        for aid, ico, name, desc, reward, mkey, target in CFG.FARM_ACHIEVEMENTS:
            val = self._metric_value(mkey)
            out.append({
                "id": aid, "ico": ico, "name": name, "desc": desc,
                "reward": reward, "cur": min(target, val), "target": target,
                "done": aid in self.achievements, "date": self.achievements.get(aid, ""),
            })
        return out

    def check_achievements(self, now: float | None = None) -> list[dict]:
        t_now = time.time() if now is None else float(now)
        day = _day_from_ts(t_now)
        newly: list[dict] = []
        for aid, ico, name, desc, reward, mkey, target in CFG.FARM_ACHIEVEMENTS:
            if aid in self.achievements:
                continue
            if self._metric_value(mkey) >= target:
                self.achievements[aid] = day
                self.gold += reward
                self.total_gold_earned += reward
                self.season["gold"] += reward
                self.add_log("ach", f"🏅 达成农场成就「{ico}{name}」，奖励 +{reward:,}💰", now=t_now)
                newly.append({"id": aid, "ico": ico, "name": name, "reward": reward})
        return newly

    def unlocked_milestones(self) -> list[str]:
        out: list[str] = []
        if self.stats.get("mutations", 0) >= 1:
            out.append("straw_hat")
        base_normal_done = sum(1 for c in CFG.BASE_CROPS if "normal" in self.codex.get(c.id, ()))
        if self.level >= 10 or base_normal_done >= len(CFG.BASE_CROPS):
            out.append("wheat_pin")
        if self.season_top3_earned:
            out.append(CFG.SEASON_TOP3_ACC_ID)
        return out
