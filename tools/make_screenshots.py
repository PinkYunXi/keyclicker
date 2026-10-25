"""生成 README 用的界面截图（无需显示器）。

用法（在仓库根目录）：
    python tools/make_screenshots.py

说明：
  · 使用 Qt 的 offscreen 平台，不会弹出窗口；
  · 使用临时目录做 %APPDATA% 和配置文件，**不会读取/覆盖你本机的真实配置**；
  · 截图里的任务都是示例数据（ctrl+f9 / space / f5…），没有个人信息；
  · 输出：docs/screenshot.png（深色）、docs/screenshot-light.png（浅色）。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# 必须在 import keyclicker 之前隔离配置，避免碰到真实用户目录
_TMP = tempfile.mkdtemp(prefix="keyclicker_shot_")
os.environ["APPDATA"] = _TMP
os.environ["KEYCLICKER_CONFIG"] = os.path.join(_TMP, "clicker_config.json")

from PyQt6.QtGui import QFont, QFontDatabase  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402


def _load_system_fonts() -> None:
    """offscreen 平台默认只带极少字体；Windows 上手动加载中文字体。"""
    if os.name != "nt":
        return
    wins = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("msyh.ttc", "msyhbd.ttc", "consola.ttf", "segoeui.ttf",
                 "seguisym.ttf", "seguiemj.ttf"):
        path = os.path.join(wins, name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)


def build_window(app: QApplication, kc):
    win = kc.MainWindow()
    panel = win.panels[0]
    tasks = [
        kc.ClickTask("ctrl+f9", 50),
        kc.ClickTask("space", 120),
        kc.TimerTask(["f5", "1", "2", "enter"], 0, 30, 200,
                     window_match="记事本"),
        kc.TimerTask(["a", "b"], 1, 0, 500,
                     window_match="计算器", window_mode="exact"),
    ]
    panel.page.tasks.extend(tasks)
    panel._rebuild_rows()
    tasks[0].start()
    tasks[1].start()
    tasks[1].toggle_pause()
    tasks[2].start()
    time.sleep(0.3)
    tasks[2]._window_blocked = True
    panel._refresh_rows()
    panel._refresh_stats()
    win.resize(1280, 860)
    win.show()
    app.processEvents()
    win.show_status("就绪   ·   配置自动保存", 60000)
    return win, panel, tasks


def main() -> int:
    # QFontDatabase 必须在 QApplication 之后使用，否则 offscreen 下会崩
    app = QApplication([])
    _load_system_fonts()
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(13)
    app.setFont(font)

    import keyclicker as kc  # noqa: E402  （配置环境变量已就绪）

    real_send = kc.send_keys
    kc.send_keys = lambda keys, hold_ms=20: True   # 截图时绝不真的发按键
    win = panel = None
    tasks = []
    try:
        win, panel, tasks = build_window(app, kc)
        docs = os.path.join(ROOT, "docs")
        os.makedirs(docs, exist_ok=True)
        outputs = []
        for theme, filename in (("dark", "screenshot.png"),
                                ("light", "screenshot-light.png")):
            win.set_theme(theme)
            app.processEvents()
            time.sleep(0.08)
            panel._refresh_rows()
            panel._refresh_stats()
            path = os.path.join(docs, filename)
            if not win.grab().save(path):
                raise RuntimeError(f"截图保存失败：{path}")
            outputs.append(path)
        for path in outputs:
            print(path)
        return 0
    finally:
        try:
            for task in tasks:
                task.stop()
            if win is not None:
                win.close()
        finally:
            kc.send_keys = real_send
            shutil.rmtree(_TMP, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
