"""The ``hayate-sql`` command line."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import NoReturn

from .check import CheckFailure, check_postgres, check_sqlite
from .generate import generate_module
from .migrations import load_migrations
from .parser import load_queries


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        queries = load_queries([Path(item) for item in args.paths])
        if args.command == "generate":
            output = generate_module([query for _, query in queries])
            Path(args.output).write_text(output)
            print(f"generated {len(queries)} queries in {args.output}")
            return 0

        schemas = [Path(path).read_text() for path in args.schema]
        migrations = load_migrations(Path(args.migrations)) if args.migrations else ()
        if args.dialect in ("sqlite", "d1"):
            failures = check_sqlite(
                queries,
                schemas=schemas,
                migrations=migrations,
                d1=args.dialect == "d1",
            )
        else:
            database_url = args.database_url or os.environ.get("HAYATE_SQL_DATABASE_URL")
            if database_url is None:
                parser.error("PostgreSQL checks require --database-url or HAYATE_SQL_DATABASE_URL")
            failures = asyncio.run(
                check_postgres(
                    queries,
                    database_url=database_url,
                    schemas=schemas,
                    migrations=migrations,
                )
            )
        return _report(failures, len(queries))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"hayate-sql: {error}", file=sys.stderr)
        return 1


def entrypoint() -> NoReturn:
    raise SystemExit(main())


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hayate-sql",
        description="Compile SQL contracts and generate typed Python accessors.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser("generate", help="generate a typed Python module")
    generate.add_argument("paths", nargs="+", help=".sql files or directories")
    generate.add_argument("-o", "--output", required=True, help="generated .py path")

    check = commands.add_parser("check", help="compile queries against a real schema")
    check.add_argument("paths", nargs="+", help=".sql files or directories")
    check.add_argument("--dialect", choices=("sqlite", "d1", "postgres"), default="sqlite")
    schema_source = check.add_mutually_exclusive_group()
    schema_source.add_argument(
        "--schema",
        action="append",
        default=[],
        metavar="FILE",
        help="schema SQL to apply before checking; repeatable",
    )
    schema_source.add_argument(
        "--migrations",
        metavar="DIRECTORY",
        help="ordered SQL migrations to replay in a disposable check database",
    )
    check.add_argument(
        "--database-url",
        help="ephemeral PostgreSQL URL; prefer HAYATE_SQL_DATABASE_URL to avoid shell history",
    )
    return parser


def _report(failures: list[CheckFailure], total: int) -> int:
    if not failures:
        print(f"checked {total} queries")
        return 0
    for failure in failures:
        print(f"{failure.path}: {failure.query_name}: {failure.message}", file=sys.stderr)
    print(f"{len(failures)} of {total} queries failed", file=sys.stderr)
    return 1


if __name__ == "__main__":
    entrypoint()
