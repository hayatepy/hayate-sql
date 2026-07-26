from __future__ import annotations

from typing import Any

import pytest

from hayate_sql import Cardinality, Column, Parameter, Query
from hayate_sql.adapters import AsyncpgDatabase
from hayate_sql.database import CommandResult


class FakeTransaction:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *exc_info: object) -> None:
        return None


class FakeConnection:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, tuple[Any, ...]]] = []

    async def fetch(self, sql: str, *values: Any) -> list[dict[str, Any]]:
        self.calls.append(("fetch", sql, values))
        return [{"id": values[0], "name": "postgres"}]

    async def execute(self, sql: str, *values: Any) -> str:
        self.calls.append(("execute", sql, values))
        return "UPDATE 3"

    def transaction(self, **options: Any) -> FakeTransaction:
        self.calls.append(("transaction", repr(options), ()))
        return FakeTransaction()


async def test_asyncpg_adapter_preserves_postgres_placeholders() -> None:
    connection = FakeConnection()
    database = AsyncpgDatabase(connection)
    query = Query(
        "get_item",
        "SELECT id, name FROM item WHERE id = $1",
        Cardinality.ONE,
        (Parameter("id", "int"),),
        (Column("id", "int"), Column("name", "str")),
    )

    assert await database.run(query, id=7) == {"id": 7, "name": "postgres"}
    assert connection.calls == [("fetch", "SELECT id, name FROM item WHERE id = $1", (7,))]


async def test_asyncpg_execute_and_native_transaction() -> None:
    connection = FakeConnection()
    database = AsyncpgDatabase(connection)
    update = Query(
        "update",
        "UPDATE item SET name = $1",
        Cardinality.EXEC,
        (Parameter("name", "str"),),
    )

    async with database.transaction(isolation="serializable"):
        result = await database.run(update, name="new")

    assert result == CommandResult(rows_affected=3)


def test_pool_cannot_pretend_to_offer_connection_transaction() -> None:
    database = AsyncpgDatabase(object())
    with pytest.raises(RuntimeError, match="Connection"):
        database.transaction()
