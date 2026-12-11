"""
Shared helpers: expiry status, login protection, and notification building.

The expiry rules from the specification live here in one place so every
page agrees on what "expiring soon" means.
"""

import re
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from flask import flash, g, redirect, session, url_for

from .db import execute, query_all, query_one
from .translations import DEFAULT_LANGUAGE, translate

# ── Reference lists used by the dropdowns in the food forms ──────────
CATEGORIES = [
    "Fruits", "Vegetables", "Dairy", "Grains", "Bakery",
    "Meat", "Beverages", "Packaged Food", "Other",
]

STORAGE_LOCATIONS = ["Refrigerator", "Freezer", "Pantry", "Other"]

UNITS = ["pcs", "kg", "g", "litre", "ml", "packet", "bottle", "dozen", "bunch"]

# The specification's threshold: 3 days or fewer means "expiring soon".
EXPIRY_SOON_DAYS = 3


# ── Expiry status ────────────────────────────────────────────────────
def parse_date(value: str):
    """Turn a 'YYYY-MM-DD' string into a date object. None if unparseable."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def days_until(expiry_date: str) -> int | None:
    """
    Whole days from today until the expiry date.
    Negative means the date has already passed.
    """
    parsed = parse_date(expiry_date)
    if parsed is None:
        return None
    return (parsed - date.today()).days


def compute_status(expiry_date: str) -> str:
    """
    Apply the project's three-state rule:

        'expired'       — the expiry date has passed
        'expiring_soon' — 3 days or fewer remaining
        'fresh'         — more than 3 days remaining

    Status is calculated on demand rather than stored in a column. If it
    were stored it would silently go stale the moment the date rolled
    over, and would need a scheduled job to keep it honest.
    """
    remaining = days_until(expiry_date)
    if remaining is None:
        return "fresh"
    if remaining < 0:
        return "expired"
    if remaining <= EXPIRY_SOON_DAYS:
        return "expiring_soon"
    return "fresh"


STATUS_LABELS = {
    "fresh": "Fresh",
    "expiring_soon": "Expiring Soon",
    "expired": "Expired",
}


def tr(key: str) -> str:
    """
    Translate using the language on the current request.

    Views and helpers use this; templates use the `t()` injected by the
    context processor. Both end up in the same dictionary.
    """
    return translate(key, g.get("lang", DEFAULT_LANGUAGE))


def describe_days(expiry_date: str) -> str:
    """Human wording for how long is left, e.g. 'Expires tomorrow'."""
    remaining = days_until(expiry_date)
    if remaining is None:
        return ""
    if remaining < -1:
        return tr("days.expired_n").format(n=abs(remaining))
    if remaining == -1:
        return tr("days.expired_yesterday")
    if remaining == 0:
        return tr("days.today")
    if remaining == 1:
        return tr("days.tomorrow")
    return tr("days.left_n").format(n=remaining)


def decorate_item(row) -> dict:
    """
    Convert a food_items row into a dictionary with the derived fields the
    templates need. Keeping this in one function means every page shows
    the same status for the same item.
    """
    item = dict(row)
    item["status"] = compute_status(item["expiry_date"])
    item["status_label"] = STATUS_LABELS[item["status"]]
    item["days_left"] = days_until(item["expiry_date"])
    item["days_text"] = describe_days(item["expiry_date"])
    return item


# ── Authentication guard ─────────────────────────────────────────────
def login_required(view):
    """
    Block a page unless someone is logged in.

    Put @login_required under @bp.route(...) on any view that touches
    private data. Without it, typing the URL directly would skip the
    login screen entirely.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def current_user_id() -> int:
    return session.get("user_id")


# ── Notifications ────────────────────────────────────────────────────
def refresh_notifications(user_id: int) -> None:
    """
    Create in-app alerts for this user's food that needs attention.

    Called when the dashboard or the notifications page loads, so alerts
    stay current without needing a background scheduler — which would be
    overkill here and harder to demonstrate.

    Each (item, type) pair is only ever inserted once, so revisiting the
    dashboard does not pile up duplicates. An item can still produce a
    second alert later as it moves from 'expiring soon' to 'expired',
    because that is a different type.
    """
    items = query_all(
        "SELECT * FROM food_items WHERE user_id = ? AND is_consumed = 0",
        (user_id,),
    )

    for row in items:
        remaining = days_until(row["expiry_date"])
        if remaining is None:
            continue

        if remaining < 0:
            kind = "expired"
            message = (
                f"Your {row['name']} has expired. "
                f"Please dispose of it safely or compost it."
            )
        elif remaining == 1:
            kind = "expiring_tomorrow"
            message = (
                f"Your {row['name']} expires tomorrow. "
                f"Consider using or sharing it."
            )
        elif remaining <= EXPIRY_SOON_DAYS:
            kind = "expiring_soon"
            message = (
                f"Your {row['name']} expires in {remaining} days. "
                f"Plan a meal around it."
            )
        else:
            continue  # still fresh — nothing to tell the user

        already_sent = query_one(
            "SELECT id FROM notifications "
            "WHERE user_id = ? AND food_item_id = ? AND type = ?",
            (user_id, row["id"], kind),
        )
        if already_sent is None:
            execute(
                "INSERT INTO notifications (user_id, message, type, subject, food_item_id) "
                "VALUES (?, ?, ?, ?, ?)",
                # `subject` is the food name alone. The template rebuilds the
                # sentence in whatever language the reader has chosen; the
                # English `message` stays as a fallback.
                (user_id, message, kind, row["name"], row["id"]),
            )


def unread_notification_count(user_id: int) -> int:
    row = query_one(
        "SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND is_read = 0",
        (user_id,),
    )
    return row["n"] if row else 0


# ── Share listings ───────────────────────────────────────────────────
def expire_old_shares() -> None:
    """
    Mark community listings as expired once their date passes.

    The specification asks for expired listings to be removed or marked.
    Marking is the better choice — deleting would also destroy the rescue
    requests attached to them, and the donor's history along with it.
    """
    execute(
        "UPDATE food_shares SET status = 'expired' "
        "WHERE status IN ('available', 'requested') AND expiry_date < ?",
        (date.today().isoformat(),),
    )


# ── Recipe pictures ──────────────────────────────────────────────────
# Each recipe has a picture in app/static/images/recipes, named after
# the recipe.
#
# These are real photographs of the dishes, downloaded once from
# Wikimedia Commons and kept in the repository, so the app still needs
# no internet connection at runtime. Every photograph is under a licence
# that permits reuse; the source, photographer and licence of each one
# are listed in that folder's CREDITS.md.
#
# A drawn SVG of the same name is kept as a second choice, and
# default.svg as a last one, so a recipe added later — or a photograph
# that ever goes missing — still shows a sensible tile instead of a
# broken image.
#
# The picture is found from the recipe's name rather than stored in the
# database, which means no schema change and no reseeding.
RECIPE_IMAGE_DIR = Path(__file__).parent / "static" / "images" / "recipes"


def recipe_slug(name: str) -> str:
    """"Tomato and Basil Soup" -> "tomato-and-basil-soup"."""
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def recipe_image(name: str) -> str:
    """The path under static/ of the picture for this recipe."""
    slug = recipe_slug(name)
    if slug:
        # Photograph first, drawing second.
        for ext in ("jpg", "svg"):
            if (RECIPE_IMAGE_DIR / f"{slug}.{ext}").exists():
                return f"images/recipes/{slug}.{ext}"
    return "images/recipes/default.svg"
