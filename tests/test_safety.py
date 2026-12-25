"""Tests for app.safety: allowlist tables, block dangerous functions, single read-only query."""

import pytest

from app.safety import check, uses_data


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM customer",
        "select c.country, count(*) from customer c group by c.country order by 2 desc",
        "SELECT count(*) FROM track t JOIN genre g ON t.genre_id = g.genre_id WHERE g.name = 'Rock'",
        "WITH top AS (SELECT customer_id FROM invoice) SELECT count(*) FROM top",
        "SELECT (SELECT count(*) FROM album) AS albums",
        "SELECT 1 UNION SELECT 2",
        "SELECT * FROM customer;",
        "SELECT * FROM public.customer LIMIT 5",
        "SELECT count(*) FROM generate_series(1,100) a",
    ],
)
def test_check_allows_single_read_only_queries(sql):
    check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM customer",
        "DELETE FROM genre",
        "UPDATE customer SET country = 'X'",
        "INSERT INTO genre (genre_id, name) VALUES (999, 'x')",
        "DROP TABLE customer",
        "CREATE TABLE x (id int)",
        "ALTER TABLE customer ADD COLUMN x int",
        "TRUNCATE customer",
        "GRANT SELECT ON customer TO public",
        "SET statement_timeout = '5s'",
        "SHOW ALL",
        "COPY customer TO PROGRAM 'echo hi'",
        "SELECT 1; DELETE FROM customer",
        "SELECT 1; SELECT 2",
    ],
)
def test_check_rejects_writes_multiple_statements_and_non_queries(sql):
    with pytest.raises(ValueError):
        check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "WITH d AS (DELETE FROM customer RETURNING *) SELECT * FROM d",
        "SELECT * INTO customer_backup FROM customer",
        "SELECT * FROM customer FOR UPDATE",
    ],
)
def test_check_rejects_write_or_lock_nodes_hidden_inside_a_select(sql):
    with pytest.raises(ValueError, match="read-only"):
        check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM unknown_table",
        "SELECT * FROM other_schema.customer",
        "SELECT * FROM other_db.public.customer",
    ],
)
def test_check_rejects_non_allowlisted_tables_and_schemas(sql):
    with pytest.raises(ValueError, match="Table not allowed"):
        check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT pg_sleep(600)",
        "SELECT pg_catalog.pg_sleep(600)",
        "SELECT set_config('statement_timeout','0',false)",
        "SELECT dblink('host=evil', 'select 1')",
        "SELECT lo_export(1, '/tmp/x')",
        "SELECT query_to_xml('select 1', true, false, '')",
        "SELECT table_to_xml('customer', true, false, '')",
        "SELECT schema_to_xml('public', true, false, '')",
        "SELECT database_to_xml(true, false, '')",
        "SELECT cursor_to_xml('c', 1, true, false, '')",
    ],
)
def test_check_rejects_blocked_functions(sql):
    with pytest.raises(ValueError, match="Function not allowed"):
        check(sql)


@pytest.mark.parametrize("sql", ["", "   ", "I'm sorry, I can't help with deleting data."])
def test_check_rejects_empty_and_unparseable_text(sql):
    with pytest.raises(ValueError):
        check(sql)


def test_check_error_for_multiple_statements_mentions_single_select():
    with pytest.raises(ValueError, match="single SELECT"):
        check("SELECT 1; SELECT 2")


def test_check_error_for_delete_mentions_single_select():
    with pytest.raises(ValueError, match="single SELECT"):
        check("DELETE FROM customer")


def test_check_allows_leading_assumed_comment():
    check("-- Assumed: top customer by total spend\nSELECT customer_id FROM customer LIMIT 1")


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT count(*) FROM customer", True),
        ("SELECT * FROM public.track LIMIT 5", True),
        ("WITH top AS (SELECT customer_id FROM invoice) SELECT * FROM top", True),
        ("WITH customer AS (SELECT * FROM customer) SELECT * FROM customer", True),
        ("WITH customer AS (SELECT 1 AS x) SELECT * FROM customer", False),
        ("SELECT (SELECT count(*) FROM customer) AS c", True),
        ("SELECT 1 UNION SELECT count(*) FROM album", True),
        ("-- Assumed: spend\nSELECT sum(total) FROM invoice", True),
        ("SELECT 1", False),
        ("SELECT 'aldnjsahdaj', 0 WHERE false", False),
        ("SELECT count(*) FROM generate_series(1, 5) g", False),
        ("WITH fake AS (SELECT 1 AS x) SELECT x FROM fake", False),
    ],
)
def test_uses_data_checks_for_allowlisted_tables(sql, expected):
    assert uses_data(sql) is expected
