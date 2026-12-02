"""Direct PostgreSQL access preserving the repositories' small builder interface.

Only the operations used by the existing pipeline are supported. Values are
parameters and identifiers are quoted; there is no HTTP/PostgREST dependency.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from dastock.config import get_settings


@dataclass
class Result:
    data: list[dict[str, Any]]


class Query:
    def __init__(self, client: PostgresClient, table: str) -> None:
        self.client = client
        self.name = table
        self.operation = "select"
        self.columns = "*"
        self.row: dict[str, Any] = {}
        self.conflict: str | None = None
        self.filters: list[sql.Composable] = []
        self.values: list[Any] = []
        self.sort: sql.Composable = sql.SQL("")
        self.row_limit: int | None = None
        self.negated = False

    def select(self, columns: str) -> Query:
        self.columns = columns
        return self

    def insert(self, row: dict[str, Any]) -> Query:
        self.operation, self.row = "insert", row
        return self

    def upsert(self, row: dict[str, Any], on_conflict: str) -> Query:
        self.operation, self.row, self.conflict = "insert", row, on_conflict
        return self

    def update(self, row: dict[str, Any]) -> Query:
        self.operation, self.row = "update", row
        return self

    def delete(self) -> Query:
        self.operation = "delete"
        return self

    def _filter(self, column: str, operator: str, value: Any) -> Query:
        self.filters.append(sql.SQL("{} " + operator + " %s").format(sql.Identifier(column)))
        self.values.append(value)
        return self

    def eq(self, column: str, value: Any) -> Query:
        return self._filter(column, "=", value)

    def gte(self, column: str, value: Any) -> Query:
        return self._filter(column, ">=", value)

    def lt(self, column: str, value: Any) -> Query:
        return self._filter(column, "<", value)

    def ilike(self, column: str, value: Any) -> Query:
        return self._filter(column, "ILIKE", value)

    def in_(self, column: str, values: list[Any]) -> Query:
        self.filters.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(column)))
        self.values.append(values)
        return self

    @property
    def not_(self) -> Query:
        self.negated = True
        return self

    def is_(self, column: str, value: str | None) -> Query:
        if value not in (None, "null"):
            raise ValueError("Only NULL checks are supported")
        self.filters.append(
            sql.SQL("{} IS " + ("NOT " if self.negated else "") + "NULL").format(
                sql.Identifier(column)
            )
        )
        self.negated = False
        return self

    def order(self, column: str, desc: bool = False) -> Query:
        self.sort = sql.SQL(" ORDER BY {} " + ("DESC" if desc else "ASC")).format(
            sql.Identifier(column)
        )
        return self

    def limit(self, count: int) -> Query:
        if count < 0:
            raise ValueError("Negative limit")
        self.row_limit = count
        return self

    def execute(self) -> Result:
        table = sql.Identifier(self.name)
        params: list[Any] = []
        if self.operation == "select":
            columns = (
                sql.SQL("*")
                if self.columns == "*"
                else sql.SQL(", ").join(sql.Identifier(c.strip()) for c in self.columns.split(","))
            )
            query = sql.SQL("SELECT {} FROM {}").format(columns, table)
        elif self.operation == "insert":
            keys = list(self.row)
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                table,
                sql.SQL(", ").join(map(sql.Identifier, keys)),
                sql.SQL(", ").join(sql.Placeholder() for _ in keys),
            )
            params = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in self.row.values()]
            if self.conflict:
                conflict = [c.strip() for c in self.conflict.split(",")]
                updates = [k for k in keys if k not in conflict]
                query += sql.SQL(" ON CONFLICT ({}) DO UPDATE SET {}").format(
                    sql.SQL(", ").join(map(sql.Identifier, conflict)),
                    sql.SQL(", ").join(
                        sql.SQL("{} = EXCLUDED.{}").format(sql.Identifier(k), sql.Identifier(k))
                        for k in updates or conflict
                    ),
                )
        elif self.operation == "update":
            query = sql.SQL("UPDATE {} SET {}").format(
                table,
                sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in self.row),
            )
            params = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in self.row.values()]
        else:
            query = sql.SQL("DELETE FROM {}").format(table)
        if self.filters:
            query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(self.filters)
            params += self.values
        if self.operation == "select":
            query += self.sort
            if self.row_limit is not None:
                query += sql.SQL(" LIMIT %s")
                params.append(self.row_limit)
        else:
            if self.operation in ("update", "delete") and not self.filters:
                raise ValueError("Unfiltered writes are not allowed")
            query += sql.SQL(" RETURNING *")
        with self.client.connection.cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()
        # Preserve string UUIDs expected by the existing repository interfaces.
        return Result(
            [{k: str(v) if isinstance(v, UUID) else v for k, v in row.items()} for row in rows]
        )


class PostgresClient:
    def __init__(self, dsn: str) -> None:
        self.connection = psycopg.connect(
            dsn, autocommit=True, row_factory=dict_row, connect_timeout=5
        )

    def table(self, name: str) -> Query:
        return Query(self, name)


@lru_cache(maxsize=1)
def get_database() -> PostgresClient:
    return PostgresClient(get_settings().database_url.get_secret_value())
