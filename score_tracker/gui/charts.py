"""The app's drawings: the track with every racer on it, and scores over time."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..analysis import RECENT, rolling_mean
from . import theme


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
