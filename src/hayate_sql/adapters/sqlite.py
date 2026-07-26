"""stdlib SQLite adapter with explicit SQLite transaction semantics."""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from ..database import BaseDatabase, CommandResult, Observer, Row


class SQLiteDatabase(BaseDatabase):
    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        observer: Observer | None = None,
    ) -> None:
        super().__init__(observer=observer)
        self._connection = sqlite3.connect(
            str(path),
            check_same_thread=False,
            isolation_level=None,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._lock = asyncio.Lock()
        self._transaction_owner: asyncio.Task[Any] | None = None

    @property
    def raw(self) -> sqlite3.Connection:
        return self._connection

    async def executescript(self, sql: str) -> None:
        await self._serialized(lambda: self._connection.executescript(sql))

    async def close(self) -> None:
        await self._serialized(self._connection.close)

    async def __aenter__(self) -> SQLiteDatabase:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    @asynccontextmanager
    async def transaction(
        self,
        *,
        mode: Literal["deferred", "immediate", "exclusive"] = "deferred",
    ) -> AsyncIterator[SQLiteDatabase]:
        """Run calls through this adapter in one native SQLite transaction."""

        if mode not in ("deferred", "immediate", "exclusive"):
            raise ValueError("mode must be 'deferred', 'immediate', or 'exclusive'")
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("SQLite transactions require an asyncio task")
        if self._transaction_owner is task:
            raise RuntimeError("nested SQLiteDatabase transactions are not supported")

        await self._lock.acquire()
        self._transaction_owner = task
        try:
            await self._call(lambda: self._connection.execute(f"BEGIN {mode.upper()}"))
            try:
                yield self
            except BaseException:
                await self._call(self._connection.rollback)
                raise
            else:
                await self._call(self._connection.commit)
        finally:
            self._transaction_owner = None
            self._lock.release()

    async def _fetch(self, sql: str, values: Sequence[Any]) -> list[Row]:
        def run() -> list[Row]:
            cursor = self._connection.execute(sql, tuple(values))
            return [dict(row) for row in cursor.fetchall()]

        return await self._serialized(run)

    async def _execute(self, sql: str, values: Sequence[Any]) -> CommandResult:
        def run() -> CommandResult:
            cursor = self._connection.execute(sql, tuple(values))
            return CommandResult(rows_affected=max(cursor.rowcount, 0))

        return await self._serialized(run)

    async def _serialized[T](self, operation: Callable[[], T]) -> T:
        if self._transaction_owner is asyncio.current_task():
            return await self._call(operation)
        async with self._lock:
            return await self._call(operation)

    async def _call[T](self, operation: Callable[[], T]) -> T:
        if sys.platform == "emscripten":
            return operation()
        return await asyncio.to_thread(operation)
