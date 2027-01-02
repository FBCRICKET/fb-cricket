
import os
import json
import time
import threading
import urllib.request
import urllib.parse
import urllib.error

from datetime import datetime, timezone
from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)

# ==================================================
# CONFIGURATION
# ==================================================

API_BASE = "https://api.cricapi.com/v1"

LIVE_REFRESH_SECONDS = 3600       # 1 hour
MATCH_REFRESH_SECONDS = 21600     # 6 hours

PAGE_SIZE = 25

CACHE_FILE = os.environ.get(
    "CACHE_FILE",
    "/tmp/fb_cricket_cache.json"
)

cache_lock = threading.RLock()

# ==================================================
# NEWS ARTICLES
# Keep your own article content here if customized.
# ==================================================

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

# ==================================================
# CACHE
# ==================================================

def empty_cache():
    return {
        "live_matches": [],
        "recent_matches": [],
        "live_checked": 0,
        "matches_checked": 0,
        "api_errors": {
            "currentMatches": "",
            "matches": ""
        },
        "api_info": {}
    }


CACHE = empty_cache()


def save_cache():
    try:
        folder = os.path.dirname(CACHE_FILE)

        if folder:
            os.makedirs(folder, exist_ok=True)

        temporary_file = CACHE_FILE + ".tmp"

        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(CACHE, file)

        os.replace(temporary_file, CACHE_FILE)

    except Exception as error:
        print("Cache save error:", type(error).__name__)


def load_cache():
    global CACHE

    try:
        if not os.path.exists(CACHE_FILE):
            return

        with open(CACHE_FILE, "r", encoding="utf-8") as file:
            saved = json.load(file)

        defaults = empty_cache()

        for key in defaults:
            if key in saved:
                defaults[key] = saved[key]

        CACHE = defaults
        print("FB CRICKET cache loaded.")

    except Exception as error:
        print("Cache load error:", type(error).__name__)
        CACHE = empty_cache()


load_cache()

# ==================================================
# API KEY
# ==================================================

def get_api_key():
    return os.environ.get("CRICKET_API_KEY", "").strip()


# ==================================================
# API REQUEST
# ==================================================

def fetch_api(endpoint, offset=0):

    api_key = get_api_key()

    if not api_key:
        CACHE["api_errors"][endpoint] = (
            "CRICKET_API_KEY is missing in Render."
        )
        return None

    params = urllib.parse.urlencode({
        "apikey": api_key,
        "offset": offset
    })

    url = API_BASE + "/" + endpoint + "?" + params

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FB-CRICKET/1.0"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            result = json.loads(
                response.read().decode("utf-8")
            )

        if result.get("status") != "success":

            error = str(
                result.get("reason")
                or result.get("message")
                or "API returned an unsuccessful response."
            )

            CACHE["api_errors"][endpoint] = error[:300]

            print("CricketData API error:", endpoint, error[:200])

            save_cache()
            return None

        CACHE["api_errors"][endpoint] = ""

        info = result.get("info") or {}

        CACHE["api_info"][endpoint] = {
            "hitsToday": info.get("hitsToday"),
            "hitsLimit": info.get("hitsLimit"),
            "totalRows": info.get("totalRows")
        }

        return result

    except urllib.error.HTTPError as error:

        CACHE["api_errors"][endpoint] = (
            "HTTP error " + str(error.code)
        )

        print("CricketData HTTP error:", endpoint, error.code)

        save_cache()
        return None

    except Exception as error:

        CACHE["api_errors"][endpoint] = (
            "API connection error: " + type(error).__name__
        )

        print("CricketData connection error:", endpoint, type(error).__name__)

        save_cache()
        return None


# ==================================================
# MATCH HELPERS
# ==================================================

def api_bool(value):
    return value is True or str(value).strip().lower() in (
        "true", "1", "yes"
    )


def get_teams(match):

    teams = match.get("teams") or []

    if teams:
        return teams

    team_info = match.get("teamInfo") or []

    return [
        team.get("name", "")
        for team in team_info
        if isinstance(team, dict)
    ]


