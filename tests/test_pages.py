"""The Analysis and Characters pages: what they show, sort, filter and open."""

import time

import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFontMetricsF, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from score_tracker.analysis import LineupTotals, analyze, lineup_totals  # noqa: E402
from score_tracker.config import DISTANCES, Settings  # noqa: E402
from score_tracker.gui import theme  # noqa: E402
from score_tracker.gui.app import ANALYSIS, CHARACTERS, MATCH, ROSTER, MainWindow, _make_app  # noqa: E402
from score_tracker.gui.charts import MatchesChart, body_font, name_lines, ticks  # noqa: E402
from score_tracker.gui.formats import fmt_k  # noqa: E402
from score_tracker.lineups import Roster  # noqa: E402
from score_tracker.pipeline import MatchAccumulator, RowResult  # noqa: E402
from score_tracker.profiles import profiles, strongest  # noqa: E402
from score_tracker.session import SavedMatch  # noqa: E402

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


def _wait(condition, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not condition():
        QCoreApplication.processEvents()
        time.sleep(0.002)
    return condition()


def test_short_lists_show_value_rating_and_average(window):
    page = window.analysis_page
    window.load()
    first = page.top_list.itemAt(0).widget()
    p = strongest(profiles(page._analysis))[0]
    texts = [w.text() for w in first.findChildren(QLabel)]
    assert texts[-3:] == [fmt_k(p.value), fmt_k(p.rating), fmt_k(p.mean)]
    assert all(h.isVisibleTo(page) for h in page.pick_headings[0].values())
    for b in window.roster_data.builds.values():
        b.rating = None
    window.load()  # nothing but the average to show
    assert [w.text() for w in page.top_list.itemAt(0).widget().findChildren(QLabel)][-1].endswith("k")
    assert [k for k, h in page.pick_headings[0].items() if h.isVisibleTo(page)] == ["mean"]


def test_sections_slide_open_and_shut(window, monkeypatch):
    monkeypatch.setattr("score_tracker.gui.widgets.animations_on", lambda: True)
    window.load()
    window.show_page(ANALYSIS)
    window.show()
    section = window.analysis_page.matches_section
    for on in (True, False, True):  # the later runs start from where the last one ended
        heights = []
        section.animation.valueChanged.connect(heights.append)
        section.button.click()
        assert _wait(lambda: section.animation.state() == section.animation.State.Stopped)
        section.animation.valueChanged.disconnect(heights.append)
        assert len(heights) > 3 and heights == sorted(heights, reverse=not on)
        assert section.clip.isVisible() == on and section.button.turn == float(on)
    assert section.clip.maximumHeight() > 100_000  # free to follow its content again
    section.button.click()
    assert _wait(lambda: 0 < section.clip.height() < section._full)
    section.button.click()  # changed their mind halfway
    assert _wait(lambda: section.animation.state() == section.animation.State.Stopped)
    assert section.clip.isVisible() and section.button.turn == 1.0


def test_sections_open_at_once_when_windows_animations_are_off(window, monkeypatch):
    monkeypatch.setattr("score_tracker.gui.widgets.animations_on", lambda: False)
    window.load()
    window.show_page(ANALYSIS)
    window.show()
    section = window.analysis_page.matches_section
    section.button.click()
    assert section.clip.isVisible() and section.animation.state() == section.animation.State.Stopped


def test_inactive_characters_are_marked_when_both_are_listed(window):
    page = window.characters_page
    window.load()
    assert not page._marked and page.table.item(0, 0).icon().isNull()  # only active ones
    page._set_show("")
    assert page._marked and {n for n in names(page) if page.is_dimmed(page.stats_at(names(page).index(n)))} == \
        {"C00 (v1)", "C14"}
    old, new = (page.table.item(names(page).index(n), 0) for n in ("C00 (v1)", "C00 (v2)"))
    assert old.foreground().color() != new.foreground().color() and not old.icon().isNull()
    assert old.toolTip() == "Not active: your lineup has C00 (v2)"
    assert "15&nbsp;active" in page.count.text() and "2&nbsp;not" in page.count.text()
    page._set_show("Mile")  # nobody left that team
    assert not page._marked
    page.show_racer("C14")
    assert page.d_inactive.text() == "Not in your active lineup"


def test_faded_colours_stay_between_the_colour_and_the_page():
    assert theme.dim("#FFFFFF", 1.0) == "#FFFFFF" and theme.dim("#FFFFFF", 0.0) == theme.BG
    assert theme.dim(theme.TEXT) not in (theme.TEXT, theme.BG)


def test_roster_adds_up_the_team_rating_and_keeps_names_from_the_settings_file(window, tmp_path):
    page, roster = window.roster_page, window.roster_data
    teams = roster.teams(roster.active_lineup)
    settings = Settings(roster=(*teams, "Benched"), teams=teams, data_dir=tmp_path)
    page.load(settings, roster)
    rated = [b.rating for _, b in roster.members(roster.active_lineup) if b.rating]
    total = sum(rated) * 15 / 14  # New has no rating, so counts as the average
    assert page.total.text() == f"{total:,.0f}" and page.total_note.text().startswith("14 of 15 rated")
    page.slots["Dirt"][2].rating.setText("20000")
    assert page.total.text() == f"{sum(rated) + 20000:,.0f}" and page.total_note.text() == ""
    saved = page._collect()[1]
    assert "Benched" in saved.roster
    page.apply_detected([("Extra Racer", "Dirt")])  # that team is full
    assert "Couldn't place: Extra Racer" in page.status.text()
    assert "Extra Racer" not in page._collect()[1].roster


def test_the_graph_compares_lineups_and_opens_the_one_clicked(window):
    a = window.load()
    roster, chart = window.roster_data, window.analysis_page.chart
    first, second = lineup_totals(a, roster)
    assert (first.name, len(first.totals), second.name, len(second.totals)) == ("One", 3, "Two", 2)
    assert [l.id for l in chart.lineups] == [first.id, second.id] and chart.active == second.id
    assert not window.analysis_page.gain.isVisibleTo(window.analysis_page)
    assert "vs One" in chart.tip(1) and "vs" not in chart.tip(0)

    opened = []
    window.lineup_filter_changed.connect(opened.append)
    chart.resize(600, 184)
    for x, button in ((150, Qt.RightButton), (150, Qt.LeftButton), (450, Qt.LeftButton)):
        chart.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, QPointF(x, 90), QPointF(x, 90), button, button,
                                            Qt.NoModifier))
    assert opened == [first.id, second.id]


