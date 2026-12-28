"""The mini view: swapping it with the full window, and what it says."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt  # noqa: E402

from score_tracker.config import DISTANCES, Settings  # noqa: E402
from score_tracker.gui.app import ANALYSIS, MATCH, TrackerApp, _make_app  # noqa: E402
from score_tracker.pipeline import UNNAMED, ImageResult, RowResult  # noqa: E402
from score_tracker.session import ProcessOutcome  # noqa: E402
from score_tracker.storage import load_scores  # noqa: E402

NAMES = [f"C{i:02}" for i in range(15)]
TEAMS = {n: DISTANCES[i // 3] for i, n in enumerate(NAMES)}


@pytest.fixture
def make_tracker(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = _make_app()
    # The real hotkey may be taken by the app you have open
    monkeypatch.setattr(TrackerApp, "_register_hotkey", lambda self: setattr(self, "_hotkey_registered", True))
    made = []

    def make():
        t = TrackerApp(app, Settings(roster=tuple(NAMES), teams=TEAMS, data_dir=tmp_path))
        made.append(t)
        t.window.show()
        return t

    yield make
    for t in made:
        t._hotkey_registered = False  # it never was
        t.shutdown()
        for w in (t.window, t.mini):
            w.hide()
            w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture
def tracker(make_tracker):
    return make_tracker()


def fill(tracker, names, start=60000):
    for i, n in enumerate(names):
        tracker.session.resolve(n, start + i)
    QCoreApplication.processEvents()  # match_saved
    tracker.refresh_match()


def listed(mini):
    return {r.name: r.score.text() for r in mini.rows if r.score.text()}


def test_the_button_swaps_the_window_and_back(tracker):
    window, mini = tracker.window, tracker.mini
    assert window.isVisible() and not mini.isVisible()
    window.match_page.post.mini_btn.click()
    assert mini.isVisible() and not window.isVisible()
    assert mini.windowFlags() & Qt.WindowStaysOnTopHint
    assert mini.width() < 250 and mini.height() < 400  # small, even with the names
    window.pages.setCurrentIndex(ANALYSIS)
    mini.back_btn.click()
    assert window.isVisible() and not mini.isVisible()
    assert window.pages.currentIndex() == MATCH


def test_it_follows_the_match(tracker):
    mini = tracker.mini
    tracker.show_mini()
    assert "0</span>/15" in mini.count.text() and listed(mini) == {}
    assert "CTRL+ALT+S" in mini.status.text()

    fill(tracker, NAMES[:8])
    assert "8</span>/15" in mini.count.text() and "8/15" in mini.windowTitle()
    assert listed(mini) == {n: f"{60000 + i:,}" for i, n in enumerate(NAMES[:8])}
    assert mini.count.toolTip() == "Still to find: " + ", ".join(NAMES[8:])

    # A finished match stays until the next one starts
    fill(tracker, NAMES[8:], start=70000)
    assert "15</span>/15" in mini.count.text() and len(listed(mini)) == 15
    assert mini.status.text() == f"Saved · {sum(range(60000, 60008)) + sum(range(70000, 70007)):,}"
    fill(tracker, NAMES[:1])
    assert "1</span>/15" in mini.count.text() and list(listed(mini)) == NAMES[:1]


def test_the_last_match_of_another_lineup_is_not_shown(tracker):
    fill(tracker, NAMES)
    others = [f"N{i:02}" for i in range(15)]
    tracker.settings = tracker.settings.with_roster(others, dict(zip(others, TEAMS.values())))
    tracker.session.update_settings(tracker.settings)
    tracker.refresh_match()
    assert "0</span>/15" in tracker.mini.count.text() and [r.name for r in tracker.mini.rows] == others


def test_hiding_the_names_makes_it_smaller_and_is_remembered(make_tracker):
    mini = make_tracker().mini
    mini.open_over(mini)
    tall = mini.height()
    assert mini.list.isVisible()
    mini.list_btn.click()
    assert not mini.list.isVisible() and mini.height() < tall / 3
    mini.move(QPoint(120, 90))
    mini.hide()

    again = make_tracker()
    again.show_mini()
    assert not again.mini.list.isVisible() and again.mini.pos() == QPoint(120, 90)


def test_it_opens_on_the_screen_even_if_it_was_left_off_it(tracker):
    mini = tracker.mini
    mini._state.setValue("mini/pos", QPoint(9000, -4000))  # a monitor that's gone
    tracker.show_mini()
    assert mini.screen().availableGeometry().contains(mini.geometry())


def test_problems_stay_until_the_next_screenshot(tracker, monkeypatch):
    mini, toast = tracker.mini, tracker.window.toast
    tracker.show_mini()
    tracker.notify("Wrong lineup?", "Oguri Cap isn't in the active lineup.", "warning")
    tracker.notify("Screenshot read", "8 new · 8/15 found")  # doesn't push the warning out
    tracker.refresh_match()
    assert mini.status.text() == "Wrong lineup?" and "Oguri Cap" in mini.status.toolTip()
    assert not toast.isVisible()
    mini.back_btn.click()  # the full window has room for the rest
    assert toast.isVisible() and "Oguri Cap" in toast.message.text()

    tracker.show_mini()
    assert "Wrong" not in mini.status.text()
    tracker.notify("Couldn't capture the game", "The game isn't running", "error")
    monkeypatch.setattr(tracker.session, "process_image", lambda img: ProcessOutcome(ImageResult(), 0, 0, 15, []))
    tracker.process(object())
    assert mini.problem is None and mini.status.text() == "Reading…"


def test_rows_to_review_open_the_full_window(tracker):
    mini = tracker.mini
    tracker.show_mini()
    fill(tracker, NAMES[:8])
    rows = [RowResult(score=70000 + i, distance="Long", status=UNNAMED) for i in range(2)]
    tracker.session.pending.unnamed += rows
    tracker.refresh_match()
    assert mini.review_btn.isVisible() and mini.review_btn.text() == "2 rows to review"
    assert not mini.status.isVisible()
    mini.review_btn.click()
    assert tracker.window.isVisible() and tracker.window.match_page.review_card.isVisible()


def test_closing_it_saves_an_unfinished_match(tracker):
    tracker.show_mini()
    fill(tracker, NAMES[:4])
    tracker.mini.close()
    assert len(load_scores(tracker.settings)) == 4
