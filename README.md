# Team Trials Score Tracker

A desktop app that reads your Team Trials results in Umamusume: Pretty Derby and shows, from averages over every match you record, which of your teams and characters are strong and which hold your score back.

- **Two key presses per match.** On a race's Score Info screen, press the capture hotkey at the top of the list and again at the bottom. The app captures the game window directly (no snipping), reads all 15 names, scores and distances, and saves the match.
- **Easy fixes when OCR misses.** Any row it can't read shows up with its picture, so you can confirm who it is in one click. A single unread row per team is filled in automatically.
- **Your five teams.** Set up Sprint, Mile, Medium, Long and Dirt (or fill them from a screenshot). Each saved score remembers the team it was earned in.
- **Stable, average-based analysis.** Every score includes opponent and support bonuses, so single matches are noisy. Averages over all your matches even that out, so you can see which teams and characters raise your score on average and which drag it down.

## Requirements

- Windows, with the game running in its own window
- [Python 3.10+](https://www.python.org/downloads/)
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki), installed via the UB-Mannheim releases or `winget install UB-Mannheim.TesseractOCR`
  - Default path: `C:\Program Files\Tesseract-OCR\tesseract.exe`
  - Elsewhere? Set `tesseract_cmd` in `settings.toml`, or put `tesseract` on your `PATH`

## Installation

```bash
pip install -r requirements.txt
```

Or install it with `pip install .`, which adds a `score-tracker` command that opens the app.

## Getting started

```bash
python -m score_tracker
```

Or double-click `scripts/start.bat`, which opens the app without a console window. Closing the window quits the app; a match that's still missing characters is saved as partial first.

### As a Windows app (.exe)

```bash
pip install -e ".[build]"
python scripts/build_exe.py --shortcut
```

This builds `dist/TeamTrialsScoreTracker/TeamTrialsScoreTracker.exe` (no console window, no Python needed to run it) and adds **Team Trials Score Tracker** shortcuts to the Desktop and Start menu (leave out `--shortcut` to skip them). The .exe uses this checkout's `data/` folder, so keep it where it was built, and rebuild after pulling changes. `scripts/start.bat` also opens the .exe when it exists. A splash screen shows while the app loads, either way. Tesseract is still a separate install.

