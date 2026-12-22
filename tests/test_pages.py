"""The Analysis and Characters pages: what they show, sort, filter and open."""

import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

from score_tracker.analysis import analyze  # noqa: E402
from score_tracker.config import DISTANCES, Settings  # noqa: E402
from score_tracker.gui.app import ANALYSIS, CHARACTERS, MATCH, ROSTER, MainWindow, _make_app  # noqa: E402
from score_tracker.lineups import Roster  # noqa: E402

NAMES = [f"C{i:02}" for i in range(15)]


def make_data(tmp_path):
    """Two lineups: C00 is retrained and C14 replaced by "New" in the second, which is active."""
    roster = Roster()
    first = roster.new_lineup("One")
    for i, n in enumerate(NAMES):
        first.slots[DISTANCES[i // 3]].append(roster.new_build(n, rating=20000 + 100 * i).id)
    first.aces = [first.slots["Sprint"][1]]
    second = roster.new_lineup("Two", first)
    retrained = roster.new_version(roster.builds[first.slots["Sprint"][0]])
    retrained.rating = 25000
    second.slots["Sprint"][0] = retrained.id
    second.slots["Dirt"][2] = roster.new_build("New").id  # no rating
    roster.legacy_lineup, roster.active = first.id, second.id
    rows = []
    for m, lineup in enumerate((first, first, first, second, second), start=1):
        for i, (d, b) in enumerate(roster.members(lineup)):
            rows.append(dict(match_id=m, timestamp=f"2026-01-0{m} 10:00", character=b.character,
                             score=60000 + 1000 * i + 100 * m * (-1) ** m, distance=d, lineup=lineup.id))
    settings = Settings(roster=tuple(roster.teams(second)), teams=roster.teams(second), data_dir=tmp_path)
    return pd.DataFrame(rows), roster, settings


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = _make_app()  # noqa: F841 (keeps it alive)
    w = MainWindow()
    w.resize(1180, 820)
    df, roster, settings = make_data(tmp_path)

    def load(lineup=""):
        a = analyze(df, settings, roster, lineup=roster.lineup(lineup))
        counts = {l.id: int((df.lineup == l.id).sum() // 15) for l in roster.lineups}
        w.set_filter(roster, lineup, counts)
        w.analysis_page.refresh(a, roster, counts, settings)
        w.characters_page.refresh(a, roster, settings)
        return a

    w.load, w.roster_data = load, roster
    yield w
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # or the next window restyles this one too


def names(page):
    return [r.stats.name for r in page._shown]


def click_heading(page, column):
    page._header_clicked(page._columns.index(column))


def test_best_and_worst_of_each_member(window):
    a = window.load(window.roster_data.legacy_lineup)
    member = next(m for t in a.teams for m in t.members if m.name == "C03")
    assert (member.worst, member.best) == (63000 - 300, 63000 + 200)


def test_all_lineups_start_on_the_active_ones(window):
    page = window.characters_page
    window.load()
    assert page.showing == "active"
    assert len(names(page)) == 15 and "C14" not in names(page) and "New" in names(page)
    assert "C00 (v2)" in names(page) and "C00 (v1)" not in names(page)
    window.load(window.roster_data.legacy_lineup)  # one lineup: everyone in it
    assert page.showing == "" and "C14" in names(page)
    page._set_show("Mile")  # a choice made by hand stays
    window.load()
    assert page.showing == "Mile" and names(page) == ["C05", "C04", "C03"]


def test_search_narrows_the_table_and_says_when_nothing_matches(window):
    page = window.characters_page
    window.load()
    page.search.setText("c0")
    assert all("C0" in n for n in names(page)) and len(names(page)) == 10
    page.search.setText("nobody")
    assert names(page) == [] and page.none.isVisibleTo(page) and not page.detail.isVisibleTo(page)
    page.search.setText("C14")  # only ran in the old lineup
    assert "Try All" in page.none.text()
    page.search.clear()
    assert len(names(page)) == 15 and page.detail.isVisibleTo(page)


def test_sorting_starts_with_the_best_and_keeps_unknown_values_last(window):
    page = window.characters_page
    window.load()
    averages = [r.stats.scores.mean for r in page._shown]
    assert averages == sorted(averages, reverse=True)
    page._set_view("Rating")
    click_heading(page, "rating")
    assert names(page)[0] == "C00 (v2)" and names(page)[-1] == "New"
    click_heading(page, "rating")  # the other way round
    assert names(page)[0] == "C01" and names(page)[-1] == "New"
    page._set_view("Spread")
    assert page._sort == ("average", Qt.DescendingOrder)  # Spread has no rating column
    click_heading(page, "cv")  # steadier is better
    cvs = [r.stats.scores.cv for r in page._shown]
    assert cvs == sorted(cvs)


def test_selection_follows_the_racer_and_fills_the_details(window):
    page = window.characters_page
    window.load()
    assert page._selected == names(page)[0] and page.d_name.text() == page._selected
    page.table.selectRow(4)
    chosen = names(page)[4]
    assert page.d_name.text() == chosen
    click_heading(page, "name")
    assert page._selected == chosen and page.table.currentRow() == names(page).index(chosen)


def test_rating_columns_wait_for_ratings(window, tmp_path):
    page = window.characters_page
    for b in window.roster_data.builds.values():
        b.rating = None
    window.load()
    assert "Rating" not in page.view_tabs.buttons and "value" not in page._columns


def test_clicking_the_track_opens_the_characters_page(window):
    window.load()
    track = window.analysis_page.track
    track.resize(1100, track.sizeHint().height())

    def click(point):
        for kind, buttons in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
            e = QMouseEvent(kind, point, track.mapToGlobal(point), Qt.LeftButton, buttons, Qt.NoModifier)
            (track.mousePressEvent if kind == QEvent.MouseButtonPress else track.mouseReleaseEvent)(e)

    team, lane, rows = next(iter(track._layout()))
    member, rect = rows[1]
    window.show_page(ANALYSIS)
    click(QPointF(rect.center()))
    assert window.pages.currentIndex() == CHARACTERS
    assert window.characters_page._selected.split(" (")[0] == member.name
    window.show_page(ANALYSIS)
    click(QPointF(track.LEFT + 5, lane.center().y()))
    assert window.pages.currentIndex() == CHARACTERS and window.characters_page.showing == team.distance


def test_opening_a_racer_prefers_the_active_version_and_clears_filters(window):
    page = window.characters_page
    window.load()
    page._set_show("Dirt")
    page.search.setText("New")
    page.show_racer("C00", "Sprint")
    assert page._selected == "C00 (v2)" and page.showing == "" and page.search.text() == ""
    page.show_racer("C14", "Dirt")
    assert page._selected == "C14"


def test_short_lists_and_empty_pages(window):
    page = window.analysis_page
    window.load()
    assert page.picks.isVisibleTo(page) and page.top_list.count() == page.replace_list.count() == 3
    assert not page.table.isVisibleTo(page)  # closed until its title is clicked
    page.matches_section.button.click()
    assert page.table.isVisibleTo(page) and page.table.rowCount() == 5
    page.refresh(None)
    window.characters_page.refresh(None)
    assert page.empty.isVisibleTo(page) and not page.hero.isVisibleTo(page)
    assert not window.characters_page.body.isVisibleTo(window.characters_page)


def test_a_small_window_trades_the_team_column_for_team_colours(window):
    page = window.characters_page
    window.load()
    window.show_page(CHARACTERS)
    window.show()
    assert "team" in page._columns
    window.resize(900, 600)
    QCoreApplication.processEvents()
    assert "team" not in page._columns and page._columns[0] == "name"
    hh = page.table.horizontalHeader()
    for view in ("Overview", "Spread", "Ranking", "Rating"):
        page._set_view(view)
        headings = [page.table.horizontalHeaderItem(i).text() for i in range(hh.count())]
        assert all(hh.sectionSize(i) > hh.fontMetrics().horizontalAdvance(h) for i, h in enumerate(headings))
    window.resize(1180, 820)
    QCoreApplication.processEvents()
    assert "team" in page._columns


def test_the_top_bar_shows_the_lineup_the_page_is_about(window):
    window.load()
    seen = {}
    for page in (MATCH, ANALYSIS, CHARACTERS, ROSTER):
        window.show_page(page)
        seen[page] = (window.match_page.lineup_tool.isVisibleTo(window), window.filter_box.isVisibleTo(window))
    assert seen == {MATCH: (True, False), ANALYSIS: (False, True), CHARACTERS: (False, True), ROSTER: (False, False)}
