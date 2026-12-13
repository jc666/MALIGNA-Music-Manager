"""MALIGNA Music Manager - a file-explorer style browser for sorting, previewing and organizing music tracks."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import (QAbstractTableModel, QBuffer, QByteArray, QDir, QEvent, QEventLoop, QIODevice, QItemSelectionModel, QMimeData, QModelIndex,
                            QObject, QPoint, QRect, QSettings, QSize, QSortFilterProxyModel, QStandardPaths, Qt,
                            QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QDrag, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPainter,
                           QPainterPath, QPalette, QPen, QPixmap, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFileSystemModel, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QProgressDialog, QPushButton, QSizePolicy, QSlider, QSplitter, QStyle,
                               QStyledItemDelegate, QStyleOptionButton, QStyleOptionViewItem, QTableView,
                               QTableWidget, QTableWidgetItem, QToolButton, QTreeView, QVBoxLayout, QWidget)

import send2trash
import tagio
import converter

APP_NAME = "MALIGNA Music Manager"
VERSION = "1.0"
INTERNAL_MIME = "application/x-trackorganizer-tracks"

PURPLE = "#9a00d2"      # convert button, progress line, filters, highlights
PURPLE_HOVER = "#ad1ae6"
RED = "#f0142f"         # checked checkboxes, delete
RED_HOVER = "#ff3550"
YELLOW = "#f2e500"      # play buttons
YELLOW_HOVER = "#fff23a"
ACCENT = PURPLE
BUTTON_FONT = "Open Sans"

THEMES = {
    "dark": dict(
        bg="#131316", bar="#0f0f12", panel="#1a1a1e", border="#2a2a30", line="#23232a", text="#e8e8ea", muted="#9a9aa3",
        section="#8a8a93", faint="#6a6a73", disabled="#5c5c64", body="#b4b4bb",
        button="#000000", button_hover="#202026", button_pressed="#2c2c33", button_border="#3a3a42",
        button_disabled="#1a1a1e", button_disabled_fg="#5c5c64",
        menu_bg="#1c1c21", menu_border="#2f2f36", menu_sel_bg="rgba(154, 0, 210, 0.35)", menu_sel_fg="#ffffff",
        tree_sel="#26262d", hover="#1d1d22", highlight="rgba(154, 0, 210, 0.24)",
        scroll="#34343c", groove="#34343c", vol_fill="#c8c8ce", handle="#f2f2f4", handle_border="#f2f2f4",
        warn_bg="#2a2212", warn_border="#5a4818", warn_fg="#f0d48a",
        icon="#d8d8de", tool_icon="#ffffff", error_fg="#ff9b85", art_border="#4a4a54", placeholder="#6a6a73",
        accent_text="#d9a6ff",
        table_bg="#131316", table_text="#e8e8ea", table_muted="#9a9aa3", table_line="#1c1c21", table_header="#9a9aa3",
        table_scroll="#34343c", ring="#3a3a42", ring_icon="#c8c8ce", table_playing="#f5cc3d", table_error="#ff9b85",
        check_border="#5a5a64", check_tint=(154, 0, 210, 40),
        status=dict(ok="#8fe0a8", va="#9cc0ff", notags="#f0d48a", exists="#ffb4a3", mb="#d9a6ff"),
    ),
    "light": dict(
        bg="#ffffff", bar="#f3f3f5", panel="#ffffff", border="#d2d2d8", line="#e2e2e7", text="#1b1b1f", muted="#585862",
        section="#5f5f69", faint="#77777f", disabled="#a3a3ab", body="#34343c",
        button="#000000", button_hover="#26262c", button_pressed="#34343c", button_border="#000000",
        button_disabled="#e6e6ea", button_disabled_fg="#a3a3ab",
        menu_bg="#ffffff", menu_border="#cfcfd6", menu_sel_bg="#e9e9ed", menu_sel_fg="#1b1b1f",
        tree_sel="#ececf0", hover="#f4f4f7", highlight="rgba(0, 0, 0, 0.08)",
        scroll="#c4c4cc", groove="#d2d2d8", vol_fill="#585862", handle="#ffffff", handle_border="#8a8a94",
        warn_bg="#fff3d1", warn_border="#e3c35f", warn_fg="#634a00",
        icon="#34343c", tool_icon="#ffffff", error_fg="#b3261e", art_border="#a3a3ad", placeholder="#8a8a94",
        accent_text="#6d00a0",
        table_bg="#ffffff", table_text="#141417", table_muted="#585862", table_line="#e6e6ea", table_header="#4b4b53",
        table_scroll="#c4c4cc", ring="#a9a9b2", ring_icon="#2a2a30", table_playing="#6a4b00", table_error="#b3261e",
        check_border="#8a8a94", check_tint=(0, 0, 0, 18),
        status=dict(ok="#1d7a3a", va="#1f5fbf", notags="#7d5a00", exists="#b3261e", mb="#6d00a0"),
    ),
}
C = dict(THEMES["dark"])  # current theme colors


def set_theme(name):
    C.clear()
    C.update(THEMES.get(name, THEMES["dark"]))
    C["name"] = name if name in THEMES else "dark"

TYPE_FILTERS = ["All", "WAV", "MP3", "FLAC", "AIFF", "M4A", "OGG", "OPUS"]


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def fmt_time(sec):
    if sec is None:
        return ""
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_size(b):
    if b >= 1024 ** 3:
        return f"{b / 1024 ** 3:.2f} GB"
    return f"{b / 1024 ** 2:.1f} MB"


def norm(p):
    return os.path.normcase(os.path.normpath(p))


def show_in_explorer(path):
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path) if os.path.isfile(path) else path])
    except Exception:
        pass


def unique_path(dest):
    if not os.path.exists(dest):
        return dest
    base, ext = os.path.splitext(dest)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def image_to_jpeg(img: QImage, quality=92):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.convertToFormat(QImage.Format_RGB32).save(buf, "JPEG", quality)
    return bytes(ba)


# ---------------------------------------------------------------- icons

def make_icon(kind, color=None, size=20):
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * 2 / 24, size * 2 / 24)
    c = QColor(color or C["text"])
    pen = QPen(c, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    path = QPainterPath()
    fill = False
    if kind == "play":
        path.moveTo(7, 4); path.lineTo(20, 12); path.lineTo(7, 20); path.closeSubpath(); fill = True
    elif kind == "pause":
        path.addRect(5, 4, 5, 16); path.addRect(14, 4, 5, 16); fill = True
    elif kind == "prev":
        path.moveTo(18, 5); path.lineTo(8, 12); path.lineTo(18, 19); path.closeSubpath(); path.addRect(5, 5, 2.5, 14); fill = True
    elif kind == "next":
        path.moveTo(6, 5); path.lineTo(16, 12); path.lineTo(6, 19); path.closeSubpath(); path.addRect(16.5, 5, 2.5, 14); fill = True
    elif kind == "back":
        path.moveTo(15, 18); path.lineTo(9, 12); path.lineTo(15, 6)
    elif kind == "up":
        path.moveTo(6, 15); path.lineTo(12, 9); path.lineTo(18, 15)
    elif kind == "refresh":
        path.arcMoveTo(5, 5, 14, 14, 60); path.arcTo(5, 5, 14, 14, 60, 290)
        path.moveTo(19, 4); path.lineTo(19, 9); path.lineTo(14, 9)
    elif kind == "search":
        path.addEllipse(4, 4, 14, 14); path.moveTo(16, 16); path.lineTo(21, 21)
    elif kind == "volume":
        path.moveTo(11, 5); path.lineTo(6, 9); path.lineTo(3, 9); path.lineTo(3, 15); path.lineTo(6, 15); path.lineTo(11, 19); path.closeSubpath()
        path.moveTo(15.5, 8.5); path.quadTo(18.5, 12, 15.5, 15.5)
    elif kind == "folder_plus":
        path.moveTo(3, 7); path.lineTo(3, 19); path.lineTo(21, 19); path.lineTo(21, 9); path.lineTo(11, 9); path.lineTo(9, 7); path.closeSubpath()
        path.moveTo(12, 11); path.lineTo(12, 17); path.moveTo(9, 14); path.lineTo(15, 14)
    elif kind == "trash":
        path.moveTo(3, 6); path.lineTo(21, 6); path.moveTo(8, 6); path.lineTo(8, 4); path.lineTo(16, 4); path.lineTo(16, 6)
        path.moveTo(6, 6); path.lineTo(7, 20); path.lineTo(17, 20); path.lineTo(18, 6)
    elif kind == "tag":
        path.moveTo(3, 3); path.lineTo(11, 3); path.lineTo(21, 13); path.lineTo(13, 21); path.lineTo(3, 11); path.closeSubpath()
        path.addEllipse(6.5, 6.5, 3, 3)
    elif kind == "note":
        path.moveTo(9, 18); path.lineTo(9, 5); path.lineTo(21, 3); path.lineTo(21, 16)
        path.addEllipse(3, 15, 6, 6); path.addEllipse(15, 13, 6, 6)
    if fill:
        p.fillPath(path, c)
    else:
        p.setPen(pen)
        p.drawPath(path)
    p.end()
    return QIcon(pm)


def app_icon():
    for name in ("icon.ico", "icon.png"):
        if os.path.exists(resource(name)):
            return QIcon(resource(name))
    return make_icon("note", ACCENT, 32)


def build_stylesheet():
    c = C
    bf = f"font-family: '{BUTTON_FONT}', 'Segoe UI', sans-serif; font-weight: 600;"
    return f"""
