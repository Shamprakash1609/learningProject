# Streamlit Frontend Guide

This guide explains how the Employee Timesheet frontend is structured, how it
uses Streamlit, and how it communicates with the FastAPI backend. It describes
the current implementation in this folder; the backend remains the source of
truth for data and authorization.

## 1. Architecture at a glance

The client is a Python Streamlit application. Streamlit runs the Python code on
the server whenever a user interacts with a widget. The frontend calls the
backend over HTTP through one shared API client; it does not connect to the
database or implement business data storage itself.

```text
Browser
  │  Streamlit UI events and rendered page
  ▼
Streamlit process (client/app.py)
  ├── Streamlit session state: current user, tokens, selected page/date
  ├── ApiClient (client/api_client.py)
  │     └── HTTP requests with optional Bearer access token
  └── Role-specific screen functions (client/screens/)
          │
          ▼
      FastAPI /api/v1
          └── Authentication, authorization, validation, and persistence
```

The principal files are:

| File | Responsibility |
| --- | --- |
| `app.py` | Loads configuration, initializes Streamlit and browser storage, restores sessions, selects role-specific pages, renders navigation, and handles logout. |
| `api_client.py` | Builds API requests, attaches access tokens, handles API/network errors, refreshes expired access tokens, and clears authentication state. |
| `screens/authentication.py` | Login and signed-in password-change forms. |
| `screens/employee.py` | Employee calendar, daily effort entry/editing, weekly submission, and timesheet history. |
| `screens/manager.py` | Manager approval queue, project/team pages, reports, and manager timesheets. |
| `screens/admin.py` | User and project management, missing-timesheet reporting, and organization-wide approval visibility. |
| `screens/profile.py` | Loads and displays the current user's account and assignment details. |
| `screens/common.py` | Shared API error display, tabular output, project lookup, metrics, and timesheet business-rule helpers. |

## 2. Starting and configuring the client

Run the backend separately from the `server/` directory. From this `client/`
directory, install the client requirements and start Streamlit:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

The client normally opens at `http://localhost:8501`. It uses
`http://127.0.0.1:8000/api/v1` as its default API base URL.

To use a different backend, copy `.env.example` to `.env` and set
`EMPLOYEE_TIMESHEET_API_URL`, including the API version prefix, for example:

```dotenv
EMPLOYEE_TIMESHEET_API_URL=http://127.0.0.1:8000/api/v1
```

`app.py` loads `.env` from the client directory using `python-dotenv`. The
environment variable takes precedence over the built-in default. `ApiClient`
validates that the configured URL begins with `http://` or `https://`.
Keep `.env` local; use `.env.example` to share a safe configuration template.

## 3. Streamlit features and application lifecycle

### Page setup

`app.py` calls `st.set_page_config` once, setting the page title and icon, using
a wide layout, and collapsing Streamlit's built-in sidebar. The application
uses `st.title` for the Timesheet heading. Navigation is an in-page hamburger
popover rather than Streamlit's multipage navigation or a sidebar.

### Functions render the pages

Each screen is a normal Python function that receives the shared `ApiClient`
and, where needed, the signed-in user. `app.py` chooses the function according
to the user's role and the selected menu item. This keeps page rendering and
the cross-cutting authentication/navigation lifecycle separate.

The app is currently a single Streamlit entry point, not a set of Streamlit
`pages/` files. The page choices are defined in `app.py`:

- **EMPLOYEE:** Dashboard and History.
- **PROJECT_MANAGER:** Dashboard, My Timesheet, Projects & Team, and Project
  Reports.
- **ADMIN:** Users, Projects, Missing Timesheets, and Pending Approvals.
- **All signed-in roles:** Set new password and Profile.

The Manager Dashboard contains the pending-approval queue directly. There is
not a separate manager navigation item for that queue.

### Widgets and forms

The screens use Streamlit widgets according to the interaction:

- `st.form`, `st.text_input`, `st.selectbox`, `st.checkbox`, `st.text_area`,
  and `st.form_submit_button` group data entry and send it only when the user
  submits the form.
- `st.button` handles immediate actions such as changing the calendar month,
  selecting a day, logout, activation/deactivation, and approval actions.
- `st.columns` lays out the calendar week, navigation, and summary metrics.
- `st.popover` and `st.radio` provide the hamburger navigation.
- `st.tabs` separates project list, creation, and update functions.
- `st.expander` hides less frequent draft-editing controls until needed.
- `st.metric`, `st.dataframe`, `st.json`, and `st.write` present API data.
- `st.caption`, `st.info`, `st.success`, `st.warning`, and `st.error` provide
  context and feedback.

