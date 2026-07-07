import re

from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash

from database.db import get_db, init_db, seed_db, get_user_by_email, create_user

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-in-production"

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Hardcoded profile data — replaced with real DB queries in a later   #
# step                                                                 #
# ------------------------------------------------------------------ #

PROFILE_USER = {
    "name": "Nitish Kumar",
    "email": "nitish@example.com",
    "initials": "NK",
    "member_since": "March 2025",
}

PROFILE_STATS = {
    "total_spent": "8,742.50",
    "transaction_count": 24,
    "top_category": "Food",
}

PROFILE_TRANSACTIONS = [
    {"date": "2026-07-05", "description": "Grocery run", "category": "Food", "amount": "1,240.00"},
    {"date": "2026-07-04", "description": "Electricity bill", "category": "Bills", "amount": "2,150.00"},
    {"date": "2026-07-02", "description": "Cab to airport", "category": "Transport", "amount": "560.00"},
    {"date": "2026-06-29", "description": "Movie night", "category": "Entertainment", "amount": "480.00"},
    {"date": "2026-06-27", "description": "Pharmacy", "category": "Health", "amount": "320.50"},
]

PROFILE_CATEGORIES = [
    {"name": "Food", "amount": "3,120.00", "percent": 40, "bar_class": "category-bar--1"},
    {"name": "Bills", "amount": "2,150.00", "percent": 25, "bar_class": "category-bar--2"},
    {"name": "Transport", "amount": "1,680.00", "percent": 20, "bar_class": "category-bar--3"},
    {"name": "Entertainment", "amount": "1,180.00", "percent": 15, "bar_class": "category-bar--1"},
]


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    if not name:
        return render_template("register.html", error="Full name is required.")

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return render_template("register.html", error="Please enter a valid email address.")

    if len(password) < 8:
        return render_template("register.html", error="Password must be at least 8 characters.")

    if get_user_by_email(email):
        return render_template("register.html", error="An account with that email already exists.")

    password_hash = generate_password_hash(password)
    create_user(name, email, password_hash)
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error="Invalid email or password.")

    session["user_id"] = user["id"]
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect(url_for("login"))


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    return render_template(
        "profile.html",
        user=PROFILE_USER,
        stats=PROFILE_STATS,
        transactions=PROFILE_TRANSACTIONS,
        categories=PROFILE_CATEGORIES,
    )


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
