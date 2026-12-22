import math

import pandas as pd
import pytest

from score_tracker.analysis import analyze
from score_tracker.config import Settings, load_settings, save_settings
from score_tracker.lineups import Build, Roster, apply_lineup, load_roster, migrate_from_settings, roster_from_dict, roster_to_dict, save_roster
from score_tracker.ratings import (
    base_score,
    bonus,
    break_even,
    diff,
    effective_rating,
    lineup_rating,
    marginal_per_point,
    value,
    what_if,
)

TEAMS = {"A": "Sprint", "B": "Sprint", "C": "Sprint", "D": "Dirt", "E": "Dirt", "F": "Dirt"}


@pytest.fixture
def settings(tmp_path):
    return Settings(roster=tuple(TEAMS), teams=TEAMS, data_dir=tmp_path)


# --- maths -----------------------------------------------------------------------

def test_effective_rating_adds_2_percent_per_s():
    b = Build("b1", "A", rating=20000, surface_grade="S", distance_grade="S", style_grade="A")
    assert effective_rating(b, 0.02) == pytest.approx(20800)
    assert effective_rating(Build("b2", "A"), 0.02) is None


def test_grades_below_a_count_as_a():
    b = Build("b1", "A", rating=20000, distance_grade="B")
    assert b.below_a
    assert effective_rating(b, 0.02) == 20000


def test_bonus_matches_the_users_figures():
    # 330k displayed rating at 0.52% per 1k ≈ +172%
    assert bonus(330_000, 0.52) == pytest.approx(1.716)
    assert base_score(265_000, 330_000, 0.5) == pytest.approx(100_000)


def test_marginal_value_per_1k():
    # T ≈ 1,017k, bonus ≈ 1.72 → ≈ +1,900 points per 1k of rating
    m = marginal_per_point(1_017_000, 344_000, 0.5)
    assert m * 1000 == pytest.approx(1_017_000 * 0.005 / 2.72)
    assert 1800 < m * 1000 < 1950


def test_value_and_break_even():
    m = 1.9  # per rating point
    assert value(60_000, 22_000, 21_000, m) == pytest.approx(61_900)
    assert value(60_000, None, 21_000, m) == 60_000  # unrated counts as average
    # A 24k replacement for a 20k racer averaging 61.1k needs 7.6k less
    assert break_even(61_100, 20_000, 24_000, m) == pytest.approx(53_500)


def test_what_if_defaults_to_same_base_points():
    T, R, k = 1_000_000, 300_000, 0.5
    total, expected = what_if(T, R, k, 60_000, 20_000, 20_000)
    assert total == pytest.approx(T) and expected == pytest.approx(60_000)
    total, expected = what_if(T, R, k, 60_000, 20_000, 22_000)
    scale = (1 + bonus(302_000, k)) / (1 + bonus(R, k))
    assert total == pytest.approx(T * scale)
    # A replacement scoring less but rated higher can still come out ahead
    total, _ = what_if(T, R, k, 60_000, 20_000, 24_000, expected=57_000)
    assert total > T


def test_lineup_rating_fills_unrated_with_the_average():
    r = Roster()
    l = r.new_lineup("L")
    for name, rating in (("A", 20000), ("B", 22000), ("C", None)):
        l.slots["Sprint"].append(r.new_build(name, rating=rating).id)
    lr = lineup_rating(r, l, 0.02)
    assert lr.mean_eff == 21000 and lr.rating == 63000 and lr.rated == 2


def test_diff_and_matches_needed():
    d = diff([100, 102, 98, 100], [103, 105, 101, 103])
    assert d.delta == 3 and d.significant
    d = diff([100, 110, 90], [101, 111, 91])
    assert not d.significant
    assert d.needed() > 3


# --- lineups ------------------------------------------------------------------------

def test_migration_creates_original_lineup(settings):
    roster = load_roster(settings)
    assert [l.name for l in roster.lineups] == ["Original"]
    assert roster.teams(roster.active_lineup) == TEAMS
    assert all(b.rating is None for b in roster.builds.values())
    assert (settings.data_dir / "roster.json").exists()
    # Old rows without a lineup belong to it
    assert roster.resolve_lineup("") == roster.active


def test_roster_round_trip(settings):
    roster = migrate_from_settings(settings)
    b = roster.builds[roster.active_lineup.slots["Sprint"][0]]
    b.rating, b.surface_grade, b.style = 21000, "S", "Pace"
    v2 = roster.new_version(b)
    assert v2.label == "v2" and v2.rating == 21000 and v2.id != b.id
    new = roster.new_lineup("Second", source=roster.active_lineup)
    new.slots["Sprint"][0] = v2.id
    save_roster(roster, settings)
    loaded = load_roster(settings)
    assert loaded.builds == roster.builds
    assert [l.name for l in loaded.lineups] == ["Original", "Second"]
    # Files from when a displayed team rating could be entered still load
    old = roster_to_dict(roster)
    old["lineups"][0]["displayed_rating"] = 330000
    assert roster_from_dict(old).lineups == roster.lineups


