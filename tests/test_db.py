"""Tests for app.db: schema reading and read-only query execution."""

import pytest

from app.db import get_schema, run_query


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


def test_run_query_returns_column_names_and_rows():
    columns, rows = run_query(
        "select customer_id, first_name, last_name from customer order by customer_id limit 3"
    )

    assert columns == ["customer_id", "first_name", "last_name"]
    assert rows == [
        (1, "Luís", "Gonçalves"),
        (2, "Leonie", "Köhler"),
        (3, "François", "Tremblay"),
    ]


def test_run_query_returns_at_most_500_rows():
    columns, rows = run_query("select track_id from track order by track_id")

    assert columns == ["track_id"]
    assert len(rows) == 500
    assert rows[0] == (1,)
    assert rows[-1] == (500,)


def test_run_query_rejects_statement_without_result_columns():
    with pytest.raises(ValueError, match="did not return"):
        run_query("set statement_timeout = '5s'")
