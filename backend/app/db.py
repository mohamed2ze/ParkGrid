import logging
import time
from psycopg import OperationalError
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from app.config import Settings
from app.schema import SCHEMA_AND_SEED_SQL

logger = logging.getLogger(__name__)

# Stable advisory lock key so multi-replica K8s startups serialize DDL & seeding.
SCHEMA_ADVISORY_LOCK_ID = 842109


def create_pool(settings: Settings) -> ConnectionPool:
    """Create and open a PostgreSQL connection pool with bounded startup retries."""
    pool = ConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        open=False,
        kwargs={"row_factory": dict_row, "connect_timeout": 5},
    )

    last_error: Exception | None = None
    for attempt in range(1, 16):
        try:
            pool.open(wait=True, timeout=5.0)
            return pool
        except (OperationalError, PoolTimeout) as exc:
            last_error = exc
            logger.warning("Database not ready (attempt %s/15): %s", attempt, exc)
            time.sleep(min(attempt * 0.5, 3.0))

    pool.close()
    raise RuntimeError("Could not connect to PostgreSQL during startup") from last_error


def ensure_schema_and_seed(pool: ConnectionPool) -> None:
    """Apply idempotent schema DDL and initial parking slot seed data."""
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_ADVISORY_LOCK_ID,))
            conn.execute(SCHEMA_AND_SEED_SQL)
