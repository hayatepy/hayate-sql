# Changelog

## 0.1.2 - 2026-07-30

- Route package discovery, start, and tested-compatibility links through
  `hayatepy.dev`, including the PyPI project homepage.

## 0.1.1 - 2026-07-26

- Link the canonical ecosystem start page, production golden app, and tested
  compatibility evidence from the published package description.

## 0.1.0 - 2026-07-26

- Add one-file/one-query SQL contracts with explicit parameters, row shape,
  cardinality, and timeout.
- Generate typed Python query functions and `TypedDict` rows.
- Compile SQLite/D1 contracts against an in-memory schema.
- Prepare and describe PostgreSQL contracts in a rollback-only transaction.
- Replay validated, forward-only SQL migration histories before checking queries.
- Add native SQLite, Cloudflare D1, and asyncpg-compatible adapters.
- Add parameter-free query telemetry.
- Verify all four cardinalities and telemetry non-disclosure against a real
  workerd and local D1 database using the built wheel.
- Keep generated facades compatible with consumers that forbid postponed
  annotations and use strict Ruff type-checking rules.
