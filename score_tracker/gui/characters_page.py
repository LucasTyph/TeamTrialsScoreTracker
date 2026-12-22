"""Characters: every racer in one table, with the selected one's details beside it."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QScrollArea,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..analysis import Analysis, CharacterStats, active_names
from ..config import DISTANCES
from ..profiles import profiles
from ..ratings import effective_rating
from . import theme
from .charts import HistoryChart, draw_reach, draw_star, score_range
from .formats import fmt_int, fmt_k, pct, signed
from .widgets import Pills, clear_layout, distance_badge, label

ACTIVE = "active"  # the "Active" choice: the 15 racing in the active lineup
RANGE = "range"

# key: (heading, tooltip, ascending first)
COLUMNS = {
    "name": ("Character", "★ marks a team's ace", True),
    "team": ("Team", "Their current team (or the last one they ran in)", True),
    RANGE: ("Range", "From their worst score to their best, with a dot at the average. Every row uses the same "
                     "scale, and the line is the average racer.", False),
    "average": ("Average", "Average score over all their matches", False),
    "value": ("Value", "Average score, without the ace bonus, plus what their rating adds to everyone's bonus, "
                       "compared with a racer at the lineup's average rating. The lowest are the ones to "
                       "replace first.", False),
    "matches": ("Matches", "Matches they appear in", False),
    "rating": ("Rating", "Base rating (before S boosts) in the lineup being analysed", False),
    "eff": ("Effective", "Effective rating: +2% per S aptitude", False),
    "base": ("Base score", "Rating-neutral average: each score (without the ace bonus) divided by "
                           "(1 + rating bonus) of its lineup", False),
    "median": ("Median", "Middle score: half their matches are above it", False),
    "best": ("Best", "Best score", False),
    "worst": ("Worst", "Worst score", False),
    "std": ("Std", "Standard deviation: how much their score swings", True),
    "cv": ("CV", "Coefficient of variation: swing relative to their average", True),
    "share": ("Share", "Average share of their team's total", False),
    "rank_team": ("Team rank", "Average rank among their teammates (1 = top of the team)", True),
    "rank_match": ("Match rank", "Average rank among all 15 in complete matches", True),
    "top": ("Match top", "How often they're the top scorer of the match", False),
}

# The table shows one group of columns at a time
VIEWS = {
    "Overview": ("name", "team", RANGE, "average", "value", "matches"),
    "Spread": ("name", "team", "average", "median", "best", "worst", "std", "cv"),
    "Ranking": ("name", "team", "average", "share", "rank_team", "rank_match", "top"),
    "Rating": ("name", "team", "average", "value", "rating", "eff", "base"),
}
VIEW_TIPS = {
    "Overview": "Where each racer's scores fall, and what they're worth",
    "Spread": "How much their scores vary",
    "Ranking": "How they do against teammates and the whole field",
    "Rating": "What their rating adds",
}
NEEDS_RATINGS = {"value", "rating", "eff", "base"}


@dataclass
class Row:
    """A racer's cells: what each column sorts by, and how it reads."""

    stats: CharacterStats
    keys: dict
    texts: dict
    tips: dict
    ace: bool


def _dot(color, filled) -> QIcon:
    """The mark before a name: a dot for an active racer, a ring for the others."""
    pixmap = QPixmap(24, 24)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen if filled else QPen(QColor(color), 1.5))
    p.setBrush(QColor(color) if filled else Qt.NoBrush)
    p.drawEllipse(QRectF(1.5, 1.5, 9, 9) if filled else QRectF(2, 2, 8, 8))
    p.end()
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Selected)  # not tinted on the selected row
    return icon


class Table(QTableWidget):
    resized = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class NameDelegate(QStyledItemDelegate):
    """A racer's name, with a star for an ace."""

    ROOM = 20

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setWidth(size.width() + self.ROOM)
        return size

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        row = index.row()
        if row < len(self.page._shown) and self.page._shown[row].ace:
            x = option.rect.left() + super().sizeHint(option, index).width() + 2
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            draw_star(painter, x, option.rect.center().y() + 0.5)
            painter.restore()


