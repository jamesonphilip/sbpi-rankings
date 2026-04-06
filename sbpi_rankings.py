#!/usr/bin/env python3
"""
Small Ball Power Index (SBPI) — Weekly MLB Rankings
Scores all 30 MLB teams on small-ball identity across 6 categories.
Run: python3 sbpi_rankings.py
"""

import subprocess
import sys

def install_packages():
    packages = ["pybaseball", "pandas", "requests", "numpy", "tabulate"]
    print("Checking/installing dependencies...")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install"] + packages
        + ["-q", "--break-system-packages"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

install_packages()

import requests
import pandas as pd
import numpy as np
from datetime import date
from tabulate import tabulate

# ── Constants ─────────────────────────────────────────────────────────────────

TODAY    = date.today()
SEASON   = TODAY.year
MLB_API  = "https://statsapi.mlb.com/api/v1"
TIMEOUT  = 15

CATEGORY_CEILINGS = {"cat1": 25, "cat2": 25, "cat3": 20, "cat4": 15, "cat5": 10, "cat6": 5}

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

    avg_games   = mlb["games"].median()
    small_sample = avg_games < 14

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

    # ── 3. Scoring ────────────────────────────────────────────────

    # Category 1: Contact & Plate Discipline (25 pts)
    # 1B/G, BB%, K% (inv), P/PA, [Contact%]
    c1_cols = ["singles_g", "bb_pct", "k_pct"]
    c1_inv  = [False, False, True]
    if "Pace" in df.columns:
        c1_cols.append("Pace"); c1_inv.append(False)
    if "Contact%" in df.columns:
        c1_cols.append("Contact%"); c1_inv.append(False)
    df["cat1"] = category_score(df, c1_cols, c1_inv, CATEGORY_CEILINGS["cat1"])

    # Category 2: Baserunning & Stolen Bases (25 pts)
    # SB/G, SB%, XBT%, OOB (inv)
    c2_cols = ["sb_g", "sb_pct"]
    c2_inv  = [False, False]
    if "XBT%" in df.columns:
        c2_cols.append("XBT%"); c2_inv.append(False)
    if "OOB" in df.columns:
        c2_cols.append("OOB"); c2_inv.append(True)
    df["cat2"] = category_score(df, c2_cols, c2_inv, CATEGORY_CEILINGS["cat2"])

    # Category 3: Situational Execution (20 pts)
    # SAC/G, SF/G, SAC+SF/G (composite), RISP_AVG, [Contact%]
    c3_cols = ["sac_g", "sf_g", "sac_sf_g", "risp_avg"]
    c3_inv  = [False, False, False, False]
    if "Contact%" in df.columns:
        c3_cols.append("Contact%"); c3_inv.append(False)
    df["cat3"] = category_score(df, c3_cols, c3_inv, CATEGORY_CEILINGS["cat3"])

    # Category 4: Manufacturing Runs (15 pts)
    # R/HR, NonHR Run%, LOB/G (inv)
    df["cat4"] = category_score(
        df,
        ["r_per_hr", "non_hr_run_pct", "lob_g"],
        [False, False, True],
        CATEGORY_CEILINGS["cat4"],
    )

    # Category 5: Ground Ball & Contact Profile (10 pts)
    c5_cols = []
    c5_inv  = []
    for col, inv in [("GB%", False), ("IFH%", False), ("Contact%", False)]:
        if col in df.columns and df[col].notna().sum() >= 20:
            c5_cols.append(col); c5_inv.append(inv)
    df["cat5"] = category_score(df, c5_cols, c5_inv, CATEGORY_CEILINGS["cat5"]) if c5_cols else 0.0

    # Category 6: Small Ball Identity Bonus (5 pts — stat-based proxies)
    sb_rank  = df["sb_g"].rank(ascending=False, method="min")
    sac_rank = df["sac_sf_g"].rank(ascending=False, method="min")
    hr_rank  = df["hr"].rank(ascending=True, method="min")  # fewer HR = more power-light

    bonus = pd.Series(0, index=df.index)
    bonus += (sb_rank  <= 10).astype(int)
    bonus += (sac_rank <= 10).astype(int)
    bonus += ((sb_rank <= 10) & (sac_rank <= 10)).astype(int)  # combo
    bonus += (df["sb_pct"].fillna(0) > 78).astype(int)        # elite SB efficiency
    bonus += (hr_rank  <= 10).astype(int)                      # power-light identity
    df["cat6"] = bonus.clip(0, 5)

    df["sbpi"] = df["cat1"] + df["cat2"] + df["cat3"] + df["cat4"] + df["cat5"] + df["cat6"]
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
            "> ⚠️ **FanGraphs unavailable** — BB% and K% computed from MLB Stats API. "
            "Category 5 (GB Profile) skipped. Weights redistributed proportionally within affected categories."
        )
        lines.append("")

    lines.append(
        "> *Category 6 uses stat-based proxies: top-10 in SB/G, SAC+SF/G, combo of both, "
        "SB% >78%, and bottom-10 in HR (power-light identity).*"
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
            f"{row['sbpi']:.1f}",
            f"{row['cat1']:.1f}",
            f"{row['cat2']:.1f}",
            f"{row['cat3']:.1f}",
            f"{row['cat4']:.1f}",
            f"{row['cat5']:.1f}",
            int(row["cat6"]),
        ])

    hdrs = ["Rank", "Team", "SBPI", "Contact & Disc", "Baserunning",
            "Situational", "Mfg Runs", "GB Profile", "Bonus"]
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
        risp_str   = fmt_avg(row["risp_avg"])
        nhr_str    = f"{row['non_hr_run_pct']:.0f}%" if pd.notna(row["non_hr_run_pct"]) else "N/A"
        lines.append(
            f"**#{int(row['rank'])} {short}** (SBPI: {row['sbpi']:.1f}) — "
            f"{row['singles_g']:.2f} 1B/G, {row['sb_g']:.2f} SB/G ({sb_pct_str} SB%), "
            f"{row['sac_g']:.2f} SAC/G + {row['sf_g']:.2f} SF/G, RISP {risp_str}. "
            f"{nhr_str} of runs manufactured without HR. "
            f"BB% {row['bb_pct']:.1f}, K% {row['k_pct']:.1f}."
        )
        lines.append("")

    # Bottom 5
    lines.append("## ⚠️ Bottom 5 — Living and Dying by the Long Ball")
    lines.append("")
    for _, row in df.tail(5).sort_values("sbpi").iterrows():
        short = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sb_pct_str = f"{row['sb_pct']:.0f}%" if pd.notna(row["sb_pct"]) else "N/A"
        nhr_str    = f"{row['non_hr_run_pct']:.0f}%" if pd.notna(row["non_hr_run_pct"]) else "N/A"
        lines.append(
            f"**#{int(row['rank'])} {short}** (SBPI: {row['sbpi']:.1f}) — "
            f"{row['singles_g']:.2f} 1B/G, {row['sb_g']:.2f} SB/G ({sb_pct_str} SB%), "
            f"BB% {row['bb_pct']:.1f}, K% {row['k_pct']:.1f}. "
            f"Only {nhr_str} of runs come without HR support. "
            f"Baserunning score {row['cat2']:.1f}/25."
        )
        lines.append("")

    # Movers
    lines.append("## 📈 Week-Over-Week Movers")
    lines.append("")
    lines.append(
        "*No prior-week data stored yet. Re-run this script weekly to track movement. "
        "The output .md file is timestamped for comparison.*"
    )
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
    lines.append("| Category | Stats | Source |")
    lines.append("|----------|-------|--------|")
    c1_used = ", ".join(c1_cols)
    c2_used = ", ".join(c2_cols)
    c3_used = ", ".join(c3_cols)
    c5_used = ", ".join(c5_cols) if c5_cols else "skipped (no data)"
    lines.append(f"| Contact & Disc (25 pts) | {c1_used} | MLB API + {'FG' if fg_available else 'API'} |")
    lines.append(f"| Baserunning (25 pts) | {c2_used} | MLB API + {'FG' if fg_available else 'API'} |")
    lines.append(f"| Situational (20 pts) | {c3_used} | MLB API |")
    lines.append(f"| Mfg Runs (15 pts) | r_per_hr, non_hr_run_pct, lob_g | MLB API |")
    lines.append(f"| GB Profile (10 pts) | {c5_used} | {'FG' if c5_cols else 'N/A'} |")
    lines.append(f"| Bonus (5 pts) | Top-10 SB/G, SAC+SF/G, combo, SB%>78%, HR-light | MLB API |")

    output = "\n".join(lines)

    # Print
    print("\n" + "=" * 60)
    print(output)

    # Save
    out_path = f"/Users/jameson/Desktop/sbpi_rankings_{TODAY}.md"
    with open(out_path, "w") as f:
        f.write(output)
    print(f"\n\n✓ Saved: {out_path}")


if __name__ == "__main__":
    main()
