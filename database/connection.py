import sqlite3
import threading
from pathlib import Path
from typing import Generator, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "timesheet.db"


class DatabaseManager:
    """Thread-safe Singleton managing SQLite configuration, schema, and connections."""

    _instance: Optional["DatabaseManager"] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls, db_path: Path = DEFAULT_DB_PATH) -> "DatabaseManager":
        if cls._instance is None:
            with cls._lock:
                # Double-checked locking to prevent race conditions across threads
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._initialized = False
                    cls._instance = instance
        return cls._instance

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        if self._initialized:
            return
        self.db_path = db_path
        self._initialized = True

    def get_connection(self) -> sqlite3.Connection:
        """Return a configured SQLite connection with FK enforcement and Row factory."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def init_db(self) -> None:
        """Create initial relational tables if they do not exist."""
        conn = self.get_connection()
        try:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL UNIQUE,
                        password_hash TEXT NOT NULL,
                        role TEXT NOT NULL CHECK(role IN ('EMPLOYEE', 'APPROVER', 'ADMIN')),
                        approver_id INTEGER NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (approver_id) REFERENCES users(id) ON DELETE SET NULL
                    );

                    CREATE TABLE IF NOT EXISTS timesheets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        week_start_date TEXT NOT NULL,
                        week_end_date TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'DRAFT'
                            CHECK(status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')),
                        total_hours REAL NOT NULL DEFAULT 0.0 CHECK(total_hours >= 0),
                        rejection_reason TEXT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(user_id, week_start_date),
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS timesheet_entries (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timesheet_id INTEGER NOT NULL,
                        work_date TEXT NOT NULL,
                        project_name TEXT NOT NULL,
                        description TEXT NULL,
                        hours REAL NOT NULL CHECK(hours > 0 AND hours <= 24),
                        FOREIGN KEY (timesheet_id) REFERENCES timesheets(id) ON DELETE CASCADE
                    );
                    """
                )
        finally:
            conn.close()


# Singleton accessor
db_manager = DatabaseManager()


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI dependency yielding a scoped DB connection from the Singleton manager."""
    conn = db_manager.get_connection()
    try:
        yield conn
    finally:
        conn.close()

'''
python -c "
from database.connection import DatabaseManager, db_manager
assert DatabaseManager() is db_manager, 'Singleton check failed'
db_manager.init_db()
print('Singleton verified & DB initialized.')
"
sqlite3 timesheet.db ".tables"

'''