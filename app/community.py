"""
Food Rescue: sharing surplus food and requesting it.

Lifecycle of a listing, as per the specification:

    available → requested → accepted → collected → rescued

The donor controls the transitions after a request arrives, because only
they know whether the food was actually handed over.
"""

import os
import uuid
from datetime import date

from flask import (
    Blueprint, abort, current_app, flash, g, redirect,
    render_template, request, url_for,
)
from werkzeug.utils import secure_filename

from .db import execute, query_all, query_one
from .utils import CATEGORIES, describe_days, expire_old_shares, login_required

bp = Blueprint("community", __name__, url_prefix="/community")

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def _save_image(file_storage) -> str | None:
    """
    Store an uploaded photo and return its filename.

    Two precautions: `secure_filename` strips path characters so a crafted
    name cannot escape the uploads folder, and the name is replaced with a
    random one so two users uploading 'photo.jpg' do not overwrite each
    other.
    """
    if not file_storage or not file_storage.filename:
        return None

    original = secure_filename(file_storage.filename)
    extension = os.path.splitext(original)[1].lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        return None

    unique_name = f"{uuid.uuid4().hex}{extension}"
    file_storage.save(os.path.join(current_app.config["UPLOAD_FOLDER"], unique_name))
    return unique_name


def _decorate_share(row) -> dict:
    share = dict(row)
    share["days_text"] = describe_days(share["expiry_date"])
    return share


# ── Browse what the community is offering ────────────────────────────
@bp.route("/")
@login_required
def index():
    expire_old_shares()

    search = request.args.get("q", "").strip().lower()
    category = request.args.get("category", "")

    sql = (
        "SELECT s.*, u.name AS donor_name "
        "FROM food_shares s JOIN users u ON u.id = s.user_id "
        "WHERE s.status IN ('available', 'requested')"
    )
    params: list = []

    if search:
        sql += " AND LOWER(s.food_name) LIKE ?"
        params.append(f"%{search}%")
    if category:
        sql += " AND s.category = ?"
        params.append(category)

    sql += " ORDER BY s.expiry_date ASC"

    shares = [_decorate_share(r) for r in query_all(sql, tuple(params))]

    # Which of these has the current user already asked for? Used to show
    # "Requested" instead of a second Request button.
    my_requests = {
        r["share_id"]
        for r in query_all(
            "SELECT share_id FROM rescue_requests WHERE requester_id = ?",
            (g.user["id"],),
        )
    }

    return render_template(
        "community.html",
        shares=shares,
        my_requests=my_requests,
        categories=CATEGORIES,
        filters={"q": request.args.get("q", ""), "category": category},
    )


# ── Offer food ───────────────────────────────────────────────────────
@bp.route("/share", methods=["GET", "POST"])
@login_required
def share():
    if request.method == "POST":
        food_name = request.form.get("food_name", "").strip()
        # Field is food_quantity, not quantity — a generic name lets the
        # browser offer values typed on other sites.
        quantity = request.form.get("food_quantity", "").strip()
        category = request.form.get("category", "Other")
        expiry_date = request.form.get("expiry_date", "")
        pickup_location = request.form.get("pickup_location", "").strip()
        description = request.form.get("description", "").strip()

        errors = []
        if not food_name:
            errors.append("Food name is required.")
        if not quantity:
            errors.append("Please say how much you are sharing.")
        if not expiry_date:
            errors.append("Expiry date is required.")
        elif expiry_date < date.today().isoformat():
            errors.append("That date has already passed — expired food cannot be shared.")
        if not pickup_location:
            errors.append("Pickup location is required.")

        if errors:
            for message in errors:
                flash(message, "error")
            return render_template(
                "share_form.html", categories=CATEGORIES,
                form={
                    "food_name": food_name, "quantity": quantity,
                    "category": category, "expiry_date": expiry_date,
                    "pickup_location": pickup_location, "description": description,
                },
            )

        image_filename = _save_image(request.files.get("image"))

        execute(
            "INSERT INTO food_shares (user_id, food_name, quantity, category, "
            "expiry_date, pickup_location, description, image_filename) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                g.user["id"], food_name, quantity, category, expiry_date,
                pickup_location, description, image_filename,
            ),
        )
        flash(f"{food_name} is now listed for the community.", "success")
        return redirect(url_for("community.index"))

    blank = {
        "food_name": "", "quantity": "", "category": "Vegetables",
        "expiry_date": "", "pickup_location": "", "description": "",
    }
    return render_template("share_form.html", categories=CATEGORIES, form=blank)


