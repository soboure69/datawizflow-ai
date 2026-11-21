import time

import pytest

from sqlalchemy import text

from services.sql_executor import SQLExecutor


def test_sql_executor_can_connect_and_select_one() -> None:
    executor = SQLExecutor("sqlite+pysqlite:///:memory:")
    executor.test_connection()

    res = executor.execute("SELECT 1 AS ok")
    assert res.columns == ["ok"]
    assert res.rows == [(1,)]


def test_sqlite_interrupts_runaway_query() -> None:
    executor = SQLExecutor("sqlite+pysqlite:///:memory:")
    started = time.perf_counter()
    with pytest.raises(TimeoutError):
        executor.execute(
            "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT x FROM c",
            timeout=1,
        )
    assert time.perf_counter() - started < 5
    follow_up = executor.execute("SELECT 1 AS ok", timeout=5)
    assert follow_up.rows == [(1,)]


def test_max_rows_stops_the_read() -> None:
    executor = SQLExecutor("sqlite+pysqlite:///:memory:")
    with executor.engine.begin() as conn:
        conn.execute(text("CREATE TABLE nums (n INTEGER)"))
        conn.execute(text("INSERT INTO nums (n) VALUES (1), (2), (3), (4)"))
    result = executor.execute("SELECT n FROM nums ORDER BY n", max_rows=2)
    assert result.rows == [(1,), (2,)]