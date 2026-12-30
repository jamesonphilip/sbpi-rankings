"""
Saved rankings for the screen in app.py.

Every result is a Markdown report. Weekly reports sit next to the script and
runs from the screen sit in runs/. Standard library only.
"""

import os
import re
from datetime import date

from movers import REPORT_RE, _cells

RUN_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.md$")

# Report column → (name, points) for the screen. Other columns show as they are.
CATEGORIES = {
    "Base (30)": ("Baserunning", 30),
    "Sit (25)":  ("Situational", 25),
    "Disc (20)": ("Discipline", 20),
    "Mfg (15)":  ("Manufacturing", 15),
    "Cnt (10)":  ("Contact", 10),
}

# Sections the screen leaves out: the table is shown on its own, and the rest
# is a placeholder or the scoring key.
HIDDEN_SECTIONS = ("Rankings", "Small Ball Play of the Week")


def _parse_day(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _short(day, year=True):
    return f"{day.strftime('%b')} {day.day}" + (f", {day.year}" if year else "")


def _describe(result_id, start, end):
    """Name a result by its dates. Weekly reports cover the season to date."""
    if start is None:
        title = f"Through {_short(end)}"
    elif start == end:
        title = _short(end)
    else:
        title = f"{_short(start, year=False)} to {_short(end)}"
    return {
        "id":    result_id,
        "title": title,
        "start": start.isoformat() if start else None,
        "end":   end.isoformat(),
    }


def _table(lines):
    """Return (columns, rows) for the first table that ranks teams."""
    for i, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        columns = _cells(line)
        if "Rank" in columns and "Team" in columns and "SBPI" in columns:
            rows = []
            for row in lines[i + 2:]:
                if not row.startswith("|"):
                    break
                rows.append(_cells(row))
            return columns, rows
    return [], []


def _plain(text):
    return re.sub(r"\*+", "", text).strip()


def parse_report(text):
    """Split a report into what the screen shows."""
    lines         = text.splitlines()
    columns, rows = _table(lines)
    notes         = [_plain(l.lstrip("> ").replace("⚠️", "")) for l in lines if l.startswith("> ")]

    sections = []
    for line in lines:
        if line.startswith("---"):
            break
        if line.startswith("## "):
            sections.append({"title": re.sub(r"^[^\w]+", "", line[3:]), "lines": []})
        elif sections and line.strip():
            sections[-1]["lines"].append(line)

    shown = []
    for section in sections:
        if section["title"] in HIDDEN_SECTIONS:
            continue
        title = section["title"].split(" — ")[0].removeprefix("Week-Over-Week ")
        if any(l.startswith("|") for l in section["lines"]):
            table = [_cells(l) for l in section["lines"] if l.startswith("|")]
            caption = next((_plain(l) for l in section["lines"] if l.startswith("*")), "")
            shown.append({"title": title, "caption": caption, "columns": table[0], "rows": table[2:]})
            continue
        teams = []
        for line in section["lines"]:
            match = re.match(r"^\*\*#(\d+) (.+?)\*\*.*? — (.+)$", line)
            if match:
                teams.append({"rank": match[1], "team": match[2], "stats": _plain(match[3])})
        if teams:
            shown.append({"title": title, "teams": teams})

    return {
        "columns": [
            {"key": c, "name": CATEGORIES[c][0], "points": CATEGORIES[c][1]}
            if c in CATEGORIES else {"key": c, "name": c, "points": None}
            for c in columns
        ],
        "rows":           rows,
        "notes":          notes,
        "sections":       shown,
        "current_model":  set(CATEGORIES) <= set(columns),
    }


class Results:
    """The saved reports in `directory`, and the runs in its runs/ folder."""

    def __init__(self, directory):
        self.directory = directory
        self.runs      = os.path.join(directory, "runs")

    def _find(self):
        """Yield (description, path) for every saved result."""
        for name in os.listdir(self.directory):
            match = REPORT_RE.match(name)
            end   = match and _parse_day(match[1])
            if end:
                yield _describe(match[1], None, end), os.path.join(self.directory, name)

        if not os.path.isdir(self.runs):
            return
        for name in os.listdir(self.runs):
            match = RUN_RE.match(name)
            start = match and _parse_day(match[1])
            end   = match and _parse_day(match[2])
            if start and end:
                yield _describe(name[:-3], start, end), os.path.join(self.runs, name)

    def list(self):
        """Newest first, each with the team it ranked first."""
        found = []
        for result, path in self._find():
            with open(path, encoding="utf-8") as f:
                columns, rows = _table(f.read().splitlines())
            if rows:
                result["leader"] = rows[0][columns.index("Team")]
                found.append(result)
        return sorted(found, key=lambda r: (r["end"], r["start"] or ""), reverse=True)

    def get(self, result_id):
        """Return one result with its full report, or None."""
        for result, path in self._find():
            if result["id"] == result_id:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                return {**result, **parse_report(text), "report": text}
        return None

    def save(self, start, end, report):
        """Save a run and return its id. The same dates replace the earlier run."""
        os.makedirs(self.runs, exist_ok=True)
        result_id = f"{start}_{end}"
        path      = os.path.join(self.runs, f"{result_id}.md")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(report)
        os.replace(path + ".tmp", path)
        return result_id
