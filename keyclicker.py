"""键盘连点器 —— PyQt6 重构版

功能：
  · 连点模式：按固定间隔持续发送指定按键，支持 ctrl+f9 这类组合键
  · 定时序列：倒计时结束后依次发送一串按键，可循环触发
  · 多配置页：多套互不干扰的任务，配置自动保存（原子写入）
  · 按键录入：连点按键与定时序列都能"按下即录入"，无需手写键名
  · 窗口锁定：仅当前台窗口标题匹配时才发送按键
  · 双主题：GitHub Primer 风格浅色 / 深色，一键切换并记忆
  · 全局热键：Ctrl+` 开始/停止当前页，F6 全部停止（紧急停止）
  · 便携配置：默认把配置写在 exe 同目录，整个文件夹拷走即可，换电脑不丢

运行：
    python keyclicker.py

依赖：
    pip install PyQt6 keyboard

注意：
    keyboard 库在部分游戏/管理员权限窗口中需要以管理员身份运行才能生效。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from string import Template

__version__ = "1.3.0"
__all__ = [
    "main", "parse_keys", "normalize_key", "is_valid_key", "validate_keys",
    "send_keys", "hold_ms_for", "make_qss", "repolish",
    "current_theme", "set_current_theme",
    "system_theme", "resolve_config_path", "ensure_config_dir",
    "migrate_legacy_config",
    "foreground_window_title", "foreground_process_name",
    "foreground_window_is_self", "match_window",
    "list_window_titles", "app_icon", "install_focus_clearer",
    "ClickTask", "TimerTask", "Page", "KeyRecorder", "KeyCaptureDialog",
    "SequenceEditor", "TaskRow", "GlyphButton", "ElidedLabel",
    "RoundedItemDelegate", "ThemedComboBox", "WindowCombo", "PagePanel",
    "MainWindow", "stop_tasks", "summarize_sequence",
]

try:
    from PyQt6.QtCore import (
        Qt, QEvent, QTimer, QSize, QRectF, QPointF, pyqtSignal, QObject,
    )
    from PyQt6.QtGui import (
        QColor, QFont, QIcon, QIntValidator, QPainter, QPainterPath, QPen,
        QPixmap,
    )
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, QPushButton, QLineEdit,
        QComboBox, QScrollArea, QFrame, QVBoxLayout, QHBoxLayout, QDialog,
        QMessageBox, QSizePolicy, QStackedWidget, QInputDialog, QMenu,
        QAbstractItemView, QAbstractSpinBox, QStyledItemDelegate, QStyle,
    )

    import keyboard
except ImportError as e:
    msg = (f"缺少依赖库，程序无法启动：\n{e}\n\n"
           "请先安装依赖：\n    pip install PyQt6 keyboard\n\n"
           "若 keyboard 库报权限错误，请尝试以管理员身份运行。")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "键盘连点器", 0x10)
    except Exception:
        print(msg, file=sys.stderr)
    sys.exit(1)


# ══════════════════════════════════════════════════════════
#  主题（GitHub Primer 色板）
# ══════════════════════════════════════════════════════════
# 所有颜色都集中在这里，界面控件一律不写死颜色，只设置动态属性，
# 由 make_qss() 生成的样式表按属性选择器上色 —— 这样切换主题时
# 只要重新 setStyleSheet 一次，整个窗口立刻换肤。
THEMES = {
    "light": {
        "canvas": "#f4f7fa",
        "canvas_subtle": "#ffffff",
        "canvas_inset": "#f1f5f9",
        "border": "#d0d7de",
        "border_muted": "#e8edf2",
        "fg": "#1f2328",
        "fg_muted": "#59636e",
        "fg_subtle": "#818b98",
        "accent": "#0969da",
        "success": "#1a7f37",
        "success_emphasis": "#1f883d",
        "danger": "#cf222e",
        "danger_emphasis": "#cf222e",
        "attention": "#9a6700",
        "done": "#8250df",
        "btn_bg": "#ffffff",
        "btn_hover": "#f1f5f9",
        "btn_active": "#e8eef5",
        "btn_fg": "#24292f",
        "on_emphasis": "#ffffff",
        # 序列 / 定时参数面板底色：浅色下用淡蓝底，与白色卡片明显区分
        "seq_bg": "#eef5ff",
        "seq_border": "#d8e8ff",
        # 实线强调边框：序列区 / 「点击设置序列」按钮用它，保证"看得见"
        "seq_border_strong": "#7aaeff",
        "seq_fg": "#0550ae",
        "field_bg": "#ffffff",
        "field_hover": "#f4f7fa",
        "tooltip_bg": "#1f2328",
        "tooltip_fg": "#ffffff",
        # ── v1.3.0 现代风新增令牌（全部必须与深色主题互不相同） ──
        "header_from": "#f4f7fa",
        "header_to": "#ffffff",
        "accent_hover": "#0757ba",
        "accent_soft": "#e8f1ff",
        "row_hover": "#eef4fb",
        "success_soft": "#dafbe1",
        "attention_soft": "#fff6e5",
        "danger_soft": "#fdecec",
        "kbd_bg": "#f7f9fc",
        "kbd_border": "#e1e7ee",
        "empty_fg": "#98a2b3",
        "divider": "#edf1f5",
        "badge_bg": "#f3f6fa",
        "badge_fg": "#59636e",
        # ── 清风设置页布局令牌 ──
        "content_bg": "#f4f7fa",
        "sidebar_bg": "#ffffff",
        "card_bg": "#ffffff",
        "row_bg": "#f8fafc",
        "card_border": "#e3e8ee",
        "nav_selected_bg": "#e8f1ff",
        "nav_selected_fg": "#0969da",
        "nav_hover_bg": "#f4f7fa",
        "page_title_fg": "#1f2328",
    },
    "dark": {
        "canvas": "#0d1117",
        "canvas_subtle": "#161b22",
        "canvas_inset": "#010409",
        "border": "#30363d",
        "border_muted": "#21262d",
        "fg": "#e6edf3",
        "fg_muted": "#8b949e",
        "fg_subtle": "#6e7681",
        "accent": "#2f81f7",
        "success": "#3fb950",
        "success_emphasis": "#238636",
        "danger": "#f85149",
        "danger_emphasis": "#da3633",
        "attention": "#d29922",
        "done": "#a371f7",
        "btn_bg": "#21262d",
        "btn_hover": "#30363d",
        "btn_active": "#282e33",
        "btn_fg": "#c9d1d9",
        "on_emphasis": "#ffffff",
        # 序列 / 定时参数面板底色：深色下用蓝黑底，与 #161b22 卡片明显区分
        "seq_bg": "#132339",
        "seq_border": "#1f4b7a",
        "seq_border_strong": "#388bfd",
        "seq_fg": "#79c0ff",
        "field_bg": "#0d1117",
        "field_hover": "#30363d",
        "tooltip_bg": "#161b22",
        "tooltip_fg": "#e6edf3",
        # ── v1.3.0 现代风新增令牌（全部必须与浅色主题互不相同） ──
        "header_from": "#161b22",
        "header_to": "#0d1117",
        "accent_hover": "#1f6feb",
        "accent_soft": "#132339",
        "row_hover": "#1c2128",
        "success_soft": "#0f2a1a",
        "attention_soft": "#3a2a0a",
        "danger_soft": "#3d1418",
        "kbd_bg": "#0d1117",
        "kbd_border": "#30363d",
        "empty_fg": "#6e7681",
        "divider": "#21262d",
        "badge_bg": "#0d1117",
        "badge_fg": "#8b949e",
        # ── 清风设置页布局令牌 ──
        "content_bg": "#0d1117",
        "sidebar_bg": "#161b22",
        "card_bg": "#161b22",
        "row_bg": "#0d1117",
        "card_border": "#30363d",
        "nav_selected_bg": "#1b2a44",
        "nav_selected_fg": "#79c0ff",
        "nav_hover_bg": "#1c2128",
        "page_title_fg": "#e6edf3",
    },
}

THEME_NAMES = ("light", "dark")
DEFAULT_THEME = "dark"
THEME_LABELS = {"light": "浅色", "dark": "深色"}

FONT_MAIN = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

APP_NAME = "键盘连点器"
CONFIG_VERSION = 2
# 「抓取当前窗口」的倒数秒数：点击按钮时前台是本程序自己，
# 必须等用户切到目标窗口后再读前台窗口，否则永远抓到自己。
GRAB_COUNTDOWN_SEC = 3

# v1.3.0：界面刷新与配置保存的节流参数
POLL_ACTIVE_MS = 100      # 有任务在运行时：进度数字每 100ms 刷新一次
POLL_IDLE_MS = 1000       # 空闲时：每秒检查一次即可，减少唤醒
SAVE_DEBOUNCE_MS = 250    # 配置改动合并到一次原子写入，避免频繁落盘

# 当前主题（模块级，make_qss() 不带参数时用它）
_current_theme = DEFAULT_THEME


def normalize_theme(name) -> str:
    """把任意输入归一化为合法主题名；无法识别时回退到当前主题。"""
    if isinstance(name, str):
        key = name.strip().lower()
        if key in THEMES:
            return key
    return _current_theme


def current_theme() -> str:
    """当前主题名（"light" / "dark"）。"""
    return _current_theme


def set_current_theme(name: str) -> str:
    """设置当前主题；非法名字保持不变。返回生效后的主题名。"""
    global _current_theme
    if isinstance(name, str) and name.strip().lower() in THEMES:
        _current_theme = name.strip().lower()
    return _current_theme


def system_theme() -> str:
    """读取系统"应用模式"设置，返回 "light" / "dark"；读取失败默认深色。

    只读注册表 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize
    的 AppsUseLightTheme（1 = 浅色，0 = 深色）。winreg 延迟导入，非 Windows 直接回退。
    """
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        try:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        finally:
            winreg.CloseKey(key)
        return "light" if int(value) == 1 else "dark"
    except Exception:
        return DEFAULT_THEME


def repolish(widget) -> None:
    """动态属性改变后重新计算样式（含子控件），使属性选择器立即生效。"""
    try:
        targets = [widget]
        try:
            targets.extend(widget.findChildren(QWidget))
        except Exception:
            pass
        for w in targets:
            st = w.style()
            if st is None:
                continue
            st.unpolish(w)
            st.polish(w)
        widget.update()
    except Exception:
        pass


class _FocusClearer(QObject):
    """点窗口空白处时，让输入框失去焦点。

    不这么做的话，QSS 的聚焦边框（以及编辑框光标）会一直挂在最后一个
    输入框上，看上去像"多出来一个框"。装在 QApplication 上做全局过滤：
    鼠标按下时，如果落点不是输入类控件，就把同一窗口内当前聚焦的输入框
    clearFocus()。
    """

    _INPUTS = (QLineEdit, QComboBox, QAbstractSpinBox, QAbstractItemView)

    @classmethod
    def _is_input(cls, widget) -> bool:
        node = widget
        for _ in range(6):
            if node is None:
                return False
            if isinstance(node, cls._INPUTS):
                return True
            try:
                node = node.parent()
            except Exception:
                return False
        return False

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
                if not self._is_input(obj):
                    focus = QApplication.focusWidget()
                    if (focus is not None and self._is_input(focus)
                            and focus.window() is obj.window()):
                        focus.clearFocus()
        except Exception:
            pass
        return False


_focus_clearer = None


def install_focus_clearer(app=None) -> bool:
    """给应用安装"点空白处失焦"过滤器；重复调用不会重复安装。"""
    global _focus_clearer
    if app is None:
        app = QApplication.instance()
    if app is None:
        return False
    try:
        if _focus_clearer is not None and _focus_clearer.parent() is app:
            return True
        _focus_clearer = _FocusClearer(app)
        app.installEventFilter(_focus_clearer)
        return True
    except Exception:
        return False


def _resource_path(name: str) -> str:
    """随程序分发的资源文件路径（源码运行取脚本目录，exe 取解包目录）。"""
    base = getattr(sys, "_MEIPASS", None) or _app_dir()
    return os.path.join(base, name)


def app_icon() -> QIcon:
    """程序图标（logo.png）。找不到文件时返回空图标，不影响运行。"""
    for name in ("logo.png", os.path.join("docs", "logo.png")):
        try:
            path = _resource_path(name)
            if os.path.exists(path):
                icon = QIcon(path)
                if not icon.isNull():
                    return icon
        except Exception:
            continue
    return QIcon()


def _logo_pixmap(size: int = 40) -> "QPixmap":
    """按当前 DPI 取一张清晰的 logo，供界面头部与空状态使用。

    直接 QLabel.setPixmap(icon.pixmap()) 在高分屏上会发糊；这里按
    devicePixelRatio 取物理像素，并回写 DPR，Qt 绘制时再缩回逻辑尺寸。
    """
    icon = app_icon()
    if icon.isNull():
        return QPixmap()
    dpr = 1.0
    try:
        screen = QApplication.primaryScreen()
        if screen is not None:
            dpr = max(1.0, float(screen.devicePixelRatio() or 1.0))
    except Exception:
        dpr = 1.0
    try:
        pm = icon.pixmap(QSize(int(size * dpr), int(size * dpr)), dpr)
        pm.setDevicePixelRatio(dpr)
        return pm
    except Exception:
        try:
            return icon.pixmap(QSize(size, size))
        except Exception:
            return QPixmap()


def _ensure_app_font(app=None) -> bool:
    """统一应用字体：一次 setFont，比在样式表里给每个控件写字体更快。

    v1.3.0 之前 QSS 用 `*` 选择器给所有控件设置 font-family / font-size，
    Qt 换肤时会对每个控件单独解析字体；改成应用级字体后，样式表只负责
    字号与颜色，实测换肤更稳、控件树越大差距越明显。
    """
    app = app or QApplication.instance()
    if app is None:
        return False
    try:
        current = app.font()
        if current.family() == FONT_MAIN and current.pixelSize() == 13:
            return True
        font = QFont(FONT_MAIN)
        font.setPixelSize(13)
        app.setFont(font)
        return True
    except Exception:
        return False


# 样式表模板：用 $token 占位，避免 Qt 的 {} 与 f-string 冲突
_QSS_TEMPLATE = """
/* 字体统一由 QApplication 的字体设置提供（见 _ensure_app_font）。
   不用 `*` 选择器：它会给每个控件单独解析一遍字体，换肤和启动都更慢。 */
QWidget { color: $fg; }
QMainWindow, QWidget#AppRoot { background-color: $canvas; }
QDialog { background-color: $card_bg; }
QLabel { background: transparent; }

