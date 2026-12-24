"""Tests for scripts.init_hosted_db (pure helpers; no hosted database needed)."""

from scripts import init_hosted_db


def test_strip_psql_only_removes_only_database_and_meta_commands():
    raw = "\n".join(
        [
            "/******",
            "   Drop database if it exists",
            "******/",
            "DROP DATABASE IF EXISTS chinook;",
            "CREATE DATABASE chinook;",
            r"\c chinook;",
            "CREATE TABLE customer (customer_id INT);",
            "   \\connect other",
        ]
    )

    cleaned = init_hosted_db.strip_psql_only(raw).splitlines()

    assert cleaned == [
        "/******",
        "   Drop database if it exists",
        "******/",
        "CREATE TABLE customer (customer_id INT);",
    ]


def test_chinook_sql_is_ready_to_run_inside_one_database():
    sql = init_hosted_db.load_chinook_sql()

    assert "DROP DATABASE" not in sql
    assert "CREATE DATABASE" not in sql
    assert r"\c chinook" not in sql
    assert "CREATE TABLE customer" in sql
    assert "INSERT INTO customer" in sql
    assert sql.rstrip().endswith(";")


def test_build_reader_url_swaps_credentials_and_keeps_host_and_query():
    url = init_hosted_db.build_reader_url(
        "postgresql://chinook_admin:s3cret@dpg-abc-a.oregon-postgres.render.com:5432/chinook?sslmode=require",
        "new-password",
    )

    assert (
        url
        == "postgresql://reader:new-password@dpg-abc-a.oregon-postgres.render.com:5432/chinook?sslmode=require"
    )


def test_build_reader_url_can_use_an_internal_host_from_base_url():
    url = init_hosted_db.build_reader_url(
        "postgresql://chinook_admin:pw@dpg-abc-a:5432/chinook?sslmode=require",
        "pw2",
    )

    assert url == "postgresql://reader:pw2@dpg-abc-a:5432/chinook?sslmode=require"