def test_settings_follow_the_active_lineup(settings):
    roster = migrate_from_settings(settings)
    new = roster.new_lineup("Swap", source=roster.active_lineup)
    new.slots["Sprint"][0] = roster.new_build("Z").id
    roster.active = new.id
    s = apply_lineup(settings.with_roster(("A", "B", "C", "D", "E", "F", "Old"), TEAMS), roster)
    assert s.teams["Z"] == "Sprint" and "A" not in s.teams
    assert s.roster[-1] == "Old"  # unassigned names are kept
    assert "A" not in s.roster  # the old lineup's racer isn't unassigned


def test_rating_setting_round_trip(tmp_path):
    save_settings(Settings(data_dir=tmp_path, rating_bonus_per_1k=0.52))
    assert load_settings(tmp_path).rating_bonus_per_1k == 0.52


# --- analysis -----------------------------------------------------------------------

def _scores(matches):
    rows = []
    for mid, lineup, scores in matches:
        for name, score in scores.items():
            rows.append({"match_id": mid, "timestamp": f"2026-11-01 {mid:02d}:00", "character": name,
                         "score": score, "distance": TEAMS.get(name, "Sprint"), "lineup": lineup})
    return pd.DataFrame(rows)


def test_analysis_value_and_lineup_filter(settings):
    roster = migrate_from_settings(settings)
    first = roster.active_lineup
    for name, rating in zip("ABCDEF", (20000, 20000, 20000, 20000, 20000, 26000)):
        roster.build_for(first, name).rating = rating
    second = roster.new_lineup("Second", source=first)
    second.slots["Sprint"][0] = roster.new_build("G", rating=24000).id
    base = {"A": 60000, "B": 60000, "C": 60000, "D": 60000, "E": 60000, "F": 55000}
    data = _scores([(1, "", base), (2, "", base),
                    (3, second.id, {**{k: v for k, v in base.items() if k != "A"}, "G": 59000})])
    s = apply_lineup(settings, roster)
    a = analyze(data, s, roster)
    ra = a.ratings
    assert ra.reference.lineup.id == first.id
    assert [m.lineup for m in a.matches] == [first.id, first.id, second.id]
    # F scores least but is rated highest: their Value beats their average
    f = ra.by_name["F"]
    assert f.value > f.average
    assert ra.replace_first(1)[0].name != "F"
    assert ra.base_by_name["A"] == pytest.approx(60000 / (1 + bonus(ra.reference.rating, 0.5)))

    only_second = analyze(data, s, roster, lineup=second)
    assert [m.match_id for m in only_second.matches] == [3]
    assert only_second.ratings.reference.lineup.id == second.id
    assert analyze(data, s, roster, lineup=roster.new_lineup("Empty")) is None


def test_analysis_without_ratings_still_works(settings):
    roster = migrate_from_settings(settings)
    data = _scores([(1, "", {n: 60000 for n in TEAMS})])
    a = analyze(data, apply_lineup(settings, roster), roster)
    assert a.ratings.marginal is None
    assert all(s.value == s.average for s in a.ratings.slots)
    assert not math.isnan(a.overview.totals.mean)


def test_wrong_lineup_names(settings):
    pytest.importorskip("PySide6")
    from score_tracker.gui.app import wrong_lineup_names
    from score_tracker.pipeline import UNNAMED, ImageResult, RowResult
    roster = migrate_from_settings(settings)
    other = roster.new_lineup("Other", source=roster.active_lineup)
    other.slots["Dirt"][0] = roster.new_build("Oguri Cap").id
    result = ImageResult(rows=[RowResult(read_text="Oguri Cop", status=UNNAMED, score=1)])
    assert wrong_lineup_names(roster, apply_lineup(settings, roster), result) == {"Oguri Cap": "Other"}


