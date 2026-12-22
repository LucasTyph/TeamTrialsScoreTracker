"""The app's drawings: the track with every racer on it, and scores over time."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..analysis import RECENT, rolling_mean
from . import theme
from .formats import fmt_k, signed


def display_font(size) -> QFont:
    font = QFont()
    font.setFamilies(theme.DISPLAY_FAMILIES)
    font.setPointSizeF(size)
    return font


def body_font(size) -> QFont:
    font = QFont()
    font.setFamilies(theme.BODY_FAMILIES)
    font.setPointSizeF(size)
    return font


def score_range(lows, highs, step=10_000) -> tuple[float, float]:
    """An axis from just below the lowest to just above the highest score."""
    lo, hi = min(lows), max(highs)
    pad = max(hi - lo, step) * 0.04
    return lo - pad, hi + pad


def draw_reach(p: QPainter, y, worst, mean, best, color, width=8.0):
    """A racer's trail: from their worst score up to their average, then dots to their best."""
    if mean > worst:
        trail = QLinearGradient(worst, 0, mean, 0)
        faded = QColor(theme.TEXT)
        faded.setAlphaF(0.10)
        trail.setColorAt(0, faded)
        trail.setColorAt(1, QColor(color))
        p.setPen(Qt.NoPen)
        p.setBrush(trail)
        p.drawRoundedRect(QRectF(worst, y - width / 2, mean - worst, width), width / 2, width / 2)
    if best > mean:
        dots = QPen(QColor(theme.TEXT), 2, Qt.CustomDashLine, Qt.RoundCap)
        dots.setDashPattern([0.01, 2.5])
        p.setPen(dots)
        p.drawLine(QPointF(mean, y), QPointF(best, y))
        p.setPen(QPen(QColor(theme.TEXT), 2))
        p.drawLine(QPointF(best, y - width * 0.75), QPointF(best, y + width * 0.75))


def draw_star(p: QPainter, x, y, color=theme.ACCENT, radius=6.0):
    """An ace's star, centred on (x, y). Drawn, since the font's ★ sits off the text's line."""
    points = []
    for i in range(10):
        r, a = radius if i % 2 == 0 else radius * 0.42, math.pi * (i / 5 - 0.5)
        points.append(QPointF(x + r * math.cos(a), y + r * math.sin(a)))
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF(points))
    p.restore()


def draw_post(p: QPainter, x, top, bottom, width=4.0, band=8):
    """The winning post, banded red and white: the average racer."""
    y, white = top, True
    while y < bottom:
        h = min(band, bottom - y)
        p.fillRect(QRectF(x - width / 2, y, width, h), QColor("#FFFFFF" if white else theme.POST))
        y += h
        white = not white


