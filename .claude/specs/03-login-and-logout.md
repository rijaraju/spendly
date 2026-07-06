# Spec: Login and Logout

## Overview
Registration (Step 2) can now create real user accounts, but there is no
way to actually sign in as one — `GET /login` only renders the form, and
`GET /logout` is still the Step 3 placeholder string. This step wires up
real authentication: `POST /login` verifies credentials against the
`users` table and starts a session, and `GET /logout` ends it. This is
the first step to introduce Flask's `session`, so it also adds the
minimal app-level session configuration (a `secret_key`) required for
sessions to work at all. Route-level access control (e.g. requiring
login for `/profile` or `/expenses/*`) is out of scope — those routes
remain stubs until their own steps.

## Depends on
- Step 1 (Database setup) — `users` table with `password_hash`.
- Step 2 (Registration) — accounts must exist to log into; reuses
  `get_user_by_email()` from `database/db.py`.

## Routes
- `GET /login` — renders the sign-in form — public (already implemented,
  unchanged)
- `POST /login` — verifies email/password, starts a session, redirects
  to `/profile` on success or re-renders `login.html` with an error —
  public
- `GET /logout` — clears the session, redirects to `/login` — logged-in
  (safe to call even with no active session; it will simply have
  nothing to clear)

## Database changes
No schema changes. This step only reads existing rows via the existing
`get_user_by_email(email)` (added in Step 2) — no new functions needed
in `database/db.py`.

## Templates
- **Create:** none
- **Modify:** `templates/login.html` — change the form's
  `action="/login"` to `action="{{ url_for('login') }}"` (the existing
  `{% if error %}` block is reused as-is for invalid-credential errors)

## Files to change
- `app.py`:
  - Set `app.secret_key` so `session` can be used (required for Flask
    sessions; use a hardcoded dev value since there is no existing
    config/env-var system in this project — do not add one for this
    step)
  - Change `login()` to accept `GET` and `POST`
  - Change `logout()` from its placeholder string return to clear the
    session and redirect to `/login`
  - Import `check_password_hash` from `werkzeug.security`, and `session`
    from `flask`
- `templates/login.html` — fix hardcoded form action

## Files to create
None

## New dependencies
No new dependencies. `flask.session` and
`werkzeug.security.check_password_hash` are already available.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (verify with `check_password_hash`,
  never compare plaintext)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- On failed login (unknown email OR wrong password), show one generic
  error — `"Invalid email or password."` — never reveal which field was
  wrong
- `GET /logout` must not error if there is no active session — clear it
  defensively (e.g. `session.pop("user_id", None)`) rather than
  assuming a key exists
- Do not add a `login_required` decorator or protect `/profile` or
  `/expenses/*` in this step — that belongs to the steps that implement
  those pages

## Definition of done
- [ ] Submitting `/login` with the seeded demo user's credentials
      (`demo@spendly.com` / `demo123`) redirects to `/profile`
- [ ] After a successful login, the session contains the user's id
      (verifiable by hitting `/logout` and confirming a second visit to
      a session-dependent check — or by inspecting the `session` cookie
      set in the response)
- [ ] Submitting `/login` with a correct email but wrong password
      re-renders `login.html` with `"Invalid email or password."` and no
      session is created
- [ ] Submitting `/login` with an email that doesn't exist re-renders
      `login.html` with the same `"Invalid email or password."` message
- [ ] Visiting `/logout` after logging in redirects to `/login` and
      clears the session (a subsequent request no longer carries a
      valid session cookie)
- [ ] Visiting `/logout` with no active session does not error —
      redirects to `/login` cleanly
- [ ] `GET /login` still renders the form as before
- [ ] The login form's `action` attribute is generated via `url_for()`,
      not hardcoded
- [ ] App starts without errors on port 5001
