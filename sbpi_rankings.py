#!/usr/bin/env python3
"""
Small Ball Power Index (SBPI) — Weekly MLB Rankings
Scores all 30 MLB teams on small-ball identity across 5 categories.
Run: python3 sbpi_rankings.py
"""

import subprocess
import sys

def install_packages():
    packages = ["pybaseball", "pandas", "requests", "numpy", "tabulate", "Pillow"]
    print("Checking/installing dependencies...")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install"] + packages
        + ["-q", "--break-system-packages"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

install_packages()

import os
import requests
import pandas as pd
import numpy as np
from datetime import date
from tabulate import tabulate

from movers import load_previous, movers_lines

# ── Constants ─────────────────────────────────────────────────────────────────

TODAY    = date.today()
SEASON   = TODAY.year
MLB_API  = "https://statsapi.mlb.com/api/v1"
TIMEOUT  = 15
OUT_DIR  = os.path.dirname(os.path.abspath(__file__))

CATEGORIES = [
    {
        "key":     "baserunning",
        "name":    "Stolen Bases & Baserunning",
        "ceiling": 30,
        "stats":   [("sb_g", False), ("sb_pct", False), ("XBT%", False), ("OOB", True)],
    },
    {
        "key":     "situational",
        "name":    "Situational Execution",
        "ceiling": 25,
        "stats":   [("sac_g", False), ("sf_g", False), ("risp_avg", False)],
    },
    {
        "key":     "discipline",
        "name":    "Plate Discipline",
        "ceiling": 20,
        "stats":   [("bb_pct", False), ("k_pct", True), ("Pace", False)],
    },
    {
        "key":     "manufacturing",
        "name":    "Manufacturing Runs",
        "ceiling": 15,
        "stats":   [("r_per_hr", False), ("non_hr_run_pct", False), ("lob_g", True)],
    },
    {
        "key":     "contact",
        "name":    "Contact & Profile",
        "ceiling": 10,
        "stats":   [("singles_g", False), ("GB%", False), ("IFH%", False), ("Contact%", False)],
    },
]

# Display metadata for every individual stat: label and format function
STAT_META = {
    "sb_g":           ("SB/G",    lambda v: f"{v:.2f}/G"),
    "sb_pct":         ("SB%",     lambda v: f"{v:.0f}%"),
    "XBT%":           ("XBT%",    lambda v: f"{v:.1f}%"),
    "OOB":            ("OOB",     lambda v: f"{v:.1f}"),
    "sac_g":          ("SAC/G",   lambda v: f"{v:.2f}/G"),
    "sf_g":           ("SF/G",    lambda v: f"{v:.2f}/G"),
    "risp_avg":       ("RISP",    lambda v: f".{int(round(v*1000)):03d}"),
    "bb_pct":         ("BB%",     lambda v: f"{v:.1f}%"),
    "k_pct":          ("K%",      lambda v: f"{v:.1f}%"),
    "Pace":           ("P/PA",    lambda v: f"{v:.1f}"),
    "r_per_hr":       ("R/HR",    lambda v: f"{v:.2f}"),
    "non_hr_run_pct": ("NonHR%",  lambda v: f"{v:.1f}%"),
    "lob_g":          ("LOB/G",   lambda v: f"{v:.2f}"),
    "singles_g":      ("1B/G",    lambda v: f"{v:.2f}/G"),
    "GB%":            ("GB%",     lambda v: f"{v:.1f}%"),
    "IFH%":           ("IFH%",    lambda v: f"{v:.1f}%"),
    "Contact%":       ("Cont%",   lambda v: f"{v:.1f}%"),
}

# FanGraphs abbreviation → MLB API full name
TEAM_MAP_FG = {
    "ARI": "Arizona Diamondbacks",
    "ATL": "Atlanta Braves",
    "BAL": "Baltimore Orioles",
    "BOS": "Boston Red Sox",
    "CHC": "Chicago Cubs",
    "CWS": "Chicago White Sox",
    "CIN": "Cincinnati Reds",
    "CLE": "Cleveland Guardians",
    "COL": "Colorado Rockies",
    "DET": "Detroit Tigers",
    "HOU": "Houston Astros",
    "KC":  "Kansas City Royals",
    "LAA": "Los Angeles Angels",
    "LAD": "Los Angeles Dodgers",
    "MIA": "Miami Marlins",
    "MIL": "Milwaukee Brewers",
    "MIN": "Minnesota Twins",
    "NYM": "New York Mets",
    "NYY": "New York Yankees",
    "OAK": "Oakland Athletics",
    "PHI": "Philadelphia Phillies",
    "PIT": "Pittsburgh Pirates",
    "SD":  "San Diego Padres",
    "SF":  "San Francisco Giants",
    "SEA": "Seattle Mariners",
    "STL": "St. Louis Cardinals",
    "TB":  "Tampa Bay Rays",
    "TEX": "Texas Rangers",
    "TOR": "Toronto Blue Jays",
    "WSH": "Washington Nationals",
}

SHORT_NAMES = {
    "Arizona Diamondbacks":  "ARI Diamondbacks",
    "Atlanta Braves":        "ATL Braves",
    "Baltimore Orioles":     "BAL Orioles",
    "Boston Red Sox":        "BOS Red Sox",
    "Chicago Cubs":          "CHC Cubs",
    "Chicago White Sox":     "CWS White Sox",
    "Cincinnati Reds":       "CIN Reds",
    "Cleveland Guardians":   "CLE Guardians",
    "Colorado Rockies":      "COL Rockies",
    "Detroit Tigers":        "DET Tigers",
    "Houston Astros":        "HOU Astros",
    "Kansas City Royals":    "KC Royals",
    "Los Angeles Angels":    "LAA Angels",
    "Los Angeles Dodgers":   "LAD Dodgers",
    "Miami Marlins":         "MIA Marlins",
    "Milwaukee Brewers":     "MIL Brewers",
    "Minnesota Twins":       "MIN Twins",
    "New York Mets":         "NYM Mets",
    "New York Yankees":      "NYY Yankees",
    "Oakland Athletics":     "OAK Athletics",
    "Philadelphia Phillies": "PHI Phillies",
    "Pittsburgh Pirates":    "PIT Pirates",
    "San Diego Padres":      "SD Padres",
    "San Francisco Giants":  "SF Giants",
    "Seattle Mariners":      "SEA Mariners",
    "St. Louis Cardinals":   "STL Cardinals",
    "Tampa Bay Rays":        "TB Rays",
    "Texas Rangers":         "TEX Rangers",
    "Toronto Blue Jays":     "TOR Blue Jays",
    "Washington Nationals":  "WSH Nationals",
}

# ── MLB Stats API ─────────────────────────────────────────────────────────────

def get_mlb_team_ids(season):
    """Return list of (teamId, teamName) for all 30 active MLB teams."""
    url = f"{MLB_API}/teams?sportId=1&season={season}&activeStatus=Yes"
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [ERROR] Fetching teams: {e}")
        return []

    teams = []
    for t in data.get("teams", []):
        # Filter to MLB (sport 1) only, skip non-MLB entries
        sport = t.get("sport", {}).get("id")
        league = t.get("league", {}).get("name", "")
        if sport == 1 and ("League" in league or league == ""):
            teams.append((t["id"], t["name"]))

    # Deduplicate and expect 30 teams
    seen = set()
    unique = []
    for tid, name in teams:
        if tid not in seen:
            seen.add(tid)
            unique.append((tid, name))
    return unique


def get_team_hitting_stats(team_id, team_name, season):
    """Fetch season aggregate hitting stats for a single team."""
    url = (
        f"{MLB_API}/teams/{team_id}/stats"
        f"?stats=season&group=hitting&season={season}&gameType=R"
    )
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [WARN] {team_name}: {e}")
        return None

    for stat_block in data.get("stats", []):
        splits = stat_block.get("splits", [])
        # The overall season split is typically the first (and often only) entry
        # Filter out split-qualified entries (home/away/month etc.)
        for split in splits:
            if "split" not in split or split.get("split", {}).get("code") in (None, "", "S"):
                s = split.get("stat", {})
                ab = s.get("atBats", 0)
                bb = s.get("baseOnBalls", 0)
                # PA = AB + BB + HBP + SAC + SF (approximate with what we have)
                hbp = s.get("hitByPitch", 0)
                sac = s.get("sacBunts", 0)
                sf  = s.get("sacFlies", 0)
                pa  = ab + bb + hbp + sac + sf
                if pa == 0:
                    pa = ab  # fallback
                return {
                    "team_name":   team_name,
                    "team_id":     team_id,
                    "games":       s.get("gamesPlayed", 0),
                    "pa":          pa,
                    "ab":          ab,
                    "hits":        s.get("hits", 0),
                    "doubles":     s.get("doubles", 0),
                    "triples":     s.get("triples", 0),
                    "hr":          s.get("homeRuns", 0),
                    "runs":        s.get("runs", 0),
                    "sb":          s.get("stolenBases", 0),
                    "cs":          s.get("caughtStealing", 0),
                    "bb":          bb,
                    "hbp":         hbp,
                    "so":          s.get("strikeOuts", 0),
                    "lob":         s.get("leftOnBase", 0),
                    "sac":         sac,
                    "sf":          sf,
                }
    return None


def get_risp_stats(team_id, team_name, season):
    """Fetch RISP batting stats for a single team."""
    url = (
        f"{MLB_API}/teams/{team_id}/stats"
        f"?stats=season&group=hitting&season={season}&gameType=R&sitCodes=risp"
    )
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None

    for stat_block in data.get("stats", []):
        for split in stat_block.get("splits", []):
            s = split.get("stat", {})
            ab = s.get("atBats", 0)
            h  = s.get("hits", 0)
            if ab > 0:
                return h / ab
    return None


def fetch_all_mlb_stats(season):
    """Fetch hitting stats for all 30 MLB teams."""
    print(f"  Getting team list...")
    teams = get_mlb_team_ids(season)
    if not teams:
        return pd.DataFrame()

    print(f"  Found {len(teams)} teams. Fetching stats...")
    rows = []
    for team_id, team_name in teams:
        row = get_team_hitting_stats(team_id, team_name, season)
        if row:
            risp_avg = get_risp_stats(team_id, team_name, season)
            row["risp_avg"] = risp_avg
            rows.append(row)

    return pd.DataFrame(rows)


def fetch_standings(season):
    """Return dict of teamId → 'W-L' string from MLB standings API."""
    records = {}
    for league_id in [103, 104]:
        url = f"{MLB_API}/standings?leagueId={league_id}&season={season}&standingsTypes=regularSeason"
        try:
            r = requests.get(url, timeout=TIMEOUT)
            r.raise_for_status()
            for record in r.json().get("records", []):
                for tr in record.get("teamRecords", []):
                    team_id = tr.get("team", {}).get("id")
                    w       = tr.get("wins", 0)
                    l       = tr.get("losses", 0)
                    if team_id:
                        records[team_id] = f"{w}-{l}"
        except Exception as e:
            print(f"  [WARN] Standings fetch: {e}")
    return records


# ── FanGraphs / pybaseball ────────────────────────────────────────────────────

def fetch_fangraphs(season):
    """Try to fetch FanGraphs team batting via pybaseball. Returns (df, season_used, note)."""
    import pybaseball as pyb
    pyb.cache.enable()

    for s in [season, season - 1]:
        try:
            fg = pyb.team_batting(s, s)
            if fg is not None and len(fg) >= 25:
                note = "" if s == season else f" (using {s} — {season} not yet available)"
                return fg, s, note
        except Exception as e:
            pass

    return pd.DataFrame(), None, " (FanGraphs unavailable — 403 or no data)"


def normalize_pct_col(series):
    """Convert '12.5%' strings to float 12.5, or pass through floats."""
    if series.dtype == object:
        try:
            return series.str.replace("%", "", regex=False).astype(float)
        except Exception:
            pass
    return series


# ── Scoring Engine ────────────────────────────────────────────────────────────

def rank_score(series, inverse=False):
    """Best team gets score 30, worst gets score 1."""
    clean = pd.to_numeric(series, errors="coerce")
    if inverse:
        ranked = clean.rank(ascending=True,  method="min", na_option="bottom")
    else:
        ranked = clean.rank(ascending=False, method="min", na_option="bottom")
    return (31 - ranked).clip(1, 30)


def category_score(df, stat_cols, inverse_flags, ceiling):
    """Average rank-scores across available stats, normalize to ceiling."""
    score_df = pd.DataFrame(index=df.index)
    available = []
    for col, inv in zip(stat_cols, inverse_flags):
        if col in df.columns and df[col].notna().sum() >= 20:
            score_df[col] = rank_score(df[col], inverse=inv)
            available.append(col)
    if not available:
        return pd.Series(0.0, index=df.index)
    avg = score_df[available].mean(axis=1)
    return (avg / 30) * ceiling


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"\n⚾ Small Ball Power Index — {TODAY.strftime('%B %d, %Y')}")
    print("=" * 60)

    # ── 1. MLB Stats API (one row per team) ───────────────────────
    print(f"\n[1/2] MLB Stats API (season {SEASON})...")
    mlb = fetch_all_mlb_stats(SEASON)

    if mlb.empty or len(mlb) < 20:
        print("  [ERROR] Could not fetch sufficient MLB hitting data. Exiting.")
        sys.exit(1)

    print(f"  Got {len(mlb)} teams.")

    # Derived stats
    g  = mlb["games"].replace(0, np.nan)
    pa = mlb["pa"].replace(0, np.nan)

    mlb["singles"]        = mlb["hits"] - mlb["doubles"] - mlb["triples"] - mlb["hr"]
    mlb["singles_g"]      = mlb["singles"] / g
    mlb["bb_pct"]         = mlb["bb"] / pa * 100
    mlb["k_pct"]          = mlb["so"] / pa * 100
    mlb["sb_g"]           = mlb["sb"] / g
    mlb["sb_pct"]         = mlb["sb"] / (mlb["sb"] + mlb["cs"]).replace(0, np.nan) * 100
    mlb["sac_g"]          = mlb["sac"] / g
    mlb["sf_g"]           = mlb["sf"] / g
    mlb["sac_sf_g"]       = (mlb["sac"] + mlb["sf"]) / g
    mlb["lob_g"]          = mlb["lob"] / g
    mlb["non_hr_run_pct"] = np.where(
        mlb["runs"] > 0,
        (mlb["runs"] - mlb["hr"]) / mlb["runs"] * 100,
        np.nan,
    )
    mlb["r_per_hr"] = np.where(
        mlb["hr"] > 0,
        mlb["runs"] / mlb["hr"],
        mlb["runs"].max(),  # HR=0 gets best score
    )

    avg_games    = mlb["games"].median()
    small_sample = avg_games < 14

    # Fetch W-L records and merge on team_id
    print("  Fetching standings...")
    standings = fetch_standings(SEASON)
    mlb["record"] = mlb["team_id"].map(standings).fillna("—")

    # ── 2. FanGraphs (optional enhancement) ───────────────────────
    print(f"\n[2/2] FanGraphs via pybaseball...")
    fg_raw, fg_season, fg_note = fetch_fangraphs(SEASON)

    fg_available = not fg_raw.empty
    extra_cols   = {}  # col_name → series aligned to mlb index

    if fg_available:
        fg = fg_raw.copy()
        # Identify team column
        team_col = next((c for c in ["Team", "team", "teamIDfg"] if c in fg.columns), None)
        if team_col:
            fg["team_name"] = fg[team_col].map(TEAM_MAP_FG)
            fg = fg.dropna(subset=["team_name"]).copy()

            # Normalize % columns
            for col in fg.columns:
                fg[col] = normalize_pct_col(fg[col])

            # Merge into mlb
            merged = mlb.merge(fg[["team_name"] + [c for c in fg.columns if c != "team_name"]],
                               on="team_name", how="left")

            # Map expected column names (FanGraphs naming varies)
            col_map = {
                "XBT%":     ["XBT%"],
                "OOB":      ["OOB"],
                "GB%":      ["GB%"],
                "IFH%":     ["IFH%", "IFFB%"],
                "Contact%": ["Contact%"],
                "Pace":     ["Pace"],
            }
            for key, candidates in col_map.items():
                for c in candidates:
                    if c in merged.columns and merged[c].notna().sum() >= 20:
                        extra_cols[key] = merged[c].values
                        break

            mlb = merged
            print(f"  FanGraphs merged: {len(extra_cols)} extra columns available: {list(extra_cols)}")
        else:
            print("  [WARN] Could not identify team column in FanGraphs data.")
            fg_available = False
    else:
        print(f"  FanGraphs{fg_note}")

    # Add extra FanGraphs columns to mlb df
    for key, vals in extra_cols.items():
        mlb[key] = vals

    df = mlb.reset_index(drop=True)

    # ── 3. Scoring — 5-category model ────────────────────────────
    #
    # Categories ordered by "manager choice" (most → least):
    #   1. Stolen Bases & Baserunning — 30 pts
    #   2. Situational Execution      — 25 pts
    #   3. Plate Discipline           — 20 pts
    #   4. Manufacturing Runs         — 15 pts
    #   5. Contact & Profile          — 10 pts
    #
    # Each category: rank stats 1–30, average ranks within category,
    # then scale: category_score = (avg_rank / 30) * ceiling
    # FanGraphs stats used when available, skipped gracefully when not.

    df["sbpi"] = 0.0
    for cat in CATEGORIES:
        cols = [s[0] for s in cat["stats"]]
        invs = [s[1] for s in cat["stats"]]
        score = category_score(df, cols, invs, cat["ceiling"])
        df[f"cat_{cat['key']}"] = score
        df["sbpi"] += score

    # Store individual stat rank scores (30=best, 1=worst) for "best stat" display
    for cat in CATEGORIES:
        for col, inverse in cat["stats"]:
            if col in df.columns and df[col].notna().sum() >= 5:
                df[f"rnk_{col}"] = rank_score(df[col], inverse=inverse)

    df = df.sort_values("sbpi", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1

    # ── 4. Format output ──────────────────────────────────────────
    lines = []
    week_num = max(1, (TODAY - date(TODAY.year, 3, 20)).days // 7 + 1)
    fg_src   = f"FanGraphs {fg_season}" if fg_available else "FanGraphs unavailable"

    lines.append(f"# ⚾ Small Ball Power Index — Week {week_num}, {TODAY.strftime('%B %d, %Y')}")
    lines.append(f"*Data: MLB Stats API + {fg_src}{fg_note}, as of {TODAY}*")
    lines.append("")

    if small_sample:
        lines.append(
            f"> ⚠️ **Small sample warning** — teams have played a median of "
            f"{avg_games:.0f} games. Rankings are volatile early-season indicators."
        )
        lines.append("")

    if not fg_available:
        lines.append(
            "> ⚠️ **FanGraphs unavailable** — XBT%, OOB, GB%, IFH%, Contact%, and Pitches/PA "
            "are skipped. Affected categories scored on available MLB Stats API stats only."
        )
        lines.append("")

    # Rankings table
    lines.append("## Rankings")
    lines.append("")
    table_rows = []
    for _, row in df.iterrows():
        short = SHORT_NAMES.get(row["team_name"], row["team_name"])
        table_rows.append([
            int(row["rank"]),
            short,
            row.get("record", "—"),
            f"{row['sbpi']:.1f}",
            f"{row['cat_baserunning']:.1f}",
            f"{row['cat_situational']:.1f}",
            f"{row['cat_discipline']:.1f}",
            f"{row['cat_manufacturing']:.1f}",
            f"{row['cat_contact']:.1f}",
        ])

    hdrs = ["Rank", "Team", "W-L", "SBPI", "Base (30)", "Sit (25)", "Disc (20)", "Mfg (15)", "Cnt (10)"]
    lines.append(tabulate(table_rows, headers=hdrs, tablefmt="github"))
    lines.append("")

    def fmt_pct(val, scale=1):
        if pd.isna(val): return "N/A"
        return f"{val*scale:.1f}%"

    def fmt_avg(val):
        if pd.isna(val): return "N/A"
        return f".{int(round(val * 1000)):03d}"

    # Top 5
    lines.append("## 🏆 Top 5 — What's Making Them Work")
    lines.append("")
    for _, row in df.head(5).iterrows():
        short = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sb_pct_str = f"{row['sb_pct']:.0f}%" if pd.notna(row["sb_pct"]) else "N/A"
        risp_str   = f".{int(round(row['risp_avg']*1000)):03d}" if pd.notna(row.get("risp_avg")) and row.get("risp_avg", 0) > 0 else "N/A"
        lines.append(
            f"**#{int(row['rank'])} {short}** ({row.get('record','—')}) SBPI: {row['sbpi']:.1f} — "
            f"SB {row['sb_g']:.2f}/G {sb_pct_str} · SAC {row['sac_g']:.2f}/G · SF {row['sf_g']:.2f}/G · "
            f"RISP {risp_str} · BB% {row['bb_pct']:.1f}% · K% {row['k_pct']:.1f}%"
        )
        lines.append("")

    # Bottom 5
    lines.append("## ⚠️ Bottom 5 — Where Small Ball Goes to Die")
    lines.append("")
    for _, row in df.tail(5).sort_values("sbpi").iterrows():
        short = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sb_pct_str = f"{row['sb_pct']:.0f}%" if pd.notna(row["sb_pct"]) else "N/A"
        lines.append(
            f"**#{int(row['rank'])} {short}** ({row.get('record','—')}) SBPI: {row['sbpi']:.1f} — "
            f"SB {row['sb_g']:.2f}/G {sb_pct_str} · SAC {row['sac_g']:.2f}/G · SF {row['sf_g']:.2f}/G · "
            f"BB% {row['bb_pct']:.1f}% · K% {row['k_pct']:.1f}%"
        )
        lines.append("")

    # Movers
    lines.append("## 📈 Week-Over-Week Movers")
    lines.append("")
    current = {
        SHORT_NAMES.get(row["team_name"], row["team_name"]): (int(row["rank"]), row["sbpi"])
        for _, row in df.iterrows()
    }
    prev_date, previous = load_previous(OUT_DIR, TODAY, hdrs)
    lines.extend(movers_lines(current, previous, prev_date))
    lines.append("")

    # Play of the week
    lines.append("## 🎯 Small Ball Play of the Week")
    lines.append("")
    lines.append(
        "*Automated news search unavailable. "
        "Check MLB.com game recaps and highlights for this week's standout small-ball moment.*"
    )
    lines.append("")

    # Stats key
    lines.append("---")
    lines.append("")
    lines.append("### Stats Used")
    lines.append("")
    lines.append("| Category | Weight | Stats | Source |")
    lines.append("|----------|--------|-------|--------|")
    lines.append("| Stolen Bases & Baserunning | 30 pts | SB/G · SB% · XBT%* · OOB* | MLB API + FG* |")
    lines.append("| Situational Execution      | 25 pts | SAC Bunts/G · Sac Flies/G · RISP AVG | MLB Stats API |")
    lines.append("| Plate Discipline           | 20 pts | BB% · K% · Pitches/PA* | MLB API + FG* |")
    lines.append("| Manufacturing Runs         | 15 pts | Runs/HR · Non-HR Run% · LOB/G | MLB Stats API |")
    lines.append("| Contact & Profile          | 10 pts | 1B/G · GB%* · IFH%* · Contact%* | MLB API + FG* |")
    lines.append("")
    lines.append("*\\* FanGraphs stats — used when available, skipped gracefully when not.*")
    lines.append("")
    lines.append("*Scoring: stats rank all 30 teams (best=30, worst=1). Ranks averaged within each category, normalized to category ceiling. All five categories sum to SBPI out of 100.*")

    output = "\n".join(lines)

    # Print
    print("\n" + "=" * 60)
    print(output)

    # Save markdown
    out_path = f"{OUT_DIR}/sbpi_rankings_{TODAY}.md"
    with open(out_path, "w") as f:
        f.write(output)
    print(f"\n\n✓ Saved: {out_path}")

    # Generate social graphics
    print("\nGenerating social graphics...")
    generate_social_graphics(df, week_num, TODAY, small_sample, avg_games, fg_available)



# ── Social Graphics ───────────────────────────────────────────────────────────

def generate_social_graphics(df, week_num, today, small_sample, avg_games, fg_available):
    """Generate 3 social-ready PNG cards."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("  [SKIP] Pillow not available.")
        return

    # ── Palette ───────────────────────────────────────────────────
    BG     = (10,  22,  40)
    BG2    = (16,  30,  52)
    GOLD   = (245, 166,  35)
    WHITE  = (255, 255, 255)
    SUB    = (130, 148, 165)
    GRID   = (28,  45,  68)
    TEAL   = (0,   163, 224)
    BLUE   = (74,  143, 204)
    SLATE  = (80,  98,  118)

    def tier_color(rank, leader_color=None):
        # If a leader color is set, use it for all ranks (unified scheme)
        if leader_color:
            return leader_color
        if rank <= 5:  return GOLD
        if rank <= 15: return TEAL
        if rank <= 25: return BLUE
        return SLATE

    # ── Font loader ───────────────────────────────────────────────
    def gf(size, bold=False):
        candidates = [
            ("/System/Library/Fonts/SFNSDisplay.ttf", 0),
            ("/System/Library/Fonts/SFNSText.ttf", 0),
            ("/System/Library/Fonts/Helvetica.ttc", 1 if bold else 0),
            ("/Library/Fonts/Arial Bold.ttf" if bold else "/Library/Fonts/Arial.ttf", 0),
            ("/System/Library/Fonts/Geneva.ttf", 0),
        ]
        for path, idx in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size, index=idx)
                except Exception:
                    pass
        try:
            return ImageFont.load_default(size=size)
        except Exception:
            return ImageFont.load_default()

    F = {
        "title":  gf(50, bold=True),
        "h2":     gf(28, bold=True),
        "h3":     gf(22, bold=True),
        "body":   gf(22),
        "sm":     gf(17),
        "xs":     gf(14),
        "rank":   gf(19, bold=True),
        "score":  gf(23, bold=True),
    }

    def tw(d, text, font):
        bb = d.textbbox((0, 0), text, font=font)
        return bb[2] - bb[0]

    def th(d, text, font):
        bb = d.textbbox((0, 0), text, font=font)
        return bb[3] - bb[1]

    def cx(d, cx_, y, text, font, color):
        w = tw(d, text, font)
        d.text((cx_ - w // 2, y), text, font=font, fill=color)

    def rx(d, rx_, y, text, font, color):
        w = tw(d, text, font)
        d.text((rx_ - w, y), text, font=font, fill=color)

    PAD = 44

    def draw_header(d, W, title, subtitle, label, y=38):
        cx(d, W // 2, y, title, F["title"], WHITE)
        y += 64
        cx(d, W // 2, y, subtitle, F["h3"], GOLD)
        y += 32
        if label:
            cx(d, W // 2, y, label, F["sm"], SUB)
            y += 26
        d.rectangle([PAD, y, W - PAD, y + 2], fill=GOLD)
        return y + 14

    def draw_footer(d, W, y, small_sample, avg_games):
        d.rectangle([PAD, y, W - PAD, y + 1], fill=GRID)
        y += 14
        if small_sample:
            warn = f"Early season · {avg_games:.0f} games median · rankings volatile"
            cx(d, W // 2, y, warn, F["xs"], GOLD)
            y += 22
        cx(d, W // 2, y, "Data: MLB Stats API  ·  github.com/jamesonphilip/sbpi-rankings", F["xs"], SUB)

    # ══════════════════════════════════════════════════════════════
    # CARD 1a & 1b — Full 30-team rankings split into two 1080×1080
    # Rank circle · team name · big colored score · thin bar
    # ══════════════════════════════════════════════════════════════
    F_C1_NAME  = gf(22, bold=True)
    F_C1_SCORE = gf(28, bold=True)

    def draw_half_card(teams_slice, label, out_path, accent=GOLD):
        W, H = 1080, 1080
        img  = Image.new("RGB", (W, H), BG)
        d    = ImageDraw.Draw(img)

        # Brand pill
        pf_ = gf(15, bold=True)
        pt_ = "SBPI"
        ptw_= tw(d, pt_, pf_)
        pp_ = 10
        d.rounded_rectangle([W - PAD - ptw_ - pp_*2, 24,
                              W - PAD,                 24 + 26], radius=5, fill=GOLD)
        d.text((W - PAD - ptw_ - pp_, 29), pt_, font=pf_, fill=BG)

        # Header
        y_ = 26
        cx(d, W // 2, y_, "SMALL BALL POWER INDEX", F["title"], WHITE)
        y_ += 58
        cx(d, W // 2, y_, f"Week {week_num}  ·  {today.strftime('%B %d, %Y')}", F["h3"], GOLD)
        y_ += 28
        cx(d, W // 2, y_, label, F["sm"], SUB)
        y_ += 26
        d.rectangle([PAD, y_, W - PAD, y_ + 2], fill=GOLD)
        y_ += 12

        # Layout — score sits right of bar with no gap
        BADGE_CX_ = PAD + 24
        NAME_X_   = PAD + 56
        SCORE_RX_ = W - PAD
        # Score width reserved
        SCORE_F_  = F_C1_SCORE
        SCORE_W_  = tw(d, "88.8", SCORE_F_)   # max expected width
        BAR_X_    = NAME_X_
        BAR_END_  = SCORE_RX_ - SCORE_W_ - 14  # bar runs right up to score
        BAR_W_    = BAR_END_ - BAR_X_
        ROW_      = 52

        for _, row_ in teams_slice.iterrows():
            rk_   = int(row_["rank"])
            name_ = SHORT_NAMES.get(row_["team_name"], row_["team_name"])
            sbpi_ = row_["sbpi"]
            rc_   = accent  # unified color — matches #1 team

            if rk_ % 2 == 0:
                d.rectangle([0, y_, W, y_ + ROW_], fill=BG2)

            # Rank circle
            bcy_ = y_ + ROW_ // 2
            d.ellipse([BADGE_CX_-20, bcy_-20, BADGE_CX_+20, bcy_+20], fill=rc_)
            rs_  = str(rk_)
            rf_  = gf(15, bold=True)
            d.text((BADGE_CX_ - tw(d,rs_,rf_)//2,
                    bcy_       - th(d,rs_,rf_)//2), rs_, font=rf_, fill=BG)

            # Team name + record
            d.text((NAME_X_, y_ + 7), name_, font=F_C1_NAME, fill=WHITE)
            rec_ = str(row_.get("record", "—"))
            d.text((NAME_X_ + tw(d, name_ + "  ", F_C1_NAME), y_ + 11),
                   rec_, font=F["xs"], fill=SUB)

            # Score — right-aligned, vertically centered
            ss_  = f"{sbpi_:.1f}"
            sw_  = tw(d, ss_, SCORE_F_)
            d.text((SCORE_RX_ - sw_,
                    y_ + (ROW_ - th(d, ss_, SCORE_F_))//2), ss_, font=SCORE_F_, fill=rc_)

            # Bar — fills space between name col and score, tight
            bw_  = int((sbpi_ / 100) * BAR_W_)
            by_  = y_ + 34
            d.rounded_rectangle([BAR_X_, by_, BAR_END_, by_ + 10], radius=3, fill=GRID)
            if bw_ > 0:
                d.rounded_rectangle([BAR_X_, by_, BAR_X_ + bw_, by_ + 10], radius=3, fill=rc_)

            d.rectangle([PAD, y_ + ROW_ - 1, W - PAD, y_ + ROW_], fill=GRID)
            y_ += ROW_

        # Footer
        y_ += 12
        d.rectangle([PAD, y_, W - PAD, y_ + 1], fill=GRID)
        y_ += 12
        if small_sample:
            cx(d, W // 2, y_, f"Early season · {avg_games:.0f} games median · rankings volatile", F["xs"], GOLD)
            y_ += 20
        cx(d, W // 2, y_, "Data: MLB Stats API  ·  sbpi-rankings", F["xs"], SUB)

        img.save(out_path)

    # Use #1 team's tier color as the unified accent for all rankings cards
    leader_color = tier_color(1)

    top15 = df[df["rank"] <= 15]
    bot15 = df[df["rank"] > 15]

    p1a = f"{OUT_DIR}/sbpi_1to15_{today}.png"
    p1b = f"{OUT_DIR}/sbpi_16to30_{today}.png"
    draw_half_card(top15,  "Teams 1–15",  p1a, accent=leader_color)
    draw_half_card(bot15,  "Teams 16–30", p1b, accent=leader_color)
    print(f"  ✓ Rankings 1–15:       {p1a}")
    print(f"  ✓ Rankings 16–30:      {p1b}")

    # ══════════════════════════════════════════════════════════════
    # CARD 2 — Top 10  (1080 × 1350)  Clean / no category bars
    # Hierarchy: rank circle → team name → big score → 4 key stats
    # ══════════════════════════════════════════════════════════════
    W2, H2 = 1080, 1350
    img2 = Image.new("RGB", (W2, H2), BG)
    d2   = ImageDraw.Draw(img2)

    # Brand pill
    pf2  = gf(16, bold=True)
    pt2  = "SBPI"
    ptw2 = tw(d2, pt2, pf2)
    pp2  = 10
    d2.rounded_rectangle([W2 - PAD - ptw2 - pp2*2, 26,
                           W2 - PAD,                 26 + 28], radius=5, fill=GOLD)
    d2.text((W2 - PAD - ptw2 - pp2, 31), pt2, font=pf2, fill=BG)

    # Header
    y = 28
    cx(d2, W2 // 2, y, "SMALL BALL POWER INDEX", F["title"], WHITE)
    y += 62
    cx(d2, W2 // 2, y, f"Top 10  ·  Week {week_num}  ·  {today.strftime('%B %d, %Y')}", F["h3"], GOLD)
    y += 34
    d2.rectangle([PAD, y, W2 - PAD, y + 2], fill=GOLD)
    y += 14

    F_NAME  = gf(24, bold=True)
    F_SCORE = gf(44, bold=True)
    F_SLBL  = gf(13)
    F_SVAL  = gf(17, bold=True)

    BADGE_CX2 = PAD + 28
    NAME_X2   = PAD + 66
    SCORE_RX2 = W2 - PAD
    ROW2      = 130

    for _, row in df.head(10).iterrows():
        rk   = int(row["rank"])
        name = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sbpi = row["sbpi"]
        rc   = tier_color(rk)

        if rk % 2 == 0:
            d2.rectangle([0, y, W2, y + ROW2], fill=BG2)

        # Rank circle
        bcy2 = y + ROW2 // 2
        d2.ellipse([BADGE_CX2-24, bcy2-24, BADGE_CX2+24, bcy2+24], fill=rc)
        rs2 = str(rk)
        d2.text((BADGE_CX2 - tw(d2,rs2,F["h3"])//2,
                 bcy2      - th(d2,rs2,F["h3"])//2), rs2, font=F["h3"], fill=BG)

        # Team name + record
        name_y = y + 12
        d2.text((NAME_X2, name_y), name, font=F_NAME, fill=WHITE)
        rec = str(row.get("record", "—"))
        d2.text((NAME_X2 + tw(d2, name + "  ", F_NAME), name_y + 5),
                rec, font=F["sm"], fill=SUB)

        # SBPI score — large, right-aligned, vertically centered
        ss = f"{sbpi:.1f}"
        d2.text((SCORE_RX2 - tw(d2, ss, F_SCORE), y + (ROW2 - th(d2, ss, F_SCORE))//2 - 4),
                ss, font=F_SCORE, fill=rc)

        # 4 key stats with category score badge after each
        sb_pct    = row.get("sb_pct")
        risp      = row.get("risp_avg")
        sb_g      = row.get("sb_g", 0) or 0

        sb_val   = f"{sb_g:.2f}"
        if pd.notna(sb_pct): sb_val += f" ({sb_pct:.0f}%)"
        risp_val = f".{int(round(risp*1000)):03d}" if pd.notna(risp) and risp > 0 else "—"

        # For each category, find the stat this team ranks best in
        def best_stat_in_cat(cat_def, row):
            best_col, best_score = None, -1
            for col, _ in cat_def["stats"]:
                s = row.get(f"rnk_{col}")
                if s is not None and pd.notna(s) and float(s) > best_score:
                    best_score = float(s)
                    best_col   = col
            return best_col, best_score

        CAT_LABELS = {
            "baserunning":   "BASERUN",
            "situational":   "SIT",
            "discipline":    "DISCIP",
            "manufacturing": "MFG RNS",
            "contact":       "CONTACT",
        }

        stats5 = []
        for cat in CATEGORIES:
            best_col, best_score = best_stat_in_cat(cat, row)
            cat_lbl = CAT_LABELS[cat["key"]]
            if best_col and best_col in STAT_META:
                stat_lbl, fmt_fn = STAT_META[best_col]
                raw_val = row.get(best_col)
                val_str = fmt_fn(raw_val) if pd.notna(raw_val) else "—"
                rnk_str = f"{int(best_score)}/30"
                stats5.append((f"{cat_lbl}·{stat_lbl}", val_str, rnk_str))
            else:
                stats5.append((cat_lbl, "—", "—"))

        F_RNK  = gf(12, bold=True)
        stat_y = name_y + 34
        stat_x = NAME_X2
        for lbl4, val4, rnk_txt in stats5:
            d2.text((stat_x, stat_y),      lbl4,    font=F_SLBL, fill=SUB)
            d2.text((stat_x, stat_y + 17), val4,    font=F_SVAL, fill=WHITE)
            d2.text((stat_x, stat_y + 33), rnk_txt, font=F_RNK,  fill=GOLD)
            adv = max(tw(d2, val4, F_SVAL), tw(d2, rnk_txt, F_RNK))
            stat_x += adv + 28
            # wrap to second line if needed
            if stat_x > W2 - PAD - 120:
                stat_x  = NAME_X2
                stat_y += 38

        # Row divider
        d2.rectangle([PAD, y + ROW2 - 1, W2 - PAD, y + ROW2], fill=GRID)
        y += ROW2

    # Footer
    y += 18
    d2.rectangle([PAD, y, W2 - PAD, y + 2], fill=GOLD)
    y += 16
    for line in [
        "Each stat ranks all 30 teams · best = 30 pts · worst = 1 pt",
        "Score = (rank / 30) × weight · all five stats sum to 100",
        "Baserunning 30  ·  Situational 25  ·  Discipline 20  ·  Mfg Runs 15  ·  Contact 10",
    ]:
        cx(d2, W2 // 2, y, line, F["xs"], SUB)
        y += 22
    y += 8
    if small_sample:
        cx(d2, W2 // 2, y, f"⚠  Early season · {avg_games:.0f} games median · rankings volatile", F["xs"], GOLD)
        y += 22
    cx(d2, W2 // 2, y, "Data: MLB Stats API  ·  sbpi-rankings", F["xs"], SUB)

    p2 = f"{OUT_DIR}/sbpi_top10_{today}.png"
    img2.save(p2)
    print(f"  ✓ Top 10 detail card:  {p2}")

    # ══════════════════════════════════════════════════════════════
    # CARD 3 — SBPI Explainer  (1080 × 1350)
    # ══════════════════════════════════════════════════════════════
    W3, H3 = 1080, 1350
    img3 = Image.new("RGB", (W3, H3), BG)
    d3   = ImageDraw.Draw(img3)

    y = 44
    cx(d3, W3 // 2, y, "SMALL BALL POWER INDEX", F["title"], WHITE)
    y += 64
    cx(d3, W3 // 2, y, "How is the SBPI calculated?", F["h2"], GOLD)
    y += 38
    for line in [
        "A weekly composite metric ranking all 30 MLB teams",
        "on their tendency to manufacture runs through contact,",
        "baserunning, and situational play — not home runs.",
        "Higher SBPI = stronger small-ball identity.  Scale: 0–100.",
    ]:
        cx(d3, W3 // 2, y, line, F["sm"], SUB)
        y += 24
    y += 10
    d3.rectangle([PAD, y, W3 - PAD, y + 2], fill=GOLD)
    y += 18

    # Category blocks
    CATS = [
        ("STOLEN BASES & BASERUNNING", "30 pts", GOLD,
         "SB/G  ·  SB Success %  ·  Extra Bases Taken %*  ·  Outs on Base* (lower=better)"),
        ("SITUATIONAL EXECUTION",      "25 pts", TEAL,
         "Sacrifice Bunts/G  ·  Sac Flies/G  ·  RISP Batting Average"),
        ("PLATE DISCIPLINE",           "20 pts", (80, 200, 120),
         "Walk %  ·  K% (lower=better)  ·  Pitches per PA*"),
        ("MANUFACTURING RUNS",         "15 pts", (220, 110, 60),
         "Runs per HR  ·  % Non-HR Runs  ·  LOB per Game (lower=better)"),
        ("CONTACT & PROFILE",          "10 pts", (160, 100, 220),
         "1B/G  ·  GB%*  ·  Infield Hit %*  ·  Overall Contact %*"),
    ]

    for cat_name, pts, color, stats_line in CATS:
        # Color stripe
        d3.rectangle([PAD, y, PAD + 6, y + 64], fill=color)
        d3.text((PAD + 18, y + 4),  cat_name,   font=F["h3"],  fill=WHITE)
        rx(d3, W3 - PAD,  y + 4,  pts,          F["h3"],  color)
        d3.text((PAD + 18, y + 36), stats_line,  font=F["sm"],  fill=SUB)
        y += 74
        d3.rectangle([PAD, y, W3 - PAD, y + 1], fill=GRID)
        y += 14

    # Scoring method
    y += 8
    cx(d3, W3 // 2, y, "SCORING METHOD", F["h3"], WHITE)
    y += 32
    for line in [
        "Each stat ranks all 30 teams (1–30). Best team = 30 points.",
        "Ranks averaged within each category, normalized to its ceiling.",
        "Five categories sum to a final SBPI out of 100.",
        "* FanGraphs stats — used when available, skipped gracefully when not.",
    ]:
        cx(d3, W3 // 2, y, line, F["sm"], SUB)
        y += 24

    y += 14
    d3.rectangle([PAD, y, W3 - PAD, y + 2], fill=GOLD)
    y += 16
    cx(d3, W3 // 2, y, f"Updated weekly  ·  Data: MLB Stats API + FanGraphs", F["sm"], SUB)
    y += 26
    cx(d3, W3 // 2, y, "github.com/jamesonphilip/sbpi-rankings", F["sm"], GOLD)

    p3 = f"{OUT_DIR}/sbpi_explainer_{today}.png"
    img3.save(p3)
    print(f"  ✓ Explainer card:      {p3}")

    # ── Written explainer (caption-ready text) ────────────────────
    explainer_text = f"""SMALL BALL POWER INDEX — SBPI Explainer
Week {week_num} · {today.strftime('%B %d, %Y')}

What is the SBPI?
A weekly composite metric ranking all 30 MLB teams on how well they manufacture runs through contact, baserunning, and situational play — without relying on home runs. Higher SBPI = stronger small-ball identity.

HOW IT'S SCORED (0–100 scale):

⚾ CONTACT & DISCIPLINE — 25 pts
Singles/G · Walk % · Strikeout % (lower=better) · Pitches/PA

🏃 BASERUNNING & STOLEN BASES — 25 pts
SB/G · SB Success % · Extra Bases Taken % · Outs on Base

🎯 SITUATIONAL EXECUTION — 20 pts
Sacrifice Bunts/G · Sac Flies/G · Batting Avg with RISP

🏭 MANUFACTURING RUNS — 15 pts
Runs per HR · % of Runs Without HR · LOB/G (lower=better)

⛏ GROUND BALL PROFILE — 10 pts
GB% · Infield Hit % · Overall Contact %

🌟 SMALL BALL IDENTITY BONUS — 5 pts
Top-10 in SB, SAC+SF, elite SB%, power-light offense

SCORING METHOD:
Each stat ranks all 30 teams. Best = 30 pts, worst = 1 pt.
Scores averaged within each category and normalized to its ceiling.
Categories sum to final SBPI out of 100.

Data: MLB Stats API + FanGraphs via pybaseball
Updated weekly · github.com/jamesonphilip/sbpi-rankings
"""
    ep = f"{OUT_DIR}/sbpi_explainer_{today}.txt"
    with open(ep, "w") as f:
        f.write(explainer_text)
    print(f"  ✓ Explainer text:      {ep}")


if __name__ == "__main__":
    main()
