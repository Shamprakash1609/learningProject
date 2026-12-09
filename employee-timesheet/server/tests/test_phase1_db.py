from datetime import date, timedelta
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from database.databasemanager import DatabaseManager, get_db_manager, utc_now
from database.seed import seed_database
from helpers.constants import ApprovalAction, TimesheetStatus, UserRole
from models import (
    ApprovalHistory,
    EmployeeProjectAssignment,
    Project,
    Timesheet,
    Token,
    User,
)


@pytest.fixture()
def test_db(tmp_path):
    db_path = tmp_path / "test_phase1.db"
    manager = DatabaseManager(f"sqlite:///{db_path}")
    manager.create_tables()
    session = manager.get_session()
    try:
        yield manager, session
    finally:
        session.close()
        manager.engine.dispose()


def test_tables_created(test_db):
    manager, _ = test_db
    inspector = inspect(manager.engine)
    table_names = set(inspector.get_table_names())
    assert table_names == {
        "users",
        "tokens",
        "projects",
        "timesheets",
        "approval_history",
        "employee_project_assignments",
    }


def test_existing_schema_migration_adds_project_type_and_backfills_single_project_assignments(test_db):
    manager, db = test_db
    pm = User(
        name="Migration Manager",
        email="migration-pm@example.com",
        password_hash="hashed_pw",
        role=UserRole.PROJECT_MANAGER.value,
    )
    employee = User(
        name="Migration Employee",
        email="migration-emp@example.com",
        password_hash="hashed_pw",
        role=UserRole.EMPLOYEE.value,
    )
    multi_project_employee = User(
        name="Multi Project Employee",
        email="migration-multi@example.com",
        password_hash="hashed_pw",
        role=UserRole.EMPLOYEE.value,
    )
    db.add_all([pm, employee, multi_project_employee])
    db.flush()
    project = Project(
        project_name="Migration Project",
        project_code="MIG-001",
        swon_won_number="SWON-MIG",
        project_manager_id=pm.id,
    )
    second_project = Project(
        project_name="Second Migration Project",
        project_code="MIG-002",
        swon_won_number="SWON-MIG-2",
        project_manager_id=pm.id,
    )
    db.add_all([project, second_project])
    db.flush()
    db.add_all(
        [
            Timesheet(
                employee_id=employee.id,
                project_id=project.id,
                work_date=date(2026, 12, 7),
                swon_won_number=project.swon_won_number,
                task="Single project history",
                worked_hours=4.0,
            ),
            Timesheet(
                employee_id=multi_project_employee.id,
                project_id=project.id,
                work_date=date(2026, 12, 7),
                swon_won_number=project.swon_won_number,
                task="First project history",
                worked_hours=4.0,
            ),
            Timesheet(
                employee_id=multi_project_employee.id,
                project_id=second_project.id,
                work_date=date(2026, 12, 8),
                swon_won_number=second_project.swon_won_number,
                task="Second project history",
                worked_hours=4.0,
            ),
        ]
    )
    db.commit()
    employee_id = employee.id
    multi_project_employee_id = multi_project_employee.id
    project_id = project.id
    db.close()

    with manager.engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE employee_project_assignments")
        connection.exec_driver_sql("ALTER TABLE projects DROP COLUMN project_type")

    manager.create_tables()
    migrated_db = manager.get_session()
    try:
        columns = {
            column["name"]
            for column in inspect(manager.engine).get_columns("projects")
        }
        assert "project_type" in columns
        assert migrated_db.get(Project, project_id).project_type == "Development"
        assert (
            migrated_db.get(EmployeeProjectAssignment, employee_id).project_id
            == project_id
        )
        assert migrated_db.get(EmployeeProjectAssignment, multi_project_employee_id) is None
    finally:
        migrated_db.close()


