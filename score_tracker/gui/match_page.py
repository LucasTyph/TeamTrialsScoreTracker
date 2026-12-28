"""Current match: the starting gate filling up, rows that need review, manual fixes."""

from __future__ import annotations

from difflib import SequenceMatcher

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIntValidator, QPainter
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..config import DISTANCES
from . import theme
from .widgets import clear_layout, distance_badge, label, panel, pil_to_pixmap, row


def _score_input(value=None) -> QLineEdit:
    edit = QLineEdit("" if value is None else str(value))
    edit.setPlaceholderText("Score")
    edit.setValidator(QIntValidator(0, 9_999_999))
    edit.setMinimumWidth(56)
    return edit


class Progress(QWidget):
    """One bar per character, filled from the bottom up as they're found."""

    GAP = 6

    def __init__(self):
        super().__init__()
        self.found, self.total, self.color = 0, 0, theme.ACCENT
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set(self, found, total, color):
        self.found, self.total, self.color = found, total, color
        self.update()

    def paintEvent(self, event):
        if not self.total:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        h = min((self.height() - self.GAP * (self.total - 1)) / self.total, 20)
        length = self.total * (h + self.GAP) - self.GAP
        for i in range(self.total):
            p.setBrush(QColor(self.color if i < self.found else theme.SURFACE_2))
            p.drawRoundedRect(QRectF(0, length - h - i * (h + self.GAP), self.width(), h), 4, 4)
        p.end()


