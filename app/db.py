"""Database helpers: read the schema and run read-only queries."""

import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

URL = os.environ["DATABASE_URL"]


def get_schema():
    """Return the public tables, columns and foreign keys as compact text."""
    with psycopg.connect(URL) as con:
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
    return "\n".join([f"{table}({columns})" for table, columns in cols] + [f"{table}: {definition}" for table, definition in fks])


def run_query(sql):
    """Run one query as the read-only reader and return (columns, rows), up to 500 rows."""
    with psycopg.connect(URL) as con:
        cur = con.execute(sql)
        if cur.description is None:
            raise ValueError("Query did not return any result columns")
        columns = [column.name for column in cur.description]
        return columns, cur.fetchmany(500)
