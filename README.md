# Small Ball Power Index (SBPI)

A weekly ranking of all 30 MLB teams by **small-ball identity**: how well a team scores through contact, baserunning and situational hitting instead of home runs.

`sbpi_rankings.py` pulls current-season team stats, scores every team from 0 to 100, and writes a Markdown rankings table plus social-media graphics and an explainer.

## Scoring

Five categories add up to 100 points:

| Category | Points | Stats |
|---|---|---|
| Stolen Bases & Baserunning | 30 | SB/G · SB% · XBT%\* · Outs on Base\* (lower is better) |
| Situational Execution | 25 | Sac bunts/G · Sac flies/G · AVG with RISP |
| Plate Discipline | 20 | BB% · K% (lower is better) · Pitches/PA\* |
| Manufacturing Runs | 15 | Runs per HR · % of runs not from HR · LOB/G (lower is better) |
| Contact & Profile | 10 | 1B/G · GB%\* · IFH%\* · Contact%\* |

\* FanGraphs stats. They are used when FanGraphs is available and skipped when it isn't; the category is then scored on the MLB Stats API stats alone.

**How a category is scored:** each stat ranks all 30 teams (best = 30, worst = 1). The ranks are averaged within the category and scaled to the category's point ceiling.

## Data sources

- [MLB Stats API](https://statsapi.mlb.com) for team hitting, RISP splits and standings
- FanGraphs via [`pybaseball`](https://github.com/jldbc/pybaseball), optional

## The screen

Run the rankings for any timeframe, look back at past results and copy the report:

```bash
python3 app.py
```

It opens at `http://localhost:8000`. To use it from a phone on the same Wi-Fi, start it with `--phone` and open the address it prints:

```bash
python3 app.py --phone
```

With `--phone`, anyone on that network can open the screen while it runs. The computer has to stay on and running `app.py`.

- **Timeframe:** pick a shortcut or enter two dates in the same season, 1998 or later. Only regular season games count.
- **Whole season:** a timeframe that covers the season so far gives the same report as the script below. A shorter one counts only the games between its dates and leaves out FanGraphs, whose stats here cover whole seasons.
- **Past results:** every run is saved in `runs/` on your computer, which git ignores. Weekly reports in the repo are listed too. Running the same dates again replaces the earlier run.
- **Copy report:** copies the full Markdown report.

`app.py` serves the page in `web/`, `results.py` reads and saves the reports, and `sbpi_rankings.py` does the ranking.

## The weekly script

```bash
python3 sbpi_rankings.py
```

When it starts, the script or the screen installs any missing dependencies (`pybaseball`, `pandas`, `requests`, `numpy`, `tabulate`, `Pillow`) with `pip install --break-system-packages`. If you'd rather not change your system Python, run it inside a virtual environment.

## Output

Each run writes these files next to the script, each stamped with the run date:

| File | Contents |
|---|---|
| `sbpi_rankings_YYYY-MM-DD.md` | Full rankings table with category scores, week-over-week movers and the methodology |
| `sbpi_top10_YYYY-MM-DD.png` | Top-10 card |
| `sbpi_1to15_YYYY-MM-DD.png`, `sbpi_16to30_YYYY-MM-DD.png` | Full rankings split into two cards |
| `sbpi_explainer_YYYY-MM-DD.png` / `.txt` | What SBPI is and how it's scored |

Past weeks' output is committed to the repo.

### Week-over-week movers

The report lists the five biggest risers and fallers by rank, with each team's change in SBPI. `movers.py` gets last week's numbers from the `sbpi_rankings_*.md` files next to the script, so keep those files in place.

- It compares with the report closest to seven days old, so an extra midweek run doesn't replace the weekly comparison.
- Only reports from the same season count. Reports with different category columns, such as April 6, 2026, used an older scoring model and are skipped.

## Tests

```bash
python3 -m unittest
```

The tests use the made-up season in `fake_mlb.py`, not live data. The ones for rankings and the screen are skipped until the dependencies are installed.
