"""Real-workerd D1 contract probe."""

from dataclasses import asdict

from generated_queries import create_item, find_item, get_item, list_items
from workers import Response, WorkerEntrypoint

from hayate_sql import QueryEvent
from hayate_sql.adapters import D1Database

_BOUND_SENTINEL = "bound-value-must-not-reach-telemetry"


class Default(WorkerEntrypoint):
    async def fetch(self, request: object) -> Response:
        events: list[QueryEvent] = []
        database = D1Database(self.env.DB, observer=events.append)

        command = await create_item(database, id=1, value=_BOUND_SENTINEL)
        one = await get_item(database, id=1)
        maybe_one = await find_item(database, id=999)
        many = await list_items(database)
        telemetry = [asdict(event) for event in events]

        return Response.from_json(
            {
                "exec_rows": command.rows_affected,
                "one": one,
                "maybe_one": maybe_one,
                "many": many,
                "telemetry": telemetry,
            }
        )
