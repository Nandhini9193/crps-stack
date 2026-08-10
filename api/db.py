"""Connection pool. One engine for the whole process, created at import."""
import os
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://crps:crps@localhost:5432/crps")

engine = create_engine(
    DATABASE_URL,
    pool_size=10, max_overflow=5, pool_pre_ping=True, pool_recycle=1800,
    connect_args={"options": "-c default_transaction_read_only=on"},
    future=True,
)


def q(sql: str, **params):
    """Run a read query, return a list of dicts."""
    with engine.connect() as cx:
        return [dict(r) for r in cx.execute(text(sql), params).mappings()]


def q1(sql: str, **params):
    rows = q(sql, **params)
    return rows[0] if rows else None


def active_run_id():
    row = q1("SELECT run_id FROM serving.model_runs WHERE is_active")
    return row["run_id"] if row else None