def test_all_lineups_split_characters_by_version():
    import pandas as pd

    from score_tracker.analysis import analyze
    from score_tracker.config import Settings
    from score_tracker.lineups import Roster
    from score_tracker.profiles import profiles

    roster = Roster()
    names = [f"C{i}" for i in range(15)]
    from score_tracker.config import DISTANCES
    builds = [roster.new_build(n, rating=10000) for n in names]
    first = roster.new_lineup("First")
    for i, b in enumerate(builds):
        first.slots[DISTANCES[i // 3]].append(b.id)
    second = roster.new_lineup("Second", first)
    v2 = roster.new_version(builds[0])
    second.slots[DISTANCES[0]][0] = v2.id
    roster.active = second.id
    rows = []
    for mid, (lineup, boost) in enumerate([(first, 0), (first, 0), (second, 5000), (second, 5000)], start=1):
        for i, n in enumerate(names):
            score = 50000 + (boost if i == 0 else 0)
            rows.append(dict(match_id=mid, timestamp=f"2026-01-0{mid} 10:00", character=n, score=score,
                             distance=DISTANCES[i // 3], lineup=lineup.id))
    df = pd.DataFrame(rows)
    settings = Settings(roster=names, teams={n: DISTANCES[i // 3] for i, n in enumerate(names)})

    a = analyze(df, settings, roster)
    by_name = {c.name: c for c in a.characters}
    assert "C0 (v1)" in by_name and "C0 (v2)" in by_name and "C0" not in by_name
    assert by_name["C0 (v2)"].scores.mean == 55000 and by_name["C0 (v1)"].scores.mean == 50000
    assert by_name["C0 (v2)"].team == "Sprint" and by_name["C1"].build_id == ""
    # The active lineup's slot uses only the current version's matches
    assert a.ratings.by_name["C0"].average == 55000
    assert "C0 (v2)" in {p.name for p in profiles(a)} and "C0 (v1)" not in {p.name for p in profiles(a)}

    # A single lineup isn't split
    one = analyze(df, settings, roster, lineup=second)
    assert {c.name for c in one.characters} == set(names)


def test_all_lineups_split_characters_by_team():
    import pandas as pd

    from score_tracker.analysis import analyze
    from score_tracker.config import DISTANCES, Settings
    from score_tracker.lineups import Roster
    from score_tracker.profiles import profiles

    roster = Roster()
    names = [f"C{i}" for i in range(15)]
    builds = [roster.new_build(n, rating=10000) for n in names]
    first = roster.new_lineup("First")
    for i, b in enumerate(builds):
        first.slots[DISTANCES[i // 3]].append(b.id)
    second = roster.new_lineup("Second", first)
    # Same build of C3 moves from Mile to Dirt, swapping with C12
    second.slots["Mile"][0], second.slots["Dirt"][0] = builds[12].id, builds[3].id
    roster.active = second.id
    rows = []
    for mid, lineup in enumerate([first, first, second, second], start=1):
        teams = roster.teams(lineup)
        for n in names:
            # A misread badge (stored distance) must not split anyone
            stored = "Long" if (mid, n) == (1, "C0") else teams[n]
            score = 60000 if (n == "C3" and lineup is second) else 50000
            rows.append(dict(match_id=mid, timestamp=f"2026-01-0{mid} 10:00", character=n, score=score,
                             distance=stored, lineup=lineup.id))
    df = pd.DataFrame(rows)
    settings = Settings(roster=names, teams=roster.teams(second))

    a = analyze(df, settings, roster)
    by_name = {c.name: c for c in a.characters}
    assert {"C3 (Mile)", "C3 (Dirt)", "C12 (Dirt)", "C12 (Mile)", "C0"} <= set(by_name)
    assert by_name["C3 (Dirt)"].team == "Dirt" and by_name["C3 (Dirt)"].scores.mean == 60000
    assert by_name["C3 (Mile)"].team == "Mile" and by_name["C3 (Mile)"].scores.mean == 50000
    assert a.ratings.by_name["C3"].average == 60000 and a.ratings.by_name["C3"].matches == 2
    names_shown = {p.name for p in profiles(a)}
    assert "C3 (Dirt)" in names_shown and "C3 (Mile)" not in names_shown


def test_active_names_are_the_current_version_and_team():
    from score_tracker.analysis import active_names
    from score_tracker.config import DISTANCES

    roster = Roster()
    names = [f"C{i}" for i in range(15)]
    builds = [roster.new_build(n, rating=10000) for n in names]
    first = roster.new_lineup("First")
    for i, b in enumerate(builds):
        first.slots[DISTANCES[i // 3]].append(b.id)
    second = roster.new_lineup("Second", first)
    second.slots["Sprint"][0] = roster.new_version(builds[0]).id  # retrained
    second.slots["Sprint"][1] = roster.new_build("New", rating=10000).id  # C1 replaced
    second.slots["Mile"][0], second.slots["Dirt"][0] = builds[12].id, builds[3].id  # C3 and C12 swap teams
    third = roster.new_lineup("Third", second)
    v3 = roster.new_version(builds[2])
    third.slots["Sprint"][2] = v3.id  # retrained, not played yet
    roster.active = third.id
    rows = [dict(match_id=m, timestamp=f"2026-01-0{m} 10:00", character=n, score=50000, distance=d, lineup=l.id)
            for m, l in enumerate((first, second), start=1) for n, d in roster.teams(l).items()]
    settings = Settings(roster=tuple(names), teams=roster.teams(third))

    a = analyze(pd.DataFrame(rows), settings, roster)
    active = active_names(a, roster)
    assert {"C0 (v2)", "New", "C3 (Dirt)", "C12 (Mile)", "C4"} <= active
    assert not active & {"C0 (v1)", "C1", "C3 (Mile)", "C12 (Dirt)"}
    assert "C2" not in active and len(active) == 14  # its only matches are the old version's
    assert not next(c for c in a.characters if c.name == "C2").is_slot(a.ratings.by_name["C2"])

    old = active_names(analyze(pd.DataFrame(rows), settings, roster, first), roster)
    assert old == set(names) - {"C0", "C1", "C2", "C3", "C12"}
    assert active_names(a, None) == set()