def get_score_text(match):

    scores = match.get("score") or []

    if isinstance(scores, dict):
        scores = [scores]

    output = []

    if isinstance(scores, list):

        for item in scores:

            if not isinstance(item, dict):
                continue

            runs = item.get("r")
            wickets = item.get("w")
            overs = item.get("o")

            if runs is None:
                continue

            score = str(runs)

            if wickets is not None:
                score += "/" + str(wickets)

            if overs is not None:
                score += " (" + str(overs) + " ov)"

            inning = (
                item.get("inning")
                or item.get("team")
                or ""
            )

            if inning:
                output.append(str(inning) + ": " + score)
            else:
                output.append(score)

    return " | ".join(output) or "Score unavailable"


def get_match_datetime(match):

    value = (
        match.get("dateTimeGMT")
        or match.get("date")
        or ""
    )

    if not value:
        return None

    try:
        value = str(value).strip().replace("Z", "+00:00")

        parsed = datetime.fromisoformat(value)

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except (ValueError, TypeError):
        return None


def is_completed(match):

    if api_bool(match.get("matchEnded")):
        return True

    if match.get("matchWinner"):
        return True

    status = str(
        match.get("status") or ""
    ).lower().strip()

    words = [
        "won by",
        "draw",
        "drawn",
        "no result",
        "abandoned",
        "cancelled",
        "canceled",
        "match tied",
        "tied",
        "innings victory",
        "match completed",
        "match ended",
        "forfeited"
    ]

    return any(word in status for word in words)


def is_live(match):

    if is_completed(match):
        return False

    status = str(
        match.get("status") or ""
    ).lower().strip()

    if api_bool(match.get("matchStarted")):
        return True

    live_words = [
        "live",
        "in progress",
        "innings",
        "need ",
        "require "
    ]

    return any(word in status for word in live_words)


def is_upcoming(match):

    if is_completed(match):
        return False

    if api_bool(match.get("matchStarted")):
        return False

    if is_live(match):
        return False

    match_date = get_match_datetime(match)

    if match_date is None:
        return False

    return match_date > datetime.now(timezone.utc)


def format_match(match, state):

    return {
        "id": match.get("id", ""),
        "event": match.get("name", "Cricket Match"),
        "teams": get_teams(match),
        "score": get_score_text(match),
        "status": match.get("status", ""),
        "match_state": state,
        "date": match.get("date", ""),
        "dateTimeGMT": match.get("dateTimeGMT", ""),
        "venue": match.get("venue", "")
    }


# ==================================================
# REMOVE DUPLICATE MATCHES
# ==================================================

def merge_matches(first, second):

    combined = []
    seen = set()

    for match in first + second:

        if not isinstance(match, dict):
            continue

        match_id = match.get("id")

        if match_id:
            if match_id in seen:
                continue

            seen.add(match_id)

        combined.append(match)

    return combined


# ==================================================
# REFRESH LIVE MATCHES
# At most one request per hour per running process.
# ==================================================

def refresh_live_matches():

    with cache_lock:

        now = time.time()

        if now - CACHE["live_checked"] < LIVE_REFRESH_SECONDS:
            return

        CACHE["live_checked"] = now
        save_cache()

        data = fetch_api("currentMatches", 0)

        if data is None:
            save_cache()
            return

        matches = data.get("data") or []

        if not isinstance(matches, list):
            return

        CACHE["live_matches"] = [
            match for match in matches
            if isinstance(match, dict)
        ]

        save_cache()

        print(
            "Current matches updated:",
            len(CACHE["live_matches"])
        )


# ==================================================
# REFRESH RECENT MATCHES
# At most one request every six hours.
# ==================================================

def refresh_recent_matches():

    with cache_lock:

        now = time.time()

        if now - CACHE["matches_checked"] < MATCH_REFRESH_SECONDS:
            return

        CACHE["matches_checked"] = now
        save_cache()

        data = fetch_api("matches", 0)

        if data is None:
            save_cache()
            return

        matches = data.get("data") or []

        if not isinstance(matches, list):
            save_cache()
            return

        CACHE["recent_matches"] = [
            match for match in matches
            if isinstance(match, dict)
        ]

        save_cache()

        print(
            "Recent match records updated:",
            len(CACHE["recent_matches"])
        )


