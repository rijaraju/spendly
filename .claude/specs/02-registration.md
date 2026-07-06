# Spec: Registration

## Overview
This step wires up real account creation for Spendly. The `GET /register`
route already renders `register.html`, but submitting the form does
nothing — there is no `POST /register` handler and no logic to persist a
new user. This step adds that handler: validate the submitted form data,
hash the password, insert a new row into the existing `users` table, and
either redirect to `/login` on success or re-render the form with an
error. It does not add session/login logic — that is a separate,
later step.

## Depends on
- Step 1 (Database setup) — requires `database/db.py` with a working
  `get_db()` / `init_db()` and the `users` table already in place.

## Routes
- `GET /register` — renders the registration form — public (already
  implemented, unchanged)
- `POST /register` — validates input, creates a new user, redirects to
  `/login` on success or re-renders `register.html` with an error —
  public

## Database changes
No schema changes. The `users` table (id, name, email, password_hash,
created_at) already exists per `database/db.py`. This step adds two
functions to `database/db.py`:
- `get_user_by_email(email)` — returns a user row or `None`, used to
  check for duplicate emails before insert
- `create_user(name, email, password_hash)` — inserts a new row into
  `users` using parameterized SQL and returns the new user's id

## Templates
- **Create:** none
- **Modify:** `templates/register.html` — change the form's
  `action="/register"` to `action="{{ url_for('register') }}"` (no
  other markup changes needed; the `{% if error %}` block already
  exists and will be used for validation failures)

## Files to change
- `app.py` — change `register()` to accept `GET` and `POST`; on `POST`,
  validate fields, call `get_user_by_email()` / `create_user()`, and
  redirect or re-render with an error
- `database/db.py` — add `get_user_by_email()` and `create_user()`
- `templates/register.html` — fix hardcoded form action to use
  `url_for()`

## Files to create
None

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (`generate_password_hash`)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Validate on the server even though the form has HTML5 `required`
  attributes (name non-empty, valid-looking email, password length
  >= 8)
- Duplicate email must fail gracefully (re-render form with
  `error` message), not raise an unhandled `IntegrityError`
- No session/cookie/login logic in this step — a successful
  registration redirects to `GET /login`, it does not log the user in

## Definition of done
- [ ] Submitting the register form with valid, unique details creates a
      row in `users` with a hashed (not plaintext) password
- [ ] After a successful registration, the browser is redirected to
      `/login`
- [ ] Submitting the form with an email that already exists
      (e.g. `demo@spendly.com`) re-renders `register.html` showing an
      error message, with no duplicate row inserted
- [ ] Submitting the form with a password under 8 characters
      re-renders `register.html` with an error and no row inserted
- [ ] `GET /register` still renders the form as before
- [ ] The form's `action` attribute is generated via `url_for()`, not
      hardcoded
- [ ] App starts without errors on port 5001
