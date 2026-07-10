"""
Tests for the Date Filter feature (Step 6).

Spec: .claude/specs/06-date-filter.md

`GET /profile` gains optional `start_date` / `end_date` query params that
scope the summary stats, transaction list, and category breakdown to a
date range. With no params the page must behave exactly as it did before
this feature (Step 5). These tests are written strictly against the spec's
Routes / Database changes / Rules for implementation / Definition of done
sections, not against the current implementation.

Fixture/DB-isolation conventions follow tests/test_backend_connection.py:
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


# --------------------------------------------------------------------- #
# Shared test dataset                                                    #
# --------------------------------------------------------------------- #
# 4 expenses spread across Jan / Feb (x2) / Mar 2026, chosen so that every
# filter scenario below (full range, start-only, end-only, no-match) has
# an unambiguous, hand-computable expected total/count/top-category.
#
#   date         category    amount   description
#   2026-01-05   Food        10.00    January Coffee
#   2026-02-10   Transport   20.00    February Bus
#   2026-02-20   Bills       30.00    February Electricity
#   2026-03-15   Shopping    40.00    March Shoes
#
# All-time:              total=100.00  count=4  top="Shopping" (40 is the
#                         single largest per-category sum)
# 2026-02-01..2026-02-28: total=50.00   count=2  top="Bills"   (30 > 20)
# start=2026-02-15 only:  total=70.00   count=2  top="Shopping" (40 > 30)
# end=2026-02-15 only:    total=30.00   count=2  top="Transport" (20 > 10)
# 2026-05-01..2026-05-31: total=0.00    count=0  top="—" (no matches)

_DATASET = [
    (10.00, "Food", "2026-01-05", "January Coffee"),
    (20.00, "Transport", "2026-02-10", "February Bus"),
    (30.00, "Bills", "2026-02-20", "February Electricity"),
    (40.00, "Shopping", "2026-03-15", "March Shoes"),
]


def _insert_expense(database_module, user_id, amount, category, expense_date, description):
    conn = database_module.get_db()
    conn.execute(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, amount, category, expense_date, description),
    )
    conn.commit()
    conn.close()


def _seed_dataset(database_module, user_id):
    for amount, category, expense_date, description in _DATASET:
        _insert_expense(database_module, user_id, amount, category, expense_date, description)


def _unique_email(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


def _register_and_login(client, prefix="datefilter"):
    """Registers a brand-new user through the real routes and logs in.

    Returns the user's email so callers can look up their user_id via the
    DB layer (avoids depending on register's response for the new id).
    """
    email = _unique_email(prefix)
    client.post(
        "/register",
        data={"name": "Date Filter User", "email": email, "password": "password123"},
    )
    client.post("/login", data={"email": email, "password": "password123"})
    return email


def _extract_stat_values(body):
    """Pulls the three profile-stat-val span contents in document order:
    [total_spent, transaction_count, top_category]."""
    return re.findall(r'profile-stat-val">([^<]*)</span>', body)


def _extract_input_value(body, field_name):
    match = re.search(rf'id="{field_name}"[^>]*value="([^"]*)"', body)
    return match.group(1) if match else None


@pytest.fixture
def dated_expenses_user(client):
    """A logged-in test client for a fresh user seeded with `_DATASET`."""
    email = _register_and_login(client)
    user_row = db.get_user_by_email(email)
    user_id = user_row["id"]
    _seed_dataset(db, user_id)
    return {"client": client, "user_id": user_id, "email": email}


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Point database.db.DB_PATH at a fresh temp SQLite file for this test."""
    db_path = tmp_path / "test_expense_tracker_datefilter.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    return db


# ---------------------------------------------------------------------------
# Route-level tests: GET /profile
# ---------------------------------------------------------------------------

class TestProfileDateFilterRoute:

    def test_no_filter_params_matches_unfiltered_all_time_view(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹100.00", "total_spent should be the all-time sum"
        assert stat_values[1] == "4", "transaction_count should include all 4 expenses"
        assert stat_values[2] == "Shopping", "top_category should be the largest single category"

        for description in ("January Coffee", "February Bus", "February Electricity", "March Shoes"):
            assert description in body, f"expected all-time transaction '{description}' to be listed"

        assert "profile-filter-clear" not in body, "Clear filter link must not show when no filter is active"
        assert _extract_input_value(body, "start_date") == "", "start_date input should be blank"
        assert _extract_input_value(body, "end_date") == "", "end_date input should be blank"

    def test_valid_full_range_filters_stats_transactions_and_categories(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?start_date=2026-02-01&end_date=2026-02-28")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹50.00", "total_spent should only cover the Feb range"
        assert stat_values[1] == "2", "transaction_count should only cover the Feb range"
        assert stat_values[2] == "Bills", "top_category should be Bills (30 > 20) within the range"

        assert "February Bus" in body
        assert "February Electricity" in body
        assert "January Coffee" not in body, "out-of-range January expense must not appear"
        assert "March Shoes" not in body, "out-of-range March expense must not appear"

        assert "Bills" in body
        assert "Transport" in body
        assert "Shopping" not in body, "category with no expenses in range must not appear"

        assert _extract_input_value(body, "start_date") == "2026-02-01"
        assert _extract_input_value(body, "end_date") == "2026-02-28"
        assert "profile-filter-clear" in body, "Clear filter link must show when a filter is active"

    def test_start_date_only_filters_as_open_ended_range(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?start_date=2026-02-15")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹70.00"
        assert stat_values[1] == "2"
        assert stat_values[2] == "Shopping"

        assert "February Electricity" in body, "Feb 20 is on/after start_date"
        assert "March Shoes" in body
        assert "January Coffee" not in body
        assert "February Bus" not in body, "Feb 10 is before start_date and must be excluded"

        assert _extract_input_value(body, "start_date") == "2026-02-15"
        assert _extract_input_value(body, "end_date") == ""
        assert "profile-filter-clear" in body

    def test_end_date_only_filters_as_open_ended_range(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?end_date=2026-02-15")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹30.00"
        assert stat_values[1] == "2"
        assert stat_values[2] == "Transport"

        assert "January Coffee" in body
        assert "February Bus" in body, "Feb 10 is on/before end_date"
        assert "February Electricity" not in body, "Feb 20 is after end_date and must be excluded"
        assert "March Shoes" not in body

        assert _extract_input_value(body, "start_date") == ""
        assert _extract_input_value(body, "end_date") == "2026-02-15"
        assert "profile-filter-clear" in body

    @pytest.mark.parametrize(
        "query_string",
        ["", "?start_date=2026-01-01&end_date=2026-01-31", "?start_date=2026-01-01"],
        ids=["no-params", "full-range", "start-only"],
    )
    def test_unauthenticated_request_redirects_to_login_regardless_of_filter_params(self, client, query_string):
        response = client.get(f"/profile{query_string}")

        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_malformed_date_value_is_ignored_and_falls_back_to_unfiltered_view(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?start_date=not-a-date&end_date=also-not-a-date")
        body = response.get_data(as_text=True)

        assert response.status_code == 200, "malformed dates must not crash the app"
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹100.00", "should fall back to the all-time total"
        assert stat_values[1] == "4"
        assert stat_values[2] == "Shopping"

        for description in ("January Coffee", "February Bus", "February Electricity", "March Shoes"):
            assert description in body

        assert "profile-filter-clear" not in body, "an ignored/invalid filter should not count as active"
        assert _extract_input_value(body, "start_date") == "", "unparseable value should not be redisplayed"
        assert _extract_input_value(body, "end_date") == ""

    def test_start_date_after_end_date_shows_error_and_falls_back_to_unfiltered_view(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?start_date=2026-03-01&end_date=2026-01-01")
        body = response.get_data(as_text=True)

        assert response.status_code == 200, "an inverted range must not raise a 500"
        assert "form-error" in body, "an error message should be surfaced on the page"
        assert _extract_input_value(body, "start_date") == "2026-03-01", \
            "typed start_date should be redisplayed so the user can see what to fix"
        assert _extract_input_value(body, "end_date") == "2026-01-01", \
            "typed end_date should be redisplayed so the user can see what to fix"

        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹100.00", "should fall back to the all-time total"
        assert stat_values[1] == "4"
        assert stat_values[2] == "Shopping"

        for description in ("January Coffee", "February Bus", "February Electricity", "March Shoes"):
            assert description in body

    def test_valid_range_with_zero_matching_expenses_shows_empty_state(self, dated_expenses_user):
        client = dated_expenses_user["client"]

        response = client.get("/profile?start_date=2026-05-01&end_date=2026-05-31")
        body = response.get_data(as_text=True)

        assert response.status_code == 200
        stat_values = _extract_stat_values(body)
        assert stat_values[0] == "₹0.00", "total_spent should be zero for a non-matching range"
        assert stat_values[1] == "0"
        assert stat_values[2] == "—", "top_category should fall back to the em-dash placeholder"

        for description in ("January Coffee", "February Bus", "February Electricity", "March Shoes"):
            assert description not in body

        assert body.count('class="transaction-row">') == 0, "no transaction data rows should render"
        assert body.count('class="category-row">') == 0, "no category rows should render"
        assert "profile-empty" in body, "an empty-state message should render instead of a blank table"

        # The filter itself was valid and active, even though it matched
        # nothing, so it should still be reflected in the form.
        assert "profile-filter-clear" in body
        assert _extract_input_value(body, "start_date") == "2026-05-01"
        assert _extract_input_value(body, "end_date") == "2026-05-31"


# ---------------------------------------------------------------------------
# DB-layer tests: get_summary_stats / get_recent_transactions /
# get_category_breakdown with start_date / end_date
# ---------------------------------------------------------------------------

class TestDateFilterDbLayer:

    def test_get_summary_stats_default_args_match_no_filter_behavior(self, isolated_db):
        user_id = isolated_db.create_user("Stats Default User", "stats-default@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        stats_default = isolated_db.get_summary_stats(user_id)
        stats_explicit_none = isolated_db.get_summary_stats(user_id, start_date=None, end_date=None)

        assert stats_default == stats_explicit_none
        assert stats_default["total_spent"] == 100.00
        assert stats_default["transaction_count"] == 4
        assert stats_default["top_category"] == "Shopping"

    def test_get_summary_stats_full_range_filters_correctly(self, isolated_db):
        user_id = isolated_db.create_user("Stats Range User", "stats-range@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        stats = isolated_db.get_summary_stats(user_id, start_date="2026-02-01", end_date="2026-02-28")

        assert stats["total_spent"] == 50.00
        assert stats["transaction_count"] == 2
        assert stats["top_category"] == "Bills"

    def test_get_summary_stats_start_date_only_is_open_ended(self, isolated_db):
        user_id = isolated_db.create_user("Stats Start Only User", "stats-start-only@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        stats = isolated_db.get_summary_stats(user_id, start_date="2026-02-15")

        assert stats["total_spent"] == 70.00
        assert stats["transaction_count"] == 2
        assert stats["top_category"] == "Shopping"

    def test_get_summary_stats_end_date_only_is_open_ended(self, isolated_db):
        user_id = isolated_db.create_user("Stats End Only User", "stats-end-only@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        stats = isolated_db.get_summary_stats(user_id, end_date="2026-02-15")

        assert stats["total_spent"] == 30.00
        assert stats["transaction_count"] == 2
        assert stats["top_category"] == "Transport"

    def test_get_summary_stats_zero_matches_returns_zeros(self, isolated_db):
        user_id = isolated_db.create_user("Stats No Match User", "stats-no-match@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        stats = isolated_db.get_summary_stats(user_id, start_date="2026-05-01", end_date="2026-05-31")

        assert stats == {
            "total_spent": 0,
            "transaction_count": 0,
            "top_category": "—",
        }

    def test_get_recent_transactions_default_args_match_no_filter_behavior(self, isolated_db):
        user_id = isolated_db.create_user("Tx Default User", "tx-default@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        txs_default = isolated_db.get_recent_transactions(user_id)
        txs_explicit_none = isolated_db.get_recent_transactions(user_id, start_date=None, end_date=None)

        assert txs_default == txs_explicit_none
        assert len(txs_default) == 4

    def test_get_recent_transactions_full_range_filters_and_orders_newest_first(self, isolated_db):
        user_id = isolated_db.create_user("Tx Range User", "tx-range@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        txs = isolated_db.get_recent_transactions(user_id, start_date="2026-02-01", end_date="2026-02-28")

        assert [t["description"] for t in txs] == ["February Electricity", "February Bus"]

    def test_get_recent_transactions_start_date_only_is_open_ended(self, isolated_db):
        user_id = isolated_db.create_user("Tx Start Only User", "tx-start-only@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        txs = isolated_db.get_recent_transactions(user_id, start_date="2026-02-15")

        assert [t["description"] for t in txs] == ["March Shoes", "February Electricity"]

    def test_get_recent_transactions_end_date_only_is_open_ended(self, isolated_db):
        user_id = isolated_db.create_user("Tx End Only User", "tx-end-only@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        txs = isolated_db.get_recent_transactions(user_id, end_date="2026-02-15")

        assert [t["description"] for t in txs] == ["February Bus", "January Coffee"]

    def test_get_recent_transactions_zero_matches_returns_empty_list(self, isolated_db):
        user_id = isolated_db.create_user("Tx No Match User", "tx-no-match@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        txs = isolated_db.get_recent_transactions(user_id, start_date="2026-05-01", end_date="2026-05-31")

        assert txs == []

    def test_get_recent_transactions_limit_still_applies_with_a_date_filter(self, isolated_db):
        user_id = isolated_db.create_user("Tx Limit User", "tx-limit@example.com", "fake-hash")
        for day in range(1, 13):
            _insert_expense(isolated_db, user_id, 5.00, "Other", f"2026-06-{day:02d}", f"June Expense {day}")

        txs = isolated_db.get_recent_transactions(user_id, start_date="2026-06-01", end_date="2026-06-30")

        assert len(txs) == 10, "limit=10 default must still apply when a date filter is active"
        assert txs[0]["description"] == "June Expense 12", "still newest-first within the filtered range"

    def test_get_category_breakdown_default_args_match_no_filter_behavior(self, isolated_db):
        user_id = isolated_db.create_user("Cat Default User", "cat-default@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        cats_default = isolated_db.get_category_breakdown(user_id)
        cats_explicit_none = isolated_db.get_category_breakdown(user_id, start_date=None, end_date=None)

        assert cats_default == cats_explicit_none
        assert len(cats_default) == 4

    def test_get_category_breakdown_full_range_filters_correctly(self, isolated_db):
        user_id = isolated_db.create_user("Cat Range User", "cat-range@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        cats = isolated_db.get_category_breakdown(user_id, start_date="2026-02-01", end_date="2026-02-28")

        names = {c["name"] for c in cats}
        assert names == {"Transport", "Bills"}
        assert sum(c["pct"] for c in cats) == 100

    def test_get_category_breakdown_zero_matches_returns_empty_list(self, isolated_db):
        user_id = isolated_db.create_user("Cat No Match User", "cat-no-match@example.com", "fake-hash")
        _seed_dataset(isolated_db, user_id)

        cats = isolated_db.get_category_breakdown(user_id, start_date="2026-05-01", end_date="2026-05-31")

        assert cats == []
