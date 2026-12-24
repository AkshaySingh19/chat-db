"""Tests for scripts.init_hosted_db (pure helpers; no hosted database needed)."""

import pytest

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


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConn:
    def __init__(self, url, *, is_reader=False, has_customer=False, existing_tables=0, allow_delete=False):
        self.url = url
        self.is_reader = is_reader
        self.has_customer = has_customer
        self.existing_tables = existing_tables
        self.allow_delete = allow_delete
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, params=None):
        text = str(statement)
        self.executed.append(text)
        if text.startswith("SELECT to_regclass"):
            return _FakeResult(("customer" if self.has_customer else None,))
        if "FROM information_schema.tables" in text:
            return _FakeResult((self.existing_tables,))
        if text == "SELECT current_database()":
            return _FakeResult(("chinook",))
        if "FROM pg_roles" in text:
            return _FakeResult((None,))
        if text.startswith("SELECT current_user"):
            return _FakeResult(("reader", "on", "5s"))
        if text.startswith("SELECT count(*) FROM customer"):
            return _FakeResult((59,))
        if text.startswith("DELETE FROM customer") and not self.allow_delete:
            raise init_hosted_db.errors.ReadOnlySqlTransaction("read-only")
        return _FakeResult((None,))

    def commit(self):
        pass


def test_initialize_verifies_on_admin_host_and_returns_base_url(monkeypatch):
    seen_urls = []
    admin_url = "postgresql://admin:pw@ext-host:5432/chinook?sslmode=require"
    internal_url = "postgresql://admin:pw@int-host:5432/chinook"

    def fake_connect(url):
        seen_urls.append(url)
        return _FakeConn(url, is_reader=url.startswith("postgresql://reader:"))

    monkeypatch.setattr(init_hosted_db.psycopg, "connect", fake_connect)

    result = init_hosted_db.initialize(admin_url, base_url=internal_url, password="secret")

    assert result == {
        "reader_url": "postgresql://reader:secret@int-host:5432/chinook",
        "loaded": True,
        "customers": 59,
    }
    assert seen_urls[0] == admin_url
    assert all("ext-host" in url for url in seen_urls[1:])


def test_initialize_rejects_non_empty_database_without_customer(monkeypatch):
    monkeypatch.setattr(
        init_hosted_db.psycopg,
        "connect",
        lambda url: _FakeConn(url, has_customer=False, existing_tables=2),
    )

    with pytest.raises(RuntimeError, match="empty database"):
        init_hosted_db.initialize("postgresql://admin:pw@ext-host/db", password="secret")


def test_main_writes_url_file(monkeypatch, tmp_path):
    monkeypatch.setattr(
        init_hosted_db,
        "initialize",
        lambda admin_url, base_url=None: {
            "reader_url": "postgresql://reader:pw@int-host/chinook",
            "loaded": False,
            "customers": 59,
        },
    )
    out = tmp_path / "reader.env"

    rc = init_hosted_db.main(
        ["--admin-url", "postgresql://admin:pw@ext-host/chinook", "--url-file", str(out)]
    )

    assert rc == 0
    assert out.read_text(encoding="utf-8") == "DATABASE_URL=postgresql://reader:pw@int-host/chinook\n"
