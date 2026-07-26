from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import hayate_sql.check as check_module
from hayate_sql import Cardinality, Column, Query
from hayate_sql.migrations import Migration


class FakeTransaction:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def start(self) -> None:
        self.connection.transaction_depth += 1
        self.connection.starts += 1

    async def rollback(self) -> None:
        self.connection.transaction_depth -= 1
        self.connection.rollbacks += 1


class FakePrepared:
    def get_attributes(self) -> list[Any]:
        return [SimpleNamespace(name="id")]


class FakeConnection:
    def __init__(self) -> None:
        self.transaction_depth = 0
        self.starts = 0
        self.rollbacks = 0
        self.prepared: list[str] = []
        self.executed: list[str] = []
        self.closed = False

    def transaction(self) -> FakeTransaction:
        return FakeTransaction(self)

    async def execute(self, sql: str) -> str:
        self.executed.append(sql)
        if "broken migration" in sql:
            raise RuntimeError("migration syntax error")
        return "CREATE TABLE"

    async def prepare(self, sql: str) -> FakePrepared:
        self.prepared.append(sql)
        if "broken" in sql:
            raise RuntimeError("syntax error")
        return FakePrepared()

    async def close(self) -> None:
        self.closed = True


async def test_postgres_check_isolates_each_failure_with_a_savepoint(monkeypatch) -> None:
    connection = FakeConnection()

    async def connect(database_url: str) -> FakeConnection:
        assert database_url == "postgresql://test"
        return connection

    monkeypatch.setattr(
        check_module,
        "import_module",
        lambda name: SimpleNamespace(connect=connect),
    )
    bad = Query(
        "bad",
        "SELECT broken",
        Cardinality.ONE,
        columns=(Column("id", "int"),),
    )
    good = Query(
        "good",
        "SELECT id",
        Cardinality.ONE,
        columns=(Column("id", "int"),),
    )

    failures = await check_module.check_postgres(
        [(Path("bad.sql"), bad), (Path("good.sql"), good)],
        database_url="postgresql://test",
    )

    assert [failure.query_name for failure in failures] == ["bad"]
    assert connection.prepared == ["SELECT broken", "SELECT id"]
    assert connection.starts == 3  # outer transaction plus one savepoint per query
    assert connection.rollbacks == 3
    assert connection.transaction_depth == 0
    assert connection.closed


async def test_postgres_check_reports_migration_before_preparing_queries(monkeypatch) -> None:
    connection = FakeConnection()

    async def connect(database_url: str) -> FakeConnection:
        return connection

    monkeypatch.setattr(
        check_module,
        "import_module",
        lambda name: SimpleNamespace(connect=connect),
    )
    migration = Migration(
        Path("migrations/0002_broken.sql"),
        2,
        "0002",
        "broken migration",
    )
    query = Query(
        "good",
        "SELECT id",
        Cardinality.ONE,
        columns=(Column("id", "int"),),
    )

    failures = await check_module.check_postgres(
        [(Path("good.sql"), query)],
        database_url="postgresql://test",
        migrations=[migration],
    )

    assert [(failure.path, failure.query_name) for failure in failures] == [
        (migration.path, "migration 0002")
    ]
    assert connection.prepared == []
    assert connection.transaction_depth == 0
    assert connection.rollbacks == 1
    assert connection.closed
