"""
「🍺 萌宠骗子酒馆」第一人称 3D 酒馆画布（Qt WebEngine + Three.js，按需懒加载）。
  · 仅允许加载 assets/liar3d/ 下的本地离线资源，拦截一切外网请求，无痕不落盘
  · 网页只能通过 console 白名单（LIAR3D: + JSON）发回玩家操作（出牌/喊骗子/表情/退出）
  · 任何一步失败（缺 WebEngine、无 WebGL、上下文丢失、启动超时）自动平滑退回 2D 牌桌
  · 纯状态构造与桥接解析逻辑不依赖 Qt，方便单元测试直接校验
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

from . import rules as R

BRIDGE_PREFIX = "LIAR3D:"
BOOT_TIMEOUT_MS = 20_000

LOG_FMT_ROULETTE = {
    "play": lambda c, e: f"🂠 {c.nick(e.get('by'))} 扣了 {e.get('n')} 张",
    "trust": lambda c, e: f"👌 {c.nick(e.get('by'))} 选择相信",
    "liar": lambda c, e: f"🚨 {c.nick(e.get('by'))}：骗子！",
    "reveal": lambda c, e: ("🃏 翻开：" + " ".join(R.CARD_NAME.get(x, "?") for x in e.get("cards") or [])
                            + (" → 有假牌" if e.get("lie") else " → 全是真的")),
    "drink": lambda c, e: (f"🔫 {c.nick(e.get('by'))} 扣下第 {e.get('n')} 枪："
                           + ("💥 砰！中弹出局！" if e.get("chili") else "咔哒，空弹")),
    "auto": lambda c, e: f"⏳ {c.nick(e.get('by'))} 超时托管",
    "leave": lambda c, e: f"🚪 {c.nick(e.get('by'))} 离开了",
}


def liar3d_dir() -> str:
    from ..ui import resource_path
    return os.path.normcase(os.path.abspath(resource_path("assets", "liar3d")))


def liar3d_available(win=None) -> tuple[bool, str]:
    """探测 3D 酒馆离线资源与 QtWebEngine 是否就绪（不加载 WebEngine）。"""
    qt_mod = sys.modules.get("PySide6.QtWidgets")
    if qt_mod is not None and "fakeqt" in str(getattr(qt_mod, "__file__", "")).lower():
        return False, "测试桩环境"
    base = liar3d_dir()
    if not (os.path.isfile(os.path.join(base, "index.html")) and os.path.isfile(os.path.join(base, "liar3d.bundle.js"))):
        return False, "缺少 3D 酒馆资源"
    try:
        if importlib.util.find_spec("PySide6.QtWebEngineWidgets") is None:
            return False, "未安装 Qt WebEngine"
    except (ImportError, ValueError):
        return False, "未安装 Qt WebEngine"
    return True, ""


def dumps_liar_state(st: dict) -> str:
    """将状态对象安全序列化为可注入 JS 的 JSON（转义特殊字符）。"""
    return (
        json.dumps(st, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def parse_liar_bridge(raw: str) -> dict | None:
    """严格白名单解析网页回传消息，拒绝一切未定义指令或越界参数。"""
    if not isinstance(raw, str) or len(raw) > 2048 or not raw.startswith(BRIDGE_PREFIX):
        return None
    try:
        d = json.loads(raw[len(BRIDGE_PREFIX):])
    except Exception:                                       # noqa: BLE001
        return None
    if not isinstance(d, dict):
        return None
    t = d.get("t")
    if t in ("ready", "lost", "liar", "quit"):
        return {"t": t}
    if t == "error":
        return {"t": "error", "msg": str(d.get("msg") or "error")[:200]}
    if t == "play":
        c = d.get("c")
        if (isinstance(c, list) and 1 <= len(c) <= R.MAX_PLAY
                and all(type(i) is int and 0 <= i < R.HAND for i in c)
                and len(set(c)) == len(c)):
            return {"t": "play", "c": sorted(c)}
        return None
    if t == "emote":
        e = d.get("e")
        if type(e) is int and 0 <= e < len(R.EMOTES):
            return {"t": "emote", "e": e}
        return None
    return None


def liar_scene_state(c, now: float, *, muted: bool = False) -> dict:
    """从 LiarClient 构造发给 3D 酒馆网页的脱敏画面状态（严禁泄露他人暗牌）。"""
    me = c.me
    alive = me in c.alive
    my_turn = c.phase == "play" and c.turn == me and alive
    has_cards = bool(c.hand)

    if not alive and c.phase != "over":
        hint = "你已中弹出局，观战看大家继续吹牛…"
    elif c.phase == "play":
        if my_turn:
            if not has_cards:
                hint = "你手里没牌了，只能喊骗子！"
            elif c.last:
                hint = f"轮到你！{c.nick(c.last.get('by'))} 扣了 {c.last.get('n')} 张说是 {R.CARD_NAME.get(c.table, c.table)}，信就选牌跟出，不信就喊骗子"
            else:
                hint = f"轮到你先出！选 1~3 张扣下去，声称都是 {R.CARD_NAME.get(c.table, c.table)}（可以骗人）"
        else:
            hint = f"等 {c.nick(c.turn)} 出牌…"
    elif c.phase == "reveal":
        hint = "正在翻开牌面检验真假…"
    elif c.phase == "drink":
        hint = "正在进行左轮轮盘惩罚…"
    else:
        hint = "本局已结束"

    # 按自己为起点顺时针排座（确保自己在镜头前，对手按顺时针落座）
    order = list(c.seats)
    if me in order:
        k = order.index(me)
        order = order[k:] + order[:k]

    seats = []
    for pid in order:
        pet = c.pet(pid) if hasattr(c, "pet") else {}
        seats.append({
            "id": pid,
            "nick": c.nick(pid),
            "alive": pid in c.alive,
            "gone": pid in c.gone,
            "cards": int(c.cards.get(pid, 0)),
            "drunk": int(c.drunk.get(pid, 0)),
            "pet": pet if isinstance(pet, dict) else {},
        })

    rev = None
    if isinstance(c.rev, dict):
        rev = {
            "by": c.rev.get("by"),
            "byNick": c.nick(c.rev.get("by")),
            "caller": c.rev.get("caller"),
            "callerNick": c.nick(c.rev.get("caller")),
            "cards": list(c.rev.get("cards") or []),
            "lie": bool(c.rev.get("lie")),
            "loser": c.rev.get("loser"),
            "t": c.rev.get("t") or c.table,
        }

    drink = None
    if isinstance(c.drink, dict):
        drink = {
            "who": c.drink.get("who"),
            "whoNick": c.nick(c.drink.get("who")),
            "n": int(c.drink.get("n") or 1),
            "chili": bool(c.drink.get("chili")),
        }

    logs = []
    for e in (c.log or [])[-40:]:
        kind = e.get("k")
        if kind == "round":
            logs.append({"kind": "round", "text": f"—— 第 {e.get('r')} 轮 · 桌牌 {R.CARD_NAME.get(e.get('t'), e.get('t'))} ——"})
        elif kind in LOG_FMT_ROULETTE:
            try:
                logs.append({"kind": kind, "text": LOG_FMT_ROULETTE[kind](c, e)})
            except Exception:                               # noqa: BLE001
                pass

    total = {"play": c.s.get("think", 30), "reveal": R.REVEAL_SECS, "drink": R.DRINK_SECS}.get(c.phase, 1)
    return {
        "gid": c.gid,
        "v": c.version,
        "me": me,
        "meAlive": alive,
        "phase": c.phase,
        "round": c.round,
        "table": c.table,
        "left": round(c.phase_left(now), 1),
        "total": total,
        "turn": c.turn,
        "last": dict(c.last) if isinstance(c.last, dict) else None,
        "hand": list(c.hand or []),
        "seats": seats,
        "rev": rev,
        "drink": drink,
        "emo": list(c.emo or []),
        "logs": logs,
        "logCount": len(c.log or []),
        "hint": hint,
        "emotes": list(R.EMOTES),
        "muted": bool(muted),
    }


_WE_CACHE = None


def _webengine():
    """按需导入 PySide6.QtWebEngine 并初始化只读本地沙箱配置。"""
    global _WE_CACHE
    if _WE_CACHE is not None:
        return _WE_CACHE
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtWebEngineCore import (
        QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView

    base = liar3d_dir()

    def _allowed(url: QUrl) -> bool:
        if not url.isLocalFile():
            return False
        p = os.path.normcase(os.path.abspath(url.toLocalFile()))
        return p == base or p.startswith(base + os.sep)

    class _Interceptor(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info) -> None:
            if not _allowed(info.requestUrl()):
                info.block(True)

    class _Page(QWebEnginePage):
        def __init__(self, profile, on_msg, home_path: str, parent=None) -> None:
            super().__init__(profile, parent)
            self._on_msg = on_msg
            self._home = os.path.normcase(os.path.abspath(home_path))

        def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:
            return url.isLocalFile() and os.path.normcase(os.path.abspath(url.toLocalFile())) == self._home

        def createWindow(self, _wtype):
            return None

        def javaScriptConsoleMessage(self, _level, message, _line, _src) -> None:
            if isinstance(message, str) and message.startswith(BRIDGE_PREFIX):
                self._on_msg(message)

    prof = QWebEngineProfile()                              # 无名 profile = 无痕不落盘
    prof.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
    prof.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
    ic = _Interceptor(prof)
    prof.setUrlRequestInterceptor(ic)
    s = prof.settings()
    s.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
    s.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
    s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
    s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
    s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, False)
    s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, False)

    _WE_CACHE = {"QUrl": QUrl, "QColor": QColor, "View": QWebEngineView, "Page": _Page, "profile": prof, "ic": ic}
    return _WE_CACHE


def create_liar_3d_stage(win, parent=None):
    """创建第一人称 3D 酒馆舞台控件（失败返回 None，由调用方自动用 2D 牌桌）。"""
    ok, _why = liar3d_available(win)
    if not ok:
        return None
    from PySide6.QtCore import Qt, QTimer, Signal
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from ..farm.farm_canvas3d import get_farm_aa

    class Liar3DStage(QWidget):
        play_requested = Signal(list)
        liar_requested = Signal()
        emote_requested = Signal(int)
        quit_requested = Signal()
        fell_back = Signal(str)

        def __init__(self, host_win, p=None) -> None:
            super().__init__(p)
            self._win = host_win
            self._ready = False
            self._failed = False
            self._pending_json: str | None = None
            self._last_json = ""
            self._view = None

            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)

            self._boot_timer = QTimer(self)
            self._boot_timer.setSingleShot(True)
            self._boot_timer.setInterval(BOOT_TIMEOUT_MS)
            self._boot_timer.timeout.connect(lambda: self._fail("3D 酒馆启动超时"))

            try:
                we = _webengine()
                home_path = os.path.join(liar3d_dir(), "index.html")
                url = we["QUrl"].fromLocalFile(home_path)
                if hasattr(url, "setQuery"):
                    url.setQuery(f"aa={get_farm_aa(host_win)}")
                view = we["View"](self)
                page = we["Page"](we["profile"], self._on_bridge, home_path, view)
                view.setPage(page)
                try:
                    page.setBackgroundColor(we["QColor"]("#0c0706"))
                except Exception:                           # noqa: BLE001
                    pass
                view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
                view.setAcceptDrops(False)
                view.loadFinished.connect(self._on_loaded)
                lay.addWidget(view, 1)
                self._view = view
                self._boot_timer.start()
                view.setUrl(url)
            except Exception as e:                          # noqa: BLE001
                self._fail(f"3D 酒馆初始化失败：{e}")

        def _on_loaded(self, ok_load: bool) -> None:
            if not ok_load and not self._ready:
                self._fail("3D 酒馆页面加载失败")

        def _on_bridge(self, raw: str) -> None:
            msg = parse_liar_bridge(raw)
            if not msg or self._failed:
                return
            t = msg["t"]
            if t == "ready":
                self._ready = True
                self._boot_timer.stop()
                if self._pending_json is not None:
                    js = self._pending_json
                    self._pending_json = None
                    self._run_js(f"window.LIAR3D&&LIAR3D.apply({js})")
            elif t in ("error", "lost"):
                self._fail(msg.get("msg") or "3D 酒馆渲染中断")
            elif t == "play":
                self.play_requested.emit(msg["c"])
            elif t == "liar":
                self.liar_requested.emit()
            elif t == "emote":
                self.emote_requested.emit(msg["e"])
            elif t == "quit":
                self.quit_requested.emit()

        def _fail(self, reason: str) -> None:
            if self._failed:
                return
            self._failed = True
            self._boot_timer.stop()
            self.fell_back.emit(reason)

        def _run_js(self, code: str) -> None:
            if self._view is not None and not self._failed:
                try:
                    self._view.page().runJavaScript(code)
                except Exception:                           # noqa: BLE001
                    pass

        def push_state(self, st: dict) -> None:
            if self._failed:
                return
            js = dumps_liar_state(st)
            if js == self._last_json:
                return
            self._last_json = js
            if self._ready:
                self._run_js(f"window.LIAR3D&&LIAR3D.apply({js})")
            else:
                self._pending_json = js

        def set_paused(self, paused: bool) -> None:
            if self._ready and not self._failed:
                self._run_js(f"window.LIAR3D&&LIAR3D.setMode({'paused' if paused else 'run'!r})")

        def reset_cache(self) -> None:
            self._last_json = ""

    return Liar3DStage(win, parent)
