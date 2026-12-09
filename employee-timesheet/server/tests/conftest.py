from contextlib import asynccontextmanager
import pytest
from fastapi.testclient import TestClient

from database.databasemanager import DatabaseManager, get_db
from helpers.constants import UserRole
from helpers.security import hash_password
from models.employee_project_assignment_model import EmployeeProjectAssignment
from main import app
from models.user_model import User


@asynccontextmanager
async def _test_lifespan(_app):
    yield


@pytest.fixture()
def test_db_manager(tmp_path):
    db_path = tmp_path / "test_app.db"
    manager = DatabaseManager(f"sqlite:///{db_path}")
    manager.create_tables()
    yield manager
    manager.engine.dispose()


@pytest.fixture()
def db_session(test_db_manager):
    session = test_db_manager.get_session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_db_manager, monkeypatch):
    def override_get_db():
        yield from test_db_manager.get_db()

    monkeypatch.setattr(app.router, "lifespan_context", _test_lifespan)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def create_test_user(
    db_session,
    *,
    name: str,
    email: str,
    password: str = "Password123!",
    role: UserRole = UserRole.EMPLOYEE,
    is_active: bool = True,
) -> User:
    user = User(
        name=name,
        email=email.lower(),
        password_hash=hash_password(password),
        role=role.value,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def assign_employee_to_project(db_session, employee: User, project) -> None:
    assignment = db_session.get(EmployeeProjectAssignment, employee.id)
    if assignment is None:
        db_session.add(
            EmployeeProjectAssignment(employee=employee, project=project)
        )
    else:
        assignment.project = project
    db_session.commit()
