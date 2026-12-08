from helpers.constants import UserRole
from models.project_model import Project
from tests.conftest import create_test_user


def _login_headers(client, email: str, password: str = "Password123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _setup_project(db_session, pm, code="PRJ-100", swon="SWON-100"):
    project = Project(
        project_name="Platform Engineering",
        project_code=code,
        swon_won_number=swon,
        project_manager_id=pm.id,
        is_active=True,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


def test_timesheet_crud_and_validation(client, db_session):
    pm = create_test_user(db_session, name="PM", email="pm_ts@example.com", role=UserRole.PROJECT_MANAGER)
    emp = create_test_user(db_session, name="Emp1", email="emp1_ts@example.com", role=UserRole.EMPLOYEE)
    emp2 = create_test_user(db_session, name="Emp2", email="emp2_ts@example.com", role=UserRole.EMPLOYEE)
    project = _setup_project(db_session, pm)

    emp_headers = _login_headers(client, emp.email)
    emp2_headers = _login_headers(client, emp2.email)

    # Mismatched SWON/WON must fail
    bad_swon = client.post(
        "/api/v1/timesheets/",
        headers=emp_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "WRONG-999",
            "is_billable": True,
            "task": "Dev",
            "worked_hours": 8,
        },
    )
    assert bad_swon.status_code == 400

    # Invalid hours > 24 or <= 0 must fail Pydantic validation (422)
    assert (
        client.post(
            "/api/v1/timesheets/",
            headers=emp_headers,
            json={
                "project_id": project.id,
                "work_date": "2026-12-07",
                "swon_won_number": "SWON-100",
                "task": "Dev",
                "worked_hours": 25,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/timesheets/",
            headers=emp_headers,
            json={
                "project_id": project.id,
                "work_date": "2026-12-07",
                "swon_won_number": "SWON-100",
                "task": "Dev",
                "worked_hours": 0,
            },
        ).status_code
        == 422
    )

    # Create valid draft
    create_resp = client.post(
        "/api/v1/timesheets/",
        headers=emp_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-100",
            "is_billable": True,
            "task": "Implement endpoints",
            "worked_hours": 8.0,
            "comments": "Day 1",
        },
    )
    assert create_resp.status_code == 201
    ts_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "DRAFT"

    # Daily total across multiple entries on same day cannot exceed 24 hours
    over_daily = client.post(
        "/api/v1/timesheets/",
        headers=emp_headers,
        json={
            "project_id": project.id,
            "work_date": "2026-12-07",
            "swon_won_number": "SWON-100",
            "task": "Extra work",
            "worked_hours": 17.0,
        },
    )
    assert over_daily.status_code == 400

    # Other employee cannot view, update, or delete
    assert client.get(f"/api/v1/timesheets/{ts_id}", headers=emp2_headers).status_code == 403
    assert (
        client.put(
            f"/api/v1/timesheets/{ts_id}",
            headers=emp2_headers,
            json={"task": "Hacked"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/timesheets/{ts_id}", headers=emp2_headers).status_code == 403

    # Owner can update and delete draft
    upd_resp = client.put(
        f"/api/v1/timesheets/{ts_id}",
        headers=emp_headers,
        json={"worked_hours": 7.5, "task": "Implement & test endpoints"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["worked_hours"] == 7.5

    del_resp = client.delete(f"/api/v1/timesheets/{ts_id}", headers=emp_headers)
    assert del_resp.status_code == 200


def test_weekly_monthly_and_transactional_submit(client, db_session):
    pm = create_test_user(db_session, name="PM", email="pm_wk@example.com", role=UserRole.PROJECT_MANAGER)
    emp = create_test_user(db_session, name="Emp", email="emp_wk@example.com", role=UserRole.EMPLOYEE)
    project = _setup_project(db_session, pm, code="PRJ-200", swon="SWON-200")
    emp_headers = _login_headers(client, emp.email)

    # Create two entries in week 2026-12-07..2026-12-13
    for day in ("2026-12-07", "2026-12-08"):
        r = client.post(
            "/api/v1/timesheets/",
            headers=emp_headers,
            json={
                "project_id": project.id,
                "work_date": day,
                "swon_won_number": "SWON-200",
                "task": "Development",
                "worked_hours": 8.0,
            },
        )
        assert r.status_code == 201

    # Weekly & monthly views
    wk = client.get("/api/v1/timesheets/weekly?week_start=2026-12-09", headers=emp_headers)
    assert wk.status_code == 200
    assert wk.json()["week_start"] == "2026-12-07"
    assert wk.json()["week_end"] == "2026-12-13"
    assert wk.json()["total_hours"] == 16.0

    mo = client.get("/api/v1/timesheets/monthly?year=2026&month=12", headers=emp_headers)
    assert mo.status_code == 200
    assert mo.json()["total_hours"] == 16.0

    # Submit week
    sub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_headers,
        json={"week_start": "2026-12-07"},
    )
    assert sub.status_code == 200
    assert sub.json()["submitted_count"] == 2
    assert all(e["status"] == "SUBMITTED" for e in sub.json()["entries"])

    # Cannot edit or delete submitted entry
    ts_id = sub.json()["entries"][0]["id"]
    assert client.put(f"/api/v1/timesheets/{ts_id}", headers=emp_headers, json={"worked_hours": 6}).status_code == 400
    assert client.delete(f"/api/v1/timesheets/{ts_id}", headers=emp_headers).status_code == 400

    # Duplicate week submission fails
    dup_sub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_headers,
        json={"week_start": "2026-12-07"},
    )
    assert dup_sub.status_code == 400

    # History returns submitted entries
    hist = client.get("/api/v1/timesheets/history", headers=emp_headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 2


def test_weekly_submission_rollback_on_excess_hours(client, db_session):
    pm = create_test_user(db_session, name="PM", email="pm_rb@example.com", role=UserRole.PROJECT_MANAGER)
    emp = create_test_user(db_session, name="Emp", email="emp_rb@example.com", role=UserRole.EMPLOYEE)
    project = _setup_project(db_session, pm, code="PRJ-300", swon="SWON-300")
    emp_headers = _login_headers(client, emp.email)

    # 5 days * 20 hours = 100 hours (> 84 max weekly limit)
    for day in ("2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"):
        r = client.post(
            "/api/v1/timesheets/",
            headers=emp_headers,
            json={
                "project_id": project.id,
                "work_date": day,
                "swon_won_number": "SWON-300",
                "task": "Crunch",
                "worked_hours": 20.0,
            },
        )
        assert r.status_code == 201

    sub = client.post(
        "/api/v1/timesheets/submit-week",
        headers=emp_headers,
        json={"week_start": "2026-12-07"},
    )
    assert sub.status_code == 400

    # Verify all entries remain DRAFT (no partial submission)
    entries = client.get("/api/v1/timesheets/", headers=emp_headers).json()
    assert all(e["status"] == "DRAFT" for e in entries)