/* ── 清风设置页布局：左导航 + 右内容 + 白卡片 ── */
QFrame#Sidebar {
    background-color: $sidebar_bg;
    border: none;
    border-right: 1px solid $border_muted;
}
QWidget#Content { background-color: $content_bg; }
QWidget#ContentHeader { background-color: $content_bg; }
QWidget#Toolbar {
    background-color: $content_bg;
    border-bottom: 1px solid $border_muted;
}
QFrame#Card {
    background-color: $card_bg;
    border: 1px solid $card_border;
    border-radius: 10px;
}
QWidget#TaskContainer { background: transparent; }

/* 侧栏导航：选中态用浅蓝底 + 左侧蓝条，和清风设置页一致 */
QPushButton#Nav {
    background: transparent; color: $fg_muted;
    border: 1px solid transparent; border-left: 3px solid transparent;
    border-radius: 7px; padding: 8px 10px;
    text-align: left; font-weight: 500;
}
QPushButton#Nav:hover {
    background-color: $nav_hover_bg; color: $fg;
}
QPushButton#Nav[selected="true"] {
    background-color: $nav_selected_bg; color: $nav_selected_fg;
    border-left: 3px solid $accent; font-weight: 600;
}
QLabel[role="navSection"] {
    color: $fg_subtle; font-size: 10px; font-weight: 600;
    padding: 9px 10px 3px 10px;
}
QLabel[role="brandTitle"] { font-size: 15px; font-weight: 600; color: $fg; }
QLabel[role="brandSub"] { font-size: 10px; color: $fg_subtle; }
QLabel[role="pageTitle"] { font-size: 24px; font-weight: 600; color: $page_title_fg; }

/* ── 文本角色 ── */
QLabel[role="title"] { font-size: 21px; font-weight: 600; color: $fg; }
QLabel[role="subtitle"] { font-size: 12px; color: $fg_muted; }
QLabel[role="muted"] { color: $fg_muted; }
QLabel[role="subtle"] { color: $fg_subtle; font-size: 11px; }
QLabel[role="hint"] { color: $fg_muted; font-size: 11px; }
/* 卡片标题左侧的蓝色竖条，是清风设置页最明显的识别点 */
QLabel[role="cardTitle"] {
    font-size: 15px; font-weight: 600; color: $fg;
    border-left: 3px solid $accent; padding-left: 9px;
}
QLabel[role="accent"] { color: $accent; }
QLabel[role="key"] {
    color: $accent; font-family: "$font_mono"; font-size: 12px;
    background-color: $canvas_inset; border: 1px solid $border;
    border-radius: 5px; padding: 1px 6px;
}
/* 类型徽章：软色底 + 胶囊圆角，不再是一串纯文字 */
QLabel[role="tagClick"] {
    color: $success; background-color: $success_soft;
    border-radius: 9px; padding: 2px 7px; font-size: 11px; font-weight: 600;
}
QLabel[role="tagTimer"] {
    color: $attention; background-color: $attention_soft;
    border-radius: 9px; padding: 2px 7px; font-size: 11px; font-weight: 600;
}
QLabel[role="window"] { color: $fg_muted; font-size: 11px; }
QLabel[role="warn"] { color: $attention; font-size: 11px; }
QLabel[role="status"] {
    color: $fg_subtle; background-color: $badge_bg;
    border: 1px solid $border_muted; border-radius: 10px;
    padding: 2px 8px; font-size: 11px; font-weight: 500;
}
QLabel[role="progress"] { color: $fg_subtle; font-size: 12px; }
QLabel[role="kbd"] {
    color: $fg_muted; background-color: $kbd_bg;
    border: 1px solid $kbd_border; border-radius: 5px;
    padding: 2px 7px; font-family: "$font_mono"; font-size: 11px;
}
QLabel[role="version"] {
    color: $accent; background-color: $accent_soft;
    border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}
QLabel[role="badge"] {
    color: $badge_fg; background-color: $badge_bg;
    border: 1px solid $border_muted; border-radius: 10px;
    padding: 2px 9px; font-size: 11px;
}
QLabel[role="local"] { color: $success; font-size: 11px; }
QLabel[role="emptyTitle"] { color: $fg_muted; font-size: 15px; font-weight: 600; }
QLabel[role="emptyHint"] { color: $empty_fg; font-size: 12px; }
QLabel[role="capture"] {
    background-color: $canvas_inset; color: $accent; border: 1px solid $border;
    border-radius: 9px; font-size: 16px; padding: 6px;
}
/* 按键序列显示框：浅色/深色下都换成强调色底，和周围明显拉开 */
QLabel[role="seqbox"] {
    background-color: $seq_bg; color: $seq_fg; border: 1px solid $seq_border;
    border-radius: 9px; font-size: 13px; padding: 10px 12px;
}

/* ── 任务行：状态由动态属性 state 驱动 ── */
QFrame#TaskRow {
    background-color: $row_bg;
    border: 1px solid $border_muted;
    border-left: 3px solid $border_muted;
    border-radius: 9px;
}
QFrame#TaskRow:hover { background-color: $row_hover; border-color: $border; }
QFrame#TaskRow[state="running"] {
    border-color: $success_emphasis; border-left: 3px solid $success;
}
QFrame#TaskRow[state="paused"] {
    border-color: $attention; border-left: 3px solid $attention;
}
QFrame#TaskRow[state="blocked"] {
    border-color: $attention; border-left: 3px solid $attention;
}
QFrame#TaskRow[state="running"] QLabel[role="status"] {
    color: $success; background-color: $success_soft; border-color: $success_soft;
}
QFrame#TaskRow[state="paused"] QLabel[role="status"] {
    color: $attention; background-color: $attention_soft; border-color: $attention_soft;
}
QFrame#TaskRow[state="blocked"] QLabel[role="status"] {
    color: $attention; background-color: $attention_soft; border-color: $attention_soft;
}
QFrame#TaskRow[state="running"] QLabel[role="progress"] { color: $fg; }
QFrame#TaskRow[state="blocked"] QLabel[role="progress"] { color: $attention; }

/* ── 输入控件 ── */
QLineEdit {
    background-color: $field_bg; color: $fg; border: 1px solid $border;
    border-radius: 9px; padding: 6px 10px;
    selection-background-color: $accent; selection-color: $on_emphasis;
}
QLineEdit:hover { border-color: $fg_subtle; }
QLineEdit:focus { border: 1px solid $accent; }
QLineEdit:disabled { background-color: $canvas_subtle; color: $fg_subtle; }
QComboBox {
    background-color: $field_bg; color: $fg; border: 1px solid $border;
    border-radius: 9px; padding: 6px 10px; outline: none;
}
/* 鼠标悬停：底色与边框同时反馈，浅色 / 深色下都清晰可见 */
QComboBox:hover { background-color: $field_hover; border: 1px solid $accent; }
QComboBox:focus, QComboBox:on {
    background-color: $field_bg; border: 1px solid $accent; outline: none;
}
QComboBox:disabled { color: $fg_subtle; border-color: $border_muted; }
QComboBox::drop-down {
    subcontrol-origin: padding; subcontrol-position: center right;
    width: 28px; border: none; background: transparent;
}
/* 自绘箭头（ThemedComboBox.paintEvent），把 Qt 默认那个看不见的箭头压掉 */
QComboBox::down-arrow { image: none; width: 0px; height: 0px; }
/* 可编辑下拉里内嵌的输入框：清掉它自己的边框，避免出现“框中框” */
QComboBox QLineEdit {
    background: transparent; border: none; padding: 0; margin: 0; outline: none;
    selection-background-color: $accent; selection-color: $on_emphasis;
}
/* 下拉弹层：弹层容器是 Qt 私有类 QComboBoxPrivateContainer（没有 Q_OBJECT，
   写类名选择器匹配不上，Qt 会退回默认的直角白底 + 1px 方框），所以改用
   对象名 ComboPopup（见 ThemedComboBox._round_popup）+ WA_StyledBackground，
   由容器画真正的圆角卡片；列表本体（及其 viewport）全透明，四角不会再被
   方形的白底填平，浅色/深色下都不会看到突兀的直角框 */
QWidget#ComboPopup {
    background-color: $field_bg; border: 1px solid $border;
    border-radius: 9px;
}
QComboBox QAbstractItemView {
    background: transparent; color: $fg; border: none;
    border-radius: 9px; padding: 6px; outline: none;
    selection-background-color: transparent; selection-color: $fg;
}
/* 列表项完全交给 RoundedItemDelegate 自绘（圆角高亮 + 当前项对勾），
   这里不再设置 ::item 背景，避免又出现 Qt 默认的直角选中框 */
QComboBox QAbstractItemView::item { border: none; }
/* 复选框 / 单选框：圆角指示器（界面里暂未使用，作为统一样式保留） */
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 16px; height: 16px; border: 1px solid $border;
    background-color: $field_bg;
}
QCheckBox::indicator { border-radius: 4px; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: $accent; border-color: $accent;
}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {
    background-color: $canvas_subtle; border-color: $border_muted;
}

/* ── 按钮 ── */
QPushButton {
    background-color: $btn_bg; color: $btn_fg; border: 1px solid $border;
    border-radius: 7px; padding: 7px 14px; font-weight: 500;
}
QPushButton:hover { background-color: $btn_hover; border-color: $fg_subtle; }
QPushButton:pressed { background-color: $btn_active; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled {
    color: $fg_subtle; border-color: $border_muted; background-color: $btn_bg;
}
/* 主操作：GitHub Primer 蓝，和“开始/停止”的语义色区分开 */
QPushButton#Primary {
    background-color: $accent; color: $on_emphasis;
    border: 1px solid $accent; font-weight: 600;
}
QPushButton#Primary:hover { background-color: $accent_hover; border-color: $accent_hover; }
QPushButton#Primary:pressed { background-color: $accent; border-color: $accent; }
QPushButton#Success {
    background-color: $success_emphasis; color: $on_emphasis;
    border: 1px solid $success_emphasis; font-weight: 600;
}
QPushButton#Success:hover { background-color: $success; border-color: $success; }
QPushButton#Success:pressed {
    background-color: $success_emphasis; border-color: $success_emphasis;
}
/* 危险操作改成描边红，和清风设置页的“删除”保持一致 */
QPushButton#Danger {
    background-color: transparent; color: $danger;
    border: 1px solid $danger; font-weight: 600;
}
QPushButton#Danger:hover {
    background-color: $danger_soft; color: $danger; border-color: $danger;
}
QPushButton#Warn {
    background-color: $attention_soft; color: $attention;
    border: 1px solid $attention;
}
QPushButton#Warn:hover {
    background-color: $attention; color: $on_emphasis; border-color: $attention;
}
QPushButton#Primary:disabled, QPushButton#Success:disabled,
QPushButton#Danger:disabled, QPushButton#Warn:disabled {
    background-color: $btn_bg; color: $fg_subtle; border-color: $border_muted;
}
QPushButton#Ghost {
    background-color: transparent; color: $fg_muted; border: 1px solid $border;
}
QPushButton#Ghost:hover {
    background-color: $btn_hover; color: $fg; border-color: $fg_subtle;
}
QPushButton#Icon, QPushButton#IconDanger {
    background: transparent; border: 1px solid transparent; border-radius: 7px;
    padding: 2px 8px; font-size: 14px; font-weight: 400; color: $fg_muted;
}
QPushButton#Icon:hover { background-color: $btn_hover; color: $accent; }
QPushButton#IconDanger:hover { background-color: $danger_soft; color: $danger; }
QPushButton#SeqBtn {
    /* 字重必须是 500：「微软雅黑 UI」只有 Regular / Light / Bold 三档，
       600 / 700 会落到真正的 Bold，13px 的中文一加粗笔画就发糊。 */
    font-family: "$font_main"; font-size: 13px; font-weight: 500;
    text-align: left; padding: 7px 11px; border-radius: 9px;
}
QPushButton#SeqBtn[filled="true"] {
    background-color: $field_bg; color: $seq_fg; border: 1px solid $seq_border_strong;
}
QPushButton#SeqBtn[filled="true"]:hover {
    background-color: $field_hover; color: $seq_fg; border-color: $seq_fg;
}
QPushButton#SeqBtn[filled="false"] {
    /* 未设置序列时用最实的前景色：深蓝压在浅蓝底上，13px 下同样会发虚 */
    background-color: $seq_bg; color: $fg; border: 1px solid $seq_border_strong;
}
QPushButton#SeqBtn[filled="false"]:hover {
    background-color: $field_bg; color: $seq_fg; border-color: $seq_fg;
}
/* 定时序列参数面板：用强调色底把「倒计时 + 按键序列」整块托起来，
   边框改成看得见的实线强调色 */
QWidget#TimerGroup {
    background-color: $seq_bg; border: 1px solid $seq_border_strong;
    border-radius: 10px;
}
QWidget#TimerGroup QLabel { color: $seq_fg; }

/* ── 菜单 ── */
QMenu {
    background-color: $card_bg; color: $fg; border: 1px solid $border;
    border-radius: 9px; padding: 6px;
}
QMenu::item { padding: 7px 26px 7px 13px; border-radius: 6px; }
QMenu::item:selected { background-color: $accent; color: $on_emphasis; }
QMenu::separator { height: 1px; background: $divider; margin: 5px 7px; }

/* ── 滚动条 / 状态栏 / 提示 ── */
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px 1px; }
QScrollBar::handle:vertical {
    background: $border; border-radius: 4px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: $fg_subtle; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 9px; margin: 1px 2px; }
