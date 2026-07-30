from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

import hayate_sql
from hayate_sql import (
    Cardinality,
    Column,
    Parameter,
    Query,
    QueryArgumentError,
    QueryParseError,
    parse_query,
)


def test_parse_complete_contract() -> None:
    query = parse_query(
        """\
-- name: get_document :one?
-- param: workspace_id str
-- param: document_id UUID
-- column: id UUID
-- column: title str
-- column: deleted_at datetime?
-- timeout: 50ms
SELECT id, title, deleted_at
FROM documents
WHERE workspace_id = ?1 AND id = ?2
"""
    )

    assert query.name == "get_document"
    assert query.cardinality is Cardinality.MAYBE_ONE
    assert query.parameters == (
        Parameter("workspace_id", "str"),
        Parameter("document_id", "UUID"),
    )
    assert query.columns[-1] == Column("deleted_at", "datetime?")
    assert query.timeout_ms == 50
    assert query.sql.startswith("SELECT id")


def test_bind_uses_declared_order_and_rejects_drift() -> None:
    query = Query(
        "find",
        "SELECT id FROM item WHERE a = ?1 AND b = ?2",
        Cardinality.MANY,
        (Parameter("a", "int"), Parameter("b", "str")),
        (Column("id", "int"),),
    )

    assert query.bind({"b": "second", "a": 1}) == (1, "second")
    with pytest.raises(QueryArgumentError, match="missing b"):
        query.bind({"a": 1})
    with pytest.raises(QueryArgumentError, match="unexpected c"):
        query.bind({"a": 1, "b": "second", "c": 3})


def test_fingerprint_changes_with_contract_but_contains_no_values() -> None:
    first = parse_query(
        """\
-- name: lookup :one
-- param: secret str
-- column: id int
SELECT id FROM item WHERE secret = ?1
"""
    )
    second = Query(
        first.name,
        first.sql + " AND active = 1",
        first.cardinality,
        first.parameters,
        first.columns,
    )

    assert first.fingerprint != second.fingerprint
    assert len(first.fingerprint) == 16
    assert "secret-value" not in first.fingerprint


def test_source_and_project_versions_match() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text())
    assert hayate_sql.__version__ == project["project"]["version"]


def test_public_discovery_uses_the_canonical_site() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    readme = Path("README.md").read_text(encoding="utf-8")

    assert project["urls"]["Homepage"] == "https://hayatepy.dev/ecosystem/#hayate-sql"
    assert "[Start here](https://hayatepy.dev/)" in readme
    assert "[Tested compatibility](https://hayatepy.dev/evidence/compatibility/)" in readme
    assert "https://github.com/hayatepy/.github/blob/main/docs/" not in readme


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("SELECT 1", "missing"),
        ("-- name: item :many\nSELECT id FROM item", "must declare columns"),
        (
            "-- name: item :exec\n-- column: id int\nDELETE FROM item",
            "cannot declare columns",
        ),
        (
            "-- name: item :one\n-- column: id json\nSELECT id FROM item",
            "unsupported type",
        ),
        (
            "-- name: item :one\n-- column: class str\nSELECT class FROM item",
            "Python keyword",
        ),
        (
            "-- name: item :one\n-- param: db str\n-- column: id int\nSELECT id FROM item",
            "reserved",
        ),
        (
            "-- name: GetItem :one\n-- column: id int\nSELECT id FROM item",
            "malformed",
        ),
    ],
)
def test_invalid_contracts_fail_at_parse_time(source: str, message: str) -> None:
    with pytest.raises(QueryParseError, match=message):
        parse_query(source, source="query.sql")
