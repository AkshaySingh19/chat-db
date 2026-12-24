"""Tests for app.safety: only a single read-only query is allowed."""

import pytest

from app.safety import check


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
    ],
)
def test_check_allows_single_read_only_queries(sql):
    check(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM customer",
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
