from helpers.constants import UserRole
from models.project_model import Project
from tests.conftest import assign_employee_to_project, create_test_user


def _login_headers(client, email: str, password: str = "Password123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_project(db_session, pm, code="PRJ-APP", swon="SWON-APP"):
    project = Project(
        project_name="Approval Project",
        project_code=code,
        swon_won_number=swon,
        project_manager_id=pm.id,
        is_active=True,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


def test_approval_rejection_resubmission_and_history(client, db_session):
    admin = create_test_user(db_session, name="Admin", email="admin_ap@example.com", role=UserRole.ADMIN)
    pm = create_test_user(db_session, name="PM", email="pm_ap@example.com", role=UserRole.PROJECT_MANAGER)
    other_pm = create_test_user(db_session, name="OtherPM", email="otherpm_ap@example.com", role=UserRole.PROJECT_MANAGER)
    emp = create_test_user(db_session, name="Emp", email="emp_ap@example.com", role=UserRole.EMPLOYEE)
    project = _create_project(db_session, pm)
    assign_employee_to_project(db_session, emp, project)

    admin_headers = _login_headers(client, admin.email)
    pm_headers = _login_headers(client, pm.email)
    other_pm_headers = _login_headers(client, other_pm.email)
    emp_headers = _login_headers(client, emp.email)

    # Employee creates & submits timesheet
    create_resp = client.post(
        "/api/v1/timesheets/",
        headers=emp_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-APP",
            "task": "Initial task",
            "worked_hours": 8.0,
        },
    )
    assert create_resp.status_code == 201
    ts_id = create_resp.json()["id"]

    assert (
        client.post(
            "/api/v1/timesheets/submit-week",
            headers=emp_headers,
            json={"week_start": "2026-12-07"},
        ).status_code
        == 200
    )

    # Assigned PM sees it in pending approvals; other PM does not
    pending_pm = client.get("/api/v1/approvals/pending", headers=pm_headers).json()
    assert [t["id"] for t in pending_pm] == [ts_id]
    assert client.get("/api/v1/approvals/pending", headers=other_pm_headers).json() == []

    # Employee and Admin cannot approve; unrelated PM cannot approve
    assert client.post(f"/api/v1/approvals/{ts_id}/approve", headers=emp_headers).status_code == 403
    assert client.post(f"/api/v1/approvals/{ts_id}/approve", headers=admin_headers).status_code == 403
    assert client.post(f"/api/v1/approvals/{ts_id}/approve", headers=other_pm_headers).status_code == 403

    # Reject without comments fails validation (422)
    assert (
        client.post(
            f"/api/v1/approvals/{ts_id}/reject",
            headers=pm_headers,
            json={"comments": "   "},
        ).status_code
        == 422
    )

    # Reject with comments succeeds
    rej_resp = client.post(
        f"/api/v1/approvals/{ts_id}/reject",
        headers=pm_headers,
        json={"comments": "Please clarify task details"},
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["timesheet"]["status"] == "REJECTED"
    assert rej_resp.json()["approval_record"]["action"] == "REJECTED"

    # Employee edits rejected entry and resubmits
    edit_resp = client.put(
        f"/api/v1/timesheets/{ts_id}",
        headers=emp_headers,
        json={"task": "Implemented auth middleware & unit tests", "worked_hours": 7.5},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["status"] == "REJECTED"

    resubmit_resp = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_headers,
        json={"week_start": "2026-12-07"},
    )
    assert resubmit_resp.status_code == 200
    assert resubmit_resp.json()["entries"][0]["status"] == "SUBMITTED"

    # PM approves resubmitted entry
    app_resp = client.post(
        f"/api/v1/approvals/{ts_id}/approve",
        headers=pm_headers,
        json={"comments": "Approved after clarification"},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["timesheet"]["status"] == "APPROVED"

    # Approved entry cannot be edited or re-approved
    assert client.put(f"/api/v1/timesheets/{ts_id}", headers=emp_headers, json={"worked_hours": 6}).status_code == 400
    assert client.post(f"/api/v1/approvals/{ts_id}/approve", headers=pm_headers).status_code == 400

    # Approval history preserves both REJECTED and APPROVED records
    history_resp = client.get(f"/api/v1/approvals/{ts_id}/history", headers=emp_headers)
    assert history_resp.status_code == 200
    actions = [h["action"] for h in history_resp.json()]
    assert actions == ["REJECTED", "APPROVED"]

    # Admin can view approval detail and history
    detail_resp = client.get(f"/api/v1/approvals/{ts_id}", headers=admin_headers)
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["approval_history"]) == 2


def test_manager_can_submit_own_timesheet_but_cannot_self_approve(client, db_session):
    pm = create_test_user(db_session, name="PM Self", email="pmself@example.com", role=UserRole.PROJECT_MANAGER)
    project = _create_project(db_session, pm, code="PRJ-SELF", swon="SWON-SELF")
    pm_headers = _login_headers(client, pm.email)

    create_resp = client.post(
        "/api/v1/timesheets/",
        headers=pm_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-SELF",
            "task": "Architecture design",
            "worked_hours": 6.0,
        },
    )
    assert create_resp.status_code == 201
    ts_id = create_resp.json()["id"]

    assert (
        client.post(
            "/api/v1/timesheets/submit-week",
            headers=pm_headers,
            json={"week_start": "2026-12-07"},
        ).status_code
        == 200
    )

    # Manager's own timesheet must NOT appear in their pending approvals
    assert client.get("/api/v1/approvals/pending", headers=pm_headers).json() == []

    # Self-approval and self-rejection must be forbidden
    assert client.post(f"/api/v1/approvals/{ts_id}/approve", headers=pm_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/approvals/{ts_id}/reject",
            headers=pm_headers,
            json={"comments": "Trying to self-reject"},
        ).status_code
        == 403
    )