# ── Request someone else's food ──────────────────────────────────────
@bp.route("/<int:share_id>/request", methods=["POST"])
@login_required
def request_food(share_id: int):
    share_row = query_one("SELECT * FROM food_shares WHERE id = ?", (share_id,))
    if share_row is None:
        abort(404)

    if share_row["user_id"] == g.user["id"]:
        flash("That is your own listing.", "error")
        return redirect(url_for("community.index"))

    if share_row["status"] not in ("available", "requested"):
        flash("That listing is no longer available.", "error")
        return redirect(url_for("community.index"))

    already = query_one(
        "SELECT id FROM rescue_requests WHERE share_id = ? AND requester_id = ?",
        (share_id, g.user["id"]),
    )
    if already:
        flash("You have already requested this item.", "error")
        return redirect(url_for("community.index"))

    execute(
        "INSERT INTO rescue_requests (share_id, requester_id, message) VALUES (?, ?, ?)",
        (share_id, g.user["id"], request.form.get("message", "").strip()),
    )
    execute("UPDATE food_shares SET status = 'requested' WHERE id = ?", (share_id,))

    # Tell the donor somebody wants it.
    execute(
        "INSERT INTO notifications (user_id, message, type) VALUES (?, ?, ?)",
        (
            share_row["user_id"],
            f"{g.user['name']} requested your {share_row['food_name']}.",
            "rescue",
        ),
    )

    flash("Request sent. The donor will be in touch.", "success")
    return redirect(url_for("community.my_requests"))


# ── Requests I have made, and requests for my listings ───────────────
@bp.route("/requests")
@login_required
def my_requests():
    expire_old_shares()
    user_id = g.user["id"]

    outgoing = query_all(
        "SELECT r.*, s.food_name, s.pickup_location, s.status AS share_status, "
        "u.name AS donor_name "
        "FROM rescue_requests r "
        "JOIN food_shares s ON s.id = r.share_id "
        "JOIN users u ON u.id = s.user_id "
        "WHERE r.requester_id = ? ORDER BY r.created_at DESC",
        (user_id,),
    )

    incoming = query_all(
        "SELECT r.*, s.food_name, s.status AS share_status, u.name AS requester_name "
        "FROM rescue_requests r "
        "JOIN food_shares s ON s.id = r.share_id "
        "JOIN users u ON u.id = r.requester_id "
        "WHERE s.user_id = ? ORDER BY r.created_at DESC",
        (user_id,),
    )

    my_listings = [
        _decorate_share(r)
        for r in query_all(
            "SELECT * FROM food_shares WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        )
    ]

    return render_template(
        "requests.html", outgoing=outgoing, incoming=incoming, my_listings=my_listings
    )


# ── Donor moves a request along the lifecycle ────────────────────────
@bp.route("/requests/<int:request_id>/<string:action>", methods=["POST"])
@login_required
def update_request(request_id: int, action: str):
    row = query_one(
        "SELECT r.*, s.user_id AS donor_id, s.food_name "
        "FROM rescue_requests r JOIN food_shares s ON s.id = r.share_id "
        "WHERE r.id = ?",
        (request_id,),
    )
    if row is None:
        abort(404)

    # Only the donor may accept, reject or confirm collection.
    if row["donor_id"] != g.user["id"]:
        abort(403)

    if action == "accept":
        execute("UPDATE rescue_requests SET status = 'accepted' WHERE id = ?", (request_id,))
        execute("UPDATE food_shares SET status = 'accepted' WHERE id = ?", (row["share_id"],))
        note = f"Your request for {row['food_name']} was accepted."

    elif action == "reject":
        execute("UPDATE rescue_requests SET status = 'rejected' WHERE id = ?", (request_id,))
        # Put the listing back up unless someone else is already in line.
        others = query_one(
            "SELECT COUNT(*) AS n FROM rescue_requests "
            "WHERE share_id = ? AND status = 'pending' AND id != ?",
            (row["share_id"], request_id),
        )["n"]
        execute(
            "UPDATE food_shares SET status = ? WHERE id = ?",
            ("requested" if others else "available", row["share_id"]),
        )
        note = f"Your request for {row['food_name']} was declined."

    elif action == "collected":
        execute("UPDATE rescue_requests SET status = 'collected' WHERE id = ?", (request_id,))
        # 'rescued' is the terminal state — the food was saved.
        execute("UPDATE food_shares SET status = 'rescued' WHERE id = ?", (row["share_id"],))
        note = f"Thanks for collecting {row['food_name']} — that food was rescued."

    else:
        abort(400)

    execute(
        "INSERT INTO notifications (user_id, message, type) VALUES (?, ?, ?)",
        (row["requester_id"], note, "rescue"),
    )
    flash("Request updated.", "success")
    return redirect(url_for("community.my_requests"))


# ── Withdraw a listing ───────────────────────────────────────────────
@bp.route("/<int:share_id>/delete", methods=["POST"])
@login_required
def delete_share(share_id: int):
    row = query_one(
        "SELECT * FROM food_shares WHERE id = ? AND user_id = ?",
        (share_id, g.user["id"]),
    )
    if row is None:
        abort(404)
    execute("DELETE FROM food_shares WHERE id = ? AND user_id = ?", (share_id, g.user["id"]))
    flash("Listing removed.", "success")
    return redirect(url_for("community.my_requests"))
