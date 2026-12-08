import sqlite3
from typing import Any


class UserModel:
    """Data access layer for the users table using raw SQLite queries."""

    @staticmethod
    def get_all(conn: sqlite3.Connection) -> list[dict[str, Any]]:
        cursor = conn.execute(
            """
            SELECT id, name, email, role, approver_id, created_at
            FROM users
            ORDER BY id ASC
            """
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
