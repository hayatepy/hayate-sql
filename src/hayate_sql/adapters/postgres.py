"""PostgreSQL adapter for asyncpg Connection/Pool-compatible objects."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from ..database import BaseDatabase, CommandResult, Observer, Row

_AFFECTED_ROWS = re.compile(r"(?:^|\s)(\d+)$")


class AsyncpgDatabase(BaseDatabase):
    """Keep PostgreSQL SQL and asyncpg's native transaction model intact."""

    def __init__(self, connection_or_pool: Any, *, observer: Observer | None = None) -> None:
        super().__init__(observer=observer)
        self.raw = connection_or_pool

    def transaction(self, **options: Any) -> Any:
        """Delegate to an asyncpg Connection's native transaction context."""

        transaction = getattr(self.raw, "transaction", None)
        if transaction is None:
            raise RuntimeError("transaction() requires an asyncpg Connection, not a Pool")
        return transaction(**options)

    async def _fetch(self, sql: str, values: Sequence[Any]) -> list[Row]:
        rows = await self.raw.fetch(sql, *values)
        return [dict(row) for row in rows]

    async def _execute(self, sql: str, values: Sequence[Any]) -> CommandResult:
        status = str(await self.raw.execute(sql, *values))
        matched = _AFFECTED_ROWS.search(status)
        return CommandResult(rows_affected=int(matched.group(1)) if matched else None)
