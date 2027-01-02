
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

CACHE = {"time": 0, "matches": []}
CACHE_SECONDS = 900

UPCOMING_CACHE = {"time": 0, "matches": []}
UPCOMING_CACHE_SECONDS = 1800


# ---------------------------------
# UPCOMING FIXTURE FALLBACK
# ---------------------------------

FALLBACK_FIXTURES = [
    {
        "teams": "India vs Zimbabwe",
        "event": "1st ODI",
        "date": "3 Jan 2027",
        "dateTimeGMT": "2027-01-03T08:30:00+00:00",
        "venue": "Eden Gardens, Kolkata",
        "status": "Match not started"
    },
    {
        "teams": "South Africa vs England",
        "event": "3rd Test",
        "date": "3 Jan 2027",
        "dateTimeGMT": "2027-01-03T08:30:00+00:00",
        "venue": "Newlands, Cape Town",
        "status": "Match not started"
    },
    {
        "teams": "Australia vs New Zealand",
        "event": "4th Test",
        "date": "4 Jan 2027",
        "dateTimeGMT": "2027-01-03T23:30:00+00:00",
        "venue": "Sydney Cricket Ground, Sydney",
        "status": "Match not started"
    },
    {
        "teams": "India vs Zimbabwe",
        "event": "2nd ODI",
        "date": "6 Jan 2027",
        "dateTimeGMT": "2027-01-06T08:30:00+00:00",
        "venue": "Rajiv Gandhi International Stadium, Hyderabad",
        "status": "Match not started"
    },
    {
        "teams": "India vs Zimbabwe",
        "event": "3rd ODI",
        "date": "9 Jan 2027",
        "dateTimeGMT": "2027-01-09T08:30:00+00:00",
        "venue": "Wankhede Stadium, Mumbai",
        "status": "Match not started"
    },
    {
        "teams": "South Africa vs England",
        "event": "1st ODI",
        "date": "10 Jan 2027",
        "dateTimeGMT": "2027-01-10T08:00:00+00:00",
        "venue": "Boland Park, Paarl",
        "status": "Match not started"
    },
    {
        "teams": "South Africa vs England",
        "event": "2nd ODI",
        "date": "13 Jan 2027",
        "dateTimeGMT": "2027-01-13T11:30:00+00:00",
        "venue": "Mangaung Oval, Bloemfontein",
        "status": "Match not started"
    },
    {
        "teams": "South Africa vs England",
        "event": "3rd ODI",
        "date": "15 Jan 2027",
        "dateTimeGMT": "2027-01-15T08:00:00+00:00",
        "venue": "Mangaung Oval, Bloemfontein",
        "status": "Match not started"
    },
    {
        "teams": "New Zealand vs Sri Lanka",
        "event": "1st ODI",
        "date": "16 Jan 2027",
        "dateTimeGMT": "2027-01-16T02:00:00+00:00",
        "venue": "McLean Park, Napier",
        "status": "Match not started"
    },
    {
        "teams": "New Zealand vs Sri Lanka",
        "event": "2nd ODI",
        "date": "19 Jan 2027",
        "dateTimeGMT": "2027-01-19T02:00:00+00:00",
        "venue": "Basin Reserve, Wellington",
        "status": "Match not started"
    },
    {
        "teams": "India vs Australia",
        "event": "1st Test",
        "date": "21 Jan 2027",
        "dateTimeGMT": "2027-01-21T04:00:00+00:00",
        "venue": "Vidarbha Cricket Association Stadium, Nagpur",
        "status": "Match not started"
    },
    {
        "teams": "New Zealand vs Sri Lanka",
        "event": "3rd ODI",
        "date": "22 Jan 2027",
        "dateTimeGMT": "2027-01-22T02:00:00+00:00",
        "venue": "University Oval, Dunedin",
        "status": "Match not started"
    }
]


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
            match_time = match_time.replace(tzinfo=timezone.utc)

        return match_time.astimezone(timezone.utc)

    except (ValueError, TypeError):
        return None


