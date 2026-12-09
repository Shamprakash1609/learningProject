"""Seed script to populate initial users, projects, and sample timesheets for local testing.

Run from the server directory:
    ./venv/bin/python -m database.seed
"""

from datetime import date, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.databasemanager import get_db_manager, init_db, utc_now
from helpers.constants import ApprovalAction, ProjectType, TimesheetStatus, UserRole
from helpers.date_helper import get_week_bounds
from helpers.security import hash_password
from models import (
    ApprovalHistory,
    EmployeeProjectAssignment,
    Project,
    Timesheet,
    User,
)

SEED_PASSWORD = "Password123!"


def _get_or_create_user(
    db: Session,
    *,
    name: str,
    email: str,
    role: UserRole,
) -> tuple[User, bool]:
    existing = db.scalar(select(User).where(User.email == email.lower()))
    if existing:
        existing.role = role.value
        existing.is_active = True
        return existing, False

    user = User(
        name=name,
        email=email.lower(),
        password_hash=hash_password(SEED_PASSWORD),
        role=role.value,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user, True


def _get_or_create_project(
    db: Session,
    *,
    project_name: str,
    project_code: str,
    swon_won_number: str,
    project_type: ProjectType,
    description: str,
    project_manager: User,
) -> tuple[Project, bool]:
    existing = db.scalar(select(Project).where(Project.project_code == project_code))
    if existing:
        existing.project_name = project_name
        existing.swon_won_number = swon_won_number
        existing.project_type = project_type.value
        existing.description = description
        existing.project_manager = project_manager
        existing.is_active = True
        return existing, False

    project = Project(
        project_name=project_name,
        project_code=project_code,
        swon_won_number=swon_won_number,
        project_type=project_type.value,
        description=description,
        project_manager=project_manager,
        is_active=True,
    )
    db.add(project)
    db.flush()
    return project, True


def _ensure_employee_assignment(
    db: Session,
    employee: User,
    project: Project,
) -> None:
    if employee.role != UserRole.EMPLOYEE.value:
        return
    assignment = db.get(EmployeeProjectAssignment, employee.id)
    if assignment is None:
        db.add(EmployeeProjectAssignment(employee=employee, project=project))
    else:
        assignment.project = project


def _get_or_create_timesheet(
    db: Session,
    *,
    employee: User,
    project: Project,
    work_date: date,
    is_billable: bool,
    task: str,
    worked_hours: float,
    comments: str | None,
    status: TimesheetStatus,
    submitted_at: datetime | None = None,
) -> tuple[Timesheet, bool]:
    existing = db.scalar(
        select(Timesheet).where(
            Timesheet.employee_id == employee.id,
            Timesheet.project_id == project.id,
            Timesheet.work_date == work_date,
            Timesheet.task == task,
        )
    )
    if existing:
        return existing, False

    timesheet = Timesheet(
        employee=employee,
        project=project,
        work_date=work_date,
        swon_won_number=project.swon_won_number,
        is_billable=is_billable,
        task=task,
        worked_hours=worked_hours,
        comments=comments,
        status=status.value,
        submitted_at=submitted_at,
    )
    db.add(timesheet)
    db.flush()
    return timesheet, True


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently seed Admin, Project Manager, Employees, Projects, and sample Timesheets."""
    created_counts = {"users": 0, "projects": 0, "timesheets": 0, "approvals": 0}

    _, admin_created = _get_or_create_user(
        db,
        name="System Admin",
        email="admin@example.com",
        role=UserRole.ADMIN,
    )
    pm, pm_created = _get_or_create_user(
        db,
        name="Priya Manager",
        email="pm@example.com",
        role=UserRole.PROJECT_MANAGER,
    )
    emp1, emp1_created = _get_or_create_user(
        db,
        name="Rahul Employee",
        email="emp@example.com",
        role=UserRole.EMPLOYEE,
    )
    emp2, emp2_created = _get_or_create_user(
        db,
        name="Anita Developer",
        email="emp2@example.com",
        role=UserRole.EMPLOYEE,
    )
    pm2, pm2_created = _get_or_create_user(
        db,
        name="Daniel Manager",
        email="pm2@example.com",
        role=UserRole.PROJECT_MANAGER,
    )
    emp3, emp3_created = _get_or_create_user(
        db,
        name="Maya Tester",
        email="emp3@example.com",
        role=UserRole.EMPLOYEE,
    )
    created_counts["users"] = sum(
        [admin_created, pm_created, emp1_created, emp2_created, pm2_created, emp3_created]
    )

    prj1, prj1_created = _get_or_create_project(
        db,
        project_name="Core Platform",
        project_code="PRJ-001",
        swon_won_number="SWON-1001",
        project_type=ProjectType.DEVELOPMENT,
        description="Core backend API and services",
        project_manager=pm,
    )
    prj2, prj2_created = _get_or_create_project(
        db,
        project_name="Internal Portal",
        project_code="PRJ-002",
        swon_won_number="WON-2002",
        project_type=ProjectType.SUPPORT,
        description="Internal enterprise tooling",
        project_manager=pm,
    )
    prj3, prj3_created = _get_or_create_project(
        db,
        project_name="Quality Assurance",
        project_code="PRJ-003",
        swon_won_number="WON-3003",
        project_type=ProjectType.TESTING,
        description="Automated and exploratory testing",
        project_manager=pm2,
    )
    created_counts["projects"] = sum([prj1_created, prj2_created, prj3_created])
    _ensure_employee_assignment(db, emp1, prj1)
    _ensure_employee_assignment(db, emp2, prj2)
    _ensure_employee_assignment(db, emp3, prj3)

    monday, _ = get_week_bounds(date.today())
    prev_monday = monday - timedelta(days=7)
    now = utc_now()
    seeded_timesheets = [
        _get_or_create_timesheet(
            db,
            employee=emp1,
            project=prj1,
            work_date=monday,
            is_billable=True,
            task="Implement REST API endpoints",
            worked_hours=8.0,
            comments="Pending manager review",
            status=TimesheetStatus.SUBMITTED,
            submitted_at=now,
        ),
        _get_or_create_timesheet(
            db,
            employee=emp1,
            project=prj1,
            work_date=prev_monday,
            is_billable=True,
            task="Database schema design",
            worked_hours=8.0,
            comments="Completed initial models",
            status=TimesheetStatus.APPROVED,
            submitted_at=now - timedelta(days=7),
        ),
        _get_or_create_timesheet(
            db,
            employee=emp1,
            project=prj1,
            work_date=monday + timedelta(days=1),
            is_billable=False,
            task="Internal documentation",
            worked_hours=4.0,
            comments="Draft entry",
            status=TimesheetStatus.DRAFT,
        ),
        _get_or_create_timesheet(
            db,
            employee=emp2,
            project=prj2,
            work_date=prev_monday,
            is_billable=True,
            task="Integration testing",
            worked_hours=8.0,
            comments="Submitted last week",
            status=TimesheetStatus.SUBMITTED,
            submitted_at=now - timedelta(days=7),
        ),
        _get_or_create_timesheet(
            db,
            employee=emp3,
            project=prj3,
            work_date=monday,
            is_billable=True,
            task="Execute quality assurance checks",
            worked_hours=6.0,
            comments="Awaiting manager review",
            status=TimesheetStatus.SUBMITTED,
            submitted_at=now,
        ),
    ]
    created_counts["timesheets"] = sum(created for _, created in seeded_timesheets)

    approved_timesheet = seeded_timesheets[1][0]
    approval_exists = db.scalar(
        select(ApprovalHistory.id).where(
            ApprovalHistory.timesheet_id == approved_timesheet.id,
            ApprovalHistory.approver_id == pm.id,
            ApprovalHistory.action == ApprovalAction.APPROVED.value,
            ApprovalHistory.comments == "Approved in initial seed",
        )
    )
    if approval_exists is None:
        approval_record = ApprovalHistory(
            timesheet=approved_timesheet,
            approver=pm,
            action=ApprovalAction.APPROVED.value,
            comments="Approved in initial seed",
        )
        db.add(approval_record)
        created_counts["approvals"] = 1

    db.commit()
    return created_counts


def main() -> None:
    init_db()
    db = get_db_manager().get_session()
    try:
        counts = seed_database(db)
        print("Database seeded successfully:", counts)
        print("Password123! is assigned only when each demo account is first created.")
        print("Demo accounts:")
        print("  - admin@example.com (ADMIN)")
        print("  - pm@example.com    (PROJECT_MANAGER)")
        print("  - emp@example.com   (EMPLOYEE)")
        print("  - emp2@example.com  (EMPLOYEE)")
        print("  - pm2@example.com   (PROJECT_MANAGER)")
        print("  - emp3@example.com  (EMPLOYEE)")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
