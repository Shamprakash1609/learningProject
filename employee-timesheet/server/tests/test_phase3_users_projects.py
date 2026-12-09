from helpers.constants import UserRole
from models.project_model import Project
from tests.conftest import assign_employee_to_project, create_test_user


def _login_headers(client, email: str, password: str = "Password123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_admin_user_lifecycle_and_rbac(client, db_session):
    admin = create_test_user(db_session, name="Admin", email="admin@example.com", role=UserRole.ADMIN)
    emp = create_test_user(db_session, name="Emp", email="emp@example.com", role=UserRole.EMPLOYEE)

    admin_headers = _login_headers(client, admin.email)
    emp_headers = _login_headers(client, emp.email)

    # Employee cannot create or list users
    assert (
        client.post(
            "/api/v1/users/",
            headers=emp_headers,
            json={
                "name": "New User",
                "email": "new@example.com",
                "password": "Password123!",
                "role": "EMPLOYEE",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/users/",
            headers=admin_headers,
            json={
                "name": "Unassigned Employee",
                "email": "unassigned-api@example.com",
                "password": "Password123!",
                "role": "EMPLOYEE",
            },
        ).status_code
        == 400
    )
    assert client.get("/api/v1/users/", headers=emp_headers).status_code == 403

    # Admin creates a Project Manager
    create_resp = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={
            "name": "PM One",
            "email": "pm1@example.com",
            "password": "Password123!",
            "role": "PROJECT_MANAGER",
        },
    )
    assert create_resp.status_code == 201
    pm_id = create_resp.json()["id"]
    assert "password_hash" not in create_resp.json()

    project_resp = client.post(
        "/api/v1/projects/",
        headers=admin_headers,
        json={
            "project_name": "Employee Assignment Project",
            "project_code": "PRJ-USER-ASSIGN",
            "swon_won_number": "SWON-USER-ASSIGN",
            "project_type": "Testing",
            "project_manager_id": pm_id,
        },
    )
    assert project_resp.status_code == 201
    employee_resp = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={
            "name": "Assigned Employee",
            "email": "assigned@example.com",
            "password": "Password123!",
            "role": "EMPLOYEE",
            "project_id": project_resp.json()["id"],
        },
    )
    assert employee_resp.status_code == 201
    assert employee_resp.json()["assignment"] == {
        "project_id": project_resp.json()["id"],
        "project_name": "Employee Assignment Project",
        "project_code": "PRJ-USER-ASSIGN",
        "project_type": "Testing",
        "swon_won_number": "SWON-USER-ASSIGN",
        "project_manager_id": pm_id,
        "project_manager_name": "PM One",
    }
    pm_headers = _login_headers(client, "pm1@example.com")
    assert (
        client.get(
            f"/api/v1/projects/{project_resp.json()['id']}/employees",
            headers=pm_headers,
        ).json()[0]["id"]
        == employee_resp.json()["id"]
    )
    assert (
        client.get(
            f"/api/v1/users/{employee_resp.json()['id']}",
            headers=pm_headers,
        ).status_code
        == 200
    )

    # Employee can view own profile via /users/{id} but not admin's
    assert client.get(f"/api/v1/users/{emp.id}", headers=emp_headers).status_code == 200
    assert client.get(f"/api/v1/users/{admin.id}", headers=emp_headers).status_code == 403

    # Admin updates role and deactivates/reactivates user
    upd_resp = client.put(
        f"/api/v1/users/{emp.id}",
        headers=admin_headers,
        json={"name": "Emp Updated"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["name"] == "Emp Updated"

    deact_resp = client.patch(f"/api/v1/users/{emp.id}/deactivate", headers=admin_headers)
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False

    # Existing employee token is revoked after deactivation
    assert client.get("/api/v1/auth/profile", headers=emp_headers).status_code == 401

    act_resp = client.patch(f"/api/v1/users/{emp.id}/activate", headers=admin_headers)
    assert act_resp.status_code == 200
    assert act_resp.json()["is_active"] is True

    # Admin lists users
    list_resp = client.get("/api/v1/users/", headers=admin_headers)
    assert list_resp.status_code == 200
    assert any(u["id"] == pm_id for u in list_resp.json())


def test_project_crud_and_permissions(client, db_session):
    admin = create_test_user(db_session, name="Admin", email="admin2@example.com", role=UserRole.ADMIN)
    pm = create_test_user(db_session, name="PM", email="pm2@example.com", role=UserRole.PROJECT_MANAGER)
    other_pm = create_test_user(db_session, name="Other PM", email="otherpm@example.com", role=UserRole.PROJECT_MANAGER)
    emp = create_test_user(db_session, name="Emp", email="emp2@example.com", role=UserRole.EMPLOYEE)

    admin_headers = _login_headers(client, admin.email)
    pm_headers = _login_headers(client, pm.email)
    other_pm_headers = _login_headers(client, other_pm.email)
    emp_headers = _login_headers(client, emp.email)

    # Employee cannot create project
    assert (
        client.post(
            "/api/v1/projects/",
            headers=emp_headers,
            json={
                "project_name": "Alpha",
                "project_code": "PRJ-ALPHA",
                "swon_won_number": "SWON-101",
                "project_manager_id": pm.id,
            },
        ).status_code
        == 403
    )

    # Assigning non-PM as project manager fails
    assert (
        client.post(
            "/api/v1/projects/",
            headers=admin_headers,
            json={
                "project_name": "Alpha",
                "project_code": "PRJ-ALPHA",
                "swon_won_number": "SWON-101",
                "project_manager_id": emp.id,
            },
        ).status_code
        == 400
    )

    # Admin creates project
    prj_resp = client.post(
        "/api/v1/projects/",
        headers=admin_headers,
        json={
            "project_name": "Alpha",
            "project_code": "PRJ-ALPHA",
            "swon_won_number": "SWON-101",
            "description": "Main project",
            "project_manager_id": pm.id,
        },
    )
    assert prj_resp.status_code == 201
    project_id = prj_resp.json()["id"]

    assign_employee_to_project(db_session, emp, db_session.get(Project, project_id))
    second_project_resp = client.post(
        "/api/v1/projects/",
        headers=admin_headers,
        json={
            "project_name": "Beta",
            "project_code": "PRJ-BETA",
            "swon_won_number": "SWON-102",
            "project_type": "Support",
            "project_manager_id": pm.id,
        },
    )
    assert second_project_resp.status_code == 201
    second_project_id = second_project_resp.json()["id"]
    reassigned = client.put(
        f"/api/v1/users/{emp.id}",
        headers=admin_headers,
        json={"project_id": second_project_id},
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["assignment"]["project_id"] == second_project_id

    # Employee and PM can view project
    assert client.get("/api/v1/projects/", headers=emp_headers).status_code == 200
    assert client.get("/api/v1/projects/", headers=other_pm_headers).json() == []
    assert [
        project["id"]
        for project in client.get("/api/v1/projects/", headers=emp_headers).json()
    ] == [second_project_id]
    assert client.get(f"/api/v1/projects/{project_id}", headers=pm_headers).status_code == 200
    assert (
        client.get(f"/api/v1/projects/{project_id}", headers=other_pm_headers).status_code
        == 403
    )

    # Assigned PM & Admin can view project employees; other PM & Employee cannot
    pm_emps = client.get(f"/api/v1/projects/{project_id}/employees", headers=pm_headers)
    assert pm_emps.status_code == 200
    assert pm_emps.json() == []
    second_pm_emps = client.get(
        f"/api/v1/projects/{second_project_id}/employees",
        headers=pm_headers,
    )
    assert [u["id"] for u in second_pm_emps.json()] == [emp.id]

    assert client.get(f"/api/v1/projects/{project_id}/employees", headers=other_pm_headers).status_code == 403
    assert client.get(f"/api/v1/projects/{project_id}/employees", headers=emp_headers).status_code == 403

    # Assigned PM can view associated employee profile; unrelated PM cannot
    assert client.get(f"/api/v1/users/{emp.id}", headers=pm_headers).status_code == 200
    assert client.get(f"/api/v1/users/{emp.id}", headers=other_pm_headers).status_code == 403

    # Admin updates and deactivates project
    upd_resp = client.put(
        f"/api/v1/projects/{project_id}",
        headers=admin_headers,
        json={"project_name": "Alpha v2"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["project_name"] == "Alpha v2"

    deact_resp = client.patch(f"/api/v1/projects/{project_id}/deactivate", headers=admin_headers)
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False
    assert (
        client.patch(
            f"/api/v1/projects/{second_project_id}/deactivate",
            headers=admin_headers,
        ).status_code
        == 200
    )

    # Employee no longer sees deactivated project in list
    emp_list = client.get("/api/v1/projects/", headers=emp_headers).json()
    assert len(emp_list) == 0
