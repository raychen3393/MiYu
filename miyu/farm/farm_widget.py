"""
「🌱 萌宠小农场」主窗口：按钮、好友抽屉、种植 / 收获 / 偷菜交互（3D 画布与不可用提示面板见 farm_canvas3d.py）。
  · 5 种视觉辨识度极高的土地质感 + 21 件农田可见装饰实景绘制
  · 4 阶段生长（种子→发芽→长大→成熟）+ 枯死灰垂 + 巨型光环 + 多重稀有变异
  · 第二期局域网社交：拜访好友农场、保护盾、偷菜/采露珠、萌宠看家追贼搞笑动画、好友农场抽屉红点
  · 第三期长期内容：农场商店（宠物装扮/染色/道具/装饰/星辉礼盒）、每周赛季 5 榜、办公室合作订单、13 项成就
  · 功耗优化：空闲低帧率 / 隐藏或老板键 boss_pause() 立即停表（CPU ≈ 0%）
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..arcade import install_arcade_window_tools, make_game_mute_btn
from ..dialogs import Dialog, ask
from ..fun import SPECIES, PetGrowth
from ..sound import play_game_sfx
from ..ui import button, label
from . import farm_config as CFG
from .farm_canvas3d import FarmStage3D, _FarmUnavailable, farm3d_available
from .farm_dialogs import (
    AchievementsDialog, ActivityLogDialog, CodexDialog, CoopOrderDialog, ExhibitDetailDialog,
    FarmSettingsDialog, FarmShopDialog, GalleryDialog, MythicRevealDialog, SeasonDialog, WarehouseDialog,
)
from .farm_model import FarmModel
from .farm_p2p import FarmP2PService
from .farm_scene3d import fmt_secs


_fmt_secs = fmt_secs   # 与 3D 画布共用同一份格式化


def _make_canvas(model, win, parent):
    """启用 3D 卡通画布；本机暂不可用时返回 _FarmUnavailable 提示面板（带重试 3D 与复制诊断信息）。"""
    try:
        ok, why = farm3d_available(win)
        if ok:
            return FarmStage3D(model, win, parent=parent)
        return _FarmUnavailable(why, parent, win=win, model=model)
    except Exception as e:                              # noqa: BLE001
        return _FarmUnavailable(f"3D 画面初始化失败：{e}", parent, win=win, model=model)


class FarmDialog(Dialog):
    """「🌱 萌宠小农场」主窗口（完整单机 + 局域网社交偷菜 + 商店/赛季/合作订单/成就）。"""

    def __init__(self, win, visit_peer: str | None = None) -> None:
        super().__init__(win, "萌宠小农场")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        # 优先共享 MainWindow 常驻 farm_model / farm_p2p（单测/独立调用时安全回退）
        if getattr(win, "farm_model", None) is not None:
            self.model: FarmModel = win.farm_model
        else:
            raw = win.store.load_farm() if getattr(win, "store", None) is not None else {}
            self.model = FarmModel(raw)
        self.p2p: FarmP2PService | None = getattr(win, "farm_p2p", None)

        self.selected_crop: str = "radish"
        self.selected_soil: str | None = None
        self.selected_tier: str = "all"
        self.visiting_pid: str | None = None
        self._dirty = False
        self._drawer_open = False
        # 4.4.4 偷菜反馈：正在等主人回应的地块 {(主人, 地块): 发出时间}，以及最近 10 秒发出的偷菜请求时间
        self._steal_wait: dict[tuple[str, int], float] = {}
        self._steal_sent: list[float] = []
        # 4.5.0 / 4.5.3 排队匀速一键偷菜 / 批量帮浇（带 rl_water 的新版主人一次发完，旧版主人按每 10 秒 ≤12 次排队）
        self._batch_kind: str = ""
        self._batch_pid: str = ""
        self._batch_queue: list[int] = []
        self._batch_total: int = 0
        self._batch_sent: int = 0
        self._batch_rate: int = 12
        self._batch_win_s: float = CFG.RATE_LIMIT_WINDOW_S
        self._water_batch_pid: str = ""
        self._water_batch_nick: str = ""
        self._water_batch_total: int = 0
        self._water_batch_done: int = 0
        self._water_batch_ok: int = 0
        self._batch_timer = QTimer(self)
        self._batch_timer.setSingleShot(True)
        self._batch_timer.timeout.connect(self._pump_batch_queue)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(1500)
        self._save_timer.timeout.connect(self._flush_save)

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(10)

        # ================================ 左侧主农田区域
        main_col = QWidget(self)
        lay = QVBoxLayout(main_col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # ---- 顶栏：等级/经验、金币、天象、好友抽屉、缩放/透明度/静音
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(label("🌱 萌宠小农场 2.0", "dialogTitle"))
        self.lv_lab = label("", "cardTitle")
        top.addWidget(self.lv_lab)
        self.xp_bar = QProgressBar(self)
        self.xp_bar.setObjectName("fileProgress")
        self.xp_bar.setFixedSize(72, 10)
        self.xp_bar.setTextVisible(False)
        top.addWidget(self.xp_bar)
        self.gold_lab = label("", "cardTitle")
        top.addWidget(self.gold_lab)
        top.addStretch(1)
        self.weather_lab = label("", "fileSub")
        top.addWidget(self.weather_lab)
        self.friends_btn = button("👥 好友", "", self._toggle_drawer)
        top.addWidget(self.friends_btn)
        self.settings_btn = button("⚙️ 设置", "", self._open_settings)
        self.settings_btn.setToolTip("3D 农场设置：切换抗锯齿与查看/复制显卡诊断信息")
        top.addWidget(self.settings_btn)
        self.mute_btn = make_game_mute_btn(win, self)
        top.addWidget(self.mute_btn)
        lay.addLayout(top)

        self.forecast_lab = label("", "faint", wrap=True)
        lay.addWidget(self.forecast_lab)

        # ---- 拜访模式横幅（默认隐藏）
        self.visit_bar = QFrame(self)
        self.visit_bar.setObjectName("plainCard")
        vbl = QHBoxLayout(self.visit_bar)
        vbl.setContentsMargins(10, 5, 10, 5)
        vbl.setSpacing(6)
        self.visit_lab = label("", "cardTitle")
        vbl.addWidget(self.visit_lab, 1)
        self.visit_quota_lab = label("", "fileSub")
        vbl.addWidget(self.visit_quota_lab)
        self.btn_visit_steal = button("🖐 一键偷菜", "primary", self._steal_all_visible)
        vbl.addWidget(self.btn_visit_steal)
        vbl.addWidget(button("🔄 刷新", "", self._refresh_visit))
        vbl.addWidget(button("🏠 返回我的农场", "", self._leave_visit))
        self.visit_bar.setVisible(False)
        lay.addWidget(self.visit_bar)

        # ---- 3D 软陶农场画布（打不开时原地显示 _FarmUnavailable 提示面板）
        self._stage_host = QWidget(self)
        self._stage_lay = QVBoxLayout(self._stage_host)
        self._stage_lay.setContentsMargins(0, 0, 0, 0)
        self._stage_lay.setSpacing(0)
        self.canvas = None
        self._mount_canvas(_make_canvas(self.model, win, self._stage_host))
        lay.addWidget(self._stage_host, 0, Qt.AlignmentFlag.AlignHCenter)

        # ---- 自家农场专属：土地选择条 + 时长档位筛选 + 种子选购条
        self.own_controls = QWidget(self)
        oc_lay = QVBoxLayout(self.own_controls)
        oc_lay.setContentsMargins(0, 0, 0, 0)
        oc_lay.setSpacing(4)

        soil_row = QHBoxLayout()
        soil_row.setSpacing(4)
        self.soil_btns: dict[str | None, QPushButton] = {}
        auto_b = QPushButton("🔄 续租上次", self)
        auto_b.setObjectName("tab")
        auto_b.setCheckable(True)
        auto_b.setChecked(True)
        auto_b.setCursor(Qt.CursorShape.PointingHandCursor)
        auto_b.setToolTip("重播时自动沿用该地块上次租用的土地等级")
        auto_b.clicked.connect(lambda: self._pick_soil(None))
        soil_row.addWidget(auto_b)
        self.soil_btns[None] = auto_b
        for s in CFG.SOILS:
            b = QPushButton(f"{s.name}", self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"Lv.{s.unlock_lv} 解锁 · {s.desc}")
            b.clicked.connect(lambda _=False, sid=s.id: self._pick_soil(sid))
            soil_row.addWidget(b)
            self.soil_btns[s.id] = b
        soil_row.addStretch(1)
        oc_lay.addLayout(soil_row)

        # 6 档时长分组筛选条（方便按当前时间安排选种子）
        tier_row = QHBoxLayout()
        tier_row.setSpacing(3)
        self.tier_btns: dict[str, QPushButton] = {}
        for tid, tlbl in (("all", "全部"),) + tuple((t[0], t[1]) for t in CFG.DURATION_TIERS) + (("special", "🎁限定"),):
            tb = QPushButton(tlbl, self)
            tb.setObjectName("tab")
            tb.setCheckable(True)
            tb.setChecked(tid == self.selected_tier)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            if tid in CFG.TIER_BY_ID:
                tb.setToolTip(CFG.TIER_BY_ID[tid][4])
            tb.clicked.connect(lambda _=False, k=tid: self._pick_tier(k))
            tier_row.addWidget(tb)
            self.tier_btns[tid] = tb
        tier_row.addStretch(1)
        oc_lay.addLayout(tier_row)

        seed_scroll = QScrollArea(self)
        seed_scroll.setWidgetResizable(True)
        seed_scroll.setFixedHeight(62)
        seed_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        seed_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        seed_wrap = QWidget()
        self.seed_lay = QHBoxLayout(seed_wrap)
        self.seed_lay.setContentsMargins(4, 2, 4, 2)
        self.seed_lay.setSpacing(5)
        seed_scroll.setWidget(seed_wrap)
        self.seed_btns: dict[str, QPushButton] = {}
        oc_lay.addWidget(seed_scroll)
        lay.addWidget(self.own_controls)

        # ---- 操作栏第 1 行：核心种收 + 浇水/化肥加速 + 铲除
        act1 = QHBoxLayout()
        act1.setSpacing(5)
        self.btn_harvest_all = button("🧺 一键收获", "primary", self._harvest_all)
        self.btn_water_all = button("💧 一键浇水", "", self._water_all)
        self.btn_fert_all = button("🧪 一键施肥", "", lambda: self._fertilize_all("normal"))
        self.btn_fert_all_s = button("✨ 一键高级肥", "", lambda: self._fertilize_all("super"))
        self.btn_fert_all_s.setToolTip(f"给所有成长中、这一茬还没施过肥的作物施用高级化肥（剩余时间各 -50%，Lv.{CFG.FERT_SUPER_UNLOCK_LV} 解锁），先显示总价再确认")
        self.btn_fert_all.setToolTip("给所有成长中、这一茬还没施过肥的作物施用普通化肥（剩余时间各 -25%），先显示总价再确认")
        self.btn_fert_n = button("🧪 普通化肥", "", lambda: self._fertilize_selected("normal"))
        self.btn_fert_s = button("✨ 高级化肥", "", lambda: self._fertilize_selected("super"))
        self.btn_uproot = button("🧹 铲除", "", self._uproot_selected)
        self.btn_mystery = button("🎁 神秘种子", "", self._on_mystery_btn)
        self.btn_mystery.setToolTip(
            f"Lv.{CFG.MYSTERY_SEED_UNLOCK_LV} 解锁，每日限购 {CFG.MYSTERY_SEED_DAILY_LIMIT} 颗！"
            f"任意土地可种（普通土巨型 0%），首颗必出🌟神话、{CFG.MYSTERY_SEED_PITY_LIMIT} 连保底神话（约 5 天一次）；"
            "成熟时揭晓惊喜，收获后放进仓库按原价出售！"
        )
        self.btn_reclaim = button("🏝️ 开垦扩建", "primary", self._reclaim_next_plot)
        self.btn_reclaim.setVisible(False)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_all_s,
                  self.btn_fert_n, self.btn_fert_s, self.btn_uproot, self.btn_mystery, self.btn_reclaim):
            act1.addWidget(b)
        act1.addStretch(1)
        lay.addLayout(act1)

        # ---- 操作栏第 2 行：仓库/商店/图鉴/赛季/合作/日志/成就/晒卡/关闭
        act2 = QHBoxLayout()
        act2.setSpacing(5)
        self.btn_warehouse = button("📦 仓库", "", self._open_warehouse)
        self.btn_shop = button("🛒 商店", "", self._open_shop)
        self.btn_codex = button("📖 图鉴", "", self._open_codex)
        act2.addWidget(self.btn_warehouse)
        act2.addWidget(self.btn_shop)
        act2.addWidget(self.btn_codex)
        self.btn_gallery = button("🏛️ 展览馆", "", self._open_gallery)
        self.btn_gallery.setToolTip("个人展览馆：把巨型、变异和高级作物摆出来，好友串门时能看到（最多 24 个展位）")
        act2.addWidget(self.btn_gallery)
        act2.addWidget(button("🏆 赛季", "", self._open_season))
        act2.addWidget(button("🤝 合作", "", self._open_coop))
        act2.addWidget(button("📜 日志", "", self._open_log))
        act2.addWidget(button("🏅 成就", "", self._open_achievements))
        self.btn_share = button("📤 晒卡", "", self._share)
        act2.addWidget(self.btn_share)
        act2.addStretch(1)
        act2.addWidget(button("关闭", "primary", self.accept))
        lay.addLayout(act2)

        self.status_lab = label("Lv.1 脆白萝卜仅需 30 秒即可收获！支持免费浇水、好友帮浇与化肥加速（最快 40% 保底）~", "faint", wrap=True)
        lay.addWidget(self.status_lab)
        root.addWidget(main_col)

        # ================================ 右侧可折叠「好友农场抽屉」
        self.drawer = QFrame(self)
        self.drawer.setObjectName("plainCard")
        self.drawer.setFixedWidth(226)
        dlay = QVBoxLayout(self.drawer)
        dlay.setContentsMargins(10, 10, 10, 10)
        dlay.setSpacing(6)
        dh = QHBoxLayout()
        dh.addWidget(label("👥 好友农场", "cardTitle"), 1)
        dh.addWidget(button("🔄", "", self._refresh_friends, 34))
        dlay.addLayout(dh)
        dlay.addWidget(label("🔴可偷熟菜  ·  💧可帮浇加速(-5%)", "faint", wrap=True))

        f_scroll = QScrollArea(self.drawer)
        f_scroll.setWidgetResizable(True)
        self.f_box = QWidget()
        self.f_lay = QVBoxLayout(self.f_box)
        self.f_lay.setContentsMargins(2, 2, 2, 2)
        self.f_lay.setSpacing(5)
        f_scroll.setWidget(self.f_box)
        dlay.addWidget(f_scroll, 1)

        self.drawer.setVisible(False)
        root.addWidget(self.drawer)

        self._rebuild_seeds()
        self._sync_hud()
        self._rebuild_friends()
        self._arcade_tools = install_arcade_window_tools(self, self.canvas, win, top)
        if getattr(self.canvas, "fallback_reason", ""):
            self._on_3d_fell_back(self.canvas.fallback_reason)
        else:
            self._sync_canvas_controls()
        self.canvas.start_idle()

        if visit_peer:
            self.visit_friend(visit_peer)

    # ---------------------------------------------------------------- 3D 画布挂载、重试与按钮联动
    def _mount_canvas(self, canvas) -> None:
        old = self.canvas
        if old is not None:
            try:
                old.stop_timers()
            except Exception:                           # noqa: BLE001
                pass
            self._stage_lay.removeWidget(old)
            old.deleteLater()
        self.canvas = canvas
        self.canvas.my_pet_info = self._my_pet_info()
        if hasattr(self.canvas, "fell_back") and hasattr(self.canvas.fell_back, "connect"):
            self.canvas.fell_back.connect(self._on_3d_fell_back)
        if hasattr(self.canvas, "retry_requested") and hasattr(self.canvas.retry_requested, "connect"):
            self.canvas.retry_requested.connect(self._retry_3d)
        self.canvas.plot_clicked.connect(self._on_plot_click)
        if hasattr(self.canvas, "showcase_clicked") and hasattr(self.canvas.showcase_clicked, "connect"):
            self.canvas.showcase_clicked.connect(self._on_showcase_click)
        if hasattr(self.canvas, "decor_layout_saved") and hasattr(self.canvas.decor_layout_saved, "connect"):
            self.canvas.decor_layout_saved.connect(self._on_decor_layout_saved)
        if hasattr(self.canvas, "idle_ticked") and hasattr(self.canvas.idle_ticked, "connect"):
            self.canvas.idle_ticked.connect(self._check_mystery_reveals)
        self.canvas.quick_action_clicked.connect(self._on_canvas_quick_action)
        self._stage_lay.addWidget(self.canvas)

    def _retry_3d(self) -> None:
        fun = getattr(self.win, "fun", None)
        if isinstance(fun, dict):
            fun.pop("farm_3d_failed", None)
        snap = getattr(self.canvas, "visit_snap", None)
        scale = getattr(self.canvas, "_scale", 1.0)
        fresh = _make_canvas(self.model, self.win, self._stage_host)
        fresh.visit_snap = snap
        fresh._scale = scale
        self._mount_canvas(fresh)
        self.canvas.start_idle()
        self.canvas.update()
        if getattr(self.canvas, "fallback_reason", ""):
            self._on_3d_fell_back(self.canvas.fallback_reason)
        else:
            self.status_lab.setText("🔄 正在重新启动 3D 农场画面…")
            self._sync_hud()

    def _sync_canvas_controls(self) -> None:
        """3D 不可用时：一键收获/一键浇水/一键施肥照常可用；要点地块的种植、单块施肥、铲除置灰并提示「需要 3D 画面」。"""
        if self.visiting_pid is not None:
            return
        has_3d = bool(getattr(self.canvas, "is_3d", False))
        need_tip = "需要 3D 画面"
        self.btn_harvest_all.setEnabled(True)
        self.btn_water_all.setEnabled(True)
        self.btn_fert_all.setEnabled(True)
        self.btn_fert_all_s.setEnabled(self.model.level >= CFG.FERT_SUPER_UNLOCK_LV)

        if not has_3d:
            for b in (self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
                b.setEnabled(False)
                b.setToolTip(need_tip)
            for b in self.soil_btns.values():
                b.setEnabled(False)
                b.setToolTip(need_tip)
            for b in self.tier_btns.values():
                b.setEnabled(False)
                b.setToolTip(need_tip)
            for b in self.seed_btns.values():
                b.setEnabled(False)
                b.setToolTip(need_tip)
        else:
            self.btn_fert_n.setEnabled(True)
            self.btn_fert_n.setToolTip("")
            self.btn_fert_s.setEnabled(self.model.level >= CFG.FERT_SUPER_UNLOCK_LV)
            self.btn_fert_s.setToolTip("")
            self.btn_uproot.setEnabled(True)
            self.btn_uproot.setToolTip("")
            self.soil_btns[None].setEnabled(True)
            self.soil_btns[None].setToolTip("重播时自动沿用该地块上次租用的土地等级")
            for s in CFG.SOILS:
                sb = self.soil_btns[s.id]
                sb.setEnabled(self.model.level >= s.unlock_lv)
                sb.setToolTip(f"Lv.{s.unlock_lv} 解锁 · {s.desc}")
            for tid, tb in self.tier_btns.items():
                tb.setEnabled(True)
                if tid in CFG.TIER_BY_ID:
                    tb.setToolTip(CFG.TIER_BY_ID[tid][4])
            for cid, sb in self.seed_btns.items():
                cr = CFG.CROP_BY_ID.get(cid)
                if cr is not None:
                    sb.setEnabled(self.model.level >= cr.unlock_lv)

    def _on_3d_fell_back(self, reason: str) -> None:
        self.status_lab.setText(f"🌱 3D 农场暂不可用（{reason}）；作物照常生长，一键收获/浇水/施肥仍可使用，点「🔄 重试 3D」可重试~")
        self._sync_canvas_controls()

    # ---------------------------------------------------------------- 功耗与老板键接口
    def boss_pause(self) -> None:
        """老板键隐藏时停止所有定时器（CPU≈0%），作物按真实时间戳继续成长。"""
        self._stop_batch_queue()
        self.canvas.stop_timers()
        self._flush_save()

    def hideEvent(self, e) -> None:
        self._stop_batch_queue()
        self.canvas.stop_timers()
        super().hideEvent(e)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.model.check_runtime_clock()
        self._sync_hud()
        self._check_mystery_reveals()
        self.canvas.start_idle()
        self.canvas.update()

    def _check_mystery_reveals(self) -> None:
        """4.5.4：检测刚成熟尚未揭晓的神秘地块，按品质播放 4 档揭晓演出与提示。"""
        if self.visiting_pid is not None:
            return
        notice = self.model.pop_layout_adjust_notice() if hasattr(self.model, "pop_layout_adjust_notice") else ""
        if notice:
            self.status_lab.setText(notice)
            self._mark_dirty()
        reveals = self.model.collect_unrevealed_mystery_plots()
        if not reveals:
            return
        self._mark_dirty()
        mythic_hit = None
        for r in reveals:
            if r.get("outcome") == "dead":
                continue
            tier = r["rarity"]
            self.canvas.trigger_reveal_fx(r["plot"], tier, r["crop"], r["name"], r["ico"])
            self.status_lab.setText(f"🎉 神秘种子开出了 {r['ico']}{r['name']}（{r['rname']}）！")
            play_game_sfx(self.win, "fever" if tier == "mythic" else ("win" if tier == "legendary" else "combo"), 0.85)
            if tier == "mythic" and mythic_hit is None:
                mythic_hit = r
        self.canvas.update()
        if mythic_hit is not None:
            MythicRevealDialog(self, mythic_hit["crop"], mythic_hit["name"], mythic_hit["ico"]).exec()

    def _on_decor_layout_saved(self, pos_map: dict) -> None:
        """4.6.3：收到 3D 装修模式提交的摆放坐标，后端校验后持久化并立即刷新画布。"""
        if self.visiting_pid is not None:
            return
        ok, msg = self.model.set_decor_layout(pos_map)
        self.status_lab.setText(msg)
        if ok:
            self._mark_dirty(immediate=True)
            play_game_sfx(self.win, "combo", 0.72)
        self.canvas.update()
        self._sync_hud()

    def _on_showcase_click(self, slot_idx: int) -> None:
        """4.5.4：点击农场展台弹出该展品的详情卡（自家可快速撤下，串门只读查看）。"""
        snap = self.canvas.visit_snap
        if snap is not None:
            raw = snap.get("showcase") if isinstance(snap.get("showcase"), list) else []
            valid = [
                {"crop": e["c"], "size": "giant" if e.get("z") == "g" else "normal",
                 "traits": CFG.clean_traits(e.get("t")), "mystery": bool(e.get("ms"))}
                for e in raw[:CFG.FARM_SHOWCASE_SLOTS]
                if isinstance(e, dict) and e.get("c") in CFG.CROP_BY_ID
            ]
            if 0 <= slot_idx < len(valid):
                nick = str(snap.get("nick") or "好友")[:12]
                ExhibitDetailDialog(self, valid[slot_idx], owner=nick, is_own=False).exec()
            return
        exhibits = self.model.showcase_exhibits()
        if 0 <= slot_idx < len(exhibits):
            def _on_ch(msg: str) -> None:
                self.status_lab.setText(msg)
                self._on_sub_changed()
            ExhibitDetailDialog(self, exhibits[slot_idx], owner="我", is_own=True, model=self.model, on_change=_on_ch).exec()

    # ---------------------------------------------------------------- 防抖存档与里程碑联动
    def _mark_dirty(self, immediate: bool = False) -> None:
        self._dirty = True
        self._sync_milestones_to_pet()
        if hasattr(self.win, "farm_mark_dirty"):
            self.win.farm_mark_dirty(immediate=immediate)
            if immediate:
                self._dirty = False
            return
        if immediate:
            self._save_timer.stop()
            self._flush_save()
        else:
            self._save_timer.start()

    def _flush_save(self) -> None:
        if hasattr(self.win, "farm_flush_save"):
            self.win.farm_flush_save()
            self._dirty = False
            return
        if not self._dirty:
            return
        self._dirty = False
        st = getattr(self.win, "store", None)
        if st is not None and hasattr(st, "save_farm"):
            st.save_farm(self.model.to_dict())

    def _sync_milestones_to_pet(self) -> None:
        tk = self.model.stats.get("pending_tickets", 0)
        if tk > 0:
            self.g.tickets += tk
            self.model.stats["pending_tickets"] = 0
        for aid in self.model.unlocked_milestones():
            unlocked = self.g.unlock_arcade_acc(aid)
            if unlocked:
                self.status_lab.setText(f"🎁 恭喜达成农场里程碑！解锁限定装扮「{unlocked}」，快去衣橱试穿吧~")
                if hasattr(self.win, "pr_broadcast"):
                    self.win.pr_broadcast()

    # ---------------------------------------------------------------- P2P 实时事件回调
    def on_p2p_event(self, event_kind: str, payload: dict) -> None:
        if event_kind == "presence":
            self._rebuild_friends()
        elif event_kind == "snapshot":
            if payload.get("pid") == self.visiting_pid:
                self.canvas.visit_snap = payload
                self._sync_visit_banner()
                self.canvas.update()
            self._rebuild_friends()
        elif event_kind == "steal_result":
            try:
                self._steal_wait.pop((str(payload.get("host_id") or self.visiting_pid or ""), int(payload.get("plot", -1))), None)
            except (TypeError, ValueError):
                pass
            msg = str(payload.get("msg") or "")
            if not msg and payload.get("ok"):
                msg = "🕵️ 偷到啦，已放进仓库！"
            elif not msg:
                msg = "🚫 这次没偷到"
            self.status_lab.setText(msg)
            if payload.get("caught"):
                self.canvas.trigger_chase_fx(
                    str(payload.get("guard_sp") or "cat"),
                    str(payload.get("guard_name") or "守护宠"),
                    self.p2p.adapter.my_nick() if self.p2p else "我",
                    int(payload.get("paid", payload.get("fine", 0)) or 0),
                )
                play_game_sfx(self.win, "hurt", 0.85)
            elif payload.get("ok"):
                idx = int(payload.get("plot", 0) or 0)
                col = "#E64980" if payload.get("kind") == "dew" else "#51CF66"
                pop_t = "💧 采得露珠!" if payload.get("kind") == "dew" else "🕵️ 顺手+1!"
                self.canvas.trigger_plot_fx(idx, pop_t, col, burst=True)
                play_game_sfx(self.win, "coin", 0.8)
            else:
                try:
                    idx = int(payload.get("plot", -1))
                except (TypeError, ValueError):
                    idx = -1
                if 0 <= idx < CFG.MAX_PLOTS and payload.get("host_id", self.visiting_pid) == self.visiting_pid:
                    self.canvas.trigger_plot_fx(idx, "✋ 没偷到", "#FA5252")
                play_game_sfx(self.win, "hurt", 0.45)
            self._sync_milestones_to_pet()
            self._sync_visit_banner()
            self._sync_hud()
            self.canvas.update()
        elif event_kind == "host_caught_thief":
            # 有人来偷我家菜被我的守护宠抓住了：若正在自家画面直接播放搞笑追赶动画！
            if self.visiting_pid is None:
                self.canvas.trigger_chase_fx(
                    str(payload.get("guard_sp") or "cat"),
                    str(payload.get("guard_name") or "守护宠"),
                    str(payload.get("thief_nick") or "小偷"),
                    int(payload.get("fine", 0) or 0),
                )
                play_game_sfx(self.win, "combo", 0.75)
            self.status_lab.setText(
                f"🐾 守护宠抓住了来偷菜的 {payload.get('thief_nick', '好友')}，赔偿 +{payload.get('fine', 0)}💰！"
            )
            self._sync_hud()
        elif event_kind == "host_stolen":
            self.status_lab.setText(f"👀 {payload.get('thief_nick', '好友')} 刚从你的农场顺走了一点收获！")
            self.canvas.update()
        elif event_kind == "water_result":
            if payload.get("ok"):
                idx = int(payload.get("plot", 0) or 0)
                xp_val = int(payload.get("xp", 0) or 0)
                self.canvas.trigger_plot_fx(idx, f"💧 帮浇 +{xp_val}XP", "#22B8CF", burst=True)
                play_game_sfx(self.win, "coin", 0.7)
            else:
                play_game_sfx(self.win, "hurt", 0.45)
            if self._water_batch_total > 0 and payload.get("host_id") == self._water_batch_pid:
                self._water_batch_done += 1
                if payload.get("ok"):
                    self._water_batch_ok += 1
                if self._water_batch_done >= self._water_batch_total:
                    nick = self._water_batch_nick or str(payload.get("host_nick") or "好友")
                    ok_cnt = self._water_batch_ok
                    self._clear_water_batch()
                    self.status_lab.setText(f"💧 帮 {nick} 浇完 {ok_cnt} 块地")
                else:
                    self.status_lab.setText(f"💧 正在帮浇 {self._water_batch_done}/{self._water_batch_total}…")
            else:
                self.status_lab.setText(str(payload.get("msg") or ""))
            self._sync_milestones_to_pet()
            self._sync_visit_banner()
            self._sync_hud()
            self.canvas.update()
        elif event_kind == "host_watered":
            idx = int(payload.get("plot", 0) or 0)
            if self.visiting_pid is None:
                self.canvas.trigger_plot_fx(idx, f"💧{payload.get('helper_nick', '好友')}帮浇!", "#22B8CF")
            self.status_lab.setText(f"💧 {payload.get('helper_nick', '好友')} 刚刚帮你浇了水，加速成长！")
            self.canvas.update()
        elif event_kind == "coop_updated":
            self._sync_hud()

    # ---------------------------------------------------------------- 好友农场抽屉与拜访模式
    def _toggle_drawer(self) -> None:
        self._drawer_open = not self._drawer_open
        self.drawer.setVisible(self._drawer_open)
        if self._drawer_open:
            self._refresh_friends()
        self.adjustSize()

    def _refresh_friends(self) -> None:
        if self.p2p is not None:
            self.p2p.announce_presence()
        self._rebuild_friends()

    def _rebuild_friends(self) -> None:
        while self.f_lay.count():
            it = self.f_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        friends = self.p2p.friends_list() if self.p2p is not None else []
        total_red = sum(f["stealable"] for f in friends if f["online"])
        total_wat = sum(f.get("waterable", 0) for f in friends if f["online"])
        badge = ""
        if total_red > 0:
            badge += f" 🔴{total_red}"
        if total_wat > 0:
            badge += f" 💧{total_wat}"
        self.friends_btn.setText(f"👥 好友{badge}" if badge else "👥 好友")

        if not friends:
            self.f_lay.addWidget(label("暂无局域网在线好友开启农场。\n对方打开密语后会自动出现在这里~", "faint", wrap=True))
        else:
            for f in friends:
                card = QFrame(self.f_box)
                card.setObjectName("plainCard")
                vl = QVBoxLayout(card)
                vl.setContentsMargins(8, 6, 8, 6)
                vl.setSpacing(3)
                if f["online"]:
                    marks = ""
                    if f["stealable"] > 0:
                        marks += f" 🔴偷{f['stealable']}"
                    if f.get("waterable", 0) > 0:
                        marks += f" 💧浇{f['waterable']}"
                    vl.addWidget(label(f"🟢 {f['nick']} (Lv.{f['lv']}){marks}", "cardTitle"))
                    if f.get("title"):
                        vl.addWidget(label(f"称号: {f['title']}", "faint"))
                    b = button("🏃 去串门（偷菜/帮浇）", "primary" if (f["stealable"] > 0 or f.get("waterable", 0) > 0) else "",
                               lambda _=False, p=f["pid"]: self.visit_friend(p))
                else:
                    vl.addWidget(label(f"⚫ {f['nick']} (Lv.{f['lv']})", "fileSub"))
                    b = button("🌙 已打烊（离线不可访）", "", lambda: None)
                    b.setEnabled(False)
                vl.addWidget(b)
                self.f_lay.addWidget(card)
        self.f_lay.addStretch(1)

    def visit_friend(self, peer_id: str) -> None:
        if self.p2p is None:
            self.status_lab.setText("⚠️ 当前处于离线测试环境，无法拜访局域网好友。")
            return
        if not self.p2p.adapter.is_peer_online(peer_id):
            self.status_lab.setText("🌙 对方已离线，农场「已打烊」，不能偷菜哦！")
            return
        self.visiting_pid = peer_id
        cached = self.p2p.snapshots.get(peer_id)
        self.canvas.visit_snap = cached
        self.visit_bar.setVisible(True)
        self.own_controls.setVisible(False)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_all_s, self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
            b.setEnabled(False)
        self._sync_visit_banner()
        self.p2p.request_snapshot(peer_id)
        self.status_lab.setText("🏃 正在同步好友农场…点击成熟红标可偷菜/采露珠，点击成长中水滴可帮浇水！")
        self.canvas.update()

    def _refresh_visit(self) -> None:
        if self.visiting_pid and self.p2p is not None:
            self.p2p.request_snapshot(self.visiting_pid)

    def _leave_visit(self) -> None:
        self._stop_batch_queue()
        self._clear_water_batch()
        self.visiting_pid = None
        self.canvas.visit_snap = None
        self.visit_bar.setVisible(False)
        self.own_controls.setVisible(True)
        for b in (self.btn_harvest_all, self.btn_water_all, self.btn_fert_all, self.btn_fert_all_s, self.btn_fert_n, self.btn_fert_s, self.btn_uproot):
            b.setEnabled(True)
        self._sync_hud()
        self.status_lab.setText("🏠 已回到自己的农场！")
        self.canvas.update()

    def _my_pet_info(self) -> dict:
        fun = getattr(self.win, "fun", None)
        sp = fun.get("pet") if isinstance(fun, dict) else "cat"
        return {
            "species": sp if sp in SPECIES else "cat",
            "name": getattr(self.g, "name", "萌宠"),
            "level": max(1, int(getattr(self.g, "level", 1) or 1)),
        }

    def _sync_visit_banner(self) -> None:
        rem_total = self.model.remaining_daily_steal_total()
        if rem_total <= 0:
            self.visit_quota_lab.setText("🚫 今日已偷满")
            self.btn_visit_steal.setText("今日已偷满")
            self.btn_visit_steal.setEnabled(False)
        else:
            self.visit_quota_lab.setText("偷菜不限次数 · 主人保底 50%" if CFG.MAX_STEAL_DAILY_TOTAL <= 0 else f"今日还可偷 {rem_total} 次")
            self.btn_visit_steal.setText("🖐 一键偷菜")
            self.btn_visit_steal.setEnabled(True)
        snap = self.canvas.visit_snap
        if snap is None:
            nick = self.p2p.adapter.peer_nick(self.visiting_pid or "") if self.p2p else "好友"
            self.visit_lab.setText(f"🏃 正在进入 {nick} 的农场…")
            return
        ttl = f" · 「{snap['title']}」" if snap.get("title") else ""
        pr = f" · 🌟+{snap['prestige']}" if int(snap.get("prestige", 0) or 0) > 0 else ""
        self.visit_lab.setText(f"🏡 {snap.get('nick', '好友')} 的农场 (Lv.{snap.get('level', 1)}{ttl}{pr})")

    def _on_canvas_quick_action(self, act: str) -> None:
        if act == "harvest":
            self._harvest_all()
        elif act == "steal_all":
            self._steal_all_visible()
        elif act == "water_all_friend":
            self._water_all_friend()

    def _clear_water_batch(self) -> None:
        self._water_batch_pid = ""
        self._water_batch_nick = ""
        self._water_batch_total = 0
        self._water_batch_done = 0
        self._water_batch_ok = 0

    def _host_batch_rate(self, kind: str, snap: dict) -> tuple[int, float]:
        """从好友快照读取限流上限；旧版快照没带 rl / rl_water 时默认每 10 秒 12 次（绝不超过 12）。"""
        rl = snap.get("rl") if isinstance(snap, dict) else None
        win_s = CFG.RATE_LIMIT_WINDOW_S
        rate = 12
        if isinstance(rl, dict):
            try:
                raw_win = float(rl.get("win", win_s) or win_s)
                if 2.0 <= raw_win <= 60.0:
                    win_s = raw_win
                raw_lim = int(rl.get(kind, 0) or 0)
                if raw_lim > 0:
                    # 留 2 次余量避免临界抖动触发主人限流；旧版帮浇排队上限封顶 12 次/10秒
                    cap = 12 if (kind == "water" and not isinstance(snap.get("rl_water"), int)) else 30
                    rate = max(1, min(cap, raw_lim - 2 if raw_lim > 4 else raw_lim))
            except (TypeError, ValueError):
                pass
        return rate, win_s

    def _stop_batch_queue(self) -> None:
        self._batch_timer.stop()
        self._batch_kind = ""
        self._batch_pid = ""
        self._batch_queue.clear()
        self._batch_total = 0
        self._batch_sent = 0

    def _start_paced_batch(self, kind: str, plots: list[int], snap: dict) -> None:
        self._stop_batch_queue()
        if not plots or self.visiting_pid is None:
            return
        rate, win_s = self._host_batch_rate(kind, snap)
        self._batch_kind = kind
        self._batch_pid = self.visiting_pid
        self._batch_queue = list(plots)
        self._batch_total = len(plots)
        self._batch_sent = 0
        self._batch_rate = rate
        self._batch_win_s = win_s
        self._pump_batch_queue()

    def _pump_batch_queue(self) -> None:
        if not self._batch_queue or self.p2p is None or self.visiting_pid != self._batch_pid:
            self._stop_batch_queue()
            return
        if not self.p2p.adapter.is_peer_online(self._batch_pid):
            self._stop_batch_queue()
            self.status_lab.setText("🌙 好友已离线，队列已停止~")
            return
        idx = self._batch_queue.pop(0)
        kind = self._batch_kind
        if kind == "steal":
            r = self._send_steal(idx, quiet=True)
            if r == "sent":
                self._batch_sent += 1
            elif r == "throttled":
                # 稍微等一下再发这块，绝不直接丢弃
                self._batch_queue.insert(0, idx)
                self._batch_timer.start(1000)
                self.status_lab.setText(
                    f"🖐 一键偷菜排队中（{self._batch_sent}/{self._batch_total}，每 {int(self._batch_win_s)} 秒 {self._batch_rate} 次）…"
                )
                return
        elif kind == "water":
            if self.p2p.request_water(self._batch_pid, idx):
                self._batch_sent += 1

        verb = "🖐 一键偷菜" if kind == "steal" else "💧 一键帮浇"
        if self._batch_queue:
            interval_ms = max(250, int((self._batch_win_s * 1000.0) / max(1, self._batch_rate)) + 30)
            if kind == "water":
                done_n = max(self._water_batch_done, self._batch_sent)
                tot_n = self._water_batch_total or self._batch_total
                self.status_lab.setText(f"💧 正在帮浇 {done_n}/{tot_n}…")
            else:
                self.status_lab.setText(
                    f"{verb}排队中（{self._batch_sent}/{self._batch_total}，每 {int(self._batch_win_s)} 秒 {self._batch_rate} 次）…"
                )
            self._batch_timer.start(interval_ms)
        else:
            done, total = self._batch_sent, self._batch_total
            self._stop_batch_queue()
            if kind == "water":
                if self._water_batch_total > 0 and self._water_batch_done < self._water_batch_total:
                    self.status_lab.setText(f"💧 正在帮浇 {self._water_batch_done}/{self._water_batch_total}…")
            elif done > 0:
                self.status_lab.setText(f"{verb}完成（已发出 {done}/{total} 块），等待主人回执…")
            else:
                self.status_lab.setText(f"{verb}：所选地块已在等待回应或暂不可操作~")

    def _steal_all_visible(self) -> None:
        if self.visiting_pid is None or self.p2p is None:
            return
        if not self.p2p.adapter.is_peer_online(self.visiting_pid):
            self.status_lab.setText("🌙 好友已离线，农场已打烊，不能偷菜了~")
            return
        ok_cap, cap_msg = self.model.can_attempt_steal()
        if not ok_cap:
            self._sync_visit_banner()
            self.status_lab.setText(f"🚫 {cap_msg}")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        snap = self.canvas.visit_snap or {}
        rem = self.model.remaining_daily_steal_total()
        targets: list[int] = []
        for pl in (snap.get("plots") or []):
            if len(targets) >= rem:
                break
            if isinstance(pl, dict) and pl.get("st") == "mature" and pl.get("can"):
                targets.append(int(pl["i"]))
        if not targets:
            self.status_lab.setText("当前没有可直接偷取的成熟作物（可能在保护期内或已被偷光）~")
            return
        self._start_paced_batch("steal", targets, snap)

    def _water_all_friend(self) -> None:
        if self.visiting_pid is None or self.p2p is None:
            return
        if not self.p2p.adapter.is_peer_online(self.visiting_pid):
            self.status_lab.setText("🌙 好友已离线，不能帮浇了~")
            return
        snap = self.canvas.visit_snap or {}
        targets = [int(pl["i"]) for pl in (snap.get("plots") or []) if isinstance(pl, dict) and pl.get("can_w")]
        if not targets:
            self.status_lab.setText("好友当前没有可帮浇的地块啦~")
            return
        nick = str(snap.get("nick") or self.p2p.adapter.peer_nick(self.visiting_pid) or "好友")
        self._water_batch_pid = self.visiting_pid
        self._water_batch_nick = nick
        self._water_batch_total = len(targets)
        self._water_batch_done = 0
        self._water_batch_ok = 0

        raw_rl_w = snap.get("rl_water") if isinstance(snap, dict) else None
        if isinstance(raw_rl_w, int) and not isinstance(raw_rl_w, bool) and raw_rl_w > 0:
            # 4.5.3 新版主人快照带 rl_water：按上限一次性发完，恢复「一下浇完」的爽快手感
            self._stop_batch_queue()
            burst = max(1, min(60, raw_rl_w))
            immediate = targets[:burst]
            rest = targets[burst:]
            sent = 0
            for idx in immediate:
                if self.p2p.request_water(self.visiting_pid, idx):
                    sent += 1
            if rest:
                self._start_paced_batch("water", rest, snap)
            elif sent <= 0:
                self._clear_water_batch()
                self.status_lab.setText("💧 一键帮浇：所选地块已在等待回应或暂不可操作~")
            elif self._water_batch_total > 0 and self._water_batch_done < self._water_batch_total:
                self.status_lab.setText(f"💧 正在帮浇 {self._water_batch_done}/{self._water_batch_total}…")
            return

        # 旧版主人快照没有 rl_water：按每 10 秒 ≤12 次排队发送，绝不丢请求
        self._start_paced_batch("water", targets, snap)

    def _my_player_id(self) -> str:
        if self.p2p is not None:
            pid = self.p2p.adapter.my_id()
            if pid:
                return pid
        return getattr(self.win, "my_id", "") or self.model.rng_seed[:16]

    def _on_mystery_btn(self) -> None:
        if self.visiting_pid is not None:
            return
        now = time.time()
        if self.model.mystery_bag:
            empty_idx = next((i for i in self.model.unlocked_plot_indices() if self.model.plots[i].empty), -1)
            if empty_idx < 0:
                self.status_lab.setText("🎁 神秘种子已在袋中，先收一块空地再种下吧~")
                return
            ok, msg, info = self.model.plant_mystery_seed(empty_idx, self.selected_soil, now=now)
            if ok:
                self.canvas.trigger_plot_fx(empty_idx, "🎁 神秘播种!", "#FF6B9D", burst=True)
                play_game_sfx(self.win, "combo", 0.75)
                self.status_lab.setText(msg)
                self._mark_dirty()
                self._sync_hud()
            else:
                self.status_lab.setText(f"⚠️ {msg}")
                play_game_sfx(self.win, "hurt", 0.5)
            return
        ok, msg, _seed = self.model.buy_mystery_seed(self._my_player_id(), now=now)
        if ok:
            play_game_sfx(self.win, "combo", 0.8)
            self.status_lab.setText(msg + " — 点击任意空地（或再点按钮）立即种下！")
            self._mark_dirty()
            self._sync_hud()
        else:
            self.status_lab.setText(f"⚠️ {msg}")
            play_game_sfx(self.win, "hurt", 0.5)

    def _reclaim_next_plot(self, plot_idx: int | None = None) -> None:
        if self.visiting_pid is not None:
            return
        nxt = self.model.next_reclaim_plot()
        if nxt is None:
            self.status_lab.setText("🎉 全部 25 块 5×5 大农田都已开垦完毕！")
            return
        idx, req_lv, cost = nxt
        if plot_idx is not None and int(plot_idx) != idx:
            self.status_lab.setText(f"请先按顺序开垦第 {idx + 1} 块地（需 Lv.{req_lv} · {cost:,} 💰）")
            play_game_sfx(self.win, "hurt", 0.4)
            return
        if self.model.level < req_lv:
            self.status_lab.setText(f"🔒 开垦第 {idx + 1} 块地需农场达到 Lv.{req_lv}！")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        if self.model.gold < cost:
            self.status_lab.setText(f"⚠️ 金币不足（开垦第 {idx + 1} 块地需 {cost:,} 💰，当前 {self.model.gold:,} 💰）")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        extra = "，并立即将浮空岛扩建为 5×5 大庄园" if idx == CFG.LEGACY_MAX_PLOTS else ""
        if not ask(self, "开垦新农田", f"花费 {cost:,} 💰 开垦第 {idx + 1} 块农田{extra}？", "确认开垦"):
            return
        ok, msg, info = self.model.reclaim_plot(idx)
        if ok:
            self.status_lab.setText(msg)
            play_game_sfx(self.win, "win" if info.get("expanded") else "build", 0.85)
            self._mark_dirty(immediate=True)
            self._sync_hud()
            self.canvas.update()
        else:
            self.status_lab.setText(f"⚠️ {msg}")
            play_game_sfx(self.win, "hurt", 0.5)

    # ---------------------------------------------------------------- 界面刷新
    def _pick_soil(self, sid: str | None) -> None:
        self.selected_soil = sid
        for k, b in self.soil_btns.items():
            b.setChecked(k == sid)
        if sid is not None and sid in CFG.SOIL_BY_ID:
            s = CFG.SOIL_BY_ID[sid]
            self.status_lab.setText(f"已选 {s.name}：{s.desc}")
        play_game_sfx(self.win, "click", 0.55)

    def _pick_tier(self, tid: str) -> None:
        self.selected_tier = tid
        for k, b in self.tier_btns.items():
            b.setChecked(k == tid)
        self._rebuild_seeds()
        play_game_sfx(self.win, "click", 0.5)

    def _pick_crop(self, cid: str) -> None:
        self.selected_crop = cid
        for k, b in self.seed_btns.items():
            b.setChecked(k == cid)
        cr = CFG.CROP_BY_ID[cid]
        min_s = CFG.SOIL_BY_ID[cr.min_soil]
        mins = max(0.5, cr.grow_secs / 60.0)
        ev_pm = CFG.expected_profit_per_plot(cid, cr.min_soil) / mins
        xp_pm = cr.xp / mins
        self.status_lab.setText(
            f"已选 {cr.ico}{cr.name}（{CFG.TIER_BY_ID[cr.tier][1]} · {_fmt_secs(self.model.crop_grow_secs(cid, self.selected_soil or cr.min_soil))} · "
            f"约 {ev_pm:.1f}💰/分 · {xp_pm:.1f}XP/分 · 最低:{min_s.name}），点空地批量播种！"
        )
        play_game_sfx(self.win, "click", 0.55)

    def _rebuild_seeds(self) -> None:
        while self.seed_lay.count():
            it = self.seed_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.seed_btns.clear()
        fc = CFG.daily_forecast()
        avail = CFG.available_crop_ids(fc["day"])
        card_qss = (
            "QPushButton { padding: 3px 6px; border-radius: 9px; font-size: 11px; font-weight: 600; }"
            "QPushButton:checked { border: 2px solid #40C057; }"
        )
        bankrupt = self.model.is_bankrupt()
        for cid in avail:
            cr = CFG.CROP_BY_ID[cid]
            if self.selected_tier == "special":
                if cr.pool not in ("weekly", "festival"):
                    continue
            elif self.selected_tier != "all" and cr.tier != self.selected_tier:
                continue
            locked = self.model.level < cr.unlock_lv
            mkt = fc["market"].get(cid, 1.0)
            m_ico = "📈" if mkt > 1.0 else ("📉" if mkt < 1.0 else "")
            tag = "免费" if (cid == "radish" and bankrupt) else f"{cr.seed_price}💰·{_fmt_secs(cr.grow_secs)}"
            b = QPushButton(f"{cr.ico}{cr.name}{m_ico}\n{'🔒Lv.' + str(cr.unlock_lv) if locked else tag}", self)
            b.setCheckable(True)
            b.setEnabled(not locked)
            b.setChecked(cid == self.selected_crop)
            b.setFixedHeight(44)
            b.setStyleSheet(card_qss)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            mins = max(0.5, cr.grow_secs / 60.0)
            ev_pm = CFG.expected_profit_per_plot(cid, cr.min_soil) / mins
            b.setToolTip(
                f"{cr.name}（{CFG.RARITY_BY_ID[cr.rarity][1]} · {CFG.TIER_BY_ID[cr.tier][1]}）· "
                f"基础时长 {_fmt_secs(cr.grow_secs)} · 约 {ev_pm:.1f}💰/分 · {cr.xp / mins:.1f}XP/分 · "
                f"最低土地:{CFG.SOIL_BY_ID[cr.min_soil].name} · 熟练Lv.{self.model.mastery_level(cid)}"
            )
            b.clicked.connect(lambda _=False, c=cid: self._pick_crop(c))
            self.seed_lay.addWidget(b)
            self.seed_btns[cid] = b
        self.seed_lay.addStretch(1)
        if hasattr(self, "btn_fert_n"):
            self._sync_canvas_controls()

    def _sync_hud(self) -> None:
        m = self.model
        need = CFG.xp_for_next_level(m.level)
        pr_s = f" 🌟+{m.prestige_level}" if m.prestige_level > 0 else ""
        self.lv_lab.setText(f"Lv.{m.level}{pr_s}" + (" (满级)" if m.level >= CFG.FARM_MAX_LEVEL else ""))
        self.xp_bar.setRange(0, max(1, need))
        self.xp_bar.setValue(need if m.level >= CFG.FARM_MAX_LEVEL else min(need, m.xp))
        self.gold_lab.setText(CFG.gold_text(m.gold))
        self.gold_lab.setStyleSheet(CFG.DEBT_STYLE if m.gold < 0 else "")

        fc = CFG.daily_forecast()
        self.weather_lab.setText(f"{fc['weather_name']}")
        self.weather_lab.setToolTip(fc["weather_desc"])
        wk_names = "、".join(f"{CFG.CROP_BY_ID[c].ico}{CFG.CROP_BY_ID[c].name}" for c in fc["weekly_crops"])
        up_names = " ".join(f"{CFG.CROP_BY_ID[c].ico}+{int((v - 1) * 100)}%" for c, v in fc["market"].items() if v > 1.0)
        dn_names = " ".join(f"{CFG.CROP_BY_ID[c].ico}{int((v - 1) * 100)}%" for c, v in fc["market"].items() if v < 1.0)
        fest_txt = ""
        if fc["festival_crops"]:
            fn = "、".join(f"{CFG.CROP_BY_ID[c].ico}{CFG.CROP_BY_ID[c].name}" for c in fc["festival_crops"])
            fest_txt = f" · 🎊节日:{fn}"
        ttl = m.active_season_title()
        ttl_txt = f" · 🏆{ttl}" if ttl else ""
        self.forecast_lab.setText(f"📅 本周限定:{wk_names}{fest_txt}{ttl_txt}  |  行情 涨:{up_names} 跌:{dn_names}")

        for s in CFG.SOILS:
            b = self.soil_btns[s.id]
            unlocked = m.level >= s.unlock_lv
            b.setEnabled(unlocked)
            b.setText(s.name if unlocked else f"🔒{s.name}(Lv.{s.unlock_lv})")

        inv_cnt = sum(m.normal_inv.values()) + len(m.special_inv)
        self.btn_warehouse.setText(f"📦 仓库({inv_cnt})" if inv_cnt else "📦 仓库")
        if self.visiting_pid is None:
            self.btn_fert_s.setEnabled(m.level >= CFG.FERT_SUPER_UNLOCK_LV)
            self.btn_fert_s.setText("✨ 高级化肥" if m.level >= CFG.FERT_SUPER_UNLOCK_LV else f"🔒高级肥(Lv.{CFG.FERT_SUPER_UNLOCK_LV})")
            self.btn_fert_all_s.setEnabled(m.level >= CFG.FERT_SUPER_UNLOCK_LV)
            self.btn_fert_all_s.setText("✨ 一键高级肥" if m.level >= CFG.FERT_SUPER_UNLOCK_LV else f"🔒一键高级肥(Lv.{CFG.FERT_SUPER_UNLOCK_LV})")
            nxt = m.next_reclaim_plot()
            if nxt is not None and m.level >= 24:
                ridx, rlv, rcost = nxt
                self.btn_reclaim.setVisible(True)
                if ridx == CFG.LEGACY_MAX_PLOTS:
                    self.btn_reclaim.setText(f"🏝️ 扩建大岛({rcost // 10000}.{rcost % 10000 // 1000}万)" if rcost % 10000 else f"🏝️ 扩建大岛({rcost // 10000}万)")
                else:
                    self.btn_reclaim.setText(f"🌱 开垦#{ridx + 1}({rcost // 10000}.{rcost % 10000 // 1000}万)" if rcost % 10000 else f"🌱 开垦#{ridx + 1}({rcost // 10000}万)")
                can_r = m.level >= rlv and m.gold >= rcost
                self.btn_reclaim.setEnabled(can_r)
                self.btn_reclaim.setToolTip(f"Lv.{rlv} + {rcost:,} 💰 开垦第 {ridx + 1} 块农田" + ("（触发 5×5 大浮岛扩建）" if ridx == CFG.LEGACY_MAX_PLOTS else ""))
            else:
                self.btn_reclaim.setVisible(False)
            rem_ms, ms_why = m.mystery_remaining_today()
            bag_n = len(m.mystery_bag)
            self.btn_mystery.setVisible(True)
            if bag_n > 0:
                self.btn_mystery.setText(f"🎁 种神秘({bag_n})")
                self.btn_mystery.setEnabled(True)
                self.btn_mystery.setToolTip(f"袋中有 {bag_n} 颗神秘种子（成熟时揭晓），点击空地或再点此按钮即可种下")
            elif m.level < CFG.MYSTERY_SEED_UNLOCK_LV:
                self.btn_mystery.setText(f"🔒神秘(Lv.{CFG.MYSTERY_SEED_UNLOCK_LV})")
                self.btn_mystery.setEnabled(False)
                self.btn_mystery.setToolTip(ms_why)
            else:
                self.btn_mystery.setText(f"🎁 神秘种子({rem_ms}/{CFG.MYSTERY_SEED_DAILY_LIMIT})")
                self.btn_mystery.setEnabled(rem_ms > 0)
                self.btn_mystery.setToolTip(ms_why or f"今日剩余 {rem_ms}/{CFG.MYSTERY_SEED_DAILY_LIMIT} 颗 · 神话保底进度 {m.mystery_pity}/{CFG.MYSTERY_SEED_PITY_LIMIT}")
            self._sync_canvas_controls()
        else:
            self.btn_reclaim.setVisible(False)
            self.btn_mystery.setVisible(False)

    # ---------------------------------------------------------------- 交互动作（自家种收/浇水/施肥 / 好友偷菜/帮浇）
    # ---------------------------------------------------------------- 4.4.4 偷菜点击反馈
    STEAL_WAIT_S = 8.0          # 等主人回应最多 8 秒，超时就明确告诉访客「这次没偷到」

    def _steal_budget(self, now: float) -> int:
        """本地先限一下速（比主人那边每 10 秒 14 次少 2 次留余量），狂点时直接提示而不是石沉大海。"""
        self._steal_sent = [t for t in self._steal_sent if now - t < CFG.RATE_LIMIT_WINDOW_S]
        return max(0, CFG.RATE_LIMIT_MAX_STEAL - 2 - len(self._steal_sent))

    def _send_steal(self, idx: int, *, quiet: bool = False) -> str:
        """发出一次偷菜请求。返回 sent / waiting / throttled / failed。"""
        pid = self.visiting_pid or ""
        now = time.time()
        key = (pid, int(idx))
        t0 = self._steal_wait.get(key)
        if t0 is not None and now - t0 < self.STEAL_WAIT_S:
            if not quiet:
                self.status_lab.setText(f"⏳ 正在等主人回应 #{idx + 1} 地块，别急~")
            return "waiting"
        if self._steal_budget(now) <= 0:
            if not quiet:
                self.status_lab.setText(f"✋ 手太快啦，每 {int(CFG.RATE_LIMIT_WINDOW_S)} 秒最多偷 {CFG.RATE_LIMIT_MAX_STEAL - 2} 次，歇几秒再来~")
                play_game_sfx(self.win, "hurt", 0.35)
            return "throttled"
        if not self.p2p.request_steal(pid, int(idx)):
            # 没发出去：request_steal 已经通过 steal_result 把原因显示出来了，这里不要盖掉
            if not quiet and not self.p2p.adapter.is_peer_online(pid):
                self.status_lab.setText("🌙 好友刚刚下线，农场已打烊，不能偷菜了~")
            return "failed"
        self._steal_sent.append(now)
        self._steal_wait[key] = now
        self.canvas.trigger_plot_fx(int(idx), "🕵️…", "#ADB5BD")
        QTimer.singleShot(int(self.STEAL_WAIT_S * 1000) + 200, lambda k=key, t=now: self._steal_timeout(k, t))
        return "sent"

    def _steal_timeout(self, key: tuple[str, int], t0: float) -> None:
        if self._steal_wait.get(key) != t0:
            return                                   # 已经收到结果了
        self._steal_wait.pop(key, None)
        if self.visiting_pid == key[0]:
            self.status_lab.setText(f"😶 #{key[1] + 1} 地块没等到主人回应（网络慢或主人刚下线），这次没偷到，可以再点一次")

    def _on_plot_click(self, idx: int) -> None:
        if self.visiting_pid is not None:
            if self.p2p is None:
                return
            if not self.p2p.adapter.is_peer_online(self.visiting_pid):
                self.status_lab.setText("🌙 好友刚刚下线，农场已打烊，不能偷菜或帮浇了~")
                return
            snap = self.canvas.visit_snap
            pub = next((x for x in (snap.get("plots") or []) if x.get("i") == idx), None) if snap else None
            if pub and pub.get("st") in ("seed", "sprout", "growing"):
                self.p2p.request_water(self.visiting_pid, idx)
                self.status_lab.setText(f"💧 正在帮好友给 #{idx + 1} 地块浇水…")
            else:
                ok_cap, cap_msg = self.model.can_attempt_steal()
                if not ok_cap:
                    self._sync_visit_banner()
                    self.status_lab.setText(f"🚫 {cap_msg}")
                    play_game_sfx(self.win, "hurt", 0.45)
                    return
                if pub is not None and pub.get("st") == "mature" and not pub.get("can"):
                    sq, mx = int(pub.get("sq", 0) or 0), int(pub.get("max_sq", CFG.MAX_STOLEN_PER_PLOT) or CFG.MAX_STOLEN_PER_PLOT)
                    why = "已经被偷光了（主人保底 50%）" if sq >= mx else "还在成熟保护期，过一会儿再来"
                    self.status_lab.setText(f"🚫 #{idx + 1} 地块{why}")
                    play_game_sfx(self.win, "hurt", 0.35)
                    return
                if self._send_steal(idx) == "sent":
                    self.status_lab.setText(f"🕵️ 悄悄伸手摸向 #{idx + 1} 地块…等主人回应")
            return

        now = time.time()
        if not self.model.is_plot_unlocked(idx):
            if idx in CFG.PLOT_RECLAIM_SPECS:
                self._reclaim_next_plot(idx)
                return
            req = CFG.PLOT_UNLOCK_LEVELS[idx]
            self.status_lab.setText(f"🔒 第 {idx + 1} 块地需农场达到 Lv.{req} 自动解锁！")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        pl = self.model.plots[idx]
        if pl.empty:
            if self.model.mystery_bag:
                ok, msg, info = self.model.plant_mystery_seed(idx, self.selected_soil, now=now)
                if ok:
                    rent_txt = f"🎁 -{info['rent']}💰" if info["rent"] > 0 else "🎁 神秘播种!"
                    self.canvas.trigger_plot_fx(idx, rent_txt, "#FF6B9D", burst=True)
                    play_game_sfx(self.win, "combo", 0.75)
                    self.status_lab.setText(msg)
                    self._mark_dirty()
                    self._sync_hud()
                else:
                    self.status_lab.setText(f"⚠️ {msg}")
                    play_game_sfx(self.win, "hurt", 0.5)
                return
            ok, msg, info = self.model.plant(idx, self.selected_crop, self.selected_soil, now=now)
            if ok:
                cost_txt = "免费救济!" if info["free_relief"] else f"-{info['cost']}💰"
                self.canvas.trigger_plot_fx(idx, cost_txt, "#74C0FC")
                play_game_sfx(self.win, "build", 0.65)
                self.status_lab.setText(msg)
                self._mark_dirty()
                self._rebuild_seeds()
                self._sync_hud()
            else:
                self.status_lab.setText(f"⚠️ {msg}")
                play_game_sfx(self.win, "hurt", 0.5)
        elif pl.is_mature(now):
            ok, msg, info = self.model.harvest(idx, now=now)
            if ok:
                oc = info.get("outcome")
                big = oc in ("giant", "mutation")
                col = "#CC5DE8" if oc == "mutation" else ("#FFD43B" if oc == "giant" else "#51CF66")
                pop_t = f"🌈 {info.get('fname') or CFG.FORM_NAMES.get(info['form'], '变异')}!" if oc == "mutation" else (
                    "✨ 巨型大丰收!" if oc == "giant" else (f"+{info['xp']} XP" if oc == "dead" else f"+{info['qty']} 果实")
                )
                self.canvas.trigger_plot_fx(idx, pop_t, col, burst=(oc != "dead"), big=big)
                play_game_sfx(self.win, "fever" if oc == "mutation" else ("combo" if oc == "giant" else "coin"), 0.8)
                if big and self.p2p is not None:
                    self.p2p.broadcast_giant_news(info["crop"], info["form"], now=now)
                first = self.g.claim_daily_game_bonus()
                bonus_txt = " · 🌟今日首胜+30积分!" if first else ""
                ach_txt = ""
                if info.get("new_achs"):
                    ach_txt = " · 🏅达成:" + "、".join(a["name"] for a in info["new_achs"])
                self.status_lab.setText(
                    msg + (f" 🎉 升至 Lv.{self.model.level}!" if info.get("level_ups") else "")
                    + (f" 🏆 集齐神秘图鉴，解锁「{CFG.MYSTERY_CODEX_TITLE}」+ 金色玻璃罩！" if info.get("mystery_codex_completed") else "")
                    + bonus_txt + ach_txt
                )
                self._mark_dirty()
                self._rebuild_seeds()
                self._sync_hud()
        else:
            # 点击自家成长中地块：若当前阶段还没浇水，直接免费浇水加速；否则显示剩余时间提示
            ok_w, msg_w, _info_w = self.model.water_plot(idx, now=now)
            if ok_w:
                self.canvas.trigger_plot_fx(idx, "💧 -10%!", "#339AF0", burst=True)
                play_game_sfx(self.win, "pop", 0.7)
                self.status_lab.setText(msg_w)
                self._mark_dirty()
                self._sync_hud()
            else:
                if pl.is_mystery_hidden(now):
                    self.status_lab.setText(
                        f"#{idx + 1} 🎁 神秘植株 成长中，剩余 {_fmt_secs(pl.remaining_secs(now))}（成熟时揭晓 · 可点「🧪 普通/高级化肥」或「🧹 铲除」）"
                    )
                else:
                    cr = CFG.CROP_BY_ID[pl.crop_id]
                    self.status_lab.setText(
                        f"#{idx + 1} {cr.ico}{cr.name} 成长中，剩余 {_fmt_secs(pl.remaining_secs(now))}（可点「🧪 普通/高级化肥」或「🧹 铲除」）"
                    )
                play_game_sfx(self.win, "click", 0.45)

    def _water_all(self) -> None:
        res = self.model.water_all()
        if not res:
            self.status_lab.setText("当前所有成长中的地块本阶段都已浇过水啦~")
            return
        for info in res:
            self.canvas.trigger_plot_fx(info["plot"], "💧 -10%", "#339AF0")
        play_game_sfx(self.win, "pop", 0.75)
        self.status_lab.setText(f"💧 一键为 {len(res)} 块农田免费浇水，全部加速 10%！")
        self._mark_dirty()
        self._sync_hud()

    def _fertilize_all(self, kind: str = "normal") -> None:
        """一键施肥（普通 / 高级）：先算总价并弹窗确认，金币不够时按剩余时间从长到短挑买得起的地块。"""
        sup = kind == "super"
        fname, pct, ico = ("高级化肥", 50, "✨") if sup else ("普通化肥", 25, "🧪")
        title = "✨ 一键高级肥" if sup else "🧪 一键施肥"
        if sup and self.model.level < CFG.FERT_SUPER_UNLOCK_LV:
            self.status_lab.setText(f"🔒 高级化肥需要农场 Lv.{CFG.FERT_SUPER_UNLOCK_LV} 解锁~")
            return
        plan = self.model.fertilize_all_plan(kind)
        n_done = self._count_fertilized_growing()
        if not plan["all"]:
            tip = f"（有 {n_done} 块这一茬已经施过肥，每茬限 1 次）" if n_done else ""
            self.status_lab.setText(f"没有需要施肥的作物{tip}：成长中、且这一茬还没施过肥的地块才能施肥~")
            return
        if not plan["afford"]:
            cheapest = min(x["cost"] for x in plan["all"])
            self.status_lab.setText(f"⚠️ 金币不足：{fname}最便宜的一块也要 {cheapest:,} 💰")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        n_all, n = len(plan["all"]), len(plan["afford"])
        cost = plan["afford_total"]
        text = f"给 {n} 块成长中的作物施用{fname}（剩余时间各缩短 {pct}%），共花费 {cost:,} 💰。"
        if n < n_all:
            text += (f"\n\n金币不够全部施肥（{n_all} 块共需 {plan['total']:,} 💰），"
                     f"已按剩余时间从长到短挑出买得起的 {n} 块。")
        if n_done:
            text += f"\n\n另有 {n_done} 块这一茬已经施过肥（每茬限 1 次），会自动跳过。"
        text += f"\n\n当前金币：{self.model.gold:,} 💰"
        if not ask(self, title, text, yes=f"施肥（-{cost:,}💰）"):
            return
        res = self.model.fertilize_all(kind, plots=[x["plot"] for x in plan["afford"]])
        if not res:
            self.status_lab.setText("⚠️ 施肥没有成功，请刷新后重试（可能作物刚好成熟或金币有变动）")
            play_game_sfx(self.win, "hurt", 0.45)
            return
        for info in res:
            self.canvas.trigger_plot_fx(info["plot"], f"{ico} -{pct}%!", "#FFD43B", burst=True)
        spent = sum(int(x["cost"]) for x in res)
        play_game_sfx(self.win, "build", 0.75)
        self.status_lab.setText(f"{ico} 一键为 {len(res)} 块农田施用{fname}，花费 {spent:,} 💰，剩余时间全部缩短 {pct}%！")
        self._mark_dirty()
        self._sync_hud()

    def _count_fertilized_growing(self) -> int:
        """成长中、这一茬已经施过肥的地块数（一键施肥时提示「已跳过」用）。"""
        now = time.time()
        m = self.model
        return sum(1 for i in range(m.unlocked_plots())
                   if not m.plots[i].empty and m.plots[i].crop_id and m.plots[i].fertilized and not m.plots[i].is_mature(now))

    def _fertilize_selected(self, kind: str) -> None:
        idx = self.canvas.selected_plot
        if idx is None:
            self.status_lab.setText("请先点击选中一块正在成长的地块，再点击施肥。")
            return
        ok, msg, info = self.model.fertilize_plot(idx, kind)
        self.status_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok:
            self.canvas.trigger_plot_fx(idx, "✨ -50%!" if kind == "super" else "🧪 -25%!", "#FFD43B", burst=True)
            play_game_sfx(self.win, "combo" if kind == "super" else "build", 0.75)
            self._mark_dirty()
            self._sync_hud()
        else:
            play_game_sfx(self.win, "hurt", 0.45)

    def _harvest_all(self) -> None:
        now = time.time()
        res = self.model.harvest_all(now=now)
        if not res:
            self.status_lab.setText("当前还没有成熟的作物，耐心等一会儿再收吧~")
            return
        big_any = False
        for info in res:
            oc = info.get("outcome")
            big = oc in ("giant", "mutation")
            big_any = big_any or big
            col = "#CC5DE8" if oc == "mutation" else ("#FFD43B" if oc == "giant" else "#51CF66")
            self.canvas.trigger_plot_fx(info["plot"], "✨丰收!" if big else f"+{info.get('qty', 0) or info['xp']}",
                                        col, burst=(oc != "dead"), big=big)
            if big and self.p2p is not None:
                self.p2p.broadcast_giant_news(info["crop"], info["form"], now=now)
        play_game_sfx(self.win, "win" if big_any else "coin", 0.8)
        first = self.g.claim_daily_game_bonus()
        bonus_txt = " · 🌟今日首胜+30积分!" if first else ""
        self.status_lab.setText(f"🧺 一键收获了 {len(res)} 块农田！快去仓库看今日涨价行情出货吧~{bonus_txt}")
        self._mark_dirty()
        self._rebuild_seeds()
        self._sync_hud()

    def _uproot_selected(self) -> None:
        idx = self.canvas.selected_plot
        if idx is None:
            self.status_lab.setText("请先点击选中要铲除的地块。")
            return
        ok, msg = self.model.uproot(idx)
        self.status_lab.setText(msg)
        if ok:
            self.canvas.trigger_plot_fx(idx, "🧹 清空", "#ADB5BD")
            play_game_sfx(self.win, "pop", 0.65)
            self._mark_dirty()
            self._sync_hud()

    # ---------------------------------------------------------------- 子弹窗入口
    def _on_sub_changed(self) -> None:
        self._mark_dirty()
        self._rebuild_seeds()
        self._sync_hud()
        self.canvas.update()

    def _open_warehouse(self) -> None:
        def _on_sold(gold: int) -> None:
            play_game_sfx(self.win, "coin", 0.8)
            self.status_lab.setText(f"💰 卖出收获入账 +{gold:,} 金币！")
            self._on_sub_changed()

        def _on_exhibit(msg: str) -> None:
            play_game_sfx(self.win, "build", 0.7)
            self.status_lab.setText(msg)
            self._on_sub_changed()
        WarehouseDialog(self, self.model, _on_sold, on_exhibit=_on_exhibit).exec()

    def _open_shop(self) -> None:
        FarmShopDialog(self, self.win, self.model, self._on_sub_changed).exec()

    def _open_codex(self) -> None:
        CodexDialog(self, self.model).exec()

    def _open_gallery(self) -> None:
        snap = self.canvas.visit_snap
        if snap is not None:
            nick = self.p2p.adapter.peer_nick(self.visiting_pid or "") if self.p2p else "好友"
            gal = snap.get("gal") if isinstance(snap.get("gal"), list) else []
            GalleryDialog(self, self.model, readonly_list=gal, owner=nick or "好友").exec()
            return

        def _on_change(msg: str) -> None:
            self.status_lab.setText(msg)
            self._on_sub_changed()
        GalleryDialog(self, self.model, _on_change).exec()

    def _open_season(self) -> None:
        if self.p2p is not None:
            self.p2p.announce_presence()
        SeasonDialog(self, self.model, self.p2p).exec()

    def _open_coop(self) -> None:
        CoopOrderDialog(self, self.win, self.model, self.p2p, self._on_sub_changed).exec()

    def _open_log(self) -> None:
        ActivityLogDialog(self, self.model, self.p2p, self.visit_friend).exec()

    def _open_achievements(self) -> None:
        AchievementsDialog(self, self.model).exec()

    def _open_settings(self) -> None:
        FarmSettingsDialog(self, self.win, self.canvas).exec()

    def _share(self) -> None:
        detail = f"Lv.{self.model.level} · 巨型 {self.model.stats['giants']} · 变异 {self.model.stats['mutations']}"
        if hasattr(self.win, "share_game_score") and self.win.share_game_score("farm", self.model.gold, detail):
            self.status_lab.setText("📤 「萌宠小农场」成果卡已发送到当前聊天！")

    def closeEvent(self, e) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().closeEvent(e)

    def accept(self) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().accept()

    def reject(self) -> None:
        self.canvas.stop_timers()
        self._flush_save()
        super().reject()
