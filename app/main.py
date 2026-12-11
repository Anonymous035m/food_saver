"""
Landing page, dashboard, "Use It Soon", notifications, profile, analytics.
"""

from urllib.parse import urlparse

from flask import (
    Blueprint, flash, g, jsonify, redirect, render_template, request, session, url_for,
)

from .db import execute, query_all, query_one
from .translations import LANGUAGE_CODES
from .utils import (
    CATEGORIES,
    decorate_item,
    expire_old_shares,
    tr,
    login_required,
    recipe_image,
    refresh_notifications,
    unread_notification_count,
)

bp = Blueprint("main", __name__)


# ── Language switching ───────────────────────────────────────────────
@bp.route("/language/<string:code>")
def set_language(code: str):
    """
    Store the chosen language in the session and return to the page the
    visitor came from.

    No @login_required — someone reading the landing page before signing
    up should be able to switch language too, which is the whole point of
    a community-facing site.
    """
    if code in LANGUAGE_CODES:
        session["lang"] = code

    # `request.referrer` sends them back where they were, so switching
    # language does not also throw away the page they were reading.
    # Validated against our own routes to avoid an open redirect.
    target = request.referrer
    if not target or urlparse(target).netloc != urlparse(request.host_url).netloc:
        target = url_for("main.landing")
    return redirect(target)


# ── Landing ──────────────────────────────────────────────────────────
@bp.route("/")
def landing():
    if g.user:
        return redirect(url_for("main.dashboard"))
    return render_template("landing.html")


# ── Statistics shared by the dashboard and the profile page ──────────
def gather_stats(user_id: int) -> dict:
    """
    Every headline number in one place, so the dashboard and the profile
    can never disagree about how much money someone has saved.
    """
    items = [
        decorate_item(r)
        for r in query_all("SELECT * FROM food_items WHERE user_id = ?", (user_id,))
    ]

    active = [i for i in items if not i["is_consumed"]]
    consumed = [i for i in items if i["is_consumed"]]
    expiring = [i for i in active if i["status"] == "expiring_soon"]
    expired = [i for i in active if i["status"] == "expired"]

    # Money saved = what the user actually ate instead of binning.
    money_saved = sum(i["estimated_cost"] or 0 for i in consumed)
    money_wasted = sum(i["estimated_cost"] or 0 for i in expired)

    # Food this user gave away that someone collected.
    shared = query_one(
        "SELECT COUNT(*) AS n FROM food_shares WHERE user_id = ?", (user_id,)
    )["n"]

    # Food this user collected from someone else.
    rescued = query_one(
        "SELECT COUNT(*) AS n FROM rescue_requests "
        "WHERE requester_id = ? AND status = 'collected'",
        (user_id,),
    )["n"]

    # Of everything that reached an outcome, what share was used rather
    # than wasted? Items still sitting in the fridge are excluded —
    # their outcome is not decided yet.
    decided = len(consumed) + len(expired)
    waste_reduction = round(len(consumed) / decided * 100) if decided else 0

    return {
        "total_items": len(active),
        "expiring_count": len(expiring),
        "expired_count": len(expired),
        "consumed_count": len(consumed),
        "rescued_count": rescued,
        "shared_count": shared,
        "money_saved": round(money_saved, 2),
        "money_wasted": round(money_wasted, 2),
        "waste_reduction": waste_reduction,
        # Deliberately NOT called "items": in a Jinja template `stats.items`
        # resolves to the dict's own .items() method, not this key, and the
        # page dies with "object of type builtin_function_or_method has no
        # len()". Any key named after a dict method hits the same trap.
        "all_items": items,
        "active": active,
        "expiring": expiring,
        "expired": expired,
    }


# ── Dashboard ────────────────────────────────────────────────────────
@bp.route("/dashboard")
@login_required
def dashboard():
    user_id = g.user["id"]

    # Keep alerts and listing states current on every visit.
    refresh_notifications(user_id)
    expire_old_shares()

    stats = gather_stats(user_id)

    # "Expiring Soon" panel: anything already expired or close to it,
    # soonest first, so the most urgent item is at the top.
    attention = sorted(
        [i for i in stats["active"] if i["status"] in ("expiring_soon", "expired")],
        key=lambda i: i["days_left"] if i["days_left"] is not None else 999,
    )

    recent_notifications = query_all(
        "SELECT * FROM notifications WHERE user_id = ? "
        "ORDER BY created_at DESC, id DESC LIMIT 5",
        (user_id,),
    )

    return render_template(
        "dashboard.html",
        stats=stats,
        attention=attention,
        notifications=recent_notifications,
    )


