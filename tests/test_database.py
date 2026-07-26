from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest

from hayate_sql import Cardinality, CardinalityError, Column, Query, RowShapeError
from hayate_sql.database import BaseDatabase, CommandResult, QueryEvent, Row


class StubDatabase(BaseDatabase):
    def __init__(
        self,
        *,
        rows: list[Row] | None = None,
        delay: float = 0,
        observer: Any = None,
    ) -> None:
        super().__init__(observer=observer)
        self.rows = rows or []
        self.delay = delay

    async def _fetch(self, sql: str, values: Sequence[Any]) -> list[Row]:
        await asyncio.sleep(self.delay)
        return self.rows

    async def _execute(self, sql: str, values: Sequence[Any]) -> CommandResult:
        await asyncio.sleep(self.delay)
        return CommandResult(rows_affected=2)


def _query(cardinality: Cardinality, *, timeout_ms: int | None = None) -> Query:
    return Query(
        "items",
        "SELECT id FROM item",
        cardinality,
        columns=(Column("id", "int"),),
        timeout_ms=timeout_ms,
    )


async def test_cardinality_contracts() -> None:
    one = StubDatabase(rows=[{"id": 1}])
    assert await one.run(_query(Cardinality.ONE)) == {"id": 1}
    assert await one.run(_query(Cardinality.MAYBE_ONE)) == {"id": 1}
    assert await one.run(_query(Cardinality.MANY)) == [{"id": 1}]

    empty = StubDatabase()
    assert await empty.run(_query(Cardinality.MAYBE_ONE)) is None
    with pytest.raises(CardinalityError, match="exactly one"):
        await empty.run(_query(Cardinality.ONE))

    several = StubDatabase(rows=[{"id": 1}, {"id": 2}])
    with pytest.raises(CardinalityError, match="at most one"):
        await several.run(_query(Cardinality.MAYBE_ONE))


async def test_result_shape_drift_fails_before_reaching_application() -> None:
    database = StubDatabase(rows=[{"id": 1, "unexpected": "value"}])
    with pytest.raises(RowShapeError, match="unexpected unexpected"):
        await database.run(_query(Cardinality.ONE))


async def test_timeout_and_parameter_free_observer_event() -> None:
    events: list[QueryEvent] = []
    database = StubDatabase(rows=[{"id": 1}], delay=0.05, observer=events.append)

    with pytest.raises(TimeoutError):
        await database.run(_query(Cardinality.ONE, timeout_ms=1))

    assert len(events) == 1
    assert events[0].name == "items"
    assert not events[0].succeeded
    assert events[0].error_type == "TimeoutError"
    assert not hasattr(events[0], "params")
    assert not hasattr(events[0], "sql")


async def test_observer_failure_never_changes_query_result() -> None:
    def broken_observer(event: QueryEvent) -> None:
        raise RuntimeError("telemetry unavailable")

    database = StubDatabase(rows=[{"id": 1}], observer=broken_observer)
    assert await database.run(_query(Cardinality.ONE)) == {"id": 1}


async def test_exec_returns_affected_rows() -> None:
    query = Query("delete_items", "DELETE FROM item", Cardinality.EXEC)
    result = await StubDatabase().run(query)
    assert result == CommandResult(rows_affected=2)
