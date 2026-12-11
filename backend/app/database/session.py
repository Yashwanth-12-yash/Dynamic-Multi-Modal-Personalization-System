"""SQLAlchemy engine, session factory, and database connectivity checks."""

from contextlib import contextmanager
from typing import Any, Dict, Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings
from app.core.exceptions import DatabaseUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""


class DatabaseManager:
    """Manages SQLAlchemy engine and session lifecycle."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.engine: Optional[Engine] = None
        self.SessionLocal: Optional[sessionmaker[Session]] = None
        self.active_url: str = self.settings.database_url
        self.degraded_sqlite: bool = False
        self.last_error: Optional[str] = None
        self.primary_mysql_error: Optional[str] = None

    def init_engine(self, override_url: Optional[str] = None) -> Engine:
        """Create SQLAlchemy engine for MySQL 8 (or explicit test/dev SQLite URL)."""
        url = override_url or self.settings.database_url
        self.active_url = url
        self.degraded_sqlite = url.startswith("sqlite")

        if url.startswith("sqlite"):
            db_path = url.replace("sqlite:///", "", 1)
            if db_path != ":memory:":
                from pathlib import Path

                resolved = self.settings.resolve_path(db_path)
                resolved.parent.mkdir(parents=True, exist_ok=True)
                url = f"sqlite:///{resolved}"
                self.active_url = url
            engine = create_engine(
                url,
                connect_args={"check_same_thread": False, "timeout": 30},
                echo=self.settings.db_echo,
            )

            @event.listens_for(engine, "connect")
            def _configure_sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.close()
        else:
            connect_args = {"charset": "utf8mb4"} if "pymysql" in url else {}
            engine = create_engine(
                url,
                pool_size=self.settings.db_pool_size,
                max_overflow=self.settings.db_max_overflow,
                pool_pre_ping=True,
                pool_recycle=1800,
                connect_args=connect_args,
                echo=self.settings.db_echo,
            )

        self.engine = engine
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        return engine

    def verify_connection(self) -> bool:
        """Verify live DB connectivity, optionally falling back only when explicitly enabled."""
        if self.engine is None:
            self.init_engine()
        assert self.engine is not None

        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            self.last_error = None
            if not self.degraded_sqlite:
                self.primary_mysql_error = None
            return True
        except Exception as exc:
            self.last_error = str(exc)
            if not self.active_url.startswith("sqlite"):
                self.primary_mysql_error = str(exc)
            logger.error("Primary database connection failed: %s", exc)
            if (
                self.settings.allow_sqlite_fallback
                and not self.active_url.startswith("sqlite")
            ):
                logger.warning(
                    "ALLOW_SQLITE_FALLBACK=true; switching development session to SQLite."
                )
                self.init_engine(self.settings.sqlite_fallback_url)
                self.degraded_sqlite = True
                try:
                    with self.engine.connect() as conn:
                        conn.execute(text("SELECT 1"))
                    self.last_error = None
                    return True
                except Exception as fallback_exc:
                    self.last_error = str(fallback_exc)
                    return False
            return False

    def status_detail(self, db_ok: Optional[bool] = None) -> Dict[str, Any]:
        """Return honest database status distinguishing MySQL 8 from SQLite fallback."""
        ok = self.verify_connection() if db_ok is None else db_ok
        dialect = self.engine.dialect.name if self.engine is not None else "unknown"
        mysql_connected = bool(ok and not self.degraded_sqlite and dialect == "mysql")
        return {
            "available": ok,
            "mysql_connected": mysql_connected,
            "dialect": "sqlite_fallback" if self.degraded_sqlite else dialect,
            "mode": "sqlite_development_fallback" if self.degraded_sqlite else "mysql8_primary",
            "error": self.primary_mysql_error or self.last_error,
        }

    def create_tables(self) -> None:
        """Create ORM tables if they do not exist."""
        if self.engine is None:
            self.init_engine()
        assert self.engine is not None
        Base.metadata.create_all(bind=self.engine)

    @contextmanager
    def session_scope(self) -> Generator[Session, None, None]:
        """Provide a transactional session scope."""
        if self.SessionLocal is None:
            self.init_engine()
        assert self.SessionLocal is not None
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


db_manager = DatabaseManager()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding an active SQLAlchemy session."""
    if db_manager.SessionLocal is None:
        db_manager.init_engine()
    if db_manager.SessionLocal is None:
        raise DatabaseUnavailableError("Database session factory is not initialized.")

    db = db_manager.SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        yield db
    except DatabaseUnavailableError:
        raise
    except Exception as exc:
        db.rollback()
        if "OperationalError" in type(exc).__name__ or "InterfaceError" in type(exc).__name__:
            raise DatabaseUnavailableError(
                "Database connection failed. Verify MySQL 8 is running and credentials are configured."
            ) from exc
        raise
    finally:
        db.close()
