import importlib.util
import json
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

NEEDS = ("pybaseball", "pandas", "requests", "numpy", "tabulate", "PIL")
if not all(importlib.util.find_spec(m) for m in NEEDS):
    raise unittest.SkipTest("run sbpi_rankings.py once to install what these tests need")

import app
import sbpi_rankings as sbpi
from fake_mlb import FakeMLB, SEASON_END, SEASON_START
from results import Results

TODAY = date(2026, 12, 30)
NO_FANGRAPHS = (sbpi.pd.DataFrame(), None, "")


class FakeData(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.mlb = FakeMLB(TODAY)
        app._season_cache.clear()
        for patch in (
            mock.patch.object(sbpi.requests, "get", self.mlb),
            mock.patch.object(sbpi, "fetch_fangraphs", lambda season: NO_FANGRAPHS),
            mock.patch.object(app, "RESULTS", Results(tmp.name)),
            mock.patch("builtins.print"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_rows(self, start, end, today=TODAY):
        return app.RESULTS.get(app.run_rankings(start, end, today))["rows"]


class Rankings(FakeData):
    def test_a_full_season_run_is_the_script_report(self):
        df, info = sbpi.compute_rankings(2026)
        saved = app.RESULTS.get(app.run_rankings(SEASON_START, SEASON_END, TODAY))
        self.assertEqual(saved["report"], sbpi.build_report(df, info, SEASON_END))

    def test_a_timeframe_over_the_whole_season_scores_the_same(self):
        season, _ = sbpi.compute_rankings(2026)
        window, _ = sbpi.compute_rankings(2026, (SEASON_START, SEASON_END))
        columns = ["team_name", "record", "sbpi"] + [f"cat_{c['key']}" for c in sbpi.CATEGORIES]
        self.assertTrue(season[columns].equals(window[columns]))

    def test_a_timeframe_counts_only_its_own_games(self):
        df, info = sbpi.compute_rankings(2026, (date(2026, 6, 1), date(2026, 6, 10)))
        self.assertEqual(set(df["games"]), {10})
        self.assertTrue(all(sum(map(int, r.split("-"))) == 10 for r in df["record"]))
        self.assertTrue(info["small_sample"])

    def test_different_timeframes_rank_differently(self):
        june = self.run_rows(date(2026, 6, 1), date(2026, 6, 30))
        july = self.run_rows(date(2026, 7, 1), date(2026, 7, 31))
        self.assertEqual((len(june), len(july)), (30, 30))
        self.assertNotEqual([r[1] for r in june], [r[1] for r in july])

    def test_records_that_cannot_be_split_by_date_are_left_blank(self):
        with mock.patch.object(sbpi, "fetch_wins_losses", lambda season, day=None: {i: (80, 82) for i in range(1, 31)}):
            df, _ = sbpi.compute_rankings(2026, (date(2026, 6, 1), date(2026, 6, 30)))
        self.assertEqual(set(df["record"]), {"—"})

    def test_says_when_mlb_ignores_the_risp_filter(self):
        window = (date(2026, 6, 1), date(2026, 6, 30))
        self.assertNotIn("RISP is overall", sbpi.build_report(*sbpi.compute_rankings(2026, window), TODAY))
        self.mlb.ignores_risp = True
        self.assertIn("RISP is overall", sbpi.build_report(*sbpi.compute_rankings(2026, window), TODAY))

    def test_refuses_stats_from_outside_the_timeframe(self):
        self.mlb.ignores_dates = True
        with self.assertRaisesRegex(sbpi.RankingsError, "outside this timeframe"):
            sbpi.compute_rankings(2026, (date(2026, 6, 1), date(2026, 6, 30)))

    def test_refuses_season_totals_that_would_fit_a_long_timeframe(self):
        self.mlb.ignores_dates = True
        for window in [(date(2026, 3, 26), date(2026, 9, 26)), (date(2026, 4, 1), date(2026, 9, 27))]:
            with self.subTest(window), self.assertRaisesRegex(sbpi.RankingsError, "outside this timeframe"):
                sbpi.compute_rankings(2026, window)

    def test_accepts_a_long_timeframe(self):
        df, info = sbpi.compute_rankings(2026, (date(2026, 3, 26), date(2026, 9, 26)))
        self.assertEqual(len(df), 30)

    def test_too_few_teams(self):
        with self.assertRaisesRegex(sbpi.RankingsError, "Only 10 of 30 teams"):
            sbpi.compute_rankings(2026, (date(2026, 7, 14), date(2026, 7, 14)))

    def test_no_games(self):
        with self.assertRaisesRegex(sbpi.RankingsError, "No regular season games"):
            sbpi.compute_rankings(2026, (date(2026, 11, 1), date(2026, 11, 30)))

    def test_mlb_is_down(self):
        self.mlb.down = True
        with self.assertRaisesRegex(sbpi.RankingsError, "didn't respond"):
            sbpi.compute_rankings(2026)


class Timeframes(FakeData):
    def check(self, start, end, today=TODAY):
        return app.check_timeframe(start, end, today)

    def test_accepts_dates_in_a_season(self):
        self.assertEqual(self.check("2026-06-01", "2026-06-30"), (date(2026, 6, 1), date(2026, 6, 30)))

    def test_explains_what_is_wrong(self):
        for start, end, message in (
            ("", "2026-06-30", "Enter a start and an end date"),
            (None, "x", "Enter a start and an end date"),
            ("2026-06-30", "2026-06-01", "after the end date"),
            ("2026-06-01", "2027-01-05", "in the future"),
            ("2025-09-01", "2026-04-30", "same season"),
            ("1990-06-01", "1990-06-30", "1998"),
            ("2026-11-01", "2026-12-01", "ran March 25, 2026 to September 27, 2026"),
        ):
            with self.subTest(start=start, end=end), self.assertRaisesRegex(app.BadTimeframe, message):
                self.check(start, end)

    def test_before_the_season_starts(self):
        with self.assertRaisesRegex(app.BadTimeframe, "season starts March 25, 2027"):
            self.check("2027-01-01", "2027-01-05", date(2027, 1, 5))

    def test_offers_the_season_that_has_games(self):
        self.assertEqual(app.latest_season(TODAY),
                         {"start": "2026-03-25", "end": "2026-09-27", "over": True})
        self.assertEqual(app.latest_season(date(2026, 5, 1)),
                         {"start": "2026-03-25", "end": "2026-05-01", "over": False})
        self.assertEqual(app.latest_season(date(2027, 2, 1))["start"], "2026-03-25")


class Server(FakeData):
    def setUp(self):
        super().setUp()
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{server.server_port}"

    def ask(self, path, body=None, content_type="application/json"):
        data = None if body is None else json.dumps(body).encode()
        try:
            with urlopen(Request(self.url + path, data, {"Content-Type": content_type})) as r:
                return r.status, r.read()
        except HTTPError as e:
            with e:
                return e.code, e.read()

    def test_serves_the_page_and_nothing_else(self):
        for path in ("/", "/app.css", "/app.js", "/?result=2026-04-16"):
            self.assertEqual(self.ask(path)[0], 200)
        for path in ("/app.py", "/../app.py", "/web/index.html", "/api/results/..%2FREADME"):
            self.assertEqual(self.ask(path)[0], 404)

    def test_run_then_find_it_in_past_results(self):
        status, body = self.ask("/api/results", {"start": "2026-06-01", "end": "2026-06-30"})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["title"], "Jun 1 to Jun 30, 2026")
        listed = json.loads(self.ask("/api/results")[1])
        self.assertEqual([r["id"] for r in listed], [result["id"]])
        self.assertEqual(json.loads(self.ask(f"/api/results/{result['id']}")[1]), result)

    def test_failures_reach_the_page_as_messages(self):
        self.assertEqual(self.ask("/api/results", {"start": "2026-06-30", "end": "2026-06-01"})[0], 400)
        self.assertEqual(self.ask("/api/results", ["x"])[0], 400)
        self.assertEqual(self.ask("/api/results", {}, "text/plain")[0], 415)
        self.mlb.down = True
        status, body = self.ask("/api/results", {"start": "2026-06-01", "end": "2026-06-30"})
        self.assertEqual(status, 502)
        self.assertIn("didn't respond", json.loads(body)["error"])

    def test_one_run_at_a_time(self):
        with app.RUN_LOCK:
            self.assertEqual(self.ask("/api/results", {"start": "2026-06-01", "end": "2026-06-30"})[0], 409)


if __name__ == "__main__":
    unittest.main()
