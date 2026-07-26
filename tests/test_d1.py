from __future__ import annotations

import sqlite3

from hayate_sql import Cardinality, Column, Parameter, Query
from hayate_sql.adapters import D1Database
from hayate_sql.database import CommandResult


class Result:
    def __init__(self, rows: list[dict[str, object]], changes: int) -> None:
        self.results = rows
        self.meta = {"changes": changes}


class Statement:
    def __init__(
        self,
        connection: sqlite3.Connection,
        sql: str,
        values: tuple[object, ...] = (),
    ) -> None:
        self.connection = connection
        self.sql = sql
        self.values = values

    def bind(self, *values: object) -> Statement:
        return Statement(self.connection, self.sql, values)

    async def all(self) -> Result:
        cursor = self.connection.execute(self.sql, self.values)
        return Result([dict(row) for row in cursor.fetchall()], cursor.rowcount)

    async def run(self) -> Result:
        cursor = self.connection.execute(self.sql, self.values)
        self.connection.commit()
        return Result([], cursor.rowcount)


class Session:
    def __init__(self, connection: sqlite3.Connection, bookmark: str) -> None:
        self.connection = connection
        self._bookmark = bookmark

    def prepare(self, sql: str) -> Statement:
        return Statement(self.connection, sql)

    def getBookmark(self) -> str:
        return self._bookmark


class Binding:
    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        self.session_constraint: str | None = None

    def prepare(self, sql: str) -> Statement:
        return Statement(self.connection, sql)

    def withSession(self, constraint: str | None = None) -> Session:
        self.session_constraint = constraint
        return Session(self.connection, "bookmark-1")


async def test_d1_uses_prepare_bind_all_and_run() -> None:
    binding = Binding()
    database = D1Database(binding)
    insert = Query(
        "insert",
        "INSERT INTO item (id, name) VALUES (?1, ?2)",
        Cardinality.EXEC,
        (Parameter("id", "int"), Parameter("name", "str")),
    )
    get = Query(
        "get",
        "SELECT id, name FROM item WHERE id = ?1",
        Cardinality.ONE,
        (Parameter("id", "int"),),
        (Column("id", "int"), Column("name", "str")),
    )

    assert await database.run(insert, id=1, name="edge") == CommandResult(rows_affected=1)
    assert await database.run(get, id=1) == {"id": 1, "name": "edge"}


def test_d1_sessions_and_bookmarks_remain_explicit() -> None:
    binding = Binding()
    database = D1Database(binding)

    session = database.with_session("first-primary")
    assert binding.session_constraint == "first-primary"
    assert session.bookmark() == "bookmark-1"