QWidget {{ background: {c['bg']}; color: {c['text']}; font-size: 13px; }}
QMainWindow::separator {{ background: {c['border']}; width: 1px; }}
QMenuBar {{ background: {c['bar']}; border-bottom: 1px solid {c['line']}; }}
QMenuBar::item {{ padding: 6px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {c['tree_sel']}; }}
QMenu {{ background: {c['menu_bg']}; border: 1px solid {c['menu_border']}; border-radius: 0; padding: 5px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; }}
QMenu::item:selected {{ background: {c['menu_sel_bg']}; color: {c['menu_sel_fg']}; }}
QMenu::item:disabled {{ color: {c['disabled']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
QLineEdit {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 0; padding: 6px 10px; selection-background-color: {PURPLE}; selection-color: #ffffff; }}
QLineEdit:focus {{ border-color: {c['section']}; }}
QLineEdit:disabled {{ background: {c['bar']}; border-color: {c['line']}; color: {c['disabled']}; }}
QPushButton, QToolButton {{ {bf} background: {c['button']}; color: #ffffff; border: 1px solid {c['button_border']}; border-radius: 0; padding: 6px 12px; }}
QPushButton:hover, QToolButton:hover {{ background: {c['button_hover']}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {c['button_pressed']}; }}
QPushButton:disabled, QToolButton:disabled {{ background: {c['button_disabled']}; border-color: {c['button_disabled']}; color: {c['button_disabled_fg']}; }}
QPushButton#danger {{ background: {RED}; border-color: {RED}; color: #000000; }}
QPushButton#danger:hover {{ background: {RED_HOVER}; }}
QPushButton#purple, QPushButton#primary {{ background: {PURPLE}; border-color: {PURPLE}; color: #000000; }}
QPushButton#purple:hover, QPushButton#primary:hover {{ background: {PURPLE_HOVER}; }}
QPushButton#danger:disabled, QPushButton#purple:disabled, QPushButton#primary:disabled {{ background: {c['button_disabled']}; border-color: {c['button_disabled']}; color: {c['button_disabled_fg']}; }}
QPushButton#chip {{ padding: 3px 8px; font-size: 11px; }}
QPushButton#chip:checked {{ background: {PURPLE}; border-color: {PURPLE}; color: #000000; }}
QToolButton#play {{ background: {YELLOW}; border: 0; border-radius: 21px; }}
QToolButton#play:hover {{ background: {YELLOW_HOVER}; }}
QToolButton#flat {{ background: transparent; border: 0; padding: 4px; }}
QToolButton#flat:hover {{ background: {c['hover']}; }}
QTreeView, QTableWidget {{ background: {c['bg']}; border: 0; outline: 0; selection-background-color: {c['highlight']}; selection-color: {c['text']}; }}
QTreeView::item {{ padding: 4px 2px; }}
QTreeView::item:selected {{ background: {c['highlight']}; color: {c['text']}; }}
QTreeView::item:hover {{ background: {c['hover']}; }}
QTableWidget::item:selected {{ background: {c['highlight']}; color: {c['text']}; }}
QHeaderView {{ background: {c['bg']}; }}
QHeaderView::section {{ background: {c['bg']}; color: {c['muted']}; border: 0; border-bottom: 1px solid {c['line']}; padding: 8px 6px; font-size: 11px; font-weight: 600; }}
QHeaderView::section:hover {{ color: {c['text']}; }}
QTableView#tracks {{ background: {c['table_bg']}; color: {c['table_text']}; border: 0; outline: 0; selection-background-color: transparent; selection-color: {c['table_text']}; }}
QTableView#tracks::item {{ padding: 0 6px; border-bottom: 1px solid {c['table_line']}; }}
QTableView#tracks::item:selected {{ background: {c['highlight']}; color: {c['table_text']}; }}
QTableView#tracks QHeaderView, QTableView#tracks QHeaderView::section {{ background: {c['table_bg']}; color: {c['table_header']}; border: 0; border-bottom: 1px solid {c['table_line']}; }}
QTableView#tracks QHeaderView::section {{ padding: 8px 6px; font-size: 11px; font-weight: 600; }}
QTableView#tracks QHeaderView::section:hover {{ color: {c['table_text']}; }}
QTableView#tracks QScrollBar::handle {{ background: {c['table_scroll']}; }}
QTableView#tracks QLabel {{ color: {c['table_muted']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['scroll']}; min-height: 30px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {c['scroll']}; min-width: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['groove']}; }}
QSlider::sub-page:horizontal {{ background: {PURPLE}; }}
QSlider::handle:horizontal {{ background: {c['handle']}; border: 1px solid {c['handle_border']}; width: 12px; height: 12px; margin: -5px 0; border-radius: 7px; }}
QSlider#volume::sub-page:horizontal {{ background: {c['vol_fill']}; }}
QSplitter::handle {{ background: {c['line']}; }}
QStatusBar {{ background: {c['bar']}; color: {c['muted']}; border-top: 1px solid {c['line']}; }}
QToolTip {{ background: {c['menu_bg']}; color: {c['text']}; border: 1px solid {c['menu_border']}; padding: 4px; }}
QComboBox {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 0; padding: 5px 10px; }}
QComboBox:hover {{ border-color: {c['section']}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox::down-arrow {{ image: url({arrow_image_path(c['muted'])}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {c['menu_bg']}; border: 1px solid {c['menu_border']}; border-radius: 0; outline: 0; padding: 2px; selection-background-color: {c['menu_sel_bg']}; selection-color: {c['menu_sel_fg']}; }}
QComboBox QAbstractItemView::item {{ padding: 6px 8px; }}
QLabel, QCheckBox {{ background: transparent; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTableWidget::indicator {{ width: 14px; height: 14px; border: 1px solid {c['check_border']}; border-radius: 3px; background: transparent; }}
QCheckBox::indicator:hover, QTableWidget::indicator:hover {{ border-color: {c['muted']}; }}
QCheckBox::indicator:checked, QTableWidget::indicator:checked {{ background: {RED}; border-color: {RED}; image: url(CHECK_IMG); }}
QCheckBox::indicator:disabled, QTableWidget::indicator:disabled {{ border-color: {c['line']}; }}
QCheckBox:disabled {{ color: {c['disabled']}; }}
QLabel#muted {{ color: {c['muted']}; }}
QLabel#section {{ color: {c['section']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QFrame#bar {{ background: {c['bar']}; border-top: 1px solid {c['line']}; }}
QFrame#bar QLabel {{ background: transparent; }}
QFrame#selbar {{ border-bottom: 1px solid {c['line']}; }}
QFrame#warn {{ background: {c['warn_bg']}; border: 1px solid {c['warn_border']}; border-radius: 0; }}
QLabel#warntext {{ background: transparent; color: {c['warn_fg']}; font-size: 12px; }}
QLabel#accent {{ color: {c['accent_text']}; font-size: 12px; }}
""".replace("CHECK_IMG", check_image_path())


def check_image_path():
    """Writes the checkmark used by checkbox styles to a temp file and returns its path."""
    d = QStandardPaths.writableLocation(QStandardPaths.TempLocation) or os.path.expanduser("~")
    path = os.path.join(d, "trackorganizer_check_w.png")
    pm = QPixmap(28, 28)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path_ = QPainterPath()
    path_.moveTo(7, 14.5); path_.lineTo(12, 19.5); path_.lineTo(21, 9)
    p.drawPath(path_)
    p.end()
    pm.save(path, "PNG")
    return path.replace("\\", "/")


def arrow_image_path(color):
    """Small down-arrow for drop-down lists, in the theme's color."""
    d = QStandardPaths.writableLocation(QStandardPaths.TempLocation) or os.path.expanduser("~")
    path = os.path.join(d, f"trackorganizer_arrow_{color.strip('#')}.png")
    pm = QPixmap(20, 20)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 2.4, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
    pp = QPainterPath()
    pp.moveTo(4, 7); pp.lineTo(10, 13); pp.lineTo(16, 7)
    p.drawPath(pp)
    p.end()
    pm.save(path, "PNG")
    return path.replace("\\", "/")


def make_palette():
    c = C
    pal = QPalette()
    for role, col in [(QPalette.Window, c["bg"]), (QPalette.WindowText, c["text"]), (QPalette.Base, c["panel"]),
                      (QPalette.AlternateBase, c["hover"]), (QPalette.Text, c["text"]), (QPalette.Button, c["panel"]),
                      (QPalette.ButtonText, c["text"]), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, "#ffffff"),
                      (QPalette.ToolTipBase, c["menu_bg"]), (QPalette.ToolTipText, c["text"]), (QPalette.PlaceholderText, c["placeholder"]),
                      (QPalette.Mid, c["border"]), (QPalette.Dark, c["bar"]), (QPalette.Light, c["faint"])]:
        pal.setColor(role, QColor(col))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(c["disabled"]))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c["disabled"]))
    return pal


dark_palette = make_palette


# ---------------------------------------------------------------- track model

class Track:
    __slots__ = ("path", "name", "ext", "type", "size", "mtime", "info")

    def __init__(self, path, st):
        self.path = path
        self.name = os.path.basename(path)
        self.ext = os.path.splitext(path)[1].lower()
        self.type = tagio.AUDIO_EXTS.get(self.ext, self.ext.strip(".").upper())
        self.size = st.st_size
        self.mtime = st.st_mtime
        self.info = None


class InfoCache:
    """path -> info, valid while size and mtime are unchanged."""

    def __init__(self):
        self.d = {}
        self.lock = threading.Lock()

    def get(self, path, size, mtime):
        with self.lock:
            v = self.d.get(path)
        if v and v[0] == size and v[1] == mtime:
            return v[2]
        return None

    def put(self, path, size, mtime, info):
        with self.lock:
            self.d[path] = (size, mtime, info)

    def read(self, path):
        try:
            st = os.stat(path)
        except OSError:
            return tagio.read_info(path)
        v = self.get(path, st.st_size, st.st_mtime)
        if v is None:
            v = tagio.read_info(path)
            self.put(path, st.st_size, st.st_mtime, v)
        return v

    def forget(self, path):
        with self.lock:
            self.d.pop(path, None)


C_CHECK, C_PLAY, C_NAME, C_LEN, C_TYPE, C_SIZE, C_BIT, C_ARTIST, C_ALBUM = range(9)
HEADERS = ["", "", "Name", "Length", "Type", "Size", "Bitrate", "Artist", "Album"]


class TrackModel(QAbstractTableModel):
    checkedChanged = Signal()

    def __init__(self):
        super().__init__()
        self.tracks = []
        self.rows = {}
        self.checked = set()
        self.playing = None
        self.paused = False

    def set_tracks(self, tracks):
        self.beginResetModel()
        self.tracks = tracks
        self.rows = {t.path: i for i, t in enumerate(tracks)}
        self.checked &= set(self.rows)
        self.endResetModel()
        self.checkedChanged.emit()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.tracks)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return HEADERS[section].upper()
        if orientation == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        t = self.tracks[index.row()]
        c = index.column()
        i = t.info or {}
        if role == Qt.DisplayRole:
            if c == C_PLAY:
                return ""
            if c == C_NAME:
                return t.name
            if c == C_LEN:
                if t.info is None:
                    return "…"
                return fmt_time(i.get("duration")) if i.get("duration") else ("error" if i.get("error") else "")
            if c == C_TYPE:
                return t.type
            if c == C_SIZE:
                return fmt_size(t.size)
            if c == C_BIT:
                return f"{i['bitrate']}k" if i.get("bitrate") else ""
            if c == C_ARTIST:
                return i.get("artist", "")
            if c == C_ALBUM:
                return i.get("album", "")
            return None
        if role == Qt.UserRole:  # sort key
            if c == C_CHECK:
                return 1 if t.path in self.checked else 0
            if c == C_NAME:
                return t.name.lower()
            if c == C_LEN:
                return i.get("duration") or -1.0
            if c == C_TYPE:
                return t.type + t.name.lower()
            if c == C_SIZE:
                return t.size
            if c == C_BIT:
                return i.get("bitrate") or -1
            if c == C_ARTIST:
                return (i.get("artist", "") or "￿").lower()
            if c == C_ALBUM:
                return (i.get("album", "") or "￿").lower()
            return 0
        if role == Qt.UserRole + 1:
            return t.path
        if role == Qt.CheckStateRole and c == C_CHECK:
            return Qt.Checked if t.path in self.checked else Qt.Unchecked
        if role == Qt.ForegroundRole:
            if t.path == self.playing and c in (C_NAME, C_PLAY):
                return QBrush(QColor(C["table_playing"]))
            if c in (C_SIZE, C_BIT, C_ALBUM):
                return QBrush(QColor(C["table_muted"]))
            if i.get("error") and c == C_LEN:
                return QBrush(QColor(C["table_error"]))
        if role == Qt.UserRole + 2:
            return t.path in self.checked
        if role == Qt.ToolTipRole:
            if c == C_NAME:
                return t.path
            if c == C_LEN and i.get("error"):
                return "Couldn't read this file: " + i["error"]
        if role == Qt.FontRole and c in (C_LEN, C_SIZE, C_BIT):
            f = QFont("Consolas")
            f.setStyleHint(QFont.Monospace)
            f.setPointSizeF(9.5)
            return f
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if role == Qt.CheckStateRole and index.column() == C_CHECK:
            t = self.tracks[index.row()]
            on = (value == Qt.Checked) or (value == Qt.Checked.value) or value is True
            if on:
                self.checked.add(t.path)
            else:
                self.checked.discard(t.path)
            self.row_changed(index.row())
            self.checkedChanged.emit()
            return True
        return False

    def set_checked(self, paths, on):
        paths = [p for p in paths if p in self.rows]
        if on:
            self.checked.update(paths)
        else:
            self.checked.difference_update(paths)
        if self.tracks:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.tracks) - 1, len(HEADERS) - 1))
        self.checkedChanged.emit()

    def row_changed(self, row):
        self.dataChanged.emit(self.index(row, 0), self.index(row, len(HEADERS) - 1))

    def path_changed(self, path):
        r = self.rows.get(path)
        if r is not None:
            self.row_changed(r)

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled
        if index.column() == C_CHECK:
            f |= Qt.ItemIsUserCheckable
        return f

    def apply_infos(self, items):
        if not items:
            return
        for path, info in items:
            r = self.rows.get(path)
            if r is not None:
                self.tracks[r].info = info
        self.dataChanged.emit(self.index(0, 0), self.index(len(self.tracks) - 1, len(HEADERS) - 1))

    # drag & drop
    def mimeTypes(self):
        return ["text/uri-list", INTERNAL_MIME]

    def supportedDragActions(self):
        return Qt.CopyAction | Qt.MoveAction

    def mimeData(self, indexes):
        rows = sorted({ix.row() for ix in indexes})
        paths = [self.tracks[r].path for r in rows]
        if any(p in self.checked for p in paths):
            paths = [t.path for t in self.tracks if t.path in self.checked]
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(p) for p in paths])
        md.setData(INTERNAL_MIME, json.dumps(paths).encode("utf-8"))
        return md


class TrackProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.type_filter = "All"
        self.text = ""
        self.setSortRole(Qt.UserRole)
        self.setSortCaseSensitivity(Qt.CaseInsensitive)

    def set_filter(self, type_filter=None, text=None):
        if type_filter is not None:
            self.type_filter = type_filter
        if text is not None:
            self.text = text.lower().strip()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        t = self.sourceModel().tracks[row]
        if self.type_filter != "All" and t.type != self.type_filter:
            return False
        if self.text:
            i = t.info or {}
            hay = " ".join([t.name, i.get("artist", ""), i.get("album", ""), i.get("title", "")]).lower()
            return all(w in hay for w in self.text.split())
        return True


class RowDelegate(QStyledItemDelegate):
    """Tints checked rows purple."""

    def paint(self, painter, option, index):
        if index.data(Qt.UserRole + 2):
            painter.fillRect(option.rect, QColor(*C["check_tint"]))
        super().paint(painter, option, index)


class CheckDelegate(QStyledItemDelegate):
    """Checkbox centered in its cell; a click anywhere in the cell toggles it."""

    def paint(self, painter, option, index):
        if index.data(Qt.UserRole + 2):
            painter.fillRect(option.rect, QColor(*C["check_tint"]))
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.features &= ~QStyleOptionViewItem.HasCheckIndicator
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        checked = index.data(Qt.CheckStateRole) == Qt.Checked
        r = option.rect
        box = QRect(r.center().x() - 8, r.center().y() - 8, 16, 16)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if checked:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(RED))
            painter.drawRoundedRect(box, 3, 3)
            pen = QPen(QColor("#ffffff"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(box.left() + 4, box.top() + 8)
            path.lineTo(box.left() + 7, box.top() + 11)
            path.lineTo(box.left() + 12, box.top() + 5)
            painter.drawPath(path)
        else:
            painter.setPen(QPen(QColor(C["check_border"]), 1.4))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 3, 3)
        painter.restore()

    def editorEvent(self, event, model, option, index):
        t = event.type()
        if t == event.Type.MouseButtonRelease and event.button() == Qt.LeftButton:
            cur = index.data(Qt.CheckStateRole) == Qt.Checked
            model.setData(index, Qt.Unchecked if cur else Qt.Checked, Qt.CheckStateRole)
            return True
        if t in (event.Type.MouseButtonPress, event.Type.MouseButtonDblClick):
            return True
        return False


class PlayDelegate(QStyledItemDelegate):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model

    def paint(self, painter, option, index):
        if index.data(Qt.UserRole + 2):
            painter.fillRect(option.rect, QColor(*C["check_tint"]))
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        path = index.data(Qt.UserRole + 1)
        playing = path == self.model.playing
        active = playing and not self.model.paused
        r = option.rect
        circle = QRect(r.center().x() - 11, r.center().y() - 11, 22, 22)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if playing:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(YELLOW))
        else:
            painter.setPen(QPen(QColor(C["ring"]), 1.2))
            painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(circle)
        col = QColor("#000000") if playing else QColor(C["ring_icon"])
        painter.setPen(Qt.NoPen)
        painter.setBrush(col)
        cx, cy = circle.center().x() + 1, circle.center().y() + 1  # optical centering
        if active:
            painter.drawRect(cx - 4, cy - 4, 3, 9)
            painter.drawRect(cx + 1, cy - 4, 3, 9)
        else:
            tri = QPainterPath()
            tri.moveTo(cx - 3, cy - 5)
            tri.lineTo(cx + 5, cy)
            tri.lineTo(cx - 3, cy + 5)
            tri.closeSubpath()
            painter.drawPath(tri)
        painter.restore()


class TrackTable(QTableView):
    spacePressed = Signal()
    enterPressed = Signal()
    dragStarting = Signal(list)   # paths about to be dragged
    dragFinished = Signal()
    filesDroppedHere = Signal(list, bool)  # files dropped from other programs onto the list, copy?
    dropHover = Signal(str)

    def __init__(self):
        super().__init__()
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDefaultDropAction(Qt.CopyAction)
        self.current_folder = ""
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(34)
        self.setShowGrid(False)
        self.setSortingEnabled(True)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideMiddle)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and not e.modifiers():
            self.spacePressed.emit()
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.enterPressed.emit()
            return
        super().keyPressEvent(e)

    # files dragged in from Explorer / the desktop land in the folder that's open
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasUrls() and not md.hasFormat(INTERNAL_MIME) and self.current_folder:
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        md = e.mimeData()
        if not md.hasUrls() or md.hasFormat(INTERNAL_MIME) or not self.current_folder:
            e.ignore()
            return
        paths, _ = drop_paths(md)
        copy = drop_is_copy(paths, self.current_folder, e.modifiers(), False)
        self.dropHover.emit(("Copy" if copy else "Move") + f" into {self.current_folder}   (Ctrl = copy, Shift = move)")
        e.setDropAction(Qt.CopyAction if copy else Qt.MoveAction)
        e.accept()

    def dragLeaveEvent(self, e):
        self.dropHover.emit("")

    def dropEvent(self, e):
        self.dropHover.emit("")
        md = e.mimeData()
        if not md.hasUrls() or md.hasFormat(INTERNAL_MIME) or not self.current_folder:
            e.ignore()
            return
        paths, _ = drop_paths(md)
        copy = drop_is_copy(paths, self.current_folder, e.modifiers(), False)
        e.setDropAction(Qt.CopyAction)
        e.accept()
        if paths:
            QTimer.singleShot(0, lambda: self.filesDroppedHere.emit(list(paths), copy))

    def startDrag(self, actions):
        idxs = self.selectionModel().selectedRows()
        if not idxs:
            return
        md = self.model().mimeData(idxs)
        paths = [u.toLocalFile() for u in md.urls()]
        n = len(paths)
        self.dragStarting.emit(paths)
        drag = QDrag(self)
        drag.setMimeData(md)
        drag.setPixmap(self._drag_pixmap(n))
        drag.setHotSpot(QPoint(-14, -10))
        # Windows folders and the desktop decide like Explorer does: same drive = move, other drive = copy.
        # Hold Ctrl to copy or Shift to move. Dropping on this app's folder tree is handled by the tree itself.
        drag.exec(Qt.CopyAction | Qt.MoveAction, Qt.CopyAction)
        self.dragFinished.emit()

    def _drag_pixmap(self, n):
        text = f"{n} track" + ("s" if n != 1 else "")
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        f.setWeight(QFont.DemiBold)
        w = 70 + len(text) * 7
        pm = QPixmap(w * 2, 40 * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(ACCENT), 1))
        p.setBrush(QColor("#000000"))
        p.drawRect(QRect(1, 1, w - 2, 38))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["ring"]))
        p.drawRect(QRect(14, 12, 18, 18))
        p.setBrush(QColor(ACCENT))
        p.drawRect(QRect(10, 8, 18, 18))
        p.setFont(f)
        p.setPen(QColor("#000000"))
        p.drawText(QRect(10, 8, 18, 18), Qt.AlignCenter, str(n) if n < 100 else "99+")
        p.setPen(QColor("#ffffff"))
        p.drawText(QRect(38, 0, w - 40, 40), Qt.AlignVCenter | Qt.AlignLeft, text)
        p.end()
        return pm


# ---------------------------------------------------------------- folder tree

