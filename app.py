import math
import re
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

from database.db import (
    get_db,
    init_db,
    seed_db,
    get_user_by_email,
    create_user,
    get_user_by_id,
    get_summary_stats,
    get_recent_transactions,
    get_category_breakdown,
    create_expense,
    get_expense_by_id,
    update_expense,
    delete_expense as delete_expense_row,
)

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-in-production"

EXPENSE_CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]
MAX_EXPENSE_AMOUNT = 1_000_000
MAX_DESCRIPTION_LENGTH = 500

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Profile display-formatting helpers                                  #
# ------------------------------------------------------------------ #


def _format_currency(amount):
    return f"{amount:,.2f}"


def _format_member_since(created_at):
    parsed = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    return parsed.strftime("%B %Y")


def _get_initials(name):
    words = name.split()
    return "".join(word[0] for word in words[:2]).upper()


def _bar_class_for_index(index):
    return f"category-bar--{(index % 3) + 1}"


# ------------------------------------------------------------------ #
# Profile date-filter helpers                                         #
# ------------------------------------------------------------------ #


def _parse_filter_date(value):
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def _resolve_date_filter(args):
    raw_start = args.get("start_date", "").strip()
    raw_end = args.get("end_date", "").strip()

    start_date = _parse_filter_date(raw_start)
    end_date = _parse_filter_date(raw_end)

    filter_error = None
    if start_date and end_date and start_date > end_date:
        filter_error = (
            "Start date must be before end date. Showing all transactions instead."
        )
        display_start, display_end = raw_start, raw_end
        start_date, end_date = None, None
    else:
        display_start, display_end = start_date or "", end_date or ""

    return start_date, end_date, display_start, display_end, filter_error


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
        return render_template(
            "register.html", error="Please enter a valid email address."
        )

    if len(password) < 8:
        return render_template(
            "register.html", error="Password must be at least 8 characters."
        )

    if get_user_by_email(email):
        return render_template(
            "register.html", error="An account with that email already exists."
        )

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

    user_id = session["user_id"]

    start_date, end_date, display_start, display_end, filter_error = (
        _resolve_date_filter(request.args)
    )

    user_row = get_user_by_id(user_id)
    stats_raw = get_summary_stats(user_id, start_date=start_date, end_date=end_date)
    transactions_raw = get_recent_transactions(
        user_id, start_date=start_date, end_date=end_date
    )
    categories_raw = get_category_breakdown(
        user_id, start_date=start_date, end_date=end_date
    )

    user = {
        "name": user_row["name"],
        "email": user_row["email"],
        "initials": _get_initials(user_row["name"]),
        "member_since": _format_member_since(user_row["created_at"]),
    }

    stats = {
        "total_spent": _format_currency(stats_raw["total_spent"]),
        "transaction_count": stats_raw["transaction_count"],
        "top_category": stats_raw["top_category"],
    }

    transactions = [
        {
            "id": tx["id"],
            "date": tx["date"],
            "description": tx["description"],
            "category": tx["category"],
            "amount": _format_currency(tx["amount"]),
        }
        for tx in transactions_raw
    ]

    categories = [
        {
            "name": cat["name"],
            "amount": _format_currency(cat["amount"]),
            "percent": max(0, min(100, int(cat["pct"]))),
            "bar_class": _bar_class_for_index(i),
        }
        for i, cat in enumerate(categories_raw)
    ]

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
        start_date=display_start,
        end_date=display_end,
        filter_active=bool(start_date or end_date),
        filter_error=filter_error,
    )


@app.route("/analytics")
def analytics():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    return render_template("analytics.html")


def _render_add_expense_form(error, form_values):
    return render_template(
        "add_expense.html",
        categories=EXPENSE_CATEGORIES,
        error=error,
        **form_values,
    )


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    if request.method == "GET":
        return render_template(
            "add_expense.html",
            categories=EXPENSE_CATEGORIES,
            today=datetime.today().strftime("%Y-%m-%d"),
        )

    user_id = session["user_id"]
    amount_raw = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    form_values = {
        "amount": amount_raw,
        "category": category,
        "date": expense_date,
        "description": description,
    }

    try:
        amount = float(amount_raw)
    except ValueError:
        amount = None

    if (
        amount is None
        or not math.isfinite(amount)
        or amount <= 0
        or amount > MAX_EXPENSE_AMOUNT
    ):
        return _render_add_expense_form(
            "Amount must be a positive number.", form_values
        )

    if category not in EXPENSE_CATEGORIES:
        return _render_add_expense_form("Please select a valid category.", form_values)

    try:
        datetime.strptime(expense_date, "%Y-%m-%d")
    except ValueError:
        return _render_add_expense_form("Please enter a valid date.", form_values)

    if len(description) > MAX_DESCRIPTION_LENGTH:
        return _render_add_expense_form("Description is too long.", form_values)

    create_expense(user_id, amount, category, expense_date, description or None)
    return redirect(url_for("profile"))


def _render_edit_expense_form(expense_id, error, form_values):
    return render_template(
        "edit_expense.html",
        expense_id=expense_id,
        categories=EXPENSE_CATEGORIES,
        error=error,
        **form_values,
    )


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    expense = get_expense_by_id(id, user_id)
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            expense_id=id,
            categories=EXPENSE_CATEGORIES,
            amount=expense["amount"],
            category=expense["category"],
            date=expense["date"],
            description=expense["description"],
        )

    amount_raw = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    form_values = {
        "amount": amount_raw,
        "category": category,
        "date": expense_date,
        "description": description,
    }

    try:
        amount = float(amount_raw)
    except ValueError:
        amount = None

    if (
        amount is None
        or not math.isfinite(amount)
        or amount <= 0
        or amount > MAX_EXPENSE_AMOUNT
    ):
        return _render_edit_expense_form(
            id, "Amount must be a positive number.", form_values
        )

    if category not in EXPENSE_CATEGORIES:
        return _render_edit_expense_form(
            id, "Please select a valid category.", form_values
        )

    try:
        datetime.strptime(expense_date, "%Y-%m-%d")
    except ValueError:
        return _render_edit_expense_form(id, "Please enter a valid date.", form_values)

    if len(description) > MAX_DESCRIPTION_LENGTH:
        return _render_edit_expense_form(id, "Description is too long.", form_values)

    update_expense(id, user_id, amount, category, expense_date, description or None)
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
def delete_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    expense = get_expense_by_id(id, user_id)
    if expense is None:
        abort(404)

    delete_expense_row(id, user_id)
    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
