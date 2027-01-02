
import os
import json
import time
import urllib.request
import urllib.parse

from datetime import datetime, timezone, date
from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)


# ==================================================
# CRICKET NEWS ARTICLES
# Keep your existing article content here if different.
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
# CACHE SETTINGS
# ==================================================

LIVE_CACHE = {
    "time": 0,
    "matches": []
}

LIVE_CACHE_SECONDS = 60

ALL_MATCHES_CACHE = {
    "time": 0,
    "matches": []
}

# Full match list is refreshed every 12 hours.
ALL_MATCHES_CACHE_SECONDS = 43200

API_ERRORS = {
    "live": "",
    "matches": ""
}


# ==================================================
# CRICAPI REQUEST
# ==================================================

def get_api_key():
    return os.environ.get("CRICKET_API_KEY")


def fetch_cricket_api(endpoint, offset=0):

    api_key = get_api_key()

    if not api_key:
        API_ERRORS[endpoint] = "CRICKET_API_KEY is missing."
        print("CRICKET_API_KEY environment variable is missing.")
        return None

    params = urllib.parse.urlencode({
        "apikey": api_key,
        "offset": offset
    })

    url = (
        "https://api.cricapi.com/v1/"
        + endpoint
        + "?"
        + params
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "FB-CRICKET"}
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=25
        ) as response:

            data = json.loads(
                response.read().decode("utf-8")
            )

        if data.get("status") != "success":
            error = str(
                data.get("reason")
                or data.get("message")
                or "API returned failure."
            )

            API_ERRORS[endpoint] = error
            print("CricAPI error:", endpoint, error)

            return None

        API_ERRORS[endpoint] = ""
        return data

    except Exception as error:

        API_ERRORS[endpoint] = str(error)
        print("CricAPI connection error:", endpoint, error)

        return None


# ==================================================
# COMMON MATCH HELPERS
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

    score_parts = []

    if isinstance(scores, list):

        for item in scores:

            if not isinstance(item, dict):
                continue

            team = (
                item.get("inning")
                or item.get("team")
                or ""
            )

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

            if team:
                score_parts.append(
                    str(team) + ": " + score
                )
            else:
                score_parts.append(score)

    return " | ".join(score_parts) or "Score unavailable"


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


def is_completed_match(match):

    if api_bool(match.get("matchEnded")):
        return True

    status = str(
        match.get("status") or ""
    ).strip().lower()

    completed_words = [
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

    return any(
        word in status
        for word in completed_words
    )


def is_started_match(match):

    if is_completed_match(match):
        return False

    if api_bool(match.get("matchStarted")):
        return True

    status = str(
        match.get("status") or ""
    ).strip().lower()

    not_started_words = [
        "upcoming",
        "scheduled",
        "not started",
        "starts at",
        "will start"
    ]

    if any(word in status for word in not_started_words):
        return False

    match_datetime = get_match_datetime(match)

    if match_datetime is None:
        return False

    return match_datetime <= datetime.now(timezone.utc)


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
# Uses currentMatches endpoint.
# ==================================================

def get_live_matches():

    now = time.time()

    if now - LIVE_CACHE["time"] < LIVE_CACHE_SECONDS:
        return LIVE_CACHE["matches"]

    data = fetch_cricket_api("currentMatches", 0)

    if data is None:
        return LIVE_CACHE["matches"]

    api_matches = data.get("data") or []

    live_matches = []

    for match in api_matches:

        if not isinstance(match, dict):
            continue

        if is_completed_match(match):
            continue

        if not is_started_match(match):
            continue

        live_matches.append(
            format_match(match, "LIVE")
        )

    LIVE_CACHE["matches"] = live_matches
    LIVE_CACHE["time"] = now

    print("Live matches:", len(live_matches))

    return live_matches


# ==================================================
# FETCH ALL MATCHES WITH PAGINATION
# Used by results and upcoming matches.
# ==================================================

def get_all_matches():

    now = time.time()

    if (
        now - ALL_MATCHES_CACHE["time"]
        < ALL_MATCHES_CACHE_SECONDS
    ):
        return ALL_MATCHES_CACHE["matches"]

    all_matches = []
    offset = 0
    page_size = 25
    total_rows = None
    complete_scan = False

    while True:

        data = fetch_cricket_api(
            "matches",
            offset
        )

        if data is None:
            print(
                "Match list request failed at offset:",
                offset
            )
            break

        page = data.get("data") or []

        if not isinstance(page, list):
            print("Unexpected match list response.")
            break

        if not page:
            complete_scan = True
            break

        all_matches.extend(page)

        info = data.get("info") or {}

        if info.get("totalRows") is not None:

            try:
                total_rows = int(info["totalRows"])
            except (ValueError, TypeError):
                total_rows = None

        offset += len(page)

        if total_rows is not None:

            if offset >= total_rows:
                complete_scan = True
                break

        elif len(page) < page_size:

            complete_scan = True
            break

    # Do not replace good cached data with a partial scan.
    if not complete_scan:

        print("Full match-list scan was incomplete.")

        return ALL_MATCHES_CACHE["matches"]

    # Remove duplicate match IDs.
    unique_matches = []
    seen_ids = set()

    for match in all_matches:

        if not isinstance(match, dict):
            continue

        match_id = match.get("id")

        if match_id and match_id in seen_ids:
            continue

        if match_id:
            seen_ids.add(match_id)

        unique_matches.append(match)

    ALL_MATCHES_CACHE["matches"] = unique_matches
    ALL_MATCHES_CACHE["time"] = now

    print(
        "Total match records loaded:",
        len(unique_matches)
    )

    return unique_matches


# ==================================================
# ALL COMPLETED MATCH RESULTS
# ==================================================

def get_match_results():

    all_matches = get_all_matches()

    results = []

    for match in all_matches:

        if not is_completed_match(match):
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

    now = datetime.now(timezone.utc)

    for match in all_matches:

        if is_completed_match(match):
            continue

        if api_bool(match.get("matchStarted")):
            continue

        match_datetime = get_match_datetime(match)

        if match_datetime is None:
            continue

        if match_datetime <= now:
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
# API DIAGNOSTICS
# ==================================================

@app.route("/api/status")
def api_status():

    return jsonify({
        "website": "FB CRICKET",
        "api_key_configured": bool(get_api_key()),
        "live_matches": len(get_live_matches()),
        "completed_matches": len(get_match_results()),
        "upcoming_matches": len(get_upcoming_matches()),
        "api_errors": API_ERRORS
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
# START FLASK
# ==================================================

if __name__ == "__main__":

    port = int(
        os.environ.get("PORT", 5000)
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
