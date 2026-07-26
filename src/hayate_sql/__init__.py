"""hayate-sql: SQL-first query contracts, not an ORM."""

from .contract import (
    Cardinality,
    CardinalityError,
    Column,
    Parameter,
    Query,
    QueryArgumentError,
    QueryContractError,
    RowShapeError,
)
from .database import CommandResult, Database, Observer, QueryEvent, Row
from .parser import QueryParseError, load_queries, parse_query

__version__ = "0.1.0"

__all__ = [
    "Cardinality",
    "CardinalityError",
    "Column",
    "CommandResult",
    "Database",
    "Observer",
    "Parameter",
    "Query",
    "QueryArgumentError",
    "QueryContractError",
    "QueryEvent",
    "QueryParseError",
    "Row",
    "RowShapeError",
    "__version__",
    "load_queries",
    "parse_query",
]
