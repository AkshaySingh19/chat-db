r"""Load Chinook into an empty hosted database and create the read-only reader role.

Run from the project root with the *admin* connection URL of a fresh, empty database:

    $env:ADMIN_DATABASE_URL = "postgresql://chinook_admin:...@.../chinook"
    .venv\Scripts\python.exe scripts\init_hosted_db.py

Use Render's *external* URL for this script (it runs on your machine). If you also
pass the database's *internal* admin URL with --base-url, the printed reader URL
will use that internal host, which is what the API service on Render should use.
Pass --url-file PATH to write DATABASE_URL=... to a file instead of printing it.

The script:
  1. Loads db/Chinook_PostgreSql.sql (minus psql-only DROP/CREATE DATABASE and \c lines)
     if the public schema has no tables yet.
  2. Creates (or updates) the `reader` login with a fresh random password and the
     same read-only settings as local development: SELECT only, read-only
     transactions, 5-second statement timeout.
  3. Verifies the reader can read customer and cannot delete, then prints the
     ready-to-use reader connection URL. Re-running it rotates the reader password.
"""

import argparse
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import psycopg
from psycopg import errors, sql

ROOT = Path(__file__).resolve().parents[1]
CHINOOK_SQL = ROOT / "db" / "Chinook_PostgreSql.sql"

# psql meta-commands and database creation are only valid in psql, not over a
# connection that is already pointing at the target database. The statement
# patterns require a trailing semicolon so the "Drop database" prose inside the
# script's comment blocks is left alone.
PSQL_ONLY_LINE = re.compile(
    r"^\s*(?:(?:DROP|CREATE)\s+DATABASE\b[^;]*;|\\c\b.*|\\connect\b.*)\s*$",
    re.IGNORECASE,
)
READER_ROLE = "reader"


def strip_psql_only(text):
    r"""Remove DROP/CREATE DATABASE and \c lines from the Chinook SQL script."""
    return "\n".join(line for line in text.splitlines() if not PSQL_ONLY_LINE.match(line))


def load_chinook_sql():
    """Return the Chinook schema and data SQL that can run inside one database."""
    return strip_psql_only(CHINOOK_SQL.read_text(encoding="utf-8"))


def build_reader_url(base_url, password):
    """Return base_url with its user/password replaced by the reader login."""
    parts = urlsplit(base_url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port else ""
    netloc = f"{READER_ROLE}:{quote(password, safe='')}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _tables_exist(conn):
    row = conn.execute("SELECT to_regclass('public.customer')").fetchone()
    return row[0] is not None


def _ensure_schema_loaded(conn):
    """Load Chinook into an empty database; leave an already-loaded one alone."""
    if _tables_exist(conn):
        return False
    existing = conn.execute(
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
    ).fetchone()[0]
    if existing:
        raise RuntimeError(
            "The target database already has tables but no customer table. "
            "Point ADMIN_DATABASE_URL at a fresh, empty database."
        )
    conn.execute(load_chinook_sql())
    conn.commit()
    return True


def _ensure_reader_role(conn, password):
    """Create or update the reader login and grant it read-only access."""
    database = conn.execute("SELECT current_database()").fetchone()[0]
    exists = conn.execute(
        "SELECT 1 FROM pg_roles WHERE rolname = %s", (READER_ROLE,)
    ).fetchone()

    if exists:
        conn.execute(
            sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(READER_ROLE), sql.Literal(password)
            )
        )
    else:
        conn.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(READER_ROLE), sql.Literal(password)
            )
        )

    statements = [
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(database), sql.Identifier(READER_ROLE)
        ),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(READER_ROLE)),
        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(
            sql.Identifier(READER_ROLE)
        ),
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {}"
        ).format(sql.Identifier(READER_ROLE)),
        sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(
            sql.Identifier(READER_ROLE)
        ),
        sql.SQL("ALTER ROLE {} SET statement_timeout = '5s'").format(
            sql.Identifier(READER_ROLE)
        ),
        sql.SQL("ALTER ROLE {} CONNECTION LIMIT 10").format(
            sql.Identifier(READER_ROLE)
        ),
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(
            sql.Identifier(database)
        ),
    ]
    for statement in statements:
        conn.execute(statement)
    conn.commit()
    # Managed hosts such as Render deny temp_file_limit to non-superusers.
    try:
        conn.execute(
            sql.SQL("ALTER ROLE {} SET temp_file_limit = '100MB'").format(
                sql.Identifier(READER_ROLE)
            )
        )
        conn.commit()
    except errors.InsufficientPrivilege:
        conn.rollback()
        print("Warning: temp_file_limit requires superuser privileges; skipped.")


def _verify_reader(reader_url):
    """Connect as reader, check the settings, and prove writes are blocked."""
    with psycopg.connect(reader_url) as conn:
        user, read_only, timeout = conn.execute(
            "SELECT current_user, current_setting('default_transaction_read_only'), "
            "current_setting('statement_timeout')"
        ).fetchone()
        customers = conn.execute("SELECT count(*) FROM customer").fetchone()[0]
        if user != READER_ROLE:
            raise RuntimeError(f"Expected to connect as reader, got {user!r}")
        if read_only != "on":
            raise RuntimeError("reader does not have default_transaction_read_only=on")
        if timeout != "5s":
            raise RuntimeError(f"reader statement_timeout is {timeout!r}, expected '5s'")
        if customers != 59:
            raise RuntimeError(f"Expected 59 customers, found {customers}")
    with psycopg.connect(reader_url) as conn:
        try:
            conn.execute("DELETE FROM customer WHERE customer_id = -1")
        except errors.ReadOnlySqlTransaction:
            pass
        else:
            raise RuntimeError("reader was able to run DELETE; refusing to continue")
    return customers


def initialize(admin_url, base_url=None, password=None):
    """Load Chinook, create the reader role, verify it, and return the reader URL."""
    password = password or secrets.token_hex(24)
    with psycopg.connect(admin_url) as conn:
        loaded = _ensure_schema_loaded(conn)
        _ensure_reader_role(conn, password)
    # Verify over the admin URL's host (reachable from here); --base-url is only
    # for the URL the hosted API will use, e.g. Render's private network host.
    customers = _verify_reader(build_reader_url(admin_url, password))
    reader_url = build_reader_url(base_url or admin_url, password)
    return {"reader_url": reader_url, "loaded": loaded, "customers": customers}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--admin-url",
        default=os.environ.get("ADMIN_DATABASE_URL"),
        help="Admin connection URL (default: $ADMIN_DATABASE_URL).",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Optional URL whose host/port/params the printed reader URL uses "
        "(e.g. Render's internal admin URL). Defaults to --admin-url.",
    )
    parser.add_argument(
        "--url-file",
        default=None,
        help="Write DATABASE_URL=<reader URL> to this file instead of printing it.",
    )
    args = parser.parse_args(argv)
    if not args.admin_url:
        parser.error("Set ADMIN_DATABASE_URL or pass --admin-url.")

    result = initialize(args.admin_url, base_url=args.base_url)
    print(
        ("Loaded Chinook into the database. " if result["loaded"] else "Chinook was already loaded. ")
        + f"Reader verified: {result['customers']} customers, read-only, 5s timeout."
    )
    if args.url_file:
        path = Path(args.url_file)
        path.write_text(f"DATABASE_URL={result['reader_url']}\n", encoding="utf-8")
        print(f"Reader DATABASE_URL written to {path} (keep it private).")
    else:
        print("Reader DATABASE_URL (secret; set this on the API host):")
        print(result["reader_url"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
