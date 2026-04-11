#!/usr/bin/env python3
"""
Small Ball Power Index (SBPI) — Weekly MLB Rankings
Scores all 30 MLB teams on small-ball identity across 6 categories.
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

# ── Constants ─────────────────────────────────────────────────────────────────

TODAY    = date.today()
SEASON   = TODAY.year
MLB_API  = "https://statsapi.mlb.com/api/v1"
TIMEOUT  = 15
OUT_DIR  = os.path.dirname(os.path.abspath(__file__))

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

    def tier_color(rank):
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
    # CARD 1 — Full 30-team rankings  (1080 × 1920)
    # ══════════════════════════════════════════════════════════════
    W1, H1 = 1080, 1920
    img1 = Image.new("RGB", (W1, H1), BG)
    d1   = ImageDraw.Draw(img1)

    y = draw_header(
        d1, W1,
        "SMALL BALL POWER INDEX",
        f"Week {week_num}  ·  {today.strftime('%B %d, %Y')}",
        "All 30 MLB Teams  ·  Season-to-Date",
    )

    # Column header row
    C_RANK = PAD
    C_TEAM = PAD + 58
    C_SCOR = W1 - PAD - 240
    C_BAR  = C_SCOR + 70
    BAR_W1 = W1 - PAD - C_BAR

    d1.text((C_RANK, y), "#",    font=F["xs"], fill=SUB)
    d1.text((C_TEAM, y), "TEAM", font=F["xs"], fill=SUB)
    rx(d1, C_SCOR + 58, y, "SBPI", F["xs"], SUB)
    y += 20
    d1.rectangle([PAD, y, W1 - PAD, y + 1], fill=GRID)
    y += 8

    ROW = 50
    for _, row in df.iterrows():
        rk   = int(row["rank"])
        name = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sbpi = row["sbpi"]
        rc   = tier_color(rk)

        if rk % 2 == 0:
            d1.rectangle([0, y - 4, W1, y + ROW - 4], fill=BG2)

        # Rank
        rs = str(rk)
        d1.text((C_RANK + max(0, 28 - tw(d1, rs, F["rank"])), y + 7), rs, font=F["rank"], fill=rc)

        # Team
        d1.text((C_TEAM, y + 7), name, font=F["body"], fill=WHITE)

        # Score
        rx(d1, C_SCOR + 60, y + 7, f"{sbpi:.1f}", F["score"], rc)

        # Bar
        bw = int((sbpi / 100) * BAR_W1)
        by = y + 13
        d1.rectangle([C_BAR, by, C_BAR + BAR_W1, by + 22], fill=GRID)
        if bw > 0:
            d1.rectangle([C_BAR, by, C_BAR + bw, by + 22], fill=rc)

        y += ROW

    draw_footer(d1, W1, y + 12, small_sample, avg_games)
    p1 = f"{OUT_DIR}/sbpi_full_{today}.png"
    img1.save(p1)
    print(f"  ✓ Full rankings card:  {p1}")

    # ══════════════════════════════════════════════════════════════
    # CARD 2 — Top 10 detail  (1080 × 1600)
    # ══════════════════════════════════════════════════════════════
    W2, H2 = 1080, 1600
    img2 = Image.new("RGB", (W2, H2), BG)
    d2   = ImageDraw.Draw(img2)

    y = draw_header(
        d2, W2,
        "SMALL BALL POWER INDEX",
        f"Top 10  ·  Week {week_num}  ·  {today.strftime('%B %d, %Y')}",
        None,
    )

    # Category config
    CAT_COLS   = ["cat1", "cat2", "cat3", "cat4", "cat5"]
    CAT_LABELS = ["CON",  "RUN",  "SIT",  "MFG",  "GB" ]
    CAT_MAX    = [25,      25,     20,     15,     10   ]
    CAT_CLR    = [GOLD, TEAL, (80, 200, 120), (220, 110, 60), (160, 100, 220)]
    CAT_FULL   = ["Contact & Disc", "Baserunning", "Situational", "Mfg Runs", "GB Profile"]

    # Layout cols
    C2_BADGE  = PAD + 26           # rank circle center-x
    C2_NAME   = PAD + 58           # team name / stats start
    C2_BAR    = PAD + 58           # bar starts at same left edge
    C2_BAREND = W2 - PAD
    C2_BARW   = C2_BAREND - C2_BAR
    ROW2      = 122                # px per team row

    for _, row in df.head(10).iterrows():
        rk   = int(row["rank"])
        name = SHORT_NAMES.get(row["team_name"], row["team_name"])
        sbpi = row["sbpi"]
        rc   = tier_color(rk)

        if rk % 2 == 0:
            d2.rectangle([0, y - 2, W2, y + ROW2 - 2], fill=BG2)

        # ── Rank circle ──────────────────────────────────────────
        bcy = y + 28
        d2.ellipse([C2_BADGE - 22, bcy - 22, C2_BADGE + 22, bcy + 22], fill=rc)
        rs   = str(rk)
        rw_  = tw(d2, rs, F["rank"])
        rh_  = th(d2, rs, F["rank"])
        d2.text((C2_BADGE - rw_ // 2, bcy - rh_ // 2), rs, font=F["rank"], fill=BG)

        # ── Team name + SBPI score (same line, opposite ends) ────
        d2.text((C2_NAME, y + 6), name, font=F["body"], fill=WHITE)
        rx(d2, W2 - PAD, y + 6, f"{sbpi:.1f}", F["score"], rc)

        # ── Key stats line ───────────────────────────────────────
        sb_pct = row.get("sb_pct")
        risp   = row.get("risp_avg")
        singles_g  = row.get("singles_g", 0) or 0
        doubles_g  = (row.get("doubles", 0) or 0) / max(row.get("games", 1), 1)
        sb_g       = row.get("sb_g", 0)      or 0
        bb_pct     = row.get("bb_pct", 0)    or 0
        k_pct      = row.get("k_pct", 0)     or 0
        sac_g      = row.get("sac_g", 0)     or 0
        sf_g       = row.get("sf_g", 0)      or 0

        sb_str   = f"{sb_g:.2f}/G"
        if pd.notna(sb_pct): sb_str += f" ({sb_pct:.0f}%)"
        risp_str = f".{int(round(risp * 1000)):03d}" if pd.notna(risp) and risp > 0 else "—"

        stats_parts = [
            ("1B/G",  f"{singles_g:.2f}",        WHITE),
            ("2B/G",  f"{doubles_g:.2f}",         WHITE),
            ("SB",    sb_str,                     WHITE),
            ("BB%",   f"{bb_pct:.1f}",            WHITE),
            ("K%",    f"{k_pct:.1f}",             WHITE),
            ("RISP",  risp_str,                   WHITE),
            ("SAC",   f"{sac_g:.2f}+{sf_g:.2f}", WHITE),
        ]

        sx = C2_NAME
        sy = y + 34
        for label, val, vc in stats_parts:
            lbl_w = tw(d2, label + " ", F["xs"])
            d2.text((sx, sy), label, font=F["xs"], fill=SUB)
            d2.text((sx + lbl_w, sy), val + "  ", font=F["xs"], fill=vc)
            sx += lbl_w + tw(d2, val + "  ", F["xs"])
            if sx > W2 - PAD - 60:
                break  # don't overflow

        # ── Main SBPI bar ────────────────────────────────────────
        bw2 = int((sbpi / 100) * C2_BARW)
        by2 = y + 58
        d2.rectangle([C2_BAR, by2, C2_BAREND, by2 + 20], fill=GRID)
        if bw2 > 0:
            d2.rectangle([C2_BAR, by2, C2_BAR + bw2, by2 + 20], fill=rc)

        # ── Category mini-bars ───────────────────────────────────
        gap2   = 6
        pw2    = (C2_BARW - gap2 * (len(CAT_COLS) - 1)) // len(CAT_COLS)
        mini_y = by2 + 26
        px2    = C2_BAR
        for col, mx, cc, lbl in zip(CAT_COLS, CAT_MAX, CAT_CLR, CAT_LABELS):
            val = float(row.get(col, 0) or 0)
            fw  = int((val / mx) * pw2)
            d2.rectangle([px2, mini_y, px2 + pw2, mini_y + 10], fill=GRID)
            if fw > 0:
                d2.rectangle([px2, mini_y, px2 + fw, mini_y + 10], fill=cc)
            lw2 = tw(d2, lbl, F["xs"])
            d2.text((px2 + (pw2 - lw2) // 2, mini_y + 13), lbl, font=F["xs"], fill=SUB)
            px2 += pw2 + gap2

        y += ROW2

    # ── Scoring logic footer ──────────────────────────────────────
    y += 16
    d2.rectangle([PAD, y, W2 - PAD, y + 2], fill=GOLD)
    y += 16

    cx(d2, W2 // 2, y, "HOW IT'S SCORED", F["h3"], WHITE)
    y += 32

    for line in [
        "Each stat ranks all 30 teams (1–30). Best team = 30 pts.",
        "Scores averaged within each category, normalized to its point ceiling.",
        "Six categories sum to a final SBPI out of 100.",
    ]:
        cx(d2, W2 // 2, y, line, F["sm"], SUB)
        y += 24
    y += 10

    # Category weight pills
    pill_items = list(zip(["CON", "RUN", "SIT", "MFG", "GB", "BONUS"],
                          [25, 25, 20, 15, 10, 5],
                          CAT_CLR + [(200, 80, 80)]))
    pill_gap  = 10
    pill_h    = 30
    pill_pad  = 14
    total_pill_w = sum(tw(d2, f"{lbl} {pts}", F["xs"]) + pill_pad * 2 for lbl, pts, _ in pill_items) \
                   + pill_gap * (len(pill_items) - 1)
    px3 = (W2 - total_pill_w) // 2

    for lbl, pts, cc in pill_items:
        txt   = f"{lbl} {pts}"
        pw3   = tw(d2, txt, F["xs"]) + pill_pad * 2
        d2.rounded_rectangle([px3, y, px3 + pw3, y + pill_h], radius=6, fill=cc)
        tw3   = tw(d2, txt, F["xs"])
        th3   = th(d2, txt, F["xs"])
        d2.text((px3 + pill_pad, y + (pill_h - th3) // 2), txt, font=F["xs"], fill=BG)
        px3  += pw3 + pill_gap

    y += pill_h + 20

    d2.rectangle([PAD, y, W2 - PAD, y + 1], fill=GRID)
    y += 14

    if small_sample:
        cx(d2, W2 // 2, y, f"Early season · {avg_games:.0f} games median · rankings volatile", F["xs"], GOLD)
        y += 20
    cx(d2, W2 // 2, y, "Data: MLB Stats API  ·  github.com/jamesonphilip/sbpi-rankings", F["xs"], SUB)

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
        ("CONTACT & DISCIPLINE",     "25 pts", GOLD,
         "1B/G  ·  Walk %  ·  K% (lower=better)  ·  Pitches/PA"),
        ("BASERUNNING & STOLEN BASES","25 pts", TEAL,
         "SB/G  ·  SB Success %  ·  Extra Bases Taken %  ·  Outs on Base"),
        ("SITUATIONAL EXECUTION",    "20 pts", (80, 200, 120),
         "Sacrifice Bunts/G  ·  Sac Flies/G  ·  RISP Batting Average"),
        ("MANUFACTURING RUNS",       "15 pts", (220, 110, 60),
         "Runs per HR  ·  % Non-HR Runs  ·  LOB per Game (lower=better)"),
        ("GROUND BALL PROFILE",      "10 pts", (160, 100, 220),
         "GB%  ·  Infield Hit %  ·  Overall Contact %"),
        ("SMALL BALL IDENTITY BONUS", "5 pts", (200, 80, 80),
         "Top-10 SB/G  ·  Top-10 SAC+SF/G  ·  SB%>78%  ·  Power-light"),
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
        "Scores averaged within each category, normalized to its ceiling.",
        "Six categories sum to a final SBPI out of 100.",
        "All stats are season aggregates — no situational weighting.",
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
