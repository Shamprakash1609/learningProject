import hashlib
from datetime import datetime, timezone
from database.connection import db_manager


def _placeholder_hash(raw_password: str) -> str:
    """Temporary SHA-256 hash until Phase 6 (proper bcrypt/argon2 auth)."""
    return hashlib.sha256(raw_password.encode("utf-8")).hexdigest()


def seed_users() -> None:
    """Populate initial Admin, Approver, and Employee records idempotently."""
    db_manager.init_db()
    conn = db_manager.get_connection()
    now = datetime.now(timezone.utc).isoformat()

    try:
        with conn:
            # 1. Seed Admin (no approver)
            conn.execute(
                """
                INSERT OR IGNORE INTO users (name, email, password_hash, role, approver_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "System Admin",
                    "admin@company.com",
                    _placeholder_hash("admin123"),
                    "ADMIN",
                    None,
                    now,
                ),
            )

            # 2. Seed Approver (no approver)
            conn.execute(
                """
                INSERT OR IGNORE INTO users (name, email, password_hash, role, approver_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "Arjun Menon",
                    "arjun.approver@company.com",
                    _placeholder_hash("approver123"),
                    "APPROVER",
                    None,
                    now,
                ),
            )

            # Fetch Approver's generated ID to wire self-referencing FK
            approver_row = conn.execute(
                "SELECT id FROM users WHERE email = ?",
                ("arjun.approver@company.com",),
            ).fetchone()
            approver_id = approver_row["id"] if approver_row else None

            # 3. Seed Employees assigned to the Approver
            employees = [
                (
                    "Priya Nair",
                    "priya.emp@company.com",
                    _placeholder_hash("emp123"),
                    "EMPLOYEE",
                    approver_id,
                    now,
                ),
                (
                    "Karthik Subramanian",
                    "karthik.emp@company.com",
                    _placeholder_hash("emp123"),
                    "EMPLOYEE",
                    approver_id,
                    now,
                ),
            ]

            conn.executemany(
                """
                INSERT OR IGNORE INTO users (name, email, password_hash, role, approver_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                employees,
            )

        # Print seeded records to verify
        rows = conn.execute(
            "SELECT id, name, email, role, approver_id, created_at FROM users"
        ).fetchall()
        print(f"Seed complete. Total users in DB: {len(rows)}")
        for row in rows:
            print(dict(row))
    finally:
        conn.close()


if __name__ == "__main__":
    seed_users()
