"""Analysis: how strong your lineup is, team by team, at a glance.

The track says most of it. Everything about one racer is on the Characters
page, and the rest waits in the closed sections at the bottom.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..analysis import Analysis, lineup_totals
from ..profiles import Profile, profiles, strongest, weakest
from ..ratings import compare_lineups, diff
from . import theme
from .charts import MatchesChart, TrackWidget, draw_star
from .formats import MINUS, fmt_int, fmt_k, signed, signed_pct, when
from .widgets import Disclosure, StatTile, clear_layout, label, row


def _table(columns, numbers=()) -> QTableWidget:
    """A plain, read-only table. ``numbers``: the right-aligned columns."""
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionMode(QTableWidget.NoSelection)
    table.setFocusPolicy(Qt.NoFocus)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for i in numbers:
        table.horizontalHeaderItem(i).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return table


# The numbers beside each racer in the short lists: heading, attribute of the profile, tooltip
PICK_NUMBERS = (
    ("Value", "value", "Average score plus what their rating adds to the team. The lists go by this."),
    ("Rating", "rating", "Rating from the Roster page"),
    ("Average", "mean", "Average score"),
)
PICK_WIDTH = 58  # of each number


class RacerButton(QPushButton):
    """One line of Top performers or Replace first: place, name, what kind of racer they are and their numbers."""

    def __init__(self, place, p: Profile, numbers):
        super().__init__()
        self.setObjectName("racer")
        self.setCursor(Qt.PointingHandCursor)
        values = [(heading, fmt_k(getattr(p, key))) for heading, key, _ in numbers]
        self.setAccessibleName(f"{place}. {p.name}, {p.archetype}, " + ", ".join(f"{h} {v}" for h, v in values))
        self.setToolTip("\n".join(text for text, _ in p.reasons[:3]))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 12, 0)
        lay.setSpacing(12)
        bib = label(str(place), "badge")
        bib.setAlignment(Qt.AlignCenter)
        bib.setFixedSize(28, 28)
        bib.setStyleSheet(f"background: {theme.distance_color(p.team)}; border-radius: 14px; padding: 0;"
                          "font-size: 11pt;")
        lay.addWidget(bib)
        self.who = QWidget()
        who = QVBoxLayout(self.who)
        who.setContentsMargins(0, 0, 0, 0)
        who.setSpacing(0)
        self.name = label(p.name)
        who.addStretch(1)
        who.addWidget(self.name)
        who.addWidget(label(p.archetype, "faint"))
        who.addStretch(1)
        lay.addWidget(self.who, 1)
        for i, (_, text) in enumerate(values):
            number = label(text, None if i == 0 else "muted")  # what the list goes by stands out
            number.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            number.setFixedWidth(PICK_WIDTH)
            lay.addWidget(number)
        for w in self.findChildren(QWidget):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.ace = p.ace

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.ace:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            x = self.who.x() + self.name.fontMetrics().horizontalAdvance(self.name.text()) + 13
            draw_star(p, x, self.who.y() + self.name.geometry().center().y() + 0.5)
            p.end()


class AnalysisPage(QWidget):
    delete_match_requested = Signal(int)
    move_match_requested = Signal(int, str)  # match id, lineup id
    racer_opened = Signal(str, str)  # character, team
    team_opened = Signal(str)
    lineup_opened = Signal(str)  # lineup id

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self._analysis: Analysis | None = None
        self._roster = None
        self._settings = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(self.scroll)
        body = QWidget()
        self.scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 24)
        lay.setSpacing(16)

        self.empty = label("", "muted")
        self.empty.setContentsMargins(28, 12, 28, 0)
        lay.addWidget(self.empty)

        # The average, and every match behind it
        self.hero = QWidget()
        hero = QHBoxLayout(self.hero)
        hero.setContentsMargins(28, 0, 28, 0)
        hero.setSpacing(40)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addStretch(1)
        self.hero_caption = label("", "muted")
        titles.addWidget(self.hero_caption)
        self.average = label("—", "hero")
        self.average.setMinimumWidth(240)
        titles.addWidget(self.average)
        self.gain = label("", "muted", wrap=True)
        titles.addWidget(self.gain)
        titles.addStretch(1)
        hero.addLayout(titles)
        self.chart = MatchesChart()
        self.chart.lineup_clicked.connect(self.lineup_opened)
        hero.addWidget(self.chart, 1)
        lay.addWidget(self.hero)

        self.track = TrackWidget()
        self.track.racer_clicked.connect(self.racer_opened)
        self.track.team_clicked.connect(self.team_opened)
        lay.addWidget(self.track)

        self.picks = QWidget()
        picks = QHBoxLayout(self.picks)
        picks.setContentsMargins(20, 0, 20, 0)
        picks.setSpacing(48)
        self.top_list, self.replace_list = QVBoxLayout(), QVBoxLayout()
        self.pick_headings = []  # a {number's key: its heading} for each list
        for title, tip, column in (
                ("Top performers", "The three highest by Value", self.top_list),
                ("Replace first", "The three lowest by Value", self.replace_list)):
            side = QVBoxLayout()
            side.setSpacing(6)
            head = label(title, "h2")
            head.setContentsMargins(8, 0, 0, 0)
            head.setToolTip(tip + " (average score plus what their rating adds to the team), "
                            "or by average until ratings are entered on the Roster page")
            heads = QHBoxLayout()
            heads.setContentsMargins(0, 0, 13, 0)  # over the numbers of the buttons below
            heads.setSpacing(12)
            heads.addWidget(head, 1)
            headings = {}
            for text, key, number_tip in PICK_NUMBERS:
                headings[key] = label(text, "statLabel")
                headings[key].setToolTip(number_tip)
                headings[key].setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                headings[key].setFixedWidth(PICK_WIDTH)
                heads.addWidget(headings[key])
            self.pick_headings.append(headings)
            side.addLayout(heads)
            column.setSpacing(2)
            side.addLayout(column)
            side.addStretch(1)
            picks.addLayout(side, 1)
        lay.addWidget(self.picks)

        self.more = QWidget()
        more = QVBoxLayout(self.more)
        more.setContentsMargins(28, 8, 28, 0)
        more.setSpacing(0)

        # Recent matches
        self.matches_section = Disclosure("Recent matches")
        self.table = _table(["Played", "Lineup", "Total", "vs average", "Characters", ""], numbers=(2, 3))
        self.table.verticalHeader().setDefaultSectionSize(40)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for i in (0, 2, 3, 4):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 170)
        self.matches_section.body.addWidget(self.table)
        more.addWidget(self.matches_section)

        # Compare lineups
        self.compare_section = Disclosure("Compare lineups")
        self.c_a, self.c_b = QComboBox(), QComboBox()
        for box in (self.c_a, self.c_b):
            box.setMinimumWidth(200)
            box.currentIndexChanged.connect(self._update_compare)
        self.compare_section.body.addWidget(row(self.c_a, label("→", "muted"), self.c_b, stretch_last=True))
        self.c_summary = label("", None, wrap=True)
        self.compare_section.body.addWidget(self.c_summary)
        self.c_table = _table(["", "Before", "After", "Difference", "95% range", ""], numbers=(1, 2, 3, 4))
        self.c_table.setToolTip("Rating-adjusted takes the rating bonus out, to show what changed apart from the rating")
        self.c_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.c_table.verticalHeader().setDefaultSectionSize(34)
        ch = self.c_table.horizontalHeader()
        ch.setSectionResizeMode(QHeaderView.ResizeToContents)
        ch.setSectionResizeMode(5, QHeaderView.Stretch)
        self.compare_section.body.addWidget(self.c_table)
        more.addWidget(self.compare_section)

        # Rating bonus
        self.ratings_section = Disclosure("Rating bonus")
        self.ratings_note = label("", "muted", wrap=True)
        self.ratings_section.body.addWidget(self.ratings_note)
        self.rating_tiles = QWidget()
        rt = QGridLayout(self.rating_tiles)
        rt.setContentsMargins(0, 0, 0, 0)
        rt.setSpacing(12)
        self.t_rating = StatTile("Team rating")
        self.t_bonus = StatTile("Rating bonus")
        self.t_marginal = StatTile("Value of 1k rating")
        for i, t in enumerate((self.t_rating, self.t_bonus, self.t_marginal)):
            rt.addWidget(t, 0, i)
            rt.setColumnStretch(i, 1)
        self.ratings_section.body.addWidget(self.rating_tiles)
        more.addWidget(self.ratings_section)
        for section in (self.matches_section, self.compare_section, self.ratings_section):
            section.moved.connect(lambda s=section: self._follow(s))
        lay.addWidget(self.more)
        lay.addStretch(1)

    # ------------------------------------------------------------------

    def refresh(self, analysis: Analysis | None, roster=None, match_counts=None, settings=None):
        self._analysis = analysis
        self._roster = roster
        self._settings = settings
        has = analysis is not None and bool(analysis.matches)
        self.empty.setVisible(not has)
        self.empty.setText("No matches here yet. Capture one and it will show up.")
        for w in (self.hero, self.track, self.picks, self.more):
            w.setVisible(has)
        if not has:
            return
        a = analysis
        self._fill_hero(a)
        self._fill_track(a)
        self._fill_picks(a)
        self._fill_matches(a)
        self._fill_compare(a, match_counts or {})
        self._fill_ratings(a)

    def _follow(self, section):
        """Scroll along with a section that opens past the bottom, as long as its title stays in view."""
        self.scroll.widget().layout().activate()
        top = section.mapTo(self.scroll.widget(), QPoint(0, 0)).y()
        bar = self.scroll.verticalScrollBar()
        wanted = min(top, top + section.height() - self.scroll.viewport().height())
        if wanted > bar.value():
            bar.setValue(wanted)

    def _fill_hero(self, a: Analysis):
        o = a.overview
        n = f"{o.matches} match{'es' if o.matches != 1 else ''}"
        self.hero_caption.setText(f"Average match total, {n}" + (f" ({o.partial} partial)" if o.partial else ""))
        complete = a.complete_matches
        self.chart.setVisible(bool(complete))
        self.gain.hide()
        if not complete:
            self.average.setText("—")
            self.average.setToolTip("No complete match yet")
            return
        self.average.setText(fmt_int(o.totals.mean))
        self.average.setToolTip(f"Median {fmt_int(o.totals.median)}: half your matches score above it\n"
                                f"Std {fmt_int(o.totals.std)}: how much a match typically swings around the average")
        history = lineup_totals(a, self._roster)
        if a.lineup is None and len(history) > 1:
            self.chart.set_lineups(history, self._roster.active)
            return
        self.chart.set_matches([m.total for m in complete], [m.played_at for m in complete], o.totals.mean)
        here = next((i for i, l in enumerate(history) if a.lineup is not None and l.id == a.lineup.id), 0)
        if here:
            self._fill_gain(history[here - 1], history[here])

    def _fill_gain(self, old, new):
        """How much better the lineup does than the one before it."""
        d = diff(old.totals, new.totals)
        sure = d is not None and d.significant
        color = theme.MUTED if not sure else theme.SUCCESS if d.delta > 0 else theme.DANGER
        gain = new.mean - old.mean
        self.gain.setText(f"<span style='color:{color}'>{'+' if gain >= 0 else MINUS}{fmt_k(abs(gain))}</span> "
                          f"vs {escape(old.name)}" + ("" if sure else "<br>Could still be luck"))
        self.gain.setToolTip(f"{old.name} averaged {old.mean:,.0f}" + (f": {self._verdict(d)}" if d else ""))
        self.gain.show()

    def _fill_track(self, a: Analysis):
        aces = [(sl.name, sl.distance) for sl in a.ratings.slots if sl.ace] if a.ratings else []
        runs = sum(m.characters for m in a.matches)
        self.track.set_data(a.teams, sum(m.total for m in a.matches) / runs if runs else None, aces)
        self.track.setVisible(bool(self.track.lanes))

    def _fill_picks(self, a: Analysis):
        items = profiles(a)
        self.picks.setVisible(len(items) >= 4)
        if len(items) < 4:
            return
        numbers = [n for n in PICK_NUMBERS if any(getattr(p, n[1]) is not None for p in items)]
        for headings in self.pick_headings:
            for _, key, _ in PICK_NUMBERS:
                headings[key].setVisible(key in [n[1] for n in numbers])
        for column, chosen in ((self.top_list, strongest(items)), (self.replace_list, weakest(items))):
            clear_layout(column)
            for place, p in enumerate(chosen, start=1):
                button = RacerButton(place, p, numbers)
                button.clicked.connect(lambda _=False, p=p: self.racer_opened.emit(p.name, p.team))
                column.addWidget(button)

    def _fill_ratings(self, a: Analysis):
        ra = a.ratings
        self.ratings_section.setVisible(ra is not None)
        if ra is None:
            return
        ref = ra.reference
        name = f"“{ref.lineup.name}”"
        if ref.rating is None:
            self.ratings_note.setText(
                f"Enter your racers' ratings for {name} on the Roster page to see how much rating is worth "
                "and who to replace first.")
        elif ra.match_total is None:
            self.ratings_note.setText(f"No complete match of {name} yet: capture one to see the value of rating.")
        else:
            self.ratings_note.setText(
                f"For {name}. The bonus on every score grows with your opponents' rating, which matchmaking keeps "
                "close to yours."
                + (f" The ace bonus (★) is {ra.ace_share:.1%} of an ace's score; Value leaves it out."
                   if any(sl.ace for sl in ra.slots) else
                   " Mark your aces on the Roster page to leave their bonus out of Value."))
        self.rating_tiles.setVisible(ref.rating is not None)
        if ref.rating is None:
            return
        self.t_rating.set(f"{ref.rating:,.0f}", f"Sum of effective ratings, {ref.rated}/{ref.members} rated")
        self.t_bonus.set(f"+{ra.bonus:.0%}" if ra.bonus is not None else "—", f"{ra.per_1k:.2f}% per 1k (estimate)")
        if ra.marginal is not None:
            self.t_marginal.set(f"+{ra.marginal_per_1k:,.0f}", "Match points, spread over all 15")
        else:
            self.t_marginal.set("—", "Needs a complete match")

    # --- comparing lineups -----------------------------------------------------------

    def _fill_compare(self, a: Analysis, counts):
        roster = self._roster
        with_matches = [l for l in (roster.lineups if roster else []) if counts.get(l.id, 0)]
        show = a.ratings is not None and len(with_matches) >= 2
        self.compare_section.setVisible(show)
        if not show:
            return
        keep_a, keep_b = self.c_a.currentData(), self.c_b.currentData()
        for box in (self.c_a, self.c_b):
            box.blockSignals(True)
            box.clear()
            for l in with_matches:
                box.addItem(f"{l.name} ({counts[l.id]})", l.id)
        ids = [l.id for l in with_matches]
        default_b = roster.active if roster.active in ids else ids[-1]
        default_a = next((i for i in reversed(ids) if i != default_b), ids[0])
        self.c_a.setCurrentIndex(self.c_a.findData(keep_a if keep_a in ids else default_a))
        self.c_b.setCurrentIndex(self.c_b.findData(keep_b if keep_b in ids else default_b))
        for box in (self.c_a, self.c_b):
            box.blockSignals(False)
        self._update_compare()

    def _update_compare(self, *_):
        a = self._analysis
        roster = self._roster
        if a is None or a.ratings is None or roster is None:
            return
        la, lb = roster.lineup(self.c_a.currentData()), roster.lineup(self.c_b.currentData())
        table = self.c_table
        table.setRowCount(0)
        if la is None or lb is None or la.id == lb.id:
            self.c_summary.setText("Pick two different lineups.")
            table.setVisible(False)
            return
        table.setVisible(True)
        ra = a.ratings
        s_bonus = self._settings.s_aptitude_bonus if self._settings else 0.02
        cmp = compare_lineups(ra.frame, roster, la, lb, ra.per_1k, s_bonus, ra.match_size)
        rows = [("Match total", cmp.raw), ("Match total, rating-adjusted", cmp.adjusted)]
        rows += [(f"{d} team", dd) for d, dd in cmp.teams.items()]
        for d, i, ba, bb, dd in cmp.slots:
            before = f"{ba.character} {ba.label}" if ba else "empty"
            after = f"{bb.character} {bb.label}" if bb else "empty"
            same = ba is not None and bb is not None and ba.id == bb.id
            rows.append((f"{d} {i + 1}: {before}" + ("" if same else f" → {after}"), dd))
        main = cmp.raw
        if main is None:
            self.c_summary.setText("Both lineups need a complete match to compare totals.")
        else:
            self.c_summary.setText(f"“{lb.name}” vs “{la.name}”: {signed(main.delta)} per match "
                                   f"({signed_pct(main.pct)}), {self._verdict(main)}.")
        table.setRowCount(len(rows))
        for r, (caption, dd) in enumerate(rows):
            cells = [QTableWidgetItem(caption)]
            if dd is None:
                cells += [QTableWidgetItem("—") for _ in range(4)] + [QTableWidgetItem("Not enough matches")]
            else:
                cells += [QTableWidgetItem(fmt_int(dd.a)), QTableWidgetItem(fmt_int(dd.b)),
                          QTableWidgetItem(f"{signed(dd.delta)} ({signed_pct(dd.pct)})"),
                          QTableWidgetItem(f"{signed(dd.low)} … {signed(dd.high)}" if dd.se else "—"),
                          QTableWidgetItem(self._verdict(dd))]
                if dd.significant:
                    cells[3].setForeground(QColor(theme.SUCCESS if dd.delta > 0 else theme.DANGER))
            for c in cells[1:5]:
                c.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            cells[5].setForeground(QColor(theme.FAINT))
            for col, item in enumerate(cells):
                table.setItem(r, col, item)
        height = table.horizontalHeader().sizeHint().height() + 34 * table.rowCount()
        table.setFixedHeight(height + 4)

    @staticmethod
    def _verdict(dd) -> str:
        if dd.significant:
            return "significant"
        n = f"n = {dd.n_a} vs {dd.n_b}"
        need = dd.needed()
        if need and need > 500:
            return f"no real difference so far ({n})"
        if need and need > max(dd.n_a, dd.n_b):
            return f"not significant yet ({n}; ~{need} matches each to tell)"
        return f"not significant ({n})"

    # --- matches ------------------------------------------------------------------

    def _fill_matches(self, a: Analysis):
        roster = self._roster
        matches = list(reversed(a.matches))[:50]
        for r in range(self.table.rowCount()):
            if old := self.table.cellWidget(r, 5):
                old.hide()  # replaced below; deleting waits for the event loop
        self.table.setRowCount(len(matches))
        o = a.overview
        best_id = o.best.match_id if o.best else None
        for i, m in enumerate(matches):
            played = QTableWidgetItem(when(m.played_at))
            total = QTableWidgetItem(f"{m.total:,}")
            total.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if m.match_id == best_id:
                total.setForeground(QColor(theme.SUCCESS))
            if m.complete and o.complete:
                diff = m.total - o.totals.mean
                vs = QTableWidgetItem(signed(diff))
                vs.setForeground(QColor(theme.SUCCESS if diff >= 0 else theme.DANGER))
            else:
                vs = QTableWidgetItem("—")
                vs.setForeground(QColor(theme.FAINT))
            vs.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            chars = QTableWidgetItem(f"{m.characters}" + ("" if m.complete else " (partial)"))
            if not m.complete:
                chars.setForeground(QColor(theme.WARNING))
            lineup = roster.lineup(m.lineup) if roster else None
            lineup_item = QTableWidgetItem(lineup.name if lineup else "—")
            lineup_item.setForeground(QColor(theme.MUTED))
            for col, item in enumerate((played, lineup_item, total, vs, chars)):
                self.table.setItem(i, col, item)
            actions = QWidget()
            al = QHBoxLayout(actions)
            al.setContentsMargins(0, 0, 0, 0)
            al.setSpacing(4)
            if roster is not None and len(roster.lineups) > 1:
                move = QPushButton("Move…")
                move.setObjectName("iconButton")
                move.setToolTip("Attribute this match to another lineup")
                menu = QMenu(move)
                for l in roster.lineups:
                    if l.id == m.lineup:
                        continue
                    act = menu.addAction(l.name)
                    act.triggered.connect(lambda _=False, mid=m.match_id, lid=l.id:
                                          self.move_match_requested.emit(mid, lid))
                move.setMenu(menu)
                al.addWidget(move)
            delete = QPushButton("Delete")
            delete.setObjectName("iconButton")
            delete.clicked.connect(lambda _=False, mid=m.match_id: self.delete_match_requested.emit(mid))
            al.addWidget(delete)
            self.table.setCellWidget(i, 5, actions)
        self.table.setFixedHeight(min(len(matches), 9) * 40 + 40)
