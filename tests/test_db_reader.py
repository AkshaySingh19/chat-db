"""Phase 1 checkpoint: prove the app's Postgres role can read but not change data."""

import psycopg
import pytest


def test_reader_can_select_customers(reader_connection):
    with reader_connection.cursor() as cur:
        cur.execute("select current_user")
        assert cur.fetchone()[0] == "reader"

        cur.execute("select count(*) from customer")
        assert cur.fetchone()[0] == 59


def test_reader_has_select_but_not_delete_privilege(reader_connection):
    with reader_connection.cursor() as cur:
        cur.execute(
            "select has_table_privilege(current_user, 'public.customer', 'SELECT'), "
            "has_table_privilege(current_user, 'public.customer', 'DELETE')"
        )
        can_select, can_delete = cur.fetchone()

    assert can_select is True
    assert can_delete is False


def test_reader_session_is_read_only_with_timeout(reader_connection):
    with reader_connection.cursor() as cur:
        cur.execute("show transaction_read_only")
        assert cur.fetchone()[0] == "on"

        cur.execute("show statement_timeout")
        assert cur.fetchone()[0] == "5s"


def test_reader_cannot_delete_customers(database_url):
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("select count(*) from customer")
            before = cur.fetchone()[0]

            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                cur.execute("delete from customer where customer_id = 1")

            conn.rollback()
            cur.execute("select count(*) from customer")
            assert cur.fetchone()[0] == before


def test_reader_without_read_only_still_cannot_delete(database_url):
    """Even with read-only turned off, the role has no DELETE privilege."""
    with psycopg.connect(database_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("set default_transaction_read_only = off")

            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("delete from customer where customer_id = 1")

            cur.execute("select count(*) from customer")
            assert cur.fetchone()[0] == 59
