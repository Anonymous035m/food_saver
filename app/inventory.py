"""
Food inventory: add, edit, delete, mark used, search and filter.

Every query here filters on `user_id`. That single condition is what
makes an inventory private — without it, changing the id in the URL
would show somebody else's fridge.
"""

from datetime import date

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for,
)

from .db import execute, query_all, query_one
from .utils import (
    CATEGORIES, STORAGE_LOCATIONS, UNITS,
    compute_status, decorate_item, login_required,
)

bp = Blueprint("inventory", __name__, url_prefix="/inventory")


def _get_owned_item(item_id: int):
    """
    Fetch one item, but only if it belongs to the logged-in user.
    Returns 404 otherwise — which also avoids revealing that an id exists.
    """
    row = query_one(
        "SELECT * FROM food_items WHERE id = ? AND user_id = ?",
        (item_id, g.user["id"]),
    )
    if row is None:
        abort(404)
    return row


def _read_form() -> tuple[dict, list[str]]:
    """Pull the food form out of the request and validate it."""
    data = {
        # The HTML fields are food_name / food_quantity, not name / quantity.
        # Generic names let the browser offer values typed on other sites and
        # let Chrome mistake the form for contact details — see the comment in
        # templates/inventory_form.html.
        "name": request.form.get("food_name", "").strip(),
        "category": request.form.get("category", "Other"),
        "quantity": request.form.get("food_quantity", "1"),
        "unit": request.form.get("unit", "pcs"),
        "purchase_date": request.form.get("purchase_date", "") or None,
        "expiry_date": request.form.get("expiry_date", ""),
        "storage_location": request.form.get("storage_location", "Refrigerator"),
        "estimated_cost": request.form.get("estimated_cost", "0"),
        "notes": request.form.get("notes", "").strip(),
    }

    errors = []
    if not data["name"]:
        errors.append("Food name is required.")
    if not data["expiry_date"]:
        errors.append("Expiry date is required.")

    # Numeric fields arrive as strings from the form; convert carefully so
    # a stray letter produces a clear message instead of a 500 page.
    try:
        data["quantity"] = float(data["quantity"] or 1)
        if data["quantity"] <= 0:
            errors.append("Quantity must be greater than zero.")
    except ValueError:
        errors.append("Quantity must be a number.")
        data["quantity"] = 1

    try:
        data["estimated_cost"] = float(data["estimated_cost"] or 0)
        if data["estimated_cost"] < 0:
            errors.append("Cost cannot be negative.")
    except ValueError:
        errors.append("Estimated cost must be a number.")
        data["estimated_cost"] = 0

    if (
        data["purchase_date"]
        and data["expiry_date"]
        and data["purchase_date"] > data["expiry_date"]
    ):
        errors.append("Expiry date cannot be before the purchase date.")

    if data["category"] not in CATEGORIES:
        data["category"] = "Other"
    if data["storage_location"] not in STORAGE_LOCATIONS:
        data["storage_location"] = "Other"

    return data, errors


# ── List with search + filter ────────────────────────────────────────
@bp.route("/")
@login_required
def index():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    status_filter = request.args.get("status", "")
    storage = request.args.get("storage", "")
    show = request.args.get("show", "active")  # active | consumed | all

    # Build the SQL conditionally so each filter is optional. Values go in
    # as parameters, never string-formatted — that is what prevents SQL
    # injection from the search box.
    sql = "SELECT * FROM food_items WHERE user_id = ?"
    params: list = [g.user["id"]]

    if show == "active":
        sql += " AND is_consumed = 0"
    elif show == "consumed":
        sql += " AND is_consumed = 1"

    if search:
        sql += " AND (LOWER(name) LIKE ? OR LOWER(notes) LIKE ?)"
        like = f"%{search.lower()}%"
        params += [like, like]

    if category:
        sql += " AND category = ?"
        params.append(category)

    if storage:
        sql += " AND storage_location = ?"
        params.append(storage)

    sql += " ORDER BY expiry_date ASC"

    items = [decorate_item(r) for r in query_all(sql, tuple(params))]

    # Status is derived in Python, not stored, so it cannot be filtered
    # in SQL — this last step happens after the query.
    if status_filter:
        items = [i for i in items if i["status"] == status_filter]

    return render_template(
        "inventory.html",
        items=items,
        categories=CATEGORIES,
        storage_locations=STORAGE_LOCATIONS,
        filters={
            "q": search,
            "category": category,
            "status": status_filter,
            "storage": storage,
            "show": show,
        },
    )


