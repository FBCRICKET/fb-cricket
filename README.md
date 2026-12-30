# FB CRICKET Website

A responsive starter cricket news website built with Python (Flask), HTML, CSS and JavaScript.

## Requirements
- Python 3.10 or newer
- Internet connection for Google Fonts and the sample remote article images

## Run locally
1. Extract the ZIP file.
2. Open a terminal/command prompt inside the `fb_cricket_website` folder.
3. Create and activate a virtual environment (recommended):
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install Flask: `pip install -r requirements.txt`
5. Start the website: `python app.py`
6. Open `http://127.0.0.1:5000` in your browser.

## Project structure
- `app.py` — Python Flask server and starter article data
- `templates/` — HTML pages
- `static/css/style.css` — responsive design
- `static/js/main.js` — mobile menu, category filters and search
- `static/images/fb-cricket-logo.png` — FB CRICKET logo

## Important before publishing
- The match cards are placeholders and are NOT live scores.
- The starter articles are sample content. Replace them with original, verified reporting.
- Replace the contact and privacy page text with your real details and a suitable privacy policy.
- Check image licences and terms before using images commercially.
- Do not copy Cricbuzz branding, articles, images, score data or other protected content.
- `debug=True` is for local development only. Use a production WSGI server and hosting platform for a public launch.
- A free subdomain and hosting provider may have limits. Public deployment requires a hosting service that supports Python/Flask; Blogger hosting does not run this Flask app directly.
