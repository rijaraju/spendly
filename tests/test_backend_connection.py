import pytest

import database.db as db


# ---------------------------------------------------------------------------
# get_user_by_id / get_recent_transactions
# ---------------------------------------------------------------------------

def _insert_expense(user_id, amount, category, expense_date, description):
    conn = db.get_db()
    conn.execute(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, amount, category, expense_date, description),
    )
    conn.commit()
    conn.close()


def test_get_user_by_id_returns_matching_user():
    user_id = db.create_user("Alice Example", "alice.parta@example.com", "hash123")

    user = db.get_user_by_id(user_id)

    assert user is not None
    assert user["name"] == "Alice Example"
    assert user["email"] == "alice.parta@example.com"


def test_get_user_by_id_nonexistent_returns_none():
    user = db.get_user_by_id(999999)

    assert user is None


def test_get_recent_transactions_empty_for_fresh_user():
    user_id = db.create_user("Bob NoExpenses", "bob.parta@example.com", "hash123")

    transactions = db.get_recent_transactions(user_id)

    assert transactions == []


def test_get_recent_transactions_ordered_newest_first():
    user_id = db.create_user("Carol Ordered", "carol.parta@example.com", "hash123")

    _insert_expense(user_id, 10.00, "Food", "2026-01-01", "Oldest")
    _insert_expense(user_id, 20.00, "Transport", "2026-03-15", "Newest")
    _insert_expense(user_id, 15.00, "Bills", "2026-02-10", "Middle")

    transactions = db.get_recent_transactions(user_id)

    assert len(transactions) == 3
    assert [t["date"] for t in transactions] == ["2026-03-15", "2026-02-10", "2026-01-01"]

    newest = transactions[0]
    assert set(newest.keys()) == {"date", "description", "category", "amount"}
    assert newest["description"] == "Newest"
    assert newest["category"] == "Transport"
    assert newest["amount"] == 20.00


def test_get_recent_transactions_respects_limit():
    user_id = db.create_user("Dave Limited", "dave.parta@example.com", "hash123")

    for day in range(1, 8):
        _insert_expense(
            user_id, 5.00, "Other", f"2026-04-{day:02d}", f"Expense {day}"
        )

    transactions = db.get_recent_transactions(user_id, limit=3)

    assert len(transactions) == 3
    assert [t["date"] for t in transactions] == ["2026-04-07", "2026-04-06", "2026-04-05"]


# ---------------------------------------------------------------------------
# get_summary_stats
# ---------------------------------------------------------------------------

