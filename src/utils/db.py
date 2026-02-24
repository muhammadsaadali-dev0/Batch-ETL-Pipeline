"""
Thread-safe PostgreSQL connection pool wrapper.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

import psycopg2
import psycopg2.extras
from psycopg2 import pool as pg_pool

from config.settings import dw_config
from src.utils.logger import get_logger

logger = get_logger(__name__)

_pool: pg_pool.ThreadedConnectionPool | None = None


def _get_pool() -> pg_pool.ThreadedConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        logger.info("Initialising connection pool", extra={"host": dw_config.host, "db": dw_config.dbname})
        _pool = pg_pool.ThreadedConnectionPool(
            minconn=dw_config.pool_min,
            maxconn=dw_config.pool_max,
            dsn=dw_config.dsn,
        )
    return _pool


@contextmanager
def get_connection() -> Generator[psycopg2.extensions.connection, None, None]:
    """Yield a connection from the pool; auto-commit or rollback on exit."""
    p = _get_pool()
    conn = p.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        p.putconn(conn)


@contextmanager
def get_cursor(
    cursor_factory=psycopg2.extras.RealDictCursor,
) -> Generator[psycopg2.extensions.cursor, None, None]:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            yield cur


def execute_values(table: str, columns: list[str], rows: list[tuple]) -> int:
    """Bulk insert using psycopg2.extras.execute_values. Returns rows inserted."""
    if not rows:
        return 0
    col_str = ", ".join(columns)
    sql = f"INSERT INTO {table} ({col_str}) VALUES %s ON CONFLICT DO NOTHING"
    with get_connection() as conn:
        with conn.cursor() as cur:
            psycopg2.extras.execute_values(cur, sql, rows, page_size=500)
            return cur.rowcount
