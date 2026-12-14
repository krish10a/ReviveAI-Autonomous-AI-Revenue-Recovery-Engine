import os
import logging
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_SQLITE_URL = "sqlite:///./revive.db"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)
DB_FALLBACK_ACTIVE = False
DB_FALLBACK_REASON = None


def _build_engine(url: str):
    if "sqlite" in url:
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    return create_engine(url, connect_args={"connect_timeout": 4})


engine = _build_engine(DATABASE_URL)

# If a remote PostgreSQL URL is unreachable at startup (e.g. expired demo DB),
# fall back to local SQLite unless STRICT_DATABASE=true or running in test mode.
if (
    "sqlite" not in DATABASE_URL
    and os.getenv("ENVIRONMENT", "").lower() not in ("test", "testing")
    and os.getenv("STRICT_DATABASE", "false").lower() != "true"
):
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
    except Exception as exc:
        DB_FALLBACK_ACTIVE = True
        DB_FALLBACK_REASON = str(exc).splitlines()[0]
        logger.warning(
            "Configured PostgreSQL unreachable (%s). Falling back to SQLite (%s).",
            DB_FALLBACK_REASON,
            DEFAULT_SQLITE_URL,
        )
        DATABASE_URL = DEFAULT_SQLITE_URL
        engine = _build_engine(DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
