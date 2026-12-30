#!/usr/bin/env python3
"""
A screen for the Small Ball Power Index: run the rankings for any timeframe,
look back at past results and copy the report.

Run: python3 app.py           (this computer only)
     python3 app.py --phone   (also open to devices on the same Wi-Fi)
"""

import argparse
import json
import os
import socket
import threading
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import sbpi_rankings as sbpi
from results import Results

HERE    = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(HERE, "web")
FILES   = {
    "/":          ("index.html", "text/html; charset=utf-8"),
    "/app.css":   ("app.css",    "text/css; charset=utf-8"),
    "/app.js":    ("app.js",     "text/javascript; charset=utf-8"),
}

FIRST_SEASON = 1998  # the first with 30 teams

RESULTS  = Results(HERE)
RUN_LOCK = threading.Lock()
_season_cache = {}


class BadTimeframe(Exception):
    """The dates can't be ranked. The message is written for the reader."""


def season_dates(year):
    """Regular season (first, last) day, remembered once it has been read."""
    if year not in _season_cache:
        dates = sbpi.fetch_season_dates(year)
        if dates is None:
            return None
        _season_cache[year] = dates
    return _season_cache[year]


def latest_season(today):
    """The season to offer first: this year's once it has started, else last year's."""
    for year in (today.year, today.year - 1):
        dates = season_dates(year)
        if dates and dates[0] <= today:
            start, end = dates
            return {"start": start.isoformat(), "end": min(end, today).isoformat(),
                    "over": end < today}
    return None


def check_timeframe(start_text, end_text, today):
    """Return (start, end) as dates, or raise BadTimeframe."""
    try:
        start, end = date.fromisoformat(start_text), date.fromisoformat(end_text)
    except (TypeError, ValueError):
        raise BadTimeframe("Enter a start and an end date.") from None
    if start > end:
        raise BadTimeframe("The start date is after the end date.")
    if end > today:
        raise BadTimeframe("The end date is in the future.")
    if start.year != end.year:
        raise BadTimeframe("Pick two dates in the same season.")
    if start.year < FIRST_SEASON:
        raise BadTimeframe(f"Pick dates from {FIRST_SEASON} on, when MLB grew to 30 teams.")

    season = season_dates(start.year)
    if season and (end < season[0] or start > season[1]):
        raise BadTimeframe(
            f"No games in this timeframe. The {start.year} regular season ran "
            f"{sbpi.long_date(season[0])} to {sbpi.long_date(season[1])}."
            if season[1] < today else
            f"No games in this timeframe. The {start.year} regular season starts "
            f"{sbpi.long_date(season[0])}.")
    return start, end


def run_rankings(start, end, today):
    """Rank the timeframe, save the report and return the result's id."""
    season = season_dates(start.year)
    whole  = season and start <= season[0] and end >= min(season[1], today)
    if whole:
        # Same calculation and same report as running sbpi_rankings.py.
        df, info = sbpi.compute_rankings(start.year)
        report   = sbpi.build_report(df, info, min(season[1], today))
    else:
        df, info = sbpi.compute_rankings(start.year, (start, end))
        report   = sbpi.build_report(df, info, today)
    return RESULTS.save(start, end, report)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, data):
        self.send(status, json.dumps(data).encode(), "application/json")

    def do_GET(self):
        path = urlparse(self.path).path
        if path in FILES:
            name, content_type = FILES[path]
            with open(os.path.join(WEB_DIR, name), "rb") as f:
                self.send(200, f.read(), content_type)
        elif path == "/api/season":
            self.send_json(200, latest_season(date.today()))
        elif path == "/api/results":
            self.send_json(200, RESULTS.list())
        elif path.startswith("/api/results/"):
            result = RESULTS.get(unquote(path.removeprefix("/api/results/")))
            if result:
                self.send_json(200, result)
            else:
                self.send_json(404, {"error": "That result isn't saved here."})
        else:
            self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if urlparse(self.path).path != "/api/results":
            return self.send_json(404, {"error": "Not found."})
        # Browsers can't send this type from another site without asking first.
        if self.headers.get_content_type() != "application/json":
            return self.send_json(415, {"error": "Send JSON."})
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked  = json.loads(self.rfile.read(length))
            start, end = check_timeframe(asked["start"], asked["end"], date.today())
        except BadTimeframe as e:
            return self.send_json(400, {"error": str(e)})
        except (ValueError, KeyError, TypeError):
            return self.send_json(400, {"error": "Enter a start and an end date."})

        if not RUN_LOCK.acquire(blocking=False):
            return self.send_json(409, {"error": "Another run is in progress. Try again when it finishes."})
        try:
            result_id = run_rankings(start, end, date.today())
        except sbpi.RankingsError as e:
            return self.send_json(502, {"error": str(e)})
        except Exception as e:
            print(f"  [ERROR] {type(e).__name__}: {e}")
            return self.send_json(500, {"error": "The run failed. Details are in the terminal."})
        finally:
            RUN_LOCK.release()
        self.send_json(200, RESULTS.get(result_id))

    def log_message(self, *args):
        pass  # keep the terminal for the run's own progress


def wifi_address():
    """This computer's address on the local network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return None


def main():
    parser = argparse.ArgumentParser(description="Open the Small Ball Power Index screen.")
    parser.add_argument("--phone", action="store_true", help="let devices on the same Wi-Fi open it")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("0.0.0.0" if args.phone else "127.0.0.1", args.port), Handler)
    url    = f"http://localhost:{args.port}"
    print(f"\nSmall Ball Power Index is open at {url}")
    if args.phone:
        address = wifi_address()
        print(f"On your phone, same Wi-Fi: http://{address}:{args.port}" if address
              else "Couldn't find this computer's Wi-Fi address.")
    print("Press Ctrl+C to stop.\n")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