1. **Roster.** Type your 15 racers into the five teams (names autocomplete), or open a race's Score Info in the game and click **Fill from game screen**: it reads the names and each one's distance badge. Do it once at the top of the list and once at the bottom, check the names, then **Save**.
2. **Capture a match.** In the game, open the race's **Score Info** and press the capture hotkey (`Ctrl+Alt+S` by default). Drag the list to the bottom and press it again. The strip on the right edge of the **Current match** page counts the characters found so far and turns green when the match is saved. The match saves itself once all 15 are found, with a notice in the window (and a flashing taskbar button if you're in the game). `Win+Shift+S` snips work too once you tick **Watch the clipboard** on the **Current match** page (it's off each time the app starts).
   **Mini view**, at the bottom of that strip, swaps the window for a small one that stays on top of the game: the count, what to do next, and every racer's name and score (the arrow hides those, leaving just the count). Drag it anywhere; it opens there next time. The button in its corner brings the full window back, and so does clicking **rows to review**. Closing it closes the app.
3. **Fix what OCR missed.** If a row couldn't be read, the **Current match** page shows its picture with the most likely missing name preselected. Click **Assign**, or type a missing score straight into its slot.
   While screenshots are being read, **Cancel reading** stops them (characters already found are kept; **Discard** clears those too).
4. **Flag bad reads.** If a screenshot missed or misread someone, click **⚑ Flag last capture** on the **Current match** page (with an optional note). The screenshot and everything read from it are kept in the data folder's `flagged/` folder as examples for improving the OCR later; nothing else uses them yet.
5. **Analysis.** Open the **Analysis** page any time to see all five teams on one track. Click a racer to open them on the **Characters** page, or a team to list only that team. The box at the top right chooses one lineup or **All lineups** for both pages. With **All lineups**, a racer you retrained or moved to another team gets a row for each version and team (e.g. "Special Week (v2)", "Maruzensky (Dirt)"). The team comes from the lineup, so a misread badge never splits anyone.

The hotkey works from anywhere and captures the game window even when it's behind other windows. It never captures the rest of your screen.

## The analysis

Every score in the game is base points × (1 + opponent-rating bonus + support bonus), so a single match says as much about who you faced as about your team. The analysis therefore sticks to **averages over everything you've recorded**, which get steadier with every match.

The **Analysis** page is the quick look:

- **Average match total**, beside a graph. With all lineups, it shows each lineup's average in the order you first played them, with every match as a faint dot behind it, so you can see whether your changes are paying off; click a lineup to open it. With one lineup, it shows each match above or below the average, and how the lineup compares with the one before it. Hover the average for the median and the spread.
- **The track.** One lane per team, strongest first. Each racer's bib is their average (in thousands), the bar behind it reaches back to their worst score and the dots ahead reach their best. The striped post is the average racer. Hover a racer for the exact numbers.
- **Top performers** and **Replace first.** The three strongest and the three weakest racers (by Value once ratings are in, else by average), each with their Value, rating, average and an archetype (*Reliable star*, *Boom or bust*, *Low ceiling*, …).
- **Recent matches**, **Compare lineups** and **Rating bonus** open when you click them. Recent matches has each match's total, its lineup and its difference from your average; delete a bad capture there, or **Move…** it to another lineup.

The **Characters** page has every racer in one table:

- **Filter** by team or to the **Active** ones (your active lineup's 15, in their current version and team), or type part of a name (`Ctrl+F`). All lineups starts on Active. When a table has others too, a dot marks the active ones, and the rest are dimmed with a ring.
- **Four views** of the table: **Overview** (range, average, Value, matches), **Spread** (median, best, worst, std, CV), **Ranking** (average share of the team's total, average rank in the team and in the match, how often they top the match) and **Rating** (Value, rating, effective rating, base score). Click a heading to sort, best first.
- **The selected racer**, beside the table: their score history, the 95% range of their average, their difference from the match and team averages, what their rating adds or costs per match, what stands out about them and, for racers who changed teams, their average in each. The arrow keys move through the table.

### Ratings and lineups

On the **Roster** page each racer has an optional **rating** (the base rating, before S boosts) and their **surface**, **distance** and **racing style** aptitudes (S or A; Dirt teams race Mile). Each S instead of A adds 2% to the rating. Tick each team's **Ace** too. The page adds up the **team rating** for you.

Every score is base points × (1 + bonus), and the bonus grows with your opponents' rating, which matchmaking keeps close to yours (about 0.5 percentage points per 1k of team rating). So a higher-rated racer raises all 15 scores a little, and someone who scores less can still be the better pick. The analysis turns that into:

- **Value**: a racer's average score, without the ace bonus, plus what their rating adds to the rest of the team, compared with a racer at the lineup's average rating. Sort the **Characters** table by it.
- **Base score**: the rating-neutral average (each score, without the ace bonus, divided by 1 + bonus), to compare across rating changes.
- **Replace first** ranks by Value.

**Aces** get +10% of their *base* points, added to the other bonuses rather than multiplied, so it's a smaller part of the final score and shrinks as the rating bonus grows. With 8,000 base points ending up as 25,962 at a team rating of 360k, the ace's 800 are 3.08% of the score. Value takes that share out, worked out for each match from its lineup's rating, because whoever is the ace would get it. Averages and totals elsewhere stay as scored. Aces belong to a lineup; when you mark them, the app offers to mark the same racers in lineups that have none.

Racers without a rating count as the lineup's average, so nothing changes until you enter some.

**Lineups** are named versions of your 15. Each captured match is saved to the **active** lineup (switch it at the top right of the **Current match** page; the app warns if it reads a racer from another lineup). Re-trained a racer? Use **New version** on their slot. Changing who's in a lineup that already has matches offers to **save it as a new lineup**, so history stays truthful. On the Analysis page, pick a lineup at the top right, or open **Compare lineups** (difference per match, team and slot, with a 95% range and roughly how many matches it takes to tell).

Rules:
- Match totals are the sum of the 15 racers' scores. The game's own total also adds team bonuses, so it's a little higher; since that difference is consistent, comparisons aren't affected.
- Match totals and the overview use complete matches only (all 15 racers). Team stats use the matches where all three of that team's members were read. Character stats use every match the character appears in.
- Teams come from the distance badge saved with each score (who actually ran where), so moving a racer to another team doesn't rewrite the past. Scores saved without one use the racer's current team.
- Times are your computer's local time.

## Settings

Your settings live in `settings.toml` in the data folder (not tracked by git). Most can be changed in the app; all can be edited by hand:

| Running from | Data folder |
| --- | --- |
| A checkout of this repo | `data/` |
| `pip install .` | `%LOCALAPPDATA%\TeamTrialsScoreTracker` |
| Anywhere, with `SCORE_TRACKER_DATA` set | that folder |

| Setting | Default | Description |
| --- | --- | --- |
| `[teams]` | — | `Sprint`, `Mile`, `Medium`, `Long`, `Dirt`: three names each |
| `roster` | `[]` | Characters not on a team (kept for old matches) |
| `capture_hotkey` | `ctrl+alt+s` | Global capture hotkey (`ctrl`, `alt`, `shift`, `win` + a letter, digit or `F1`–`F24`) |
| `game_process` | `umamusumeprettyderby.exe` | The game's process, for window capture |
| `tesseract_cmd` | `C:\Program Files\Tesseract-OCR\tesseract.exe` | Path to `tesseract.exe` |
| `pending_timeout_minutes` | 10 | Save an incomplete match as partial after this long without new screenshots |
| `row_tolerance`, `fuzzy_match_threshold`, `min_bar_width` | 20, 0.6, 100 | OCR tuning |
| `rating_bonus_per_1k` | 0.5 | Score bonus (percentage points) per 1k of team rating |
| `s_aptitude_bonus` | 0.02 | Rating boost per S aptitude instead of A |
| `ace_bonus` | 0.10 | The ace's bonus on base points (0 turns the correction off) |
| `ace_sample_base`, `ace_sample_score`, `ace_sample_rating` | 8000, 25962, 359811 | One score category of an ace as the game shows it (base and final points) and your team rating then. Update all three to recalibrate |

Lineups, racers' ratings and aptitudes live in `roster.json` in the data folder. The `[teams]` in `settings.toml` mirror the active lineup and are only read the first time, to create the lineup "Original". `window.ini` remembers where the mini view was.

Settings from older versions (`matches_per_week`, `week_reset_weekday`, `week_reset_hour_utc`, `target_score`, `use_fitted_bonus`) are ignored and dropped the next time you save from the app.

## How it works

1. **Find the rows.** Each character row on Score Info has a green progress bar. The app finds the longest green run on each line of pixels, groups them into bars, and keeps the set of thin bars that share a left edge. That works on a tight snip or on the whole game window, skipping headers and other green UI. Rows are evenly spaced, so it also looks one row below the last bar, where a row's name can be visible even though its bar is scrolled out of view.
2. **Crop around each bar.** The name and score sit above the bar; the distance badge sits under the portrait to its left.
3. **Read.** Tesseract reads each crop in grayscale first, then in colour, then enlarged 3×, until a name and score are found. The badge's white text is isolated from the pill before reading.
4. **Match names.** OCR words are matched to your roster, trying the row's team first. Rows already recorded (from the other screenshot) are recognised as duplicates instead of being matched to a similar name.
5. **Fill gaps.** If one character is missing from a team and one unread row from that team has a score, they belong together.

## Data storage

Scores are stored in `scores.csv`, one row per character score:

```text
match_id,timestamp,character,score,distance,lineup
1,2026-11-02 22:33:00,Agnes Digital,65582,Dirt,l1
```

`distance` is the team the character raced in for that match, from the screenshot's badge or your roster. `lineup` is the id of the lineup it was played with (empty for matches saved before lineups, which belong to "Original"). Older files are upgraded automatically.

## Project structure

```text
├── score_tracker/
│   ├── gui/                  # PySide6 app: window, pages, theme (app.py has run())
│   ├── capture.py            # Capture the game window (Windows)
│   ├── pipeline.py           # Screenshot → rows → match (shared by the app and tests)
│   ├── session.py            # Assembles screenshots into matches
│   ├── ocr.py                # Row detection, crops, preprocessing, distance badges
│   ├── parser.py             # Name matching and score parsing
│   ├── analysis.py           # Average-based match, team and character stats
│   ├── profiles.py           # Why a racer is weak or strong (Replace first, Top performers)
│   ├── flagged.py            # Screenshots flagged as misread, kept for OCR work
│   ├── launch.py             # Entry point: splash screen, then the app
│   ├── ratings.py            # Rating model: Value, break-even, what-if, ace share, lineup comparison
│   ├── lineups.py            # Builds and lineups (roster.json)
│   ├── storage.py            # scores.csv
│   ├── config.py             # Settings and settings.toml
│   ├── characters.py         # Known names for autocomplete
│   └── assets/               # App icon and small interface icons
├── main.py                   # Shortcut for python -m score_tracker
├── scripts/start.bat         # Windows launcher (no console window)
├── scripts/build_exe.py      # Builds the .exe with PyInstaller
├── data/                     # Your settings and scores (gitignored)
└── tests/                    # pytest suite with real screenshots
```

## Testing

```bash
pip install pytest
python -m pytest
```

Most tests use synthetic OCR data and run anywhere. `tests/test_screenshots.py` runs real screenshots through Tesseract: snips of two matches (`print1-4.png`) and full game-window captures of a third (`window1-2.png`). It's skipped where Tesseract isn't installed (as in CI).

## Troubleshooting

| Issue | Solution |
| --- | --- |
| **"Tesseract OCR was not found"** | Install Tesseract (see [Requirements](#requirements)) and check `tesseract_cmd`, then restart the app. |
| **"Couldn't capture the game"** | Make sure the game is running and not minimized. If it runs under a different process name, set it on the Roster page. |
| **"Hotkey unavailable"** | Another program uses that key combination. Pick another on the Roster page. |
| **A name keeps failing** | Check the spelling on the Roster page matches the game exactly. The row shows up under **Rows to review** with what OCR read. |
| **The app doesn't open** | Run `python -m score_tracker` from a terminal to see the error, and check `data/tracker.log`. |

## License

This project is licensed under the [MIT License](LICENSE).
