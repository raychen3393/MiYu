"""
「🌱 萌宠小农场」3D 卡通画布（Qt WebEngine + Three.js stroked-toon，按需懒加载）。
  · 对农场主窗口暴露的接口与 2D 画布完全一致（3 个信号 + update / trigger_plot_fx / trigger_chase_fx /
    start_idle / stop_timers + visit_snap / selected_plot / my_pet_info），主窗口逻辑零改动
  · 画面状态由 farm_scene3d.scene_state() 生成后推给本地网页；网页只能经 console 白名单消息回传
  · 安全锁：无痕配置（不落盘缓存 / Cookie / 本地存储）、拦截一切非本地请求、只允许加载 assets/farm3d 下的文件、
    禁止跳转 / 弹窗 / 剪贴板 / 右键菜单
  · 功耗：空闲 1 Hz 刷新状态、网页端交互时 30 FPS、隐藏或老板键时网页渲染完全停止
  · 任何一步失败（缺 WebEngine、无 WebGL、显卡上下文丢失、10 秒未就绪）都在原位自动切回 2D 画布，
    并记住本机 3D 不可用，下次直接用 2D
"""
from __future__ import annotations

import importlib.util
import os
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QStackedLayout, QWidget

from ..theme import is_dark
from ..ui import resource_path
from ..version import VERSION
from .farm_scene3d import (
    BRIDGE_PREFIX, active_unlocked, dumps_state, parse_bridge_message, quick_action, scene_state, shown_plots,
)

BOOT_TIMEOUT_MS = 25_000
READY_GRACE_MS = 10_000


def farm3d_dir() -> str:
    return os.path.normcase(os.path.abspath(resource_path("assets", "farm3d")))


def farm3d_available(win=None) -> tuple[bool, str]:
    """能否启用 3D 画面：(是否可用, 不可用原因)。只做文件与模块探测，不加载 WebEngine。"""
    if os.environ.get("MIYU_FARM_2D") == "1":
        return False, "环境变量要求 2D"
    fun = getattr(win, "fun", None)
    if isinstance(fun, dict):
        if fun.get("farm_3d") is False:
            return False, "已在设置中关闭"
        # 换了新版本就给 3D 重新试一次的机会：旧版（如 4.4.3 冷启动超时）记下的「本机不支持」不再永久锁死 2D
        if fun.get("farm_3d_failed") and fun.get("farm_3d_failed_ver") != VERSION:
            fun.pop("farm_3d_failed", None)
            fun["farm_3d_failed_ver"] = VERSION
        if fun.get("farm_3d_failed"):
            return False, "本机上次 3D 启动失败"
    base = farm3d_dir()
    if not (os.path.isfile(os.path.join(base, "index.html")) and os.path.isfile(os.path.join(base, "farm3d.bundle.js"))):
        return False, "缺少 3D 画面资源"
    try:
        if importlib.util.find_spec("PySide6.QtWebEngineWidgets") is None:
            return False, "未安装 Qt WebEngine"
    except (ImportError, ValueError):
        return False, "未安装 Qt WebEngine"
    return True, ""


# ---------------------------------------------------------------- WebEngine 相关类（首次使用时才导入）
_WE: dict = {}