# ---------------------------------
# FETCH LIVE AND COMPLETED MATCHES
# ---------------------------------

def get_all_matches():

    if time.time() - CACHE["time"] < CACHE_SECONDS:
        return CACHE["matches"]

    api_key = os.environ.get("CRICKET_API_KEY")

    if not api_key:
        app.logger.error("CRICKET_API_KEY is missing")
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
            app.logger.error("Cricket API error: %s", result)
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

        app.logger.info("All matches loaded: %s", len(matches))

        return matches

    except Exception:
        app.logger.exception("Cricket API request failed")
        return CACHE["matches"]


# ---------------------------------
# LIVE MATCHES
# ---------------------------------

def get_live_matches():

    return [
        match for match in get_all_matches()
        if match["match_state"] == "LIVE"
    ]


# ---------------------------------
# MATCH RESULTS
# ---------------------------------

def get_match_results():

    return [
        match for match in get_all_matches()
        if match["match_state"] == "RESULT"
    ]


# ---------------------------------
# UPCOMING INTERNATIONAL MATCHES
# ---------------------------------

def get_upcoming_matches():

    if time.time() - UPCOMING_CACHE["time"] < UPCOMING_CACHE_SECONDS:
        return UPCOMING_CACHE["matches"]

    api_key = os.environ.get("CRICKET_API_KEY")
    api_matches = []

    if api_key:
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

            if result.get("status") == "success":

                for item in result.get("data", []):

                    teams = item.get("teams") or []

                    if len(teams) != 2:
                        continue

                    match_date = (
                        item.get("dateTimeGMT")
                        or item.get("date")
                    )

                    match_time = parse_match_date(match_date)

                    if match_time is None:
                        continue

                    if match_time <= datetime.now(timezone.utc):
                        continue

                    api_matches.append({
                        "teams": " vs ".join(teams),
                        "event": item.get("matchType", "Cricket"),
                        "date": item.get("date", ""),
                        "dateTimeGMT": item.get("dateTimeGMT", ""),
                        "venue": item.get("venue") or "Venue not available",
                        "status": item.get("status") or "Match not started"
                    })

        except Exception:
            app.logger.exception("Upcoming API request failed")

    combined = []
    seen = set()

    for match in api_matches + FALLBACK_FIXTURES:

        match_time = parse_match_date(
            match.get("dateTimeGMT") or match.get("date")
        )

        if match_time is None:
            continue

        if match_time <= datetime.now(timezone.utc):
            continue

        unique_key = (
            match.get("teams", "").lower(),
            match.get("event", "").lower(),
            match_time.date().isoformat()
        )

        if unique_key in seen:
            continue

        seen.add(unique_key)
        combined.append(match)

    combined.sort(
        key=lambda match: (
            parse_match_date(
                match.get("dateTimeGMT") or match.get("date")
            ) or datetime.max.replace(tzinfo=timezone.utc)
        )
    )

    UPCOMING_CACHE["matches"] = combined
    UPCOMING_CACHE["time"] = time.time()

    app.logger.info("Upcoming matches displayed: %s", len(combined))

    return combined


# ---------------------------------
# HOME PAGE
# ---------------------------------

@app.route("/")
def home():

    matches = get_live_matches()
    results = get_match_results()
    upcoming_matches = get_upcoming_matches()

    return render_template(
        "index.html",
        articles=ARTICLES,
        matches=matches,
        results=results,
        upcoming_matches=upcoming_matches
    )


# ---------------------------------
# LIVE SCORES API
# ---------------------------------

@app.route("/api/live-scores")
def live_scores():

    return jsonify({
        "matches": get_live_matches()
    })


# ---------------------------------
# MATCH RESULTS API
# ---------------------------------

@app.route("/api/match-results")
def match_results():

    return jsonify({
        "matches": get_match_results()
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
