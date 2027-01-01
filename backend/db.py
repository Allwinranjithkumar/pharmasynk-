"""Database connection and schema."""
import os
from pathlib import Path

from sqlalchemy import create_engine, text


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Example: postgresql://user:password@localhost:5432/pcss_data"
        )
    # Some hosts hand out the older "postgres://" form
    return url.replace("postgres://", "postgresql://", 1)


# All timestamps are written in UTC
engine = create_engine(
    database_url(), pool_pre_ping=True, connect_args={"options": "-c timezone=utc"}
)


def init_db() -> None:
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        # One starter at a time, so two server processes cannot race
        conn.execute(text("SELECT pg_advisory_xact_lock(727274)"))
        conn.exec_driver_sql(schema)
