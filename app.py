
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

# Maximum routine usage:
# currentMatches: 24 requests/day
# matches:         2 requests/day

LIVE_REFRESH_SECONDS = 3600
MATCH_PAGE_REFRESH_SECONDS = 43200

# Wait 7 days after a completed history scan
# before starting another full scan.
FULL_MATCH_SCAN_SECONDS = 604800

PAGE_SIZE = 25

CACHE_FILE = os.environ.get(
    "CACHE_FILE",
    "/tmp/fb_cricket_cache.json"
)

cache_lock = threading.RLock()


# ==================================================
# NEWS ARTICLES
# Keep your own article content here.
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
        "live_checked": 0,

        "all_matches": [],

        "scan_matches": [],
        "scan_offset": 0,
        "scan_total": None,
        "scan_active": False,
        "scan_started": 0,
        "scan_completed": 0,
        "next_page_at": 0,

        "api_errors": {
            "currentMatches": "",
            "matches": ""
        },

        "api_info": {}
    }


CACHE = empty_cache()


# ==================================================
# SAVE CACHE
# ==================================================

def save_cache():

    try:
        folder = os.path.dirname(CACHE_FILE)

        if folder:
            os.makedirs(folder, exist_ok=True)

        temporary_file = CACHE_FILE + ".tmp"

        with open(
            temporary_file,
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(CACHE, file)

        os.replace(temporary_file, CACHE_FILE)

    except Exception as error:
        print("Cache save error:", error)


# ==================================================
# LOAD CACHE
# ==================================================

def load_cache():

    global CACHE

    try:
        if not os.path.exists(CACHE_FILE):
            return

        with open(
            CACHE_FILE,
            "r",
            encoding="utf-8"
        ) as file:
            saved = json.load(file)

        defaults = empty_cache()

        for key in defaults:
            if key in saved:
                defaults[key] = saved[key]

        if not isinstance(defaults.get("api_errors"), dict):
            defaults["api_errors"] = empty_cache()["api_errors"]

        if not isinstance(defaults.get("api_info"), dict):
            defaults["api_info"] = {}

        CACHE = defaults

        print("FB CRICKET cache loaded.")

    except Exception as error:
        print("Cache load error:", error)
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
            "CRICKET_API_KEY is missing in Render environment variables."
        )

        return None

    params = urllib.parse.urlencode({
        "apikey": api_key,
        "offset": offset
    })

    url = (
        API_BASE
        + "/"
        + endpoint
        + "?"
        + params
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FB-CRICKET/1.0"
        }
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=20
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if not isinstance(result, dict):
            raise ValueError("Unexpected API response format.")

        if result.get("status") != "success":

            error = str(
                result.get("reason")
                or result.get("message")
                or "API returned an unsuccessful response."
            )

            CACHE["api_errors"][endpoint] = error

            print("CricketData error:", endpoint, error)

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

        try:
            message = error.read().decode("utf-8")[:500]
        except Exception:
            message = str(error)

        CACHE["api_errors"][endpoint] = (
            "HTTP " + str(error.code) + ": " + message
        )

        print("CricketData HTTP error:", endpoint, error.code)

        save_cache()
        return None

    except Exception as error:

        CACHE["api_errors"][endpoint] = str(error)

        print("API connection error:", endpoint, error)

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

    if "matchStarted" in match:
        if not api_bool(match.get("matchStarted")):
            return False

    status = str(
        match.get("status") or ""
    ).lower().strip()

    not_started = [
        "upcoming",
        "scheduled",
        "not started",
        "starts at",
        "will start"
    ]

    if any(word in status for word in not_started):
        return False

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
# LIVE MATCHES
# One request at most every 60 minutes.
# ==================================================

def refresh_live_matches():

    with cache_lock:

        now = time.time()

        if now - CACHE["live_checked"] < LIVE_REFRESH_SECONDS:
            return

        # Save the request time BEFORE calling the API.
        # This prevents visitors from causing repeated requests.
        CACHE["live_checked"] = now

        save_cache()

        data = fetch_api("currentMatches", 0)

        if data is None:
            save_cache()
            return

        matches = data.get("data") or []

        if not isinstance(matches, list):
            return

        live = []

        for match in matches:

            if not isinstance(match, dict):
                continue

            if is_live(match):
                live.append(
                    format_match(match, "LIVE")
                )

        # Only replace old data after a successful response.
        CACHE["live_matches"] = live

        save_cache()

        print("Live matches updated:", len(live))


