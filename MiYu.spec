# -*- mode: python ; coding: utf-8 -*-
"""
密语 MiYu 精简打包配置:
  · 剔除纯 2D/2.5D QPainter 绘制完全用不到的 opengl32sw.dll(~20MB)、QtNetwork/TLS、Direct2D、SVG/TIFF 等冗余二进制
  · 移除不存在的 QtMultimedia 隐藏导入报错，排除 tkinter/unittest 等无关标准库
  · 体积直降 10+ MB，单文件冷启动解压更快
"""

_DROP_BINS = (
    "opengl32sw.dll",
    "qt6network.dll",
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
        "miyu.td",
        "miyu.td.td_config",
        "miyu.td.td_sim",
        "miyu.td.td_view",
        "miyu.td.td_dialogs",
        "miyu.pvz",
        "miyu.pvz.pvz_config",
        "miyu.pvz.pvz_sim",
        "miyu.pvz.pvz_view",
        "miyu.pvz.pvz_dialogs",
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
        "miyu.farm.farm_p2p",
        "miyu.farm.farm_dialogs",
        "miyu.farm.farm_widget",
        "miyu.window.farm",
        "miyu.window.arcade_net",
        "miyu.pettd",
        "miyu.petpvz",
        "miyu.petmerge",
        "miyu.petpass",
        "miyu.petphoto",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "_tkinter", "unittest", "pydoc", "doctest", "pdb", "xmlrpc",
        "ftplib", "imaplib", "poplib", "smtplib", "nntplib", "telnetlib", "turtle",
        "PySide6.QtNetwork", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
        "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
        "PySide6.QtSql", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
        "PySide6.QtPrintSupport", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    ],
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
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["assets/icon.ico"],
)