class FolderModel(QFileSystemModel):
    """File system model that only shows an expand arrow on folders that actually contain subfolders."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._has_sub = {}

    def forget(self, path=None):
        if path is None:
            self._has_sub.clear()
        else:
            self._has_sub.pop(norm(path), None)

    @staticmethod
    def _scan(path):
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        if not e.is_dir():
                            continue
                        if e.name.startswith("."):
                            continue
                        if sys.platform == "win32" and e.stat().st_file_attributes & 0x6:  # hidden / system
                            continue
                        return True
                    except OSError:
                        continue
        except OSError:
            return False
        return False

    def hasChildren(self, parent=QModelIndex()):
        if not parent.isValid():
            return super().hasChildren(parent)
        path = self.filePath(parent)
        if not path or len(path.rstrip("\\/")) <= 2 or path in ("/",):  # drives: don't touch slow/removable drives
            return super().hasChildren(parent)
        key = norm(path)
        v = self._has_sub.get(key)
        if v is None:
            v = self._scan(path)
            self._has_sub[key] = v
        return v


class TreeDelegate(QStyledItemDelegate):
    def __init__(self, tree):
        super().__init__(tree)
        self.tree = tree

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if self.tree.drop_index is not None and index == self.tree.drop_index:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(ACCENT), 1, Qt.DashLine))
            painter.setBrush(QColor(224, 88, 58, 50))
            painter.drawRoundedRect(option.rect.adjusted(1, 1, -2, -2), 4, 4)
            painter.restore()


def drop_paths(md):
    """-> (local paths, dragged from this app's track list?)"""
    if md.hasFormat(INTERNAL_MIME):
        try:
            return json.loads(bytes(md.data(INTERNAL_MIME)).decode("utf-8")), True
        except Exception:
            pass
    return [os.path.normpath(u.toLocalFile()) for u in md.urls() if u.isLocalFile() and u.toLocalFile()], False


def drop_is_copy(paths, dest, mods, internal):
    """Like Explorer: Ctrl copies, Shift moves; otherwise same drive moves and another drive copies.
    Tracks dragged inside this app are always moved unless Ctrl is held."""
    if mods & Qt.ControlModifier:
        return True
    if mods & Qt.ShiftModifier:
        return False
    if internal:
        return False
    d = os.path.splitdrive(os.path.abspath(dest))[0].lower()
    return any(os.path.splitdrive(os.path.abspath(p))[0].lower() != d for p in paths)


class FolderTree(QTreeView):
    filesDropped = Signal(list, str, bool)  # paths, destination folder, copy?
    dragHover = Signal(str)

    def __init__(self):
        super().__init__()
        self.drop_index = None
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setHeaderHidden(True)
        self.setAnimated(False)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setItemDelegate(TreeDelegate(self))
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self._expand_hover)

    def _expand_hover(self):
        if self.drop_index is not None:
            self.expand(self.drop_index)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        idx = self.indexAt(e.position().toPoint())
        if not idx.isValid():
            self.drop_index = None
            self.viewport().update()
            e.ignore()
            return
        if idx != self.drop_index:
            self.drop_index = idx
            self._hover_timer.start(700)
            self.viewport().update()
        dest = self.model().filePath(idx)
        paths, internal = drop_paths(e.mimeData())
        copy = drop_is_copy(paths, dest, e.modifiers(), internal)
        self.dragHover.emit(("Copy" if copy else "Move") + f" to {dest}   (Ctrl = copy, Shift = move)")
        e.setDropAction(Qt.CopyAction if copy else Qt.MoveAction)
        e.accept()

    def dragLeaveEvent(self, e):
        self.drop_index = None
        self._hover_timer.stop()
        self.viewport().update()
        self.dragHover.emit("")

    def dropEvent(self, e):
        idx = self.indexAt(e.position().toPoint())
        self.drop_index = None
        self._hover_timer.stop()
        self.viewport().update()
        self.dragHover.emit("")
        if not idx.isValid():
            e.ignore()
            return
        dest = self.model().filePath(idx)
        paths, internal = drop_paths(e.mimeData())
        copy = drop_is_copy(paths, dest, e.modifiers(), internal)  # read now: the event is gone after this returns
        # Report "copy" to the program the files came from, so it never deletes anything itself; we do the move.
        e.setDropAction(Qt.CopyAction)
        e.accept()
        if paths:
            QTimer.singleShot(0, lambda: self.filesDropped.emit(list(paths), dest, copy))


# ---------------------------------------------------------------- player widgets

class SeekSlider(QSlider):
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.maximum() > 0:
            val = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(e.position().x()), self.width())
            self.setValue(val)
            self.sliderMoved.emit(val)
            self.sliderReleased.emit()
        super().mousePressEvent(e)


# ---------------------------------------------------------------- dialogs

