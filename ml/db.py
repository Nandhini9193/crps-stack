"""
Single place where the database URL is resolved.
Used by every ML job.
"""

import os
from sqlalchemy import create_engine

# Read DATABASE_URL from environment if it exists,
# otherwise use the same credentials as Docker.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://crps:change-me-before-anything-leaves-your-laptop@localhost:5432/crps"
)


def engine():
    return create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        future=True,
    )