The app uses explicit session-state values for important UI state. For
example, `active_page` tracks the selected page, `calendar_month` and
`selected_work_date` track calendar navigation, and short-lived notice values
carry success messages across a rerun.

### Reruns and persistence

Streamlit reruns the script from top to bottom after widget interactions.
`st.session_state` preserves state for the current Streamlit browser session;
it is used for the user profile, access and refresh tokens, active page,
calendar selection, and notices. After an action that changes data, the screens
call `st.rerun()` so the page reloads its data from the API and shows the
updated state.

The selected page is also copied to the URL query parameter `page`. On a
rerun/reload, `app.py` restores that page only if it is still available to the
current role. Calendar selection and other transient widgets are session state,
not URL state.

There is no general-purpose API response cache in the frontend. Screens
typically request current data while rendering so they can reflect changes
after a successful mutation. On slow connections this can mean multiple API
requests during a page render; this favors fresh data over stale cached data.

## 4. API communication

### Shared `ApiClient`

Screens call `ApiClient.request(method, path, ...)` rather than constructing
HTTP requests themselves. The client:

1. Joins the relative endpoint path to the configured API base URL.
2. Sends JSON and query parameters when supplied.
3. Adds `Authorization: Bearer <access_token>` for authenticated requests.
4. Uses a 15-second request timeout.
5. Converts connection failures and unsuccessful HTTP responses into
   `ApiError`, including the HTTP status code when available.
6. Returns parsed JSON for successful responses, and `None` for HTTP 204.

The shared `api_call` helper in `screens/common.py` is used by most workflow
screens. It displays `ApiError` through Streamlit and returns `None` on failure;
pages check for `None` before rendering or continuing a workflow. Login,
profile, and session operations call `ApiClient` directly where they need
specialized handling. The top-level page dispatcher also displays API errors
that escape from a page.

The browser does not call FastAPI directly: Python makes HTTP requests from the
Streamlit server process. Consequently, this local frontend-to-backend setup
does not require browser CORS configuration.

### Authentication, authorization headers, and refresh

The login form in `screens/authentication.py` sends an unauthenticated
`POST auth/login` request with the email and password. On success, the
access token, refresh token, user object, and API base URL are placed in
`st.session_state`. The access token is not rendered in the UI.

For normal protected requests, `ApiClient` adds the access token as a Bearer
token. If a protected request returns HTTP 401, it attempts one
`POST auth/refresh` using the refresh token. When refresh succeeds, the new
token pair and user data replace the old values, then the original request is
retried once. If refresh fails or the retry is still unauthorized, the client
clears authentication and asks the user to sign in again.

The refresh token is also persisted in browser local storage through the
`streamlit-local-storage` component. On a browser reload, `app.py` reads it and
attempts to restore the session using `auth/refresh`. A successful refresh
updates Streamlit session state; an expired/revoked token is cleared and the
login screen is shown. Logout calls `auth/logout`, clears in-memory
authentication, schedules removal of the local-storage value, clears page
query parameters, and reruns the app. A password change also clears the
persisted refresh token and requires a fresh login.

**Security note:** browser local storage is accessible to JavaScript running
on that browser origin. Use trusted devices, protect the application against
cross-site scripting, and use HTTPS outside local development. The client
controls which navigation items are shown, but it does not grant API
permissions: FastAPI authentication and role checks must enforce access on
every protected endpoint.

## 5. Role workflows and API usage

The endpoint paths below are relative to `/api/v1`. The backend's API
documentation in `../server/apidocs.txt` is the authoritative reference for
request schemas, response schemas, and permissions.

### Authentication and shared profile

- Login: `POST auth/login`
- Restore/refresh a session: `POST auth/refresh`
- Logout: `POST auth/logout`
- Load the current profile: `GET auth/profile`
- Set a new password for the signed-in account: `POST auth/reset-password`

The password form uses the signed-in user's email and asks for a new password
and confirmation. It is an authenticated account password-change flow in this
UI; it does not implement email delivery or a forgotten-password verification
process.

### Employee timesheets

The employee Dashboard displays the month, weekly calendar grid (Monday to
Sunday), recorded daily hours, and status markers. Month navigation and day
selection are maintained in session state. The API supplies the underlying
timesheet records and monthly total.

Main requests:

