# Spec: Edit Expense

## Overview
The `/profile` page (Steps 4–6) lists a user's expenses, and Step 7
added the ability to create new ones, but there is still no way to
correct a mistake — `GET /expenses/<id>/edit` is a placeholder that
returns the literal string `"Edit expense — coming in Step 8"`. This
step replaces that stub with a real form: a logged-in user can open
one of their own expenses, change its amount, category, date, and/or
description, submit it, and see the update reflected in the
`expenses` table (and therefore in profile stats/transactions/
category breakdown). A user must not be able to view or edit another
user's expense. Deleting expenses remains out of scope — that is
Step 9.

## Depends on
- Step 1: Database setup (`expenses` table exists with `id`,
  `user_id`, `amount`, `category`, `date`, `description`)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend connection (`database/db.py` query-helper pattern)
- Step 7: Add Expense (`add_expense.html` markup/validation pattern,
  the fixed `EXPENSE_CATEGORIES` list, and the `create_expense`-style
  connect/execute/commit/close pattern this step's functions follow)

## Routes
- `GET /expenses/<id>/edit` — loads the expense owned by the current
  user and renders a pre-filled edit form — logged-in (redirect to
  `/login` if not authenticated; `abort(404)` if the expense does not
  exist or does not belong to the current user)
- `POST /expenses/<id>/edit` — validates the submitted fields, updates
  the expense row (only if owned by the current user), and redirects
  to `/profile` on success or re-renders the form with an error and
  the submitted values on failure — logged-in (same auth/ownership
  checks as `GET`)

## Database changes
No schema changes. The existing `expenses` table already has every
column this feature needs. This step adds two new functions to
`database/db.py`:
- `get_expense_by_id(expense_id, user_id)` — `SELECT * FROM expenses
  WHERE id = ? AND user_id = ?`, returns `None` if not found or not
  owned by this user (used for both the ownership check and to
  pre-fill the edit form)
- `update_expense(expense_id, user_id, amount, category, date,
  description)` — `UPDATE expenses SET amount = ?, category = ?,
  date = ?, description = ? WHERE id = ? AND user_id = ?`, using
  parameterized SQL, following the same connect / execute / commit /
  close pattern as `create_expense`

It also modifies one existing function:
- `get_recent_transactions` — add `id` to the selected columns (it
  currently selects only `date, description, category, amount`) so
  `profile.html` can link each row to its edit page

## Templates
- **Create:** `templates/edit_expense.html` — form extending
  `base.html` with the same fields as `add_expense.html` (amount,
  category `<select>`, date, optional description), pre-filled with
  the existing expense's values on `GET`, showing a server-side error
  message and preserving submitted values on validation failure;
  reuses `static/css/add-expense.css` and its `add-expense-*` classes
  directly (the form layout is identical to the add-expense page, so
  no new stylesheet is created for this step)
- **Modify:** `templates/profile.html` — add an "Edit" link on each
  row in the transaction list pointing to
  `{{ url_for('edit_expense', id=tx.id) }}`

## Files to change
- `app.py` — replace the `edit_expense(id)` stub: accept `GET` and
  `POST`, add the `session.get("user_id")` auth guard (redirect to
  `/login`), look up the expense with `get_expense_by_id` and
  `abort(404)` if it's missing or not owned by the current user,
  validate `POST` input using the same rules as `add_expense`, call
  `update_expense`, and redirect to `/profile` on success; add
  `abort` to the `flask` import
- `database/db.py` — add `get_expense_by_id` and `update_expense`; add
  `id` to the `SELECT` in `get_recent_transactions`
- `templates/profile.html` — add the per-row "Edit" link

## Files to create
- `templates/edit_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic (the `SELECT`/`UPDATE`) belongs only in `database/db.py` —
  never build SQL strings in `app.py`
- Ownership must be enforced in the SQL itself
  (`WHERE id = ? AND user_id = ?`), not just checked in Python after
  an unscoped fetch
- A missing or not-owned expense id must `abort(404)`, per CLAUDE.md's
  rule to use `abort()` for HTTP errors — never a bare string return
- Category, amount, and date validation on `POST` must reuse the same
  rules as `add_expense`: category must be in the fixed
  `EXPENSE_CATEGORIES` list; amount must be a finite positive number
  no greater than `MAX_EXPENSE_AMOUNT`; date must parse with
  `datetime.strptime(value, "%Y-%m-%d")` inside a `try/except`
- `description` is optional — store `None`/empty rather than
  requiring a value
- On any validation failure, re-render `edit_expense.html` with a
  single clear error message and the submitted values preserved in
  the form fields — never raise an unhandled exception or lose the
  user's input
- A successful submission redirects to `/profile` (not back to the
  edit form) so the updated expense is immediately visible

## Definition of done
- [ ] Visiting `/expenses/<id>/edit` without being logged in redirects
      to `/login`
- [ ] Visiting `/expenses/<id>/edit` for an expense that doesn't exist
      returns HTTP 404
- [ ] Visiting `/expenses/<id>/edit` for an expense owned by a
      different user returns HTTP 404
- [ ] Visiting `/expenses/<id>/edit` for your own expense returns
      HTTP 200 and shows a form pre-filled with that expense's amount,
      category, date, and description
- [ ] Submitting the form with valid changes updates the existing row
      (same `id`, no new row created) and redirects to `/profile`
      with the updated values visible in the transaction list, stats,
      and category breakdown
- [ ] Submitting a negative or zero amount re-renders the form with
      an error and the row is not updated
- [ ] Submitting a non-numeric amount re-renders the form with an
      error and the row is not updated
- [ ] Submitting a category outside the fixed list re-renders the
      form with an error and the row is not updated
- [ ] Submitting a malformed or missing date re-renders the form with
      an error and the row is not updated
- [ ] Submitting with no description still succeeds
- [ ] The profile page shows a working "Edit" link on each transaction
      row that navigates to that expense's edit page
- [ ] App starts without errors on port 5001
