
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone

from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)


# ==================================================
# CRICKET NEWS ARTICLES
# ==================================================

ARTICLES = [
    {
        "id": 1,
        "category": "INDIA",
        "title": "India Cricket: Latest Team News",
        "date": "2027-01-02",
        "summary": "Latest updates, team news and important developments from Indian cricket.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da",
        "body": """
        Follow the latest developments from Indian cricket.
        This section covers team news, match updates, player performances
        and important developments from international cricket.
        """
    },
    {
        "id": 2,
        "category": "IPL",
        "title": "IPL Cricket Watch",
        "date": "2027-01-02",
        "summary": "Follow IPL teams, players, tournament news and important updates.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e",
        "body": """
        Get the latest IPL news, team updates, player performances
        and tournament developments.
        """
    },
    {
        "id": 3,
        "category": "INTERNATIONAL",
        "title": "International Cricket Round-up",
        "date": "2027-01-02",
        "summary": "International cricket news, series updates and match reports.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da",
        "body": """
        Stay updated with international cricket.
        Read about major cricket series, teams, match reports
        and performances from around the world.
        """
    },
    {
        "id": 4,
        "category": "FEATURES",
        "title": "Players to Watch",
        "date": "2027-01-02",
        "summary": "Discover players and performances attracting attention in cricket.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e",
        "body": """
        Discover players to watch, interesting performances
        and important stories from the cricket world.
        """
    }
]


# ==================================================
# CACHE SETTINGS
# ==================================================

CACHE = {
    "time": 0,
    "matches": []
}

CACHE_SECONDS = 60

RESULTS_CACHE = {
    "time": 0,
    "matches": []
}

# Completed results are refreshed every 12 hours.
RESULTS_CACHE_SECONDS = 43200

UPCOMING_CACHE = {
    "time": 0,
    "matches": []
}

UPCOMING_CACHE_SECONDS = 1800


# ==================================================
# API HELPERS
# ==================================================

def get_api_key():
    return os.environ.get("CRICKET_API_KEY")


def fetch_cricket_api(endpoint, offset=0):
    api_key = get_api_key()

    if not api_key:
        print("ERROR: CRICKET_API_KEY environment variable is missing.")
        return None

    params = urllib.parse.urlencode({
        "apikey": api_key,
        "offset": offset
    })

    url = f"https://api.cricapi.com/v1/{endpoint}?{params}"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FB-CRICKET/1.0"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.loads(response.read().decode("utf-8"))

        if data.get("status") != "success":
            print("CricAPI error:", data.get("reason", data))
            return None

        return data

    except Exception as error:
        print(f"CricAPI request failed ({endpoint}):", error)
        return None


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
                score_parts.append(str(team) + ": " + score)
            else:
                score_parts.append(score)

    return " | ".join(score_parts) or "Score unavailable"


def is_completed_match(match):
    if api_bool(match.get("matchEnded")):
        return True

    status = str(match.get("status") or "").strip().lower()

    completed_phrases = [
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
        "conceded",
        "forfeited",
        "match completed",
        "match ended"
    ]

    return any(phrase in status for phrase in completed_phrases)


