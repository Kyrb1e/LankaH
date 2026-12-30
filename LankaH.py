#!/usr/bin/env python3
"""LankaH - Chess Trainer (PySide6). Requires opening_trainer.py and coach_a.py alongside.

Extra data files written next to this script: custom_reps.json (your own repertoires) and
move_notes.json (your personal per-move notes)."""
import base64
import hashlib
import html
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path
from string import Template

import chess
import chess.engine
import chess.pgn
import datetime
import chess.svg
from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QRegion, QTextCursor, QAction, QActionGroup, QBrush, QColor, QCursor, QDesktopServices, QFont, QIcon, QKeySequence, QPainter,
                           QLinearGradient, QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QRadialGradient, QShortcut)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (QStackedWidget, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDockWidget, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QMenu,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
                               QHeaderView, QStyle, QTabWidget, QTextBrowser, QTextEdit, QToolBar, QTreeWidget, QTreeWidgetItem,
                               QGridLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import bahasa
from bahasa import tr
from coach_a import CoachA
from opening_trainer import Progress, due_weight, key, load_book, move_score

APP_NAME = "LankaH - Chess Trainer"
S = {  # all user-facing messages in one place
    "title": APP_NAME,
    "deviation": "Deviation Detected: Out-of-Repertoire Move. Reverting to Last Valid Node.",
    "terminal": "Terminal Node Reached (Ply {ply}). Engaging Lankeshwara-avx2 Sparring Protocol.",
    "cycle": "Cycle {n} Completed. Advancing to Unexplored Branch [Coverage: {a}/{b} Positions].",
    "need": "Repertoire source and UCI engine must both be selected (File menu).",
    "correct": "Correct: {san} [Leitner box {box}]",
    "reveal": "Repertoire move(s): {moves}",
}
APP_VERSION = "0.1.0-alpha"
MONO = QFont()
MONO.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])
MONO.setPointSize(10)
HERE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
RES = Path(getattr(sys, "_MEIPASS", HERE))  # read-only files shipped with the app
ANDROID = "ANDROID_ARGUMENT" in os.environ or sys.platform == "android"
if ANDROID or sys.platform == "darwin" and getattr(sys, "frozen", False):
    # a .app must not be written into: keep all user data in Application Support
    HERE = (Path(os.environ.get("ANDROID_PRIVATE", str(Path.home()))) / "userdata" if ANDROID  # survives updates
            else Path.home() / "Library" / "Application Support" / "LankaH - Chess Trainer")
    HERE.mkdir(parents=True, exist_ok=True)
    for _name in ("openings.json", "puzzles.db", "coach", "voice"):
        _src, _dst = RES / _name, HERE / _name
        # copy only what is missing, so user data is never overwritten
        for _f in ([_src] if _src.is_file() else _src.rglob("*")):
            _to = _dst / _f.relative_to(_src)
            if _f.is_file() and not _to.exists():
                _to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(_f, _to)
LIB = HERE / "openings.json"
CUSTOM_FILE = HERE / "custom_reps.json"  # your own repertoires (File > Custom Repertoires)
NOTES_FILE = HERE / "move_notes.json"  # your personal per-move notes
ANIM_MS = 750  # baseline speed of every slide, on every board
SHALLOW_PLIES = 10  # named lines up to 5 moves each form the green "opening tree"
ENGINE_CACHE_CP = 300  # analyses keep every move within this many cp of the best one
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
COLORS = {"square light": "#f0d9b5", "square dark": "#b58863", "square light lastmove": "#cdd26a",
          "square dark lastmove": "#aaa23a", "margin": "#2b2b2b", "coord": "#d8d8d8"}
ARROW = {"g": "#15781B", "r": "#c33030", "b": "#1c5cd1", "y": "#e6a300"}


CUSTOM = {}  # the user's own colours / font, laid over whichever theme is active
THEMES = {
    "Mockup": dict(bg="#0f0d0c", panel="#141110", card="#1a1615", border="#2f2724", text="#f2ede6",
                   muted="#a89e95", accent="#8c2632", accent2="#a3303d", on_accent="#ffffff", good="#5cb85c",
                   warn="#d9a857", bad="#ff6f61", bar_dark="#0f0d0c", bar_light="#f5f5f5", frame="#181311",
                   coord="#bf9b62", gold="#cba568", accent3="#cba568", title_fg="#cba568", eval_w="#e8b45a",
                   eval_b="#c21d27", ui_font=["Montserrat", "Segoe UI", "Arial"]),
    "Royal": dict(bg="#0b0b0f", panel="#17191f", card="#1d2028", border="#2c2f39", text="#f5f5f5",
                  muted="#a7a9b0", accent="#d4af37", accent2="#b8962e", on_accent="#0b0b0f", good="#4caf6d", warn="#e0a526",
                  bad="#ff6f61", bar_dark="#0b0b0f", bar_light="#f5f5f5", frame="#141013", coord="#bfa76a",
                  eval_w="#d4af37", eval_b="#c62828", gold="#d4af37", accent3="#d4af37", title_fg="#d4af37",
                  ui_font=["Montserrat", "Segoe UI Variable Text", "Segoe UI", "Arial"]),
    "Midnight": dict(bg="#0f1419", panel="#151b23", card="#1b232e", border="#2a3444", text="#e6edf3",
                     muted="#8b98a9", accent="#3ea6ff", accent2="#2b8be0", good="#3fb950", warn="#d29922",
                     bad="#f85149", bar_dark="#10151c", bar_light="#f2f5f9", frame="#121821", coord="#8b98a9",
                     eval_w="#3ea6ff", eval_b="#a78bfa"),
    "Graphite": dict(bg="#1a1a1c", panel="#222225", card="#2a2a2e", border="#3a3a40", text="#ececec",
                     muted="#9a9aa3", accent="#f0a500", accent2="#d99400", good="#4cc38a", warn="#e5a50a",
                     bad="#ef5350", bar_dark="#18181a", bar_light="#efefef", frame="#202023", coord="#9a9aa3",
                     eval_w="#f0a500", eval_b="#7aa2c9"),
    "Daylight": dict(bg="#eef1f5", panel="#ffffff", card="#f6f8fb", border="#d5dbe3", text="#1c2733",
                     muted="#5f6b7a", accent="#1f6feb", accent2="#1a5fd0", good="#1a7f37", warn="#9a6700",
                     bad="#cf222e", bar_dark="#2b3340", bar_light="#ffffff", frame="#dde3ea", coord="#5f6b7a",
                     eval_w="#1f6feb", eval_b="#8250df"),
}
THEMES["Kids"] = dict(
    bg="#fff6e5", panel="#ffffff", card="#fff0d6", border="#ffc98a", text="#35295e", muted="#8a79b8",
    accent="#ff5fa2", accent2="#e8458c", accent3="#2ec4b6", good="#1fa971", warn="#f08c00", bad="#e8505b",
    bar_dark="#6c4bd8", bar_light="#fff7d6", frame="#ffd9a0", coord="#9a5a00", r=16, rb=18,
    btn_bg="#ffe3f0", nav_bg="#d9f5ee", btn_weight="bold", title_fg="#5a3d99",
    tool_bg="qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffd1e6, stop:0.5 #ffe9a8, stop:1 #c9f1e6)",
    title_bg="qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffc2dc, stop:1 #ffe9a8)",
    eval_w="#ff5fa2", eval_b="#2ec4b6",
    ui_font=["Comic Sans MS", "Segoe Print", "Trebuchet MS", "Segoe UI"], ui_size=11, mono_size=11)
BOARDS = {  # light, dark, light (last move), dark (last move)
    "Candy": ("#ffeef6", "#f48fb1", "#ffe082", "#ffb74d"),
    "Mint": ("#effcf5", "#5ccfa0", "#fff59d", "#ffd54f"),
    "Sky": ("#eaf6ff", "#6cb6ff", "#fff3a0", "#ffc861"),
    "Classic": ("#f0d9b5", "#b58863", "#cdd26a", "#aaa23a"),
    "Green": ("#eeeed2", "#769656", "#f6f669", "#baca2b"),
    "Blue": ("#dee3e6", "#8ca2ad", "#b9d7ea", "#7fa6c0"),
    "Walnut": ("#e8cfa6", "#9c6b3f", "#d9c36a", "#b79a3a"),
    "Slate": ("#d7dbe0", "#5d6b82", "#b8c7e8", "#8197c4"),
}
BOARDS = {k: BOARDS[k] for k in ("Classic", "Green", "Blue", "Walnut", "Slate", "Candy", "Mint", "Sky")}
BOARDS["Royal"] = ("#e8cfa6", "#a8744f", "#efd77e", "#c4a03e")
THEME_NAME, BOARD_NAME = "Royal", "Royal"
GOOD = ("Correct", "Engine ready", "Repertoire loaded", "Opening selected", "Opening library",
        "Engine extension cache", "New game", "Cycle")
BAD = ("Deviation", "Could not", "Engine unavailable", "Engine error", "ERROR")
WARN = ("Playable alternative", "Note:", "Tip:", "Engine is busy", "Terminal Node", "Repertoire move")
INFO = ("Opponent", "Lankeshwara:", "Evaluation")

QSS = """
QMainWindow, QDialog { background: $bg; }
QWidget { color: $text; }
QMenuBar { background: $panel; border-bottom: 1px solid $border; padding: 2px 6px; }
QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
QMenuBar::item:selected { background: $card; }
QMenu { background: $panel; border: 1px solid $border; padding: 6px; border-radius: 8px; }
QMenu::item { padding: 6px 24px; border-radius: 6px; }
QMenu::item:selected { background: $accent; color: $on_accent; }
QMenu::separator { height: 1px; background: $border; margin: 6px 4px; }
QToolBar { background: $tool_bg; border: none; border-bottom: 1px solid $border; padding: 6px 8px; spacing: 6px; }
QToolBar QLabel { color: $text; padding: 0 2px 0 8px; }
QToolBar QLabel:disabled { color: $muted; }
QPushButton { background: $btn_bg; border: 1px solid $border; border-radius: ${r}px; padding: 6px 14px;
    font-weight: $btn_weight; }
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $border; }
QPushButton:disabled { color: $muted; background: $panel; border-color: $panel; }
QPushButton#nav { background: $nav_bg; }
QPushButton#reveal { border-color: $accent3; }
QPushButton#reveal:hover { background: $accent3; color: $on_accent; }
QPushButton#primary { background: $accent; border-color: $accent; color: $on_accent; font-weight: 600; }
QPushButton#primary:hover { background: $accent2; border-color: $accent2; }
QPushButton#primary:disabled { background: $panel; border-color: $border; color: $muted; }
QLineEdit { background: $card; border: 1px solid $border; border-radius: 6px; padding: 5px 8px; }
QLineEdit:focus { border-color: $accent; }
QCheckBox { spacing: 6px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid $border; background: $card; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QPlainTextEdit, QTextEdit, QListWidget { background: $card; border: 1px solid $border; border-radius: ${rb}px;
    padding: 6px; selection-background-color: $accent; selection-color: $on_accent; }
QListWidget::item { padding: 5px 8px; border-radius: 6px; }
QListWidget::item:hover { background: $border; }
QListWidget::item:selected { background: $accent; color: $on_accent; }
QComboBox, QSpinBox { background: $card; border: 1px solid $border; border-radius: 6px; padding: 4px 8px; }
QComboBox:hover, QSpinBox:hover, QComboBox:focus, QSpinBox:focus { border-color: $gold; }
QComboBox QAbstractItemView { background: $panel; selection-background-color: $accent; selection-color: $on_accent; }
QGroupBox { border: 1px solid $border; border-radius: ${rb}px; margin-top: 14px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; color: $gold; }
QDialog QPushButton:default { background: $accent; border-color: $accent; color: $on_accent; font-weight: 600; }
QDockWidget::title { background: $title_bg; padding: 8px 10px; border-bottom: 1px solid $border; color: $title_fg; }
QTabBar::tab { background: transparent; color: $muted; padding: 6px 12px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }
QStatusBar { background: $panel; border-top: 1px solid $border; color: $muted; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QToolTip { background: $card; color: $text; border: 1px solid $border; padding: 4px 8px; }
QFrame#header { background: $panel; border: none; border-bottom: 1px solid $border; }
QPushButton[pill="true"] { background: transparent; border: 1px solid $border; border-radius: 14px;
    min-height: 18px; padding: 5px 16px; color: $muted; font-weight: 600; }
QPushButton[pill="true"]:hover { color: $text; border-color: $accent; }
QPushButton[pill="true"]:checked { background: $card; border-color: $gold; color: $text; }
QPushButton#flat { background: transparent; border: 1px solid transparent; color: $muted; padding: 6px 12px; }
QPushButton#flat:hover { color: $text; background: $card; }
QPushButton#flat::menu-indicator { width: 0; }
QPushButton#primary { padding: 9px 22px; letter-spacing: 0.3px; }
QTabWidget::pane { background: $panel; border: 1px solid $border; border-radius: ${rb}px; top: -1px; }
QTabBar::tab { padding: 9px 13px; }
QTabBar::tab:selected { border-bottom: 2px solid $gold; }
QPushButton:hover { border-color: $gold; }
QPushButton#primary:hover { border-color: $gold; }
QFrame#header { border-bottom: $header_line; }
QFrame#side { background: $panel; border-right: 1px solid $border; }
QPushButton#side { text-align: left; background: transparent; border: none; border-left: 2px solid transparent;\n    border-radius: 6px; padding: 11px 14px; color: $muted; }
QPushButton#side:hover { background: $card; color: $text; }
QPushButton#side:checked { background: $card; border-left: 2px solid $gold; color: $text; font-weight: 600; }
QFrame#kpi { background: $card; border: 1px solid $border; border-radius: 12px; }
QFrame#kpi:hover { border-color: $accent; }
QFrame#hero { border: 1px solid $border; border-left: 5px solid $gold; border-radius: 14px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $card, stop:1 $panel); }
QFrame#hero QLabel { background: transparent; }
QFrame#kpi QLabel { background: transparent; }
QPushButton#mode { background: $card; border: 1px solid $border; border-radius: 12px; text-align: left; }
QPushButton#mode:hover, QPushButton#mode:focus { border-color: $gold; background: $panel; }
QPushButton#mode:pressed { background: $border; }
QPushButton#mode QLabel { background: transparent; }
"""
THEMES["Mockup"].update(accent="#7c2431", accent2="#93303d", accent3="#c2a36b", gold="#c2a36b",
                        title_fg="#c2a36b", coord="#a98f62", text="#efe8dc", muted="#a1968a",
                        border="#332a24", eval_w="#d9bd85", eval_b="#93303d")
BOARDS["Marquetry"] = ("#e2d3b8", "#8b6b4f", "#d6c180", "#a98d52")  # ivory and walnut inlay

# Neo-classical layer for the dark luxury themes: square edges, hairlines, ledger rows.
REGAL_QSS = """
QPushButton, QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit, QListWidget, QTreeWidget,
QGroupBox, QFrame#kpi, QTabWidget::pane, QMenu { border-radius: 3px; }
QPushButton[pill="true"] { border-radius: 2px; }
QPushButton#primary { border: 1px solid $gold; }
QListWidget::item { border-radius: 0; border-bottom: 1px solid $border; }
QTreeWidget { background: $card; border: 1px solid $border; }
QHeaderView::section { background: $panel; color: $gold; border: none; border-bottom: 1px solid $border; padding: 6px; }
QGroupBox::title, QDockWidget::title, QTabBar::tab { font-family: "Palatino Linotype", Georgia, serif; }
QFrame#side { border-right: 1px solid rgba(194,163,107,70); }
QPushButton#side { border-radius: 0; padding: 9px 12px; }
QPushButton#side:checked { border-left: 2px solid $gold;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(124,36,49,170), stop:1 rgba(124,36,49,0)); }
QPushButton#mode { background: transparent; border: none; border-bottom: 1px solid $border; border-radius: 0; }
QPushButton#mode:hover, QPushButton#mode:focus { background: $card; border-bottom: 1px solid $gold; }
"""


def regal():
    return THEME_NAME in ("Mockup", "Royal")


def gold_pen(alpha, width=1):
    c = QColor(T()["gold"])
    c.setAlpha(alpha)
    return QPen(c, width)


def cartouche(r, n):
    """Panel outline with concave corners, the one shape shared by cards, hero and splash."""
    path = QPainterPath()
    path.moveTo(r.left() + n, r.top())
    for end, corner, start in (((r.right() - n, r.top()), (r.right(), r.top()), 180),
                               ((r.right(), r.bottom() - n), (r.right(), r.bottom()), 90),
                               ((r.left() + n, r.bottom()), (r.left(), r.bottom()), 0),
                               ((r.left(), r.top() + n), (r.left(), r.top()), 270)):
        path.lineTo(*end)
        path.arcTo(QRectF(corner[0] - n, corner[1] - n, 2 * n, 2 * n), start, 90)
    path.closeSubpath()
    return path


def themed_medallion(size):
    """The crowned knight set inside a double gold ring."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addEllipse(QRectF(6, 6, size - 12, size - 12))
    p.setClipPath(clip)
    p.drawPixmap(QRect(4, 4, size - 8, size - 8), _asset("LOGO_KNIGHT_B64"))
    p.setClipping(False)
    for inset, alpha, width in ((1.5, 230, 2), (6, 110, 1)):
        p.setPen(gold_pen(alpha, width))
        p.drawEllipse(QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
    p.end()
    return pm


for _t in THEMES.values():  # defaults for optional keys, then fail early if a placeholder is missing
    _t.setdefault("r", 8)
    _t.setdefault("on_accent", "#ffffff")
    _t.setdefault("gold", _t["accent"])
    _t.setdefault("header_line", "1px solid " + _t["border"])
    _t.setdefault("rb", 10)
    _t.setdefault("btn_bg", _t["card"])
    _t.setdefault("nav_bg", _t["card"])
    _t.setdefault("btn_weight", "normal")
    _t.setdefault("accent3", _t["accent"])
    _t.setdefault("eval_w", _t["accent"])  # eval graph: White better
    _t.setdefault("eval_b", _t["warn"])  # eval graph: Black better
    _t.setdefault("tool_bg", _t["panel"])
    _t.setdefault("title_bg", _t["panel"])
    _t.setdefault("title_fg", _t["muted"])
    _t.setdefault("ui_font", ["Segoe UI Variable Text", "Segoe UI", "Arial"])
    _t.setdefault("ui_size", 10)
    _t.setdefault("mono_size", 10)
    Template(QSS).substitute(_t)


def T():
    t = THEMES.get(THEME_NAME, THEMES["Royal"])
    return {**t, **CUSTOM} if CUSTOM else t


def load_custom(cfg):
    """Read the user's appearance choices into CUSTOM (empty values keep the theme's own)."""
    CUSTOM.clear()
    accent, gold, font = (str(cfg.value(k, "")) for k in ("ui_accent", "ui_gold", "ui_font"))
    if QColor(accent).isValid() and accent:
        CUSTOM.update(accent=accent, accent2=QColor(accent).darker(125).name(),
                      on_accent="#0b0b0f" if QColor(accent).lightness() > 120 else "#ffffff")
    if QColor(gold).isValid() and gold:
        CUSTOM.update(gold=gold, accent3=gold, title_fg=gold, eval_w=gold)
    if font:
        CUSTOM["ui_font"] = [font, "Segoe UI", "Arial"]
    if str(cfg.value("ui_ornament", "1")) == "1":
        base = THEMES.get(THEME_NAME, THEMES["Royal"])
        CUSTOM["header_line"] = "2px solid " + CUSTOM.get("gold", base["gold"])


def accent_alpha(a):
    c = QColor(T()["accent"])
    c.setAlpha(a)
    return c


def apply_theme(app):
    t = T()
    ui = QFont()
    ui.setFamilies(t["ui_font"])
    ui.setPointSize(t["ui_size"])
    app.setFont(ui)
    MONO.setPointSize(t["mono_size"])
    bl, bd, ll, dl = BOARDS.get(BOARD_NAME, BOARDS["Classic"])
    COLORS.update({"square light": bl, "square dark": bd, "square light lastmove": ll,
                   "square dark lastmove": dl, "margin": t["frame"], "coord": t["coord"]})
    pal = QPalette()
    for role, name in ((QPalette.Window, "bg"), (QPalette.WindowText, "text"), (QPalette.Base, "card"),
                       (QPalette.AlternateBase, "panel"), (QPalette.Text, "text"), (QPalette.Button, "card"),
                       (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                       (QPalette.ToolTipBase, "card"), (QPalette.ToolTipText, "text")):
        pal.setColor(role, QColor(t[name]))
    pal.setColor(QPalette.HighlightedText, QColor(t["on_accent"]))
    pal.setColor(QPalette.Link, QColor(t["gold"]))
    pal.setColor(QPalette.LinkVisited, QColor(t["gold"]))
    app.setPalette(pal)
    app.setStyleSheet(Template(QSS + (REGAL_QSS if regal() else "")).substitute(t))


_ASSET_CACHE = {}


def _asset(name):
    """A logo pixmap decoded from the embedded PNG (LOGO_KNIGHT_B64 / LOGO_FULL_B64, defined at the end of the file)."""
    if name not in _ASSET_CACHE:
        pm = QPixmap()
        pm.loadFromData(base64.b64decode(globals()[name]), "PNG")
        _ASSET_CACHE[name] = pm
    return _ASSET_CACHE[name]


def logo_tile(size, src=None):
    """The crowned knight on a dark rounded tile, drawn at exactly `size` px so it stays sharp."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(0.5, 0.5, size - 1, size - 1, size * 0.22, size * 0.22)
    p.setClipPath(path)
    p.drawPixmap(QRect(0, 0, size, size), _asset("LOGO_KNIGHT_B64"), src or QRect(0, 0, 320, 320))
    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 38), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.end()
    return pm


def make_icon(size=128):
    ic = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        # small (taskbar) sizes show only the head and crown, so the knight stays readable
        ic.addPixmap(logo_tile(sz, QRect(56, 16, 212, 212) if sz <= 64 else None))
    return ic


def log_error(text):
    try:
        with open(HERE / "error_log.txt", "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


def _hook(t, v, tb):
    log_error("".join(traceback.format_exception(t, v, tb)))


sys.excepthook = _hook


class EvalBar(QWidget):
    """Vertical evaluation bar with a number (pawns, or M<n> for forced mate)."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(42)
        self.target = self.shown = 0.5
        self.text, self.flipped = "...", False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)

    def set_eval(self, cp=None, mate=None):  # cp / mate from White's point of view
        if cp is None and mate is None:
            self.text = "..."
        elif mate is not None:
            self.target = 1.0 if mate > 0 else 0.0
            self.text = f"M{abs(mate)}"
        else:
            cp = max(-3000, min(3000, cp))
            self.target = 1 / (1 + math.exp(-0.00368208 * cp))  # win-probability curve
            self.text = f"{cp / 100:+.1f}"
        self._timer.start(15)
        self.update()

    def _step(self):
        self.shown += (self.target - self.shown) * 0.3
        if abs(self.target - self.shown) < 0.002:
            self.shown = self.target
            self._timer.stop()
        self.update()

    def paintEvent(self, _):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 9, 9)
        p.setClipPath(clip)
        p.fillRect(0, 0, w, h, QColor(t["bar_dark"]))
        wh = int(round(h * self.shown))
        p.fillRect(0, 0 if self.flipped else h - wh, w, wh, QColor(t["bar_light"]))
        p.setPen(QPen(QColor(t["muted"]), 1.5))  # outline: the dark half stays visible on a dark window
        p.setBrush(Qt.NoBrush)
        p.drawPath(clip)
        p.setPen(QColor(t["accent"]))
        p.drawLine(0, h // 2, w, h // 2)
        f = QFont("Segoe UI")
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        if self.text == "...":
            p.setPen(QColor(150, 150, 150))
            p.drawText(QRect(0, h // 2 - 10, w, 20), Qt.AlignCenter, self.text)
            return
        white_leads = self.shown >= 0.5
        at_bottom = white_leads != self.flipped  # the winning side's end of the bar
        p.setPen(QColor(t["bar_dark"]) if white_leads else QColor(t["bar_light"]))
        p.drawText(QRect(0, h - 24 if at_bottom else 4, w, 20), Qt.AlignCenter, self.text)


class EvalGraph(QWidget):
    """Eval history: one dot per position on a LINEAR pawn scale that auto-zooms, so a 0.1 change
    is visible (the old win-probability curve squashes small differences to nothing).
    All colours come from the active theme (eval_w = White better, eval_b = Black better)."""

    clicked = Signal(int)  # ply to jump to
    hovered = Signal(int)  # ply under the mouse, -1 when the mouse leaves

    NICE = (0.5, 1.0, 2.0, 3.0, 5.0, 8.0)  # +/- range in pawns; the smallest one that fits the data

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(104)
        self.setMouseTracking(True)
        self.values, self.labels, self.current = [], [], 0
        self._pts, self._hover = [], -1

    def set_data(self, values, labels, current):
        self.values, self.labels, self.current = values, labels, current
        self.update()

    @staticmethod
    def _pawns(cp):  # mate scores are pinned to the edge of the chart
        return (10000.0 if cp > 0 else -10000.0) if abs(cp) >= 9000 else cp / 100.0

    def _text(self, i):
        cp = self.values[i] if 0 <= i < len(self.values) else None
        if cp is None:
            return f"{self.labels[i]}   (no cached eval)" if 0 <= i < len(self.labels) else ""
        v = (("+" if cp > 0 else "-") + f"M{max(10000 - abs(cp), 1)}") if abs(cp) >= 9000 else f"{cp / 100:+.2f}"
        return f"{self.labels[i]}   {v}"

    @staticmethod
    def _frame(p, w, h):  # thin themed border, drawn last so the clip does not eat it
        t = T()
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(t["border"]), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), t["rb"], t["rb"])

    def paintEvent(self, _):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), t["rb"], t["rb"])
        p.setClipPath(clip)
        p.fillRect(QRectF(0, 0, w, h), QColor(t["card"]))
        grid, muted, text = QColor(t["border"]), QColor(t["muted"]), QColor(t["text"])
        pos, neg = QColor(t["eval_w"]), QColor(t["eval_b"])
        known = [i for i, v in enumerate(self.values) if v is not None]
        f = QFont()
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        self._pts = []
        if not known:
            p.setPen(muted)
            p.drawText(QRect(10, 0, w - 20, h), Qt.AlignCenter | Qt.TextWordWrap,
                       tr("Eval history appears here (play or explore some moves)"))
            self._frame(p, w, h)
            return
        left, right, top, bottom = 40, 12, 24, 10
        pw, ph = w - left - right, h - top - bottom
        real = [abs(self.values[i]) / 100.0 for i in known if abs(self.values[i]) < 9000]
        span = next((x for x in self.NICE if x >= max(real or [5.0]) * 1.15), 10.0)
        n = len(self.values)
        step = pw / max(n - 1, 1)
        zero_y = top + ph / 2

        def X(i):
            return left + (i * step if n > 1 else pw / 2)

        def Y(v):
            return zero_y - max(-span, min(span, v)) / span * (ph / 2)

        for k in (-2, -1, 0, 1, 2):  # grid + scale labels
            val = k * span / 2
            y = Y(val)
            p.setPen(QPen(muted, 1.2, Qt.DashLine) if k == 0 else QPen(grid, 1))
            p.drawLine(QPointF(left, y), QPointF(w - right, y))
            p.setPen(muted)
            p.drawText(QRectF(0, y - 7, left - 6, 14), Qt.AlignRight | Qt.AlignVCenter, "0" if k == 0 else f"{val:+g}")
        pts = [QPointF(X(i), Y(self._pawns(self.values[i]))) for i in known]
        if len(pts) > 1:  # area between the curve and 0: eval_w = White better, eval_b = Black better
            poly = QPolygonF(pts + [QPointF(pts[-1].x(), zero_y), QPointF(pts[0].x(), zero_y)])
            for rect, col in ((QRectF(0, 0, w, zero_y), pos), (QRectF(0, zero_y, w, h - zero_y), neg)):
                p.save()
                p.setClipRect(rect, Qt.IntersectClip)
                c = QColor(col)
                c.setAlpha(80)
                p.setBrush(c)
                p.setPen(Qt.NoPen)
                p.drawPolygon(poly)
                p.restore()
            p.setBrush(Qt.NoBrush)
            faint = QColor(text)
            faint.setAlpha(70)
            p.setPen(QPen(faint, 2.0))  # whole line (the part after the current move is dim)
            p.drawPolyline(QPolygonF(pts))
            done = [q for q, i in zip(pts, known) if i <= self.current]
            if len(done) > 1:
                halo = QColor(t["card"])
                halo.setAlpha(210)
                p.setPen(QPen(halo, 4.4))  # themed halo so the line reads on both tinted areas
                p.drawPolyline(QPolygonF(done))
                p.setPen(QPen(text, 2.2))
                p.drawPolyline(QPolygonF(done))
        if 0 <= self.current < n:  # marker for the position on the board
            mk = QColor(text)
            mk.setAlpha(70)
            p.setPen(QPen(mk, 1))
            p.drawLine(QPointF(X(self.current), top - 4), QPointF(X(self.current), h - bottom))
        for pt, i in zip(pts, known):  # one dot per position
            self._pts.append((pt.x(), i))
            col = QColor(pos if self.values[i] >= 0 else neg)
            if i > self.current:
                col.setAlpha(150)
            big = i == self._hover or i == self.current
            p.setPen(QPen(text if big else QColor(t["card"]), 2.0 if big else 1.3))
            p.setBrush(col)
            r = 6.0 if big else 3.6
            p.drawEllipse(pt, r, r)
        sel = self._hover if self._hover >= 0 else self.current
        fm = p.fontMetrics()  # legend on the right: dot White / dot Black / scale
        x = w - right
        scale_txt = f"\u00b1{span:g}"
        sw = fm.horizontalAdvance(scale_txt)
        p.setPen(muted)
        p.drawText(QRectF(x - sw, 3, sw + 1, 18), Qt.AlignRight | Qt.AlignVCenter, scale_txt)
        x -= sw + 12
        for label, col in (("Black", neg), ("White", pos)):
            lw = fm.horizontalAdvance(label)
            p.setPen(muted)
            p.drawText(QRectF(x - lw, 3, lw + 1, 18), Qt.AlignRight | Qt.AlignVCenter, label)
            x -= lw + 6
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(x - 3, 12), 3.5, 3.5)
            x -= 15
        f.setPixelSize(12)
        p.setFont(f)
        room = max(int(x - left), 10)
        p.setPen(text)
        p.drawText(QRectF(left, 3, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self._text(sel), Qt.ElideRight, room))
        self._frame(p, w, h)

    def _nearest(self, x):
        best, dist = -1, 1e9
        for px, i in self._pts:
            if abs(px - x) < dist:
                best, dist = i, abs(px - x)
        return best if dist <= 14 else -1

    def mouseMoveEvent(self, e):
        i = self._nearest(e.position().x())
        if i != self._hover:
            self._hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.hovered.emit(i)
            self.update()

    def leaveEvent(self, e):
        if self._hover != -1:
            self._hover = -1
            self.hovered.emit(-1)
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._hover >= 0:
            self.clicked.emit(self._hover)


RANKS = ((40, "K", "#ead49c"), (25, "Q", "#d9bd85"), (15, "R", "#c2a36b"),  # streak, piece, colour
         (10, "B", "#ad8f62"), (5, "N", "#9c8262"), (1, "P", "#8a7864"))


class GameStrip(QWidget):
    """Streak piece (grey at zero, coloured as it grows) and mastery of the current line."""

    def __init__(self):
        super().__init__()
        self.streak, self.best, self.boxes, self.note, self._icons = 0, 0, [], "", {}
        self.setFixedHeight(52)

    def _icon(self, piece, color):
        if (piece, color) not in self._icons:  # at most 7 small pixmaps, drawn offline
            pm = QPixmap(88, 88)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            QSvgRenderer(chess.svg.piece(chess.Piece.from_symbol(piece), size=45).encode()).render(p)
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            tint = QColor(color)
            tint.setAlpha(215)
            p.fillRect(pm.rect(), tint)
            p.end()
            self._icons[(piece, color)] = pm
        return self._icons[(piece, color)]

    def paintEvent(self, _):
        t, p = T(), QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        piece, color = next(((pc, c) for n, pc, c in RANKS if self.streak >= n), ("P", t["muted"]))
        p.drawPixmap(QRect(0, 4, 44, 44), self._icon(piece, color))
        p.setPen(QColor(t["text"]))
        p.drawText(QRect(50, 6, 150, 20), Qt.AlignVCenter, tr(f"Streak {self.streak}"))
        p.setPen(QColor(t["muted"]))
        p.drawText(QRect(50, 26, 150, 20), Qt.AlignVCenter, tr(f"Best {self.best}"))
        x, w, n = 200, self.width() - 204, len(self.boxes)
        if w < 60:
            return
        done = sum(1 for b in self.boxes if b)
        p.drawText(QRect(x, 6, w, 20), Qt.AlignVCenter,
                   self.note or (f"This line: {done} of {n} positions mastered" if n else "No line yet"))
        for i, box in enumerate(self.boxes):
            col = QColor(t["good"] if box else t["border"])
            if box == 1:
                col.setAlpha(150)  # learned once; solid from box 2
            a, b = x + i * w // n, x + (i + 1) * w // n
            p.fillRect(QRect(a, 34, max(b - a - 3, 1), 8), col)


def move_anims(b, mv, reverse=False):
    """(sliding pieces, fading pieces) for `mv`; `b` is the position BEFORE the move."""
    pc = b.piece_at(mv.from_square)
    if not pc:
        return [], []
    out = [(pc.symbol(), mv.from_square, mv.to_square)]
    if b.is_castling(mv):
        rank, ks = chess.square_rank(mv.from_square), b.is_kingside_castling(mv)
        out = [(pc.symbol(), mv.from_square, chess.square(6 if ks else 2, rank)),
               (chess.Piece(chess.ROOK, pc.color).symbol(), chess.square(7 if ks else 0, rank),
                chess.square(5 if ks else 3, rank))]
    fades, cap_sq = [], None
    if b.is_en_passant(mv):
        cap_sq = chess.square(chess.square_file(mv.to_square), chess.square_rank(mv.from_square))
    elif b.is_capture(mv):
        cap_sq = mv.to_square
    cp = b.piece_at(cap_sq) if cap_sq is not None else None
    if cp:
        fades.append((cp.symbol(), cap_sq, "in" if reverse else "out"))
    if reverse:
        out = [(s, d, a) for s, a, d in out]
    return out, fades


class BoardWidget(QWidget):
    moved = Signal(object)

    def __init__(self, board):
        super().__init__()
        self.board, self.flipped, self.sel, self.last, self.locked = board, False, None, None, True
        self.drag_from, self.drag_pos, self.targets = None, None, set()
        self.arrows, self.marks, self.arrow_from, self.arrow_to = [], [], None, None
        self.hints, self._pp = [], {}
        self.hint_text = {}  # (from, to) -> label such as "34%" drawn on a hint arrow
        self.good = set()
        self.wrong, self.held = set(), []  # red squares; [(symbol, from, to)] awaiting a verdict
        self.anims, self.anim_ms, self.skip_anim, self._t0 = [], ANIM_MS, False, 0.0
        self.fades, self.cur_ms, self.inout = [], 200, False  # captured-piece fades, running duration, easing
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setMinimumSize(320, 320)

    def _square(self, pos):
        s = max(min(self.width(), self.height()), 1)
        sc = s / 390
        ox, oy = (self.width() - s) / 2, (self.height() - s) / 2  # board is centred, not left-aligned
        x, y = pos.x() - ox, pos.y() - oy
        f, r = int((x / sc - 15) // 45), int((y / sc - 15) // 45)
        if not (0 <= f < 8 and 0 <= r < 8):
            return None
        return chess.square(7 - f, r) if self.flipped else chess.square(f, 7 - r)

    def _rect(self, sq, sc):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        col, row = (7 - f, r) if self.flipped else (f, 7 - r)
        return QRectF((15 + col * 45) * sc, (15 + row * 45) * sc, 45 * sc, 45 * sc)

    @staticmethod
    def _color(e):
        m = e.modifiers()
        if m & Qt.ShiftModifier:
            return "r"
        if m & Qt.ControlModifier:
            return "b"
        if m & Qt.AltModifier:
            return "y"
        return "g"

    def _arrow(self, p, a, b, color, sc):
        ra, rb = self._rect(a, sc), self._rect(b, sc)
        c1, c2 = ra.center(), rb.center()
        dx, dy = c2.x() - c1.x(), c2.y() - c1.y()
        length = math.hypot(dx, dy)
        if length < 1:
            return
        ux, uy, sz = dx / length, dy / length, ra.width()
        tip = QPointF(c2.x() - ux * 0.08 * sz, c2.y() - uy * 0.08 * sz)
        base = QPointF(tip.x() - ux * 0.42 * sz, tip.y() - uy * 0.42 * sz)
        hw = 0.30 * sz
        col = QColor(color)
        col.setAlpha(190)
        p.setPen(QPen(col, 0.16 * sz, Qt.SolidLine, Qt.FlatCap))
        p.drawLine(c1, base)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPolygon(QPolygonF([tip, QPointF(base.x() - uy * hw, base.y() + ux * hw),
                                 QPointF(base.x() + uy * hw, base.y() - ux * hw)]))

    def _label(self, p, a, b, text, sc):
        ra, rb = self._rect(a, sc), self._rect(b, sc)
        c1, c2 = ra.center(), rb.center()
        sz = ra.width()
        pt = QPointF(c1.x() + (c2.x() - c1.x()) * 0.6, c1.y() + (c2.y() - c1.y()) * 0.6)
        p.save()
        f = QFont(p.font())
        f.setPixelSize(max(9, int(sz * 0.2)))
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(text) + sz * 0.18, fm.height() * 1.05
        r = QRectF(pt.x() - w / 2, pt.y() - h / 2, w, h)
        p.setPen(QPen(QColor(T()["gold"]), 1))
        p.setBrush(QColor(11, 11, 15, 225))
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(QColor(T()["gold"]))
        p.drawText(r, Qt.AlignCenter, text)
        p.restore()

    def _piece(self, symbol, size):  # cached, device-pixel-ratio aware => crisp, no per-move SVG work
        dpr = self.devicePixelRatioF()
        px = max(1, int(round(size * dpr)))
        themed = getattr(self, "themed", False)
        cache = (symbol, px, THEME_NAME, T()["gold"] if themed else "")
        pm = self._pp.get(cache)
        if pm is None:
            if len(self._pp) > 80:
                self._pp.clear()
            pm = QPixmap(px, px)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            pp = QPainter(pm)
            svg = themed_piece_svg(symbol, None if themed else 45)
            QSvgRenderer(svg.encode()).render(pp, QRectF(0, 0, px / dpr, px / dpr))
            pp.end()
            self._pp[cache] = pm
        return pm

    def animate(self, anims, fades=None, ms=None):
        """Slide `anims` [(symbol, from, to)] and fade `fades` [(symbol, square, 'in'|'out')].
        ms=None: ordinary move speed (ease-out). An explicit ms is used when stepping with the
        back / next buttons and eases in and out, so both directions feel equally smooth."""
        dur = self.anim_ms if ms is None else ms
        if self.skip_anim or dur <= 0 or not anims:
            return self.stop_anim()
        self.anims, self.fades = anims, fades or []
        self.cur_ms, self.inout, self._t0 = dur, ms is not None, time.monotonic()
        self._timer.start(15)
        self.update()

    def clear_view(self, last=None):
        """Forget selection, arrows and highlights (a new position is about to be shown)."""
        self.sel, self.targets, self.drag_from, self.last = None, set(), None, last
        self.arrows, self.marks, self.hints, self.hint_text = [], [], [], {}
        self.good, self.wrong = set(), set()
        self.stop_anim()

    def play(self, mv, ms=None):
        """Push `mv` with the same slide, fade and last-move highlight as Analysis Studio."""
        anims, fades = move_anims(self.board, mv)
        self.board.push(mv)
        self.sel, self.targets, self.last = None, set(), mv
        self.arrows, self.marks, self.hints, self.wrong = [], [], [], set()
        self.animate(anims, fades, ms)
        self.update()

    def take_back(self, ms):
        mv = self.board.pop()
        anims, fades = move_anims(self.board, mv, reverse=True)
        self.clear_view(self.board.peek() if self.board.move_stack else None)
        self.animate(anims, fades, ms)

    def flash_good(self, sq):
        self.good = {sq}
        self.update()
        QTimer.singleShot(450, self, lambda: (self.good.clear(), self.update()))

    def reject(self, mv, right_piece, ms):
        """`mv` was NOT pushed: slide the piece home and mark the squares red."""
        self.wrong = {mv.to_square} if right_piece else {mv.from_square, mv.to_square}
        anims, _ = move_anims(self.board, mv)
        self.skip_anim = False  # slide back even if the piece was dragged there
        self.stop_anim()
        self.animate([(sym, dst, src) for sym, src, dst in anims], ms=ms)
        self.update()

    def anim_left(self):
        """Milliseconds until the running slide finishes (0 if nothing is moving)."""
        if not self.anims:
            return 0
        return max(int(self.cur_ms - (time.monotonic() - self._t0) * 1000), 0)

    def stop_anim(self):
        self.anims, self.fades, self.held = [], [], []
        self._timer.stop()
        self.update()

    def _tick(self):
        if time.monotonic() - self._t0 >= self.cur_ms / 1000:
            self.anims, self.fades = [], []
            self._timer.stop()
        self.update()

    def paintEvent(self, _):
        s = max(min(self.width(), self.height()), 1)
        sc = s / 390
        ox, oy = (self.width() - s) / 2, (self.height() - s) / 2  # centre the board in any extra room
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.translate(ox, oy)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, s, s), (3 if regal() else 12) * sc, (3 if regal() else 12) * sc)
        p.setClipPath(clip)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.fillRect(QRectF(0, 0, s, s), QColor(COLORS["margin"]))
        last = {self.last.from_square, self.last.to_square} if self.last else set()
        for sq in chess.SQUARES:
            light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            name = ("square light" if light else "square dark") + (" lastmove" if sq in last else "")
            p.fillRect(self._rect(sq, sc), QColor(COLORS[name]))
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        for sq in self.good:
            p.fillRect(self._rect(sq, sc), QColor(40, 170, 80, 150))
        for sq in self.wrong:
            p.fillRect(self._rect(sq, sc), QColor(220, 35, 35, 165))
        if self.board.is_check():
            r = self._rect(self.board.king(self.board.turn), sc)
            g = QRadialGradient(r.center(), r.width() * 0.6)
            g.setColorAt(0, QColor(255, 0, 0, 210))
            g.setColorAt(1, QColor(255, 0, 0, 0))
            p.fillRect(r, QBrush(g))
        if regal():
            p.setBrush(Qt.NoBrush)
            for inset, alpha in ((2.5, 90), (13.5, 190)):
                p.setPen(gold_pen(alpha, max(sc, 1)))
                p.drawRect(QRectF(inset * sc, inset * sc, (390 - 2 * inset) * sc, (390 - 2 * inset) * sc))
        f = QFont()
        f.setPixelSize(max(int(10 * sc), 8))
        p.setFont(f)
        p.setPen(QColor(COLORS["coord"]))
        for i in range(8):
            fl, rk = (7 - i, i + 1) if self.flipped else (i, 8 - i)
            x = (15 + i * 45) * sc
            for t in (0, 375 * sc):
                p.drawText(QRectF(x, t, 45 * sc, 15 * sc), Qt.AlignCenter, "abcdefgh"[fl])
                p.drawText(QRectF(t, x, 15 * sc, 45 * sc), Qt.AlignCenter, str(rk))
        skip = {a[2] for a in self.anims} | {f[1] for f in self.fades}
        if self.drag_from is not None:
            skip.add(self.drag_from)
        skip |= {sq for h in self.held for sq in h[1:]}
        size = 45 * sc
        for sq, pc in self.board.piece_map().items():
            if sq not in skip:
                p.drawPixmap(self._rect(sq, sc).topLeft(), self._piece(pc.symbol(), size))
        for sym, _src, dst in ([] if self.anims else self.held):
            p.drawPixmap(self._rect(dst, sc).topLeft(), self._piece(sym, size))
        if self.sel is not None:
            p.fillRect(self._rect(self.sel, sc), accent_alpha(95))
            p.setPen(Qt.NoPen)
            for t in self.targets:
                r = self._rect(t, sc)
                if self.board.piece_at(t):
                    p.fillRect(r, QColor(200, 40, 40, 90))
                else:
                    p.setBrush(accent_alpha(140))
                    p.drawEllipse(r.center(), r.width() * 0.17, r.width() * 0.17)
        for sq, c in self.marks:  # right-click circles
            r = self._rect(sq, sc)
            col = QColor(ARROW[c])
            col.setAlpha(200)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(col, 0.07 * r.width()))
            p.drawEllipse(r.center(), r.width() * 0.44, r.width() * 0.44)
        for a, b2, c in self.hints:  # app-generated hints (repertoire / engine)
            self._arrow(p, a, b2, ARROW[c], sc)
        for a, b2, c in self.arrows:  # right-drag arrows
            self._arrow(p, a, b2, ARROW[c], sc)
        for a, b2, _c in self.hints:
            if (a, b2) in self.hint_text:
                self._label(p, a, b2, self.hint_text[(a, b2)], sc)
        if self.arrow_from is not None and self.arrow_to not in (None, self.arrow_from):
            self._arrow(p, self.arrow_from, self.arrow_to, ARROW["g"], sc)
        if self.anims or self.fades:  # sliding pieces + fading captured pieces
            t = min((time.monotonic() - self._t0) / (self.cur_ms / 1000), 1.0)
            e = (1 - math.cos(math.pi * t)) / 2 if self.inout else 1 - (1 - t) ** 3
            for sym, sq, mode in self.fades:
                p.setOpacity(1 - e if mode == "out" else e)
                p.drawPixmap(self._rect(sq, sc).topLeft(), self._piece(sym, size))
            p.setOpacity(1.0)
            for sym, a, b2 in self.anims:
                ra, rb = self._rect(a, sc), self._rect(b2, sc)
                pos = QPointF(ra.x() + (rb.x() - ra.x()) * e, ra.y() + (rb.y() - ra.y()) * e)
                p.drawPixmap(pos, self._piece(sym, size))
        if self.drag_from is not None and self.drag_pos is not None:
            pc = self.board.piece_at(self.drag_from)
            sz = 52 * sc  # drag_pos is in widget (untranslated) coordinates, unlike the rest of this method
            p.drawPixmap(QPointF(self.drag_pos.x() - ox - sz / 2, self.drag_pos.y() - oy - sz / 2),
                         self._piece(pc.symbol(), sz))

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.arrow_from, self.arrow_to = self._square(e.position()), None
            return
        if self.arrows or self.marks:  # left click clears annotations
            self.arrows, self.marks = [], []
            self.update()
        if self.locked or e.button() != Qt.LeftButton:
            return
        sq = self._square(e.position())
        if sq is None:
            return
        if self.sel is not None and sq in self.targets:  # click-to-move
            return self._try(self.sel, sq)
        pc = self.board.piece_at(sq)
        if pc and pc.color == self.board.turn:
            self.sel, self.drag_from, self.drag_pos = sq, sq, e.position()
            self.targets = {m.to_square for m in self.board.legal_moves if m.from_square == sq}
            self.setCursor(Qt.ClosedHandCursor)
        else:
            self.sel, self.targets = None, set()
        self.update()

    def mouseMoveEvent(self, e):
        if self.arrow_from is not None:
            self.arrow_to = self._square(e.position())
            self.update()
        elif self.drag_from is not None:
            self.drag_pos = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.RightButton:
            a, b = self.arrow_from, self._square(e.position())
            self.arrow_from = self.arrow_to = None
            if a is not None and b is not None:
                c = self._color(e)
                if a == b:
                    old = [x for x in self.marks if x[0] == a]
                    self.marks = [x for x in self.marks if x[0] != a]
                    if not old or old[0][1] != c:
                        self.marks.append((a, c))
                else:
                    old = [x for x in self.arrows if x[:2] == (a, b)]
                    self.arrows = [x for x in self.arrows if x[:2] != (a, b)]
                    if not old or old[0][2] != c:
                        self.arrows.append((a, b, c))
            self.update()
            return
        if self.drag_from is None:
            return
        src, self.drag_from = self.drag_from, None
        self.unsetCursor()
        sq = self._square(e.position())
        if sq is not None and sq in self.targets:
            return self._try(src, sq, True)
        if sq != src:
            self.sel, self.targets = None, set()
        self.update()

    def _try(self, src, dst, dragged=False):
        mv = chess.Move(src, dst)
        p = self.board.piece_at(src)
        if p and p.piece_type == chess.PAWN and chess.square_rank(dst) in (0, 7):
            mv.promotion = chess.QUEEN
        self.sel, self.targets, self.drag_from = None, set(), None
        self.update()
        if mv in self.board.legal_moves:
            self.skip_anim = dragged  # a dragged piece is already where it was dropped
            self.moved.emit(mv)
            self.skip_anim = False


VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PNAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
         chess.QUEEN: "queen", chess.KING: "king"}
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)
LONG_DIAG = (chess.B2, chess.G2, chess.B7, chess.G7)


def read_json(path, default):
    """Read a JSON data file. A damaged file is set aside (.corrupt), never silently overwritten."""
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except (ValueError, OSError):
        try:
            path.replace(path.with_suffix(".corrupt"))
        except OSError:
            pass
        return default


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")  # atomic write: never leaves a half-written file
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def merge_line(lines, line):
    """Add `line` to a repertoire's list of lines. Returns False if it was already stored."""
    if any(old[:len(line)] == line for old in lines):  # same line, or a longer one, is already there
        return False
    lines[:] = [old for old in lines if line[:len(old)] != old]  # drop shorter lines this one extends
    lines.append(line)
    return True


def stored_lines(raw):
    """The branches kept from Explore mode, read back from the settings."""
    try:
        return [ln for ln in json.loads(str(raw)) if isinstance(ln, list) and ln
                and all(isinstance(u, str) for u in ln)]
    except (ValueError, TypeError):
        return []


def _file_pawns(b, f, color):
    return sum(1 for r in range(8) if (p := b.piece_at(chess.square(f, r))) and p.piece_type == chess.PAWN
               and p.color == color)


def _centre_pressure(b, color):
    return sum(len(b.attackers(color, sq)) for sq in CENTRE)


class CapturedBar(QWidget):
    """Tray above / below the board: the SVG pieces one side has captured, plus its material lead."""
    SIZE = 22

    def __init__(self, board_widget):
        super().__init__()
        self.ref = board_widget
        self.color, self.pieces, self.lead = chess.WHITE, [], 0
        self.setFixedHeight(30)

    def set_data(self, color, pieces, lead):
        self.color, self.pieces, self.lead = color, pieces, lead
        self.update()

    def paintEvent(self, _):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        s = max(min(self.ref.width(), self.ref.height()), 1)
        ox, h = (self.width() - s) / 2, self.height()  # same left edge / width as the board
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["card"]))
        p.drawRoundedRect(QRectF(ox + 0.5, 2.5, s - 1, h - 5), 7, 7)
        p.setPen(QPen(QColor("#6b6b6b"), 1))
        p.setBrush(QColor("#ffffff" if self.color == chess.WHITE else "#2b2b2b"))  # whose captures these are
        p.drawEllipse(QPointF(ox + 14, h / 2), 5.5, 5.5)
        x = ox + 26
        f = QFont()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(t["muted"]))
        if not self.pieces:
            p.drawText(QRectF(x, 0, 200, h), Qt.AlignLeft | Qt.AlignVCenter, tr("no captures yet"))
            return
        size = self.SIZE
        for ptype in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            for _i in range(self.pieces.count(ptype)):
                p.setPen(Qt.NoPen)  # soft disc keeps both piece colours readable on any theme
                p.setBrush(QColor("#c9b98f"))
                p.drawEllipse(QPointF(x + size / 2, h / 2), size * 0.46, size * 0.46)
                p.drawPixmap(QPointF(x, (h - size) / 2), self.ref._piece(chess.Piece(ptype, not self.color).symbol(), size))
                x += size * 0.62
            if ptype in self.pieces:
                x += size * 0.45
        if self.lead > 0:
            p.setPen(QColor(t["text"]))
            p.drawText(QRectF(x + 4, 0, 60, h), Qt.AlignLeft | Qt.AlignVCenter, f"+{self.lead}")


class BoardArea(QWidget):
    """Eval bar, capture trays and board laid out as one block, centred, so nothing drifts away from the board."""
    BAR, TRAY, GAP = 42, 30, 8
    side = 0  # > 0: board side fixed by Main.apply_board_geometry (same on every page)

    def lock(self, side):
        self.side = side
        self.setFixedSize(self.BAR + self.GAP + side, side + 2 * (self.TRAY + self.GAP))
        self.resizeEvent(None)

    def __init__(self, bar, top, board, bottom):
        super().__init__()
        self.parts = bar, top, board, bottom
        for w in self.parts:
            w.setParent(self)
        self.setMinimumSize(320 + self.BAR + self.GAP, 320 + 2 * (self.TRAY + self.GAP))

    def resizeEvent(self, _):
        bar, top, board, bottom = self.parts
        extra = self.TRAY + self.GAP
        s = max(min(self.width() - self.BAR - self.GAP, self.height() - 2 * extra), 1)
        x = (self.width() - (self.BAR + self.GAP + s)) // 2
        y = (self.height() - (s + 2 * extra)) // 2
        if self.side:
            s, x, y = self.side, 0, 0
        bx = x + self.BAR + self.GAP
        top.setGeometry(bx, y, s, self.TRAY)
        board.setGeometry(bx, y + extra, s, s)
        bar.setGeometry(x, y + extra, self.BAR, s)
        bottom.setGeometry(bx, y + extra + s + self.GAP, s, self.TRAY)


def _table(t, head, rows):
    th = "".join(f'<th align="left" style="color:{t["accent"]}">{c}</th>' for c in head)
    body = ""
    for i, r in enumerate(rows):
        bg = t["card"] if i % 2 == 0 else t["panel"]
        cells = f'<td style="background-color:{bg};color:{t["muted"]}"><b>{r[0]}</b></td>' + "".join(
            f'<td style="background-color:{bg}">{c}</td>' for c in r[1:])
        body += f"<tr>{cells}</tr>"
    return f'<table cellspacing="2" cellpadding="6" width="100%"><tr>{th}</tr>{body}</table>'


FEATURE_GUIDE = [('START', [('Home', 'home', [('Dashboard', 'Resume training or play a game while classic openings replay on the board.'), ('Countdown cards', 'Next tournament, next training routine and your last result.'), ('Progress charts', 'Playing time this week, accuracy and how much of the repertoire is trained.'), ('Recent activity', 'What you finished most recently.'), ('Break reminder', 'A reminder after every hour of active use.')])]), ('PRACTICE', [('Train, Explore, Play', 'train', [('Train', 'Answer with your repertoire move; mistakes return for review. Start with Start Cycle.'), ('Strict and Flexible', 'Strict accepts book moves only. Flexible also accepts moves within the tolerance.'), ('Reveal Book Move', 'Shows the answer and counts as a miss.'), ('Explore', 'Move both sides without scoring. Green arrows: opening tree. Red arrows: engine.'), ('Play', 'A game against the engine; choose the skill level in Settings.')]), ('Reading the board', 'train', [('Eval bar and graph', 'Who is better; click the graph to jump to a position.'), ('Captured pieces', 'Trays show captures and the material lead.'), ('Move note', 'Explains the last move and keeps your own note.'), ('Opening Tree', 'Your lines as move text, with Copy text.'), ('Flip and export', 'Flip Board turns the board; Export PGN copies the game.')]), ('Coach and Learn', 'learn', [('Coach', 'Comments on moves and sometimes asks why you played them. The voice can be muted.'), ('Learn', 'Lessons with exercises on piece moves and first tactics.'), ('Build Guide', 'Highlights one control at a time while you build a repertoire.')])]), ('REPERTOIRE', [('Openings', 'library', [('Opening Library', 'Search by name or ECO code and combine several openings.'), ('Opening Families', 'Train a whole family and its variations at once.'), ('Load PGN', 'Use your own PGN file as a repertoire (Menu).'), ('Library download', 'One-time download from the Menu; needs internet.')]), ('Your repertoires', 'manager', [('Repertoire Manager', 'Search, create, prune and annotate lines.'), ('Save Line', 'Ctrl+S stores the current line in Explore or Play.'), ('Custom Repertoires', 'Train, rename, delete, import or export PGN, change folder (Menu).'), ('Repertoire Map', 'The whole tree: drag to pan, wheel to zoom, click to preview.')]), ('Flashcards and sharing', 'train', [('Flashcard review', 'Ctrl+Shift+T. Flip with Space, then rate: forgot, unsure or easy.'), ('Quick warm-up', 'Ten random cards.'), ('Export / Import', 'Move repertoires between computers, optionally with flashcard progress.')])]), ('ANALYSIS', [('Puzzles and review', 'puzzles', [('Puzzles', 'Positions from your blunders, master games and generated play, by category.'), ('Game Review', 'Finds where a game left your repertoire and went wrong. Paste a PGN or fetch games.'), ('Insights', 'Weak spots and what to train next.')]), ('Studio and accounts', 'position', [('Analysis Studio', 'Explore moves with the engine and database percentages.'), ('Custom Position', 'Load a FEN and check it with the engine or tablebase (7 pieces or fewer).'), ('Profile and Progress', 'Add Lichess or Chess.com accounts for you or an opponent, download and analyse games.'), ('Lichess token', 'Required for Lichess move statistics.')])])]
SETTINGS_GUIDE = [('Appearance', 'Colour theme, board style and intro animation.'), ('Training', 'Tolerance, moves after the book, loop and opponent delay.'), ('Engine', 'Select a UCI engine, thinking time and skill 1-21.'), ('Arrows and percentages', 'Show or hide arrows and database percentages.'), ('Language', 'Switch between ID and EN.')]


def handbook_pages(t, rows):
    """A feature table for About & Help."""
    return _table(t, ["Feature", "What it does"], rows)


def help_pages(m, t):
    """[(group, [(title, html)])] for About & Help. Links 'go:...' open that part of the app."""
    def page(title, lead, body):
        return (title, f'<div style="color:{t["text"]}"><h1>{title}</h1>'
                       f'<p style="color:{t["muted"]}">{lead}</p>{body}</div>')

    def link(key, text):
        return f'<a style="color:{t["gold"]}" href="go:{key}">{text} &rarr;</a>'

    start = page("Getting started", "Four steps from first launch to tournament day.", _table(t, ["", "Do this", ""], [
        ("1", "Choose a repertoire: a named opening or your own PGN.", link("library", "Opening Library")),
        ("2", "Drill it in Train mode until the positions stick.", link("train", "Train")),
        ("3", "Fix tactical gaps with puzzles.", link("puzzles", "Puzzles")),
        ("4", "Add your next tournament and build a training plan.", link("calendar", "Calendar"))]))

    events = page("Tournaments and training", "Record every round; let the results shape your preparation.",
        "<h3>Results per round</h3><p>In <b>Calendar</b>, select a tournament and press <b>Results per round...</b>. "
        "Score, win / draw / loss, colour split and performance are calculated from the rows. Byes and forfeits "
        "add points but are not rated.</p><h3>Rating change</h3>"
        + _table(t, ["System", "Method", "Accuracy"], [
            ("FIDE", "Expected-score table, K 40 / 20 / 10", "Closest to official"),
            ("Lichess", "Glicko-2, game by game", "Estimate"),
            ("Chess.com", "Glicko, game by game", "Rough estimate")])
        + f'<p style="color:{t["muted"]}">Online estimates use your RD and assume 60 for the opponent.</p>'
        "<h3>Training plan</h3><p>Build-up, then sharpening (last 14 days), then taper (last 3 days). "
        "<b>From my results</b> needs at least 3 recorded games.</p>" + link("calendar", "Open Calendar"))

    keys = page("Controls and shortcuts", "Keyboard and mouse.", _table(t, ["Input", "Action"], [
        ("F1", "Open About &amp; Help"), ("Ctrl+Shift+T", "Flashcard review"), ("Space", "Flip flashcard"), ("Ctrl + S", "Save the current line"),
        ("&larr; &rarr;", "Step back / forward"), ("Home / End", "Jump to start / end"),
        ("Esc", "Close a window"), ("Right-drag", "Draw an arrow"), ("Right-click", "Circle a square"),
        ("Shift / Ctrl / Alt", "Red / blue / yellow marks")]))

    faq = page("Troubleshooting", "Quick fixes for common problems.",
        "<h3>No evaluation, or the computer does not move</h3><p>Check that a chess engine is selected.</p>"
        "<h3>No move percentages in Explore</h3><p>Lichess statistics need your own free token. "
        + link("token", "Add a Lichess token") + "</p>"
        "<h3>Training does not start</h3><p>Load a repertoire first. " + link("library", "Opening Library") + "</p>"
        "<h3>Arrows are missing</h3><p>Check the arrows setting in the Appearance / View menu. "
        "In Train they can appear only after a mistake or Reveal.</p>"
        "<h3>Moving to another computer</h3><p>Copy your data folder (see About), and also "
        "<b>custom_reps.json</b> and <b>move_notes.json</b> next to the program.</p>")

    about = page("About", f"{html.escape(APP_NAME)} &middot; version {APP_VERSION}",
        "<p><i>Master the board, shape your mind.</i></p>"
        "<p>LankaH is a chess training application for building an opening repertoire, drilling it, "
        "solving puzzles and reviewing games.</p>"
        "<p><b>Development status:</b> alpha prototype. Errors and changes are to be expected.</p>"
        "<h3>Development team</h3><ul><li>Muhammad Zahi Dicky Supriyanto</li>"
        "<li>Nayla Az Zahra Nur Azizah</li><li>Daffa Ramadhan Elengi</li></ul>"
        "<h3>Built with</h3><ul><li>Lankeshwara chess engine</li><li>Python, PySide6 and python-chess</li></ul>"
        "<h3>System</h3>" + _table(t, ["", "Status"], [
            ("Engine", "Ready" if getattr(m, "engine", None) else "Not available"),
            ("Repertoire", html.escape(Path(str(m.rep)).stem) if m.book else "None loaded"),
            ("Data folder", html.escape(str(m.user_dir())))])
        + "<p>" + link("folder", "Open data folder") + "</p><p>" + link("copy", "Copy system info") + "</p>")

    help_ = page("Help", "What to do when something goes wrong.",
        "<h3>The engine does not respond</h3><p>Choose Lankeshwara-avx2.exe from the engine menu. "
        "Your processor must support AVX2.</p>"
        "<h3>Changing your name</h3><p>Open Settings and fill in Player name.</p>"
        "<h3>Backing up your data</h3><p>Open the data folder from About and copy it to a safe place.</p>"
        "<h3>Reporting a problem</h3><p>Copy the system info, then send it to the development team with "
        "the steps you took, what you expected and what happened.</p>"
        "<p>" + link("copy", "Copy system info") + "</p><p>" + link("settings", "Go there") + "</p>")

    guide = [(group, [page(title, "", handbook_pages(t, rows) + "<p>" + link(key_, "Go there") + "</p>")
                      for title, key_, rows in pages]) for group, pages in FEATURE_GUIDE]
    settings = page("Settings", "", handbook_pages(t, SETTINGS_GUIDE) + "<p>" + link("settings", "Go there") + "</p>")
    return [("START", [start, *guide[0][1]]), *guide[1:], ("COMPETE", [events]),
            ("SUPPORT", [settings, keys, faq, help_, about])]


RATING_BUCKETS = (0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500)  # rating bands of the Lichess explorer
EXPLORER_HOSTS = ("https://explorer.lichess.org", "https://explorer.lichess.ovh")


class ExplorerError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def explorer_fetch(fen, src, ratings, token, timeout=6, speeds=("blitz", "rapid", "classical")):
    """One request to the Lichess opening explorer (blocking: call it from a thread)."""
    import urllib.error
    import urllib.parse
    import urllib.request
    q = {"fen": fen, "topGames": 0}
    if src == "masters":
        path = "/masters"
    else:
        path = "/lichess"
        q.update(variant="standard", speeds=",".join(speeds), recentGames=0,
                 ratings=",".join(str(r) for r in ratings))
    headers = {"User-Agent": f"LankeshwaraReps/{APP_VERSION}", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last = None
    for host in EXPLORER_HOSTS:
        req = urllib.request.Request(f"{host}{path}?{urllib.parse.urlencode(q)}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as ex:  # the server answered: do not try the other host
            try:
                body = ex.read(160).decode("utf-8", "replace").strip()
            except OSError:
                body = ""
            raise ExplorerError(ex.code, f"HTTP {ex.code}" + (f" ({body})" if body else "") + f" from {host}")
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as ex:
            last = ex
    raise ExplorerError(0, f"no connection ({last})")


def explorer_parse(data, board):
    """{"n": games in the position, "m": {uci: games}} with castling in plain UCI (e1g1)."""
    moves = {}
    for mv in data.get("moves", []):
        g = int(mv.get("white", 0)) + int(mv.get("draws", 0)) + int(mv.get("black", 0))
        try:
            m = board.parse_san(mv["san"])
        except (ValueError, KeyError):
            try:
                m = board.parse_uci(mv["uci"])
            except (ValueError, KeyError):
                continue
        moves[m.uci()] = moves.get(m.uci(), 0) + g
    n = int(data.get("white", 0)) + int(data.get("draws", 0)) + int(data.get("black", 0))
    return {"n": max(n, sum(moves.values())), "m": moves}


class NetWorker(QThread):
    done = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            res = ("ok", self.fn())
        except ExplorerError as ex:
            res = ("err", ex.code, str(ex))
        except Exception as ex:
            log_error(traceback.format_exc())
            res = ("err", 0, str(ex))
        self.done.emit(res)


TOKEN_URL = "https://lichess.org/account/oauth/token"
TOKEN_GUIDE = f"""
<h3>Connecting to the Lichess opening explorer</h3>
<p>Since 2026 Lichess provides its opening statistics only to authenticated users. To display the move
percentages in this application, each user must therefore supply <b>a personal access token of their own</b>.
The token is free, takes about one minute to create, and needs <b>no permissions</b>.</p>
<h4>Procedure</h4>
<ol>
<li>Sign in at <b>lichess.org</b>. If you do not yet have an account, register one; it is free.</li>
<li>Press <b>Open the Lichess token page</b> below. The page is also available at
<a href="{TOKEN_URL}">{TOKEN_URL}</a> (Preferences &rarr; API access tokens).</li>
<li>Choose the option to create a <b>new personal API token</b>.</li>
<li>In the description field, enter a name that you will recognise, for example <i>Lankeshwara Reps</i>.</li>
<li><b>Leave every permission (scope) box unchecked.</b> Read access to the public explorer does not require any.</li>
<li>Confirm the creation. Lichess then displays the token once; it normally begins with <b>lip_</b>.
Copy the complete token.</li>
<li>Paste it into the field below, press <b>Test connection</b>, and, once the test succeeds, press <b>Save</b>.</li>
</ol>
<h4>Important notes</h4>
<ul>
<li><b>Keep the token private.</b> It identifies your Lichess account. Do not send it to other people; each user
should create his or her own token.</li>
<li>The token is stored in this application's settings on <b>this computer only</b>. It is not encrypted and is not
included when you share the program file.</li>
<li>A token can be revoked at any time on the same Lichess page. If you suspect that it has been disclosed, revoke it
and create a new one.</li>
<li>Lichess limits the request rate. The application sends one request at a time, stores every answer, and
pauses automatically when Lichess asks it to slow down. Without a token, the application works offline and uses the
engine only.</li>
</ul>
"""


class TokenDialog(QDialog):
    """Formal tutorial plus the field in which each user enters his or her own Lichess token."""

    def __init__(self, parent, token, src, ratings):
        super().__init__(parent)
        self.setWindowTitle("Connect to Lichess")
        self.setModal(True)
        self.resize(660, 700)
        self._src, self._ratings, self._w = src, list(ratings), None
        lay = QVBoxLayout(self)
        guide = QTextBrowser()
        guide.setOpenExternalLinks(True)
        guide.document().setDefaultStyleSheet(f"a {{ color: {T()['gold']}; }}")  # readable on the dark theme too
        guide.setHtml(TOKEN_GUIDE)
        lay.addWidget(guide, 1)
        open_btn = QPushButton("Open the Lichess token page")
        open_btn.clicked.connect(lambda _=False: QDesktopServices.openUrl(QUrl(TOKEN_URL)))
        lay.addWidget(open_btn)
        row = QHBoxLayout()
        row.addWidget(QLabel("Your token"))
        self.edit = QLineEdit(token)
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText("lip_...")
        row.addWidget(self.edit, 1)
        self.show_cb = QCheckBox("Show")
        self.show_cb.toggled.connect(lambda on: self.edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        row.addWidget(self.show_cb)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(36)
        lay.addWidget(self.status)
        btns = QHBoxLayout()
        self.test_btn = QPushButton("Test connection")
        self.test_btn.clicked.connect(lambda _=False: self.run_test())
        self.remove_btn = QPushButton("Remove token")
        self.remove_btn.clicked.connect(self.remove)
        save = QPushButton("Save")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        later = QPushButton("Cancel")
        later.clicked.connect(self.reject)
        btns.addWidget(self.test_btn)
        btns.addWidget(self.remove_btn)
        btns.addStretch(1)
        btns.addWidget(later)
        btns.addWidget(save)
        lay.addLayout(btns)

    def token(self):
        return self.edit.text().strip()

    def remove(self):
        self.edit.clear()
        self.accept()

    def _say(self, text, ok=None):
        col = {True: "#1f9d55", False: "#c0392b"}.get(ok, "")
        self.status.setText(f'<span style="color:{col}">{html.escape(text)}</span>' if col else html.escape(text))

    def run_test(self):
        tok = self.token()
        if not tok:
            return self._say("Please paste your token first.", False)
        self._say("Testing the connection..." + ("" if tok.startswith("lip_") else
                  " (Lichess tokens normally begin with lip_; make sure the whole token was copied.)"))
        self.test_btn.setEnabled(False)
        fen, src, ratings = chess.Board().fen(), self._src, self._ratings
        self._w = NetWorker(lambda: explorer_fetch(fen, src, ratings, tok, timeout=10))
        self._w.done.connect(self._tested)
        self._w.start()

    def _tested(self, res):
        self.test_btn.setEnabled(True)
        if res[0] == "ok":
            n = explorer_parse(res[1], chess.Board())["n"]
            return self._say(f"Connected. The token works ({n:,} games in the starting position). "
                             "Press Save to keep it.", True)
        code, msg = res[1], res[2]
        why = {401: "Lichess rejected the token. Create a new one and paste it again.",
               403: "Lichess refused the request. Check the token.",
               429: "Too many requests. Please wait a minute and try again."}.get(
                   code, "Please check the internet connection (a firewall or proxy may block it).")
        self._say(f"{msg}. {why}", False)

    def done(self, r):
        if self._w and self._w.isRunning():
            self._w.wait(11000)
        super().done(r)


SPEEDS = ("bullet", "blitz", "rapid", "classical")
PLAYER_PLIES = 40  # moves kept per downloaded game (20 full moves)
UA = f"LankeshwaraReps/{APP_VERSION}"


def speed_from_tc(tc):
    """bullet / blitz / rapid / classical / daily from a PGN TimeControl such as '300+3' or '1/86400'."""
    try:
        if "/" in tc:
            return "daily"
        base, _, inc = tc.partition("+")
        t = int(base) + 40 * int(inc or 0)
    except ValueError:
        return "unknown"
    return "bullet" if t < 180 else "blitz" if t < 480 else "rapid" if t < 1500 else "classical"


STORE_PLIES = 300
CLOCKS = {}  # move string -> [base s, increment s, clock after ply 0, 1, ...]
META = {}  # move string -> [white, black, "date time"]


def parse_pgn_games(text, username, plies=STORE_PLIES):
    """[[colour 'w'/'b', score of `username` 1/0.5/0, speed, 'uci uci ...'], ...] from PGN text."""
    out, u, f = [], username.lower(), io.StringIO(text)
    while True:
        try:
            g = chess.pgn.read_game(f)
        except Exception:
            break
        if g is None:
            break
        h = g.headers
        if h.get("Variant", "Standard") != "Standard" or "FEN" in h:
            continue
        white, black = h.get("White", "").lower(), h.get("Black", "").lower()
        score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(h.get("Result", ""))
        if score is None or u not in (white, black):
            continue
        mine = u == white
        moves = [m.uci() for _i, m in zip(range(plies), g.mainline_moves())]
        if len(moves) >= 2:
            out.append(["w" if mine else "b", score if mine else 1 - score,
                        speed_from_tc(h.get("TimeControl", "")), " ".join(moves)])
            META[" ".join(moves)] = [h.get("White", "?"), h.get("Black", "?"),
                                     f"{h.get('UTCDate') or h.get('Date', '')} {h.get('UTCTime', '')}".strip()]
            base, _, inc = h.get("TimeControl", "").partition("+")
            clocks = [n.clock() for _i, n in zip(range(plies), g.mainline())]
            if base.isdigit() and any(c is not None for c in clocks):
                CLOCKS[" ".join(moves)] = [int(base), int(inc) if inc.isdigit() else 0] + clocks
    return out


def _http_get(url, headers, timeout=30):
    import urllib.error
    import urllib.parse
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as ex:
        raise ExplorerError(ex.code, f"HTTP {ex.code} from {urllib.parse.urlparse(url).netloc}")
    except (urllib.error.URLError, OSError, TimeoutError) as ex:
        raise ExplorerError(0, f"no connection ({ex})")


def fetch_lichess_games(name, maxn, token, log):
    import urllib.parse
    q = urllib.parse.urlencode({"max": maxn, "rated": "true", "perfType": "bullet,blitz,rapid,classical",
                                "moves": "true", "tags": "true", "clocks": "true", "evals": "false",
                                "opening": "false"})
    headers = {"User-Agent": UA, "Accept": "application/x-chess-pgn"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    log(f"Lichess: downloading up to {maxn} games of {name}...")
    text = _http_get(f"https://lichess.org/api/games/user/{urllib.parse.quote(name)}?{q}", headers, timeout=180)
    return parse_pgn_games(text, name)


def fetch_chesscom_games(name, maxn, log):
    import urllib.parse
    headers = {"User-Agent": UA, "Accept": "application/json"}
    base = "https://api.chess.com/pub/player/" + urllib.parse.quote(name.lower())
    games = []
    for url in reversed(json.loads(_http_get(base + "/games/archives", headers))["archives"]):  # newest month first
        if len(games) >= maxn:
            break
        log(f"Chess.com: {url.rsplit('/games/', 1)[-1]} ...")
        for g in reversed(json.loads(_http_get(url, headers, 60)).get("games", [])):
            if g.get("rules", "chess") == "chess" and g.get("rated", True) and g.get("pgn"):
                games += parse_pgn_games(g["pgn"], name)
        time.sleep(0.3)  # one request at a time, politely
    return games[:maxn]


def player_file(platform, name):
    return HERE / "players" / f"{platform}_{re.sub(r'[^a-z0-9_-]', '_', name.lower())}.json"


def save_player(platform, name, games):
    path = player_file(platform, name)
    path.parent.mkdir(exist_ok=True)
    write_json(path.parent / "clocks.json", {**read_json(path.parent / "clocks.json", {}), **CLOCKS})
    write_json(path.parent / "meta.json", {**read_json(path.parent / "meta.json", {}), **META})
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"platform": platform, "name": name, "fetched": time.time(), "games": games},
                              separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def load_player(platform, name):
    try:
        d = json.loads(player_file(platform, name).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("games"), list) else None
    except (OSError, ValueError):
        return None


def build_player_index(games, color, speeds, plies=PLAYER_PLIES):
    """{position key: {uci: [times played, score sum]}} over the games in which the player had `color`."""
    want, idx = ("w" if color == chess.WHITE else "b"), {}
    for c, sc, sp, mv in games:
        if c != want or sp not in speeds:
            continue
        b = chess.Board()
        for u in mv.split()[:plies]:
            ent = idx.setdefault(key(b), {}).setdefault(u, [0, 0.0])
            ent[0] += 1
            ent[1] += sc
            b.push_uci(u)
    return idx


def _san_line(prefix, last):
    b, out = chess.Board(), []
    for i, u in enumerate(prefix + [last]):
        m = chess.Move.from_uci(u)
        san = b.san(m)
        txt = f"{b.fullmove_number}.{san}" if b.turn == chess.WHITE else (f"{b.fullmove_number}...{san}" if i == 0 else san)
        out.append(f"<b>{txt}</b>" if i == len(prefix) else txt)
        b.push(m)
    return " ".join(out)


_NAMES_SEEN = {}  # move prefix -> opening name of that position (or None)
_SCOUT_SEEN = {}  # (move string, colour) -> board facts used by scout_report


def opening_of(moves, plies, name_of):
    """Deepest opening name in the first `plies` moves. Shared prefixes are looked up only once."""
    name, board, done = None, chess.Board(), 0
    prefix = ""
    for i, u in enumerate(moves[:plies]):
        prefix += u
        if prefix not in _NAMES_SEEN:
            for v in moves[done:i + 1]:  # catch the board up only when a new position appears
                board.push_uci(v)
            done = i + 1
            if len(_NAMES_SEEN) > 200_000:
                _NAMES_SEEN.clear()
            _NAMES_SEEN[prefix] = name_of(key(board))
        name = _NAMES_SEEN[prefix] or name
        prefix += " "
    return name


def game_facts(mv, c, name_of):
    """What scout_report needs from the moves of one game; computed once per game."""
    facts = _SCOUT_SEEN.get((mv, c))
    if facts is None:
        b, castle, queens_off, first, moves = chess.Board(), "none", False, [], mv.split()
        for i, u in enumerate(moves):
            if i >= 60 and castle != "none":
                break  # nothing left to learn from the rest of the game
            move = chess.Move.from_uci(u)
            if (i % 2 == 0) == (c == "w") and b.is_castling(move):
                castle = "short" if b.is_kingside_castling(move) else "long"
            if i < 2:
                first.append(b.san(move))
            b.push(move)
            if i < 60 and not b.queens:
                queens_off = True
        facts = _SCOUT_SEEN[(mv, c)] = {
            "len": (len(moves) + 1) // 2, "castle": castle, "noq": queens_off, "first": first,
            "open": (opening_of(moves, 30, name_of) or "Unnamed").split(":")[0]}
    return facts


def build_report(games, color, speeds, book, role, name_of, title):
    """HTML report of one player's games with `color`: results, openings and where the games leave `book`."""
    want = "w" if color == chess.WHITE else "b"
    gs = [g for g in games if g[0] == want and g[2] in speeds]
    if not gs:
        return f"<h3>{html.escape(title)}</h3><p>No downloaded games with these settings (time controls: {', '.join(speeds)}).</p>"
    n = len(gs)
    w, d = sum(1 for g in gs if g[1] == 1), sum(1 for g in gs if g[1] == 0.5)
    pc = lambda a, b: f"{100 * a / b:.0f}%"  # noqa: E731
    out = [f"<h3>{html.escape(title)}</h3>",
           f"<p>{n} games ({', '.join(speeds)}). Score <b>{pc(sum(g[1] for g in gs), n)}</b> "
           f"(+{w} ={d} -{n - w - d}).</p>"]
    ops = {}
    for c, sc, sp, mv in gs:
        nm = opening_of(mv.split(), 30, name_of)
        e = ops.setdefault(nm or "Unnamed", [0, 0.0])
        e[0] += 1
        e[1] += sc
    out.append("<h4>Openings played</h4><table cellpadding=4><tr><th align=left>Opening</th><th>Games</th><th>Score</th></tr>")
    for nm, (cnt, sc) in sorted(ops.items(), key=lambda x: -x[1][0])[:12]:
        out.append(f"<tr><td>{html.escape(nm)}</td><td align=center>{cnt}</td><td align=center>{pc(sc, cnt)}</td></tr>")
    out.append("</table>")
    if not book:
        out.append("<p><i>Load a repertoire to see where these games leave it.</i></p>")
        return "".join(out)
    dev, followed, plies = {"target": {}, "other": {}}, 0, []
    for c, sc, sp, mv in gs:
        b, moves = chess.Board(), mv.split()
        for i, u in enumerate(moves):
            k = key(b)
            if k not in book:  # the repertoire line ended here
                followed += 1
                break
            if u not in [m.uci() for m in book[k]]:
                e = dev["target" if b.turn == color else "other"].setdefault((k, u), [0, 0.0, moves[:i]])
                e[0] += 1
                e[1] += sc
                plies.append(i)
                break
            b.push_uci(u)
        else:
            followed += 1
    left = n - followed
    out.append(f"<h4>Compared with your repertoire</h4><p>{followed} of {n} games ({pc(followed, n)}) stayed in the "
               f"repertoire until the end of a line; {left} left it"
               + (f", on average after ply {sum(plies) / len(plies):.0f}" if plies else "") + ".</p>")

    def table(head, rows):
        if not rows:
            return
        out.append(f"<h4>{head}</h4><table cellpadding=4><tr><th align=left>Line</th><th>Games</th><th>Score</th></tr>")
        for (k, u), (cnt, sc, pre) in sorted(rows.items(), key=lambda x: -x[1][0])[:12]:
            out.append(f"<tr><td>{_san_line(pre, u)}</td><td align=center>{cnt}</td><td align=center>{pc(sc, cnt)}</td></tr>")
        out.append("</table>")
    if role == "me":
        table("Where you left your repertoire", dev["target"])
        table("Where opponents left your repertoire (lines worth adding)", dev["other"])
    else:
        table("Moves they play that your repertoire does not cover", dev["target"])
    return "".join(out)


MAX_ACCOUNTS = 6  # accounts per group (mine / the opponent's)
USERNAME_RE = re.compile(r"[A-Za-z0-9_-]{2,30}")


class PlayersDialog(QDialog):
    """Up to six Lichess / Chess.com accounts for the user and for an opponent: download and analyse their games."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Players")
        from PySide6.QtWidgets import QScrollArea
        inner, scroll = QWidget(), QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(inner)
        QVBoxLayout(self).addWidget(scroll)
        self.resize(640, min(760, QApplication.primaryScreen().availableGeometry().height() - 60))
        lay = QVBoxLayout(inner)
        intro = QLabel("Add up to six accounts (Lichess or Chess.com) for yourself and for an opponent, press "
                       "<b>Download games</b> once, and then <b>Analyse games</b>. All accounts of a group are "
                       "combined. Downloaded games are stored in the <i>players</i> folder and can be analysed offline. "
                       "The time controls (Settings) and the side chosen in the main window (White/Black) decide which "
                       "games are used; for the opponent, the opposite side is analysed. Choose "
                       "<b>View &rarr; Statistics source</b> to see their move percentages on the board.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.rows, self.rows_lay, self.add_btn, self.btns, self.stat, self.note = {}, {}, {}, {}, {}, {}
        for role, title in (("me", "My accounts"), ("opp", "Opponent's accounts")):
            box = QGroupBox(title)
            v = QVBoxLayout(box)
            self.rows[role], self.rows_lay[role] = [], QVBoxLayout()
            v.addLayout(self.rows_lay[role])
            for plat, name in (main.pl_names(role) or [("lichess", "")]):
                self._add_row(role, plat, name)
            self.note[role] = QLabel()
            self.note[role].setWordWrap(True)
            self.stat[role] = QLabel()
            self.stat[role].setWordWrap(True)
            v.addWidget(self.note[role])
            v.addWidget(self.stat[role])
            row = QHBoxLayout()
            self.add_btn[role] = QPushButton()
            self.add_btn[role].clicked.connect(lambda _=False, r=role: self._add_row(r, "lichess", "", focus=True))
            dl, rp = QPushButton("Download games"), QPushButton("Analyse games")
            dl.clicked.connect(lambda _=False, r=role: self.download(r))
            rp.clicked.connect(lambda _=False, r=role: (self.save(), self.main.pl_report(r)))
            for wdg in (self.add_btn[role], dl, rp):
                row.addWidget(wdg)
            row.addStretch(1)
            v.addLayout(row)
            self.btns[role] = (dl, rp)
            self._sync(role)
            lay.addWidget(box)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel("Most recent games per account"))
        self.maxn = QSpinBox(minimum=50, maximum=2000, singleStep=50, value=int(main.cfg.value("pl_max", 300)))
        self.maxn.valueChanged.connect(lambda v: main.cfg.setValue("pl_max", v))
        mrow.addWidget(self.maxn)
        mrow.addStretch(1)
        lay.addLayout(mrow)
        lay.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)
        self.save()

    def _add_row(self, role, plat, name, focus=False):
        if len(self.rows[role]) >= MAX_ACCOUNTS:
            return
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        cb = QComboBox()
        cb.addItem("Lichess", "lichess")
        cb.addItem("Chess.com", "chesscom")
        cb.setCurrentIndex(max(cb.findData(plat), 0))
        ed = QLineEdit(name)
        ed.setPlaceholderText("username")
        rm = QPushButton("Remove")
        h.addWidget(cb)
        h.addWidget(ed, 1)
        h.addWidget(rm)
        cb.currentIndexChanged.connect(self.save)
        ed.editingFinished.connect(self.save)
        rm.clicked.connect(lambda _=False, r=role, w=w: self._remove_row(r, w))
        self.rows_lay[role].addWidget(w)
        self.rows[role].append((w, cb, ed))
        self._sync(role)
        if focus:
            ed.setFocus()

    def _remove_row(self, role, w):
        rows = self.rows[role]
        if len(rows) == 1:  # keep one empty row to type into
            rows[0][2].clear()
        else:
            for i, (ww, _cb, _ed) in enumerate(rows):
                if ww is w:
                    rows.pop(i)
                    w.setParent(None)
                    w.deleteLater()
                    break
        self._sync(role)
        self.save()

    def _sync(self, role):
        if role not in self.add_btn:  # still being built
            return
        n = len(self.rows[role])
        self.add_btn[role].setText(f"+ Add account ({n}/{MAX_ACCOUNTS})")
        self.add_btn[role].setEnabled(n < MAX_ACCOUNTS)

    def save(self, *_):
        """Store the valid, distinct accounts of both groups (at most six each)."""
        for role in self.rows:
            accts, seen, bad = [], set(), []
            for _w, cb, ed in self.rows[role]:
                name = ed.text().strip()
                if not name:
                    continue
                if not USERNAME_RE.fullmatch(name):
                    bad.append(name)
                    continue
                if (cb.currentData(), name.lower()) not in seen:
                    seen.add((cb.currentData(), name.lower()))
                    accts.append([cb.currentData(), name])
            self.main.cfg.setValue(f"pl_{role}_accts", json.dumps(accts[:MAX_ACCOUNTS]))
            self.note[role].setText(f"<i>Ignored (use letters, digits, - and _ only): {html.escape(', '.join(bad))}</i>"
                                    if bad else "")
        self.main._pl_idx = {}
        self.refresh_status()

    def refresh_status(self):
        for role in self.stat:
            self.stat[role].setText(self.main.pl_status(role))

    def download(self, role):
        self.save()
        for b in self.btns[role]:
            b.setEnabled(False)
        self.stat[role].setText("Downloading...")

        def done(text):
            for b in self.btns[role]:
                b.setEnabled(True)
            self.refresh_status()
            if text:
                self.stat[role].setText(self.stat[role].text() + "<br>" + html.escape(text))
        self.main.pl_fetch(role, done)

    def done(self, r):
        self.save()
        super().done(r)


ICONS = {  # 24x24 outline paths, drawn in the highlight colour
    "Calendar": "M4 6h16v15H4z M4 10h16 M8 3v5 M16 3v5",
    "Learn": "M2 9l10-5 10 5-10 5zM6 11v5c3 3 9 3 12 0v-5M22 9v6",
    "Home": "M3 11 12 3l9 8M5 10v11h5v-6h4v6h5V10",
    "Repertoire Manager": "M12 6C9 4 6 4 3 5v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1v14",
    "Training Arena": "M4 4l12 12M20 4 8 16M5 15l4 4M19 15l-4 4M3 21l3-3M21 21l-3-3",
    "Analysis Studio": "M5 19 19 5M5 5l4 4M15 15l4 4M4 17a2 2 0 1 0 3 3M17 4a2 2 0 1 0 3 3",
    "Puzzles": "M9 3h6v4h4v5h-3v4h3v5H5V7h4z",
    "Custom Position": "M4 4h16v16H4zM12 8v8M8 12h8",
    "Insights": "M5 20v-7M12 20V5M19 20v-10",
    "Game Review": "M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12M15 15l5 5",
    "Opening Library": "M4 4h16v16H4zM4 9h16M9 13h6",
    "Settings": "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
    "Profile && Progress": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M4 21c1-9 15-9 16 0",
    "About && Help": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9 9c1-3 7-2 3 2v2M12 16v1",
}


def line_icon(name, color, size=22):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" '
           f'stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


class BoardSlot(QWidget):
    """Left column of a page with a board: the board sits exactly where it does in the Training Arena.
    It must be at the top-left corner of its page (no margins)."""

    def __init__(self, main, board):
        super().__init__()
        self.main, self.board = main, board
        board.setParent(self)
        main.board_slots.add(self)
        self.place()

    def place(self):
        r = self.main.board_rect()
        self.setFixedWidth(r.x() + r.width())
        self.board.setMinimumSize(0, 0)
        self.board.setMaximumSize(16777215, 16777215)
        self.board.setGeometry(r)


class ToolPage(QWidget):
    """A full page inside the main window: header band on top, content below."""
    finished = Signal(int)  # emitted when the page is discarded; running jobs stop then

    def __init__(self, name, title, subtitle):
        super().__init__()
        self.name, self.stale = name, lambda: False
        self.columns = QHBoxLayout(self)  # [board column, if any] | header + content
        self.columns.setContentsMargins(0, 0, 0, 0)
        self.columns.setSpacing(0)
        outer = QVBoxLayout()
        self.columns.addLayout(outer, 1)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)
        outer.addWidget(hero(name, title, subtitle))
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body, 1)

    def add_board(self, main, board):
        self.columns.insertWidget(0, BoardSlot(main, board))

    def accept(self):  # nothing to close: the page just stays behind the next one
        pass


PAGE_EMBLEMS = {"Custom Position": "position", "Insights": "insights", "Game Review": "review",
                "Puzzles": "puzzles", "Repertoire Manager": "repertoire", "Opening Library": "library"}


class PageHead(QFrame):
    """Open header closed by a two-line architrave instead of a boxed banner."""

    def __init__(self, icon, title, subtitle):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 14)
        row.setSpacing(14)
        mark = QSvgWidget()
        mark.setFixedSize(52, 52)
        mark.load(emblem_svg(PAGE_EMBLEMS.get(icon, "analysis")).encode())
        text = QLabel(f"<span style='font-size:26px; font-family:Palatino Linotype, Georgia, serif'>{title}</span>"
                      f"<br><span style='color:{T()['muted']}'>{subtitle}</span>")
        text.setWordWrap(True)
        row.addWidget(mark)
        row.addWidget(text, 1)

    def paintEvent(self, _):
        p = QPainter(self)
        for up, alpha in ((5, 150), (2, 55)):
            p.setPen(gold_pen(alpha))
            p.drawLine(0, self.height() - up, self.width(), self.height() - up)


def hero(icon, title, subtitle):
    return PageHead(icon, title, subtitle)


DEMO_LINES = (  # classic openings replayed on the Home board
    ("Italian Game", "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4 exd4 cxd4 Bb4+"),
    ("Sicilian Najdorf", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6"),
    ("Queen's Gambit Declined", "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O"),
    ("King's Indian Defence", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O"),
    ("Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7"),
)


SERIF = '"Palatino Linotype", "Book Antiqua", Georgia, serif'


class HomeHero(QWidget):
    """Greeting and main actions beside a board that keeps playing classic openings."""

    PAD, CAPTION = 18, 26

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(240)
        self.setMaximumHeight(360)
        self.text = QVBoxLayout(self)
        self.board = BoardWidget(chess.Board())
        self.board.setParent(self)
        self.board.setMinimumSize(0, 0)
        self.board.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.caption = QLabel(self)
        self.caption.setAlignment(Qt.AlignCenter)
        self.san, self.sheet = [], QRectF()  # moves played so far; where the score sheet is drawn
        self.line, self.ply, self.rest = random.randrange(len(DEMO_LINES)), 0, 0
        self._say()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(1300)

    def _say(self, move=""):
        self.caption.setText(f"<b>{DEMO_LINES[self.line][0]}</b>&nbsp;&nbsp;&nbsp;"
                             f"<span style='color:{T()['muted']}'>{move}</span>")

    def _step(self):
        if not self.isVisible():  # nothing moves while another page is open
            return
        moves = DEMO_LINES[self.line][1].split()
        if self.ply < len(moves):
            board = self.board.board
            mv = board.parse_san(moves[self.ply])
            number = f"{board.fullmove_number}{'.' if board.turn else '...'} {board.san(mv)}"
            self.san.append(board.san(mv))
            self.board.play(mv, ANIM_MS // 2)
            self.update()
            self.ply += 1
            self._say(number)
        elif self.rest < 2:  # let the final position sink in
            self.rest += 1
        else:
            self.line, self.ply, self.rest = (self.line + 1) % len(DEMO_LINES), 0, 0
            self.board.board.reset()
            self.board.clear_view()
            self.san = []
            self.update()
            self._say()

    def resizeEvent(self, _):
        side = max(min(self.height() - 2 * self.PAD, int(self.width() * 0.4)), 0)
        wide = self.width() - side >= 700  # room for greeting, score sheet and board
        cap = 0 if wide else self.CAPTION
        side = min(side, self.height() - 2 * self.PAD - cap)
        x = self.width() - side - self.PAD - 8
        y = (self.height() - side - cap) // 2
        self.board.setGeometry(x, y, side, side)
        self.caption.setGeometry(x - 20, y + side, side + 26, self.CAPTION)
        self.caption.setVisible(not wide)
        self.sheet = QRectF(x - 252, y, 224, side) if wide else QRectF()
        left = int(self.sheet.x()) if wide else x
        self.text.setContentsMargins(34, 24, self.width() - left + 28, 24)

    def _paint_sheet(self, p, t):
        """A score sheet that fills in as the board plays, ruled like a tournament record."""
        r, moves = self.sheet, DEMO_LINES[self.line][1].split()
        f = QFont()
        f.setFamilies(["Palatino Linotype", "TeX Gyre Pagella", "Georgia"])
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(QColor(t["gold"]))
        p.drawText(QRectF(r.x(), r.y(), r.width(), 28), Qt.AlignCenter, DEMO_LINES[self.line][0])
        p.setPen(gold_pen(150))
        p.drawLine(QPointF(r.left(), r.y() + 34), QPointF(r.right(), r.y() + 34))
        row = (r.height() - 36) / 6
        for i in range(6):
            y = r.y() + 36 + i * row
            p.setPen(gold_pen(40))
            p.drawLine(QPointF(r.left(), y + row), QPointF(r.right(), y + row))
            if 2 * i >= len(moves):
                continue
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(r.x(), y, 30, row), Qt.AlignCenter, str(i + 1))
            for side in (0, 1):
                k = 2 * i + side
                if k >= len(self.san):
                    continue
                cell = QRectF(r.x() + 40 + side * 92, y, 88, row)
                if k == len(self.san) - 1:
                    p.fillRect(cell.adjusted(0, 3, -6, -3), QColor(124, 36, 49, 170))
                p.setPen(QColor(t["text"]))
                p.drawText(cell.adjusted(8, 0, 0, 0), Qt.AlignVCenter, self.san[k])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = T()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if regal():
            outline = cartouche(r, 18)
            wash = QLinearGradient(r.topLeft(), r.topRight())
            wash.setColorAt(0, QColor(t["panel"]))
            wash.setColorAt(1, QColor("#24131a"))
            p.fillPath(outline, wash)
            p.setPen(gold_pen(140))
            p.drawPath(outline)
            p.setPen(gold_pen(55))
            p.drawPath(cartouche(r.adjusted(6, 6, -6, -6), 15))
            if not self.sheet.isNull():
                self._paint_sheet(p, t)
            x, mid = (self.sheet.x() if not self.sheet.isNull() else self.board.x()) - 22, r.center().y()
            p.setPen(gold_pen(75))
            p.drawLine(QPointF(x, 30), QPointF(x, mid - 9))
            p.drawLine(QPointF(x, mid + 9), QPointF(x, r.bottom() - 30))
            p.drawPolygon(QPolygonF([QPointF(x, mid - 5), QPointF(x + 4, mid), QPointF(x, mid + 5), QPointF(x - 4, mid)]))
            return
        base = QLinearGradient(r.topLeft(), r.bottomRight())
        base.setColorAt(0, QColor(t["card"]))
        base.setColorAt(1, QColor(t["panel"]))
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, base)
        centre = QPointF(self.board.geometry().center())  # warm lamp light over the board
        glow = QRadialGradient(centre, max(self._side(), 1) * 1.15)
        inner, outer = QColor(t["gold"]), QColor(t["gold"])
        inner.setAlpha(75)
        outer.setAlpha(0)
        glow.setColorAt(0, inner)
        glow.setColorAt(1, outer)
        p.fillPath(path, glow)
        p.setBrush(Qt.NoBrush)
        line = QColor(t["gold"])
        line.setAlpha(150)
        p.setPen(QPen(line, 1))
        p.drawPath(path)
        line.setAlpha(60)
        p.setPen(QPen(line, 1))
        inner_frame = r.adjusted(7, 7, -7, -7)
        p.drawRoundedRect(inner_frame, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["gold"]))
        for c in (inner_frame.topLeft(), inner_frame.topRight(), inner_frame.bottomLeft(), inner_frame.bottomRight()):
            x, y = c.x() + (4 if c.x() < r.center().x() else -4), c.y() + (4 if c.y() < r.center().y() else -4)
            p.drawPolygon(QPolygonF([QPointF(x, y - 3.5), QPointF(x + 3.5, y), QPointF(x, y + 3.5),
                                     QPointF(x - 3.5, y)]))


EMBLEMS = {  # line drawings on a 48x48 field, one idea per mode
    "learn": '<path d="M24 18c-3-2.5-7-3-11-2v16c4-1 8-.5 11 2 3-2.5 7-3 11-2V16c-4-1-8-.5-11 2zM24 18v16"/>',
    "puzzles": '<circle cx="18" cy="24" r="6.5"/><circle cx="18" cy="24" r="2"/><path d="M24.5 24H36M31 24v5M35.5 24v4"/>',
    "review": '<circle cx="22" cy="22" r="8.5"/><path d="M28.3 28.3L35 35M18.500 22.500l2.500 2.500 4.500-5"/>',
    "insights": '<path d="M11 35h26M13.500 35v-8h4v8M22 35V21h4v14M30.500 35V15h4v20M12.500 27h6M21 21h6M29.500 15h6"/>',
    "repertoire": '<path d="M16 13h18v19a3 3 0 0 1-6 0v-2H13v2a3 3 0 0 0 3 3h15M16 13v17M21 19h8M21 24h8"/>',
    "analysis": '<circle cx="24" cy="14.500" r="2.500"/><path d="M23 17l-8 19M25 17l8 19M17 29q7 4.500 14 0M24 9v3"/>',
    "position": '<path d="M13 13h22v22H13zM20.300 13v22M27.700 13v22M13 20.300h22M13 27.700h22"/>'
                '<path fill="GOLD" stroke="none" d="M20.300 20.300h7.400v7.400h-7.400z"/>',
    "library": '<path d="M11 20l13-8 13 8zM15 23v10M21 23v10M27 23v10M33 23v10M11 36h26"/>',
}


def emblem_svg(name):
    """A neo-classical medallion: double gold ring around the mode's own drawing."""
    gold, field = T()["gold"], T()["panel"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none" stroke="{gold}" '
            f'stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="24" cy="24" r="23" fill="{field}" stroke-width="1"/>'
            f'<circle cx="24" cy="24" r="20" stroke-width="0.5" stroke-opacity="0.6"/>'
            f'<g stroke-width="1.4">{EMBLEMS[name].replace("GOLD", gold)}</g></svg>')


class Flourish(QWidget):
    """Thin gold rule with a diamond, used to separate the greeting from the actions."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(190, 14)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        gold = QColor(T()["gold"])
        p.setPen(QPen(gold, 1))
        p.drawLine(QPointF(0, 7), QPointF(78, 7))
        p.drawLine(QPointF(112, 7), QPointF(190, 7))
        for x, r in ((95, 6), (84, 2.5), (106, 2.5)):
            p.setBrush(gold if r < 6 else Qt.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(x, 7 - r), QPointF(x + r, 7), QPointF(x, 7 + r), QPointF(x - r, 7)]))


class ModeRow(QPushButton):
    """A whole clickable row: the mode's medallion, a title and one line about it."""

    def __init__(self, emblem, title, text):
        super().__init__(objectName="mode")
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setMinimumHeight(64)  # the 48px medallion plus margins: never clip the ring
        self.setMaximumHeight(84)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 10, 6)
        h.setSpacing(12)
        tile = QSvgWidget()
        tile.setFixedSize(48, 48)
        tile.load(emblem_svg(emblem).encode())
        tile.setStyleSheet("background: transparent")
        label = QLabel(f"<span style='font-size:17px; font-family:Palatino Linotype, Georgia, serif'>{title}</span><br>"
                       f"<span style='color:{T()['muted']}'>{text}</span>")
        for w in (tile, label):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(tile)
        h.addWidget(label, 1)


def span(seconds):
    m = int(seconds // 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


class PlayClock(QObject):
    """Counts the time the app is really in use, per day, and suggests a break after every hour."""

    IDLE, BREAK, HOUR = 300, 600, 3600  # no input for IDLE = away; away for BREAK = new session

    def __init__(self, main):
        super().__init__(main)
        self.main, self.session, self.away, self.box, self.unsaved = main, 0.0, 0.0, None, 0.0
        try:
            self.days = dict(json.loads(str(main.cfg.value("playtime", "{}"))))
        except (ValueError, TypeError):
            self.days = {}
        self.last = self.last_input = time.monotonic()
        self.pointer = QCursor.pos()
        app = QApplication.instance()
        app.installEventFilter(self)
        app.aboutToQuit.connect(self.save)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def eventFilter(self, _obj, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.HoverMove, QEvent.KeyPress, QEvent.Wheel):
            self.last_input = time.monotonic()
        return False

    def tick(self):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        pointer = QCursor.pos()  # mouse moves over plain widgets send no event
        if pointer != self.pointer:
            self.pointer, self.last_input = pointer, now
        in_use = (QApplication.applicationState() == Qt.ApplicationActive
                  and now - self.last_input < self.IDLE and dt < 30)  # a long gap means the PC slept
        if not in_use:
            self.away += dt
            if self.away >= self.BREAK:
                self.session = 0.0
            return
        self.away = 0.0
        today = time.strftime("%Y-%m-%d")
        self.days[today] = self.days.get(today, 0) + dt
        hours = int(self.session // self.HOUR)
        self.session += dt
        if int(self.session // self.HOUR) > hours:
            self.remind(hours + 1)
        self.unsaved += dt
        if self.unsaved >= 15:
            self.save()

    def save(self):
        self.unsaved = 0.0
        self.main.cfg.setValue("playtime", json.dumps(dict(sorted(self.days.items())[-30:])))

    def week(self):
        """[(weekday, seconds)] for the last 7 days, today last."""
        days = [time.localtime(time.time() - 86400 * i) for i in range(6, -1, -1)]
        return [(time.strftime("%a", d), self.days.get(time.strftime("%Y-%m-%d", d), 0)) for d in days]

    def remind(self, hours):
        if self.box:
            self.box.close()
        self.box = QMessageBox(self.main)
        self.box.setWindowTitle("Time for a break")
        self.box.setText(f"You have been playing for {hours} hour{'s' if hours > 1 else ''}.")
        self.box.setInformativeText("Stand up, rest your eyes and drink some water.")
        self.box.setWindowModality(Qt.NonModal)  # never blocks a game in progress
        self.box.show()
        play_voice("break")
        QApplication.alert(self.main)


class Card(QWidget):
    """Rounded panel that the Home charts are painted on."""

    def __init__(self, width=0):
        super().__init__()
        self.setFixedHeight(124)
        if width:
            self.setFixedWidth(width)

    def begin(self, title):
        p, t = QPainter(self), T()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["card"]))
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if regal():
            p.setPen(gold_pen(80))
            p.drawPath(cartouche(box, 9))
        else:
            p.drawRoundedRect(box, 12, 12)
        f = QFont("Palatino Linotype")
        f.setFamilies(["Palatino Linotype", "Georgia", self.font().family()])
        f.setPixelSize(16)
        p.setFont(f)
        p.setPen(QColor(t["text"]))
        p.drawText(QRectF(14, 8, self.width() - 28, 20), Qt.AlignLeft | Qt.AlignVCenter, tr(title))
        return p, t

    def write(self, p, rect, text, px, color, align=Qt.AlignCenter, bold=False):
        f = QFont(self.font())
        f.setPixelSize(px)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(rect, align | Qt.AlignVCenter, tr(text))


class TimeChart(Card):
    """Playing time as one bar per day, with the one-hour mark."""

    def __init__(self, clock):
        super().__init__()
        self.clock = clock
        self.setMinimumWidth(300)
        timer = QTimer(self)
        timer.timeout.connect(self.update)
        timer.start(5000)

    def paintEvent(self, _):
        p, t = self.begin("Playing time")
        week = self.clock.week() if self.clock else [("", 0)] * 7
        session = self.clock.session if self.clock else 0
        self.write(p, QRectF(14, 8, self.width() - 28, 20),
                   f"today {span(week[-1][1])}, this session {span(session)}", 12, t["muted"], Qt.AlignRight)
        top, base = 40, self.height() - 24
        peak = max(3600, max(v for _d, v in week))
        y = base - (base - top) * 3600 / peak
        p.setPen(QPen(QColor(t["muted"]), 1, Qt.DashLine))
        p.drawLine(QPointF(14, y), QPointF(self.width() - 34, y))
        self.write(p, QRectF(self.width() - 32, y - 8, 24, 16), "1h", 11, t["muted"])
        slot = (self.width() - 48) / 7
        for i, (day, value) in enumerate(week):
            x, bar = 14 + i * slot + slot * 0.2, max((base - top) * value / peak, 3)
            color = QColor(t["gold"] if value else t["border"])
            if i < 6 and value:
                color.setAlpha(130)  # today stands out
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, base - bar, slot * 0.6, bar), 3, 3)
            self.write(p, QRectF(14 + i * slot, base + 3, slot, 16), day, 11,
                       t["text"] if i == 6 else t["muted"])


class RingChart(Card):
    """A share of a whole as a ring; share is None while there is nothing to measure."""

    def __init__(self, title, share, detail, color):
        super().__init__(230)
        self.title, self.share, self.detail, self.color = title, share, detail, color

    def paintEvent(self, _):
        p, t = self.begin(self.title)
        ring = QRectF(18, 38, 70, 70)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(t["border"]), 9))
        p.drawEllipse(ring)
        if self.share:
            p.setPen(QPen(QColor(t[self.color]), 9, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, -round(360 * 16 * self.share))
        self.write(p, ring, "\u2013" if self.share is None else f"{self.share:.0%}", 16, t["text"], bold=True)
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(t["muted"]))
        p.drawText(QRectF(104, 38, self.width() - 114, 70), Qt.AlignVCenter | Qt.TextWordWrap, tr(self.detail))


def _page(name, title, subtitle):
    d = ToolPage(name, title, subtitle)
    return d, d.body


def _start(m, job, done, progress=None):
    wk = Worker(job)
    if progress:
        wk.score.connect(progress)
    wk.done.connect(done)
    m.workers.add(wk)
    wk.finished.connect(lambda wk=wk: m.workers.discard(wk))
    wk.start()


def tb_probe(board, folder):
    """(verdict, [(uci, text)]) from local Syzygy files if a folder is given, else the Lichess tablebase."""
    words = {2: "win", 1: "win (50-move draw)", 0: "draw", -1: "loss (50-move draw)", -2: "loss"}
    if folder:
        import chess.syzygy
        with chess.syzygy.open_tablebase(folder) as tb:
            rows = []
            for mv in board.legal_moves:
                board.push(mv)
                w = 2 if board.is_checkmate() else -tb.probe_wdl(board)
                board.pop()
                rows.append((w, mv))
            return words[tb.probe_wdl(board)], [(mv.uci(), words[w]) for w, mv in sorted(rows, key=lambda x: -x[0])]
    import urllib.parse
    d = json.loads(_http_get("https://tablebase.lichess.ovh/standard?fen=" + urllib.parse.quote(board.fen()),
                             {"User-Agent": UA}))
    flip = {"win": "loss", "loss": "win", "cursed-win": "blessed-loss", "blessed-loss": "cursed-win",
            "maybe-win": "maybe-loss", "maybe-loss": "maybe-win"}
    return d["category"], [(x["uci"], flip.get(x["category"], x["category"])) for x in d["moves"]]


def custom_position(m):
    d, lay = _page("Custom Position", "Custom Position", "Set up any position, then check it with the engine or the tablebase.")
    alive = [True]
    d.finished.connect(lambda _r: alive.__setitem__(0, False))
    fen, row = QLineEdit(m.board.fen()), QHBoxLayout()
    fen.setPlaceholderText("Paste a FEN position")
    state = {"board": chess.Board()}
    pic, moves, info = BoardWidget(state["board"]), QListWidget(), QLabel()
    info.setWordWrap(True)

    def show():
        b = state["board"]
        pic.locked = not b.is_valid() or b.is_game_over()
        pic.update()
        fen.setText(b.fen())
        moves.clear()
        if not b.is_valid() or b.is_game_over():
            return info.setText("Game over." if b.is_valid() else "This position is not legal.")
        info.setText("Calculating...")
        snap, folder = b.copy(), str(m.cfg.value("syzygy_dir", ""))

        def job(_w):
            if len(snap.piece_map()) <= 7 and (folder or m.online_btn.isChecked()):
                try:
                    verdict, rows = tb_probe(snap.copy(), folder)
                    return snap.fen(), f"Tablebase: {verdict} for the side to move", rows
                except Exception as ex:  # missing table or no connection: fall back to the engine
                    log_error(str(ex))
            if not m.engine:
                return snap.fen(), "No engine available.", []
            with m.engine_lock:
                infos = m.engine.analyse(snap, chess.engine.Limit(time=1.0), multipv=5)
            rows = [(i["pv"][0].uci(), f"{i['score'].white().score(mate_score=10000) / 100:+.2f}")
                    for i in infos if i.get("pv")]
            return snap.fen(), "Engine evaluation (White's view). Tablebases cover 7 pieces or fewer.", rows

        def done(res):
            if not alive[0] or not res or res[0] != state["board"].fen():
                return
            info.setText(res[1])
            for uci, text in res[2]:
                it = QListWidgetItem(f"{state['board'].san(chess.Move.from_uci(uci)):<8} {text}")
                it.setData(Qt.UserRole, uci)
                moves.addItem(it)
        _start(m, job, done)

    def load():
        try:
            new = chess.Board(fen.text().strip())
        except ValueError:
            return info.setText("Invalid FEN.")
        state["board"].set_fen(new.fen())  # the widget keeps this same board object
        pic.flipped = not new.turn
        pic.clear_view()
        show()

    def move(mv):
        pic.anim_ms = m.bw.anim_ms
        pic.play(mv)
        show()

    def play(it):
        move(chess.Move.from_uci(it.data(Qt.UserRole)))

    def undo():
        if state["board"].move_stack:
            pic.take_back(m.step.value())
            show()

    def folder():
        path = QFileDialog.getExistingDirectory(d, "Folder with Syzygy files (cancel = use online)")
        m.cfg.setValue("syzygy_dir", path)
        show()
    for label, fn in (("Load FEN", load), ("Undo", undo), ("Syzygy folder...", folder)):
        b = QPushButton(label)
        b.clicked.connect(lambda _=False, fn=fn: fn())
        row.addWidget(b)
    pic.moved.connect(move)
    d.add_board(m, pic)
    lay.addWidget(fen)
    lay.addLayout(row)
    lay.addWidget(info)
    lay.addWidget(moves, 1)
    moves.itemDoubleClicked.connect(play)
    fen.returnPressed.connect(load)
    load()
    m.present_page(d)


# ---------------------------------------------------------------- calendar: tournaments, routines, results
def next_date(ev, today):
    """First date on or after `today` (datetime.date) on which the event happens, else None."""
    first = datetime.date.fromisoformat(ev["date"])
    if first >= today:
        return first
    step = {"Daily": 1, "Weekly": 7}.get(ev.get("repeat"))
    return today + datetime.timedelta(days=(first - today).days % step) if step else None


def load_events(m):
    return read_json(Path(m.user_dir()) / "events.json", [])


def countdown(days):
    return "Today" if days == 0 else "Tomorrow" if days == 1 else f"{days} days to go"


def result_text(ev):
    r = ev.get("result") or {}
    parts = [f"{label} {r[k]}" for k, label in (("score", "Score"), ("place", "Place"), ("rating", "Rating")) if r.get(k)]
    if r.get("games"):
        st = round_stats(r["games"])
        parts.append(f"+{st['w']} ={st['d']} -{st['l']}")
        if st["perf"]:
            parts.append(f"Perf \u2248{st['perf']}")
    return " \u00b7 ".join(parts)


ROUND_POINTS = {"1": 1.0, "\u00bd": 0.5, "0": 0.0, "Bye 1": 1.0, "Bye \u00bd": 0.5}
ROUND_COLUMNS = (  # key, header, choices (None = free text)
    ("round", "Rd", None), ("color", "Color", ("White", "Black")), ("title", "Title", ("", "GM", "IM", "FM", "CM",
     "WGM", "WIM", "WFM", "WCM", "NM")), ("opponent", "Opponent", None), ("elo", "Rating", None),
    ("result", "Result", ("", *ROUND_POINTS)), ("ending", "Ended by", ("", "Checkmate", "Resignation", "Time",
     "Agreement", "Repetition", "Stalemate", "50-move rule", "Insufficient material", "Forfeit")),
    ("opening", "Opening / ECO", None), ("moves", "Moves", None), ("notes", "Key moment", None))


FIDE_PD = (3, 10, 17, 25, 32, 39, 46, 53, 61, 68, 76, 83, 91, 98, 106, 113, 121, 129, 137, 145, 153, 162, 170,
           179, 188, 197, 206, 215, 225, 235, 245, 256, 267, 278, 290, 302, 315, 328, 344, 357, 374, 391, 411,
           432, 456, 484, 517, 559, 619, 735)  # upper rating gap for expected score .50, .51, ... .99
FIDE_DP = (0, 7, 14, 21, 29, 36, 43, 50, 57, 65, 72, 80, 87, 95, 102, 110, 117, 125, 133, 141, 149, 158, 166,
           175, 184, 193, 202, 211, 220, 230, 240, 251, 262, 273, 284, 296, 309, 322, 336, 351, 366, 383, 401,
           422, 444, 470, 501, 538, 589, 677, 800)  # performance offset for fractional score .50 ... 1.00
RATING_SYSTEMS = ("FIDE", "Lichess", "Chess.com")


def fide_expected(mine, opp):
    gap = mine - opp
    size = abs(gap) if mine >= 2650 else min(abs(gap), 400)
    pd = 0.5 + sum(size > limit for limit in FIDE_PD) / 100
    return pd if gap >= 0 else 1 - pd


def glicko_update(r, rd, vol, opp, score, opp_rd=60.0, second=True, tau=0.75):
    """One game as one rating period. second=True is Glicko-2, False is Glicko-1. No inactivity decay."""
    k = 173.7178
    mu, phi, mu_j, phi_j = (r - 1500) / k, rd / k, (opp - 1500) / k, opp_rd / k
    g = 1 / math.sqrt(1 + 3 * phi_j ** 2 / math.pi ** 2)
    e = 1 / (1 + math.exp(-g * (mu - mu_j)))
    v = 1 / (g * g * e * (1 - e))
    if second:  # solve for the new volatility (Glickman's iteration)
        delta, a = v * g * (score - e), math.log(vol ** 2)

        def f(x):
            ex = math.exp(x)
            return ex * (delta ** 2 - phi ** 2 - v - ex) / (2 * (phi ** 2 + v + ex) ** 2) - (x - a) / tau ** 2

        low = a
        if delta ** 2 > phi ** 2 + v:
            high = math.log(delta ** 2 - phi ** 2 - v)
        else:
            step = 1
            while f(a - step * tau) < 0:
                step += 1
            high = a - step * tau
        fl, fh = f(low), f(high)
        while abs(high - low) > 1e-6:
            mid = low + (low - high) * fl / (fh - fl)
            fm = f(mid)
            if fm * fh <= 0:
                low, fl = high, fh
            else:
                fl /= 2
            high, fh = mid, fm
        vol = math.exp(low / 2)
        phi = math.sqrt(phi ** 2 + vol ** 2)
    new_phi = 1 / math.sqrt(1 / phi ** 2 + 1 / v)
    return r + k * new_phi ** 2 * g * (score - e), k * new_phi, vol


def rating_change(games, cfg):
    """(change, new rating) for the rated games, or None without a starting rating or games."""
    mine = cfg.get("mine") or 0
    rated = [(int(g["elo"]), ROUND_POINTS[g["result"]]) for g in games
             if g.get("result") in ("1", "\u00bd", "0") and g.get("ending") != "Forfeit"
             and str(g.get("elo", "")).isdigit() and int(g["elo"]) > 0]
    if not mine or not rated:
        return None
    system = cfg.get("system", "FIDE")
    if system == "FIDE":  # the whole event is rated from the starting rating
        k = cfg.get("k", 20)
        if k * len(rated) > 700:
            k = 700 // len(rated)
        change = k * sum(pts - fide_expected(mine, opp) for opp, pts in rated)
        return round(change, 1), round(mine + change)
    r, rd, vol = mine, cfg.get("rd", 60), 0.09
    for opp, pts in rated:  # online ratings update after every game
        r, rd, vol = glicko_update(r, rd, vol, opp, pts, second=system == "Lichess")
    return round(r - mine), round(r)


def round_stats(games):
    """Totals of the per-round records. Byes and forfeits score points but are not counted as games played."""
    st = {"points": 0.0, "rounds": 0, "w": 0, "d": 0, "l": 0, "perf": None, "avg": None,
          "White": [0.0, 0], "Black": [0.0, 0]}
    rated = []
    for g in games:
        pts = ROUND_POINTS.get(g.get("result"))
        if pts is None:  # not played yet
            continue
        st["points"] += pts
        st["rounds"] += 1
        if g["result"].startswith("Bye") or g.get("ending") == "Forfeit":
            continue
        st["w" if pts == 1 else "d" if pts == 0.5 else "l"] += 1
        side = st.get(g.get("color"))
        if side:
            side[0] += pts
            side[1] += 1
        if str(g.get("elo", "")).isdigit() and int(g["elo"]) > 0:
            rated.append((int(g["elo"]), pts))
    if rated:
        st["avg"] = round(sum(e for e, _ in rated) / len(rated))
        share = sum(x for _, x in rated) / len(rated)
        dp = FIDE_DP[round(abs(share - 0.5) * 100)]  # FIDE table 8.1.1
        st["perf"] = st["avg"] + (dp if share >= 0.5 else -dp)
    return st


def rounds_dialog(parent, name, games, cfg):
    """Edit the games of one tournament. Returns (games, rating settings), or None when cancelled."""
    from PySide6.QtWidgets import QDialogButtonBox, QTableWidget, QTableWidgetItem, QHeaderView
    dlg = QDialog(parent)
    dlg.setWindowTitle(f"Rounds: {name}")
    dlg.resize(1080, 520)
    table, summary = QTableWidget(0, len(ROUND_COLUMNS)), QLabel()
    table.setHorizontalHeaderLabels([h for _k, h, _c in ROUND_COLUMNS])
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(38)
    head = table.horizontalHeader()
    for col, width in enumerate((44, 96, 84, 160, 70, 90, 150, 140, 64)):
        table.setColumnWidth(col, width)
    head.setSectionResizeMode(len(ROUND_COLUMNS) - 1, QHeaderView.Stretch)
    summary.setWordWrap(True)
    system, mine, k_box = QComboBox(), QSpinBox(maximum=3500), QComboBox()
    rd = QSpinBox(minimum=30, maximum=500, value=int(cfg.get("rd", 60)))
    system.addItems(RATING_SYSTEMS)
    system.setCurrentText(cfg.get("system", "FIDE"))
    mine.setValue(int(cfg.get("mine", 0)))
    mine.setSpecialValueText("\u2013")
    for value, text in ((40, "K 40 (new, or junior under 2300)"), (20, "K 20 (below 2400)"), (10, "K 10 (reached 2400)")):
        k_box.addItem(text, value)
    k_box.setCurrentIndex(k_box.findData(cfg.get("k", 20)))
    rd_label = QLabel("RD (deviation)")

    def settings():
        return {"system": system.currentText(), "mine": mine.value(), "k": k_box.currentData(), "rd": rd.value()}

    def read():
        rows = []
        for r in range(table.rowCount()):
            row = {}
            for c, (k, _h, choices) in enumerate(ROUND_COLUMNS):
                if choices:
                    row[k] = table.cellWidget(r, c).currentData()
                else:
                    item = table.item(r, c)
                    row[k] = item.text().strip() if item else ""
            rows.append(row)
        return rows

    def refresh(*_):
        if any(table.cellWidget(r, c) is None for r in range(table.rowCount())
               for c, col in enumerate(ROUND_COLUMNS) if col[2]):
            return  # a row is still being built
        st = round_stats(read())
        text = f"<b>{st['points']:g} / {st['rounds']}</b> &nbsp; +{st['w']} ={st['d']} -{st['l']}"
        for side in ("White", "Black"):
            text += f" &nbsp;&middot;&nbsp; {side} {st[side][0]:g}/{st[side][1]}"
        if st["perf"]:
            text += f" &nbsp;&middot;&nbsp; Average opponent {st['avg']} &nbsp;&middot;&nbsp; Performance \u2248 <b>{st['perf']}</b>"
        fide = system.currentText() == "FIDE"
        k_box.setVisible(fide)
        rd.setVisible(not fide)
        rd_label.setVisible(not fide)
        out = rating_change(read(), settings())
        if out:
            note = {"FIDE": "FIDE Elo", "Lichess": "Glicko-2 estimate", "Chess.com": "Glicko estimate"}
            text += f"<br>Rating change <b>{out[0]:+g}</b> &rarr; <b>{out[1]}</b> ({note[system.currentText()]})"
        elif not mine.value():
            text += "<br>Enter your rating to calculate the change."
        summary.setText(text)

    def add(game=None):
        r = table.rowCount()
        if game is None:  # next round, colors usually alternate
            last = read()[-1] if r else {}
            game = {"round": str(r + 1), "color": "Black" if last.get("color") == "White" else "White"}
        table.insertRow(r)
        for c, (k, _h, choices) in enumerate(ROUND_COLUMNS):
            if choices:
                box = QComboBox()
                for value in choices:
                    box.addItem(value or "\u2013", value)
                box.setCurrentIndex(max(0, box.findData(game.get(k, ""))))
                box.currentIndexChanged.connect(refresh)
                table.setCellWidget(r, c, box)
            else:
                table.setItem(r, c, QTableWidgetItem(str(game.get(k, ""))))
        refresh()

    def remove():
        if table.currentRow() >= 0:
            table.removeRow(table.currentRow())
            refresh()

    top = QHBoxLayout()
    for w in (QLabel("Rating system"), system, QLabel("Your rating"), mine, k_box, rd_label, rd):
        top.addWidget(w)
    top.addStretch(1)
    for g in games:
        add(g)
    system.currentIndexChanged.connect(refresh)
    k_box.currentIndexChanged.connect(refresh)
    mine.valueChanged.connect(refresh)
    rd.valueChanged.connect(refresh)
    if not games:
        add()
    table.itemChanged.connect(refresh)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    bar = QHBoxLayout()
    for label, fn in (("Add round", lambda: add()), ("Remove round", remove)):
        b = QPushButton(label)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False, fn=fn: fn())
        bar.addWidget(b)
    bar.addStretch(1)
    bar.addWidget(buttons)
    v = QVBoxLayout(dlg)
    v.addLayout(top)
    v.addWidget(table, 1)
    v.addWidget(summary)
    v.addLayout(bar)
    refresh()
    if dlg.exec() != QDialog.Accepted:
        return None
    # drop rows that were added but never filled in
    return [g for g in read() if any(g[k] for k in ("opponent", "elo", "result", "opening", "notes"))], settings()


# ---------------------------------------------------------------- tournament training plan
PLAN_TASKS = {"puzzles": "Tactics puzzles", "calculation": "Deep calculation", "openings": "Opening repertoire drill",
              "prep": "Opponent and line preparation", "endgame": "Endgame positions", "play": "Long practice game",
              "review": "Analyze your own game", "rest": "Rest day: no chess needed",
              "warmup": "Light warm-up: a few easy puzzles"}

PLAN_NOTES = {  # how to do each task: (build-up, sharpening)
    "puzzles": ("Mixed motifs, accuracy before speed", "Timed sets, find the threat first"),
    "calculation": ("Hard positions: write 2-3 candidates and full lines", "Calculate on the clock, no moving pieces"),
    "openings": ("Learn the plans and pawn structures, not only moves", "Recall main lines from memory"),
    "prep": ("Fill gaps against common replies", "Likely opponents, one line per colour"),
    "endgame": ("Rook and pawn basics, play them out", "Convert and defend against the engine"),
    "play": ("Tournament time control, no distractions", "Start from your repertoire, manage the clock"),
    "review": ("Analyze without engine first, then check", "Note the critical moment and time used"),
}

PLAN_STYLES = {  # task pairs that rotate day by day: (main task, second task)
    "Balanced": (("calculation", "openings"), ("puzzles", "endgame"), ("openings", "calculation")),
    "Tactics focus": (("calculation", "puzzles"), ("puzzles", "openings"), ("calculation", "endgame")),
    "Opening focus": (("openings", "puzzles"), ("openings", "calculation"), ("prep", "puzzles")),
    "Endgame focus": (("endgame", "puzzles"), ("endgame", "calculation"), ("openings", "endgame")),
}
AUTO_STYLE = "From my results"


def weak_spot(events):
    """(task, reason) taken from the recorded rounds of earlier tournaments, or None."""
    games = [g for e in events for g in (e.get("result") or {}).get("games", [])
             if g.get("result") in ("1", "\u00bd", "0") and g.get("ending") != "Forfeit"]
    if len(games) < 3:
        return None
    lost = [g for g in games if g["result"] == "0"]
    if lost and sum(g.get("ending") == "Time" for g in lost) / len(lost) >= 0.3:
        return "play", "many losses on time"
    if lost and sum(str(g.get("moves", "")).isdigit() and int(g["moves"]) <= 25 for g in lost) / len(lost) >= 0.3:
        return "openings", "many losses within 25 moves"
    if lost and sum(str(g.get("moves", "")).isdigit() and int(g["moves"]) >= 45 for g in lost) / len(lost) >= 0.3:
        return "endgame", "many losses after move 45"
    st = round_stats(games)
    w, b = (st[c][0] / st[c][1] if st[c][1] else None for c in ("White", "Black"))
    if w is not None and b is not None and abs(w - b) >= 0.25:
        return "prep", f"weaker results with {'Black' if b < w else 'White'}"
    return ("calculation", "losses in the middlegame") if lost else None


def build_plan(start, event_day, minutes, style="Balanced", rest=None, weak=None):
    """{iso date: [tasks]}, at most the last 8 weeks: build-up, sharpening (14 days), then taper (3 days)."""
    plan = {}
    first = max(start, event_day - datetime.timedelta(days=56))
    pairs = PLAN_STYLES.get(style, PLAN_STYLES["Balanced"])
    for i in range((event_day - first).days + 1):
        day = first + datetime.timedelta(days=i)
        left = (event_day - day).days
        sharp = left <= 14
        if left == 0:
            items = [("warmup", 10)]
        elif left == 1:
            items = [("openings", max(15, minutes // 3))]
        elif left <= 3:  # taper: lighter days, familiar material
            items = [("prep", minutes // 3), ("puzzles", minutes // 4)]
        elif day.weekday() == rest or (rest is None and left % 7 == 4 and left > 7):
            items = [("rest", 0)]
        elif day.weekday() == 5:  # weekly simulation, with its analysis
            items = [("play", minutes * 2 // 3), ("review", minutes - minutes * 2 // 3)]
        else:
            x, y = pairs[i % 3]
            if weak and i % 2 == 0:  # every other day starts with the weak spot
                x, y = weak, x if x != weak else y
            if sharp and y == "endgame" and i % 2:
                y = "prep"
            items = [(x, minutes * 3 // 5), (y, minutes - minutes * 3 // 5)]
        plan[day.isoformat()] = [{"task": t, "min": n, "done": False,
                                  "note": PLAN_NOTES.get(t, ("", ""))[sharp]} for t, n in items]
    return plan


def plan_streak(plan, today):
    """Days in a row with everything done; an unfinished today does not break it yet."""
    run = 0
    for iso in sorted((d for d in plan if d <= today.isoformat()), reverse=True):
        if not plan[iso]:
            continue  # nothing planned: neither counts nor breaks
        if all(x["done"] or x["task"] == "rest" for x in plan[iso]):
            run += 1
        elif iso != today.isoformat():
            break
    return run


def plan_dialog(m, event_id):
    events = load_events(m)
    ev = next((e for e in events if e["id"] == event_id), None)
    if not ev:
        return
    today, target = datetime.date.today(), datetime.date.fromisoformat(ev["date"])
    dlg = QDialog(m)
    dlg.setWindowTitle(f"Training plan: {ev['title']}")
    dlg.resize(700, 760)
    head, bar, tree = QLabel(), QProgressBar(), QTreeWidget()
    tree.setHeaderHidden(True)
    saved = ev.get("plan") or {}
    mode, style, minutes, rest = QComboBox(), QComboBox(), QComboBox(), QComboBox()
    mode.addItems(["Prebuilt", "Manual"])
    mode.setCurrentText(saved.get("mode", "Prebuilt"))
    style.addItems([*PLAN_STYLES, AUTO_STYLE])
    style.setCurrentText(saved.get("style", "Balanced"))
    for n in (15, 30, 60, 90, 120, 180, 240):
        minutes.addItem(f"{n} minutes a day", n)
    minutes.setCurrentIndex(max(0, minutes.findData(saved.get("minutes", 30))))
    rest.addItem("Automatic rest days", None)
    for i, name in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")):
        rest.addItem(f"Rest on {name}", i)
    rest.setCurrentIndex(max(0, rest.findData(saved.get("rest"))))
    task, length = QComboBox(), QSpinBox(minimum=5, maximum=240, value=20, singleStep=5, suffix=" min")
    task.setEditable(True)  # pick a built-in task or type your own
    for key_ in ("puzzles", "calculation", "openings", "prep", "endgame", "play", "review", "rest"):
        task.addItem(PLAN_TASKS[key_], key_)

    def store():
        m._store(Path(m.user_dir()) / "events.json", events)

    def generate():
        n, look, day_off = minutes.currentData(), style.currentText(), rest.currentData()
        old = (ev.get("plan") or {}).get("days", {})
        spot = weak_spot(events) if look == AUTO_STYLE else None
        new = build_plan(today, target, n, look, day_off, spot[0] if spot else None)
        kept = {d: v for d, v in old.items() if d < today.isoformat()}  # history stays as it was
        for iso, items in new.items():  # ticks already made today survive a change of settings
            ticked_ = {x["task"] for x in old.get(iso, []) if x["done"]}
            for x in items:
                x["done"] = x["task"] in ticked_
        ev["plan"] = {"mode": "Prebuilt", "minutes": n, "style": look, "rest": day_off, "days": {**kept, **new}}
        store()
        fill()

    def manual_days():
        """The plan's days, with an (empty) entry for every day up to the tournament."""
        plan_ = ev.setdefault("plan", {"days": {}})
        plan_["mode"] = "Manual"
        for i in range(min((target - today).days + 1, 90)):
            plan_["days"].setdefault((today + datetime.timedelta(days=i)).isoformat(), [])
        return plan_["days"]

    def selected():
        it = tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def edited(iso):
        store()
        fill(iso)

    def add_task():
        where, text = selected(), task.currentText().strip()
        if not where or where[0] < today.isoformat() or not text:
            return
        index = task.findText(text)
        key_ = task.itemData(index) if index >= 0 else text
        manual_days()[where[0]].append({"task": key_, "min": 0 if key_ == "rest" else length.value(),
                                        "done": False})
        edited(where[0])

    def remove_task():
        where = selected()
        if where and where[1] is not None and where[0] >= today.isoformat():
            del manual_days()[where[0]][where[1]]
            edited(where[0])

    def copy_day():
        where = selected()
        if not where or QMessageBox.question(
                dlg, "Copy day", "Replace all upcoming days before the tournament with this day?") != QMessageBox.Yes:
            return
        days = manual_days()
        source = days[where[0]]
        for iso in days:
            if today.isoformat() <= iso < target.isoformat() and iso != where[0]:
                days[iso] = [{**x, "done": False} for x in source]
        edited(where[0])

    def clear_days():
        if QMessageBox.question(dlg, "Clear", "Remove every task from today onwards?") != QMessageBox.Yes:
            return
        days = manual_days()
        for iso in days:
            if iso >= today.isoformat():
                days[iso] = []
        edited(today.isoformat())

    def switch_mode(name):
        if name == "Manual":
            manual_days()  # the current plan is the starting point
            edited(today.isoformat())
        elif QMessageBox.question(dlg, "Prebuilt plan",
                                  "Replace your upcoming manual tasks with a prebuilt plan?") == QMessageBox.Yes:
            generate()
        else:
            mode.blockSignals(True)
            mode.setCurrentText("Manual")
            mode.blockSignals(False)
        prebuilt_box.setVisible(mode.currentText() == "Prebuilt")
        manual_box.setVisible(mode.currentText() == "Manual")

    def summary():
        days = ev["plan"]["days"]
        items = days.get(today.isoformat(), [])
        real = [x for x in items if x["task"] != "rest"]
        done = sum(x["done"] for x in real)
        head.setText(f"<h2>{countdown(max((target - today).days, 0))}</h2>Today: {done} of {len(real)} done"
                     f" &middot; Streak: <b>{plan_streak(days, today)}</b> day(s)")
        left = (target - today).days
        phase = "Tournament day" if left <= 0 else "Taper" if left <= 3 else "Sharpening" if left <= 14 else "Build-up"
        extra = f"<br>Phase: <b>{phase}</b>"
        if style.currentText() == AUTO_STYLE and mode.currentText() == "Prebuilt":
            spot = weak_spot(events)
            extra += (f" &middot; Focus: {PLAN_TASKS[spot[0]]} ({spot[1]})" if spot
                      else " &middot; Record at least 3 rounds for a personal focus; using Balanced")
        head.setText(head.text() + extra)
        every = [x for v in days.values() for x in v if x["task"] != "rest"]
        bar.setRange(0, max(len(every), 1))
        bar.setValue(sum(x["done"] for x in every))
        bar.setFormat("Whole plan: %p%")

    def fill(focus=None):
        focus = focus or today.isoformat()
        tree.blockSignals(True)
        tree.clear()
        for iso, items in sorted(ev["plan"]["days"].items()):
            day = datetime.date.fromisoformat(iso)
            left = (target - day).days
            tag = "Today" if day == today else "Tournament day" if not left else f"{left} day(s) before"
            top = QTreeWidgetItem([f"{bahasa.tanggal(day, '%a %d %b')}  \u00b7  {tr(tag)}"])
            top.setData(0, Qt.UserRole, (iso, None))
            tree.addTopLevelItem(top)
            for i, x in enumerate(items):
                child = QTreeWidgetItem([tr(PLAN_TASKS.get(x["task"], x["task"])) + (f"  ({x['min']} min)" if x["min"] else "")
                                         + (f"\n{x['note']}" if x.get("note") else "")])
                child.setData(0, Qt.UserRole, (iso, i))
                if x["task"] != "rest":
                    child.setCheckState(0, Qt.Checked if x["done"] else Qt.Unchecked)
                    if day > today:
                        child.setFlags(child.flags() & ~Qt.ItemIsUserCheckable)
                top.addChild(child)
            top.setExpanded(0 <= (day - today).days <= 2 or iso == focus)
            if iso == focus:
                tree.setCurrentItem(top)
        tree.blockSignals(False)
        summary()

    def ticked(item, _column):
        where = item.data(0, Qt.UserRole)
        if where and where[1] is not None:
            ev["plan"]["days"][where[0]][where[1]]["done"] = item.checkState(0) == Qt.Checked
            store()
            summary()

    def start_task():
        where = selected()
        if where and where[1] is None:  # a day is selected: start its first open task
            open_ = [i for i, x in enumerate(ev["plan"]["days"][where[0]]) if not x["done"]]
            where = (where[0], open_[0]) if open_ else None
        if not where:
            return
        name = ev["plan"]["days"][where[0]][where[1]]["task"]
        run = {"puzzles": lambda: m.open_page("Puzzles", puzzle_window),
               "warmup": lambda: m.open_page("Puzzles", puzzle_window),
               "openings": lambda: m.show_work("Train"), "prep": lambda: m.show_work("Explore"),
               "calculation": lambda: m.open_page("Custom Position", custom_position), "play": lambda: m.show_work("Play"),
               "review": lambda: m.open_page("Game Review", game_review),
               "endgame": lambda: m.open_page("Custom Position", custom_position)}.get(name)
        if run:
            dlg.accept()
            run()
            m._mark_nav()

    go_btn = QPushButton("Start selected task", objectName="primary")
    go_btn.clicked.connect(lambda _=False: start_task())
    prebuilt_box, manual_box = QWidget(), QWidget()
    pre, man, edit, bulk = QHBoxLayout(prebuilt_box), QVBoxLayout(manual_box), QHBoxLayout(), QHBoxLayout()
    for box_ in (pre, man):
        box_.setContentsMargins(0, 0, 0, 0)
    for w in (style, minutes, rest):
        pre.addWidget(w, 1)
    edit.addWidget(task, 1)
    edit.addWidget(length)
    for row_, label, fn in ((edit, "Add to day", add_task), (bulk, "Remove task", remove_task),
                            (bulk, "Copy day to all", copy_day), (bulk, "Clear upcoming", clear_days)):
        b = QPushButton(label)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False, fn=fn: fn())
        row_.addWidget(b)
    man.addLayout(edit)
    man.addLayout(bulk)
    v = QVBoxLayout(dlg)
    for w in (head, bar, mode, prebuilt_box, manual_box, tree, go_btn):
        v.addWidget(w, 1 if w is tree else 0)
    prebuilt_box.setVisible(mode.currentText() == "Prebuilt")
    manual_box.setVisible(mode.currentText() == "Manual")
    tree.itemChanged.connect(ticked)
    mode.currentTextChanged.connect(switch_mode)
    for combo in (style, minutes, rest):
        combo.currentIndexChanged.connect(lambda _i: generate())
    if ev.get("plan"):
        fill()
    else:
        generate()
    dlg.exec()


def calendar_page(m):
    from PySide6.QtCore import QDate
    from PySide6.QtGui import QTextCharFormat
    from PySide6.QtWidgets import QCalendarWidget, QDateEdit
    d, lay = _page("Calendar", "Calendar", "Tournaments, training routines and results.")
    events, current = load_events(m), [None]
    d.stale = lambda: True  # reload on every visit: the plan window also writes events
    cal, lst = QCalendarWidget(), QListWidget()
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    cal.setFirstDayOfWeek(Qt.Monday)
    weekend = cal.weekdayTextFormat(Qt.Saturday)
    weekend.setForeground(QColor(T()["gold"]))
    for day in (Qt.Saturday, Qt.Sunday):
        cal.setWeekdayTextFormat(day, weekend)
    cal.setMinimumHeight(300)
    lst.setSpacing(4)
    lst.setStyleSheet("QListWidget::item { padding: 6px 8px; min-height: 36px; }")
    title, place = QLineEdit(), QLineEdit()
    title.setPlaceholderText("Tournament or routine name")
    place.setPlaceholderText("Venue (OTB) or platform (online)")
    kind, mode, repeat = QComboBox(), QComboBox(), QComboBox()
    kind.addItems(["Tournament", "Training"])
    mode.addItems(["OTB", "Online"])
    repeat.addItems(["Once", "Weekly", "Daily"])
    when = QDateEdit(QDate.currentDate())
    when.setCalendarPopup(True)
    when.setDisplayFormat("dd MMM yyyy")
    box, form, results = QGroupBox("Tournament results"), QFormLayout(), {}
    rform = QFormLayout(box)
    for key_, label, hint in (("score", "Score", "4.5 / 7"), ("place", "Final place", "3rd of 40"),
                              ("rating", "Rating change", "+12"), ("notes", "Notes", "What to work on next")):
        results[key_] = QLineEdit()
        results[key_].setPlaceholderText(hint)
        rform.addRow(label, results[key_])
    rounds_btn = QPushButton("Results per round...")
    rounds_btn.setAutoDefault(False)
    rform.addRow(rounds_btn)
    for label, w in (("Type", kind), ("Name", title), ("Date", when), ("Played", mode),
                     ("Location", place), ("Repeat", repeat)):
        form.addRow(label, w)

    def sync(*_):
        tour = kind.currentText() == "Tournament"
        box.setVisible(tour)
        repeat.setEnabled(not tour)

    def fill():
        today = datetime.date.today()
        lst.clear()
        cal.setDateTextFormat(QDate(), QTextCharFormat())
        mark = QTextCharFormat()
        mark.setBackground(QColor(T()["accent"]))
        mark.setForeground(QColor(T()["on_accent"]))
        routine = QTextCharFormat()  # lighter than a tournament, so it does not flood the month
        routine.setForeground(QColor(T()["gold"]))
        routine.setFontUnderline(True)
        routine.setFontWeight(QFont.Bold)
        marked = set()
        coming = sorted((e for e in events if next_date(e, today)), key=lambda e: next_date(e, today))
        past = sorted((e for e in events if not next_date(e, today)), key=lambda e: e["date"], reverse=True)
        for e in coming + past:
            day = next_date(e, today)
            extra = countdown((day - today).days) if day else result_text(e) or "Finished"
            it = QListWidgetItem(f"{bahasa.tanggal(day or datetime.date.fromisoformat(e['date']), '%d %b %Y')}  {e['title']}\n"
                                 f"{e['type']} \u00b7 {e['mode']} \u00b7 {extra}")
            it.setData(Qt.UserRole, e["id"])
            lst.addItem(it)
            # repeating events are marked for the next 8 weeks
            first = datetime.date.fromisoformat(e["date"])
            step = {"Daily": 1, "Weekly": 7}.get(e.get("repeat"))
            for i in range(56 // step if step else 1):
                x = first + datetime.timedelta(days=i * (step or 0))
                if e["type"] == "Tournament":
                    marked.add(x)
                    cal.setDateTextFormat(QDate(x.year, x.month, x.day), mark)
                elif e.get("repeat") != "Daily" and x not in marked:  # a daily routine needs no marks
                    cal.setDateTextFormat(QDate(x.year, x.month, x.day), routine)

    def show(ev):
        current[0] = ev["id"] if ev else None
        ev = ev or {}
        title.setText(ev.get("title", ""))
        place.setText(ev.get("place", ""))
        kind.setCurrentText(ev.get("type", "Tournament"))
        mode.setCurrentText(ev.get("mode", "OTB"))
        repeat.setCurrentText(ev.get("repeat", "Once"))
        when.setDate(QDate.fromString(ev["date"], Qt.ISODate) if ev else cal.selectedDate())
        for k, w in results.items():
            w.setText((ev.get("result") or {}).get(k, ""))
        sync()

    def save():
        if not title.text().strip():
            return title.setFocus()
        tour = kind.currentText() == "Tournament"
        ev = {"id": current[0] or uuid.uuid4().hex[:8], "title": title.text().strip(), "type": kind.currentText(),
              "date": when.date().toString(Qt.ISODate), "mode": mode.currentText(), "place": place.text().strip(),
              "repeat": "Once" if tour else repeat.currentText(),
              "result": {k: w.text().strip() for k, w in results.items()} if tour else {}}
        old = next((e for e in events if e["id"] == ev["id"]), {})
        if tour and (old.get("result") or {}).get("games"):
            ev["result"]["games"] = old["result"]["games"]
            ev["result"]["rating_cfg"] = old["result"].get("rating_cfg", {})
        if tour and old.get("plan"):
            if old["date"] == ev["date"]:
                ev["plan"] = old["plan"]  # a moved tournament gets a fresh plan
        new = [e for e in events if e["id"] != ev["id"]] + [ev]
        if m._store(Path(m.user_dir()) / "events.json", new):
            events[:] = new
            current[0] = ev["id"]
            fill()

    def rounds():
        save()  # the games are stored with the saved tournament
        ev = next((e for e in events if e["id"] == current[0]), None)
        if not ev or ev["type"] != "Tournament":
            return QMessageBox.information(d, "Rounds", "Enter the tournament name first.")
        old = ev["result"].get("games", [])
        had = rating_change(old, ev["result"].get("rating_cfg", {}))
        out = rounds_dialog(d, ev["title"], old, ev["result"].get("rating_cfg", {}))
        if out is None:
            return
        games, cfg = out
        ev["result"].update(games=games, rating_cfg=cfg)
        change = rating_change(games, cfg)
        if change or had:
            ev["result"]["rating"] = f"{change[0]:+g}" if change else ""
        st = round_stats(games)
        if st["rounds"] or old:  # the score follows the rounds
            ev["result"]["score"] = f"{st['points']:g} / {st['rounds']}" if st["rounds"] else ""
        if m._store(Path(m.user_dir()) / "events.json", events):
            show(ev)
            fill()

    def delete():
        if current[0] and QMessageBox.question(d, "Delete", "Delete this event?") == QMessageBox.Yes:
            new = [e for e in events if e["id"] != current[0]]
            if m._store(Path(m.user_dir()) / "events.json", new):
                events[:] = new
                show(None)
                fill()

    def plan():
        ev = next((e for e in events if e["id"] == current[0]), None)
        if not ev or ev["type"] != "Tournament" or ev["date"] < datetime.date.today().isoformat():
            return QMessageBox.information(d, "Training plan", "Select (or save) an upcoming tournament first.")
        plan_dialog(m, ev["id"])
        events[:] = load_events(m)

    kind.currentTextChanged.connect(sync)
    rounds_btn.clicked.connect(lambda _=False: rounds())
    lst.itemClicked.connect(lambda it: show(next(e for e in events if e["id"] == it.data(Qt.UserRole))))
    cal.clicked.connect(lambda day: (show(None), when.setDate(day)))
    row, left, right, buttons = QHBoxLayout(), QVBoxLayout(), QVBoxLayout(), QGridLayout()
    left.addWidget(cal)
    left.addWidget(lst, 1)
    for i, (label, fn) in enumerate((("New", lambda: show(None)), ("Save", save), ("Delete", delete),
                                     ("Make My Own Training Plan", plan))):
        b = QPushButton(label, objectName="primary" if label == "Save" else "")
        b.clicked.connect(lambda _=False, fn=fn: fn())
        # first row: three equal buttons; second row: the plan button across the full width
        buttons.addWidget(b, *((0, i) if i < 3 else (1, 0, 1, 3)))
        buttons.setColumnStretch(min(i, 2), 1)
    right.addLayout(form)
    right.addWidget(box)
    right.addLayout(buttons)
    right.addStretch(1)
    row.addLayout(left, 3)
    row.addLayout(right, 2)
    lay.addLayout(row, 1)
    show(None)
    fill()
    m.present_page(d)


def insights_html(games, speeds, name_of):
    out = ["<h2>Opening insights</h2>"]
    for tag, side in (("w", "White"), ("b", "Black")):
        fam, total = {}, 0
        for c, sc, sp, mv in games:
            if c != tag or sp not in speeds:
                continue
            name = opening_of(mv.split(), 24, name_of)
            e = fam.setdefault((name or "Unnamed").split(":")[0], [0, 0.0])
            e[0] += 1
            e[1] += sc
            total += 1
        out.append(f"<h3>As {side} ({total} games)</h3>")
        ranked = sorted(((n, sc / n, f) for f, (n, sc) in fam.items() if n >= 5 and f != "Unnamed"),
                        key=lambda x: (x[1] * x[0] + 2.5) / (x[0] + 5), reverse=True)
        if len(ranked) < 2:
            out.append("<p>Not enough data: at least two openings with 5 games each are needed.</p>")
            continue
        half = min(3, len(ranked) // 2)
        for head, rows in (("Strongest", ranked[:half]), ("Weakest", ranked[::-1][:half])):
            out.append(f"<b>{head}</b><ul>" + "".join(
                f"<li>{html.escape(f)}: {100 * s:.0f}% over {n} games</li>" for n, s, f in rows) + "</ul>")
        n, s, f = ranked[-1]
        often = max(ranked, key=lambda x: x[0])
        out.append(f"<b>Suggestions</b><ul><li>Review your {html.escape(f)} games first (Game Review).</li>"
                   f"<li>{html.escape(often[2])} is what you play most ({often[0]} games): keep that line in "
                   f"your repertoire and train it.</li></ul>")
    out.append("<p><i>Score = wins plus half the draws. Small samples are only a hint.</i></p>")
    return "".join(out)


def themes(fen, moves):
    """Tactical motifs of a solution (board heuristics; a puzzle can have several)."""
    b, line = chess.Board(fen), [chess.Move.from_uci(u) for u in moves.split()]
    me, mv, found = b.turn, line[0], set()
    value = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
    victim = b.piece_type_at(mv.to_square)
    if victim and victim != chess.PAWN and not b.is_attacked_by(not me, mv.to_square):
        found.add("Hanging Piece")
    if victim and b.is_pinned(not me, mv.to_square):
        found.add("Pin")
    pinned = {q for q in chess.SquareSet(b.occupied_co[not me]) if b.is_pinned(not me, q)}
    b.push(mv)
    if any(b.is_pinned(not me, q) and q not in pinned for q in chess.SquareSet(b.occupied_co[not me])):
        found.add("Pin")
    hit = [q for q in b.attacks(mv.to_square) if b.color_at(q) == (not me)
           and value[b.piece_type_at(q)] > value[b.piece_type_at(mv.to_square)]]
    if len(hit) >= 2:
        found.add("Fork")
    if len(line) >= 3:  # the reply leaves its guard of the square we take next
        reply, take = line[1], line[2].to_square
        guarded = reply.from_square in b.attackers(not me, take) and b.color_at(take) == (not me)
        b.push(reply)
        if guarded and take != reply.to_square and reply.from_square not in b.attackers(not me, take):
            found.add("Deflection")
        b.pop()
    for x in line[1:]:
        b.push(x)
    king = b.king(not me)
    if b.is_checkmate() and chess.square_rank(king) == (7 if me else 0) and any(
            chess.square_rank(q) == chess.square_rank(king) and b.piece_type_at(q) in (chess.ROOK, chess.QUEEN)
            for q in b.checkers()):
        found.add("Back-Rank")
    return found


def phase_of(b):
    heavy = sum(VAL[p.piece_type] for p in b.piece_map().values() if p.piece_type != chess.PAWN)
    return "Endgame" if heavy <= 13 else "Opening" if b.ply() < 20 else "Middlegame"


def error_kind(before, clock, spent, base, best_forcing, reply_forcing):
    """One label per bad move; the first rule that fits wins."""
    if clock is not None and (clock < max(20, base * 0.1) or (spent < 3 and base >= 180)):
        return "Time trouble / rushed"
    if before >= 200:
        return "Conversion error"
    if best_forcing:
        return "Missed tactic"
    return "Missed threat" if reply_forcing else "Positional / other"


def analyse_game(game, clk, evaluate):
    """(rows [phase, loss, kind or None], puzzles) for the player's moves. evaluate(board) -> [(cp, move)]."""
    color = game[0] == "w"
    b, boards, moves = chess.Board(), [], [chess.Move.from_uci(u) for u in game[3].split()]
    for mv in moves:
        boards.append(b.copy())
        b.push(mv)
    boards.append(b)
    evals = []
    for x in boards:
        over = x.is_game_over()
        evals.append([(-10000 if x.is_checkmate() else 0, None)] if over else evaluate(x))
    rows, puzzles = [], []
    for i, mv in enumerate(moves):
        x = boards[i]
        if x.turn != color:
            continue
        before, best = evals[i][0]
        after = -evals[i + 1][0][0]
        loss = max(0, max(-1000, min(before, 1000)) - max(-1000, min(after, 1000)))
        phase, kind = phase_of(x), None
        if loss >= 150 and mv != best:
            clock = spent = None
            base = clk[0] if clk else 0
            if clk and i + 2 < len(clk) and clk[i + 2] is not None:
                clock = clk[i] if i >= 2 else base
                spent = None if clock is None else clock - clk[i + 2] + clk[1]
            reply = evals[i + 1][0][1]
            forcing = lambda bd, m: bool(m) and (bd.is_capture(m) or bd.gives_check(m))
            kind = error_kind(before, clock, spent if spent is not None else 99, base,
                              forcing(x, best), forcing(boards[i + 1], reply))
            if best and len(evals[i]) > 1 and before - evals[i][1][0] >= 150:  # one clear answer: make a puzzle
                u = best.uci()
                puzzles.append((f"My blunders:{x.fen()}", "My blunders", x.fen(), u, estimate_rating(x.fen(), u),
                                f"{kind} | {phase}", categorize(x.fen(), u)))
        rows.append([phase, loss, kind])
    return rows, puzzles


def game_id(g):
    return hashlib.sha1(f"{g[0]}{g[3]}".encode()).hexdigest()


def theme_stats(db):
    """[(theme, fail share, mean seconds, attempts, puzzle ids: failed, then unseen, then solved)]"""
    last = {pid: (ok, secs) for pid, ok, secs in db.execute("SELECT pid,ok,secs FROM attempt ORDER BY ts")}
    ids, done = {}, {}
    for pid, fen, moves in db.execute("SELECT id,fen,moves FROM p ORDER BY src!='My blunders', RANDOM()").fetchall():
        for t in themes(fen, moves):
            ids.setdefault(t, []).append(pid)
            if pid in last:
                done.setdefault(t, []).append(last[pid])
    out = []
    for t, pids in ids.items():
        tries = done.get(t, [])
        times = [sec for _ok, sec in tries if sec is not None]
        fail = sum(not ok for ok, _s in tries) / len(tries) if tries else -1
        pids.sort(key=lambda i: 1 if i not in last else 0 if not last[i][0] else 2)
        out.append((t, fail, sum(times) / len(times) if times else 0, len(tries), pids))
    return sorted(out, key=lambda x: (x[1], x[2]), reverse=True)


def variation_stats(games, color, book, name_of):
    """{variation: [games, I deviated, losses after leaving theory]} for the loaded repertoire."""
    out = {}
    for g in games:
        if not book or (g[0] == "w") != color:
            continue
        b, name, mine, left = chess.Board(), None, False, False
        for u in g[3].split():
            moves = book.get(key(b))
            if not moves or chess.Move.from_uci(u) not in moves:
                mine, left = bool(moves) and b.turn == color, True
                break
            b.push_uci(u)
            name = name_of(key(b)) or name
        e = out.setdefault(name or "Unnamed", [0, 0, 0])
        e[0] += 1
        e[1] += mine
        e[2] += left and g[1] == 0
    return out


# ---------------------------------------------------------------- coach (rule-based, offline)
# Scores are centipawns for the player who moved; forced mates are +/-(10000 - n).

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
MATE = 9000  # any score beyond this is a forced mate
THRESHOLDS = ((250, "blunder"), (120, "mistake"), (60, "inaccuracy"))


def classify(best_cp, played_cp):
    """(label or None, loss). Scores are clamped so that +15 -> +12 is not called a blunder."""
    clamp = lambda x: max(-1000, min(1000, x))
    loss = max(0, clamp(best_cp) - clamp(played_cp))
    return next((name for limit, name in THRESHOLDS if loss >= limit), None), loss


def _balance(board, color):
    return sum(VALUE[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


def material_swing(board, line, color, max_plies=6):
    """Material change for `color` along `line`, read only at a quiet point (never mid-exchange).

    Returns (swing, plies): a conservative swing and the prefix of the line that shows it."""
    b, start, points = board.copy(stack=False), _balance(board, color), []
    for i, mv in enumerate(line[:max_plies]):
        if mv not in b.legal_moves:
            break
        b.push(mv)
        nxt = line[i + 1] if i + 1 < len(line) else None
        if nxt is None:  # line ends: trust it only if the last move did not start an exchange
            last = b.pop()
            quiet = not b.is_capture(last)
            b.push(last)
        else:
            quiet = nxt in b.legal_moves and not b.is_capture(nxt) and not b.is_check()
        if quiet:
            points.append((_balance(b, color) - start, i + 1))
    if not points or not points[-1][0]:
        return 0, 0
    final = points[-1][0]
    # claim the smaller of "first time it shows" and "where it ends", so nothing is overstated
    swing, used = next(p for p in points if p[0] * final > 0)
    return (swing, used) if abs(swing) <= abs(final) else (final, points[-1][1])


def san_line(board, line, plies=4):
    b, out = board.copy(stack=False), []
    for mv in line[:plies]:
        if mv not in b.legal_moves:
            break
        out.append(b.san(mv))
        b.push(mv)
    return " ".join(out)


def _worth(points):
    return {1: "a pawn", 2: "two points of material", 3: "a minor piece", 5: "a rook", 9: "a queen"}.get(
        points, f"{points} points of material")


def explain(before, played, best_line, reply_line, best_cp, played_cp):
    """(mood, sentence) saying why `played` is worse than the engine's choice, or None if it is fine.

    best_line: engine PV from `before`. reply_line: engine PV from the position after `played`."""
    label, _loss = classify(best_cp, played_cp)
    if not label or not best_line or played == best_line[0]:
        return None
    me = before.turn
    after = before.copy(stack=False)
    after.push(played)
    best_san = before.san(best_line[0])
    why = []
    if played_cp <= -MATE:
        why.append(tr(f"it allows mate in {10000 + played_cp}: {san_line(after, reply_line, 5)}"))
    elif best_cp >= MATE:
        why.append(tr(f"you had mate in {10000 - best_cp}, starting with {best_san}"))
    else:
        swing, plies = material_swing(before, [played, *reply_line], me)
        lost, missed = -swing, material_swing(before, best_line, me)[0]
        if lost > 0 and reply_line:
            why.append(tr(f"it loses {_worth(lost)} after {san_line(after, reply_line, plies - 1)}"))
        elif missed > 0:
            why.append(tr(f"{best_san} would have won {_worth(missed)}"))
        elif reply_line:
            why.append(tr(f"the reply {after.san(reply_line[0])} is strong"))
    line = san_line(before, best_line)
    tail = tr(f"Better was {best_san}") + (f" ({line})." if line != best_san else ".")
    article = "an" if label == "inaccuracy" else "a"
    reason = f": {why[0]}" if why else ""
    return ("bad" if label == "blunder" else "warn"), tr(f"That's {article} {label}") + f"{reason}. {tail}"


# ---------------------------------------------------------------- assessment

def wilson(bad, n, z=1.96):
    """95% interval for the true error rate, given `bad` errors in `n` moves."""
    if not n:
        return 0.0, 1.0
    p, d = bad / n, 1 + z * z / n
    mid = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - half) / d), min(1.0, (mid + half) / d)


def assess(games, error_cp=150):
    """games: [[(phase, loss, kind), ...], ...]. Returns one finding per phase, weakest first.

    Moves inside one game are not independent, so confidence needs enough games as well as moves."""
    out = []
    for phase in ("Opening", "Middlegame", "Endgame"):
        per_game = [[r for r in g if r[0] == phase] for g in games]
        rows = [r for g in per_game for r in g]
        n, ng = len(rows), sum(bool(g) for g in per_game)
        bad = sum(r[1] >= error_cp for r in rows)
        low, high = wilson(bad, n)
        conf = "not enough data" if n < 40 or ng < 5 else "medium" if n < 200 or ng < 20 else "high"
        kinds = [r[2] for r in rows if r[2]]
        out.append({"phase": phase, "moves": n, "games": ng, "errors": bad, "low": low, "high": high,
                    "confidence": conf, "kind": max(sorted(set(kinds)), key=kinds.count) if kinds else None})
    return sorted(out, key=lambda f: (f["confidence"] == "not enough data", -f["low"]))


ADVICE = {
    "Time trouble / rushed": "Play slower controls and keep a time reserve.",
    "Conversion error": "When ahead, trade pieces and check the opponent's counterplay first.",
    "Missed tactic": "Before each move, look at every check and capture. Solve themed puzzles.",
    "Missed threat": "Ask what the opponent's last move attacks before choosing yours.",
    "Positional / other": "Review these positions in Analysis Studio and compare plans.",
}


def recommendation(findings):
    """Short, honest summary of what to work on."""
    f = findings[0]
    if f["confidence"] == "not enough data":
        return ("Not enough analysed games for a reliable assessment yet (each phase needs at least 40 moves "
                "from 5 games). Analyse more games."), None
    others = [x for x in findings[1:] if x["confidence"] != "not enough data"]
    clear = others and f["low"] > max(x["high"] for x in others)
    lead = tr(f"Your clearest weak area is the {f['phase'].lower()}" if clear else
              f"Start with the {f['phase'].lower()} (the difference between phases is not yet certain)")
    text = tr(f"{lead}: {f['errors']} serious errors in {f['moves']} moves from {f['games']} games, "
              f"true rate likely {100 * f['low']:.0f}-{100 * f['high']:.0f}%. Confidence: {f['confidence']}.")
    if f["kind"]:
        text += " " + tr(f"Most common: {f['kind'].lower()}.") + " " + tr(ADVICE.get(f["kind"], ""))
    return text, f["phase"]


def motifs(board, move):
    """Simple, verifiable tactical features of `move`."""
    if move not in board.legal_moves:
        return []
    me, found = board.turn, []
    victim = board.piece_type_at(move.to_square)
    if victim and victim != chess.PAWN and not board.is_attacked_by(not me, move.to_square):
        found.append("takes an undefended piece")
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return found + ["checkmate"]
    piece = after.piece_type_at(move.to_square)
    worth = lambda t: 100 if t == chess.KING else VALUE[t]
    targets = [q for q in after.attacks(move.to_square)
               if after.color_at(q) == (not me) and worth(after.piece_type_at(q)) > VALUE[piece]]
    safe = not after.is_attacked_by(not me, move.to_square) or after.is_attacked_by(me, move.to_square)
    if len(targets) >= 2 and safe:
        found.append("fork")

    def pins(b):
        return {q for q in chess.SquareSet(b.occupied_co[not me]) if b.is_pinned(not me, q)}

    if pins(after) - pins(board):
        found.append("pin")
    return found


def positional_notes(before, played):
    """Structural side effects of a move. Observations, not proof that they caused the loss."""
    me = before.turn
    after = before.copy(stack=False)
    after.push(played)

    def files(b):
        return [chess.square_file(q) for q in b.pieces(chess.PAWN, me)]

    def doubled(b):
        f = files(b)
        return len(f) - len(set(f))

    def isolated(b):
        f = files(b)
        return sum(x - 1 not in f and x + 1 not in f for x in f)

    def shield(b):
        king = b.king(me)
        return sum(chess.square_distance(king, q) == 1 for q in b.pieces(chess.PAWN, me))

    notes = []
    if doubled(after) > doubled(before):
        notes.append("it doubles your pawns")
    if isolated(after) > isolated(before):
        notes.append("it leaves an isolated pawn")
    if phase_of(before) != "Endgame":
        if before.piece_type_at(played.from_square) == chess.PAWN and shield(after) < shield(before):
            notes.append("it loosens the pawn cover around your king")
        if before.has_castling_rights(me) and not after.has_castling_rights(me) and not before.is_castling(played):
            notes.append("it gives up the right to castle")
    if before.ply() < 16 and before.piece_type_at(played.from_square) == chess.QUEEN:
        notes.append("the queen comes out early and can lose time")
    return notes


def endgame_tip(board):
    kinds = {p.piece_type for p in board.piece_map().values()} - {chess.KING}
    if kinds <= {chess.PAWN}:
        return "Pawn endgame: activate the king first and count the pawn races."
    if kinds <= {chess.PAWN, chess.ROOK}:
        return "Rook endgame: keep the rook active and put it behind passed pawns."
    if chess.QUEEN in kinds:
        return "Queen endgame: check your king's safety before pushing pawns."
    return "Minor-piece endgame: centralise the king and watch which squares the pawns sit on."


def explain_detail(before, played, best_line, reply_line, best_cp, played_cp):
    """`explain`, plus the tactic in the better move, structural side effects and an endgame tip."""
    verdict = explain(before, played, best_line, reply_line, best_cp, played_cp)
    if not verdict:
        return None
    mood, text = verdict
    tactics, notes = motifs(before, best_line[0]), positional_notes(before, played)
    if tactics:
        text += f" {before.san(best_line[0])}: {', '.join(map(tr, tactics))}."
    if notes:
        text += " " + tr(f"Also note: {'; '.join(map(tr, notes))}.")
    if phase_of(before) == "Endgame":
        text += " " + tr(endgame_tip(before))
    return mood, text


def show_insights(m):
    from PySide6.QtWidgets import QScrollArea
    games = m.pl_games("me")
    d, lay = _page("Insights", "Insights", "Your weak spots, and what to train next.")
    go, status, area = QPushButton("Analyse 10 more games"), QLabel(), QScrollArea()
    go.setObjectName("primary")
    area.setWidgetResizable(True)
    for w in (go, status, area):
        lay.addWidget(w)
    status.setWordWrap(True)
    alive = [True]
    d.finished.connect(lambda _r: alive.__setitem__(0, False))

    def drill(where, args=()):
        with puzzle_db() as db:
            ids = [r[0] for r in db.execute(f"SELECT id FROM p WHERE {where} ORDER BY box, due LIMIT 10", args)]
        puzzle_window(m, ids)

    def train(name):
        entries = [e for e in m.lib if f"{e['eco']} {e['name']}" == name]
        if entries:
            d.accept()
            m.train_entries(entries, True)
            m.show_work("Train")

    def fill():
        page = QWidget()
        v = QVBoxLayout(page)

        def head(text):
            label = QLabel(text)
            label.setWordWrap(True)
            v.addWidget(label)

        def card(text, button=None, fn=None):
            box = QFrame(objectName="kpi")
            row = QHBoxLayout(box)
            label = QLabel(text)
            label.setWordWrap(True)
            row.addWidget(label, 1)
            if button:
                btn = QPushButton(button)
                btn.clicked.connect(lambda _=False: fn())
                row.addWidget(btn)
            v.addWidget(box)

        with puzzle_db() as db:
            stored = dict(db.execute("SELECT gid,data FROM game"))
            stats = theme_stats(db)
            reps = db.execute("SELECT name,COUNT(*),SUM(1-ok) FROM replog GROUP BY name HAVING SUM(1-ok)>0 "
                              "ORDER BY SUM(1-ok) DESC LIMIT 5").fetchall()
            mine = dict(db.execute("SELECT note,COUNT(*) FROM p WHERE src='My blunders' GROUP BY note"))
        rows = [r for g in games if game_id(g) in stored for r in json.loads(stored[game_id(g)])]
        status.setText(f"{sum(game_id(g) in stored for g in games)} of {len(games)} downloaded games analysed.")

        def count(word):
            return sum(n for note, n in mine.items() if word in (note or ""))

        per_game = [json.loads(stored[game_id(g)]) for g in games if game_id(g) in stored]
        advice, focus = recommendation(assess(per_game))
        head("<h3>What to train next</h3>")
        card(advice, f"Drill {focus.lower()}" if focus and count(focus) else None,
             lambda ph=focus: drill("src='My blunders' AND note LIKE ?", (f"%| {ph}",)))

        head("<h3>Accuracy by phase</h3>")
        total, ok = int(m.cfg.value("acc_total", 0)), int(m.cfg.value("acc_ok", 0))
        card(f"<b>Opening reps</b>: " + (f"{100 * ok / total:.0f}% of {total} answers" if total else "no data"))
        for ph in ("Opening", "Middlegame", "Endgame"):
            sel = [r for r in rows if r[0] == ph]
            text = (f"{100 * sum(r[1] < 100 for r in sel) / len(sel):.0f}% sound moves "
                    f"(lost under 1 pawn), {len(sel)} moves" if sel else "no data")
            card(f"<b>{ph} in games</b>: {text}", f"Drill {ph.lower()}" if count(ph) else None,
                 lambda ph=ph: drill("src='My blunders' AND note LIKE ?", (f"%| {ph}",)))

        head("<h3>Repertoire weak spots</h3>")
        color = m.side.currentText() == "White"
        var = variation_stats(games, color, m.book, m.name_of)
        bad = sorted((x for x in var.items() if x[1][1] + x[1][2]), key=lambda x: -(x[1][1] + x[1][2]))[:5]
        for name, (n, dev, lost) in bad:
            card(f"<b>{html.escape(name)}</b>: {n} games, you deviated {dev}x, lost {lost}x after leaving theory",
                 "Train line", lambda name=name: train(name))
        for name, n, miss in reps:
            card(f"<b>{html.escape(name)}</b>: {miss} misses in {n} rep answers", "Train line",
                 lambda name=name: train(name))
        if not bad and not reps:
            card("No data yet: load a repertoire for the side you play, then train or download games.")

        head("<h3>Tactical themes</h3>Highest failure rate first, then slowest. First attempts only.")
        for t, fail, secs, n, ids in stats:
            text = f"{100 * fail:.0f}% failed, {secs:.0f}s average, {n} tried" if n else "not tried yet"
            card(f"<b>{t}</b>: {text} ({len(ids)} puzzles)", f"Train {min(10, len(ids))} {t}",
                 lambda ids=ids: puzzle_window(m, ids[:10]))
        if not stats:
            card("No themed puzzles yet: create some on the Puzzles page.")

        head("<h3>Error profile</h3>Moves in analysed games that lost 1.5 pawns or more.")
        errors = [r[2] for r in rows if r[2]]
        for kind in sorted(set(errors), key=lambda k: -errors.count(k)):
            card(f"<b>{kind}</b>: {errors.count(kind)} ({100 * errors.count(kind) / len(errors):.0f}%)",
                 f"Drill {min(10, count(kind))}" if count(kind) else None,
                 lambda kind=kind: drill("src='My blunders' AND note LIKE ?", (f"{kind} |%",)))
        if not errors:
            card("No analysed errors yet.")
        if games:
            head(insights_html(games, m.xp_speeds(), m.name_of))
        v.addStretch(1)
        area.setWidget(page)

    def run():
        if not m.engine:
            return status.setText("No engine available.")
        with puzzle_db() as db:
            stored = {r[0] for r in db.execute("SELECT gid FROM game")}
        todo = [g for g in games if game_id(g) not in stored and g[2] in m.xp_speeds()][:10]
        if not todo:
            return status.setText("No new games. Download games under Profile & Progress.")
        go.setEnabled(False)
        status.setText(f"Analysing {len(todo)} games; this takes a few minutes...")
        clocks = read_json(HERE / "players" / "clocks.json", {})

        def evaluate(b):
            with m.engine_lock:
                m.set_skill(21)
                infos = m.engine.analyse(b, chess.engine.Limit(time=0.1), multipv=2)
            return [(i["score"].pov(b.turn).score(mate_score=10000), (i.get("pv") or [None])[0]) for i in infos]

        def job(_w):
            for g in todo:
                if not alive[0]:
                    break
                rows, puzzles = analyse_game(g, clocks.get(g[3]), evaluate)
                with puzzle_db() as db:
                    db.execute("INSERT OR REPLACE INTO game VALUES(?,?)", (game_id(g), json.dumps(rows)))
                    db.executemany("INSERT OR IGNORE INTO p(id,src,fen,moves,rating,note,cat) "
                                   "VALUES(?,?,?,?,?,?,?)", puzzles)
            return True

        def done(res):
            if alive[0]:
                go.setEnabled(True)
                fill()
                if not res:
                    status.setText("Analysis failed; see the error log.")
        _start(m, job, done)
    go.clicked.connect(lambda _=False: run())
    fill()
    d.stale = go.isEnabled  # refreshed on every visit unless an analysis is running
    m.present_page(d)


def refresh_recent(names, token, keep, n=20, log=lambda _t: None):
    """Downloads the newest `n` games of each account and merges them into the stored ones.
    Returns a list of error messages (empty when every account worked)."""
    errors = []
    for plat, name in names:
        try:
            new = (fetch_lichess_games(name, n, token, log) if plat == "lichess"
                   else fetch_chesscom_games(name, n, log))
        except ExplorerError as ex:
            errors.append(f"{name}: " + ("account not found" if ex.code == 404 else str(ex)))
            continue
        old = (load_player(plat, name) or {}).get("games", [])
        seen = {g[3] for g in new}
        save_player(plat, name, (new + [g for g in old if g[3] not in seen])[:max(keep, len(old))])
    return errors


def scout_report(games, speeds, name_of, clocks):
    """HTML scouting report of one player over both colours."""
    gs = [g for g in games if g[2] in speeds]
    if not gs:
        return "<p>No downloaded games for the chosen time controls.</p>"
    pct = lambda rows: f"{100 * sum(r['sc'] for r in rows) / len(rows):.0f}%" if rows else "-"  # noqa: E731
    share = lambda part, whole: f"{100 * len(part) / len(whole):.0f}%" if whole else "-"  # noqa: E731
    info = []
    for c, sc, sp, mv in gs:
        clk, low = clocks.get(mv), None
        if clk and clk[0]:
            mine = [t for t in clk[2 + (c == "b")::2] if t is not None]
            if mine:
                low = min(mine) < max(10, clk[0] * 0.1)
        info.append({"c": c, "sc": sc, "sp": sp, "low": low, **game_facts(mv, c, name_of)})

    def table(title, groups):
        rows = [(label, r) for label, r in groups if r]
        if rows:
            out.append(f"<h4>{title}</h4><table cellpadding=4><tr><th align=left></th><th>Games</th>"
                       "<th>Their score</th></tr>" + "".join(
                           f"<tr><td>{html.escape(a)}</td><td align=center>{len(r)}</td>"
                           f"<td align=center>{pct(r)}</td></tr>" for a, r in rows) + "</table>")

    def pick(**want):
        return [r for r in info if all(r[k] == v for k, v in want.items())]

    def common(rows, keyf, n=5):
        groups = {}
        for r in rows:
            k = keyf(r)
            if k:
                groups.setdefault(k, []).append(r)
        return sorted(groups.items(), key=lambda x: -len(x[1]))[:n]

    out = [f"<h3>Overview: {len(info)} games, score {pct(info)}</h3>"]
    table("Results", [("As White", pick(c="w")), ("As Black", pick(c="b")),
                      ("Latest 20 games", info[:20])]
          + [(sp.title(), pick(sp=sp)) for sp in speeds])
    table("First move as White", common(pick(c="w"), lambda r: r["first"][0]))
    for mv1 in ("e4", "d4"):
        table(f"Reply to 1.{mv1} as Black",
              common([r for r in pick(c="b") if r["first"][0] == mv1], lambda r: r["first"][1:] and r["first"][1]))
    for tag, side in (("w", "White"), ("b", "Black")):
        table(f"Openings as {side}", common(pick(c=tag), lambda r: r["open"], 8))
    table("Game length", [("Up to 25 moves", [r for r in info if r["len"] <= 25]),
                          ("26 to 45 moves", [r for r in info if 25 < r["len"] <= 45]),
                          ("Over 45 moves", [r for r in info if r["len"] > 45])])
    table("Style", [("Castles short", pick(castle="short")), ("Castles long", pick(castle="long")),
                    ("Does not castle", pick(castle="none")), ("Queens come off early", pick(noq=True)),
                    ("Queens stay on", pick(noq=False))])
    timed = [r for r in info if r["low"] is not None]
    table("Clock", [("Ran low on time", pick(low=True)), ("Kept enough time", pick(low=False))])
    if timed:
        out.append(f"<p>Ran low on time in {share(pick(low=True), timed)} of games with clock data.</p>")

    # game plan: only differences backed by at least 8 games
    plan = []
    for tag, you in (("w", "Black"), ("b", "White")):
        weak = [(k, r) for k, r in common(pick(c=tag), lambda r: r["open"], 99) if len(r) >= 8 and k != "Unnamed"]
        if weak:
            k, r = min(weak, key=lambda x: sum(g["sc"] for g in x[1]) / len(x[1]))
            plan.append(f"When you play {you}, aim for the <b>{html.escape(k)}</b>: "
                        f"they score {pct(r)} in {len(r)} games.")
    mean = lambda rows: sum(r["sc"] for r in rows) / len(rows)  # noqa: E731
    for a, b_, text in (([r for r in info if r["len"] > 45], [r for r in info if r["len"] <= 45],
                         "They do worse in long games: avoid early risks and play on."),
                        (pick(noq=True), pick(noq=False), "They do worse without queens: trade queens."),
                        (pick(noq=False), pick(noq=True), "They do worse with queens on: keep the queens."),
                        (pick(low=True), pick(low=False), "They suffer when short of time: keep the position complex.")):
        if len(a) >= 8 and len(b_) >= 8 and mean(b_) - mean(a) >= 0.1:
            plan.append(f"{text} ({pct(a)} against {pct(b_)})")
    out.append("<h3>Game plan</h3>" + ("<ul>" + "".join(f"<li>{x}</li>" for x in plan) + "</ul>" if plan else
                                       "<p>No clear weakness in this sample yet.</p>"))
    out.append("<p><i>Score = wins plus half the draws. These are tendencies, not proof.</i></p>")
    return "".join(out)


def review_moves(start, moves, color, book, analyse, alive=lambda: True):
    """Rows (label, text) for `color`'s moves. analyse(board) -> (cp from the mover's view, best move)."""
    b, rows, left = start.copy(), [], False
    for mv in moves:
        if not alive():
            break
        san = f"{b.fullmove_number}{'.' if b.turn else '...'} {b.san(mv)}"
        k = key(b)
        if not left and k in book and mv not in book[k]:
            left = True
            who = "You" if b.turn == color else "Opponent"
            rows.append(("Deviation", f"{san}: {who} left the repertoire. Book: "
                         + ", ".join(b.san(x) for x in book[k])))
        if b.turn == color:
            before, best = analyse(b)
            best_san = b.san(best) if best else "-"
            b.push(mv)
            if b.is_checkmate():
                after = 10000
            elif b.is_game_over():
                after = 0
            else:
                after = -analyse(b)[0]
            loss = max(0, max(-1000, min(before, 1000)) - max(-1000, min(after, 1000)))
            if loss >= 50 and mv != best:
                label = "Blunder" if loss >= 250 else "Mistake" if loss >= 100 else "Inaccuracy"
                rows.append((label, f"{san}: lost {loss / 100:.2f}; better was {best_san}"))
        else:
            b.push(mv)
    return rows


def game_review(m):
    d, lay = _page("Game Review", "Game Review", "Find where a game left your repertoire and where it went wrong.")
    games, names = [], tuple(m.pl_names("me"))
    pick, pgn, view, go = QComboBox(), QPlainTextEdit(), QTextBrowser(), QPushButton("Review")
    go.setObjectName("primary")
    status, fetch, accounts = QLabel(), QPushButton("Get latest games"), QPushButton("Accounts...")
    status.setWordWrap(True)
    bar = QHBoxLayout()
    bar.addWidget(status, 1)
    bar.addWidget(fetch)
    bar.addWidget(accounts)
    accounts.clicked.connect(lambda _=False: m.open_players_dialog())

    def fill():
        meta = read_json(HERE / "players" / "meta.json", {})
        games[:] = sorted(m.pl_games("me"), key=lambda g: meta.get(g[3], ["", "", ""])[2], reverse=True)[:100]
        pick.clear()
        pick.addItem("Pasted PGN (side chosen in the main window)", None)
        for i, (c, sc, sp, mv) in enumerate(games):
            result = "Win" if sc == 1 else "Draw" if sc == 0.5 else "Loss"
            if mv in meta:
                white, black, when = meta[mv]
                text = f"{when[:10]}  vs {black if c == 'w' else white}"
            else:
                text = chess.Board().variation_san([chess.Move.from_uci(u) for u in mv.split()[:8]])
            pick.addItem(f"{text}  |  {'White' if c == 'w' else 'Black'}, {sp}, {result}", i)
        if games:
            pick.setCurrentIndex(1)  # the newest game is ready to review

    pgn.setPlaceholderText("Or paste the PGN of one game here (older downloads stop at move 20).")
    pgn.setMaximumHeight(120)
    lay.addLayout(bar)
    for w in (pick, pgn, go, view):
        lay.addWidget(w)
    d.stale = lambda: go.isEnabled() and tuple(m.pl_names("me")) != names
    alive = [True]
    d.finished.connect(lambda _r: alive.__setitem__(0, False))

    def refresh():
        if not names:
            return status.setText("No account yet. Press Accounts and enter your username.")
        label = ", ".join(n for _p, n in names)
        if not m.online_btn.isChecked():
            return status.setText(f"Connected to {label}. Offline: showing stored games.")
        token, keep = m.xp_token.text().strip(), int(m.cfg.value("pl_max", 300))
        fetch.setEnabled(False)
        status.setText(f"Getting the latest games of {label}...")

        def done(errors):
            if not alive[0]:
                return
            fetch.setEnabled(True)
            m.pl, m._pl_idx = {}, {}
            fill()
            status.setText("Download failed; see the error log." if errors is None else
                           "; ".join(errors) if errors else f"Connected to {label}. Games are up to date.")
        _start(m, lambda _w: refresh_recent(names, token, keep), done)
    fetch.clicked.connect(lambda _=False: refresh())
    fill()

    def run():
        i = pick.currentData()
        if i is None:
            g = chess.pgn.read_game(io.StringIO(pgn.toPlainText()))
            if not g or not list(g.mainline_moves()):
                return view.setHtml("<p>No moves found in the PGN.</p>")
            start, moves = g.board(), list(g.mainline_moves())
            color = m.side.currentText() == "White"
        else:
            start, moves = chess.Board(), [chess.Move.from_uci(u) for u in games[i][3].split()]
            color = games[i][0] == "w"
        if not m.engine:
            return view.setHtml("<p>No engine available.</p>")
        go.setEnabled(False)
        view.setHtml("<p>Analysing, please wait...</p>")
        # the loaded repertoire only applies to games played with its colour
        book = dict(m.book) if color == (m.side.currentText() == "White") else {}

        def analyse(board):
            with m.engine_lock:
                inf = m.engine.analyse(board, chess.engine.Limit(time=0.2))
            return inf["score"].pov(board.turn).score(mate_score=10000), (inf.get("pv") or [None])[0]

        def done(rows):
            if not alive[0]:
                return
            go.setEnabled(True)
            if rows is None:
                return view.setHtml("<p>The analysis failed; see the error log.</p>")
            view.setHtml(f"<h3>{len(rows)} findings</h3>" + "".join(
                f"<p><b>{a}</b> &middot; {html.escape(t)}</p>" for a, t in rows)
                + ("" if book else "<p><i>No repertoire for this colour is loaded: deviations skipped.</i></p>"))
        _start(m, lambda _w: review_moves(start, moves, color, book, analyse, lambda: alive[0]), done)
    go.clicked.connect(lambda _=False: run())
    m.present_page(d)
    refresh()


def puzzle_db():
    import sqlite3
    db = sqlite3.connect(HERE / "puzzles.db", timeout=20)
    db.execute("CREATE TABLE IF NOT EXISTS p(id TEXT PRIMARY KEY, src TEXT, fen TEXT, moves TEXT, rating INT, "
               "note TEXT, box INT DEFAULT -1, due REAL DEFAULT 0)")
    if "cat" not in [r[1] for r in db.execute("PRAGMA table_info(p)")]:
        db.execute("ALTER TABLE p ADD COLUMN cat TEXT")
    if "fx" not in [r[1] for r in db.execute("PRAGMA table_info(p)")]:
        db.execute("ALTER TABLE p ADD COLUMN fx INT")  # 1 = fork follow-up already checked
    db.execute("CREATE TABLE IF NOT EXISTS player(id INTEGER PRIMARY KEY CHECK(id=1), rating REAL, n INT)")
    db.execute("INSERT OR IGNORE INTO player VALUES(1, ?, 0)", (START_RATING,))
    db.execute("CREATE TABLE IF NOT EXISTS attempt(ts REAL, pid TEXT, cat TEXT, ok INT)")
    if "secs" not in [r[1] for r in db.execute("PRAGMA table_info(attempt)")]:
        db.execute("ALTER TABLE attempt ADD COLUMN secs REAL")
    db.execute("CREATE TABLE IF NOT EXISTS game(gid TEXT PRIMARY KEY, data TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS replog(name TEXT, ok INT)")
    db.execute("CREATE TABLE IF NOT EXISTS daily(day TEXT PRIMARY KEY, pid TEXT, "
               "solved INT DEFAULT 0, missed INT DEFAULT 0)")
    if db.execute("PRAGMA user_version").fetchone()[0] < 1:  # re-rate untouched puzzles once
        for pid, fen, moves in db.execute("SELECT id,fen,moves FROM p WHERE box<0 AND src!='Lichess'").fetchall():
            db.execute("UPDATE p SET rating=? WHERE id=?", (estimate_rating(fen, moves), pid))
        db.execute("PRAGMA user_version=1")
        db.commit()
    return db


START_RATING = 1200
WEAK_SHARE = 0.5  # share of new puzzles taken from the weakest category
WEAK_WINDOW, WEAK_MIN = 30, 5  # recent first attempts looked at / needed per category


def estimate_rating(fen, moves):
    """Rough difficulty of a puzzle from its solution. A heuristic, not a measured rating."""
    b, line = chess.Board(fen), [chess.Move.from_uci(u) for u in moves.split()]
    value = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    score = 900 + 250 * (len(line) // 2)  # each extra solver move is harder
    for i in range(0, len(line), 2):  # solver moves only
        mv = line[i]
        capture, check = b.is_capture(mv), b.gives_check(mv)
        piece = value[b.piece_type_at(mv.from_square)]
        target = value[chess.PAWN] if b.is_en_passant(mv) else value.get(b.piece_type_at(mv.to_square), 0)
        attacked = b.is_attacked_by(not b.turn, mv.to_square)
        weight = 1 if i == 0 else 0.5  # the first move matters most
        if not capture and not check:
            score += 300 * weight  # quiet moves are easy to overlook
        if attacked and piece > target:
            score += 200 * weight  # looks like a sacrifice
        if capture and not attacked:
            score -= 200 * weight  # simply takes a loose piece
        if mv.promotion and mv.promotion != chess.QUEEN:
            score += 250
        if i == 0:
            score += 4 * (b.legal_moves.count() - 30)  # more candidates to search
        if check:
            score -= 80 * weight  # checks are the first thing people look at
        b.push(mv)
        if i + 1 < len(line):
            if b.legal_moves.count() == 1:
                score -= 150  # the opponent has no choice, so the line is easy to calculate
            b.push(line[i + 1])
    if len(line) == 1 and b.is_checkmate():
        score = min(score, 900)  # mate in one
    return int(max(500, min(score, 2500)))


def record_attempt(db, pid, cat, ok, secs=None):
    """Elo update for the first attempt at a puzzle. Returns (new player rating, change)."""
    player, n = db.execute("SELECT rating,n FROM player WHERE id=1").fetchone()
    puzzle = db.execute("SELECT rating FROM p WHERE id=?", (pid,)).fetchone()[0] or START_RATING
    surprise = int(ok) - 1 / (1 + 10 ** ((puzzle - player) / 400))
    new = player + (40 if n < 30 else 20) * surprise
    db.execute("UPDATE player SET rating=?, n=? WHERE id=1", (new, n + 1))
    db.execute("UPDATE p SET rating=? WHERE id=?", (round(puzzle - 10 * surprise), pid))  # puzzle moves slowly
    db.execute("INSERT INTO attempt VALUES(?,?,?,?,?)", (time.time(), pid, cat, int(ok), secs))
    return new, new - player


def weakest_category(db):
    """(category, success %) with the lowest recent success, or None while there is too little data."""
    rates = []
    for cat in CATEGORIES:
        oks = [r[0] for r in db.execute("SELECT ok FROM attempt WHERE cat=? ORDER BY ts DESC LIMIT ?",
                                        (cat, WEAK_WINDOW))]
        if len(oks) >= WEAK_MIN:
            rates.append(((sum(oks) + 1) / (len(oks) + 2), cat, round(100 * sum(oks) / len(oks))))
    if len(rates) < 2 or min(rates)[0] == max(rates)[0]:
        return None
    _rate, cat, pct = min(rates)
    return cat, pct


def pick_puzzle(db, where, args, adaptive):
    """A due review first; otherwise a new puzzle near the player's rating. With `adaptive`,
    WEAK_SHARE of the new puzzles come from the weakest category."""
    cols = "SELECT id,src,fen,moves,rating,note,box,cat FROM p WHERE " + where
    row = db.execute(cols + " AND box>=0 AND due<=? ORDER BY due LIMIT 1", (*args, time.time())).fetchone()
    if row:
        return row
    target = db.execute("SELECT rating FROM player WHERE id=1").fetchone()[0]
    weak = weakest_category(db) if adaptive else None
    cats = [weak[0], None] if weak and random.random() < WEAK_SHARE else [None]
    # first a window at or slightly above the player, only then anything close
    for low, high in ((target - 50, target + 300), (0, 9999)):
        for cat in cats:
            sql, extra = cols + " AND box<0 AND rating BETWEEN ? AND ?", [low, high]
            if cat:
                sql, extra = sql + " AND cat=?", extra + [cat]
            row = db.execute(sql + " ORDER BY ABS(rating-?) + ABS(RANDOM() % 250) LIMIT 1",
                             (*args, *extra, target + 100)).fetchone()
            if row:
                return row
    return None


def daily_puzzle(db, day):
    """The puzzle of `day` (YYYY-MM-DD): chosen once, then the same all day. None if there are no puzzles."""
    old = db.execute("SELECT pid FROM daily WHERE day=?", (day,)).fetchone()
    cols = "SELECT id,src,fen,moves,rating,note,box,cat FROM p "
    if old:
        row = db.execute(cols + "WHERE id=?", old).fetchone()
        if row:
            return row
    target = db.execute("SELECT rating FROM player WHERE id=1").fetchone()[0]
    for where, args in (("WHERE box<0 AND rating BETWEEN ? AND ?", (target, target + 350)),
                        ("WHERE box<0", ()), ("", ())):
        ids = [r[0] for r in db.execute(f"SELECT id FROM p {where} ORDER BY id", args)]
        if ids:
            pid = ids[int(hashlib.sha1(day.encode()).hexdigest(), 16) % len(ids)]
            db.execute("INSERT OR REPLACE INTO daily(day,pid) VALUES(?,?)", (day, pid))
            return db.execute(cols + "WHERE id=?", (pid,)).fetchone()
    return None


def daily_streak(db, today):
    """Days in a row solved without a mistake. An unfinished today does not break it yet."""
    import datetime
    solved = {r[0] for r in db.execute("SELECT day FROM daily WHERE solved=1")}
    d, one, n = datetime.date.fromisoformat(today), datetime.timedelta(days=1), 0
    if today not in solved:
        d -= one
    while d.isoformat() in solved:
        d, n = d - one, n + 1
    return n


def lichess_row(data):
    """A database row from the JSON of the Lichess puzzle API."""
    puz = data["puzzle"]
    board = chess.Board()
    for san in data["game"]["pgn"].split()[:puz["initialPly"] + 1]:
        board.push_san(san)
    line, probe = " ".join(puz["solution"]), board.copy()
    for u in puz["solution"]:
        probe.push_uci(u)  # raises if the position and the solution do not match
    fen = board.fen()
    return (f"Lichess:{puz['id']}", "Lichess", fen, line, int(puz["rating"]),
            "From Lichess", categorize(fen, line))


def fetch_lichess(rating, tries=5):
    """Downloads one puzzle near `rating`, stores it and returns its id. Prefers one not attempted yet."""
    import urllib.request
    # without a login, Lichess picks the difficulty relative to 1500
    level = ("easiest" if rating < 900 else "easier" if rating < 1350 else
             "normal" if rating < 1650 else "harder" if rating < 1950 else "hardest")
    req = urllib.request.Request(f"https://lichess.org/api/puzzle/next?difficulty={level}",
                                 headers={"Accept": "application/json", "User-Agent": "LankeshwaraHandbook"})
    for _ in range(tries):
        with urllib.request.urlopen(req, timeout=10) as r:
            row = lichess_row(json.load(r))
        with puzzle_db() as db:
            db.execute("INSERT OR IGNORE INTO p(id,src,fen,moves,rating,note,cat,fx) VALUES(?,?,?,?,?,?,?,1)", row)
            if db.execute("SELECT box FROM p WHERE id=?", (row[0],)).fetchone()[0] < 0:
                break
    return row[0]


def import_lichess(path, low, high, limit=3000, alive=lambda: True):
    """Adds puzzles from the Lichess puzzle database (.csv or .csv.zst). Returns how many were new."""
    import csv
    if str(path).endswith(".zst"):
        import zstandard  # pip install zstandard
        f = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(open(path, "rb"), closefd=True),
                             encoding="utf-8")
    else:
        f = open(path, encoding="utf-8")
    n = 0
    with f, puzzle_db() as db:
        for r in csv.DictReader(f):
            if n >= limit or not alive():
                break
            rating = int(r["Rating"])
            if not low <= rating <= high or int(r["Popularity"]) < 80 or int(r["NbPlays"]) < 500:
                continue
            board, moves = chess.Board(r["FEN"]), r["Moves"].split()
            board.push_uci(moves[0])  # the file starts one move before the puzzle
            fen, line = board.fen(), " ".join(moves[1:])
            n += db.execute("INSERT OR IGNORE INTO p(id,src,fen,moves,rating,note,cat,fx) VALUES(?,?,?,?,?,?,?,1)",
                            (f"Lichess:{r['PuzzleId']}", "Lichess", fen, line, rating,
                             "From the Lichess puzzle database", categorize(fen, line))).rowcount
    return n


CATEGORIES = ("Checkmate", "Win material", "Exchange", "Fork", "Promotion", "Advantage")


def categorize(fen, moves):
    """One category for a solution, judged by what happens on the board."""
    b = chess.Board(fen)
    me, value = b.turn, {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}

    def balance():
        return sum(value[pc.piece_type] * (1 if pc.color == me else -1) for pc in b.piece_map().values())
    before, traded, fork, promo = balance(), set(), False, False
    for i, u in enumerate(moves.split()):
        mv = chess.Move.from_uci(u)
        if b.is_capture(mv):
            traded.add(b.turn)
        promo |= bool(mv.promotion) and b.turn == me
        b.push(mv)
        if i == 0:
            targets = [b.piece_at(sq) for sq in b.attacks(mv.to_square)]
            mine = value[b.piece_type_at(mv.to_square)]
            fork = sum(1 for t in targets if t and t.color != me
                       and (t.piece_type == chess.KING or value[t.piece_type] > mine)) >= 2
    if b.is_checkmate():
        return "Checkmate"
    if promo:
        return "Promotion"
    if fork:
        return "Fork"
    if len(traded) == 2:
        return "Exchange"
    return "Win material" if balance() - before >= 2 else "Advantage"


# Puzzle rules modelled on the published Lichess generator (github.com/ornicar/lichess-puzzler):
# a real swing in winning chances, and exactly one good solver move at every step.
def win_chances(cp):
    """-1..1 for the side the score belongs to; |cp| >= 9000 means a forced mate."""
    if abs(cp) >= 9000:
        return 1 if cp > 0 else -1
    return 2 / (1 + math.exp(-0.00368208 * cp)) - 1


def material_diff(board, side):
    value = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    return sum(value[p.piece_type] * (1 if p.color == side else -1) for p in board.piece_map().values())


def only_move(board, top):
    """Is the engine's best move the single good one?"""
    if len(top) < 2:
        return True
    best, second = top[0][0], top[1][0]
    if best >= 9999:  # mate in one: other mates in one are accepted when solving
        return all(win_chances(cp) <= 0.6 for cp, _m in top[1:] if cp < 9999)
    return win_chances(best) > win_chances(second) + 0.7


def fork_targets(b, sq):
    """Squares of the pieces forked by the piece that has just moved to `sq` (empty = no fork)."""
    forker, found = b.piece_at(sq), []
    if not forker:
        return set()
    for s in b.attacks(sq):
        p = b.piece_at(s)
        if (p and p.color != forker.color and p.piece_type != chess.PAWN
                and (p.piece_type == chess.KING or VALUE[p.piece_type] > VALUE[forker.piece_type]
                     or not b.is_attacked_by(p.color, s))):
            found.append(s)
    return set(found) if len(found) >= 2 else set()


def follow(targets, mv):
    """The forked squares after the forked side plays `mv`."""
    return {mv.to_square if s == mv.from_square else s for s in targets}


def fork_state(board, line):
    """(position after `line`, forked squares, whether one of them has been captured)."""
    b, me = board.copy(), board.turn
    b.push(line[0])
    targets = fork_targets(b, line[0].to_square)
    for mv in line[1:]:
        if b.turn == me and b.is_capture(mv) and mv.to_square in targets:
            b.push(mv)
            return b, targets, True
        if b.turn != me:
            targets = follow(targets, mv)
        b.push(mv)
    return b, targets, False


def unfinished_fork(board, line):
    if not line:
        return False
    b, targets, taken = fork_state(board, line)
    return bool(targets) and not taken and not b.is_checkmate()


def extend_fork(board, line, analyse):
    """Continue a fork until a forked piece is captured. Returns `line` unchanged if no sound capture follows."""
    if not unfinished_fork(board, line):
        return line
    me, forker = board.turn, line[0].to_square
    b, targets, _taken = fork_state(board, line)
    new = list(line)
    while len(new) < 9 and not b.is_game_over():
        top = analyse(b)
        if not top:
            break
        mv = top[0][1]
        if b.turn == me:
            takes = [(m.from_square == forker, cp, m) for cp, m in top
                     if b.is_capture(m) and m.to_square in targets and cp >= max(100, top[0][0] - 100)]
            if takes:
                return new + [max(takes, key=lambda t: t[:2])[2]]
            if top[0][0] < 100:
                break
            if mv.from_square == forker:
                forker = mv.to_square
        else:
            targets = follow(targets, mv)
        new.append(mv)
        b.push(mv)
    return line


def capture_net(board, mv):
    """Material kept after capturing with `mv`, counting the best recapture."""
    b = board.copy(stack=False)
    victim = b.piece_type_at(mv.to_square)
    if not victim:
        return 0
    b.push(mv)
    return VAL[victim] - exchange_gain(b, mv.to_square)


def solve_line(board, analyse, mate):
    """UCI solution from `board` (solver to move), or None if it is not a clean puzzle."""
    b, me, line, forced = board.copy(), board.turn, [], []
    while not b.is_game_over() and len(line) < 13:
        top = analyse(b)
        if b.turn == me:
            if b.is_repetition(2) or not top:
                return None
            good = top[0][0] >= (9000 if mate else 200)
            if not good:
                return None
            if not only_move(b, top):
                if mate:
                    return None  # two ways to mate: ambiguous
                break
            forced.append(b.legal_moves.count() == 1)
        line.append(top[0][1])
        b.push(top[0][1])
    if mate:
        return " ".join(m.uci() for m in line) if b.is_checkmate() else None
    if len(line) % 2 == 0:
        line = line[:-1]
    while len(line) > 1 and forced[len(line) // 2]:  # do not end on a move with no choice
        line = line[:-2]
    line = extend_fork(board, line, analyse)  # a fork is only done once something is won
    return " ".join(m.uci() for m in line) or None  # None: the first move was not the only good one


def find_puzzle(board, prev_cp, analyse, deep):
    """(solution or None, score for the side to move). prev_cp = the other side's score before its move.
    `analyse` is the quick scan, `deep` verifies every candidate."""
    top = analyse(board)
    if not top:
        return None, 0
    cp, me = top[0][0], board.turn
    if prev_cp is None or board.legal_moves.count() < 2 or material_diff(board, me) > 0:
        return None, cp
    before = -prev_cp
    if before > 300 and cp < 9000:
        return None, cp  # was already winning
    mate = cp >= 9000
    if not mate:
        if cp < 200 or win_chances(cp) <= win_chances(before) + 0.6:
            return None, cp
        if cp < 400 and material_diff(board, me) > -1:
            return None, cp
    return solve_line(board, deep, mate), cp


def mine_game(start, moves, source, label, analyse, deep, book, alive):
    """Yields one puzzle row at a time."""
    b, prev = start.copy(), None
    for mv in moves:
        if not alive():
            return
        theory = book is not None and any(e.move == mv for e in book.find_all(b))
        b.push(mv)
        if theory or b.is_game_over():
            prev = None
            continue
        line, prev = find_puzzle(b, prev, analyse, deep)
        if line:
            fen = b.fen()
            yield (f"{source}:{b.epd()}", source, fen, line, estimate_rating(fen, line), label, categorize(fen, line))


def left_hanging(board, move):
    """True when the moved piece can simply be taken: mistakes like that make puzzles too easy."""
    after = board.copy(stack=False)
    after.push(move)
    value = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 99}
    takers = [value[after.piece_type_at(r.from_square)] for r in after.legal_moves if r.to_square == move.to_square]
    if not takers:
        return False
    return (not after.attackers(board.turn, move.to_square)
            or min(takers) < value[after.piece_type_at(move.to_square)])


def generate_branches(book, analyse):
    """Plays one sound game and, along the way, tries one mistake per position without keeping it.
    Yields (board, [last good move, mistake]) for mine_game, so the game never gets ruined."""
    b = chess.Board()
    for ply in range(80):
        entry = None
        if book is not None and ply < 10 and next(iter(book.find_all(b)), None):
            entry = book.weighted_choice(b)
        if entry:
            b.push(entry.move)
            continue
        top = analyse(b)
        if not top or abs(top[0][0]) > 300:
            break  # one side is clearly winning: nothing fair left to build on
        engine_moves = [m for _cp, m in top]
        mistakes = [m for m in b.legal_moves
                    if m not in engine_moves and b.piece_type_at(m.from_square) != chess.KING
                    and not left_hanging(b, m)]
        if ply >= 10 and b.move_stack and mistakes:
            before = b.copy()
            last = before.pop()
            yield before, [last, random.choice(mistakes)]
        margin = 80 if ply < 8 else 40
        b.push(random.choice([m for cp, m in top if cp >= top[0][0] - margin]))
        if b.is_game_over():
            break


def puzzle_window(m, queue=None):
    import chess.polyglot
    d, lay = _page("Puzzles", "Puzzles", "Solve positions from your own blunders, master games and generated play.")
    d.stale = lambda: queue is not None  # a drill gives way to the normal page on the next visit
    alive, st = [True], {"row": None, "board": None, "ticket": 0}
    d.finished.connect(lambda _r: alive.__setitem__(0, False))
    mid, side = QHBoxLayout(), QVBoxLayout()
    side.setSpacing(8)
    checks = {s: QCheckBox(s) for s in ("Lichess", "My blunders", "GM blunders", "Generated")}
    for c in checks.values():
        c.setChecked(True)
    cat, length = QComboBox(), QComboBox()
    cat.addItem("All categories", "")
    for name in CATEGORIES:
        cat.addItem(name, name)
    for text, n in (("All lengths", 0), ("1 move", 1), ("2 moves", 2), ("3 moves", 3), ("4+ moves", 4)):
        length.addItem(text, n)
    with puzzle_db() as db:  # puzzles saved before categories existed
        for pid, fen_, moves_ in db.execute("SELECT id,fen,moves FROM p WHERE cat IS NULL").fetchall():
            db.execute("UPDATE p SET cat=? WHERE id=?", (categorize(fen_, moves_), pid))
        for pid, fen_, moves_ in db.execute("SELECT id,fen,moves FROM p WHERE IFNULL(rating,0)=0").fetchall():
            db.execute("UPDATE p SET rating=? WHERE id=?", (estimate_rating(fen_, moves_), pid))
    screen = chess.Board()  # the one board the widget draws
    pic, info = BoardWidget(screen), QLabel()
    info.setWordWrap(True)
    stats = QLabel()
    stats.setWordWrap(True)
    stopper = QPushButton("Stop")
    stopper.hide()

    def show_stats(change=None):
        with puzzle_db() as db:
            rating, n = db.execute("SELECT rating,n FROM player WHERE id=1").fetchone()
            weak = weakest_category(db)
        delta = "" if change is None else f" ({change:+.0f})"
        focus = (f"Extra practice: <b>{weak[0]}</b> ({weak[1]}% solved)" if weak else
                 f"Weakest category: needs {WEAK_MIN}+ new puzzles in two categories, with different results")
        with puzzle_db() as db:
            streak = daily_streak(db, time.strftime("%Y-%m-%d"))
        stats.setText(f"<h3>Your rating: {rating:.0f}{delta}</h3>{n} rated puzzles<br>"
                      f"Daily streak: <b>{streak}</b> day(s)<br>{focus}")

    def blank(text):
        st.update(board=None, row=None)
        screen.clear()
        pic.locked = True
        pic.clear_view()
        info.setText(text)

    def present(row):
        screen.set_fen(row[2])
        st.update(row=row, board=screen, t0=time.monotonic(), side=screen.turn, sol=row[3].split(),
                  failed=False, forked=set())
        pic.flipped, pic.locked = not screen.turn, False
        pic.clear_view()
        info.setText(f"<h3>{'White' if screen.turn else 'Black'} to move</h3>{html.escape(row[1])}"
                     + f"<br>{html.escape(row[5])}<br>{(len(st['sol']) + 1) // 2} move(s) to find"
                     + f"<br>Estimated puzzle rating: {row[4]}")

    def complete_fork(row, n):
        """Puzzles saved earlier may stop right after the fork: finish the line before showing it."""
        start = chess.Board(row[2])
        line = [chess.Move.from_uci(u) for u in row[3].split()]
        blank("Preparing the fork puzzle...")
        ticket = st["ticket"]

        def job(_w):
            return " ".join(x.uci() for x in extend_fork(start, line, deep))

        def done(moves):
            if not alive[0]:
                return
            if moves is not None:
                with puzzle_db() as db:
                    db.execute("UPDATE p SET moves=?, fx=1 WHERE id=?", (moves, row[0]))
                    if row[6] < 0 and moves != row[3]:  # never attempted: difficulty follows the longer line
                        db.execute("UPDATE p SET rating=? WHERE id=?", (estimate_rating(row[2], moves), row[0]))
            if ticket != st["ticket"]:
                return
            if moves is None:
                return present(row)
            solver = (len(moves.split()) + 1) // 2
            if queue is None and n and not (solver >= 4 if n == 4 else solver == n):
                return nxt()  # no longer matches the length filter
            with puzzle_db() as db:
                present(db.execute("SELECT id,src,fen,moves,rating,note,box,cat FROM p WHERE id=?",
                                   (row[0],)).fetchone())
        _start(m, job, done)

    def daily():
        st["ticket"] += 1
        st["online"] = False
        day = time.strftime("%Y-%m-%d")
        with puzzle_db() as db:
            row = daily_puzzle(db, day)
            checked = row and db.execute("SELECT fx FROM p WHERE id=?", (row[0],)).fetchone()[0]
        if not row:
            return blank("No puzzles yet. Import or generate some first.")
        st["daily"] = day
        if m.engine and not checked and unfinished_fork(chess.Board(row[2]),
                                                        [chess.Move.from_uci(u) for u in row[3].split()]):
            return complete_fork(row, 0)
        present(row)

    def online():
        st["ticket"] += 1
        st["daily"], st["online"] = None, True
        with puzzle_db() as db:
            rating = db.execute("SELECT rating FROM player WHERE id=1").fetchone()[0]
        blank("Fetching a puzzle from Lichess...")
        ticket = st["ticket"]

        def job(_w):
            return fetch_lichess(rating)

        def done(pid):
            if not alive[0] or ticket != st["ticket"]:
                return
            if pid is None:
                return info.setText("Could not reach Lichess. Check your internet connection and try again.")
            with puzzle_db() as db:
                present(db.execute("SELECT id,src,fen,moves,rating,note,box,cat FROM p WHERE id=?",
                                   (pid,)).fetchone())
        _start(m, job, done)

    def import_file():
        path, _f = QFileDialog.getOpenFileName(d, "Lichess puzzle database", "", "Puzzle database (*.csv *.zst)")
        if not path:
            return
        with puzzle_db() as db:
            rating = db.execute("SELECT rating FROM player WHERE id=1").fetchone()[0]
        for button_ in makers:
            button_.setEnabled(False)
        info.setText("Importing Lichess puzzles...")

        def job(_w):
            return import_lichess(path, rating - 100, rating + 500, alive=lambda: alive[0])

        def done(n):
            if alive[0]:
                for button_ in makers:
                    button_.setEnabled(True)
                info.setText("Import failed; see the error log. For .zst files run: pip install zstandard"
                             if n is None else f"Added {n} Lichess puzzles. Press Next.")
        _start(m, job, done)

    def nxt():
        st["ticket"] += 1
        st["daily"], st["online"] = None, False
        if queue is not None and not queue:
            return blank("<h3>Drill complete.</h3>Open Insights again to see the update.")
        src = [s for s, c in checks.items() if c.isChecked()]
        q = f"src IN ({','.join('?' * len(src))})"
        args = list(src)
        if cat.currentData():
            q += " AND cat=?"
            args.append(cat.currentData())
        n = length.currentData()
        if n:  # solver moves = (plies + 1) / 2
            q += f" AND (length(moves)-length(replace(moves,' ',''))+2)/2 {'>=' if n == 4 else '='} {n}"
        with puzzle_db() as db:
            row = (pick_puzzle(db, q, args, adaptive=not cat.currentData()) if queue is None else
                   db.execute("SELECT id,src,fen,moves,rating,note,box,cat FROM p WHERE id=?",
                              (queue.pop(0),)).fetchone())
            checked = row and db.execute("SELECT fx FROM p WHERE id=?", (row[0],)).fetchone()[0]
        if not row:
            return blank("No puzzle matches these filters. Create more below or widen the filters.")
        if m.engine and not checked and unfinished_fork(chess.Board(row[2]),
                                                        [chess.Move.from_uci(u) for u in row[3].split()]):
            return complete_fork(row, n)
        present(row)

    def grade(ok):
        box = min(max(st["row"][6], 0) + 1, 5) if ok else 0
        wait = (1, 1, 3, 7, 16, 35)[box] * 86400 if ok else 600
        with puzzle_db() as db:
            db.execute("UPDATE p SET box=?, due=? WHERE id=?", (box, time.time() + wait, st["row"][0]))
            change = None
            if st.get("daily"):
                db.execute("UPDATE daily SET " + ("solved=CASE WHEN missed=0 THEN 1 ELSE solved END"
                                                   if ok else "missed=1") + " WHERE day=?", (st["daily"],))
            if st["row"][6] < 0:  # only a first attempt is rated; reviews may be solved from memory
                _new, change = record_attempt(db, st["row"][0], st["row"][7], ok, time.monotonic() - st["t0"])
        show_stats(change)

    def click(mv):  # the widget only sends legal moves; pawns arrive promoted to a queen
        b = st["board"]
        if b is None or not st["sol"]:
            return
        pic.anim_ms = m.bw.anim_ms
        want = chess.Move.from_uci(st["sol"][0])
        same = (mv.from_square, mv.to_square) == (want.from_square, want.to_square)
        probe = b.copy()
        probe.push(mv)
        is_mate = probe.is_checkmate()
        other_take = (not same and len(st["sol"]) == 1 and mv.to_square in st["forked"]
                      and b.is_capture(mv) and capture_net(b, mv) >= max(1, capture_net(b, want)))
        if not (same or is_mate or other_take):
            if not st["failed"]:
                grade(False)
            st["failed"] = True
            pic.reject(mv, mv.from_square == want.from_square, m.step.value())
            return info.setText("<h3 style='color:#ff6f61'>Not this move</h3>Try again, or press Solution.")
        if same and not is_mate:
            mv = want  # keeps an underpromotion
        first = len(st["sol"]) == len(st["row"][3].split())
        pic.play(mv)
        pic.flash_good(mv.to_square)
        if first:
            st["forked"] = fork_targets(b, mv.to_square)
        st["sol"] = [] if is_mate or other_take else st["sol"][1:]
        if not st["sol"]:
            pic.locked = True
            if not st["failed"]:
                grade(True)
            if st.get("daily") or st["row"][1] != "Lichess":
                return info.setText("<h3 style='color:#4caf6d'>Solved!</h3>Press Next.")
            info.setText("<h3 style='color:#4caf6d'>Solved!</h3>Loading the next puzzle...")
            solved, fetch = st["ticket"], online if st.get("online") else nxt

            def advance():  # skipped if the user already moved to another puzzle
                if alive[0] and solved == st["ticket"]:
                    fetch()
            return QTimer.singleShot(1200 + pic.anim_left(), pic, advance)
        pic.locked, ticket = True, st["ticket"]
        info.setText("<h3 style='color:#4caf6d'>Correct</h3>Keep going.")

        def answer():  # the opponent replies after the same pause as in training
            if not alive[0] or ticket != st["ticket"]:
                return
            reply = chess.Move.from_uci(st["sol"].pop(0))
            st["forked"] = follow(st["forked"], reply)
            pic.play(reply)
            pic.locked = False
        QTimer.singleShot(m.delay.value() + pic.anim_left(), pic, answer)

    def solution():
        b = st["board"]
        if b and st["sol"] and not pic.locked:
            if not st["failed"]:
                grade(False)
            st["failed"] = True
            line = [chess.Move.from_uci(u) for u in st["sol"]]
            pic.hints = [(line[0].from_square, line[0].to_square, "g")]
            pic.update()
            info.setText("Solution: <b>" + b.variation_san(line) + "</b>")

    def engine_lines(b, nodes):
        with m.engine_lock:
            infos = m.engine.analyse(b, chess.engine.Limit(nodes=nodes), multipv=4)
        return [(i["score"].pov(b.turn).score(mate_score=10000), i["pv"][0]) for i in infos if i.get("pv")]

    def analyse(b):
        return engine_lines(b, 40_000)

    def deep(b):
        return engine_lines(b, 600_000)

    def mine(source, games):
        """games() yields (start board, moves, label). Each puzzle is saved as soon as it is found."""
        if not m.engine:
            return info.setText("No engine available.")
        target, stop = amount.value(), [False]
        st["stop"] = stop
        running = lambda: alive[0] and not stop[0]

        def job(w):
            path = HERE / "lankeshwara.bin"
            book = chess.polyglot.open_reader(path) if path.exists() else None
            n = 0
            for start, moves, label in games(book):
                if not running():
                    break
                for row in mine_game(start, moves, source, label, analyse, deep, book, running):
                    solution = row[3].split()
                    if (source == "Generated" and len(solution) == 1
                            and solution[0][2:4] == moves[-1].uci()[2:4]):
                        continue  # just grabbing the piece that was left there: too easy
                    with puzzle_db() as db:
                        # the same position may already be stored under an older id
                        if not db.execute("SELECT 1 FROM p WHERE fen LIKE ?",
                                          (" ".join(row[2].split()[:4]) + " %",)).fetchone():
                            n += db.execute("INSERT OR IGNORE INTO p(id,src,fen,moves,rating,note,cat) "
                                            "VALUES(?,?,?,?,?,?,?)", row).rowcount
                    w.score.emit(n)
                    if n >= target:
                        return n
            return n

        def progress(n):
            if alive[0]:
                info.setText(f"Working... {n}/{target} new puzzles. Press Stop to finish early.")

        def done(n):
            if alive[0]:
                stopper.hide()
                for button_ in makers:
                    button_.setEnabled(True)
                info.setText("Failed; see the error log." if n is None else
                             f"Added {n} of {target} puzzles. Press Next.")
        for button_ in makers:
            button_.setEnabled(False)
        stopper.show()
        progress(0)
        _start(m, job, done, progress)

    def halt():
        if st.get("stop"):
            st["stop"][0] = True

    def mine_mine():
        stored = m.pl_games("me")[:30]
        if not stored:
            return info.setText("Download your games first (Profile & Progress).")
        mine("My blunders", lambda _bk: ((chess.Board(), [chess.Move.from_uci(u) for u in g[3].split()[:80]],
                                          "From your game") for g in stored))

    def mine_gm():
        path, _f = QFileDialog.getOpenFileName(d, "PGN file with grandmaster games", "", "PGN (*.pgn)")
        if not path:
            return

        def games(_bk):
            """Every game not mined before; progress is shared with build_gm_puzzles.py."""
            with puzzle_db() as db:
                db.execute("CREATE TABLE IF NOT EXISTS gm_done(key TEXT PRIMARY KEY)")
                done = {r[0] for r in db.execute("SELECT key FROM gm_done")}
            with open(path, encoding="utf-8-sig", errors="replace") as f:  # one game at a time
                while g := chess.pgn.read_game(f):
                    moves = list(g.mainline_moves())
                    mark = hashlib.sha1((g.board().fen() + " ".join(m_.uci() for m_ in moves)).encode()).hexdigest()
                    if not moves or g.errors or mark in done:
                        continue
                    h = g.headers
                    yield g.board(), moves, f"{h.get('White', '?')} - {h.get('Black', '?')}"
                    if st["stop"][0] or not alive[0]:
                        return  # stopped halfway: this game is not finished
                    with puzzle_db() as db:
                        db.execute("INSERT OR IGNORE INTO gm_done VALUES(?)", (mark,))
        mine("GM blunders", games)

    def generate():
        games_max = amount.value() * 30  # read here: widgets must not be touched from the worker thread
        mine("Generated", lambda bk: ((start, moves, "Generated position") for _i in range(games_max)
                                      for start, moves in generate_branches(bk, analyse)))
    pic.moved.connect(click)
    for box in (cat, length):
        box.currentIndexChanged.connect(lambda _i: nxt())
    side.addWidget(stats)
    side.addWidget(info)
    side.addStretch(1)

    def button(text, fn, primary=False, enabled=True):
        w = QPushButton(text, objectName="primary" if primary else "")
        w.clicked.connect(lambda _=False: fn())
        w.setEnabled(enabled)
        return w

    side.addWidget(button("Next puzzle", nxt, primary=True))
    row = QHBoxLayout()
    row.addWidget(button("Solution", solution))
    row.addWidget(button("Daily puzzle", daily, enabled=queue is None))
    side.addLayout(row)

    filters = QGroupBox("Show puzzles from")
    grid = QGridLayout(filters)
    for i, c in enumerate(checks.values()):
        grid.addWidget(c, i // 2, i % 2)
    grid.addWidget(cat, 2, 0)
    grid.addWidget(length, 2, 1)
    side.addWidget(filters)

    add = QPushButton("Add puzzles")
    menu = QMenu(add)
    menu.addAction("Puzzle from Lichess (online)", online).setEnabled(queue is None)
    menu.addAction("Import Lichess database...", import_file)
    menu.addSeparator()
    menu.addAction("Make from my blunders", mine_mine)
    menu.addAction("Make from GM PGN...", mine_gm)
    menu.addAction("Generate new positions", generate)
    add.setMenu(menu)
    amount, makers = QSpinBox(), [add]
    amount.setRange(1, 500)
    amount.setValue(5)
    amount.setSuffix(" new")
    amount.setToolTip("How many puzzles to make (blunders, GM PGN and generated positions)")
    stopper.clicked.connect(lambda _=False: halt())
    row = QHBoxLayout()
    row.addWidget(add, 1)
    row.addWidget(amount)
    row.addWidget(stopper)
    side.addLayout(row)
    d.add_board(m, pic)
    mid.addLayout(side)
    lay.addLayout(mid, 1)
    for w in (*checks.values(), cat, length):
        w.setEnabled(queue is None)
    show_stats()
    nxt()
    m.present_page(d)


class IntroSplash(QWidget):
    """Start-up animation: knight, title and tagline fade in while the app loads. A click skips it."""
    FADE_IN, FADE_OUT, MIN_MS = 600, 400, 2200

    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        scr = QApplication.primaryScreen().availableGeometry()
        w = max(360, min(720, int(scr.width() * 0.5), int(scr.height() * 0.8)))
        self.resize(w, int(w * 0.92))
        self.move(scr.center() - self.rect().center())
        self.t0, self.out_t, self.skip = time.monotonic(), None, False
        self.progress = self.target = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(16)

    def elapsed(self):
        return (time.monotonic() - self.t0) * 1000

    def paintEvent(self, _e):
        t, W, H = self.elapsed(), self.width(), self.height()
        ease = 1 - (1 - min(t / self.FADE_IN, 1.0)) ** 3
        fade = 1.0 if self.out_t is None else max(0.0, 1 - (time.monotonic() - self.out_t) * 1000 / self.FADE_OUT)
        self.progress += (self.target - self.progress) * 0.10
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setOpacity(ease * fade)
        card = QPainterPath()
        card = cartouche(QRectF(1, 1, W - 2, H - 2), 22)
        p.fillPath(card, QColor(14, 17, 22))  # the knight image's own background
        p.setPen(QPen(QColor(212, 175, 55, 120), 1))
        p.drawPath(card)
        knight = _asset("LOGO_KNIGHT_B64")
        side = W * 0.46 * (0.93 + 0.07 * ease) * (1 + 0.006 * math.sin(t / 420))
        p.drawPixmap(QRectF((W - side) / 2, H * 0.29 - side / 2, side, side), knight, QRectF(knight.rect()))
        for text, y, px, color, bold, italic in (
                ("LANKAH", 0.57, 0.053, "#f5f5f5", True, False),
                ("CHESS TRAINER", 0.66, 0.033, "#d4af37", True, False),
                ("Master the Board, Shape Your Mind.", 0.76, 0.030, "#e6cd85", False, True)):
            f = QFont()
            f.setFamilies(["Montserrat", "Segoe UI", "Arial"])
            f.setPixelSize(int(W * px))
            f.setBold(bold)
            f.setItalic(italic)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(QRectF(0, H * y, W, W * px * 1.7), Qt.AlignCenter, tr(text))
        bar = QRectF(W * 0.33, H - 34, W * 0.34, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawRoundedRect(bar, 2, 2)
        g = QLinearGradient(bar.left(), 0, bar.right(), 0)
        g.setColorAt(0, QColor("#c62828"))
        g.setColorAt(1, QColor("#d4af37"))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.02, min(self.progress, 1.0)), 4), 2, 2)
        p.end()

    def mousePressEvent(self, _e):
        self.skip = True

    def pump(self, until=None, ms=0):
        """Keep the animation running from the start-up code."""
        end = time.monotonic() + ms / 1000
        while (until is None and time.monotonic() < end) or (until is not None and not until()):
            QApplication.processEvents()
            time.sleep(0.006)

    def start(self):
        self.show()
        self.target = 0.30
        self.pump(ms=self.FADE_IN)

    def finish(self):
        self.target = 1.0
        self.pump(until=lambda: self.skip or (self.progress > 0.985 and self.elapsed() >= self.MIN_MS))
        self.out_t = time.monotonic()
        self.pump(ms=self.FADE_OUT)
        self.timer.stop()
        self.close()


class Worker(QThread):
    log, score, done = Signal(str), Signal(object), Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            res = self.fn(self)
        except Exception as ex:  # surfaced in console, never crashes the UI
            self.log.emit(f"ERROR: {ex}")
            log_error(traceback.format_exc())
            res = None
        self.done.emit(res)


def fmt(board, inf):
    """A short, human-readable note on the current analysis (not raw UCI output)."""
    try:
        pv = board.variation_san(inf.get("pv", [])[:8])
    except Exception:
        pv = ""
    sc = inf.get("score")
    if sc is not None:
        w = sc.white()
        m = w.mate()
        ev = f"M{abs(m)}" if m is not None else f"{w.score(mate_score=10000) / 100:+.2f}"
    else:
        ev = "?"
    depth = inf.get("depth", "-")
    note = f"Depth {depth}  |  eval {ev}"
    return f"{note}  |  {pv}" if pv else note


class _TabRef:
    """Stands in for the old QDockWidget handle: raise_() simply selects that tab."""

    def __init__(self, tabs, page):
        self.tabs, self.page = tabs, page

    def raise_(self):
        self.tabs.setCurrentWidget(self.page)


def exchange_gain(b, sq):
    """Material the side to move can win by capturing on `sq` (0 = nothing)."""
    takes = [m for m in b.legal_moves if m.to_square == sq]
    victim = b.piece_type_at(sq)
    if not takes or not victim:
        return 0
    mv = min(takes, key=lambda m: VAL[b.piece_type_at(m.from_square)] or 100)
    b.push(mv)
    gain = VAL[victim] - exchange_gain(b, sq)
    b.pop()
    return max(0, gain)


def loose_pieces(b, color):
    """[(gain, square)] of `color`'s pieces that the side to move can win, biggest first."""
    found = [(exchange_gain(b.copy(stack=False), q), q) for q in chess.SquareSet(b.occupied_co[color])]
    return sorted((x for x in found if x[0] > 0), reverse=True)


# {p} = your / their, {n} = piece, {sq} = square. Separate alternatives with "|".
LINES = {
    "mate": "Checkmate! Brilliant finish.|Checkmate! The king has nowhere to go.|Game over. What a finish!",
    "stalemate": "Stalemate! The game is a draw.|No legal moves and no check: that's stalemate.",
    "hang": "You leave your piece hanging! Look at your {n} on {sq}.|Your {n} on {sq} is loose. It can be taken!|"
            "Check your {n} on {sq}, it isn't safe.|That drops material: your {n} on {sq} is en prise.|"
            "Before you move, ask: who attacks {sq}? Your {n} is in trouble.",
    "their_hang": "Your opponent leaves the {n} on {sq} hanging!|A gift! Their {n} on {sq} is loose.|"
                  "Look at {sq}: their {n} can be won.",
    "missed": "You could have won the {n} on {sq}.|There was a free {n} on {sq}!|"
              "Don't walk past presents: the {n} on {sq} was yours.|Look again at {sq}. That {n} could be taken.",
    "their_missed": "They missed a chance to take the {n} on {sq}.|Lucky escape: the {n} on {sq} survives.",
    "gambit": "A book sacrifice! You give material for activity.|This is theory: the material buys time and space.|"
              "Gambit style! Play actively to justify it.|Brave, and known theory. Keep the initiative.",
    "fork": "Great fork with {p} {n}!|The {n} attacks two targets at once!|Double attack! Only one can be saved.|"
            "What a fork from {sq}!",
    "castle": "Nice castling. {P} king is safer now.|King tucked away, rook in the game.|"
              "Castling: safety first, then attack.|Good timing to castle.",
    "promote": "Promotion! Well done.|A brand new {n}! That pawn earned it.|The pawn reaches the end. Excellent!",
    "recapture": "Good recapture with {p} {n}.|Taking it straight back. Material stays level.|"
                 "The {n} takes back on {sq}.",
    "trade": "A fair trade of the {n}.|Pieces come off, the position gets simpler.|An exchange on {sq}. Think about who benefits.",
    "capture": "Good capture with {p} {n}.|The {n} grabs material on {sq}.|Snapped off on {sq}!|"
               "Taking what's on offer with the {n}.",
    "check": "Check! Keep the pressure on.|Check! The king must answer.|A check from {sq}. Stay sharp.",
    "develop": "Good move, developing {p} {n}.|The {n} joins the game on {sq}.|One more piece out. That's how openings work!|"
               "Smooth development: {n} to {sq}.|The {n} is much happier on {sq}.",
    "fianchetto": "Fianchetto! The bishop loves that long diagonal.|The bishop on {sq} is a sniper.|"
                  "A fine home for the bishop: {sq}.",
    "openfile": "Good move, developing {p} rook on an open file.|The rook takes an open road.|"
                "Rooks love open files. Great choice!",
    "seventh": "The rook invades the 7th rank!|A rook on {sq} is a monster.|Pigs on the seventh! Time to feast.",
    "rook": "Good move, developing {p} rook.|The rook steps to {sq}, ready for action.|Quiet but useful rook move.",
    "centre": "Good move, fighting for the centre.|A pawn on {sq} claims space.|The centre matters, and {sq} is right there.|"
              "Strong central pawn move!",
    "pawn": "A pawn steps to {sq}. It can't go back, so it should have a job.|Gaining some space with {sq}.|"
            "A useful pawn move to {sq}.|Preparing the next idea with a pawn on {sq}.",
    "earlyqueen": "Careful, {p} queen is out early and can be chased.|Early queen! Watch for moves that gain time on it.",
    "queen": "The queen moves to {sq}. Powerful, so keep her safe.|{P} queen looks active on {sq}.|"
             "The queen lines up on {sq}.",
    "king": "The king walks to {sq}. Keep him safe.|A king move to {sq}. In endgames, he's a fighter!",
    "retreat": "A wise retreat of the {n}.|Stepping back to {sq} to jump better later.|The {n} regroups. No shame in that!",
    "attack": "The {n} now attacks something. Good pressure!|A move with a threat. Nicely done.|From {sq}, the {n} asks a question.",
    "quiet": "A calm move with the {n}. What is the next plan?|The {n} finds a new post on {sq}.|"
             "Now check what the other side is threatening.|Quiet moves matter too: {n} to {sq}.",
}
MOODS = {"mate": "good", "hang": "bad", "their_hang": "good", "missed": "warn", "their_missed": "info", "gambit": "good",
         "fork": "good", "castle": "good", "promote": "good", "recapture": "good", "trade": "info", "capture": "good",
         "check": "info", "develop": "good", "fianchetto": "good", "openfile": "good", "seventh": "good",
         "centre": "good", "earlyqueen": "warn"}


def coach_line(before, mv, you=True, book=False):
    """(mood, sentence) about `mv`; the same position and move always give the same sentence."""
    b = before.copy(stack=False)
    piece, us = before.piece_type_at(mv.from_square), before.turn

    def say(kind, pt=piece, sq=mv.to_square):
        text = tr(random.Random(f"{before.fen()}{mv.uci()}{kind}").choice(LINES[kind].split("|")))
        p = "your" if you else "their"
        return MOODS.get(kind, "info"), text.format(p=p, P=p.capitalize(), n=tr(PNAME[pt]), sq=chess.square_name(sq))

    taken = 1 if before.is_en_passant(mv) else VAL.get(before.piece_type_at(mv.to_square), 0)
    b.push(mv)
    if b.is_checkmate():
        return say("mate")
    if b.is_stalemate():
        return say("stalemate")
    loose = loose_pieces(b, us)
    if loose and loose[0][0] > taken:
        if book:  # theory gives material on purpose: never scold a repertoire move
            return say("gambit")
        q = loose[0][1]
        return say("hang" if you else "their_hang", b.piece_type_at(q), q)
    free = [x for x in loose_pieces(before, not us) if x[0] >= 3]
    if free and free[0][0] > taken and not b.is_check() and not book:
        q = free[0][1]
        return say("missed" if you else "their_missed", before.piece_type_at(q), q)
    attacked = [q for q in b.attacks(mv.to_square) if b.color_at(q) == b.turn]
    big = [q for q in attacked if VAL[b.piece_type_at(q)] > VAL[piece] or b.piece_type_at(q) == chess.KING]
    if len(big) >= 2:
        return say("fork")
    if before.is_castling(mv):
        return say("castle")
    if mv.promotion:
        return say("promote", mv.promotion)
    if taken:
        last = before.peek() if before.move_stack else None
        if last and last.to_square == mv.to_square:
            return say("recapture")
        return say("trade" if taken == VAL[piece] else "capture")
    if b.is_check():
        return say("check")
    rank = chess.square_rank(mv.to_square)
    home = chess.square_rank(mv.from_square) == (0 if us else 7)
    forward = (rank - chess.square_rank(mv.from_square)) * (1 if us else -1)
    if piece == chess.BISHOP and mv.to_square in LONG_DIAG:
        return say("fianchetto")
    if piece in (chess.KNIGHT, chess.BISHOP) and home and before.ply() < 30:
        return say("develop")
    if piece == chess.ROOK:
        if rank == (6 if us else 1):
            return say("seventh")
        return say("rook" if _file_pawns(b, chess.square_file(mv.to_square), us) else "openfile")
    if piece == chess.PAWN:
        return say("centre" if mv.to_square in CENTRE else "pawn")
    if piece == chess.QUEEN:
        return say("earlyqueen" if before.ply() < 10 else "queen")
    if piece == chess.KING:
        return say("king")
    if forward < 0:
        return say("retreat")
    return say("attack" if attacked else "quiet")


COACHES = {  # name: (greeting, praise openers, correction openers)
    "Nara": ("Hi, I'm Nara. Let's play carefully!", ("Nice!", "Lovely.", "Well played."),
             ("Oh no!", "Wait.", "Hmm.")),
    "Tama": ("Hey, I'm Tama. Show me your best moves!", ("Yes!", "Sharp.", "That's it."),
             ("Whoa!", "Hold on.", "Careful!")),
}


VOICE_MOODS = ("greet", "good", "bad", "warn", "info", "break")
_voice = {}  # one shared player, made on first use


def play_voice(mood):
    """Plays a random clip from voice/<mood>/ next to the app; silent if muted or there is none."""
    clips = [p for p in (HERE / "voice" / mood).glob("*") if p.suffix.lower() in (".wav", ".mp3")]
    if not clips or str(QSettings(str(HERE / "voice" / "voice.ini"), QSettings.IniFormat).value("mute", "0")) == "1":
        return
    try:
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    except ImportError:
        return
    if not _voice:
        _voice["player"], _voice["out"] = QMediaPlayer(), QAudioOutput()
        _voice["player"].setAudioOutput(_voice["out"])
    _voice["player"].stop()  # the newest remark wins
    _voice["player"].setSource(QUrl())
    _voice["player"].setSource(QUrl.fromLocalFile(str(random.choice(clips))))
    _voice["player"].play()


ASK_EVERY = 3  # the coach asks about every third move in Train and Play
ASK_TEXT = {"id": ("Kenapa kamu memilih {m}?", "Apa tujuanmu dengan {m}?", "Ceritakan idemu di balik {m}.",
                   "Sebelum lanjut: apa rencana {m}?", "{m}. Apa yang kamu incar?", "Jelaskan {m} dengan singkat."),
            "en": ("Why did you choose {m}?", "What is {m} meant to do?", "Tell me the idea behind {m}.",
                   "Before we go on: what is the plan with {m}?", "{m}. What are you aiming for?",
                   "Explain {m} briefly.")}
ASK_CHIPS = {"id": ("Menyerang", "Bertahan", "Garpu", "Kembangkan", "Pusat", "Rokade", "Makan", "Skak"),
             "en": ("Attack", "Defend", "Fork", "Develop", "Centre", "Castle", "Capture", "Check")}
ASK_INTENTS = ("menyerang", "bertahan", "garpu", "kembangkan", "pusat", "rokade", "makan", "skak")


class CoachBox(QFrame):
    """Two-way coach: header with avatar, a short conversation, answer chips and a reply line."""

    HEIGHT = 196  # fixed, so the board and buttons never jump when the coach asks something
    HISTORY = 12  # messages kept in the scrollable conversation
    STATUS = {"id": {"good": "Bagus", "warn": "Perlu dicek", "bad": "Awas", "ask": "Jawab, ya",
                     "why": "Kenapa?", "yours": "Langkahmu", "engine": "Saran engine", "close": "Tutup", "better": "Lihat yang lebih baik", "you": "Kamu", "send": "Kirim", "skip": "Lewati", "quiz": "Tanya"},
              "en": {"good": "Good", "warn": "Check this", "bad": "Careful", "ask": "Your turn",
                     "why": "Why?", "yours": "Your move", "engine": "Engine choice", "close": "Close", "better": "Show a better move", "you": "You", "send": "Send", "skip": "Skip", "quiz": "Ask me"}}

    def __init__(self, cfg):
        super().__init__(objectName="kpi")
        self.cfg, self.serial = cfg, 0
        self.log = []  # (who, mood, text); who is "coach" or "you"
        self.pending, self.resume, self.on_reply, self.moves_seen = None, None, None, 0
        self.setMinimumHeight(self.HEIGHT)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 6)
        root.setSpacing(4)

        head = QHBoxLayout()
        self.face, self.title, self.pick, self.lang = QLabel(), QLabel(), QComboBox(), QComboBox()
        self.face.setFixedSize(30, 30)
        self.face.setScaledContents(True)
        self.pick.addItems([*COACHES, "Off"])
        self.coach_a = CoachA(HERE / "coach" if (HERE / "coach").is_dir() else HERE, bahasa.LANG)
        self.lang.addItems(["id", "en"])
        self.lang.setCurrentText(self.coach_a.lang)
        self.quiz = QPushButton()
        self.quiz.setCheckable(True)
        self.quiz.setCursor(Qt.PointingHandCursor)
        self.quiz.setToolTip("Pelatih sesekali meminta alasan langkahmu / The coach asks about some moves")
        self.quiz.setChecked(str(cfg.value("coach_asks", "1")) == "1")
        head.addWidget(self.face)
        head.addWidget(self.title, 1)
        head.addWidget(self.quiz)
        self.lang.setParent(self)  # never a window of its own
        self.lang.hide()  # follows the ID / EN switch in the header
        head.addWidget(self.pick)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }"
                                  "QScrollBar:vertical { width: 5px; margin: 0; }")
        self.scroll.verticalScrollBar().rangeChanged.connect(
            lambda _lo, _hi: QTimer.singleShot(0, self._follow))  # after the bubbles have their places
        root.addWidget(self.scroll, 1)

        self.chips, self.askbar = [], QWidget()
        grid = QGridLayout(self.askbar)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for i in range(9):
            b = QPushButton()
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(22)
            b.clicked.connect(lambda _=False, i=i: self.reply(ASK_INTENTS[i] if i < 8 else ""))
            grid.addWidget(b, i // 5, i % 5)
            if i < 8:
                self.chips.append(b)
        self.skip = b
        root.addWidget(self.askbar)
        self.askbar.hide()

        self.followup, self.context = QWidget(), None  # "why?" and "better move" for the last verdict
        self.why_btn, self.better_btn = QPushButton(), QPushButton()
        links = QHBoxLayout(self.followup)
        links.setContentsMargins(0, 0, 0, 0)
        links.setSpacing(6)
        for b, fn in ((self.why_btn, self._why), (self.better_btn, self._better)):
            b.setFixedHeight(26)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            links.addWidget(b, 1)
        root.addWidget(self.followup)
        self.followup.hide()

        entry = QHBoxLayout()
        self.reason, self.send = QLineEdit(), QPushButton(objectName="primary")
        self.send.setStyleSheet("padding: 5px 14px;")
        self.send.setEnabled(False)  # only while a question is open; otherwise the text goes with the move
        self.reason.textChanged.connect(lambda _t: self._sync_send())
        self.reason.returnPressed.connect(self._submit)
        self.send.clicked.connect(lambda _=False: self._submit())
        entry.addWidget(self.reason, 1)
        entry.addWidget(self.send)
        root.addLayout(entry)

        self.lang.currentTextChanged.connect(self.set_lang)
        self.pick.setCurrentText(str(cfg.value("coach", "Nara")))
        self.pick.currentTextChanged.connect(self.choose)
        self.quiz.toggled.connect(lambda _on: self._labels())
        self.quiz.toggled.connect(lambda on: (cfg.setValue("coach_asks", "1" if on else "0"),
                                              on or self.reply("")))
        if (HERE / "voice").is_dir():  # the mute button only appears once there are clips
            prefs = QSettings(str(HERE / "voice" / "voice.ini"), QSettings.IniFormat)
            mute = QPushButton("Mute voice")
            mute.setCheckable(True)
            mute.setChecked(str(prefs.value("mute", "0")) == "1")

            def toggle(on):
                prefs.setValue("mute", "1" if on else "0")
                prefs.sync()
                if on and _voice:
                    _voice["player"].stop()

            mute.toggled.connect(toggle)
            head.addWidget(mute)
        self._labels()
        self.choose(self.pick.currentText())

    def _words(self):
        return self.STATUS.get(self.coach_a.lang, self.STATUS["id"])

    def _labels(self):
        w = self._words()
        lang = self.coach_a.lang if self.coach_a.lang in ASK_CHIPS else "id"
        for b, label in zip(self.chips, ASK_CHIPS[lang]):
            b.setText(label)
        self.skip.setText(w["skip"])
        self.send.setText(w["send"])
        self.why_btn.setText(w["why"])
        self.better_btn.setText(w["better"])
        self.quiz.setText("\u2713 " + w["quiz"] if self.quiz.isChecked() else w["quiz"])
        self.reason.setPlaceholderText(self.coach_a_text("placeholder"))

    def offer(self, before, mv, reply, best, flipped):
        """Show the follow-up buttons for a move the engine would have played differently."""
        self.context = (before.copy(stack=False), mv, list(reply), best, flipped)
        self.followup.show()

    def forget(self):
        self.context = None
        self.followup.hide()

    def _why(self):
        if self.context:
            before, mv, reply, best, _ = self.context
            move = self.coach_a.notation(before.san(mv))
            self._add("you", "info", f"{self._words()['why']} ({move})")
            self.say("info", self.coach_a.why(before, mv, reply, best), opener=False)

    def _better(self):
        """A separate small board, so the game on the main board is not touched."""
        if not self.context:
            return
        before, mv, _, best, flipped = self.context
        arrow = getattr(chess.svg, "Arrow", None) or chess.pgn.Arrow  # moved in newer python-chess
        t, w = T(), self._words()
        svg = chess.svg.board(before, orientation=chess.BLACK if flipped else chess.WHITE, size=400,
                              colors={"square light": "#e8cfa6", "square dark": "#a9744f", "margin": t["panel"],
                                      "coord": t["muted"], "arrow red": "#c62828d9", "arrow green": "#1b8a3ad9"},
                              arrows=[arrow(mv.from_square, mv.to_square, color="red"),
                                      arrow(best.from_square, best.to_square, color="green")])
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setWindowTitle(w["better"])
        lay = QVBoxLayout(dialog)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        cards = QHBoxLayout()
        for title, move, color in ((w["yours"], mv, "#e05252"), (w["engine"], best, "#3fae5a")):
            card = QLabel(f"<span style='color:{t['muted']}; font-size:8pt'>{title}</span><br>"
                          f"<b style='font-size:15pt; color:{color}'>{self.coach_a.notation(before.san(move))}</b>")
            card.setAlignment(Qt.AlignCenter)
            card.setStyleSheet(f"QLabel {{ background: {t['card']}; border: 1px solid {color}; "
                               "border-radius: 10px; padding: 6px; }")
            cards.addWidget(card, 1)
        view = QSvgWidget()
        view.load(svg.encode())
        view.setFixedSize(400, 400)
        why = QLabel(self.coach_a.why(before, mv, self.context[2], best))
        why.setWordWrap(True)
        why.setFixedWidth(400)
        close = QPushButton(w["close"], objectName="primary")
        close.clicked.connect(dialog.close)
        lay.addLayout(cards)
        lay.addWidget(view)
        lay.addWidget(why)
        lay.addWidget(close)
        dialog.show()

    def _sync_send(self):
        self.send.setEnabled(self.pending is not None and bool(self.reason.text().strip()))

    def _submit(self):
        if self.reason.text().strip():
            self.reply(self.reason.text().strip())

    def choose(self, name):
        self.cfg.setValue("coach", name)
        on = name in COACHES
        smart = on and not isinstance(self.cfg, _CoachName)  # lessons need no reason box
        for w in (self.face, self.title, self.scroll):
            w.setVisible(on)
        for w in (self.reason, self.send, self.quiz):
            w.setVisible(smart)
        if not smart:
            self.reply("")
        if on:
            self.face.setPixmap(_asset(f"COACH_{name.upper()}_B64"))
            self.coach_a.set_persona(name)
            self.greet()

    def ask(self, position, move, done):
        options = self.coach_a.data.get("ask") or ASK_TEXT.get(self.coach_a.lang, ASK_TEXT["id"])
        self.reason.clear()
        self.forget()
        self.pending, self.on_reply = position, done  # set first, so the header shows "waiting"
        self.say("info", self.coach_a.vary("ask", options).replace("{m}", self.coach_a.notation(move)),
                 opener=False)
        self.askbar.show()
        self.reason.setFocus()

    def reply(self, answer):
        if self.pending is not None and self.on_reply:
            done, self.on_reply = self.on_reply, None
            done(answer)

    def close_question(self):
        self.pending, self.resume, self.on_reply = None, None, None
        self.askbar.hide()
        self._sync_send()
        self._header()

    def coach_a_text(self, what):
        return self.coach_a.data.get(what, "")

    def set_lang(self, lang):
        self.cfg.setValue("coach_lang", lang)
        self.coach_a.load(lang)
        self._labels()
        if self.pending is None:
            self.greet()

    def greet(self):
        name = self.pick.currentText()
        line = COACHES.get(name, ("",))[0]
        if not isinstance(self.cfg, _CoachName):
            options = self.coach_a.data.get("greeting")
            line = self.coach_a.vary("greeting", options).replace("{name}", name) or line
        self.log = []  # a greeting starts a new conversation
        self.forget()
        self.say("info", line, opener=False, clip="greet")

    def answered(self, reason):
        """Show what the person said as their side of the conversation."""
        if reason in ASK_INTENTS:
            lang = self.coach_a.lang if self.coach_a.lang in ASK_CHIPS else "id"
            reason = ASK_CHIPS[lang][ASK_INTENTS.index(reason)]
        self._add("you", "info", reason)

    def say(self, mood, line, opener=True, clip=None, replace=False):
        line = tr(line)
        self.serial += 1  # a newer remark makes pending engine verdicts stale
        name = self.pick.currentText()
        if name not in COACHES:
            return
        if opener and mood in ("good", "bad"):
            openers = self.coach_a.data.get("praise", {}).get(name, {}).get(mood) or [
                tr(x) for x in COACHES[name][1 if mood == "good" else 2]]
            line = self.coach_a.vary(f"praise {mood}", openers) + " " + line
        old = None
        if replace and self.log and self.log[-1][0] == "coach":
            old = self.log.pop()[1]
        self._add("coach", mood, line)
        if self.isVisible() and mood != old:  # a refined remark in the same mood stays silent
            play_voice(clip or (mood if mood in VOICE_MOODS else "info"))

    def _add(self, who, mood, text):
        self.log = [*self.log, (who, mood, text)][-self.HISTORY:]
        self.render()

    def _header(self):
        t, w = T(), self._words()
        mood = next((m for who, m, _ in reversed(self.log) if who == "coach"), "info")
        state = "ask" if self.pending is not None else mood
        col = t.get("gold" if state in ("ask", "info") else state, t["gold"])
        extra = f"&nbsp;&nbsp;<span style='color:{col}; font-size:9pt'>\u25CF {w[state]}</span>" if state in w else ""
        self.title.setText(f"<b style='font-size:11pt'>{self.pick.currentText()}</b>{extra}")

    def _follow(self):
        """Stay on the newest message, starting the view at a whole bubble."""
        bar, page = self.scroll.verticalScrollBar(), self.scroll.widget()
        high = bar.maximum()
        if high and page and not self.snapped:
            tops = [b.mapTo(page, b.rect().topLeft()).y() for b in self.bubbles]
            top = next((y for y in tops if y >= high), None)
            if top is not None and top > high:
                self.snapped = True  # the added margin changes the range once more
                m = page.layout().contentsMargins()
                page.layout().setContentsMargins(m.left(), m.top(), m.right(), top - high)
                return
        bar.setValue(high)

    def render(self):
        """Rebuild the bubbles from the log (also after a theme change)."""
        t, page = T(), QWidget()
        pill = f"border: 1px solid {t['border']}; border-radius: 11px; background: {t['panel']}; font-size: 8pt;"
        self.quiz.setStyleSheet(f"QPushButton {{ {pill} padding: 0 10px; color: {t['muted']}; }} "
                                f"QPushButton:checked {{ border-color: {t['gold']}; color: {t['gold']}; }}")
        for box in (self.pick,):
            box.setStyleSheet(f"QComboBox {{ {pill} padding: 0 8px; min-width: 34px; }}")
        for box in (self.quiz, self.pick):
            box.setFixedHeight(24)
        chip = (f"QPushButton {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 11px; "
                f"padding: 0 4px; font-size: 8pt; }} QPushButton:hover {{ border-color: {t['gold']}; }}")
        for b in self.chips:
            b.setStyleSheet(chip)
        self.skip.setStyleSheet(chip + f"QPushButton {{ color: {t['muted']}; background: transparent; }}")
        link = (f"QPushButton {{ background: transparent; border: 1px solid {t['gold']}; border-radius: 13px; "
                f"color: {t['gold']}; padding: 0 10px; font-weight: 600; }} "
                f"QPushButton:hover {{ background: {t['panel']}; }}")
        self.why_btn.setStyleSheet(link)
        self.better_btn.setStyleSheet(link)
        page.setAutoFillBackground(False)
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 8, 0)
        self.bubbles, self.snapped = [], False
        col.setSpacing(5)
        col.addStretch(1)
        for i, (who, mood, text) in enumerate(self.log):
            first, _, detail = html.escape(text).partition("\n")
            if detail:
                first += f"<br><span style='color:{t['muted']}; font-size:8pt'>{detail}</span>"
            newest = i == len(self.log) - 1
            edge = t.get(mood if mood in ("good", "bad", "warn") else "gold", t["gold"])
            label = QLabel()
            label.setWordWrap(True)
            label.setTextFormat(Qt.RichText)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            mine = who == "you"
            label.setText(first)
            line = t["accent"] if mine else edge if newest else t["border"]
            corner = "bottom-right" if mine else "bottom-left"
            label.setStyleSheet(f"QLabel {{ background: {t['panel']}; border: 1px solid {line}; border-radius: 10px; "
                                f"border-{corner}-radius: 2px; padding: 4px 10px; }}")
            plain = max(label.fontMetrics().horizontalAdvance(x) for x in text.split("\n"))
            label.setMaximumWidth(min(plain + 34, 520))
            label.setMinimumWidth(min(plain + 26, 300))
            self.bubbles.append(label)
            row = QHBoxLayout()
            if mine:
                row.addStretch(1)
            row.addWidget(label, 20)
            if not mine:
                row.addStretch(1)
            col.addLayout(row)
        self.scroll.setWidget(page)  # deletes the previous page
        self._header()


# (section, title, subtitle, icon piece, lesson tip, [(fen, task, goal)])
# goal: "collect" = take every black pawn, "mate", "safe" = nothing left hanging, "check", or a set of UCI moves
LESSONS = [
    ("Chess pieces", "The rook", "It moves in straight lines", "R", "Rooks run along files and ranks, as far as the road is clear.",
     [("8/8/8/p3p3/8/8/8/R7 w - - 0 1", "Capture both pawns.", "collect"),
      ("8/2p4p/8/8/8/8/8/2R5 w - - 0 1", "Capture both pawns.", "collect")]),
    ("Chess pieces", "The bishop", "It moves diagonally", "B", "A bishop stays on one square colour for the whole game.",
     [("8/8/1p6/8/8/4p3/8/2B5 w - - 0 1", "Capture both pawns.", "collect"),
      ("8/3p4/8/1p6/8/8/8/5B2 w - - 0 1", "Capture both pawns.", "collect")]),
    ("Chess pieces", "The queen", "Queen = rook + bishop", "Q", "The queen is powerful, so don't lose her cheaply.",
     [("8/8/3p3p/8/8/8/8/3Q4 w - - 0 1", "Capture both pawns.", "collect"),
      ("7p/8/8/8/8/8/8/Q6p w - - 0 1", "Capture both pawns.", "collect")]),
    ("Chess pieces", "The king", "The most important piece", "K", "One square in any direction. The king may never step into attack.",
     [("8/8/8/8/8/4p3/4p3/4K3 w - - 0 1", "Capture both pawns.", "collect")]),
    ("Chess pieces", "The knight", "It moves in an L shape", "N", "Two squares one way, one to the side. Knights can jump!",
     [("8/8/8/3p4/8/2p5/8/1N6 w - - 0 1", "Capture both pawns.", "collect"),
      ("8/8/8/4p3/8/5p2/8/6N1 w - - 0 1", "Capture both pawns.", "collect")]),
    ("Chess pieces", "The pawn", "It moves forward only", "P", "Pawns walk straight but capture diagonally.",
     [("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "Move the pawn forward.", {"e2e3", "e2e4"}),
      ("8/8/8/8/2p5/3p4/4P3/8 w - - 0 1", "Capture both pawns.", "collect")]),
    ("Fundamentals", "Capture", "Take the enemy pieces", "q", "Look for undefended and more valuable pieces.",
     [("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", "Win the queen.", {"d1d5"}),
      ("4k3/8/8/3r1b2/4P3/8/8/4K3 w - - 0 1", "Take the more valuable piece.", {"e4d5"})]),
    ("Fundamentals", "Protection", "Keep your pieces safe", "p", "Before every move, ask what your opponent attacks.",
     [("4k3/8/8/8/3r4/8/8/3NK3 w - - 0 1", "Your knight is attacked. Make it safe.", "safe"),
      ("4k3/8/5n2/8/4P3/8/8/4K3 w - - 0 1", "Your pawn is attacked. Make it safe.", "safe")]),
    ("Rules", "Check", "The king is under attack", "k", "In check you must move the king, block, or capture the attacker.",
     [("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "Give a safe check.", "check"),
      ("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1", "Get out of check by capturing.", {"e1e2"})]),
    ("Rules", "Castling", "King and rook together", "K", "No castling if either piece has moved, or through or out of check.",
     [("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq - 0 1", "Castle kingside.", {"e1g1"}),
      ("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq - 0 1", "Castle queenside.", {"e1c1"})]),
    ("Rules", "En passant", "A special pawn capture", "P", "Only immediately after an enemy pawn jumps two squares past yours.",
     [("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "Black just played d7-d5. Capture en passant.", {"e5d6"})]),
    ("Rules", "Promotion", "A pawn reaches the end", "Q", "The pawn can become a queen, rook, bishop or knight. Here it becomes a queen.",
     [("8/P6k/8/8/8/8/8/4K3 w - - 0 1", "Promote your pawn.", {"a7a8q"})]),
    ("Rules", "Stalemate", "Don't throw away a win", "k", "No legal move and no check is a draw.",
     [("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "Checkmate, and avoid stalemate!", "mate")]),
    ("Principles", "The centre", "Claim space early", "P", "Central pawns give your pieces room.",
     [(chess.STARTING_FEN, "Make a strong first move.", {"e2e4", "d2d4"})]),
    ("Principles", "Development", "Bring your pieces out", "N", "Knights and bishops first. Don't rush the queen.",
     [("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "Develop a minor piece.",
       {"g1f3", "b1c3", "f1c4", "f1b5"})]),
    ("Principles", "King safety", "Castle in good time", "K", "An uncastled king in an open centre is a target.",
     [("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 6 5", "Make your king safe.", {"e1g1"})]),
    ("Principles", "Open files", "Activate your rooks", "R", "Rooks belong on files without pawns.",
     [("4k3/pp3ppp/8/8/8/8/PP3PPP/R3K3 w Q - 0 1", "Put your rook on an open file.", {"a1d1", "a1c1", "e1c1"})]),
    ("Tactics", "Fork", "Attack two at once", "n", "Knights are great at forks.",
     [("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "Fork the king and rook, then take the rook.",
       ("d5c7", "e8d7", "c7a8"))]),
    ("Tactics", "Pin", "It cannot move away", "b", "A pinned piece shields something more valuable.",
     [("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", "Pin the knight to the king.", {"f1b5"})]),
    ("Tactics", "Skewer", "Move, and lose what is behind", "r", "Attack the big piece so that the one behind falls.",
     [("4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1", "Skewer the king and queen, then take the queen.",
       ("a1e1", "e5f6", "e1e8"))]),
    ('Tactics', 'Discovered attack', 'Unveil a hidden piece', 'b',
     'Move one piece to open the line of another.',
     [('3q3k/6p1/8/8/3B4/8/8/3R3K w - - 0 1', 'Give check and uncover your rook.', ('d4g7', 'h8g7', 'd1d8'))]),
    ('Tactics', 'Double check', 'Two checks at once', 'b',
     'Against a double check the king must move.',
     [('4k3/8/8/1q6/4B3/8/8/4R1K1 w - - 0 1', 'Check with two pieces and hit the queen.', ('e4c6', 'e8f7', 'c6b5'))]),
    ('Tactics', 'Remove the defender', 'Take the guard first', 'b',
     'Find what protects your target and remove it.',
     [('6k1/1p6/2n5/1B6/3b4/8/5P2/3R2K1 w - - 0 1', 'Remove the guard, then collect the bishop.', ('b5c6', 'b7c6', 'd1d4'))]),
    ('Tactics', 'Deflection', 'Drag the defender away', 'r',
     'A defender with a more urgent job has to leave.',
     [('3r2k1/5ppp/8/3q4/8/7P/5PP1/3RR1K1 w - - 0 1', 'Deflect the rook and win the queen.', ('d1d5', 'd8d5', 'e1e8'))]),
    ('Tactics', 'Decoy', 'Lure the king to a bad square', 'n',
     'A sacrifice can pull a piece exactly where you want it.',
     [('3q2k1/5pp1/8/6N1/8/8/8/6KR w - - 0 1', 'Lure the king, then fork it.', ('h1h8', 'g8h8', 'g5f7'))]),
    ("Checkmate", "Back rank", "Trapped by own pawns", "r", "Give your own king an escape square in real games.",
     [("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "Mate in one.", "mate")]),
    ("Checkmate", "Queen and king", "The basic mate", "q", "Your king helps the queen.",
     [("7k/8/6K1/8/8/8/Q7/8 w - - 0 1", "Mate in one.", "mate")]),
    ("Checkmate", "Rooks", "Cut off and finish", "r", "One piece cuts off a rank, the other gives mate.",
     [("7k/8/6K1/8/8/8/8/R7 w - - 0 1", "Mate with king and rook.", "mate"),
      ("4k3/1R6/8/8/8/8/8/R5K1 w - - 0 1", "Mate with two rooks.", "mate")]),
    ("Checkmate", "Famous patterns", "Scholar's and smothered mate", "n", "Learn them to use them, and to stop them.",
     [("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", "Mate in one.", "mate"),
      ("6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", "Deliver a smothered mate.", "mate")]),
    ('Checkmate', "Fool's mate", 'The fastest mate', 'q',
     "Weakening the king's diagonal can be fatal.",
     [('rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2', 'You play Black. Mate in one.', 'mate')]),
    ('Checkmate', 'Kiss of death', 'Queen next to the king', 'q',
     'The queen needs a supporter so the king cannot take her.',
     [('5rk1/6p1/6P1/7Q/8/8/8/6K1 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Arabian mate', 'Rook and knight', 'n',
     'The knight guards the rook and the escape square.',
     [('7k/1R6/5N2/8/8/8/8/6K1 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', "Anastasia's mate", 'Knight and rook trap', 'n',
     'The knight takes the flight squares, the rook takes the file.',
     [('8/4N1pk/8/8/8/8/1K6/3R4 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', "Boden's mate", 'Crossing bishops', 'b',
     'Two bishops on crossing diagonals.',
     [('2kr4/3p4/8/8/5B2/8/8/4KB2 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Epaulette mate', 'Own rooks in the way', 'q',
     'Pieces beside the king can block its escape.',
     [('3rkr2/8/8/8/2Q5/8/8/4K3 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Dovetail mate', 'A diagonal queen', 'q',
     "The king's own pieces cover the two squares the queen cannot.",
     [('3r4/3kr3/8/1P6/8/8/8/2Q3K1 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Two bishops', 'Bishop pair mate', 'b',
     'Drive the king into the corner with your king and both bishops.',
     [('7k/8/6K1/8/2B5/8/8/2B5 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Bishop and knight', 'The hardest basic mate', 'b',
     "Mate happens in a corner of the bishop's colour.",
     [('k7/3N4/1K6/8/8/8/8/5B2 w - - 0 1', 'Mate in one.', 'mate')]),
    ('Checkmate', 'Mate in two', 'Sacrifice to finish', 'q',
     'Look at forcing checks first, even sacrifices.',
     [('3r2k1/5ppp/8/8/8/8/4QPPP/4R1K1 w - - 0 1', 'Mate in two on the back rank.', ('e2e8', 'd8e8', 'e1e8')),
      ('5r1k/6pp/7N/8/2Q5/8/8/6K1 w - - 0 1', 'Mate in two: smothered mate.', ('c4g8', 'f8g8', 'h6f7'))]),
]


def lesson_step(board, mv, goal):
    """Play `mv` on `board`. Returns "done", "more" (collect goal) or "wrong" (then undone)."""
    me = board.turn
    if isinstance(goal, tuple):
        ply = len(board.move_stack)
        if mv.uci() != goal[ply]:
            return "wrong"
        board.push(mv)
        if ply + 1 == len(goal):
            return "done"
        board.push_uci(goal[ply + 1])  # the opponent's reply
        return "more"
    board.push(mv)
    if goal == "collect":
        board.turn, board.ep_square = me, None  # the targets never move
        return "more" if board.pieces(chess.PAWN, not me) else "done"
    ok = (board.is_checkmate() if goal == "mate" else not loose_pieces(board, me) if goal == "safe"
          else board.is_check() and not loose_pieces(board, me) if goal == "check" else mv.uci() in goal)
    if ok:
        return "done"
    board.pop()
    return "wrong"


# ---------------------------------------------------------------- interactive repertoire map (tree view)
MAP_W, MAP_H, MAP_GAP, MAP_LEVEL = 150, 70, 16, 112
MAP_LIMIT = 1500  # most moves followed, so a huge library cannot freeze the window


def repertoire_tree(book, white):
    """book {position: [moves]} -> root node. Moves without a choice are merged into one node."""
    seen, used = set(), [0]

    def build(board, path, sans):
        node = {"path": path, "sans": sans, "kids": [], "clash": False, "again": False}
        while True:
            k = key(board)
            moves = [m for m in book.get(k, ()) if m in board.legal_moves]
            if moves and (k in seen or used[0] >= MAP_LIMIT):
                node["again"], moves = k in seen, []  # reached by another move order: drawn there
            if not moves:
                break
            seen.add(k)
            used[0] += len(moves)
            steps = []
            for m in moves:
                label = f"{board.fullmove_number}{'.' if board.turn else '...'} {board.san(m)}"
                steps.append((m, label))
            if len(moves) == 1 and node["path"]:
                board.push(moves[0])
                node["path"] = node["path"] + [moves[0].uci()]
                node["sans"] = node["sans"] + [steps[0][1]]
                continue
            node["clash"] = len(moves) > 1 and (board.turn == chess.WHITE) == white
            for m, label in steps:
                child = board.copy()
                child.push(m)
                node["kids"].append(build(child, node["path"] + [m.uci()], [label]))
            break
        node["leaves"] = sum(c["leaves"] for c in node["kids"]) or 1
        return node
    return build(chess.Board(), [], []), used[0] >= MAP_LIMIT


class RepertoireMap(QDialog):
    """The whole repertoire as a tree: drag to pan, wheel to zoom, click a node to preview it."""

    def __init__(self, main):
        from PySide6.QtWidgets import QGraphicsScene, QGraphicsView
        super().__init__(main)
        self.main, self.node, self.closed, self.boxes = main, None, set(), {}
        self.setWindowTitle("Repertoire Map")
        self.resize(1180, 720)
        self.source = QComboBox()
        if main.book:
            self.source.addItem(tr(f"Sedang dimuat: {Path(str(main.rep)).stem}"), "loaded")
        for nm in sorted(main.custom, key=str.lower):
            self.source.addItem(nm, "custom:" + nm)
        if main.draft:
            self.source.addItem(tr("Cabang belum disimpan"), "draft")
        self.count, self.info = QLabel(), QLabel()
        self.info.setWordWrap(True)
        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setDragMode(QGraphicsView.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.view.setBackgroundBrush(QColor(T()["bg"]))
        self.view.viewport().installEventFilter(self)
        self.board = BoardWidget(chess.Board())
        self.board.setFixedSize(300, 300)
        self.board.locked = True
        self.go_btn = QPushButton("Buka di Analysis Studio", objectName="primary")
        self.fold_btn = QPushButton("Buka / tutup cabang")
        top, body, side = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        top.addWidget(self.source, 1)
        top.addWidget(self.count)
        for label, fn in (("Pas layar", self.fit), ("Buka semua", self.open_all), ("Ringkas", self.compact)):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            top.addWidget(b)
        for w in (self.board, self.info, self.fold_btn, self.go_btn):
            side.addWidget(w)
        side.addStretch(1)
        body.addWidget(self.view, 1)
        body.addLayout(side)
        v = QVBoxLayout(self)
        v.addLayout(top)
        v.addLayout(body, 1)
        self.source.currentIndexChanged.connect(lambda _i: self.load())
        self.fold_btn.clicked.connect(lambda _=False: self.node and self.toggle(self.node))
        self.go_btn.clicked.connect(lambda _=False: self.open_node())
        self.load()

    def load(self):
        m, src = self.main, self.source.currentData() or ""
        side, book = m.side.currentText(), m.book
        if src.startswith("custom:"):
            r = m.custom[src[7:]]
            side, book = r["side"], m._book_from_lines(r["lines"])
        elif src == "draft":
            book = m._book_from_lines(m.draft)
        self.white = side == "White"
        self.root, cut = repertoire_tree(book or {}, self.white)
        total = self.root["leaves"] if self.root["kids"] or self.root["path"] else 0
        self.count.setText(f"{total} lines \u00b7 {side}" + (" \u00b7 dipotong (terlalu besar)" if cut else ""))
        self.compact()

    def walk(self, node, depth=0):
        yield node, depth
        for c in node["kids"]:
            yield from self.walk(c, depth + 1)

    def compact(self):
        big = sum(1 for _ in self.walk(self.root)) > 60
        self.closed = {tuple(n["path"]) for n, d in self.walk(self.root) if big and d >= 2 and n["kids"]}
        self.draw(None)
        self.fit()

    def open_all(self):
        self.closed = set()
        self.draw(self.node)
        self.fit()

    def toggle(self, node):
        if node["kids"]:
            self.closed ^= {tuple(node["path"])}
            self.draw(node)

    def fit(self):
        r = self.scene.itemsBoundingRect().adjusted(-30, -30, 30, 30)
        self.scene.setSceneRect(r)
        self.view.resetTransform()
        scale = min(self.view.viewport().width() / r.width(), self.view.viewport().height() / r.height())
        scale = max(0.45, min(scale, 1.0))  # never so small that the moves cannot be read
        self.view.scale(scale, scale)
        self.view.centerOn(r.center().x(), r.top())

    def eventFilter(self, obj, e):
        if obj is self.view.viewport() and e.type() == QEvent.Wheel:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            if 0.15 < self.view.transform().m11() * f < 3:
                self.view.scale(f, f)
            return True
        return super().eventFilter(obj, e)

    def draw(self, keep):
        from PySide6.QtWidgets import QGraphicsRectItem
        dlg, t = self, T()

        class Box(QGraphicsRectItem):
            def __init__(self, node):
                super().__init__(0, 0, MAP_W, MAP_H)
                self.node = node
                self.setCursor(Qt.PointingHandCursor)

            def mousePressEvent(self, e):
                dlg.select(self.node)
                e.accept()

            def mouseDoubleClickEvent(self, e):  # redraw later: this item gets deleted
                QTimer.singleShot(0, lambda n=self.node: dlg.toggle(n))

        self.scene.clear()
        self.boxes, self.node = {}, None
        here = [x.uci() for x in self.main.board.move_stack]
        slot = [0]

        def place(node, depth):
            folded = tuple(node["path"]) in self.closed
            xs = [] if folded else [place(c, depth + 1) for c in node["kids"]]
            if xs:
                x = (xs[0] + xs[-1]) / 2
            else:
                x, slot[0] = slot[0] * (MAP_W + MAP_GAP), slot[0] + 1
            y = depth * MAP_LEVEL
            box = Box(node)
            box.setPos(x, y)
            on_board = bool(node["path"]) and here[:len(node["path"])] == node["path"]
            box.setBrush(QColor(t["card"]))
            box.setPen(QPen(QColor(t["warn"] if node["clash"] else t["gold"] if on_board else t["border"]), 2))
            sans = node["sans"]
            rows = ["  ".join(sans[i:i + 2]) for i in range(0, len(sans), 2)] or [tr("Posisi awal")]
            if len(rows) > 2:
                rows = [rows[0], f"\u2026 {rows[-1]}"]
            if node["kids"]:
                rows.append(f"{'+ ' if folded else ''}{node['leaves']} lines")
            elif node["again"]:
                rows.append(tr("\u21aa transposisi"))
            text = self.scene.addSimpleText("\n".join(rows))
            text.setBrush(QColor(t["text"]))
            text.setParentItem(box)
            text.setAcceptedMouseButtons(Qt.NoButton)
            r = text.boundingRect()
            text.setPos((MAP_W - r.width()) / 2, (MAP_H - r.height()) / 2)
            self.scene.addItem(box)
            self.boxes[tuple(node["path"])] = box
            mid = y + (MAP_H + MAP_LEVEL) / 2
            for cx in xs:
                link = QPainterPath(QPointF(x + MAP_W / 2, y + MAP_H))
                for pt in ((x + MAP_W / 2, mid), (cx + MAP_W / 2, mid), (cx + MAP_W / 2, y + MAP_LEVEL)):
                    link.lineTo(*pt)
                self.scene.addPath(link, QPen(QColor(t["gold"]), 1))
            return x

        place(self.root, 0)
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30, -30, 30, 30))
        self.select(keep or self.root)

    def select(self, node):
        old = self.boxes.get(tuple(self.node["path"])) if self.node else None
        if old:
            pen = old.pen()
            pen.setWidth(2)
            old.setPen(pen)
        self.node = node
        box = self.boxes.get(tuple(node["path"]))
        if box:
            pen = box.pen()
            pen.setWidth(5)
            box.setPen(pen)
        b, name = chess.Board(), None
        for u in node["path"]:
            b.push_uci(u)
            name = self.main.name_of(key(b)) or name
        self.board.board.set_fen(b.fen())
        self.board.flipped = not self.white
        self.board.clear_view(chess.Move.from_uci(node["path"][-1]) if node["path"] else None)
        warn = ("<br><br>Ada lebih dari satu jawabanmu di posisi ini. Sebaiknya pilih satu."
                if node["clash"] else "")
        self.info.setText(f"<b>{html.escape(name or tr('Tanpa nama'))}</b><br>"
                          f"{html.escape(self.main._line_san(node['path']) or tr('Posisi awal'))}{warn}")
        self.info.setFixedWidth(300)
        self.fold_btn.setEnabled(bool(node["kids"]))

    def open_node(self):
        m, src, path = self.main, self.source.currentData() or "", list(self.node["path"])
        self.accept()
        if src.startswith("custom:"):
            m.train_custom(src[7:], explore=True)
        m.show_work("Explore")
        m.side.setCurrentText("White" if self.white else "Black")
        m.explore_start()
        for u in path:
            m.board.push_uci(u)
        m._nav_done()
        m._mark_nav()


# ---------------------------------------------------------------- floating guide for building a repertoire
# controls lit (and clickable) in each step; the arrow points at the first one
GUIDE_TARGETS = (("side",), ("board",), ("back", "board"), ("board", "back", "forward"), ("save", "board", "back"))
GUIDE_TEXT = {
    ("Nara", "id"): (
        ("Pilih sisimu dulu", "Halo! Sebelum mulai, kamu mau main Putih atau Hitam? Pilih di sini, biar papannya menghadap ke kamu."),
        ("Mainkan line utamamu", "Sekarang mainkan langkah yang paling terasa nyaman, untukmu dan untuk lawan. Pelan-pelan saja, 5 sampai 8 langkah sudah bagus."),
        ("Mundur ke persimpangan", "Kepikiran balasan lawan yang lain? Mundur pakai tombol ini sampai titik cabangnya. Tenang, line tadi sudah aku ingat."),
        ("Coba cabang barunya", "Mainkan alternatifnya. Ulangi mundur dan maju sesukamu. Dahulukan balasan yang sering bikin kamu bingung."),
        ("Simpan sekaligus", "Kalau sudah, tekan tombol ini. Hilangkan centang pada yang cuma iseng, beri nama, lalu simpan. Selesai, siap dilatih!")),
    ("Tama", "id"): (
        ("Pilih warnamu!", "Putih atau Hitam? Tentuin dulu, semua jurusmu disusun dari sisi itu."),
        ("Jurus utama", "Mainin line andalanmu buat dua sisi. Rebut pusat, keluarin perwira, amankan raja!"),
        ("Balik ke cabang", "Mundur ke titik lawan punya pilihan lain. Tenang, line tadi udah kesimpan."),
        ("Hajar alternatifnya", "Masukin balasan lawan yang bahaya. Di tiap giliranmu pilih satu jawaban aja, biar hafalanmu kompak."),
        ("Simpan, gas latihan", "Buang centang di yang coba-coba, kasih nama, simpan. Beres!")),
    ("Nara", "en"): (
        ("Pick your side", "Hi! Before we start, will you play White or Black? Choose here so the board faces you."),
        ("Play your main line", "Now play the moves that feel right, for you and your opponent. Take it easy, 5 to 8 moves is great."),
        ("Step back to the fork", "Thinking of another reply? Step back with this button. Don't worry, I remember the line you just played."),
        ("Try the new branch", "Play the alternative. Go back and forth as you like, starting with the replies that confuse you."),
        ("Save them together", "Done? Press this, untick the experiments, give it a name and save. Ready to train!")),
    ("Tama", "en"): (
        ("Pick your colour!", "White or Black? Call it, every line gets built from that side."),
        ("Your main weapon", "Play your favourite line for both sides. Grab the centre, develop, tuck the king!"),
        ("Back to the fork", "Rewind to where they had another choice. Relax, that line is saved."),
        ("Crush the alternatives", "Add their dangerous replies. One answer per turn of yours, so your memory stays clean."),
        ("Save and train", "Untick the experiments, name it, save. Done!")),
}


def branch_summary(lines, white):
    """(one-line summary, [(moves so far, [my answers])]) of the branches about to be saved."""
    first, mine = {}, {}
    for line in lines:
        b = chess.Board()
        for i, u in enumerate(line):
            move = chess.Move.from_uci(u)
            if (b.turn == chess.WHITE) == white:
                path, answers = mine.setdefault(b.epd(), (line[:i], {}))
                answers[u] = True
            if i == 1:
                first.setdefault(line[0], {})[u] = True
            b.push(move)
    text = f"{len(lines)} branch(es)"
    if white:
        for u, replies in first.items():
            if len(replies) > 1:
                text += f", {len(replies)} replies to 1.{chess.Board().san(chess.Move.from_uci(u))}"
    elif first:
        text += f", against {len(first)} first move(s) by White"
    return text, [(path, list(answers)) for path, answers in mine.values() if len(answers) > 1]


class BuildGuide(QWidget):
    """Dims the window, lights up one control at a time and points a floating coach card at it."""

    def __init__(self, main, targets):
        super().__init__(main)
        self.main, self.targets, self.step = main, targets, 0
        self.holes, self.tip = [], ""
        cfg = main.cfg
        coach = str(cfg.value("guide_coach", cfg.value("coach", "Nara")))
        self.coach = coach if coach in COACHES else "Nara"
        self.lang = bahasa.LANG
        self.dark = str(cfg.value("guide_dark", "1")) == "1"
        self.hole = QRect()
        self.card = QFrame(self, objectName="guideCard")
        self.card.setFixedWidth(360)
        v = QVBoxLayout(self.card)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)
        head, foot = QHBoxLayout(), QHBoxLayout()
        self.face, self.who, self.title, self.body, self.count = (QLabel() for _ in range(5))
        self.face.setFixedSize(40, 40)
        self.face.setScaledContents(True)
        self.pick = QComboBox()
        self.pick.addItems(list(COACHES))
        self.pick.setCurrentText(self.coach)
        self.light = QPushButton()
        head.addWidget(self.face)
        head.addWidget(self.who, 1)
        head.addWidget(self.pick)
        head.addWidget(self.light)
        self.body.setWordWrap(True)
        self.title.setWordWrap(True)
        self.never = QCheckBox("Jangan tampilkan lagi" if self.lang == "id" else "Don't show again")
        self.back = QPushButton("Kembali" if self.lang == "id" else "Back")
        self.next, close = QPushButton(), QPushButton("Tutup" if self.lang == "id" else "Close")
        foot.addWidget(self.count, 1)
        for w in (close, self.back, self.next):
            foot.addWidget(w)
        v.addLayout(head)
        v.addWidget(self.title)
        v.addWidget(self.body)
        v.addWidget(self.never)
        v.addLayout(foot)
        self.pick.currentTextChanged.connect(self.set_coach)
        self.light.clicked.connect(lambda _=False: self.toggle_light())
        self.back.clicked.connect(lambda _=False: self.go(-1))
        self.next.clicked.connect(lambda _=False: self.go(1))
        close.clicked.connect(lambda _=False: self.finish())
        esc = QShortcut(QKeySequence(Qt.Key_Escape), self)
        esc.activated.connect(self.finish)
        main.installEventFilter(self)
        self.setGeometry(main.rect())
        self.show()
        self.raise_()
        self.mark_start()
        self.render_step()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.watch)
        self.timer.start(250)

    def mark_start(self):
        """What the window looked like when this step began, to notice when the step is done."""
        m = self.main
        self.begin = (m.side.currentText(), len(m.board.move_stack), len(m.draft))

    def done_step(self):
        m, (side, ply, branches) = self.main, self.begin
        now = len(m.board.move_stack)
        return (m.side.currentText() != side if self.step == 0 else
                now >= 6 > ply if self.step == 1 else
                now < ply if self.step == 2 else
                len(m.draft) > branches if self.step == 3 else False)

    def watch(self):
        modal = QApplication.activeModalWidget()
        if modal is not None or self.main.mode.currentText() != "Explore":
            return self.finish()  # the save window is open, or the user moved on
        if self.done_step():
            return self.go(1)
        tip = self.position_tip()
        if tip != self.tip:
            self.render_step()
        else:
            self.place()  # follows layout changes

    def position_tip(self):
        """What the coach can say about the position on the board right now."""
        if self.step not in (1, 2, 3):
            return ""
        m, b = self.main, self.main.board
        out, idn = [], self.lang == "id"
        name = m.name_of(key(b))
        if name:
            out.append(("Pembukaan: " if idn else "Opening: ") + name)
        if (b.turn == chess.WHITE) != (m.side.currentText() == "White"):
            line = [x.uci() for x in b.move_stack]
            n = len(line)
            ready = {x[n] for x in m.draft if len(x) > n and x[:n] == line}
            ready |= {x.uci() for x in m.book.get(key(b), [])}
            missing = sorted(((share, u) for u, share in m.xp_shares(b).items() if u not in ready and share >= 10),
                             reverse=True)[:2]
            if missing:
                moves = ", ".join(f"{b.san(chess.Move.from_uci(u))} ({share:.0f}%)" for share, u in missing)
                out.append(("Balasan populer yang belum disiapkan: " if idn else
                            "Popular replies not prepared yet: ") + moves)
        return "\n".join(out)

    def set_coach(self, name):
        self.coach = name
        self.main.cfg.setValue("guide_coach", name)
        self.render_step()

    def toggle_light(self):
        self.dark = not self.dark
        self.main.cfg.setValue("guide_dark", "1" if self.dark else "0")
        self.render_step()

    def go(self, delta):
        if self.step + delta >= len(GUIDE_TARGETS):
            return self.finish()
        self.step = max(self.step + delta, 0)
        self.mark_start()
        self.render_step()

    def finish(self):
        self.timer.stop()
        if self.never.isChecked():
            self.main.cfg.setValue("build_guide_off", "1")
        self.main.removeEventFilter(self)
        self.main._guide = None
        self.hide()
        self.deleteLater()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(self.main.rect())
            self.place()
        return False

    def render_step(self):
        bg, fg, soft, line = (("#1c1815", "#f3ead9", "#2b2520", "#c9a45c") if self.dark else
                              ("#fbf6ec", "#2b2119", "#efe5d2", "#9a7428"))
        self.card.setStyleSheet(
            f"QFrame#guideCard {{ background: {bg}; border: 2px solid {line}; border-radius: 14px; }}"
            f"QLabel, QCheckBox {{ color: {fg}; background: transparent; }}"
            f"QPushButton, QComboBox {{ color: {fg}; background: {soft}; border: 1px solid {line}; "
            "border-radius: 6px; padding: 4px 10px; }")
        self.face.setPixmap(_asset(f"COACH_{self.coach.upper()}_B64"))
        self.who.setText(f"<b>Coach {self.coach}</b>")
        title, body = GUIDE_TEXT[(self.coach, self.lang)][self.step]
        self.title.setText(f"<span style='font-size:13pt; color:{line}'><b>{html.escape(title)}</b></span>")
        self.tip = self.position_tip()
        more = f"<br><br><i>{html.escape(self.tip).replace(chr(10), '<br>')}</i>" if self.tip else ""
        self.body.setText(html.escape(body) + more)
        self.light.setText("\u2600" if self.dark else "\u263E")
        self.light.setToolTip("Light / dark")
        self.count.setText(f"{self.step + 1} / {len(GUIDE_TARGETS)}")
        self.back.setEnabled(self.step > 0)
        last = self.step == len(GUIDE_TARGETS) - 1
        self.next.setText(("Mulai" if self.lang == "id" else "Start") if last else
                          ("Lanjut" if self.lang == "id" else "Next"))
        self.place()

    def place(self):
        """Put the card beside the main control without covering any lit one."""
        holes = []
        for name in GUIDE_TARGETS[self.step]:
            w = self.targets.get(name)
            w = w() if callable(w) else w
            if w is not None and w.isVisible():
                holes.append(QRect(w.mapTo(self.main, w.rect().topLeft()), w.size()).adjusted(-6, -6, 6, 6))
        self.holes = holes
        cw, gap = self.card.width(), 56
        ch = max(self.card.sizeHint().height(), self.card.layout().heightForWidth(cw))
        self.card.resize(cw, ch)
        spots = []
        if holes:
            h = holes[0]
            cx, cy = h.center().x() - cw // 2, h.center().y() - ch // 2
            spots = [(h.right() + gap, cy), (h.left() - gap - cw, cy), (cx, h.bottom() + gap), (cx, h.top() - gap - ch),
                     (self.width() - cw - 16, 16), (self.width() - cw - 16, self.height() - ch - 16)]
        x, y = (self.width() - cw) // 2, (self.height() - ch) // 2
        for sx, sy in spots:
            sx, sy = max(8, min(sx, self.width() - cw - 8)), max(8, min(sy, self.height() - ch - 8))
            if not any(QRect(sx, sy, cw, ch).intersects(r) for r in holes):
                x, y = sx, sy
                break
        self.card.move(x, y)
        area = QRegion(self.rect())  # cut the lit controls out, so that they can be clicked
        for r in holes:
            area = area.subtracted(QRegion(r.adjusted(2, 2, -2, -2)))
        self.setMask(area.united(QRegion(self.card.geometry())))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        for r in self.holes:
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(r), 10, 10)
            shade = shade.subtracted(hole)
        p.fillPath(shade, QColor(0, 0, 0, 185))
        if not self.holes:
            return
        gold = QColor("#e8c46a")
        for grow, alpha in ((6, 40), (3, 90), (0, 255)):  # soft glow around the main control
            pen = QColor(gold)
            pen.setAlpha(alpha)
            p.setPen(QPen(pen, 2))
            p.drawRoundedRect(QRectF(self.holes[0].adjusted(-grow, -grow, grow, grow)), 10 + grow, 10 + grow)
        card, hole = QRectF(self.card.geometry()), QRectF(self.holes[0])

        def nearest(r, pt):
            return QPointF(min(max(pt.x(), r.left()), r.right()), min(max(pt.y(), r.top()), r.bottom()))
        start = nearest(card, hole.center())
        end = nearest(hole.adjusted(-8, -8, 8, 8), start)
        dx, dy = end.x() - start.x(), end.y() - start.y()
        length = math.hypot(dx, dy)
        if length < 14 or card.intersects(hole):
            return
        ux, uy = dx / length, dy / length
        p.setPen(QPen(gold, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(start, QPointF(end.x() - 12 * ux, end.y() - 12 * uy))
        tip = QPainterPath(end)
        tip.lineTo(end.x() - 16 * ux - 9 * uy, end.y() - 16 * uy + 9 * ux)
        tip.lineTo(end.x() - 16 * ux + 9 * uy, end.y() - 16 * uy - 9 * ux)
        tip.closeSubpath()
        p.fillPath(tip, gold)


class _CoachName:
    """Settings stand-in: the lesson coach follows the main one and saves nothing."""

    def value(self, k, default=None):
        if k == "coach":  # lessons start with a character coach, not Coach A
            return "Nara"
        return default

    def setValue(self, _k, _v):
        pass


PIECE_SHAPES = {  # original 45x45 silhouettes: faceted bodies on a shared stepped plinth
    "p": "M22.5 8 28.5 14 22.5 20 16.5 14Z M17 22H28L26 25 30 34H15L19 25Z",
    "r": "M11 8H16V12H20V8H25V12H29V8H34V17L30 20 32 34H13L15 20 11 17Z",
    "n": "M14 34C14 26 22 25 22 20L13 24 9 19 20 10 21 4 27 9C35 13 36 23 32 34Z",
    "b": "M22.5 4 25 7.5 22.5 11 20 7.5Z M22.5 12C32 19 31 25 26 28L30 34H15L19 28C14 25 13 19 22.5 12Z",
    "q": "M8 12 16 21 17 8 22.5 19 28 8 29 21 37 12 32 34H13Z",
    "k": "M20.5 3H24.5V7H28.5V11H24.5V15H20.5V11H16.5V7H20.5Z M10 20C14 14 20 15 22.5 19C25 15 31 14 35 20L30 34H15Z",
}


def themed_piece_svg(symbol, size=None):
    """The same piece drawing as on the board, in ivory and ebony for the regal themes."""
    svg = chess.svg.piece(chess.Piece.from_symbol(symbol), size=size)
    if regal():
        tones = {"fff": "#f4ead5", "000": "#201713", "ececec": "#e2d3b8"}
        svg = re.sub(r"#(ececec|fff(?:fff)?|000(?:000)?)\b", lambda m: tones.get(m[1], tones.get(m[1][:3])), svg)
    return svg


class LearnPage(QWidget):
    def __init__(self, main):
        super().__init__()
        from PySide6.QtWidgets import QScrollArea, QGridLayout, QStackedWidget
        self.main, self.lesson, self.step, self.ticket = main, None, 0, 0
        self.stack = QStackedWidget()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)  # the lesson board needs the page's top-left corner
        root.addWidget(self.stack)
        area, menu = QScrollArea(), QWidget()
        area.setWidgetResizable(True)
        grid, self.cards = QGridLayout(menu), []
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        row, col, section = 0, 0, None
        for i, (sec, title, _sub, piece, _tip, _ex) in enumerate(LESSONS):
            if sec != section:
                row, col, section = row + 2, 0, sec
                grid.addWidget(QLabel(f"<h2 style='font-family:Palatino Linotype, Georgia, serif; font-weight:400; color:{T()['gold']}'>{sec}</h2>"), row - 1, 0, 1, 2)
            card = QPushButton()
            card.setMinimumHeight(74)
            card.setStyleSheet("text-align:left; padding:8px 16px;")
            card.clicked.connect(lambda _=False, i=i: self.open(i))
            grid.addWidget(card, row, col)
            self.cards.append(card)
            row, col = (row + 1, 0) if col else (row, 1)
        grid.setRowStretch(row + 2, 1)
        area.setWidget(menu)
        self.stack.addWidget(area)

        view = QWidget()
        h = QHBoxLayout(view)
        self.board = chess.Board()
        self.bw = BoardWidget(self.board)
        self.bw.themed = True  # lessons use the app's own piece set
        self.bw.moved.connect(self.on_move)
        side = QVBoxLayout()
        side.setSpacing(12)
        self.title, self.coach = QLabel(), CoachBox(_CoachName())
        self.title.setWordWrap(True)
        self.coach.pick.hide()
        self.who = QComboBox()
        self.who.addItems(list(COACHES))
        self.who.currentTextChanged.connect(self.set_coach)
        for w in (self.who, self.title, self.coach):
            side.addWidget(w)
        side.addStretch(1)
        self.next_btn = QPushButton("Next")
        self.next_btn.setObjectName("primary")
        for b, fn in ((self.next_btn, self.next), (QPushButton("Restart exercise"), self.load),
                      (QPushButton("All lessons"), self.menu)):
            b.clicked.connect(lambda _=False, fn=fn: fn())
            side.addWidget(b)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(BoardSlot(self.main, self.bw))
        side.setContentsMargins(24, 20, 24, 20)
        h.addLayout(side, 1)
        self.stack.addWidget(view)
        self.menu()

    def paint_icons(self):
        t = T()
        for card, lesson in zip(self.cards, LESSONS):
            pm = QPixmap(96, 96)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(QColor(t["gold"]), 3))
            tile = QLinearGradient(0, 0, 96, 96)
            tile.setColorAt(0, QColor(t["accent2"]))
            tile.setColorAt(1, QColor(t["panel"]))
            p.setBrush(QBrush(tile))
            p.drawRoundedRect(QRectF(2, 2, 92, 92), 18, 18)
            QSvgRenderer(themed_piece_svg(lesson[3].upper()).encode()).render(p, QRectF(10, 10, 76, 76))
            p.end()
            card.setIcon(QIcon(pm))
            card.setIconSize(pm.size() / 2)

    def done_set(self):
        return set(str(self.main.cfg.value("learn_done", "")).split("|"))

    def menu(self):
        self.paint_icons()
        done = self.done_set()
        for card, (_s, title, sub, *_rest) in zip(self.cards, LESSONS):
            card.setText(f"{title}{'  \u2713' if title in done else ''}\n{sub}")
        self.stack.setCurrentIndex(0)

    def set_coach(self, name):
        self.coach.pick.setCurrentText(name)
        self.main.persona.pick.setCurrentText(name)
        if self.lesson:
            self.coach.say("info", self.lesson[4], opener=False)

    def open(self, i):
        self.lesson, self.step = LESSONS[i], 0
        name = self.main.persona.pick.currentText()
        if name in COACHES:
            self.who.setCurrentText(name)
            self.coach.pick.setCurrentText(name)
        self.stack.setCurrentIndex(1)
        self.load()

    def load(self):
        fen, task, _goal = self.lesson[5][self.step]
        self.board.set_fen(fen)
        self.ticket += 1  # cancels a reply still waiting from the previous exercise
        self.bw.locked = False
        self.bw.clear_view()
        self.title.setText(f"<h2>{self.lesson[1]}</h2><p>Exercise {self.step + 1} of {len(self.lesson[5])}</p>"
                           f"<h3>{html.escape(task)}</h3>")
        self.next_btn.setEnabled(False)
        self.coach.say("info", self.lesson[4], opener=False)

    def on_move(self, mv):
        goal = self.lesson[5][self.step][2]
        before = self.board.copy()
        self.bw.anim_ms = self.main.bw.anim_ms
        result = lesson_step(self.board, mv, goal)
        if result == "wrong":
            right = isinstance(goal, (tuple, set)) and any(
                chess.Move.from_uci(u).from_square == mv.from_square
                for u in (goal if isinstance(goal, set) else [goal[len(before.move_stack)]]))
            self.bw.sel, self.bw.targets = None, set()
            self.bw.reject(mv, right, self.main.step.value())
            before.push(mv)
            why = ("That is stalemate, only a draw." if before.is_stalemate()
                   else "Not yet. Read the task and try again.")
            self.coach.say("bad", why)
        else:
            reply = self.board.pop() if isinstance(goal, tuple) and result == "more" else None
            anims, fades = move_anims(before, mv)
            self.bw.last, self.bw.wrong = mv, set()
            self.bw.animate(anims, fades)
            self.bw.flash_good(mv.to_square)
            if reply:
                self.bw.locked, ticket = True, self.ticket

                def answer():
                    if ticket == self.ticket:
                        self.bw.play(reply)
                        self.bw.locked = False
                        self.coach.say("good", "Your opponent replied. Now finish it!")
                QTimer.singleShot(self.main.delay.value() + self.bw.anim_left(), self, answer)
            elif result == "more":
                self.coach.say("good", "One target down, keep going!")
            else:
                self.bw.locked = True
                self.next_btn.setEnabled(True)
                last = self.step + 1 == len(self.lesson[5])
                self.coach.say("good", "Lesson complete!" if last else "Press Next for another one.")
                if last:
                    self.main.cfg.setValue("learn_done", "|".join(sorted(self.done_set() | {self.lesson[1]})))
        self.bw.update()

    def next(self):
        if self.step + 1 < len(self.lesson[5]):
            self.step += 1
            self.load()
        else:
            self.menu()


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(S["title"])
        self.cfg = QSettings("Lankeshwara", "RepsTrainer")
        self.book, self.prog, self.engine, self.worker = {}, None, None, None
        self.answered, self.learned, self.mistakes, self.drill = 0, 0, {}, None
        self._lm, self._lm_key = {}, None
        self.workers, self.analysed = set(), set()
        self.tool_pages = {}
        self.engine_lock = threading.Lock()  # one engine job at a time
        self.xp, self.xp_dirty, self._xp_loaded = {}, False, False  # explorer statistics (cached on disk)
        self._net, self._net_q, self._net_block_until, self._net_msg = None, [], 0.0, ""
        self._net_err = ""  # last explorer problem, shown on the Online button
        self._xp_tried = set()
        self.fwd, self.engine_skill, self.engine_pending = [], 21, False
        self._line_memo, self._memo_key, self._names = {}, None, None
        self.ext, self.ext_path = {}, None  # engine analyses (raw, filtered by the settings when read)
        self.ext_loaded, self.ext_dirty = False, False
        self.rep = self.engine_path = ""
        self.board, self.user = chess.Board(), chess.WHITE
        self.cycle, self.spar, self.active = 0, 0, False
        self.failed, self.terminal_said = set(), False
        self.draft = stored_lines(self.cfg.value("draft_lines", "[]"))  # branches explored, not saved yet
        self.custom = read_json(self.custom_path(), {})  # your own repertoires: name -> {id, side, created, lines}
        if not isinstance(self.custom, dict):
            self.custom = {}
        self._sanitize_custom()
        self.notes = read_json(self.notes_path(), {})  # personal per-move notes: "<position>|<uci>" -> text
        if not isinstance(self.notes, dict):
            self.notes = {}
        self.note_ctx, self._note_dirty = None, False
        self._note_timer = QTimer(self)
        self._note_timer.setSingleShot(True)
        self._note_timer.setInterval(700)
        self._note_timer.timeout.connect(self._note_flush)

        # --- centre: mode banner, captured-piece trays around the board, thin eval bar
        self.bw = BoardWidget(self.board)
        self.bw.moved.connect(self.on_user_move)
        self.bar = EvalBar()
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.RichText)
        self.cap_top, self.cap_bot = CapturedBar(self.bw), CapturedBar(self.bw)
        c = QWidget()
        outer = QVBoxLayout(c)
        outer.addWidget(self.banner)
        outer.addWidget(BoardArea(self.bar, self.cap_top, self.bw, self.cap_bot), 1)
        self.eval_graph = EvalGraph()
        self.eval_graph.clicked.connect(self.goto_ply)
        self.eval_graph.hovered.connect(self.on_graph_hover)
        outer.addWidget(self.eval_graph)
        navrow = QHBoxLayout()
        self.nav = []
        for icon, tip, fn in ((QStyle.SP_MediaSkipBackward, "First position (Home)", self.nav_first),
                              (QStyle.SP_MediaSeekBackward, "Back / take back (Left)", self.nav_back),
                              (QStyle.SP_MediaSeekForward, "Forward (Right)", self.nav_fwd),
                              (QStyle.SP_MediaSkipForward, "Last position (End)", self.nav_last)):
            btn = QPushButton()
            btn.setText({QStyle.SP_MediaSkipBackward: "\u23EE", QStyle.SP_MediaSeekBackward: "\u25C0",
                         QStyle.SP_MediaSeekForward: "\u25B6", QStyle.SP_MediaSkipForward: "\u23ED"}[icon])
            btn.setToolTip(tip)
            btn.setObjectName("nav")
            btn.setMinimumHeight(34)
            btn.clicked.connect(fn)
            navrow.addWidget(btn)
            self.nav.append(btn)
        self.persona = CoachBox(self.cfg)
        outer.addWidget(self.persona)
        self.persona.pick.currentTextChanged.connect(lambda _n: self.refresh_note())
        outer.addLayout(navrow)
        self.strip = GameStrip()
        outer.insertWidget(0, self.strip)
        self.left_panel = c  # becomes the left column of the app shell (see below)

        for seq, fn in (("Left", self.nav_back), ("Right", self.nav_fwd), ("Home", self.nav_first),
                        ("End", self.nav_last)):
            QShortcut(QKeySequence(seq), self).activated.connect(
                lambda fn=fn: fn() if not hasattr(self, "pages") or self.pages.currentIndex() == 1 else None)

        # --- docks: repertoire info / move history / UCI telemetry / next-move branches
        self.tree = QTextEdit()
        self.history = QListWidget()
        self.events, self.console = QPlainTextEdit(), QPlainTextEdit()
        for w in (self.tree, self.events, self.console):
            w.setReadOnly(True)
            w.setFont(MONO)
        for w in (self.events, self.console):
            w.setMaximumBlockCount(2000)
        self.history.setFont(MONO)
        self.history.setMouseTracking(True)  # for live eval-bar preview on hover
        self.history.itemClicked.connect(self.on_history_click)
        self.history.itemEntered.connect(self.on_history_hover)
        self.history.viewport().installEventFilter(self)
        box = QWidget()
        bl = QHBoxLayout(box)
        hist_col, rep_col = QVBoxLayout(), QVBoxLayout()
        hist_col.addWidget(QLabel("Move history"))
        hist_col.addWidget(self.history, 1)
        self.note_title = QLabel("Move note")
        self.note_view = QTextEdit()
        self.note_view.setReadOnly(True)
        self.note_edit = QPlainTextEdit()
        self.note_edit.setPlaceholderText("My own note for this move (saved automatically)")
        self.note_edit.setMaximumHeight(78)
        self.note_edit.textChanged.connect(self._note_changed)
        rep_col.addWidget(QLabel("Repertoire status"))
        rep_col.addWidget(self.tree, 3)
        rep_col.addWidget(self.note_title)
        rep_col.addWidget(self.note_view, 2)
        rep_col.addWidget(self.note_edit)
        bl.addLayout(hist_col, 1)  # width ratio  move history : repertoire status = 1 : 4
        bl.addLayout(rep_col, 4)
        self.events.hide()  # the old log box was empty/unused; say() still feeds the status bar
        self.branches = QListWidget()
        self.branches.setFont(MONO)
        self.branches.setMouseTracking(True)  # for live eval-bar preview on hover
        self.branches.itemClicked.connect(self.on_branch)
        self.branches.itemEntered.connect(self.on_branch_hover)
        self.branches.viewport().installEventFilter(self)
        bl.setContentsMargins(12, 12, 12, 12)
        self.right_tabs = QTabWidget()
        self.right_tabs.setMinimumWidth(430)
        self.right_tabs.addTab(box, "Overview")
        self.right_tabs.addTab(self.branches, "Next moves")
        self.otree = QTextBrowser()  # repertoire as move text: played line + branches still reachable from here
        self.otree.setFont(MONO)
        self.otree.setOpenLinks(False)
        self.otree.anchorClicked.connect(self._tree_click)
        self._tree_state, self._tree_memo, self._tree_memo_key, self._tree_plain = None, {}, None, ""
        tpage = QWidget()
        tl = QVBoxLayout(tpage)
        tl.setContentsMargins(0, 6, 0, 0)
        trow = QHBoxLayout()
        b_copy = QPushButton("Copy text")
        b_copy.setObjectName("flat")
        b_copy.clicked.connect(self._tree_copy)
        trow.addWidget(b_copy)
        trow.addStretch(1)
        tl.addLayout(trow)
        tl.addWidget(self.otree, 1)
        self.right_tabs.addTab(tpage, "Opening Tree")
        self.right_tabs.tabBar().setUsesScrollButtons(False)  # no < > arrows next to the tabs
        self.right_tabs.tabBar().setExpanding(False)
        self.right_tabs.addTab(self.console, "Engine")
        self.dock_info = _TabRef(self.right_tabs, box)
        self.dock_branches = _TabRef(self.right_tabs, self.branches)
        self.dock_console = _TabRef(self.right_tabs, box)  # Train / Play show the overview

        # --- toolbars (row 1: mode and actions, row 2: settings)
        self.side, self.mode, self.tmode = QComboBox(), QComboBox(), QComboBox()
        self.side.addItems(["White", "Black"])
        self.mode.addItems(["Train", "Explore", "Play"])
        self.tmode.addItems(["Strict", "Flexible"])
        self.mode.setToolTip("Train: the opponent plays the repertoire against you.\n"
                             "Explore: browse the repertoire freely; moves are shown as arrows.\n"
                             "Play: a normal game against Lankeshwara.")
        self.tmode.setToolTip("Strict: only repertoire moves count.\n"
                              "Flexible: a move within the tolerance of the book move is accepted as a\n"
                              "playable alternative (not scored); a real mistake shows the book move as an arrow.")
        self.plies = QSpinBox(minimum=0, maximum=200, value=80)
        self.ms = QSpinBox(minimum=100, maximum=60000, value=1000, singleStep=100)
        self.tol = QSpinBox(minimum=0, maximum=100, value=15)
        self.delay = QSpinBox(minimum=0, maximum=5000, value=800, singleStep=100)
        self.loop = QCheckBox("Loop")
        self.anim = QSpinBox(minimum=0, maximum=5000, value=ANIM_MS, singleStep=100)
        self.anim.valueChanged.connect(lambda v: setattr(self.bw, "anim_ms", v))
        self.step = QSpinBox(minimum=0, maximum=5000, value=ANIM_MS, singleStep=100)  # back / next stepping speed
        try:
            self.step.setValue(int(self.cfg.value("step_ms_v4", ANIM_MS)))
        except (TypeError, ValueError):
            pass
        self.step.valueChanged.connect(lambda v: self.cfg.setValue("step_ms_v4", v))
        self.skill = QSpinBox(minimum=1, maximum=21, value=21)
        self.skill.setToolTip("Lankeshwara Skill_Level for Play mode (21 = full strength).")
        self.go_btn, rv = QPushButton("\u25B6  Start Cycle"), QPushButton("Reveal Book Move")
        self.go_btn.setObjectName("primary")
        rv.setObjectName("reveal")
        self.go_btn.clicked.connect(self.start)
        rv.clicked.connect(self.reveal)
        self.rv_btn = rv
        self.reset_btn = QPushButton("Reset reps")
        self.reset_btn.setToolTip("Forget the review progress of this repertoire and start its reps again.")
        self.reset_btn.clicked.connect(lambda _=False: self.reset_reps())
        self.save_btn = QPushButton("+  Save Line")
        self.save_btn.clicked.connect(self.save_line_dialog)
        self.help_btn = QPushButton("?  Handbook")
        self.tol_early = QSpinBox(minimum=0, maximum=ENGINE_CACHE_CP, value=int(self.cfg.value("eng_early_cp", 50)))
        self.tol_split = QSpinBox(minimum=0, maximum=100, value=int(self.cfg.value("eng_split_move", 10)))
        self.tol_late = QSpinBox(minimum=0, maximum=ENGINE_CACHE_CP, value=int(self.cfg.value("eng_late_cp", 30)))
        for w in (self.tol_early, self.tol_split, self.tol_late):
            w.valueChanged.connect(lambda _v: self._engine_tol_changed())
        self.xp_source = QComboBox()
        self.xp_source.addItem("Lichess players", "lichess")
        self.xp_source.addItem("Masters (2200+ OTB)", "masters")
        self.xp_source.addItem("My games (Menu > Players)", "me")
        self.xp_source.addItem("Opponent's games (Menu > Players)", "opp")
        self.xp_source.setCurrentIndex(max(self.xp_source.findData(str(self.cfg.value("xp_src", "lichess"))), 0))
        self.xp_lo, self.xp_hi = QComboBox(), QComboBox()
        for lbl, v in (("any", 0), ("1000", 1000), ("1200", 1200), ("1400", 1400), ("1600", 1600), ("1800", 1800),
                       ("2000", 2000), ("2200", 2200), ("2500", 2500)):
            self.xp_lo.addItem(lbl, v)
        for lbl, v in (("999", 0), ("1199", 1000), ("1399", 1200), ("1599", 1400), ("1799", 1600), ("1999", 1800),
                       ("2199", 2000), ("2499", 2200), ("no limit", 2500)):
            self.xp_hi.addItem(lbl, v)
        self.xp_lo.setCurrentIndex(max(self.xp_lo.findData(int(self.cfg.value("xp_lo", self.cfg.value("xp_rating", 1800)))), 0))
        self.xp_hi.setCurrentIndex(max(self.xp_hi.findData(int(self.cfg.value("xp_hi", 2500))), 0))
        on_speeds = str(self.cfg.value("xp_speeds", "blitz,rapid,classical")).split(",")
        self.xp_speed = {sp: QCheckBox(sp.capitalize()) for sp in SPEEDS}
        for sp, cb in self.xp_speed.items():
            cb.setChecked(sp in on_speeds)
            cb.toggled.connect(lambda _c: self._xp_settings_changed())
        self.xp_token = QLineEdit(str(self.cfg.value("xp_token", "")))
        self.xp_token.setEchoMode(QLineEdit.Password)
        self.xp_token.setPlaceholderText("optional personal API token (lichess.org/account/oauth/token)")
        self.xp_token.setToolTip("Only needed if Lichess answers 401/403. Create a free token without any scope. "
                                 "It is stored in this app's settings on your computer.")
        self.opp_freq = QCheckBox("Opponent plays moves by database frequency (Train, outside the book)")
        self.opp_freq.setChecked(str(self.cfg.value("opp_freq", "1")) == "1")
        for w in (self.xp_source, self.xp_lo, self.xp_hi):
            w.currentIndexChanged.connect(lambda _i: self._xp_settings_changed())
        self.xp_token.editingFinished.connect(self._xp_settings_changed)
        self.pl, self._pl_idx = {}, {}  # downloaded player games, their per-position index
        self.opp_freq.toggled.connect(lambda _c: self._xp_settings_changed())
        self.online_btn = QPushButton()
        self.online_btn.setCheckable(True)
        self.online_btn.setChecked(str(self.cfg.value("online", "1")) == "1")
        self.online_btn.toggled.connect(self._online_toggled)
        self.xp_test_btn = QPushButton("Test connection")
        self.xp_test_btn.clicked.connect(lambda _=False: self.xp_test())
        self.xp_setup_btn = QPushButton("Set up Lichess token...")
        self.xp_setup_btn.clicked.connect(lambda _=False: self.open_token_dialog())
        self.xp_link = QLabel('<a href="https://lichess.org/account/oauth/token">Create a free Lichess token '
                              '(leave every scope unchecked)</a>')
        self.xp_link.setOpenExternalLinks(True)
        self._check_token()
        QTimer.singleShot(900, self._first_run_token)  # one-time token tutorial
        self.help_btn.clicked.connect(lambda _=False: self.open_handbook(0))
        for w, tip in ((self.tol_early, "Live engine arrows / opponent moves: every move at most this many cp worse "
                                        "than the best one, up to the move number below."),
                       (self.tol_split, "Last move number that still uses the first tolerance (0 = always the second)."),
                       (self.tol_late, "The tolerance after that move number (narrower = fewer lines)."),
                       (self.save_btn, "Save the current line as a custom repertoire (Ctrl+S). Explore / Play."),
                       (self.help_btn, "What does each mode do? Controls, custom repertoires (F1)."),
                       (rv, "Train: show the repertoire move as an arrow. Counts as a miss."),
                       (self.plies, "Train: engine plies played after the repertoire ends."),
                       (self.ms, "Engine thinking time per position (judging, analysis, Play replies)."),
                       (self.tol, "Flexible Train: a move at most this many centipawns worse than the book "
                                  "move is accepted."),
                       (self.delay, "Pause before the opponent / engine replies (Train and Play)."),
                       (self.anim, "Slide speed of ordinary moves in ms (0 = instant)."),
                       (self.step, "Slide speed of the back / next buttons in ms (0 = instant)."),
                       (self.loop, "Train: start the next cycle automatically.")):
            w.setToolTip(tip)
        self._tb_labels = {}  # widget -> its caption, so captions grey out together with their widget
        self.loop.setText("Repeat cycles automatically")
        self.cmb_theme, self.cmb_board = QComboBox(), QComboBox()
        self.cmb_theme.addItems(list(THEMES))
        self.cmb_board.addItems(list(BOARDS))
        self.cmb_theme.setCurrentText(THEME_NAME)
        self.cmb_board.setCurrentText(BOARD_NAME)
        self.cmb_theme.activated.connect(lambda _i: self._theme_acts[self.cmb_theme.currentText()].trigger())
        self.cmb_board.activated.connect(lambda _i: self._board_acts[self.cmb_board.currentText()].trigger())
        self.dir_label = QLabel()
        self.dir_label.setWordWrap(True)
        dir_btn = QPushButton("Change...")
        dir_btn.clicked.connect(lambda _=False: self.choose_user_dir(self.settings_dlg, after=self._sync_dir_label))
        self.settings_dlg = QDialog(self)
        self.settings_dlg.setWindowTitle("Settings")
        self.settings_dlg.setMinimumWidth(480)
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        who = QLineEdit(str(self.cfg.value("player_name", "")))
        who.setPlaceholderText("Player")
        who.setMaxLength(30)

        def save_name():
            self.cfg.setValue("player_name", who.text().strip())
            if self.home.isVisible():
                self.show_home()

        who.editingFinished.connect(save_name)
        form.addRow("Player name", who)
        form.addRow(QLabel("<b>Look</b>"))
        form.addRow("Colour theme", self.cmb_theme)
        custom = QHBoxLayout()
        custom.setSpacing(10)
        for label, fn in (("Primary colour...", lambda: self._pick_colour("ui_accent", "accent")),
                          ("Highlight colour...", lambda: self._pick_colour("ui_gold", "gold")),
                          ("Reset", self._reset_appearance)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            custom.addWidget(b)
        form.addRow("Your colours", custom)
        fonts = QComboBox()
        fonts.addItem("Theme default", "")
        for name in ("Montserrat", "Segoe UI", "Arial", "Verdana", "Georgia"):
            fonts.addItem(name, name)
        fonts.setCurrentIndex(max(fonts.findData(str(self.cfg.value("ui_font", ""))), 0))
        fonts.activated.connect(lambda _i, c=fonts: self._set_look("ui_font", c.currentData()))
        form.addRow("Font", fonts)
        orn = QCheckBox("Gold header line")
        orn.setChecked(str(self.cfg.value("ui_ornament", "1")) == "1")
        orn.toggled.connect(lambda on: self._set_look("ui_ornament", int(on)))
        form.addRow("Ornament", orn)
        form.addRow("Board style", self.cmb_board)
        form.addRow(QLabel("<b>Training and play</b>"))
        for lbl, w in (("Moves after the book (plies)", self.plies), ("Thinking time per move (ms)", self.ms),
                       ("Mistake tolerance (cp, Flexible)", self.tol), ("Opponent reply delay (ms)", self.delay),
                       ("Move animation (ms)", self.anim), ("Back / next speed (ms)", self.step),
                       ("Engine skill 1-21 (Play)", self.skill)):
            cap = QLabel(lbl)
            self._tb_labels[w] = cap
            form.addRow(cap, w)
        form.addRow("", self.loop)
        form.addRow(QLabel("<b>Engine lines (red arrows, opponent moves)</b>"))
        form.addRow("Tolerance up to the move below (cp)", self.tol_early)
        form.addRow("Last move with that tolerance", self.tol_split)
        form.addRow("Tolerance after it (cp)", self.tol_late)
        form.addRow(QLabel("<b>Online database (Lichess explorer)</b>"))
        form.addRow("Source", self.xp_source)
        form.addRow("Rating of players", self._rating_sliders())
        sr = QHBoxLayout()
        sr.setSpacing(18)
        for cb in self.xp_speed.values():
            sr.addWidget(cb)
        sr.addStretch(1)
        form.addRow("Time controls", sr)
        form.addRow("", self.xp_setup_btn)
        form.addRow("Lichess token", self.xp_token)
        form.addRow("", self.xp_link)
        form.addRow("", self.xp_test_btn)
        form.addRow("", self.opp_freq)
        form.addRow(QLabel("<b>My repertoires</b>"))
        drow = QHBoxLayout()
        drow.addWidget(self.dir_label, 1)
        drow.addWidget(dir_btn)
        form.addRow("Saved in", drow)
        done = QPushButton("Done")
        done.setObjectName("primary")
        done.clicked.connect(self.settings_dlg.hide)
        from PySide6.QtWidgets import QScrollArea
        form.setContentsMargins(4, 4, 14, 8)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        inner, scroll = QWidget(), QScrollArea()
        inner.setLayout(form)
        scroll.setWidget(inner)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.xp_link.setWordWrap(True)
        scroll.setFrameShape(QFrame.NoFrame)
        dv = QVBoxLayout(self.settings_dlg)
        dv.setSpacing(12)
        dv.addWidget(scroll, 1)
        dv.addWidget(done)
        screen = QApplication.primaryScreen().availableGeometry()
        self.settings_dlg.resize(min(820, screen.width() - 40),
                                 min(720, screen.height() - 80))
        self._sync_dir_label()
        self.mode.currentTextChanged.connect(self.on_mode)
        self.side.currentTextChanged.connect(self.on_side)
        self.tmode.currentTextChanged.connect(lambda _t: self.update_banner())
        self.tol.valueChanged.connect(lambda _v: self.update_banner())

        m = self.menuBar().addMenu("&File")
        acts = {}
        for text, fn in (("Opening Families...", self.open_families),
                         ("Opening Library...", self.open_library),
                         ("Custom Repertoires...", self.open_custom),
                         ("My Repertoire Folder...", lambda: self.choose_user_dir(after=self._sync_dir_label)),
                         ("Save Current Line as Custom Rep...", self.save_line_dialog),
                         ("Download Opening Library (one-time)...", self.download_library),
                         ("Load Repertoire (PGN)...", self.pick_rep), ("Select UCI Engine...", self.pick_engine),
                         ("Exit", self.close)):
            a = QAction(text, self)
            a.triggered.connect(fn)
            m.addAction(a)
            acts[text] = a
        self.save_act = acts["Save Current Line as Custom Rep..."]
        self.save_act.setShortcut(QKeySequence("Ctrl+S"))

        self._board_acts, self._theme_acts = {}, {}
        vm = self.menuBar().addMenu("&View")
        for title, items, current, setter in (("Theme", THEMES, THEME_NAME, self.set_theme),
                                              ("Board", BOARDS, BOARD_NAME, self.set_board)):
            sub = vm.addMenu(title)
            grp = QActionGroup(self)
            grp.setExclusive(True)
            for name in items:
                act = QAction(name, self)
                act.setCheckable(True)
                act.setChecked(name == current)
                act.triggered.connect(lambda _=False, n=name, fn=setter: fn(n))
                grp.addAction(act)
                sub.addAction(act)
                if title == "Board":
                    self._board_acts[name] = act
                else:
                    self._theme_acts[name] = act

        self.arrows_act = QAction("Arrows in Train / Play (like Explore)", self)
        self.arrows_act.setCheckable(True)
        self.arrows_act.setChecked(str(self.cfg.value("arrows_all", "1")) == "1")
        self.arrows_act.toggled.connect(self.toggle_arrows)
        vm.addAction(self.arrows_act)
        self.pct_act = QAction("Show move percentages", self)
        self.pct_act.setCheckable(True)
        self.pct_act.setChecked(str(self.cfg.value("show_pct", "1")) == "1")
        self.pct_act.toggled.connect(self._pct_toggled)
        vm.addAction(self.pct_act)
        self.intro_act = QAction("Show intro animation at startup", self)
        self.intro_act.setCheckable(True)
        self.intro_act.setChecked(str(self.cfg.value("intro", "1")) == "1")
        self.intro_act.toggled.connect(lambda on: self.cfg.setValue("intro", int(on)))
        vm.addAction(self.intro_act)
        sm = vm.addMenu("Statistics source")
        sgrp = QActionGroup(self)
        sgrp.setExclusive(True)
        self._src_acts = []
        for i in range(self.xp_source.count()):
            act = QAction(self.xp_source.itemText(i), self)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, i=i: self.xp_source.setCurrentIndex(i))
            sgrp.addAction(act)
            sm.addAction(act)
            self._src_acts.append(act)
        self.xp_source.currentIndexChanged.connect(lambda _i: self._sync_src_acts())
        self._sync_src_acts()
        hm = self.menuBar().addMenu("&Help")
        ha = QAction("Handbook: modes, controls, custom repertoires", self)
        ha.setShortcut(QKeySequence("F1"))
        ha.triggered.connect(lambda _=False: self.open_handbook(0))
        hm.addAction(ha)

        # --- app shell: header (mode / side pills + actions) | board column | tabbed side panel
        self.menuBar().hide()
        self.statusBar().hide()  # feedback now lives in the coach strip under the banner
        for act in (self.save_act, ha):
            self.addAction(act)  # keep Ctrl+S / F1 working while the menu bar is hidden
        vm.setTitle("Appearance")
        main_menu = QMenu(self)
        main_menu.addActions(m.actions())
        main_menu.addSeparator()
        main_menu.addMenu(vm)
        main_menu.addAction(ha)
        tok_act = QAction("Lichess token...", self)
        tok_act.triggered.connect(lambda _=False: self.open_token_dialog())
        main_menu.addAction(tok_act)
        pl_act = QAction("Players (my games / opponent)...", self)
        pl_act.triggered.connect(lambda _=False: self.open_players_dialog())
        main_menu.addAction(pl_act)
        about = QAction("About", self)
        about.triggered.connect(lambda _=False: self.open_handbook(-1))
        main_menu.addAction(about)
        self.menu_btn = QPushButton("Menu  \u25BE")
        self.menu_btn.setObjectName("flat")
        self.menu_btn.setMenu(main_menu)
        self.settings_btn = QPushButton("Settings")
        self.settings_btn.setObjectName("flat")
        self.settings_btn.clicked.connect(lambda _=False: (self.settings_dlg.show(), self.settings_dlg.raise_()))
        self.rv_btn.setText("Hint")
        self.save_btn.setText("Save line")
        self.help_btn.setText("Help")
        for b in (self.save_btn, self.help_btn):
            b.setObjectName("flat")
        self.go_btn.setMinimumHeight(42)
        lp = self.left_panel.layout()
        lp.removeWidget(self.banner)
        ban_row = QHBoxLayout()
        ban_row.addWidget(self.banner, 1)
        ban_row.addWidget(self.go_btn)
        lp.insertLayout(0, ban_row)
        self.coach = QLabel()
        self.coach.setWordWrap(True)
        self.coach.setMinimumHeight(42)
        lp.insertWidget(2, self.coach)  # banner row, board row, [coach], graph, navigation
        self._coach(*getattr(self, "_coach_last", ("Welcome! Pick a mode and an opening, then press the big button.", "info")))
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 10, 18, 10)
        hl.setSpacing(10)
        logo = QLabel()
        tile = logo_tile(88)  # drawn at 2x for sharpness on high-DPI screens
        tile.setDevicePixelRatio(2.0)
        logo.setPixmap(tile)
        ttl = QLabel("<b style='font-size:17px'>LankaH</b><br>Chess Trainer")
        hl.addWidget(logo)
        hl.addWidget(ttl)
        hl.addSpacing(18)
        hl.addWidget(self.pill_group(("Train", "Explore", "Play"), self.mode))
        hl.addSpacing(8)
        hl.addWidget(self.pill_group(("White", "Black"), self.side))
        hl.addSpacing(8)
        self.tmode_box = self.pill_group(("Strict", "Flexible"), self.tmode)
        self.tmode_box.setVisible(self.mode.currentText() == "Train")
        self.mode.currentTextChanged.connect(lambda t: self.tmode_box.setVisible(t == "Train"))
        hl.addWidget(self.tmode_box)
        hl.addStretch(1)
        self.ui_lang = QComboBox(self)  # one switch for the whole app and the coach
        self.ui_lang.addItems(["ID", "EN"])
        self.ui_lang.setCurrentText(bahasa.LANG.upper())
        self.ui_lang.hide()
        self.lang_pill = self.pill_group(("ID", "EN"), self.ui_lang)
        self.ui_lang.currentTextChanged.connect(self.set_language)
        for b in (self.rv_btn, self.reset_btn, self.save_btn, self.help_btn, self.online_btn, self.settings_btn,
                  self.menu_btn):
            hl.addWidget(b)
        shell = QWidget()
        sl = QVBoxLayout(shell)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        sl.addWidget(header)
        body = QHBoxLayout()
        body.setContentsMargins(14, 12, 14, 12)
        body.setSpacing(14)
        body.addWidget(self.left_panel, 5)
        body.addWidget(self.right_tabs, 4)
        sl.addLayout(body, 1)
        self.setCentralWidget(shell)

        self.lib = []
        self.load_library()
        for what, fn in (("rep", self.load_rep), ("engine", self.open_engine)):
            path = self.cfg.value(what)
            if path:
                try:
                    fn(path)
                except Exception as ex:
                    self.say(f"Could not restore saved {what} '{path}': {ex}")
        if not self.engine:  # first run: look for the engine next to the app
            names = (("Lankeshwara-avx2.exe", "Lankeshwara.exe") if sys.platform == "win32"
                     else ("engine/stockfish", "stockfish"))
            if ANDROID:  # Android only runs programs from the APK's native library folder
                libs = [ln.split()[-1] for ln in open("/proc/self/maps") if "/data/app/" in ln and ln.strip().endswith(".so")]
                if libs:
                    names = (str(Path(libs[0]).parent / "libstockfish.so"),)
            for path in (base / name for name in names for base in (HERE, RES)):
                if path.is_file():
                    try:
                        self.open_engine(str(path))
                    except Exception as ex:
                        self.say(f"Could not start {path.name}: {ex}")
                    break
        if not self.lib:
            self.say("Tip: File > Download Opening Library (one-time) to get 3,800+ named openings.")
        self.refresh()
        self.on_mode(self.mode.currentText())
        if str(self.cfg.value("seen_handbook", "0")) != "1":  # first run: explain the modes once
            self.cfg.setValue("seen_handbook", "1")
            QTimer.singleShot(600, lambda: self.open_handbook(0))

    # ------------------------------------------------------------ setup
    def pick_rep(self):
        p, _ = QFileDialog.getOpenFileName(self, "Repertoire", "", "PGN (*.pgn)")
        if p:
            try:
                self.load_rep(p)
            except Exception as ex:
                self.say(f"Could not load repertoire: {ex}")

    def pick_engine(self):
        p, _ = QFileDialog.getOpenFileName(self, "UCI engine", "", "Executable (*.exe)" if sys.platform == "win32" else "")
        if p:
            try:
                self.open_engine(p)
            except Exception as ex:
                self.say(f"Could not start engine: {ex}")

    def load_rep(self, path):
        self.rep, self.book = path, load_book(path)
        self.prog = Progress(__import__("pathlib").Path(path).with_suffix(".progress.json"))
        self.load_ext()
        self.cfg.setValue("rep", path)
        self.say(f"Repertoire loaded: {len(self.book)} positions.")

    def open_engine(self, path):
        self.load_ext()  # the engine cache is needed even without a repertoire
        if self.engine:
            self.engine.quit()
        self.engine = chess.engine.SimpleEngine.popen_uci(path, **NO_WINDOW)
        self.engine.configure({"Hash": 256, "Threads": 2})
        self.engine_path = path
        self.engine_skill = 21
        self.cfg.setValue("engine", path)
        self.say(f"Engine ready: {self.engine.id.get('name', '?')}")

    # ------------------------------------------------------------- where my repertoires live
    def user_dir(self):
        d = str(self.cfg.value("user_dir", "") or "")
        if not d:
            return HERE
        p = Path(d)
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:  # e.g. a USB drive that is not plugged in: fall back instead of losing data
            return HERE

    def custom_path(self):
        return self.user_dir() / "custom_reps.json"

    def notes_path(self):
        return self.user_dir() / "move_notes.json"

    def _custom_hint(self):
        return (f"Your own repertoires and move notes are saved in:\n{self.user_dir()}\n"
                "Build them in Explore mode with Save line (Ctrl+S). You can keep them in any folder "
                "(a USB drive, OneDrive, ...) and recall them later with Change folder.")

    def _sync_dir_label(self):
        if hasattr(self, "dir_label"):
            self.dir_label.setText(str(self.user_dir()))

    def choose_user_dir(self, parent=None, after=None):
        folder = QFileDialog.getExistingDirectory(parent or self, "Folder for my repertoires and notes",
                                                  str(self.user_dir()))
        if folder:
            self.set_user_dir(Path(folder), parent)
            if after:
                after()

    def set_user_dir(self, folder, parent=None):
        """Switch the folder. Whatever is stored there is recalled; your current ones can be copied in."""
        folder.mkdir(parents=True, exist_ok=True)
        there_c = read_json(folder / "custom_reps.json", {})
        there_n = read_json(folder / "move_notes.json", {})
        there_c = there_c if isinstance(there_c, dict) else {}
        there_n = there_n if isinstance(there_n, dict) else {}
        self._note_flush()  # an unsaved note still goes to the old folder
        if self.custom or self.notes:
            ask = QMessageBox.question(
                parent or self, "My repertoire folder",
                "Copy the repertoires and notes you have now into this folder as well?\n\n"
                "Yes = keep both (merged).   No = switch and only use what is already in the folder.",
                QMessageBox.Yes | QMessageBox.No)
            if ask == QMessageBox.Yes:
                for nm, rec in self.custom.items():
                    same = there_c.get(nm)
                    if same is None:
                        there_c[nm] = rec
                    elif same.get("id") != rec.get("id"):  # same name, different repertoire: keep both
                        alt, i = f"{nm} (copy)", 2
                        while alt in there_c:
                            alt, i = f"{nm} (copy {i})", i + 1
                        there_c[alt] = rec
                for k, v in self.notes.items():
                    there_n.setdefault(k, v)
        self.cfg.setValue("user_dir", str(folder))
        self.custom, self.notes = there_c, there_n
        self._sanitize_custom()
        self._store(self.custom_path(), self.custom)
        self._store(self.notes_path(), self.notes)
        self.refresh_note(force=True)
        self.say(f"My repertoire folder: {folder}  ({len(self.custom)} repertoire(s) recalled).")

    # ------------------------------------------------------------- small UI helpers
    def set_language(self, lang):
        self.cfg.setValue("lang", lang.lower())
        bahasa.set_language(QApplication.instance(), lang)
        if hasattr(self, "persona"):
            self.persona.lang.setCurrentText(lang.lower())
        if hasattr(self, "banner"):
            self.update_banner()
        if hasattr(self, "pages"):
            self.refresh_language()

    def refresh_language(self):
        """Redraw pages whose text was composed in the previous language."""
        for name in ("Calendar", "Insights"):  # read-only pages: rebuilt on the next visit
            page = self.tool_pages.get(name)
            if page is not None and page is not self.pages.currentWidget():
                self.drop_page(name)
        learn = getattr(self, "_learn", None)
        if learn:
            learn.coach.coach_a.load(bahasa.LANG)
            learn.coach._labels()
            learn.coach.log = []
            learn.coach.forget()
            if learn.stack.currentIndex() == 0:
                learn.menu()
            else:
                learn.load()
        current = self.pages.currentWidget()
        if current is self.home:
            self.show_home()
        else:
            for name in ("Calendar", "Insights"):
                if current is self.tool_pages.get(name):
                    self.drop_page(name)
                    self.side_nav[name].click()

    def pill_group(self, options, combo):
        """Rounded toggle buttons that drive a (hidden) combo box, which stays the source of truth."""
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        grp = QButtonGroup(box)
        grp.setExclusive(True)
        btns = {}
        for opt in options:
            b = QPushButton(opt)
            b.setCheckable(True)
            b.setProperty("pill", True)
            b.setChecked(combo.currentText() == opt)
            b.clicked.connect(lambda _=False, o=opt: combo.setCurrentText(o))
            grp.addButton(b)
            lay.addWidget(b)
            btns[opt] = b
        combo.currentTextChanged.connect(lambda t: btns[t].setChecked(True) if t in btns else None)
        return box

    def _coach(self, msg, kind):
        """The feedback strip under the banner: replaces the old status bar."""
        self._coach_last = (msg, kind)
        c = getattr(self, "coach", None)
        if c is None:
            return
        t = T()
        col = {"good": t["good"], "bad": t["bad"], "warn": t["warn"], "info": t["accent"]}.get(kind, t["muted"])
        c.setText(msg)
        c.setStyleSheet(f"QLabel {{ background: {t['card']}; color: {t['text']}; border: 1px solid {t['border']}; "
                        f"border-left: 5px solid {col}; border-radius: 10px; padding: 7px 12px; }}")

    def _sync_appearance(self):
        for cmb, val in ((getattr(self, "cmb_theme", None), THEME_NAME), (getattr(self, "cmb_board", None), BOARD_NAME)):
            if cmb is not None:
                cmb.blockSignals(True)
                cmb.setCurrentText(val)
                cmb.blockSignals(False)

    def say(self, msg):
        t = T()
        kind = ("good" if msg.startswith(GOOD) else "bad" if msg.startswith(BAD)
                else "warn" if msg.startswith(WARN) else "info" if msg.startswith(INFO) else "")
        col = {"good": t["good"], "bad": t["bad"], "warn": t["warn"], "info": t["accent"]}.get(kind, t["text"])
        msg = tr(msg)  # translated after the colour is chosen from the English prefix
        self.events.appendHtml(f'<span style="color:{col}">{html.escape(msg)}</span>')
        self.statusBar().showMessage(msg, 10000)
        self._coach(msg, kind)

    def _set_look(self, key_, value):
        self.cfg.setValue(key_, value)
        load_custom(self.cfg)
        self.restyle()

    def _pick_colour(self, key_, role):
        from PySide6.QtWidgets import QColorDialog
        col = QColorDialog.getColor(QColor(T()[role]), self, "Choose a colour")
        if col.isValid():
            self._set_look(key_, col.name())

    def _reset_appearance(self):
        for k in ("ui_accent", "ui_gold", "ui_font", "ui_ornament"):
            self.cfg.remove(k)
        load_custom(self.cfg)
        self.set_board("Royal")
        self._theme_acts["Royal"].trigger()

    # ---- global shell: permanent sidebar + Home dashboard around the existing workspace ----
    def build_shell(self):
        from PySide6.QtWidgets import QStackedWidget
        from weakref import WeakSet
        self.board_slots = WeakSet()
        work = self.takeCentralWidget()
        root, side = QWidget(), QFrame(objectName="side")
        side.setFixedWidth(208)
        h, v = QHBoxLayout(root), QVBoxLayout(side)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        brand = self.side_brand = QLabel()
        top, mark = QHBoxLayout(), QLabel()
        tile = logo_tile(96)
        tile.setDevicePixelRatio(2.0)
        if regal():
            tile = themed_medallion(112)
            tile.setDevicePixelRatio(2.0)
        mark.setPixmap(tile)
        brand.setText(f"<span style='font-size:24px;font-family:Palatino Linotype, Georgia, serif;color:{T()['gold']}'>LankaH</span><br>"
                      "<span style='font-size:10px'>Chess Trainer</span>")
        top.addWidget(mark)
        top.addWidget(brand, 1)
        v.addLayout(top)
        v.addSpacing(12)
        self.pages, self.home, self.side_nav = QStackedWidget(), QWidget(), {}
        for name, fn in (("Home", self.show_home),
                         ("Calendar", lambda: self.open_page("Calendar", calendar_page)),
                         ("Learn", self.show_learn),
                         ("Repertoire Manager", self.show_manager),
                         ("Opening Library", self.open_library),
                         ("Training Arena", lambda: self.show_work("Train")),
                         ("Analysis Studio", lambda: self.show_work("Explore")),
                         ("Puzzles", lambda: self.open_page("Puzzles", puzzle_window)),
                         ("Custom Position", lambda: self.open_page("Custom Position", custom_position)),
                         ("Game Review", lambda: self.open_page("Game Review", game_review)),
                         ("Insights", lambda: self.open_page("Insights", show_insights)),
                         ("Profile && Progress", self.open_players_dialog),
                         ("Settings", self.settings_btn.click),
                         ("About && Help", lambda: self.open_handbook(0))):
            btn = QPushButton(name, objectName="side")
            btn.setCheckable(name in ("Calendar", "Puzzles", "Custom Position", "Game Review", "Insights", "Learn", "Home", "Repertoire Manager", "Training Arena", "Play", "Analysis Studio"))
            btn.clicked.connect(lambda _=False, fn=fn: (fn(), self._mark_nav()))
            self.side_nav[name] = btn
            dark = T()["gold"] if regal() else T().get("on_accent", "#0b0b0f")
            icon = QIcon(line_icon(name, T()["gold"]))
            icon.addPixmap(line_icon(name, dark), QIcon.Normal, QIcon.On)
            btn.setIcon(icon)
            group = {"Learn": "STUDY", "Training Arena": "PRACTICE", "Game Review": "REVIEW"}.get(name)
            if group:
                caption = QLabel(group)
                caption.setStyleSheet("font-size: 10px; font-weight: 600; letter-spacing: 1px; padding: 6px 12px 0 12px")
                caption.setEnabled(False)  # muted in every theme
                v.addWidget(caption)
            btn.setStyleSheet("QPushButton#side { padding: 6px 12px; }")
            if name == "Settings":
                rule = self.side_rule = QFrame()
                rule.setFixedHeight(1)
                rule.setStyleSheet(f"background: {T()['border']}")
                v.addWidget(rule)
            v.addWidget(btn)
        v.setSpacing(2)
        v.addStretch(1)
        foot = QHBoxLayout()
        foot.addWidget(QLabel(f"v{APP_VERSION}"))
        foot.addStretch(1)
        foot.addWidget(self.lang_pill)
        v.addLayout(foot)
        QVBoxLayout(self.home).setContentsMargins(28, 24, 28, 24)
        self.pages.addWidget(self.home)
        self.pages.addWidget(work)
        self._build_panels()
        h.addWidget(side)
        h.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self._lock_work_layout(work)
        self.mode.currentTextChanged.connect(lambda _t: self._mark_nav())
        self.clock = PlayClock(self)
        self.show_home()
        self._mark_nav()

    # ---- one board size and position for every page ----
    BOARD_HEADER, BOARD_EDGE = 64, 14  # header height of the work page; left margin of board pages
    BELOW_BOARD, BESIDE_BOARD = 296, 672  # room kept for coach + navigation / for the right panels

    def board_rect(self):
        """Board square in page coordinates. Depends only on the window size, never on the page or mode."""
        x = self.BOARD_EDGE + BoardArea.BAR + BoardArea.GAP
        y = self.BOARD_HEADER + 12 + BoardArea.TRAY + BoardArea.GAP
        s = min(self.pages.height() - y - self.BELOW_BOARD, self.pages.width() - x - self.BESIDE_BOARD)
        s = max(s, 280)
        return QRect(x, y, s, s)

    def _lock_work_layout(self, work):
        work.findChild(QFrame, "header").setFixedHeight(self.BOARD_HEADER)
        body = self.left_panel.parentWidget().layout()
        body = next(body.itemAt(i).layout() for i in range(body.count())
                    if body.itemAt(i).layout() and body.itemAt(i).layout().indexOf(self.left_panel) >= 0)
        at = body.indexOf(self.right_tabs)
        body.removeWidget(self.right_tabs)
        right = QVBoxLayout()  # tabs, plus the eval graph in Play (under the board it would shrink the board)
        right.addWidget(self.right_tabs, 1)
        body.insertLayout(at, right, 100)
        body.addStretch(1)  # takes the spare width when the tabs are hidden (Training Arena)
        body.setStretchFactor(self.left_panel, 0)
        self.graph_home = (right, 1)
        self.eval_graph.setMaximumHeight(170)
        right.addWidget(self.eval_graph)  # there from the start, so it never covers the taller coach
        lp = self.left_panel.layout()
        lp.setContentsMargins(0, 0, 0, 0)
        self.board_area = self.bw.parentWidget()
        lp.setStretchFactor(self.board_area, 0)
        lp.addStretch(1)
        self.persona.setFixedHeight(CoachBox.HEIGHT)
        self.pages.setMinimumSize(1040, 680)  # otherwise the current board size stops the window shrinking
        self.pages.installEventFilter(self)
        self.apply_board_geometry()

    def apply_board_geometry(self):
        r = self.board_rect()
        self.board_area.lock(r.width())
        width = self.board_area.width()
        self.left_panel.setFixedWidth(width)
        self.persona.setFixedWidth(width)
        self._size_panel()
        for btn in self.nav:
            btn.setFixedWidth(min(84, (width - 40) // 4))
        for slot in list(self.board_slots):
            try:
                slot.place()
            except RuntimeError:  # its page was already deleted
                self.board_slots.discard(slot)

    def _size_panel(self):
        """Training Arena has no tabs, so its panel takes the spare width beside the board."""
        wide = self.mode.currentText() == "Train"
        spare = self.pages.width() - self.left_panel.width() - 60
        self.panel.setFixedWidth(max(420, min(700, spare)) if wide else 270)

    def _mark_nav(self):
        page = self.pages.currentWidget()
        current = ("Home" if page is self.home else "Learn" if page is getattr(self, "_learn", None) else
                   "Repertoire Manager" if page is getattr(self, "_manager", None) else
                   getattr(page, "name", None)) or {
            "Train": "Training Arena", "Play": "Play", "Explore": "Analysis Studio"}.get(self.mode.currentText())
        for name, btn in self.side_nav.items():
            btn.setChecked(name == current)

    def open_page(self, name, build):
        page = self.tool_pages.get(name)
        if page is None or page.stale():
            return build(self)
        self.pages.setCurrentWidget(page)

    def present_page(self, page):
        self.drop_page(page.name)
        self.tool_pages[page.name] = page
        self.pages.addWidget(page)
        self.pages.setCurrentWidget(page)
        self._mark_nav()

    def drop_page(self, name):
        old = self.tool_pages.pop(name, None)
        if old:
            old.finished.emit(0)
            self.pages.removeWidget(old)
            old.deleteLater()

    def show_learn(self):
        if not getattr(self, "_learn", None):
            self._learn = LearnPage(self)
            self.pages.addWidget(self._learn)
        self._learn.menu()
        self.pages.setCurrentWidget(self._learn)

    def show_build_guide(self, force=True):
        """The floating build card. Automatically once per session, or whenever asked for."""
        if getattr(self, "_guide", None) or self.mode.currentText() != "Explore" or not self.isVisible():
            return
        if not force and (str(self.cfg.value("build_guide_off", "0")) == "1"):
            return

        def side_box():
            return next((b.parentWidget() for b in self.findChildren(QPushButton)
                         if b.text() == tr("White") and b.isVisible()), None)
        self._guide = BuildGuide(self, {"side": side_box, "board": self.bw, "back": self.nav[1], "forward": self.nav[2],
                                        "save": self.p_btns["Explore"][1]})

    def show_map(self):
        if not (self.book or self.custom or self.draft):
            return self.say("Belum ada repertoire untuk dipetakan. Muat atau buat satu dulu.")
        RepertoireMap(self).exec()

    def new_repertoire(self):
        """Start an empty board in Analysis Studio, with the coach card."""
        self._new_rep = True
        self.show_work("Explore")
        self.explore_start()
        self._mark_nav()
        QTimer.singleShot(150, lambda: self.show_build_guide(False))

    def show_work(self, mode):
        self.queue_panel()
        self.pages.setCurrentIndex(1)
        if self.mode.currentText() != mode:  # an active session is never reset by navigating
            self.mode.setCurrentText(mode)

    def show_home(self):
        """Dashboard built from local data only; rebuilt on every visit."""
        lay = self.home.layout()
        while lay.count():
            w = lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        t = T()

        def go(fn):
            return lambda _=False: (fn(), self._mark_nav())

        page, area = QWidget(), QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(page)
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)
        lay.addWidget(area)

        hero_box = HomeHero()
        name = html.escape(str(self.cfg.value("player_name", "") or tr("Player")))
        hello = QLabel(f"Welcome back, {name}")
        hello.setStyleSheet(f"font-size: 36px; font-family: {SERIF}")
        motto = QLabel("Master the board, shape your mind.")
        motto.setStyleSheet(f"font-size: 16px; font-style: italic; color: {t['gold']}")
        status = QLabel(f"Your repertoire <b>{html.escape(Path(str(self.rep)).stem)}</b> is ready."
                        if self.book else "Pick a repertoire to start training.")
        for w in (hello, motto, status):
            w.setWordWrap(True)
        hero_box.text.addStretch(1)
        hero_box.text.addWidget(hello)
        hero_box.text.addWidget(motto)
        hero_box.text.addSpacing(10)
        hero_box.text.addWidget(Flourish())
        hero_box.text.addSpacing(10)
        hero_box.text.addWidget(status)
        hero_box.text.addSpacing(8)
        actions = QHBoxLayout()
        for text, fn, kind in (
                ("Resume training" if self.book else "Choose repertoire",
                 (lambda: self.show_work("Train")) if self.book else self.open_library, "primary"),
                ("Play a game", lambda: self.show_work("Play"), "")):
            b = QPushButton(text, objectName=kind)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(38)
            b.clicked.connect(go(fn))
            actions.addWidget(b)
        actions.addStretch(1)
        hero_box.text.addLayout(actions)
        hero_box.text.addStretch(1)
        col.addWidget(hero_box, 3)

        today = datetime.date.today()
        events = load_events(self)
        coming = sorted(((next_date(e, today), e) for e in events if next_date(e, today)), key=lambda x: x[0])
        strip = QHBoxLayout()
        strip.setSpacing(12)
        for kind, empty in (("Tournament", "Add your next tournament"), ("Training", "Add a training routine"),
                            ("Result", "No tournament results yet")):
            if kind == "Result":
                done_ = sorted((e for e in events if result_text(e)), key=lambda e: e["date"])
                text = (f"<b>Last result: {html.escape(done_[-1]['title'])}</b><br>"
                        f"{html.escape(result_text(done_[-1]))}" if done_ else empty)
            else:
                hit = next((x for x in coming if x[1]["type"] == kind), None)
                text = (f"<span style='font-size:18px;color:{t['gold']}'>{countdown((hit[0] - today).days)}</span><br>"
                        f"<b>{html.escape(hit[1]['title'])}</b> \u00b7 {hit[1]['mode']}" if hit else empty)
            card = QPushButton()
            card.setCursor(Qt.PointingHandCursor)
            card.setMinimumHeight(64)
            inner = QVBoxLayout(card)
            label = QLabel(text)
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            inner.addWidget(label)
            card.clicked.connect(go(lambda: self.open_page("Calendar", calendar_page)))
            strip.addWidget(card, 1)
        col.addLayout(strip)
        tour = next((e for _day, e in coming if e["type"] == "Tournament"), None)
        if tour:
            items = [x for x in (tour.get("plan") or {}).get("days", {}).get(today.isoformat(), [])
                     if x["task"] != "rest"]
            text = ("Create your training plan" if not tour.get("plan") else
                    f"Today's training: {sum(x['done'] for x in items)} of {len(items)} done \u00b7 streak "
                    f"{plan_streak(tour['plan']['days'], today)}" if items else "No training planned today")
            b = QPushButton(f"{text}  \u2192", objectName="primary")
            b.clicked.connect(lambda _=False, i=tour["id"]: (plan_dialog(self, i), self.show_home()
                              if self.pages.currentWidget() is self.home else None))
            col.addWidget(b)

        total, ok = int(self.cfg.value("acc_total", 0)), int(self.cfg.value("acc_ok", 0))
        known = self.prog.data.get("pos", {}) if self.prog else {}
        done = sum(1 for k in self.book if k in known)
        stats = QHBoxLayout()
        stats.setSpacing(12)
        stats.addWidget(TimeChart(getattr(self, "clock", None)), 1)
        stats.addWidget(RingChart("Accuracy", ok / total if total else None,
                                  f"{ok} correct of {total} answers" if total else "No answers yet", "good"))
        stats.addWidget(RingChart("Repertoire trained", done / len(self.book) if self.book else None,
                                  f"{done} of {len(self.book)} positions" if self.book
                                  else "No repertoire loaded", "gold"))
        col.addLayout(stats)

        lower, grid = QHBoxLayout(), QGridLayout()
        lower.setSpacing(24)
        grid.setSpacing(8)
        modes = (("learn", "Learn", "Piece moves and first tactics", self.show_learn),
                 ("puzzles", "Puzzles", "From your own blunders", lambda: self.open_page("Puzzles", puzzle_window)),
                 ("review", "Game Review", "Find where a game went wrong",
                  lambda: self.open_page("Game Review", game_review)),
                 ("insights", "Insights", "See what to train next", lambda: self.open_page("Insights", show_insights)),
                 ("repertoire", "Repertoire Manager", "Build and edit your lines", self.show_manager),
                 ("analysis", "Analysis Studio", "Explore moves with the engine", lambda: self.show_work("Explore")),
                 ("position", "Custom Position", "Set up any position",
                  lambda: self.open_page("Custom Position", custom_position)),
                 ("library", "Opening Library", f"Browse {len(self.lib):,} named openings" if self.lib else "Browse named openings", self.open_library))
        for i, (piece, title, text, fn) in enumerate(modes):
            row = ModeRow(piece, title, text)
            row.clicked.connect(go(fn))
            grid.addWidget(row, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lower.addLayout(grid, 3)

        recent = json.loads(str(self.cfg.value("activity", "[]")))
        side = QVBoxLayout()
        side.setSpacing(10)
        side.addWidget(QLabel(f"<span style='font-size:17px; font-family:Palatino Linotype, Georgia, serif; color:{t['gold']}'>Recent activity</span>"))
        for when, what in recent[:4] or [("", "Nothing yet. Finish a training line and it shows up here.")]:
            item = QLabel(html.escape(what) + (f"<br><span style='color:{t['muted']}'>{html.escape(when)}</span>"
                                               if when else ""))
            item.setWordWrap(True)
            item.setStyleSheet(f"border-left: 2px solid {t['border']}; padding-left: 10px")
            side.addWidget(item)
        side.addStretch(1)
        lower.addLayout(side, 1)
        col.addLayout(lower, 2)
        self.pages.setCurrentIndex(0)

    def log_activity(self, text):
        recent = json.loads(str(self.cfg.value("activity", "[]")))
        self.cfg.setValue("activity", json.dumps([[time.strftime("%d %b %H:%M"), text]] + recent[:5]))

    # ---- Training Arena / Analysis Studio side panel ----
    def _build_panels(self):
        from PySide6.QtWidgets import QProgressBar
        self.feedback, self._panel_queued = None, False
        outer = self.left_panel.parentWidget().layout()
        body = next(outer.itemAt(i).layout() for i in range(outer.count())
                    if outer.itemAt(i).layout() and outer.itemAt(i).layout().indexOf(self.left_panel) >= 0)
        self.panel = QFrame(objectName="kpi")
        self.panel.setFixedWidth(270)  # widened in the Training Arena, see _update_panel
        v = QVBoxLayout(self.panel)
        v.setSpacing(10)
        self.p_title, self.p_bar, self.p_card = QLabel(), QProgressBar(), QLabel()
        self.p_card.setWordWrap(True)
        for w in (self.p_title, self.p_bar, self.p_card):
            v.addWidget(w)
        self.graph_slot = QVBoxLayout()
        v.addLayout(self.graph_slot)
        self.p_btns = {}
        for mode, items in (("Train", (("Start / Continue", self.go_btn.click), ("Hint", self.rv_btn.click),
                                       ("Flip Board", self.flip_board),
                                       ("Exit Session", lambda: self.on_mode("Train")))),
                            ("Explore", (("Analyze", self.go_btn.click), ("Save Variation", self.save_btn.click),
                                         ("Flip Board", self.flip_board), ("Export PGN", self.copy_pgn),
                                         ("Build Guide", self.show_build_guide),
                                         ("Repertoire Map", self.show_map)))):
            for i, (label, fn) in enumerate(items):
                b = QPushButton(label, objectName="primary" if i == 0 else "")
                b.clicked.connect(lambda _=False, fn=fn: fn())
                v.addWidget(b)
                self.p_btns.setdefault(mode, []).append(b)
        v.addStretch(1)
        pct = QCheckBox("Show move percentages")
        pct.setChecked(self.pct_act.isChecked())
        pct.toggled.connect(self.pct_act.setChecked)
        self.pct_act.toggled.connect(pct.setChecked)
        v.addWidget(pct)
        v.addWidget(QLabel("<b>Lichess database</b>"))
        v.addWidget(self._rating_sliders())
        body.addWidget(self.panel)
        # the classic controls still drive the app (their .click() is reused), so they are kept, not
        # deleted: they move into a hidden holder instead of staying in the layouts at size zero
        self.attic = QWidget(self)
        self.attic.hide()
        head = self.online_btn.parentWidget().layout()
        for i in reversed(range(head.count())):
            w = head.itemAt(i).widget()
            keep = w in (self.online_btn, self.menu_btn, self.tmode_box, self.lang_pill) or (
                w and any(b.text() in ("White", tr("White")) for b in w.findChildren(QPushButton)))
            if w and not keep:
                head.takeAt(i)
                w.setParent(self.attic)
        self.page_title = QLabel()
        head.insertWidget(0, self.page_title)

        def widgets(item):
            if item.widget():
                return [item.widget()]
            lay = item.layout()
            return [w for i in range(lay.count()) for w in widgets(lay.itemAt(i))] if lay else []
        lp = self.left_panel.layout()
        for i in reversed(range(lp.count() - 1)):  # the last row is the move navigation
            ws = widgets(lp.itemAt(i))
            inside = {x for w in ws for x in (w, *w.findChildren(QWidget))}
            if not ws or {self.bw, self.eval_graph, self.persona} & inside:
                continue
            is_row = lp.itemAt(i).layout() is not None
            for w in ws:
                w.setParent(self.attic)  # Qt drops a reparented widget from its layout by itself
            if is_row:
                lp.takeAt(i)  # only an emptied sub-layout still has to be removed
        self.persona.setMaximumWidth(640)
        lp.setAlignment(self.persona, Qt.AlignHCenter)
        self.persona.setMinimumWidth(480)
        for btn in self.nav:
            btn.setFixedWidth(84)
        navrow = lp.itemAt(lp.count() - 1).layout()
        navrow.insertStretch(0, 1)
        navrow.addStretch(1)
        navrow.setSpacing(10)
        glay = self.eval_graph.parentWidget().layout()
        self.graph_home = (glay, glay.indexOf(self.eval_graph))  # read after the rows above are gone
        self.mode.currentTextChanged.connect(lambda _t: self.queue_panel())
        for spin in (self.tol_early, self.tol_split, self.tol_late):
            spin.valueChanged.connect(lambda _v: self.queue_panel())
        self._update_panel()

    def queue_panel(self):
        """Refresh the side panel once, after the current event: many changes in a row cost one update."""
        if getattr(self, "panel", None) and not self._panel_queued:
            self._panel_queued = True
            QTimer.singleShot(0, self._update_panel)

    def flip_board(self):
        self.bw.flipped = not self.bw.flipped
        self.bw.update()

    def copy_pgn(self):
        QApplication.clipboard().setText(str(chess.pgn.Game.from_board(self.board)))
        self.say("PGN copied to the clipboard.")

    def _update_panel(self):
        self._panel_queued = False
        mode = self.mode.currentText()
        title = {"Train": "Training Arena", "Explore": "Analysis Studio", "Play": "Play"}[mode]
        self.page_title.setText(f"<span style='font-size:23px; font-family:Palatino Linotype, Georgia, serif'>{title}</span>")
        self.panel.setVisible(mode != "Play")
        self._size_panel()
        self.right_tabs.setVisible(mode != "Train")  # the board dominates the Training Arena
        for m, buttons in self.p_btns.items():
            for b in buttons:
                b.setVisible(m == mode)
        explore = mode == "Explore"
        if explore and self.graph_slot.indexOf(self.eval_graph) < 0:
            self.graph_slot.addWidget(self.eval_graph)
        elif not explore and self.graph_slot.indexOf(self.eval_graph) >= 0:
            self.graph_home[0].insertWidget(self.graph_home[1], self.eval_graph)
        self.p_bar.setVisible(mode == "Train")
        self.eval_graph.setVisible(mode != "Train")  # the arena is board first
        gold = T()["gold"]
        if mode == "Train":
            done = sum(1 for k in self.book if self.prog and k in self.prog.data.get("pos", {}))
            self.p_bar.setMaximum(max(len(self.book), 1))
            self.p_bar.setValue(done)
            self.p_title.setText("<b>Session Progress</b>")
            self.p_card.setText({True: "<h3 style='color:#4caf6d'>&#10003; Correct Move!</h3>",
                                 False: "<h3 style='color:#ff6f61'>&#10007; Wrong Move</h3>Review and try again.",
                                 None: "<h3>Your turn</h3>Answer with your repertoire move."}[self.feedback])
        elif explore:
            raw = self.ext.get(key(self.board)) or []
            cp = (raw[0][1] if self.board.turn else -raw[0][1]) if raw else None
            lines = "<br>".join(self.board.san(chess.Move.from_uci(u)) for u, _c in self.engine_cands(self.board)[:5])
            self.p_title.setText("<b>Engine Evaluation</b>")
            self.p_card.setText(f"<span style='font-size:34px;color:{gold}'><b>"
                                f"{('...' if self.engine else '-') if cp is None else f'{cp / 100:+.2f}'}</b></span><br>"
                                + (lines if self.engine else "No engine selected (Menu &gt; Select UCI Engine)."))

    # ---- Repertoire Manager: preview | openings | details ----
    def show_manager(self):
        if not getattr(self, "_manager", None):
            page = QWidget()
            columns, v = QHBoxLayout(page), QVBoxLayout()
            columns.setContentsMargins(0, 0, 0, 0)
            columns.setSpacing(0)
            v.setContentsMargins(14, 12, 14, 12)
            search, row = QLineEdit(), QHBoxLayout()
            v.addWidget(hero("Repertoire Manager", "Repertoire Manager", "Build, prune and annotate your lines."))
            search.setPlaceholderText("Search repertoire...")
            board, lst, info = BoardWidget(chess.Board()), QListWidget(), QLabel()
            info.setWordWrap(True)
            info.setFixedWidth(260)

            def entry():
                it = lst.currentItem()
                return self.lib[it.data(Qt.UserRole)] if it else None

            def show(*_):
                e, b = entry(), board.board
                b.reset()
                for u in e["moves"] if e else []:
                    b.push_uci(u)
                board.clear_view(b.peek() if b.move_stack else None)
                info.setText(f"<h3>{html.escape(e['name'])}</h3>{e['eco']} &middot; {len(e['moves'])} ply"
                             if e else "Select an opening. Install the library from the File menu if the list is empty.")

            def fill(*_):
                t = search.text().lower()
                lst.clear()
                for i, e in enumerate(self.lib):
                    if t in e["name"].lower() or t in e["eco"].lower():
                        it = QListWidgetItem(f"{e['eco']}  {e['name']}")
                        it.setData(Qt.UserRole, i)
                        lst.addItem(it)
                        if lst.count() >= 300:
                            break
                show()

            def train(mode):
                e = entry()
                if e:
                    self.log_activity("Loaded: " + e["name"])
                    self.train_entries([e], False)
                    self.show_work(mode)
                    self._mark_nav()
            actions = QVBoxLayout()
            actions.setSpacing(8)
            row.setSpacing(12)
            v.setSpacing(10)
            actions.addWidget(info)
            for i, (label, fn) in enumerate((("Train This", lambda: train("Train")),
                                             ("Open in Analysis", lambda: train("Explore")),
                                             ("More Options...", self.open_library),
                                             ("New Repertoire...", self.new_repertoire),
                                             ("Repertoire Map...", self.show_map))):
                b = QPushButton(label, objectName="primary" if i == 0 else "")
                b.clicked.connect(lambda _=False, fn=fn: fn())
                actions.addWidget(b)
            actions.addStretch(1)
            columns.addWidget(BoardSlot(self, board))
            columns.addLayout(v, 1)
            row.addWidget(lst, 1)
            row.addLayout(actions)
            v.addWidget(search)
            v.addLayout(row, 1)
            search.textChanged.connect(fill)
            lst.currentItemChanged.connect(show)
            self.pages.addWidget(page)
            self._manager = page
            self._fill_manager = fill
        self._fill_manager()
        self.pages.setCurrentWidget(self._manager)

    def set_theme(self, name):
        global THEME_NAME, BOARD_NAME
        THEME_NAME = name
        load_custom(self.cfg)
        if name == "Kids" and BOARD_NAME in ("Classic", "Green", "Blue", "Walnut", "Slate"):
            BOARD_NAME = "Candy"  # a colourful board goes with the colourful theme
        elif name != "Kids" and BOARD_NAME in ("Candy", "Mint", "Sky"):
            BOARD_NAME = "Classic"
        self._board_acts[BOARD_NAME].setChecked(True)
        self.cfg.setValue("theme", name)
        self.cfg.setValue("board", BOARD_NAME)
        self.restyle()

    def set_board(self, name):
        global BOARD_NAME
        BOARD_NAME = name
        self.cfg.setValue("board", name)
        self.restyle()

    def restyle(self):
        apply_theme(QApplication.instance())
        if getattr(self, "pages", None) and self.pages.currentWidget() is self.home:
            self.show_home()  # the Home colours are set when it is built
        self.queue_panel()
        for name, page in list(getattr(self, "tool_pages", {}).items()):  # redraw idle pages in the new colours
            if page.stale() and page is not self.pages.currentWidget():
                self.drop_page(name)
        for name, btn in getattr(self, "side_nav", {}).items():
            icon = QIcon(line_icon(name, T()["gold"]))
            icon.addPixmap(line_icon(name, T()["on_accent"]), QIcon.Normal, QIcon.On)
            btn.setIcon(icon)
        if getattr(self, "side_rule", None):
            self.side_rule.setStyleSheet(f"background: {T()['border']}")
        if getattr(self, "side_brand", None):
            self.side_brand.setText(f"<b style='font-size:20px;color:{T()['gold']}'>LankaH</b><br>"
                                    "<span style='font-size:10px'>Chess Trainer</span>")
        if getattr(self, "_learn", None):
            self._learn.paint_icons()
        for slot in list(getattr(self, "board_slots", ())):
            try:
                slot.board.update()
            except RuntimeError:  # its page was already deleted
                self.board_slots.discard(slot)
        QApplication.instance().setWindowIcon(make_icon())
        for w in (self.tree, self.history, self.events, self.console, self.branches):
            w.setFont(MONO)
        self.bar.update()
        self.bw.update()
        self.eval_graph.update()
        self.update_banner()
        self._sync_appearance()
        self._coach(*getattr(self, "_coach_last", ("", "")))
        self.persona.render()
        self.refresh()

    def eventFilter(self, obj, ev):  # mouse leaving a hoverable list: restore the real eval
        if obj is getattr(self, "pages", None) and ev.type() == QEvent.Resize:
            self.apply_board_geometry()
        if ev.type() == QEvent.Leave and obj in (self.branches.viewport(), self.history.viewport()):
            self.update_bar()
            self.refresh_note()
        return super().eventFilter(obj, ev)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_docks()

    def _fit_docks(self):
        pass  # fixed layout now: board column on the left, tabbed panel on the right

    # --------------------------------------------------------- opening library
    def load_library(self):
        if LIB.exists():
            try:
                self.lib = json.loads(LIB.read_text(encoding="utf-8"))
                self.say(f"Opening library: {len(self.lib)} named openings.")
            except (ValueError, OSError) as ex:
                self.say(f"openings.json unreadable ({ex}); download it again from the File menu.")

    def download_library(self):
        def job(w):
            import csv
            import io
            import urllib.request
            out = []
            for ch in "abcde":
                url = f"https://raw.githubusercontent.com/lichess-org/chess-openings/master/{ch}.tsv"
                w.log.emit(f"Downloading {url}")
                txt = urllib.request.urlopen(url, timeout=30).read().decode("utf-8")
                for row in csv.DictReader(io.StringIO(txt), delimiter="\t"):
                    try:
                        b, moves = chess.Board(), []
                        for t in row["pgn"].replace(".", " ").split():
                            if not t.isdigit():
                                moves.append(b.push_san(t).uci())
                        out.append({"eco": row["eco"], "name": row["name"], "moves": moves})
                    except Exception:
                        continue
            LIB.write_text(json.dumps(out), encoding="utf-8")
            return len(out)

        def done(n):
            if n:
                self.say(f"Opening library installed: {n} openings.")
                self.load_library()
            else:
                self.say("Library download failed (see console).")
        self.say("Downloading opening library (requires internet, one-time)...")
        self.run(job, done)

    def open_library(self):
        if not self.lib:
            return self.say("Opening library not installed. Use File > Download Opening Library (one-time).")
        dlg = QDialog(self)
        dlg.setWindowTitle("Opening Library")
        dlg.resize(1000, 660)
        v = QVBoxLayout(dlg)
        v.addWidget(hero("Opening Library", "Opening Library", "Choose a named line to study."))
        q = QLineEdit()
        q.setPlaceholderText("Search by name or ECO code (e.g. Sicilian, Najdorf, B90, Gambit)")
        lst = QListWidget()
        lst.setFont(MONO)
        lst.setUniformItemSizes(True)  # thousands of rows: no per-row measuring
        eco = QComboBox()
        for text, letter in (("All ECO codes", ""), ("A - Flank", "a"), ("B - Semi-open", "b"),
                             ("C - Open / French", "c"), ("D - Closed", "d"), ("E - Indian", "e")):
            eco.addItem(text, letter)
        preview, detail = BoardWidget(chess.Board()), QLabel()
        preview.setFixedSize(280, 280)
        preview.locked = True
        detail.setWordWrap(True)
        detail.setFixedWidth(280)
        haystack = [f'{e["eco"]} {e["name"]}'.lower() for e in self.lib]
        typing = QTimer(dlg)  # filter once the user pauses, not on every key
        typing.setSingleShot(True)
        typing.setInterval(180)
        info = QLabel()
        b_all, b_none = QPushButton("Select all shown"), QPushButton("Clear selection")
        row = QHBoxLayout()
        for w in (b_all, b_none):
            row.addWidget(w)
            w.setAutoDefault(False)  # Enter in the search box must not tick everything
        row.addStretch(1)
        row.addWidget(info)
        inc = QCheckBox("Include all sub-variations of each selected opening")
        inc.setChecked(True)
        btn = QPushButton()
        btn.setObjectName("primary")
        top, middle, look = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        top.addWidget(q, 1)
        top.addWidget(eco)
        look.addWidget(preview)
        look.addWidget(detail)
        look.addStretch(1)
        middle.addWidget(lst, 1)
        middle.addLayout(look)
        v.addLayout(top)
        v.addLayout(middle, 1)
        v.addLayout(row)
        v.addWidget(inc)
        v.addWidget(btn)
        checked, loading = set(), [False]  # ticked entries survive searching / filtering

        def labels():
            n = len(checked)
            info.setText(f"{n} selected")
            btn.setText(f"\u25B6  Open {n} selected opening{'s' if n != 1 else ''}" if n
                        else "\u25B6  Open highlighted opening")

        def fill():
            words, letter = q.text().lower().split(), eco.currentData()
            loading[0] = True
            lst.setUpdatesEnabled(False)
            lst.clear()
            hits = [i for i, text in enumerate(haystack) if text.startswith(letter) and all(w in text for w in words)]
            for i in hits:  # no cap: every match is listed and can be ticked
                e = self.lib[i]
                it = QListWidgetItem(f'{e["eco"]}  {e["name"]}')
                it.setData(Qt.UserRole, i)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if i in checked else Qt.Unchecked)
                lst.addItem(it)
            loading[0] = False
            lst.setUpdatesEnabled(True)
            lst.setCurrentRow(0 if hits else -1)
            dlg.setWindowTitle(f"Opening Library ({len(hits)} shown)")
            labels()

        def show(it, _old=None):
            e = self.lib[it.data(Qt.UserRole)] if it else None
            b = preview.board
            b.reset()
            for u in e["moves"] if e else []:
                b.push_uci(u)
            preview.clear_view(b.peek() if b.move_stack else None)
            detail.setText(f"<b>{html.escape(e['name'])}</b><br>{html.escape(self._line_san(e['moves']))}<br>"
                           f"{len(e['moves'])} ply of book + {self.plies.value()} engine" if e
                           else "No opening matches. Try fewer words.")

        def on_item(it):
            if not loading[0]:
                (checked.add if it.checkState() == Qt.Checked else checked.discard)(it.data(Qt.UserRole))
                labels()

        def tick_shown(on):
            loading[0] = True
            for r in range(lst.count()):
                it = lst.item(r)
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)
                (checked.add if on else checked.discard)(it.data(Qt.UserRole))
            loading[0] = False
            labels()

        def clear_all():
            checked.clear()
            tick_shown(False)

        def go(item=None):
            if item is not None:  # double-click opens just that row
                idx = [item.data(Qt.UserRole)]
            elif checked:
                idx = sorted(checked)
            elif lst.currentItem():
                idx = [lst.currentItem().data(Qt.UserRole)]
            else:
                return
            dlg.accept()
            self.log_activity("Loaded: " + self.lib[idx[0]]["name"])
            self.train_entries([self.lib[i] for i in idx], inc.isChecked())
        typing.timeout.connect(fill)
        q.textChanged.connect(lambda _t: typing.start())
        eco.currentIndexChanged.connect(lambda _i: fill())
        lst.currentItemChanged.connect(show)
        lst.itemChanged.connect(on_item)
        b_all.clicked.connect(lambda: tick_shown(True))
        b_none.clicked.connect(clear_all)
        btn.clicked.connect(lambda: go())
        lst.itemDoubleClicked.connect(go)
        fill()
        dlg.exec()

    def _install_book(self, book, fname, label):
        (HERE / "progress").mkdir(exist_ok=True)
        self.book = book
        self.prog = Progress(HERE / "progress" / fname)
        self.load_ext()
        self.rep = label
        self._cov_key = self._memo_key = None  # force coverage / branch counts to be recomputed

    def train_entry(self, e, variations):
        self.train_entries([e], variations)

    def train_entries(self, entries, variations, label=None, ident=None):
        prefixes = {tuple(e["moves"]) for e in entries}
        if variations:  # every library line that starts with one of the chosen openings
            sel = [x for x in self.lib
                   if any(tuple(x["moves"][:i]) in prefixes for i in range(1, len(x["moves"]) + 1))]
        else:
            sel = list(entries)
        book = {}
        for x in sel:
            b = chess.Board()
            for u in x["moves"]:
                mv = chess.Move.from_uci(u)
                moves = book.setdefault(key(b), [])
                if mv not in moves:
                    moves.append(mv)
                b.push(mv)
        side = self.side.currentText()
        if label:  # a whole family / variation chosen in Opening Families
            fname = f"cat_{hashlib.sha1((ident or label).encode()).hexdigest()[:10]}_{side}.json"
            label = f"Family: {label}"
        elif len(entries) == 1:
            e = entries[0]
            slug = re.sub(r"[^A-Za-z0-9]+", "_", e["name"])[:60]
            fname, label = f'{e["eco"]}_{slug}_{side}.json', f'Library: {e["eco"]} {e["name"]}'
        else:  # the same set of openings always maps to the same progress file
            ids = "|".join(sorted(f'{e["eco"]}:{e["name"]}' for e in entries))
            fname = f"set_{hashlib.sha1(ids.encode()).hexdigest()[:10]}_{side}.json"
            names = ", ".join(e["name"].split(":")[0] for e in entries[:2])
            label = f"Library: {len(entries)} openings ({names}{', ...' if len(entries) > 2 else ''})"
        self._install_book(book, fname, label)
        self.say(f"Opening selected: {len(entries)} opening(s) - {len(sel)} lines, {len(book)} positions.")
        self.start()

    def fit_tabs(self):
        """Make the right panel wide enough for all tabs plus the Flashcard / Export buttons (no scroll arrows)."""
        corner = self.right_tabs.cornerWidget(Qt.TopRightCorner)
        if corner and getattr(self, "panel", None):
            self.right_tabs.setCornerWidget(None, Qt.TopRightCorner)
            lay = self.panel.layout()
            lay.insertWidget(lay.indexOf(self.p_btns["Explore"][-1]) + 1, corner)
            corner.show()
        self.right_tabs.tabBar().setUsesScrollButtons(True)
        self.right_tabs.setMinimumWidth(360)

    # ------------------------------------------------------------- opening tree (separate from Moves History)
    TREE_BUDGET = 400  # most moves written below the current position (nearest moves are filled first)

    def _tree_copy(self):
        if self._tree_plain:
            QApplication.clipboard().setText(self._tree_plain)
            self.say("Opening tree copied as text.")

    def refresh_tree(self):
        """Opening tree as text: the moves on the board, then only the branches still reachable from here."""
        view = getattr(self, "otree", None)
        if view is None:
            return
        mode = self.mode.currentText()
        msg = None
        if mode != "Explore":
            msg = "Opening Tree is shown in Explore mode.<br>(Hidden in Train so it cannot give away the answers.)"
        elif not self.book:
            msg = "Load a repertoire first:<br>File &gt; Opening Families...<br>or File &gt; Opening Library..."
        moves = tuple(m.uci() for m in self.board.move_stack)
        want = (msg, self.rep, len(self.book), moves, T()["text"], T()["accent"])
        if want == self._tree_state:
            return  # nothing changed: keep the scroll position
        self._tree_state = want
        if msg:
            self._tree_plain = ""
            return view.setHtml(f"<p>{msg}</p>")
        if self._tree_memo_key != (self.rep, len(self.book)):
            self._tree_memo, self._tree_memo_key = {}, (self.rep, len(self.book))
        self._tree_render(view, moves)

    def _tree_build(self, board, path):
        """Breadth-first, so every nearby branch appears before any line is followed deeper."""
        counts = len(self.book) <= 200_000  # line counts walk the whole subtree: skipped for huge books
        root = {"kids": [], "cut": False}
        queue, used = [(root, board.copy(stack=False), path)], 0
        for node, b, p in queue:  # the queue grows while it is being read
            moves = list(self.book.get(key(b), []))
            if not moves:
                continue
            if used and used + len(moves) > self.TREE_BUDGET:
                node["cut"] = True
                continue
            used += len(moves)
            rows = []
            for m in moves:
                san = b.san(m)
                nb = b.copy(stack=False)
                nb.push(m)
                n = self.count_lines(nb.copy(stack=False), self._tree_memo) if counts else 0
                rows.append((n, {"san": san, "num": b.fullmove_number, "white": b.turn,
                                 "path": p + (m.uci(),), "kids": [], "cut": False}, nb))
            rows.sort(key=lambda r: -r[0])  # main line = the branch with most lines; ties keep book order
            for _, child, nb in rows:
                node["kids"].append(child)
                queue.append((child, nb, child["path"]))
        return root

    @staticmethod
    def _tree_lines(kids, indent, out, first=None):
        """PGN-like layout: each alternative starts its own indented line right after the main move."""
        line = [first] if first else []
        while kids:
            main, alts = kids[0], kids[1:]
            line.append(main)
            if alts:
                out.append((indent, line))
                for alt in alts:
                    if alt["kids"]:
                        Main._tree_lines(alt["kids"], indent + 1, out, alt)
                    else:
                        out.append((indent + 1, [alt]))
                line = []
            kids = main["kids"]
        if line:
            out.append((indent, line))

    def _tree_render(self, view, moves):
        t = T()
        b, played = chess.Board(), []
        for i, m in enumerate(self.board.move_stack):
            played.append({"san": b.san(m), "num": b.fullmove_number, "white": b.turn, "path": moves[:i + 1],
                           "kids": [], "cut": False, "off": m not in self.book.get(key(b), []),
                           "here": i == len(moves) - 1})
            b.push(m)
        out = []
        self._tree_lines(self._tree_build(b, moves)["kids"], 0, out)

        def render(indent, nodes):
            words, plain = [], []
            for i, nd in enumerate(nodes):
                num = f'{nd["num"]}.' if nd["white"] else (f'{nd["num"]}...' if i == 0 else "")
                text = (f"{num} " if num else "") + nd["san"] + (" ..." if nd["cut"] else "")
                plain.append(text)
                color = t["warn"] if nd.get("off") else t["accent"] if nd.get("here") else t["text"]
                weight = "bold" if nd.get("here") or indent == 0 else "normal"
                words.append(f'<a href="{",".join(nd["path"])}" style="color:{color};text-decoration:none;'
                             f'font-weight:{weight}">{html.escape(text)}</a>')
            return (f'<p style="margin:0 0 3px {indent * 18}px">{" ".join(words)}</p>',
                    "    " * indent + " ".join(plain))

        def title(text):
            return f'<p style="color:{t["muted"]};margin:8px 0 3px 0">{text}</p>'

        page, text = [], []
        name = self.name_of(key(self.board))
        if name:
            page.append(title(html.escape(name)))
            text.append(name)
        if played:
            h, p = render(0, played)
            page += [title("Played"), h]
            text.append(p)
        page.append(title("Possible continuations" if out else "No continuation in the repertoire."))
        for indent, nodes in out:
            h, p = render(indent, nodes)
            page.append(h)
            text.append(p)
        self._tree_plain = "\n".join(text)
        view.setHtml("".join(page))

    def _tree_click(self, url):
        if self.mode.currentText() == "Explore":
            self.tree_goto(tuple(url.toString().split(",")))

    def tree_goto(self, path):
        """Put the board on the position at the end of `path`."""
        self.bw.stop_anim()
        self.board.reset()
        for u in path:
            self.board.push_uci(u)
        self.fwd = []
        self._nav_done()

    def _tree_sync(self):
        """Open and highlight the tree node that matches the moves on the board (if it is in the book).
        Branches that this sync opened earlier are closed again when the board moves elsewhere."""
        tr, item, here = self.otree, None, []
        ok = True
        for m in self.board.move_stack:
            u = m.uci()
            if item is not None:
                self._tree_expand(item)
                if not item.isExpanded():
                    item.setExpanded(True)
                    self._tree_auto.append(item)
            n = tr.topLevelItemCount() if item is None else item.childCount()
            nxt = None
            for i in range(n):
                c = tr.topLevelItem(i) if item is None else item.child(i)
                d = c.data(0, Qt.UserRole)
                if d and d[-1] == u:
                    nxt = c
                    break
            if nxt is None:
                ok = False
                break
            item = nxt
            here.append(tuple(item.data(0, Qt.UserRole)))
        keep = set(here)
        for old in self._tree_auto[:]:
            if tuple(old.data(0, Qt.UserRole) or ()) not in keep:
                old.setExpanded(False)
                self._tree_auto.remove(old)
        if not ok or item is None:
            return tr.clearSelection()  # at the start, or the board left the repertoire
        tr.setCurrentItem(item)
        tr.scrollToItem(item)

    # ------------------------------------------------------------- opening families (categories)
    @staticmethod
    def _name_tokens(name):
        return [t.strip() for t in re.split(r"[:,]", name) if t.strip()]

    def _lib_index(self):
        """Trie of the library lines, built once: which lines pass through each position, and each
        line's set of position ids (the same positions the trainer's book would contain)."""
        idx = getattr(self, "_lib_idx", None)
        if idx and idx["lib"] is self.lib:
            return idx
        nodes, through, node_kid = [{}], [[]], [0]
        keyid = {key(chess.Board()): 0}
        ends, kidsets = [], []
        for i, e in enumerate(self.lib):
            b, n, path = chess.Board(), 0, [0]
            try:
                for u in e["moves"]:
                    b.push_uci(u)
                    nxt = nodes[n].get(u)
                    if nxt is None:
                        nxt = len(nodes)
                        nodes.append({})
                        through.append([])
                        nodes[n][u] = nxt
                        node_kid.append(keyid.setdefault(key(b), len(keyid)))
                    n = nxt
                    through[n].append(i)
                    path.append(n)
            except ValueError:
                ends.append(None)
                kidsets.append(frozenset())
                continue
            ends.append(n if e["moves"] else None)
            kidsets.append(frozenset(node_kid[x] for x in path[:-1]))
        fams = {self._name_tokens(e["name"])[0] for e in self.lib if self._name_tokens(e["name"])}
        parent = {f: max((g for g in fams if f.startswith(g + " ")), key=len, default=None) for f in fams}
        root = {"kids": {}, "own": []}
        for i, e in enumerate(self.lib):
            toks = self._name_tokens(e["name"])
            if not toks:
                continue
            node = root
            for t in ([parent[toks[0]]] if parent[toks[0]] else []) + toks:
                node = node["kids"].setdefault(t, {"kids": {}, "own": []})
            node["own"].append(i)

        def collect(node):
            node["all"] = list(node["own"])
            for c in node["kids"].values():
                node["all"] += collect(c)
            return node["all"]
        collect(root)
        self._lib_idx = dict(lib=self.lib, through=through, ends=ends, kids=kidsets, root=root)
        return self._lib_idx

    def _families_dialog(self):
        idx = self._lib_index()
        through, ends, kids, root = idx["through"], idx["ends"], idx["kids"], idx["root"]

        def count(idxs, expand):
            sel = set(idxs)
            if expand:  # lines that continue a chosen opening belong to it as well (same rule as the trainer)
                for i in idxs:
                    if ends[i] is not None:
                        sel.update(through[ends[i]])
            pos = set()
            for j in sel:
                pos |= kids[j]
            return len(sel), len(pos)

        dlg = QDialog(self)
        dlg.setWindowTitle("Opening Families")
        dlg.resize(820, 780)
        v = QVBoxLayout(dlg)
        hint = QLabel("Tick the boxes: ticking a family ticks all its variations. "
                      "Or just highlight a row. Quick picks:")
        chips_v = QVBoxLayout()
        q = QLineEdit()
        q.setPlaceholderText("Filter families and variations (e.g. Sicilian, Najdorf, Gambit)")
        tree = QTreeWidget()
        tree.setColumnCount(3)
        tree.setHeaderLabels([tr(x) for x in ("Opening family / variation", "Library lines", "Positions")])
        tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        tree.setUniformRowHeights(True)
        tree.setIndentation(20)
        tree.setColumnWidth(0, 500)
        tree.setColumnWidth(1, 90)
        info = QLabel()
        inc = QCheckBox("Include lines that continue the selected openings (recommended)")
        inc.setChecked(True)
        b_clear, b_fold = QPushButton("Clear ticks"), QPushButton("Collapse all")
        for b in (b_clear, b_fold):
            b.setObjectName("flat")
        btn_row = QHBoxLayout()
        btn_row.addWidget(b_clear)
        btn_row.addWidget(b_fold)
        btn_row.addStretch(1)
        btn = QPushButton()
        btn.setObjectName("primary")
        for w in (hint, chips_v, q, tree, btn_row, info, inc, btn):
            (v.addLayout if hasattr(w, "addWidget") and not isinstance(w, QWidget) else v.addWidget)(w)
        v.setStretchFactor(tree, 1)

        top_items, chips = {}, {}

        def add(parent, name, node, trail):
            it = QTreeWidgetItem([name, "", ""])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            it.setCheckState(0, Qt.Unchecked)
            it.setData(0, Qt.UserRole, node["all"])
            it.setData(0, Qt.UserRole + 1, " \u203a ".join(trail + [name]))
            if parent is None:
                f = it.font(0)
                f.setBold(True)
                it.setFont(0, f)
                top_items[name] = it
                tree.addTopLevelItem(it)
            else:
                parent.addChild(it)
            for k in sorted(node["kids"]):
                add(it, k, node["kids"][k], trail + [name])

        for k in sorted(root["kids"]):
            add(None, k, root["kids"][k], [])

        # quick picks: the biggest families, one click ticks the whole family
        popular = sorted(root["kids"], key=lambda k: -len(root["kids"][k]["all"]))[:12]
        crow = None
        for n, name in enumerate(popular):
            if n % 4 == 0:
                crow = QHBoxLayout()
                chips_v.addLayout(crow)
            b = QPushButton(name)
            b.setCheckable(True)
            b.setProperty("pill", True)
            crow.addWidget(b)
            chips[name] = b

        def walk():
            stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
            while stack:
                it = stack.pop()
                yield it
                stack += [it.child(i) for i in range(it.childCount())]

        def fill_counts():
            tree.blockSignals(True)
            for it in walk():
                lines, pos = count(it.data(0, Qt.UserRole), inc.isChecked())
                it.setText(1, f"{lines:,}")
                it.setText(2, f"{pos:,}")
                it.setTextAlignment(1, Qt.AlignRight)
                it.setTextAlignment(2, Qt.AlignRight)
            tree.blockSignals(False)

        def short_name(names):
            if len(names) == 1:
                return names[0]
            fams = {n.split(" \u203a ")[0] for n in names}
            if len(fams) == 1:
                return f"{next(iter(fams))} ({len(names)} variations)"
            return " + ".join(names) if len(names) <= 3 else f"{len(names)} categories"

        def selected():
            """Ticked boxes win; with nothing ticked, the highlighted rows are used."""
            idxs, names = set(), []
            ticked = [it for it in walk() if it.checkState(0) == Qt.Checked]
            if ticked:
                chosen = [it for it in ticked if it.parent() is None or it.parent().checkState(0) != Qt.Checked]
            else:
                chosen = tree.selectedItems()
            for it in chosen:
                idxs.update(it.data(0, Qt.UserRole))
                names.append(it.data(0, Qt.UserRole + 1))
            return idxs, sorted(names)

        def update():
            idxs, names = selected()
            for nm, b in chips.items():
                b.blockSignals(True)
                b.setChecked(top_items[nm].checkState(0) == Qt.Checked)
                b.blockSignals(False)
            if not idxs:
                info.setText("Nothing chosen yet.")
                btn.setEnabled(False)
                btn.setText("\u25B6  Choose a family or variation")
                return
            lines, pos = count(idxs, inc.isChecked())
            short = short_name(names)
            info.setText(f"{short}: {len(idxs)} named openings, {lines:,} library lines, {pos:,} positions")
            btn.setEnabled(True)
            btn.setText(f"\u25B6  {self.mode.currentText()}: {short}  ({pos:,} positions)")

        timer = QTimer(dlg)  # ticking a family changes many boxes at once: update once, not once per box
        timer.setSingleShot(True)
        timer.setInterval(30)
        timer.timeout.connect(update)

        def toggle_family(nm, on):
            it = top_items[nm]
            it.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
            tree.scrollToItem(it)

        def clear_ticks():
            tree.blockSignals(True)
            for i in range(tree.topLevelItemCount()):
                tree.topLevelItem(i).setCheckState(0, Qt.Unchecked)
            tree.blockSignals(False)
            tree.clearSelection()
            update()

        def filt(text):
            t = text.lower().strip()

            def show(it):
                hit = not t or t in it.text(0).lower()
                kid = False
                for i in range(it.childCount()):
                    kid = show(it.child(i)) or kid
                it.setHidden(not (hit or kid))
                if t and kid:
                    it.setExpanded(True)
                return hit or kid
            for i in range(tree.topLevelItemCount()):
                show(tree.topLevelItem(i))

        def go(*_):
            idxs, names = selected()
            if not idxs:
                return
            dlg.accept()
            self.train_entries([self.lib[i] for i in sorted(idxs)], inc.isChecked(),
                               label=short_name(names), ident=" + ".join(names))

        fill_counts()
        for nm, b in chips.items():
            b.clicked.connect(lambda on, nm=nm: toggle_family(nm, on))
        tree.itemChanged.connect(lambda *_: timer.start())
        tree.itemSelectionChanged.connect(lambda: timer.start())
        inc.toggled.connect(lambda _=False: (fill_counts(), update()))
        q.textChanged.connect(filt)
        b_clear.clicked.connect(clear_ticks)
        b_fold.clicked.connect(tree.collapseAll)
        btn.clicked.connect(go)
        update()
        dlg.go, dlg.tree, dlg.inc, dlg.selected_info = go, tree, inc, info  # handles for tests
        dlg.refresh, dlg.top_items, dlg.chips = update, top_items, chips
        return dlg

    def open_families(self):
        if not self.lib:
            return self.say("Opening library not installed. Use File > Download Opening Library (one-time).")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            dlg = self._families_dialog()
        finally:
            QApplication.restoreOverrideCursor()
        dlg.exec()

    # ------------------------------------------------------------ flow
    def start(self):
        if self.mode.currentText() == "Explore":
            return self.explore_start()
        if self.mode.currentText() == "Play":
            return self.play_start()
        if self.worker and self.worker.isRunning():
            return self.say("Engine is busy; try again in a moment.")
        if not self.book:
            return self.say("Load a repertoire first (File > Opening Library...).")
        if not self.engine:
            self.say("No engine: repertoire drill only. Each line ends where your book ends.")
        self.user = chess.WHITE if self.side.currentText() == "White" else chess.BLACK
        self.prog.new_session()
        self.persona.close_question()
        self.persona.moves_seen = 0
        self.persona.greet()
        self.cycle += 1
        self.board.reset()
        self.bw.last, self.bw.flipped = None, self.user == chess.BLACK
        self.failed.clear()
        self.answered, self.learned, self.mistakes, self.drill = 0, 0, {}, None
        self.bw.wrong = set()
        self.bw.stop_anim()
        self.bw.hints = []
        self.spar, self.terminal_said, self.active = 0, False, True
        self.advance()

    def push(self, mv):
        self.queue_panel()
        if key(self.board) not in self.book:
            self.spar += 1
        anims, fades = self._anims(mv)
        self.board.push(mv)
        self.bw.last = mv
        self.bw.arrows, self.bw.marks, self.bw.hints = [], [], []
        self.bw.wrong, self.bw.held = set(), []
        self.bw.animate(anims, fades)

    def _anims(self, mv, reverse=False):
        """(sliding pieces, fading pieces) for `mv`. `self.board` must be the position BEFORE the move,
        also when reverse=True (a take-back): then the pieces slide back and the captured piece fades in."""
        return move_anims(self.board, mv, reverse)

    def _step_back(self):
        """Take back one ply with the (slow, smooth) step animation."""
        mv = self.board.pop()
        self.fwd.append(mv)
        anims, fades = self._anims(mv, reverse=True)
        self.bw.animate(anims, fades, self.step.value())

    def _step_fwd(self, mv):
        """Replay one ply with the step animation (same speed and easing as _step_back)."""
        anims, fades = self._anims(mv)
        self.board.push(mv)
        self.bw.animate(anims, fades, self.step.value())

    def advance(self):
        self.refresh()
        b = self.board
        if not self.active:
            return
        if self.hold_for_answer(self.advance):
            return
        inbook = key(b) in self.book
        if not inbook and self.engine and not self.terminal_said:
            self.say(S["terminal"].format(ply=len(b.move_stack)))
            self.terminal_said = True
        if b.is_game_over() or (not inbook and (not self.engine or self.spar >= self.plies.value())):
            return self.end_cycle()
        if not inbook and self.needs_live(key(b)):
            self.analysed.add(key(b))
            self.bw.locked = True
            return self.run(self.ext_job(b.copy()), lambda c, k=key(b): self.store_ext(k, c))
        if b.turn == self.user:
            self.bw.locked = False
            return
        self.bw.locked = True
        QTimer.singleShot(self.delay.value() + self.bw.anim_left(), self.opp_move)

    def opp_move(self):
        b = self.board
        if not self.active or b.turn == self.user or b.is_game_over():
            return
        inbook = key(b) in self.book
        if not inbook and key(b) not in self.ext:
            return self.advance()
        if inbook:
            moves = self.book[key(b)]
            memo, ws = {}, []
            used = self.prog.data.setdefault("opp", {}).setdefault(key(b), {})
            for mv in moves:
                b.push(mv)
                due = due_weight(b, self.book, self.prog, self.user, memo)
                b.pop()
                ws.append((1 + due) ** 0.5 / (1 + used.get(mv.uci(), 0)))
            mv = random.choices(moves, ws)[0]
            used[mv.uci()] = used.get(mv.uci(), 0) + 1
            self.say(f"Opponent (repertoire): {b.san(mv)}")
            self.push(mv)
            QTimer.singleShot(150, self.advance)
        else:
            if self.opp_freq.isChecked() and self.xp_missing(b):  # fetch the statistics first, then choose
                return self.xp_fetch(b, self.opp_move)
            cands = self.engine_cands(b)
            if not cands:
                return self.end_cycle()
            uniq = list(dict.fromkeys(c[0] for c in cands))
            sh = self.xp_shares(b) if self.opp_freq.isChecked() else {}

            def cached(u):
                b.push(chess.Move.from_uci(u))
                ok = key(b) in self.ext
                b.pop()
                return ok
            ws = [(1.0 if cached(u) else 0.2) * ((sh.get(u, 0) + 0.5) if sh else 1.0) for u in uniq]
            mv = chess.Move.from_uci(random.choices(uniq, ws)[0])
            self.say(f"Lankeshwara: {b.san(mv)}" + (f" ({sh.get(mv.uci(), 0):.0f}% of the games)" if sh else ""))
            self.push(mv)
            QTimer.singleShot(150, self.advance)

    def show_wrong(self, mv, moves):
        """Slide the wrongly moved piece home. Wrong piece: both squares turn red.
        Right piece on the wrong square: only the destination does."""
        right_piece = any(m.from_square == mv.from_square for m in moves)
        self.bw.wrong = {mv.to_square} if right_piece else {mv.from_square, mv.to_square}
        anims, _ = self._anims(mv)  # the move was never pushed, so the board is still the old position
        self.bw.skip_anim = False  # slide back even if the piece was dragged there
        self.bw.stop_anim()
        self.bw.animate([(sym, dst, src) for sym, src, dst in anims], ms=self.step.value())

    def refresh_strip(self):
        st, pos = self.strip, self.prog.data["pos"] if self.prog else {}
        if self._lm_key != (self.rep, len(self.book)):
            self._lm, self._lm_key = {}, (self.rep, len(self.book))
        user = chess.WHITE if self.side.currentText() == "White" else chess.BLACK
        b, keys, seen = chess.Board(), [], set()
        for m in self.board.move_stack:  # the moves on the board...
            if b.turn == user and key(b) in self.book:
                keys.append(key(b))
            b.push(m)
        while key(b) in self.book and key(b) not in seen and len(seen) < 60:  # ...then its main continuation
            k = key(b)
            seen.add(k)
            if b.turn == user:
                keys.append(k)

            def size(m):
                b.push(m)
                n = self.count_lines(b, self._lm) if len(self.book) <= 200_000 else 0
                b.pop()
                return n
            b.push(max(self.book[k], key=size))
        st.boxes = [pos.get(k, {}).get("box", 0) for k in keys]
        st.best = int(self.cfg.value("best_streak", 0))
        hidden = self.mode.currentText() == "Train" and self.arrows_act.isChecked()
        st.note = "Streak paused: turn off Train arrows (Appearance)" if hidden else ""
        st.update()

    def score(self, k, ok):
        """Cycle statistics, plus the streak (only while the answer is hidden)."""
        self.answered += 1
        self.cfg.setValue("acc_total", int(self.cfg.value("acc_total", 0)) + 1)
        self.cfg.setValue("acc_ok", int(self.cfg.value("acc_ok", 0)) + int(ok))
        self.feedback = ok
        self.queue_panel()
        b, name = chess.Board(), None
        for mv in self.board.move_stack:
            b.push(mv)
            name = self.name_of(key(b)) or name
        with puzzle_db() as db:
            db.execute("INSERT INTO replog VALUES(?,?)", (name or "Unnamed", int(ok)))
        if not ok:
            self.mistakes[k] = (self.mistakes.get(k, (0, None))[0] + 1, list(self.board.move_stack))
        if not self.arrows_act.isChecked():
            self.strip.streak = self.strip.streak + 1 if ok else 0
            if self.strip.streak > int(self.cfg.value("best_streak", 0)):
                self.cfg.setValue("best_streak", self.strip.streak)

    def flash_good(self, sq):
        self.bw.good = {sq}
        self.bw.update()
        QTimer.singleShot(450, lambda: (self.bw.good.clear(), self.bw.update()))

    def show_summary(self):
        wrong = sum(n for n, _ in self.mistakes.values())
        text = (f"Accuracy: {100 * (self.answered - wrong) // self.answered}%\n"
                f"Newly mastered positions: {self.learned}")
        if self.mistakes:
            k, (n, path) = max(self.mistakes.items(), key=lambda x: x[1][0])
            line = "after " + chess.Board().variation_san(path) if path else "at the starting position"
            text += f"\nMost missed ({n}x): {line}"
        box = QMessageBox(QMessageBox.NoIcon, "Cycle summary", text, QMessageBox.Close, self)
        retry = box.addButton("Drill mistakes", QMessageBox.AcceptRole) if self.mistakes else None
        box.exec()
        if retry and box.clickedButton() == retry and self.mode.currentText() == "Train":
            self.drill = [path for _, path in self.mistakes.values()]
            self.drill_next()

    def drill_next(self):
        if self.drill is None or self.mode.currentText() != "Train":
            return
        if not self.drill:
            self.drill, self.active = None, False
            self.bw.locked = True
            return self.say("Mistake drill finished.")
        self.board.reset()
        for m in self.drill.pop(0):
            self.board.push(m)
        self.failed.clear()
        self.bw.wrong, self.bw.hints = set(), []
        self.bw.last = self.board.peek() if self.board.move_stack else None
        self.bw.stop_anim()
        self.active, self.spar = True, 0
        self.advance()

    def coach_move(self, before, mv):
        """Instant board-based remark; in Explore / Play the engine then corrects it if needed."""
        if self.persona.pick.currentText() in COACHES:
            if self.should_ask(before, mv):
                return self.ask_reason(before, mv)
            return self.coach_a_move(before, mv)
        mood, line = coach_line(before, mv, book=mv in self.book.get(key(before), []))
        self.persona.say(mood, line)
        if not self.engine or self.mode.currentText() == "Train" or mv in self.book.get(key(before), []):
            return  # theory moves are never second-guessed by a short engine search
        ticket, after = self.persona.serial, before.copy()
        after.push(mv)
        if after.is_game_over():
            return

        def job(_w):
            with self.engine_lock:
                self.set_skill(21)
                a = self.engine.analyse(before, chess.engine.Limit(time=0.2))
                z = self.engine.analyse(after, chess.engine.Limit(time=0.2))
            return (list(a.get("pv") or []), list(z.get("pv") or []),
                    a["score"].pov(before.turn).score(mate_score=10000),
                    -z["score"].pov(after.turn).score(mate_score=10000))

        def done(res):
            if not res or ticket != self.persona.serial:
                return
            best_line, reply_line, best_cp, played_cp = res
            if best_line and mv == best_line[0]:
                self.persona.say("good", "That's the best move. " + line if mood == "good" else "That's the best move.")
                return
            verdict = explain_detail(before, mv, best_line, reply_line, best_cp, played_cp)
            if verdict:
                self.persona.say(*verdict)
            elif mood == "bad":  # the quick board check raised an alarm the engine does not share
                self.persona.say("info", "The engine thinks this move is fine, even if it looks risky.")
        _start(self, job, done)

    def praise(self, mood, line):
        box = self.persona
        openers = box.coach_a.data.get("praise", {}).get(box.pick.currentText(), {}).get(mood)
        return f"{box.coach_a.vary(f'praise {mood}', openers)} {line}" if openers else line

    def should_ask(self, before, mv):
        box, after = self.persona, before.copy()
        after.push(mv)
        if (self.mode.currentText() not in ("Train", "Play") or self.drill is not None or not box.quiz.isChecked()
                or not box.isVisible() or box.reason.text().strip() or after.is_game_over()):
            return False
        box.moves_seen += 1
        return box.moves_seen % ASK_EVERY == 0

    def ask_reason(self, before, mv):
        after = before.copy()
        after.push(mv)

        def done(answer):
            box = self.persona
            resume = box.resume
            box.close_question()
            box.reason.setText(answer)
            self.coach_a_move(before, mv)
            if resume:  # give the feedback a moment before the reply; skip it if the board changes meanwhile
                QTimer.singleShot(2200, lambda k=key(self.board): key(self.board) == k and resume())

        self.persona.ask(key(after), before.san(mv), done)

    def hold_for_answer(self, resume):
        """True while the opponent must wait for the person's explanation."""
        box = self.persona
        if box.pending is None:
            return False
        if box.pending != key(self.board):  # taken back or restarted: the question is stale
            box.close_question()
            return False
        box.resume, self.bw.locked = resume, True
        return True

    def coach_a_move(self, before, mv):
        """Instant template remark from the board, refined once the engine has answered."""
        box = self.persona
        reason = box.reason.text()
        box.reason.clear()
        box.forget()
        if reason.strip() and box.pick.currentText() in COACHES:
            box.answered(reason.strip())
        mood, line, _key = box.coach_a.comment(before, mv, reason)
        box.say(mood, line, opener=False)
        after = before.copy()
        after.push(mv)
        if not self.engine or after.is_game_over():
            return
        ticket, book = box.serial, mv in self.book.get(key(before), [])

        def job(_w):
            with self.engine_lock:
                self.set_skill(21)
                a = self.engine.analyse(before, chess.engine.Limit(time=0.2))
                z = self.engine.analyse(after, chess.engine.Limit(time=0.2))
            return (list(a.get("pv") or []), list(z.get("pv") or []),
                    a["score"].pov(before.turn).score(mate_score=10000),
                    -z["score"].pov(after.turn).score(mate_score=10000),
                    z["score"].white().score(mate_score=10000))

        def done(res):
            if not res or ticket != box.serial:
                return
            best_line, reply, best_cp, played_cp, white_cp = res
            best = best_line[0] if best_line else None
            clamp = lambda v: max(-1000, min(v, 1000))
            loss = 0 if book or mv == best else max(0, clamp(best_cp) - clamp(played_cp))
            mood, line, _key = box.coach_a.comment(before, mv, reason, white_cp, reply, best, loss)
            box.say(mood, self.praise(mood, line), opener=False, replace=True)
            if best and best != mv and _key in ("BLUNDER", "INACCURACY"):
                box.offer(before, mv, reply, best, self.bw.flipped)
        _start(self, job, done)

    def on_user_move(self, mv):
        if self.mode.currentText() == "Explore":
            self.coach_move(self.board.copy(), mv)
            return self.explore_move(mv)
        if self.mode.currentText() == "Play":
            self.coach_move(self.board.copy(), mv)
            if self.fwd and self.fwd[-1] == mv:
                self.fwd.pop()  # replaying the same move that was taken back
            else:
                self.fwd.clear()  # a genuinely new move: the old redo line no longer applies
            self.push(mv)
            self.refresh()
            return self.play_next()
        if not self.active:  # cycle stopped (e.g. engine failure): free movement
            self.push(mv)
            return self.refresh()
        self.bw.wrong = set()
        b, k = self.board, key(self.board)
        moves = self.moves_at(k)
        if not moves:
            self.push(mv)
            return self.advance()
        if mv in moves:
            self.coach_move(b.copy(), mv)
            if k not in self.failed:
                new = not self.prog.data["pos"].get(k, {}).get("box", 0)
                self.prog.right(k)
                self.learned += new and self.prog.data["pos"].get(k, {}).get("box", 0) >= 1
                self.score(k, True)
            self.say(S["correct"].format(san=b.san(mv), box=self.prog.data["pos"].get(k, {}).get("box", "-")))
            self.push(mv)
            self.flash_good(mv.to_square)
            if self.drill is not None:
                self.bw.locked = True
                return QTimer.singleShot(700 + self.bw.anim_left(), self.drill_next)
            return self.advance()
        if self.persona.pick.currentText() in COACHES:  # one remark only: after_judge gives it
            self.persona.forget()
            reason = self.persona.reason.text().strip()
            self.persona.reason.clear()
            self.persona.serial += 1  # an older engine verdict must not arrive on top of it
            if reason:
                self.persona.answered(reason)
        self.bw.locked = True
        flex = self.tmode.currentText() == "Flexible" and bool(self.engine)  # judging needs an engine
        dragged = self.bw.skip_anim  # a dragged piece has already travelled with the mouse
        out, fades = self._anims(mv)
        self.bw.stop_anim()
        self.bw.held = out  # the piece stays on the target square after the outward slide
        if not dragged:
            self.bw.skip_anim = False
            self.bw.animate(out, fades, self.step.value())
        self.bw.update()
        self._return_pending = False
        if not flex:  # Strict: already known to be wrong (Flexible waits for the engine's verdict)
            self.score(k, False)
            self._return_pending = True

            def go_back():
                self._return_pending = False
                if self.active and key(self.board) == k and self.bw.held is out:
                    self.show_wrong(mv, moves)
            QTimer.singleShot(self.bw.anim_left() + 150, go_back)
        if not self.engine:
            return self.after_judge(k, mv, moves, None, False)
        self.run(self.judge_job(b.copy(), mv, moves[0]),
                 lambda delta: self.after_judge(k, mv, moves, delta, flex))

    def after_judge(self, k, mv, moves, delta, flex):
        if not self.active or key(self.board) != k:  # stale result (cycle restarted meanwhile)
            return
        wait = self.bw.anim_left()
        if wait or self._return_pending:  # let the slide(s) finish before acting on the verdict
            return QTimer.singleShot(wait + 200, lambda: self.after_judge(k, mv, moves, delta, flex))
        b = self.board
        ok = delta is not None and delta >= -self.tol.value()
        if ok:
            self.persona.say("info", self.persona.coach_a.line("PLAYABLE") or "Playable, but it's not our repertoire move.",
                             opener=False)
        else:
            self.persona.say("bad", self.persona.coach_a.line("NOT_BOOK") or "That's not our repertoire move. Try again!",
                             opener=False)
        if ok and flex:
            self.say(f"Playable alternative: {b.san(mv)} (delta {delta/100:+.2f}). "
                     "Not scored; continuing outside the repertoire.")
            self.bw.skip_anim = True  # the piece is already standing on its square
            self.push(mv)
            self.bw.skip_anim = False
            return self.advance()
        if flex:
            self.score(k, False)
            self.show_wrong(mv, moves)
        self.prog.wrong(k)
        self.prog.save()
        self.failed.add(k)
        self.say(S["deviation"])
        self.say(S["reveal"].format(moves=", ".join(b.san(m) for m in moves)))
        if flex:  # Flexible mode: point at the repertoire move(s)
            self.bw.hints = self.hint_arrows(with_live=False)
            self.bw.update()
        if ok:
            self.say(f"Note: {b.san(mv)} is an engine-acceptable alternative (delta {delta/100:+.2f}).")
        self.bw.locked = False

    # ------------------------------------------------------------- explore mode
    def on_mode(self, text):
        explore, play = text == "Explore", text == "Play"
        self.persona.close_question()
        self.persona.greet()
        self.active = False
        self.drill = None
        self.fwd = []
        self.bw.wrong = set()
        self.bw.stop_anim()
        self.events.clear()
        self.console.clear()
        self.go_btn.setText("\u21BA  Reset Board" if explore else "\u25B6  New Game" if play else "\u25B6  Start Cycle")
        for w in (self.tmode, self.tol, self.plies, self.loop):
            w.setEnabled(text == "Train")
        self.delay.setEnabled(not explore)
        self.skill.setEnabled(play)
        self.board.reset()
        self.bw.last, self.bw.arrows, self.bw.marks, self.bw.hints = None, [], [], []
        self.bw.sel, self.bw.targets = None, set()
        self.branches.clear()
        (self.dock_branches if explore else self.dock_console).raise_()
        if explore:
            self.explore_start()
        else:
            self.bw.locked = True
            self.refresh()
            if play:
                self.say("Play mode: choose your side and press New Game.")
            else:
                self.say("Training: choose your side and press Start Cycle.")
        self.sync_mode_ui()

    def on_side(self, text):
        if self.mode.currentText() in ("Explore", "Play") and not self.active:
            self.user = chess.WHITE if text == "White" else chess.BLACK
            self.bw.flipped = self.user == chess.BLACK
            self.bw.update()
            self.update_captured()

    def explore_start(self):
        self.active = False
        self.fwd = []
        self.board.reset()
        self.user = chess.WHITE if self.side.currentText() == "White" else chess.BLACK
        self.bw.last, self.bw.flipped = None, self.user == chess.BLACK
        self.bw.arrows, self.bw.marks = [], []
        self.bw.stop_anim()
        self.bw.locked = False
        if not self.book:
            self.say("Load a repertoire first (File > Opening Library...).")
        self.explore_refresh()

    def named_moves(self, k):
        """Moves in position `k` that belong to a shallow named opening (openings.json)."""
        if getattr(self, "_named_lib", None) is not self.lib:
            self._named, self._named_lib = {}, self.lib
            for e in self.lib:
                if len(e["moves"]) > SHALLOW_PLIES:
                    continue
                bd = chess.Board()
                for u in e["moves"]:
                    self._named.setdefault(key(bd), set()).add(u)
                    bd.push_uci(u)
        return self._named.get(k, set())

    def needs_live(self, k):
        return k not in self.ext

    def engine_cands(self, b):
        """Engine moves for board `b`: [uci, cp] within the tolerance set in Settings
        (tol_early up to move tol_split, tol_late afterwards), best first."""
        c = self.ext.get(key(b))
        if not c:
            return []
        win = self.tol_early.value() if b.fullmove_number <= self.tol_split.value() else self.tol_late.value()
        return [x for x in c if x[1] >= c[0][1] - win]

    def _engine_tol_changed(self):
        self.cfg.setValue("eng_early_cp", self.tol_early.value())
        self.cfg.setValue("eng_split_move", self.tol_split.value())
        self.cfg.setValue("eng_late_cp", self.tol_late.value())
        self._redraw_hints()

    def _redraw_hints(self):
        if getattr(self, "bw", None) is None:
            return
        mode = self.mode.currentText()
        if mode == "Explore" or (self.active and self.arrows_act.isChecked()):
            self.bw.hints = self.hint_arrows()
            self.bw.update()
            if mode == "Explore":
                self.refresh_branches()

    # ---- online database: Lichess opening explorer, cached on disk ----
    def _style_online(self):
        on, err = self.online_btn.isChecked(), bool(self._net_err)
        if not on:
            txt, bg, hv = "\u25CF  Offline", "#c0392b", "#d9473a"
            tip = "Offline: never touches the network; only the saved cache is used.\nClick to go online."
        elif err:
            txt, bg, hv = "\u25CF  Online \u00B7 no data", "#c98a00", "#e0a000"
            tip = (f"Online, but the last request failed:\n{self._net_err}\n"
                   "Saved statistics are still used. Settings > Test connection shows more.")
        else:
            txt, bg, hv = "\u25CF  Online", "#1f9d55", "#25b866"
            tip = ("Online: asks the Lichess opening explorer for move statistics (results are cached).\n"
                   "Click to go offline.")
        self.online_btn.setText(txt)
        self.online_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {hv}; border: 1px solid {bg}; border-radius: 14px; "
            f"padding: 5px 14px; }} QPushButton:hover {{ background: {T()['card']}; }}")
        self.online_btn.setToolTip(tip)

    def xp_test(self):
        src, token = ("masters" if self.xp_source.currentData() == "masters" else "lichess"), self.xp_token.text().strip()
        ratings = self.xp_ratings()
        fen = chess.Board().fen()
        self.xp_test_btn.setEnabled(False)
        self.xp_test_btn.setText("Testing...")
        w = NetWorker(lambda: explorer_fetch(fen, src, ratings, token, timeout=10))
        w.done.connect(self._xp_test_done)
        self._net_test = w
        w.start()

    def _xp_test_done(self, res):
        self.xp_test_btn.setEnabled(True)
        self.xp_test_btn.setText("Test connection")
        if res[0] == "ok":
            d = explorer_parse(res[1], chess.Board())
            self._xp_load()
            self.xp[self.xp_cache_key(chess.Board())] = d
            self.xp_dirty = True
            self._net_err, self._net_block_until = "", 0.0
            self._style_online()
            self._redraw_hints()
            return QMessageBox.information(self.settings_dlg, "Online database",
                                           f"Connected. The start position has {d['n']:,} games.")
        token = self.xp_token.text().strip()
        code, msg = res[1], res[2]
        hint = {401: ("Lichess rejected the token. Create a new one and paste it in the field above."
                      if token else "Lichess wants a personal API token. Paste one in the field above."),
                403: "Lichess refused the request. Check the token.",
                429: "Too many requests. Wait a minute and try again."}.get(
                    code, "Check the internet connection (a firewall or proxy can block it).")
        QMessageBox.warning(self.settings_dlg, "Online database", f"{msg}\n\n{hint}")

    def _online_toggled(self, on):
        self.cfg.setValue("online", int(on))
        self._style_online()
        self._xp_tried.clear()
        self._net_block_until, self._net_msg, self._net_err = 0.0, "", ""
        self._check_token()
        self.say("Online: move statistics come from the Lichess explorer." if on
                 else "Offline: using saved statistics only.")
        self._redraw_hints()
        if on:
            self.xp_arrows()

    def _rating_sliders(self):
        """Two sliders (lowest / highest band of the Lichess database) kept in step with xp_lo / xp_hi."""
        from PySide6.QtWidgets import QSlider
        box, label = QWidget(), QLabel()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(label)
        sliders = []
        for combo, other, clamp in ((self.xp_lo, self.xp_hi, max), (self.xp_hi, self.xp_lo, min)):
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, combo.count() - 1)
            sl.setPageStep(1)
            sl.setTracking(False)  # one request when the handle is released, not one per step
            sl.setValue(combo.currentIndex())

            def moved(i, combo=combo, other=other, clamp=clamp):
                other.setCurrentIndex(clamp(other.currentIndex(), i))
                combo.setCurrentIndex(i)
            sl.valueChanged.connect(moved)
            v.addWidget(sl)
            sliders.append(sl)

        def sync(*_):
            for sl, combo in zip(sliders, (self.xp_lo, self.xp_hi)):
                sl.blockSignals(True)
                sl.setValue(combo.currentIndex())
                sl.blockSignals(False)
            label.setText(f"Rating {self.xp_lo.currentText()} to {self.xp_hi.currentText()}")
        self.xp_lo.currentIndexChanged.connect(sync)
        self.xp_hi.currentIndexChanged.connect(sync)
        sync()
        return box

    def _show_pct(self):
        a = getattr(self, "pct_act", None)
        return a is None or a.isChecked()

    def _pct_toggled(self, on):
        self.cfg.setValue("show_pct", int(on))
        self._redraw_hints()

    def _sync_src_acts(self):
        for i, act in enumerate(getattr(self, "_src_acts", [])):
            act.setChecked(i == self.xp_source.currentIndex())

    # ---- players: my games / an opponent's games ----
    def pl_names(self, role):
        """[(platform, username)] of the group, at most MAX_ACCOUNTS, from the Players window."""
        raw = self.cfg.value(f"pl_{role}_accts", None)
        if raw is None:  # earlier versions stored one Lichess and one Chess.com name
            out = [(plat, str(self.cfg.value(f"pl_{role}_{tag}", "")).strip())
                   for plat, tag in (("lichess", "li"), ("chesscom", "cc"))]
        else:
            try:
                out = [(a, str(n).strip()) for a, n in json.loads(str(raw))]
            except (ValueError, TypeError):
                out = []
        return [(a, n) for a, n in out if a in ("lichess", "chesscom") and n][:MAX_ACCOUNTS]

    def pl_games(self, role):
        out = []
        for plat, name in self.pl_names(role):
            g = self.pl.get((plat, name.lower()))
            if g is None:
                d = load_player(plat, name)
                g = self.pl[(plat, name.lower())] = d["games"] if d else []
            out += g
        return out

    def pl_color(self, role):
        mine = chess.WHITE if self.side.currentText() == "White" else chess.BLACK
        return mine if role == "me" else (not mine)

    def pl_status(self, role):
        names = self.pl_names(role)
        if not names:
            return "<i>No account entered.</i>"
        lines = []
        for plat, name in names:
            d = load_player(plat, name)
            label = "Lichess" if plat == "lichess" else "Chess.com"
            lines.append(f"{label} {html.escape(name)}: " + (
                f"{len(d['games'])} games (downloaded {time.strftime('%d %b %Y', time.localtime(d['fetched']))})"
                if d else "not downloaded yet"))
        return "<br>".join(lines)

    def pl_data(self, role, b):
        """Same shape as an explorer answer: {"n", "m": {uci: games}, "s": {uci: average score}}."""
        games = self.pl_games(role)
        if not games:
            return None
        color, speeds = self.pl_color(role), tuple(self.xp_speeds())
        ck = (role, color, speeds, len(games), tuple(self.pl_names(role)))
        if ck not in self._pl_idx:
            self._pl_idx = {ck: build_player_index(games, color, speeds)}
        ent = self._pl_idx[ck].get(key(b))
        if not ent:
            return None
        return {"n": sum(v[0] for v in ent.values()), "m": {u: v[0] for u, v in ent.items()},
                "s": {u: v[1] / v[0] for u, v in ent.items()}}

    def pl_fetch(self, role, done_cb):
        if not self.online_btn.isChecked():
            return done_cb("Offline: switch the header button to Online to download games.")
        names = self.pl_names(role)
        if not names:
            return done_cb("Enter at least one account name.")
        maxn, token = int(self.cfg.value("pl_max", 300)), self.xp_token.text().strip()

        def job(w):
            res = []
            for plat, name in names:
                try:
                    games = (fetch_lichess_games(name, maxn, token, w.log.emit) if plat == "lichess"
                             else fetch_chesscom_games(name, maxn, w.log.emit))
                    save_player(plat, name, games)
                    res.append((plat, name, len(games), None))
                except ExplorerError as ex:
                    res.append((plat, name, 0, "account not found" if ex.code == 404 else str(ex)))
            return res
        w = Worker(job)
        w.log.connect(self.console.appendPlainText)
        w.done.connect(lambda res: self._pl_fetched(res, done_cb))
        self.workers.add(w)
        w.finished.connect(lambda w=w: self.workers.discard(w))
        w.start()

    def _pl_fetched(self, res, done_cb):
        self.pl, self._pl_idx = {}, {}
        msgs = [f"{'Lichess' if p == 'lichess' else 'Chess.com'} {n}: " + (f"{c} games downloaded" if e is None else e)
                for p, n, c, e in (res or [])]
        text = "; ".join(msgs) or "Download failed (see the console)."
        self.say(text)
        self._redraw_hints()
        done_cb(text)

    def pl_report(self, role):
        games = self.pl_games(role)
        if not games:
            return QMessageBox.information(self, "Players", "No games downloaded yet. Enter the account name(s) "
                                                            "and press Download games first.")
        color = self.pl_color(role)
        side = "White" if color == chess.WHITE else "Black"
        names = ", ".join(n for _p, n in self.pl_names(role))
        title = f"My games as {side} ({names})" if role == "me" else f"Opponent {names} as {side}"
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(760, 680)
        lay = QVBoxLayout(dlg)
        view = QTextBrowser()
        view.setHtml("<p>Preparing the report...</p>")
        speeds, book = tuple(self.xp_speeds()), dict(self.book)
        if role == "opp":
            meta = read_json(HERE / "players" / "meta.json", {})
            games = sorted(games, key=lambda g: meta.get(g[3], ["", "", ""])[2], reverse=True)
        clocks = read_json(HERE / "players" / "clocks.json", {}) if role == "opp" else {}
        ready = {"body": ""}

        def make(_w):
            body = build_report(games, color, speeds, book, role, self.name_of, title)
            if role == "opp":
                body = (f"<h2>Scouting report: {html.escape(names)}</h2>"
                        + scout_report(games, speeds, self.name_of, clocks) + "<hr>" + body)
            return body
        lay.addWidget(view)
        if role == "opp":
            scan = QPushButton("Engine scan of their last 20 games (finds their typical mistakes)")
            scan.setEnabled(False)
            lay.addWidget(scan)
            sample = [g for g in games if g[2] in speeds][:20]
            alive = [True]
            dlg.finished.connect(lambda _r: alive.__setitem__(0, False))
            body_ready = lambda: scan.setEnabled(bool(self.engine))  # noqa: E731

            def evaluate(board):
                with self.engine_lock:
                    infos = self.engine.analyse(board, chess.engine.Limit(time=0.08), multipv=2)
                return [(i["score"].pov(board.turn).score(mate_score=10000), i["pv"][0])
                        for i in infos if i.get("pv")]

            def job(w):
                rows = []
                for n, g in enumerate(sample, 1):
                    if not alive[0]:
                        break
                    rows.append(analyse_game(g, clocks.get(g[3]), evaluate)[0])
                    w.score.emit(n)
                return rows

            def done(rows):
                if not alive[0]:
                    return
                if not rows:
                    return scan.setText("The scan failed; see the error log.")
                text = "<h3>Engine scan</h3><table cellpadding=4><tr><th>Phase</th><th>Moves</th>" \
                       "<th>Serious errors</th><th>Main kind</th><th>Confidence</th></tr>"
                for f in assess(rows):
                    rate = f"{100 * f['errors'] / f['moves']:.0f}%" if f["moves"] else "-"
                    text += (f"<tr><td>{f['phase']}</td><td>{f['moves']}</td><td>{rate}</td>"
                             f"<td>{f['kind'] or '-'}</td><td>{f['confidence']}</td></tr>")
                view.setHtml(text + "</table><hr>" + ready["body"])
                scan.setText("Engine scan finished")

            def run_scan():
                scan.setEnabled(False)
                _start(self, job, done, lambda n: alive[0] and scan.setText(f"Scanning game {n}/{len(sample)}..."))
            scan.clicked.connect(lambda _=False: run_scan())
        self._report_dlg = dlg

        def shown(body):
            if self._report_dlg is not dlg:
                return  # a newer report replaced this one
            ready["body"] = body or "<p>The report failed; see the error log.</p>"
            view.setHtml(ready["body"])
            if role == "opp" and body:
                body_ready()
        _start(self, make, shown)
        dlg.show()

    def open_players_dialog(self):
        if getattr(self, "_pl_dlg", None) is None:
            self._pl_dlg = PlayersDialog(self)
        self._pl_dlg.refresh_status()
        self._pl_dlg.show()
        self._pl_dlg.raise_()

    def open_token_dialog(self):
        self.cfg.setValue("token_prompted", 1)
        ratings = self.xp_ratings()
        dlg = TokenDialog(self, self.xp_token.text().strip(),
                          "masters" if self.xp_source.currentData() == "masters" else "lichess", ratings)
        if dlg.exec():
            had = bool(self.xp_token.text().strip())
            self.xp_token.setText(dlg.token())
            self._xp_settings_changed()
            self.say("Lichess token saved." if dlg.token() else
                     ("Lichess token removed." if had else "No token entered."))

    def _first_run_token(self):
        """Once per installation: offer the token tutorial to a user who is online without a token."""
        if not self.isVisible():  # the start-up animation is still running
            return QTimer.singleShot(600, self._first_run_token)
        if (self.online_btn.isChecked() and not self.xp_token.text().strip()
                and str(self.cfg.value("token_prompted", "0")) != "1"):
            self.open_token_dialog()

    def _xp_settings_changed(self):
        self.cfg.setValue("xp_src", self.xp_source.currentData())
        self.cfg.setValue("xp_lo", self.xp_lo.currentData())
        self.cfg.setValue("xp_hi", self.xp_hi.currentData())
        self.cfg.setValue("xp_speeds", ",".join(self.xp_speeds()))
        self.cfg.setValue("xp_token", self.xp_token.text().strip())
        self.cfg.setValue("opp_freq", int(self.opp_freq.isChecked()))
        self._xp_tried.clear()
        self._net_block_until = 0.0
        if self._net_err != self.TOKEN_NEEDED:
            self._net_err = ""
        self._check_token()
        self._redraw_hints()
        self.xp_arrows()
        src = self.xp_source.currentData()
        if src in ("me", "opp") and not self.pl_games(src):
            self.say("No downloaded games for this source yet. Open Menu > Players... to download them.")

    def _xp_load(self):
        if self._xp_loaded:
            return
        self._xp_loaded = True
        try:
            d = json.loads((HERE / "explorer_cache.json").read_text(encoding="utf-8"))
            if isinstance(d, dict):
                self.xp = d
        except (OSError, ValueError):
            pass

    def xp_ratings(self):
        """Rating bands of the Lichess explorer between the two limits chosen in Settings."""
        lo, hi = int(self.xp_lo.currentData()), int(self.xp_hi.currentData())
        return [r for r in RATING_BUCKETS if lo <= r <= hi] or [lo]

    def xp_speeds(self):
        return [sp for sp in SPEEDS if self.xp_speed[sp].isChecked()] or ["blitz", "rapid", "classical"]

    def xp_cache_key(self, b):
        if self.xp_source.currentData() == "masters":
            return f"masters|{key(b)}"
        r = self.xp_ratings()
        return f"lichess|{r[0]}-{r[-1]}|{','.join(self.xp_speeds())}|{key(b)}"

    def xp_data(self, b):
        """Move statistics of the position: the explorer cache or, for 'My / Opponent's games', the player files."""
        src = self.xp_source.currentData()
        if src in ("me", "opp"):
            return self.pl_data(src, b)
        self._xp_load()
        return self.xp.get(self.xp_cache_key(b))

    def xp_shares(self, b):
        """{uci: percent of the games played in this position} from the cache, {} if unknown."""
        d = self.xp_data(b)
        if not d or not d.get("n"):
            return {}
        return {u: 100.0 * g / d["n"] for u, g in d["m"].items()}

    TOKEN_NEEDED = "Lichess requires a free personal token for the explorer. Open Menu > Lichess token... for the guide."

    def _check_token(self):
        """Without a token Lichess answers 401 to every explorer request, so do not even ask."""
        if (self.online_btn.isChecked() and self.xp_source.currentData() in ("lichess", "masters")
                and not self.xp_token.text().strip()):
            self._net_err = self.TOKEN_NEEDED
        elif self._net_err == self.TOKEN_NEEDED:
            self._net_err = ""
        self._style_online()

    def xp_missing(self, b):
        ck = self.xp_cache_key(b)
        self._xp_load()
        return (self.online_btn.isChecked() and self.xp_source.currentData() in ("lichess", "masters")
                and self.xp_token.text().strip() and ck not in self.xp and ck not in self._xp_tried
                and time.time() >= self._net_block_until and not b.is_game_over())

    def xp_fetch(self, b, then):
        """Make sure the statistics of `b` are cached (when online), then call `then` on the GUI thread.
        One request at a time, as Lichess asks; on any problem `then` still runs, with whatever the cache has."""
        if not self.xp_missing(b):
            return QTimer.singleShot(0, then)
        self._xp_tried.add(self.xp_cache_key(b))
        self._net_q = self._net_q[-5:] + [(self.xp_cache_key(b), b.copy(), then)]
        self._net_next()

    def _net_next(self):
        if self._net and self._net.isRunning():
            return
        while self._net_q:
            ck, b, then = self._net_q.pop(0)
            self._xp_load()
            if ck in self.xp or not self.online_btn.isChecked() or time.time() < self._net_block_until:
                QTimer.singleShot(0, then)
                continue
            fen, src = b.fen(), self.xp_source.currentData()
            ratings, speeds, token = self.xp_ratings(), self.xp_speeds(), self.xp_token.text().strip()
            w = NetWorker(lambda fen=fen, src=src, ratings=ratings, token=token, sp=speeds:
                          explorer_fetch(fen, src, ratings, token, speeds=sp))
            w.done.connect(lambda res, ck=ck, b=b, then=then: self._net_done(ck, b, then, res))
            w.finished.connect(self._net_next)
            self._net = w
            w.start()
            return

    def _net_done(self, ck, b, then, res):
        if res[0] == "ok":
            try:
                self.xp[ck] = explorer_parse(res[1], b)
                self.xp_dirty = True
                self._net_msg, self._net_err = "", ""
                self._style_online()
            except (ValueError, TypeError, AttributeError) as ex:
                res = ("err", 0, f"unexpected answer ({ex})")
        if res[0] == "err":
            code, msg = res[1], res[2]
            wait, hint = 20, "using the saved statistics"
            if code == 429:
                wait, hint = 60, "Lichess asked to slow down; pausing for a minute"
            elif code in (401, 403):
                wait = 300
                hint = ("Lichess rejected the token: create a new one" if self.xp_token.text().strip()
                        else "Lichess wants a personal API token: open Menu > Lichess token...")
            if msg != self._net_msg:
                self.say(f"Online database: {msg}, {hint}.")
                self._net_msg = msg
            self._net_block_until = time.time() + wait
            self._net_err = msg
            self._style_online()
        then()

    def xp_arrows(self):
        """Fetch the statistics for the arrows of the position on the board."""
        b = self.board
        if not self.xp_missing(b):
            return
        k = key(b)
        self.xp_fetch(b, lambda: key(self.board) == k and self._redraw_hints())

    def hint_arrows(self, with_live=True):
        """Arrows for the side to move, identical in every mode: green = opening tree (shallow named
        lines and the loaded repertoire), red = live engine lines within the tolerance of Settings."""
        k = key(self.board)
        named = self.named_moves(k)
        out = []

        def add(m, col):
            if all((m.from_square, m.to_square) != a[:2] for a in out):
                out.append((m.from_square, m.to_square, col))
        for m in self.moves_at(k):
            add(m, "g" if m.uci() in named or k in self.book else "r")
        if with_live:
            for u in sorted(named):
                add(chess.Move.from_uci(u), "g")
            for u, _cp in self.engine_cands(self.board):
                add(chess.Move.from_uci(u), "r")
        self.bw.hint_text = {}
        if with_live:  # share of the games in the database, when known
            sh, by = (self.xp_shares(self.board) if self._show_pct() else {}), {}
            for u, pc in sh.items():
                m = chess.Move.from_uci(u)
                by[(m.from_square, m.to_square)] = by.get((m.from_square, m.to_square), 0) + pc
            if sh:
                for f, t, _c in out:
                    pc = by.get((f, t), 0)
                    self.bw.hint_text[(f, t)] = f"{pc:.0f}%" if pc >= 1 else "<1%"
        return out

    def toggle_arrows(self, on):
        self.cfg.setValue("arrows_all", int(on))
        if self.mode.currentText() != "Explore":
            self.bw.hints = []
            self.refresh()

    def _play_analyse(self):
        """Train / Play: run the live engine on the position the user has to answer."""
        b, k = self.board, key(self.board)
        if (self.mode.currentText() == "Explore" or not self.active or not self.arrows_act.isChecked()
                or b.turn != self.user or b.is_game_over()):
            return
        self.xp_arrows()
        if not self.engine or k in self.analysed:
            return
        if self.engine_pending or (self.worker and self.worker.isRunning()):
            return QTimer.singleShot(100, self._play_analyse)
        self.analysed.add(k)
        self.run(self.ext_job(b.copy()), lambda c, kk=k: self._play_store(kk, c))

    def _play_store(self, k, cands):
        if cands is None:
            return self.say("Engine unavailable; no engine lines for this position.")
        self.ext[k] = cands
        self.ext_dirty = True
        self.queue_panel()
        if key(self.board) == k and self.active and self.arrows_act.isChecked():
            self.bw.hints = self.hint_arrows()  # redraw the arrows only
            self.bw.update()

    def keep_branch(self):
        """Remember the line on the board, so that trying another move does not lose it."""
        line = [m.uci() for m in self.board.move_stack]
        if self.mode.currentText() == "Explore" and line and merge_line(self.draft, line):
            del self.draft[:-200]  # the newest 200 branches
            self.cfg.setValue("draft_lines", json.dumps(self.draft))

    def explore_refresh(self):
        self.keep_branch()
        b, k = self.board, key(self.board)
        self.bw.hints = self.hint_arrows()
        self.refresh()
        self.xp_arrows()
        if (self.engine and k not in self.analysed and not b.is_game_over()
                and not (self.worker and self.worker.isRunning())):
            self.analysed.add(k)
            self.run(self.ext_job(b.copy()), lambda c, kk=k: self.explore_store(kk, c))

    def explore_store(self, k, cands):
        if cands is None:
            return self.say("Engine unavailable; no engine lines for this position.")
        if self.worker:
            self.worker.wait()
        self.ext[k] = cands
        self.ext_dirty = True
        if self.mode.currentText() == "Explore":
            self.explore_refresh()

    def explore_move(self, mv):
        if self.fwd and self.fwd[-1] == mv:
            self.fwd.pop()
        else:
            self.fwd.clear()
        self.push(mv)
        self.explore_refresh()

    def _play_busy(self):
        return self.engine_pending or (self.worker and self.worker.isRunning())

    def nav_first(self):
        mode = self.mode.currentText()
        if mode not in ("Explore", "Play") or not self.board.move_stack:
            return
        if mode == "Play" and self._play_busy():
            return
        self.bw.stop_anim()
        while self.board.move_stack:
            self.fwd.append(self.board.pop())
        (self._nav_done if mode == "Explore" else self._play_nav_done)()

    def nav_back(self):
        mode = self.mode.currentText()
        if mode not in ("Explore", "Play") or not self.board.move_stack:
            return
        if mode == "Play" and self._play_busy():
            return  # Play: single-ply takeback only, whoever's move it was
        self._step_back()
        (self._nav_done if mode == "Explore" else self._play_nav_done)()

    def nav_fwd(self):
        mode = self.mode.currentText()
        if mode not in ("Explore", "Play") or not self.fwd:
            return
        if mode == "Play" and self._play_busy():
            return
        self._step_fwd(self.fwd.pop())
        (self._nav_done if mode == "Explore" else self._play_nav_done)()

    def nav_last(self):
        mode = self.mode.currentText()
        if mode not in ("Explore", "Play") or not self.fwd:
            return
        if mode == "Play" and self._play_busy():
            return
        self.bw.stop_anim()
        while self.fwd:
            self.board.push(self.fwd.pop())
        (self._nav_done if mode == "Explore" else self._play_nav_done)()

    def _nav_done(self):
        b = self.board
        self.bw.last = b.peek() if b.move_stack else None
        self.bw.arrows, self.bw.marks, self.bw.hints = [], [], []
        self.bw.sel, self.bw.targets = None, set()
        self.explore_refresh()

    def _play_nav_done(self):
        b = self.board
        self.bw.last = b.peek() if b.move_stack else None
        self.bw.arrows, self.bw.marks, self.bw.hints = [], [], []
        self.bw.sel, self.bw.targets = None, set()
        self.active = True
        self.refresh()
        self.play_next()  # won't auto-fire the engine while a redo (self.fwd) is pending

    def update_nav(self):
        m, have, fw = self.mode.currentText(), bool(self.board.move_stack), bool(self.fwd)
        on = m in ("Explore", "Play")
        for btn, cond in zip(self.nav, (on and have, on and have, on and fw, on and fw)):
            btn.setEnabled(cond)
        for w in (self.save_btn, self.save_act):
            w.setEnabled(on and (have or fw or bool(self.draft)))

    def book_rows(self):
        """Next repertoire move(s) at the current position. In Train mode these stay hidden
        until the position has been failed/revealed, so the panel never spoils the quiz."""
        mode = self.mode.currentText()
        if mode not in ("Explore", "Train"):
            return []
        b, k = self.board, key(self.board)
        if k in self.book:
            if mode == "Train" and self.active and b.turn == self.user and k not in self.failed:
                return [("Next book move(s)", "(hidden - play a move or press Reveal)")]
            return [("Next book move(s)", ", ".join(b.san(m) for m in self.book[k]))]
        if mode == "Train" and k not in self.failed:
            return [("Next book move(s)", "(hidden - play a move or press Reveal)")]
        en = ", ".join(b.san(m) for m in self.moves_at(k))
        return [("Next book move(s)", "-"), ("Engine line", en or ("(analysing...)" if self.engine else "-"))]

    def set_skill(self, v):  # called from engine jobs; keeps analysis at full strength
        if self.engine_skill != v:
            try:
                self.engine.configure({"Skill_Level": v})
                self.engine_skill = v
            except Exception:
                pass

    # ------------------------------------------------------------- play vs Lankeshwara
    def play_start(self):
        if not self.engine:
            return self.say("Select the UCI engine first (File > Select UCI Engine).")
        if self.worker and self.worker.isRunning():
            return self.say("Engine is busy; try again in a moment.")
        self.board.reset()
        self.user = chess.WHITE if self.side.currentText() == "White" else chess.BLACK
        self.bw.last, self.bw.flipped = None, self.user == chess.BLACK
        self.bw.arrows, self.bw.marks, self.bw.hints = [], [], []
        self.bw.sel, self.bw.targets = None, set()
        self.active, self.engine_pending, self.fwd = True, False, []
        self.persona.close_question()
        self.persona.moves_seen = 0
        self.persona.greet()
        self.bw.stop_anim()
        self.say(f"New game: you play {self.side.currentText()} against Lankeshwara "
                 f"(Skill {self.skill.value()}, {self.ms.value()} ms/move).")
        self.refresh()
        self.play_next()

    def play_next(self):
        b = self.board
        if not self.active or self.hold_for_answer(self.play_next):
            return
        if b.is_game_over():
            o = b.outcome()
            why = o.termination.name.lower().replace("_", " ") if o else ""
            self.say(f"Game over: {b.result()} ({why}).")
            self.active = False
            self.bw.locked = True
            return
        self.bw.locked = b.turn != self.user
        if b.turn != self.user and not self.fwd:
            QTimer.singleShot(self.delay.value() + self.bw.anim_left(), self.play_engine_move)

    def play_engine_move(self):
        b = self.board
        if (not self.active or self.mode.currentText() != "Play" or b.turn == self.user
                or b.is_game_over() or self.engine_pending):
            return
        if self.worker and self.worker.isRunning():
            return QTimer.singleShot(100, self.play_engine_move)
        self.engine_pending = True
        self.run(self.play_job(b.copy()), lambda m, k=key(b): self.on_engine_reply(k, m))

    def on_engine_reply(self, k, mv):
        self.engine_pending = False
        if not self.active or self.mode.currentText() != "Play" or key(self.board) != k:
            return
        if mv is None:
            self.say("Lankeshwara did not return a move (see the console).")
            self.bw.locked = False
            return
        self.say(f"Lankeshwara: {self.board.san(mv)}")
        self.push(mv)
        self.refresh()
        mine = loose_pieces(self.board, self.user)
        if mine:
            q = mine[0][1]
            coach = self.persona.coach_a
            piece = chess.piece_name(self.board.piece_type_at(q))
            piece = coach.data.get("piece_names", {}).get(piece, piece)
            text = coach.line("THREAT", piece=piece, square=chess.square_name(q))
            self.persona.say("warn", text or f"Watch out, your {piece} on {chess.square_name(q)} is under threat!",
                             opener=False)
        self.play_next()

    def play_job(self, board):
        secs, skill, kb = self.ms.value() / 1000, self.skill.value(), key(board)

        def run(w):
            self.set_skill(skill)
            lastd = -1
            with self.engine.analysis(board, chess.engine.Limit(time=secs)) as a:
                for inf in a:
                    if inf.get("depth") and inf["depth"] != lastd and "score" in inf and "pv" in inf:
                        lastd = inf["depth"]
                        sc = inf["score"].white()
                        w.score.emit((sc.score(mate_score=10000), sc.mate(), kb))
                        w.log.emit(fmt(board, inf))
                return a.wait().move
        return lambda w: self.call(w, lambda: run(w))

    # ------------------------------------------------------------- branches panel
    def name_of(self, k):
        if self._names is None:
            self._names = {}
            for e in self.lib:
                b = chess.Board()
                for u in e["moves"]:
                    b.push_uci(u)
                self._names.setdefault(key(b), f'{e["eco"]} {e["name"]}')
        return self._names.get(k)

    def count_lines(self, sb, memo, depth=0):
        k = key(sb)
        if k in memo:
            return memo[k]
        memo[k] = 1
        mvs = self.book.get(k)
        if mvs and depth < 100:
            total = 0
            for m in mvs:
                sb.push(m)
                total += self.count_lines(sb, memo, depth + 1)
                sb.pop()
            memo[k] = total
        return memo[k]

    def refresh_branches(self):
        self.branches.clear()
        b, k = self.board, key(self.board)
        mk = (self.rep, len(self.book))
        if mk != self._memo_key:
            self._line_memo, self._memo_key = {}, mk
        rows = []
        sh = self.xp_shares(b) if self._show_pct() else {}
        xd = self.xp_data(b) or {}

        def pct(m):
            u = m.uci()
            txt = f"   {sh[u]:.0f}%" if sh.get(u, 0) >= 1 else ("   <1%" if sh else "")
            if txt and u in xd.get("s", {}):  # player sources also know the result
                txt += f" ({xd['m'][u]}x, {xd['s'][u] * 100:.0f}% score)"
            return txt
        if k in self.book:
            sb = b.copy()
            for m in self.book[k]:
                san = b.san(m)
                sb.push(m)
                n, nm = self.count_lines(sb, self._line_memo), self.name_of(key(sb))
                sb.pop()
                rows.append((m, f"{san:<8}{n:>4} line{'s' if n != 1 else ' '}{pct(m)}" + (f"   {nm}" if nm else "")))
        else:
            seen = []
            for u, cp in self.engine_cands(b):
                if u in seen:
                    continue
                seen.append(u)
                m = chess.Move.from_uci(u)
                rows.append((m, f"{b.san(m):<8}{(cp if b.turn else -cp) / 100:+.2f}   engine{pct(m)}"))
        for m, text in rows:
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, m.uci())
            self.branches.addItem(it)

    def on_branch(self, item):
        if self.mode.currentText() == "Explore":
            self.explore_move(chess.Move.from_uci(item.data(Qt.UserRole)))

    def on_branch_hover(self, item):
        """Explore/Train: preview the eval bar for a candidate move without playing it."""
        if self.mode.currentText() not in ("Explore", "Train"):
            return
        uci = item.data(Qt.UserRole)
        if not uci:
            return
        b = self.board.copy()
        b.push(chess.Move.from_uci(uci))
        self._preview_bar(b)
        self.preview_note(chess.Move.from_uci(uci))

    def on_history_click(self, item):
        self.goto_ply(item.data(Qt.UserRole))

    def goto_ply(self, ply):
        """Jump the board to the position after `ply` plies (Explore / Play only)."""
        mode = self.mode.currentText()
        if mode not in ("Explore", "Play"):
            return
        if mode == "Play" and self._play_busy():
            return
        full = self._full_line()
        if ply == len(self.board.move_stack) or not 0 <= ply <= len(full):
            return
        while self.board.move_stack:
            self.fwd.append(self.board.pop())
        self.bw.stop_anim()
        for mv in full[:ply]:
            self.board.push(mv)
        self.fwd = list(reversed(full[ply:]))
        if mode == "Explore":
            self._nav_done()
        else:
            self._play_nav_done()

    def on_graph_hover(self, ply):
        """Hovering a dot on the eval graph previews that position on the eval bar."""
        if ply < 0 or self.mode.currentText() not in ("Explore", "Train"):
            return self.update_bar()
        b = chess.Board()
        for mv in self._full_line()[:ply]:
            b.push(mv)
        self._preview_bar(b)

    def on_history_hover(self, item):
        """Explore/Train: preview the eval bar for a position earlier in the move list."""
        if self.mode.currentText() not in ("Explore", "Train"):
            return
        ply = item.data(Qt.UserRole)
        b = chess.Board()
        for mv in self.board.move_stack[:ply]:
            b.push(mv)
        self._preview_bar(b)

    def reveal(self):
        k = key(self.board)
        moves = self.moves_at(k)
        if self.active and self.board.turn == self.user and moves:
            self.failed.add(k)
            self.prog.wrong(k)
            self.score(k, False)
            self.say(S["reveal"].format(moves=", ".join(self.board.san(m) for m in moves)))
            self.bw.hints = self.hint_arrows(with_live=False)
            self.bw.update()

    def reset_reps(self):
        if not self.prog:
            return self.say("Load a repertoire first (File > Opening Library...).")
        if QMessageBox.question(self, "Reset reps", f"Reset all review progress for '{self.rep}'?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        folder = HERE / "progress"
        try:  # keep a copy in case the reset was a mistake
            folder.mkdir(exist_ok=True)
            backup = folder / f"reset_backup_{time.strftime('%Y%m%d_%H%M%S')}.json"
            backup.write_text(json.dumps(self.prog.data), encoding="utf-8")
        except (OSError, TypeError) as ex:
            return self.say(f"Could not back up the progress, nothing was reset: {ex}")
        self.prog.data["pos"], self.prog.data["opp"] = {}, {}
        self.prog.save()
        self.cycle, self.answered, self.learned, self.mistakes = 0, 0, 0, {}
        self.failed.clear()
        self.on_mode(self.mode.currentText())  # back to the start position
        self.say(f"Reps reset. Backup: {backup.name}")

    def end_cycle(self):
        self.bw.locked = True
        self.prog.save()
        self.save_ext()
        a, n = self.coverage()
        self.say(S["cycle"].format(n=self.cycle, a=a, b=n))
        if self.loop.isChecked():
            QTimer.singleShot(1200, self.loop_start)
        else:
            self.active = False
            if self.answered:
                QTimer.singleShot(400, self.show_summary)

    def loop_start(self):
        if self.mode.currentText() == "Train" and self.loop.isChecked():
            self.start()

    def coverage(self):
        white = self.user == chess.WHITE
        ck = (self.rep, len(self.book), white)
        if getattr(self, "_cov_key", None) != ck:
            self._cov_key = ck
            self._cov_keys = [k for k in self.book if (k.split()[1] == "w") == white]
        pos = self.prog.data["pos"]
        return sum(1 for k in self._cov_keys if pos.get(k, {}).get("box", 0) >= 1), len(self._cov_keys)

    # ----------------------------------------------------------- engine
    # ------------------------------------------------ engine-extended repertoire
    def load_ext(self):
        self.ext_path = HERE / "engine_cache.json"  # raw engine analyses, filtered by the Settings when read
        if self.ext_loaded:
            return
        self.ext_loaded = True
        if self.ext_path.exists():
            try:
                data = json.loads(self.ext_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("not a position table")
                self.ext = data
                self.say(f"Engine cache: {len(self.ext)} positions.")
            except (ValueError, OSError) as ex:
                bad = self.ext_path.with_suffix(".corrupt")
                self.ext_path.replace(bad)
                self.say(f"engine_cache.json unreadable ({ex}); moved to {bad.name}. Starting with an empty cache.")

    def save_xp(self):
        if self.xp_dirty:
            try:
                path = HERE / "explorer_cache.json"
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.xp, separators=(",", ":")), encoding="utf-8")
                tmp.replace(path)
                self.xp_dirty = False
            except OSError as ex:
                self.say(f"Could not save the statistics cache: {ex}")

    def save_ext(self):
        self.save_xp()
        if self.ext_path and self.ext_dirty:
            try:
                tmp = self.ext_path.with_suffix(".tmp")  # atomic write: never leaves a half-written cache
                tmp.write_text(json.dumps(self.ext, separators=(",", ":")), encoding="utf-8")
                tmp.replace(self.ext_path)
                self.ext_dirty = False
            except OSError as ex:
                self.say(f"Could not save engine cache: {ex}")

    def moves_at(self, k):
        if k in self.book:
            return self.book[k]
        return [chess.Move.from_uci(c[0]) for c in self.engine_cands(self.board)]

    def store_ext(self, k, cands):
        if cands is None:
            self.say("Engine unavailable; cycle stopped. Board unlocked for free play.")
            self.active = False
            self.bw.locked = False
            return
        self.ext[k] = cands
        self.ext_dirty = True
        self.queue_panel()
        self.advance()

    def restart_engine(self):
        try:
            self.engine.quit()
        except Exception:
            pass
        self.engine = chess.engine.SimpleEngine.popen_uci(self.engine_path, **NO_WINDOW)
        self.engine.configure({"Hash": 256, "Threads": 2})
        self.engine_skill = 21

    def call(self, w, fn):
        try:
            return fn()
        except (chess.engine.EngineError, OSError, TimeoutError) as ex:
            w.log.emit(f"Engine error ({type(ex).__name__}: {ex}). Restarting Lankeshwara...")
            self.restart_engine()
            return fn()

    def ext_job(self, board):
        secs = self.ms.value() / 1000  # read widgets on the GUI thread only
        kb = key(board)

        def run(w):
            self.set_skill(21)
            last, lastd = {}, -1
            limit = chess.engine.Limit(time=secs)
            with self.engine.analysis(board, limit, multipv=max(board.legal_moves.count(), 1)) as a:
                for inf in a:
                    if "pv" not in inf or "score" not in inf:
                        continue
                    r = inf.get("multipv", 1)
                    last[r] = inf
                    if r == 1 and inf.get("depth") != lastd:
                        lastd = inf.get("depth")
                        sc = inf["score"].white()
                        w.score.emit((sc.score(mate_score=10000), sc.mate(), kb))
                        w.log.emit(fmt(board, inf))
                a.wait()
            c = []
            for r in sorted(last):
                u = last[r]["pv"][0].uci()
                if all(u != x[0] for x in c):
                    c.append([u, last[r]["score"].pov(board.turn).score(mate_score=10000)])
            c.sort(key=lambda x: -x[1])
            return [x for x in c if x[1] >= c[0][1] - ENGINE_CACHE_CP] if c else []
        return lambda w: self.call(w, lambda: run(w))

    def run(self, job, on_done):
        def locked(w):
            with self.engine_lock:
                return job(w)
        w = Worker(locked)
        w.log.connect(self.console.appendPlainText)
        w.score.connect(self.set_bar)
        w.done.connect(on_done)
        self.worker = w
        self.workers.add(w)
        w.finished.connect(lambda w=w: self.workers.discard(w))
        w.start()

    def judge_job(self, board, mv, book_mv):
        secs = self.ms.value() / 1000

        def run(w):
            self.set_skill(21)
            sb = move_score(self.engine, board, book_mv, board.turn, secs)
            su = move_score(self.engine, board, mv, board.turn, secs)
            w.log.emit(f"Evaluation (user): played {board.san(mv)} {su/100:+.2f} | "
                       f"repertoire {board.san(book_mv)} {sb/100:+.2f} | delta {(su-sb)/100:+.2f}")
            return su - sb
        return lambda w: self.call(w, lambda: run(w))

    def set_bar(self, ev):
        cp, mate, k = ev
        if k == key(self.board):  # ignore results for a position we already left
            self.bar.flipped = self.bw.flipped
            self.bar.set_eval(None if mate is not None else cp, mate)

    def _preview_bar(self, b):  # eval of board `b` from the cache, White's point of view
        self.bar.flipped = self.bw.flipped
        c = self.ext.get(key(b))
        if not c:
            return self.bar.set_eval()
        cp = c[0][1] if b.turn else -c[0][1]
        if abs(cp) >= 9000:
            n = max(10000 - abs(cp), 1)
            self.bar.set_eval(None, n if cp > 0 else -n)
        else:
            self.bar.set_eval(cp)

    def update_bar(self):  # instant value from the cache; live analysis refines it
        self._preview_bar(self.board)

    def _full_line(self):  # moves played + redo moves, so the graph does not shrink when you step back
        return list(self.board.move_stack) + list(reversed(self.fwd))

    def eval_line(self):
        """(values, labels, current): White-POV cp after 0..N plies from the cache (None = unknown)."""
        def cp_of(bd):
            c = self.ext.get(key(bd))
            return None if not c else (c[0][1] if bd.turn else -c[0][1])

        b = chess.Board()
        vals, labels = [cp_of(b)], ["Start"]
        for i, mv in enumerate(self._full_line(), 1):
            san = b.san(mv)
            b.push(mv)
            labels.append(f"{(i + 1) // 2}{'.' if i % 2 else '...'} {san}")
            vals.append(cp_of(b))
        return vals, labels, len(self.board.move_stack)

    def refresh_history(self):
        self.history.blockSignals(True)
        self.history.clear()
        b, stack = chess.Board(), self.board.move_stack
        row = -1
        for i in range(0, len(stack), 2):
            wsan = b.san(stack[i])
            b.push(stack[i])
            bsan = None
            if i + 1 < len(stack):
                bsan = b.san(stack[i + 1])
                b.push(stack[i + 1])
            text = f"{i // 2 + 1}.  {wsan}" + (f"   {bsan}" if bsan else "")
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, i + (2 if bsan else 1))  # ply reached at the end of this row
            self.history.addItem(it)
            row = self.history.count() - 1
        if row >= 0:
            self.history.setCurrentRow(row)
        self.history.blockSignals(False)

    def refresh(self):
        self.queue_panel()
        b = self.board
        a, n = self.coverage() if self.prog else (0, 0)
        t = T()
        mode, k = self.mode.currentText(), key(b)
        if k in self.book:
            status, scolor = "In repertoire", t["good"]
        elif self.book:
            status = "Deviation - out of repertoire" if mode == "Train" else "Out of repertoire"
            scolor = t["bad"] if mode == "Train" else t["warn"]
        else:
            status, scolor = "No repertoire loaded", t["muted"]
        rows = [("Repertoire", f"{self.rep or '-'} ({len(self.book)} positions)"),
                ("Cycle", f"{self.cycle}   Ply {len(b.move_stack)}   {'White' if b.turn else 'Black'} to move"),
                ("Coverage", f"{a}/{n} positions"),
                ("Opening", self.name_of(k) or "-"),
                ("Status", status, scolor)] + self.book_rows()
        info = {r[0]: r for r in rows}
        head = (f'<p style="font-size:15pt;color:{t["text"]}">{html.escape(self.name_of(k) or "Opening")}</p>'
                f'<p style="font-size:12pt;color:{scolor}">{status}</p>'
                f'<p style="font-size:20pt;color:{t["text"]}">{a}/{n} '
                f'<span style="font-size:10pt;color:{t["muted"]}">positions mastered</span></p>')
        body = "".join(
            f'<tr><td style="color:{t["muted"]};padding-right:12px">{html.escape(r[0])}</td>'
            f'<td style="color:{t["text"]}">{html.escape(r[1])}</td></tr>'
            for name, r in info.items() if name not in ("Opening", "Status", "Coverage"))
        self.tree.setHtml(head + f'<table cellspacing="3">{body}</table>')
        self.refresh_strip()
        if mode != "Explore" and self.arrows_act.isChecked():
            self.bw.hints = self.hint_arrows() if self.active else []
            QTimer.singleShot(0, self._play_analyse)
        self.refresh_history()
        self.eval_graph.set_data(*self.eval_line())
        self.bw.update()
        self.update_bar()
        self.update_nav()
        self.update_captured()
        self.refresh_note()
        if mode == "Explore" or (mode == "Train" and k in self.failed):
            self.refresh_branches()
        else:
            self.branches.clear()
        self.refresh_tree()

    # ------------------------------------------------------------- mode UI / handbook
    def sync_mode_ui(self):
        for w, cap in self._tb_labels.items():
            cap.setEnabled(w.isEnabled())
        self.rv_btn.setEnabled(self.mode.currentText() == "Train")
        self.update_banner()
        self.update_nav()

    def update_banner(self):
        t, mode = T(), self.mode.currentText()
        col = {"Train": t["accent"], "Explore": t["good"], "Play": t["warn"]}.get(mode, t["accent"])
        if mode == "Train":
            body = "Answer with your repertoire move; the app plays the opponent and scores your mistakes. " + (
                "Strict: only book moves count." if self.tmode.currentText() == "Strict" else
                f"Flexible: moves within {self.tol.value()} cp of the book move are accepted, not scored.")
        elif mode == "Explore":
            body = ("Browse freely, nothing is scored. Green = opening tree, red = live engine. "
                    "You move both sides; use \u25C0 \u25B6 to step through the line.")
        else:
            body = "A normal game against the engine. No repertoire, no scoring; \u25C0 takes back one ply."
        self.banner.setText(f'<b style="color:{col}">{mode.upper()}</b> &nbsp;{html.escape(tr(body))} '
                            f'<span style="color:{t["muted"]}">(F1 = handbook)</span>')
        self.banner.setStyleSheet(f"QLabel {{ background: {t['card']}; border: 1px solid {t['border']}; "
                                  f"border-left: 4px solid {col}; border-radius: {t['r']}px; padding: 5px 10px; }}")

    def open_handbook(self, tab=0):
        """About & Help: sections on the left, the page on the right. tab -1 opens About."""
        dlg, t = QDialog(self), T()
        dlg.setWindowTitle("About & Help")
        dlg.resize(1000, 720)
        nav, stack, search, result = QListWidget(), QStackedWidget(), QLineEdit(), QLabel()
        nav.setFixedWidth(230)
        nav.setStyleSheet("QListWidget::item { padding: 6px 8px; }")
        search.setPlaceholderText("Search help, then press Enter for the next match")
        rows = []  # list row of each page, in page order
        then = []  # what to open once the dialog has closed

        def follow(url):
            key_ = url.toString().removeprefix("go:")
            if key_ == "folder":
                return QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.user_dir())))
            if key_ == "copy":
                QApplication.clipboard().setText(
                    f"{APP_NAME} {APP_VERSION}\nPython {sys.version.split()[0]} on {sys.platform}\n"
                    f"Engine: {'ready' if getattr(self, 'engine', None) else 'not available'}")
                return result.setText("System info copied.")
            then.append(key_)
            dlg.accept()

        for group, pages in help_pages(self, t):
            label = QListWidgetItem(group)
            label.setFlags(Qt.NoItemFlags)
            label.setForeground(QColor(t["gold"]))
            nav.addItem(label)
            for title, body in pages:
                br = QTextBrowser()
                br.setOpenLinks(False)
                br.anchorClicked.connect(follow)
                br.document().setDocumentMargin(18)
                br.setHtml(body)
                stack.addWidget(br)
                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, stack.count() - 1)
                nav.addItem(item)
                rows.append(nav.count() - 1)

        nav.currentItemChanged.connect(
            lambda it, _old: it and it.data(Qt.UserRole) is not None and stack.setCurrentIndex(it.data(Qt.UserRole)))
        nav.setCurrentRow(rows[int(tab) if -len(rows) <= int(tab) < len(rows) else 0])

        def find(again):
            text, n, here = search.text().strip(), stack.count(), stack.currentIndex()
            if not text:
                return result.setText("")
            if not again:
                stack.widget(here).moveCursor(QTextCursor.Start)
            for step in range(n + 1):
                i = (here + step) % n
                page_ = stack.widget(i)
                if step:
                    page_.moveCursor(QTextCursor.Start)
                if page_.find(text):
                    nav.setCurrentRow(rows[i])
                    return result.setText(f"Found in {nav.item(rows[i]).text()}")
            result.setText("Not found")

        search.textChanged.connect(lambda _t: find(False))
        search.returnPressed.connect(lambda: find(True))
        close = QPushButton("Close", objectName="primary")
        close.setAutoDefault(False)  # Enter belongs to the search box
        close.clicked.connect(dlg.accept)
        body_, foot, v = QHBoxLayout(), QHBoxLayout(), QVBoxLayout(dlg)
        body_.addWidget(nav)
        body_.addWidget(stack, 1)
        foot.addWidget(result, 1)
        foot.addWidget(close)
        v.addWidget(search)
        v.addLayout(body_, 1)
        v.addLayout(foot)
        dlg.exec()
        if then:
            go = {"library": self.open_library, "train": lambda: self.show_work("Train"),
                  "puzzles": lambda: self.open_page("Puzzles", puzzle_window),
                  "calendar": lambda: self.open_page("Calendar", calendar_page),
                  "token": self.open_token_dialog, "home": self.show_home, "learn": self.show_learn,
                  "manager": self.show_manager, "position": lambda: self.open_page("Custom Position", custom_position),
                  "settings": lambda: (self.settings_dlg.show(), self.settings_dlg.raise_())}.get(then[0])
            if go:
                go()
                self._mark_nav()

    # ------------------------------------------------------------- captured pieces
    def captured_lists(self):
        """Piece types captured by White and by Black, replayed from the move list."""
        b, by_white, by_black = chess.Board(), [], []
        try:
            for mv in self.board.move_stack:
                if b.is_capture(mv):
                    pt = chess.PAWN if b.is_en_passant(mv) else b.piece_at(mv.to_square).piece_type
                    (by_white if b.turn == chess.WHITE else by_black).append(pt)
                b.push(mv)
        except (ValueError, AttributeError):
            pass
        return by_white, by_black

    def update_captured(self):
        by_w, by_b = self.captured_lists()
        mat = {c: sum(VAL[p.piece_type] for p in self.board.piece_map().values() if p.color == c)
               for c in (chess.WHITE, chess.BLACK)}
        diff = mat[chess.WHITE] - mat[chess.BLACK]  # material on the board, so promotions count correctly
        bottom = chess.BLACK if self.bw.flipped else chess.WHITE

        def data(color):
            return color, (by_w if color == chess.WHITE else by_b), max(diff if color == chess.WHITE else -diff, 0)
        self.cap_top.set_data(*data(not bottom))
        self.cap_bot.set_data(*data(bottom))

    # ------------------------------------------------------------- move notes
    def engine_note(self, before, mv):
        """Engine verdict on `mv` from the cached analysis (empty when either position is not cached)."""
        after = before.copy(stack=False)
        after.push(mv)
        ca, cb = self.ext.get(key(before)), self.ext.get(key(after))
        if not ca or not cb:
            return ""
        got, best = -cb[0][1], ca[0][1]  # cached scores are from the side to move; `got` is the mover's view
        white = got if before.turn else -got
        if abs(got) >= 9000:
            return f"Engine: forced mate in {max(10000 - abs(got), 1)} for {'White' if white > 0 else 'Black'}."
        d = got - best
        kind = ("Top engine choice!" if d >= -15 else "Solid, just a shade below the best." if d >= -50
                else "A small slip there." if d >= -150
                else f"Ouch, about {-d / 100:.1f} pawns worse than the best move.")
        return f"{kind} (Eval {white / 100:+.2f})"

    def _note_html(self, before, mv):
        t = T()
        after = before.copy(stack=False)
        after.push(mv)
        book = mv in self.book.get(key(before), [])
        mood, line = coach_line(before, mv, you=before.turn == self.user, book=book)
        if book:
            tags = ("Book move!", "Straight from your repertoire.", "Theory, well remembered.", "That's the line.")
            line = f"{tr(random.Random(before.fen() + mv.uci()).choice(tags))} {line}"
        name = self.persona.pick.currentText()
        name = name if name in COACHES else "Coach"
        col = {"good": t["good"], "bad": t["bad"], "warn": t["warn"]}.get(mood, t["accent"])
        body = (f'<div style="color:{t["text"]};font-size:12pt"><b style="color:{col}">{name}:</b> '
                f'{html.escape(line)}</div>')
        extra = [x for x in (self.engine_note(before, mv), self.name_of(key(after))) if x]
        return body + "".join(f'<div style="color:{t["muted"]}"><br>{html.escape(x)}</div>' for x in extra)

    def preview_note(self, mv):  # hovering a candidate move: show its idea without touching the personal note
        self.note_title.setText(f"Preview - {self.board.san(mv)}")
        self.note_view.setHtml(self._note_html(self.board, mv))

    def refresh_note(self, force=False):
        """Explain the last move on the board and load the personal note stored for it."""
        t, b = T(), self.board
        self._note_flush()  # an unsaved edit belongs to the previous move
        if not b.move_stack:
            self.note_ctx = None
            self.note_title.setText("Move note")
            self.note_view.setHtml(f'<span style="color:{t["muted"]}">No move yet. Play or select a move to see '
                                   "the idea behind it.</span>")
            self.note_edit.blockSignals(True)
            self.note_edit.clear()
            self.note_edit.blockSignals(False)
            self.note_edit.setEnabled(False)
            return
        before = b.copy()
        mv = before.pop()
        ctx = f"{key(before)}|{mv.uci()}"
        num = f"{(len(b.move_stack) + 1) // 2}{'.' if before.turn else '...'} {before.san(mv)}"
        self.note_title.setText(f"Move note - {num}")
        self.note_view.setHtml(self._note_html(before, mv))
        if ctx != self.note_ctx or force:
            self.note_ctx = ctx
            self.note_edit.blockSignals(True)
            self.note_edit.setPlainText(self.notes.get(ctx, ""))
            self.note_edit.blockSignals(False)
        self.note_edit.setEnabled(True)

    def _note_changed(self):
        self._note_dirty = True
        self._note_timer.start()

    def _note_flush(self):
        self._note_timer.stop()
        if not self._note_dirty or self.note_ctx is None:
            self._note_dirty = False
            return
        self._note_dirty = False
        txt = self.note_edit.toPlainText().strip()
        if txt:
            self.notes[self.note_ctx] = txt
        else:
            self.notes.pop(self.note_ctx, None)
        self._store(self.notes_path(), self.notes)

    # ------------------------------------------------------------- custom repertoires
    def _store(self, path, obj):
        try:
            write_json(path, obj)
            return True
        except OSError as ex:
            self.say(f"Could not save {path.name}: {ex}")
            return False

    def _sanitize_custom(self):
        for nm in list(self.custom):
            r = self.custom[nm]
            if not isinstance(r, dict) or not isinstance(r.get("lines"), list):
                del self.custom[nm]
                continue
            r["lines"] = [ln for ln in r["lines"] if isinstance(ln, list) and all(isinstance(u, str) for u in ln)]
            r.setdefault("id", uuid.uuid4().hex[:8])
            r.setdefault("created", "")
            if r.get("side") not in ("White", "Black"):
                r["side"] = "White"

    def _book_from_lines(self, lines):
        book = {}
        for line in lines:
            b = chess.Board()
            for u in line:
                try:
                    mv = chess.Move.from_uci(u)
                except ValueError:
                    break
                if mv not in b.legal_moves:
                    break  # a damaged tail is ignored, the rest of the line still works
                moves = book.setdefault(key(b), [])
                if mv not in moves:
                    moves.append(mv)
                b.push(mv)
        return book

    def _line_san(self, line):
        b, out = chess.Board(), []
        for i, u in enumerate(line):
            try:
                mv = chess.Move.from_uci(u)
                san = b.san(mv)
            except ValueError:
                break
            out.append((f"{i // 2 + 1}. " if i % 2 == 0 else "") + san)
            b.push(mv)
        return " ".join(out)

    def _reload_custom_book(self, nm):
        self.book = self._book_from_lines(self.custom[nm]["lines"])
        self._cov_key = self._memo_key = None
        if self.mode.currentText() == "Explore":
            self.explore_refresh()
        else:
            self.refresh()

    def save_line_dialog(self):
        if self.mode.currentText() == "Train":
            return self.say("Switch to Explore (or Play) mode to save a line.")
        full = [m.uci() for m in self._full_line()]
        lines = [list(x) for x in self.draft]
        if full:
            merge_line(lines, full)
        if not lines:
            return self.say("Nothing to save yet: play a few moves first.")
        dlg = QDialog(self)
        dlg.setWindowTitle("Save branches as custom repertoire")
        dlg.resize(640, 480)
        v = QVBoxLayout(dlg)
        lst = QListWidget()
        lst.setFont(MONO)
        lst.setWordWrap(True)

        def fill():
            lst.clear()
            for line in lines:
                it = QListWidgetItem(self._line_san(line))
                it.setData(Qt.UserRole, line)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                lst.addItem(it)

        def chosen():
            return [lst.item(i).data(Qt.UserRole) for i in range(lst.count())
                    if lst.item(i).checkState() == Qt.Checked]

        name = QComboBox()
        name.setEditable(True)
        name.addItems(sorted(self.custom, key=str.lower))
        name.setCurrentIndex(-1)
        name.lineEdit().setPlaceholderText("Pick a repertoire to extend, or type a new name")
        if not getattr(self, "_new_rep", False) and str(self.rep).startswith("Custom: ") and self.rep[8:] in self.custom:
            name.setCurrentText(self.rep[8:])
        side = QComboBox()
        side.addItems(["White", "Black"])
        side.setCurrentText(self.side.currentText())
        btn, toggle, clear = QPushButton(), QPushButton("Select all / none"), QPushButton("Clear list")
        btn.setObjectName("primary")
        summary = QLabel()
        summary.setWordWrap(True)
        for w in (toggle, clear):  # Enter must save, not untick everything
            w.setAutoDefault(False)
        btn.setDefault(True)

        def sync():
            r = self.custom.get(name.currentText().strip())
            if r:
                side.setCurrentText(r["side"])
            side.setEnabled(r is None)
            n = len(chosen())
            old = r["lines"] if r else []
            text, clashes = branch_summary(chosen(), side.currentText() == "White")
            _t, all_clashes = branch_summary(old + chosen(), side.currentText() == "White")
            note = f"<b>To save:</b> {html.escape(text)}"
            for path, answers in all_clashes[:3]:
                b = chess.Board()
                for u in path:
                    b.push_uci(u)
                sans = ", ".join(b.san(chess.Move.from_uci(u)) for u in answers)
                where = self._line_san(path) or "the start"
                note += (f"<br><span style='color:#d98e04'>Warning: two different answers after "
                         f"{html.escape(where)}: {html.escape(sans)}</span>")
            summary.setText(note if n else "")
            btn.setText(f"Save {n} branch(es) " + ("to this repertoire" if r else "as a new repertoire"))
            btn.setEnabled(bool(name.currentText().strip()) and n > 0)

        def toggle_all():
            state = Qt.Unchecked if len(chosen()) == lst.count() else Qt.Checked
            for i in range(lst.count()):
                lst.item(i).setCheckState(state)

        def forget():
            if QMessageBox.question(dlg, "Clear list", "Forget all unsaved branches?") != QMessageBox.Yes:
                return
            self.draft = []
            self.cfg.setValue("draft_lines", "[]")
            self.update_nav()
            dlg.reject()

        def save():
            nm, picked = name.currentText().strip(), chosen()
            if not nm or not picked:
                return
            r = self.custom.get(nm)
            if r is None:
                r = self.custom[nm] = {"id": uuid.uuid4().hex[:8], "side": side.currentText(),
                                       "created": time.strftime("%Y-%m-%d"), "lines": []}
            added = sum(merge_line(r["lines"], list(line)) for line in picked)
            if not self._store(self.custom_path(), self.custom):
                return  # keep the branches: nothing was written
            self.say(f"Custom repertoire '{nm}' ({r['side']}): {added} new branch(es) saved, "
                     f"{len(r['lines'])} line(s) in total.")
            self._new_rep = False
            self.draft = [x for x in self.draft if not any(y[:len(x)] == x for y in picked)]
            self.cfg.setValue("draft_lines", json.dumps(self.draft))
            if self.rep == f"Custom: {nm}":
                self._reload_custom_book(nm)
            self.update_nav()
            dlg.accept()

        fill()
        name.currentTextChanged.connect(lambda _t: sync())
        side.currentTextChanged.connect(lambda _t: sync())
        lst.itemChanged.connect(lambda _i: sync())
        toggle.clicked.connect(lambda _=False: toggle_all())
        clear.clicked.connect(lambda _=False: forget())
        btn.clicked.connect(lambda _=False: save())
        v.addWidget(QLabel("Branches to save (untick the ones that were only experiments):"))
        v.addWidget(lst, 1)
        row = QHBoxLayout()
        row.addWidget(toggle)
        row.addWidget(clear)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(QLabel("Repertoire name:"))
        v.addWidget(name)
        row = QHBoxLayout()
        row.addWidget(QLabel("You play:"))
        row.addWidget(side)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(summary)
        v.addWidget(btn)
        sync()
        dlg.exec()

    def train_custom(self, nm, explore=False):
        r = self.custom.get(nm)
        if not r or not r["lines"]:
            return self.say(f"Custom repertoire '{nm}' has no lines yet (Explore mode > + Save Line).")
        self.side.setCurrentText(r["side"])
        book = self._book_from_lines(r["lines"])
        self._install_book(book, f'custom_{r["id"]}_{r["side"]}.json', f"Custom: {nm}")
        self.say(f"Custom repertoire '{nm}': {len(r['lines'])} line(s), {len(book)} positions.")
        want = "Explore" if explore else "Train"
        if self.mode.currentText() != want:
            self.mode.setCurrentText(want)  # on_mode() resets the board; Explore starts itself there
            if explore:
                return
        elif explore:
            return self.explore_start()
        self.start()

    def open_custom(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Custom Repertoires")
        dlg.resize(680, 480)
        v = QVBoxLayout(dlg)
        hint = QLabel(self._custom_hint())
        hint.setWordWrap(True)
        lst = QListWidget()
        lst.setFont(MONO)
        detail = QLabel()
        detail.setWordWrap(True)
        detail.setFont(MONO)
        b_train, b_explore = QPushButton("Train"), QPushButton("Explore")
        b_train.setObjectName("primary")
        b_ren, b_del = QPushButton("Rename..."), QPushButton("Delete...")
        b_imp, b_exp = QPushButton("Import PGN..."), QPushButton("Export PGN...")
        b_dir = QPushButton("Change folder...")
        r1, r2 = QHBoxLayout(), QHBoxLayout()
        for w in (b_train, b_explore):
            r1.addWidget(w)
        r1.addStretch(1)
        for w in (b_ren, b_del, b_imp, b_exp, b_dir):
            r2.addWidget(w)
        for w in (hint, lst, detail):
            v.addWidget(w, 1 if w is lst else 0)
        v.addLayout(r1)
        v.addLayout(r2)

        def cur():
            it = lst.currentItem()
            return it.data(Qt.UserRole) if it else None

        def fill(select=None):
            lst.clear()
            for nm in sorted(self.custom, key=str.lower):
                r = self.custom[nm]
                it = QListWidgetItem(f"{nm}   [{r['side']}, {len(r['lines'])} line(s), "
                                     f"{len(self._book_from_lines(r['lines']))} positions]")
                it.setData(Qt.UserRole, nm)
                lst.addItem(it)
                if nm == select:
                    lst.setCurrentItem(it)
            show()

        def show():
            nm = cur()
            for w in (b_train, b_explore, b_ren, b_del, b_exp):
                w.setEnabled(nm is not None)
            if nm is None:
                detail.setText("No custom repertoire yet." if not self.custom else "")
                return
            lines = self.custom[nm]["lines"]
            more = f"\n... and {len(lines) - 4} more line(s)" if len(lines) > 4 else ""
            detail.setText("\n".join(self._line_san(x) for x in lines[:4]) + more)

        def do_train(explore=False):
            nm = cur()
            if nm:
                dlg.accept()
                self.train_custom(nm, explore)

        def do_rename():
            nm = cur()
            if not nm:
                return
            new, ok = QInputDialog.getText(dlg, "Rename", "New name:", text=nm)
            new = new.strip()
            if not ok or not new or new == nm:
                return
            if new in self.custom:
                return QMessageBox.warning(dlg, "Rename", "A repertoire with that name already exists.")
            self.custom = {(new if k == nm else k): r for k, r in self.custom.items()}
            if self.rep == f"Custom: {nm}":
                self.rep = f"Custom: {new}"
            self._store(self.custom_path(), self.custom)
            fill(new)

        def do_delete():
            nm = cur()
            if not nm:
                return
            if QMessageBox.question(dlg, "Delete", f"Delete '{nm}' and its training progress?\n"
                                                    "(Your move notes are kept.)") != QMessageBox.Yes:
                return
            r = self.custom.pop(nm)
            for sd in ("White", "Black"):
                try:
                    (HERE / "progress" / f'custom_{r["id"]}_{sd}.json').unlink(missing_ok=True)
                except OSError:
                    pass
            self._store(self.custom_path(), self.custom)
            fill()

        def do_export():
            nm = cur()
            if not nm:
                return
            slug = re.sub(r"[^A-Za-z0-9]+", "_", nm)[:40] or "repertoire"
            path, _ = QFileDialog.getSaveFileName(dlg, "Export PGN", f"{slug}.pgn", "PGN (*.pgn)")
            if not path:
                return
            game = chess.pgn.Game()
            game.headers["Event"] = f"Custom repertoire: {nm}"
            game.headers["White"] = game.headers["Black"] = nm
            for line in self.custom[nm]["lines"]:
                node, b = game, chess.Board()
                for u in line:
                    try:
                        mv = chess.Move.from_uci(u)
                    except ValueError:
                        break
                    if mv not in b.legal_moves:
                        break
                    nxt = next((c for c in node.variations if c.move == mv), None)
                    if nxt is None:
                        nxt = node.add_variation(mv)
                    note = self.notes.get(f"{key(b)}|{u}")
                    if note and not nxt.comment:
                        nxt.comment = note.replace("{", "(").replace("}", ")")
                    b.push(mv)
                    node = nxt
            try:
                with open(path, "w", encoding="utf-8") as f:
                    game.accept(chess.pgn.FileExporter(f))
                self.say(f"Exported '{nm}' to {path} (your move notes are PGN comments).")
            except OSError as ex:
                self.say(f"Could not export: {ex}")

        def do_import():
            path, _ = QFileDialog.getOpenFileName(dlg, "Import PGN", "", "PGN (*.pgn)")
            if not path:
                return
            nm, ok = QInputDialog.getText(dlg, "Import PGN", "Name for the new repertoire:", text=Path(path).stem)
            nm = nm.strip()
            if not ok or not nm:
                return
            if nm in self.custom:
                return QMessageBox.warning(dlg, "Import PGN", "A repertoire with that name already exists.")
            sd, ok = QInputDialog.getItem(dlg, "Import PGN", "You play:", ["White", "Black"], 0, False)
            if not ok:
                return
            lines, got_notes = [], 0
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    while len(lines) < 5000:
                        g = chess.pgn.read_game(f)
                        if g is None:
                            break
                        if g.board().fen() != chess.STARTING_FEN:
                            continue  # custom start positions are not supported
                        todo = [(g, [], chess.Board())]
                        while todo and len(lines) < 5000:
                            node, path_uci, bd = todo.pop()
                            if not node.variations:
                                if path_uci:
                                    lines.append(path_uci)
                                continue
                            for c in reversed(node.variations):
                                nk = f"{key(bd)}|{c.move.uci()}"
                                if c.comment.strip() and nk not in self.notes:
                                    self.notes[nk] = c.comment.strip()
                                    got_notes += 1
                                nb = bd.copy(stack=False)
                                nb.push(c.move)
                                todo.append((c, path_uci + [c.move.uci()], nb))
            except (OSError, ValueError) as ex:
                return self.say(f"Could not import: {ex}")
            if not lines:
                return QMessageBox.information(dlg, "Import PGN", "No usable games found in that file.")
            stored = []
            for ln in lines:
                merge_line(stored, ln)
            self.custom[nm] = {"id": uuid.uuid4().hex[:8], "side": sd, "created": time.strftime("%Y-%m-%d"),
                               "lines": stored}
            self._store(self.custom_path(), self.custom)
            if got_notes:
                self._store(self.notes_path(), self.notes)
                self.refresh_note(force=True)
            self.say(f"Imported '{nm}': {len(stored)} line(s), {got_notes} comment(s) kept as move notes.")
            fill(nm)

        lst.currentItemChanged.connect(lambda *_: show())
        lst.itemDoubleClicked.connect(lambda _it: do_train())
        b_train.clicked.connect(lambda: do_train())
        b_dir.clicked.connect(lambda: self.choose_user_dir(
            dlg, after=lambda: (hint.setText(self._custom_hint()), fill())))
        b_explore.clicked.connect(lambda: do_train(True))
        b_ren.clicked.connect(do_rename)
        b_del.clicked.connect(do_delete)
        b_exp.clicked.connect(do_export)
        b_imp.clicked.connect(do_import)
        fill()
        dlg.exec()

    def place_window(self):
        """Fit the screen, then reopen where the user last left the window."""
        area = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(1100, area.width()), min(700, area.height()))
        saved = self.cfg.value("geometry")
        if saved is not None and self.restoreGeometry(saved):
            return self.show()
        if area.width() < 1340 or area.height() < 860:
            return self.showMaximized()
        self.resize(1280, 800)
        self.move(area.center() - self.rect().center())
        self.show()

    def closeEvent(self, e):
        self.cfg.setValue("geometry", self.saveGeometry())
        self._note_flush()
        for name in list(getattr(self, "tool_pages", {})):
            self.drop_page(name)
        for w in list(self.workers):
            w.wait(3000)
        for t in (self._net, getattr(self, "_net_test", None)):
            if t:
                t.wait(11000)
        if self.prog:
            self.prog.save()
        self.save_ext()
        if self.engine:
            try:
                self.engine.quit()
            except Exception:
                pass
        super().closeEvent(e)


# ---- embedded logo assets (PNG, base64) ----
COACH_NARA_B64 = (
    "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"
)
COACH_TAMA_B64 = (
    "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"
)
LOGO_KNIGHT_B64 = (
    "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"
    "fAf4JuT/AWgcnrAHlFXJAAAAAElFTkSuQmCC"
)



if __name__ == "__main__":
    if sys.platform == "win32":  # own taskbar icon and grouping instead of Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lankeshwara.RepsTrainer")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    _cfg = QSettings("Lankeshwara", "RepsTrainer")
    if _cfg.value("royal_v1") is None:  # one-time switch to the Royal look
        for k, v in (("theme", "Royal"), ("board", "Royal"), ("royal_v1", 1)):
            _cfg.setValue(k, v)
    if str(_cfg.value("mockup_look", "0")) != "1":
        for k, v in (("theme", "Mockup"), ("board", "Classic"), ("mockup_look", "1"), ("ui_accent", ""), ("ui_gold", "")):
            _cfg.setValue(k, v)
    if _cfg.value("regal_v1") is None:  # one-time switch to the neo-classical look
        for k, v in (("theme", "Mockup"), ("board", "Marquetry"), ("regal_v1", 1)):
            _cfg.setValue(k, v)
    THEME_NAME, BOARD_NAME = str(_cfg.value("theme", "Midnight")), str(_cfg.value("board", "Classic"))
    app.setStyle("Fusion")
    bahasa.install(app, _cfg.value("lang", _cfg.value("coach_lang", "id")))
    load_custom(_cfg)
    apply_theme(app)
    app.setWindowIcon(make_icon())
    intro = None
    if str(_cfg.value("intro", "1")) == "1":
        try:
            intro = IntroSplash()
            intro.start()
        except Exception:
            log_error(traceback.format_exc())
            intro = None
    try:
        win = Main()
    except Exception:
        if intro:
            intro.close()
        raise
    if intro:
        intro.target = 0.80
    try:  # Learn curriculum with the coach (kurikulum.py)
        import kurikulum
        kurikulum.install(globals(), win)
    except Exception:
        log_error(traceback.format_exc())
    try:  # review counter, recall timer, progress report, plans (latihan.py)
        import latihan
        latihan.install(globals(), win)
    except Exception:
        log_error(traceback.format_exc())
    try:  # Flashcard + Export/Import (plugin in tournament_review.py)
        import tournament_review
        tournament_review.install(globals(), win)
    except Exception:
        log_error(traceback.format_exc())
    win.build_shell()
    win.fit_tabs()
    if intro:
        try:
            intro.finish()
        except Exception:
            log_error(traceback.format_exc())
            intro.close()
    if ANDROID:
        import android_ui
        android_ui.install(win)
    win.place_window()
    sys.exit(app.exec())
