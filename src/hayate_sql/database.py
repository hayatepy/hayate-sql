"""Execution policy shared by the database-native adapters."""

from __future__ import annotations

import asyncio
import inspect
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .contract import Cardinality, CardinalityError, Query, RowShapeError

type Row = dict[str, Any]
type Observer = Callable[["QueryEvent"], Awaitable[None] | None]


@dataclass(frozen=True, slots=True)
class CommandResult:
    rows_affected: int | None = None


@dataclass(frozen=True, slots=True)
class QueryEvent:
    """A parameter-free telemetry event safe to attach to logs and traces."""

    name: str
    fingerprint: str
    duration_ms: float
    succeeded: bool
    row_count: int | None
    error_type: str | None


class Database(Protocol):
    async def run(self, query: Query, /, **params: Any) -> object: ...


class BaseDatabase(ABC):
    """Cardinality, timeout, result-shape, and telemetry enforcement.

    Adapters implement only native fetch/execute operations. This deliberately
    does not define a universal transaction interface.
    """

    def __init__(self, *, observer: Observer | None = None) -> None:
        self.observer = observer

    async def run(self, query: Query, /, **params: Any) -> object:
        values = query.bind(params)
        started = time.perf_counter()
        succeeded = False
        row_count: int | None = None
        error_type: str | None = None
        try:
            if query.timeout_ms is None:
                result = await self._dispatch(query, values)
            else:
                async with asyncio.timeout(query.timeout_ms / 1000):
                    result = await self._dispatch(query, values)
            succeeded = True
            row_count = _row_count(result)
            return result
        except BaseException as error:
            error_type = type(error).__name__
            raise
        finally:
            event = QueryEvent(
                name=query.name,
                fingerprint=query.fingerprint,
                duration_ms=(time.perf_counter() - started) * 1000,
                succeeded=succeeded,
                row_count=row_count,
                error_type=error_type,
            )
            await self._observe(event)

    async def _dispatch(self, query: Query, values: Sequence[Any]) -> object:
        if query.cardinality is Cardinality.EXEC:
            return await self._execute(query.sql, values)

        rows = await self._fetch(query.sql, values)
        _validate_rows(query, rows)
        if query.cardinality is Cardinality.ONE:
            if len(rows) != 1:
                raise CardinalityError(f"{query.name}: expected exactly one row, got {len(rows)}")
            return rows[0]
        if query.cardinality is Cardinality.MAYBE_ONE:
            if len(rows) > 1:
                raise CardinalityError(f"{query.name}: expected at most one row, got {len(rows)}")
            return rows[0] if rows else None
        return rows

    async def _observe(self, event: QueryEvent) -> None:
        if self.observer is None:
            return
        try:
            result = self.observer(event)
            if inspect.isawaitable(result):
                await result
        except Exception:
            # Instrumentation must never change query behavior.
            return

    @abstractmethod
    async def _fetch(self, sql: str, values: Sequence[Any]) -> list[Row]: ...

    @abstractmethod
    async def _execute(self, sql: str, values: Sequence[Any]) -> CommandResult: ...


def _validate_rows(query: Query, rows: Sequence[Mapping[str, Any]]) -> None:
    expected = {column.name for column in query.columns}
    for index, row in enumerate(rows):
        actual = set(row)
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            details: list[str] = []
            if missing:
                details.append(f"missing {', '.join(missing)}")
            if extra:
                details.append(f"unexpected {', '.join(extra)}")
            raise RowShapeError(f"{query.name}: row {index} has {'; '.join(details)}")


def _row_count(result: object) -> int | None:
    if isinstance(result, CommandResult):
        return result.rows_affected
    if isinstance(result, list):
        return len(result)
    if result is None:
        return 0
    return 1