- `GET timesheets/monthly?year=...&month=...` loads calendar entries.
- `GET projects/?limit=500&is_active=true` loads active project details.
- `POST timesheets/daily?work_date=YYYY-MM-DD` records an employee's daily
  hours against the assigned project. The employee enters hours; project,
  project type, SWON/WON number, and manager are shown from the assignment.
- `GET timesheets/weekly?week_start=YYYY-MM-DD` loads the selected week's
  entries and total.
- `POST timesheets/submit-week` submits eligible draft/rejected entries for the
  selected week.
- `PUT timesheets/{id}` updates an editable entry; `DELETE timesheets/{id}`
  deletes a draft entry.
- `GET timesheets/history` loads history; `GET approvals/{id}/history` loads
  the selected entry's approval history.

The UI validates positive hours, a 24-hour daily cap, and the 84-hour weekly
cap before submission. The backend performs its own validation and remains
authoritative. Only draft or rejected entries are eligible for editing or
resubmission in the UI.

A Project Manager can also use My Timesheet. That view reuses the employee
calendar renderer, while its project list is restricted in the UI to projects
managed by the signed-in manager.

### Project Manager

The Manager Dashboard presents pending approval, missing submission, and team
hour metrics, then renders the pending queue.

Main requests:

- `GET reports/manager/pending-approvals` and
  `GET reports/manager/project-summary` load dashboard metrics.
- `GET reports/manager/missing-timesheets?week_start=...` loads the week's
  missing submissions.
- `GET approvals/pending` loads submitted entries assigned to the manager.
- `GET approvals/{id}` loads details and prior approval actions.
- `GET users/{employee_id}` and `GET projects/{project_id}` load the selected
  employee and project details.
- `POST approvals/{id}/approve` approves an entry.
- `POST approvals/{id}/reject` rejects an entry; the UI requires a comment.
- Project/team screens use `GET projects/`, `GET projects/{id}`, and
  `GET projects/{id}/employees`.
- Reports use `GET reports/manager/project-summary` and
  `GET reports/manager/pending-approvals`, optionally with a project filter.

The menu is role-specific, and managed projects are filtered for display.
Those are usability measures, not security boundaries. The backend must
validate that the manager is assigned to the project before returning or
changing approval records.

### Admin

Admin pages cover user management, project management, organization missing
timesheets, and organization pending approvals.

Main requests:

- Users: `GET users/`, `POST users/`, `PUT users/{id}`,
  `PATCH users/{id}/activate`, and `PATCH users/{id}/deactivate`.
- Projects: `GET projects/`, `POST projects/`, `PUT projects/{id}`,
  `PATCH projects/{id}/deactivate`, and `GET projects/{id}/employees`.
- Reports: `GET reports/admin/missing-timesheets` and
  `GET reports/admin/pending-approvals`.
- Approval inspection: `GET approvals/{id}`.

When creating or editing users, the UI loads active projects and lets the
administrator choose a project for an employee. The assignment's project type,
SWON/WON number, and manager are displayed from the selected project; these
details are not typed separately into the employee form. The project form
selects an active project manager. Admin can inspect pending approvals and
approval history, but the client does not provide Admin approve/reject buttons.

## 6. Errors and user feedback

An API error is surfaced with its status code and backend detail where
available. Network errors state that the API could not be reached and include
the configured API URL. Forms also validate values that are useful to check
before a request—for example, password confirmation, numeric hours, required
rejection comments, and required employee project assignment.

The frontend checks that API responses have expected broad shapes in a few
shared flows (for example, the active-project list). Detailed validation,
authentication, role authorization, and data integrity must still be handled
by the FastAPI backend.

## 7. Tests

Install the optional test requirements and run the client tests from this
directory:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

The tests cover API-client request/auth behavior, authentication UI behavior,
and shared timesheet business rules. They do not replace backend API or
end-to-end testing against a running database.

## 8. Design boundaries

- **Streamlit is the presentation layer.** It renders forms and data but does
  not connect to SQLAlchemy or own database records.
- **`ApiClient` is the HTTP boundary.** Authentication headers, token refresh,
  timeout, and response errors are centralized there.
- **Screen modules own page workflows.** They decide which API calls support
  a page and how results are presented.
- **`screens/common.py` owns reusable UI helpers and local input checks.**
- **FastAPI is authoritative.** Hiding a page or filtering a list in the
  client is not a substitute for backend role-based access control.
- **No separate frontend JavaScript application is required.** Streamlit
  executes the Python UI server-side and sends the rendered interface and
  interaction updates to the browser.