# ── Create ───────────────────────────────────────────────────────────
@bp.route("/add", methods=["GET", "POST"])
@login_required
def add():
    if request.method == "POST":
        data, errors = _read_form()
        if errors:
            for message in errors:
                flash(message, "error")
            return render_template(
                "inventory_form.html", item=data, mode="add",
                categories=CATEGORIES, storage_locations=STORAGE_LOCATIONS, units=UNITS,
            )

        execute(
            "INSERT INTO food_items (user_id, name, category, quantity, unit, "
            "purchase_date, expiry_date, storage_location, estimated_cost, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                g.user["id"], data["name"], data["category"], data["quantity"],
                data["unit"], data["purchase_date"], data["expiry_date"],
                data["storage_location"], data["estimated_cost"], data["notes"],
            ),
        )
        flash(f"{data['name']} added to your inventory.", "success")
        return redirect(url_for("inventory.index"))

    blank = {
        "name": "", "category": "Fruits", "quantity": 1, "unit": "pcs",
        "purchase_date": date.today().isoformat(), "expiry_date": "",
        "storage_location": "Refrigerator", "estimated_cost": "", "notes": "",
    }
    return render_template(
        "inventory_form.html", item=blank, mode="add",
        categories=CATEGORIES, storage_locations=STORAGE_LOCATIONS, units=UNITS,
    )


# ── Update ───────────────────────────────────────────────────────────
@bp.route("/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit(item_id: int):
    existing = _get_owned_item(item_id)

    if request.method == "POST":
        data, errors = _read_form()
        if errors:
            for message in errors:
                flash(message, "error")
            return render_template(
                "inventory_form.html", item={**data, "id": item_id}, mode="edit",
                categories=CATEGORIES, storage_locations=STORAGE_LOCATIONS, units=UNITS,
            )

        execute(
            "UPDATE food_items SET name = ?, category = ?, quantity = ?, unit = ?, "
            "purchase_date = ?, expiry_date = ?, storage_location = ?, "
            "estimated_cost = ?, notes = ? WHERE id = ? AND user_id = ?",
            (
                data["name"], data["category"], data["quantity"], data["unit"],
                data["purchase_date"], data["expiry_date"], data["storage_location"],
                data["estimated_cost"], data["notes"], item_id, g.user["id"],
            ),
        )

        # The expiry date may have moved, which can change the item's
        # status. Clear its old alerts so stale warnings disappear.
        execute("DELETE FROM notifications WHERE food_item_id = ?", (item_id,))

        flash(f"{data['name']} updated.", "success")
        return redirect(url_for("inventory.index"))

    return render_template(
        "inventory_form.html", item=dict(existing), mode="edit",
        categories=CATEGORIES, storage_locations=STORAGE_LOCATIONS, units=UNITS,
    )


# ── Delete ───────────────────────────────────────────────────────────
@bp.route("/<int:item_id>/delete", methods=["POST"])
@login_required
def delete(item_id: int):
    item = _get_owned_item(item_id)
    execute(
        "DELETE FROM food_items WHERE id = ? AND user_id = ?", (item_id, g.user["id"])
    )
    execute("DELETE FROM notifications WHERE food_item_id = ?", (item_id,))
    flash(f"{item['name']} removed.", "success")
    return redirect(url_for("inventory.index"))


# ── Mark as used ─────────────────────────────────────────────────────
@bp.route("/<int:item_id>/use", methods=["POST"])
@login_required
def mark_used(item_id: int):
    """
    The action that makes the analytics mean something: an item marked
    used counts towards money saved and the waste-reduction percentage.
    """
    item = _get_owned_item(item_id)
    execute(
        "UPDATE food_items SET is_consumed = 1, consumed_at = ? "
        "WHERE id = ? AND user_id = ?",
        (date.today().isoformat(), item_id, g.user["id"]),
    )
    execute("DELETE FROM notifications WHERE food_item_id = ?", (item_id,))

    status = compute_status(item["expiry_date"])
    if status == "expired":
        flash(f"{item['name']} marked as used.", "success")
    else:
        flash(
            f"Nice one — {item['name']} used before it expired. "
            f"₹{item['estimated_cost']:.0f} saved.",
            "success",
        )
    return redirect(request.referrer or url_for("inventory.index"))