class ArtBox(QLabel):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(200, 200)
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setWordWrap(True)
        self.data = None
        self._placeholder()

    def _placeholder(self, text="Drop an image here,\npaste with Ctrl+V,\nor click Browse"):
        self.setPixmap(QPixmap())
        self.setText(text)
        self.setStyleSheet(f"QLabel {{ border: 1px dashed {C['art_border']}; background: {C['panel']}; color: {C['muted']}; font-size: 12px; }}")

    def show_data(self, data, caption=None):
        img = QImage.fromData(data) if data else QImage()
        if img.isNull():
            self._placeholder(caption or "No cover art")
            return
        self.setStyleSheet(f"QLabel {{ border: 1px solid {C['border']}; background: #000; }}")
        self.setText("")
        self.setPixmap(QPixmap.fromImage(img).scaled(198, 198, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if caption:
            self.setToolTip(caption)

    def set_image_bytes(self, data):
        img = QImage.fromData(data)
        if img.isNull():
            return False
        if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
            data = image_to_jpeg(img)  # webp, bmp, gif... become JPEG
        self.data = data
        self.show_data(data)
        self.changed.emit()
        return True

    def set_qimage(self, img):
        if img.isNull():
            return False
        self.data = image_to_jpeg(img)
        self.show_data(self.data)
        self.changed.emit()
        return True

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasImage() or md.hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        for u in md.urls():
            if u.isLocalFile():
                try:
                    with open(u.toLocalFile(), "rb") as fh:
                        if self.set_image_bytes(fh.read()):
                            return
                except OSError:
                    pass
        if md.hasImage():
            self.set_qimage(QImage(md.imageData()))


USER_AGENT = f"MalignaMusicManager/{VERSION} ( http://maligna.net )"


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, image/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


class _ArtNet(QObject):
    results = Signal(int, list, str)   # search id, releases, error
    thumb = Signal(int, int, bytes)    # search id, row, image
    full = Signal(bytes, str)          # image, error


class ArtSearchDialog(QDialog):
    """Searches MusicBrainz for the album and shows covers from the Cover Art Archive."""

    def __init__(self, artist, album, parent):
        super().__init__(parent)
        self.setWindowTitle("Search MusicBrainz for cover art")
        self.resize(820, 600)
        self.image_data = None
        self.search_id = 0
        self.releases = []
        self.net = _ArtNet()
        self.net.results.connect(self._on_results)
        self.net.thumb.connect(self._on_thumb)
        self.net.full.connect(self._on_full)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        row = QHBoxLayout()
        self.q_artist = QLineEdit(artist)
        self.q_artist.setPlaceholderText("Artist")
        self.q_album = QLineEdit(album)
        self.q_album.setPlaceholderText("Album")
        b = QPushButton("Search")
        b.setObjectName("purple")
        b.clicked.connect(self.search)
        self.q_artist.returnPressed.connect(self.search)
        self.q_album.returnPressed.connect(self.search)
        row.addWidget(self.q_artist, 1)
        row.addWidget(self.q_album, 1)
        row.addWidget(b)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setIconSize(QSize(160, 160))
        self.list.setGridSize(QSize(190, 250))
        self.list.setResizeMode(QListView.Adjust)
        self.list.setMovement(QListView.Static)
        self.list.setWordWrap(True)
        self.list.setSpacing(6)
        self.list.itemDoubleClicked.connect(lambda _: self.use_selected())
        self.list.currentRowChanged.connect(lambda r: self.b_use.setEnabled(r >= 0 and self._has_thumb(r)))
        lay.addWidget(self.list, 1)
        bottom = QHBoxLayout()
        note = QLabel("Covers from the Cover Art Archive (coverartarchive.org)")
        note.setObjectName("muted")
        note.setStyleSheet("font-size: 11px;")
        bottom.addWidget(note)
        bottom.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.b_use = QPushButton("Use this cover")
        self.b_use.setObjectName("purple")
        self.b_use.setEnabled(False)
        self.b_use.clicked.connect(self.use_selected)
        bottom.addWidget(cancel)
        bottom.addWidget(self.b_use)
        lay.addLayout(bottom)
        self._placeholder = make_icon("note", C["faint"], 80).pixmap(160, 160)
        if artist or album:
            QTimer.singleShot(0, self.search)
        else:
            self.status.setText("Type the artist and album, then press Search.")

    def _has_thumb(self, row):
        return 0 <= row < len(self.releases) and self.releases[row].get("has_thumb")

    @staticmethod
    def _q(s):
        return s.replace("\\", " ").replace('"', " ").strip()

    def search(self):
        artist, album = self._q(self.q_artist.text()), self._q(self.q_album.text())
        if not album and not artist:
            return
        self.search_id += 1
        sid = self.search_id
        self.list.clear()
        self.releases = []
        self.b_use.setEnabled(False)
        self.status.setText("Searching MusicBrainz…")
        parts = []
        if album:
            parts.append(f'releasegroup:"{album}"')
        if artist:
            parts.append(f'artist:"{artist}"')
        query = " AND ".join(parts)
        net = self.net

        def run():
            try:
                url = "https://musicbrainz.org/ws/2/release-group/?fmt=json&limit=12&query=" + urllib.parse.quote(query)
                data = json.loads(http_get(url).decode("utf-8"))
                out = []
                for rg in data.get("release-groups", []):
                    artist_name = "".join(a.get("name", "") + a.get("joinphrase", "") for a in rg.get("artist-credit", []))
                    out.append({"id": rg.get("id"), "title": rg.get("title", ""), "artist": artist_name,
                                "year": tagio.year_of(rg.get("first-release-date", "")),
                                "type": rg.get("primary-type") or ""})
                net.results.emit(sid, out, "")
            except Exception as e:
                try:
                    net.results.emit(sid, [], str(e))
                except RuntimeError:
                    pass

        threading.Thread(target=run, daemon=True).start()

    def _on_results(self, sid, releases, error):
        if sid != self.search_id:
            return
        if error:
            self.status.setText("Couldn't reach MusicBrainz: " + error)
            return
        if not releases:
            self.status.setText("No matches. Try fewer words, or check the spelling.")
            return
        self.releases = releases
        self.status.setText(f"{len(releases)} result" + ("s" if len(releases) != 1 else "") +
                            " — loading covers… Double-click one to use it.")
        for r in releases:
            meta = " · ".join(x for x in (r["year"], r["type"]) if x)
            it = QListWidgetItem(QIcon(self._placeholder), f"{r['artist']}\n{r['title']}" + (f"\n{meta}" if meta else ""))
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.list.addItem(it)
        net = self.net
        for row, r in enumerate(releases):
            def load(row=row, mbid=r["id"]):
                try:
                    data = http_get(f"https://coverartarchive.org/release-group/{mbid}/front-250", timeout=20)
                except Exception:
                    data = b""
                try:
                    net.thumb.emit(sid, row, data)
                except RuntimeError:
                    pass
            threading.Thread(target=load, daemon=True).start()

    def _on_thumb(self, sid, row, data):
        if sid != self.search_id or row >= self.list.count():
            return
        it = self.list.item(row)
        img = QImage.fromData(data) if data else QImage()
        if img.isNull():
            it.setText(it.text() + "\n(no cover)")
            it.setFlags(Qt.ItemIsEnabled)
            return
        self.releases[row]["has_thumb"] = True
        it.setIcon(QIcon(QPixmap.fromImage(img).scaled(160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        if self.list.currentRow() == row:
            self.b_use.setEnabled(True)
        done = sum(1 for r in self.releases if r.get("has_thumb"))
        self.status.setText(f"{len(self.releases)} results · {done} with covers — double-click one to use it.")

    def use_selected(self):
        row = self.list.currentRow()
        if not self._has_thumb(row):
            return
        mbid = self.releases[row]["id"]
        self.b_use.setEnabled(False)
        self.status.setText("Downloading the full-size cover…")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        net = self.net

        def run():
            err, data = "", b""
            for size in ("1200", "500", ""):
                try:
                    data = http_get(f"https://coverartarchive.org/release-group/{mbid}/front" + (f"-{size}" if size else ""), timeout=40)
                    if data:
                        break
                except Exception as e:
                    err = str(e)
            try:
                net.full.emit(data, "" if data else err)
            except RuntimeError:
                pass

        threading.Thread(target=run, daemon=True).start()

    def _on_full(self, data, error):
        QApplication.restoreOverrideCursor()
        if not data:
            self.status.setText("Download failed: " + error)
            self.b_use.setEnabled(True)
            return
        img = QImage.fromData(data)
        if img.isNull():
            self.status.setText("That cover couldn't be opened.")
            self.b_use.setEnabled(True)
            return
        if max(img.width(), img.height()) > 1400 or data[:3] != b"\xff\xd8\xff":
            img = img.scaled(1200, 1200, Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(img.width(), img.height()) > 1400 else img
            data = image_to_jpeg(img)
        self.image_data = data
        self.accept()


class TagEditor(QDialog):
    def __init__(self, paths, parent, cache):
        super().__init__(parent)
        self.paths = sorted(paths, key=lambda p: os.path.basename(p).lower())
        self.cache = cache
        self.art_action = None  # None | bytes | tagio.REMOVE_ART
        self.rename_to = None
        self.setWindowTitle(f"Edit tags — {len(self.paths)} track" + ("s" if len(self.paths) != 1 else ""))
        self.resize(920, 760)
        self.infos = [tagio.read_info(p) for p in self.paths]
        self.folders = {os.path.dirname(p) for p in self.paths}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(24)
        artcol = QVBoxLayout()
        artcol.setSpacing(8)
        self.art = ArtBox()
        self.art.changed.connect(self._art_set)
        artcol.addWidget(self.art)
        btns = QHBoxLayout()
        b_browse = QPushButton("Browse…")
        b_browse.clicked.connect(self._browse_art)
        self.b_remove = QPushButton("Remove art")
        self.b_remove.clicked.connect(self._remove_art)
        btns.addWidget(b_browse)
        btns.addWidget(self.b_remove)
        artcol.addLayout(btns)
        b_mb = QPushButton("Search MusicBrainz")
        b_mb.setToolTip("Find the cover on MusicBrainz / Cover Art Archive using Album Artist and Album")
        b_mb.clicked.connect(self._search_art)
        artcol.addWidget(b_mb)
        self.cb_embed = QCheckBox("Embed in files")
        self.cb_embed.setChecked(True)
        self.cb_cover = QCheckBox("Save cover.jpg in folder")
        self.cb_cover.setChecked(False)
        self.cb_cover.setEnabled(len(self.folders) == 1)
        artcol.addWidget(self.cb_embed)
        artcol.addWidget(self.cb_cover)
        artcol.addStretch(1)
        top.addLayout(artcol)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.edits = {}
        self.multi = {}
        self.orig = {}
        lab = QLabel("Title")
        lab.setObjectName("muted")
        self.title_edit = QLineEdit()
        if len(self.paths) == 1:
            self.title_edit.setText(self.infos[0].get("title", ""))
        else:
            self.title_edit.setEnabled(False)
            self.title_edit.setPlaceholderText("Several tracks — edit each title in the list below")
        grid.addWidget(lab, 0, 0, 1, 2)
        grid.addWidget(self.title_edit, 1, 0, 1, 2)
        layout_fields = [("album", "Album", 2, 0, 2), ("albumartist", "Album Artist", 4, 0, 1), ("artist", "Artist", 4, 1, 1),
                         ("year", "Year", 6, 0, 1), ("genre", "Genre", 6, 1, 1), ("disc", "Disc #", 8, 0, 1)]
        for field, label, row, col, span in layout_fields:
            lab = QLabel(label)
            lab.setObjectName("muted")
            le = QLineEdit()
            vals = {i.get(field, "") for i in self.infos}
            if len(vals) == 1:
                v = vals.pop()
                le.setText(v)
                self.multi[field] = False
                self.orig[field] = v
            else:
                le.setPlaceholderText("<multiple values>")
                self.multi[field] = True
                self.orig[field] = ""
            le.textChanged.connect(self._update_rename_preview)
            self.edits[field] = le
            grid.addWidget(lab, row, col, 1, span)
            grid.addWidget(le, row + 1, col, 1, span)
        hint = QLabel("Fields showing <multiple values> stay as they are unless you type something.\n"
                      "Clearing a field removes that tag from every track.")
        hint.setObjectName("muted")
        hint.setStyleSheet("font-size: 11px;")
        hint.setWordWrap(True)
        grid.addWidget(hint, 9, 1)
        grid.setRowStretch(10, 1)
        top.addLayout(grid, 1)
        lay.addLayout(top)

        n_wav = sum(1 for p in self.paths if p.lower().endswith(".wav"))
        if n_wav:
            warn = QFrame()
            warn.setObjectName("warn")
            wl = QHBoxLayout(warn)
            wl.setContentsMargins(12, 8, 12, 8)
            wt = QLabel(f"{n_wav} WAV file" + ("s" if n_wav != 1 else "") +
                        " selected — tags are saved, but some players, older Serato and some CDJs don't read WAV tags.")
            wt.setObjectName("warntext")
            wt.setWordWrap(True)
            wl.addWidget(wt)
            lay.addWidget(warn)

        self.table = QTableWidget(len(self.paths), 4)
        self.table.setHorizontalHeaderLabels(["TRACK", "TITLE", "FILE", "TYPE"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setShowGrid(False)
        self.table.setStyleSheet(f"QTableWidget {{ border: 1px solid {C['line']}; }}")
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.resizeSection(0, 70)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        hh.resizeSection(3, 64)
        order = sorted(range(len(self.paths)), key=lambda k: (self._tracknum(self.infos[k].get("track", "")), os.path.basename(self.paths[k]).lower()))
        self.row_paths = []
        for row, k in enumerate(order):
            p, i = self.paths[k], self.infos[k]
            self.row_paths.append((p, i.get("track", ""), i.get("title", "")))
            self.table.setItem(row, 0, QTableWidgetItem(i.get("track", "")))
            self.table.setItem(row, 1, QTableWidgetItem(i.get("title", "")))
            for col, text in ((2, os.path.basename(p)), (3, tagio.file_type(p) or "")):
                it = QTableWidgetItem(text)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setForeground(QBrush(QColor(C["muted"])))
                self.table.setItem(row, col, it)
        lay.addWidget(self.table, 1)
        if len(self.paths) == 1:  # the Title field and the list's title cell are the same thing
            self.title_edit.textChanged.connect(lambda t: self.table.item(0, 1).setText(t))
            self.table.itemChanged.connect(lambda it: it.column() == 1 and it.text() != self.title_edit.text()
                                           and self.title_edit.setText(it.text()))

        bottom = QHBoxLayout()
        b_num = QPushButton("Auto-number")
        b_num.setToolTip("Number the tracks 1, 2, 3… in the order shown")
        b_num.clicked.connect(self._autonumber)
        b_titles = QPushButton("Titles from filenames")
        b_titles.setToolTip('"03 - Wire Saint.mp3" becomes the title "Wire Saint"')
        b_titles.clicked.connect(self._titles_from_files)
        bottom.addWidget(b_num)
        bottom.addWidget(b_titles)
        bottom.addSpacing(10)
        self.cb_rename = QCheckBox("Rename folder after saving")
        self.cb_rename.setEnabled(len(self.folders) == 1)
        self.cb_rename.toggled.connect(self._update_rename_preview)
        self.lbl_rename = QLabel("")
        self.lbl_rename.setObjectName("accent")
        bottom.addWidget(self.cb_rename)
        bottom.addWidget(self.lbl_rename)
        bottom.addStretch(1)
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        b_save = QPushButton("Save")
        b_save.setObjectName("primary")
        b_save.setDefault(True)
        b_save.clicked.connect(self._save)
        bottom.addWidget(b_cancel)
        bottom.addWidget(b_save)
        lay.addLayout(bottom)

        QShortcut(QKeySequence.Paste, self, activated=self._paste)
        self._load_current_art()
        self._update_rename_preview()

    @staticmethod
    def _tracknum(s):
        m = re.match(r"\s*(\d+)", s or "")
        return int(m.group(1)) if m else 9999

    def _load_current_art(self):
        with_art = [p for p, i in zip(self.paths, self.infos) if i.get("has_art")]
        if not with_art:
            self.art.show_data(None, "No cover art")
            return
        first = tagio.read_art(with_art[0])
        same = len(with_art) == len(self.paths)
        if same and len(with_art) <= 60:
            same = all(tagio.read_art(p) == first for p in with_art[1:])
        cap = None if same else ("Covers differ between tracks" if len(with_art) == len(self.paths)
                                 else f"Only {len(with_art)} of {len(self.paths)} tracks have art")
        self.art.show_data(first, cap)
        if cap:
            self.art.setToolTip(cap)

    def _art_set(self):
        self.art_action = self.art.data

    def _browse_art(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose cover art", next(iter(self.folders)),
                                              "Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif)")
        if path:
            with open(path, "rb") as fh:
                if not self.art.set_image_bytes(fh.read()):
                    QMessageBox.warning(self, APP_NAME, "That file couldn't be opened as an image.")

    def _paste(self):
        fw = QApplication.focusWidget()
        md = QApplication.clipboard().mimeData()
        if isinstance(fw, QLineEdit) and not md.hasImage():
            fw.paste()
            return
        if md.hasImage():
            self.art.set_qimage(QApplication.clipboard().image())
        elif md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    try:
                        with open(u.toLocalFile(), "rb") as fh:
                            if self.art.set_image_bytes(fh.read()):
                                return
                    except OSError:
                        pass
        elif isinstance(fw, QLineEdit):
            fw.paste()

    def _search_art(self):
        artist = self.edits["albumartist"].text().strip() or self.edits["artist"].text().strip()
        album = self.edits["album"].text().strip()
        dlg = ArtSearchDialog(artist, album, self)
        if dlg.exec() and dlg.image_data:
            if not self.art.set_image_bytes(dlg.image_data):
                QMessageBox.warning(self, APP_NAME, "That cover couldn't be opened as an image.")

    def _remove_art(self):
        self.art_action = tagio.REMOVE_ART
        self.art.data = None
        self.art.show_data(None, "Art will be removed")

    def _autonumber(self):
        n = self.table.rowCount()
        for r in range(n):
            self.table.item(r, 0).setText(str(r + 1))

    def _titles_from_files(self):
        artist = self.edits["artist"].text().strip() or self.edits["albumartist"].text().strip()
        for r in range(self.table.rowCount()):
            stem = os.path.splitext(self.table.item(r, 2).text())[0]
            t = re.sub(r"^\s*\d{1,3}\s*[-._)\]]?\s*", "", stem)
            if artist and t.lower().startswith(artist.lower() + " - "):
                t = t[len(artist) + 3:]
            t = t.replace("_", " ").strip()
            self.table.item(r, 1).setText(t or stem)

    def _summary_now(self):
        infos = []
        for i in self.infos:
            d = dict(i)
            for f in ("albumartist", "artist", "album", "year"):
                txt = self.edits[f].text().strip()
                if not self.multi[f] or txt:
                    d[f] = txt
            infos.append(d)
        return tagio.summarize(infos)

    def _update_rename_preview(self, *_):
        if not self.cb_rename.isEnabled():
            self.lbl_rename.setText("")
            self.cb_rename.setToolTip("Only available when all tracks are in one folder")
            return
        s = self._summary_now()
        name = tagio.build_name(s) if s["albumartist"] and s["album"] else ""
        self.lbl_rename.setText(("→ " + name) if name else "(needs artist and album)")
        self.lbl_rename.setVisible(self.cb_rename.isChecked())
        self._proposed = name

    def _save(self):
        common = {}
        for f, le in self.edits.items():
            txt = le.text().strip()
            if self.multi[f]:
                if txt:
                    common[f] = txt
            elif txt != self.orig[f]:
                common[f] = txt
        per_file = {}
        for r, (p, t0, ti0) in enumerate(self.row_paths):
            ch = dict(common)
            t1 = self.table.item(r, 0).text().strip()
            ti1 = self.table.item(r, 1).text().strip()
            if t1 != t0:
                ch["track"] = t1
            if ti1 != ti0:
                ch["title"] = ti1
            per_file[p] = ch
        art = self.art_action if self.cb_embed.isChecked() else None
        todo = [p for p in self.paths if per_file[p] or art is not None]
        errors = []
        prog = QProgressDialog("Saving tags…", "", 0, len(todo), self)
        prog.setCancelButton(None)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(400)
        self.parent().release_files(todo)
        for k, p in enumerate(todo):
            prog.setValue(k)
            QApplication.processEvents()
            try:
                tagio.write_tags(p, per_file[p], art)
                self.cache.forget(p)
            except Exception as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        prog.setValue(len(todo))
        if self.cb_cover.isChecked() and isinstance(self.art_action, (bytes, bytearray)):
            folder = next(iter(self.folders))
            try:
                data = self.art_action
                if tagio.image_mime(data) != "image/jpeg":
                    data = image_to_jpeg(QImage.fromData(data))
                with open(os.path.join(folder, "cover.jpg"), "wb") as fh:
                    fh.write(data)
            except Exception as e:
                errors.append(f"cover.jpg: {e}")
        if errors:
            QMessageBox.warning(self, APP_NAME, "Some files couldn't be saved:\n\n" + "\n".join(errors[:15]) +
                                ("\n…" if len(errors) > 15 else ""))
        if self.cb_rename.isEnabled() and self.cb_rename.isChecked() and getattr(self, "_proposed", ""):
            self.rename_to = self._proposed
        self.accept()


class MoveToNewFolderDialog(QDialog):
    def __init__(self, parent, default_parent, default_name):
        super().__init__(parent)
        self.setWindowTitle("Move to new folder")
        self.resize(560, 200)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(8)
        l1 = QLabel("Folder name")
        l1.setObjectName("muted")
        self.name = QLineEdit(default_name)
        self.name.selectAll()
        l2 = QLabel("Create it in")
        l2.setObjectName("muted")
        row = QHBoxLayout()
        self.loc = QLineEdit(default_parent)
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse)
        row.addWidget(self.loc, 1)
        row.addWidget(b)
        self.note = QLabel("")
        self.note.setObjectName("warntext")
        for w in (l1, self.name, l2):
            lay.addWidget(w)
        lay.addLayout(row)
        lay.addWidget(self.note)
        bb = QDialogButtonBox()
        ok = bb.addButton("Move", QDialogButtonBox.AcceptRole)
        ok.setObjectName("primary")
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.name.textChanged.connect(self._check)
        self.loc.textChanged.connect(self._check)
        self._check()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Create the new folder in", self.loc.text())
        if d:
            self.loc.setText(os.path.normpath(d))

    def target(self):
        return os.path.join(self.loc.text().strip(), tagio.safe_name(self.name.text()))

    def _check(self):
        n = tagio.safe_name(self.name.text())
        if n and n != self.name.text().strip():
            self.note.setText(f'Will be named "{n}" (characters Windows doesn\'t allow are removed)')
        elif n and os.path.isdir(self.target()):
            self.note.setText("A folder with this name already exists there — the tracks will be moved into it.")
        else:
            self.note.setText("")

    def _ok(self):
        if not tagio.safe_name(self.name.text()):
            self.note.setText("Type a folder name.")
            return
        if not os.path.isdir(self.loc.text().strip()):
            self.note.setText("That location doesn't exist.")
            return
        self.accept()


class ConvertDialog(QDialog):
    def __init__(self, parent, paths, n_mp3):
        super().__init__(parent)
        self.setWindowTitle("Convert to MP3")
        self.resize(540, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        counts = {}
        for p in paths:
            t = tagio.file_type(p) or "?"
            counts[t] = counts.get(t, 0) + 1
        n = len(paths)
        head = QLabel(f"Convert {n} file" + ("s" if n != 1 else "") + " to MP3, 320 kbps")
        head.setStyleSheet("font-size: 15px; font-weight: 600;")
        lay.addWidget(head)
        detail = " · ".join(f"{v} {k}" for k, v in sorted(counts.items()))
        if n_mp3:
            detail += f"   ({n_mp3} MP3" + ("s" if n_mp3 != 1 else "") + " skipped)"
        d = QLabel(detail + "\nTags and cover art are copied to the MP3s.")
        d.setObjectName("muted")
        d.setWordWrap(True)
        lay.addWidget(d)
        lay.addSpacing(6)
        row = QHBoxLayout()
        lab = QLabel("If an MP3 with the same name exists:")
        self.existing = QComboBox()
        self.existing.addItem("Keep both", "both")
        self.existing.addItem("Skip that file", "skip")
        self.existing.addItem("Overwrite it", "overwrite")
        st = QSettings()
        i = self.existing.findData(st.value("convert_existing", "both"))
        self.existing.setCurrentIndex(max(0, i))
        row.addWidget(lab)
        row.addWidget(self.existing, 1)
        lay.addLayout(row)
        folders = sorted({os.path.dirname(p) for p in paths})
        self.cb_newfolder = QCheckBox("Convert and save to new folder in parent folder")
        self.cb_newfolder.setChecked(st.value("convert_newfolder", "false") in (True, "true"))
        self.lbl_newfolder = QLabel()
        self.lbl_newfolder.setContentsMargins(24, 0, 0, 0)
        self.lbl_newfolder.setWordWrap(True)
        outs = [os.path.basename(converter.output_folder(f)) for f in folders]
        self._out_text = ("→ " + outs[0]) if len(outs) == 1 else (f"→ {len(outs)} new folders, e.g. " + outs[0])
        self.cb_newfolder.toggled.connect(self._update_newfolder)
        lay.addWidget(self.cb_newfolder)
        lay.addWidget(self.lbl_newfolder)
        self.cb_delete = QCheckBox("Delete original file after converting")
        self.cb_delete.setToolTip("Only files that converted successfully are deleted. They go to the Recycle Bin.")
        self.cb_delete.setChecked(st.value("convert_delete", "false") in (True, "true"))
        lay.addWidget(self.cb_delete)
        self._update_newfolder()
        lay.addStretch(1)
        bb = QDialogButtonBox()
        ok = bb.addButton("Convert", QDialogButtonBox.AcceptRole)
        ok.setObjectName("purple")
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        st = QSettings()
        st.setValue("convert_existing", self.existing.currentData())
        st.setValue("convert_delete", "true" if self.cb_delete.isChecked() else "false")
        st.setValue("convert_newfolder", "true" if self.cb_newfolder.isChecked() else "false")
        self.accept()

    def _update_newfolder(self, *_):
        on = self.cb_newfolder.isChecked()
        self.lbl_newfolder.setText(self._out_text if on else "MP3s are saved next to the originals.")
        self.lbl_newfolder.setStyleSheet(f"color: {C['accent_text'] if on else C['muted']}; font-size: 12px;")


class RenameDialog(QDialog):
    STATUS = {"ok": ("Ready", "ok"), "va": ("Various Artists", "va"), "notags": ("No tags", "notags"),
              "exists": ("Name exists", "exists"), "same": ("Already named", None), "noaudio": ("No audio files", None),
              "mb": ("MusicBrainz suggestion", "mb"), "edited": ("Edited", "ok")}

    def __init__(self, folders, parent, cache, title):
        super().__init__(parent)
        self.main = parent
        self.cache = cache
        self.folders = folders
        self.setWindowTitle(title)
        self.resize(1000, 560)
        self.result_renames = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)
        prow = QHBoxLayout()
        pl = QLabel("Pattern")
        pl.setObjectName("muted")
        self.pattern = QLineEdit(tagio.DEFAULT_PATTERN)  # always starts fresh; edits apply to this window only
        self.pattern.setToolTip("Tokens: %albumartist%  %album%  %year%")
        self.pattern.setFont(QFont("Consolas"))
        self.pattern.textChanged.connect(self._recompute_names)
        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("muted")
        prow.addWidget(pl)
        prow.addWidget(self.pattern, 1)
        prow.addWidget(self.summary_lbl)
        lay.addLayout(prow)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "CURRENT NAME", "", "NEW NAME (double-click to edit)", "STATUS"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.resizeSection(0, 40)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.resizeSection(2, 26)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Fixed)
        hh.resizeSection(4, 170)
        self.table.itemChanged.connect(self._item_changed)
        lay.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        b_tags = QPushButton("Edit tags of selected…")
        b_tags.clicked.connect(self._edit_tags)
        b_mb = QPushButton("Look up on MusicBrainz")
        b_mb.setToolTip("Searches MusicBrainz by folder name for the highlighted rows.\nResults are only suggestions and start unticked.")
        b_mb.clicked.connect(self._musicbrainz)
        bottom.addWidget(b_tags)
        bottom.addWidget(b_mb)
        bottom.addStretch(1)
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        self.b_go = QPushButton("Rename")
        self.b_go.setObjectName("primary")
        self.b_go.clicked.connect(self._go)
        bottom.addWidget(b_cancel)
        bottom.addWidget(self.b_go)
        lay.addLayout(bottom)

        self.rows = []  # dicts: folder, summary, status, name, manual
        self._busy = False
        self._load()

    def _audio_files(self, folder):
        try:
            return [e.path for e in os.scandir(folder) if e.is_file() and tagio.file_type(e.path)]
        except OSError:
            return []

    def _load(self):
        prog = QProgressDialog("Reading tags…", "Cancel", 0, len(self.folders), self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(500)
        self.rows = []
        for k, folder in enumerate(self.folders):
            prog.setValue(k)
            QApplication.processEvents()
            if prog.wasCanceled():
                break
            files = self._audio_files(folder)
            infos = [self.cache.read(p) for p in files]
            summ = tagio.summarize(infos) if infos else None
            self.rows.append({"folder": folder, "summary": summ, "has_audio": bool(files), "name": "", "manual": False, "mb": False})
        prog.setValue(len(self.folders))
        self._recompute_names()

    def _recompute_names(self):
        pat = self.pattern.text() or tagio.DEFAULT_PATTERN
        for r in self.rows:
            if r["manual"] or r["mb"]:
                continue
            s = r["summary"]
            if not r["has_audio"]:
                r["name"], r["base"] = "", "noaudio"
            elif not s or not s["albumartist"] or not s["album"]:
                r["name"], r["base"] = "", "notags"
            else:
                r["name"] = tagio.build_name(s, pat)
                r["base"] = "va" if s["various"] else "ok"
        self._refresh_table()

    def _status(self, r, taken):
        folder = r["folder"]
        name = r["name"]
        if not name:
            return r.get("base", "notags")
        if name == os.path.basename(folder):
            return "same"
        parent = os.path.dirname(folder)
        target = os.path.join(parent, name)
        key = norm(target)
        if taken.get(key, 0) > 1:
            return "exists"
        if os.path.exists(target) and norm(target) != norm(folder):
            return "exists"
        if r["mb"]:
            return "mb"
        if r["manual"]:
            return "edited"
        return r.get("base", "ok")

    def _refresh_table(self):
        self._busy = True
        taken = {}
        for r in self.rows:
            if r["name"]:
                k = norm(os.path.join(os.path.dirname(r["folder"]), r["name"]))
                taken[k] = taken.get(k, 0) + 1
        prev_checks = {}
        for i in range(self.table.rowCount()):
            it = self.table.item(i, 0)
            if it is not None:
                prev_checks[i] = it.checkState() == Qt.Checked
        first = self.table.rowCount() == 0
        self.table.setRowCount(len(self.rows))
        ready = attention = 0
        for i, r in enumerate(self.rows):
            st = self._status(r, taken)
            r["status"] = st
            good = st in ("ok", "va", "edited")
            if good:
                ready += 1
            elif st not in ("same",):
                attention += 1
            chk = self.table.item(i, 0) or QTableWidgetItem()
            chk.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            can = st in ("ok", "va", "edited", "mb")
            if first or not can or r.get("_status_changed_to_good"):
                chk.setCheckState(Qt.Checked if good else Qt.Unchecked)
            elif i in prev_checks:
                chk.setCheckState(Qt.Checked if prev_checks[i] and can else Qt.Unchecked)
            if not can:
                chk.setFlags(Qt.ItemIsSelectable)
            self.table.setItem(i, 0, chk)
            cur = QTableWidgetItem(os.path.basename(r["folder"]) or r["folder"])
            cur.setToolTip(r["folder"])
            cur.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            cur.setForeground(QBrush(QColor(C["body"])))
            self.table.setItem(i, 1, cur)
            arrow = QTableWidgetItem("→")
            arrow.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            arrow.setForeground(QBrush(QColor(C["faint"])))
            self.table.setItem(i, 2, arrow)
            nm = QTableWidgetItem(r["name"] or ("(no tags found)" if st == "notags" else ""))
            nm.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable)
            if not r["name"]:
                nm.setForeground(QBrush(QColor(C["faint"])))
            self.table.setItem(i, 3, nm)
            label, key = self.STATUS[st]
            sti = QTableWidgetItem(label)
            sti.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            sti.setForeground(QBrush(QColor(C["status"][key] if key else C["muted"])))
            self.table.setItem(i, 4, sti)
            r["_status_changed_to_good"] = False
        self._busy = False
        self.summary_lbl.setText(f"{len(self.rows)} folder" + ("s" if len(self.rows) != 1 else "") +
                                 f" · {ready} ready · {attention} need attention")
        self._update_go()

    def _item_changed(self, item):
        if self._busy:
            return
        r = self.rows[item.row()]
        if item.column() == 3:
            txt = tagio.safe_name(item.text())
            if txt == "(no tags found)":
                return
            r["name"] = txt
            r["manual"] = bool(txt)
            r["mb"] = False
            r["_status_changed_to_good"] = True
            self._refresh_table()
        elif item.column() == 0:
            self._update_go()

    def _update_go(self):
        n = sum(1 for i in range(self.table.rowCount())
                if self.table.item(i, 0) and self.table.item(i, 0).checkState() == Qt.Checked)
        self.b_go.setText(f"Rename {n} folder" + ("s" if n != 1 else ""))
        self.b_go.setEnabled(n > 0)

    def _selected_rows(self):
        return sorted({ix.row() for ix in self.table.selectionModel().selectedRows()} or
                      ({self.table.currentRow()} if self.table.currentRow() >= 0 else set()))

    def _edit_tags(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, APP_NAME, "Highlight a folder in the list first.")
            return
        r = self.rows[rows[0]]
        files = self._audio_files(r["folder"])
        if not files:
            return
        dlg = TagEditor(files, self.main, self.cache)
        dlg.cb_rename.setChecked(False)
        dlg.cb_rename.setEnabled(False)
        dlg.cb_rename.setToolTip("Use the Rename button in this window instead")
        if dlg.exec():
            infos = [self.cache.read(p) for p in files]
            r["summary"] = tagio.summarize(infos)
            r["manual"] = r["mb"] = False
            r["_status_changed_to_good"] = True
            self._recompute_names()

    def _musicbrainz(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, APP_NAME, "Highlight one or more folders in the list first.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        found = 0
        failed = None
        try:
            for i in rows:
                r = self.rows[i]
                q = re.sub(r"[_\[\]{}()]+", " ", os.path.basename(r["folder"]))
                q = re.sub(r"\b(flac|mp3|wav|320|v0|web|cd|vinyl|rip)\b", " ", q, flags=re.I)
                q = re.sub(r"\s+", " ", q).strip()
                if not q:
                    continue
                try:
                    url = "https://musicbrainz.org/ws/2/release/?fmt=json&limit=1&query=" + urllib.parse.quote(q)
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    rel = (data.get("releases") or [None])[0]
                    if rel and rel.get("score", 0) >= 70:
                        artist = "".join(ac.get("name", "") + ac.get("joinphrase", "") for ac in rel.get("artist-credit", []))
                        summ = {"albumartist": artist, "album": rel.get("title", ""), "year": tagio.year_of(rel.get("date", "")), "various": False}
                        r["name"] = tagio.build_name(summ, self.pattern.text() or tagio.DEFAULT_PATTERN)
                        r["mb"] = True
                        r["manual"] = False
                        found += 1
                    time.sleep(1.0)  # MusicBrainz allows about one request per second
                except Exception as e:
                    failed = str(e)
        finally:
            QApplication.restoreOverrideCursor()
        self._refresh_table()
        for i in rows:
            if self.rows[i]["mb"]:
                self.table.item(i, 0).setCheckState(Qt.Unchecked)
        if failed and not found:
            QMessageBox.warning(self, APP_NAME, "Couldn't reach MusicBrainz:\n" + failed)
        elif not found:
            QMessageBox.information(self, APP_NAME, "No confident match found on MusicBrainz.")
        else:
            QMessageBox.information(self, APP_NAME, f"{found} suggestion" + ("s" if found != 1 else "") +
                                    " added. Check them, then tick the ones you want to rename.")

    def _go(self):
        self.result_renames = []
        for i, r in enumerate(self.rows):
            it = self.table.item(i, 0)
            if it and it.checkState() == Qt.Checked and r["name"] and r["status"] in ("ok", "va", "edited", "mb"):
                self.result_renames.append((r["folder"], os.path.join(os.path.dirname(r["folder"]), r["name"])))
        self.accept()


# ---------------------------------------------------------------- main window

class Scanner(QObject):
    batch = Signal(int, list)

    def __init__(self, cache):
        super().__init__()
        self.cache = cache
        self.gen = 0

    def start(self, gen, tracks):
        self.gen = gen
        threading.Thread(target=self._run, args=(gen, [(t.path, t.size, t.mtime) for t in tracks]), daemon=True).start()

    def _run(self, gen, items):
        out = []
        last = time.time()
        for path, size, mtime in items:
            if self.gen != gen:
                return
            info = self.cache.get(path, size, mtime)
            if info is None:
                info = tagio.read_info(path)
                self.cache.put(path, size, mtime, info)
            out.append((path, info))
            if len(out) >= 40 or time.time() - last > 0.25:
                self.batch.emit(gen, out)
                out = []
                last = time.time()
        if out and self.gen == gen:
            self.batch.emit(gen, out)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        self.cache = InfoCache()
        self.cur = None
        self.history = []
        self.expanded = set()
        self.undo_stack = []
        self.listing_sig = None
        self.gen = 0
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1280, 800)

        self.model = TrackModel()
        self.proxy = TrackProxy()
        self.proxy.setSourceModel(self.model)
        self.scanner = Scanner(self.cache)
        self.scanner.batch.connect(self._on_batch)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(float(self.settings.value("volume", 0.8)))
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.errorOccurred.connect(self._on_player_error)

        self._build_ui()
        self._build_menus()
        self._build_shortcuts()

        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        st = self.settings.value("splitter")
        if st:
            self.splitter.restoreState(st)
        start = self.settings.value("last_folder") or QStandardPaths.writableLocation(QStandardPaths.MusicLocation) or os.path.expanduser("~")
        if not os.path.isdir(start):
            start = os.path.expanduser("~")
        QTimer.singleShot(0, lambda: self.navigate(start))
        QApplication.instance().applicationStateChanged.connect(self._on_app_state)

    # ---------- UI
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        tb = QHBoxLayout()
        tb.setContentsMargins(12, 10, 12, 10)
        tb.setSpacing(8)
        self.b_back = self._tool("back", "Back (Backspace)", self.go_back)
        self.b_up = self._tool("up", "Up one folder (Alt+Up)", self.go_up)
        self.b_refresh = self._tool("refresh", "Refresh (F5)", self.refresh_all)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Type a folder path and press Enter")
        self.path_edit.returnPressed.connect(lambda: self.navigate(self.path_edit.text().strip().strip('"')))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search this folder")
        self._search_act = self.search.addAction(make_icon("search", C["muted"]), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.search.textChanged.connect(lambda t: (self.proxy.set_filter(text=t), self._update_selbar()))
        for w in (self.b_back, self.b_up, self.b_refresh):
            tb.addWidget(w)
        tb.addWidget(self.path_edit, 1)
        tb.addWidget(self.search)
        tbw = QFrame()
        tbw.setObjectName("selbar")
        tbw.setLayout(tb)
        root.addWidget(tbw)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(1)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 12, 8, 10)
        ll.setSpacing(6)
        lab = QLabel("FOLDERS")
        lab.setObjectName("section")
        lab.setContentsMargins(8, 0, 0, 4)
        ll.addWidget(lab)
        self.tree = FolderTree()
        self.tree.expanded.connect(self._on_tree_expanded)
        self.tree.collapsed.connect(self._on_tree_collapsed)
        self.tree.clicked.connect(self._on_tree_clicked)
        self._tree_nav_timer = QTimer(self)
        self._tree_nav_timer.setSingleShot(True)
        self._tree_nav_timer.timeout.connect(self._open_pending_tree_path)
        QShortcut(QKeySequence.Delete, self.tree, activated=self._delete_tree_current, context=Qt.WidgetShortcut)
        self.tree.activated.connect(self._on_tree_clicked)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.filesDropped.connect(self._on_files_dropped)
        self.tree.dragHover.connect(lambda s: self.statusBar().showMessage(s))
        ll.addWidget(self.tree, 1)
        lab2 = QLabel("FILTER BY TYPE")
        lab2.setObjectName("section")
        lab2.setContentsMargins(8, 8, 0, 2)
        ll.addWidget(lab2)
        chips = QWidget()
        cg = QGridLayout(chips)
        cg.setContentsMargins(4, 0, 4, 0)
        cg.setSpacing(6)
        self.type_group = QButtonGroup(self)
        self.type_group.setExclusive(True)
        for k, t in enumerate(TYPE_FILTERS):
            b = QPushButton(t)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            if t == "All":
                b.setChecked(True)
            self.type_group.addButton(b)
            cg.addWidget(b, k // 4, k % 4)
        self.type_group.buttonClicked.connect(lambda b: (self.proxy.set_filter(type_filter=b.text()), self._update_selbar()))
        ll.addWidget(chips)
        self.splitter.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.selbar = QFrame()
        self.selbar.setObjectName("selbar")
        sl = QHBoxLayout(self.selbar)
        sl.setContentsMargins(14, 8, 14, 8)
        sl.setSpacing(10)
        self.cb_all = QCheckBox("All")
        self.cb_all.setToolTip("Check or uncheck every track shown")
        self.cb_all.setTristate(False)
        self.cb_all.clicked.connect(self._toggle_all)
        self.sel_label = QLabel("No tracks checked")
        self.sel_label.setStyleSheet("font-weight: 500;")
        self.count_label = QLabel("")
        self.count_label.setObjectName("muted")
        self.b_tags = QPushButton(" Edit tags…")
        self.b_tags.clicked.connect(self.edit_tags)
        self.b_convert = QPushButton(" Convert to MP3…")
        self.b_convert.setObjectName("purple")
        self.b_convert.setToolTip("Convert WAV, FLAC and other files to MP3 320 kbps (Ctrl+E)")
        self.b_convert.clicked.connect(self.convert_to_mp3)
        self.b_newfolder = QPushButton(" Move to new folder…")
        self.b_newfolder.clicked.connect(self.move_to_new_folder)
        self.b_delete = QPushButton(" Delete")
        self.b_delete.setObjectName("danger")
        self.b_delete.clicked.connect(self.delete_tracks)
        sl.addWidget(self.cb_all)
        sl.addWidget(self.sel_label)
        sl.addWidget(self.count_label)
        sl.addStretch(1)
        sl.addWidget(self.b_tags)
        sl.addWidget(self.b_convert)
        sl.addWidget(self.b_newfolder)
        sl.addWidget(self.b_delete)
        rl.addWidget(self.selbar)

        self.table = TrackTable()
        self.table.setObjectName("tracks")
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setItemDelegateForColumn(C_CHECK, CheckDelegate(self.table))
        self.table.setItemDelegateForColumn(C_PLAY, PlayDelegate(self.model, self.table))
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionsMovable(False)
        hh.setMinimumSectionSize(30)
        widths = {C_CHECK: 40, C_PLAY: 40, C_LEN: 80, C_TYPE: 70, C_SIZE: 90, C_BIT: 80, C_ARTIST: 170, C_ALBUM: 170}
        for c, w in widths.items():
            hh.resizeSection(c, w)
        hh.setSectionResizeMode(C_CHECK, QHeaderView.Fixed)
        hh.setSectionResizeMode(C_PLAY, QHeaderView.Fixed)
        hh.setSectionResizeMode(C_NAME, QHeaderView.Stretch)
        hs = self.settings.value("header")
        if hs:
            hh.restoreState(hs)
            hh.setSectionResizeMode(C_NAME, QHeaderView.Stretch)
        else:
            self.table.sortByColumn(C_NAME, Qt.AscendingOrder)
        self.table.doubleClicked.connect(self._on_double)
        self.table.clicked.connect(self._on_click)
        self.table.spacePressed.connect(self.toggle_play)
        self.table.dragStarting.connect(lambda paths: self.release_files(paths))
        self.table.dragFinished.connect(self._after_drag_out)
        self.table.filesDroppedHere.connect(lambda paths, copy: self.transfer(paths, self.cur, copy))
        self.table.dropHover.connect(lambda s: self.statusBar().showMessage(s))
        self.table.enterPressed.connect(self.play_current)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._update_selbar())
        self.model.checkedChanged.connect(self._update_selbar)
        rl.addWidget(self.table, 1)

        self.empty_label = QLabel("No audio files in this folder", self.table.viewport())
        self.empty_label.setObjectName("muted")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()

        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([250, 1030])
        root.addWidget(self.splitter, 1)

        bar = QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(78)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(18, 0, 20, 0)
        bl.setSpacing(12)
        self.b_prev = self._tool("prev", "Previous track", lambda: self.step_track(-1), flat=True)
        self.b_play = QToolButton()
        self.b_play.setObjectName("play")
        self.b_play.setFixedSize(42, 42)
        self.b_play.setIcon(make_icon("play", "#000000"))
        self.b_play.setIconSize(QSize(18, 18))
        self.b_play.setToolTip("Play / pause (Space)")
        self.b_play.clicked.connect(self.toggle_play)
        self.b_next = self._tool("next", "Next track", lambda: self.step_track(1), flat=True)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.now_name = QLabel("Nothing playing")
        self.now_name.setStyleSheet("font-weight: 500; background: transparent;")
        self.now_meta = QLabel("Double-click a track, or press Space")
        self.now_meta.setObjectName("muted")
        self.now_meta.setStyleSheet("font-size: 11px; background: transparent;")
        for w in (self.now_name, self.now_meta):
            w.setFixedWidth(260)
            info.addWidget(w)
        self.pos_lbl = QLabel("0:00")
        self.pos_lbl.setStyleSheet("background: transparent; font-family: Consolas, monospace;")
        self.seek = SeekSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderReleased.connect(lambda: self.player.setPosition(self.seek.value()))
        self.seek.sliderMoved.connect(lambda v: self.pos_lbl.setText(fmt_time(v / 1000)))
        self.dur_lbl = QLabel("0:00")
        self.dur_lbl.setObjectName("muted")
        self.dur_lbl.setStyleSheet("font-family: Consolas, monospace;")
        vol_icon = QLabel()
        self.vol_icon = vol_icon
        vol_icon.setStyleSheet("background: transparent;")
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setObjectName("volume")
        self.vol.setRange(0, 100)
        self.vol.setFixedWidth(90)
        self.vol.setValue(int(self.audio.volume() * 100))
        self.vol.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        bl.addWidget(self.b_prev)
        bl.addWidget(self.b_play)
        bl.addWidget(self.b_next)
        bl.addSpacing(6)
        bl.addLayout(info)
        bl.addWidget(self.pos_lbl)
        bl.addWidget(self.seek, 1)
        bl.addWidget(self.dur_lbl)
        bl.addSpacing(10)
        bl.addWidget(vol_icon)
        bl.addWidget(self.vol)
        root.addWidget(bar)

        self.setCentralWidget(central)
        self.apply_icons()
        self.statusBar().setSizeGripEnabled(True)
        self._new_tree_model()
        self._update_selbar()

    def apply_icons(self):
        """Icons drawn in the current theme's colors."""
        for b in self.findChildren(QToolButton):
            kind = b.property("icon_kind")
            if kind:
                b.setIcon(make_icon(kind, C["icon"] if b.objectName() == "flat" else C["tool_icon"], 22))
        self.b_tags.setIcon(make_icon("tag", "#ffffff", 16))
        self.b_convert.setIcon(make_icon("note", "#000000", 16))
        self.b_newfolder.setIcon(make_icon("folder_plus", "#ffffff", 16))
        self.b_delete.setIcon(make_icon("trash", "#000000", 16))
        self._search_act.setIcon(make_icon("search", C["muted"]))
        self.vol_icon.setPixmap(make_icon("volume", C["muted"], 16).pixmap(16, 16))
        playing = self.player.playbackState() == QMediaPlayer.PlayingState
        self.b_play.setIcon(make_icon("pause" if playing else "play", "#000000"))

    def set_theme(self, name):
        set_theme(name)
        self.settings.setValue("theme", C["name"])
        app = QApplication.instance()
        app.setPalette(make_palette())
        app.setStyleSheet(build_stylesheet())
        self.apply_icons()
        self._update_selbar()
        self._repaint_rows()
        self.tree.viewport().update()
        for name_, act in self.theme_actions.items():
            act.setChecked(name_ == C["name"])

    def _tool(self, icon, tip, fn, flat=False):
        b = QToolButton()
        b.setProperty("icon_kind", icon)
        b.setIconSize(QSize(20, 20))
        b.setFixedSize(34, 34)
        b.setStyleSheet("padding: 0;")
        b.setToolTip(tip)
        if flat:
            b.setObjectName("flat")
        b.clicked.connect(fn)
        return b

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        m.addAction("Open folder…", self.open_folder_dialog, QKeySequence("Ctrl+O"))
        m.addAction("Refresh", self.refresh_all, QKeySequence("F5"))
        m.addSeparator()
        m.addAction("Exit", self.close)
        m = mb.addMenu("&Edit")
        self.act_undo = m.addAction("Undo", self.undo, QKeySequence.Undo)
        m.addSeparator()
        m.addAction("Check all shown", lambda: self._set_all(True))
        m.addAction("Uncheck all", lambda: self.model.set_checked(list(self.model.checked), False))
        m.addAction("Check highlighted rows", self.check_highlighted, QKeySequence("Ctrl+Space"))
        m.addSeparator()
        m.addAction("Search", lambda: (self.search.setFocus(), self.search.selectAll()), QKeySequence.Find)
        m.addSeparator()
        tm = m.addMenu("Theme")
        self.theme_actions = {}
        for key, label in (("dark", "Dark"), ("light", "Light")):
            act = tm.addAction(label, lambda k=key: self.set_theme(k))
            act.setCheckable(True)
            act.setChecked(C.get("name", "dark") == key)
            self.theme_actions[key] = act
        m = mb.addMenu("&Tracks")
        m.addAction("Play / pause", self.toggle_play)
        m.addAction("Edit tags…", self.edit_tags, QKeySequence("Ctrl+T"))
        m.addAction("Convert to MP3 (320 kbps)…", self.convert_to_mp3, QKeySequence("Ctrl+E"))
        m.addAction("Move to new folder…", self.move_to_new_folder, QKeySequence("Ctrl+Shift+N"))
        m.addAction("Move to…", lambda: self.move_to_dialog(False), QKeySequence("Ctrl+M"))
        m.addAction("Copy to…", lambda: self.move_to_dialog(True))
        m.addSeparator()
        m.addAction("Delete (to Recycle Bin)", self.delete_tracks, QKeySequence.Delete)
        m = mb.addMenu("F&older")
        m.addAction("Rename this folder from tags…", lambda: self.rename_from_tags([self.cur]))
        m.addAction("Rename subfolders from tags…", lambda: self.rename_subfolders(self.cur))
        m.addAction("Edit tags of all tracks…", lambda: self.edit_tags(all_tracks=True))
        m.addSeparator()
        m.addAction("New folder…", lambda: self.new_folder(self.cur))
        m.addAction("Delete this folder…", lambda: self.delete_folder(self.cur))
        m.addAction("Show in Explorer", lambda: show_in_explorer(self.cur) if self.cur else None)
        m = mb.addMenu("&Help")
        m.addAction("Keyboard shortcuts", self.show_shortcuts)
        m.addAction("About", self.show_about)

    def _build_shortcuts(self):
        QShortcut(QKeySequence("Backspace"), self.table, activated=self.go_back)
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.go_back)
        QShortcut(QKeySequence("Alt+Up"), self, activated=self.go_up)
        QShortcut(QKeySequence("Ctrl+Right"), self, activated=lambda: self.player.setPosition(self.player.position() + 10000))
        QShortcut(QKeySequence("Ctrl+Left"), self, activated=lambda: self.player.setPosition(max(0, self.player.position() - 10000)))

    def show_about(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"About {APP_NAME}")
        lay = QHBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 28, 22)
        lay.setSpacing(20)
        pic = QLabel()
        pic.setPixmap(app_icon().pixmap(96, 96))
        pic.setAlignment(Qt.AlignTop)
        lay.addWidget(pic)
        col = QVBoxLayout()
        col.setSpacing(6)
        title = QLabel(f"<b style='font-size:16px'>{APP_NAME}</b>&nbsp;&nbsp;<span style='color:{C['muted']}'>{VERSION}</span>")
        sub = QLabel("Sort, preview and organize music tracks.")
        sub.setObjectName("muted")
        credit = QLabel("vibe coded by jc")
        link = QLabel(f"<a href='http://maligna.net' style='color:{PURPLE if C.get('name') == 'light' else '#c77dff'}'>http://maligna.net</a>")
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        for w_ in (title, sub):
            col.addWidget(w_)
        col.addSpacing(10)
        col.addWidget(credit)
        col.addWidget(link)
        col.addStretch(1)
        ok = QPushButton("Close")
        ok.clicked.connect(dlg.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(ok)
        col.addLayout(row)
        lay.addLayout(col)
        dlg.exec()

    def show_shortcuts(self):
        QMessageBox.information(self, "Keyboard shortcuts", "\n".join([
            "Space — play / pause the highlighted track",
            "Enter / double-click — play the highlighted track",
            "Ctrl+Left / Ctrl+Right — jump 10 seconds",
            "Ctrl+Space — check the highlighted rows",
            "Ctrl+T — edit tags",
            "Ctrl+E — convert to MP3 320",
            "Ctrl+Shift+N — move to new folder",
            "Ctrl+M — move to…",
            "Delete — send to Recycle Bin",
            "Ctrl+Z — undo the last move or rename",
            "Ctrl+F — search",
            "Backspace / Alt+Left — back",
            "Alt+Up — up one folder",
            "F5 — refresh",
            "",
            "Drag checked tracks onto a folder on the left to move them.",
            "Hold Ctrl while dropping to copy instead.",
            "Drag tracks onto a Windows folder or the desktop: same drive moves,",
            "another drive copies (like Explorer). Hold Ctrl to copy, Shift to move.",
            "Dragging into Ableton or a browser copies them.",
            "Drag files or folders from Explorer onto the track list (open folder)",
            "or onto a folder on the left to bring them in, same rules.",
        ]))

    # ---------- folder tree
    def _new_tree_model(self, remap=None):
        """(Re)builds the folder tree, keeping the folders that were open. remap(path) -> new path after renames."""
        keep = set()
        for p in self.expanded:
            q = remap(p) if remap else p
            if os.path.isdir(q):
                keep.add(os.path.normpath(q))
        fsm = FolderModel(self)
        fsm.setOption(QFileSystemModel.DontWatchForChanges, True)  # keeps Windows from locking folders
        fsm.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives)
        fsm.setReadOnly(False)  # lets the model rename/create folders in place, so the tree never resets
        fsm.setRootPath("")
        fsm.directoryLoaded.connect(self._on_dir_loaded)
        old = self.tree.model()
        self.tree.setModel(fsm)
        self.tree.selectionModel().currentChanged.connect(self._on_tree_current)
        for c in (1, 2, 3):
            self.tree.hideColumn(c)
        if old is not None:
            old.deleteLater()
        self.fsm = fsm
        self.expanded = set()
        for p in sorted(keep, key=len):
            idx = fsm.index(QDir.fromNativeSeparators(p))
            if idx.isValid():
                self.tree.expand(idx)

    def _on_tree_expanded(self, idx):
        p = self.fsm.filePath(idx)
        if p:
            self.expanded.add(os.path.normpath(p))

    def _on_tree_collapsed(self, idx):
        self.expanded.discard(os.path.normpath(self.fsm.filePath(idx)))

    def _expand_chain(self, idx):
        p = idx.parent()
        chain = []
        while p.isValid():
            chain.append(p)
            p = p.parent()
        for c in reversed(chain):
            self.tree.expand(c)

    def _select_in_tree(self, path, reveal=True):
        idx = self.fsm.index(QDir.fromNativeSeparators(path))
        if not idx.isValid():
            return
        self._expand_chain(idx)
        self.tree.setCurrentIndex(idx)
        if reveal:
            self.reveal_in_tree(path)

    def reveal_in_tree(self, path, top=False):
        """Scrolls the tree to a folder, and keeps it there while folders above it finish loading."""
        self._reveal = (os.path.normpath(path), top, time.time() + 2.5)
        idx = self.fsm.index(QDir.fromNativeSeparators(path))
        if idx.isValid():
            self._expand_chain(idx)
        QTimer.singleShot(30, self._do_reveal)

    def _do_reveal(self):
        r = getattr(self, "_reveal", None)
        if not r:
            return
        idx = self.fsm.index(QDir.fromNativeSeparators(r[0]))
        if idx.isValid():
            self.tree.scrollTo(idx, QAbstractItemView.PositionAtTop if r[1] else QAbstractItemView.PositionAtCenter)

    def _on_dir_loaded(self, loaded):
        r = getattr(self, "_reveal", None)
        if r and time.time() < r[2]:
            target = norm(r[0])
            if target == norm(loaded) or target.startswith(norm(loaded).rstrip("\\/") + os.sep):
                QTimer.singleShot(0, self._do_reveal)

    def _on_tree_clicked(self, idx):
        path = self.fsm.filePath(idx)
        if path and norm(path) != norm(self.cur or ""):
            self.navigate(path, select_tree=False)

    def _on_tree_current(self, cur, prev):
        """Arrow keys in the folder tree open the folder (after a short pause, so holding a key stays smooth)."""
        if not cur.isValid() or not self.tree.hasFocus():
            return
        self._pending_tree_path = self.fsm.filePath(cur)
        self._tree_nav_timer.start(140)

    def _open_pending_tree_path(self):
        path = getattr(self, "_pending_tree_path", None)
        if path and os.path.isdir(path) and norm(path) != norm(self.cur or ""):
            self.navigate(path, select_tree=False)

    # ---------- navigation
    def navigate(self, path, push=True, select_tree=True):
        if not path:
            return
        path = os.path.normpath(os.path.expanduser(path))
        if not os.path.isdir(path):
            QMessageBox.warning(self, APP_NAME, f"Folder not found:\n{path}")
            self.path_edit.setText(self.cur or "")
            return
        if push and self.cur and norm(self.cur) != norm(path):
            self.history.append(self.cur)
            self.history = self.history[-100:]
        self.cur = path
        self.table.current_folder = path
        self.settings.setValue("last_folder", path)
        self.path_edit.setText(path)
        self.setWindowTitle(f"{os.path.basename(path) or path} — {APP_NAME}")
        if select_tree:
            self._select_in_tree(path)
        self.load_folder()

    def go_back(self):
        while self.history:
            p = self.history.pop()
            if os.path.isdir(p):
                self.navigate(p, push=False)
                return

    def go_up(self):
        if self.cur:
            parent = os.path.dirname(self.cur.rstrip("\\/"))
            if parent and norm(parent) != norm(self.cur):
                self.navigate(parent)

    def open_folder_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Open folder", self.cur or "")
        if d:
            self.navigate(d)

    def _listing(self, folder):
        out = []
        try:
            with os.scandir(folder) as it:
                for e in it:
                    try:
                        if e.is_file() and os.path.splitext(e.name)[1].lower() in tagio.AUDIO_EXTS:
                            out.append((e.path, e.stat()))
                    except OSError:
                        pass
        except OSError as ex:
            self.statusBar().showMessage(f"Can't open folder: {ex}", 6000)
        return out

    def load_folder(self, keep_selection=False):
        if not self.cur:
            return
        listing = self._listing(self.cur)
        self.listing_sig = sorted((p, st.st_size, st.st_mtime) for p, st in listing)
        sel = self._highlighted_paths() if keep_selection else []
        tracks = []
        for p, st in listing:
            t = Track(p, st)
            t.info = self.cache.get(p, st.st_size, st.st_mtime)
            tracks.append(t)
        self.model.set_tracks(tracks)
        self.gen += 1
        missing = [t for t in tracks if t.info is None]
        if missing:
            self.scanner.start(self.gen, missing)
        if sel:
            self._select_paths(sel)
        self.empty_label.setVisible(not tracks)
        self._place_empty_label()
        self._update_selbar()

    def _place_empty_label(self):
        vp = self.table.viewport()
        self.empty_label.setGeometry(0, 0, vp.width(), vp.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_empty_label()

    def _on_batch(self, gen, items):
        if gen == self.gen:
            self.model.apply_infos(items)
            if self.model.playing:
                self._update_now_playing()

    def _on_app_state(self, state):
        if state == Qt.ApplicationActive and self.cur and os.path.isdir(self.cur):
            listing = self._listing(self.cur)
            sig = sorted((p, st.st_size, st.st_mtime) for p, st in listing)
            if sig != self.listing_sig:
                self.load_folder(keep_selection=True)

    def refresh_all(self):
        cur = self.cur
        self._new_tree_model()
        if cur and os.path.isdir(cur):
            self._select_in_tree(cur)
            self.load_folder(keep_selection=True)
        elif cur:
            self.go_up()

    # ---------- selection helpers
    def _highlighted_paths(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return [self.proxy.data(ix, Qt.UserRole + 1) for ix in sorted(rows, key=lambda i: i.row())]

    def _select_paths(self, paths):
        sm = self.table.selectionModel()
        sm.clearSelection()
        want = set(paths)
        for r in range(self.proxy.rowCount()):
            ix = self.proxy.index(r, 0)
            if self.proxy.data(ix, Qt.UserRole + 1) in want:
                sm.select(ix, QItemSelectionModel.Select | QItemSelectionModel.Rows)

    def _visible_paths(self):
        return [self.proxy.data(self.proxy.index(r, 0), Qt.UserRole + 1) for r in range(self.proxy.rowCount())]

    def targets(self):
        """Checked tracks (in view order), or the highlighted rows if nothing is checked."""
        if self.model.checked:
            order = {p: i for i, p in enumerate(self._visible_paths())}
            return sorted(self.model.checked, key=lambda p: order.get(p, 1 << 30))
        return self._highlighted_paths()

    def check_highlighted(self):
        hp = self._highlighted_paths()
        if hp:
            all_on = all(p in self.model.checked for p in hp)
            self.model.set_checked(hp, not all_on)

    def _set_all(self, on):
        self.model.set_checked(self._visible_paths(), on)

    def _toggle_all(self):
        vis = self._visible_paths()
        all_on = bool(vis) and all(p in self.model.checked for p in vis)
        self.model.set_checked(vis, not all_on)

    def _update_selbar(self):
        n = len(self.model.checked)
        vis = self._visible_paths()
        total = len(self.model.tracks)
        hidden = total - len(vis)
        hl = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        if n:
            self.sel_label.setText(f"{n} track" + ("s" if n != 1 else "") + " checked")
            self.selbar.setStyleSheet(f"QFrame#selbar {{ background: {C['highlight']}; }}")
        elif hl > 1:
            self.sel_label.setText(f"{hl} tracks highlighted")
            self.selbar.setStyleSheet("")
        else:
            self.sel_label.setText("No tracks checked")
            self.selbar.setStyleSheet("")
        txt = f"· {total} track" + ("s" if total != 1 else "") + " in this folder"
        if hidden:
            txt += f" ({hidden} hidden by filter)"
        self.count_label.setText(txt)
        self.cb_all.blockSignals(True)
        self.cb_all.setChecked(bool(vis) and all(p in self.model.checked for p in vis))
        self.cb_all.blockSignals(False)
        has = bool(n or hl)
        for b in (self.b_tags, self.b_convert, self.b_newfolder, self.b_delete):
            b.setEnabled(has)
        self.act_undo.setEnabled(bool(self.undo_stack)) if hasattr(self, "act_undo") else None

    # ---------- player
    def play_path(self, path):
        if not path:
            return
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()
        self.model.playing = path
        self.model.paused = False
        self._repaint_rows()
        self._update_now_playing()

    def _update_now_playing(self):
        p = self.model.playing
        if not p:
            self.now_name.setText("Nothing playing")
            self.now_meta.setText("Double-click a track, or press Space")
            return
        info = self.cache.read(p) if os.path.exists(p) else {}
        title = info.get("title") or os.path.splitext(os.path.basename(p))[0]
        artist = info.get("artist")
        name = f"{artist} — {title}" if artist else title
        fm = self.now_name.fontMetrics()
        self.now_name.setText(fm.elidedText(name, Qt.ElideRight, 258))
        self.now_name.setToolTip(p)
        meta = [tagio.file_type(p) or ""]
        if info.get("bitrate"):
            meta.append(f"{info['bitrate']} kbps")
        try:
            meta.append(fmt_size(os.path.getsize(p)))
        except OSError:
            pass
        self.now_meta.setText(" · ".join(m for m in meta if m))

    def _repaint_rows(self):
        if self.model.tracks:
            self.model.dataChanged.emit(self.model.index(0, 0), self.model.index(len(self.model.tracks) - 1, len(HEADERS) - 1))

    def current_path(self):
        ix = self.table.currentIndex()
        if ix.isValid():
            return self.proxy.data(self.proxy.index(ix.row(), 0), Qt.UserRole + 1)
        return None

    def toggle_play(self):
        cur = self.current_path()
        if cur and cur != self.model.playing:
            self.play_path(cur)
            return
        if not self.model.playing:
            vis = self._visible_paths()
            if vis:
                self.play_path(vis[0])
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def play_current(self):
        cur = self.current_path()
        if cur:
            self.play_path(cur)

    def step_track(self, d):
        vis = self._visible_paths()
        if not vis:
            return
        if self.model.playing in vis:
            i = vis.index(self.model.playing) + d
        else:
            i = 0
        if 0 <= i < len(vis):
            self.play_path(vis[i])
            self._select_paths([vis[i]])
            self.table.scrollTo(self.proxy.index(i, 0))
            self.table.setCurrentIndex(self.proxy.index(i, C_NAME))

    def _on_click(self, ix):
        if ix.column() == C_PLAY:
            path = self.proxy.data(ix, Qt.UserRole + 1)
            if path == self.model.playing:
                if self.player.playbackState() == QMediaPlayer.PlayingState:
                    self.player.pause()
                else:
                    self.player.play()
            else:
                self.play_path(path)

    def _on_double(self, ix):
        if ix.column() not in (C_CHECK, C_PLAY):
            self.play_path(self.proxy.data(ix, Qt.UserRole + 1))

    def _on_position(self, pos):
        if not self.seek.isSliderDown():
            self.seek.setValue(pos)
            self.pos_lbl.setText(fmt_time(pos / 1000))

    def _on_duration(self, d):
        self.seek.setRange(0, max(0, d))
        self.dur_lbl.setText(fmt_time(d / 1000))

    def _on_state(self, st):
        playing = st == QMediaPlayer.PlayingState
        self.b_play.setIcon(make_icon("pause" if playing else "play", "#000000"))
        self.model.paused = not playing
        self._repaint_rows()

    def _on_media_status(self, status):
        if status == QMediaPlayer.EndOfMedia:
            self.seek.setValue(0)
            self.pos_lbl.setText("0:00")

    def _on_player_error(self, err, msg):
        if err != QMediaPlayer.NoError:
            self.statusBar().showMessage(f"Can't play this file: {msg}", 8000)

    def release_files(self, paths=None, folder=None):
        """Stop the player if it's holding one of these files (Windows won't move or rename open files)."""
        p = self.model.playing
        if not p:
            return
        hit = False
        if paths and norm(p) in {norm(x) for x in paths}:
            hit = True
        if folder and norm(p).startswith(norm(folder) + os.sep):
            hit = True
        if folder is None and paths is None:
            hit = True
        if hit:
            self.player.stop()
            self.player.setSource(QUrl())
            self.model.playing = None
            self.seek.setRange(0, 0)
            self.pos_lbl.setText("0:00")
            self.dur_lbl.setText("0:00")
            self._update_now_playing()
            self._repaint_rows()

    # ---------- file operations
    def _resolve_conflicts(self, paths, dest, copy):
        clashes = [p for p in paths if os.path.exists(os.path.join(dest, os.path.basename(p)))
                   and norm(os.path.dirname(p)) != norm(dest)]
        if not clashes:
            return "skip"
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        n = len(clashes)
        box.setText(f"{n} file" + ("s" if n != 1 else "") + f" with the same name already exist" + ("s" if n == 1 else "") +
                    f" in “{os.path.basename(dest) or dest}”.")
        box.setInformativeText("\n".join(os.path.basename(p) for p in clashes[:8]) + ("\n…" if n > 8 else ""))
        b_both = box.addButton("Keep both", QMessageBox.AcceptRole)
        b_replace = box.addButton("Replace", QMessageBox.DestructiveRole)
        b_skip = box.addButton("Skip those", QMessageBox.RejectRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(b_both)
        box.exec()
        c = box.clickedButton()
        if c == b_both:
            return "both"
        if c == b_replace:
            return "replace"
        if c == b_skip:
            return "skip"
        return None

    def transfer(self, paths, dest, copy=False):
        paths = [os.path.normpath(p) for p in paths if os.path.isfile(p) or os.path.isdir(p)]
        if not paths or not dest or not os.path.isdir(dest):
            return 0
        # a folder can't go inside itself
        paths = [p for p in paths if not (os.path.isdir(p) and (norm(dest) == norm(p) or norm(dest).startswith(norm(p) + os.sep)))]
        if not copy:
            paths = [p for p in paths if norm(os.path.dirname(p)) != norm(dest)]
        if not paths:
            self.statusBar().showMessage("Already in that folder.", 4000)
            return 0
        mode = self._resolve_conflicts(paths, dest, copy)
        if mode is None:
            return 0
        if not copy:
            self.release_files(paths)
            for p in paths:
                if os.path.isdir(p):
                    self.release_files(folder=p)
        self.gen += 1  # stop the background scan
        done, errors = [], []
        prog = QProgressDialog(("Copying" if copy else "Moving") + " tracks…", "Cancel", 0, len(paths), self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(600)
        for k, p in enumerate(paths):
            prog.setValue(k)
            QApplication.processEvents()
            if prog.wasCanceled():
                break
            target = os.path.join(dest, os.path.basename(p))
            if norm(target) == norm(p):
                target = unique_path(target)
            elif os.path.exists(target):
                if mode == "skip":
                    continue
                if mode == "both":
                    target = unique_path(target)
                elif mode == "replace":
                    try:
                        send2trash.send2trash(target)
                    except Exception as e:
                        errors.append(f"{os.path.basename(p)}: {e}")
                        continue
            try:
                if copy:
                    if os.path.isdir(p):
                        shutil.copytree(p, target)
                    else:
                        shutil.copy2(p, target)
                else:
                    shutil.move(p, target)
                done.append((p, target))
            except Exception as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        prog.setValue(len(paths))
        if done and not copy:
            self.undo_stack.append(("move", done))
            self.model.set_checked([s for s, _ in done], False)
        if errors:
            QMessageBox.warning(self, APP_NAME, "Some files couldn't be " + ("copied" if copy else "moved") + ":\n\n" +
                                "\n".join(errors[:15]) + ("\n…" if len(errors) > 15 else ""))
        verb = "Copied" if copy else "Moved"
        if done:
            n_dirs = sum(1 for _, t in done if os.path.isdir(t))
            n_files = len(done) - n_dirs
            what = " and ".join(x for x in (
                (f"{n_files} file" + ("s" if n_files != 1 else "")) if n_files else "",
                (f"{n_dirs} folder" + ("s" if n_dirs != 1 else "")) if n_dirs else "") if x)
            self.statusBar().showMessage(f"{verb} {what} to {dest}" + ("" if copy else "   (Ctrl+Z to undo)"), 8000)
            if n_dirs:  # folders changed: update just those parts of the tree, without scrolling
                touched = {dest} | ({os.path.dirname(s) for s, t in done if os.path.isdir(t)} if not copy else set())
                for d in touched:
                    self.fsm.forget(d)
                    self._reload_tree_dir(d)
                if not copy:
                    moved = [(s, t) for s, t in done if os.path.isdir(t)]
                    remap = self.make_remap(moved)
                    if self.cur and remap(self.cur) != self.cur:
                        self.navigate(remap(self.cur), push=False)
                        return len(done)
        self.load_folder(keep_selection=True)
        return len(done)

    def _after_drag_out(self):
        """Files may have been moved by Explorer; refresh the list once it's done."""
        for delay in (300, 1500):
            QTimer.singleShot(delay, self._refresh_if_changed)

    def _refresh_if_changed(self):
        if not self.cur or not os.path.isdir(self.cur):
            return
        sig = sorted((p, st.st_size, st.st_mtime) for p, st in self._listing(self.cur))
        if sig != self.listing_sig:
            gone = [p for p in self.model.checked if not os.path.exists(p)]
            if gone:
                self.model.set_checked(gone, False)
            self.load_folder(keep_selection=True)

    def _on_files_dropped(self, paths, dest, copy):
        self.transfer(paths, dest, copy)

    def move_to_dialog(self, copy):
        paths = self.targets()
        if not paths:
            return
        d = QFileDialog.getExistingDirectory(self, ("Copy" if copy else "Move") + f" {len(paths)} track(s) to", self.cur or "")
        if d:
            self.transfer(paths, os.path.normpath(d), copy)

    def move_to_new_folder(self):
        paths = self.targets()
        if not paths:
            return
        infos = [self.cache.read(p) for p in paths]
        s = tagio.summarize(infos)
        default = tagio.build_name(s) if s["albumartist"] and s["album"] else "New folder"
        dlg = MoveToNewFolderDialog(self, self.cur, default)
        if not dlg.exec():
            return
        target = dlg.target()
        created = not os.path.isdir(target)
        err = self.tree_mkdir(target)
        if err:
            QMessageBox.warning(self, APP_NAME, f"Couldn't create the folder:\n{err}")
            return
        n = self.transfer(paths, target)
        if created:
            if n == 0:
                self.tree_rmdir(target)
            elif self.undo_stack and self.undo_stack[-1][0] == "move":
                self.undo_stack[-1] = ("move", self.undo_stack[-1][1], target)
        self.after_folder_changes(focus=target if n else None)

    def convert_to_mp3(self):
        paths = self.targets()
        if not paths:
            return
        src = [p for p in paths if tagio.file_type(p) != "MP3" and os.path.isfile(p)]
        if not src:
            QMessageBox.information(self, APP_NAME, "Those tracks are already MP3s.")
            return
        if not converter.ffmpeg_exe():
            QMessageBox.warning(self, APP_NAME, "The converter (ffmpeg) is missing from this build.")
            return
        dlg = ConvertDialog(self, src, len(paths) - len(src))
        if not dlg.exec():
            return
        delete = dlg.cb_delete.isChecked()
        existing = dlg.existing.currentData()
        to_new = dlg.cb_newfolder.isChecked()
        new_dirs, made_dirs = [], []
        if to_new:
            for f in sorted({os.path.dirname(p) for p in src}):
                out = converter.output_folder(f)
                existed = os.path.isdir(out)
                err = self.tree_mkdir(out)
                if err:
                    QMessageBox.warning(self, APP_NAME, f"Couldn't create the folder “{os.path.basename(out)}”:\n{err}")
                    return
                new_dirs.append(out)
                if not existed:
                    made_dirs.append(out)
        planned = converter.plan(src, existing, to_new_folder=to_new)
        jobs = [(s, d) for s, d, _ in planned if d]
        skipped = [s for s, d, _ in planned if not d]
        if existing == "overwrite":
            self.release_files([d for _, d in jobs])
        if delete:
            self.release_files([s for s, _ in jobs])
        results = []
        if jobs:
            self.gen += 1
            conv = converter.Converter(jobs)
            self._conv = conv
            n = len(jobs)
            prog = QProgressDialog("Converting…", "Cancel", 0, n, self)
            prog.setWindowTitle("Convert to MP3")
            prog.setWindowModality(Qt.WindowModal)
            prog.setMinimumDuration(0)
            prog.setMinimumWidth(420)
            prog.setAutoClose(False)
            prog.setAutoReset(False)
            loop = QEventLoop()
            state = {"cancelled": False}

            def on_progress(k, name):
                prog.setValue(k)
                prog.setLabelText(f"Converting {k + 1} of {n}\n{name}")

            def on_finished(res, cancelled):
                results.extend(res)
                state["cancelled"] = cancelled
                loop.quit()

            conv.progress.connect(on_progress)
            conv.finished.connect(on_finished)
            prog.canceled.connect(conv.cancel)
            conv.start()
            loop.exec()
            prog.setValue(n)
            prog.close()
        ok = [(s, d) for s, d, e in results if not e]
        failed = [(s, e) for s, d, e in results if e and e != "cancelled"]
        del_errors = []
        if delete and ok:
            for s, _ in ok:
                try:
                    send2trash.send2trash(os.path.normpath(s))
                except Exception as e:
                    del_errors.append(f"{os.path.basename(s)}: {e}")
            self.model.set_checked([s for s, _ in ok], False)
        for s, d in ok:
            self.cache.forget(d)
        for d in made_dirs:  # don't leave empty folders behind if nothing converted
            if os.path.isdir(d) and not os.listdir(d):
                self.tree_rmdir(d)
        if to_new:
            self.after_folder_changes(focus=new_dirs[0] if ok and new_dirs and os.path.isdir(new_dirs[0]) else None)
        self.load_folder()
        if ok and norm(os.path.dirname(ok[0][1])) == norm(self.cur or ""):
            self._select_paths([d for _, d in ok])
        parts = [f"Converted {len(ok)} file" + ("s" if len(ok) != 1 else "")]
        if to_new and ok:
            parts[0] += " to “" + os.path.basename(new_dirs[0]) + "”" + (f" (+{len(new_dirs) - 1} more)" if len(new_dirs) > 1 else "")
        if delete and ok:
            parts.append(f"{len(ok) - len(del_errors)} original" + ("s" if len(ok) - len(del_errors) != 1 else "") + " sent to the Recycle Bin")
        if skipped:
            parts.append(f"{len(skipped)} skipped (MP3 already exists)")
        if failed:
            parts.append(f"{len(failed)} failed")
        if results and len(results) < len(jobs) or any(e == "cancelled" for _, _, e in results):
            parts.append("cancelled")
        self.statusBar().showMessage(" · ".join(parts), 10000)
        if failed or del_errors:
            lines = [f"{os.path.basename(s)}: {e}" for s, e in failed] + del_errors
            QMessageBox.warning(self, APP_NAME, " · ".join(parts) + "\n\n" + "\n".join(lines[:15]) + ("\n…" if len(lines) > 15 else ""))

    def delete_tracks(self):
        paths = self.targets()
        if not paths:
            return
        n = len(paths)
        msg = (f"Send “{os.path.basename(paths[0])}” to the Recycle Bin?" if n == 1 else
               f"Send {n} tracks to the Recycle Bin?")
        if QMessageBox.question(self, APP_NAME, msg, QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Yes) != QMessageBox.Yes:
            return
        self.release_files(paths)
        self.gen += 1
        errors = []
        for p in paths:
            try:
                send2trash.send2trash(os.path.normpath(p))
            except Exception as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        self.model.set_checked(paths, False)
        if errors:
            QMessageBox.warning(self, APP_NAME, "Some files couldn't be deleted:\n\n" + "\n".join(errors[:15]))
        self.statusBar().showMessage(f"Sent {n - len(errors)} track" + ("s" if n - len(errors) != 1 else "") + " to the Recycle Bin", 6000)
        self.load_folder()

    def undo(self):
        if not self.undo_stack:
            self.statusBar().showMessage("Nothing to undo", 3000)
            return
        entry = self.undo_stack.pop()
        kind, pairs = entry[0], entry[1]
        made_folder = entry[2] if len(entry) > 2 else None
        self.release_files(paths=[d for _, d in pairs])
        errors = []
        undone = []
        for src, dst in reversed(pairs):
            if kind == "rename":
                self.release_files(folder=dst)
                err = self.tree_rename_dir(dst, src)
                if err:
                    errors.append(f"{os.path.basename(dst)}: {err}")
                else:
                    undone.append((dst, src))
                continue
            try:
                if os.path.exists(src):
                    errors.append(f"{os.path.basename(src)} already exists again")
                    continue
                os.makedirs(os.path.dirname(src), exist_ok=True)
                shutil.move(dst, src)
            except Exception as e:
                errors.append(f"{os.path.basename(dst)}: {e}")
        if made_folder and os.path.isdir(made_folder) and not os.listdir(made_folder):
            self.tree_rmdir(made_folder)
        if kind == "move":
            for src, dst in pairs:
                if os.path.isdir(src):  # a folder came back: show it in the tree again
                    for d in (os.path.dirname(src), os.path.dirname(dst)):
                        self.fsm.forget(d)
                        self._reload_tree_dir(d)
        if errors:
            QMessageBox.warning(self, APP_NAME, "Undo couldn't restore everything:\n\n" + "\n".join(errors[:15]))
        what = "rename" if kind == "rename" else "move"
        self.statusBar().showMessage(f"Undid the last {what}", 5000)
        if kind == "rename":
            self.after_folder_changes(undone, focus=undone[-1][1] if undone else None)
        else:
            self.after_folder_changes()
            self.load_folder(keep_selection=True)
        self._update_selbar()

    def refresh_tree_keep(self, remap=None, focus=None, focus_top=False):
        """Rebuilds the tree after folders changed, keeping open folders and scroll position near `focus`."""
        cur = self.cur
        if remap:
            self.history = [remap(h) for h in self.history]
        self._new_tree_model(remap)
        if cur and os.path.isdir(cur):
            self.navigate(cur, push=False)
        elif cur:
            parent = os.path.dirname(cur)
            self.navigate(parent if os.path.isdir(parent) else os.path.expanduser("~"), push=False)
        if focus and os.path.isdir(focus):
            self.reveal_in_tree(focus, top=focus_top)

    @staticmethod
    def make_remap(pairs):
        """pairs of (old, new) folder paths -> function that rewrites any path inside them."""
        def remap(p):
            for old, new in pairs:
                o = norm(old)
                if norm(p) == o or norm(p).startswith(o + os.sep):
                    return new + p[len(old):]
            return p
        return remap

    def _rename_focus(self, pairs):
        """Where the tree should stay after renaming: the folder itself, or the parent of a batch."""
        if len(pairs) == 1:
            return pairs[0][1], False
        return os.path.dirname(pairs[-1][1]), True

    # ---------- tags & renaming
    def edit_tags(self, all_tracks=False):
        paths = [t.path for t in self.model.tracks] if all_tracks else self.targets()
        if not paths:
            if all_tracks:
                QMessageBox.information(self, APP_NAME, "There are no audio files in this folder.")
            return
        dlg = TagEditor(paths, self, self.cache)
        if dlg.exec():
            for p in paths:
                self.cache.forget(p)
            self.load_folder(keep_selection=True)
            if dlg.rename_to:
                folder = os.path.dirname(paths[0])
                self.do_renames([(folder, os.path.join(os.path.dirname(folder), dlg.rename_to))])

    def rename_from_tags(self, folders):
        folders = [f for f in folders if f and os.path.isdir(f)]
        if not folders:
            return
        title = "Rename folder from tags" if len(folders) == 1 else "Rename folders from tags"
        dlg = RenameDialog(folders, self, self.cache, title + (" — " + os.path.basename(folders[0]) if len(folders) == 1 else ""))
        if dlg.exec() and dlg.result_renames:
            self.do_renames(dlg.result_renames)

    def rename_subfolders(self, parent):
        if not parent or not os.path.isdir(parent):
            return
        try:
            subs = sorted((e.path for e in os.scandir(parent) if e.is_dir()), key=lambda p: os.path.basename(p).lower())
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        if not subs:
            QMessageBox.information(self, APP_NAME, "This folder has no subfolders.")
            return
        dlg = RenameDialog(subs, self, self.cache, f"Rename subfolders from tags — {parent}")
        if dlg.exec() and dlg.result_renames:
            self.do_renames(dlg.result_renames)

    # ---------- folder changes that update the tree in place
    def tree_rename_dir(self, old, new):
        """Renames a folder. Returns an error message, or "" on success."""
        if os.path.exists(new) and norm(new) != norm(old):
            return "a folder with that name already exists"
        self.fsm.forget(old)
        self.fsm.forget(new)
        idx = self.fsm.index(QDir.fromNativeSeparators(old))
        if idx.isValid() and norm(os.path.dirname(old)) == norm(os.path.dirname(new)):
            if self.fsm.setData(idx, os.path.basename(new), Qt.EditRole) and os.path.isdir(new) and \
                    (not os.path.exists(old) or norm(old) == norm(new)):
                return ""
        try:
            if not os.path.isdir(new) or norm(new) == norm(old):
                if norm(new) == norm(old):  # only letter case differs (Windows)
                    tmp = old + ".__renaming__"
                    os.rename(old, tmp)
                    os.rename(tmp, new)
                else:
                    os.rename(old, new)
        except Exception as e:
            return str(e)
        self._tree_stale = True
        return ""

    def tree_mkdir(self, path):
        """Creates a folder (parent must exist). Returns an error message, or ""."""
        if os.path.isdir(path):
            return ""
        self.fsm.forget(os.path.dirname(path))
        pidx = self.fsm.index(QDir.fromNativeSeparators(os.path.dirname(path)))
        if pidx.isValid():
            ix = self.fsm.mkdir(pidx, os.path.basename(path))
            if ix.isValid() and os.path.isdir(path):
                return ""
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            return str(e)
        self._tree_stale = True
        return ""

    def tree_rmdir(self, path):
        self.fsm.forget(os.path.dirname(path))
        idx = self.fsm.index(QDir.fromNativeSeparators(path))
        if idx.isValid() and self.fsm.rmdir(idx):
            return True
        try:
            os.rmdir(path)
            self._tree_stale = True
            return True
        except OSError:
            return False

    def after_folder_changes(self, pairs=(), focus=None):
        """Updates paths after renames without rebuilding the tree, so it stays scrolled where it was."""
        remap = self.make_remap(list(pairs)) if pairs else None
        if remap:
            old_cur = self.cur
            self.cur = remap(self.cur) if self.cur else self.cur
            self.history = [remap(h) for h in self.history]
            self.expanded = {os.path.normpath(remap(p)) for p in self.expanded}
            for i, entry in enumerate(self.undo_stack):
                if entry[0] == "move":
                    self.undo_stack[i] = (entry[0], [(remap(a), remap(b)) for a, b in entry[1]]) + tuple(entry[2:])
            moved_cur = old_cur != self.cur
        else:
            moved_cur = False
        if getattr(self, "_tree_stale", False):
            self._tree_stale = False
            self.refresh_tree_keep(focus=focus)
            return
        if moved_cur:
            self.navigate(self.cur, push=False, select_tree=False)
        if self.cur:
            self._select_in_tree(self.cur, reveal=False)
        if focus:
            QTimer.singleShot(150, lambda: self._ensure_visible(focus))

    def _ensure_visible(self, path):
        idx = self.fsm.index(QDir.fromNativeSeparators(path))
        if idx.isValid():
            self._expand_chain(idx)
            self.tree.scrollTo(idx, QAbstractItemView.EnsureVisible)

    def do_renames(self, pairs):
        done, errors = [], []
        for old, new in pairs:
            if old == new:
                continue
            self.release_files(folder=old)
            err = self.tree_rename_dir(old, new)
            if err:
                errors.append(f"{os.path.basename(old)}: {err}")
            else:
                done.append((old, new))
        if done:
            self.undo_stack.append(("rename", done))
            self.statusBar().showMessage(f"Renamed {len(done)} folder" + ("s" if len(done) != 1 else "") + "   (Ctrl+Z to undo)", 8000)
        if errors:
            QMessageBox.warning(self, APP_NAME, "Some folders couldn't be renamed:\n\n" + "\n".join(errors[:15]) +
                                "\n\nIf a folder is open in another program (Explorer, a player, Ableton), close it and try again.")
        self.after_folder_changes(done, focus=done[-1][1] if done else None)

    def _delete_tree_current(self):
        ix = self.tree.currentIndex()
        if ix.isValid():
            self.delete_folder(self.fsm.filePath(ix))

    def delete_folder(self, folder):
        if not folder or not os.path.isdir(folder):
            return
        folder = os.path.normpath(folder)
        if len(folder.rstrip("\\/")) <= 2 or os.path.dirname(folder) == folder:
            QMessageBox.information(self, APP_NAME, "Drives can't be deleted.")
            return
        n_files = n_dirs = n_audio = 0
        for root, dirs, files in os.walk(folder):
            n_dirs += len(dirs)
            n_files += len(files)
            n_audio += sum(1 for f in files if os.path.splitext(f)[1].lower() in tagio.AUDIO_EXTS)
            if n_files > 100000:
                break
        if n_files or n_dirs:
            parts = []
            if n_files:
                parts.append(f"{n_files} file" + ("s" if n_files != 1 else "") +
                             (f" ({n_audio} audio)" if n_audio and n_audio != n_files else ""))
            if n_dirs:
                parts.append(f"{n_dirs} subfolder" + ("s" if n_dirs != 1 else ""))
            detail = "It contains " + " and ".join(parts) + "."
        else:
            detail = "It's empty."
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Send the folder “{os.path.basename(folder)}” to the Recycle Bin?")
        box.setInformativeText(detail)
        b_del = box.addButton("Delete", QMessageBox.AcceptRole)
        b_del.setObjectName("danger")
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() != b_del:
            return
        self.release_files(folder=folder)
        self.gen += 1
        try:
            send2trash.send2trash(folder)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't delete the folder:\n{e}\n\n"
                                "If it's open in another program (Explorer, a player, Ableton), close it and try again.")
            return
        parent = os.path.dirname(folder)
        self.expanded = {p for p in self.expanded if not (norm(p) == norm(folder) or norm(p).startswith(norm(folder) + os.sep))}
        self.history = [h for h in self.history if not (norm(h) == norm(folder) or norm(h).startswith(norm(folder) + os.sep))]
        self.fsm.forget(parent)
        self._reload_tree_dir(parent)
        inside = self.cur and (norm(self.cur) == norm(folder) or norm(self.cur).startswith(norm(folder) + os.sep))
        if inside:
            self.navigate(parent, push=False)
        self.statusBar().showMessage(f"Sent “{os.path.basename(folder)}” to the Recycle Bin", 6000)
        QTimer.singleShot(150, lambda: self._ensure_visible(parent))

    def _reload_tree_dir(self, path):
        """Makes the tree re-read one folder's subfolders, without rebuilding (so it doesn't scroll)."""
        root = self.fsm.rootPath()
        self.fsm.setRootPath(path)
        self.fsm.setRootPath(root)

    def new_folder(self, parent):
        if not parent:
            return
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:", text="New folder")
        if not ok or not tagio.safe_name(name):
            return
        target = os.path.join(parent, tagio.safe_name(name))
        if os.path.exists(target):
            QMessageBox.warning(self, APP_NAME, "A folder with that name already exists.")
            return
        err = self.tree_mkdir(target)
        if err:
            QMessageBox.warning(self, APP_NAME, f"Couldn't create the folder:\n{err}")
            return
        self.after_folder_changes(focus=target)

    def rename_folder_manual(self, folder):
        name, ok = QInputDialog.getText(self, "Rename folder", "New name:", text=os.path.basename(folder))
        if ok and tagio.safe_name(name) and tagio.safe_name(name) != os.path.basename(folder):
            self.do_renames([(folder, os.path.join(os.path.dirname(folder), tagio.safe_name(name)))])

    # ---------- context menus
    def _table_menu(self, pos):
        ix = self.table.indexAt(pos)
        if ix.isValid() and not self.table.selectionModel().isRowSelected(ix.row(), QModelIndex()):
            self.table.selectRow(ix.row())
        paths = self.targets()
        m = QMenu(self)
        if not paths:
            m.addAction("Check all shown", lambda: self._set_all(True))
            m.exec(self.table.viewport().mapToGlobal(pos))
            return
        what = (f"{len(paths)} checked track" + ("s" if len(paths) != 1 else "")) if self.model.checked else \
               (f"{len(paths)} track" + ("s" if len(paths) != 1 else ""))
        head = m.addAction(what)
        head.setEnabled(False)
        if ix.isValid():
            p = self.proxy.data(ix, Qt.UserRole + 1)
            m.addAction(make_icon("play", None, 14), "Play", lambda: self.play_path(p))
        m.addAction(make_icon("tag", None, 14), "Edit tags…\tCtrl+T", self.edit_tags)
        m.addAction(make_icon("note", None, 14), "Convert to MP3 (320 kbps)…\tCtrl+E", self.convert_to_mp3)
        m.addSeparator()
        m.addAction(make_icon("folder_plus", None, 14), "Move to new folder…\tCtrl+Shift+N", self.move_to_new_folder)
        m.addAction("Move to…\tCtrl+M", lambda: self.move_to_dialog(False))
        m.addAction("Copy to…", lambda: self.move_to_dialog(True))
        if ix.isValid():
            p = self.proxy.data(ix, Qt.UserRole + 1)
            m.addAction("Show in Explorer", lambda: show_in_explorer(p))
        m.addSeparator()
        m.addAction("Check highlighted rows\tCtrl+Space", self.check_highlighted)
        if self.model.checked:
            m.addAction("Uncheck all", lambda: self.model.set_checked(list(self.model.checked), False))
        m.addSeparator()
        m.addAction(make_icon("trash", C["error_fg"], 14), "Delete\tDel", self.delete_tracks)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _tree_menu(self, pos):
        ix = self.tree.indexAt(pos)
        if not ix.isValid():
            return
        folder = self.fsm.filePath(ix)
        is_drive = os.path.dirname(folder.rstrip("\\/")) in ("", folder.rstrip("\\/")) or len(folder.rstrip("\\/")) <= 2
        m = QMenu(self)
        head = m.addAction(os.path.basename(folder.rstrip("\\/")) or folder)
        head.setEnabled(False)
        a = m.addAction("Rename from tags…", lambda: self.rename_from_tags([folder]))
        a.setEnabled(not is_drive)
        m.addAction("Rename subfolders from tags…", lambda: self.rename_subfolders(folder))
        m.addAction("Edit tags of all tracks…", lambda: self._edit_folder_tags(folder))
        m.addSeparator()
        m.addAction("New folder…", lambda: self.new_folder(folder))
        a = m.addAction("Rename…", lambda: self.rename_folder_manual(folder))
        a.setEnabled(not is_drive)
        m.addAction("Show in Explorer", lambda: show_in_explorer(folder))
        m.addSeparator()
        a = m.addAction(make_icon("trash", C["error_fg"], 14), "Delete folder…\tDel", lambda: self.delete_folder(folder))
        a.setEnabled(not is_drive)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _edit_folder_tags(self, folder):
        files = [p for p, _ in self._listing(folder)]
        if not files:
            QMessageBox.information(self, APP_NAME, "There are no audio files in that folder.")
            return
        dlg = TagEditor(files, self, self.cache)
        if dlg.exec():
            for p in files:
                self.cache.forget(p)
            if norm(folder) == norm(self.cur or ""):
                self.load_folder(keep_selection=True)
            if dlg.rename_to:
                self.do_renames([(folder, os.path.join(os.path.dirname(folder), dlg.rename_to))])

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter", self.splitter.saveState())
        self.settings.setValue("header", self.table.horizontalHeader().saveState())
        self.settings.setValue("volume", self.audio.volume())
        self.player.stop()
        super().closeEvent(e)


def square_corners(widget):
    """Windows 11 rounds the corners of menus and drop-down lists; this turns that off for one window."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        pref = ctypes.c_int(1)  # DWMWCP_DONOTROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(widget.winId())), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


class CapsButtons(QObject):
    """Shows every button's text in capitals (style sheets can't do text-transform),
    and keeps pop-up menus and drop-down lists square on Windows 11."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() and \
                (isinstance(obj, QMenu) or obj.inherits("QComboBoxPrivateContainer")):
            square_corners(obj)
        if event.type() in (QEvent.Polish, QEvent.FontChange) and isinstance(obj, QPushButton):
            f = obj.font()
            if f.capitalization() != QFont.AllUppercase:
                f.setCapitalization(QFont.AllUppercase)
                f.setLetterSpacing(QFont.PercentageSpacing, 104)
                obj.setFont(f)
        return False


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Maligna.TrackOrganizer")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setOrganizationName("TrackOrganizer")
    app.setApplicationName("Track Organizer")  # keeps saved settings from earlier versions
    app.setStyle("Fusion")
    QFontDatabase.addApplicationFont(resource("OpenSans-Semibold.ttf"))
    set_theme(QSettings().value("theme", "dark"))
    app.setPalette(make_palette())
    f = app.font()
    if sys.platform == "win32":
        f.setFamily("Segoe UI")
    f.setPointSizeF(9.5)
    app.setFont(f)
    app._caps = CapsButtons()
    app.installEventFilter(app._caps)  # all buttons in capitals
    app.setStyleSheet(build_stylesheet())
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
        QTimer.singleShot(50, lambda: w.navigate(sys.argv[1]))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
