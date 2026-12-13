"""
「🌱 萌宠小农场」子弹窗集合（仓库 / 图鉴 / 农场商店与装饰 / 每周赛季 4 榜 / 办公室合作订单 / 动态日志回访 / 成就）。
纯 PySide6 控件与 QPainter，零外部图片/音频文件。
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from ..dialogs import Dialog
from ..fun import SLOTS, PetGrowth
from ..sound import play_game_sfx
from ..ui import button, label
from . import farm_config as CFG
from .farm_canvas3d import (
    farm3d_dir, format_farm_diag_copy, format_farm_diag_line, get_farm_aa, get_farm_quality, get_farm_tilt,
)
from .farm_model import FarmModel
from .farm_p2p import FarmP2PService
from .farm_scene3d import clean_farm_aa, clean_farm_quality


def crop_thumb_path(crop_id: str) -> str:
    """返回 3D 渲染缩略图路径（若不存在则返回空字符串）。"""
    cid = CFG.base_crop_id(crop_id)
    if not cid:
        return ""
    p = os.path.join(farm3d_dir(), "thumbs", f"{cid}.png")
    return p if os.path.isfile(p) else ""


def _make_thumb_widget(parent, crop_id: str, size: int = 36, *, silhouette: bool = False) -> QLabel | None:
    """为神秘专属植物/神秘植株创建 3D 渲染缩略图标签（单测 fakeqt 环境安全兼容）。"""
    if silhouette:
        lb = QLabel("?", parent)
        lb.setFixedSize(size, size)
        try:
            lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lb.setStyleSheet(
                "QLabel { background: rgba(60, 52, 74, 0.78); color: #FFE066; "
                "border: 1px dashed rgba(255, 224, 102, 0.65); border-radius: 8px; "
                f"font-size: {max(16, size // 2)}px; font-weight: 900; }}"
            )
        except Exception:                               # noqa: BLE001
            pass
        return lb
    p = crop_thumb_path(crop_id)
    if not p:
        return None
    lb = QLabel("", parent)
    lb.setFixedSize(size, size)
    try:
        pm = QPixmap(p)
        if hasattr(pm, "isNull") and not pm.isNull():
            pm = pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            lb.setPixmap(pm)
            lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lb.setStyleSheet("QLabel { border-radius: 8px; background: rgba(255,255,255,0.08); }")
            return lb
    except Exception:                                   # noqa: BLE001
        pass
    return None


class ExhibitDetailDialog(Dialog):
    """展品详情卡（农场展台点击 & 展览馆查看共用）。"""

    def __init__(self, parent, exhibit: dict, *, owner: str = "我", is_own: bool = True,
                 model: FarmModel | None = None, on_change=None) -> None:
        super().__init__(parent, "展品详情")
        self.exhibit = dict(exhibit)
        self.model = model
        self.on_change = on_change
        self.is_own = bool(is_own and model is not None and exhibit.get("uid"))
        self.setFixedWidth(400)

        cid = str(exhibit.get("crop") or "")
        cr = CFG.CROP_BY_ID.get(cid)
        giant = exhibit.get("size") == "giant"
        traits = CFG.clean_traits(exhibit.get("traits"))
        is_ms = bool(exhibit.get("mystery"))
        vn = CFG.variant_name(giant, traits)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(12)
        thumb = _make_thumb_widget(self, cid, 68)
        if thumb is not None:
            top.addWidget(thumb)
        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        cname = f"{cr.ico} {cr.name}" if cr else cid
        ms_tag = "  🎁 神秘种子" if is_ms else ""
        info_col.addWidget(label(f"{cname}{ms_tag}", "dialogTitle", wrap=True))
        r_name = CFG.RARITY_BY_ID[cr.rarity][1] if cr else "未知"
        excl_tag = " · ✨ 神秘专属" if cid in CFG.MYSTERY_CROP_IDS else ""
        info_col.addWidget(label(f"品质：{r_name}{excl_tag} · 形态：【{vn}】", "cardTitle", wrap=True))
        info_col.addWidget(label(f"藏品主人：{str(owner or '我')[:12]}", "faint"))
        if is_own and cr is not None:
            fc = CFG.daily_forecast()
            day = fc["day"]
            if exhibit.get("src") == "special":
                bv = max(1, int(exhibit.get("base_value", cr.unit_price) or cr.unit_price))
                val = int(round(bv * model.price_multiplier(cr.id, day)))
            else:
                val = int(round(cr.unit_price * model.price_multiplier(cr.id, day)))
            info_col.addWidget(label(f"当前行情参考估值：{val:,} 💰", "fileSub"))
        top.addLayout(info_col, 1)
        lay.addLayout(top)

        self.msg_lab = label("", "faint", wrap=True)
        lay.addWidget(self.msg_lab)

        foot = QHBoxLayout()
        self.sc_btn = None
        if self.is_own:
            uid = str(exhibit["uid"])
            on_sc = model.is_on_showcase(uid)
            self.sc_btn = button("从农场展台撤下" if on_sc else "📍 摆到农场展台", "" if on_sc else "primary",
                                 self._toggle_showcase, 132)
            foot.addWidget(self.sc_btn)
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary" if not self.is_own else "", self.accept, 76))
        lay.addLayout(foot)

    def _toggle_showcase(self) -> None:
        if not self.is_own or self.model is None:
            return
        uid = str(self.exhibit["uid"])
        if self.model.is_on_showcase(uid):
            ok, msg = self.model.remove_from_showcase(uid)
        else:
            ok, msg = self.model.add_to_showcase(uid)
        self.msg_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok:
            on_sc = self.model.is_on_showcase(uid)
            if self.sc_btn is not None:
                self.sc_btn.setText("从农场展台撤下" if on_sc else "📍 摆到农场展台")
            if self.on_change:
                self.on_change(msg)


class MythicRevealDialog(Dialog):
    """4.5.4：神话品质神秘种子成熟揭晓专属金色边框弹窗（第 46 条）。"""

    def __init__(self, parent, crop_id: str, name: str, ico: str = "🌟") -> None:
        super().__init__(parent, "神话揭晓！")
        self.setFixedWidth(410)
        try:
            self.setStyleSheet(
                "QDialog { border: 3px solid #F5B700; border-radius: 14px; "
                "background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFF9DB, stop:1 #FFE8A3); }"
            )
        except Exception:                               # noqa: BLE001
            pass
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        lay.addWidget(label("✨🌟 神秘种子 · 神话揭晓 🌟✨", "dialogTitle"))
        row = QHBoxLayout()
        row.setSpacing(12)
        thumb = _make_thumb_widget(self, crop_id, 72)
        if thumb is not None:
            row.addWidget(thumb)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(f"🎉 神秘种子开出了 {ico}{name}！", "cardTitle", wrap=True))
        excl = "（神秘专属植物！）" if crop_id in CFG.MYSTERY_CROP_IDS else ""
        col.addWidget(label(f"稀有度：🌟 神话{excl}\n收获后将放进仓库，可按原价出售或摆进展览馆与农场展台！", "fileSub", wrap=True))
        row.addLayout(col, 1)
        lay.addLayout(row)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("太棒啦！", "primary", self.accept, 100))
        lay.addLayout(foot)


class WarehouseDialog(Dialog):
    """仓库弹窗：普通果实 + 神秘果实(~ms) + 巨型/变异藏品 + 放进展览馆 + 一键全卖。"""

    def __init__(self, parent, model: FarmModel, on_sold, on_exhibit=None) -> None:
        super().__init__(parent, "农场仓库")
        self.model = model
        self.on_sold = on_sold
        self.on_exhibit = on_exhibit
        self.setFixedWidth(590)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label("📦 农场仓库 · 藏品与出售", "dialogTitle"))
        head.addStretch(1)
        self.gold_lab = label(CFG.gold_text(model.gold), "cardTitle")
        self.gold_lab.setStyleSheet(CFG.DEBT_STYLE if model.gold < 0 else "")
        head.addWidget(self.gold_lab)
        lay.addLayout(head)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(330)
        self.box = QWidget()
        self.bl = QVBoxLayout(self.box)
        self.bl.setContentsMargins(6, 6, 6, 6)
        self.bl.setSpacing(6)
        self.scroll.setWidget(self.box)
        lay.addWidget(self.scroll)

        self.msg_lab = label("神秘作物收获后存放在仓库，按原作物正常价格与当日行情出售，也可直接放进展览馆！", "faint", wrap=True)
        lay.addWidget(self.msg_lab)

        foot = QHBoxLayout()
        self.sell_normal_btn = button("🧺 仅卖普通果实", "", lambda: self._sell_all(False), 130)
        self.sell_all_btn = button("💰 一键全卖", "primary", lambda: self._sell_all(True), 112)
        foot.addWidget(self.sell_normal_btn)
        foot.addWidget(self.sell_all_btn)
        foot.addStretch(1)
        foot.addWidget(button("关闭", "", self.accept, 76))
        lay.addLayout(foot)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.bl.count():
            it = self.bl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.gold_lab.setText(CFG.gold_text(self.model.gold))
        self.gold_lab.setStyleSheet(CFG.DEBT_STYLE if self.model.gold < 0 else "")
        fc = CFG.daily_forecast()
        day = fc["day"]

        self.bl.addWidget(label("✨ 巨型与稀有变异藏品（单独陈列）", "section"))
        if not self.model.special_inv:
            self.bl.addWidget(label("暂无巨型或稀有变异作物，租沃土以上土地冲击巨型（10 倍）和变异（最高 50 倍）大丰收！", "faint"))
        else:
            for it in list(self.model.special_inv):
                cr = CFG.CROP_BY_ID[it["crop"]]
                val = int(round(it["base_value"] * self.model.price_multiplier(cr.id, day)))
                giant, traits = CFG.item_variant(it)
                fname = CFG.variant_name(giant, traits)
                row_f = QFrame(self.box)
                row_f.setObjectName("plainCard")
                rl = QHBoxLayout(row_f)
                rl.setContentsMargins(10, 6, 10, 6)
                rl.setSpacing(6)
                th = _make_thumb_widget(row_f, cr.id, 34)
                if th is not None:
                    rl.addWidget(th)
                tag = CFG.TRAIT_ICONS.get(traits[0], "🌈") if traits else "✨"
                ms_s = "🎁 " if it.get("mystery") else ""
                ms_suf = "（神秘）" if it.get("mystery") else ""
                rl.addWidget(label(f"{tag} {ms_s}【{fname}】{cr.ico}{cr.name}{ms_suf} · 估值 {val:,} 💰", "cardTitle"), 1)
                rl.addWidget(button("🏛️ 放进展览馆", "", lambda _=False, u=it["uid"]: self._exhibit_special(u), 96))
                rl.addWidget(button("出售", "primary", lambda _=False, u=it["uid"]: self._sell_special(u), 60))
                self.bl.addWidget(row_f)

        self.bl.addWidget(label("🧺 普通果实库存", "section"))
        if not self.model.normal_inv:
            self.bl.addWidget(label("普通果实库存为空，快去收获吧~", "faint"))
        else:
            sorted_inv = sorted(
                self.model.normal_inv.items(),
                key=lambda kv: (-CFG.CROP_BY_ID[CFG.base_crop_id(kv[0])].unit_price, 0 if CFG.is_mystery_inv_key(kv[0]) else 1),
            )
            for inv_key, qty in sorted_inv:
                is_ms = CFG.is_mystery_inv_key(inv_key)
                base_cid = CFG.base_crop_id(inv_key)
                cr = CFG.CROP_BY_ID[base_cid]
                mkt = fc["market"].get(base_cid, 1.0)
                mkt_tag = f" 📈+{int((mkt - 1) * 100)}%" if mkt > 1.0 else (f" 📉{int((mkt - 1) * 100)}%" if mkt < 1.0 else "")
                val = int(round(cr.unit_price * qty * self.model.price_multiplier(base_cid, day)))
                row_f = QFrame(self.box)
                row_f.setObjectName("plainCard")
                rl = QHBoxLayout(row_f)
                rl.setContentsMargins(10, 6, 10, 6)
                rl.setSpacing(6)
                th = _make_thumb_widget(row_f, base_cid, 34)
                if th is not None:
                    rl.addWidget(th)
                if is_ms:
                    disp = f"🎁 {cr.name}（神秘）×{qty}{mkt_tag} · 合计 {val:,} 💰"
                else:
                    disp = f"{cr.ico} {cr.name} ×{qty}{mkt_tag} · 合计 {val:,} 💰"
                rl.addWidget(label(disp, "fileSub"), 1)
                if is_ms:
                    rl.addWidget(button("🏛️ 放进展览馆", "", lambda _=False, c=inv_key: self._exhibit_normal(c), 96))
                rl.addWidget(button("卖出", "", lambda _=False, c=inv_key: self._sell_normal(c), 60))
                self.bl.addWidget(row_f)
        self.bl.addStretch(1)
        has_n = bool(self.model.normal_inv)
        has_any = has_n or bool(self.model.special_inv)
        self.sell_normal_btn.setEnabled(has_n)
        self.sell_all_btn.setEnabled(has_any)

    def _sell_normal(self, cid: str) -> None:
        g = self.model.sell_normal(cid)
        if g > 0:
            self.on_sold(g)
            self._rebuild()

    def _sell_special(self, uid: str) -> None:
        g = self.model.sell_special(uid)
        if g > 0:
            self.on_sold(g)
            self._rebuild()

    def _sell_all(self, include_special: bool) -> None:
        res = self.model.sell_all(include_special=include_special)
        if res["total_gold"] > 0:
            self.on_sold(res["total_gold"])
            self._rebuild()

    def _exhibit_normal(self, inv_key: str) -> None:
        ok, msg = self.model.add_exhibit_normal(inv_key)
        self.msg_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok:
            if self.on_exhibit:
                self.on_exhibit(msg)
            self._rebuild()

    def _exhibit_special(self, uid: str) -> None:
        ok, msg = self.model.add_exhibit_special(uid)
        self.msg_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok:
            if self.on_exhibit:
                self.on_exhibit(msg)
            self._rebuild()


class GalleryDialog(Dialog):
    """4.4 / 4.5.4 个人展览馆：最多 24 个展位 + 最多 3 个农场展台。展出时从仓库拿出 1 份收成，撤展时原样放回仓库并自动从农场展台撤下。
    readonly_list 不为 None 时是串门查看好友的展览馆（只看不改）。"""

    def __init__(self, parent, model: FarmModel, on_change=None, *, readonly_list: list | None = None,
                 owner: str = "我") -> None:
        super().__init__(parent, "个人展览馆")
        self.model = model
        self.on_change = on_change
        self.readonly = readonly_list is not None
        self.ro_list = readonly_list or []
        self.owner = str(owner or "我")[:12]
        self.setFixedWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self.title_lab = label("", "dialogTitle")
        lay.addWidget(self.title_lab)
        lay.addWidget(label("巨型、变异、神秘和高级作物都可以摆进来展示，还能挑最多 3 件摆到「📍 农场展台」（免费不占装饰名额）！"
                            "撤展时原样放回仓库，农场展台上的同一件也会自动撤下。" if not self.readonly else
                            "好友的展品只能看，不能拿走哦（带 🎁 为神秘种子开出）。", "faint", wrap=True))
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(350)
        self.box = QWidget()
        self.bl = QVBoxLayout(self.box)
        self.bl.setContentsMargins(6, 6, 6, 6)
        self.bl.setSpacing(6)
        self.scroll.setWidget(self.box)
        lay.addWidget(self.scroll)
        self.msg_lab = label("", "faint", wrap=True)
        lay.addWidget(self.msg_lab)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)
        self._rebuild()

    def _row(self, text: str, buttons: list[tuple[str, str, object, int]] | None = None, *, thumb_cid: str = "") -> None:
        row_f = QFrame(self.box)
        row_f.setObjectName("plainCard")
        rl = QHBoxLayout(row_f)
        rl.setContentsMargins(10, 6, 10, 6)
        rl.setSpacing(6)
        if thumb_cid:
            th = _make_thumb_widget(row_f, thumb_cid, 32)
            if th is not None:
                rl.addWidget(th)
        rl.addWidget(label(text, "fileSub"), 1)
        for btxt, bkind, bcb, bw in (buttons or []):
            if btxt and bcb is not None:
                rl.addWidget(button(btxt, bkind, bcb, bw))
        self.bl.addWidget(row_f)

    def _rebuild(self) -> None:
        while self.bl.count():
            it = self.bl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if self.readonly:
            items = []
            for e in self.ro_list[:CFG.GALLERY_SLOTS]:
                if isinstance(e, dict) and e.get("c") in CFG.CROP_BY_ID:
                    items.append({
                        "crop": e["c"], "size": "giant" if e.get("z") == "g" else "normal",
                        "traits": CFG.clean_traits(e.get("t")), "mystery": bool(e.get("ms")),
                    })
            self.title_lab.setText(f"🏛️ {self.owner}的展览馆 · {len(items)}/{CFG.GALLERY_SLOTS} 个展位")
            if not items:
                self.bl.addWidget(label("还没有摆出任何展品~", "faint"))
            for ex in items:
                cr = CFG.CROP_BY_ID[ex["crop"]]
                vn = CFG.variant_name(ex["size"] == "giant", ex["traits"])
                ms_s = "  [🎁 神秘种子]" if ex["mystery"] else ""
                txt = f"{cr.ico} {cr.name}" + ("" if vn == "普通" else f" · 【{vn}】") + ms_s
                self._row(txt, [("详情", "", lambda _=False, d=ex: self._open_detail(d, False), 54)], thumb_cid=cr.id)
            self.bl.addStretch(1)
            return

        m = self.model
        sc_n = len(m.showcase_exhibits())
        gold_tag = " ✨金色玻璃罩" if m.has_golden_showcase() else ""
        self.title_lab.setText(
            f"🏛️ 我的展览馆 · {len(m.gallery)}/{CFG.GALLERY_SLOTS} 展位 · 📍 农场展台 {sc_n}/{CFG.FARM_SHOWCASE_SLOTS}{gold_tag}"
        )
        self.bl.addWidget(label("🏛️ 正在展出", "section"))
        if not m.gallery:
            self.bl.addWidget(label("还没有展品，从下面的仓库里挑几件摆进来吧~", "faint"))
        for e in list(m.gallery):
            cr = CFG.CROP_BY_ID[e["crop"]]
            vn = CFG.variant_name(e.get("size") == "giant", e.get("traits") or [])
            ms_s = "  [🎁 神秘种子]" if e.get("mystery") else ""
            on_sc = m.is_on_showcase(e["uid"])
            sc_s = "  [📍 展台中]" if on_sc else ""
            txt = f"{cr.ico} {cr.name}" + ("" if vn == "普通" else f" · 【{vn}】") + ms_s + sc_s
            sc_btn_txt = "撤下展台" if on_sc else "📍 摆到农场展台"
            sc_cb = (lambda _=False, u=e["uid"]: self._remove_showcase(u)) if on_sc else (lambda _=False, u=e["uid"]: self._add_showcase(u))
            self._row(
                txt,
                [
                    ("详情", "", lambda _=False, d=e: self._open_detail(d, True), 50),
                    (sc_btn_txt, "" if on_sc else "primary", sc_cb, 108),
                    ("撤展", "", lambda _=False, u=e["uid"]: self._remove(u), 54),
                ],
                thumb_cid=cr.id,
            )

        full = m.gallery_full()
        self.bl.addWidget(label("📦 仓库里可以展出的收成" + ("（展位已满，先撤下一件）" if full else ""), "section"))
        any_cand = False
        for it in list(m.special_inv):
            cr = CFG.CROP_BY_ID[it["crop"]]
            giant, traits = CFG.item_variant(it)
            any_cand = True
            ms_s = "🎁 " if it.get("mystery") else ""
            ms_suf = "（神秘）" if it.get("mystery") else ""
            btns = [] if full else [("展出", "primary", lambda _=False, u=it["uid"]: self._add_special(u), 64)]
            self._row(
                f"{CFG.TRAIT_ICONS.get(traits[0], '✨') if traits else '✨'} {ms_s}【{CFG.variant_name(giant, traits)}】{cr.ico}{cr.name}{ms_suf}",
                btns, thumb_cid=cr.id,
            )
        rank = {r[0]: r[3] for r in CFG.RARITIES}
        for inv_key, qty in sorted(
            m.normal_inv.items(),
            key=lambda kv: (
                0 if CFG.is_mystery_inv_key(kv[0]) else 1,
                -rank.get(CFG.CROP_BY_ID[CFG.base_crop_id(kv[0])].rarity, 0),
                -CFG.CROP_BY_ID[CFG.base_crop_id(kv[0])].unit_price,
            ),
        ):
            is_ms = CFG.is_mystery_inv_key(inv_key)
            base_cid = CFG.base_crop_id(inv_key)
            cr = CFG.CROP_BY_ID[base_cid]
            any_cand = True
            r_name = CFG.RARITY_BY_ID[cr.rarity][1]
            disp = f"🎁 {cr.name}（神秘）· {r_name} · 仓库 ×{qty}" if is_ms else f"{cr.ico} {cr.name} · {r_name} · 仓库 ×{qty}"
            btns = [] if full else [("展出 1 份", "primary" if is_ms else "", lambda _=False, c=inv_key: self._add_normal(c), 76)]
            self._row(disp, btns, thumb_cid=cr.id)
        if not any_cand:
            self.bl.addWidget(label("仓库是空的，先去收获吧~", "faint"))
        self.bl.addStretch(1)

    def _open_detail(self, ex: dict, is_own: bool) -> None:
        ExhibitDetailDialog(
            self, ex, owner=self.owner, is_own=is_own,
            model=self.model if is_own else None,
            on_change=lambda msg: self._changed(True, msg),
        ).exec()

    def _changed(self, ok: bool, msg: str) -> None:
        self.msg_lab.setText(msg if ok else f"⚠️ {msg}")
        if ok and self.on_change:
            self.on_change(msg)
        self._rebuild()

    def _add_normal(self, cid: str) -> None:
        self._changed(*self.model.add_exhibit_normal(cid))

    def _add_special(self, uid: str) -> None:
        self._changed(*self.model.add_exhibit_special(uid))

    def _remove(self, uid: str) -> None:
        self._changed(*self.model.remove_exhibit(uid))

    def _add_showcase(self, uid: str) -> None:
        self._changed(*self.model.add_to_showcase(uid))

    def _remove_showcase(self, uid: str) -> None:
        self._changed(*self.model.remove_from_showcase(uid))


class CodexDialog(Dialog):
    """作物图鉴弹窗：常规「📖 作物图鉴」+ 独立一页「🎁 神秘图鉴」（8 种专属植物，未开出显示问号剪影）。"""

    def __init__(self, parent, model: FarmModel) -> None:
        super().__init__(parent, "作物图鉴与熟练度")
        self.model = model
        self.tab = "normal"
        self.setFixedWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)

        self.title_lab = label("", "dialogTitle")
        lay.addWidget(self.title_lab)

        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_btns: dict[str, QPushButton] = {}
        ms_got = len(model.mystery_codex_collected())
        for tid, tname in (
            ("normal", f"📖 作物图鉴 ({len(CFG.ALL_CROPS)}种)"),
            ("mystery", f"🎁 神秘图鉴 ({ms_got}/{len(CFG.MYSTERY_CROPS)})"),
        ):
            b = QPushButton(tname, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(tid == self.tab)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=tid: self._switch(k))
            tabs.addWidget(b)
            self.tab_btns[tid] = b
        tabs.addStretch(1)
        lay.addLayout(tabs)

        self.sub_lab = label("", "faint", wrap=True)
        lay.addWidget(self.sub_lab)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(350)
        self.box = QWidget()
        self.grid = QGridLayout(self.box)
        self.grid.setContentsMargins(6, 6, 6, 6)
        self.grid.setSpacing(6)
        self.scroll.setWidget(self.box)
        lay.addWidget(self.scroll)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)
        self._rebuild()

    def _switch(self, tab: str) -> None:
        self.tab = tab
        for k, b in self.tab_btns.items():
            b.setChecked(k == tab)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        model = self.model
        if self.tab == "mystery":
            got_ids = set(model.mystery_codex_collected())
            self.title_lab.setText(f"🎁 神秘图鉴 · 已收集 {len(got_ids)}/{len(CFG.MYSTERY_CROPS)} 种神秘专属植物")
            if model.mystery_codex_rewarded:
                self.sub_lab.setText(
                    f"🏆 已集齐全部 {len(CFG.MYSTERY_CROPS)} 种神秘专属植物！已解锁专属称号「{CFG.MYSTERY_CODEX_TITLE}」与农场展台金色玻璃罩外观！"
                )
            else:
                self.sub_lab.setText(
                    f"开启神秘种子时每个品质有 30% 几率遇到专属植物（未开出过的优先）。集齐全部 {len(CFG.MYSTERY_CROPS)} 种可解锁专属称号「{CFG.MYSTERY_CODEX_TITLE}」+ 农场展台金色玻璃罩外观！"
                )
            for idx, cr in enumerate(CFG.MYSTERY_CROPS):
                card = QFrame(self.box)
                card.setObjectName("plainCard")
                hl = QHBoxLayout(card)
                hl.setContentsMargins(10, 8, 10, 8)
                hl.setSpacing(10)
                discovered = cr.id in got_ids
                r_name = CFG.RARITY_BY_ID[cr.rarity][1]
                th = _make_thumb_widget(card, cr.id, 56, silhouette=(not discovered))
                if th is not None:
                    hl.addWidget(th)
                cl = QVBoxLayout()
                cl.setSpacing(3)
                if discovered:
                    got = model.codex.get(cr.id, set())
                    cl.addWidget(label(f"{cr.ico} {cr.name} · {r_name}", "cardTitle"))
                    cl.addWidget(label(f"单价 {cr.unit_price:,} 💰 · 已收集 {len(got)} 种形态", "fileSub"))
                    marks = []
                    for fkey in CFG.ALL_CODEX_FORMS[:5]:
                        short = {"normal": "普通", "giant": "巨型"}.get(fkey) or CFG.TRAIT_SHORT[fkey]
                        marks.append(f"{'✅' if fkey in got else '⬜'}{short}")
                    cl.addWidget(label(" ".join(marks), "faint"))
                else:
                    cl.addWidget(label(f"❓ ？？？ · {r_name}", "cardTitle"))
                    cl.addWidget(label("神秘专属植物 · 尚未发现", "faint"))
                    cl.addWidget(label("开神秘种子有 30% 几率遇见它~", "faint"))
                hl.addLayout(cl, 1)
                self.grid.addWidget(card, idx // 2, idx % 2)
            return

        total_slots = len(CFG.ALL_CROPS) * len(CFG.ALL_CODEX_FORMS)
        got_slots = sum(len(model.codex.get(c.id, ())) for c in CFG.ALL_CROPS)
        self.title_lab.setText(
            f"📖 作物图鉴 · 已收集 {got_slots}/{total_slots} 形态 · 集齐全形态 {len(model.codex_completed)}/{len(CFG.ALL_CROPS)} 种"
        )
        self.sub_lab.setText(
            "集齐任意作物的普通、巨型、彩虹、双生、发光 5 种形态，立奖 15,000💰 + 2 张宠物扭蛋券！"
            "冰晶、熔岩、黄金、星月是 4.4 新增的收藏形态（首次种出也有奖励）。熟练度每级 -1% 成长时长、+1% 售价。"
        )
        for idx, cr in enumerate(CFG.ALL_CROPS):
            card = QFrame(self.box)
            card.setObjectName("plainCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 6, 10, 6)
            cl.setSpacing(3)
            got = model.codex.get(cr.id, set())
            mlv = model.mastery_level(cr.id)
            pool_tag = " [周限定]" if cr.pool == "weekly" else (" [节日]" if cr.pool == "festival" else "")
            r_name = CFG.RARITY_BY_ID[cr.rarity][1]
            cl.addWidget(label(f"{cr.ico} {cr.name}{pool_tag} · {r_name} · 熟练 Lv.{mlv}", "cardTitle"))
            marks = []
            for fkey in CFG.ALL_CODEX_FORMS:
                short = {"normal": "普通", "giant": "巨型"}.get(fkey) or CFG.TRAIT_SHORT[fkey]
                marks.append(f"{'✅' if fkey in got else '⬜'}{short}")
            cl.addWidget(label("  ".join(marks[:5]), "fileSub"))
            cl.addWidget(label("  ".join(marks[5:]), "fileSub"))
            self.grid.addWidget(card, idx // 2, idx % 2)


class FarmShopDialog(Dialog):
    """农场商店弹窗：金币打通宠物衣橱/染色/道具 + 农田可见装饰（按件独立开关）+ 满级星辉礼盒。"""

    def __init__(self, parent, win, model: FarmModel, on_changed) -> None:
        super().__init__(parent, "农场商店与田园装扮")
        self.win = win
        self.g: PetGrowth = win.pet_growth
        self.model = model
        self.on_changed = on_changed
        self.tab = "pet"
        self.setFixedWidth(590)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("🛒 农场商店 · 萌宠联动与田园装饰", "dialogTitle"))
        head.addStretch(1)
        self.gold_lab = label("", "cardTitle")
        head.addWidget(self.gold_lab)
        lay.addLayout(head)

        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_btns: dict[str, QPushButton] = {}
        for tid, tname in (
            ("pet", "🐾 宠物道具与装扮"),
            ("decor", f"🏡 农田可见装饰 ({len(CFG.FARM_DECORS)}件)"),
            ("prestige", "🌟 星辉荣誉礼盒"),
        ):
            b = QPushButton(tname, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(tid == self.tab)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=tid: self._switch(k))
            tabs.addWidget(b)
            self.tab_btns[tid] = b
        tabs.addStretch(1)
        lay.addLayout(tabs)

        # 染色快捷选择栏（仅在宠物页且需染色时生效）
        self.dye_bar = QFrame(self)
        self.dye_bar.setObjectName("plainCard")
        dl = QHBoxLayout(self.dye_bar)
        dl.setContentsMargins(10, 5, 10, 5)
        dl.setSpacing(6)
        dl.addWidget(label("🎨 染色瓶目标：", "fileSub"))
        self.dye_slot = QComboBox(self.dye_bar)
        for sid, sname in SLOTS:
            self.dye_slot.addItem(sname, sid)
        dl.addWidget(self.dye_slot)
        self.dye_col = QComboBox(self.dye_bar)
        for hx, cname in CFG.FARM_DYE_PALETTE:
            self.dye_col.addItem(f"{cname} ({hx})", hx)
        dl.addWidget(self.dye_col)
        dl.addStretch(1)
        lay.addWidget(self.dye_bar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(320)
        self.box = QWidget()
        self.bl = QVBoxLayout(self.box)
        self.bl.setContentsMargins(6, 6, 6, 6)
        self.bl.setSpacing(6)
        self.scroll.setWidget(self.box)
        lay.addWidget(self.scroll)

        self.msg_lab = label("用农场金币为萌宠添置装扮、染色和道具，或为 3D 农田摆满可见装饰！", "faint", wrap=True)
        lay.addWidget(self.msg_lab)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)
        self._rebuild()

    def _switch(self, tab: str) -> None:
        self.tab = tab
        for k, b in self.tab_btns.items():
            b.setChecked(k == tab)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.bl.count():
            it = self.bl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.gold_lab.setText(CFG.gold_text(self.model.gold))
        self.gold_lab.setStyleSheet(CFG.DEBT_STYLE if self.model.gold < 0 else "")
        self.dye_bar.setVisible(self.tab == "pet")

        if self.tab == "pet":
            for it in CFG.PET_SHOP_ITEMS:
                if it["kind"] == "prestige":
                    continue
                rem = self.model.shop_remaining(it["id"])
                lim_k, lim_cap = it["limit"]
                if it["kind"] == "acc" and self.g.is_unlocked(it["acc_id"]):
                    lim_txt = "已拥有"
                    can = False
                elif lim_k == "day":
                    lim_txt = f"今日剩余 {rem}/{lim_cap}"
                    can = (rem or 0) > 0
                elif lim_k == "week":
                    lim_txt = f"本周剩余 {rem}/{lim_cap}"
                    can = (rem or 0) > 0
                elif lim_k == "once":
                    lim_txt = "限购 1 次" if (rem or 0) > 0 else "已拥有"
                    can = (rem or 0) > 0
                else:
                    lim_txt = "不限购"
                    can = True

                card = QFrame(self.box)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 7, 10, 7)
                col = QVBoxLayout()
                col.setSpacing(2)
                col.addWidget(label(f"{it['ico']} {it['name']}  ·  {it['price']:,} 💰  ({lim_txt})", "cardTitle"))
                col.addWidget(label(it.get("desc", ""), "faint", wrap=True))
                rl.addLayout(col, 1)
                btn = button("购买" if can else "已满", "primary" if can else "",
                             lambda _=False, iid=it["id"]: self._buy_item(iid), 72)
                btn.setEnabled(can and self.model.gold >= it["price"])
                rl.addWidget(btn)
                self.bl.addWidget(card)

        elif self.tab == "decor":
            owned_n = sum(1 for d in CFG.FARM_DECORS if d["id"] in self.model.decor_owned)
            active_n = sum(1 for d in CFG.FARM_DECORS if self.model.is_decor_active(d["id"]))
            self.bl.addWidget(label(
                f"已拥有 {owned_n}/{len(CFG.FARM_DECORS)} 件 · 当前摆出 {active_n} 件 · 每件均可单独「摆出 / 收起」，互不顶替",
                "faint", wrap=True,
            ))
            for d in CFG.FARM_DECORS:
                owned = d["id"] in self.model.decor_owned
                equipped = self.model.is_decor_active(d["id"])
                card = QFrame(self.box)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 7, 10, 7)
                col = QVBoxLayout()
                col.setSpacing(2)
                st_txt = "✅ 已摆出（农田可见）" if equipped else ("📦 已收起" if owned else f"{d['price']:,} 💰")
                col.addWidget(label(f"{d['ico']} {d['name']}  ·  {st_txt}", "cardTitle"))
                if d.get("desc"):
                    col.addWidget(label(d["desc"], "faint", wrap=True))
                rl.addLayout(col, 1)
                if owned:
                    b = button("收起" if equipped else "摆出", "" if equipped else "primary",
                               lambda _=False, did=d["id"]: self._toggle_decor(did), 74)
                else:
                    req_lv = int(d.get("unlock_lv", 1) or 1)
                    locked_lv = self.model.level < req_lv
                    b = button(f"🔒Lv.{req_lv}" if locked_lv else "购买", "" if locked_lv else "primary",
                               lambda _=False, did=d["id"]: self._buy_decor(did), 74)
                    b.setEnabled((not locked_lv) and self.model.gold >= d["price"])
                rl.addWidget(b)
                self.bl.addWidget(card)

        else:
            cost = self.model.prestige_box_cost()
            card = QFrame(self.box)
            card.setObjectName("plainCard")
            vl = QVBoxLayout(card)
            vl.setContentsMargins(14, 12, 14, 12)
            vl.setSpacing(6)
            vl.addWidget(label(f"🌟 当前星辉荣誉：+{self.model.prestige_level}", "dialogTitle"))
            vl.addWidget(label(
                "满级后长期荣誉消耗入口：每开启 1 个星辉赛季礼盒，星辉荣誉 +1、萌宠心情 +10，并在好友拜访你的农场时展示专属星辉徽章！",
                "fileSub", wrap=True,
            ))
            b = button(f"🌟 开启星辉礼盒（{cost:,} 💰）", "primary", lambda: self._buy_item("season_bless"), 210)
            b.setEnabled(self.model.gold >= cost)
            vl.addWidget(b)
            self.bl.addWidget(card)

        self.bl.addStretch(1)

    def _buy_item(self, item_id: str) -> None:
        ok, msg, eff = self.model.buy_shop_item(item_id)
        if not ok:
            self.msg_lab.setText(f"⚠️ {msg}")
            play_game_sfx(self.win, "hurt", 0.5)
            return
        kind = eff.get("kind")
        if kind == "care":
            self.g.care()
            self.g.food = min(100.0, self.g.food + 30.0)
            self.g.joy = min(100.0, self.g.joy + 18.0)
            ups = self.g.add(20)
            msg += f"（宠物饱食+30 心情+18 经验+20{' 升级啦!' if ups else ''}）"
        elif kind == "dye":
            slot = self.dye_slot.currentData()
            col = self.dye_col.currentData()
            if slot and col:
                self.g.set_dye(slot, col)
                msg += f"（已为【{self.dye_slot.currentText()}】染上 {self.dye_col.currentText()}！）"
        elif kind == "ticket":
            self.g.tickets += 1
            msg += f"（当前扭蛋券：{self.g.tickets} 张）"
        elif kind == "pass":
            self.g.pass_pts += 50
            msg += f"（通行证积分 +50，当前 {self.g.pass_pts}）"
        elif kind == "acc":
            aid = eff.get("acc_id", "")
            aname = self.g.unlock_arcade_acc(aid)
            if aname:
                msg += f"（已永久加入衣橱「{aname}」！）"
        elif kind == "prestige":
            self.g.cheer(10.0)
        if hasattr(self.win, "pr_broadcast"):
            self.win.pr_broadcast()
        play_game_sfx(self.win, "coin", 0.8)
        self.msg_lab.setText(msg)
        self.on_changed()
        self._rebuild()

    def _buy_decor(self, decor_id: str) -> None:
        ok, msg = self.model.buy_decor(decor_id)
        play_game_sfx(self.win, "win" if ok else "hurt", 0.75)
        self.msg_lab.setText(msg)
        if ok:
            self.on_changed()
            self._rebuild()

    def _toggle_decor(self, decor_id: str) -> None:
        ok, msg = self.model.toggle_decor(decor_id)
        play_game_sfx(self.win, "click", 0.6)
        self.msg_lab.setText(msg)
        if ok:
            self.on_changed()
            self._rebuild()


class SeasonDialog(Dialog):
    """每周赛季 4 大榜单弹窗（资产增长 / 巨型 / 偷菜王 / 看门王），每周一按 ISO 周自动重置。"""

    def __init__(self, parent, model: FarmModel, p2p: FarmP2PService | None) -> None:
        super().__init__(parent, "农场每周赛季榜")
        self.model = model
        self.p2p = p2p
        self.board = "gold"
        self.setFixedWidth(540)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        wk = CFG.iso_week_key()
        title_now = model.active_season_title()
        lay.addWidget(label(f"🏆 农场每周赛季 · {wk}" + (f" · 当前称号「{title_now}」" if title_now else ""), "dialogTitle"))
        lay.addWidget(label("按 ISO 周每周一自动开启新赛季，在线局域网节点实时汇总（仅供娱乐）；任意榜单前 3 名下周获限定称号 + 🎀 丰收丝带！", "faint", wrap=True))

        row = QHBoxLayout()
        row.setSpacing(5)
        self.btns: dict[str, QPushButton] = {}
        for bid, bname, _desc, _ttl in CFG.SEASON_BOARDS:
            b = QPushButton(bname, self)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(bid == self.board)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=bid: self._pick(k))
            row.addWidget(b)
            self.btns[bid] = b
        lay.addLayout(row)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(280)
        self.box = QWidget()
        self.bl = QVBoxLayout(self.box)
        self.bl.setContentsMargins(6, 6, 6, 6)
        self.bl.setSpacing(6)
        self.scroll.setWidget(self.box)
        lay.addWidget(self.scroll)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)
        self._rebuild()

    def _pick(self, bid: str) -> None:
        self.board = bid
        for k, b in self.btns.items():
            b.setChecked(k == bid)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.bl.count():
            it = self.bl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        spec = CFG.SEASON_BOARD_BY_ID[self.board]
        self.bl.addWidget(label(f"{spec[1]}（{spec[2]} · 前 3 名奖称号「{spec[3]}」）", "section"))
        if self.p2p is not None:
            rows = self.p2p.season_leaderboard(self.board)
            me = self.p2p.adapter.my_id()
        else:
            rows = [self.model.season_entry("me", "我")]
            me = "me"
        medals = ("🥇", "🥈", "🥉")
        for idx, r in enumerate(rows[:20]):
            card = QFrame(self.box)
            card.setObjectName("plainCard")
            rl = QHBoxLayout(card)
            rl.setContentsMargins(10, 6, 10, 6)
            rank_s = medals[idx] if idx < 3 else f"#{idx + 1}"
            me_tag = " (我)" if r.get("pid") == me else ""
            val = int(r.get(self.board, 0))
            unit = " 💰" if self.board == "gold" else (" 株" if self.board == "giant" else " 次")
            rl.addWidget(label(f"{rank_s}  {r.get('nick', '好友')}{me_tag}  ·  农场 Lv.{r.get('lv', 1)}", "cardTitle"), 1)
            rl.addWidget(label(f"{val:,}{unit}", "cardTitle"))
            self.bl.addWidget(card)
        self.bl.addStretch(1)


class CoopOrderDialog(Dialog):
    """办公室每周合作订单弹窗：局域网全员共建同一周目标，达标共享丰厚奖励。"""

    def __init__(self, parent, win, model: FarmModel, p2p: FarmP2PService | None, on_changed) -> None:
        super().__init__(parent, "办公室每周合作订单")
        self.win = win
        self.model = model
        self.p2p = p2p
        self.on_changed = on_changed
        self.my_pid = p2p.adapter.my_id() if p2p is not None else "me"
        self.setFixedWidth(540)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        self.title_lab = label("", "dialogTitle")
        lay.addWidget(self.title_lab)
        lay.addWidget(label(
            "全办公室本周共享同一份订单（仅供娱乐）！提交普通果实即享 1.15× 补贴金币与经验，全员达标后参与者领共享大奖，贡献前 3 名额外 +5,000💰！",
            "faint", wrap=True,
        ))

        self.box = QWidget(self)
        self.bl = QVBoxLayout(self.box)
        self.bl.setContentsMargins(0, 4, 0, 4)
        self.bl.setSpacing(8)
        lay.addWidget(self.box)

        self.msg_lab = label("", "faint", wrap=True)
        lay.addWidget(self.msg_lab)

        foot = QHBoxLayout()
        self.claim_btn = button("🎁 领取全员共享奖励", "primary", self._claim, 160)
        foot.addWidget(self.claim_btn)
        foot.addStretch(1)
        foot.addWidget(button("关闭", "", self.accept, 76))
        lay.addLayout(foot)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.bl.count():
            it = self.bl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        st = self.model.coop_status(self.my_pid)
        rank_s = f" · 我的贡献排第 {st['my_rank']} 名" if st.get("my_rank") else ""
        self.title_lab.setText(f"🤝 {st['title']}（已参与 {max(1, st['contributors'])} 人{rank_s}）")
        for r in st["rows"]:
            cr = CFG.CROP_BY_ID[r["crop"]]
            have = self.model.normal_inv.get(cr.id, 0)
            need = max(0, r["target"] - r["current"])
            card = QFrame(self.box)
            card.setObjectName("plainCard")
            vl = QVBoxLayout(card)
            vl.setContentsMargins(12, 8, 12, 8)
            vl.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(label(f"{cr.ico} {cr.name} · 进度 {r['current']}/{r['target']}（我已提交 {r['mine']} · 仓库有 {have}）", "cardTitle"), 1)
            give_n = min(have, need)
            btn = button(f"提交 ×{give_n}" if give_n > 0 else ("已达标" if need == 0 else "缺货"),
                         "primary" if give_n > 0 else "",
                         lambda _=False, c=cr.id, q=give_n: self._submit(c, q), 92)
            btn.setEnabled(give_n > 0)
            top.addWidget(btn)
            vl.addLayout(top)
            bar = QProgressBar(card)
            bar.setObjectName("fileProgress")
            bar.setFixedHeight(8)
            bar.setRange(0, max(1, r["target"]))
            bar.setValue(r["current"])
            bar.setTextVisible(False)
            vl.addWidget(bar)
            self.bl.addWidget(card)

        self.claim_btn.setEnabled(st["can_claim"])
        if st["claimed"]:
            self.claim_btn.setText("✅ 本周奖励已领")
        elif st["all_done"] and st["my_total"] <= 0:
            self.claim_btn.setText("需参与贡献后领奖")
        else:
            self.claim_btn.setText(f"🎁 领奖 (+{st['reward_gold']:,}💰 +{st['reward_tickets']}券)")

    def _submit(self, crop_id: str, qty: int) -> None:
        before_done = self.model.coop_status(self.my_pid)["all_done"]
        ok, msg, info = self.model.contribute_coop(self.my_pid, crop_id, qty)
        self.msg_lab.setText(msg)
        if not ok:
            play_game_sfx(self.win, "hurt", 0.5)
            return
        after_done = self.model.coop_status(self.my_pid)["all_done"]
        if self.p2p is not None:
            self.p2p.broadcast_coop_contrib(info["week"], info["my_map"], completed_now=(after_done and not before_done))
        play_game_sfx(self.win, "win" if (after_done and not before_done) else "coin", 0.8)
        self.on_changed()
        self._rebuild()

    def _claim(self) -> None:
        ok, msg, info = self.model.claim_coop_reward(self.my_pid)
        self.msg_lab.setText(msg)
        if ok:
            g = getattr(self.win, "pet_growth", None)
            if g is not None:
                g.pass_pts += int(info.get("pass_pts", 0))
            play_game_sfx(self.win, "fever", 0.85)
            self.on_changed()
            self._rebuild()
        else:
            play_game_sfx(self.win, "hurt", 0.5)


class ActivityLogDialog(Dialog):
    """农场动态日志弹窗：记录来访/被偷/抓贼/丰收，每条好友记录均带「🏃 回访」直达按钮。"""

    def __init__(self, parent, model: FarmModel, p2p: FarmP2PService | None, on_visit) -> None:
        super().__init__(parent, "农场动态日志")
        self.on_visit = on_visit
        self.setFixedWidth(540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        lay.addWidget(label("📜 农场动态日志（最近 80 条 · 支持一键回访）", "dialogTitle"))

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(330)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(6, 6, 6, 6)
        bl.setSpacing(5)

        logs = list(reversed(model.activity_log))
        if not logs:
            bl.addWidget(label("还没有农场动态，快去种菜或拜访在线好友农场吧~", "faint"))
        else:
            for e in logs:
                card = QFrame(box)
                card.setObjectName("plainCard")
                rl = QHBoxLayout(card)
                rl.setContentsMargins(10, 6, 10, 6)
                t_str = time.strftime("%m-%d %H:%M", time.localtime(float(e.get("ts", 0) or 0)))
                rl.addWidget(label(f"[{t_str}] {e.get('t', '')}", "fileSub", wrap=True), 1)
                pid = e.get("pid") or ""
                if pid and p2p is not None:
                    online = p2p.adapter.is_peer_online(pid)
                    b = button("🏃 回访" if online else "已打烊", "primary" if online else "",
                               lambda _=False, p=pid: self._visit(p), 74)
                    b.setEnabled(online)
                    rl.addWidget(b)
                bl.addWidget(card)
        bl.addStretch(1)
        scroll.setWidget(box)
        lay.addWidget(scroll)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)

    def _visit(self, peer_id: str) -> None:
        self.accept()
        self.on_visit(peer_id)


class AchievementsDialog(Dialog):
    """12 项农场专属成就弹窗。"""

    def __init__(self, parent, model: FarmModel) -> None:
        super().__init__(parent, "农场成就墙")
        self.setFixedWidth(540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        rows = model.achievement_progress()
        done_n = sum(1 for r in rows if r["done"])
        lay.addWidget(label(f"🏅 农场成就墙 · 已达成 {done_n}/{len(rows)}", "dialogTitle"))

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(340)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(6, 6, 6, 6)
        bl.setSpacing(6)
        for r in rows:
            card = QFrame(box)
            card.setObjectName("plainCard")
            rl = QHBoxLayout(card)
            rl.setContentsMargins(10, 6, 10, 6)
            col = QVBoxLayout()
            col.setSpacing(2)
            st = f"✅ 已达成 ({r['date']})" if r["done"] else f"进度 {r['cur']}/{r['target']}"
            col.addWidget(label(f"{r['ico']} {r['name']}  ·  {st}", "cardTitle"))
            col.addWidget(label(f"{r['desc']}  ·  奖励 +{r['reward']:,} 💰", "faint"))
            rl.addLayout(col, 1)
            bl.addWidget(card)
        bl.addStretch(1)
        scroll.setWidget(box)
        lay.addWidget(scroll)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)


FARM_AA_OPTIONS: tuple[tuple[str, str], ...] = (
    ("auto", "自动（默认）"),
    ("smaa", "SMAA"),
    ("off", "关闭"),
)

# 4.6.4：画质档位与远景移轴开关
FARM_QUALITY_OPTIONS: tuple[tuple[str, str], ...] = (
    ("high", "高（默认）"),
    ("medium", "中"),
    ("low", "低"),
)
FARM_TILT_OPTIONS: tuple[tuple[bool, str], ...] = (
    (True, "开启（默认）"),
    (False, "关闭"),
)


class FarmSettingsDialog(Dialog):
    """3D 农场设置弹窗：抗锯齿切换（fun['farm_aa']）与显卡/抗锯齿/MSAA 诊断信息。"""

    def __init__(self, parent, win, canvas=None) -> None:
        super().__init__(parent, "农场设置")
        self.win = win
        self.canvas = canvas
        self.setFixedWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(label("⚙️ 3D 农场设置", "dialogTitle"))

        # ---- 抗锯齿设置卡片
        aa_card = QFrame(self)
        aa_card.setObjectName("plainCard")
        al = QVBoxLayout(aa_card)
        al.setContentsMargins(12, 10, 12, 10)
        al.setSpacing(6)

        aa_row = QHBoxLayout()
        aa_row.addWidget(label("抗锯齿", "cardTitle"))
        aa_row.addStretch(1)
        self.aa_combo = QComboBox(self)
        cur_aa = get_farm_aa(win)
        cur_idx = 0
        for idx, (val, text) in enumerate(FARM_AA_OPTIONS):
            self.aa_combo.addItem(text, val)
            if val == cur_aa:
                cur_idx = idx
        self.aa_combo.setCurrentIndex(cur_idx)
        self.aa_combo.currentIndexChanged.connect(self._on_aa_changed)
        aa_row.addWidget(self.aa_combo)
        al.addLayout(aa_row)

        self.aa_hint = label(
            "修改后重新打开农场生效（个别电脑画面闪烁时可改成 SMAA 或关闭；自动模式下显卡支持用 MSAA，否则用 SMAA）。",
            "faint", wrap=True,
        )
        al.addWidget(self.aa_hint)
        lay.addWidget(aa_card)

        # ---- 画质与移轴卡片（4.6.4）
        q_card = QFrame(self)
        q_card.setObjectName("plainCard")
        ql = QVBoxLayout(q_card)
        ql.setContentsMargins(12, 10, 12, 10)
        ql.setSpacing(6)

        q_row = QHBoxLayout()
        q_row.addWidget(label("画质", "cardTitle"))
        q_row.addStretch(1)
        self.quality_combo = QComboBox(self)
        cur_q = get_farm_quality(win)
        for idx, (val, text) in enumerate(FARM_QUALITY_OPTIONS):
            self.quality_combo.addItem(text, val)
            if val == cur_q:
                self.quality_combo.setCurrentIndex(idx)
        self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        q_row.addWidget(self.quality_combo)
        ql.addLayout(q_row)

        t_row = QHBoxLayout()
        t_row.addWidget(label("远景移轴虚化", "cardTitle"))
        t_row.addStretch(1)
        self.tilt_combo = QComboBox(self)
        cur_t = get_farm_tilt(win)
        for idx, (val, text) in enumerate(FARM_TILT_OPTIONS):
            self.tilt_combo.addItem(text, val)
            if val == cur_t:
                self.tilt_combo.setCurrentIndex(idx)
        self.tilt_combo.currentIndexChanged.connect(self._on_tilt_changed)
        t_row.addWidget(self.tilt_combo)
        ql.addLayout(t_row)

        self.q_hint = label(
            "修改后重新打开农场生效。电脑较卡时可改成「中」或「低」：低档会关掉泛光、环境反射和移轴；"
            "移轴只会轻轻虚化画面最顶上的远景天边。",
            "faint", wrap=True,
        )
        ql.addWidget(self.q_hint)
        lay.addWidget(q_card)

        # ---- 诊断信息卡片
        diag_card = QFrame(self)
        diag_card.setObjectName("plainCard")
        dl = QVBoxLayout(diag_card)
        dl.setContentsMargins(12, 10, 12, 10)
        dl.setSpacing(6)
        dl.addWidget(label("渲染诊断信息", "cardTitle"))

        diag_row = QHBoxLayout()
        diag_row.setSpacing(8)
        self.diag_lab = label("", "fileSub", wrap=True)
        diag_row.addWidget(self.diag_lab, 1)
        self.btn_copy_diag = button("📋 复制诊断信息", "", self._copy_diag)
        diag_row.addWidget(self.btn_copy_diag)
        dl.addLayout(diag_row)

        self.copy_hint = label("", "faint", wrap=True)
        dl.addWidget(self.copy_hint)
        lay.addWidget(diag_card)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("关闭", "primary", self.accept, 80))
        lay.addLayout(foot)

        self._refresh_diag()
        if canvas is not None and hasattr(canvas, "diag_updated") and hasattr(canvas.diag_updated, "connect"):
            try:
                canvas.diag_updated.connect(self._refresh_diag)
            except Exception:                           # noqa: BLE001
                pass

    def _current_diag(self) -> dict:
        d = getattr(self.canvas, "render_diag", None)
        return dict(d) if isinstance(d, dict) else {"gpu": "未知", "aa": "未知", "samples": 0}

    def _current_scale(self) -> float:
        sc = getattr(self.canvas, "_scale", None)
        if isinstance(sc, (int, float)) and sc > 0:
            return float(sc)
        fun = getattr(self.win, "fun", None)
        if isinstance(fun, dict):
            try:
                return float(fun.get("game_scale", 1.0) or 1.0)
            except (TypeError, ValueError):
                return 1.0
        return 1.0

    def _refresh_diag(self, *_args) -> None:
        self.diag_lab.setText(format_farm_diag_line(self._current_diag()))

    def _on_aa_changed(self, idx: int) -> None:
        raw = FARM_AA_OPTIONS[idx][0] if 0 <= idx < len(FARM_AA_OPTIONS) else self.aa_combo.currentData()
        val = clean_farm_aa(raw)
        label_txt = FARM_AA_OPTIONS[idx][1] if 0 <= idx < len(FARM_AA_OPTIONS) else str(val)
        if hasattr(self.win, "set_fun") and callable(self.win.set_fun):
            self.win.set_fun("farm_aa", val)
        else:
            fun = getattr(self.win, "fun", None)
            if isinstance(fun, dict):
                fun["farm_aa"] = val
        if hasattr(self.win, "save_account") and callable(self.win.save_account):
            try:
                self.win.save_account()
            except Exception:                           # noqa: BLE001
                pass
        self.aa_hint.setText(
            f"✅ 已保存抗锯齿设置（{label_txt}），重新打开农场后生效。"
        )

    def _save_fun(self, key: str, val) -> None:
        if hasattr(self.win, "set_fun") and callable(self.win.set_fun):
            self.win.set_fun(key, val)
        else:
            fun = getattr(self.win, "fun", None)
            if isinstance(fun, dict):
                fun[key] = val
        if hasattr(self.win, "save_account") and callable(self.win.save_account):
            try:
                self.win.save_account()
            except Exception:                           # noqa: BLE001
                pass

    def _on_quality_changed(self, idx: int) -> None:
        raw = FARM_QUALITY_OPTIONS[idx][0] if 0 <= idx < len(FARM_QUALITY_OPTIONS) else self.quality_combo.currentData()
        val = clean_farm_quality(raw)
        self._save_fun("farm_quality", val)
        txt = dict(FARM_QUALITY_OPTIONS).get(val, val)
        self.q_hint.setText(f"✅ 已保存画质设置（{txt}），重新打开农场后生效。")

    def _on_tilt_changed(self, idx: int) -> None:
        val = FARM_TILT_OPTIONS[idx][0] if 0 <= idx < len(FARM_TILT_OPTIONS) else bool(self.tilt_combo.currentData())
        self._save_fun("farm_tilt", bool(val))
        self.q_hint.setText(f"✅ 已{'开启' if val else '关闭'}远景移轴虚化，重新打开农场后生效。")

    def diagnostic_text(self) -> str:
        return format_farm_diag_copy(
            self._current_diag(),
            aa_setting=get_farm_aa(self.win),
            scale=self._current_scale(),
        )

    def _copy_diag(self) -> None:
        txt = self.diagnostic_text()
        try:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(txt)
        except Exception:                               # noqa: BLE001
            pass
        self.copy_hint.setText("✅ 已复制诊断信息到剪贴板，可直接发给开发者排查")
