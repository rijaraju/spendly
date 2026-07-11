# Spec: Delete Expense

## Overview
The `/profile` page can list expenses (Steps 4–6), create new ones
(Step 7), and edit existing ones (Step 8), but there is still no way
to remove an entry that shouldn't exist — `GET /expenses/<id>/delete`
in `app.py` is a stub that returns the literal string
`"Delete expense — coming in Step 9"`. This step replaces that stub
with a real delete action: a logged-in user can remove one of their
own expenses from the transaction list, with a client-side
confirmation prompt to guard against accidental clicks, and see the
row disappear along with the associated update to profile stats and
category breakdown. As with editing, a user must not be able to
delete another user's expense. This is the final step in the
expenses CRUD roadmap — there is no Step 10 for expenses.

## Depends on
- Step 1: Database setup (`expenses` table exists)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend connection (`database/db.py` query-helper pattern)
- Step 7: Add Expense (the fixed `EXPENSE_CATEGORIES`/route-guard
  conventions this step follows)
- Step 8: Edit Expense (`get_expense_by_id(id, user_id)` — reused
  as-is for the ownership check — and the `abort(404)` pattern for a
  missing/foreign expense id)

## Routes
- `POST /expenses/<id>/delete` — deletes the expense if it exists and
  is owned by the current user, then redirects to `/profile` —
  logged-in (redirect to `/login` if not authenticated;
  `abort(404)` if the expense does not exist or does not belong to
  the current user)

No `GET /expenses/<id>/delete` route: deleting is a mutating action
and must not be reachable via a plain link/GET request. The existing
GET-only stub route is replaced by a POST-only route.

## Database changes
No schema changes. This step adds one new function to
`database/db.py`:
- `delete_expense(expense_id, user_id)` — `DELETE FROM expenses WHERE
  id = ? AND user_id = ?`, using parameterized SQL, following the
  same connect / execute / commit / close pattern as `update_expense`

Ownership is enforced in the `WHERE` clause itself (not a Python
check after an unscoped fetch) — deleting a foreign or nonexistent id
affects 0 rows.

## Templates
- **Modify:** `templates/profile.html` — replace each transaction
  row's single "Edit" link with a small group containing the existing
  "Edit" link plus a `<form method="POST" action="{{
  url_for('delete_expense', id=tx.id) }}">` containing a "Delete"
  submit button; the header row's trailing empty `<span>` becomes two
  empty `<span>`s to keep the grid column count in sync with the body
  rows

No new templates — there is no confirmation page. Confirmation is a
client-side `window.confirm()` prompt (see below), not a separate
route.

## Files to change
- `app.py` — replace the `delete_expense(id)` stub: accept only
  `POST`, add the `session.get("user_id")` auth guard (redirect to
  `/login`), look up the expense with `get_expense_by_id` and
  `abort(404)` if it's missing or not owned by the current user, call
  `delete_expense`, and redirect to `/profile`
- `database/db.py` — add `delete_expense(expense_id, user_id)`
- `templates/profile.html` — add the per-row delete form/button and
  second empty header cell
- `static/css/profile.css` — widen `.transaction-row`'s grid to a 6th
  column for the delete button, add a `.transaction-delete-link`
  style matching `.transaction-edit-link`, update the mobile media
  query's column count to match
- `static/js/main.js` — add a submit-time `window.confirm(...)`
  guard on the delete forms (`event.preventDefault()` if the user
  cancels), scoped by a class/data attribute so it only affects
  delete forms

## Files to create
No new files.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic (the `DELETE`) belongs only in `database/db.py` — never
  build SQL strings in `app.py`
- Ownership must be enforced in the SQL itself
  (`WHERE id = ? AND user_id = ?`), not just checked in Python after
  an unscoped fetch
- A missing or not-owned expense id must `abort(404)`, per CLAUDE.md's
  rule to use `abort()` for HTTP errors — never a bare string return
- The delete action must only be reachable via `POST`, never `GET` —
  no link should trigger a delete on click without a form submission
- The confirmation prompt is implemented in vanilla JS in
  `static/js/main.js` only — no inline `onsubmit` JS in the template,
  no JS frameworks or npm packages
- A successful delete redirects to `/profile` so the removed expense
  is immediately reflected in the transaction list, stats, and
  category breakdown

## Definition of done
- [ ] Sending `POST /expenses/<id>/delete` without being logged in
      redirects to `/login`
- [ ] Sending `POST /expenses/<id>/delete` for an expense that
      doesn't exist returns HTTP 404
- [ ] Sending `POST /expenses/<id>/delete` for an expense owned by a
      different user returns HTTP 404 and the row is not deleted
- [ ] Sending `POST /expenses/<id>/delete` for your own expense
      deletes the row, redirects to `/profile`, and the expense no
      longer appears in the transaction list, stats, or category
      breakdown
- [ ] `GET /expenses/<id>/delete` is no longer a valid route (returns
      HTTP 404/405, not the old placeholder string)
- [ ] Clicking "Delete" on a transaction row in the browser shows a
      confirmation prompt before the request is sent; cancelling the
      prompt leaves the expense untouched
- [ ] The profile page shows a working "Delete" control on each
      transaction row alongside the existing "Edit" link
- [ ] App starts without errors on port 5001
