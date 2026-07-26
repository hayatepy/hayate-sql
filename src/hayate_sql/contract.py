"""The immutable query contract.

SQL remains native to its database. This module only describes the boundary
around it: parameter order, expected result shape, cardinality, and deadline.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Cardinality(StrEnum):
    ONE = "one"
    MAYBE_ONE = "one?"
    MANY = "many"
    EXEC = "exec"


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    annotation: str


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    annotation: str


@dataclass(frozen=True, slots=True)
class Query:
    """A parsed, database-native SQL statement and its execution contract."""

    name: str
    sql: str
    cardinality: Cardinality
    parameters: tuple[Parameter, ...] = ()
    columns: tuple[Column, ...] = ()
    timeout_ms: int | None = None

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("query name cannot be empty")
        if not self.sql.strip():
            raise ValueError(f"{self.name}: SQL cannot be empty")
        if self.timeout_ms is not None and self.timeout_ms <= 0:
            raise ValueError(f"{self.name}: timeout must be positive")

        parameter_names = [parameter.name for parameter in self.parameters]
        column_names = [column.name for column in self.columns]
        if len(parameter_names) != len(set(parameter_names)):
            raise ValueError(f"{self.name}: duplicate parameter name")
        if len(column_names) != len(set(column_names)):
            raise ValueError(f"{self.name}: duplicate column name")
        if self.cardinality is Cardinality.EXEC and self.columns:
            raise ValueError(f"{self.name}: :exec queries cannot declare columns")
        if self.cardinality is not Cardinality.EXEC and not self.columns:
            raise ValueError(f"{self.name}: row-returning queries must declare columns")

    @property
    def fingerprint(self) -> str:
        """Stable identifier for telemetry; contains neither argument values nor secrets."""

        contract = {
            "name": self.name,
            "sql": self.sql,
            "cardinality": self.cardinality,
            "parameters": [(item.name, item.annotation) for item in self.parameters],
            "columns": [(item.name, item.annotation) for item in self.columns],
            "timeout_ms": self.timeout_ms,
        }
        encoded = json.dumps(contract, separators=(",", ":"), sort_keys=True).encode()
        return hashlib.sha256(encoded).hexdigest()[:16]

    def bind(self, values: Mapping[str, Any]) -> tuple[Any, ...]:
        """Turn named application arguments into the SQL file's positional order."""

        expected = {parameter.name for parameter in self.parameters}
        actual = set(values)
        missing = expected - actual
        extra = actual - expected
        if missing or extra:
            details: list[str] = []
            if missing:
                details.append(f"missing {', '.join(sorted(missing))}")
            if extra:
                details.append(f"unexpected {', '.join(sorted(extra))}")
            raise QueryArgumentError(f"{self.name}: {'; '.join(details)}")
        return tuple(values[parameter.name] for parameter in self.parameters)


class QueryContractError(RuntimeError):
    """Base class for failures at the SQL contract boundary."""


class QueryArgumentError(QueryContractError):
    """Arguments do not match the declared query parameters."""


class CardinalityError(QueryContractError):
    """The database returned a different number of rows than promised."""


class RowShapeError(QueryContractError):
    """The database returned columns that differ from the declared row."""
