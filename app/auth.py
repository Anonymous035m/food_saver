"""
Sign up, log in, log out.

Passwords are never stored. Werkzeug's `generate_password_hash` produces
a salted hash (scrypt by default); `check_password_hash` compares a typed
password against it. Even with the database file in hand, an attacker
cannot read anyone's password.
"""

import re

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import execute, query_one

bp = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


def reset_session_keeping_language() -> None:
    """
    Clear the session on login/signup/logout, but carry the chosen
    language across.

    `session.clear()` on sign-in is deliberate — it stops an attacker
    fixing a session id before the victim logs in. But clearing it wholesale
    also throws away `session["lang"]`, so a visitor who picked Hindi on the
    landing page was dropped straight back into English the moment they
    logged in. Language is a display preference, not a credential, so it is
    safe and correct to preserve.
    """
    lang = session.get("lang")
    session.clear()
    if lang:
        session["lang"] = lang


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        # Validate everything first, then report all problems at once —
        # fixing one error at a time is a frustrating way to sign up.
        errors = []
        if len(name) < 2:
            errors.append("Please enter your name.")
        if not EMAIL_PATTERN.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters.")
        if password != confirm:
            errors.append("The two passwords do not match.")
        if query_one("SELECT id FROM users WHERE email = ?", (email,)):
            errors.append("An account with that email already exists.")

        if errors:
            for message in errors:
                flash(message, "error")
            # Hand the typed values back so the form is not wiped.
            return render_template("auth_signup.html", name=name, email=email)

        user_id = execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, generate_password_hash(password)),
        )
        reset_session_keeping_language()
        session["user_id"] = user_id
        flash(f"Welcome, {name}! Your account is ready.", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("auth_signup.html", name="", email="")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = query_one("SELECT * FROM users WHERE email = ?", (email,))

        # One message for both "no such email" and "wrong password".
        # Saying which was wrong would let someone discover whether an
        # email is registered.
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.", "error")
            return render_template("auth_login.html", email=email)

        reset_session_keeping_language()
        session["user_id"] = user["id"]
        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("auth_login.html", email="")


@bp.route("/logout")
def logout():
    reset_session_keeping_language()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.landing"))
