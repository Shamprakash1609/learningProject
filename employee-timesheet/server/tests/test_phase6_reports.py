from helpers.constants import UserRole
from models.project_model import Project
from tests.conftest import assign_employee_to_project, create_test_user


def _login_headers(client, email: str, password: str = "Password123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_employee_manager_admin_reports_and_missing_timesheets(client, db_session):
    admin = create_test_user(db_session, name="Admin", email="admin_rep@example.com", role=UserRole.ADMIN)
    pm = create_test_user(db_session, name="PM", email="pm_rep@example.com", role=UserRole.PROJECT_MANAGER)
    emp1 = create_test_user(db_session, name="Emp1", email="emp1_rep@example.com", role=UserRole.EMPLOYEE)
    emp2 = create_test_user(db_session, name="Emp2", email="emp2_rep@example.com", role=UserRole.EMPLOYEE)
    emp3 = create_test_user(
        db_session,
        name="Newly Assigned Employee",
        email="emp3_rep@example.com",
        role=UserRole.EMPLOYEE,
    )
    # emp_unassigned has no project association and must NOT be flagged as missing
    emp_unassigned = create_test_user(
        db_session, name="Bench", email="bench@example.com", role=UserRole.EMPLOYEE
    )

    project = Project(
        project_name="Reporting Portal",
        project_code="PRJ-REP",
        swon_won_number="SWON-REP",
        project_manager_id=pm.id,
        is_active=True,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    assign_employee_to_project(db_session, emp1, project)
    assign_employee_to_project(db_session, emp2, project)
    assign_employee_to_project(db_session, emp3, project)

    admin_headers = _login_headers(client, admin.email)
    pm_headers = _login_headers(client, pm.email)
    emp1_headers = _login_headers(client, emp1.email)
    emp2_headers = _login_headers(client, emp2.email)

    # Week 1 (2026-11-30): Two employees submit; an assigned employee with no entries is missing.
    for hdr in (emp1_headers, emp2_headers):
        client.post(
            "/api/v1/timesheets/",
            headers=hdr,
            json={
                "project_id": project.id,
                "work_date": "2026-11-30",
                "swon_won_number": "SWON-REP",
                "is_billable": True,
                "task": "Week 1 work",
                "worked_hours": 8.0,
            },
        )
        client.post(
            "/api/v1/timesheets/submit-week",
            headers=hdr,
            json={"week_start": "2026-11-30"},
        )

    # Week 2 (2026-12-07): emp1 logs billable (8h) + non-billable (2h) and submits; emp2 logs DRAFT only
    ts_bill = client.post(
        "/api/v1/timesheets/",
        headers=emp1_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-REP",
            "is_billable": True,
            "task": "Feature dev",
            "worked_hours": 8.0,
        },
    ).json()
    ts_nonbill = client.post(
        "/api/v1/timesheets/",
        headers=emp1_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-08",
            "swon_won_number": "SWON-REP",
            "is_billable": False,
            "task": "Internal training",
            "worked_hours": 2.0,
        },
    ).json()
    client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp1_headers,
        json={"week_start": "2026-12-07"},
    )

    # PM approves billable entry, rejects non-billable entry
    client.post(f"/api/v1/approvals/{ts_bill['id']}/approve", headers=pm_headers)
    client.post(
        f"/api/v1/approvals/{ts_nonbill['id']}/reject",
        headers=pm_headers,
        json={"comments": "Log under non-project code"},
    )

    # emp2 leaves a DRAFT in week 2 (not submitted)
    client.post(
        "/api/v1/timesheets/",
        headers=emp2_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-REP",
            "is_billable": True,
            "task": "Draft only",
            "worked_hours": 4.0,
        },
    )

    # Employee weekly & monthly reports
    emp1_wk = client.get("/api/v1/reports/employee/weekly?week_start=2026-12-07", headers=emp1_headers)
    assert emp1_wk.status_code == 200
    wdata = emp1_wk.json()
    assert wdata["total_hours"] == 10.0
    assert wdata["billable_hours"] == 8.0
    assert wdata["non_billable_hours"] == 2.0
    assert wdata["approved_hours"] == 8.0
    assert wdata["rejected_hours"] == 2.0
    assert len(wdata["rejected_entries"]) == 1

    emp1_mo = client.get("/api/v1/reports/employee/monthly?year=2026&month=12", headers=emp1_headers)
    assert emp1_mo.status_code == 200
    assert emp1_mo.json()["total_hours"] == 10.0

    # Role access restrictions on manager and admin reports
    assert client.get("/api/v1/reports/manager/project-summary", headers=emp1_headers).status_code == 403
    assert client.get("/api/v1/reports/admin/overview", headers=emp1_headers).status_code == 403
    assert client.get("/api/v1/reports/admin/overview", headers=pm_headers).status_code == 403

    # Manager project summary & missing timesheets for Week 2
    pm_summary = client.get("/api/v1/reports/manager/project-summary", headers=pm_headers)
    assert pm_summary.status_code == 200
    assert pm_summary.json()["total_hours"] == 30.0
    assert pm_summary.json()["pending_count"] == 2

    pm_missing = client.get(
        "/api/v1/reports/manager/missing-timesheets?week_start=2026-12-07",
        headers=pm_headers,
    )
    assert pm_missing.status_code == 200
    missing_ids = [m["employee_id"] for m in pm_missing.json()["missing_employees"]]
    assert emp2.id in missing_ids
    assert emp1.id not in missing_ids
    assert emp3.id in missing_ids
    assert emp_unassigned.id not in missing_ids

    # Admin overview, missing timesheets, pending approvals
    adm_overview = client.get("/api/v1/reports/admin/overview", headers=admin_headers)
    assert adm_overview.status_code == 200
    assert adm_overview.json()["total_hours"] == 30.0
    assert adm_overview.json()["approved_count"] == 1
    assert adm_overview.json()["rejected_count"] == 1
    assert adm_overview.json()["draft_count"] == 1

    adm_missing = client.get(
        "/api/v1/reports/admin/missing-timesheets?week_start=2026-12-07",
        headers=admin_headers,
    )
    assert adm_missing.status_code == 200
    assert adm_missing.json()["missing_count"] == 2
    admin_missing_ids = {
        employee["employee_id"]
        for employee in adm_missing.json()["missing_employees"]
    }
    assert admin_missing_ids == {emp2.id, emp3.id}

    adm_pending = client.get("/api/v1/reports/admin/pending-approvals", headers=admin_headers)
    assert adm_pending.status_code == 200
    assert adm_pending.json()["pending_count"] == 2
