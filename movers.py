"""
Week-over-week movers for the SBPI report.

Reads the rankings table out of an earlier sbpi_rankings_YYYY-MM-DD.md and
compares it with this week's rankings. Standard library only, so it can be
tested without the script's data and image dependencies.
"""

import os
import re
from datetime import date

REPORT_RE   = re.compile(r"^sbpi_rankings_(\d{4}-\d{2}-\d{2})\.md$")
TARGET_DAYS = 7


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_rankings(text, columns):
    """
    Return {team: (rank, sbpi)} from a report's rankings table.

    `columns` is the header the current scoring model writes. A table with any
    other header was scored differently, so its numbers can't be compared and
    the result is empty.
    """
    teams    = {}
    in_table = False
    for line in text.splitlines():
        if not line.startswith("|"):
            if in_table:
                break
            continue
        cells = _cells(line)
        if not in_table:
            in_table = cells == list(columns)
            continue
        row = dict(zip(columns, cells))
        try:
            teams[row["Team"]] = (int(row["Rank"]), float(row["SBPI"]))
        except (KeyError, ValueError):
            continue  # the |---| separator row
    return teams


def load_previous(directory, today, columns):
    """
    Return (report_date, teams) for the earlier report closest to a week old,
    or (None, {}) if there isn't one. Only this season's reports count.
    """
    candidates = []
    for name in os.listdir(directory):
        match = REPORT_RE.match(name)
        if not match:
            continue
        try:
            day = date.fromisoformat(match.group(1))
        except ValueError:
            continue
        if day.year == today.year and day < today:
            candidates.append((abs((today - day).days - TARGET_DAYS), day, name))

    for _, day, name in sorted(candidates):
        try:
            with open(os.path.join(directory, name), encoding="utf-8") as f:
                teams = parse_rankings(f.read(), columns)
        except (OSError, UnicodeDecodeError):
            continue
        if teams:
            return day, teams
    return None, {}


def movers_lines(current, previous, previous_date, limit=5):
    """
    Return the Markdown lines for the movers section.

    `current` and `previous` are {team: (rank, sbpi)}.
    """
    if not previous:
        return [
            "*No earlier report from this season to compare with yet. "
            "Keep the sbpi_rankings_*.md files next to the script to track movement.*"
        ]

    moves = []
    for team, (rank, sbpi) in current.items():
        if team in previous:
            old_rank, old_sbpi = previous[team]
            moves.append((old_rank - rank, round(sbpi - old_sbpi, 1), team, old_rank, rank))

    # Biggest rank change first; score change breaks ties.
    risers  = sorted((m for m in moves if m[0] > 0), key=lambda m: (-m[0], -m[1]))[:limit]
    fallers = sorted((m for m in moves if m[0] < 0), key=lambda m: (m[0], m[1]))[:limit]

    since = f"{previous_date.strftime('%B')} {previous_date.day}"
    if not risers and not fallers:
        return [f"*No team has changed rank since {since}.*"]

    lines = [f"*Change in rank since the {since} report.*", ""]
    lines.append("| Team | Move | Rank | SBPI change |")
    lines.append("|------|------|------|-------------|")
    for change, diff, team, old_rank, rank in risers + fallers:
        arrow = "▲" if change > 0 else "▼"
        lines.append(f"| {team} | {arrow} {abs(change)} | {old_rank} → {rank} | {diff:+.1f} |")
    return lines