def get_live_matches():

    refresh_live_matches()

    return CACHE["live_matches"]


# ==================================================
# MATCH HISTORY
# One page every 12 hours.
# ==================================================

def refresh_match_page():

    with cache_lock:

        now = time.time()

        # Start a new history scan if needed.
        if (
            not CACHE["scan_active"]
            and now - CACHE["scan_completed"] >= FULL_MATCH_SCAN_SECONDS
        ):

            CACHE["scan_matches"] = []
            CACHE["scan_offset"] = 0
            CACHE["scan_total"] = None
            CACHE["scan_active"] = True
            CACHE["scan_started"] = now
            CACHE["next_page_at"] = 0

            save_cache()

        if not CACHE["scan_active"]:
            return

        if now < CACHE["next_page_at"]:
            return

        offset = CACHE["scan_offset"]

        # Schedule next attempt before making the request.
        CACHE["next_page_at"] = (
            now + MATCH_PAGE_REFRESH_SECONDS
        )

        save_cache()

        data = fetch_api("matches", offset)

        if data is None:
            save_cache()
            return

        page = data.get("data") or []

        if not isinstance(page, list):

            CACHE["api_errors"]["matches"] = (
                "Unexpected match-list response."
            )

            save_cache()
            return

        info = data.get("info") or {}

        if info.get("totalRows") is not None:

            try:
                CACHE["scan_total"] = int(
                    info["totalRows"]
                )
            except (ValueError, TypeError):
                pass

        if not page:

            CACHE["all_matches"] = CACHE["scan_matches"]

            CACHE["scan_active"] = False
            CACHE["scan_completed"] = now

            save_cache()

            print("Match history scan completed.")

            return

        existing_ids = {
            item.get("id")
            for item in CACHE["scan_matches"]
            if item.get("id")
        }

        for match in page:

            if not isinstance(match, dict):
                continue

            match_id = match.get("id")

            if match_id and match_id in existing_ids:
                continue

            CACHE["scan_matches"].append(match)

            if match_id:
                existing_ids.add(match_id)

        CACHE["scan_offset"] += len(page)

        total = CACHE["scan_total"]

        finished = False

        if total is not None:

            if CACHE["scan_offset"] >= total:
                finished = True

        elif len(page) < PAGE_SIZE:
            finished = True

        if finished:

            CACHE["all_matches"] = CACHE["scan_matches"]

            CACHE["scan_active"] = False
            CACHE["scan_completed"] = now

            print(
                "Full match history completed:",
                len(CACHE["all_matches"])
            )

        else:

            print(
                "History page loaded. Next offset:",
                CACHE["scan_offset"]
            )

        save_cache()


# ==================================================
# GET MATCH DATABASE
# ==================================================

def get_all_matches():

    refresh_match_page()

    # Keep displaying the last completed database
    # while a new history scan is running.
    if CACHE["all_matches"]:
        return CACHE["all_matches"]

    return CACHE["scan_matches"]


# ==================================================
# COMPLETED RESULTS
# ==================================================

def get_match_results():

    all_matches = get_all_matches()

    results = []

    for match in all_matches:

        if not isinstance(match, dict):
            continue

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

        if not isinstance(match, dict):
            continue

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
# This route reads the cache only.
# It does NOT trigger an API request.
# ==================================================

@app.route("/api/status")
def api_status():

    if CACHE["all_matches"]:
        matches = CACHE["all_matches"]
    else:
        matches = CACHE["scan_matches"]

    return jsonify({

        "website": "FB CRICKET",

        "api_key_configured": bool(get_api_key()),

        "live_matches": len(CACHE["live_matches"]),

        "completed_matches": len([
            match for match in matches
            if is_completed(match)
        ]),

        "upcoming_matches": len([
            match for match in matches
            if is_upcoming(match)
        ]),

        "total_match_records": len(matches),

        "history_scan_active": CACHE["scan_active"],

        "history_scan_offset": CACHE["scan_offset"],

        "history_total_rows": CACHE["scan_total"],

        "history_scan_completed": CACHE["scan_completed"],

        "next_history_page_in_seconds": max(
            0,
            int(CACHE["next_page_at"] - time.time())
        ),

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


# ======
