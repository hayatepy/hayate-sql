from __future__ import annotations

from pathlib import Path

import pytest

from hayate_sql.migrations import load_migrations


def test_load_migrations_orders_fixed_width_versions(tmp_path: Path) -> None:
    (tmp_path / "0002_add_title.sql").write_text(
        "ALTER TABLE document ADD COLUMN title TEXT NOT NULL DEFAULT '';"
    )
    (tmp_path / "0001_create-document.sql").write_text(
        "CREATE TABLE document (id INTEGER PRIMARY KEY);"
    )

    migrations = load_migrations(tmp_path)

    assert [migration.version for migration in migrations] == [1, 2]
    assert [migration.path.name for migration in migrations] == [
        "0001_create-document.sql",
        "0002_add_title.sql",
    ]


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (["schema.sql"], "expected '<number>_<description>.sql'"),
        (["0000_initial.sql"], "must be positive"),
        (["01_initial.sql", "002_next.sql"], "one fixed width"),
        (["0001_first.sql", "0001_second.sql"], "duplicate migration version"),
    ],
)
def test_load_migrations_rejects_ambiguous_history(
    tmp_path: Path,
    names: list[str],
    message: str,
) -> None:
    for name in names:
        (tmp_path / name).write_text("SELECT 1;")

    with pytest.raises(ValueError, match=message):
        load_migrations(tmp_path)


def test_load_migrations_rejects_empty_history_and_sql(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no migration files"):
        load_migrations(tmp_path)

    (tmp_path / "0001_empty.sql").write_text(" \n")
    with pytest.raises(ValueError, match="cannot be empty"):
        load_migrations(tmp_path)
