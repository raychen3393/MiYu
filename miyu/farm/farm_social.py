"""
「🌱 萌宠小农场」联机部分：访客待回执请求表、公开快照、个人展览馆、偷菜 / 帮浇的主人端裁决与访客端回执。
  · 主人的电脑当裁判；所有回执必须对得上自己发出过的请求（60 秒内、每条只用一次）
"""
from __future__ import annotations

import time
import uuid

from . import farm_config as CFG


class SocialMixin:
    """FarmModel 的一部分（4.4.1 从 farm_model.py 拆出），依赖 FarmModel 里的状态字段和串行锁。"""

    # ---------------------------------------------------------------- 访客端待回执请求表
    def _purge_pending(self, kind: str, now: float) -> None:
        cutoff = now - CFG.PENDING_REQ_TIMEOUT_S
        tbl = self._pending_reqs[kind]
        for key in list(tbl):
            alive = [ts for ts in tbl[key] if ts >= cutoff]
            if alive:
                tbl[key] = alive
            else:
                del tbl[key]

    def pending_count(self, kind: str, *, now: float | None = None) -> int:
        """还在等主人回执的请求数（超时的不算）。"""
        t_now = time.time() if now is None else float(now)
        with self._pending_lock:
            self._purge_pending(kind, t_now)
            return sum(len(v) for v in self._pending_reqs[kind].values())

    def reserve_request(self, kind: str, host_id: str, plot_idx: int,
                        *, now: float | None = None) -> tuple[bool, str]:
        """发出偷菜 / 帮浇请求前先登记。偷菜在登记时就占用每日总次数名额，连点也不会超过上限。"""
        t_now = time.time() if now is None else float(now)
        if kind == "steal":
            ok, msg = self.can_attempt_steal(now=t_now)
            if not ok:
                return False, msg
        key = (str(host_id)[:64], int(plot_idx))
        with self._pending_lock:
            self._purge_pending(kind, t_now)
            if kind == "steal":
                outstanding = sum(len(v) for v in self._pending_reqs[kind].values())
                if outstanding >= CFG.PENDING_MAX_OUTSTANDING:
                    return False, "手太快啦，等主人回应几个再继续顺菜吧"
            self._pending_reqs[kind].setdefault(key, []).append(t_now)
        return True, "ok"

    def release_request(self, kind: str, host_id: str, plot_idx: int) -> None:
        """请求没能发出去时退回登记（和名额）。"""
        key = (str(host_id)[:64], int(plot_idx))
        with self._pending_lock:
            lst = self._pending_reqs[kind].get(key)
            if lst:
                lst.pop()
                if not lst:
                    del self._pending_reqs[kind][key]

    def _consume_pending(self, kind: str, host_id: str, resp: dict, now: float) -> bool:
        """回执必须对上一条自己发出过、还没超时的请求，否则一律忽略。"""
        hid = str(host_id)[:64]
        plot = resp.get("plot")
        with self._pending_lock:
            self._purge_pending(kind, now)
            tbl = self._pending_reqs[kind]
            key: tuple[str, int] | None = None
            if isinstance(plot, int) and not isinstance(plot, bool):
                if (hid, plot) in tbl:
                    key = (hid, plot)
            elif plot is None:
                # 兼容不带地块号的旧回执：取这位主人最早的一条待回执请求
                cands = [k for k in tbl if k[0] == hid]
                if cands:
                    key = min(cands, key=lambda k: tbl[k][0])
            if key is None:
                return False
            tbl[key].pop(0)
            if not tbl[key]:
                del tbl[key]
            return True

    def remaining_daily_steal_total(self, *, now: float | None = None) -> int:
        """偷菜者本机今日剩余偷菜总次数（每日 0 点重置，上限 40 次；已发出未回执的请求也占名额）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if CFG.MAX_STEAL_DAILY_TOTAL <= 0:      # 4.4 起不限次数
            return CFG.STEAL_UNLIMITED_REMAINING
        used = self.daily_steal_total + self.pending_count("steal", now=t_now)
        return max(0, CFG.MAX_STEAL_DAILY_TOTAL - used)

    def can_attempt_steal(self, *, now: float | None = None) -> tuple[bool, str]:
        """偷菜前本机检查：欠款时不能偷；再检查每日总次数上限。"""
        if self.gold < 0:
            return False, f"先还清欠款再去偷菜吧（当前欠款 {-self.gold:,}💰）"
        rem = self.remaining_daily_steal_total(now=now)
        if rem <= 0:
            return False, f"今日已偷满 {CFG.MAX_STEAL_DAILY_TOTAL} 次啦，明天再来顺菜吧！"
        if CFG.MAX_STEAL_DAILY_TOTAL <= 0:
            return True, "偷菜不限次数"
        return True, f"今日还可偷 {rem} 次"

    def stealable_count(self, viewer_id: str = "", *, now: float | None = None) -> int:
        t_now = time.time() if now is None else float(now)
        cnt = 0
        for i in self.unlocked_plot_indices():
            pl = self.plots[i]
            if pl.empty or not pl.is_mature(t_now) or pl.outcome == "dead":
                continue
            if pl.protect_remaining(t_now) > 0.0:
                continue
            if pl.stolen_qty >= CFG.MAX_STOLEN_PER_PLOT:
                continue
            if viewer_id and pl.stolen_by.count(viewer_id) >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF:
                continue
            cnt += 1
        return cnt

    def waterable_count(self, viewer_id: str = "", *, now: float | None = None) -> int:
        """当前有多少块成长中且还能被 viewer_id 帮浇水的地块。"""
        t_now = time.time() if now is None else float(now)
        cnt = 0
        for i in self.unlocked_plot_indices():
            pl = self.plots[i]
            if pl.empty or pl.is_mature(t_now):
                continue
            if len(pl.watered_by) >= CFG.MAX_FRIEND_WATER_PER_PLOT:
                continue
            if viewer_id and viewer_id in pl.watered_by:
                continue
            cnt += 1
        return cnt

    def public_snapshot(self, viewer_id: str, host_nick: str, pet_info: dict | None = None,
                        *, now: float | None = None, max_plots: int | None = None,
                        legacy_peer: bool = False) -> dict:
        t_now = time.time() if now is None else float(now)
        cap = CFG.MAX_PLOTS if max_plots is None else max(9, min(CFG.MAX_PLOTS, int(max_plots)))
        ul_indices = [i for i in self.unlocked_plot_indices() if i < cap]
        unlocked = min(CFG.plots_for_level(self.level), cap) if legacy_peer else len(ul_indices)
        plots_pub: list[dict] = []
        stealable = 0
        waterable = 0
        with self._op_lock:
            for i in ul_indices:
                pl = self.plots[i]
                if pl.empty:
                    plots_pub.append({"i": i, "s": pl.soil, "st": "empty"})
                    continue
                mature = pl.is_mature(t_now)
                st = pl.stage(t_now)
                prot_rem = pl.protect_remaining(t_now) if mature else 0.0
                left = max(0, CFG.MAX_STOLEN_PER_PLOT - pl.stolen_qty)
                mine_cnt = pl.stolen_by.count(viewer_id) if viewer_id else 0
                mine_stole = bool(viewer_id and mine_cnt >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF)
                # 4.5.1 / 4.5.4：请求里没有 maxp 的旧版好友，神秘地块/神秘专属作物一律 can=False
                if (pl.is_mystery or pl.crop_id in CFG.MYSTERY_CROP_IDS) and legacy_peer:
                    can_steal = False
                else:
                    can_steal = bool(mature and pl.outcome != "dead" and prot_rem <= 0.0 and left > 0 and not mine_stole)
                mine_watered = bool(viewer_id and viewer_id in pl.watered_by)
                water_left = max(0, CFG.MAX_FRIEND_WATER_PER_PLOT - len(pl.watered_by))
                can_water = bool((not mature) and water_left > 0 and not mine_watered)
                if can_steal:
                    stealable += 1
                if can_water:
                    waterable += 1
                # 4.5.4：神秘种子成熟前不泄露真实作物编号，统一发送占位编号 "mystery"（旧版好友安全跳过）
                pub_crop = "mystery" if (pl.is_mystery and not mature) else pl.crop_id
                row = {
                    "i": i, "s": pl.soil, "c": pub_crop, "st": st,
                    "rem": round(pl.remaining_secs(t_now), 1),
                    "prog": round(pl.progress(t_now), 3),
                    "wb_n": len(pl.watered_by),
                    "w_mine": mine_watered,
                    "can_w": can_water,
                    "ft": pl.fertilized,
                }
                if pl.is_mystery and not legacy_peer:
                    row["ms"] = True
                if mature:
                    row["vo"] = pl.outcome
                    if pl.outcome == "mutation":
                        row["vm"] = pl.mutation
                        if pl.mutation2:
                            row["vm2"] = pl.mutation2
                        if pl.giant_body:
                            row["vg"] = True
                    row["prot"] = round(prot_rem, 1)
                    row["left"] = left
                    row["sq"] = pl.stolen_qty
                    row["max_sq"] = CFG.MAX_STOLEN_PER_PLOT
                    row["my_sq"] = mine_cnt
                    row["mine"] = mine_stole
                    row["can"] = can_steal
                plots_pub.append(row)
        pinfo = pet_info or {}
        snap = {
            "pv": CFG.P2P_PROTOCOL_VERSION,
            "nick": str(host_nick)[:20],
            "level": self.level,
            "unlocked": unlocked,
            "decor_eq": dict(self.decor_equipped),
            "decor_active": sorted(self.decor_active),
            "prestige": self.prestige_level,
            "title": self.active_season_title(t_now),
            "pet": {
                "species": str(pinfo.get("species") or "cat")[:16],
                "name": str(pinfo.get("name") or "萌宠")[:10],
                "level": max(1, min(100, int(pinfo.get("level", 1) or 1))),
                "wear": [str(x)[:20] for x in (pinfo.get("wear") or []) if isinstance(x, str)][:8],
            },
            "stealable": stealable,
            "waterable": waterable,
            "rl": {
                "steal": CFG.RATE_LIMIT_MAX_STEAL,
                "water": CFG.RATE_LIMIT_MAX_WATER,
                "win": CFG.RATE_LIMIT_WINDOW_S,
            },
            "rl_water": CFG.RATE_LIMIT_MAX_WATER,
            "ts": round(t_now, 2),
            "plots": plots_pub,
            "gal": [self._exhibit_pub(e) for e in self.gallery[:CFG.GALLERY_SLOTS]],
            "showcase": [self._exhibit_pub(e) for e in self.showcase_exhibits()[:CFG.FARM_SHOWCASE_SLOTS]],
            "showcase_gold": self.has_golden_showcase(),
        }
        if not legacy_peer:
            snap["expanded"] = self.is_island_expanded()
            active_pos = {
                k: list(v) for k, v in self.decor_pos.items()
                if k in self.decor_active and k in CFG.MOVABLE_DECOR_IDS
            }
            if active_pos:
                snap["decor_pos"] = active_pos
            snap["unlocked_ids"] = ul_indices
        return snap

    # ---------------------------------------------------------------- 4.4 / 4.5.4 个人展览馆 & 农场展台
    def _clean_exhibit(self, it, now: float) -> dict | None:
        if not isinstance(it, dict) or it.get("crop") not in CFG.CROP_BY_ID:
            return None
        traits = CFG.clean_traits(it.get("traits"))
        size = "giant" if it.get("size") == "giant" else "normal"
        ex = {
            "uid": str(it.get("uid") or uuid.uuid4().hex[:10])[:20],
            "crop": it["crop"], "size": size, "traits": traits,
            "src": "special" if it.get("src") == "special" else "normal",
            "ts": float(it.get("ts", now) or now),
        }
        if ex["src"] == "special":
            ex["base_value"] = max(1, int(it.get("base_value", 1) or 1))
        if it.get("mystery"):
            ex["mystery"] = True
        return ex

    @staticmethod
    def _exhibit_pub(e: dict) -> dict:
        out = {"c": e["crop"], "z": "g" if e.get("size") == "giant" else "n", "t": list(e.get("traits") or [])[:2]}
        if e.get("mystery"):
            out["ms"] = True
        return out

    def gallery_full(self) -> bool:
        return len(self.gallery) >= CFG.GALLERY_SLOTS

    def add_exhibit_normal(self, crop_id: str, *, now: float | None = None) -> tuple[bool, str]:
        """把 1 份普通收成（含 ~ms 神秘普通果实）摆进展览馆（从仓库拿出 1 份）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if self.gallery_full():
                return False, f"展览馆已经摆满 {CFG.GALLERY_SLOTS} 个展位啦，先撤下一件吧"
            if not CFG.is_valid_normal_inv_key(crop_id) or self.normal_inv.get(crop_id, 0) <= 0:
                return False, "仓库里没有这种收成"
            is_ms = CFG.is_mystery_inv_key(crop_id)
            base_cid = CFG.base_crop_id(crop_id)
            self.normal_inv[crop_id] -= 1
            if self.normal_inv[crop_id] <= 0:
                del self.normal_inv[crop_id]
            ex_item = {"uid": uuid.uuid4().hex[:10], "crop": base_cid, "size": "normal", "traits": [],
                       "src": "normal", "ts": t_now}
            if is_ms:
                ex_item["mystery"] = True
            self.gallery.append(ex_item)
        crop = CFG.CROP_BY_ID[base_cid]
        ms_s = "🎁 " if is_ms else ""
        ms_suf = "（神秘）" if is_ms else ""
        return True, f"🏛️ {ms_s}{crop.ico}{crop.name}{ms_suf} 已摆进展览馆"

    def add_exhibit_special(self, uid: str, *, now: float | None = None) -> tuple[bool, str]:
        """把一件巨型 / 变异收成摆进展览馆（从仓库拿出这一件）。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            if self.gallery_full():
                return False, f"展览馆已经摆满 {CFG.GALLERY_SLOTS} 个展位啦，先撤下一件吧"
            idx = next((i for i, it in enumerate(self.special_inv) if it.get("uid") == uid), -1)
            if idx < 0:
                return False, "仓库里找不到这件收成"
            it = self.special_inv.pop(idx)
            giant, traits = CFG.item_variant(it)
            ex_item = {"uid": it["uid"], "crop": it["crop"], "size": "giant" if giant else "normal",
                       "traits": traits, "src": "special", "base_value": int(it.get("base_value", 1)),
                       "ts": t_now}
            if it.get("mystery"):
                ex_item["mystery"] = True
            self.gallery.append(ex_item)
        crop = CFG.CROP_BY_ID[it["crop"]]
        return True, f"🏛️ 【{CFG.variant_name(giant, traits)}】{crop.ico}{crop.name} 已摆进展览馆"

    def remove_exhibit(self, uid: str, *, now: float | None = None) -> tuple[bool, str]:
        """撤展：展品原样放回仓库（不会丢失，也不会变多）；若正摆在农场展台上则一并自动撤下。"""
        t_now = time.time() if now is None else float(now)
        with self._op_lock:
            idx = next((i for i, e in enumerate(self.gallery) if e.get("uid") == uid), -1)
            if idx < 0:
                return False, "没有这件展品"
            e = self.gallery.pop(idx)
            if uid in self.farm_showcase:
                self.farm_showcase.remove(uid)
            crop = CFG.CROP_BY_ID[e["crop"]]
            if e.get("src") == "special":
                traits = list(e.get("traits") or [])
                sp = {
                    "uid": e["uid"], "crop": e["crop"], "form": traits[0] if traits else "giant",
                    "size": e.get("size", "giant"), "traits": traits,
                    "base_value": max(1, int(e.get("base_value", 1) or 1)), "ts": t_now,
                }
                if e.get("mystery"):
                    sp["mystery"] = True
                self.special_inv.append(sp)
            else:
                inv_key = CFG.mystery_inv_key(e["crop"]) if e.get("mystery") else e["crop"]
                self.normal_inv[inv_key] = self.normal_inv.get(inv_key, 0) + 1
        return True, f"已把 {crop.ico}{crop.name} 放回仓库"

    def is_on_showcase(self, uid: str) -> bool:
        return uid in self.farm_showcase

    def showcase_exhibits(self) -> list[dict]:
        """按顺序解析当前摆在农场展台上的展品列表（最多 3 件）。"""
        by_uid = {e["uid"]: e for e in self.gallery}
        out: list[dict] = []
        for u in self.farm_showcase:
            e = by_uid.get(u)
            if e is not None:
                out.append(e)
                if len(out) >= CFG.FARM_SHOWCASE_SLOTS:
                    break
        return out

    def add_to_showcase(self, uid: str) -> tuple[bool, str]:
        """将展览馆中已展出的一件展品摆到农场展台（免费、不另占库存，最多 3 个）。"""
        with self._op_lock:
            ex = next((e for e in self.gallery if e.get("uid") == uid), None)
            if ex is None:
                return False, "只能从展览馆已展出的展品里挑选"
            if uid in self.farm_showcase:
                return False, "这件展品已经摆在农场展台上了"
            if len(self.farm_showcase) >= CFG.FARM_SHOWCASE_SLOTS:
                return False, f"农场展台最多摆 {CFG.FARM_SHOWCASE_SLOTS} 个，请先撤下一个"
            self.farm_showcase.append(uid)
        cr = CFG.CROP_BY_ID[ex["crop"]]
        return True, f"📍 已将 {cr.ico}{cr.name} 摆到农场展台！"

    def remove_from_showcase(self, uid: str) -> tuple[bool, str]:
        """将一件展品从农场展台撤下（展品仍留在展览馆中）。"""
        with self._op_lock:
            if uid not in self.farm_showcase:
                return False, "这件展品不在农场展台上"
            self.farm_showcase.remove(uid)
        return True, "已从农场展台撤下"

    def handle_steal_request(self, thief_id: str, thief_nick: str, plot_idx: int,
                             *, guard_pet: dict | None = None, now: float | None = None) -> dict:
        """农场主本机权威：串行、原子地裁决一次偷菜/采露珠请求（按节点 ID 记录，改昵称不能重复偷）。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        tid = str(thief_id)[:64]
        tnick = str(thief_nick or "好友")[:20]
        pinfo = guard_pet or {}
        guard_lv = max(1, min(100, int(pinfo.get("level", 1) or 1)))
        guard_sp = str(pinfo.get("species") or "cat")[:16]
        guard_name = str(pinfo.get("name") or "守护宠")[:10]

        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "invalid_plot", "plot": plot_idx,
                        "msg": "这块地还没有开垦哦"}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "empty", "plot": plot_idx,
                        "msg": "来晚一步，主人已经收获啦！"}
            if not pl.is_mature(t_now):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "not_mature", "plot": plot_idx,
                        "msg": "作物还没熟，可以先帮好友浇浇水哦"}
            if pl.outcome == "dead":
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "dead", "plot": plot_idx,
                        "msg": "这株作物已经枯死了"}
            prot_left = pl.protect_remaining(t_now)
            if prot_left > 0:
                mm, ss = int(prot_left // 60), int(prot_left % 60)
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "protected", "plot": plot_idx,
                        "prot_left": round(prot_left, 1), "msg": f"🛡️ 保护期内（剩余 {mm}分{ss:02d}秒）"}
            if pl.stolen_qty >= CFG.MAX_STOLEN_PER_PLOT:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "plot_limit", "plot": plot_idx,
                        "msg": "🚫 已被偷光（主人保留 50% 保底）"}
            if pl.stolen_by.count(tid) >= CFG.MAX_STEAL_PER_PLOT_PER_THIEF:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "already_stolen", "plot": plot_idx,
                        "msg": f"这块地你已经顺手牵羊满 {CFG.MAX_STEAL_PER_PLOT_PER_THIEF} 次啦"}
            if CFG.MAX_STEAL_PER_HOST_DAILY > 0 and self.daily_thief_counts.get(tid, 0) >= CFG.MAX_STEAL_PER_HOST_DAILY:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "daily_limit", "plot": plot_idx,
                        "msg": f"今天来这位主人家已经偷满 {CFG.MAX_STEAL_PER_HOST_DAILY} 次啦，明天再来！"}

            crop_id = pl.crop_id
            crop = CFG.CROP_BY_ID[crop_id]
            is_ms = pl.is_mystery
            # 4.5.4：成熟神秘地块揭晓后被偷，按原作物正常价格与罚款结算（和偷正常作物一致）
            unit_val = crop.unit_price
            if self._next_rand() < CFG.guard_catch_prob(guard_lv):
                fine = CFG.guard_fine_amount(crop_id)
                self.daily_thief_counts[tid] = self.daily_thief_counts.get(tid, 0) + 1
                self.stats["caught_thieves"] += 1
                self.season["guard"] += 1
                self.gold += fine
                self.total_gold_earned += fine
                self.season["gold"] += fine
                self.add_log("caught_thief",
                             f"🐾 {guard_name} 抓住了来偷 {crop.ico}{crop.name} 的 {tnick}，赔偿 +{fine}💰",
                             peer_id=tid, nick=tnick, now=t_now)
                self.check_achievements(t_now)
                return {
                    "pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "caught": True, "code": "caught",
                    "plot": plot_idx, "crop": crop_id, "fine": fine,
                    "guard_sp": guard_sp, "guard_name": guard_name, "guard_lv": guard_lv,
                    "msg": f"🐾 糟糕！被主人的守护宠「{guard_name}」(Lv.{guard_lv}) 抓了个现行，赔了 {fine} 金币！",
                }

            pl.stolen_qty += 1
            pl.stolen_by.append(tid)
            self.daily_thief_counts[tid] = self.daily_thief_counts.get(tid, 0) + 1
            self.stats["stolen_from_me"] += 1
            is_giant = pl.outcome in ("giant", "mutation")
            steal_kind = "dew" if is_giant else "crop"
            val = unit_val
            if is_giant:
                log_txt = f"💧 {tnick} 从你的巨型 {crop.ico}{crop.name} 采走了 1 滴巨型露珠"
                ok_msg = f"💧 采集了 1 滴 {crop.ico}{crop.name}「巨型露珠」（价值 {val} 💰）！"
            elif is_ms:
                log_txt = f"🎁 {tnick} 从你的神秘地块顺走了 1 份 {crop.ico}{crop.name}"
                ok_msg = f"🕵️ 成功顺走 1 份 {crop.ico}{crop.name}！"
            else:
                log_txt = f"🥕 {tnick} 从你的农场偷走了 1 份 {crop.ico}{crop.name}"
                ok_msg = f"🕵️ 成功顺走 1 份 {crop.ico}{crop.name}！"
            self.add_log("stolen_dew" if is_giant else "stolen_crop", log_txt, peer_id=tid, nick=tnick, now=t_now)
            resp = {
                "pv": CFG.P2P_PROTOCOL_VERSION, "ok": True, "caught": False, "code": "ok",
                "plot": plot_idx, "crop": crop_id, "kind": steal_kind, "qty": 1, "value": val,
                "left": max(0, CFG.MAX_STOLEN_PER_PLOT - pl.stolen_qty),
                "msg": ok_msg,
            }
            if is_ms:
                resp["mystery"] = True
            return resp

    def handle_water_request(self, helper_id: str, helper_nick: str, plot_idx: int,
                             *, now: float | None = None) -> dict:
        """农场主本机权威：串行、原子地裁决好友帮浇请求（每茬最多 2 次，同节点 ID 限 1 次，剩余时间 -5%）。"""
        t_now = time.time() if now is None else float(now)
        hid = str(helper_id)[:64]
        hnick = str(helper_nick or "好友")[:20]

        with self._op_lock:
            if not self.is_plot_unlocked(plot_idx):
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "invalid_plot", "plot": plot_idx,
                        "msg": "这块地还没有开垦哦"}
            pl = self.plots[plot_idx]
            if pl.empty or not pl.crop_id:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "empty", "plot": plot_idx,
                        "msg": "地块已收获或为空，不需要浇水啦"}
            if pl.is_mature(t_now):
                if pl.outcome == "dead":
                    return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "dead", "plot": plot_idx,
                            "msg": "作物已经枯死，不需要浇水啦"}
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "mature", "plot": plot_idx,
                        "msg": "作物已经成熟，不需要浇水啦"}
            if hid in pl.watered_by:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "already_watered", "plot": plot_idx,
                        "msg": "这块地你已经帮浇过 1 次啦"}
            if len(pl.watered_by) >= CFG.MAX_FRIEND_WATER_PER_PLOT:
                return {"pv": CFG.P2P_PROTOCOL_VERSION, "ok": False, "code": "water_limit", "plot": plot_idx,
                        "msg": "这块地已被好友浇满 2 次啦"}

            crop = CFG.CROP_BY_ID[pl.crop_id]
            saved = pl.apply_remaining_reduction(CFG.WATER_FRIEND_BONUS, t_now)
            pl.watered_by.append(hid)
            self.stats["watered_by_friends"] += 1
            # 4.5.4：未成熟神秘植株被帮浇时绝不泄露真实作物编号和名字
            if pl.is_mystery:
                pub_cid = "mystery"
                disp = "🎁 神秘植株"
            else:
                pub_cid = pl.crop_id
                disp = f"{crop.ico}{crop.name}"
            self.add_log("friend_watered", f"💧 {hnick} 帮你的 {disp} 浇了水（加速 {int(round(saved))}秒）",
                         peer_id=hid, nick=hnick, now=t_now)
            return {
                "pv": CFG.P2P_PROTOCOL_VERSION, "ok": True, "code": "ok",
                "plot": plot_idx, "crop": pub_cid, "saved_s": round(saved, 1),
                "rem_s": round(pl.remaining_secs(t_now), 1),
                "msg": f"💧 帮主人给 {disp} 浇了水（缩短 {int(round(saved))} 秒）！",
            }

    def apply_steal_response(self, host_id: str, host_nick: str, resp: dict,
                             *, now: float | None = None) -> dict:
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        hid = str(host_id)[:64]
        hnick = str(host_nick or "好友")[:20]

        if not isinstance(resp, dict) or not self._consume_pending("steal", hid, resp, t_now):
            return {"ok": False, "caught": False, "ignored": True,
                    "msg": "收到一条对不上请求的偷菜回执，已忽略"}

        if resp.get("caught"):
            self.daily_steal_total += 1
            # 罚款按本机标准封顶，不信任对方填的金额
            fine_cap = CFG.guard_fine_amount(str(resp.get("crop") or ""))
            try:
                fine_raw = int(resp.get("fine", 0) or 0)
            except (TypeError, ValueError):
                fine_raw = 0
            fine = max(0, min(fine_raw, fine_cap))
            # 4.5.6：罚款按全额扣，金币不够就变成欠款（最低 -MAX_DEBT）；欠款期间不能再偷菜
            paid = min(fine, max(0, self.gold + CFG.MAX_DEBT))
            self.gold -= paid
            self.total_gold_spent += paid
            gname = str(resp.get("guard_name") or "守护宠")[:10]
            debt_txt = f"（欠款 {-self.gold:,}💰）" if self.gold < 0 else ""
            self.add_log("caught_by_host", f"🐾 去 {hnick} 家偷菜被「{gname}」抓住，赔付 {paid}💰{debt_txt}",
                         peer_id=hid, nick=hnick, now=t_now)
            return {"ok": False, "caught": True, "paid": paid, "msg": str(resp.get("msg") or "被看门宠抓住了！")}

        if not resp.get("ok"):
            return {"ok": False, "caught": False, "msg": str(resp.get("msg") or "没偷成")}

        cid = resp.get("crop")
        if cid not in CFG.CROP_BY_ID:
            return {"ok": False, "caught": False, "msg": "未知作物响应"}
        crop = CFG.CROP_BY_ID[cid]
        kind = "dew" if resp.get("kind") == "dew" else "crop"
        qty = 1  # 主人端每次只给 1 份，不信任对方填的数量
        self.daily_steal_total += 1
        self.stats["steal_ok"] += 1
        self.season["steal"] += 1

        raw_xp = CFG.DEW_XP_REWARD if kind == "dew" else CFG.STEAL_XP_REWARD
        xp_gain = min(raw_xp, max(0, CFG.STEAL_XP_DAILY_CAP - self.daily_steal_xp))
        self.daily_steal_xp += xp_gain
        ups = self._add_xp(xp_gain)

        is_mystery = bool(resp.get("mystery"))
        if kind == "dew":
            try:
                val_raw = int(resp.get("value", crop.unit_price) or crop.unit_price)
            except (TypeError, ValueError):
                val_raw = crop.unit_price
            val = max(1, min(val_raw, crop.unit_price))  # 露珠按本机该作物原价封顶直接入账金币
            self.gold += val
            self.total_gold_earned += val
            self.season["gold"] += val
            self.add_log("i_stole", f"💧 在 {hnick} 家采了 {crop.ico}{crop.name} 巨型露珠 (+{val}💰 +{xp_gain}XP)",
                         peer_id=hid, nick=hnick, now=t_now)
        else:
            # 4.5.4：成熟神秘地块被偷后与偷正常作物一致，得到揭晓后的作物并按原作物正常价格入账
            val = crop.unit_price
            self.normal_inv[cid] = self.normal_inv.get(cid, 0) + qty
            self.add_log("i_stole", f"🕵️ 在 {hnick} 家顺走 {crop.ico}{crop.name} ×{qty} (+{xp_gain}XP)",
                         peer_id=hid, nick=hnick, now=t_now)
        achs = self.check_achievements(t_now)
        return {"ok": True, "caught": False, "kind": kind, "crop": cid, "qty": qty, "value": val,
                "mystery": is_mystery, "xp": xp_gain, "level_ups": ups, "new_achs": achs,
                "msg": str(resp.get("msg") or "偷菜成功！")}

    def apply_water_response(self, host_id: str, host_nick: str, resp: dict,
                             *, now: float | None = None) -> dict:
        """帮浇者收到主人端确认回执后按作物经验 × 10%（至少 1，无每日上限）发放农场经验并记入热心园丁榜。"""
        t_now = time.time() if now is None else float(now)
        self._roll_day_and_week(t_now)
        if not isinstance(resp, dict) or not self._consume_pending("water", str(host_id)[:64], resp, t_now):
            return {"ok": False, "ignored": True, "msg": "收到一条对不上请求的帮浇回执，已忽略"}
        if not resp.get("ok"):
            return {"ok": False, "msg": str(resp.get("msg") or "未能帮浇")}
        hid = str(host_id)[:64]
        hnick = str(host_nick or "好友")[:20]
        self.stats["water_help_ok"] += 1
        self.season["water"] += 1
        cid_raw = resp.get("crop")
        xp_gain = CFG.friend_water_xp(cid_raw)
        self.daily_water_xp += xp_gain
        ups = self._add_xp(xp_gain)
        if cid_raw == "mystery":
            cname = "🎁 神秘植株"
        else:
            cr = CFG.CROP_BY_ID.get(cid_raw or "")
            cname = f"{cr.ico}{cr.name}" if cr else "作物"
        self.add_log("i_watered", f"💧 帮 {hnick} 给 {cname} 浇了水 (+{xp_gain}XP)", peer_id=hid, nick=hnick, now=t_now)
        achs = self.check_achievements(t_now)
        return {"ok": True, "xp": xp_gain, "level_ups": ups, "new_achs": achs,
                "msg": f"{resp.get('msg', '💧 帮浇成功！')}（+{xp_gain} XP）"}
