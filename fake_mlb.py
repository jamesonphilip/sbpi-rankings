"""
A small stand-in for the MLB Stats API, for tests.

Every team plays one game a day from March 25 to September 27, 2026, with a
fixed batting line per day, so any timeframe adds up the same way every time.
"""

import random
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import requests

SEASON_START = date(2026, 3, 25)
SEASON_END   = date(2026, 9, 27)
RESTED       = date(2026, 7, 14)  # only 10 teams play that day

NAMES = [
    "Arizona Diamondbacks", "Atlanta Braves", "Baltimore Orioles", "Boston Red Sox",
    "Chicago Cubs", "Chicago White Sox", "Cincinnati Reds", "Cleveland Guardians",
    "Colorado Rockies", "Detroit Tigers", "Houston Astros", "Kansas City Royals",
    "Los Angeles Angels", "Los Angeles Dodgers", "Miami Marlins", "Milwaukee Brewers",
    "Minnesota Twins", "New York Mets", "New York Yankees", "Athletics",
    "Philadelphia Phillies", "Pittsburgh Pirates", "San Diego Padres", "San Francisco Giants",
    "Seattle Mariners", "St. Louis Cardinals", "Tampa Bay Rays", "Texas Rangers",
    "Toronto Blue Jays", "Washington Nationals",
]


def games(team, start, end):
    """Yield (won, batting line, RISP line) for each game of a team in the range."""
    day = max(start, SEASON_START)
    while day <= min(end, SEASON_END):
        if day != RESTED or team <= 10:
            r = random.Random(f"{team}-{day}")
            skill = random.Random(team).random()
            hits, hr = r.randint(5, 11), r.randint(0, 2)
            line = {
                "gamesPlayed": 1, "atBats": r.randint(30, 37), "hits": hits, "doubles": r.randint(0, 2),
                "triples": 0, "homeRuns": hr, "runs": hr + r.randint(1, 5),
                "stolenBases": int(r.random() < skill) + int(r.random() < 0.3), "caughtStealing": int(r.random() < 0.2),
                "baseOnBalls": r.randint(1, 6), "hitByPitch": int(r.random() < 0.3), "strikeOuts": r.randint(5, 12),
                "leftOnBase": r.randint(4, 10), "sacBunts": int(r.random() < skill / 3), "sacFlies": int(r.random() < 0.3),
            }
            yield r.random() < 0.5, line, {"atBats": 8, "hits": r.randint(0, 4)}
        day += timedelta(days=1)


def read_date(text):
    """MLB documents its dates as MM/DD/YYYY, so take no other form."""
    return datetime.strptime(text, "%m/%d/%Y").date()


def total(lines):
    out = {}
    for line in lines:
        for key, value in line.items():
            out[key] = out.get(key, 0) + value
    return out


class Response:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeMLB:
    """Use as requests.get. Set `down` to fail, or an `ignores_` flag to drop that filter."""

    def __init__(self, today=date(2026, 12, 30)):
        self.today        = today
        self.down         = False
        self.ignores_risp = False
        self.ignores_dates = False
        self.calls        = []

    def __call__(self, url, timeout=None):
        self.calls.append(url)
        if self.down:
            raise requests.ConnectionError("down")
        path  = urlparse(url).path.removeprefix("/api/v1")
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        return Response(self.answer(path, query))

    def answer(self, path, query):
        if path.startswith("/seasons/"):
            year = int(path.split("/")[-1])
            return {"seasons": [{
                "regularSeasonStartDate": SEASON_START.replace(year=year).isoformat(),
                "regularSeasonEndDate":   SEASON_END.replace(year=year).isoformat(),
            }]}
        if path == "/teams":
            return {"teams": [{"id": i, "name": n, "sport": {"id": 1}, "league": {"name": "American League"}}
                              for i, n in enumerate(NAMES, 1)]}
        if path == "/standings":
            end  = read_date(query["date"]) if "date" in query else self.today
            half = range(1, 16) if query["leagueId"] == "103" else range(16, 31)
            records = []
            for team in half:
                won = [w for w, _, _ in games(team, SEASON_START, end)]
                records.append({"team": {"id": team}, "wins": sum(won), "losses": len(won) - sum(won)})
            return {"records": [{"teamRecords": records}]}

        team  = int(path.split("/")[2])
        start, end = SEASON_START, self.today
        if "startDate" in query and not self.ignores_dates:
            start, end = read_date(query["startDate"]), read_date(query["endDate"])
        found = list(games(team, start, end)) if query["season"] == "2026" else []
        if not found:
            return {"stats": [{"splits": []}]}
        risp  = "sitCodes" in query and not self.ignores_risp
        return {"stats": [{"splits": [{"stat": total(g[2] if risp else g[1] for g in found)}]}]}
