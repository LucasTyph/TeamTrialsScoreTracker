"""Small reusable widgets."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import theme


def label(text="", name=None, wrap=False) -> QLabel:
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def panel(margins=(18, 16, 18, 16), spacing=10, name="panel") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName(name)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


def distance_badge(distance) -> QLabel:
    text = distance or "No team"
    color = theme.distance_color(distance)
    badge = label(text, "badge")
    badge.setStyleSheet(f"background: {color};")
    badge.setAlignment(Qt.AlignCenter)
    badge.setFixedHeight(22)
    return badge


class StatTile(QFrame):
    """Big number with a caption."""

    def __init__(self, caption):
        super().__init__()
        self.setObjectName("tile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.value = label("—", "statValue")
        self.detail = label("", "faint", wrap=True)
        lay.addWidget(label(caption, "statLabel"))
        lay.addWidget(self.value)
        lay.addWidget(self.detail)
        lay.addStretch(1)  # keeps the numbers level when a neighbour's detail wraps

    def set(self, value, detail=""):
        self.value.setText(value)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))


class Disclosure(QWidget):
    """A titled section that stays closed until you click its title."""

    opened = Signal()

    def __init__(self, title):
        super().__init__()
        self.title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.button = QPushButton()
        self.button.setObjectName("disclosure")
        self.button.setCheckable(True)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.toggled.connect(self._toggled)
        lay.addWidget(self.button)
        self.content = QWidget()
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(4, 6, 4, 20)
        self.body.setSpacing(12)
        lay.addWidget(self.content)
        self._toggled(False)

    def _toggled(self, on):
        self.button.setText(f"{'▾' if on else '▸'}  {self.title}")
        self.content.setVisible(on)
        if on:
            self.opened.emit()


class Pills(QWidget):
    """A row of buttons where one is chosen."""

    chosen = Signal(str)  # the choice's key, when the user picks it

    def __init__(self, name="pill", spacing=6):
        super().__init__()
        self.name = name
        self.group = QButtonGroup(self)
        self.buttons = {}  # key -> button
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(spacing)

    def set_choices(self, choices, current):
        """``choices``: (key, text, tooltip) in order."""
        if [c[0] for c in choices] != list(self.buttons):
            clear_layout(self.lay)
            self.buttons = {}
            for key, text, tip in choices:
                b = QPushButton(text)
                b.setObjectName(self.name)
                b.setCheckable(True)
                b.setToolTip(tip)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, k=key: self.chosen.emit(k))
                self.group.addButton(b)
                self.buttons[key] = b
                self.lay.addWidget(b)
        self.set_current(current)

    def set_current(self, key):
        if key in self.buttons:
            self.buttons[key].setChecked(True)


def pil_to_pixmap(img: Image.Image) -> QPixmap:
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


def qimage_to_pil(qimg: QImage) -> Image.Image:
    qimg = qimg.convertToFormat(QImage.Format_RGB888)
    width, height, bpl = qimg.width(), qimg.height(), qimg.bytesPerLine()
    buf = bytes(qimg.constBits())[: bpl * height]
    img = Image.frombuffer("RGB", (width, height), buf, "raw", "RGB", bpl, 1)
    return img.copy()


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()  # deleting waits for the event loop
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def row(*widgets, spacing=8, stretch_last=False) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for x in widgets:
        if x is None:
            lay.addStretch(1)
        else:
            lay.addWidget(x)
    if stretch_last:
        lay.addStretch(1)
    return w


class Toast(QFrame):
    """A message banner at the bottom right of a window."""

    KINDS = {"info": "#3E8E68", "success": "#3E9E3A", "warning": "#C98A00", "error": theme.POST}

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 10, 0)
        lay.setSpacing(12)
        self.dot = QFrame()
        self.dot.setFixedSize(12, 12)
        lay.addWidget(self.dot)
        text = QVBoxLayout()
        text.setContentsMargins(0, 10, 0, 10)
        text.setSpacing(2)
        self.title = label("", "toastTitle")
        self.message = label("", None, wrap=True)
        text.addWidget(self.title)
        text.addWidget(self.message)
        lay.addLayout(text, 1)
        close = QPushButton("✕")
        close.setObjectName("iconButton")
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.hide)
        lay.addWidget(close, 0, Qt.AlignTop)
        self.setFixedWidth(360)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, title, message="", kind="info", msecs=5000):
        color = self.KINDS.get(kind, self.KINDS["info"])
        self.dot.setStyleSheet(f"background: {color}; border-radius: 6px;")
        self.title.setText(title)
        self.message.setText(message)
        self.message.setVisible(bool(message))
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.timer.start(msecs)

    def reposition(self):
        parent = self.parentWidget()
        if parent is not None:
            self.adjustSize()
            self.move(parent.width() - self.width() - 20, parent.height() - self.height() - 20)
