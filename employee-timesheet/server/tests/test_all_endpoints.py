from datetime import date, timedelta

from helpers.constants import UserRole
from database.seed import seed_database
from helpers.date_helper import get_week_bounds
from models.project_model import Project
from models.user_model import User


def test_every_endpoint_smoke(client, db_session):
    """Seed demo accounts, capture role tokens, and exercise every API endpoint."""
    counts = seed_database(db_session)
    assert counts == {"users": 6, "projects": 3, "timesheets": 5, "approvals": 1}

    seeded_users = {
        user.email: user
        for user in db_session.query(User).all()
    }
    admin = seeded_users["admin@example.com"]
    pm = seeded_users["pm@example.com"]
    employee = seeded_users["emp@example.com"]
    seeded_project = db_session.query(Project).filter_by(project_code="PRJ-001").one()
    reassignment_project = (
        db_session.query(Project).filter_by(project_code="PRJ-002").one()
    )

    response = client.get("/")
    assert response.status_code == 200, response.text

    # Log in with seeded users and keep each role's tokens separate.
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "Password123!"},
    )
    assert admin_login.status_code == 200, admin_login.text
    admin_token = admin_login.json()["access_token"]
    admin_refresh_token = admin_login.json()["refresh_token"]

    pm_login = client.post(
        "/api/v1/auth/login",
        json={"email": pm.email, "password": "Password123!"},
    )
    assert pm_login.status_code == 200, pm_login.text
    pm_token = pm_login.json()["access_token"]

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": admin_refresh_token},
    )
    assert refreshed.status_code == 200, refreshed.text
    admin_token = refreshed.json()["access_token"]
    admin_refresh_token = refreshed.json()["refresh_token"]
    assert admin_token and admin_refresh_token
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    response = client.get("/api/v1/auth/profile", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert response.json()["id"] == admin.id

    employee_initial_login = client.post(
        "/api/v1/auth/login",
        json={"email": employee.email, "password": "Password123!"},
    )
    assert employee_initial_login.status_code == 200, employee_initial_login.text
    reset = client.post(
        "/api/v1/auth/reset-password",
        headers={
            "Authorization": f"Bearer {employee_initial_login.json()['access_token']}"
        },
        json={"email": employee.email, "new_password": "NewPassword123!"},
    )
    assert reset.status_code == 200, reset.text

    employee_login = client.post(
        "/api/v1/auth/login",
        json={"email": employee.email, "password": "NewPassword123!"},
    )
    assert employee_login.status_code == 200, employee_login.text
    employee_token = employee_login.json()["access_token"]

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    pm_headers = {"Authorization": f"Bearer {pm_token}"}
    employee_headers = {"Authorization": f"Bearer {employee_token}"}

    # User management: create a user, then list, get, update, deactivate, activate.
    available_projects = client.get(
        "/api/v1/projects/?is_active=true",
        headers=admin_headers,
    )
    assert available_projects.status_code == 200, available_projects.text
    assert {project["id"] for project in available_projects.json()} >= {
        seeded_project.id,
        reassignment_project.id,
    }

    created_user = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={
            "name": "Endpoint Test Employee",
            "email": "endpoint_emp@example.com",
            "password": "Password123!",
            "role": UserRole.EMPLOYEE.value,
            "project_id": seeded_project.id,
        },
    )
    assert created_user.status_code == 201, created_user.text
    user_id = created_user.json()["id"]
    assert created_user.json()["assignment"]["project_id"] == seeded_project.id

    response = client.get("/api/v1/users/", headers=admin_headers)
    assert response.status_code == 200, response.text
    response = client.get(f"/api/v1/users/{user_id}", headers=admin_headers)
    assert response.status_code == 200, response.text
    response = client.put(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={
            "name": "Endpoint Test Employee Renamed",
            "project_id": reassignment_project.id,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["assignment"]["project_id"] == reassignment_project.id
    assert response.json()["assignment"]["project_type"] == "Support"
    response = client.patch(f"/api/v1/users/{user_id}/deactivate", headers=admin_headers)
    assert response.status_code == 200, response.text
    response = client.patch(f"/api/v1/users/{user_id}/activate", headers=admin_headers)
    assert response.status_code == 200, response.text

    # Project management: use seeded PM and capture the ID of the new project.
    created_project = client.post(
        "/api/v1/projects/",
        headers=admin_headers,
        json={
            "project_name": "Endpoint Test Project",
            "project_code": "PRJ-ENDPOINT-TEST",
            "swon_won_number": "SWON-ENDPOINT-TEST",
            "project_manager_id": pm.id,
        },
    )
    assert created_project.status_code == 201, created_project.text
    project_id = created_project.json()["id"]

    response = client.get("/api/v1/projects/", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.get(f"/api/v1/projects/{project_id}", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.put(
        f"/api/v1/projects/{project_id}",
        headers=admin_headers,
        json={"description": "Updated endpoint test project"},
    )
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/projects/{seeded_project.id}/employees",
        headers=pm_headers,
    )
    assert response.status_code == 200, response.text
    response = client.patch(
        f"/api/v1/projects/{project_id}/deactivate",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text

    # Timesheets: create two entries, update/delete while DRAFT, then submit.
    week_start, _ = get_week_bounds(date.today())
    work_date = week_start + timedelta(days=2)
    temp_work_date = week_start + timedelta(days=3)
    created_timesheet = client.post(
        "/api/v1/timesheets/",
        headers=employee_headers,
        json={
            "project_id": seeded_project.id,
            "work_date": work_date.isoformat(),
            "swon_won_number": seeded_project.swon_won_number,
            "is_billable": True,
            "task": "Build endpoints",
            "worked_hours": 8.0,
        },
    )
    assert created_timesheet.status_code == 201, created_timesheet.text
    timesheet_id = created_timesheet.json()["id"]

    temp_timesheet = client.post(
        f"/api/v1/timesheets/daily?work_date={temp_work_date.isoformat()}",
        headers=employee_headers,
        json={"worked_hours": 2.0},
    )
    assert temp_timesheet.status_code == 201, temp_timesheet.text
    assert temp_timesheet.json()["project_id"] == seeded_project.id
    assert temp_timesheet.json()["project_type"] == "Development"
    assert temp_timesheet.json()["project_manager_name"] == pm.name
    assert temp_timesheet.json()["task"] == "Daily effort"
    temp_timesheet_id = temp_timesheet.json()["id"]

    response = client.get(
        f"/api/v1/timesheets/?start_date={week_start.isoformat()}&end_date={(week_start + timedelta(days=6)).isoformat()}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/timesheets/weekly?week_start={week_start.isoformat()}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/timesheets/monthly?year={work_date.year}&month={work_date.month}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get(f"/api/v1/timesheets/{timesheet_id}", headers=employee_headers)
    assert response.status_code == 200, response.text
    response = client.put(
        f"/api/v1/timesheets/{timesheet_id}",
        headers=employee_headers,
        json={"task": "Build and test endpoints"},
    )
    assert response.status_code == 200, response.text
    response = client.delete(
        f"/api/v1/timesheets/{temp_timesheet_id}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text

    submitted = client.post(
        "/api/v1/timesheets/submit-week",
        headers=employee_headers,
        json={"week_start": week_start.isoformat()},
    )
    assert submitted.status_code == 200, submitted.text
    response = client.get("/api/v1/timesheets/history", headers=employee_headers)
    assert response.status_code == 200, response.text

    # Approval lifecycle: submit, reject, edit, resubmit, approve, inspect history.
    response = client.get("/api/v1/approvals/pending", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.get(f"/api/v1/approvals/{timesheet_id}", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.post(
        f"/api/v1/approvals/{timesheet_id}/reject",
        headers=pm_headers,
        json={"comments": "Please add ticket details"},
    )
    assert response.status_code == 200, response.text
    response = client.put(
        f"/api/v1/timesheets/{timesheet_id}",
        headers=employee_headers,
        json={"task": "TICKET-1: Build and test endpoints"},
    )
    assert response.status_code == 200, response.text
    response = client.post(
        "/api/v1/timesheets/submit-week",
        headers=employee_headers,
        json={"week_start": week_start.isoformat()},
    )
    assert response.status_code == 200, response.text
    response = client.post(
        f"/api/v1/approvals/{timesheet_id}/approve",
        headers=pm_headers,
        json={"comments": "Approved"},
    )
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/approvals/{timesheet_id}/history",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text

    # Reports: employee, manager, and admin roles.
    response = client.get(
        f"/api/v1/reports/employee/weekly?week_start={week_start.isoformat()}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/reports/employee/monthly?year={work_date.year}&month={work_date.month}",
        headers=employee_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get("/api/v1/reports/manager/project-summary", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.get("/api/v1/reports/manager/pending-approvals", headers=pm_headers)
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/reports/manager/missing-timesheets?week_start={week_start.isoformat()}",
        headers=pm_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get("/api/v1/reports/admin/overview", headers=admin_headers)
    assert response.status_code == 200, response.text
    response = client.get(
        f"/api/v1/reports/admin/missing-timesheets?week_start={week_start.isoformat()}",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    response = client.get("/api/v1/reports/admin/pending-approvals", headers=admin_headers)
    assert response.status_code == 200, response.text

    # Logout last, after all requests that use this token.
    response = client.post("/api/v1/auth/logout", headers=admin_headers)
    assert response.status_code == 200, response.text


def test_seeded_accounts_are_ready_for_api_testing(client, db_session):
    counts = seed_database(db_session)
    assert counts == {"users": 6, "projects": 3, "timesheets": 5, "approvals": 1}

    seeded_accounts = (
        ("admin@example.com", UserRole.ADMIN.value),
        ("pm@example.com", UserRole.PROJECT_MANAGER.value),
        ("emp@example.com", UserRole.EMPLOYEE.value),
        ("emp2@example.com", UserRole.EMPLOYEE.value),
        ("pm2@example.com", UserRole.PROJECT_MANAGER.value),
        ("emp3@example.com", UserRole.EMPLOYEE.value),
    )
    tokens = {}
    for email, role in seeded_accounts:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Password123!"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["user"]["role"] == role
        tokens[email] = response.json()["access_token"]
        if email == "emp@example.com":
            employee_access_token = response.json()["access_token"]
            assert response.json()["user"]["assignment"]["project_type"] == "Development"
            assert response.json()["user"]["assignment"]["swon_won_number"] == "SWON-1001"
            assert (
                response.json()["user"]["assignment"]["project_manager_name"]
                == "Priya Manager"
            )
        if email == "emp3@example.com":
            assignment = response.json()["user"]["assignment"]
            assert assignment["project_name"] == "Quality Assurance"
            assert assignment["project_type"] == "Testing"
            assert assignment["swon_won_number"] == "WON-3003"
            assert assignment["project_manager_name"] == "Daniel Manager"

    pending_for_second_manager = client.get(
        "/api/v1/approvals/pending",
        headers={"Authorization": f"Bearer {tokens['pm2@example.com']}"},
    )
    assert pending_for_second_manager.status_code == 200
    assert any(
        entry["employee_name"] == "Maya Tester"
        and entry["project_name"] == "Quality Assurance"
        for entry in pending_for_second_manager.json()
    )

    reset = client.post(
        "/api/v1/auth/reset-password",
        headers={"Authorization": f"Bearer {employee_access_token}"},
        json={"email": "emp@example.com", "new_password": "NewPassword123!"},
    )
    assert reset.status_code == 200, reset.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "emp@example.com", "password": "NewPassword123!"},
    )
    assert login.status_code == 200, login.text
