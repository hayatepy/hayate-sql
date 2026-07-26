from __future__ import annotations

from pathlib import Path

from hayate_sql.__main__ import main
from hayate_sql.generate import generate_module
from hayate_sql.parser import parse_query

SCHEMA = """\
CREATE TABLE document (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL
);
"""

QUERY = """\
-- name: get_document :one?
-- param: id int
-- column: id int
-- column: title str
SELECT id, title FROM document WHERE id = ?1
"""


def test_sqlite_check_compiles_schema_and_result_shape(
    tmp_path: Path,
    capsys,
) -> None:
    schema = tmp_path / "schema.sql"
    queries = tmp_path / "queries"
    queries.mkdir()
    schema.write_text(SCHEMA)
    (queries / "get_document.sql").write_text(QUERY)

    assert main(["check", str(queries), "--schema", str(schema)]) == 0
    assert "checked 1 queries" in capsys.readouterr().out


def test_sqlite_check_replays_migrations_before_queries(tmp_path: Path, capsys) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_create_document.sql").write_text(
        "CREATE TABLE document (id INTEGER PRIMARY KEY);"
    )
    (migrations / "0002_add_title.sql").write_text(
        "ALTER TABLE document ADD COLUMN title TEXT NOT NULL DEFAULT '';"
    )
    query = tmp_path / "get_document.sql"
    query.write_text(QUERY)

    assert main(["check", str(query), "--migrations", str(migrations)]) == 0
    assert "checked 1 queries" in capsys.readouterr().out


def test_sqlite_check_reports_migration_path(tmp_path: Path, capsys) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    broken = migrations / "0001_broken.sql"
    broken.write_text("CREATE TABL document (id INTEGER);")
    query = tmp_path / "get_document.sql"
    query.write_text(QUERY)

    assert main(["check", str(query), "--migrations", str(migrations)]) == 1
    captured = capsys.readouterr()
    assert str(broken) in captured.err
    assert "migration 0001" in captured.err


def test_d1_migration_replay_rejects_an_incompatible_query(tmp_path: Path, capsys) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_create_document.sql").write_text(
        "CREATE TABLE document (id INTEGER PRIMARY KEY);"
    )
    query = tmp_path / "get_document.sql"
    query.write_text(QUERY)

    assert (
        main(
            [
                "check",
                str(query),
                "--dialect",
                "d1",
                "--migrations",
                str(migrations),
            ]
        )
        == 1
    )
    assert "no such column: title" in capsys.readouterr().err


def test_sqlite_check_reports_unknown_columns(tmp_path: Path, capsys) -> None:
    schema = tmp_path / "schema.sql"
    query = tmp_path / "bad.sql"
    schema.write_text(SCHEMA)
    query.write_text(QUERY.replace("SELECT id, title", "SELECT id, missing"))

    assert main(["check", str(query), "--schema", str(schema)]) == 1
    captured = capsys.readouterr()
    assert "no such column: missing" in captured.err


def test_sqlite_check_reports_declared_result_drift(tmp_path: Path, capsys) -> None:
    schema = tmp_path / "schema.sql"
    query = tmp_path / "drift.sql"
    schema.write_text(SCHEMA)
    query.write_text(QUERY.replace("-- column: title str\n", ""))

    assert main(["check", str(query), "--schema", str(schema)]) == 1
    assert "do not match database result columns" in capsys.readouterr().err


def test_d1_check_enforces_platform_parameter_limit(tmp_path: Path, capsys) -> None:
    parameters = "\n".join(f"-- param: value_{index} int" for index in range(101))
    placeholders = ", ".join(f"?{index}" for index in range(1, 102))
    query = tmp_path / "too_many.sql"
    query.write_text(f"-- name: too_many :exec\n{parameters}\nSELECT {placeholders}\n")

    assert main(["check", str(query), "--dialect", "d1"]) == 1
    assert "at most 100 bound parameters" in capsys.readouterr().err


def test_generate_writes_typed_callable(tmp_path: Path) -> None:
    query_file = tmp_path / "get.sql"
    output = tmp_path / "queries.py"
    query_file.write_text(QUERY)

    assert main(["generate", str(query_file), "-o", str(output)]) == 0
    generated = output.read_text()
    assert "from __future__ import annotations" not in generated
    assert "class GetDocumentRow(TypedDict):" in generated
    assert "async def get_document(" in generated
    assert "id: int" in generated
    compile(generated, str(output), "exec")


def test_generated_many_and_exec_return_types() -> None:
    many = parse_query(
        """\
-- name: list_documents :many
-- column: id int
SELECT id FROM document
"""
    )
    execute = parse_query(
        """\
-- name: delete_documents :exec
DELETE FROM document
"""
    )
    generated = generate_module([many, execute])

    assert ") -> list[ListDocumentsRow]:" in generated
    assert ") -> CommandResult:" in generated