class TrackWidget(QWidget):
    """Every team is a lane, and each racer stands at their average score.

    Hover a racer or team for the exact numbers; click to open them.
    """

    racer_clicked = Signal(str, str)  # character, team
    team_clicked = Signal(str)  # team

    GATE = 272  # width of the names beside the lanes
    TEAM = 128  # ... of which the team's name
    LEFT = 28
    ROW = 30
    PAD = 7
    RAIL = 3
    AXIS = 32
    STRIPE = 64

    def __init__(self):
        super().__init__()
        self.lanes = []  # (TeamStats, members shown)
        self.field = None  # the average racer's score
        self.aces = set()
        self.lo, self.hi = 0.0, 1.0
        self._hover = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(700)

    def set_data(self, teams, field, aces=()):
        """``teams``: TeamStats. ``field``: the average racer. ``aces``: (character, team) pairs."""
        self.lanes = []
        for t in sorted(teams, key=lambda t: t.rank):
            members = [m for m in t.members if m.current]
            if members:
                self.lanes.append((t, members))
        self.field = field
        self.aces = set(aces)
        shown = [m for _, members in self.lanes for m in members]
        if shown:
            self.lo, self.hi = score_range([m.worst for m in shown], [m.best for m in shown])
        self._hover = None
        self.setFixedHeight(max(self.sizeHint().height(), 1))
        names = "; ".join(f"{t.distance}: " + ", ".join(f"{m.name} {m.mean:,.0f}" for m in members)
                          for t, members in self.lanes)
        self.setAccessibleName(f"Average score of each racer by team. {names}")
        self.update()

    def sizeHint(self):
        if not self.lanes:
            return QSize(900, 0)
        rows = sum(self._lane_height(members) + self.RAIL for _, members in self.lanes)
        return QSize(900, rows + self.RAIL + self.AXIS)

    def _lane_height(self, members):
        return len(members) * self.ROW + 2 * self.PAD

    def _x(self, score):
        left, right = self.GATE + 34, self.width() - 34
        return left + (right - left) * (score - self.lo) / ((self.hi - self.lo) or 1)

    def _layout(self):
        """(team, lane rectangle, [(member, row rectangle)]) for every lane."""
        y = 0
        for t, members in self.lanes:
            y += self.RAIL
            h = self._lane_height(members)
            rows = [(m, QRectF(self.TEAM, y + self.PAD + i * self.ROW, self.width() - self.TEAM, self.ROW))
                    for i, m in enumerate(members)]
            yield t, QRectF(0, y, self.width(), h), rows
            y += h

    def hit(self, pos):
        """(team, member or None) at a point, or None outside the lanes."""
        for t, lane, rows in self._layout():
            if lane.contains(pos):
                return t, next((m for m, r in rows if r.contains(pos)), None)
        return None

    # --- mouse ---------------------------------------------------------------

    def mouseMoveEvent(self, event):
        hit = self.hit(event.position())
        if hit != self._hover:
            self._hover = hit
            self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            self.update()
            QToolTip.hideText()
        if hit:
            QToolTip.showText(event.globalPosition().toPoint(), self.tip(*hit), self)

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        hit = self.hit(event.position()) if event.button() == Qt.LeftButton else None
        if hit is None:
            return
        team, member = hit
        if member is None:
            self.team_clicked.emit(team.distance)
        else:
            self.racer_clicked.emit(member.name, team.distance)

    @staticmethod
    def tip(t, m) -> str:
        if m is None:
            s = t.totals
            return (f"{t.distance} team: #{t.rank}\nAverage {s.mean:,.0f} ({t.share_of_match:.1%} of the match)\n"
                    f"Best {s.best:,.0f}, worst {s.worst:,.0f}\n{s.n} matches, CV {s.cv:.1%}")
        return (f"{m.name}\nAverage {m.mean:,.0f} ({m.share:.1%} of the team)\n"
                f"Best {m.best:,.0f}, worst {m.worst:,.0f}\n{m.matches} matches")

    # --- drawing ---------------------------------------------------------------

    def paintEvent(self, event):
        if not self.lanes:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        chalk, ink = QColor(theme.TEXT), QColor(theme.INK)
        bottom = 0
        for t, lane, rows in self._layout():
            color = QColor(theme.distance_color(t.distance))
            p.fillRect(QRectF(0, lane.top() - self.RAIL, self.width(), self.RAIL), chalk)
            light, dark = theme.ground(t.distance)
            x, i = self.GATE, 0
            while x < self.width():
                p.fillRect(QRectF(x, lane.top(), min(self.STRIPE, self.width() - x), lane.height()),
                           QColor(dark if i % 2 else light))
                x += self.STRIPE
                i += 1
            hover_team = self._hover is not None and self._hover[0] is t
            hovered = self._hover[1] if hover_team else None
            if hover_team and hovered is None:
                p.fillRect(QRectF(0, lane.top(), self.TEAM, lane.height()), QColor(theme.SURFACE_2))

            # The team, beside its lane
            middle = lane.center().y()
            p.setPen(color)
            p.setFont(display_font(17))
            p.drawText(QRectF(self.LEFT, middle - 26, self.TEAM - self.LEFT, 28), Qt.AlignLeft | Qt.AlignBottom,
                       t.distance)
            p.setPen(QColor(theme.MUTED))
            p.setFont(body_font(10))
            p.drawText(QRectF(self.LEFT, middle + 3, self.TEAM - self.LEFT, 20), Qt.AlignLeft | Qt.AlignTop,
                       f"{t.totals.mean / 1000:.0f}k")
            for m, r in rows:
                if m is hovered:
                    glow = QColor(theme.TEXT)
                    glow.setAlphaF(0.12)
                    p.fillRect(r, glow)
            bottom = lane.bottom()

        if self.field is not None:
            draw_post(p, self._x(self.field), self.RAIL, bottom)

        for t, lane, rows in self._layout():
            color = QColor(theme.distance_color(t.distance))
            for m, r in rows:
                y = r.center().y()
                p.setPen(chalk)
                name_font = body_font(10.5)
                p.setFont(name_font)
                room = self.GATE - self.TEAM - 26
                name = QFontMetricsF(name_font).elidedText(m.name, Qt.ElideRight, room)
                p.drawText(QRectF(self.TEAM, r.top(), room, r.height()), Qt.AlignLeft | Qt.AlignVCenter, name)
                if (m.name, t.distance) in self.aces:
                    draw_star(p, self.TEAM + QFontMetricsF(name_font).horizontalAdvance(name) + 12, y)
                mean = self._x(m.mean)
                draw_reach(p, y, self._x(m.worst), mean, self._x(m.best), color)
                bib = QRectF(mean - 19, y - 12, 38, 24)
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawRoundedRect(bib, 12, 12)
                p.setPen(ink)
                p.setFont(display_font(12.5))
                p.drawText(bib, Qt.AlignCenter, f"{m.mean / 1000:.0f}")
        p.fillRect(QRectF(0, bottom, self.width(), self.RAIL), chalk)
        self._draw_axis(p, bottom + self.RAIL)
        p.end()

    def _draw_axis(self, p, top):
        row = QRectF(0, top + 4, 0, self.AXIS - 8)
        font = body_font(9.5)
        p.setFont(font)
        fm = QFontMetricsF(font)
        taken = None
        if self.field is not None:
            text = f"Average racer {self.field / 1000:.0f}k"
            w = fm.horizontalAdvance(text) + 24
            x = max(self.GATE, min(self.width() - w, self._x(self.field) - w / 2))
            taken = (x, x + w)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(x, row.top(), w, row.height()), Qt.AlignCenter, text)
        p.setPen(QColor(theme.FAINT))
        step = 10_000
        while (self.hi - self.lo) / step > 9:
            step *= 2
        v = math.ceil(self.lo / step) * step
        while v <= self.hi:
            x = self._x(v)
            if taken is None or x + 20 < taken[0] or x - 20 > taken[1]:
                p.drawText(QRectF(x - 30, row.top(), 60, row.height()), Qt.AlignCenter, f"{v / 1000:.0f}k")
            v += step

        # How to read a lane, in the space under the names
        y = row.center().y()
        x = float(self.LEFT)
        for word in ("worst", None, "best"):
            if word:
                p.setPen(QColor(theme.FAINT))
                w = fm.horizontalAdvance(word)
                p.drawText(QRectF(x, row.top(), w + 2, row.height()), Qt.AlignLeft | Qt.AlignVCenter, word)
                x += w + 8
                continue
            draw_reach(p, y, x, x + 46, x + 92, theme.FAINT, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.FAINT))
            p.drawRoundedRect(QRectF(x + 37, y - 6, 18, 12), 6, 6)
            x += 100


