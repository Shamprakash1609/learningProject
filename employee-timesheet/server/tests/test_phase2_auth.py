from datetime import datetime, timedelta, timezone
import jwt

from helpers.config import settings
from helpers.constants import UserRole
from tests.conftest import create_test_user


def test_successful_login_and_profile(client, db_session):
    create_test_user(
        db_session,
        name="Alice Employee",
        email="alice@example.com",
        password="SecretPassword1!",
        role=UserRole.EMPLOYEE,
    )

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "SecretPassword1!"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["email"] == "alice@example.com"
    assert "password_hash" not in data["user"]

    profile_resp = client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert profile_resp.status_code == 200
    assert profile_resp.json()["name"] == "Alice Employee"


def test_login_invalid_credentials(client, db_session):
    create_test_user(db_session, name="Bob", email="bob@example.com", password="Correct1!")

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401


def test_inactive_account_login(client, db_session):
    create_test_user(
        db_session,
        name="Inactive User",
        email="inactive@example.com",
        password="Password123!",
        is_active=False,
    )

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "Password123!"},
    )
    assert resp.status_code == 403


def test_invalid_and_expired_jwt(client, db_session):
    user = create_test_user(db_session, name="Carol", email="carol@example.com")

    # Missing header
    assert client.get("/api/v1/auth/profile").status_code == 401

    # Invalid JWT
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )

    # Expired JWT
    expired_payload = {
        "sub": str(user.id),
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
        "type": "access",
        "iat": datetime.now(timezone.utc) - timedelta(minutes=30),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=15),
    }
    expired_token = jwt.encode(expired_payload, settings.ACCESS_TOKEN_SECRET, algorithm="HS256")
    resp = client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp.status_code == 401


def test_logout_revokes_jwt(client, db_session):
    create_test_user(db_session, name="Dave", email="dave@example.com", password="Password123!")
    login_data = client.post(
        "/api/v1/auth/login",
        json={"email": "dave@example.com", "password": "Password123!"},
    ).json()

    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    assert client.get("/api/v1/auth/profile", headers=headers).status_code == 200

    logout_resp = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200

    # Revoked token must be rejected
    assert client.get("/api/v1/auth/profile", headers=headers).status_code == 401


def test_refresh_token_rotation(client, db_session):
    create_test_user(db_session, name="Eve", email="eve@example.com", password="Password123!")
    login_data = client.post(
        "/api/v1/auth/login",
        json={"email": "eve@example.com", "password": "Password123!"},
    ).json()

    old_access = login_data["access_token"]
    old_refresh = login_data["refresh_token"]

    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert refresh_resp.status_code == 200
    new_data = refresh_resp.json()
    assert new_data["access_token"] != old_access
    assert new_data["refresh_token"] != old_refresh

    # Old refresh token cannot be reused
    reuse_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert reuse_resp.status_code == 401

    # Old access token is also revoked on rotation
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {old_access}"},
        ).status_code
        == 401
    )

    # New access token works
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {new_data['access_token']}"},
        ).status_code
        == 200
    )


def test_reset_password_with_email_and_new_password(client, db_session):
    create_test_user(db_session, name="Frank", email="frank@example.com", password="OldPassword1!")

    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": "frank@example.com", "password": "OldPassword1!"},
    ).json()

    payload = {
        "email": "frank@example.com",
        "new_password": "NewPassword2!",
    }
    assert client.post("/api/v1/auth/reset-password", json=payload).status_code == 401

    old_headers = {"Authorization": f"Bearer {old_login['access_token']}"}
    another_account = client.post(
        "/api/v1/auth/reset-password",
        headers=old_headers,
        json={"email": "other@example.com", "new_password": "NewPassword2!"},
    )
    assert another_account.status_code == 403

    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        headers=old_headers,
        json=payload,
    )
    assert reset_resp.status_code == 200, reset_resp.text

    # Old access token must now be revoked
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {old_login['access_token']}"},
        ).status_code
        == 401
    )

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "frank@example.com", "password": "OldPassword1!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "frank@example.com", "password": "NewPassword2!"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"email": "missing@example.com", "new_password": "NewPassword2!"},
        ).status_code
        == 401
    )
