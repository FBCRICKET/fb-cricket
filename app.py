
import os
import json
import time
import threading
import urllib.request
import urllib.parse
import urllib.error

from datetime import datetime, timezone, timedelta
from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)

# ==========================================
# CONFIGURATION
# ==========================================

API_BASE = "https://sportscore.com"

LIVE_REFRESH_SECONDS = 60
FIXTURE_REFRESH_SECONDS = 21600

CACHE_FILE = os.environ.get(
    "CACHE_FILE",
    "/tmp/fb_cricket_cache.json"
)

cache_lock = threading.RLock()


# ==========================================
# CRICKET ARTICLES
# ==========================================

ARTICLES = [
    {
        "id": 1,
        "category": "INDIA",
        "title": "India Cricket: Latest Team News",
        "date": "2027-01-02",
        "summary": "Latest updates, team news and important developments from Indian cricket.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da",
        "body": "Follow the latest developments from Indian cricket, including team news, match updates and player performances."
    },
    {
        "id": 2,
        "category": "IPL",
        "title": "IPL Cricket Watch",
        "date": "2027-01-02",
        "summary": "Follow IPL teams, players, tournament news and important updates.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e",
        "body": "Get the latest IPL news, team updates, player performances and tournament developments."
    },
    {
        "id": 3,
        "category": "INTERNATIONAL",
        "title": "International Cricket Round-up",
        "date": "2027-01-02",
        "summary": "International cricket news, series updates and match reports.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da",
        "body": "Stay updated with international cricket, major cricket series, teams and match reports."
    },
    {
        "id": 4,
        "category": "FEATURES",
        "title": "Players to Watch",
        "date": "2027-01-02",
        "summary": "Discover players and performances attracting attention in cricket.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e",
        "body": "Discover players to watch, interesting performances and important stories from cricket."
    }
]


# ==========================================
# CACHE
# ==========================================

def empty_cache():
    return {
        "live_matches": [],
        "fixtures": [],
        "live_checked": 0,
        "fixtures_checked": 0,
        "api_errors": {}
    }


CACHE = empty_cache()


def save_cache():

    try:
        folder = os.path.dirname(CACHE_FILE)

        if folder:
            os.makedirs(folder, exist_ok=True)

        temp_file = CACHE_FILE + ".tmp"

        with open(temp_file, "w", encoding="utf-8") as file:
            json.dump(CACHE, file)

        os.replace(temp_file, CACHE_FILE)

    except Exception as error:
        app.logger.error("Cache save error: %s", error)


def load_cache():

    global CACHE

    try:

        if os.path.exists(CACHE_FILE):

            with open(CACHE_FILE, "r", encoding="utf-8") as file:
                saved = json.load(file)

            if isinstance(saved, dict):

                defaults = empty_cache()

                for key in defaults:
                    if key in saved:
                        defaults[key] = saved[key]

                CACHE = defaults

    except Exception as error:
        app.logger.error("Cache load error: %s", error)


load_cache()


# ==========================================
# API REQUEST
# ==========================================

def fetch_json(path, params=None):

    params = params or {}

    query = urllib.parse.urlencode(params)

    url = API_BASE + path

    if query:
        url += "?" + query

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FB-CRICKET/1.0",
            "Accept": "application/json"
        }
    )

    try:

        with urllib.request.urlopen(request, timeout=8) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if not isinstance(result, (dict, list)):
            return None, "Unexpected API response"

        return result, ""

    except urllib.error.HTTPError as error:
        return None, "HTTP error " + str(error.code)

    except urllib.error.URLError as error:
        return None, "Connection error: " + str(error.reason)

    except Exception as error:
        return None, type(error).__name__


def extract_matches(data):

    if isinstance(data, list):
        return data

    if not isinstance(data, dict):
        return []

    for key in ("matches", "fixtures", "results", "data"):

        value = data.get(key)

        if isinstance(value, list):
            return value

        if isinstance(value, dict):

            found = extract_matches(value)

            if found:
                return found

    if isinstance(data.get("match"), dict):
        return [data["match"]]

    return []


# ==========================================
# DATE HELPERS
# ==========================================

