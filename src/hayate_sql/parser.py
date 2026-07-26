"""Parser for one-query-per-file SQL contracts."""

from __future__ import annotations

import keyword
import re
from pathlib import Path

from .contract import Cardinality, Column, Parameter, Query

_NAME = re.compile(r"^\s*--\s*name:\s*([a-z][a-z0-9]*(?:_[a-z0-9]+)*)\s+:(one\?|one|many|exec)\s*$")
_PARAM = re.compile(
    r"^\s*--\s*param:\s*([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z][A-Za-z0-9_]*(?:\?)?)\s*$"
)
_COLUMN = re.compile(
    r"^\s*--\s*column:\s*([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z][A-Za-z0-9_]*(?:\?)?)\s*$"
)
_TIMEOUT = re.compile(r"^\s*--\s*timeout:\s*(\d+)(ms|s)\s*$")
_DIRECTIVE = re.compile(r"^\s*--\s*(name|param|column|timeout):")
_ALLOWED_TYPES = {
    "Any",
    "Decimal",
    "UUID",
    "bool",
    "bytes",
    "date",
    "datetime",
    "float",
    "int",
    "object",
    "str",
}


class QueryParseError(ValueError):
    def __init__(self, source: str, line: int, message: str) -> None:
        super().__init__(f"{source}:{line}: {message}")
        self.source = source
        self.line = line
        self.message = message


def parse_query(text: str, *, source: str = "<string>") -> Query:
    name: str | None = None
    cardinality: Cardinality | None = None
    parameters: list[Parameter] = []
    columns: list[Column] = []
    timeout_ms: int | None = None
    sql_lines: list[str] = []
    in_header = True

    for line_number, line in enumerate(text.splitlines(keepends=True), 1):
        matched = _NAME.match(line)
        if in_header and matched:
            if name is not None:
                raise QueryParseError(source, line_number, "duplicate name directive")
            name = matched.group(1)
            _validate_identifier(name, source, line_number, "query")
            cardinality = Cardinality(matched.group(2))
            continue

        matched = _PARAM.match(line)
        if in_header and matched:
            parameter_name, annotation = matched.groups()
            _validate_identifier(parameter_name, source, line_number, "parameter")
            _validate_annotation(annotation, source, line_number)
            parameters.append(Parameter(parameter_name, annotation))
            continue

        matched = _COLUMN.match(line)
        if in_header and matched:
            column_name, annotation = matched.groups()
            _validate_identifier(column_name, source, line_number, "column")
            _validate_annotation(annotation, source, line_number)
            columns.append(Column(column_name, annotation))
            continue

        matched = _TIMEOUT.match(line)
        if in_header and matched:
            if timeout_ms is not None:
                raise QueryParseError(source, line_number, "duplicate timeout directive")
            amount = int(matched.group(1))
            timeout_ms = amount if matched.group(2) == "ms" else amount * 1000
            if timeout_ms == 0:
                raise QueryParseError(source, line_number, "timeout must be positive")
            continue

        if in_header and _DIRECTIVE.match(line):
            raise QueryParseError(source, line_number, "malformed query directive")

        if line.strip() and not line.lstrip().startswith("--"):
            in_header = False
        sql_lines.append(line)

    if name is None or cardinality is None:
        raise QueryParseError(source, 1, "missing '-- name: query_name :cardinality'")

    sql = "".join(sql_lines).strip()
    try:
        return Query(
            name=name,
            sql=sql,
            cardinality=cardinality,
            parameters=tuple(parameters),
            columns=tuple(columns),
            timeout_ms=timeout_ms,
        )
    except ValueError as error:
        raise QueryParseError(source, 1, str(error)) from error


def load_queries(paths: list[Path]) -> list[tuple[Path, Query]]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.rglob("*.sql")))
        elif path.suffix == ".sql":
            files.append(path)
        else:
            raise ValueError(f"{path}: expected a .sql file or directory")
    if not files:
        raise ValueError("no .sql query files found")

    loaded = [(path, parse_query(path.read_text(), source=str(path))) for path in files]
    names: dict[str, Path] = {}
    for path, query in loaded:
        previous = names.get(query.name)
        if previous is not None:
            raise ValueError(f"duplicate query name {query.name!r}: {previous} and {path}")
        names[query.name] = path
    return loaded


def python_annotation(annotation: str) -> str:
    if annotation.endswith("?"):
        return f"{annotation[:-1]} | None"
    return annotation


def _validate_identifier(name: str, source: str, line: int, kind: str) -> None:
    if keyword.iskeyword(name):
        raise QueryParseError(source, line, f"{kind} name {name!r} is a Python keyword")
    if kind == "parameter" and name == "db":
        raise QueryParseError(
            source, line, "parameter name 'db' is reserved by generated functions"
        )


def _validate_annotation(annotation: str, source: str, line: int) -> None:
    base = annotation.removesuffix("?")
    if base not in _ALLOWED_TYPES:
        allowed = ", ".join(sorted(_ALLOWED_TYPES))
        raise QueryParseError(source, line, f"unsupported type {base!r}; choose one of {allowed}")
