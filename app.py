
import os
import json
import time
import urllib.request
import urllib.parse

from datetime import datetime, timezone

from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)


# ---------------------------------
# CRICKET NEWS ARTICLES
# ---------------------------------

ARTICLES = [
    {
        "id": 1,
        "category": "INDIA",
        "date": "30 Dec 2026",
        "title": "India cricket: the latest team news and match updates",
        "summary": "Follow team news, selection updates and match reports from Indian cricket.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "This is a starter article for FB CRICKET. Replace this with your own verified reporting."
    },
    {
        "id": 2,
        "category": "IPL",
        "date": "30 Dec 2026",
        "title": "IPL watch: squad news, team plans and tournament stories",
        "summary": "Your destination for IPL team updates and tournament coverage.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        "body": "Verify all player, team and schedule information before publishing."
    },
    {
        "id": 3,
        "category": "INTERNATIONAL",
        "date": "29 Dec 2026",
        "title": "International cricket round-up",
        "summary": "Catch up on international cricket news and performances.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "Add your own verified international cricket report here."
    },
    {
        "id": 4,
        "category": "FEATURES",
        "date": "28 Dec 2026",
        "title": "Players to watch",
        "summary": "Profiles and explainers on players shaping the game.",
        "image": "https://images.unsplash.com/photo-1512719994953-eabf50895df7?auto=format&fit=crop&w=1200&q=80",
        "body": "Create an original player feature with accurate statistics."
    }
]


# ---------------------------------
# CACHE SETTINGS
# ---------------------------------

CACHE = {
    "time": 0,
    "matches": []
}

CACHE_SECONDS = 900

UPCOMING_CACHE = {
    "time": 0,
    "matches": []
}

UPCOMING_CACHE_SECONDS = 1800


# ---------------------------------
# HELPER FUNCTIONS
# ---------------------------------

def api_bool(value):
    return value is True or str(value).strip().lower() in (
        "true", "1", "yes"
    )


def parse_match_date(value):
    if not value:
        return None

    try:
        date_text = str(value).strip()

        if date_text.endswith("Z"):
            date_text = date_text[:-1] + "+00:00"

        match_time = datetime.fromisoformat(date_text)

        if match_time.tzinfo is None:
            match_time = match_time.replace(
                tzinfo=timezone.utc
            )

        return match_time.astimezone(timezone.utc)

    except (ValueError, TypeError):
        return None


# ---------------------------------
# LIVE MATCHES
# ---------------------------------

def get_live_matches():

    api_key = os.environ.get("CRICKET_API_KEY")

    if not api_key:
        app.logger.error("CRICKET_API_KEY is missing")
        return []

    if time.time() - CACHE["time"] < CACHE_SECONDS:
        return CACHE["matches"]

    try:

        params = urllib.parse.urlencode({
            "apikey": api_key,
            "offset": 0
        })

        url = "https://api.cricapi.com/v1/currentMatches?" + params

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "FB-CRICKET/1.0"}
        )

        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))

        if result.get("status") != "success":
            app.logger.error("Live matches API error: %s", result)
            return CACHE["matches"]

        matches = []

        for item in result.get("data", []):

            scores = item.get("score") or []
            score_text = []

            for inning in scores:

                team = inning.get("inning", inning.get("Team", ""))
                runs = inning.get("r", inning.get("Runs", 0))
                wickets = inning.get("w", inning.get("Wickets", 0))
                overs = inning.get("o", inning.get("Overs", ""))

                score_text.append(
                    f"{team}: {runs}/{wickets} ({overs} overs)"
                )

            teams = item.get("teams") or []

            team_text = (
                " vs ".join(teams)
                if teams
                else item.get("name", "Cricket match")
            )

            started = api_bool(item.get("matchStarted"))
            ended = api_bool(item.get("matchEnded"))

            status_text = str(item.get("status", "")).lower()

            result_words = (
                "won by",
                "draw",
                "no result",
                "abandoned",
                "cancelled",
                "match tied"
            )

            if ended or any(word in status_text for word in result_words):
                match_state = "RESULT"

            elif started:
                match_state = "LIVE"

            else:
                match_state = "UPCOMING"

            matches.append({
                "teams": team_text,
                "event": item.get("matchType", "Cricket match"),
                "score": (
                    " | ".join(score_text)
                    if score_text
                    else "Score not available"
                ),
                "status": item.get("status", "Match information"),
                "match_state": match_state
            })

        CACHE["matches"] = matches
        CACHE["time"] = time.time()

        app.logger.info(
            "Live matches loaded: %s",
            len(matches)
        )

        return matches

    except Exception:

        app.logger.exception("Cricket API request failed")

        return CACHE["matches"]


# ---------------------------------
# UPCOMING INTERNATIONAL MATCHES
# ---------------------------------

