"""
Tests for the Add Expense feature (Step 7).

Spec: .claude/specs/07-add-expense.md

`GET /expenses/add` renders a form (amount, category, date, description);
`POST /expenses/add` validates the submission, inserts a new row into
`expenses` for the logged-in user via `create_expense()`, and redirects to
`/profile` on success. On any validation failure it re-renders the form
with an error and the submitted values preserved, without touching the DB.
Both verbs require authentication. These tests are written strictly against
the spec's Routes / Database changes / Rules for implementation /
Definition of done sections, not against the current implementation.

Fixture/DB-isolation conventions follow tests/test_06-date-filter.py:
- `client` fixture (defined in tests/conftest.py) shares one on-disk
  SQLite file for the whole test session; each route-level test therefore
  registers its own uniquely-emailed user so per-user data never collides.
- `isolated_db` gives DB-layer unit tests a brand-new, fully isolated
  SQLite file per test via monkeypatching `database.db.DB_PATH`.
"""

import re
import uuid

import pytest

import database.db as db


CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]


# --------------------------------------------------------------------- #
# Helpers                                                                #
# --------------------------------------------------------------------- #

def _unique_email(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


def _register_and_login(client, prefix="addexpense"):
    """Registers a brand-new user through the real routes and logs in.

    Returns the user's email so callers can look up their user_id via the
    DB layer (avoids depending on register's response for the new id).
    """
    email = _unique_email(prefix)
    client.post(
        "/register",
        data={"name": "Add Expense User", "email": email, "password": "password123"},
    )
    client.post("/login", data={"email": email, "password": "password123"})
    return email


def _user_id_for_email(email):
    user_row = db.get_user_by_email(email)
    return user_row["id"]


def _count_all_expenses():
    conn = db.get_db()
    count = conn.execute("SELECT COUNT(*) AS count FROM expenses").fetchone()["count"]
    conn.close()
    return count


def _count_expenses_for_user(user_id):
    conn = db.get_db()
    count = conn.execute(
        "SELECT COUNT(*) AS count FROM expenses WHERE user_id = ?", (user_id,)
    ).fetchone()["count"]
    conn.close()
    return count


def _expenses_for_user(user_id):
    conn = db.get_db()
    rows = conn.execute(
        "SELECT * FROM expenses WHERE user_id = ? ORDER BY id DESC", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def _valid_payload(**overrides):
    payload = {
        "amount": "45.50",
        "category": "Food",
        "date": "2026-07-05",
        "description": "Grocery run",
    }
    payload.update(overrides)
    return payload


def _extract_stat_values(body):
    """Pulls the three profile-stat-val span contents in document order:
    [total_spent, transaction_count, top_category]. Reused from the
    date-filter test suite's established convention for reading the
    profile page's summary stats."""
    return re.findall(r'profile-stat-val">([^<]*)</span>', body)


# --------------------------------------------------------------------- #
# Route-level tests: auth guard
# --------------------------------------------------------------------- #

class TestAddExpenseAuthGuard:

    def test_get_redirects_to_login_when_not_authenticated(self, client):
        response = client.get("/expenses/add")

        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_post_redirects_to_login_when_not_authenticated_and_does_not_insert(self, client):
        before = _count_all_expenses()

        response = client.post("/expenses/add", data=_valid_payload())

        after = _count_all_expenses()
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
        assert after == before, "an unauthenticated POST must not insert any row"


# --------------------------------------------------------------------- #
# Route-level tests: happy path
# --------------------------------------------------------------------- #

class TestAddExpenseHappyPath:

    def test_get_while_logged_in_returns_200_with_form_fields(self, client):
        _register_and_login(client)

        response = client.get("/expenses/add")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        assert 'name="amount"' in body, "expected an amount field in the form"
        assert 'name="category"' in body, "expected a category field in the form"
        assert 'name="date"' in body, "expected a date field in the form"
        assert 'name="description"' in body, "expected a description field in the form"
        for category in CATEGORIES:
            assert category in body, f"expected fixed category '{category}' as a form option"

    def test_valid_post_creates_expense_row_linked_to_current_user(self, client):
        email = _register_and_login(client)
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload(
            amount="45.50", category="Food", date="2026-07-05", description="Grocery run"
        )
        response = client.post("/expenses/add", data=payload)

        after = _count_expenses_for_user(user_id)
        assert after == before + 1, "a valid submission should insert exactly one new row"

        rows = _expenses_for_user(user_id)
        newest = rows[0]
        assert newest["user_id"] == user_id, "the new row must be linked to the current user"
        assert newest["amount"] == 45.50
        assert newest["category"] == "Food"
        assert newest["date"] == "2026-07-05"
        assert newest["description"] == "Grocery run"

        assert response.status_code == 302
        assert "/profile" in response.headers["Location"], \
            "a successful submission redirects to /profile, not back to the form"

    def test_new_expense_appears_in_profile_transactions_stats_and_categories(self, client):
        _register_and_login(client)

        payload = _valid_payload(
            amount="45.50", category="Food", date="2026-07-05", description="Grocery run"
        )
        add_response = client.post("/expenses/add", data=payload)
        assert add_response.status_code == 302

        response = client.get("/profile")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Grocery run" in body, "new expense should appear in the transaction list"
        assert "Food" in body, "new expense category should be reflected in the category breakdown"

        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹45.50", "summary total_spent should reflect the new expense"
        assert stat_values[1] == "1", "summary transaction_count should reflect the new expense"
        assert stat_values[2] == "Food", "summary top_category should reflect the new expense"


# --------------------------------------------------------------------- #
# Route-level tests: optional description
# --------------------------------------------------------------------- #

class TestAddExpenseOptionalDescription:

    def test_submitting_with_description_omitted_entirely_still_succeeds(self, client):
        email = _register_and_login(client, prefix="addexpense-desc-omitted")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload()
        del payload["description"]

        response = client.post("/expenses/add", data=payload)

        after = _count_expenses_for_user(user_id)
        assert after == before + 1, "omitting description entirely should still create the expense"
        assert response.status_code == 302
        assert "/profile" in response.headers["Location"]

    def test_submitting_with_empty_description_still_succeeds(self, client):
        email = _register_and_login(client, prefix="addexpense-desc-empty")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload(description="")
        response = client.post("/expenses/add", data=payload)

        after = _count_expenses_for_user(user_id)
        assert after == before + 1, "an empty description should still create the expense"
        assert response.status_code == 302
        assert "/profile" in response.headers["Location"]

        rows = _expenses_for_user(user_id)
        newest = rows[0]
        assert not newest["description"], "description should be stored as empty/None, not required"


# --------------------------------------------------------------------- #
# Route-level tests: validation errors (single invalid field at a time)
# --------------------------------------------------------------------- #

INVALID_FIELD_CASES = [
    ("amount", "-10", "negative-amount"),
    ("amount", "0", "zero-amount"),
    ("amount", "abc", "non-numeric-amount"),
    ("amount", "", "empty-amount"),
    ("category", "Groceries", "category-not-in-fixed-list"),
    ("category", "", "empty-category"),
    ("date", "07-05-2026", "malformed-date-wrong-format"),
    ("date", "not-a-date", "malformed-date-garbage"),
    ("date", "", "empty-date"),
]


class TestAddExpenseValidation:

    @pytest.mark.parametrize(
        "field, invalid_value, case_id",
        INVALID_FIELD_CASES,
        ids=[c[2] for c in INVALID_FIELD_CASES],
    )
    def test_invalid_submission_rerenders_form_with_error_and_does_not_insert(
        self, client, field, invalid_value, case_id
    ):
        email = _register_and_login(client, prefix=f"addexpense-{case_id}")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload(**{field: invalid_value})
        response = client.post("/expenses/add", data=payload)
        body = response.get_data(as_text=True)

        after = _count_expenses_for_user(user_id)

        assert response.status_code == 200, (
            f"invalid {field}={invalid_value!r} should re-render the form (HTTP 200), not redirect"
        )
        assert "Location" not in response.headers, "a validation failure must not redirect"
        assert after == before, f"invalid {field}={invalid_value!r} must not insert a row"
        assert "error" in body.lower(), "a server-side error message should be shown to the user"

        # The previously entered values (other than a <select>-backed category,
        # and other than the empty-string cases which assert nothing useful)
        # should be preserved in the re-rendered form per the spec.
        for other_field, other_value in payload.items():
            if other_field in (field, "category") or not other_value:
                continue
            assert other_value in body, (
                f"previously entered value for '{other_field}' should be preserved in the form"
            )

    def test_negative_amount_specifically_is_rejected(self, client):
        email = _register_and_login(client, prefix="addexpense-negative-specific")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        response = client.post("/expenses/add", data=_valid_payload(amount="-5.25"))

        assert response.status_code == 200
        assert _count_expenses_for_user(user_id) == before

    def test_zero_amount_specifically_is_rejected(self, client):
        email = _register_and_login(client, prefix="addexpense-zero-specific")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        response = client.post("/expenses/add", data=_valid_payload(amount="0"))

        assert response.status_code == 200
        assert _count_expenses_for_user(user_id) == before

    def test_non_numeric_amount_specifically_is_rejected(self, client):
        email = _register_and_login(client, prefix="addexpense-nonnumeric-specific")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        response = client.post("/expenses/add", data=_valid_payload(amount="not-a-number"))

        assert response.status_code == 200
        assert _count_expenses_for_user(user_id) == before

    def test_category_outside_fixed_list_specifically_is_rejected(self, client):
        email = _register_and_login(client, prefix="addexpense-badcat-specific")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        response = client.post("/expenses/add", data=_valid_payload(category="Vacation"))

        assert response.status_code == 200
        assert _count_expenses_for_user(user_id) == before

    def test_malformed_date_specifically_is_rejected(self, client):
        email = _register_and_login(client, prefix="addexpense-baddate-specific")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        response = client.post("/expenses/add", data=_valid_payload(date="2026/07/05"))

        assert response.status_code == 200
        assert _count_expenses_for_user(user_id) == before


# --------------------------------------------------------------------- #
# Route-level tests: fields omitted entirely (not just empty strings)
# --------------------------------------------------------------------- #

class TestAddExpenseMissingFields:

    def test_amount_key_entirely_omitted_rerenders_form_without_inserting(self, client):
        email = _register_and_login(client, prefix="addexpense-omit-amount")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload()
        del payload["amount"]

        response = client.post("/expenses/add", data=payload)

        assert response.status_code == 200
        assert "Location" not in response.headers
        assert _count_expenses_for_user(user_id) == before, \
            "a POST with no amount field at all must not insert a row"

    def test_category_key_entirely_omitted_rerenders_form_without_inserting(self, client):
        email = _register_and_login(client, prefix="addexpense-omit-category")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload()
        del payload["category"]

        response = client.post("/expenses/add", data=payload)

        assert response.status_code == 200
        assert "Location" not in response.headers
        assert _count_expenses_for_user(user_id) == before, \
            "a POST with no category field at all must not insert a row"

    def test_date_key_entirely_omitted_rerenders_form_without_inserting(self, client):
        email = _register_and_login(client, prefix="addexpense-omit-date")
        user_id = _user_id_for_email(email)
        before = _count_expenses_for_user(user_id)

        payload = _valid_payload()
        del payload["date"]

        response = client.post("/expenses/add", data=payload)

        assert response.status_code == 200
        assert "Location" not in response.headers
        assert _count_expenses_for_user(user_id) == before, \
            "a POST with no date field at all must not insert a row"


# --------------------------------------------------------------------- #
# DB-layer tests: create_expense
# --------------------------------------------------------------------- #

@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Point database.db.DB_PATH at a fresh temp SQLite file for this test."""
    db_path = tmp_path / "test_expense_tracker_addexpense.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    return db


class TestCreateExpenseDbLayer:

    def test_create_expense_inserts_row_linked_to_user_and_returns_new_id(self, isolated_db):
        user_id = isolated_db.create_user("DB Layer User", "dblayer@example.com", "fake-hash")

        expense_id = isolated_db.create_expense(user_id, 12.34, "Transport", "2026-07-01", "Taxi ride")

        assert isinstance(expense_id, int)

        conn = isolated_db.get_db()
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
        conn.close()

        assert row is not None, "create_expense should insert a retrievable row"
        assert row["user_id"] == user_id
        assert row["amount"] == 12.34
        assert row["category"] == "Transport"
        assert row["date"] == "2026-07-01"
        assert row["description"] == "Taxi ride"

    def test_create_expense_allows_none_description(self, isolated_db):
        user_id = isolated_db.create_user("DB Layer No Desc User", "dblayer-nodesc@example.com", "fake-hash")

        expense_id = isolated_db.create_expense(user_id, 5.00, "Other", "2026-07-02", None)

        conn = isolated_db.get_db()
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
        conn.close()

        assert row["description"] is None, "description should be storable as NULL when not provided"

    def test_create_expense_does_not_affect_other_users_rows(self, isolated_db):
        user_a = isolated_db.create_user("User A", "user-a@example.com", "fake-hash")
        user_b = isolated_db.create_user("User B", "user-b@example.com", "fake-hash")

        isolated_db.create_expense(user_a, 20.00, "Food", "2026-07-01", "A's lunch")

        conn = isolated_db.get_db()
        b_rows = conn.execute("SELECT * FROM expenses WHERE user_id = ?", (user_b,)).fetchall()
        conn.close()

        assert b_rows == [], "inserting an expense for user A must not create a row for user B"
