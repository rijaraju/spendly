# Spec: Date Filter

## Overview
The `/profile` route (Step 5) currently shows a fixed view of a user's
data: the 10 most recent transactions, all-time summary stats, and an
all-time category breakdown. This step adds an optional date-range
filter to the profile page so a user can narrow that same view down to
a specific period (e.g. "this month's spending"). The filter is applied
via query parameters on `GET /profile`, so the page stays a single
route with no new pages or navigation.

## Depends on
- Step 1: Database setup (`expenses.date` column, `TEXT` in
  `YYYY-MM-DD` format)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 4: Profile page static UI (page layout and sections already
  exist)
- Step 5: Backend connection (`get_summary_stats`,
  `get_recent_transactions`, `get_category_breakdown` already query the
  database in `database/db.py`)

## Routes
- `GET /profile` — modified, not new — reads optional `start_date` and
  `end_date` query string parameters (`YYYY-MM-DD`), validates them,
  and passes them through to the existing DB helpers to scope stats,
  transactions, and category breakdown to that range — logged-in only
  (unchanged auth behavior)

## Database changes
No schema changes. `expenses.date` already stores `YYYY-MM-DD` text,
which is lexicographically sortable/comparable, so range filtering uses
plain `?` comparisons — no new columns or tables. This step modifies
three existing functions in `database/db.py` to accept optional
`start_date` / `end_date` keyword arguments (default `None`, meaning
"no filter" — identical behavior to today):
- `get_summary_stats(user_id, start_date=None, end_date=None)`
- `get_recent_transactions(user_id, start_date=None, end_date=None, limit=10)`
- `get_category_breakdown(user_id, start_date=None, end_date=None)`

When both are `None`, generated SQL and results must be unchanged from
the current implementation. When provided, add
`AND date >= ? AND date <= ?` (or the appropriate single-sided clause
if only one bound is given) to each query, using parameterized values.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a small filter form above the transaction history section:
    two `<input type="date">` fields (`start_date`, `end_date`) and a
    submit button, using `method="get"` and
    `action="{{ url_for('profile') }}"` so the filter is shareable via
    URL
  - Pre-fill the inputs from the current `start_date`/`end_date` values
    passed from `app.py` so the filter persists across submits
  - Show a "Clear filter" link (`{{ url_for('profile') }}` with no
    query string) only when a filter is currently active
  - If a filtered range has zero transactions, show the existing
    empty-state pattern rather than an empty table with no explanation

## Files to change
- `app.py` — `profile()` reads `request.args.get("start_date")` /
  `request.args.get("end_date")`, validates each as a well-formed
  `YYYY-MM-DD` date (or empty/absent), ignores unparseable values, and
  passes valid values through to the three DB helper calls and to the
  template context (so the form can redisplay them)
- `database/db.py` — extend `get_summary_stats`,
  `get_recent_transactions`, `get_category_breakdown` with optional
  date-range parameters as described above
- `templates/profile.html` — add the filter form and clear-filter link
- `static/css/profile.css` — style the new filter form using existing
  CSS variables (no hardcoded hex values)

## Files to create
None

## New dependencies
No new dependencies. Date parsing uses `datetime.strptime`, already
imported in `app.py`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic (the date-range `WHERE` clauses) belongs only in
  `database/db.py` — never build SQL strings in `app.py`
- If `start_date` is after `end_date`, treat the filter as invalid:
  ignore both values, fall back to the unfiltered (all-time) view, and
  surface an error message on the page rather than raising an exception
- Malformed date strings (wrong format, non-existent dates) must be
  ignored server-side, not passed into SQL — validate with
  `datetime.strptime(value, "%Y-%m-%d")` inside a `try/except`
- When only one of `start_date` / `end_date` is supplied, filter as an
  open-ended range (e.g. `start_date` only means "on or after that
  date")
- `limit=10` on `get_recent_transactions` still applies when a filter
  is active — the filter narrows the date range, it does not change
  the row cap

## Definition of done
- [ ] Visiting `/profile` with no query params shows the same
      all-time data as before this feature existed
- [ ] Visiting `/profile?start_date=<date>&end_date=<date>` with a
      range covering some but not all seed expenses shows only
      transactions in that range, with `total_spent`,
      `transaction_count`, and the category breakdown recalculated for
      that range only
- [ ] The two date inputs on the page are pre-filled with the
      `start_date`/`end_date` values from the URL after a filtered
      request
- [ ] A "Clear filter" link is visible only when a filter is active,
      and clicking it returns to the unfiltered `/profile` view
- [ ] Submitting `start_date` later than `end_date` shows an error
      message and falls back to the unfiltered view — no 500 error
- [ ] Submitting a malformed date value (e.g. `not-a-date`) does not
      crash the app — it is ignored and the unfiltered view is shown
- [ ] A filtered range with zero matching expenses shows an empty-state
      message instead of a blank table
- [ ] App starts without errors on port 5001