def ordinal(n) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ticks(lo, hi) -> list[float]:
    """Two to four round values between ``lo`` and ``hi`` for an axis."""
    span = (hi - lo) or 1
    size = 10 ** math.floor(math.log10(span))
    step = next(s for s in (size / 5, size / 2, size, size * 2, size * 5) if span / s <= 4)
    return [step * i for i in range(math.ceil(lo / step), math.floor(hi / step) + 1)]


def name_lines(name, fm, width) -> list[str]:
    """A lineup's name on at most two lines. The end is what tells names apart, so the start is cut first."""
    words = name.split()
    for start in range(len(words)):
        rest = words[start:]
        mark = "…" if start else ""
        for cut in range(len(rest), 0, -1):
            lines = [mark + " ".join(rest[:cut])] + ([" ".join(rest[cut:])] if cut < len(rest) else [])
            if all(fm.horizontalAdvance(line) <= width for line in lines):
                return lines
    return [fm.elidedText(name, Qt.ElideMiddle, width)]


class MatchesChart(QWidget):
    """Match totals. With several lineups: each one's average, so you can see whether they're getting better.
    With one: every match above or below its average.
    """

    lineup_clicked = Signal(str)  # lineup id

    TOP = 24  # room for the title
    COLUMN = 54  # the least a lineup needs for its label
    AXIS = 48  # room for the scale's labels
    END = 58  # room for "average" at the end of its line

    def __init__(self, height=184):
        super().__init__()
        self.lineups = []  # LineupTotals. Empty: one lineup's matches
        self.active = ""
        self.totals, self.dates, self.average = [], [], 0.0
        self._hover = None
        self.setFixedHeight(height)
        self.setMinimumWidth(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)

    def set_lineups(self, lineups, active=""):
        self.lineups, self.active, self._hover = list(lineups), active, None
        self.setAccessibleName("Average match total of each lineup: "
                               + ", ".join(f"{l.name} {l.mean:,.0f}" for l in self.lineups))
        self.update()

    def set_matches(self, totals, dates, average):
        self.lineups, self._hover = [], None
        self.totals, self.dates, self.average = list(totals), list(dates), average
        self.setAccessibleName(f"{len(self.totals)} matches, average {average:,.0f}, best {max(self.totals):,.0f}, "
                               f"worst {min(self.totals):,.0f}")
        self.update()

    # --- geometry --------------------------------------------------------------

    def shown_lineups(self) -> list:
        """The latest ones, as many as there's room for."""
        return self.lineups[-max(int(self.width() // self.COLUMN), 1):]

    def _scale(self, values, top, bottom):
        lo, hi = min(values), max(values)
        short = max(abs(hi) * 0.04, 1) - (hi - lo)  # don't blow tiny differences up to the full height
        if short > 0:
            lo, hi = lo - short / 2, hi + short / 2
        return lo, hi, lambda v: bottom - (bottom - top) * (v - lo) / (hi - lo)

    def _match_x(self, i) -> float:
        room = self.width() - self.AXIS - self.END
        return self.AXIS + min(room / len(self.totals), 90) * (i + 0.5)

    def hit(self, x) -> int | None:
        """The index of the lineup or match at ``x``."""
        if self.lineups:
            shown = self.shown_lineups()
            i = int(x // (self.width() / len(shown)))
            return i if 0 <= i < len(shown) else None
        if not self.totals:
            return None
        return min(range(len(self.totals)), key=lambda i: abs(self._match_x(i) - x))

    def tip(self, i) -> str:
        if self.lineups:
            l = self.shown_lineups()[i]
            before = self.lineups.index(l) - 1
            n = len(l.totals)
            text = f"{l.name}\nAverage {l.mean:,.0f} over {n} match{'es' if n != 1 else ''}"
            if before >= 0:
                old = self.lineups[before]
                text += f"\n{signed(l.mean - old.mean)} vs {old.name}"
            return text + f"\nBest {max(l.totals):,}, worst {min(l.totals):,}\nClick to see its matches"
        v = self.totals[i]
        place = 1 + sum(t > v for t in self.totals)
        return (f"{v:,}\n{signed(v - self.average)} vs the average\n"
                f"{ordinal(place) + ' best' if place > 1 else 'Best'} of {len(self.totals)}\n"
                f"{self.dates[i]:%a %b %d, %H:%M}")

    # --- mouse -------------------------------------------------------------------

    def mouseMoveEvent(self, event):
        i = self.hit(event.position().x())
        if i != self._hover:
            self._hover = i
            self.setCursor(Qt.PointingHandCursor if self.lineups and i is not None else Qt.ArrowCursor)
            self.update()
        if i is not None:
            QToolTip.showText(event.globalPosition().toPoint(), self.tip(i), self)

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        if self.lineups and event.button() == Qt.LeftButton:
            i = self.hit(event.position().x())
            if i is not None:
                self.lineup_clicked.emit(self.shown_lineups()[i].id)

    # --- drawing -------------------------------------------------------------------

    def paintEvent(self, event):
        if not (self.lineups or self.totals):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.lineups:
            self._paint_lineups(p)
        else:
            self._paint_matches(p)
        p.end()

    def _title(self, p, text):
        p.setFont(body_font(10))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignLeft | Qt.AlignVCenter, text)

    @staticmethod
    def _text(p, x, baseline, text, font, color):
        """Text centred on ``x``, with a rim in the page's colour to stay readable over dots and lines."""
        path = QPainterPath()
        path.addText(x - QFontMetricsF(font).horizontalAdvance(text) / 2, baseline, font, text)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(theme.BG), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.fillPath(path, QColor(color))

    @staticmethod
    def _dot(p, point, radius, color):
        """A dot with a rim in the page's colour, so it stands clear of lines and other dots."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.BG))
        p.drawEllipse(point, radius + 2, radius + 2)
        p.setBrush(QColor(color))
        p.drawEllipse(point, radius, radius)

    def _paint_lineups(self, p):
        shown = self.shown_lineups()
        hidden = len(self.lineups) - len(shown)
        self._title(p, (f"Average of your last {len(shown)} lineups" if hidden else "Average of each lineup")
                    + ", with every match behind it")
        column = self.width() / len(shown)
        bottom = self.height() - 34
        _, _, y = self._scale([t for l in shown for t in l.totals], self.TOP + 8, bottom - 6)
        centers = [column * (i + 0.5) for i in range(len(shown))]
        if self._hover is not None and self._hover < len(shown):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(QRectF(column * self._hover, self.TOP - 2, column, self.height() - self.TOP + 2), 8, 8)

        # Every match, faint: how many there are and how far they spread
        p.setPen(Qt.NoPen)
        faint = QColor(theme.FAINT)
        faint.setAlphaF(0.38)
        p.setBrush(faint)
        for l, x in zip(shown, centers):
            n = len(l.totals)
            for i, t in enumerate(l.totals):
                p.drawEllipse(QPointF(x + column * 0.66 * (i / (n - 1) - 0.5 if n > 1 else 0), y(t)), 2.4, 2.4)

        points = [QPointF(x, y(l.mean)) for l, x in zip(shown, centers)]
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(theme.TEXT), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(QPolygonF(points))
        small = body_font(9)
        fm = QFontMetricsF(small)
        for l, point in zip(shown, points):
            now = l.id == self.active
            self._dot(p, point, 6 if now else 4.5, theme.ACCENT if now else theme.TEXT)
            self._text(p, point.x(), point.y() - 13, fmt_k(l.mean), display_font(12.5 if now else 11),
                       theme.TEXT if now else theme.MUTED)
            p.setFont(small)
            p.setPen(QColor(theme.TEXT if now else theme.FAINT))
            for i, line in enumerate(name_lines(l.name, fm, column - 6)):
                p.drawText(QRectF(point.x() - column / 2, bottom + 4 + 14 * i, column, 14), Qt.AlignCenter, line)

    def _paint_matches(self, p):
        self._title(p, "Every match, above or below the average")
        top, bottom = self.TOP + 18, self.height() - 38
        lo, hi, y = self._scale([*self.totals, self.average], top, bottom)
        right = self.width() - self.END
        small = body_font(9)

        # The scale
        p.setFont(small)
        for v in ticks(lo, hi):
            p.setPen(QPen(QColor(theme.SURFACE_2), 1))
            p.drawLine(QPointF(self.AXIS - 6, y(v)), QPointF(right, y(v)))
            p.setPen(QColor(theme.FAINT))
            text = f"{v / 1e6:.2f}M" if hi >= 1e6 else f"{v / 1e3:,.0f}k"
            p.drawText(QRectF(0, y(v) - 9, self.AXIS - 12, 18), Qt.AlignRight | Qt.AlignVCenter, text)

        base = y(self.average)
        below = theme.dim(theme.TEXT, 0.62)
        width = 2.5 if len(self.totals) <= 80 else 1.5
        points = [QPointF(self._match_x(i), y(t)) for i, t in enumerate(self.totals)]
        for i, (t, point) in enumerate(zip(self.totals, points)):
            color = theme.ACCENT if i == self._hover else theme.TEXT if t >= self.average else below
            p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(QPointF(point.x(), base), point)
        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(self.AXIS - 6, base), QPointF(right, base))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(right + 6, base - 9, self.END - 6, 18), Qt.AlignLeft | Qt.AlignVCenter, "average")
        for i, (t, point) in enumerate(zip(self.totals, points)):
            color = theme.ACCENT if i == self._hover else theme.TEXT if t >= self.average else below
            self._dot(p, point, 4 if len(self.totals) <= 80 else 2.5, color)

        if len(self.totals) > 1:
            font = display_font(11)
            fm = QFontMetricsF(font)
            for pick, name, dy in ((max, "Best", -10), (min, "Worst", 19)):
                i = self.totals.index(pick(self.totals))
                text = f"{name} {fmt_k(self.totals[i])}"
                half = fm.horizontalAdvance(text) / 2
                x = max(half, min(self.width() - half, points[i].x()))
                self._text(p, x, points[i].y() + dy, text, font, theme.TEXT)

        # Each day, under its first match
        p.setFont(small)
        p.setPen(QColor(theme.FAINT))
        fm = QFontMetricsF(small)
        free = 0.0
        for i, day in enumerate(self.dates):
            if i and day.date() == self.dates[i - 1].date():
                continue
            text = f"{day:%b %d}"
            x = self._match_x(i) - 6
            if x >= free:
                p.drawText(QRectF(x, self.height() - 16, 80, 16), Qt.AlignLeft | Qt.AlignVCenter, text)
                free = x + fm.horizontalAdvance(text) + 14


class HistoryChart(QWidget):
    """Scores in match order: a dot each, a rolling average and the overall average.

    Evenly spaced by match, so an evening with many matches doesn't bunch up.
    Hover a dot for its date and score.
    """

    def __init__(self, height=130, extremes=True):
        super().__init__()
        self.values, self.dates, self.roll = [], [], []
        self.average = None
        self.color = theme.TEXT
        self.extremes = extremes  # write the best and worst score next to their dots
        self._hover = None
        self.setMinimumHeight(height)
        self.setMinimumWidth(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)

    def set_data(self, values, dates, average, color=theme.TEXT, window=RECENT):
        self.values, self.dates, self.average, self.color = list(values), list(dates), average, color
        self.roll = rolling_mean(self.values, window)
        self._hover = None
        if self.values:
            self.setAccessibleName(f"{len(self.values)} scores, average {average:,.0f}, best {max(self.values):,.0f}, "
                                   f"worst {min(self.values):,.0f}")
        self.update()

    def points(self) -> list[QPointF]:
        n = len(self.values)
        lo, hi = min(self.values), max(self.values)
        margin = 24 if self.extremes else 8
        top, bottom = margin, self.height() - margin - 18
        left, right = 10, self.width() - 10
        self._y = lambda v: bottom - (bottom - top) * (v - lo) / ((hi - lo) or 1) if hi > lo else (top + bottom) / 2
        return [QPointF(left + (right - left) * (i / (n - 1) if n > 1 else 0.5), self._y(v))
                for i, v in enumerate(self.values)]

    def mouseMoveEvent(self, event):
        if not self.values:
            return
        points = self.points()
        x = event.position().x()
        i = min(range(len(points)), key=lambda i: abs(points[i].x() - x))
        if i != self._hover:
            self._hover = i
            self.update()
        when = self.dates[i]
        QToolTip.showText(event.globalPosition().toPoint(), f"{self.values[i]:,.0f}\n{when:%a %b %d, %H:%M}", self)

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def paintEvent(self, event):
        if not self.values:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        points = self.points()
        if self.average is not None:
            pen = QPen(QColor(theme.FAINT), 1.2, Qt.DashLine)
            p.setPen(pen)
            y = self._y(self.average)
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))
        color = QColor(self.color)
        many = len(points) > 60
        p.setPen(Qt.NoPen)
        for i, pt in enumerate(points):
            dot = QColor(color)
            dot.setAlphaF(1.0 if i == self._hover or not many else 0.55)
            p.setBrush(dot)
            r = 5.5 if i == self._hover else 3.0 if many else 3.8
            p.drawEllipse(pt, r, r)
        if len(points) > 2:
            line = QPainterPath(QPointF(points[0].x(), self._y(self.roll[0])))
            for pt, r in zip(points[1:], self.roll[1:]):
                line.lineTo(pt.x(), self._y(r))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(theme.ACCENT), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(line)

        if self.extremes and len(points) > 1:
            font = display_font(11.5)
            p.setFont(font)
            fm = QFontMetricsF(font)
            for pick, above in ((max, True), (min, False)):
                i = self.values.index(pick(self.values))
                text = f"{'Best' if above else 'Worst'} {self.values[i]:,.0f}"
                w = fm.horizontalAdvance(text) + 2
                x = max(0.0, min(self.width() - w, points[i].x() - w / 2))
                y = points[i].y() - 24 if above else points[i].y() + 6
                p.setPen(QColor(theme.TEXT))
                p.drawText(QRectF(x, y, w, 18), Qt.AlignCenter, text)

        p.setFont(body_font(9))
        p.setPen(QColor(theme.FAINT))
        row = QRectF(0, self.height() - 16, self.width(), 16)
        p.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, f"{self.dates[0]:%b %d}")
        if len(self.dates) > 1:
            p.drawText(row, Qt.AlignRight | Qt.AlignVCenter, f"{self.dates[-1]:%b %d}")
        p.end()