def parse_match_date(match):
    date_value = (
        match.get("dateTimeGMT")
        or match.get("date")
        or ""
    )

    if not date_value:
        return None

    try:
        value = str(date_value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(value)

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except (ValueError, TypeError):
        return None


# ==================================================
# LIVE MATCHES
# ==================================================

def get_live_matches():
    now = time.time()

    if now - CACHE["time"] < CACHE_SECONDS:
        return CACHE["matches"]

    data = fetch_cricket_api("currentMatches", 0)

    if data is None:
        return CACHE["matches"]

    matches = data.get("data") or []
    live_matches = []

    for match in matches:
        if not isinstance(match, dict):
            continue

        if is_completed_match(match):
            continue

        live_matches.append({
            "id": match.get("id", ""),
            "event": match.get("name", "Cricket Match"),
            "teams": get_teams(match),
            "score": get_score_text(match),
            "status": match.get("status", "Match in progress"),
            "match_state": "LIVE",
            "date": match.get("date", ""),
            "venue": match.get("venue", "")
        })

    CACHE["matches"] = live_matches
    CACHE["time"] = now

    return live_matches


# ==================================================
# ALL COMPLETED MATCH RESULTS
# ==================================================

def get_match_results():
    now = time.time()

    if now - RESULTS_CACHE["time"] < RESULTS_CACHE_SECONDS:
        return RESULTS_CACHE["matches"]

    api_key = get_api_key()

    if not api_key:
        return RESULTS_CACHE["matches"]

    all_matches = []
    offset = 0
    page_size = 25
    total_rows = None
    scan_complete = False

    # Fetch every page reported by CricAPI.
    while True:
        data = fetch_cricket_api("matches", offset)

        # Do not replace existing results with an incomplete scan.
        if data is None:
            print("Completed results scan stopped at offset:", offset)
            break

        page_matches = data.get("data") or []

        if not isinstance(page_matches, list):
            print("Unexpected matches response.")
            break

        if not page_matches:
            scan_complete = True
            break

        all_matches.extend(page_matches)

        info = data.get("info") or {}

        if info.get("totalRows") is not None:
            try:
                total_rows = int(info["totalRows"])
            except (ValueError, TypeError):
                total_rows = None

        offset += len(page_matches)

        if total_rows is not None:
            if offset >= total_rows:
                scan_complete = True
                break
        elif len(page_matches) < page_size:
            scan_complete = True
            break

    if not scan_complete:
        print("Results scan incomplete. Keeping previous cached results.")
        return RESULTS_CACHE["matches"]

    completed = []
    seen_ids = set()

    for match in all_matches:
        if not isinstance(match, dict):
            continue

        if not is_completed_match(match):
            continue

        match_id = match.get("id")

        if match_id and match_id in seen_ids:
            continue

        if match_id:
            seen_ids.add(match_id)

        completed.append({
            "id": match_id or "",
            "event": match.get("name", "Cricket Match"),
            "teams": get_teams(match),
            "score": get_score_text(match),
            "status": match.get("status", "Match completed"),
            "match_state": "RESULT",
            "date": match.get("date", ""),
            "venue": match.get("venue", "")
        })

    # Latest completed matches first.
    completed.sort(
        key=lambda item: item.get("date", ""),
        reverse=True
    )

    RESULTS_CACHE["matches"] = completed
    RESULTS_CACHE["time"] = now

    print(
        "Completed matches loaded:",
        len(completed),
        "from",
        len(all_matches),
        "API records."
    )

    return completed


# ==================================================
# UPCOMING MATCHES
# ==================================================

def get_upcoming_matches():
    now = time.time()

    if now - UPCOMING_CACHE["time"] < UPCOMING_CACHE_SECONDS:
        return UPCOMING_CACHE["matches"]

    data = fetch_cricket_api("matches", 0)

    if data is None:
        return UPCOMING_CACHE["matches"]

    api_matches = data.get("data") or []
    upcoming = []
    seen_ids = set()

    current_time = datetime.now(timezone.utc)

    for match in api_matches:
        if not isinstance(match, dict):
            continue

        match_date = parse_match_date(match)

        if match_date is None:
            continue

        if match_date <= current_time:
            continue

        if is_completed_match(match):
            continue

        match_id = match.get("id")

        if match_id and match_id in seen_ids:
            continue

        if match_id:
            seen_ids.add(match_id)

        upcoming.append({
            "id": match_id or "",
            "event": match.get("name", "Cricket Match"),
            "teams": get_teams(match),
            "score": "",
            "status": "Upcoming",
            "match_state": "UPCOMING",
            "date": match.get("date", ""),
            "dateTimeGMT": match.get("dateTimeGMT", ""),
            "venue": match.get("venue", "")
        })

    upcoming.sort(
        key=lambda item: item.get("dateTimeGMT")
        or item.get("date", "")
    )

    UPCOMING_CACHE["matches"] = upcoming
    UPCOMING_CACHE["time"] = now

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
# COMPLETED MATCH RESULTS API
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
# ARTICLES
# ==================================================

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
        article=article,
        articles=ARTICLES
    )


@app.route("/api/articles")
def api_articles():
    return jsonify({
        "articles": ARTICLES
    })


# ==================================================
# ABOUT PAGE
# ==================================================

@app.route("/about")
def about():
    return render_template("about.html")


# ==================================================
# CONTACT PAGE
# ==================================================

@app.route("/contact")
def contact():
    return render_template("contact.html")


# ==================================================
# PRIVACY PAGE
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
# RUN FLASK APP
# ==================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
