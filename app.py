
import os
import json
import logging
import threading
import urllib.request
import urllib.parse
from datetime import datetime, timezone

from flask import (
    Flask, render_template, jsonify,
    abort, make_response
)

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

logging.basicConfig(level=logging.INFO)

API_BASE = "https://sportscore.com"
CACHE_FILE = "/tmp/fb_cricket_cache.json"

LIVE_REFRESH = 60
FIXTURE_REFRESH = 21600

lock = threading.RLock()

ARTICLES = [
    {
        "id": 1,
        "category": "INDIA",
        "title": "Latest Indian Cricket News",
        "date": "2027-01-02",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da",
        "summary": "Stay updated with the latest Indian cricket news.",
        "body": "Welcome to FB CRICKET. Follow the latest Indian cricket news and updates."
    },
    {
        "id": 2,
        "category": "IPL",
        "title": "IPL Cricket Updates",
        "date": "2027-01-02",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e",
        "summary": "Read the latest IPL updates and cricket stories.",
        "body": "Get the latest IPL news, team updates and match information."
    },
    {
        "id": 3,
        "category": "INTERNATIONAL",
        "title": "International Cricket News",
        "date": "2027-01-02",
        "image": "https://images.unsplash.com/photo-1593341646782-e0b495cff86d",
        "summary": "International cricket news and updates.",
        "body": "Follow international cricket news from around the world."
    },
    {
        "id": 4,
        "category": "FEATURES",
        "title": "Cricket Features",
        "date": "2027-01-02",
        "image": "https://images.unsplash.com/photo-1566577739112-5180d4bf9390",
        "summary": "Interesting cricket stories and features.",
        "body": "Explore cricket stories, features and interesting information."
    }
]

CACHE = {
    "live_matches": [],
    "fixtures": [],
    "live_checked": 0,
    "fixtures_checked": 0,
    "api_errors": []
}


def save_cache():
    try:
        temp_file = CACHE_FILE + ".tmp"

        with lock:
            with open(temp_file, "w", encoding="utf-8") as file:
                json.dump(CACHE, file)

            os.replace(temp_file, CACHE_FILE)

    except Exception:
        app.logger.exception("Unable to save cache")


def load_cache():
    global CACHE

    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r", encoding="utf-8") as file:
                saved = json.load(file)

            if isinstance(saved, dict):
                with lock:
                    for key in CACHE:
                        if key in saved:
                            CACHE[key] = saved[key]

                    if not isinstance(CACHE["live_matches"], list):
                        CACHE["live_matches"] = []

                    if not isinstance(CACHE["fixtures"], list):
                        CACHE["fixtures"] = []

                    if not isinstance(CACHE["api_errors"], list):
                        CACHE["api_errors"] = []

    except Exception:
        app.logger.exception("Unable to load cache")


load_cache()


def fetch_json(path, params=None):
    try:
        url = API_BASE + path

        if params:
            url += "?" + urllib.parse.urlencode(params)

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "FB-CRICKET/1.0",
                "Accept": "application/json"
            }
        )

        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))

        if isinstance(data, (dict, list)):
            return data

        return {}

    except Exception as error:
        app.logger.warning("Cricket API error: %s", error)

        with lock:
            CACHE["api_errors"].append(str(error))
            CACHE["api_errors"] = CACHE["api_errors"][-10:]

        return {}


def extract_matches(data):
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]

    if not isinstance(data, dict):
        return []

    for key in ("matches", "fixtures", "results", "data"):
        value = data.get(key)

        if isinstance(value, list):
            return [
                item for item in value
                if isinstance(item, dict)
            ]

        if isinstance(value, dict):
            found = extract_matches(value)
            if found:
                return found

    return []


def parse_date(value):
    if not value:
        return None

    try:
        value = str(value).replace("Z", "+00:00")
        result = datetime.fromisoformat(value)

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)

        return result

    except (ValueError, TypeError):
        return None


def get_team_name(team):
    if isinstance(team, str):
        return team

    if isinstance(team, dict):
        return (
            team.get("name")
            or team.get("short_name")
            or team.get("title")
            or "Unknown"
        )

    return "Unknown"