def test_one_lineup_shows_its_matches_and_its_gain(window):
    page, roster = window.analysis_page, window.roster_data
    a = window.load(roster.active)
    assert not page.chart.lineups and page.chart.totals == [m.total for m in a.complete_matches]
    old, new = lineup_totals(a, roster)  # also knows the lineups that are filtered out
    assert page.gain.isVisibleTo(page) and "vs One" in page.gain.text()
    assert fmt_k(abs(new.mean - old.mean)) in page.gain.text()
    assert page.chart.tip(0).startswith(f"{page.chart.totals[0]:,}\n") and "of 2" in page.chart.tip(0)
    window.load(roster.legacy_lineup)  # nothing came before the first one
    assert not page.gain.isVisibleTo(page)


def test_the_graph_copes_with_any_number_of_matches_and_lineups(window):
    when = pd.Timestamp("2026-01-01 10:00").to_pydatetime()
    chart = MatchesChart()
    chart.resize(560, 184)
    for totals in ([1_000_000], [1_000_000] * 3, list(range(900_000, 1_100_000, 500))):
        chart.set_matches(totals, [when] * len(totals), sum(totals) / len(totals))
        assert not chart.grab().isNull()
        assert chart.hit(0) == 0 and chart.hit(560) == len(totals) - 1
    lineups = [LineupTotals(str(i), f"Lineup {i}", [1_000_000 + i], when, when) for i in range(30)]
    chart.set_lineups(lineups, "29")
    assert not chart.grab().isNull()
    assert len(chart.shown_lineups()) == 10 and chart.shown_lineups()[-1].id == "29"
    assert "vs Lineup 19" in chart.tip(0)  # the one before it, though it isn't drawn


