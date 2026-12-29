"""Layar HP dan tablet. Tablet lebar memakai tata letak desktop; layar sempit disusun menurun."""
from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtWidgets import (QApplication, QBoxLayout, QDialog, QFrame, QPushButton, QScrollArea,
                               QScroller, QVBoxLayout, QWidget)

NARROW = 1100  # lebar logis di bawah ini = HP atau tablet tegak


def install(win):
    app = QApplication.instance()
    side = win.centralWidget().findChild(QFrame, "side")
    menu = QPushButton("☰ Menu")
    body = win.left_panel.parentWidget().layout()
    body = next(body.itemAt(i).layout() for i in range(body.count())
                if body.itemAt(i).layout() and body.itemAt(i).layout().indexOf(win.left_panel) >= 0)
    desk_rect, desk_apply = win.board_rect, win.apply_board_geometry

    def narrow():
        return app.primaryScreen().availableGeometry().width() < NARROW

    def board_rect():
        if not narrow():
            return desk_rect()
        area = app.primaryScreen().availableGeometry()
        s = max(240, min(area.width() - 48, int(area.height() * 0.6)))
        return QRect(8, win.BOARD_HEADER, s, s)

    def apply_geometry():
        if not narrow():
            body.setDirection(QBoxLayout.LeftToRight)
            return desk_apply()
        s = board_rect().width()
        body.setDirection(QBoxLayout.TopToBottom)
        win.board_area.lock(s)
        width = win.board_area.width()
        for w in (win.left_panel, win.persona, win.panel):
            w.setMinimumWidth(0)
            w.setMaximumWidth(width)
        win.right_tabs.setMinimumSize(0, 420)
        for btn in win.nav:
            btn.setMinimumWidth(0)
            btn.setMaximumWidth((width - 40) // 4)
        for slot in list(win.board_slots):
            try:
                slot.place()
            except RuntimeError:
                win.board_slots.discard(slot)

    win.board_rect, win.apply_board_geometry = board_rect, apply_geometry

    # semua halaman bisa digulir, jadi tidak ada tombol yang terpotong
    root = QWidget()
    lay = QVBoxLayout(root)
    lay.setContentsMargins(0, 0, 0, 0)
    old = win.takeCentralWidget()
    scroll = QScrollArea(widgetResizable=True)
    scroll.setWidget(old)
    QScroller.grabGesture(scroll.viewport(), QScroller.TouchGesture)
    lay.addWidget(menu)
    lay.addWidget(scroll, 1)
    win.setCentralWidget(root)

    def relayout(*_):
        small = narrow()
        menu.setVisible(small)
        side.setVisible(not small)
        win.pages.setMinimumSize(0, 0) if small else win.pages.setMinimumSize(1040, 680)
        win.setMinimumSize(0, 0)
        apply_geometry()
        win.showMaximized()

    def toggle():
        show = not side.isVisible()
        side.setVisible(show)
        win.pages.setVisible(not show)

    menu.clicked.connect(toggle)
    for btn in win.side_nav.values():
        btn.clicked.connect(lambda: narrow() and (side.hide(), win.pages.show()))

    class Dialogs(QObject):
        def eventFilter(self, obj, e):
            if e.type() == QEvent.Show and isinstance(obj, QDialog) and narrow():
                obj.setMinimumSize(0, 0)
                obj.setWindowState(obj.windowState() | Qt.WindowMaximized)
            return False

    win._dialogs = Dialogs()
    app.installEventFilter(win._dialogs)
    app.primaryScreen().availableGeometryChanged.connect(relayout)  # putar layar
    win.place_window = relayout