@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Point database.db.DB_PATH at a fresh temp SQLite file for this test."""
    db_path = tmp_path / "test_expense_tracker.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    return db


def test_get_summary_stats_no_expenses(isolated_db):
    user_id = isolated_db.create_user(
        "No Expenses User", "no-expenses@example.com", "fake-hash"
    )

    stats = isolated_db.get_summary_stats(user_id)

    assert stats == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }


def test_get_summary_stats_multiple_categories(isolated_db):
    user_id = isolated_db.create_user(
        "Multi Category User", "multi-category@example.com", "fake-hash"
    )

    expenses = [
        (user_id, 10.00, "Food", "2026-07-01", "Snack"),
        (user_id, 15.00, "Food", "2026-07-02", "Lunch"),
        (user_id, 5.00, "Transport", "2026-07-03", "Bus"),
    ]

    conn = isolated_db.get_db()
    conn.executemany(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        expenses,
    )
    conn.commit()
    conn.close()

    stats = isolated_db.get_summary_stats(user_id)

    assert stats["total_spent"] == 30.00
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Food"


def test_get_summary_stats_rounds_floating_point_correctly(isolated_db):
    user_id = isolated_db.create_user(
        "Rounding User", "rounding@example.com", "fake-hash"
    )

    expenses = [
        (user_id, 19.99, "Shopping", "2026-07-01", "Item A"),
        (user_id, 19.99, "Shopping", "2026-07-02", "Item B"),
        (user_id, 19.99, "Shopping", "2026-07-03", "Item C"),
    ]

    conn = isolated_db.get_db()
    conn.executemany(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        expenses,
    )
    conn.commit()
    conn.close()

    stats = isolated_db.get_summary_stats(user_id)

    assert stats["total_spent"] == 59.97
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Shopping"


# ---------------------------------------------------------------------------
# get_category_breakdown
# ---------------------------------------------------------------------------

def _make_user(email):
    return db.create_user("Test User", email, "fake-hash")


def _add_expense(user_id, amount, category):
    conn = db.get_db()
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, "2026-01-01", "test expense"),
    )
    conn.commit()
    conn.close()


def test_no_expenses_returns_empty_list():
    user_id = _make_user("no-expenses-catbreak@example.com")

    result = db.get_category_breakdown(user_id)

    assert result == []


def test_three_way_split_percentages_sum_to_100():
    # 10.00 / 10.00 / 10.00 -> raw pct 33.33/33.33/33.33, naive rounding
    # would sum to 99, largest-remainder must bump one entry to 34.
    user_id = _make_user("three-way@example.com")
    _add_expense(user_id, 10.00, "Food")
    _add_expense(user_id, 10.00, "Transport")
    _add_expense(user_id, 10.00, "Bills")

    result = db.get_category_breakdown(user_id)

    assert len(result) == 3
    amounts = [item["amount"] for item in result]
    assert amounts == sorted(amounts, reverse=True)
    assert sum(item["pct"] for item in result) == 100


def test_two_way_unequal_split_ordered_and_close_to_true_pct():
    # 80.00 / 20.00 -> exactly 80% / 20%, no rounding ambiguity here,
    # but exercises ordering and correctness for a clean unequal split.
    user_id = _make_user("two-way@example.com")
    _add_expense(user_id, 80.00, "Shopping")
    _add_expense(user_id, 20.00, "Health")

    result = db.get_category_breakdown(user_id)

    assert len(result) == 2
    assert result[0]["name"] == "Shopping"
    assert result[1]["name"] == "Health"
    assert result[0]["amount"] > result[1]["amount"]

    assert abs(result[0]["pct"] - 80) <= 1
    assert abs(result[1]["pct"] - 20) <= 1
    assert result[0]["pct"] + result[1]["pct"] == 100


def test_amount_values_match_category_sums():
    user_id = _make_user("amount-check@example.com")
    _add_expense(user_id, 15.005, "Food")
    _add_expense(user_id, 10.995, "Food")
    _add_expense(user_id, 24.00, "Transport")

    result = db.get_category_breakdown(user_id)
    by_name = {item["name"]: item for item in result}

    assert by_name["Food"]["amount"] == round(15.005 + 10.995, 2)
    assert by_name["Transport"]["amount"] == round(24.00, 2)
    assert sum(item["pct"] for item in result) == 100


# ---------------------------------------------------------------------------
# GET /profile route
# ---------------------------------------------------------------------------

def test_profile_redirects_when_not_logged_in(client):
    response = client.get("/profile")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_profile_returns_200_with_seeded_demo_data(client):
    login_response = client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
    )
    assert login_response.status_code == 302

    response = client.get("/profile")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Demo User" in body
    assert "demo@spendly.com" in body
    assert "₹" in body
    assert "433.64" in body
    assert "Shopping" in body

    # 8 seeded transactions, newest-first: the last-dated expense
    # ("Restaurant dinner", day 22) must appear before the earliest
    # ("Groceries", day 02) in the rendered HTML.
    assert body.index("Restaurant dinner") < body.index("Groceries")


def test_profile_category_breakdown_sums_to_100_percent(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})

    response = client.get("/profile")
    body = response.get_data(as_text=True)

    import re as _re

    percents = [int(match) for match in _re.findall(r"category-bar--w(\d+)", body)]
    assert len(percents) == 7
    assert sum(percents) == 100


def test_profile_new_user_shows_zero_state(client):
    client.post(
        "/register",
        data={
            "name": "Fresh User",
            "email": "fresh.user@example.com",
            "password": "password123",
        },
    )
    client.post(
        "/login",
        data={"email": "fresh.user@example.com", "password": "password123"},
    )

    response = client.get("/profile")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "₹0.00" in body
    assert "Fresh User" in body