# ── Use It Soon ──────────────────────────────────────────────────────
@bp.route("/use-it-soon")
@login_required
def use_it_soon():
    """
    Food approaching expiry, plus recipes that use those ingredients.

    Matching is a plain substring check against each recipe's ingredient
    list — no AI, as the brief specifies. A recipe scores one point per
    ingredient the user already has, and anything scoring zero is hidden.
    """
    user_id = g.user["id"]

    urgent = sorted(
        [
            decorate_item(r)
            for r in query_all(
                "SELECT * FROM food_items WHERE user_id = ? AND is_consumed = 0",
                (user_id,),
            )
        ],
        key=lambda i: i["days_left"] if i["days_left"] is not None else 999,
    )
    urgent = [i for i in urgent if i["status"] in ("expiring_soon", "expired")]

    have = {i["name"].lower() for i in urgent}

    suggestions = []
    for recipe in query_all("SELECT * FROM recipes"):
        needed = [ing.strip().lower() for ing in recipe["ingredients"].split(",")]
        matched = [
            ing
            for ing in needed
            if any(food in ing or ing in food for food in have)
        ]
        if matched:
            suggestions.append(
                {
                    **dict(recipe),
                    "ingredient_list": [i.strip() for i in recipe["ingredients"].split(",")],
                    "step_list": [s.strip() for s in recipe["steps"].split("|")],
                    "match_count": len(matched),
                    "matched": matched,
                    "image": recipe_image(recipe["name"]),
                }
            )

    # Best matches first, then quickest to cook.
    suggestions.sort(key=lambda r: (-r["match_count"], r["cooking_time"]))

    return render_template(
        "use_it_soon.html", urgent=urgent, suggestions=suggestions[:8]
    )


# ── Notifications ────────────────────────────────────────────────────
@bp.route("/notifications")
@login_required
def notifications():
    user_id = g.user["id"]
    refresh_notifications(user_id)
    rows = query_all(
        "SELECT * FROM notifications WHERE user_id = ? "
        "ORDER BY is_read ASC, created_at DESC, id DESC",
        (user_id,),
    )
    return render_template("notifications.html", notifications=rows)


@bp.route("/api/notifications/poll")
@login_required
def poll_notifications():
    """
    Alerts that have not been popped up yet, for the toast system.

    Called by static/js/toasts.js on page load and then periodically, so
    an alert can appear while the user is sitting on any page rather than
    only when they happen to open the dashboard.

    Returning an alert here marks it `is_toasted`, which is what stops it
    popping up again on every navigation. It stays *unread* until the user
    actually opens the alerts page, so the nav badge is unaffected.
    """
    user_id = g.user["id"]

    # Generate any alerts that have become due since the last check — this
    # is why a toast can appear without visiting the dashboard.
    refresh_notifications(user_id)

    rows = query_all(
        "SELECT * FROM notifications WHERE user_id = ? AND is_toasted = 0 "
        # Oldest first: if several are pending, the most urgent food (which
        # raised its alert earliest) is the first thing the user sees.
        "ORDER BY id ASC LIMIT 4",
        (user_id,),
    )

    for row in rows:
        execute("UPDATE notifications SET is_toasted = 1 WHERE id = ?", (row["id"],))

    def text_for(row) -> str:
        """Same rule as templates/_macros.html — rebuild in the reader's language."""
        kind = row["type"]
        if row["subject"] and kind in ("expired", "expiring_tomorrow", "expiring_soon"):
            return tr("note." + kind).format(subject=row["subject"])
        return row["message"]

    return jsonify(
        {
            "notifications": [
                {"id": r["id"], "type": r["type"], "text": text_for(r)} for r in rows
            ],
            "unread": unread_notification_count(user_id),
        }
    )


@bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ?", (g.user["id"],)
    )
    flash("All notifications marked as read.", "success")
    return redirect(url_for("main.notifications"))


@bp.route("/notifications/<int:note_id>/read", methods=["POST"])
@login_required
def mark_read(note_id: int):
    # The user_id in the WHERE clause is what stops someone marking
    # another person's notification as read by guessing an id.
    execute(
        "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
        (note_id, g.user["id"]),
    )
    return redirect(url_for("main.notifications"))


# ── Profile ──────────────────────────────────────────────────────────
@bp.route("/profile")
@login_required
def profile():
    stats = gather_stats(g.user["id"])
    return render_template("profile.html", stats=stats)


# ── Analytics data for Chart.js ──────────────────────────────────────
@bp.route("/api/analytics")
@login_required
def analytics():
    """
    JSON consumed by static/js/charts.js.

    Returning data as JSON (rather than rendering numbers into the HTML)
    keeps the chart code on the client and the counting on the server.
    """
    user_id = g.user["id"]
    stats = gather_stats(user_id)

    by_category = {c: 0 for c in CATEGORIES}
    for item in stats["active"]:
        if item["category"] in by_category:
            by_category[item["category"]] += 1

    by_storage: dict[str, int] = {}
    for item in stats["active"]:
        by_storage[item["storage_location"]] = by_storage.get(item["storage_location"], 0) + 1

    return jsonify(
        {
            # Chart labels are translated server-side so charts.js stays
            # free of language logic.
            "status": {
                "labels": [
                    tr("status.fresh"), tr("status.expiring_soon"), tr("status.expired"),
                ],
                "data": [
                    len([i for i in stats["active"] if i["status"] == "fresh"]),
                    stats["expiring_count"],
                    stats["expired_count"],
                ],
            },
            "categories": {
                # Hide empty categories so the bar chart is not mostly gaps.
                "labels": [tr("cat." + k) for k, v in by_category.items() if v],
                "data": [v for v in by_category.values() if v],
            },
            "storage": {
                "labels": [tr("store." + k) for k in by_storage.keys()],
                "data": list(by_storage.values()),
            },
            "money": {
                "labels": [tr("chart.saved"), tr("chart.wasted")],
                "data": [stats["money_saved"], stats["money_wasted"]],
            },
        }
    )