# ==================================================
# GET MATCH DATA
# ==================================================

def get_all_matches():

    refresh_recent_matches()

    refresh_live_matches()

    return merge_matches(
        CACHE["recent_matches"],
        CACHE["live_matches"]
    )


def get_live_matches():

    refresh_live_matches()

    live = []

    for match in CACHE["live_matches"]:

        if is_live(match):
            live.append(format_match(match, "LIVE"))

    return live


# ==================================================
# COMPLETED MATCH RESULTS
# ==================================================

def get_match_results():

    all_matches = get_all_matches()

    results = []

    for match in all_matches:

        if not is_completed(match):
            continue

        results.append(
            format_match(match, "RESULT")
        )

    results.sort(
        key=lambda item: (
            item.get("dateTimeGMT")
            or item.get("date")
            or ""
        ),
        reverse=True
    )

    return results


# ==================================================
# UPCOMING MATCHES
# ==================================================

def get_upcoming_matches():

    all_matches = get_all_matches()

    upcoming = []

    for match in all_matches:

        if not is_upcoming(match):
            continue

        upcoming.append(
            format_match(match, "UPCOMING")
        )

    upcoming.sort(
        key=lambda item: (
            item.get("dateTimeGMT")
            or item.get("date")
            or ""
        )
    )

    return upcoming


# ==================================================
# HOME PAGE
# ==================================================

@app.route("/")
def home():

    matches = get_live_matches()

    results = get_match_results()

    upcoming_matches = get_upcoming_matches()

    return render_template(
        "index.html",
        matches=matches,
        results=results,
        upcoming_matches=upcoming_matches,
        articles=ARTICLES
    )


# ==================================================
# LIVE MATCH API
# ==================================================

@app.route("/api/live-scores")
def api_live_scores():

    return jsonify({
        "matches": get_live_matches()
    })


# ==================================================
# COMPLETED RESULTS API
# ==================================================

@app.route("/api/match-results")
def api_match_results():

    return jsonify({
        "matches": get_match_results()
    })


# ==================================================
# UPCOMING MATCH API
# ==================================================

@app.route("/api/upcoming-matches")
def api_upcoming_matches():

    return jsonify({
        "matches": get_upcoming_matches()
    })


# ==================================================
# API STATUS
# This route does not trigger API requests.
# ==================================================

@app.route("/api/status")
def api_status():

    matches = merge_matches(
        CACHE["recent_matches"],
        CACHE["live_matches"]
    )

    return jsonify({

        "website": "FB CRICKET",

        "api_provider": "CricketData",

        "api_key_configured": bool(get_api_key()),

        "live_matches": len([
            match for match in CACHE["live_matches"]
            if is_live(match)
        ]),

        "completed_matches": len([
            match for match in matches
            if is_completed(match)
        ]),

        "upcoming_matches": len([
            match for match in matches
            if is_upcoming(match)
        ]),

        "total_match_records": len(matches),

        "live_last_checked": CACHE["live_checked"],

        "matches_last_checked": CACHE["matches_checked"],

        "api_info": CACHE["api_info"],

        "api_errors": CACHE["api_errors"]

    })


# ==================================================
# ARTICLES
# ==================================================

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


# ==================================================
# ABOUT
# ==================================================

@app.route("/about")
def about():

    return render_template("about.html")


# ==================================================
# CONTACT
# ==================================================

@app.route("/contact")
def contact():

    return render_template("contact.html")


# ==================================================
# PRIVACY
# ==================================================

@app.route("/privacy")
def privacy():

    return render_template("privacy.html")


# ==================================================
# HEALTH CHECK
# ==================================================

@app.route("/health")
def health():

    return jsonify({
        "status": "ok",
        "website": "FB CRICKET"
    })


# ==================================================
# START APPLICATION
# ==================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