def format_match(match):
    if not isinstance(match, dict):
        return None

    home = match.get("home_team") or match.get("team1") or {}
    away = match.get("away_team") or match.get("team2") or {}

    if not home and not away:
        teams = match.get("teams")

        if isinstance(teams, list) and len(teams) >= 2:
            home = teams[0]
            away = teams[1]

    date_value = (
        match.get("date")
        or match.get("start_time")
        or match.get("datetime")
        or match.get("dateTimeGMT")
    )

    status = str(
        match.get("status")
        or match.get("state")
        or match.get("match_status")
        or ""
    )

    return {
        "id": match.get("id") or match.get("match_id") or "",
        "home_team": get_team_name(home),
        "away_team": get_team_name(away),
        "home_score": match.get("home_score") or match.get("team1_score") or "",
        "away_score": match.get("away_score") or match.get("team2_score") or "",
        "status": status,
        "result_text": match.get("result") or match.get("result_text") or "",
        "date": str(date_value or ""),
        "venue": match.get("venue") or "",
        "competition": match.get("competition") or match.get("event") or ""
    }


def match_state(match):
    status = str(match.get("status", "")).lower()

    if any(word in status for word in (
        "live", "in progress", "innings", "playing"
    )):
        return "LIVE"

    if any(word in status for word in (
        "complete", "finished", "result", "ended"
    )):
        return "RESULT"

    match_date = parse_date(match.get("date"))

    if match_date:
        if match_date > datetime.now(timezone.utc):
            return "UPCOMING"

        if status:
            return "OTHER"

    return "OTHER"


def refresh_live_matches():
    now = datetime.now(timezone.utc).timestamp()

    with lock:
        if now - CACHE["live_checked"] < LIVE_REFRESH:
            return

        CACHE["live_checked"] = now

    data = fetch_json("/api/v1/cricket/live/")
    matches = extract_matches(data)

    formatted = [
        format_match(item)
        for item in matches
    ]

    formatted = [item for item in formatted if item]

    with lock:
        CACHE["live_matches"] = formatted

    save_cache()


def refresh_fixtures():
    now = datetime.now(timezone.utc).timestamp()

    with lock:
        if now - CACHE["fixtures_checked"] < FIXTURE_REFRESH:
            return

        CACHE["fixtures_checked"] = now

    data = fetch_json(
        "/api/v1/fixtures/",
        {"sport": "cricket"}
    )

    matches = extract_matches(data)

    formatted = [
        format_match(item)
        for item in matches
    ]

    formatted = [item for item in formatted if item]

    with lock:
        CACHE["fixtures"] = formatted

    save_cache()


def get_all_matches():
    refresh_live_matches()
    refresh_fixtures()

    with lock:
        return (
            CACHE["live_matches"][:]
            + CACHE["fixtures"][:]
        )


def get_live_matches(matches):
    return [
        item for item in matches
        if match_state(item) == "LIVE"
    ]


def get_match_results(matches):
    return [
        item for item in matches
        if match_state(item) == "RESULT"
    ]


def get_upcoming_matches(matches):
    return [
        item for item in matches
        if match_state(item) == "UPCOMING"
    ]


@app.route("/")
def home():
    all_matches = get_all_matches()

    return render_template(
        "index.html",
        matches=get_live_matches(all_matches),
        results=get_match_results(all_matches),
        upcoming_matches=get_upcoming_matches(all_matches),
        articles=ARTICLES
    )


@app.route("/article/<int:article_id>")
def article_detail(article_id):
    article = next(
        (item for item in ARTICLES if item["id"] == article_id),
        None
    )

    if article is None:
        abort(404)

    return render_template(
        "article.html",
        article=article
    )


@app.route("/api/live-scores")
def live_scores():
    matches = get_all_matches()
    return jsonify(get_live_matches(matches))


@app.route("/api/match-results")
def match_results():
    matches = get_all_matches()
    return jsonify(get_match_results(matches))


@app.route("/api/upcoming-matches")
def upcoming_matches_api():
    matches = get_all_matches()
    return jsonify(get_upcoming_matches(matches))


@app.route("/api/articles")
def articles_api():
    return jsonify(ARTICLES)


@app.route("/api/status")
def api_status():
    with lock:
        return jsonify({
            "status": "running",
            "live_matches": len(CACHE["live_matches"]),
            "fixtures": len(CACHE["fixtures"]),
            "api_errors": CACHE["api_errors"][-5:]
        })


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "website": "FB CRICKET"
    })


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact")
def contact():
    return render_template("contact.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.errorhandler(404)
def page_not_found(error):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_server_error(error):
    app.logger.exception("FB CRICKET INTERNAL SERVER ERROR")

    return (
        "An internal server error occurred. "
        "Please check the server logs.",
        500
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
