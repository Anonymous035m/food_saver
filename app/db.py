"""
Database helpers.

We use Python's built-in `sqlite3` module directly rather than an ORM.
For a project this size that keeps things transparent — every query is
visible SQL you can read, explain, and run by hand in a SQLite browser.

Flask's `g` object holds one connection per request, so a single request
never opens the database twice.
"""

import sqlite3
from flask import current_app, g


def get_db() -> sqlite3.Connection:
    """Return this request's database connection, opening it if needed."""
    if "db" not in g:
        g.db = sqlite3.connect(
            current_app.config["DATABASE"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        # Rows behave like dictionaries: row["name"] instead of row[1].
        # Much easier to read in templates.
        g.db.row_factory = sqlite3.Row
        # SQLite does not enforce foreign keys unless you ask it to.
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None) -> None:
    """Close the connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql: str, params: tuple = ()) -> list:
    """Run a SELECT and return every row."""
    return get_db().execute(sql, params).fetchall()


def query_one(sql: str, params: tuple = ()):
    """Run a SELECT and return the first row, or None."""
    return get_db().execute(sql, params).fetchone()


def execute(sql: str, params: tuple = ()) -> int:
    """Run an INSERT/UPDATE/DELETE, commit, and return the new row id."""
    db = get_db()
    cursor = db.execute(sql, params)
    db.commit()
    return cursor.lastrowid


def init_db() -> None:
    """Create all tables from schema.sql, dropping any that exist."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    db.commit()
