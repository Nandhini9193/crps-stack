"""Single place where the database URL is resolved. Used by every ML job."""
import os
from sqlalchemy import create_engine

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://crps:crps@localhost:5432/crps")

def engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
