"""
Entry point for the Food Waste Reduction & Expiry Management System.

Run it with:
    python run.py

Then open http://127.0.0.1:5000 in a browser.
"""

from app import create_app

app = create_app()

if __name__ == "__main__":
    # debug=True auto-reloads the server when you save a file and shows a
    # helpful error page in the browser. Turn it off before deploying.
    app.run(debug=True)
