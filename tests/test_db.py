"""Tests for app.db: schema reading, table listing, and read-only server-side cursor execution."""

from decimal import Decimal

import pytest

from app import db
from app.db import get_schema, get_tables, run_query


def test_get_schema_lists_every_public_table_with_columns():
    lines = get_schema().splitlines()

    table_lines = [line for line in lines if ": FOREIGN KEY" not in line]
    assert len(table_lines) == 11

    customer_line = next(line for line in lines if line.startswith("customer("))
    assert "customer_id integer" in customer_line
    assert "country character varying" in customer_line
    assert "email character varying" in customer_line


def test_get_schema_lists_foreign_keys():
    lines = get_schema().splitlines()

    foreign_key_lines = [line for line in lines if ": FOREIGN KEY" in line]
    assert len(foreign_key_lines) == 11
    assert "invoice: FOREIGN KEY (customer_id) REFERENCES customer(customer_id)" in lines
    assert "invoice_line: FOREIGN KEY (track_id) REFERENCES track(track_id)" in lines
    assert "customer: FOREIGN KEY (support_rep_id) REFERENCES employee(employee_id)" in lines


def test_get_schema_is_deterministic():
    assert get_schema() == get_schema()


def test_get_tables_returns_structured_table_and_column_list():
    tables = get_tables()

    assert len(tables) == 11
    customer = next(t for t in tables if t["name"] == "customer")
    assert {"name": "customer_id", "type": "integer"} in customer["columns"]
    assert {"name": "country", "type": "character varying"} in customer["columns"]


def test_run_query_returns_dict_with_columns_types_rows_and_truncated():
    result = run_query(
        "select customer_id, first_name, last_name from customer order by customer_id limit 3"
    )

    assert result["columns"] == ["customer_id", "first_name", "last_name"]
    assert result["types"] == ["number", "text", "text"]
    assert result["rows"] == [
        [1, "Luís", "Gonçalves"],
        [2, "Leonie", "Köhler"],
        [3, "François", "Tremblay"],
    ]
    assert result["truncated"] is False


def test_run_query_converts_decimal_to_float_and_marks_date_column():
    result = run_query(
        "select invoice_date, total from invoice order by invoice_id limit 1"
    )

    assert result["types"] == ["date", "number"]
    assert isinstance(result["rows"][0][1], float)


def test_run_query_returns_at_most_500_rows_and_flags_truncated():
    result = run_query("select track_id from track order by track_id")

    assert result["columns"] == ["track_id"]
    assert result["types"] == ["number"]
    assert len(result["rows"]) == 500
    assert result["rows"][0] == [1]
    assert result["rows"][-1] == [500]
    assert result["truncated"] is True


def test_run_query_rejects_statement_without_result_columns():
    import psycopg

    with pytest.raises((ValueError, psycopg.errors.SyntaxError)):
        run_query("set statement_timeout = '5s'")


def test_kind_maps_postgres_types_and_unknown_to_other():
    class _Type:
        def __init__(self, oid, name):
            self.oid = oid
            self.name = name

    class _Con:
        class adapters:
            types = {
                23: _Type(23, "int4"),
                1700: _Type(1700, "numeric"),
                1082: _Type(1082, "date"),
                1114: _Type(1114, "timestamp"),
                1184: _Type(1184, "timestamptz"),
                25: _Type(25, "text"),
                1043: _Type(1043, "varchar"),
                16: _Type(16, "bool"),
            }

    assert db.kind(_Con(), 23) == "number"
    assert db.kind(_Con(), 1700) == "number"
    assert db.kind(_Con(), 1082) == "date"
    assert db.kind(_Con(), 1114) == "date"
    assert db.kind(_Con(), 1184) == "date"
    assert db.kind(_Con(), 25) == "text"
    assert db.kind(_Con(), 1043) == "text"
    assert db.kind(_Con(), 16) == "other"
    assert db.kind(_Con(), 99999) == "other"
    assert not isinstance(Decimal("1.5"), int)
