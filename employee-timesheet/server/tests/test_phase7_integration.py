from datetime import timedelta
from database.databasemanager import utc_now
from helpers.constants import UserRole
from models.token_model import Token
from tests.conftest import create_test_user


def _login(client, email: str, password: str = "Password123!") -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()


def test_openapi_docs_and_all_expected_routes(client):
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = set(openapi_resp.json()["paths"].keys())

    expected_paths = {
        "/",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/profile",
        "/api/v1/auth/reset-password",
        "/api/v1/users/",
        "/api/v1/users/{user_id}",
        "/api/v1/users/{user_id}/deactivate",
        "/api/v1/users/{user_id}/activate",
        "/api/v1/projects/",
        "/api/v1/projects/{project_id}",
        "/api/v1/projects/{project_id}/deactivate",
        "/api/v1/projects/{project_id}/employees",
        "/api/v1/timesheets/",
        "/api/v1/timesheets/daily",
        "/api/v1/timesheets/{timesheet_id}",
        "/api/v1/timesheets/weekly",
        "/api/v1/timesheets/monthly",
        "/api/v1/timesheets/submit-week",
        "/api/v1/timesheets/history",
        "/api/v1/approvals/pending",
        "/api/v1/approvals/{timesheet_id}",
        "/api/v1/approvals/{timesheet_id}/approve",
        "/api/v1/approvals/{timesheet_id}/reject",
        "/api/v1/approvals/{timesheet_id}/history",
        "/api/v1/reports/employee/weekly",
        "/api/v1/reports/employee/monthly",
        "/api/v1/reports/manager/project-summary",
        "/api/v1/reports/manager/pending-approvals",
        "/api/v1/reports/manager/missing-timesheets",
        "/api/v1/reports/admin/overview",
        "/api/v1/reports/admin/missing-timesheets",
        "/api/v1/reports/admin/pending-approvals",
    }
    assert expected_paths == paths


def test_end_to_end_enterprise_workflow(client, db_session):
    # 1. Admin logs in and creates PM + Employee + 2 Projects
    create_test_user(db_session, name="Sys Admin", email="sysadmin@example.com", role=UserRole.ADMIN)
    admin_hdr = {"Authorization": f"Bearer {_login(client, 'sysadmin@example.com')['access_token']}"}

    pm_user = client.post(
        "/api/v1/users/",
        headers=admin_hdr,
        json={
            "name": "Priya Manager",
            "email": "priya.pm@example.com",
            "password": "Password123!",
            "role": "PROJECT_MANAGER",
        },
    ).json()
    prj1 = client.post(
        "/api/v1/projects/",
        headers=admin_hdr,
        json={
            "project_name": "Core Banking",
            "project_code": "PRJ-CB-01",
            "swon_won_number": "SWON-CB-01",
            "project_type": "Development",
            "project_manager_id": pm_user["id"],
        },
    ).json()
    prj2 = client.post(
        "/api/v1/projects/",
        headers=admin_hdr,
        json={
            "project_name": "Internal Tooling",
            "project_code": "PRJ-IT-02",
            "swon_won_number": "WON-IT-02",
            "project_type": "Testing",
            "project_manager_id": pm_user["id"],
        },
    ).json()
    emp_user = client.post(
        "/api/v1/users/",
        headers=admin_hdr,
        json={
            "name": "Rahul Dev",
            "email": "rahul.dev@example.com",
            "password": "Password123!",
            "role": "EMPLOYEE",
            "project_id": prj1["id"],
        },
    ).json()

    emp_hdr = {"Authorization": f"Bearer {_login(client, emp_user['email'])['access_token']}"}
    pm_hdr = {"Authorization": f"Bearer {_login(client, pm_user['email'])['access_token']}"}

    # 2. Employee logs two entries on the SAME date across two projects
    ts1 = client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj1["id"],
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-CB-01",
            "is_billable": True,
            "task": "Payment service integration",
            "worked_hours": 6.0,
        },
    )
    assert ts1.status_code == 201
    assert ts1.json()["project_type"] == "Development"
    assert ts1.json()["project_manager_name"] == "Priya Manager"
    wrong_project = client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj2["id"],
            "work_date": "2026-12-07",
            "swon_won_number": "WON-IT-02",
            "task": "Not assigned yet",
            "worked_hours": 1.0,
        },
    )
    assert wrong_project.status_code == 400
    assert (
        client.put(
            f"/api/v1/users/{emp_user['id']}",
            headers=admin_hdr,
            json={"project_id": prj2["id"]},
        ).status_code
        == 200
    )
    ts2 = client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj2["id"],
            "work_date": "2026-12-07",
            "swon_won_number": "WON-IT-02",
            "is_billable": False,
            "task": "CI script maintenance",
            "worked_hours": 2.0,
        },
    )
    assert ts2.status_code == 201

    # 3. Submit week
    sub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_hdr,
        json={"week_start": "2026-12-07"},
    )
    assert sub.status_code == 200
    assert sub.json()["submitted_count"] == 2

    # 4. PM rejects ts2, approves ts1
    assert client.post(f"/api/v1/approvals/{ts1.json()['id']}/approve", headers=pm_hdr).status_code == 200
    assert (
        client.post(
            f"/api/v1/approvals/{ts2.json()['id']}/reject",
            headers=pm_hdr,
            json={"comments": "Specify CI pipeline name"},
        ).status_code
        == 200
    )

    # 5. Employee updates rejected ts2, resubmits week, PM approves
    assert (
        client.put(
            f"/api/v1/timesheets/{ts2.json()['id']}",
            headers=emp_hdr,
            json={"task": "CI pipeline Jenkinsfile maintenance"},
        ).status_code
        == 200
    )
    resub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_hdr,
        json={"week_start": "2026-12-07"},
    )
    assert resub.status_code == 200
    assert resub.json()["submitted_count"] == 1
    assert client.post(f"/api/v1/approvals/{ts2.json()['id']}/approve", headers=pm_hdr).status_code == 200

    # 6. Verify final reports
    emp_rep = client.get("/api/v1/reports/employee/weekly?week_start=2026-12-07", headers=emp_hdr).json()
    assert emp_rep["approved_hours"] == 8.0
    assert emp_rep["billable_hours"] == 6.0
    assert emp_rep["non_billable_hours"] == 2.0