def parse_date(value):

    if not value:
        return None

    try:

        value = str(value).replace("Z", "+00:00")

        parsed = datetime.fromisoformat(value)

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except (ValueError, TypeError):
        return None


# ==========================================
# MATCH HELPERS
# ==========================================

def get_team_name(value):

    if isinstance(value, dict):

        return (
            value.get("name")
            or value.get("short_name")
            or value.get("title")
            or ""
        )

    return str(value or "")


def format_match(match):

    if not isinstance(match, dict):
        return None

    if isinstance(match.get("match"), dict):
        match = match["match"]

    home = get_team_name(
        match.get("home") or match.get("home_team")
    )

    away = get_team_name(
        match.get("away") or match.get("away_team")
    )

    teams = " vs ".join(
        name for name in (home, away) if name
    )

    if not teams:
        teams = match.get("name") or "Cricket Match"

    home_score = (
        match.get("home_score_text")
        or match.get("home_score")
        or ""
    )

    away_score = (
        match.get("away_score_text")
        or match.get("away_score")
        or ""
    )

    scores = []

    if home_score:
        scores.append(str(home_score))

    if away_score:
        scores.append(str(away_score))

    score = " | ".join(scores) or "Score unavailable"

    status = str(match.get("status") or "")

    result_text = str(match.get("result_text") or "")

    if result_text:
        status = result_text

    match_time = (
        match.get("time")
        or match.get("date")
        or match.get("dateTimeGMT")
        or ""
    )

    venue = (
        match.get("venue")
        or match.get("ground")
        or ""
    )

    event = (
        match.get("competition")
        or match.get("name")
        or "Cricket Match"
    )

    return {
        "id": str(match.get("id") or match.get("slug") or ""),
        "event": str(event),
        "teams": teams,
        "score": score,
        "status": status,
        "date": str(match_time),
        "dateTimeGMT": str(match_time),
        "venue": str(venue),
        "result_text": result_text,
        "winner": match.get("winner")
    }


def match_state(match):

    status = str(match.get("status") or "").lower()

    if any(word in status for word in (
        "finished", "complete", "ended",
        "won by", "draw", "abandoned",
        "no result", "cancelled", "canceled",
        "tied"
    )):
        return "RESULT"

    if any(word in status for word in (
        "live", "in progress", "innings"
    )):
        return "LIVE"

    match_date = parse_date(
        match.get("time")
        or match.get("date")
        or match.get("dateTimeGMT")
    )

    if match_date and match_date > datetime.now(timezone.utc):
        return "UPCOMING"

    return "OTHER"


# ==========================================
# REFRESH LIVE MATCHES
# ==========================================

def refresh_live_matches():

    with cache_lock:

        now = time.time()

        if now - CACHE["live_checked"] < LIVE_REFRESH_SECONDS:
            return

        data, error = fetch_json(
            "/api/v1/cricket/live/"
        )

        CACHE["live_checked"] = now

        if error:

            CACHE["api_errors"]["live"] = error

            save_cache()

            app.logger.warning("Live API error: %s", error)

            return

        formatted = []

        for item in extract_matches(data):

            result = format_match(item)

            if result:
                formatted.append(result)

        CACHE["live_matches"] = formatted

        CACHE["api_errors"]["live"] = ""

        save_cache()

        app.logger.info("Live matches: %s", len(formatted))


# ==========================================
# REFRESH FIXTURES
# ==========================================

def refresh_fixtures():

    with cache_lock:

        now = time.time()

        if now - CACHE["fixtures_checked"] < FIXTURE_REFRESH_SECONDS:
            return

        CACHE["fixtures_checked"] = now

        # One request instead of 45 separate requests.
        data, error = fetch_json(
            "/api/v1/fixtures/",
            {"sport": "cricket"}
        )

        if error:

            CACHE["api_errors"]["fixtures"] = error

            save_cache()

            app.logger.warning("Fixtures API error: %s", error)

            return

        all_fixtures = {}

        for item in extract_matches(data):

            result = format_match(item)

            if not result:
                continue

            match_id = (
                result["id"]
                or (
                    result["event"]
                    + result["teams"]
                    + result["date"]
                )
            )

            all_fixtures[match_id] = result

        CACHE["fixtures"] = list(all_fixtures.values())

        CACHE["api_errors"]["fixtures"] = ""

        save_cache()

        app.logger.info(
            "Fixture records: %s",
            len(CACHE["fixtures"])
        )


