import sqlite3
from fastapi import APIRouter, Depends
from database.connection import get_db
from models.user import UserModel
from schemas.user_schema import UserResponse

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/", response_model=list[UserResponse])
def list_users(conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    users = UserModel.get_all(conn)

    # Print retrieved database records in the server console (Phase 3 requirement)
    print(f"[GET /users] Retrieved {len(users)} user(s):")
    for user in users:
        print(f"  -> {user}")

    return users
