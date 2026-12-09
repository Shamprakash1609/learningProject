EMPLOYEE TIMESHEET STREAMLIT CLIENT
==================================

This folder contains the Streamlit frontend for the FastAPI backend in ../server.
The client uses the existing /api/v1 endpoints; it does not connect directly to
the database.

FRONTEND FLOW
-------------
The first screen is the login form. After login, role-based navigation appears
in the hamburger menu. Employees get a monthly calendar, a daily hours form
populated from active project data, and a weekly submit action. Project managers
land on their approval queue, where they can inspect employee/project details
and approve or reject submitted entries.

START THE BACKEND
-----------------
Open a terminal in employee-timesheet/server, activate the backend virtual
environment, install its requirements if needed, then run:

    uvicorn main:app --reload

Keep the backend running. The API docs are available at:

    http://127.0.0.1:8000/docs

START THE CLIENT
----------------
Open another terminal in employee-timesheet/client, create and activate a
virtual environment, install the client requirements, and run:

macOS:
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    streamlit run app.py

Windows PowerShell:
    py -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    streamlit run app.py

Open the local Streamlit URL printed by the command (normally
http://localhost:8501). The default backend API URL is
http://127.0.0.1:8000/api/v1. To configure another API URL, copy
`.env.example` to `.env` and update `EMPLOYEE_TIMESHEET_API_URL`:

    EMPLOYEE_TIMESHEET_API_URL=http://127.0.0.1:8000/api/v1

AUTHORIZATION AND SCOPE
-----------------------
Login tokens are held in Streamlit's per-session state, sent as Bearer
Authorization headers, and never displayed in the UI. When a protected request
returns 401, the client attempts one refresh-token rotation and retries once.
The rotating refresh token is stored in browser local storage to restore the
session after a browser reload; the selected page is kept in the URL. Browser
local storage is readable by JavaScript, so use only on trusted devices and use
HTTPS outside local development. Logout and password changes clear the stored
refresh token.
The hamburger menu only shows pages for the signed-in user's role. Backend
permissions remain authoritative; the UI is not a replacement for API authorization.
The Profile page loads the signed-in account details from the authenticated
profile endpoint and does not display access or refresh tokens.

The client follows the documented timesheet workflow: only draft/rejected
entries are offered for weekly submission, daily totals are capped at 24 hours,
and submission is blocked when the week exceeds 84 total hours. Project
managers see projects assigned to them, and only the assigned manager can
approve/reject another user's submitted entry.

After signing in with the credentials provided by an administrator, users can
choose "Set new password" from the menu. The form uses the signed-in account
and asks only for the new password and its confirmation.

The Streamlit process calls the API server-side, so browser CORS settings are
not required for this local client.

RUN CLIENT TESTS
----------------
Install the optional test dependency and run the focused client tests:

    python -m pip install -r requirements-dev.txt
    python -m pytest -q tests
