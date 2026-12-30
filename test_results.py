import os
import tempfile
import unittest
from datetime import date

from results import Results

HERE = os.path.dirname(os.path.abspath(__file__))


class CommittedReports(unittest.TestCase):
    def setUp(self):
        self.results = Results(HERE)

    def test_lists_weekly_reports_with_their_leader(self):
        found = {r["id"]: r for r in self.results.list()}
        self.assertEqual(found["2026-04-16"]["leader"], "TB Rays")
        self.assertEqual(found["2026-04-16"]["title"], "Through Apr 16, 2026")
        self.assertIsNone(found["2026-04-16"]["start"])

    def test_reads_every_team_and_the_exact_report(self):
        result = self.results.get("2026-04-16")
        self.assertEqual(len(result["rows"]), 30)
        self.assertEqual(result["rows"][0], ["1", "TB Rays", "11-7", "76.7", "23", "20.8", "13.7", "9.2", "10"])
        self.assertEqual([s["title"] for s in result["sections"]], ["Top 5", "Bottom 5"])
        self.assertTrue(result["current_model"])
        with open(os.path.join(HERE, "sbpi_rankings_2026-04-16.md"), encoding="utf-8") as f:
            self.assertEqual(result["report"], f.read())

    def test_reads_a_report_from_the_old_scoring_model(self):
        result = self.results.get("2026-04-06")
        self.assertEqual(len(result["rows"]), 30)
        self.assertEqual(result["columns"][-1]["name"], "Bonus")
        self.assertFalse(result["current_model"])

    def test_an_unknown_id_finds_nothing(self):
        for bad in ("2020-01-01", "../README", "", "2026-04-16.md"):
            self.assertIsNone(self.results.get(bad))


class SavedRuns(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.results = Results(tmp.name)

    def report(self, team):
        return (f"# R\n\n## Rankings\n\n| Rank | Team | SBPI |\n|---|---|---|\n| 1 | {team} | 50 |\n\n"
                "## 📈 Week-Over-Week Movers\n\n*Change in rank since the April 16 report.*\n\n"
                "| Team | Move |\n|---|---|\n| A | ▲ 3 |\n")

    def test_no_runs_yet(self):
        self.assertEqual(self.results.list(), [])

    def test_newest_timeframe_first_and_the_same_dates_replace(self):
        self.results.save(date(2026, 6, 1), date(2026, 6, 30), self.report("A"))
        self.results.save(date(2026, 8, 1), date(2026, 8, 31), self.report("B"))
        self.results.save(date(2026, 6, 1), date(2026, 6, 30), self.report("C"))
        self.assertEqual([(r["title"], r["leader"]) for r in self.results.list()],
                         [("Aug 1 to Aug 31, 2026", "B"), ("Jun 1 to Jun 30, 2026", "C")])

    def test_movers_keep_the_date_they_compare_with(self):
        run = self.results.get(self.results.save(date(2026, 6, 1), date(2026, 6, 30), self.report("A")))
        self.assertEqual(run["sections"], [{
            "title": "Week-Over-Week Movers", "caption": "Change in rank since the April 16 report.",
            "columns": ["Team", "Move"], "rows": [["A", "▲ 3"]]}])


if __name__ == "__main__":
    unittest.main()