class RangeDelegate(QStyledItemDelegate):
    """Draws a racer's worst, average and best score like a lane of the track."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def paint(self, painter, option, index):
        super().paint(painter, option, index)  # the row's background
        c = self.page.stats_at(index.row())
        if c is None:
            return
        r = QRectF(option.rect).adjusted(9, 0, -9, 0)
        lo, hi = self.page.scale
        s = c.scores

        def x(v):
            return r.left() + r.width() * (v - lo) / ((hi - lo) or 1)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if self.page.is_dimmed(c):
            painter.setOpacity(0.5)
        y = r.center().y()
        if self.page.field is not None:
            painter.setPen(QPen(QColor(theme.FAINT), 1))
            fx = x(self.page.field)
            painter.drawLine(int(fx), option.rect.top(), int(fx), option.rect.bottom())
        color = QColor(theme.distance_color(c.team))
        draw_reach(painter, y, x(s.worst), x(s.mean), x(s.best), color, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QRectF(x(s.mean) - 7, y - 7, 14, 14))
        painter.restore()


class CharactersPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self._analysis: Analysis | None = None
        self._profiles = {}
        self._rows: list[Row] = []
        self._shown: list[Row] = []  # filtered and sorted, as in the table
        self._active: set[str] = set()
        self._marked = False  # whether the rows say who's active
        self._selected: str | None = None
        self._show: str | None = None  # ACTIVE, a team or "" (all). None: decide from the lineup
        self._narrow = False
        self._columns: list[str] = []
        self._view = "Overview"
        self._sort = ("average", Qt.DescendingOrder)
        self.scale = (0.0, 1.0)
        self.field = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 14, 28, 20)
        lay.setSpacing(12)

        self.tools = QWidget()
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(16)
        self.show_pills = Pills()
        self.show_pills.chosen.connect(self._set_show)
        tools.addWidget(self.show_pills)
        tools.addStretch(1)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Find a character")
        self.search.setAccessibleName("Find a character")
        self.search.setToolTip("Ctrl+F")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(220)
        self.search.setMinimumWidth(130)
        self.search.textChanged.connect(self._fill)
        self.search.returnPressed.connect(lambda: self.table.setFocus())
        tools.addWidget(self.search)
        lay.addWidget(self.tools)
        find = QShortcut(QKeySequence.Find, self)
        find.activated.connect(lambda: (self.search.setFocus(), self.search.selectAll()))

        self.empty = label("No matches yet. Capture a match and your racers will show up here.", "muted")
        lay.addWidget(self.empty, 0, Qt.AlignTop)

        self.body = QWidget()
        body = QHBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(4)
        head = QHBoxLayout()
        self.view_tabs = Pills("viewTab", 4)
        self.view_tabs.chosen.connect(self._set_view)
        head.addWidget(self.view_tabs)
        head.addStretch(1)
        self.count = label("", "faint")
        self.count.setTextFormat(Qt.RichText)
        head.addWidget(self.count)
        left.addLayout(head)

        self.table = Table()
        self.table.resized.connect(self._fit_columns)
        self.table.setObjectName("sortable")
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(12, 12))
        self.table.setWordWrap(False)
        self.table.setTabKeyNavigation(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setAccessibleName("Characters")
        self.delegates = {"name": NameDelegate(self), RANGE: RangeDelegate(self)}
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setMinimumSectionSize(40)
        hh.setSectionResizeMode(QHeaderView.Fixed)  # see _fit_columns
        hh.sectionClicked.connect(self._header_clicked)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        left.addWidget(self.table, 1)
        self.none = label("", "muted")
        left.addWidget(self.none)
        body.addLayout(left, 1)

        # The selected racer
        self.detail = QFrame()
        self.detail.setObjectName("panel")
        self.detail.setFixedWidth(330)
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        for w in (scroll, inner):
            w.setStyleSheet("background: transparent;")
        scroll.setWidget(inner)
        dl.addWidget(scroll)
        d = QVBoxLayout(inner)
        d.setContentsMargins(20, 16, 20, 16)
        d.setSpacing(4)
        top = QHBoxLayout()
        self.d_name = label("", "h2", wrap=True)
        top.addWidget(self.d_name, 1)
        self.d_badge = QHBoxLayout()
        top.addLayout(self.d_badge)
        d.addLayout(top)
        self.d_type = label("", "archetype")
        d.addWidget(self.d_type)
        self.d_inactive = label("", "faint", wrap=True)
        d.addWidget(self.d_inactive)
        d.addSpacing(6)
        self.d_chart = HistoryChart(150)
        d.addWidget(self.d_chart)
        d.addSpacing(6)
        self.d_grid = QGridLayout()
        self.d_grid.setHorizontalSpacing(12)
        self.d_grid.setVerticalSpacing(7)
        self.d_grid.setColumnStretch(1, 1)
        d.addLayout(self.d_grid)
        d.addSpacing(8)
        self.d_reasons = QVBoxLayout()
        self.d_reasons.setSpacing(7)
        d.addLayout(self.d_reasons)
        d.addStretch(1)
        body.addWidget(self.detail)
        lay.addWidget(self.body, 1)

    # --- filling ------------------------------------------------------------------

    def refresh(self, analysis: Analysis | None, roster=None, settings=None):
        self._analysis = analysis
        has = analysis is not None and bool(analysis.characters)
        self.empty.setVisible(not has)
        self.tools.setVisible(has)
        self.body.setVisible(has)
        self._rows = []
        if not has:
            return
        a = analysis
        self._active = active_names(a, roster)
        self._profiles = {p.name: p for p in profiles(a)}
        self.scale = score_range([c.scores.worst for c in a.characters], [c.scores.best for c in a.characters])
        runs = sum(m.characters for m in a.matches)
        self.field = sum(m.total for m in a.matches) / runs if runs else None
        self._rows = self._make_rows(a, roster, settings)

        rated = roster is not None and any(b.rating for b in roster.builds.values())
        valued = a.ratings is not None and a.ratings.marginal is not None
        self._hidden = (set() if rated else {"rating", "eff", "base"}) | (set() if valued else {"value"})
        views = [v for v in VIEWS if v != "Rating" or rated]
        if self._view not in views:
            self._view = "Overview"
        self.view_tabs.set_choices([(v, v, VIEW_TIPS[v]) for v in views], self._view)

        teams = [d for d in DISTANCES if any(c.team == d for c in a.characters)]
        choices = [("", "All", "Everyone who ever ran in these matches")]
        if self._active:
            choices.append((ACTIVE, "Active", "The 15 in your active lineup, in their current version and team"))
        choices += [(d, d, f"{d} team") for d in teams]
        self._choices = [c[0] for c in choices]
        self.show_pills.set_choices(choices, self.showing)
        self._fill()

    @property
    def showing(self) -> str:
        """The filter in use: ACTIVE, a team, or "" for everyone."""
        if self._show is not None and self._show in self._choices:
            return self._show
        # Every lineup at once has old versions of racers too, so start with who's racing now
        everything = self._analysis is not None and self._analysis.lineup is None
        return ACTIVE if everything and ACTIVE in self._choices else ""

    @staticmethod
    def _make_rows(a: Analysis, roster, settings) -> list[Row]:
        ra = a.ratings
        s_bonus = settings.s_aptitude_bonus if settings else 0.02
        current = {sl.name: sl for sl in ra.slots} if ra else {}
        rows = []
        for c in a.characters:
            s = c.scores
            character = c.character or c.name
            slot = current.get(character)
            if slot is not None and not c.is_slot(slot):
                slot = None  # another version or team of a racer in the lineup
            if c.ran_build and roster is not None:
                build = roster.builds.get(c.ran_build)
            else:
                build = slot.build if slot else (roster.latest_build(character) if roster else None)
            if ra is None:
                base = None
            elif c.name != character:
                base = ra.base_by_key.get(c.name)
            else:
                base = ra.base_by_name.get(character)
            ace = slot is not None and slot.ace
            keys = {
                "name": c.name.lower(), "team": DISTANCES.index(c.team) if c.team in DISTANCES else None,
                RANGE: s.mean, "average": s.mean, "matches": s.n,
                "value": slot.value if slot and ra.marginal is not None else None,
                "rating": build.rating if build else None,
                "eff": slot.eff if slot else effective_rating(build, s_bonus),
                "base": base, "median": s.median, "best": s.best, "worst": s.worst, "std": s.std, "cv": s.cv,
                "share": c.share_of_team, "rank_team": c.rank_in_team, "rank_match": c.rank_in_match,
                "top": c.top_of_match,
            }
            texts = {k: fmt_int(keys[k]) for k in ("average", "value", "matches", "rating", "eff", "base", "median",
                                                   "best", "worst", "std")}
            texts |= {
                "name": c.name, "team": c.team or "—", RANGE: "",
                "cv": pct(s.cv), "share": pct(c.share_of_team), "top": pct(c.top_of_match, 0),
                "rank_team": "—" if c.rank_in_team is None else f"{c.rank_in_team:.2f}",
                "rank_match": "—" if c.rank_in_match is None else f"{c.rank_in_match:.1f}",
            }
            tips = {RANGE: f"Worst {s.worst:,.0f}, average {s.mean:,.0f}, best {s.best:,.0f}"}
            if ace:
                tips["name"] = f"Ace of the {slot.distance} team"
            if keys["value"] is not None and round(slot.ace_points):
                tips["value"] = f"Leaves out {slot.ace_points:,.0f} points per match from the ace bonus"
            if build is not None and build.below_a:
                texts["eff"] += "*"
                tips["eff"] = "Grades below A are stored but treated as A (not modelled)"
            if slot is None and build is not None:
                if c.ran_build and not c.team_split:
                    tips["rating"] = f"Not in this lineup: version {build.label}"
                elif c.team_split:
                    tips["rating"] = f"Not in this lineup's {c.team or 'teams'}: version {build.label}"
                else:
                    tips["rating"] = f"Not in this lineup: latest version ({build.label})"
            rows.append(Row(c, keys, texts, tips, ace))
        return rows

    def _fill(self, *_):
        """Filter, sort and redraw the table, keeping the selected racer if they're still in it."""
        if not self._rows:
            return
        show, text = self.showing, self.search.text().strip().lower()
        rows = [r for r in self._rows
                if (r.stats.name in self._active if show == ACTIVE else show in ("", r.stats.team))]
        # Tell them apart when the choice has more than the active ones
        self._marked = bool(self._active) and any(r.stats.name not in self._active for r in rows)
        rows = [r for r in rows if text in r.stats.name.lower()]
        columns = [c for c in VIEWS[self._view] if c not in self._hidden]
        if self._narrow:
            columns.remove("team")  # the names take the team's colour instead
        if self._sort[0] not in columns:
            self._sort = ("average", Qt.DescendingOrder)
        key, order = self._sort
        rows.sort(key=lambda r: r.stats.name.lower())  # ties by name
        known = [r for r in rows if r.keys[key] is not None]
        known.sort(key=lambda r: r.keys[key], reverse=order == Qt.DescendingOrder)
        self._shown = known + [r for r in rows if r.keys[key] is None]  # unknown ones always last

        t = self.table
        t.blockSignals(True)
        t.clear()
        t.setRowCount(len(self._shown))
        t.setColumnCount(len(columns))
        for i, col in enumerate(columns):
            heading, tip, _ = COLUMNS[col]
            align = (Qt.AlignLeft if col in ("name", "team", RANGE) else Qt.AlignRight) | Qt.AlignVCenter
            # Qt cuts a right-aligned heading short beside the sort arrow; the spaces are what it cuts
            item = QTableWidgetItem(heading + ("   " if col == key else ""))
            item.setToolTip(tip + "\nClick to sort")
            item.setTextAlignment(align)
            t.setHorizontalHeaderItem(i, item)
            t.setItemDelegateForColumn(i, self.delegates.get(col))
            for r, row in enumerate(self._shown):
                cell = QTableWidgetItem(row.texts[col])
                cell.setTextAlignment(align)
                cell.setToolTip(row.tips.get(col, ""))
                dimmed = self.is_dimmed(row.stats)
                if col == "team" or (col == "name" and self._narrow):
                    color = theme.distance_color(row.stats.team)
                elif col in ("name", key):
                    color = theme.TEXT  # the sorted column stands out
                else:
                    color = theme.MUTED
                if dimmed:  # team colours start out darker, so they fade less to stay readable
                    color = theme.dim(color, 0.65 if color in (theme.TEXT, theme.MUTED) else 0.76)
                cell.setForeground(QColor(color))
                if col == "name" and self._marked:
                    cell.setIcon(_dot(theme.FAINT, False) if dimmed else
                                 _dot(theme.distance_color(row.stats.team), True))
                    if dimmed:
                        cell.setToolTip(self._why_inactive(row.stats))
                t.setItem(r, i, cell)
        self._columns = columns
        hh = t.horizontalHeader()
        hh.setSortIndicator(columns.index(key), order)
        self._fit_columns()
        t.blockSignals(False)

        n = len(self._shown)
        active = sum(r.stats.name in self._active for r in self._shown)
        self.count.setText(f"<span style='color:{theme.TEXT}'>●&nbsp;{active}&nbsp;active</span>"
                           f"&nbsp;&nbsp;&nbsp;○&nbsp;{n - active}&nbsp;not&nbsp;active" if self._marked else
                           f"{n} character{'s' if n != 1 else ''}")
        self.none.setVisible(not n)
        self.none.setText(f"No character here matches “{self.search.text().strip()}”."
                          + (" Try All." if show and any(text in r.stats.name.lower() for r in self._rows) else ""))
        names = [r.stats.name for r in self._shown]
        if self._selected not in names:
            self._selected = names[0] if names else None
        if self._selected:
            t.blockSignals(True)
            t.selectRow(names.index(self._selected))
            t.blockSignals(False)
        self._fill_detail()

    def _fit_columns(self):
        """Give every column the width it needs and share out the rest; the range drawing takes it all."""
        columns, hh = self._columns, self.table.horizontalHeader()
        if not columns:
            return
        text = hh.fontMetrics().horizontalAdvance  # the header's own hint keeps room for an arrow in every column
        widths = [115 if col == RANGE else
                  max(self.table.sizeHintForColumn(i), text(COLUMNS[col][0]) + 22 + (34 if col == self._sort[0] else 0))
                  for i, col in enumerate(columns)]
        extra = max(self.table.viewport().width() - sum(widths), 0)
        takers = [columns.index(RANGE)] if RANGE in columns else range(1, len(columns))
        for k, i in enumerate(takers):
            widths[i] += extra // len(takers) + (k < extra % len(takers))
        for i, width in enumerate(widths):
            hh.resizeSection(i, width)

    def stats_at(self, row) -> CharacterStats | None:
        return self._shown[row].stats if 0 <= row < len(self._shown) else None

    def is_dimmed(self, c: CharacterStats) -> bool:
        """Whether a row steps back because the racer isn't in the active lineup."""
        return self._marked and c.name not in self._active

    def _why_inactive(self, c: CharacterStats) -> str:
        now = next((r.stats.name for r in self._rows
                    if r.stats.name in self._active and r.stats.character == c.character), None)
        return f"Not active: your lineup has {now}" if now else "Not in your active lineup"

    # --- events ---------------------------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 1040
        if narrow != self._narrow:
            self._narrow = narrow
            self.detail.setFixedWidth(272 if narrow else 330)
            self.body.layout().setSpacing(14 if narrow else 24)
            self._fill()

    def _set_show(self, key):
        self._show = key
        self._fill()

    def _set_view(self, view):
        self._view = view
        self._fill()

    def _header_clicked(self, section):
        col = self._columns[section]
        key, order = self._sort
        if col == key:
            order = Qt.AscendingOrder if order == Qt.DescendingOrder else Qt.DescendingOrder
        else:  # best first
            order = Qt.AscendingOrder if COLUMNS[col][2] else Qt.DescendingOrder
        self._sort = (col, order)
        self._fill()

    def _selection_changed(self):
        rows = self.table.selectionModel().selectedRows()
        c = self.stats_at(rows[0].row()) if rows else None
        if c is not None and c.name != self._selected:
            self._selected = c.name
            self._fill_detail()

    def show_team(self, team):
        """Show only one team."""
        self.search.clear()
        self._show = team
        if self._rows:
            self.show_pills.set_current(self.showing)
            self._fill()

    def show_racer(self, character, team=""):
        """Select a character: their row in the active lineup, else one from that team."""
        def fit(r):
            c = r.stats
            return (c.name in self._active, c.team == team, c.scores.n)

        rows = [r for r in self._rows if character in (r.stats.name, r.stats.character)]
        if not rows:
            return
        name = max(rows, key=fit).stats.name
        self.search.clear()
        self._selected = name
        self._fill()
        if self._selected != name:  # filtered out
            self._show, self._selected = "", name
            self.show_pills.set_current("")
            self._fill()
        self.table.scrollToItem(self.table.item(self.table.currentRow(), 0))

    # --- the selected racer ------------------------------------------------------------

    def _fill_detail(self):
        row = next((r for r in self._shown if r.stats.name == self._selected), None)
        self.detail.setVisible(row is not None)
        if row is None:
            return
        c, s = row.stats, row.stats.scores
        p = self._profiles.get(c.name)
        self.d_name.setText(c.name + (" ★" if row.ace else ""))
        clear_layout(self.d_badge)
        self.d_badge.addWidget(distance_badge(c.team), 0, Qt.AlignVCenter)
        self.d_type.setText(p.archetype if p else "")
        self.d_type.setVisible(bool(p and p.archetype))
        self.d_inactive.setVisible(self.is_dimmed(c))
        self.d_inactive.setText(self._why_inactive(c) if self.is_dimmed(c) else "")
        self.d_chart.set_data([h[2] for h in c.history], [h[1] for h in c.history], s.mean,
                              theme.distance_color(c.team))

        pairs = [("Average", f"{s.mean:,.0f} ± {1.96 * s.se:,.0f}" if s.n > 1 else fmt_int(s.mean),
                  "± is the 95% range of the average itself: it narrows as you record more matches")]
        if row.keys["value"] is not None and "value" not in self._hidden:
            pairs.append(("Value", row.texts["value"], COLUMNS["value"][1]))
        if p is not None:
            pairs += [("vs match average", f"{signed(p.vs_field)} ± {1.96 * p.vs_field_se:,.0f}",
                       "Their score minus the average racer's in the same match"),
                      ("Beat match average", f"{p.hits} of {p.matches}", "")]
        if c.above_team_avg is not None:
            pairs.append(("vs team average", signed(c.above_team_avg), "Against their team's average per member"))
        if c.top_of_team is not None:
            pairs.append(("Team's top scorer", pct(c.top_of_team, 0), "How often they lead their team"))
        if p is not None and p.rating_worth is not None:
            pairs.append(("Rating effect", signed(p.rating_worth),
                          "Points per match their rating adds or costs across the team"))
        if p is not None and round(p.ace_points):
            pairs.append(("Ace bonus", signed(p.ace_points), "Points per match, left out of Value"))
        if len(c.by_team) > 1:
            pairs.append(("By team", "\n".join(f"{t.distance or 'No team'} {fmt_k(t.mean)} ({t.matches})"
                                               for t in c.by_team), "Average in each team (matches)"))
        clear_layout(self.d_grid)
        for r, (caption, value, tip) in enumerate(pairs):
            head, text = label(caption, "muted"), label(value)
            text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            for col, w in enumerate((head, text)):
                w.setToolTip(tip)
                self.d_grid.addWidget(w, r, col)

        clear_layout(self.d_reasons)
        # What the numbers above don't already say
        reasons = [r for r in (p.reasons if p else []) if "match average" not in r[0] and "Rating " not in r[0]]
        for text, sentiment in reasons[:3]:
            tone = theme.SUCCESS if sentiment > 0 else theme.DANGER if sentiment < 0 else theme.MUTED
            mark = "▲" if sentiment > 0 else "▼" if sentiment < 0 else "•"
            line = label(f"<span style='color:{tone}'>{mark}</span>&nbsp; {text}", "muted", wrap=True)
            line.setTextFormat(Qt.RichText)
            self.d_reasons.addWidget(line)
