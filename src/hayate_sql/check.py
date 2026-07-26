"""Database-backed compilation of SQL contracts."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from .contract import Cardinality, Query
from .migrations import Migration


@dataclass(frozen=True, slots=True)
class CheckFailure:
    path: Path
    query_name: str
    message: str


def check_sqlite(
    queries: list[tuple[Path, Query]],
    *,
    schemas: Sequence[str] = (),
    migrations: Sequence[Migration] = (),
    d1: bool = False,
) -> list[CheckFailure]:
    """Compile queries against an in-memory SQLite/D1 schema without executing them."""

    connection = sqlite3.connect(":memory:")
    failures: list[CheckFailure] = []
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        for schema in schemas:
            connection.executescript(schema)
        for migration in migrations:
            try:
                connection.executescript(migration.sql)
            except sqlite3.Error as error:
                failures.append(
                    CheckFailure(
                        migration.path,
                        f"migration {migration.version_text}",
                        str(error),
                    )
                )
                return failures
        for path, query in queries:
            if d1 and len(query.parameters) > 100:
                failures.append(
                    CheckFailure(
                        path,
                        query.name,
                        f"D1 accepts at most 100 bound parameters, got {len(query.parameters)}",
                    )
                )
                continue
            values = (None,) * len(query.parameters)
            try:
                connection.execute(f"EXPLAIN {query.sql}", values)
                if query.cardinality is not Cardinality.EXEC:
                    _check_sqlite_columns(connection, query, values)
            except (sqlite3.Error, ValueError) as error:
                failures.append(CheckFailure(path, query.name, str(error)))
    finally:
        connection.close()
    return failures


async def check_postgres(
    queries: list[tuple[Path, Query]],
    *,
    database_url: str,
    schemas: Sequence[str] = (),
    migrations: Sequence[Migration] = (),
) -> list[CheckFailure]:
    """Ask PostgreSQL to parse and describe every query, then roll all DDL back."""

    try:
        asyncpg = import_module("asyncpg")
    except ImportError as error:
        raise RuntimeError(
            "PostgreSQL checks require the 'postgres' extra: uv add 'hayate-sql[postgres]'"
        ) from error

    connection = await asyncpg.connect(database_url)
    failures: list[CheckFailure] = []
    transaction = connection.transaction()
    await transaction.start()
    try:
        for schema in schemas:
            await connection.execute(schema)
        for migration in migrations:
            try:
                await connection.execute(migration.sql)
            except Exception as error:
                failures.append(
                    CheckFailure(
                        migration.path,
                        f"migration {migration.version_text}",
                        str(error),
                    )
                )
                return failures
        for path, query in queries:
            savepoint = connection.transaction()
            await savepoint.start()
            try:
                prepared = await connection.prepare(query.sql)
                if query.cardinality is not Cardinality.EXEC:
                    actual = tuple(attribute.name for attribute in prepared.get_attributes())
                    _ensure_columns(query, actual)
            except Exception as error:
                failures.append(CheckFailure(path, query.name, str(error)))
            finally:
                await savepoint.rollback()
    finally:
        await transaction.rollback()
        await connection.close()
    return failures


def _check_sqlite_columns(
    connection: sqlite3.Connection,
    query: Query,
    values: tuple[None, ...],
) -> None:
    sql = query.sql.rstrip().removesuffix(";")
    try:
        cursor = connection.execute(
            f"SELECT * FROM ({sql}) AS _hayate_sql_contract LIMIT 0",
            values,
        )
    except sqlite3.Error:
        # SQLite cannot wrap every valid row-returning statement (for example,
        # INSERT ... RETURNING). EXPLAIN above still validates those statements;
        # their row shape remains protected at runtime.
        return
    actual = tuple(item[0] for item in cursor.description or ())
    _ensure_columns(query, actual)


def _ensure_columns(query: Query, actual: tuple[str, ...]) -> None:
    expected = tuple(column.name for column in query.columns)
    if actual != expected:
        raise ValueError(
            f"declared columns {expected!r} do not match database result columns {actual!r}"
        )
