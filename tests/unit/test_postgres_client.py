"""Verify SQL quoting, bound values, and repository compatibility without writes."""

from unittest.mock import MagicMock

import pytest
from psycopg.types.json import Jsonb

from dastock.db.client import PostgresClient


def client_with_cursor():
    client = PostgresClient.__new__(PostgresClient)
    client.connection = MagicMock()
    cursor = client.connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = []
    return client, cursor


def test_filter_values_are_bound_and_identifiers_quoted():
    client, cursor = client_with_cursor()
    value = "x' OR true --"
    client.table("stocks").select("id,nse_symbol").eq("nse_symbol", value).not_.is_(
        "isin", "null"
    ).limit(2).execute()
    query, params = cursor.execute.call_args.args
    assert (
        query.as_string()
        == 'SELECT "id", "nse_symbol" FROM "stocks" WHERE "nse_symbol" = %s AND "isin" IS NOT NULL LIMIT %s'
    )
    assert params == [value, 2]


def test_upsert_keeps_conflict_keys_and_json_payload():
    client, cursor = client_with_cursor()
    client.table("daily_prices").upsert(
        {"stock_id": "id", "trade_date": "2026-01-01", "raw_payload": {"source": "actual"}},
        on_conflict="stock_id,trade_date",
    ).execute()
    query, params = cursor.execute.call_args.args
    assert 'ON CONFLICT ("stock_id", "trade_date")' in query.as_string()
    assert '"raw_payload" = EXCLUDED."raw_payload"' in query.as_string()
    assert isinstance(params[2], Jsonb)


def test_unfiltered_mutations_rejected():
    client, cursor = client_with_cursor()
    with pytest.raises(ValueError, match="Unfiltered"):
        client.table("stocks").delete().execute()
    cursor.execute.assert_not_called()