def test_graph_labels(window):
    for lo, hi in ((980_000, 1_020_000), (907_153, 1_086_947), (0, 7), (1_000_000, 2_000_000)):
        found = ticks(lo, hi)
        assert 1 <= len(found) <= 5 and all(lo <= t <= hi for t in found)
    fm = QFontMetricsF(body_font(9))
    wide = fm.horizontalAdvance("Masters 1.8") + 1
    assert name_lines("Grand Masters 1.8", fm, wide) == ["Grand", "Masters 1.8"]
    assert name_lines("Grand Masters 1.8", fm, fm.horizontalAdvance("…1.8") + 1) == ["…1.8"]
    assert len(name_lines("Unbreakablyverylongname", fm, 40)) == 1


def test_the_post_counts_the_characters_found(window, tmp_path):
    _, roster, settings = make_data(tmp_path)
    page, post, names_ = window.match_page, window.match_page.post, list(settings.roster)
    acc = MatchAccumulator(settings)

    def shown():
        return post.number.text(), post.of_total.text(), post.state.text(), post.progress.found

    page.refresh(settings, acc, roster=roster)
    assert shown() == ("0", "of 15", "found", 0) and not post.toolTip()
    acc.scores.update({n: 70000 + i for i, n in enumerate(names_[:13])})
    page.refresh(settings, acc, roster=roster)
    assert shown() == ("13", "of 15", "found", 13)
    assert post.toolTip() == f"Still to find: {names_[13]}, {names_[14]}"
    page.refresh(settings, acc, busy=True, roster=roster)
    assert shown() == ("13", "of 15", "reading…", 13)

    # A finished match stays on the post until the next one starts
    empty = MatchAccumulator(settings)
    saved = SavedMatch({n: 70000 for n in names_}, {}, True, [])
    page.refresh(settings, empty, last_saved=saved, roster=roster)
    assert shown() == ("15", "of 15", "saved", 15)
    page.refresh(settings, empty, last_saved=SavedMatch({names_[0]: 70000}, {}, False, []), roster=roster)
    assert shown() == ("1", "of 15", "saved", 1)
    page.refresh(settings, empty, busy=True, last_saved=saved, roster=roster)
    assert shown() == ("0", "of 15", "reading…", 0)
    page.refresh(settings, acc, last_saved=saved, roster=roster)
    assert shown()[:3] == ("13", "of 15", "found")

    nobody = Settings(roster=(), teams={}, data_dir=tmp_path)
    page.refresh(nobody, MatchAccumulator(nobody))
    assert not post.isVisibleTo(page) and page.setup.isVisibleTo(page)


def test_the_post_stays_at_the_right_edge_and_nothing_covers_it(window, tmp_path):
    _, roster, settings = make_data(tmp_path)
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    window.show_page(MATCH)
    page = window.match_page
    acc = MatchAccumulator(settings)
    acc.scores.update({n: 70000 + i for i, n in enumerate(settings.roster[:8])})
    acc.unnamed += [RowResult(crop=None, distance="Dirt", status="unreadable", score=s) for s in (61000, 58000)]
    needs = []
    for width, height in ((1180, 820), (900, 600)):
        window.resize(width, height)
        page.refresh(settings, acc, roster=roster)
        QCoreApplication.processEvents()
        assert page.post.geometry().right() == page.width() - 1 and page.post.height() == page.height()
        needs.append(page.review_list.itemAt(0).widget().minimumSizeHint().width())
        window.toast.show_message("Screenshot read", "8 new")
        assert window.toast.geometry().right() < width - page.post.width()
    assert needs[1] < needs[0]  # a small window stacks the review rows to make up for the post
    window.show_page(ROSTER)
    assert window.toast.inset == 0
    window.toast.hide()