def test_legacy_otp_columns_are_removed_without_losing_tokens(test_db):
    manager, db = test_db
    user = User(
        name="Legacy User",
        email="legacy@example.com",
        password_hash="hashed_pw",
        role=UserRole.EMPLOYEE.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    now = utc_now()
    with manager.engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE tokens ADD COLUMN otp_hash VARCHAR(255)")
        connection.exec_driver_sql("ALTER TABLE tokens ADD COLUMN otp_expires_at DATETIME")
        connection.exec_driver_sql(
            "ALTER TABLE tokens ADD COLUMN otp_verified BOOLEAN NOT NULL"
        )
        connection.exec_driver_sql(
            """
            INSERT INTO tokens (
                user_id, access_token, refresh_token, is_revoked, otp_verified,
                created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user.id,
                "legacy-access-token",
                "legacy-refresh-token",
                False,
                False,
                now.isoformat(sep=" "),
                (now + timedelta(days=7)).isoformat(sep=" "),
            ),
        )

    manager.create_tables()

    columns = {column["name"] for column in inspect(manager.engine).get_columns("tokens")}
    assert not {"otp_hash", "otp_expires_at", "otp_verified"} & columns

    db.expire_all()
    preserved_token = db.query(Token).filter_by(access_token="legacy-access-token").one()
    assert preserved_token.user_id == user.id
    assert preserved_token.refresh_token == "legacy-refresh-token"

    db.add(
        Token(
            user_id=user.id,
            access_token="new-access-token",
            refresh_token="new-refresh-token",
            expires_at=now + timedelta(days=7),
        )
    )
    db.commit()


def test_relationships_and_constraints(test_db):
    _, db = test_db
    now = utc_now()

    pm = User(
        name="Manager One",
        email="pm@example.com",
        password_hash="hashed_pw",
        role=UserRole.PROJECT_MANAGER.value,
    )
    emp = User(
        name="Employee One",
        email="emp@example.com",
        password_hash="hashed_pw",
        role=UserRole.EMPLOYEE.value,
    )
    db.add_all([pm, emp])
    db.commit()
    db.refresh(pm)
    db.refresh(emp)

    token = Token(
        user_id=emp.id,
        access_token="access-1",
        refresh_token="refresh-1",
        expires_at=now + timedelta(days=7),
    )
    project = Project(
        project_name="Core Platform",
        project_code="PRJ-001",
        swon_won_number="SWON-1001",
        description="Core backend work",
        project_manager_id=pm.id,
    )
    db.add_all([token, project])
    db.commit()
    db.refresh(project)

    timesheet = Timesheet(
        employee_id=emp.id,
        project_id=project.id,
        work_date=date(2026, 12, 7),
        swon_won_number="SWON-1001",
        is_billable=True,
        task="API design",
        worked_hours=8.0,
        status=TimesheetStatus.SUBMITTED.value,
        submitted_at=now,
    )
    db.add(timesheet)
    db.commit()
    db.refresh(timesheet)

    history = ApprovalHistory(
        timesheet_id=timesheet.id,
        approver_id=pm.id,
        action=ApprovalAction.APPROVED.value,
        comments="Looks good",
    )
    db.add(history)
    db.commit()

    assert len(emp.timesheets) == 1
    assert len(emp.tokens) == 1
    assert len(pm.managed_projects) == 1
    assert len(pm.approvals_given) == 1
    assert len(project.timesheets) == 1
    assert len(timesheet.approval_history) == 1
    assert timesheet.project.project_manager.id == pm.id


def test_worked_hours_check_constraint(test_db):
    _, db = test_db
    pm = User(
        name="PM",
        email="pm2@example.com",
        password_hash="hashed_pw",
        role=UserRole.PROJECT_MANAGER.value,
    )
    db.add(pm)
    db.commit()
    db.refresh(pm)

    project = Project(
        project_name="Proj",
        project_code="PRJ-002",
        swon_won_number="SWON-1002",
        project_manager_id=pm.id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    bad_ts = Timesheet(
        employee_id=pm.id,
        project_id=project.id,
        work_date=date(2026, 12, 7),
        swon_won_number="SWON-1002",
        task="Too many hours",
        worked_hours=25.0,
    )
    db.add(bad_ts)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_singleton_database_manager():
    m1 = DatabaseManager()
    m2 = DatabaseManager()
    m3 = get_db_manager()
    assert m1 is m2
    assert m2 is m3


def test_seed_database_idempotent(test_db):
    _, db = test_db
    first = seed_database(db)
    assert first == {"users": 6, "projects": 3, "timesheets": 5, "approvals": 1}
    emp1 = db.query(User).filter_by(email="emp@example.com").one()
    emp2 = db.query(User).filter_by(email="emp2@example.com").one()
    emp3 = db.query(User).filter_by(email="emp3@example.com").one()
    project1 = db.query(Project).filter_by(project_code="PRJ-001").one()
    project2 = db.query(Project).filter_by(project_code="PRJ-002").one()
    project3 = db.query(Project).filter_by(project_code="PRJ-003").one()
    assert emp1.employee_assignment.project_id == project1.id
    assert emp2.employee_assignment.project_id == project2.id
    assert emp3.employee_assignment.project_id == project3.id
    assert project1.project_type == "Development"
    assert project2.project_type == "Support"
    assert project3.project_type == "Testing"

    admin = db.query(User).filter_by(email="admin@example.com").one()
    pm = db.query(User).filter_by(email="pm@example.com").one()
    emp2.role = UserRole.ADMIN.value
    emp2.is_active = False
    project2.project_manager = admin
    project2.swon_won_number = "WRONG-WON"
    project2.project_type = "Development"
    project2.description = "Incorrect seeded description"
    project2.is_active = False
    db.commit()

    second = seed_database(db)
    assert second == {"users": 0, "projects": 0, "timesheets": 0, "approvals": 0}
    assert emp2.role == UserRole.EMPLOYEE.value
    assert emp2.is_active is True
    assert emp2.employee_assignment.project_id == project2.id
    assert project2.project_manager_id == pm.id
    assert project2.swon_won_number == "WON-2002"
    assert project2.project_type == "Support"
    assert project2.description == "Internal enterprise tooling"
    assert project2.is_active is True
    assert seed_database(db) == {"users": 0, "projects": 0, "timesheets": 0, "approvals": 0}


def test_seed_database_fills_missing_samples_with_existing_timesheets(test_db):
    _, db = test_db
    seed_database(db)

    missing_draft = db.query(Timesheet).filter_by(task="Internal documentation").one()
    approved_timesheet = db.query(Timesheet).filter_by(task="Database schema design").one()
    db.delete(missing_draft)
    db.query(ApprovalHistory).filter_by(
        timesheet_id=approved_timesheet.id,
        action=ApprovalAction.APPROVED.value,
        comments="Approved in initial seed",
    ).delete(synchronize_session=False)

    employee = db.query(User).filter_by(email="emp2@example.com").one()
    project = db.query(Project).filter_by(project_code="PRJ-002").one()
    db.add(
        Timesheet(
            employee=employee,
            project=project,
            work_date=date.today() + timedelta(days=3),
            swon_won_number=project.swon_won_number,
            task="Unrelated existing entry",
            worked_hours=1.0,
            status=TimesheetStatus.DRAFT.value,
        )
    )
    db.commit()

    counts = seed_database(db)
    assert counts == {"users": 0, "projects": 0, "timesheets": 1, "approvals": 1}
    assert db.query(Timesheet).count() == 6
    assert seed_database(db) == {"users": 0, "projects": 0, "timesheets": 0, "approvals": 0}


def test_health_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