class FoundPost(QFrame):
    """The post on the window's right edge: how many characters are in, readable at a glance."""

    def __init__(self):
        super().__init__()
        self.setObjectName("post")
        self.setFixedWidth(104)
        self.setStyleSheet(f"QFrame#post {{ background: {theme.SURFACE}; border: none;"
                           f"border-left: 4px solid {theme.TEXT}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 4, 20, 20)
        lay.setSpacing(0)
        self.number = label("0", "hero")
        self.of_total = label("", "heroSide")
        self.state = label("", "muted")
        for w in (self.number, self.of_total, self.state):
            w.setAlignment(Qt.AlignCenter)
            lay.addWidget(w)
        lay.addSpacing(14)
        self.progress = Progress()
        lay.addWidget(self.progress, 1)
        lay.addSpacing(14)
        self.mini_btn = QPushButton("Mini view")
        self.mini_btn.setObjectName("postButton")
        self.mini_btn.setCursor(Qt.PointingHandCursor)
        self.mini_btn.setToolTip("Swap this window for a small one that stays on top of the game")
        lay.addWidget(self.mini_btn)

    def set(self, found, total, state="found", missing=()):
        """``state``: "found", "reading…" or "saved" (how the last match ended)."""
        color = theme.SUCCESS if state == "saved" else theme.ACCENT
        self.number.setText(str(found))
        self.number.setStyleSheet(f"color: {color};")
        self.of_total.setText(f"of {total}")
        self.state.setText(state)
        self.progress.set(found, total, color)
        self.setAccessibleName(f"{found} of {total} {state}")
        self.setToolTip("Still to find: " + ", ".join(missing) if found and missing else "")


class MatchPage(QWidget):
    capture_requested = Signal()
    save_requested = Signal()
    discard_requested = Signal()
    # (name, score, row or None)
    resolve_requested = Signal(str, int, object)
    ignore_row_requested = Signal(object)
    clipboard_toggled = Signal(bool)
    lineup_selected = Signal(str)  # lineup id
    flag_requested = Signal()  # keep the last screenshot as a misread example
    cancel_requested = Signal()  # stop reading the screenshots in progress
    mini_requested = Signal()  # swap the window for the small one

    NARROW = 1040  # below this width there's no room for the hint beside the buttons

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll, 1)
        self.post = FoundPost()
        self.post.mini_btn.clicked.connect(self.mini_requested)
        outer.addWidget(self.post)
        body = QWidget()
        scroll.setWidget(body)
        self.layout_ = QVBoxLayout(body)
        self.layout_.setContentsMargins(0, 8, 0, 20)
        self.layout_.setSpacing(18)

        top = QWidget()
        top_lay = QVBoxLayout(top)
        top_lay.setContentsMargins(28, 0, 28, 0)
        self.setup = label("Set up your teams on the Roster page first", "heroSide")
        top_lay.addWidget(self.setup)
        # What to do next beside the buttons, or above them in a small window
        self.header = QBoxLayout(QBoxLayout.LeftToRight)
        self.header.setSpacing(12)
        self.hint = label("", None, wrap=True)
        self.hint.setTextFormat(Qt.RichText)
        self.header.addWidget(self.hint, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.flag_btn = QPushButton("⚑ Flag last capture")
        self.flag_btn.setObjectName("iconButton")
        self.flag_btn.setToolTip("The last screenshot missed or misread someone? Keep it, with what was read, "
                                 "in the data folder's 'flagged' folder for improving the OCR later.")
        self.flag_btn.clicked.connect(self.flag_requested)
        self.discard_btn = QPushButton("Discard")
        self.discard_btn.setObjectName("danger")
        self.save_btn = QPushButton("Save as partial")
        self.capture_btn = QPushButton("Capture game")
        self.capture_btn.setObjectName("primary")
        self.cancel_btn = QPushButton("Cancel reading")
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.setToolTip("Stop reading the screenshots in progress. "
                                   "Characters already found are kept (Discard clears them).")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_requested)
        for b in (self.flag_btn, self.discard_btn, self.save_btn, self.cancel_btn, self.capture_btn):
            buttons.addWidget(b, 0, Qt.AlignVCenter)
        self.capture_btn.clicked.connect(self.capture_requested)
        self.save_btn.clicked.connect(self.save_requested)
        self.discard_btn.clicked.connect(self.discard_requested)
        self.header.addLayout(buttons)
        top_lay.addLayout(self.header)
        self.layout_.addWidget(top)

        # The starting gate: a bay per team, a stall per racer
        self.gate = QFrame()
        self.gate.setObjectName("gate")
        self.gate.setStyleSheet(f"QFrame#gate {{ background: {theme.TEXT}; }}")
        self.bays = QHBoxLayout(self.gate)
        self.bays.setContentsMargins(0, 6, 0, 6)
        self.bays.setSpacing(4)
        self.layout_.addWidget(self.gate)

        below = QWidget()
        below_lay = QVBoxLayout(below)
        below_lay.setContentsMargins(28, 0, 28, 0)
        below_lay.setSpacing(14)
        self.review_card, review_lay = panel(name="review")
        review_head = QHBoxLayout()
        review_head.setSpacing(14)
        review_head.addWidget(label("Rows to review", "h2"))
        review_head.addWidget(label("Check the picture, then pick who it is."), 1)
        review_lay.addLayout(review_head)
        self.review_list = QVBoxLayout()
        self.review_list.setSpacing(10)
        review_lay.addLayout(self.review_list)
        below_lay.addWidget(self.review_card)

        self.last_title = label("", None, wrap=True)
        self.last_title.setTextFormat(Qt.RichText)
        below_lay.addWidget(self.last_title)

        self.clipboard_box = QCheckBox("Watch the clipboard for Win+Shift+S snips")
        self.clipboard_box.setChecked(False)
        self.clipboard_box.setToolTip("Any image you copy is read as a Score Info screenshot while this is on")
        self.clipboard_box.toggled.connect(self.clipboard_toggled)
        below_lay.addWidget(self.clipboard_box, 0, Qt.AlignLeft)
        self.layout_.addWidget(below)
        self.layout_.addStretch(1)

        # Shown in the window's top bar while this page is open
        self.lineup_box = QComboBox()
        self.lineup_box.setMinimumWidth(180)
        self.lineup_box.setAccessibleName("Active lineup")
        self.lineup_box.setToolTip("Matches you capture are saved to this lineup")
        self.lineup_box.activated.connect(
            lambda i: self.lineup_selected.emit(self.lineup_box.itemData(i) or ""))
        self.lineup_tool = row(label("Saving to", "muted"), self.lineup_box)

    @property
    def narrow(self) -> bool:
        return self.width() < self.NARROW

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.header.setDirection(QBoxLayout.TopToBottom if self.narrow else QBoxLayout.LeftToRight)
        self.hint.setMinimumHeight(0 if self.narrow else 44)  # two lines, so the page doesn't move when it changes

    # ------------------------------------------------------------------

    def refresh(self, settings, acc, busy=False, last_saved=None, roster=None, last_capture=None,
                hotkey_ok=True):
        """Redraw from the session's pending MatchAccumulator.

        ``last_capture`` is (time, flagged) for the most recent screenshot, if any.
        """
        if last_capture is None:
            self.flag_btn.setEnabled(False)
            self.flag_btn.setText("⚑ Flag last capture")
        else:
            when, flagged = last_capture
            self.flag_btn.setEnabled(not flagged and not busy)
            self.flag_btn.setText(f"⚑ Flagged ({when:%H:%M:%S})" if flagged else
                                  f"⚑ Flag last capture ({when:%H:%M:%S})")
        self.lineup_box.blockSignals(True)
        self.lineup_box.clear()
        for l in (roster.lineups if roster else []):
            self.lineup_box.addItem(l.name, l.id)
        if roster is not None:
            self.lineup_box.setCurrentIndex(max(self.lineup_box.findData(roster.active), 0))
        self.lineup_box.setEnabled(self.lineup_box.count() > 1)
        self.lineup_box.blockSignals(False)
        lineup_roster, active = roster, roster.active_lineup if roster else None
        roster = settings.roster
        final = acc.final_scores()
        inferred = {n for n, _, _ in acc.inferred()}
        n_found, n_total = len(final), len(roster)
        hotkey = settings.capture_hotkey.upper()

        self.capture_btn.setEnabled(not busy)
        self.capture_btn.setText("Reading…" if busy else "Capture game")
        self.cancel_btn.setVisible(bool(busy))
        self.flag_btn.setVisible(not busy)  # it can't be used while reading: make room for Cancel
        self.save_btn.setEnabled(bool(final))
        self.discard_btn.setEnabled(bool(final) or bool(acc.unnamed))

        self.setup.setVisible(not n_total)
        self.post.setVisible(bool(n_total))
        if last_saved is not None and not (final or acc.unnamed or busy):
            # Until the next match starts, show how the last one ended
            n = len(last_saved.scores)
            self.post.set(n, n if last_saved.complete else max(n, n_total), "saved")
        else:
            self.post.set(n_found, n_total, "reading…" if busy else "found", [n for n in roster if n not in final])
        # The hotkey can be taken by another program
        key = f"<b style='color:{theme.ACCENT}'>{hotkey if hotkey_ok else 'Capture game'}</b>"
        if n_found or acc.unnamed:
            text = f"Drag the list to the other end and press {key} again. The match saves itself once everyone's found."
        else:
            text = f"Open a race's Score Info in the game and press {key}."
        self.hint.setText(text)
        self.hint.setVisible(bool(n_total))
        self.hint.setToolTip("Capture the top of the list, then the bottom. Closing the app saves an unfinished "
                             "match as partial." + (" Win+Shift+S snips work too."
                                                    if self.clipboard_box.isChecked() else ""))

        in_progress = bool(final) or bool(acc.unnamed)
        # --- starting gate ---
        clear_layout(self.bays)
        columns = [d for d in DISTANCES]
        if any(n not in settings.teams for n in roster):
            columns.append("")
        ace_names = {b.character for _, b in lineup_roster.members(active) if b.id in active.aces} if active else set()
        for i, distance in enumerate(columns):
            members = [n for n in roster if settings.teams.get(n, "") == distance]
            bay = QFrame()
            bay.setObjectName("bay")
            bay.setStyleSheet(f"QFrame#bay {{ background: {theme.ground(distance)[i % 2]}; }}")
            lay = QVBoxLayout(bay)
            lay.setContentsMargins(9, 10, 9, 12)
            lay.setSpacing(8)
            head = label(distance or "No team", "h2")
            head.setStyleSheet(f"color: {theme.distance_color(distance)};")
            lay.addWidget(head)
            for name in members:
                lay.addWidget(self._stall(name, distance, final.get(name), name in inferred, in_progress,
                                          name in ace_names))
            if not members:
                lay.addWidget(label("No one assigned", "muted"))
            lay.addStretch(1)
            self.bays.addWidget(bay, 1)
        self.gate.setVisible(bool(roster))

        # --- review rows ---
        clear_layout(self.review_list)
        missing = acc.missing
        rows = acc.needs_review
        for row in rows:
            self.review_list.addWidget(self._review_row(row, missing, settings))
        self.review_card.setVisible(bool(rows))

        # --- last saved ---
        if last_saved is not None:
            total = sum(last_saved.scores.values())
            kind = "Match saved" if last_saved.complete else f"Partial match saved ({len(last_saved.scores)} characters)"
            text = f"{kind}: <b>{total:,}</b>"
            if last_saved.inferred:
                text += ". Matched by elimination: " + ", ".join(n for n, _ in last_saved.inferred)
            self.last_title.setText(text)
        self.last_title.setVisible(last_saved is not None)

    def _stall(self, name, distance, score, inferred, in_progress=True, ace=False) -> QFrame:
        """A racer's place in the gate: filled in their team's colour once their score is in."""
        frame = QFrame()
        frame.setObjectName("stall")
        frame.setFixedHeight(88)
        color = theme.distance_color(distance)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(2)
        who = label(name + (" ★" if ace else ""))
        who.setToolTip(name + (", ace" if ace else ""))
        who.setMinimumWidth(20)
        lay.addWidget(who)
        if score is not None:
            frame.setStyleSheet(f"QFrame#stall {{ background: {color}; border-radius: 6px; }}"
                                f"QFrame#stall QLabel {{ color: {theme.INK}; }}")
            value = label(f"{score:,}", "score")
            lay.insertStretch(0, 1)
            lay.addWidget(value)
            if inferred:
                value.setToolTip("Matched by elimination: the only one of the team left, and the only unread row")
                note = label("By elimination")
                note.setStyleSheet("font-size: 9pt;")
                lay.addWidget(note)
            lay.addStretch(1)
            return frame
        border = "dashed" if in_progress else "solid"
        edge = color if in_progress else theme.BORDER
        frame.setStyleSheet(f"QFrame#stall {{ background: {theme.BG}; border: 2px {border} {edge};"
                            "border-radius: 6px; }")
        if not in_progress:
            return frame
        line = QHBoxLayout()
        line.setSpacing(4)
        edit = _score_input()
        edit.setStyleSheet("padding: 0 7px;")
        edit.setAccessibleName(f"Score for {name}")
        ok = QPushButton("Add")
        ok.setStyleSheet("padding: 0 10px; border-radius: 6px; min-height: 32px;")

        def submit():
            if edit.text():
                self.resolve_requested.emit(name, int(edit.text()), None)

        ok.clicked.connect(submit)
        edit.returnPressed.connect(submit)
        line.addWidget(edit, 1)
        line.addWidget(ok)
        lay.addLayout(line)
        return frame

    def _review_row(self, row, missing, settings) -> QFrame:
        frame = QFrame()
        lines = QVBoxLayout(frame)
        lines.setContentsMargins(0, 0, 0, 0)
        lay = QHBoxLayout()
        lay.setSpacing(10)
        lines.addLayout(lay)

        picture = QLabel()
        if row.crop is not None:
            pix = pil_to_pixmap(row.crop)
            picture.setPixmap(pix.scaled(280, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if row.read_text:
            picture.setToolTip(f"Read as “{row.read_text}”")
        lay.addWidget(picture)
        lay.addWidget(distance_badge(row.distance))
        lay.addStretch(1)

        who = QComboBox()
        # Same team first, then the closest match to what OCR read
        def rank(name):
            same_team = bool(row.distance) and settings.teams.get(name) == row.distance
            similarity = SequenceMatcher(None, (row.read_text or "").lower(), name.lower()).ratio()
            return (not same_team, -similarity)

        who.addItems(sorted(missing, key=rank))
        who.setMinimumWidth(160)
        who.setAccessibleName("Who this row is")
        score = _score_input(row.score)
        score.setFixedWidth(96)
        score.setAccessibleName("Score of this row")
        assign = QPushButton("Assign")
        assign.setObjectName("primary")
        ignore = QPushButton("Ignore")
        ignore.setObjectName("iconButton")
        ignore.setToolTip("Not a character row: ignore it")

        def submit():
            if who.currentText() and score.text():
                self.resolve_requested.emit(who.currentText(), int(score.text()), row)

        assign.clicked.connect(submit)
        score.returnPressed.connect(submit)
        ignore.clicked.connect(lambda: self.ignore_row_requested.emit(row))
        assign.setEnabled(bool(missing))
        if self.narrow:  # the controls go under the picture
            lay = QHBoxLayout()
            lay.setSpacing(10)
            lines.addLayout(lay)
            lay.addStretch(1)
        for w in (who, score, assign, ignore):
            lay.addWidget(w)
        return frame
