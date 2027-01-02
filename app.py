
import os
import json
import time
import urllib.request
import urllib.parse

from flask import Flask, render_template, jsonify, abort

app = Flask(__name__)

ARTICLES = [
    {
        "id": 1, "category": "INDIA", "date": "30 Dec 2026",
        "title": "India cricket: the latest team news and match updates",
        "summary": "Follow team news, selection updates and match reports from Indian cricket.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "This is a starter article for FB CRICKET. Replace this with your own verified reporting."
    },
    {
        "id": 2, "category": "IPL", "date": "30 Dec 2026",
        "title": "IPL watch: squad news, team plans and tournament stories",
        "summary": "Your destination for IPL team updates and tournament coverage.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        "body": "Verify all player, team and schedule information before publishing."
    },
    {
        "id": 3, "category": "INTERNATIONAL", "date": "29 Dec 2026",
        "title": "International cricket round-up",
        "summary": "Catch up on international cricket news and performances.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "Add your own verified international cricket report here."
    },
    {
        "id": 4, "category": "FEATURES", "date": "28 Dec 2026",
        "title": "Players to watch",
        "summary": "Profiles and explainers on players shaping the game.",
        "image": "https://images.unsplash.com/photo-1512719994953-eabf50895df7?auto=format&fit=crop&w=1200&q=80",
        "body": "Create an original player feature with accurate statistics."
    }
]

# Cache results to protect the 100-request daily free allowance.
CACHE = {"time": 0, "matches": []}
CACHE_SECONDS = 900

def api_bool(value):
    return value is True or str(value).strip().lower() in (
        "true", "1", "yes"
    )
def get_live_matches():
def get_live_matches():
    api_key = os.environ.get("CRICKET_API_KEY")

    if not api_key:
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

            teams = item.get("teams", [])
            team_text = " vs ".join(teams) if teams else item.get(
                "name", "Cricket match"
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
                "score": " | ".join(score_text) if score_text else "Score not available",
                "status": item.get("status", "Match information"),
                "match_state": match_state
            })

        CACHE["matches"] = matches
        CACHE["time"] = time.time()

        return matches

    except Exception:
        app.logger.exception("Cricket API request failed")
        return CACHE["matches"]

@app.route("/")
def home():
    matches = get_live_matches()
    return render_template(
        "index.html",
        articles=ARTICLES,
        matches=matches
    )


@app.route("/api/live-scores")
def live_scores():
    return jsonify({
        "matches": get_live_matches()
    })


@app.route("/article/<int:article_id>")
def article(article_id):
    item = next((a for a in ARTICLES if a["id"] == article_id), None)

    if item is None:
        abort(404)

    return render_template("article.html", article=item)


@app.route("/api/articles")
def api_articles():
    return jsonify(ARTICLES)


@app.route("/about")
def about():
    return render_template(
        "page.html",
        page_title="About FB CRICKET",
        page_text="FB CRICKET is an independent cricket news project."
    )


@app.route("/contact")
def contact():
    return render_template(
        "page.html",
        page_title="Contact FB CRICKET",
        page_text="For news tips and enquiries, contact FB CRICKET."
    )


@app.route("/privacy")
def privacy():
    return render_template(
        "page.html",
        page_title="Privacy Policy",
        page_text="Read our privacy policy before using this website."
    )


if __name__ == "__main__":
    app.run(debug=True)
