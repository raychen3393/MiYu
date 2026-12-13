# -*- mode: python ; coding: utf-8 -*-
"""
密语 MiYu 精简打包配置:
  · 剔除纯 2D/2.5D QPainter 绘制完全用不到的 opengl32sw.dll(~20MB)、QtNetwork/TLS、Direct2D、SVG/TIFF 等冗余二进制
  · 移除不存在的 QtMultimedia 隐藏导入报错，排除 tkinter/unittest 等无关标准库
  · 体积直降 10+ MB，单文件冷启动解压更快
  · 装了 PySide6-WebEngine（Qt 6.12 起从 Addons 拆出单独发包）时自动带上萌宠小农场 3D 画面需要的模块；没装时打开农场会显示提示面板与重试按钮
"""
import importlib.util

try:
    _HAS_WE = importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
except (ImportError, ValueError):
    _HAS_WE = False
# 3D 画面依赖 Qt WebEngine，它需要 QtNetwork / QtQml / QtQuick / QtOpenGL / QtPrintSupport / QtWebChannel
_WE_NEEDS = (
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtPrintSupport",
)
_WE_IMPORTS = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
    "PySide6.QtNetwork", "PySide6.QtPrintSupport", "PySide6.QtPositioning",
] if _HAS_WE else []

_DROP_BINS = (
    "opengl32sw.dll",
    "qt6svg.dll",
    "qdirect2d.dll",
    "qtiff.dll",
    "qsvg.dll",
    "qsvgicon.dll",
    "qicns.dll",
    "qtga.dll",
    "qwbmp.dll",
    "qtuiotouchplugin.dll",
    "qnetworklistmanager.dll",
    "qopensslbackend.dll",
    "qschannelbackend.dll",
    "qcertonlybackend.dll",
)
if not _HAS_WE:
    _DROP_BINS = _DROP_BINS + ("qt6network.dll",)

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets", "assets")],
    hiddenimports=[
        "concurrent.futures.thread",
        "miyu.arcade",
        "miyu.arcade_common",
        "miyu.arcade_common.determinism",
        "miyu.arcade_common.replay",
        "miyu.arcade_common.mutators",
        "miyu.arcade_common.leaderboard",
        "miyu.arcade_common.vfx",
        "miyu.merge",
        "miyu.merge.merge_config",
        "miyu.merge.merge_sim",
        "miyu.merge.merge_view",
        "miyu.merge.merge_dialogs",
        "miyu.cloud_core",
        "miyu.cloud",
        "miyu.cloud.cloud_view",
        "miyu.cloud.cloud_dialogs",
        "miyu.farm",
        "miyu.farm.farm_config",
        "miyu.farm.farm_model",
        "miyu.farm.farm_social",
        "miyu.farm.farm_season",
        "miyu.farm.farm_p2p",
        "miyu.farm.farm_dialogs",
        "miyu.farm.farm_widget",
        "miyu.farm.farm_scene3d",
        "miyu.farm.farm_canvas3d",
        "miyu.window.farm",
        "miyu.garden",
        "miyu.garden.garden_config",
        "miyu.garden.garden_model",
        "miyu.garden.garden_p2p",
        "miyu.garden.garden_scene",
        "miyu.garden.garden_canvas3d",
        "miyu.garden.garden_window",
        "miyu.window.garden",
        "miyu.liar",
        "miyu.liar.rules",
        "miyu.liar.bots",
        "miyu.liar.rank",
        "miyu.liar.client",
        "miyu.liar.canvas3d",
        "miyu.liar.window",
        "miyu.window.liar",
        "miyu.window.liar_rank",
        "miyu.window.arcade_net",
        "miyu.petmerge",
        "miyu.petpass",
        "miyu.petphoto",
        "miyu.titles",
    ] + _WE_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[m for m in [
        "tkinter", "_tkinter", "unittest", "pydoc", "doctest", "pdb", "xmlrpc",
        "ftplib", "imaplib", "poplib", "smtplib", "nntplib", "telnetlib", "turtle",
        "PySide6.QtNetwork", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
        "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
        "PySide6.QtSql", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
        "PySide6.QtPrintSupport", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    ] if not (_HAS_WE and m in _WE_NEEDS)],
    noarchive=False,
    optimize=0,
)

# 精准剔除未使用的重型 Qt 二进制与非必要插件
a.binaries = [
    item for item in a.binaries
    if not any(item[0].lower().replace("/", "\\").endswith(drop) for drop in _DROP_BINS)
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MiYu",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # UPX 压缩 Qt WebEngine 的大体积 DLL / 子进程容易导致启动失败，统一跳过
    upx_exclude=["Qt6WebEngineCore.dll", "QtWebEngineProcess.exe", "Qt6Quick.dll", "Qt6Qml.dll", "Qt6WebChannel.dll"],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["assets/icon.ico"],
)
