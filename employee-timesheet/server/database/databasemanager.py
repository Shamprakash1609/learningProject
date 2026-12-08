from datetime import datetime, timezone
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from helpers.config import settings

# Global singleton holder for the primary application DatabaseManager instance
_db_instance = None


def utc_now() -> datetime:
    """Return current UTC datetime as naive datetime for consistent SQLite comparisons."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class DatabaseManager:
    """Singleton database manager for the SQLite engine and SQLAlchemy sessions."""

    def __new__(cls, database_url: str | None = None):
        global _db_instance
        if database_url is None:
            if _db_instance is None:
                _db_instance = super().__new__(cls)
            return _db_instance
        return super().__new__(cls)

    def __init__(self, database_url: str | None = None):
        if getattr(self, "_initialized", False) and database_url is None:
            return

        self.database_url = database_url or settings.DATABASE_URL
        connect_args = {"check_same_thread": False} if self.database_url.startswith("sqlite") else {}

        self.engine = create_engine(
            self.database_url,
            connect_args=connect_args,
            echo=False,
        )

        if self.database_url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        self._initialized = True

    def create_tables(self) -> None:
        """Create all tables registered on Base metadata."""
        import models  # noqa: F401 - register all ORM models before create_all
        Base.metadata.create_all(bind=self.engine)
        self._migrate_legacy_otp_columns()

    def _migrate_legacy_otp_columns(self) -> None:
        if self.engine.dialect.name != "sqlite":
            return

        with self.engine.begin() as connection:
            inspector = inspect(connection)
            if not inspector.has_table("tokens"):
                return

            columns = {
                column["name"] for column in inspector.get_columns("tokens")
            }
            legacy_columns = {"otp_hash", "otp_expires_at", "otp_verified"}
            if not columns.intersection(legacy_columns):
                return

            connection.exec_driver_sql(
                """
                CREATE TABLE tokens_new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    access_token VARCHAR(512) NOT NULL,
                    refresh_token VARCHAR(512) NOT NULL,
                    is_revoked BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL,
                    expires_at DATETIME NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            connection.exec_driver_sql(
                """
                INSERT INTO tokens_new (
                    id, user_id, access_token, refresh_token, is_revoked,
                    created_at, expires_at
                )
                SELECT
                    id, user_id, access_token, refresh_token, is_revoked,
                    created_at, expires_at
                FROM tokens
                """
            )
            connection.exec_driver_sql("DROP TABLE tokens")
            connection.exec_driver_sql("ALTER TABLE tokens_new RENAME TO tokens")

            tokens_table = Base.metadata.tables["tokens"]
            for index in tokens_table.indexes:
                index.create(bind=connection, checkfirst=True)

    def get_session(self) -> Session:
        """Return a new SQLAlchemy Session."""
        return self.SessionLocal()

    def get_db(self):
        """Yield a database session per request and close it afterwards."""
        db = self.get_session()
        try:
            yield db
        finally:
            db.close()


def get_db_manager() -> DatabaseManager:
    """Return the global singleton DatabaseManager instance."""
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseManager()
    return _db_instance


def init_db() -> None:
    """Initialize all SQLite tables using the global DatabaseManager."""
    global _db_instance
    _db_instance = get_db_manager()
    _db_instance.create_tables()


def get_db():
    """FastAPI dependency providing a SQLite session from the global DatabaseManager."""
    global _db_instance
    _db_instance = get_db_manager()
    yield from _db_instance.get_db()


db_manager = get_db_manager()
