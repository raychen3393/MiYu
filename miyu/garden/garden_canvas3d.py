"""
「🌸 萌宠花园岛」3D 画布（Qt WebEngine + Three.js，按需懒加载）。
  · 只允许加载 assets/garden3d/ 下的本地离线资源，拦截一切外网请求，无痕不落盘
  · 网页只能通过 console 白名单（GARDEN3D: + JSON）发回玩家操作，由 garden_scene.parse_bridge 逐字段校验
  · 任何一步失败（缺 WebEngine、无 WebGL、上下文丢失、启动超时）都发出 fell_back 信号，窗口换成提示面板
"""
from __future__ import annotations

import importlib.util
import os
import sys

from .garden_scene import dumps, parse_bridge

BOOT_TIMEOUT_MS = 25_000


def garden3d_dir() -> str:
    from ..ui import resource_path
    return os.path.normcase(os.path.abspath(resource_path("assets", "garden3d")))


def garden3d_available(win=None) -> tuple[bool, str]:
    """探测 3D 花园离线资源与 QtWebEngine 是否就绪（不加载 WebEngine）。"""
    qt_mod = sys.modules.get("PySide6.QtWidgets")
    if qt_mod is not None and "fakeqt" in str(getattr(qt_mod, "__file__", "")).lower():
        return False, "测试桩环境"
    base = garden3d_dir()
    if not (os.path.isfile(os.path.join(base, "index.html")) and os.path.isfile(os.path.join(base, "garden3d.bundle.js"))):
        return False, "缺少 3D 花园资源（打包时需要 Node.js 18 以上）"
    try:
        if importlib.util.find_spec("PySide6.QtWebEngineWidgets") is None:
            return False, "未安装 Qt WebEngine"
    except (ImportError, ValueError):
        return False, "未安装 Qt WebEngine"
    return True, ""


def garden_query(aa: str = "auto", quality: str = "high") -> str:
    parts = [f"aa={aa if aa in ('auto', 'smaa', 'off') else 'auto'}"]
    if quality in ("medium", "low"):
        parts.append(f"q={quality}")
    return "&".join(parts)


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

    base = garden3d_dir()

    def _allowed(url) -> bool:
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
            if isinstance(message, str) and message.startswith("GARDEN3D:"):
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


def create_garden_stage(win, parent=None):
    """创建 3D 花园舞台控件（不可用时返回 None，由窗口显示提示面板）。"""
    ok, _why = garden3d_available(win)
    if not ok:
        return None
    from PySide6.QtCore import Qt, QTimer, Signal
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from ..farm.farm_canvas3d import get_farm_aa, get_farm_quality

    class Garden3DStage(QWidget):
        act_requested = Signal(dict)
        move_requested = Signal(dict)
        emote_requested = Signal(int)
        ready = Signal()
        fell_back = Signal(str)

        def __init__(self, host_win, p=None) -> None:
            super().__init__(p)
            self._ready = False
            self._failed = False
            self._pending: list[str] = []
            self._last_state = ""
            self._last_peers = ""
            self._view = None
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            self._boot_timer = QTimer(self)
            self._boot_timer.setSingleShot(True)
            self._boot_timer.setInterval(BOOT_TIMEOUT_MS)
            self._boot_timer.timeout.connect(lambda: self._fail("3D 花园启动超时"))
            try:
                we = _webengine()
                home = os.path.join(garden3d_dir(), "index.html")
                url = we["QUrl"].fromLocalFile(home)
                if hasattr(url, "setQuery"):
                    url.setQuery(garden_query(get_farm_aa(host_win), get_farm_quality(host_win)))
                view = we["View"](self)
                page = we["Page"](we["profile"], self._on_bridge, home, view)
                view.setPage(page)
                try:
                    page.setBackgroundColor(we["QColor"]("#cfe8ff"))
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
                QTimer.singleShot(0, lambda: self._fail(f"3D 花园初始化失败：{e}"))

        def _on_loaded(self, ok_load: bool) -> None:
            if not ok_load and not self._ready:
                self._fail("3D 花园页面加载失败")

        def _on_bridge(self, raw: str) -> None:
            msg = parse_bridge(raw)
            if not msg or self._failed:
                return
            t = msg["t"]
            if t == "ready":
                self._ready = True
                self._boot_timer.stop()
                for js in self._pending:
                    self._run(js)
                self._pending.clear()
                self.ready.emit()
            elif t in ("error", "lost"):
                if not self._ready or t == "lost":
                    self._fail(msg.get("msg") or "3D 花园渲染中断")
            elif t == "move":
                self.move_requested.emit(msg)
            elif t == "emote":
                self.emote_requested.emit(msg["e"])
            elif t == "act":
                self.act_requested.emit(msg)

        def _fail(self, reason: str) -> None:
            if self._failed:
                return
            self._failed = True
            self._boot_timer.stop()
            self.fell_back.emit(reason)

        def _run(self, code: str) -> None:
            if self._view is not None and not self._failed:
                try:
                    self._view.page().runJavaScript(code)
                except Exception:                           # noqa: BLE001
                    pass

        def _call(self, code: str) -> None:
            if self._failed:
                return
            if self._ready:
                self._run(code)
            else:
                self._pending.append(code)

        def push_state(self, st: dict, force: bool = False) -> None:
            js = dumps(st)
            if js == self._last_state and not force:
                return
            self._last_state = js
            if not self._ready:
                self._pending = [c for c in self._pending if not c.startswith("window.GARDEN3D&&GARDEN3D.apply(")]
            self._call(f"window.GARDEN3D&&GARDEN3D.apply({js})")

        def push_peers(self, peers: list) -> None:
            js = dumps(peers)
            if js == self._last_peers:
                return
            self._last_peers = js
            if self._ready:
                self._run(f"window.GARDEN3D&&GARDEN3D.peers({js})")

        def toast(self, text: str, tone: str = "") -> None:
            self._call(f"window.GARDEN3D&&GARDEN3D.toast({dumps(str(text))},{dumps(str(tone))})")

        def fx(self, e: dict) -> None:
            if self._ready:
                self._run(f"window.GARDEN3D&&GARDEN3D.fx({dumps(e)})")

        def emote(self, pid: str, e: int) -> None:
            if self._ready:
                self._run(f"window.GARDEN3D&&GARDEN3D.emote({dumps(pid)},{int(e)})")

        def set_paused(self, paused: bool) -> None:
            if self._ready:
                self._run(f"window.GARDEN3D&&GARDEN3D.setMode({dumps('paused' if paused else 'run')})")

    return Garden3DStage(win, parent)
