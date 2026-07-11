# Spec: Add Expense

## Overview
The `/profile` page (Steps 4–6) can display and filter a user's
expenses, but there is still no way to create one through the app —
`GET /expenses/add` is a placeholder that returns the literal string
`"Add expense — coming in Step 7"`. This step replaces that stub with
a real form: a logged-in user can enter an amount, category, date, and
optional description, submit it, and have a new row appear in the
`expenses` table (and therefore in their profile stats/transactions/
category breakdown, which already read from that table). Editing and
deleting expenses remain out of scope — those are Steps 8 and 9.

## Depends on
- Step 1: Database setup (`expenses` table exists with `user_id`,
  `amount`, `category`, `date`, `description`)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend connection (`database/db.py` already holds the
  query-helper pattern this step's new function follows)

## Routes
- `GET /expenses/add` — renders the add-expense form — logged-in
  (redirect to `/login` if not authenticated)
- `POST /expenses/add` — validates the submitted fields, inserts a new
  expense row for the current user, and redirects to `/profile` on
  success or re-renders the form with an error and the previously
  entered values on failure — logged-in

## Database changes
No schema changes. The existing `expenses` table (`id`, `user_id`,
`amount`, `category`, `date`, `description`, `created_at`) already has
every column this feature needs. This step adds one new function to
`database/db.py`:
- `create_expense(user_id, amount, category, date, description)` —
  inserts a new row into `expenses` using parameterized SQL and
  returns the new expense's id, following the same connect /
  execute / commit / close pattern as `create_user`

## Templates
- **Create:** `templates/add_expense.html` — form extending
  `base.html` with fields for amount, category (`<select>` populated
  from the fixed category list), date (`<input type="date">`,
  defaulting to today), and description (optional); shows a
  server-side error message above the form when validation fails, and
  re-populates whatever the user last submitted
- **Modify:** `templates/profile.html` — add an "Add expense" link/
  button (e.g. near the transaction history heading) pointing to
  `{{ url_for('add_expense') }}`, so the feature is reachable from the
  UI and not just by typing the URL

## Files to change
- `app.py` — replace the `add_expense()` stub: accept `GET` and
  `POST`, add the `session.get("user_id")` auth guard (redirect to
  `/login` like `profile()` and `analytics()` do), validate `POST`
  input, call `create_expense()`, and redirect to `/profile` on
  success
- `database/db.py` — add `create_expense(user_id, amount, category,
  date, description)`
- `templates/profile.html` — add the "Add expense" link/button

## Files to create
- `templates/add_expense.html`
- `static/css/add-expense.css` — page-specific styles for the form,
  following the pattern of `profile.css` / `analytics.css`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic (the `INSERT`) belongs only in `database/db.py` — never
  build SQL strings in `app.py`
- Category must be validated server-side against the fixed list used
  elsewhere in the app: Food, Transport, Bills, Health, Entertainment,
  Shopping, Other — reject anything else
- Amount must be validated server-side as a positive number (reject
  zero, negative, non-numeric, or missing values)
- Date must be validated server-side with
  `datetime.strptime(value, "%Y-%m-%d")` inside a `try/except` —
  reject malformed or missing dates rather than passing them to SQL
- `description` is optional — store `None`/empty rather than requiring
  a value
- On any validation failure, re-render `add_expense.html` with a
  single clear error message and the submitted values preserved in
  the form fields — never raise an unhandled exception or lose the
  user's input
- A successful submission redirects to `/profile` (not back to the
  add-expense form) so the new expense is immediately visible

## Definition of done
- [ ] Visiting `/expenses/add` without being logged in redirects to
      `/login`
- [ ] Visiting `/expenses/add` while logged in returns HTTP 200 and
      shows a form with amount, category, date, and description fields
- [ ] Submitting the form with valid values creates a new row in
      `expenses` linked to the current user's `user_id`
- [ ] After a successful submission, the browser is redirected to
      `/profile`, and the new expense appears in the transaction list
      and is reflected in the summary stats and category breakdown
- [ ] Submitting a negative or zero amount re-renders the form with an
      error and no row is inserted
- [ ] Submitting a non-numeric amount re-renders the form with an
      error and no row is inserted
- [ ] Submitting a category outside the fixed list re-renders the form
      with an error and no row is inserted
- [ ] Submitting a malformed or missing date re-renders the form with
      an error and no row is inserted
- [ ] Submitting with no description still succeeds
- [ ] The profile page shows a working "Add expense" link that
      navigates to `/expenses/add`
- [ ] App starts without errors on port 5001
