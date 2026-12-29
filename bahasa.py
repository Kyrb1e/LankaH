"""Mode bahasa ID / EN. Kode aplikasi tetap berbahasa Inggris; teks diterjemahkan saat ditampilkan.
Berkas ini hanya mesinnya; kamus teksnya ada di bahasa_teks.py."""
import re
from functools import lru_cache

from PySide6.QtCore import QEvent, QLocale, QObject
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QListWidget, QMenu, QMenuBar,
                               QPlainTextEdit, QProgressBar, QSpinBox, QStyle, QStyledItemDelegate,
                               QStyleOptionComboBox, QStylePainter, QTabBar, QTableWidget, QTextEdit, QTreeWidget, QWidget)

from bahasa_teks import EN, ID

LANG = "id"

_EDGE = r"(?:\s|&nbsp;|&#\d+;|[▶◀▾↺↪+?✓✗●·…|])*"
_SPLIT = re.compile(rf"^({_EDGE})(.*?)({_EDGE})$", re.S)
_PATTERNS = {name: [(re.compile("(.*?)".join(map(re.escape, k.split("{}"))) + r"\Z", re.S), v)
                    for k, v in sorted(table.items(), key=lambda kv: -len(kv[0].replace("{}", ""))) if "{}" in k]
             for name, table in (("id", ID), ("en", EN))}


@lru_cache(maxsize=4096)
def _tr(text, lang):
    table = ID if lang == "id" else EN

    def find(s):
        if s in table:
            return table[s]
        for rx, out in _PATTERNS[lang]:
            m = rx.match(s)
            if m and not any("\n" in g or "<br" in g for g in m.groups()):  # pola tidak boleh lintas baris
                return out.format(*(_tr(g, lang) for g in m.groups()))
        return None

    hit = find(text)
    if hit is not None:
        return hit
    parts = re.split(r"(<[^<>]+>)", text)
    if len(parts) > 1:  # teks berformat: terjemahkan isi di antara tag
        return "".join(p if i % 2 else _tr(p, lang) for i, p in enumerate(parts))
    if "\n" in text:  # judul + keterangan: terjemahkan per baris
        return "\n".join(_tr(p, lang) for p in text.split("\n"))
    head, core, tail = _SPLIT.match(text).groups()
    hit = find(core) if core else None
    return text if hit is None else head + hit + tail


def tr(text):
    return _tr(text, LANG) if text else text


def _apply(obj, slot, text, setter):
    """Simpan teks asli supaya bisa bolak-balik ID <-> EN tanpa memulai ulang."""
    saved = obj.property("tr_" + slot)
    source = saved[0] if saved and saved[1] == text else text
    shown = tr(source)
    if shown != text:
        obj.setProperty("tr_" + slot, [source, shown])
        setter(shown)


def tanggal(d, fmt):
    """strftime dengan nama hari/bulan mengikuti bahasa aplikasi."""
    return " ".join(tr(x) for x in d.strftime(fmt).split(" "))


class _Items(QStyledItemDelegate):
    """Menerjemahkan isi dropdown, daftar, pohon, dan tabel saat digambar; data aslinya tetap."""

    def displayText(self, value, locale):
        # U+2028 = ganti baris di item daftar/pohon
        return tr(str(value).replace("\u2028", "\n")).replace("\n", "\u2028")


def _paint_combo(box):
    painter, opt = QStylePainter(box), QStyleOptionComboBox()
    box.initStyleOption(opt)
    opt.currentText = tr(opt.currentText)
    painter.drawComplexControl(QStyle.CC_ComboBox, opt)
    painter.drawControl(QStyle.CE_ComboBoxLabel, opt)


def translate(w):
    if w.isWindow():
        _apply(w, "title", w.windowTitle(), w.setWindowTitle)
    if w.toolTip():
        _apply(w, "tip", w.toolTip(), w.setToolTip)
    if isinstance(w, (QLabel, QAbstractButton)):
        _apply(w, "text", w.text(), w.setText)
    elif isinstance(w, (QLineEdit, QPlainTextEdit)):
        _apply(w, "hint", w.placeholderText(), w.setPlaceholderText)
    elif isinstance(w, QProgressBar):
        _apply(w, "format", w.format(), w.setFormat)
    elif isinstance(w, QSpinBox):
        _apply(w, "suffix", w.suffix(), w.setSuffix)
    elif isinstance(w, QComboBox) and not w.property("tr_items"):
        w.setProperty("tr_items", True)
        w.setItemDelegate(_Items(w))
    elif isinstance(w, (QListWidget, QTreeWidget, QTableWidget)):
        if not w.property("tr_items"):
            w.setProperty("tr_items", True)
            w.setItemDelegate(_Items(w))
        if isinstance(w, QTableWidget):  # judul kolom tidak lewat delegate
            for i in range(w.columnCount()):
                head = w.horizontalHeaderItem(i)
                if head:
                    _apply(w, f"head{i}", head.text(), head.setText)
    elif isinstance(w, QGroupBox):
        _apply(w, "title2", w.title(), w.setTitle)
    elif isinstance(w, (QMenu, QMenuBar)):
        for a in w.actions():
            _apply(a, "text", a.text(), a.setText)
    elif isinstance(w, QTabBar):
        for i in range(w.count()):
            _apply(w, f"tab{i}", w.tabText(i), lambda s, i=i: w.setTabText(i, s))


class _Filter(QObject):
    def eventFilter(self, obj, e):
        if e.type() in (QEvent.Show, QEvent.Paint, QEvent.ToolTip) and isinstance(obj, QWidget):
            translate(obj)
            if e.type() == QEvent.Paint and isinstance(obj, QComboBox) and not obj.isEditable():
                _paint_combo(obj)
                return True
        return False


def install(app, lang):
    original = QTextEdit.setHtml  # panduan, laporan, catatan: terjemahkan saat diisi
    QTextEdit.setHtml = lambda self, text: original(self, tr(text))
    set_language(app, lang)
    app._translator = _Filter(app)
    app.installEventFilter(app._translator)


def set_language(app, lang):
    global LANG
    LANG = "en" if str(lang).lower() == "en" else "id"
    QLocale.setDefault(QLocale(QLocale.Indonesian if LANG == "id" else QLocale.English))  # kalender
    for w in app.allWidgets():
        w.setLocale(QLocale())
        translate(w)
        w.update()