QScrollBar::handle:horizontal {
    background: $border; border-radius: 4px; min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: $fg_subtle; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QStatusBar {
    background-color: $card_bg; color: $fg_muted;
    border-top: 1px solid $border_muted;
    padding: 0 12px;
}
QStatusBar::item { border: none; }
QToolTip {
    background-color: $tooltip_bg; color: $tooltip_fg;
    border: 1px solid $border; padding: 5px 8px; border-radius: 6px;
}
QDialogButtonBox QPushButton { min-width: 72px; }
"""


_QSS_CACHE: dict[str, str] = {}


def make_qss(theme_name: str | None = None) -> str:
    """生成样式表（按主题缓存）。theme_name 省略或非法时使用当前主题。

    样式表是纯字符串，按主题缓存可以避免每次换肤都重新做一遍 Template
    替换；更重要的是保证换肤时拿到的是同一份字符串，Qt 端更容易复用。
    """
    name = normalize_theme(theme_name)
    cached = _QSS_CACHE.get(name)
    if cached is not None:
        return cached
    tokens = dict(THEMES[name])
    tokens["font_main"] = FONT_MAIN
    tokens["font_mono"] = FONT_MONO
    qss = Template(_QSS_TEMPLATE).substitute(tokens)
    _QSS_CACHE[name] = qss
    return qss


# ── 配置位置 ──
CONFIG_FILENAME = "clicker_config.json"


def _app_dir() -> str:
    """程序目录：打包后是 exe 所在目录，否则是脚本所在目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _portable_config_path(app_dir: str | None = None) -> str:
    """便携配置路径：程序（exe）同目录下的 clicker_config.json。"""
    return os.path.join(app_dir or _app_dir(), CONFIG_FILENAME)


def _user_config_path() -> str:
    """兜底配置路径：%APPDATA%\\KeyClicker\\config.json"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "KeyClicker", "config.json")


def _dir_writable(directory: str) -> bool:
    """目录是否真的可写：建一个临时文件试一下再删掉。

    比 os.access() 可靠 —— 后者在 Windows 上只看只读属性，
    遇到 Program Files 这种需要 UAC 提升的目录会给出乐观答案。
    """
    probe = os.path.join(directory, ".kc_write_probe")
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("")
        os.remove(probe)
        return True
    except Exception:
        return False


def resolve_config_path(app_dir: str | None = None) -> str:
    """解析配置文件路径，优先级由高到低：

    1. 环境变量 ``KEYCLICKER_CONFIG``（非空）
    2. 程序目录下**已存在**的 ``clicker_config.json``（已经在用便携配置）
    3. 程序目录**可写** → 程序目录下 ``clicker_config.json``（默认，便携优先）
    4. 否则 ``%APPDATA%\\KeyClicker\\config.json``（只读安装目录兜底）

    第 3 条是 v1.2.4 的行为改变：以前要手动放 ``portable.flag`` 才便携，
    结果"换个电脑配置就丢"，现在默认就写在程序旁边，整个文件夹拷走即可。

    这里只解析路径、不创建任何目录/文件（保持无副作用，方便测试与查询）；
    目录在真正写入配置时由 :func:`ensure_config_dir` 创建。
    """
    env = (os.environ.get("KEYCLICKER_CONFIG") or "").strip()
    if env:
        return env
    base = app_dir or _app_dir()
    portable = os.path.join(base, CONFIG_FILENAME)
    if os.path.exists(portable):
        return portable
    if _dir_writable(base):
        return portable
    return _user_config_path()


def legacy_config_paths(app_dir: str | None = None) -> list[str]:
    """旧版本可能用过的配置路径（用于升级时自动迁移）。"""
    base = app_dir or _app_dir()
    return [
        _user_config_path(),
        os.path.join(base, "config.json"),
    ]


def migrate_legacy_config(dest: str | None = None,
                          app_dir: str | None = None) -> str | None:
    """把旧位置的配置搬到当前配置位置，返回被迁移的源路径。

    只在目标不存在时迁移（绝不覆盖现有配置），而且**只复制不删除** ——
    旧文件留在原地，万一新版有问题还能拿回来。
    """
    target = dest or CONFIG_PATH
    if os.path.exists(target):
        return None
    for src in legacy_config_paths(app_dir):
        if os.path.abspath(src) == os.path.abspath(target):
            continue
        if not os.path.exists(src):
            continue
        try:
            ensure_config_dir(target)
            shutil.copy2(src, target)
            return src
        except Exception:
            continue
    return None


def ensure_config_dir(path: str | None = None) -> str:
    """确保配置文件所在目录存在，返回该目录；任何失败都静默忽略。"""
    target = path or CONFIG_PATH
    d = os.path.dirname(os.path.abspath(target))
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


# 模块级配置路径：测试会直接替换这个变量
CONFIG_PATH = resolve_config_path()

# ── 按键名规范化 ──
# keyboard 库有自己的一套规范名（ctrl / windows / page up / caps lock…），
# 下面只补齐库本身不认识的常见写法，其余原样交给库解析。
KEY_ALIAS = {
    "super": "windows", "win": "windows", "cmd": "windows", "command": "windows",
    "winleft": "left windows", "winright": "right windows",
    "ctl": "ctrl", "control": "ctrl",
    "scrolllock": "scroll lock", "prtscn": "print screen", "printscreen": "print screen",
    "pgup": "page up", "pgdn": "page down", "ins": "insert",
}

# 组合键显示顺序（windows 键在库中的规范名就是 windows）
MODIFIER_ORDER = ("ctrl", "shift", "alt", "windows")

# 各模式下按键列表允许的最大长度，防止误粘贴超长文本
MAX_KEYS_PER_STEP = 8

# 连点/序列的最小间隔与最短压键时长（毫秒）
MIN_INTERVAL_MS = 16
MIN_HOLD_MS = 20


def normalize_key(name: str) -> str:
    """把按键名转换成 keyboard 库可识别的名称。"""
    key = (name or "").strip().lower()
    return KEY_ALIAS.get(key, key)


def parse_keys(raw: str) -> list[str]:
    """把 "ctrl+f9" 解析成 ["ctrl", "f9"]。"""
    return [normalize_key(k) for k in re.split(r"\s*\+\s*", raw or "") if k.strip()]


def is_valid_key(name: str) -> bool:
    """单个按键名是否被 keyboard 库识别（不产生任何实际按键）。"""
    try:
        keyboard.key_to_scan_codes(name)
        return True
    except Exception:
        return False


def validate_keys(raw: str) -> tuple[list[str], str | None]:
    """校验按键文本。

    返回 ``(按键列表, 错误信息)``，错误信息为 None 表示合法。
    提前校验可以避免"键名写错 → 任务在跑但一个键都不发"的静默失效。
    """
    keys = parse_keys(raw)
    if not keys:
        return [], "按键不能为空"
    if len(keys) > MAX_KEYS_PER_STEP:
        return keys, f"组合键最多 {MAX_KEYS_PER_STEP} 个按键"
    bad = [k for k in keys if not is_valid_key(k)]
    if bad:
        return keys, "无法识别的按键：" + "、".join(bad)
    return keys, None


def format_keys(keys) -> str:
    """按键列表 → 便于阅读的组合键文本（left ctrl 显示为 ctrl）。"""
    keys = [k for k in keys if k]
    if not keys:
        return ""
    try:
        return keyboard.get_hotkey_name(keys)
    except Exception:
        return "+".join(keys)


def summarize_sequence(seq, max_steps: int = 5, max_chars: int = 42) -> str:
    """把长按键序列缩成一行可读摘要（完整内容仍由调用方放进 tooltip）。

    序列编辑器 / 任务行都不适合直接铺开几十个步骤：QLabel 的 sizeHint
    会被整串文字撑大，窗口最大化也挡不住横向溢出。这里只保留前几步，
    超过时用「…（共 N 步）」收尾，既看得出是什么序列，又不会撑破布局。
    """
    items = [str(s) for s in (seq or []) if str(s)]
    if not items:
        return ""
    shown: list[str] = []
    used = 0
    for i, item in enumerate(items):
        if i >= max_steps:
            break
        extra = len(item) + (3 if shown else 0)
        if shown and used + extra > max_chars:
            break
        shown.append(item)
        used += extra
    text = " → ".join(shown)
    if len(shown) == len(items) and len(text) <= max_chars:
        return text
    if len(shown) < len(items):
        return f"{text} → …（共 {len(items)} 步）"
    return text[:max(0, max_chars - 1)] + "…"


def send_keys(keys: list[str], hold_ms: int = 20) -> bool:
    """按下并释放一组按键（组合键）。

    返回是否至少成功发送了一个按键；失败时不再静默吞掉错误，
    上层可据此提示用户（例如键名不合法或权限不足）。
    """
    ks = [k for k in keys if k]
    if not ks:
        return False
    pressed: list[str] = []
    for k in ks:
        try:
            keyboard.press(k)
            pressed.append(k)
        except Exception:
            continue
    if not pressed:
        return False
    time.sleep(max(hold_ms, 8) / 1000.0)
    for k in reversed(pressed):
        try:
            keyboard.release(k)
        except Exception:
            continue
    return True


def stop_tasks(tasks) -> None:
    """批量停止：先给所有任务发停止信号，再逐个等待线程退出。

    这样一个任务在等按键释放时，其它任务已经在收尾，F6 不会出现
    “一个一个停”的排队等待。
    """
    items = list(tasks)
    for t in items:
        try:
            t.request_stop()
        except Exception:
            continue
    for t in items:
        try:
            t.stop()
        except Exception:
            continue


def hold_ms_for(interval_ms: int, default: int = 20) -> int:
    """按节拍算出「按住」时长（毫秒）。

    节拍 >= 40ms 时返回 default（20ms），手感与旧版完全一致；节拍更快时
    按一半节拍缩短，否则每次固定按住 20ms 会把实际速率卡在 ~48 次/秒——
    用户把间隔设成 16ms（界面允许的最小值）也跑不出来。下限 10ms：即使
    按最小节拍（16ms）也塞得下，速率不受影响，而 10ms 的按住时长对
    100Hz 轮询的程序也够用（send_keys 自己还有 8ms 的绝对下限）。
    """
    try:
        interval = int(interval_ms)
    except (TypeError, ValueError):
        return default
    return max(10, min(int(default), interval // 2))


# ══════════════════════════════════════════════════════════
#  前台窗口标题匹配
# ══════════════════════════════════════════════════════════
# 窗口匹配模式：包含 / 精确 / 正则
WINDOW_MODES = ("contains", "exact", "regex")
WINDOW_MODE_LABELS = {"contains": "包含", "exact": "精确", "regex": "正则"}


def foreground_window_title() -> str:
    """当前前台窗口标题；失败或非 Windows 返回空串。

    每次只做一次轻量 Win32 调用，不起线程、不做缓存。
    """
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = int(user32.GetWindowTextLengthW(hwnd))
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except Exception:
        return ""


def foreground_process_name() -> str:
    """前台窗口所属进程的可执行文件名（仅用于界面提示）；失败返回空串。"""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        process_query_limited_information = 0x1000
        handle = kernel32.OpenProcess(
            process_query_limited_information, False, pid.value)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            ok = kernel32.QueryFullProcessImageNameW(
                handle, 0, buf, ctypes.byref(size))
            if not ok:
                return ""
            return os.path.basename(buf.value or "")
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return ""


def foreground_window_is_self() -> bool:
    """当前前台窗口是否属于本程序（按进程号判断，比标题比较可靠）。

    用于「抓取当前窗口」：如果在倒数结束后前台仍然是本程序，
    说明用户没有切走，此时不该把本程序自己的标题填进去。
    """
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return bool(pid.value) and int(pid.value) == os.getpid()
    except Exception:
        return False


# 枚举窗口时忽略的系统噪声标题（小写比较）
_WINDOW_TITLE_SKIP = {
    "program manager",
    "windows input experience",
    "microsoft text input application",
    "windows 输入体验",
    "default ime",
    "msctfime ui",
}

# GetSystemMetrics 的索引：整个虚拟桌面（所有显示器合并）的位置与尺寸
_SM_XVIRTUALSCREEN, _SM_YVIRTUALSCREEN = 76, 77
_SM_CXVIRTUALSCREEN, _SM_CYVIRTUALSCREEN = 78, 79


def _rect_intersects_screen(left: int, top: int, right: int, bottom: int,
                            screen: tuple[int, int, int, int]) -> bool:
    """纯函数：矩形与屏幕区域（x, y, 宽, 高）是否有交集。"""
    sx, sy, sw, sh = screen
    if sw <= 0 or sh <= 0:
        return True          # 拿不到屏幕尺寸就不做过滤，宁可多列也不误杀
    return not (right <= sx or left >= sx + sw
                or bottom <= sy or top >= sy + sh)


def _virtual_screen_rect() -> tuple[int, int, int, int]:
    """整个虚拟桌面（所有显示器合并）的 (x, y, 宽, 高)。"""
    import ctypes
    user32 = ctypes.windll.user32
    return (int(user32.GetSystemMetrics(_SM_XVIRTUALSCREEN)),
            int(user32.GetSystemMetrics(_SM_YVIRTUALSCREEN)),
            int(user32.GetSystemMetrics(_SM_CXVIRTUALSCREEN)),
            int(user32.GetSystemMetrics(_SM_CYVIRTUALSCREEN)))


def _window_rect(hwnd) -> tuple[int, int, int, int] | None:
    """窗口矩形 (left, top, right, bottom)；拿不到返回 None。"""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        return (int(rect.left), int(rect.top),
                int(rect.right), int(rect.bottom))
    except Exception:
        return None


# 枚举窗口期间复用同一份虚拟屏幕尺寸：原先每个窗口都调 4 次
# GetSystemMetrics，窗口多时是一笔没必要的开销。
_ENUM_SCREEN_RECT: tuple[int, int, int, int] | None = None


def window_is_offscreen(hwnd) -> bool:
    """窗口是否整个落在所有显示器之外。

    有些程序（截图工具、输入法、Qt 的隐藏窗口）会把窗口挪到 -32000 /
    -21333 这类屏幕外坐标"藏"起来，此时 ``IsWindowVisible`` 仍然是 True，
    于是它们会出现在「窗口匹配」下拉框里变成噪声条目（例如 Snipaste 的
    「自定义截屏」窗口）。这种窗口永远不可能成为前台窗口，过滤掉对
    「前台窗口匹配」没有任何影响。任何异常都返回 False —— 不误杀。
    """
    rect = _window_rect(hwnd)
    if rect is None:
        return False
    try:
        screen = _ENUM_SCREEN_RECT or _virtual_screen_rect()
    except Exception:
        return False
    return not _rect_intersects_screen(rect[0], rect[1], rect[2], rect[3],
                                       screen)


def list_window_titles(limit: int = 40) -> list[str]:
    """列出当前所有"可见且有标题"的顶层窗口标题（去重、按标题排序）。

    供「窗口匹配」下拉框使用：只读操作，任何异常都返回空列表，
    绝不抛错。按 z 序枚举，所以最前面的通常是当前前台窗口。
    会跳过本程序自己的窗口、系统输入法之类的噪声窗口，以及被挪到
    屏幕外"藏"起来的窗口（见 :func:`window_is_offscreen`）。
    """
    global _ENUM_SCREEN_RECT
    titles: list[str] = []
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        own_pid = os.getpid()
        try:
            _ENUM_SCREEN_RECT = _virtual_screen_rect()
        except Exception:
            _ENUM_SCREEN_RECT = None
        try:
            dwmapi = ctypes.windll.dwmapi
        except Exception:
            dwmapi = None
        enum_proc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _visit(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # 跳过 UWP 隐藏窗口（被 DWM 遮盖的"幽灵窗口"）
                if dwmapi is not None:
                    cloaked = wintypes.DWORD(0)
                    dwmapi.DwmGetWindowAttribute(
                        hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                    if cloaked.value:
                        return True
                length = int(user32.GetWindowTextLengthW(hwnd))
                if length <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = (buf.value or "").strip()
                if not title or title.lower() in _WINDOW_TITLE_SKIP:
                    return True
                # 跳过被挪到屏幕外藏起来的窗口（它们不可能是前台窗口）
                if window_is_offscreen(hwnd):
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == own_pid:
                    return True
                titles.append(title)
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc(_visit), 0)
    except Exception:
        return []
    finally:
        _ENUM_SCREEN_RECT = None

    seen = set()
    unique: list[str] = []
    for t in titles:
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(t)
    unique.sort(key=lambda s: s.lower())
    return unique[:max(1, int(limit))]


def match_window(pattern: str, title: str, mode: str = "contains") -> bool:
    """纯函数：判断窗口标题是否命中匹配条件。

    · ``pattern`` 为空 → 恒为 True（即不限制窗口）
    · ``contains`` / ``exact`` 大小写不敏感
    · ``regex`` 使用 ``re.search``；非法正则返回 False 且不抛异常
    · 未知 mode 按 ``contains`` 处理
    """
    pat = (pattern or "").strip()
    if not pat:
        return True
    text = title or ""
    how = (mode or "contains").strip().lower()
    try:
        if how == "exact":
            return text.strip().lower() == pat.lower()
        if how == "regex":
            return re.search(pat, text, re.IGNORECASE) is not None
        return pat.lower() in text.lower()
    except re.error:
        return False          # 正则写错 → 视为不匹配，绝不抛出
    except Exception:
        return False


# ══════════════════════════════════════════════════════════
#  任务模型（后台线程）
# ══════════════════════════════════════════════════════════
class _BaseTask:
    def __init__(self):
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._thread: threading.Thread | None = None
        self._window_blocked = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def paused(self) -> bool:
        return self._pause.is_set()

    @property
    def window_blocked(self) -> bool:
        """只读：当前是否因为前台窗口不匹配而停止发送按键。"""
        return bool(getattr(self, "_window_blocked", False))

    def request_stop(self):
        """只发停止信号、不等待线程退出（批量停止时先全部通知）。"""
        self._stop.set()
        self._pause.clear()
        self._window_blocked = False

    def stop(self):
        self.request_stop()
        if self._thread:
            # 发送按键只是毫秒级操作，0.25s 足够；原来的 0.8s 在
            # F6 紧急停止多个任务时会把界面逐项卡住。
            self._thread.join(timeout=0.25)
        self._thread = None
        self._window_blocked = False

    def toggle_pause(self):
        if self._pause.is_set():
            self._pause.clear()
        else:
            self._pause.set()

    def _window_allows(self) -> bool:
        """前台窗口是否满足本任务的窗口匹配条件。

        未设置匹配条件时直接返回 True，连 Win32 调用都省掉。
        """
        pattern = getattr(self, "window_match", "") or ""
        if not pattern.strip():
            return True
        return match_window(pattern, foreground_window_title(),
                            getattr(self, "window_mode", "contains"))

    def _launch(self, target):
        # 每次启动使用全新的事件对象，避免旧线程未退出时被"复活"
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._window_blocked = False
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()


@dataclass
class ClickTask(_BaseTask):
    """连点任务：每隔 interval_ms 发送一次按键（keys 支持 ctrl+f9 组合键）。"""

    keys: str = "a"
    interval_ms: int = 100
    click_count: int = 0
    # ── v1.2.0 新增（追加在末尾，保持原有位置参数顺序不变）──
    window_match: str = ""
    window_mode: str = "contains"

    def __post_init__(self):
        _BaseTask.__init__(self)
        self.keys = "+".join(parse_keys(self.keys)) or "a"
        self.interval_ms = max(int(self.interval_ms), MIN_INTERVAL_MS)
        self._norm_window()

    def _norm_window(self):
        self.window_match = str(self.window_match or "").strip()
        mode = str(self.window_mode or "contains").strip().lower()
        self.window_mode = mode if mode in WINDOW_MODES else "contains"

    def start(self):
        if self.running:
            return
        self.click_count = 0
        self._launch(self._loop)

    def _loop(self):
        kp = parse_keys(self.keys)
        # 按住时长跟着节拍走：间隔 >= 40ms 时仍是 20ms（老手感），
        # 间隔更短时才缩短，这样设 16ms 才真的能跑到 ~60 次/秒
        hold = hold_ms_for(self.interval_ms)
        next_t = time.monotonic()
        while not self._stop.is_set():
            if self._pause.is_set():
                self._stop.wait(0.05)
                next_t = time.monotonic()  # 暂停恢复后重新对齐节拍
                continue
            if self._window_allows():
                self._window_blocked = False
                send_keys(kp, hold)
                self.click_count += 1
            else:
                # 前台窗口不匹配：按节拍继续循环，但一个键都不发、不计数
                self._window_blocked = True
            # 按固定节拍推进，避免每次发送的耗时累积成漂移
            next_t += self.interval_ms / 1000.0
            delay = next_t - time.monotonic()
            if delay <= 0:
                next_t = time.monotonic()
                delay = 0.0
            self._stop.wait(delay)

    def to_dict(self):
        return {"type": "click", "keys": self.keys, "interval": self.interval_ms,
                "window_match": self.window_match, "window_mode": self.window_mode}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("keys", "a"), int(d.get("interval", 100)),
                   window_match=d.get("window_match", ""),
                   window_mode=d.get("window_mode", "contains"))


@dataclass
class TimerTask(_BaseTask):
    """定时序列任务：倒计时结束后依次发送 seq 中的按键，然后重新计时。"""

    seq: list = field(default_factory=lambda: ["a"])
    minutes: int = 0
    seconds: int = 10
    gap_ms: int = 200
    remaining: int = 0
    fire_count: int = 0
    # ── v1.2.0 新增（追加在末尾，保持原有位置参数顺序不变）──
    window_match: str = ""
    window_mode: str = "contains"

    def __post_init__(self):
        _BaseTask.__init__(self)
        self.seq = [s for s in ("+".join(parse_keys(str(s))) for s in self.seq) if s] or ["a"]
        self.minutes = max(int(self.minutes), 0)
        self.seconds = max(int(self.seconds), 0)
        self.gap_ms = max(int(self.gap_ms), MIN_INTERVAL_MS)
        self.total_sec = self.minutes * 60 + self.seconds
        if self.total_sec < 1:
            self.total_sec = 1
        self.remaining = self.total_sec if self.remaining <= 0 else int(self.remaining)
        self.window_match = str(self.window_match or "").strip()
        mode = str(self.window_mode or "contains").strip().lower()
        self.window_mode = mode if mode in WINDOW_MODES else "contains"

    def start(self):
        if self.running:
            return
        self.remaining = self.total_sec
        self.fire_count = 0
        # 序列只在启动时解析一次：定时任务可能一天触发上千次，
        # 没必要每次都重新切分字符串、查键名。
        self._parsed_seq = [parse_keys(str(c)) for c in self.seq]
        self._launch(self._loop)

    def _fire(self):
        """依次发送整个按键序列（可被 stop() 中途打断）。"""
        hold = hold_ms_for(self.gap_ms)   # 间隔调小时按键也按短一点
        for keys in getattr(self, "_parsed_seq", None) or [
                parse_keys(str(c)) for c in self.seq]:
            if self._stop.is_set():
                return
            send_keys(keys, hold)
            self._stop.wait(self.gap_ms / 1000.0)

    def _loop(self):
        next_tick = time.monotonic() + 1.0
        was_paused = False
        while not self._stop.is_set():
            if self._pause.is_set():
                was_paused = True
                self._stop.wait(0.05)
                continue
            now = time.monotonic()
            if was_paused:  # 从暂停恢复：重新计时，避免瞬间触发
                was_paused = False
                next_tick = now + 1.0
            if now >= next_tick:
                self.remaining -= 1
                next_tick += 1.0  # 固定节拍，不随发送耗时漂移
                if next_tick < now:  # 落后过多（休眠/卡顿）时重新对齐
                    next_tick = now + 1.0
                if self.remaining <= 0:
                    # 倒计时照常走；到点若前台窗口不匹配则不触发、不计次数
                    allowed = self._window_allows()
                    self._window_blocked = not allowed
                    if allowed:
                        self._fire()
                    if not self._stop.is_set():
                        if allowed:
                            self.fire_count += 1
                        self.remaining = self.total_sec
                        next_tick = time.monotonic() + 1.0
            else:
                self._stop.wait(min(0.05, next_tick - now))

    def to_dict(self):
        return {"type": "timer", "seq": list(self.seq),
                "minutes": self.minutes, "seconds": self.seconds, "gap": self.gap_ms,
                "window_match": self.window_match, "window_mode": self.window_mode}

    @classmethod
    def from_dict(cls, d):
        return cls(list(d.get("seq", ["a"])), int(d.get("minutes", 0)),
                   int(d.get("seconds", 10)), int(d.get("gap", 200)),
                   window_match=d.get("window_match", ""),
                   window_mode=d.get("window_mode", "contains"))


@dataclass
class Page:
    name: str = "配置"
    tasks: list = field(default_factory=list)

    def to_dict(self):
        return {"name": self.name, "tasks": [t.to_dict() for t in self.tasks]}

    @classmethod
    def from_dict(cls, d):
        tasks = []
        for td in d.get("tasks", []):
            try:
                if td.get("type") == "click":
                    tasks.append(ClickTask.from_dict(td))
                elif td.get("type") == "timer":
                    tasks.append(TimerTask.from_dict(td))
            except Exception:
                continue
        return cls(d.get("name", "配置"), tasks)


# ══════════════════════════════════════════════════════════
#  小部件
# ══════════════════════════════════════════════════════════
def _label(text: str = "", role: str = "", fixed_w: int | None = None) -> QLabel:
    """建一个标签并挂上 role 动态属性（颜色等一律交给样式表）。"""
    lb = QLabel(text)
    if role:
        lb.setProperty("role", role)
    if fixed_w:
        lb.setFixedWidth(fixed_w)
    return lb


class ElidedLabel(QLabel):
    """按当前宽度省略文字的标签：长窗口标题 / 长序列不会把布局撑破。

    完整文字保存在 _full_text 里，同时放进 tooltip；resize 时用
    QFontMetrics.elidedText 重新计算。控件还没布局（width <= 0）时显示完整
    文字，这样单元测试和首次构建都能拿到原始内容。
    """

    def __init__(self, text: str = "", parent=None, padding: int = 2):
        super().__init__(text, parent)
        self._full_text = text
        self._padding = max(0, int(padding))
        self.setMinimumWidth(0)
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if text:
            self.setToolTip(text)

    def full_text(self) -> str:
        return self._full_text

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply_elide()

    def sizeHint(self):                 # noqa: N802 - Qt 命名
        # 必须按“完整文字”算宽度：如果按当前已省略的 text() 算，布局会
        # 越缩越小，最后把“（共 16 步）”也吃掉。上限由 maximumWidth 控制。
        hint = super().sizeHint()
        metrics = self.fontMetrics()
        width = metrics.horizontalAdvance(self._full_text) + self._padding
        limit = self.maximumWidth()
        if limit > 0:
            width = min(width, limit)
        return QSize(width, hint.height())

    def minimumSizeHint(self):          # noqa: N802 - Qt 命名
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def resizeEvent(self, event):       # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        text = self._full_text
        if not text or self.width() <= 0:
            if self.text() != text:
                super().setText(text)
            return
        metrics = self.fontMetrics()
        elided = metrics.elidedText(
            text, Qt.TextElideMode.ElideRight,
            max(0, self.width() - self._padding))
        if self.text() != elided:
            super().setText(elided)


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)


# 录入期间需要让全局热键暂时失效：否则录入 F6 / Ctrl+` 这类按键时，
# 钩子会先把它们当成热键触发（F6 = 全部停止），按键就没法被录进去。
_recording_depth = 0


def is_recording() -> bool:
    """是否有录入器正在监听（主线程写、钩子线程读）。"""
    return _recording_depth > 0


class KeyRecorder(QObject):
    """全局按键录入器：keyboard 钩子线程 → 主线程信号。

    Windows 钩子给出的是**带方向**的修饰键名（left ctrl / left shift /
    left windows，见 keyboard 源码 _winkeyboard.py），直接判断
    ``name in ("ctrl", "shift", ...)`` 永远不成立，会把修饰键当成普通
    按键录入并丢掉组合关系。这里统一交给 keyboard.get_hotkey_name()
    归一化：既能去方向（left ctrl → ctrl），又能按标准顺序拼接组合键。
    """

    captured = pyqtSignal(str)   # 一个完整按键或组合键，如 "ctrl+f5"
    cancelled = pyqtSignal()     # 录入过程中按下 Esc

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hook = None
        self._held: set[str] = set()   # 仅钩子线程访问
        self.active = False

    def start(self) -> bool:
        """开始监听全局按键。返回 False 表示钩子注册失败（多为权限不足）。"""
        global _recording_depth
        if self.active:
            return True
        self._held.clear()
        try:
            self._hook = keyboard.hook(self._on_event)
        except Exception:
            self._hook = None
            self.active = False
            return False
        self.active = True
        _recording_depth += 1
        return True

    def stop(self):
        """停止监听并注销钩子（可重复调用）。"""
        global _recording_depth
        if self.active:
            _recording_depth = max(0, _recording_depth - 1)
        self.active = False
        self._held.clear()
        hook, self._hook = self._hook, None
        if hook is not None:
            try:
                keyboard.unhook(hook)
            except Exception:
                pass

    def _on_event(self, event):
        name = normalize_key(event.name)
        try:
            if event.event_type == "down":
                if name in self._held:
                    return True          # 长按自动重复，忽略
                self._held.add(name)
                if keyboard.is_modifier(event.name):
                    return True          # 修饰键单独按下不算一个按键
                if name == "esc":
                    self.cancelled.emit()
                    return True
                self.captured.emit(keyboard.get_hotkey_name(sorted(self._held)))
            else:
                self._held.discard(name)
        except Exception:
            pass
        return True


class KeyCaptureDialog(QDialog):
    """单键/组合键录入对话框：按下想用的按键即完成录入，Esc 取消。

    用于连点模式的按键录入；钩子不可用时提示手动输入。
    样式表由 QApplication 统一提供，这里不再单独设置。
    """

    def __init__(self, parent=None, current: str = ""):
        super().__init__(parent)
        self.setWindowTitle("按键录入")
        self.setModal(True)
        self.setMinimumWidth(400)
        self._value = (current or "").strip()
        self.recorder = KeyRecorder(self)
        self.recorder.captured.connect(self._on_captured)
        self.recorder.cancelled.connect(self.reject)
        self._build()
        self._start()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)
        outer.addWidget(_label(
            "请按下要使用的按键；可同时按住 Ctrl / Shift / Alt / Win 组成组合键。",
            "hint"))
        self.value_lb = _label(self._value or "（等待按键…）", "capture")
        self.value_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_lb.setMinimumHeight(52)
        self.value_lb.setWordWrap(True)
        self.value_lb.setMinimumWidth(0)
        self.value_lb.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        outer.addWidget(self.value_lb)
        self.hint_lb = _label("", "hint")
        self.hint_lb.setWordWrap(True)
        outer.addWidget(self.hint_lb)

        row = QHBoxLayout()
        self.btn_again = QPushButton("重新录入")
        self.btn_again.setObjectName("Warn")
        self.btn_again.clicked.connect(self._start)
        row.addWidget(self.btn_again)
        row.addStretch(1)
        self.btn_ok = QPushButton("确定")
        self.btn_ok.setObjectName("Primary")
        self.btn_ok.setAutoDefault(False)
        self.btn_ok.clicked.connect(self.accept)
        row.addWidget(self.btn_ok)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("Ghost")
        self.btn_cancel.setAutoDefault(False)
        self.btn_cancel.clicked.connect(self.reject)
        row.addWidget(self.btn_cancel)
        outer.addLayout(row)

    def value(self) -> str:
        return self._value

    def _start(self):
        if self.recorder.start():
            self.hint_lb.setText("等待按键…（按 Esc 取消录入）")
            self._set_busy(True)
        else:
            self.hint_lb.setText("无法启动键盘钩子，请尝试以管理员身份运行；也可以直接手动填写按键名。")
            self._set_busy(False)

    def _set_busy(self, busy: bool):
        """录入期间按钮不接受焦点，避免空格/回车被当成按钮点击。"""
        policy = Qt.FocusPolicy.NoFocus if busy else Qt.FocusPolicy.StrongFocus
        for btn in (self.btn_again, self.btn_ok, self.btn_cancel):
            btn.setFocusPolicy(policy)
        self.setFocus()

    def _on_captured(self, combo: str):
        self._value = combo
        self.value_lb.setText(combo)
        self.recorder.stop()
        self._set_busy(False)
        self.hint_lb.setText("已录入；可点「重新录入」重录，或点「确定」应用。")

    def keyPressEvent(self, event):
        if self.recorder.active:   # 录入期间吞掉对话框自身的按键
            event.accept()
            return
        super().keyPressEvent(event)

    def reject(self):
        self.recorder.stop()
        super().reject()

    def accept(self):
        self.recorder.stop()
        super().accept()


class _MainBridge(QObject):
    """全局热键（keyboard 钩子线程）→ 主线程"""
    toggleAll = pyqtSignal()   # Ctrl+` 开始/停止当前页
    panicAll = pyqtSignal()    # F6 全部停止（紧急停止）


class GlyphButton(QPushButton):
    """自绘图标按钮：不依赖系统字体里是否带 ▶ / ■ / ✕ 字形。

    背景、圆角、hover / pressed 仍由 QSS 按 objectName 控制（Icon /
    IconDanger），这里只负责在正中央画一个 12px 的小图标。好处是深浅
    主题、中文/英文系统、缺字体的精简系统下都不会出现"方框"。
    """

    def __init__(self, glyph: str = "play", parent=None):
        super().__init__("", parent)
        self._glyph = glyph
        self.setFixedSize(34, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def glyph(self) -> str:
        return self._glyph

    def set_glyph(self, glyph: str) -> None:
        if glyph != self._glyph:
            self._glyph = glyph
            self.update()

    def _icon_color(self) -> QColor:
        tokens = THEMES[current_theme()]
        if not self.isEnabled():
            return QColor(tokens["fg_subtle"])
        danger = self.objectName() == "IconDanger"
        if self.underMouse() or self.isDown():
            return QColor(tokens["danger"] if danger else tokens["accent"])
        return QColor(tokens["fg_muted"])

    def paintEvent(self, event):            # noqa: N802 - Qt 命名
        super().paintEvent(event)
        color = self._icon_color()
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            cx = self.width() / 2.0
            cy = self.height() / 2.0
            if self._glyph == "play":
                tri = QPainterPath()
                tri.moveTo(cx - 3.6, cy - 5.2)
                tri.lineTo(cx + 4.8, cy)
                tri.lineTo(cx - 3.6, cy + 5.2)
                tri.closeSubpath()
                painter.fillPath(tri, color)
            elif self._glyph == "pause":
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(
                    QRectF(cx - 4.6, cy - 5.0, 2.8, 10.0), 1.2, 1.2)
                painter.drawRoundedRect(
                    QRectF(cx + 1.8, cy - 5.0, 2.8, 10.0), 1.2, 1.2)
            elif self._glyph == "stop":
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(
                    QRectF(cx - 4.6, cy - 4.6, 9.2, 9.2), 2.0, 2.0)
            elif self._glyph == "close":
                pen = QPen(color)
                pen.setWidthF(1.9)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx - 4.2, cy - 4.2),
                                 QPointF(cx + 4.2, cy + 4.2))
                painter.drawLine(QPointF(cx - 4.2, cy + 4.2),
                                 QPointF(cx + 4.2, cy - 4.2))
        finally:
            painter.end()


class TaskRow(QFrame):
    """单条任务行

    行的外观状态挂在动态属性 ``state`` 上（stopped / running / paused / blocked），
    由样式表按属性选择器上色；刷新时值没变就不重复 setText/setProperty，
    避免 250ms 轮询白白触发重绘。
    """
    playReq = pyqtSignal(object)
    stopReq = pyqtSignal(object)
    delReq  = pyqtSignal(object)

    def __init__(self, task, parent=None):
        super().__init__(parent)
        self.task = task
        self.setObjectName("TaskRow")
        self.setFixedHeight(72)
        self._state = ""
        self._build()
        self.refresh()

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 7, 14, 7)
        lay.setSpacing(10)

        if isinstance(self.task, ClickTask):
            tag, tag_role = "连点", "tagClick"
        else:
            tag, tag_role = "定时", "tagTimer"
        _tag = _label(tag, tag_role, 46)
        _tag.setFixedHeight(24)
        _tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(_tag, 0, Qt.AlignmentFlag.AlignVCenter)

        if isinstance(self.task, ClickTask):
            key_text = self.task.keys
            info_text = f"间隔 {self.task.interval_ms} ms"
        else:
            # 任务行只显示摘要，完整序列放到 tooltip；长序列不会撑破卡片
            key_text = summarize_sequence(self.task.seq) or "(空)"
            m, s = divmod(self.task.total_sec, 60)
            info_text = f"{m:02d}:{s:02d}  间隔 {self.task.gap_ms} ms"

        left = QVBoxLayout()
        left.setSpacing(0)
        self.key_lb = ElidedLabel(key_text, padding=18)
        self.key_lb.setProperty("role", "key")
        # 键帽只占内容宽度（上限 520px），放不下时按宽度省略
        self.key_lb.setMaximumWidth(520)
        self.key_lb.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        if isinstance(self.task, TimerTask):
            self.key_lb.setToolTip("   →   ".join(str(s) for s in self.task.seq))
        self.info_lb = _label(info_text, "subtle")
        self.window_lb = ElidedLabel("")
        self.window_lb.setProperty("role", "window")
        self.window_lb.setVisible(False)
        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(0)
        key_row.addWidget(self.key_lb, 0)
        key_row.addStretch(1)
        left.addLayout(key_row)
        left.addWidget(self.info_lb)
        left.addWidget(self.window_lb)
        lay.addLayout(left, 1)

        self.status_lb = _label("已停止", "status", 88)
        self.status_lb.setFixedHeight(24)
        self.status_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.status_lb, 0, Qt.AlignmentFlag.AlignVCenter)
        self.prog_lb = _label("", "progress", 58)
        self.prog_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.prog_lb)

        self.btn_play = GlyphButton("play")
        self.btn_play.setObjectName("Icon")
        self.btn_play.setToolTip("开始 / 暂停 / 继续这个任务")
        self.btn_play.setAccessibleName("开始或暂停任务")
        self.btn_play.clicked.connect(lambda: self.playReq.emit(self.task))
        self.btn_stop = GlyphButton("stop")
        self.btn_stop.setObjectName("IconDanger")
        self.btn_stop.setToolTip("停止这个任务")
        self.btn_stop.setAccessibleName("停止任务")
        self.btn_stop.clicked.connect(lambda: self.stopReq.emit(self.task))
        self.btn_del = GlyphButton("close")
        self.btn_del.setObjectName("IconDanger")
        self.btn_del.setToolTip("从列表中删除这个任务")
        self.btn_del.setAccessibleName("删除任务")
        self.btn_del.clicked.connect(lambda: self.delReq.emit(self.task))
        lay.addWidget(self.btn_play)
        lay.addWidget(self.btn_stop)
        lay.addWidget(self.btn_del)

    # ── 只改"变了"的属性，省掉无意义的重绘 ──
    @staticmethod
    def _set_text(lb, text: str):
        if lb.text() != text:
            lb.setText(text)

    @staticmethod
    def _set_role(lb, role: str):
        if lb.property("role") != role:
            lb.setProperty("role", role)
            repolish(lb)

    def _set_state(self, state: str):
        if self._state != state:
            self._state = state
            self.setProperty("state", state)
            repolish(self)

    def refresh(self):
        t = self.task
        running, paused = t.running, t.paused
        blocked = bool(running and not paused and t.window_blocked)
        if blocked:
            state, status = "blocked", "窗口不匹配"
        elif running and not paused:
            state, status = "running", "运行中"
        elif paused:
            state, status = "paused", "已暂停"
        else:
            state, status = "stopped", "已停止"
        self._set_state(state)
        self._set_text(self.status_lb, status)
        # 播放键同时承担“暂停 / 继续”，图标要跟着状态走
        if running and not paused:
            self.btn_play.set_glyph("pause")
            tip = "暂停这个任务"
        elif paused:
            self.btn_play.set_glyph("play")
            tip = "继续这个任务"
        else:
            self.btn_play.set_glyph("play")
            tip = "开始这个任务"
        if self.btn_play.toolTip() != tip:
            self.btn_play.setToolTip(tip)

        if isinstance(t, ClickTask):
            self._set_text(self.prog_lb, str(t.click_count))
        else:
            m, s = divmod(max(t.remaining, 0), 60)
            self._set_text(self.prog_lb, f"{m:02d}:{s:02d}")

        pattern = (t.window_match or "").strip()
        if not pattern:
            if not self.window_lb.isHidden():
                self.window_lb.setVisible(False)
        else:
            if blocked:
                self.window_lb.set_full_text("当前前台窗口未命中，按键已暂停发送")
                self._set_role(self.window_lb, "warn")
            else:
                label = WINDOW_MODE_LABELS.get(t.window_mode, "包含")
                self.window_lb.set_full_text(f"窗口{label}：{pattern}")
                self._set_role(self.window_lb, "window")
            if self.window_lb.isHidden():
                self.window_lb.setVisible(True)

        # isHidden() 反映"是否被显式隐藏"，父窗口尚未显示时依然准确
        show_stop = bool(running or paused)
        if show_stop == self.btn_stop.isHidden():
            self.btn_stop.setVisible(show_stop)

    def is_running(self):
        return self.task.running or self.task.paused


class SequenceEditor(QDialog):
    """录入 / 编辑按键序列"""

    def __init__(self, parent=None, existing=None):
        super().__init__(parent)
        self.setWindowTitle("按键序列")
        self.setModal(True)
        self.setMinimumWidth(460)
        self._seq = [format_keys(parse_keys(str(s))) or str(s) for s in (existing or [])]
        self._recording = False
        self.recorder = KeyRecorder(self)
        self.recorder.captured.connect(self._append_key)
        self.recorder.cancelled.connect(self._finish_recording)
        self._build()
        self._render()
        self._stop_recording()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)
        outer.addWidget(_label("按键序列（录制时按 Esc 结束）：", "hint"))

        self.seq_lb = _label("", "seqbox")
        self.seq_lb.setMinimumHeight(46)
        self.seq_lb.setWordWrap(True)
        self.seq_lb.setMinimumWidth(0)
        self.seq_lb.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        outer.addWidget(self.seq_lb)

        self.rec_btn = QPushButton("● 开始录入")
        self.rec_btn.setObjectName("Warn")
        self.rec_btn.clicked.connect(self._toggle_recording)
        outer.addWidget(self.rec_btn)

        outer.addWidget(_label("或手动输入（逗号分隔，支持组合键 如  ctrl+shift+f5）：",
                               "hint"))
        self.manual_edit = QLineEdit()
        self.manual_edit.setPlaceholderText("例: a, ctrl+f9, space, enter")
        outer.addWidget(self.manual_edit)

        row = QHBoxLayout()
        b_append = QPushButton("追加到序列")
        b_append.clicked.connect(self._append_manual)
        row.addWidget(b_append)
        b_clear = QPushButton("清空")
        b_clear.setObjectName("Ghost")
        b_clear.clicked.connect(self._clear_seq)
        row.addWidget(b_clear)
        row.addStretch(1)
        outer.addLayout(row)

        bb = QHBoxLayout()
        self.btn_ok = QPushButton("确定")
        self.btn_ok.setObjectName("Primary")
        self.btn_ok.setAutoDefault(False)
        self.btn_ok.clicked.connect(self._on_ok)
        bb.addWidget(self.btn_ok)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("Ghost")
        self.btn_cancel.setAutoDefault(False)
        self.btn_cancel.clicked.connect(self.reject)
        bb.addWidget(self.btn_cancel)
        bb.addStretch(1)
        outer.addLayout(bb)

    def seq(self):
        return list(self._seq)

    def _render(self):
        txt = "   →   ".join(self._seq) if self._seq else "(空)"
        self.seq_lb.setText(txt)

    def _toggle_recording(self):
        if self._recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self):
        self._recording = True
        self._seq.clear()
        self._render()
        self.rec_btn.setText("■ 停止录入")
        self.rec_btn.setObjectName("Danger")
        repolish(self.rec_btn)
        # 录制期间：按钮/输入框不接收焦点，避免空格/回车误触
        self.rec_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.manual_edit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocus()
        if not self.recorder.start():
            self._stop_recording()
            QMessageBox.warning(self, "无法录入",
                                "启动键盘钩子失败。\n"
                                "请尝试以管理员身份运行本程序；\n"
                                "也可在下方手动输入按键名。")

    def keyPressEvent(self, e):
        if self._recording:
            if e.key() == Qt.Key.Key_Escape:
                self._stop_recording()
                self._render()
                e.accept()
                return
            e.accept()
            return
        super().keyPressEvent(e)

    def _finish_recording(self):
        if self._recording:
            self._stop_recording()
            self._render()

    def _append_key(self, combo):
        """KeyRecorder 录入到一个按键/组合键（已归一化）。"""
        if not self._recording:
            return
        self._seq.append(combo)
        self.seq_lb.setText("录制中  " + "   →   ".join(self._seq))

    def _stop_recording(self):
        self._recording = False
        self.recorder.stop()
        self.rec_btn.setText("● 开始录入")
        self.rec_btn.setObjectName("Warn")
        repolish(self.rec_btn)
        self.rec_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.manual_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._render()

    def _append_manual(self):
        raw = self.manual_edit.text().strip()
        if not raw:
            return
        bad = []
        for part in raw.split(","):
            s = part.strip()
            if not s:
                continue
            keys, err = validate_keys(s)
            if err:
                bad.append(f"  · {s}（{err}）")
                continue
            self._seq.append(format_keys(keys) or s)
        self.manual_edit.clear()
        self._render()
        if bad:
            QMessageBox.warning(self, "按键名有误",
                                "以下内容未加入序列：\n" + "\n".join(bad))

    def _clear_seq(self):
        self._seq.clear()
        self._render()

    def _on_ok(self):
        if not self._seq:
            QMessageBox.warning(self, "提示", "按键序列不能为空")
            return
        self._stop_recording()
        self.accept()

    def reject(self):
        self._stop_recording()
        super().reject()


# ══════════════════════════════════════════════════════════
#  统一下拉控件：圆角弹层 + 圆角列表项 + 自绘箭头
# ══════════════════════════════════════════════════════════
class RoundedItemDelegate(QStyledItemDelegate):
    """下拉列表项自绘：圆角高亮 + 当前项圆润对勾。

    默认的 QStyledItemDelegate 会跟着系统 / Fusion 风格画出直角选中框，
    深浅色下都不好看（深色下甚至看不出选中）。这里完全自绘：
      · 悬停 → 圆角浅底
      · 选中（键盘移动 / 鼠标按下） → 圆角强调色底 + 反白文字
      · 当前项 → 右侧一个圆角对勾
    """

    def __init__(self, combo: "QComboBox"):
        super().__init__(combo)
        self._combo = combo

    def sizeHint(self, option, index):      # noqa: N802 - Qt 命名
        base = super().sizeHint(option, index)
        return QSize(base.width() + 36, max(28, option.fontMetrics.height() + 12))

    def paint(self, painter, option, index):    # noqa: N802 - Qt 命名
        tokens = THEMES[current_theme()]
        text = str(index.data() or "")
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        try:
            is_current = index.row() == self._combo.currentIndex()
        except Exception:
            is_current = False

        if selected:
            bg, fg = QColor(tokens["accent"]), QColor(tokens["on_emphasis"])
        elif hovered:
            bg, fg = QColor(tokens["field_hover"]), QColor(tokens["fg"])
        else:
            bg, fg = None, QColor(tokens["fg"] if enabled else tokens["fg_subtle"])

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect.adjusted(2, 1, -2, -1)
        if bg is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, 7, 7)

        text_rect = rect.adjusted(12, 0, -30, 0)
        painter.setPen(fg)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            option.fontMetrics.elidedText(
                text, Qt.TextElideMode.ElideRight, max(0, text_rect.width())))

        if is_current:
            pen = QPen(fg)
            pen.setWidthF(2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            cx = rect.right() - 14
            cy = rect.center().y()
            check = QPainterPath()
            check.moveTo(cx - 4.6, cy + 0.2)
            check.lineTo(cx - 1.4, cy + 3.4)
            check.lineTo(cx + 4.8, cy - 3.6)
            painter.drawPath(check)
        painter.restore()


class _PopupCardFilter(QObject):
    """给下拉弹层容器自绘圆角卡片，压掉 Qt 默认的直角白底 + 1px 方框。

    弹层容器是 Qt 私有类 QComboBoxPrivateContainer：它自己实现 paintEvent，
    用 QStyle::PE_PanelMenu 画出一块**直角**底板（浅色白底 + 深色 1px 方框，
    深色主题下则是接近底色的方框，所以「有框但不明显」）。QSS 对这块底板
    无能为力，因此这里用事件过滤器接管 Paint 事件：自己画一张圆角卡片，
    然后返回 True 阻止默认绘制。容器带 WA_TranslucentBackground，圆角以外
    的像素保持透明，四角就是真正的圆角，不再出现突兀的直角框。
    """

    RADIUS = 9.0

    def __init__(self, combo: "ThemedComboBox"):
        super().__init__(combo)
        self._combo = combo

    def eventFilter(self, obj, event):      # noqa: N802 - Qt 命名
        if event.type() == QEvent.Type.Paint:
            try:
                self._paint_card(obj)
            except Exception:
                return False
            return True
        return False

    def _paint_card(self, widget) -> None:
        tokens = THEMES[current_theme()]
        painter = QPainter(widget)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setPen(QPen(QColor(tokens["border"]), 1.0))
            painter.setBrush(QColor(tokens["field_bg"]))
            painter.drawRoundedRect(rect, self.RADIUS, self.RADIUS)
        finally:
            painter.end()


class ThemedComboBox(QComboBox):
    """统一下拉框：自带圆角箭头 + 圆角半透明弹层 + 圆角列表项。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setItemDelegate(RoundedItemDelegate(self))
        self._popup_filter = _PopupCardFilter(self)
        view = self.view()
        if view is not None:
            view.setMouseTracking(True)         # 让列表项能收到 hover
            view.setFrameShape(QFrame.Shape.NoFrame)
            self._round_popup(view)

    def showPopup(self):                    # noqa: N802 - Qt 命名
        """每次弹出前再确认一次弹层外观（幂等，防止 Qt 重建容器后失效）。"""
        view = self.view()
        if view is not None:
            self._round_popup(view)
        super().showPopup()

    def _round_popup(self, view) -> None:
        """把下拉弹层改成无边框 + 半透明的圆角卡片。

        弹层本身就是独立的顶层窗口，与主窗口无关，所以改它的窗口标志
        不会影响主界面；这里还额外做了两层防御，确保不会误伤自己的窗口。
        """
        try:
            popup = view.window()
        except Exception:
            return
        if popup is None or not popup.isWindow() or popup is self.window():
            return
        try:
            popup.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            popup.setObjectName("ComboPopup")
            popup.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            popup.installEventFilter(self._popup_filter)
        except Exception:
            pass
        try:                                    # 列表本体不画底色，露出容器圆角
            view.setAutoFillBackground(False)
            view.viewport().setAutoFillBackground(False)
        except Exception:
            pass

    def _arrow_color(self) -> QColor:
        tokens = THEMES[current_theme()]
        if not self.isEnabled():
            return QColor(tokens["fg_subtle"])
        try:
            opened = self.view().isVisible()
        except Exception:
            opened = False
        if opened or self.underMouse() or self.hasFocus():
            return QColor(tokens["accent"])
        return QColor(tokens["fg_muted"])

    def paintEvent(self, event):            # noqa: N802 - Qt 命名
        super().paintEvent(event)
        if self.width() < 34:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._arrow_color())
        pen.setWidthF(1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx = self.width() - 17
        cy = self.height() / 2.0 + 0.5
        arrow = QPainterPath()
        arrow.moveTo(cx - 4.6, cy - 2.4)
        arrow.lineTo(cx, cy + 2.4)
        arrow.lineTo(cx + 4.6, cy - 2.4)
        painter.drawPath(arrow)
        painter.end()

    def wheelEvent(self, event):            # noqa: N802 - Qt 命名
        # 放在滚动区域内时，滚轮不应该顺手改掉选项
        event.ignore()


# ══════════════════════════════════════════════════════════
#  配置页面板
# ══════════════════════════════════════════════════════════
class WindowCombo(ThemedComboBox):
    """可编辑下拉框：点开时实时列出当前所有可见窗口标题，也能直接手输。

    特意保留了 QLineEdit 的常用接口（text / setText / textChanged），
    这样它可以直接顶替原来的输入框，外部代码不用改。
    """

    textChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(18)
        self.setMinimumContentsLength(18)
        self.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._last_titles: list[str] = []
        try:
            self.lineEdit().setPlaceholderText("留空 = 不限制")
            self.lineEdit().setClearButtonEnabled(True)
        except Exception:
            pass
        self.editTextChanged.connect(self.textChanged)

    # ── QLineEdit 兼容接口 ──
    def text(self) -> str:
        return self.currentText()

    def setText(self, value) -> None:
        try:
            self.setEditText("" if value is None else str(value))
        except Exception:
            pass

    def refresh_windows(self) -> int:
        """重新枚举窗口标题填入下拉列表，保留用户已输入的内容。

        窗口列表没变时直接复用现有条目：既省掉 clear/addItems 引发的
        模型重置与重绘，也避免下拉框在每次展开时闪一下。
        """
        current = self.currentText()
        titles = list_window_titles()
        if titles == self._last_titles and self.count() == len(titles):
            return len(titles)
        self._last_titles = list(titles)
        blocked = self.blockSignals(True)
        try:
            self.clear()
            self.addItems(titles)
            self.setEditText(current)
        finally:
            self.blockSignals(blocked)
        return len(titles)

    def showPopup(self):
        # 每次展开都刷新一遍，避免列出早已关闭的窗口
        self.refresh_windows()
        super().showPopup()


class PagePanel(QWidget):
    dataChanged = pyqtSignal()

    def __init__(self, page: Page, parent=None):
        super().__init__(parent)
        self.page = page
        self.rows: list[TaskRow] = []
        self._timer_seq: list = []
        self._stat_text = ""
        self._grab_timer = None
        self._grab_left = 0
        self._build()
        self._rebuild_rows()
        self._refresh_stats()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)

        # ── 添加任务卡片 ──
        add_card = Card()
        al = QVBoxLayout(add_card)
        al.setContentsMargins(18, 14, 18, 16)
        al.setSpacing(12)

        card_head = QHBoxLayout()
        card_head.setSpacing(8)
        card_head.addWidget(_label("新建任务", "cardTitle"))
        card_head.addWidget(_label("参数改动会自动保存", "hint"))
        card_head.addStretch(1)
        al.addLayout(card_head)

        mode_row = QHBoxLayout()
        mode_row.addWidget(_label("任务类型"))
        self.mode_combo = ThemedComboBox()
        self.mode_combo.addItems(["连点", "定时序列"])
        self.mode_combo.setFixedWidth(150)
        self.mode_combo.setToolTip(
            "任务类型：\n"
            "· 连点 —— 按固定间隔反复发送同一个按键\n"
            "· 定时序列 —— 倒计时结束后依次发送序列里的按键")
        self.mode_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        mode_row.addWidget(self.mode_combo)
        mode_row.addStretch(1)
        al.addLayout(mode_row)

        # 连点参数
        self.click_grp = QWidget()
        cg = QHBoxLayout(self.click_grp)
        cg.setContentsMargins(0, 0, 0, 0)
        cg.setSpacing(8)
        cg.addWidget(_label("按键"))
        self.click_key = QLineEdit("a")
        self.click_key.setFixedWidth(110)
        self.click_key.setPlaceholderText("如 a 或 ctrl+f9")
        cg.addWidget(self.click_key)
        self.click_rec_btn = QPushButton("● 录入")
        self.click_rec_btn.setObjectName("Warn")
        self.click_rec_btn.setFixedWidth(72)
        self.click_rec_btn.setToolTip("按下要连点的按键（支持组合键），无需手动输入")
        self.click_rec_btn.clicked.connect(self._record_click_key)
        cg.addWidget(self.click_rec_btn)
        cg.addWidget(_label("间隔"))
        self.click_interval = QLineEdit("100")
        self.click_interval.setFixedWidth(60)
        self.click_interval.setValidator(QIntValidator(MIN_INTERVAL_MS, 3600000, self))
        cg.addWidget(self.click_interval)
        cg.addWidget(_label("ms"))
        cg.addStretch(1)
        al.addWidget(self.click_grp)

        # 定时序列参数（整块用强调色底托起来，浅色/深色下都一眼可辨）
        self.timer_grp = QWidget()
        self.timer_grp.setObjectName("TimerGroup")
        tv = QVBoxLayout(self.timer_grp)
        tv.setContentsMargins(12, 10, 12, 12)
        tv.setSpacing(8)
        r1 = QHBoxLayout()
        r1.addWidget(_label("倒计时"))
        self.tmin_edit = QLineEdit("0")
        self.tmin_edit.setFixedWidth(48)
        self.tmin_edit.setValidator(QIntValidator(0, 999, self))
        r1.addWidget(self.tmin_edit)
        r1.addWidget(_label("分"))
        self.tsec_edit = QLineEdit("10")
        self.tsec_edit.setFixedWidth(48)
        self.tsec_edit.setValidator(QIntValidator(0, 59, self))
        r1.addWidget(self.tsec_edit)
        r1.addWidget(_label("秒"))
        r1.addWidget(_label("   按键间隔"))
        self.gap_edit = QLineEdit("200")
        self.gap_edit.setFixedWidth(56)
        self.gap_edit.setValidator(QIntValidator(16, 60000, self))
        r1.addWidget(self.gap_edit)
        r1.addWidget(_label("ms"))
        r1.addStretch(1)
        tv.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(_label("按键序列"))
        self.seq_btn = QPushButton("点击设置序列")
        self.seq_btn.setObjectName("SeqBtn")
        self.seq_btn.setProperty("filled", "false")
        self.seq_btn.setToolTip("点击编辑按键序列")
        self.seq_btn.clicked.connect(self._edit_seq)
        r2.addWidget(self.seq_btn, 1)
        tv.addLayout(r2)

        self.timer_grp.hide()
        al.addWidget(self.timer_grp)

        # 前台窗口匹配（连点 / 定时都适用）：可编辑下拉，点开即列出当前窗口
        r3 = QHBoxLayout()
        r3.setSpacing(8)
        r3.addWidget(_label("仅在前台窗口匹配时生效"))
        self.window_edit = WindowCombo()
        self.window_edit.setPlaceholderText("留空 = 不限制；点开下拉选窗口，也可直接输入关键词")
        self.window_edit.setToolTip(
            "点开下拉框会实时列出当前所有可见窗口的标题，选中即可；\n"
            "也可以直接输入关键词，配合右侧「包含 / 精确 / 正则」使用")
        r3.addWidget(self.window_edit, 1)
        self.window_mode_combo = ThemedComboBox()
        for m in WINDOW_MODES:
            self.window_mode_combo.addItem(WINDOW_MODE_LABELS[m], m)
        self.window_mode_combo.setFixedWidth(92)
        self.window_mode_combo.setToolTip("窗口标题的匹配方式：包含 / 精确 / 正则")
        self.window_mode_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        r3.addWidget(self.window_mode_combo)
        self.window_grab_btn = QPushButton("抓取当前窗口")
        self.window_grab_btn.setObjectName("Ghost")
        self.window_grab_btn.setToolTip("把当前前台窗口的标题填入左侧输入框")
        self.window_grab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.window_grab_btn.clicked.connect(self._grab_window)
        r3.addWidget(self.window_grab_btn)
        al.addLayout(r3)

        add_btn = QPushButton("＋  添加到任务列表")
        add_btn.setObjectName("Primary")
        add_btn.clicked.connect(self._add_task)
        al.addWidget(add_btn)
        root.addWidget(add_card)

        # ── 任务列表卡片 ──
        list_card = Card()
        ll = QVBoxLayout(list_card)
        ll.setContentsMargins(16, 14, 16, 14)
        ll.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(_label("任务列表", "cardTitle"))
        self.stat_lb = _label("", "badge")
        head.addWidget(self.stat_lb)
        head.addStretch(1)
        b_clear = QPushButton("清空")
        b_clear.setObjectName("Ghost")
        b_clear.clicked.connect(self._clear_all)
        head.addWidget(b_clear)
        ll.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("TaskContainer")
        self.task_layout = QVBoxLayout(self.container)
        self.task_layout.setContentsMargins(2, 2, 4, 2)
        self.task_layout.setSpacing(8)

        # 空状态：logo + 一句话说明，不再是屏幕中央一行灰字
        self.empty_box = QWidget()
        ev = QVBoxLayout(self.empty_box)
        ev.setContentsMargins(0, 36, 0, 36)
        ev.setSpacing(7)
        _empty_icon = QLabel()
        _empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _empty_pm = _logo_pixmap(58)
        if not _empty_pm.isNull():
            _empty_icon.setPixmap(_empty_pm)
        else:
            _empty_icon.hide()
        ev.addWidget(_empty_icon)
        self.empty_lb = _label("还没有任务", "emptyTitle")
        self.empty_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(self.empty_lb)
        empty_hint = _label(
            "在上方选择「连点」或「定时序列」，添加第一条任务", "emptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint.setWordWrap(True)
        ev.addWidget(empty_hint)
        self.task_layout.addWidget(self.empty_box)
        self.task_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        ll.addWidget(self.scroll, 1)
        root.addWidget(list_card, 1)

    def _mode_changed(self, i):
        self.click_grp.setVisible(i == 0)
        self.timer_grp.setVisible(i == 1)

    # ── 抓取前台窗口 ──
    def _grab_window(self):
        """开始倒数抓取：点击按钮的瞬间前台是本程序自己，直接读只会抓到自己。

        所以先倒数 GRAB_COUNTDOWN_SEC 秒（按钮上实时显示剩余秒数），
        让用户切到目标窗口，倒数结束后再读前台窗口标题。
        """
        if self._grab_timer is not None and self._grab_timer.isActive():
            return
        self._grab_left = GRAB_COUNTDOWN_SEC
        self._set_grab_button(True)
        self._grab_status(
            f"请在 {GRAB_COUNTDOWN_SEC} 秒内切换到目标窗口，倒数结束后自动抓取…", 0)
        self._tick_grab_countdown()

    def _set_grab_button(self, busy: bool) -> None:
        """抓取期间按钮显示剩余秒数并临时禁用，避免重复触发。"""
        try:
            self.window_grab_btn.setEnabled(not busy)
            if not busy:
                self.window_grab_btn.setText("抓取当前窗口")
        except Exception:
            pass

    def _tick_grab_countdown(self):
        if self._grab_left > 0:
            try:
                self.window_grab_btn.setText(f"{self._grab_left} 秒…")
            except Exception:
                pass
            self._grab_left -= 1
            if self._grab_timer is None:
                self._grab_timer = QTimer(self)
                self._grab_timer.setSingleShot(False)
                self._grab_timer.timeout.connect(self._tick_grab_countdown)
            self._grab_timer.start(1000)
            return
        if self._grab_timer is not None:
            self._grab_timer.stop()
        self._set_grab_button(False)
        self._apply_grabbed_window()

    def _apply_grabbed_window(self):
        """读取当前前台窗口并写入输入框（倒数结束后调用，也可直接调用）。"""
        title = foreground_window_title()
        if not title:
            QMessageBox.information(self, "提示", "未能读取当前前台窗口标题。")
            self._grab_status("未能读取当前前台窗口标题", 3000)
            return
        if foreground_window_is_self():
            QMessageBox.information(
                self, "提示",
                "抓到的仍然是本程序自己的窗口。\n"
                "请先切换到目标窗口，再点「抓取当前窗口」。\n"
                "（也可以直接点开下拉框，从窗口列表里选）")
            self._grab_status("未检测到其它前台窗口，请先切到目标窗口", 4000)
            return
        self.window_edit.refresh_windows()   # 顺手把最新窗口列表刷进下拉
        self.window_edit.setText(title)
        if not title in [self.window_edit.itemText(i)
                         for i in range(self.window_edit.count())]:
            # 下拉里没有就补一条，避免看起来"没抓到"
            self.window_edit.insertItem(0, title)
        proc = foreground_process_name()
        msg = f"已抓取窗口标题：{title}" + (f"（{proc}）" if proc else "")
        self._grab_status(msg, 4000)

    def _grab_status(self, msg: str, timeout: int = 4000):
        """状态栏提示：状态栏是被动读取的，这里只做尽力而为的提示。"""
        parent = self.window()
        try:
            if hasattr(parent, "show_status"):
                parent.show_status(msg, timeout)
            elif hasattr(parent, "statusBar"):
                parent.statusBar().showMessage(msg, timeout)
        except Exception:
            pass

    def _record_click_key(self):
        """打开按键录入对话框，把录入到的按键填回输入框。"""
        dlg = KeyCaptureDialog(self, self.click_key.text().strip())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        value = dlg.value().strip()
        if not value:
            QMessageBox.warning(self, "提示", "尚未录入任何按键")
            return
        keys, err = validate_keys(value)
        if err:
            QMessageBox.warning(self, "按键名有误", err)
            return
        self.click_key.setText(format_keys(keys) or value)

    def _edit_seq(self):
        dlg = SequenceEditor(self, self._timer_seq)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._timer_seq = dlg.seq()
            self._refresh_seq_btn()

    def _refresh_seq_btn(self):
        if self._timer_seq:
            # 按钮只显示摘要，完整序列放 tooltip；点开编辑器仍能看到全部步骤
            self.seq_btn.setText(summarize_sequence(self._timer_seq))
            self.seq_btn.setToolTip(
                "完整序列：" + "   →   ".join(self._timer_seq))
            filled = "true"
        else:
            self.seq_btn.setText("点击设置序列")
            self.seq_btn.setToolTip("点击编辑按键序列")
            filled = "false"
        if self.seq_btn.property("filled") != filled:
            self.seq_btn.setProperty("filled", filled)
            repolish(self.seq_btn)

    def _window_settings(self) -> tuple[str, str]:
        """读取界面上当前的窗口匹配设置。"""
        pattern = self.window_edit.text().strip()
        idx = self.window_mode_combo.currentIndex()
        mode = WINDOW_MODES[idx] if 0 <= idx < len(WINDOW_MODES) else "contains"
        return pattern, mode

    def _add_task(self):
        pattern, mode = self._window_settings()
        if pattern and mode == "regex":
            try:
                re.compile(pattern)
            except re.error:
                QMessageBox.warning(self, "正则表达式无效",
                                    "窗口标题的正则表达式无法编译，请检查后重试。")
                return
        if self.mode_combo.currentIndex() == 0:
            keys, err = validate_keys(self.click_key.text())
            if err:
                QMessageBox.warning(self, "按键名有误", err)
                return
            try:
                ms = max(int(self.click_interval.text() or 100), MIN_INTERVAL_MS)
            except ValueError:
                QMessageBox.warning(self, "提示", "间隔必须为整数(毫秒)")
                return
            key_text = format_keys(keys) or self.click_key.text().strip()
            self.click_key.setText(key_text)
            task = ClickTask(key_text, ms, window_match=pattern, window_mode=mode)
        else:
            if not self._timer_seq:
                QMessageBox.warning(self, "提示", "请先设置按键序列")
                return
            try:
                m = int(self.tmin_edit.text() or 0)
                s = int(self.tsec_edit.text() or 0)
                gap = max(int(self.gap_edit.text() or 200), MIN_INTERVAL_MS)
            except ValueError:
                QMessageBox.warning(self, "提示", "时间/间隔必须为整数")
                return
            if m < 0 or s < 0:
                QMessageBox.warning(self, "提示", "时间不能为负数")
                return
            if m == 0 and s == 0:
                QMessageBox.warning(self, "提示", "倒计时不能为 0")
                return
            task = TimerTask(list(self._timer_seq), m, s, gap,
                             window_match=pattern, window_mode=mode)
        self.page.tasks.append(task)
        self._rebuild_rows()
        self.dataChanged.emit()

    def _rebuild_rows(self):
        for r in self.rows:
            r.deleteLater()
        self.rows.clear()
        self.empty_box.setVisible(len(self.page.tasks) == 0)
        for t in self.page.tasks:
            row = TaskRow(t)
            row.playReq.connect(self._on_play)
            row.stopReq.connect(self._on_stop)
            row.delReq.connect(self._on_delete)
            self.rows.append(row)
            self.task_layout.insertWidget(self.task_layout.count() - 1, row)
        self._refresh_stats()

    def _on_play(self, t):
        if t.running:
            t.toggle_pause()
        else:
            t.start()
        self._refresh_rows()
        self.dataChanged.emit()

    def _on_stop(self, t):
        t.stop()
        self._refresh_rows()
        self.dataChanged.emit()

    def _on_delete(self, t):
        t.stop()
        self.page.tasks.remove(t)
        self._rebuild_rows()
        self.dataChanged.emit()

    def start_all(self):
        for t in self.page.tasks:
            t.start()
        self._refresh_rows()

    def stop_all(self):
        stop_tasks(self.page.tasks)
        self._refresh_rows()

    def _clear_all(self):
        stop_tasks(self.page.tasks)
        self.page.tasks.clear()
        self._rebuild_rows()
        self.dataChanged.emit()

    def _refresh_rows(self):
        for r in self.rows:
            r.refresh()

    def has_live_tasks(self) -> bool:
        """当前页是否还有运行中 / 暂停中的任务（决定轮询频率）。"""
        return any(t.running or t.paused for t in self.page.tasks)

    def _refresh_stats(self):
        n = len(self.page.tasks)
        run = sum(1 for t in self.page.tasks if t.running)
        text = f"{n} 个任务  ·  {run} 运行中"
        if text != self._stat_text:
            self._stat_text = text
            self.stat_lb.setText(text)

    def page_name(self):
        return self.page.name


# ══════════════════════════════════════════════════════════
#  主窗口
# ══════════════════════════════════════════════════════════
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 应用级字体只设一次（不再靠 QSS 的 * 选择器逐个控件设置）
        _ensure_app_font()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(920, 640)
        self.resize(1080, 740)
        # 程序图标（logo.png 缺失时自动降级为无图标，不影响运行）
        _icon = app_icon()
        if not _icon.isNull():
            self.setWindowIcon(_icon)
        # 点窗口空白处时让输入框失焦（否则聚焦边框会一直挂着）
        install_focus_clearer()
        self.pages: list[Page] = []
        self.panels: list[PagePanel] = []
        self.theme_name = DEFAULT_THEME
        self._cfg_theme: str | None = None
        self._build()
        self._load_config()
        # 配置里没有主题时跟随系统（首次运行）
        self.set_theme(self._cfg_theme or system_theme(), apply=False)
        if not self.pages:
            self.pages = [Page("配置1")]
        self._rebuild_stack()
        ensure_config_dir(CONFIG_PATH)
        self.poller = QTimer(self)
        self.poller.setTimerType(Qt.TimerType.CoarseTimer)
        self.poller.timeout.connect(self._poll)
        self.poller.start(POLL_IDLE_MS)
        # 配置写入防抖：连续改参数只在停手 250ms 后落盘一次，
        # 关闭窗口时 closeEvent 会强制 flush，不会丢配置。
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._save_timer.timeout.connect(self._save)
        # 热键回调在 keyboard 钩子线程触发，必须经信号转回主线程再操作 UI
        self._bridge = _MainBridge()
        self._bridge.toggleAll.connect(self._hotkey_toggle)
        self._bridge.panicAll.connect(self._hotkey_panic)
        self._hotkey_names: list[str] = []
        self._setup_hotkey()
        self._center()
        # 升级提示：旧配置被自动搬到程序目录时说一声，免得用户以为"任务没了"
        if getattr(self, "_migrated_from", None):
            self.show_status(f"已把旧配置迁移到程序目录：{CONFIG_PATH}", 8000)

    def _build(self):
        central = QWidget()
        central.setObjectName("AppRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── 左侧栏：品牌 + 导航（参考清风设置页的图标侧栏） ──
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(212)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        self.logo_lb = QLabel()
        self.logo_lb.setFixedSize(38, 38)
        self.logo_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _pm = _logo_pixmap(38)
        if not _pm.isNull():
            self.logo_lb.setPixmap(_pm)
        else:
            self.logo_lb.hide()
        brand.addWidget(self.logo_lb)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        brand_text.addWidget(_label(APP_NAME, "brandTitle"))
        brand_text.addWidget(_label(f"v{__version__} · 本地工具", "brandSub"))
        brand.addLayout(brand_text)
        brand.addStretch(1)
        sl.addLayout(brand)
        sl.addSpacing(6)
        sl.addWidget(_label("连点 · 定时序列 · 窗口锁定", "brandSub"))
        sl.addSpacing(14)

        sl.addWidget(_label("工作区", "navSection"))
        self.nav_task = QPushButton("任务")
        self.nav_task.setObjectName("Nav")
        self.nav_task.setProperty("selected", "true")
        self.nav_task.setToolTip("任务列表与新建任务")
        self.nav_task.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_task.clicked.connect(self._focus_tasks)
        sl.addWidget(self.nav_task)

        sl.addSpacing(8)
        sl.addWidget(_label("偏好", "navSection"))
        self.btn_theme = QPushButton("")
        self.btn_theme.setObjectName("Nav")
        self.btn_theme.setToolTip("在浅色 / 深色主题之间切换（会自动记住）")
        self.btn_theme.clicked.connect(self._toggle_theme)
        sl.addWidget(self.btn_theme)
        nav_dir = QPushButton("配置目录")
        nav_dir.setObjectName("Nav")
        nav_dir.setToolTip("打开 clicker_config.json 所在文件夹")
        nav_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        nav_dir.clicked.connect(self._open_config_dir)
        sl.addWidget(nav_dir)
        nav_about = QPushButton("关于")
        nav_about.setObjectName("Nav")
        nav_about.setCursor(Qt.CursorShape.PointingHandCursor)
        nav_about.clicked.connect(self._show_about)
        sl.addWidget(nav_about)

        sl.addStretch(1)
        sl.addWidget(_label("配置自动保存到程序目录", "brandSub"))
        root.addWidget(side)

        # ── 右侧内容区：标题 + 页面工具条 + 任务卡片 ──
        content = QWidget()
        content.setObjectName("Content")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)

        chead = QWidget()
        chead.setObjectName("ContentHeader")
        chead.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ch = QHBoxLayout(chead)
        ch.setContentsMargins(26, 20, 26, 12)
        ch.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_box.addWidget(_label("任务", "pageTitle"))
        title_box.addWidget(_label(
            "连点 · 定时序列 · 多配置页 · 前台窗口锁定", "subtitle"))
        ch.addLayout(title_box)
        ch.addStretch(1)
        self.btn_start_all = QPushButton("全部开始")
        self.btn_start_all.setObjectName("Primary")
        self.btn_start_all.clicked.connect(self._start_all)
        ch.addWidget(self.btn_start_all)
        self.btn_stop_all = QPushButton("全部停止")
        self.btn_stop_all.setObjectName("Danger")
        self.btn_stop_all.clicked.connect(self._stop_all)
        ch.addWidget(self.btn_stop_all)
        cv.addWidget(chead)

        bar = QWidget()
        bar.setObjectName("Toolbar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(26, 0, 26, 12)
        bl.setSpacing(9)
        bl.addWidget(_label("当前页", "muted"))

        self.page_combo = ThemedComboBox()
        self.page_combo.setFixedWidth(170)
        self.page_combo.setToolTip("切换配置页：每一页都有自己独立的任务列表")
        self.page_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_combo.currentIndexChanged.connect(self._switch_page)
        bl.addWidget(self.page_combo)

        b_add = QPushButton("＋ 新配置页")
        b_add.setObjectName("Ghost")
        b_add.clicked.connect(self._add_page)
        bl.addWidget(b_add)
        b_rename = QPushButton("重命名")
        b_rename.setObjectName("Ghost")
        b_rename.clicked.connect(self._rename_page)
        bl.addWidget(b_rename)
        b_del = QPushButton("删除页")
        b_del.setObjectName("Ghost")
        b_del.clicked.connect(self._del_page)
        bl.addWidget(b_del)

        bl.addStretch(1)
        bl.addWidget(_label("改动自动保存", "hint"))
        cv.addWidget(bar)

        self.stack = QStackedWidget()
        cv.addWidget(self.stack, 1)
        root.addWidget(content, 1)


        # 状态栏：左侧是临时消息（会被新消息顶掉），
        # 右侧的快捷键提示是常驻控件 —— 打开对话框、切页、抓取窗口都不会让它消失。
        bar = self.statusBar()
        bar.setSizeGripEnabled(False)
        self.local_hint = _label("● 本地运行 · 不联网", "local")
        self.local_hint.setToolTip("纯本地程序：不采集、不上传任何数据")
        bar.addPermanentWidget(self.local_hint)
        self.hotkey_hint = _label("", "hint")
        self.hotkey_hint.setObjectName("HotkeyHint")
        self.hotkey_hint.setToolTip("全局热键在任何窗口下都生效")
        bar.addPermanentWidget(self.hotkey_hint)
        # 右侧留白：状态栏最后一项不贴屏幕边缘
        edge = QWidget()
        edge.setFixedWidth(12)
        bar.addPermanentWidget(edge)
        self.show_status("就绪   ·   配置自动保存", 3000)

    def _refresh_hotkey_hint(self):
        """刷新状态栏里常驻的快捷键提示（热键注册结果变化时调用）。"""
        if self._hotkey_names:
            names = "   ·   ".join(self._hotkey_names)
            text = f"热键：{names}"
        else:
            text = "热键：注册失败（可尝试以管理员身份运行）"
        try:
            if self.hotkey_hint.text() != text:
                self.hotkey_hint.setText(text)
        except Exception:
            pass

    def show_status(self, msg: str, timeout: int = 3000):
        """显示一条临时状态消息；常驻的快捷键提示不受影响。"""
        try:
            self.statusBar().showMessage(msg, timeout)
        except Exception:
            pass

    def _focus_tasks(self):
        """侧栏「任务」：把焦点交给当前任务列表并滚回顶部。"""
        panel = self._current_panel()
        if panel is not None:
            panel.scroll.setFocus()
            panel.scroll.verticalScrollBar().setValue(0)

    def resizeEvent(self, event):       # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        # 窄窗时状态栏放不下“本地运行 · 不联网”和热键两段，优先保留热键
        try:
            if hasattr(self, "local_hint"):
                self.local_hint.setVisible(self.width() >= 980)
        except Exception:
            pass

    def _center(self):
        scr = QApplication.primaryScreen()
        if scr:
            geo = self.frameGeometry()
            geo.moveCenter(scr.availableGeometry().center())
            self.move(geo.topLeft())

    # ── 主题 ──
    def _sync_theme_button(self):
        other = "浅色" if self.theme_name == "dark" else "深色"
        text = f"切换到{other}"
        if self.btn_theme.text() != text:
            self.btn_theme.setText(text)

    def set_theme(self, name: str, apply: bool = True) -> str:
        """切换主题并同步按钮文字；apply=True 时立刻整窗重新应用样式表。

        样式表只设到本窗口，不设到 QApplication：程序里所有控件——对话框、
        下拉弹层、右键菜单、提示气泡——都是本窗口的后代，视觉结果完全一致
        （选择器结构一样，本窗口这份生效），而 Qt 只需要重算这一棵子树。
        实测整窗换肤 100~120ms → 35~44ms，点「切换到浅色/深色」不再卡一下。
        """
        self.theme_name = set_current_theme(name)
        self._sync_theme_button()
        if apply:
            app = QApplication.instance()
            # 换肤期间先关掉重绘，避免每个控件边重算样式边闪一下
            self.setUpdatesEnabled(False)
            try:
                if app is not None and app.styleSheet():
                    # main() 启动时给整个应用设过一份样式表。必须先清掉它再设本窗口的：
                    # 反过来的话 Qt 要按"旧 app 表 + 新窗口表"重算一遍（实测 ~170ms），
                    # 先清（~9ms）再设（~30ms）才快。
                    app.setStyleSheet("")
                self.setStyleSheet(make_qss(self.theme_name))
            finally:
                self.setUpdatesEnabled(True)
            self.update()
        return self.theme_name

    def _toggle_theme(self):
        self.set_theme("light" if self.theme_name == "dark" else "dark")
        self._save()

    # ── 选项菜单 ──
    def _open_config_dir(self):
        try:
            directory = ensure_config_dir(CONFIG_PATH)
            os.startfile(directory)      # 失败/非 Windows 一律静默
        except Exception:
            pass

    def _show_about(self):
        text = (f"{APP_NAME}  v{__version__}\n\n"
                f"配置文件：\n{CONFIG_PATH}\n\n"
                "本版默认把配置放在程序（exe）同目录的 "
                f"{CONFIG_FILENAME}，\n"
                "整个文件夹拷到别的电脑，配置和任务都会跟着走，不会丢。\n\n"
                "全局热键：\n"
                "  Ctrl+`   开始 / 停止当前配置页\n"
                "  F6       全部停止（紧急停止）\n\n"
                "纯本地程序，不联网：不采集、不上传任何数据。")
        QMessageBox.information(self, "关于", text)

    def _rebuild_stack(self):
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self.panels.clear()
        for p in self.pages:
            panel = PagePanel(p)
            panel.dataChanged.connect(self._panel_changed)
            self.stack.addWidget(panel)
            self.panels.append(panel)
        self.page_combo.blockSignals(True)
        self.page_combo.clear()
        for p in self.pages:
            self.page_combo.addItem(p.name)
        self.page_combo.blockSignals(False)
        if self.pages:
            self.page_combo.setCurrentIndex(0)
            self.stack.setCurrentIndex(0)

    def _switch_page(self, i):
        if 0 <= i < self.stack.count():
            self.stack.setCurrentIndex(i)
            panel = self._current_panel()
            if panel is not None:
                panel._refresh_rows()
                panel._refresh_stats()
                self._sync_poll_interval()

    def _add_page(self):
        p = Page(f"配置{len(self.pages) + 1}")
        self.pages.append(p)
        self._rebuild_stack()
        self.page_combo.setCurrentIndex(len(self.pages) - 1)
        self._save()

    def _rename_page(self):
        i = self.stack.currentIndex()
        if not (0 <= i < len(self.pages)):
            return
        name, ok = QInputDialog.getText(self, "重命名", "新名称:", text=self.pages[i].name)
        if ok and name.strip():
            self.pages[i].name = name.strip()
            self._rebuild_stack()
            self.page_combo.setCurrentIndex(i)  # 保持当前页不变
            self._save()

    def _del_page(self):
        if len(self.pages) <= 1:
            QMessageBox.information(self, "提示", "至少保留一个配置页")
            return
        i = self.stack.currentIndex()
        if not (0 <= i < len(self.pages)):
            return
        stop_tasks(self.pages[i].tasks)
        del self.pages[i]
        self._rebuild_stack()
        # 删除后停留在原位置（最后一页则前移）
        self.page_combo.setCurrentIndex(max(min(i, len(self.pages) - 1), 0))
        self._save()

    def _current_panel(self):
        i = self.stack.currentIndex()
        if 0 <= i < len(self.panels):
            return self.panels[i]
        return None

    def _start_all(self):
        p = self._current_panel()
        if p:
            p.start_all()

    def _stop_all(self):
        p = self._current_panel()
        if p:
            p.stop_all()

    def _hotkey_toggle(self):
        if is_recording():
            return          # 录入按键时不响应全局热键
        p = self._current_panel()
        if p:
            if any(t.running for t in p.page.tasks):
                p.stop_all()
            else:
                p.start_all()

    def _setup_hotkey(self):
        hotkeys = []
        for combo, signal in (("ctrl+`", self._bridge.toggleAll),
                              ("f6", self._bridge.panicAll)):
            try:
                keyboard.add_hotkey(combo, signal.emit)
                hotkeys.append(combo)
            except Exception:
                continue
        self._hotkey_names = ["Ctrl+` 开始/停止" if c == "ctrl+`" else "F6 全部停止"
                              for c in hotkeys]
        self._refresh_hotkey_hint()
        if hotkeys:
            self.show_status("就绪   ·   配置自动保存", 3000)
        else:
            self.show_status("就绪   ·   全局热键注册失败（可尝试以管理员身份运行）", 5000)

    def _hotkey_panic(self):
        """F6：停掉所有页面的全部任务（紧急停止）。"""
        if is_recording():
            return          # 正在录入按键（可能就是 F6）时不触发
        stop_tasks(t for page in self.pages for t in page.tasks)
        panel = self._current_panel()
        if panel is not None:
            panel._refresh_rows()
            panel._refresh_stats()
        self.show_status("已全部停止（F6）", 3000)

    def _set_poll_interval(self, ms: int):
        if self.poller.interval() != ms:
            self.poller.setInterval(ms)

    def _sync_poll_interval(self):
        """按当前页是否有活任务切换刷新频率：运行中 100ms，空闲 1s。"""
        panel = self._current_panel()
        active = panel is not None and panel.has_live_tasks()
        self._set_poll_interval(POLL_ACTIVE_MS if active else POLL_IDLE_MS)

    def _poll(self):
        # 只刷新当前可见面板；窗口隐藏 / 最小化时不刷新，省掉无意义的唤醒。
        # 行内刷新只写"变了"的值，值没变不会触发重绘。
        panel = self._current_panel()
        if panel is None or not self.isVisible() or self.isMinimized():
            self._set_poll_interval(POLL_IDLE_MS)
            return
        panel._refresh_rows()
        panel._refresh_stats()
        self._set_poll_interval(
            POLL_ACTIVE_MS if panel.has_live_tasks() else POLL_IDLE_MS)

    def _panel_changed(self):
        """面板内容变化：合并写入配置，并按运行状态调整轮询频率。"""
        self._request_save()
        self._sync_poll_interval()

    def _request_save(self):
        """防抖保存：连续操作只在停手 250ms 后写一次盘。"""
        timer = getattr(self, "_save_timer", None)
        if timer is None:
            self._save()
            return
        timer.start(SAVE_DEBOUNCE_MS)

    def _save(self):
        try:
            data = {
                "version": CONFIG_VERSION,
                "theme": self.theme_name,
                "pages": [p.to_dict() for p in self.pages],
            }
            ensure_config_dir(CONFIG_PATH)
            tmp = CONFIG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, CONFIG_PATH)  # 原子替换，避免写一半损坏配置
        except Exception:
            pass

    def _load_config(self):
        """读取配置：兼容 v1.1.0 的旧格式（顶层直接是页面数组）。"""
        self._cfg_theme = None
        # v1.2.4：便携位置还没有配置时，把旧位置（%APPDATA%）的旧配置
        # 复制过来，别让用户升级完发现"任务全没了"（只复制不删除）
        self._migrated_from = migrate_legacy_config()
        try:
            if not os.path.exists(CONFIG_PATH):
                return
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        if isinstance(data, dict):
            theme = data.get("theme")
            if theme in THEMES:
                self._cfg_theme = theme
            pages = data.get("pages", [])
        elif isinstance(data, list):
            pages = data                      # v1.1.0 旧格式
        else:
            pages = []
        if isinstance(pages, list):
            self.pages = [Page.from_dict(d) for d in pages if isinstance(d, dict)]

    def closeEvent(self, event):
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        timer = getattr(self, "_save_timer", None)
        if timer is not None:
            timer.stop()
        stop_tasks(t for p in self.pages for t in p.tasks)
        self._save()
        super().closeEvent(event)


def _set_timer_precision(on: bool) -> None:
    """开启/关闭 1ms 计时精度；非 Windows 或失败一律静默忽略。"""
    try:
        import ctypes
        winmm = ctypes.windll.winmm
        if on:
            winmm.timeBeginPeriod(1)
        else:
            winmm.timeEndPeriod(1)
    except Exception:
        pass


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    _set_timer_precision(True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    _icon = app_icon()
    if not _icon.isNull():
        app.setWindowIcon(_icon)
    install_focus_clearer(app)
    win = MainWindow()
    app.setStyleSheet(make_qss())   # 整个应用只在这里应用一次样式表
    win.show()
    try:
        code = app.exec()
    finally:
        _set_timer_precision(False)
    sys.exit(code)


if __name__ == "__main__":
    main()