# ==========================================
# GET MATCH DATA
# ==========================================

def get_all_matches():

    refresh_live_matches()

    refresh_fixtures()

    combined = {}

    for match in CACHE["fixtures"] + CACHE["live_matches"]:

        key = (
            match.get("id")
            or (
                match.get("event", "")
                + match.get("teams", "")
                + match.get("date", "")
            )
        )

        combined[key] = match

    return list(combined.values())


def get_live_matches():

    refresh_live_matches()

    with cache_lock:

        return [
            dict(match, match_state="LIVE")
            for match in CACHE["live_matches"]
        ]


def get_match_results(all_matches=None):

    if all_matches is None:
        all_matches = get_all_matches()

    results = []

    for match in all_matches:

        if match_state(match) == "RESULT":

            results.append(
                dict(match, match_state="RESULT")
            )

    results.sort(
        key=lambda item: item.get("dateTimeGMT", ""),
        reverse=True
    )

    return results


def get_upcoming_matches(all_matches=None):

    if all_matches is None:
        all_matches = get_all_matches()

    upcoming = []

    for match in all_matches:

        if match_state(match) == "UPCOMING":

            upcoming.append(
                dict(match, match_state="UPCOMING")
            )

    upcoming.sort(
        key=lambda item: item.get("dateTimeGMT", "")
    )

    return upcoming


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/")
def home():

    all_matches = get_all_matches()

    return render_template(
        "index.html",
        matches=get_live_matches(),
        results=get_match_results(all_matches),
        upcoming_matches=get_upcoming_matches(all_matches),
        articles=ARTICLES
    )


# ==========================================
# LIVE SCORE API
# ==========================================

@app.route("/api/live-scores")
def api_live_scores():

    return jsonify({
        "matches": get_live_matches()
    })


# ==========================================
# MATCH RESULTS API
# ==========================================

@app.route("/api/match-results")
def api_match_results():

    return jsonify({
        "matches": get_match_results()
    })


# ==========================================
# UPCOMING MATCH API
# ==========================================

@app.route("/api/upcoming-matches")
def api_upcoming_matches():

    return jsonify({
        "matches": get_upcoming_matches()
    })


# ==========================================
# WEBSITE STATUS
# ==========================================

@app.route("/api/status")
def api_status():

    with cache_lock:

        return jsonify({
            "website": "FB CRICKET",
            "api_provider": "SportScore",
            "live_matches": len(CACHE["live_matches"]),
            "fixture_records": len(CACHE["fixtures"]),
            "live_last_checked": CACHE["live_checked"],
            "fixtures_last_checked": CACHE["fixtures_checked"],
            "api_errors": CACHE["api_errors"]
        })


# ==========================================
# ARTICLES
# ==========================================

@app.route("/article/<int:article_id>")
def article_detail(article_id):

    article = next(
        (
            item for item in ARTICLES
            if item["id"] == article_id
        ),
        None
    )

    if article is None:
        abort(404)

    return render_template(
        "article.html",
        article=article,
        articles=ARTICLES
    )


@app.route("/api/articles")
def api_articles():

    return jsonify({
        "articles": ARTICLES
    })


# ==========================================
# OTHER PAGES
# ==========================================

@app.route("/about")
def about():

    return render_template("about.html")


@app.route("/contact")
def contact():

    return render_template("contact.html")


@app.route("/privacy")
def privacy():

    return render_template("privacy.html")


# ==========================================
# HEALTH CHECK
# ==========================================

@app.route("/health")
def health():

    return jsonify({
        "status": "ok",
        "website": "FB CRICKET"
    })


# ==========================================
# ERROR HANDLING
# ==========================================

@app.errorhandler(404)
def page_not_found(error):

    return "Page not found", 404


@app.errorhandler(500)
def internal_server_error(error):

    app.logger.exception("Internal server error")

    return "Something went wrong. Please check server logs.", 500


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
