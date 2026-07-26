"""Cloudflare D1 adapter using the binding's native prepare/bind API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..database import BaseDatabase, CommandResult, Observer, Row


class D1Database(BaseDatabase):
    """Wrap a D1Database or D1DatabaseSession JS binding.

    Transactions are intentionally absent: D1's Sessions/bookmarks and batch
    behavior are not equivalent to a PostgreSQL or SQLite transaction.
    """

    def __init__(self, database: Any, *, observer: Observer | None = None) -> None:
        super().__init__(observer=observer)
        self.raw = database

    def with_session(self, constraint_or_bookmark: str | None = None) -> D1Database:
        session = (
            self.raw.withSession()
            if constraint_or_bookmark is None
            else self.raw.withSession(constraint_or_bookmark)
        )
        return D1Database(session, observer=self.observer)

    def bookmark(self) -> str | None:
        getter = getattr(self.raw, "getBookmark", None)
        if getter is None:
            raise RuntimeError("bookmark() requires a D1DatabaseSession")
        value = getter()
        return None if value is None else str(value)

    async def _fetch(self, sql: str, values: Sequence[Any]) -> list[Row]:
        statement = self._statement(sql, values)
        result = await statement.all()
        raw_rows = _get(result, "results")
        if raw_rows is None:
            return []
        converted = _to_py(raw_rows)
        return [dict(_to_py(row)) for row in converted]

    async def _execute(self, sql: str, values: Sequence[Any]) -> CommandResult:
        statement = self._statement(sql, values)
        runner = getattr(statement, "run", None)
        result = await (runner() if runner is not None else statement.all())
        meta = _to_py(_get(result, "meta"))
        changes = _get(meta, "changes")
        return CommandResult(rows_affected=int(changes) if changes is not None else None)

    def _statement(self, sql: str, values: Sequence[Any]) -> Any:
        statement = self.raw.prepare(sql)
        return statement.bind(*values) if values else statement


def _to_py(value: Any) -> Any:
    if value is None:
        return None
    converter = getattr(value, "to_py", None)
    return converter() if converter is not None else value


def _get(value: Any, name: str) -> Any:
    if value is None:
        return None
    converted = _to_py(value)
    if isinstance(converted, dict):
        return converted.get(name)
    return getattr(converted, name, None)
