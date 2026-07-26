# Changelog

## 0.1.0 - Unreleased

- Add one-file/one-query SQL contracts with explicit parameters, row shape,
  cardinality, and timeout.
- Generate typed Python query functions and `TypedDict` rows.
- Compile SQLite/D1 contracts against an in-memory schema.
- Prepare and describe PostgreSQL contracts in a rollback-only transaction.
- Replay validated, forward-only SQL migration histories before checking queries.
- Add native SQLite, Cloudflare D1, and asyncpg-compatible adapters.
- Add parameter-free query telemetry.
