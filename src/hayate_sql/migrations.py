"""Discover ordered, forward-only SQL migrations for disposable schema checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_MIGRATION_NAME = re.compile(
    r"^(?P<version>[0-9]+)_(?P<description>[a-z0-9]+(?:[_-][a-z0-9]+)*)\.sql$"
)


@dataclass(frozen=True, slots=True)
class Migration:
    path: Path
    version: int
    version_text: str
    sql: str


def load_migrations(directory: Path) -> list[Migration]:
    """Load one top-level directory of monotonically numbered SQL migrations."""

    if not directory.is_dir():
        raise ValueError(f"{directory}: expected a migration directory")

    paths = sorted(directory.glob("*.sql"))
    if not paths:
        raise ValueError(f"{directory}: no migration files found")

    migrations: list[Migration] = []
    versions: dict[int, Path] = {}
    widths: set[int] = set()
    for path in paths:
        matched = _MIGRATION_NAME.fullmatch(path.name)
        if matched is None:
            raise ValueError(
                f"{path}: expected '<number>_<description>.sql' with a lowercase description"
            )

        version_text = matched.group("version")
        version = int(version_text)
        if version == 0:
            raise ValueError(f"{path}: migration version must be positive")
        previous = versions.get(version)
        if previous is not None:
            raise ValueError(f"duplicate migration version {version}: {previous} and {path}")

        sql = path.read_text(encoding="utf-8")
        if not sql.strip():
            raise ValueError(f"{path}: migration SQL cannot be empty")

        versions[version] = path
        widths.add(len(version_text))
        migrations.append(Migration(path, version, version_text, sql))

    if len(widths) != 1:
        raise ValueError(
            f"{directory}: migration versions must use one fixed width for deterministic ordering"
        )

    return sorted(migrations, key=lambda migration: migration.version)
