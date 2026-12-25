"""Database helpers: read the schema, list tables, and run read-only queries."""

import os
from decimal import Decimal

import psycopg
from dotenv import load_dotenv

load_dotenv()

URL = os.environ["DATABASE_URL"]
MAX_ROWS = 500


def connect():
    return psycopg.connect(
        URL,
        connect_timeout=5,
        options="-c statement_timeout=5000",
    )


def kind(con, oid):
    info = con.adapters.types.get(oid)
    name = info.name if info and info.oid == oid else ""
    if name in ("int2", "int4", "int8", "numeric", "float4", "float8"):
        return "number"
    if name in ("date", "timestamp", "timestamptz"):
        return "date"
    if name in ("text", "varchar", "bpchar"):
        return "text"
    return "other"


def run_query(sql):
    """Run one query as the read-only reader via a server-side cursor."""
    # A named (server-side) cursor sends only the rows we ask for.
    with connect() as con, con.cursor(name="ask") as cur:
        cur.execute(sql)
        if not cur.description:
            raise ValueError("Query did not return any result columns")
        rows = cur.fetchmany(MAX_ROWS + 1)
        columns = [d.name for d in cur.description]
        types = [kind(con, d.type_code) for d in cur.description]
    return {
        "columns": columns,
        "types": types,
        "rows": [
            [float(v) if isinstance(v, Decimal) else v for v in r]
            for r in rows[:MAX_ROWS]
        ],
        "truncated": len(rows) > MAX_ROWS,
    }


def get_schema():
    """Return the public tables, columns and foreign keys as compact text."""
    with connect() as con:
        cols = con.execute(
            """
            SELECT table_name,
                   string_agg(column_name || ' ' || data_type, ', ' ORDER BY ordinal_position)
            FROM information_schema.columns
            WHERE table_schema = 'public'
            GROUP BY table_name
            ORDER BY table_name
            """
        ).fetchall()
        fks = con.execute(
            """
            SELECT conrelid::regclass::text, pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE contype = 'f' AND connamespace = 'public'::regnamespace
            ORDER BY 1, 2
            """
        ).fetchall()
    return "\n".join(
        [f"{table}({columns})" for table, columns in cols]
        + [f"{table}: {definition}" for table, definition in fks]
    )


def get_tables():
    """Return public tables and their columns for the workbench sidebar."""
    with connect() as con:
        rows = con.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
            """
        ).fetchall()
    tables = {}
    for table, column, type_ in rows:
        tables.setdefault(table, []).append({"name": column, "type": type_})
    return [{"name": t, "columns": c} for t, c in tables.items()]