def _webengine():
    if _WE:
        return _WE
    os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)   # 不允许外部调试端口接入农场页面
    from PySide6.QtCore import QUrl
    from PySide6.QtWebEngineCore import (
        QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView

    allowed_dir = farm3d_dir()

    def _inside(local: str) -> bool:
        p = os.path.normcase(os.path.abspath(local))
        return p == allowed_dir or p.startswith(allowed_dir + os.sep)

    class _Blocker(QWebEngineUrlRequestInterceptor):
        """只放行 assets/farm3d 下的本地文件与内存数据，其它请求（含一切网络）直接拦截。"""

        def interceptRequest(self, info) -> None:  # noqa: N802 (Qt 命名)
            url = info.requestUrl()
            scheme = url.scheme().lower()
            if scheme in ("data", "blob"):
                return
            if scheme == "file" and _inside(url.toLocalFile()):
                return
            info.block(True)

    class _LockedPage(QWebEnginePage):
        def __init__(self, profile, on_message, home: str, parent=None) -> None:
            super().__init__(profile, parent)
            self._on_message = on_message
            self._home = os.path.normcase(os.path.abspath(home))
            self._loaded = False

        def acceptNavigationRequest(self, url, _type, is_main_frame) -> bool:  # noqa: N802
            # 只允许首次加载宿主页，之后任何跳转（含刷新到别处、拖入文件、链接）一律拒绝
            if is_main_frame and not self._loaded and url.isLocalFile() and \
                    os.path.normcase(os.path.abspath(url.toLocalFile())) == self._home:
                self._loaded = True
                return True
            return False

        def createWindow(self, _type):  # noqa: N802
            return None

        def javaScriptConsoleMessage(self, _level, message, _line, _source) -> None:  # noqa: N802
            if isinstance(message, str) and message.startswith(BRIDGE_PREFIX):
                self._on_message(message)

    profile = QWebEngineProfile(QApplication.instance())      # 无存储名 = 无痕配置，随程序退出释放
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
    try:
        profile.setSpellCheckEnabled(False)
    except AttributeError:
        pass
    blocker = _Blocker(profile)
    profile.setUrlRequestInterceptor(blocker)
    WA = QWebEngineSettings.WebAttribute
    settings = profile.settings()
    for name, on in (
        ("JavascriptCanOpenWindows", False), ("JavascriptCanAccessClipboard", False), ("JavascriptCanPaste", False),
        ("LocalStorageEnabled", False), ("LocalContentCanAccessRemoteUrls", False), ("LocalContentCanAccessFileUrls", True),
        ("PluginsEnabled", False), ("WebGLEnabled", True), ("Accelerated2dCanvasEnabled", True), ("ErrorPageEnabled", False),
        ("FullScreenSupportEnabled", False), ("ScreenCaptureEnabled", False), ("PdfViewerEnabled", False),
        ("NavigateOnDropEnabled", False), ("ShowScrollBars", False), ("AutoLoadIconsForPage", False),
        ("DnsPrefetchEnabled", False), ("HyperlinkAuditingEnabled", False), ("XSSAuditingEnabled", True),
    ):
        attr = getattr(WA, name, None)
        if attr is not None:
            try:
                settings.setAttribute(attr, on)
            except Exception:                               # noqa: BLE001
                pass
    _WE.update({"QUrl": QUrl, "View": QWebEngineView, "Page": _LockedPage, "profile": profile, "blocker": blocker})
    return _WE


# ---------------------------------------------------------------- 画布容器
class FarmStage3D(QWidget):
    """3D 农场画布容器：内含 WebEngine 视图，失败时原位换成 2D 画布（同一容器、同一缩放）。"""
    plot_clicked = Signal(int)
    plot_hovered = Signal(int)
    quick_action_clicked = Signal(str)
    fell_back = Signal(str)

    W, H = 680, 436

    def __init__(self, model, win, fallback_factory, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self.win = win
        self._fallback_factory = fallback_factory
        self._visit_snap: dict | None = None
        self._selected: int | None = None
        self._my_pet: dict = {"species": "cat", "name": "萌宠", "level": 1}
        self.hover_plot = -1
        self._scale_v = 1.0
        self._view = None
        self._fallback = None
        self.fallback_reason = ""
        self._ready = False
        self._queue: list[str] = []
        self._last_json = ""
        self._running = False

        self._lay = QStackedLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self.setFixedSize(self.W, self.H)

        self._idle_timer = QTimer(self)                 # 空闲 1 Hz：刷新倒计时 / 运行时钟
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._on_idle_tick)
        self._push_timer = QTimer(self)                 # 合并同一轮事件里的多次 update()
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(0)
        self._push_timer.timeout.connect(self._push_state)
        self._boot_timer = QTimer(self)
        self._boot_timer.setSingleShot(True)
        self._boot_timer.setInterval(BOOT_TIMEOUT_MS)
        self._boot_timer.timeout.connect(lambda: self._fall_back("3D 画面启动超时（下次打开会自动重试）", remember=False))

        try:
            we = _webengine()
            home_path = os.path.join(farm3d_dir(), "index.html")
            home = we["QUrl"].fromLocalFile(home_path)
            view = we["View"](self)
            page = we["Page"](we["profile"], self._on_bridge, home_path, view)
            view.setPage(page)
            try:
                page.setBackgroundColor(self.palette().window().color())
            except Exception:                           # noqa: BLE001
                pass
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            view.setAcceptDrops(False)
            view.loadFinished.connect(self._on_loaded)
            self._lay.addWidget(view)
            self._view = view
            self._boot_timer.start()
            view.setUrl(home)
        except Exception as e:                          # noqa: BLE001
            self._fall_back(f"3D 画面初始化失败：{e}")

    # ------------------------------------------------------------ 与 2D 画布一致的属性
    @property
    def visit_snap(self):
        return self._visit_snap

    @visit_snap.setter
    def visit_snap(self, v) -> None:
        self._visit_snap = v
        if self._fallback is not None:
            self._fallback.visit_snap = v

    @property
    def selected_plot(self):
        return self._selected

    @selected_plot.setter
    def selected_plot(self, v) -> None:
        self._selected = v
        if self._fallback is not None:
            self._fallback.selected_plot = v

    @property
    def my_pet_info(self) -> dict:
        return self._my_pet

    @my_pet_info.setter
    def my_pet_info(self, v: dict) -> None:
        self._my_pet = v if isinstance(v, dict) else self._my_pet
        if self._fallback is not None:
            self._fallback.my_pet_info = self._my_pet

    @property
    def _scale(self) -> float:
        return self._scale_v

    @_scale.setter
    def _scale(self, v: float) -> None:
        self._scale_v = float(v)
        if self._fallback is not None:
            self._fallback._scale = self._scale_v

    @property
    def is_3d(self) -> bool:
        return self._fallback is None and self._view is not None

    # ------------------------------------------------------------ 与 2D 画布一致的方法
    def update(self, *args) -> None:  # noqa: D401 (保持 QWidget.update 签名)
        QWidget.update(self, *args)
        if self._fallback is not None:
            self._fallback.update()
        elif self._view is not None and not self._push_timer.isActive():
            self._push_timer.start()

    def start_idle(self) -> None:
        if self._fallback is not None:
            self._fallback.start_idle()
            return
        self._running = True
        if not self._idle_timer.isActive():
            self._idle_timer.start()
        self._js("window.MIYU3D&&MIYU3D.setMode('run')")

    def stop_timers(self) -> None:
        if self._fallback is not None:
            self._fallback.stop_timers()
            return
        self._running = False
        self._idle_timer.stop()
        self._js("window.MIYU3D&&MIYU3D.setMode('paused')")

    def trigger_plot_fx(self, idx: int, text: str, col: str = "#FFD43B", *, burst: bool = False, big: bool = False) -> None:
        if self._fallback is not None:
            self._fallback.trigger_plot_fx(idx, text, col, burst=burst, big=big)
            return
        payload = dumps_state({"i": int(idx), "text": str(text)[:40], "col": str(col)[:9], "burst": bool(burst), "big": bool(big)})
        self._js(f"window.MIYU3D&&MIYU3D.fx({payload})", queue=True)

    def trigger_chase_fx(self, guard_species: str, guard_name: str, thief_nick: str, fine: int) -> None:
        if self._fallback is not None:
            self._fallback.trigger_chase_fx(guard_species, guard_name, thief_nick, fine)
            return
        payload = dumps_state({
            "sp": str(guard_species or "cat")[:16], "gname": str(guard_name or "守护宠")[:10],
            "thief": str(thief_nick or "小偷")[:10], "fine": max(0, int(fine or 0)),
            "host": self._visit_snap is None,        # 在自家画面 = 我的萌宠抓到别人；拜访中 = 我去偷被抓
        })
        self._js(f"window.MIYU3D&&MIYU3D.chase({payload})", queue=True)

    # ------------------------------------------------------------ 内部：状态推送与消息
    def _js(self, code: str, *, queue: bool = False) -> None:
        if self._view is None or self._fallback is not None:
            return
        if not self._ready:
            if queue and len(self._queue) < 32:
                self._queue.append(code)
            return
        try:
            self._view.page().runJavaScript(code)
        except Exception:                               # noqa: BLE001
            pass

    def _on_loaded(self, ok: bool) -> None:
        if not ok:
            self._fall_back("3D 画面页面加载失败", remember=False)
            return
        if not self._ready and self._boot_timer.isActive():
            self._boot_timer.start(READY_GRACE_MS)      # 页面已加载完，再给 WebGL 初始化与环境光烘焙充足宽限
        self._push_state(force=True)

    def _on_idle_tick(self) -> None:
        self.model.check_runtime_clock()
        self._push_state()

    def _push_state(self, force: bool = False) -> None:
        if self._view is None or self._fallback is not None:
            return
        try:
            sel = self._selected if isinstance(self._selected, int) else -1
            state = scene_state(self.model, self._visit_snap, self._my_pet, now=time.time(),
                                hover=self.hover_plot, selected=sel, dark=is_dark())
            js = dumps_state(state)
        except Exception as e:                          # noqa: BLE001
            self._fall_back(f"3D 画面状态生成失败：{e}")
            return
        if js == self._last_json and not force:
            return
        self._last_json = js
        try:
            self._view.page().runJavaScript(f"window.MIYU3D&&MIYU3D.apply({js})")
        except Exception:                               # noqa: BLE001
            pass

    def _on_bridge(self, raw: str) -> None:
        msg = parse_bridge_message(raw)
        if msg is None or self._fallback is not None:
            return
        kind = msg["t"]
        if kind == "ready":
            if not self._ready:
                self._ready = True
                self._boot_timer.stop()
                queued, self._queue = self._queue, []
                for code in queued:
                    self._js(code)
                self._js("window.MIYU3D&&MIYU3D.setMode('%s')" % ("run" if self._running else "paused"))
        elif kind == "error":
            if not self._ready:
                self._fall_back(f"3D 画面出错：{msg['msg']}")
        elif kind == "lost":
            self._fall_back("显卡渲染上下文丢失")
        elif kind == "hover":
            i = msg["i"]
            n_show = shown_plots(active_unlocked(self.model, self._visit_snap))
            i = i if i < n_show else -1
            if i != self.hover_plot:
                self.hover_plot = i
                self.plot_hovered.emit(i)
                self._push_state()
        elif kind == "click":
            i = msg["i"]
            if i < shown_plots(active_unlocked(self.model, self._visit_snap)):
                self.selected_plot = i
                self.plot_clicked.emit(i)
                self.update()
        elif kind == "quick":
            q = quick_action(self.model, self._visit_snap, time.time(), self.model.remaining_daily_steal_total())
            if q and not q["disabled"] and q["act"] == msg["act"]:
                self.quick_action_clicked.emit(q["act"])
        elif kind == "wheel":
            tools = getattr(self.window(), "_arcade_tools", None)
            if isinstance(tools, dict) and callable(tools.get("apply_scale")):
                nxt = round((self._scale_v + 0.05 * msg["d"]) * 20) / 20.0
                tools["apply_scale"](nxt, resize_win=True)

    # ------------------------------------------------------------ 原位切回 2D
    def _fall_back(self, reason: str, *, remember: bool = True) -> None:
        if self._fallback is not None:
            return
        self.fallback_reason = str(reason)
        self._boot_timer.stop()
        self._idle_timer.stop()
        self._push_timer.stop()
        fun = getattr(self.win, "fun", None)
        if remember and isinstance(fun, dict):
            fun["farm_3d_failed_ver"] = VERSION
            fun["farm_3d_failed"] = True               # 仅硬件/初始化不可恢复失败才记住，避免冷启动慢一次就锁死 2D
        c = self._fallback_factory(self.model, self)
        c.setMinimumSize(0, 0)
        c.setMaximumSize(16777215, 16777215)
        c._scale = self._scale_v
        c.visit_snap = self._visit_snap
        c.selected_plot = self._selected
        c.my_pet_info = self._my_pet
        c.plot_clicked.connect(self.plot_clicked.emit)
        c.plot_hovered.connect(self.plot_hovered.emit)
        c.quick_action_clicked.connect(self.quick_action_clicked.emit)
        self._fallback = c
        self._lay.addWidget(c)
        self._lay.setCurrentWidget(c)
        view, self._view = self._view, None
        if view is not None:
            self._lay.removeWidget(view)
            view.deleteLater()
        if self._running:
            c.start_idle()
        c.update()
        self.fell_back.emit(self.fallback_reason)
