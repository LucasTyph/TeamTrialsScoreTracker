"""The mini view: the current match in a small window that stays on top of the game."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..config import ASSETS_DIR, DISTANCES
from . import theme
from .widgets import clear_layout, label

WIDTH = 236
PROBLEMS = {"warning": theme.WARNING, "error": theme.DANGER}


class TeamStrip(QWidget):
    """A small bar per racer, grouped by team and lit in its colour once they're found."""

    GAP, TEAM_GAP = 2, 5

    def __init__(self):
        super().__init__()
        self.bars = []  # (team, found) in order
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set(self, bars):
        self.bars = bars
        self.update()

    def paintEvent(self, event):
        if not self.bars:
            return
        gaps = [self.GAP if a[0] == b[0] else self.TEAM_GAP for a, b in zip(self.bars, self.bars[1:])]
        width = max((self.width() - sum(gaps)) / len(self.bars), 1)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        x = 0
        for (team, found), gap in zip(self.bars, [*gaps, 0]):
            p.setBrush(QColor(theme.distance_color(team) if found else theme.SURFACE_3))
            p.drawRoundedRect(QRectF(x, (self.height() - 16) / 2, width, 16), 1.5, 1.5)
            x += width + gap
        p.end()


class BackButton(QPushButton):
    """Two arrows pointing out of the corners: make the window big again."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.TEXT), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.translate(QRectF(self.rect()).center())
        for _ in range(2):
            p.drawLine(QPointF(1.5, -1.5), QPointF(6, -6))
            p.drawPolyline(QPolygonF([QPointF(1.5, -6), QPointF(6, -6), QPointF(6, -1.5)]))
            p.rotate(180)
        p.end()


class RacerRow(QFrame):
    """A name and its score, filled in the team's colour once it's in."""

    def __init__(self, name, team):
        super().__init__()
        self.name, self.team = name, team
        self.setObjectName("miniRacer")
        self.setFixedHeight(18)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(6)
        who = label(name)
        who.setMinimumWidth(20)
        self.score = label()
        lay.addWidget(who, 1)
        lay.addWidget(self.score)

    def set(self, score, inferred):
        found = score is not None
        back, ink = (theme.distance_color(self.team), theme.INK) if found else (theme.SURFACE, theme.MUTED)
        self.setStyleSheet(f"QFrame#miniRacer {{ background: {back}; border-radius: 4px; }}"
                           f"QFrame#miniRacer QLabel {{ color: {ink}; font-size: 9pt; }}")
        self.score.setText(f"{score:,}" if found else "")
        self.setToolTip(f"{self.name}, {self.team or 'no team'}" + (", matched by elimination" if inferred else ""))


class MiniWindow(QWidget):
    back_requested = Signal()  # return to the full window
    closing = Signal()  # emitted (synchronously) before the window closes

    def __init__(self, state_path):
        """``state_path``: where to remember the window's place and whether the names are shown."""
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowMinimizeButtonHint)
        self.setAttribute(Qt.WA_TranslucentBackground)  # for the round corners
        self.setWindowIcon(QIcon(str(ASSETS_DIR / "icon.png")))
        self._state = QSettings(str(state_path), QSettings.IniFormat)
        self.problem = None  # (title, message, kind) of a warning or error, until the next screenshot
        self._note = ""  # what just happened, for a few seconds
        self._standing = ("", theme.MUTED, "")  # what the status line says otherwise: text, colour, tooltip
        self._busy, self._reviews = False, 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSizeConstraint(QLayout.SetFixedSize)  # always as small as what it shows
        frame = QFrame()
        frame.setObjectName("mini")
        frame.setFixedWidth(WIDTH)
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 5, 12, 9)
        lay.setSpacing(0)

        head = QHBoxLayout()
        head.setSpacing(2)
        self.count = label("", "miniCount")
        self.count.setTextFormat(Qt.RichText)
        head.addWidget(self.count)
        head.addSpacing(8)
        self.strip = TeamStrip()
        head.addWidget(self.strip, 1)
        head.addSpacing(6)
        self.list_btn = QPushButton()
        self.list_btn.setObjectName("miniButton")
        self.list_btn.setCheckable(True)
        self.list_btn.setCursor(Qt.PointingHandCursor)
        head.addWidget(self.list_btn)
        self.back_btn = BackButton()
        self.back_btn.setObjectName("miniButton")
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.setToolTip("Back to the full window")
        self.back_btn.setAccessibleName("Back to the full window")
        self.back_btn.clicked.connect(self.back_requested)
        head.addWidget(self.back_btn)
        lay.addLayout(head)

        # One line that says what's going on. Rows to review are fixed in the full window.
        self.status = label("", "miniStatus")
        self.review_btn = QPushButton()
        self.review_btn.setObjectName("miniReview")
        self.review_btn.setCursor(Qt.PointingHandCursor)
        self.review_btn.setToolTip("Open the full window to say who they are")
        self.review_btn.clicked.connect(self.back_requested)
        lay.addWidget(self.status)
        lay.addWidget(self.review_btn)
        for b in (self.list_btn, self.back_btn, self.review_btn):
            b.setFocusPolicy(Qt.TabFocus)  # a click shouldn't leave a ring behind

        self.list = QWidget()
        self.rows_lay = QVBoxLayout(self.list)
        self.rows_lay.setContentsMargins(0, 6, 0, 0)
        self.rows_lay.setSpacing(1)
        lay.addWidget(self.list)
        self.rows = []

        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.timeout.connect(self._clear_note)
        self.list_btn.toggled.connect(self._show_list)
        self.list_btn.setChecked(self._state.value("mini/names", True, type=bool))
        self._show_list(self.list_btn.isChecked())

    # --- window ---------------------------------------------------------------

    def open_over(self, window):
        """Show where it was last, or in the corner of ``window`` the first time."""
        pos = self._state.value("mini/pos")
        if not isinstance(pos, QPoint):
            pos = window.frameGeometry().topRight() - QPoint(WIDTH, 0)
        self.move(pos)
        self._keep_on_screen()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.setFocus()  # not on a button

    def _keep_on_screen(self):
        self.adjustSize()
        screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(max(area.left(), min(self.x(), area.right() + 1 - self.width())),
                  max(area.top(), min(self.y(), area.bottom() + 1 - self.height())))

    def _show_list(self, on):
        self.list.setVisible(on)
        self.list_btn.setIcon(QIcon(str(ASSETS_DIR / ("chevron-up.png" if on else "chevron.png"))))
        text = "Hide names and scores" if on else "Show names and scores"
        self.list_btn.setToolTip(text)
        self.list_btn.setAccessibleName(text)
        if self.isVisible():
            self._keep_on_screen()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:  # there's no title bar: drag it by any part
            self.windowHandle().startSystemMove()

    def hideEvent(self, event):
        super().hideEvent(event)
        if not event.spontaneous():  # not when minimized
            self._state.setValue("mini/pos", self.pos())
            self._state.setValue("mini/names", self.list_btn.isChecked())
            self._state.sync()

    def closeEvent(self, event):
        self.closing.emit()
        super().closeEvent(event)

    # --- contents ---------------------------------------------------------------

    def refresh(self, settings, acc, busy=False, last_saved=None, hotkey_ok=True):
        """Redraw from the session's pending MatchAccumulator."""
        racers = [(n, d) for d in (*DISTANCES, "") for n in settings.roster if settings.teams.get(n, "") == d]
        scores, inferred = acc.final_scores(), {n for n, _, _ in acc.inferred()}
        started = bool(scores or acc.unnamed)
        # Until the next match starts, show the last one (unless it was another lineup's)
        saved = (last_saved is not None and not (started or busy)
                 and set(last_saved.scores) <= set(settings.roster))
        if saved:
            scores, inferred = last_saved.scores, {n for n, _ in last_saved.inferred}

        color = theme.SUCCESS if saved else theme.ACCENT
        self.count.setText(f"<span style='color: {color}'>{len(scores)}</span>/{len(racers)}")
        missing = [n for n, _ in racers if n not in scores]
        still = "Still to find: " + ", ".join(missing) if scores and missing and not saved else ""
        self.count.setToolTip(still)
        self.strip.setToolTip(still)
        self.strip.set([(d, n in scores) for n, d in racers])

        if racers != [(r.name, r.team) for r in self.rows]:
            clear_layout(self.rows_lay)
            self.rows = [RacerRow(n, d) for n, d in racers]
            for i, r in enumerate(self.rows):
                if i and r.team != self.rows[i - 1].team:
                    self.rows_lay.addSpacing(3)
                self.rows_lay.addWidget(r)
        for r in self.rows:
            r.set(scores.get(r.name), r.name in inferred)

        hotkey = settings.capture_hotkey.upper()
        if saved:
            kind = "Saved" if last_saved.complete else "Saved as partial"
            self._standing = (f"{kind} · {sum(scores.values()):,}", theme.SUCCESS, "")
        elif not hotkey_ok:
            self._standing = ("The capture hotkey is taken", theme.WARNING,
                              f"Another program uses {hotkey}. Capture from the full window, "
                              "or pick another hotkey on the Roster page.")
        elif started:
            self._standing = (f"Drag the list, then {hotkey}", theme.MUTED, "")
        else:
            self._standing = (f"{hotkey} on Score Info", theme.MUTED, "")
        self._busy, self._reviews = busy, len(acc.needs_review)
        self._update_status()

    def show_message(self, title, message="", kind="info"):
        """Same as the full window's Toast, on the status line."""
        if kind in PROBLEMS:
            self.problem = (title, message, kind)
        elif kind == "info":  # the count and "Saved" already show a success
            self._note = message.split("\n")[0] or title
            self.note_timer.start(5000)
        self._update_status()

    def clear_messages(self):
        """A new screenshot is in: what went wrong before is over."""
        self.problem = None
        self._clear_note()

    def _clear_note(self):
        self._note = ""
        self.note_timer.stop()
        self._update_status()

    def _update_status(self):
        text, color, tip = self._standing
        review = False
        if self._busy:
            text, color, tip = "Reading…", theme.ACCENT, ""
        elif self.problem:
            text, tip, kind = self.problem
            color = PROBLEMS[kind]
        elif self._reviews:
            review = True
        elif self._note:
            text, color, tip = self._note, theme.TEXT, ""
        self.review_btn.setText(f"{self._reviews} row{'s' if self._reviews != 1 else ''} to review")
        self.review_btn.setVisible(review)
        self.status.setVisible(not review)
        self.status.setStyleSheet(f"color: {color};")
        self.status.ensurePolished()
        shown = self.status.fontMetrics().elidedText(text, Qt.ElideRight, WIDTH - 26)
        self.status.setText(shown)
        self.status.setToolTip(tip or (text if shown != text else ""))