def test_submit_week_rolls_back_if_project_deactivated(client, db_session):
    admin = create_test_user(db_session, name="Admin", email="adm_tx@example.com", role=UserRole.ADMIN)
    pm = create_test_user(db_session, name="PM", email="pm_tx@example.com", role=UserRole.PROJECT_MANAGER)

    admin_hdr = {"Authorization": f"Bearer {_login(client, admin.email)['access_token']}"}

    prj_active = client.post(
        "/api/v1/projects/",
        headers=admin_hdr,
        json={
            "project_name": "Active Proj",
            "project_code": "PRJ-ACT",
            "swon_won_number": "SWON-ACT",
            "project_manager_id": pm.id,
        },
    ).json()
    prj_soon_inactive = client.post(
        "/api/v1/projects/",
        headers=admin_hdr,
        json={
            "project_name": "Closing Proj",
            "project_code": "PRJ-CLS",
            "swon_won_number": "SWON-CLS",
            "project_manager_id": pm.id,
        },
    ).json()
    emp = client.post(
        "/api/v1/users/",
        headers=admin_hdr,
        json={
            "name": "Emp",
            "email": "emp_tx@example.com",
            "password": "Password123!",
            "role": "EMPLOYEE",
            "project_id": prj_active["id"],
        },
    ).json()
    emp_hdr = {
        "Authorization": f"Bearer {_login(client, emp['email'])['access_token']}"
    }

    # Employee creates two drafts in the same week
    client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj_active["id"],
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-ACT",
            "task": "Work 1",
            "worked_hours": 4.0,
        },
    )
    assert (
        client.put(
            f"/api/v1/users/{emp['id']}",
            headers=admin_hdr,
            json={"project_id": prj_soon_inactive["id"]},
        ).status_code
        == 200
    )
    client.post(
        "/api/v1/timesheets/",
        headers=emp_hdr,
        json={
            "project_id": prj_soon_inactive["id"],
            "work_date": "2026-12-08",
            "swon_won_number": "SWON-CLS",
            "task": "Work 2",
            "worked_hours": 4.0,
        },
    )

    # Admin deactivates second project before submission
    assert client.patch(f"/api/v1/projects/{prj_soon_inactive['id']}/deactivate", headers=admin_hdr).status_code == 200

    # Weekly submission must fail cleanly without partially submitting Work 1
    sub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_hdr,
        json={"week_start": "2026-12-07"},
    )
    assert sub.status_code == 400

    entries = client.get("/api/v1/timesheets/", headers=emp_hdr).json()
    assert len(entries) == 2
    assert all(e["status"] == "DRAFT" for e in entries)


def test_db_expired_token_rejected(client, db_session):
    user = create_test_user(db_session, name="TokenUser", email="tok@example.com")
    login_data = _login(client, user.email)
    access_token = login_data["access_token"]

    # Expire DB token record directly
    token_row = db_session.query(Token).filter(Token.access_token == access_token).first()
    token_row.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()

    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {access_token}"},
        ).status_code
        == 401
    )
