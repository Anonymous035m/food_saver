"""
Application factory.

`create_app()` builds and configures the Flask application. Using a
factory (rather than a module-level `app = Flask(__name__)`) keeps the
configuration in one place and makes the app easy to create fresh inside
a script such as seed.py.
"""

import os

from flask import Flask, g, session

from . import db


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)

    app.config.from_mapping(
        # In a real deployment this would come from an environment
        # variable. A fixed value here keeps login sessions working
        # across restarts while you develop.
        SECRET_KEY="dev-secret-key-change-me",
        DATABASE=os.path.join(app.instance_path, "fwrems.sqlite"),
        UPLOAD_FOLDER=os.path.join(app.root_path, "static", "uploads"),
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,  # 4 MB cap on share photos
    )

    if test_config:
        app.config.update(test_config)

    # instance/ holds the database; static/uploads holds share photos.
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Close the database connection after every request.
    app.teardown_appcontext(db.close_db)

    # ── Make the logged-in user available to every view and template ──
    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            g.user = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
            # Session points at a deleted account — clear it.
            if g.user is None:
                session.clear()

    # ── Language: read the choice once per request ───────────────────
    @app.before_request
    def load_language():
        from .translations import DEFAULT_LANGUAGE, LANGUAGE_CODES

        lang = session.get("lang", DEFAULT_LANGUAGE)
        # Guard against a tampered-with session cookie naming a language
        # we do not have — fall back rather than hand a bad key to t().
        g.lang = lang if lang in LANGUAGE_CODES else DEFAULT_LANGUAGE

    @app.context_processor
    def inject_globals():
        """Values every template can use without the view passing them."""
        from .translations import LANGUAGES, translate
        from .utils import unread_notification_count

        count = unread_notification_count(g.user["id"]) if g.get("user") else 0
        lang = g.get("lang", "en")

        return {
            "current_user": g.get("user"),
            "unread_count": count,
            # `t` is the translation function every template calls:
            #     {{ t('nav.dashboard') }}
            "t": lambda key: translate(key, lang),
            "current_lang": lang,
            "languages": LANGUAGES,
        }

    # ── Blueprints: one module per area of the site ───────────────────
    from . import auth, community, inventory, main

    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(inventory.bp)
    app.register_blueprint(community.bp)

    # ── CLI: `flask --app run init-db` rebuilds the tables ────────────
    @app.cli.command("init-db")
    def init_db_command():
        db.init_db()
        print("Database initialised.")

    return app
