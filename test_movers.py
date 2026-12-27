import os
import tempfile
import unittest
from datetime import date

from movers import load_previous, movers_lines, parse_rankings

HERE    = os.path.dirname(os.path.abspath(__file__))
COLUMNS = ["Rank", "Team", "W-L", "SBPI", "Base (30)", "Sit (25)", "Disc (20)", "Mfg (15)", "Cnt (10)"]


def report(rows, columns=COLUMNS):
    """Build a minimal report from (rank, team, sbpi) rows."""
    lines = ["# Report", "", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for rank, team, sbpi in rows:
        lines.append(f"| {rank} | {team} | 1-1 | {sbpi} | 1 | 1 | 1 | 1 | 1 |")
    return "\n".join(lines + ["", "| Category | Weight |", "|---|---|", "| Other | 30 |"])


class ParseRankings(unittest.TestCase):
    def test_reads_a_committed_report(self):
        with open(os.path.join(HERE, "sbpi_rankings_2026-04-10.md"), encoding="utf-8") as f:
            teams = parse_rankings(f.read(), COLUMNS)
        self.assertEqual(len(teams), 30)
        self.assertEqual(teams["MIA Marlins"], (1, 74.8))

    def test_ignores_a_report_from_the_old_scoring_model(self):
        with open(os.path.join(HERE, "sbpi_rankings_2026-04-06.md"), encoding="utf-8") as f:
            self.assertEqual(parse_rankings(f.read(), COLUMNS), {})

    def test_stops_at_the_end_of_the_rankings_table(self):
        self.assertEqual(parse_rankings(report([(1, "A", 50.0)]), COLUMNS), {"A": (1, 50.0)})


class LoadPrevious(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def write(self, day, text=None):
        with open(os.path.join(self.dir, f"sbpi_rankings_{day}.md"), "w", encoding="utf-8") as f:
            f.write(report([(1, "A", 50.0)]) if text is None else text)

    def test_picks_the_report_closest_to_a_week_old(self):
        for day in ("2026-05-01", "2026-05-09", "2026-05-14"):
            self.write(day)
        self.assertEqual(load_previous(self.dir, date(2026, 5, 15), COLUMNS)[0], date(2026, 5, 9))

    def test_skips_today_later_dates_and_other_seasons(self):
        for day in ("2025-09-28", "2026-05-15", "2026-05-22"):
            self.write(day)
        self.assertEqual(load_previous(self.dir, date(2026, 5, 15), COLUMNS), (None, {}))

    def test_falls_back_when_the_closest_report_cannot_be_compared(self):
        self.write("2026-05-08", "no table here")
        self.write("2026-05-01")
        self.assertEqual(load_previous(self.dir, date(2026, 5, 15), COLUMNS)[0], date(2026, 5, 1))


class MoversLines(unittest.TestCase):
    def test_orders_risers_then_fallers_by_size_of_move(self):
        previous = {"A": (1, 70.0), "B": (2, 65.0), "C": (3, 60.0), "D": (4, 50.0)}
        current  = {"D": (1, 72.04), "A": (2, 69.0), "C": (3, 60.0), "B": (4, 51.0)}
        rows = movers_lines(current, previous, date(2026, 5, 8))[4:]
        self.assertEqual(rows, [
            "| D | ▲ 3 | 4 → 1 | +22.0 |",
            "| B | ▼ 2 | 2 → 4 | -14.0 |",
            "| A | ▼ 1 | 1 → 2 | -1.0 |",
        ])

    def test_limit_applies_to_each_direction(self):
        previous = {str(i): (i, 50.0) for i in range(1, 31)}
        current  = {str(i): (31 - i, 50.0) for i in range(1, 31)}
        rows = movers_lines(current, previous, date(2026, 5, 8), limit=5)[4:]
        self.assertEqual(sum("▲" in r for r in rows), 5)
        self.assertEqual(sum("▼" in r for r in rows), 5)

    def test_no_previous_report(self):
        self.assertIn("No earlier report", movers_lines({"A": (1, 50.0)}, {}, None)[0])

    def test_no_rank_changes(self):
        same = {"A": (1, 50.0)}
        self.assertEqual(movers_lines(same, same, date(2026, 5, 8)),
                         ["*No team has changed rank since May 8.*"])


if __name__ == "__main__":
    unittest.main()
