import sqlite3
import os
from datetime import date
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "expense_tracker.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            description TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """
    )
    conn.commit()
    conn.close()


def seed_db():
    conn = get_db()
    existing = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()
    if existing["count"] > 0:
        conn.close()
        return

    password_hash = generate_password_hash("demo123")
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo@spendly.com", password_hash),
    )
    user_id = cursor.lastrowid

    today = date.today()
    year, month = today.year, today.month

    sample_expenses = [
        (45.50, "Food", f"{year:04d}-{month:02d}-02", "Groceries"),
        (12.00, "Transport", f"{year:04d}-{month:02d}-03", "Bus fare"),
        (89.99, "Bills", f"{year:04d}-{month:02d}-05", "Electricity bill"),
        (60.00, "Health", f"{year:04d}-{month:02d}-08", "Pharmacy"),
        (25.00, "Entertainment", f"{year:04d}-{month:02d}-11", "Movie tickets"),
        (150.00, "Shopping", f"{year:04d}-{month:02d}-15", "New shoes"),
        (18.75, "Other", f"{year:04d}-{month:02d}-19", "Miscellaneous"),
        (32.40, "Food", f"{year:04d}-{month:02d}-22", "Restaurant dinner"),
    ]

    conn.executemany(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (user_id, amount, category, expense_date, description)
            for amount, category, expense_date, description in sample_expenses
        ],
    )
    conn.commit()
    conn.close()


def get_user_by_email(email):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return user


def create_user(name, email, password_hash):
    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, password_hash),
    )
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def create_expense(user_id, amount, category, expense_date, description):
    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, expense_date, description),
    )
    conn.commit()
    expense_id = cursor.lastrowid
    conn.close()
    return expense_id


def get_expense_by_id(expense_id, user_id):
    conn = get_db()
    expense = conn.execute(
        "SELECT * FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    ).fetchone()
    conn.close()
    return expense


def update_expense(expense_id, user_id, amount, category, expense_date, description):
    conn = get_db()
    conn.execute(
        "UPDATE expenses SET amount = ?, category = ?, date = ?, description = ? "
        "WHERE id = ? AND user_id = ?",
        (amount, category, expense_date, description, expense_id, user_id),
    )
    conn.commit()
    conn.close()


def delete_expense(expense_id, user_id):
    conn = get_db()
    conn.execute(
        "DELETE FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    )
    conn.commit()
    conn.close()


def get_user_by_id(user_id):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return user


def _date_range_clause(start_date, end_date):
    clauses = []
    params = []
    if start_date:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("date <= ?")
        params.append(end_date)
    if not clauses:
        return "", ()
    return " AND " + " AND ".join(clauses), tuple(params)


def get_recent_transactions(user_id, start_date=None, end_date=None, limit=10):
    conn = get_db()
    date_clause, date_params = _date_range_clause(start_date, end_date)
    rows = conn.execute(
        "SELECT id, date, description, category, amount "
        "FROM expenses "
        "WHERE user_id = ?" + date_clause + " "
        "ORDER BY date DESC, id DESC "
        "LIMIT ?",
        (user_id, *date_params, limit),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_summary_stats(user_id, start_date=None, end_date=None):
    conn = get_db()
    date_clause, date_params = _date_range_clause(start_date, end_date)

    total_spent = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ?"
        + date_clause,
        (user_id, *date_params),
    ).fetchone()["total"]

    transaction_count = conn.execute(
        "SELECT COUNT(*) AS count FROM expenses WHERE user_id = ?" + date_clause,
        (user_id, *date_params),
    ).fetchone()["count"]

    top_category_row = conn.execute(
        "SELECT category FROM expenses "
        "WHERE user_id = ?" + date_clause + " "
        "GROUP BY category "
        "ORDER BY SUM(amount) DESC "
        "LIMIT 1",
        (user_id, *date_params),
    ).fetchone()

    conn.close()

    top_category = top_category_row["category"] if top_category_row else "—"

    return {
        "total_spent": round(total_spent, 2),
        "transaction_count": transaction_count,
        "top_category": top_category,
    }


def get_category_breakdown(user_id, start_date=None, end_date=None):
    conn = get_db()
    date_clause, date_params = _date_range_clause(start_date, end_date)
    rows = conn.execute(
        "SELECT category, SUM(amount) AS total "
        "FROM expenses "
        "WHERE user_id = ?" + date_clause + " "
        "GROUP BY category "
        "ORDER BY total DESC",
        (user_id, *date_params),
    ).fetchall()
    conn.close()

    if not rows:
        return []

    grand_total = sum(row["total"] for row in rows)
    floor_pcts = [int(row["total"] / grand_total * 100) for row in rows]
    remainder = 100 - sum(floor_pcts)
    floor_pcts[0] += remainder

    return [
        {
            "name": row["category"],
            "amount": round(row["total"], 2),
            "pct": floor_pcts[i],
        }
        for i, row in enumerate(rows)
    ]
