r"""Phase 2 checkpoint: ask 10 simple questions end to end (LLM -> SQL -> Postgres).

Run from the project root:
    .venv\Scripts\python.exe scripts\phase2_check.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import get_schema, run_query  # noqa: E402
from app.llm import write_sql  # noqa: E402

QUESTIONS = [
    ("How many customers are there?", 59),
    ("How many tracks are there?", 3503),
    ("How many albums are there?", 347),
    ("How many artists are there?", 275),
    ("How many invoices are there?", 412),
    ("How many employees are there?", 8),
    ("How many genres are there?", 25),
    ("How many customers are from the USA?", 13),
    ("How many customers are from Brazil?", 5),
    ("How many Rock tracks are there?", 1297),
]


def _matches(rows, expected):
    """True when the query returned one row and one number equal to expected."""
    if not rows or len(rows[0]) != 1:
        return False
    try:
        return float(rows[0][0]) == float(expected)
    except (TypeError, ValueError):
        return rows[0][0] == expected


def ask(question, schema):
    """Write SQL for the question, retrying once with the error if the query fails."""
    sql = write_sql(question, schema)
    try:
        result = run_query(sql)
        return sql, result["columns"], result["rows"], None
    except Exception as first_error:
        sql = write_sql(question, schema, error=str(first_error))
        result = run_query(sql)
        return sql, result["columns"], result["rows"], str(first_error)


def main():
    schema = get_schema()
    passed = 0

    for number, (question, expected) in enumerate(QUESTIONS, start=1):
        print(f"\n{number}. {question}")
        try:
            sql, columns, rows, retried_error = ask(question, schema)
        except Exception as error:
            print(f"   ERROR: {error}")
            continue
        if retried_error:
            print(f"   (retried after: {retried_error})")
        print(f"   SQL: {sql}")
        print(f"   Result: {columns} -> {rows}")
        ok = _matches(rows, expected)
        passed += ok
        print(f"   {'PASS' if ok else 'FAIL'} (expected {expected})")

    total = len(QUESTIONS)
    print(f"\n{passed}/{total} questions answered correctly")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
