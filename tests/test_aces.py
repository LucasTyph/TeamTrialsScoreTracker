import os

import pandas as pd
import pytest

from score_tracker.analysis import analyze
from score_tracker.config import DISTANCES, Settings, load_settings, save_settings
from score_tracker.lineups import Roster, load_roster, roster_from_dict, roster_to_dict, save_roster
from score_tracker.ratings import ace_share, base_score

NAMES = [f"C{i}" for i in range(15)]


def make(rating=23987):
    roster = Roster()
    lineup = roster.new_lineup("One")
    for i, n in enumerate(NAMES):
        lineup.slots[DISTANCES[i // 3]].append(roster.new_build(n, rating=rating).id)
    roster.active = roster.legacy_lineup = lineup.id
    return roster, lineup


def scores(roster, lineups):
    return pd.DataFrame([
        dict(match_id=m, timestamp=f"2026-01-0{m} 10:00", character=n, score=80000, distance=DISTANCES[i // 3],
             lineup=l.id)
        for m, l in enumerate(lineups, start=1) for i, n in enumerate(NAMES)])


def settings_for(roster, tmp_path):
    return Settings(roster=tuple(NAMES), teams=roster.teams(roster.active_lineup), data_dir=tmp_path)


def test_ace_share_matches_the_game_and_shrinks_with_rating():
    s = Settings()
    assert ace_share(s, s.ace_sample_rating, 0.5) == pytest.approx(800 / 25962)
    assert ace_share(s, None, 0.5) == pytest.approx(800 / 25962)
    assert ace_share(s, 300_000, 0.5) > ace_share(s, 360_000, 0.5) > ace_share(s, 420_000, 0.5)
    # 100k less rating = 50 points less bonus on the 3.245 multiplier
    assert ace_share(s, s.ace_sample_rating - 100_000, 0.5) == pytest.approx(0.1 / (25962 / 8000 - 0.5))
    assert ace_share(Settings(ace_bonus=0.0), 360_000, 0.5) == 0


def test_value_and_base_leave_out_the_ace_bonus(tmp_path):
    roster, lineup = make()
    lineup.aces = [lineup.slots["Sprint"][0]]
    a = analyze(scores(roster, [lineup, lineup]), settings_for(roster, tmp_path), roster)
    ace, other = a.ratings.by_name["C0"], a.ratings.by_name["C1"]
    share = a.ratings.ace_share
    assert share == pytest.approx(800 / 25962, rel=1e-4)
    assert ace.ace and not other.ace
    assert ace.average == 80000 and other.value == pytest.approx(80000)
    assert ace.value == pytest.approx(80000 * (1 - share)) and ace.ace_points == pytest.approx(80000 * share)
    assert ace.base == pytest.approx(base_score(80000 * (1 - share), a.ratings.reference.rating, 0.5))
    assert next(c for c in a.characters if c.name == "C0").scores.mean == 80000  # averages stay as scored


def test_only_matches_played_as_the_ace_are_corrected(tmp_path):
    roster, first = make()
    second = roster.new_lineup("Two", first)
    second.aces = [second.slots["Sprint"][0]]
    a = analyze(scores(roster, [first, second]), settings_for(roster, tmp_path), roster)
    share = a.ratings.ace_share
    assert a.ratings.by_name["C0"].ace_points == pytest.approx(80000 * share / 2)


def test_aces_are_saved_and_copied(tmp_path):
    roster, lineup = make()
    lineup.aces = [lineup.slots["Mile"][1]]
    assert roster.new_lineup("Copy", lineup).aces == lineup.aces
    s = Settings(data_dir=tmp_path)
    save_roster(roster, s)
    loaded = load_roster(s)
    assert loaded.ace_names(loaded.active_lineup) == {"C4"}
    # Files from before aces, two aces in a team and builds that left the lineup
    d = roster_to_dict(roster)
    d["lineups"][0]["aces"] = [lineup.slots["Mile"][1], lineup.slots["Mile"][2], "b99"]
    del d["lineups"][1]["aces"]
    again = roster_from_dict(d)
    assert again.lineups[0].aces == [lineup.slots["Mile"][1]] and again.lineups[1].aces == []


def test_ace_settings_round_trip(tmp_path):
    save_settings(Settings(data_dir=tmp_path, ace_sample_score=27000.0))
    assert load_settings(tmp_path).ace_sample_score == 27000.0


@pytest.fixture
def page(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from score_tracker.gui.roster_page import RosterPage
    app = QApplication.instance() or QApplication([])
    roster, first = make()
    roster.new_lineup("Two", first)
    p = RosterPage()
    p.load(settings_for(roster, tmp_path), roster, match_counts={"l1": 3, "l2": 2})
    p.out = []
    p.saved.connect(lambda s, r: p.out.append(r))
    yield p
    p.deleteLater()
    app.processEvents()


def test_roster_page_marks_one_ace_per_team_and_offers_the_rest(page, monkeypatch):
    from score_tracker.gui import roster_page as rp
    asked = []
    monkeypatch.setattr(rp.QMessageBox, "question", lambda *a, **k: asked.append(a) or rp.QMessageBox.Yes)
    page.slots["Sprint"][0].ace.setChecked(True)
    page.slots["Sprint"][1].ace.setChecked(True)
    page.slots["Dirt"][2].ace.setChecked(True)
    assert page.dirty and not page.slots["Sprint"][0].ace.isChecked()
    page._save()  # a first ace doesn't count as changing a lineup with matches
    saved = page.out[-1]
    assert len(asked) == 1
    assert [saved.ace_names(l) for l in saved.lineups] == [{"C1", "C14"}] * 2

    page.load(page._settings, saved, match_counts={"l1": 3})
    assert page.slots["Sprint"][1].ace.isChecked() and not page.dirty
    assert page._collect()[2] is False
    page.slots["Sprint"][2].ace.setChecked(True)
    assert page._collect()[2] is True  # a different ace is
