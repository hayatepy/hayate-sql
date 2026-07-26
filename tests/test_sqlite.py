from __future__ import annotations

import pytest

from hayate_sql import Cardinality, Column, Parameter, Query
from hayate_sql.adapters import SQLiteDatabase
from hayate_sql.database import CommandResult

SCHEMA = """\
CREATE TABLE item (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
"""

INSERT = Query(
    "insert_item",
    "INSERT INTO item (id, name) VALUES (?1, ?2)",
    Cardinality.EXEC,
    (Parameter("id", "int"), Parameter("name", "str")),
)
GET = Query(
    "get_item",
    "SELECT id, name FROM item WHERE id = ?1",
    Cardinality.MAYBE_ONE,
    (Parameter("id", "int"),),
    (Column("id", "int"), Column("name", "str")),
)
LIST = Query(
    "list_items",
    "SELECT id, name FROM item ORDER BY id",
    Cardinality.MANY,
    columns=(Column("id", "int"), Column("name", "str")),
)


async def test_sqlite_round_trip() -> None:
    async with SQLiteDatabase() as database:
        await database.executescript(SCHEMA)
        inserted = await database.run(INSERT, id=1, name="one")
        assert inserted == CommandResult(rows_affected=1)
        assert await database.run(GET, id=1) == {"id": 1, "name": "one"}
        assert await database.run(LIST) == [{"id": 1, "name": "one"}]


async def test_sqlite_transaction_commit_and_rollback() -> None:
    async with SQLiteDatabase() as database:
        await database.executescript(SCHEMA)
        async with database.transaction(mode="immediate"):
            await database.run(INSERT, id=1, name="committed")

        with pytest.raises(RuntimeError, match="abort"):
            async with database.transaction():
                await database.run(INSERT, id=2, name="rolled back")
                raise RuntimeError("abort")

        assert await database.run(LIST) == [{"id": 1, "name": "committed"}]


async def test_nested_sqlite_transaction_is_explicitly_rejected() -> None:
    async with SQLiteDatabase() as database:
        await database.executescript(SCHEMA)
        async with database.transaction():
            with pytest.raises(RuntimeError, match="nested"):
                async with database.transaction():
                    pass
