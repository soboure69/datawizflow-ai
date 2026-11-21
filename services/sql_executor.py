from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from utils.sql_safety import validate_readonly_sql


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]


class SQLExecutor:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._engine: Engine = create_engine(database_url, future=True, pool_pre_ping=True)
        if self._engine.dialect.name == "mssql":
            self._install_mssql_timeout()

    def _install_mssql_timeout(self) -> None:
        engine = self._engine

        @event.listens_for(engine, "before_cursor_execute")
        def _set_cursor_timeout(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
            seconds = 30
            if context is not None:
                seconds = int(getattr(context, "execution_options", {}).get("statement_timeout", 30))
            if hasattr(cursor, "timeout"):
                cursor.timeout = seconds

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def database_url(self) -> str:
        return self._database_url

    def test_connection(self) -> None:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    def get_schema(self) -> str:
        from services.schema_service import describe_schema
        return describe_schema(self._database_url)

    def get_dialect(self) -> str:
        from services.schema_service import dialect_label
        return dialect_label(self._database_url, engine=self._engine)

    def explain(self, sql: str) -> None:
        validate_readonly_sql(sql)
        with self._engine.connect() as conn:
            disarm = self._configure_readonly_connection(conn, 30)
            try:
                if self._engine.dialect.name == "mssql":
                    conn.exec_driver_sql("SET NOEXEC ON")
                    try:
                        conn.execute(text(sql))
                    finally:
                        conn.exec_driver_sql("SET NOEXEC OFF")
                else:
                    conn.execute(text(f"EXPLAIN {sql}"))
            finally:
                disarm()

    def execute(
        self, sql: str, params: Optional[dict[str, Any]] = None, *, timeout: Optional[float] = None,
        max_rows: Optional[int] = None,
    ) -> QueryResult:
        validate_readonly_sql(sql)
        seconds = max(1, int(timeout or 30))
        with self._engine.connect() as conn:
            disarm = self._configure_readonly_connection(conn, seconds)
            try:
                limited = conn.execution_options(statement_timeout=seconds)
                result = limited.execute(text(sql), params or {})
                if result.returns_rows:
                    rows = result.fetchmany(max_rows) if max_rows else result.fetchall()
                    return QueryResult(columns=list(result.keys()), rows=[tuple(row) for row in rows])
                return QueryResult(columns=[], rows=[])
            except OperationalError as exc:
                if self._engine.dialect.name == "sqlite" and "interrupt" in str(exc).lower():
                    raise TimeoutError(f"La requête a dépassé le délai ({seconds} s).") from exc
                raise
            finally:
                disarm()

    def _configure_readonly_connection(self, conn: Any, timeout: Optional[float]) -> Callable[[], None]:
        """Use server-side limits; a least-privilege database role is still mandatory."""
        seconds = max(1, int(timeout or 30))
        dialect = self._engine.dialect.name
        if dialect == "sqlite":
            conn.exec_driver_sql("PRAGMA query_only = ON")
            return _arm_sqlite_timeout(conn, seconds)
        if dialect == "postgresql":
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET LOCAL statement_timeout = {seconds * 1000}")
        elif dialect == "mysql":
            conn.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET SESSION MAX_EXECUTION_TIME = {seconds * 1000}")
        return _noop


def _noop() -> None:
    return None


def _dbapi(conn: Any) -> Any:
    proxied = conn.connection
    return getattr(proxied, "dbapi_connection", None) or getattr(proxied, "driver_connection", proxied)


def _arm_sqlite_timeout(conn: Any, seconds: int) -> Callable[[], None]:
    raw = _dbapi(conn)
    deadline = time.monotonic() + seconds

    def handler() -> int:
        return 1 if time.monotonic() >= deadline else 0

    raw.set_progress_handler(handler, 100)

    def disarm() -> None:
        raw.set_progress_handler(None, 0)

    return disarm
