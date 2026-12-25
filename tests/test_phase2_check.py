"""Tests for the Phase 2 checkpoint script (no LLM or database needed)."""

from decimal import Decimal

from scripts import phase2_check


def test_questions_has_ten_simple_questions():
    assert len(phase2_check.QUESTIONS) == 10


def test_matches_accepts_equal_number_in_any_numeric_type():
    assert phase2_check._matches([(Decimal("59.00"),)], 59)
    assert phase2_check._matches([(59,)], 59.0)
    assert not phase2_check._matches([(58,)], 59)
    assert not phase2_check._matches([], 59)
    assert not phase2_check._matches([(59, "extra")], 59)


def test_ask_retries_once_with_the_previous_error(monkeypatch):
    calls = []

    def fake_write_sql(question, schema, error=None):
        calls.append(error)
        return "SELECT 1" if error else "SELECT broken"

    def fake_run_query(sql):
        if sql == "SELECT broken":
            raise RuntimeError("column does not exist")
        return {"columns": ["count"], "types": ["number"], "rows": [[59]], "truncated": False}

    monkeypatch.setattr(phase2_check, "write_sql", fake_write_sql)
    monkeypatch.setattr(phase2_check, "run_query", fake_run_query)

    sql, columns, rows, retried_error = phase2_check.ask("How many customers?", "schema")

    assert calls == [None, "column does not exist"]
    assert sql == "SELECT 1"
    assert columns == ["count"]
    assert rows == [[59]]
    assert retried_error == "column does not exist"


def test_main_reports_all_correct_answers(monkeypatch, capsys):
    expected = dict(phase2_check.QUESTIONS)

    def fake_ask(question, schema):
        return "SELECT 1", ["count"], [(expected[question],)], None

    monkeypatch.setattr(phase2_check, "get_schema", lambda: "schema")
    monkeypatch.setattr(phase2_check, "ask", fake_ask)

    assert phase2_check.main() == 0
    assert "10/10 questions answered correctly" in capsys.readouterr().out
