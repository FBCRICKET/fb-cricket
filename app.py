from flask import Flask, render_template, jsonify, abort
from datetime import datetime

app = Flask(__name__)

# Starter content: replace these sample stories and scores with verified updates.
ARTICLES = [
    {
        "id": 1, "category": "INDIA", "date": "30 Dec 2026",
        "title": "India cricket: the latest team news and match updates",
        "summary": "Follow team news, selection updates and match reports from Indian cricket.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "This is a starter article for the FB CRICKET website. Replace this text with your own original, verified reporting. Add the match context, important performances, quotes from approved sources and the next fixture."
    },
    {
        "id": 2, "category": "IPL", "date": "30 Dec 2026",
        "title": "IPL watch: squad news, team plans and tournament stories",
        "summary": "Your destination for IPL team updates, player news and tournament coverage.",
        "image": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        "body": "Use this article page for original IPL coverage. Verify all player, team, schedule and injury information before publishing."
    },
    {
        "id": 3, "category": "INTERNATIONAL", "date": "29 Dec 2026",
        "title": "International cricket round-up: stories from around the world",
        "summary": "Catch up on international cricket news, results and performances.",
        "image": "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
        "body": "Add your own international cricket report here. Include the competition, teams, result and key moments after checking reliable sources."
    },
    {
        "id": 4, "category": "FEATURES", "date": "28 Dec 2026",
        "title": "Players to watch: form, records and performances",
        "summary": "Profiles and explainers on the players shaping the game.",
        "image": "https://images.unsplash.com/photo-1512719994953-eabf50895df7?auto=format&fit=crop&w=1200&q=80",
        "body": "Create an original player feature with accurate statistics, context and links to sources."
    }
]

# These are clearly marked demonstration fixtures, not live scores.
MATCHES = [
    {"teams": "IND vs AUS", "event": "Demo match card", "status": "Sample score — not live", "score": "Live score provider not connected"},
    {"teams": "ENG vs SA", "event": "Demo match card", "status": "Sample fixture — not verified", "score": "Add a confirmed schedule"}
]

@app.route("/")
def home():
    return render_template("index.html", articles=ARTICLES, matches=MATCHES)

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
    return render_template("page.html", page_title="About FB CRICKET",
        page_text="FB CRICKET is an independent cricket news project. We aim to publish original cricket news, match reports, features and updates. Add your owner/editor details and contact information before launching.")

@app.route("/contact")
def contact():
    return render_template("page.html", page_title="Contact FB CRICKET",
        page_text="For news tips, corrections and business enquiries, add your official email address and social media links here before publishing.")

@app.route("/privacy")
def privacy():
    return render_template("page.html", page_title="Privacy Policy",
        page_text="Add a complete privacy policy before collecting personal information, using analytics, or displaying advertisements. Explain cookies, third-party services, data use and contact details.")

if __name__ == "__main__":
    app.run(debug=True)