def get_upcoming_matches():

    api_key = os.environ.get("CRICKET_API_KEY")

    if not api_key:
        app.logger.error("CRICKET_API_KEY is missing")
        return []

    if time.time() - UPCOMING_CACHE["time"] < UPCOMING_CACHE_SECONDS:
        return UPCOMING_CACHE["matches"]

    try:

        params = urllib.parse.urlencode({
            "apikey": api_key,
            "offset": 0
        })

        url = "https://api.cricapi.com/v1/matches?" + params

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "FB-CRICKET/1.0"}
        )

        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))

        if result.get("status") != "success":
            app.logger.error("Upcoming matches API error: %s", result)
            return UPCOMING_CACHE["matches"]

        international_teams = {
            "india",
            "australia",
            "england",
            "pakistan",
            "south africa",
            "new zealand",
            "sri lanka",
            "bangladesh",
            "west indies",
            "afghanistan",
            "ireland",
            "zimbabwe",
            "netherlands",
            "scotland",
            "nepal",
            "united states",
            "united states of america",
            "usa",
            "united arab emirates",
            "uae",
            "namibia",
            "oman",
            "canada",
            "uganda",
            "papua new guinea",
            "hong kong",
            "singapore",
            "jersey",
            "kenya",
            "bermuda",
            "tanzania",
            "malaysia"
        }

        now = datetime.now(timezone.utc)

        upcoming = []

        for item in result.get("data", []):

            teams = item.get("teams") or []

            if len(teams) != 2:
                continue

            recognised = []

            for team in teams:

                name = str(team).strip().lower()
                name = name.replace(" women", "").strip()

                recognised.append(
                    name in international_teams
                )

            if not all(recognised):
                continue

            match_date = (
                item.get("dateTimeGMT")
                or item.get("date")
            )

            match_time = parse_match_date(match_date)

            if match_time is None:
                app.logger.warning(
                    "Could not read fixture date: %s",
                    match_date
                )
                continue

            if match_time <= now:
                continue

            upcoming.append({
                "teams": " vs ".join(teams),
                "event": item.get("matchType", "Cricket"),
                "date": item.get("date", ""),
                "dateTimeGMT": item.get("dateTimeGMT", ""),
                "venue": item.get("venue") or "Venue not available",
                "status": item.get("status") or "Match not started"
            })

        upcoming.sort(
            key=lambda match: (
                match["dateTimeGMT"] or match["date"]
            )
        )

        UPCOMING_CACHE["matches"] = upcoming
        UPCOMING_CACHE["time"] = time.time()

        app.logger.info(
            "Upcoming international matches found: %s",
            len(upcoming)
        )

        return upcoming

    except Exception:

        app.logger.exception(
            "Upcoming matches API request failed"
        )

        return UPCOMING_CACHE["matches"]


# ---------------------------------
# HOME PAGE
# ---------------------------------

@app.route("/")
def home():

    matches = get_live_matches()

    upcoming_matches = get_upcoming_matches()

    return render_template(
        "index.html",
        articles=ARTICLES,
        matches=matches,
        upcoming_matches=upcoming_matches
    )


# ---------------------------------
# LIVE SCORE API
# ---------------------------------

@app.route("/api/live-scores")
def live_scores():

    return jsonify({
        "matches": get_live_matches()
    })


# ---------------------------------
# UPCOMING MATCHES API
# ---------------------------------

@app.route("/api/upcoming-matches")
def upcoming_scores():

    return jsonify({
        "matches": get_upcoming_matches()
    })


# ---------------------------------
# ARTICLE PAGE
# ---------------------------------

@app.route("/article/<int:article_id>")
def article(article_id):

    item = next(
        (a for a in ARTICLES if a["id"] == article_id),
        None
    )

    if item is None:
        abort(404)

    return render_template(
        "article.html",
        article=item
    )


# ---------------------------------
# ARTICLES API
# ---------------------------------

@app.route("/api/articles")
def api_articles():

    return jsonify(ARTICLES)


# ---------------------------------
# ABOUT PAGE
# ---------------------------------

@app.route("/about")
def about():

    return render_template(
        "page.html",
        page_title="About FB CRICKET",
        page_text="FB CRICKET is an independent cricket news project."
    )


# ---------------------------------
# CONTACT PAGE
# ---------------------------------

@app.route("/contact")
def contact():

    return render_template(
        "page.html",
        page_title="Contact FB CRICKET",
        page_text="For news tips and enquiries, contact FB CRICKET."
    )


# ---------------------------------
# PRIVACY PAGE
# ---------------------------------

@app.route("/privacy")
def privacy():

    return render_template(
        "page.html",
        page_title="Privacy Policy",
        page_text="Read our privacy policy before using this website."
    )


# ---------------------------------
# RUN APPLICATION
# ---------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
