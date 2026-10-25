# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 便携目录版（onedir / 推荐在受限环境使用）。

与单文件版 KeyClicker.spec 的区别：
  · 产物是 dist/KeyClicker/ 文件夹，运行时不再解包到 %TEMP%，
    因此不会出现单文件版的 "Could not create temporary directory!"；
  · 杀软 / 安全策略对"自解压单文件 exe"更敏感，目录版通常更容易通过；
  · 体积更大，但压缩成 zip 后分发即可（Release 同时提供两者）。

用法：
    python -m PyInstaller --noconfirm KeyClicker-portable.spec
"""

_DROP_BINARIES = (
    "opengl32sw.dll",
    "libegl.dll",
    "libglesv2.dll",
    "d3dcompiler_",
    "/translations/",
    "/imageformats/",
    "/iconengines/",
    "/styles/",
    "/generic/",
    "/assetimporters/",
    "/sceneparsers/",
    "/geometryloaders/",
    "/renderers/",
    "/multimedia/",
    "/networkinformation/",
    "/position/",
    "/sensors/",
    "/sqldrivers/",
    "/texttospeech/",
    "/tls/",
    "/webview/",
    "/qmltooling/",
)

_EXCLUDES = [
    "tkinter", "_tkinter",
    "unittest", "doctest", "pydoc", "pydoc_data", "difflib", "lib2to3",
    "distutils", "setuptools", "pkg_resources", "pip", "wheel",
    "sqlite3", "xml", "xmlrpc", "html", "email", "http", "urllib",
    "asyncio", "concurrent", "curses", "idlelib", "test",
    "ssl", "_ssl",
    "numpy", "PIL", "pytest", "matplotlib", "IPython",
    "PyQt6.QtNetwork", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtSql",
    "PyQt6.QtSvg", "PyQt6.QtSvgWidgets", "PyQt6.QtPrintSupport", "PyQt6.QtDBus",
    "PyQt6.QtOpenGL", "PyQt6.QtOpenGLWidgets", "PyQt6.QtXml", "PyQt6.QtTest",
]


def _trim(toc, patterns):
    """按关键字过滤 TOC 列表（兼容三元组与纯字符串两种写法）。"""
    kept = []
    for entry in toc:
        name = entry[0] if isinstance(entry, (tuple, list)) else entry
        low = str(name).replace("\\", "/").lower()
        if any(p in low for p in patterns):
            continue
        kept.append(entry)
    return kept


a = Analysis(
    ["keyclicker.py"],
    pathex=[],
    binaries=[],
    datas=[("logo.png", ".")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=_EXCLUDES,
    noarchive=False,
    optimize=2,
)

a.binaries = _trim(a.binaries, _DROP_BINARIES)
a.datas = _trim(a.datas, ("/translations/",))

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KeyClicker",
    icon="logo.ico",
    version="version_info.txt",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="KeyClicker",
)
