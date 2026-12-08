from helpers.constants import UserRole
from database.seed import seed_database
from tests.conftest import create_test_user


def test_every_endpoint_smoke(client, db_session):
    """Exercise every single REST endpoint end-to-end."""
    # Seed initial Admin
    admin = create_test_user(db_session, name="Admin", email="all_admin@example.com", role=UserRole.ADMIN)

    # 1. Health
    assert client.get("/").status_code == 200

    # 2. Auth: login, profile, refresh
    adm_login = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "Password123!"},
    )
    assert adm_login.status_code == 200
    adm_tok = adm_login.json()["access_token"]
    adm_ref = adm_login.json()["refresh_token"]
    adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

    assert client.get("/api/v1/auth/profile", headers=adm_hdr).status_code == 200

    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": adm_ref})
    assert ref_resp.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {ref_resp.json()['access_token']}"}

    # 3. Users: create PM & Employee, list, get, update, deactivate, activate
    pm = client.post(
        "/api/v1/users/",
        headers=adm_hdr,
        json={"name": "PM", "email": "all_pm@example.com", "password": "Password123!", "role": "PROJECT_MANAGER"},
    )
    assert pm.status_code == 201
    pm_id = pm.json()["id"]

    emp = client.post(
        "/api/v1/users/",
        headers=adm_hdr,
        json={"name": "Emp", "email": "all_emp@example.com", "password": "Password123!", "role": "EMPLOYEE"},
    )
    assert emp.status_code == 201
    emp_id = emp.json()["id"]

    assert client.get("/api/v1/users/", headers=adm_hdr).status_code == 200
    assert client.get(f"/api/v1/users/{emp_id}", headers=adm_hdr).status_code == 200
    assert client.put(f"/api/v1/users/{emp_id}", headers=adm_hdr, json={"name": "Emp Renamed"}).status_code == 200
    assert client.patch(f"/api/v1/users/{emp_id}/deactivate", headers=adm_hdr).status_code == 200
    assert client.patch(f"/api/v1/users/{emp_id}/activate", headers=adm_hdr).status_code == 200

    # 4. Projects: create, list, get, update, employees, deactivate (on a 2nd project)
    prj = client.post(
        "/api/v1/projects/",
        headers=adm_hdr,
        json={
            "project_name": "Main App",
            "project_code": "PRJ-ALL-1",
            "swon_won_number": "SWON-ALL-1",
            "project_manager_id": pm_id,
        },
    )
    assert prj.status_code == 201
    prj_id = prj.json()["id"]

    prj2 = client.post(
        "/api/v1/projects/",
        headers=adm_hdr,
        json={
            "project_name": "Old App",
            "project_code": "PRJ-ALL-2",
            "swon_won_number": "SWON-ALL-2",
            "project_manager_id": pm_id,
        },
    ).json()
    assert client.get("/api/v1/projects/", headers=adm_hdr).status_code == 200
    assert client.get(f"/api/v1/projects/{prj_id}", headers=adm_hdr).status_code == 200
    assert client.put(f"/api/v1/projects/{prj_id}", headers=adm_hdr, json={"description": "Updated"}).status_code == 200
    assert client.patch(f"/api/v1/projects/{prj2['id']}/deactivate", headers=adm_hdr).status_code == 200

    # Login as Employee & PM
    emp_tok = client.post("/api/v1/auth/login", json={"email": "all_emp@example.com", "password": "Password123!"}).json()["access_token"]
    pm_tok = client.post("/api/v1/auth/login", json={"email": "all_pm@example.com", "password": "Password123!"}).json()["access_token"]
    emp_hdr = {"Authorization": f"Bearer {emp_tok}"}
    pm_hdr = {"Authorization": f"Bearer {pm_tok}"}

    # 5. Timesheets: create (2 entries), list, get, update, delete, weekly, monthly, submit-week, history
    ts1 = client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj_id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-ALL-1",
            "is_billable": True,
            "task": "Build endpoints",
            "worked_hours": 8.0,
        },
    ).json()
    ts2 = client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj_id,
            "work_date": "2026-12-08",
            "swon_won_number": "SWON-ALL-1",
            "is_billable": False,
            "task": "Temp draft",
            "worked_hours": 2.0,
        },
    ).json()

    assert client.get("/api/v1/timesheets/", headers=emp_hdr).status_code == 200
    assert client.get(f"/api/v1/timesheets/{ts1['id']}", headers=emp_hdr).status_code == 200
    assert client.put(f"/api/v1/timesheets/{ts1['id']}", headers=emp_hdr, json={"task": "Build & test endpoints"}).status_code == 200
    assert client.delete(f"/api/v1/timesheets/{ts2['id']}", headers=emp_hdr).status_code == 200
    assert client.get("/api/v1/timesheets/weekly?week_start=2026-12-07", headers=emp_hdr).status_code == 200
    assert client.get("/api/v1/timesheets/monthly?year=2026&month=12", headers=emp_hdr).status_code == 200
    assert client.post("/api/v1/timesheets/submit-week", headers=emp_hdr, json={"week_start": "2026-12-07"}).status_code == 200
    assert client.get("/api/v1/timesheets/history", headers=emp_hdr).status_code == 200
    assert client.get(f"/api/v1/projects/{prj_id}/employees", headers=pm_hdr).status_code == 200

    # 6. Approvals: pending, detail, reject, resubmit, approve, history
    assert client.get("/api/v1/approvals/pending", headers=pm_hdr).status_code == 200
    assert client.get(f"/api/v1/approvals/{ts1['id']}", headers=pm_hdr).status_code == 200
    assert client.post(f"/api/v1/approvals/{ts1['id']}/reject", headers=pm_hdr, json={"comments": "Add ticket ID"}).status_code == 200
    assert client.put(f"/api/v1/timesheets/{ts1['id']}", headers=emp_hdr, json={"task": "TICKET-1: Build & test"}).status_code == 200
    assert client.post("/api/v1/timesheets/submit-week", headers=emp_hdr, json={"week_start": "2026-12-07"}).status_code == 200
    assert client.post(f"/api/v1/approvals/{ts1['id']}/approve", headers=pm_hdr, json={"comments": "LGTM"}).status_code == 200
    assert client.get(f"/api/v1/approvals/{ts1['id']}/history", headers=emp_hdr).status_code == 200

    # 7. Reports: all 8 report endpoints
    assert client.get("/api/v1/reports/employee/weekly?week_start=2026-12-07", headers=emp_hdr).status_code == 200
    assert client.get("/api/v1/reports/employee/monthly?year=2026&month=12", headers=emp_hdr).status_code == 200
    assert client.get("/api/v1/reports/manager/project-summary", headers=pm_hdr).status_code == 200
    assert client.get("/api/v1/reports/manager/pending-approvals", headers=pm_hdr).status_code == 200
    assert client.get("/api/v1/reports/manager/missing-timesheets?week_start=2026-12-07", headers=pm_hdr).status_code == 200
    assert client.get("/api/v1/reports/admin/overview", headers=adm_hdr).status_code == 200
    assert client.get("/api/v1/reports/admin/missing-timesheets?week_start=2026-12-07", headers=adm_hdr).status_code == 200
    assert client.get("/api/v1/reports/admin/pending-approvals", headers=adm_hdr).status_code == 200

    # 8. Auth: reset with email + new password, then logout
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "all_emp@example.com", "new_password": "NewPassword123!"},
    )
    assert reset.status_code == 200, reset.text
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "all_emp@example.com", "password": "NewPassword123!"},
        ).status_code
        == 200
    )
    assert client.post("/api/v1/auth/forgot-password", json={"email": "all_emp@example.com"}).status_code == 404
    assert (
        client.post(
            "/api/v1/auth/verify-otp",
            json={"email": "all_emp@example.com", "otp": "123456"},
        ).status_code
        == 404
    )
    assert client.post("/api/v1/auth/logout", headers=adm_hdr).status_code == 200


def test_seeded_accounts_are_ready_for_api_testing(client, db_session):
    counts = seed_database(db_session)
    assert counts == {"users": 4, "projects": 2, "timesheets": 4, "approvals": 1}

    seeded_accounts = (
        ("admin@example.com", UserRole.ADMIN.value),
        ("pm@example.com", UserRole.PROJECT_MANAGER.value),
        ("emp@example.com", UserRole.EMPLOYEE.value),
        ("emp2@example.com", UserRole.EMPLOYEE.value),
    )
    for email, role in seeded_accounts:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Password123!"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["user"]["role"] == role

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "emp@example.com", "new_password": "NewPassword123!"},
    )
    assert reset.status_code == 200, reset.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "emp@example.com", "password": "NewPassword123!"},
    )
    assert login.status_code == 200, login.text
