from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from api_client import ApiClient

CLIENT_DIR = Path(__file__).resolve().parents[1]
_BROWSER_STORAGE = {}


class FakeLocalStorage:
    def __init__(self, key="storage_init"):
        self.items = _BROWSER_STORAGE
        self.storedItems = self.items

    def getItem(self, item_key):
        return self.items.get(item_key)

    def setItem(self, item_key, item_value, key="set"):
        self.items[item_key] = item_value

    def eraseItem(self, item_key, key="eraseItem", default=None):
        self.items.pop(item_key, None)


@pytest.fixture(autouse=True)
def fake_browser_storage(monkeypatch):
    _BROWSER_STORAGE.clear()
    monkeypatch.setattr("streamlit_local_storage.LocalStorage", FakeLocalStorage)


def _authenticated_app(role: str, email: str = "user@example.com") -> AppTest:
    app = AppTest.from_file(str(CLIENT_DIR / "app.py"))
    app.session_state["user"] = {
        "id": 4,
        "name": "Example User",
        "email": email,
        "role": role,
    }
    app.session_state["access_token"] = "test-access-token"
    app.session_state["refresh_token"] = "test-refresh-token"
    app.session_state["authenticated_api_base_url"] = (
        "http://127.0.0.1:8000/api/v1"
    )
    app.session_state["active_page"] = "Set new password"
    return app


def test_login_is_the_initial_screen_without_sidebar_configuration():
    app = AppTest.from_file(str(CLIENT_DIR / "app.py")).run()

    assert not app.exception
    assert [header.value for header in app.header] == ["Login"]
    assert [field.label for field in app.text_input] == ["Email", "Password"]
    assert not app.warning
    assert not app.sidebar.text_input


def test_set_password_uses_the_authenticated_account_identity():
    app = _authenticated_app("EMPLOYEE", email="employee@example.com").run()

    assert not app.exception
    assert [header.value for header in app.header] == ["Set a new password"]
    assert [field.label for field in app.text_input] == [
        "New password",
        "Confirm new password",
    ]
    assert any("employee@example.com" in caption.value for caption in app.caption)
    assert not app.warning


def test_profile_shows_account_and_assignment_details_without_tokens(monkeypatch):
    profile = {
        "id": 4,
        "name": "Example Employee",
        "email": "employee@example.com",
        "role": "EMPLOYEE",
        "is_active": True,
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-02T00:00:00",
        "assignment": {
            "project_id": 12,
            "project_name": "Example Project",
            "project_code": "EX-12",
            "project_type": "Development",
            "swon_won_number": "SWON-12",
            "project_manager_id": 3,
            "project_manager_name": "Example Manager",
        },
        "access_token": "must-not-be-rendered",
        "refresh_token": "must-not-be-rendered",
    }

    def fake_request(self, method, path, **kwargs):
        assert method == "GET"
        assert path == "auth/profile"
        return profile

    monkeypatch.setattr(ApiClient, "request", fake_request)
    app = _authenticated_app("EMPLOYEE")
    app.session_state["active_page"] = "Profile"
    app.run()

    assert not app.exception
    displayed_text = "\n".join(element.value for element in app.markdown)
    assert "employee@example.com" in displayed_text
    assert "Example Project" in displayed_text
    assert "SWON-12" in displayed_text
    assert "Example Manager" in displayed_text
    assert "must-not-be-rendered" not in displayed_text


def test_reload_restores_login_and_selected_page_with_rotated_refresh_token(
    monkeypatch,
):
    profile = {
        "id": 4,
        "name": "Example Employee",
        "email": "employee@example.com",
        "role": "EMPLOYEE",
        "is_active": True,
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-02T00:00:00",
        "assignment": None,
    }
    _BROWSER_STORAGE["employee_timesheet_refresh_token"] = "old-refresh-token"

    def fake_request(self, method, path, **kwargs):
        if (method, path) == ("POST", "auth/refresh"):
            assert kwargs["authenticated"] is False
            assert kwargs["json"] == {"refresh_token": "old-refresh-token"}
            return {
                "access_token": "new-access-token",
                "refresh_token": "rotated-refresh-token",
                "user": profile,
            }
        if (method, path) == ("GET", "auth/profile"):
            return profile
        raise AssertionError(f"Unexpected API request: {method} {path}")

    monkeypatch.setattr(ApiClient, "request", fake_request)
    app = AppTest.from_file(str(CLIENT_DIR / "app.py"))
    app.query_params["page"] = "Profile"
    app.run()

    assert not app.exception
    assert app.session_state["user"]["email"] == "employee@example.com"
    assert app.session_state["active_page"] == "Profile"
    assert app.query_params["page"] == "Profile"
    assert (
        _BROWSER_STORAGE["employee_timesheet_refresh_token"]
        == "rotated-refresh-token"
    )
    assert "Profile" in [header.value for header in app.header]


def test_admin_employee_creation_submits_selected_project(monkeypatch):
    project = {
        "id": 12,
        "project_name": "Example Project",
        "project_code": "EX-12",
        "swon_won_number": "SWON-12",
        "project_type": "Testing",
        "project_manager_id": 3,
        "project_manager_name": "Example Manager",
        "is_active": True,
    }
    create_payloads = []

    def fake_request(self, method, path, **kwargs):
        if (method, path) == ("GET", "users/"):
            return []
        if (method, path) == ("GET", "projects/"):
            assert kwargs["params"]["is_active"] is True
            return [project]
        if (method, path) == ("POST", "users/"):
            create_payloads.append(kwargs["json"])
            return {"id": 20, "name": kwargs["json"]["name"]}
        raise AssertionError(f"Unexpected API request: {method} {path}")

    monkeypatch.setattr(ApiClient, "request", fake_request)
    app = _authenticated_app("ADMIN")
    app.session_state["active_page"] = "Users"
    app.session_state["admin_user_section"] = "Create User"
    app.run()

    assert not app.exception
    assert any(
        widget.label == "Project assignment (required for employees)"
        for widget in app.selectbox
    )
    app.text_input[0].set_value("New Employee")
    app.text_input[1].set_value("new.employee@example.com")
    app.text_input[2].set_value("Password123!")
    next(button for button in app.button if button.label == "Create user").click()
    app.run()

    assert not app.exception
    assert create_payloads == [
        {
            "name": "New Employee",
            "email": "new.employee@example.com",
            "password": "Password123!",
            "role": "EMPLOYEE",
            "project_id": 12,
        }
    ]


def test_admin_update_submits_reassigned_project(monkeypatch):
    projects = [
        {
            "id": 12,
            "project_name": "Current Project",
            "project_code": "EX-12",
            "swon_won_number": "SWON-12",
            "project_type": "Testing",
            "project_manager_id": 3,
            "project_manager_name": "Example Manager",
            "is_active": True,
        },
        {
            "id": 13,
            "project_name": "New Project",
            "project_code": "EX-13",
            "swon_won_number": "SWON-13",
            "project_type": "Development",
            "project_manager_id": 5,
            "project_manager_name": "Second Manager",
            "is_active": True,
        },
    ]
    user = {
        "id": 8,
        "name": "Assigned Employee",
        "email": "employee@example.com",
        "role": "EMPLOYEE",
        "is_active": True,
        "assignment": {
            "project_id": 12,
            "project_name": "Current Project",
            "project_type": "Testing",
            "swon_won_number": "SWON-12",
            "project_manager_name": "Example Manager",
        },
    }
    update_payloads = []

    def fake_request(self, method, path, **kwargs):
        if (method, path) == ("GET", "users/"):
            return [user]
        if (method, path) == ("GET", "projects/"):
            return projects
        if (method, path) == ("PUT", "users/8"):
            update_payloads.append(kwargs["json"])
            return {"id": 8, "name": kwargs["json"]["name"]}
        raise AssertionError(f"Unexpected API request: {method} {path}")

    monkeypatch.setattr(ApiClient, "request", fake_request)
    app = _authenticated_app("ADMIN")
    app.session_state["active_page"] = "Users"
    app.session_state["admin_user_section"] = "Update / Status"
    app.run()

    project_selector = next(
        widget
        for widget in app.selectbox
        if widget.label == "Project assignment (required for employees)"
    )
    project_selector.select(
        "New Project · Development · SWON/WON SWON-13 · Second Manager (#13)"
    )
    next(button for button in app.button if button.label == "Save user").click()
    app.run()

    assert not app.exception
    assert update_payloads == [
        {
            "name": "Assigned Employee",
            "email": "employee@example.com",
            "role": "EMPLOYEE",
            "is_active": True,
            "project_id": 13,
        }
    ]
    assert app.session_state["admin_user_section"] == "Update / Status"


def test_employee_daily_form_posts_hours_without_project_selection(monkeypatch):
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    project = {
        "id": 12,
        "project_name": "Example Project",
        "project_code": "EX-12",
        "swon_won_number": "SWON-12",
        "project_type": "Testing",
        "project_manager_id": 3,
        "project_manager_name": "Example Manager",
        "is_active": True,
    }
    daily_payloads = []

    def fake_request(self, method, path, **kwargs):
        if (method, path) == ("GET", "timesheets/monthly"):
            return {"entries": [], "total_hours": 0.0}
        if (method, path) == ("GET", "projects/"):
            return [project]
        if (method, path) == ("GET", "timesheets/weekly"):
            return {
                "entries": [],
                "total_hours": 0.0,
                "week_start": monday.isoformat(),
                "week_end": (monday + timedelta(days=6)).isoformat(),
            }
        if (method, path) == ("POST", "timesheets/daily"):
            daily_payloads.append((kwargs.get("params"), kwargs["json"]))
            return {"id": 30}
        raise AssertionError(f"Unexpected API request: {method} {path}")

    monkeypatch.setattr(ApiClient, "request", fake_request)
    app = _authenticated_app("EMPLOYEE")
    app.session_state["active_page"] = "Dashboard"
    app.run()

    assert not app.exception
    assert [field.label for field in app.text_input] == ["Hours for this day"]
    assert not any(field.label == "Project" for field in app.selectbox)
    app.text_input[0].set_value("7.5")
    next(button for button in app.button if button.label == "Save hours").click()
    app.run()

    assert not app.exception
    assert daily_payloads == [
        ({"work_date": today.isoformat()}, {"worked_hours": 7.5})
    ]


@pytest.mark.parametrize(
    ("role", "expected_pages"),
    [
        ("EMPLOYEE", ["Dashboard", "History", "Set new password", "Profile"]),
        (
            "PROJECT_MANAGER",
            [
                "Dashboard",
                "My Timesheet",
                "Projects & Team",
                "Project Reports",
                "Set new password",
                "Profile",
            ],
        ),
        (
            "ADMIN",
            [
                "Users",
                "Projects",
                "Missing Timesheets",
                "Pending Approvals",
                "Set new password",
                "Profile",
            ],
        ),
    ],
)
def test_hamburger_navigation_is_scoped_to_the_signed_in_role(role, expected_pages):
    app = _authenticated_app(role).run()

    assert not app.exception
    assert app.radio[0].options == expected_pages
