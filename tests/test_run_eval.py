"""Tests for eval.run_eval: row comparison, SQL generation retries and scoring."""

from datetime import date, datetime
from decimal import Decimal

from eval import run_eval


def test_rows_match_ignores_row_order_by_default():
    expected = [("USA", 13), ("Canada", 8)]
    actual = [("Canada", 8), ("USA", 13)]

    assert run_eval.rows_match(expected, actual)
    assert not run_eval.rows_match(expected, actual, ordered=True)


def test_rows_match_keeps_order_when_asked():
    expected = [("USA", 13), ("Canada", 8)]

    assert run_eval.rows_match(expected, expected, ordered=True)


def test_rows_match_compares_numbers_across_types_and_rounds_to_two_places():
    assert run_eval.rows_match([(Decimal("2328.60"),)], [(2328.6,)])
    assert run_eval.rows_match([(Decimal("5.6519417"),)], [(5.65,)])
    assert run_eval.rows_match([(Decimal("59.00"),)], [(59,)])
    assert not run_eval.rows_match([(59,)], [(58,)])
    assert not run_eval.rows_match([(Decimal("5.66"),)], [(5.65,)])


def test_rows_match_treats_midnight_timestamps_and_dates_as_the_same_day():
    assert run_eval.rows_match(
        [(date(2022, 9, 1), Decimal("36.63"))],
        [(datetime(2022, 9, 1, 0, 0), Decimal("36.63"))],
    )
    assert run_eval.rows_match([(date(2022, 9, 1),)], [("2022-09-01",)])
    assert not run_eval.rows_match(
        [(date(2022, 9, 1),)],
        [(datetime(2022, 9, 1, 12, 30),)],
    )


def test_rows_match_strips_string_whitespace_but_stays_case_sensitive():
    assert run_eval.rows_match([("Rock",)], [(" Rock ",)])
    assert not run_eval.rows_match([("Rock",)], [("rock",)])


def test_rows_match_requires_the_same_columns_rows_and_multiplicity():
    assert not run_eval.rows_match([("USA",)], [("USA", 13)])
    assert not run_eval.rows_match([(1,), (1,)], [(1,)])
    assert not run_eval.rows_match([(1, None)], [(1, 0)])
    assert run_eval.rows_match([("a", None), ("b", 1)], [("b", 1), ("a", None)])


def test_generate_retries_rejected_sql_then_returns_the_good_answer(monkeypatch):
    calls = []

    def fake_write_sql(question, schema, error=None):
        calls.append(error)
        return "DELETE FROM customer" if error is None else "SELECT count(*) FROM customer"

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)
    monkeypatch.setattr(
        run_eval,
        "run_query",
        lambda sql: {"columns": ["count"], "types": ["number"], "rows": [[59]], "truncated": False}
        if "count" in sql
        else (_ for _ in ()).throw(AssertionError(sql)),
    )

    answer = run_eval.generate("How many customers?", "schema")

    assert answer["sql"] == "SELECT count(*) FROM customer"
    assert answer["rows"] == [[59]]
    assert answer["attempts"] == 2
    assert answer["error"] is None
    assert calls[0] is None
    assert "single SELECT" in calls[1]


def test_generate_retries_when_the_query_fails_in_the_database(monkeypatch):
    calls = []

    def fake_write_sql(question, schema, error=None):
        calls.append(error)
        return "SELECT missing FROM customer" if error is None else "SELECT count(*) FROM customer"

    def fake_run_query(sql):
        if "missing" in sql:
            raise RuntimeError('column "missing" does not exist')
        return {"columns": ["count"], "types": ["number"], "rows": [[59]], "truncated": False}

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)
    monkeypatch.setattr(run_eval, "run_query", fake_run_query)

    answer = run_eval.generate("How many customers?", "schema")

    assert answer["sql"] == "SELECT count(*) FROM customer"
    assert answer["rows"] == [[59]]
    assert answer["attempts"] == 2
    assert calls[1] == 'column "missing" does not exist'


def test_generate_gives_up_after_three_attempts(monkeypatch):
    calls = []

    def fake_write_sql(question, schema, error=None):
        calls.append(error)
        return "DELETE FROM customer"

    def fake_run_query(sql):
        raise AssertionError("should not run a rejected query")

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)
    monkeypatch.setattr(run_eval, "run_query", fake_run_query)

    answer = run_eval.generate("Delete all customers", "schema")

    assert answer["sql"] == "DELETE FROM customer"
    assert answer["rows"] is None
    assert answer["attempts"] == 3
    assert "single SELECT" in answer["error"]
    assert len(calls) == 3
    assert "single SELECT" in calls[1]
    assert "single SELECT" in calls[2]


def test_generate_stops_on_a_model_error_after_three_attempts(monkeypatch):
    calls = []

    def fake_write_sql(question, schema, error=None):
        calls.append(error)
        raise ConnectionError("model is unavailable")

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)

    answer = run_eval.generate("How many customers?", "schema")

    assert answer["sql"] is None
    assert answer["rows"] is None
    assert answer["attempts"] == 3
    assert "model is unavailable" in answer["error"]
    assert len(calls) == 3


def test_is_rate_limit_detects_common_quota_messages():
    assert run_eval.is_rate_limit(Exception("429 Too Many Requests"))
    assert run_eval.is_rate_limit(Exception("RESOURCE_EXHAUSTED: quota exceeded"))
    assert run_eval.is_rate_limit(Exception("rate limit reached"))
    assert not run_eval.is_rate_limit(Exception('column "foo" does not exist'))


def test_is_rate_limit_checks_chained_cause_for_llm_unavailable():
    from app.llm import LLMUnavailable

    try:
        try:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        except RuntimeError as inner:
            raise LLMUnavailable() from inner
    except LLMUnavailable as wrapped:
        assert run_eval.is_rate_limit(wrapped)

    assert not run_eval.is_rate_limit(LLMUnavailable())


def test_write_sql_with_backoff_waits_and_retries_after_a_rate_limit(monkeypatch):
    waits = []
    replies = [Exception("429 RESOURCE_EXHAUSTED"), "SELECT 1"]

    def fake_write_sql(question, schema, error=None):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)

    sql = run_eval.write_sql_with_backoff(
        "question", "schema", None, retries=3, wait=7, sleep=waits.append
    )

    assert sql == "SELECT 1"
    assert waits == [7]


def test_write_sql_with_backoff_does_not_retry_other_errors(monkeypatch):
    waits = []

    def fake_write_sql(question, schema, error=None):
        raise ValueError("bad prompt")

    monkeypatch.setattr(run_eval, "write_sql", fake_write_sql)

    try:
        run_eval.write_sql_with_backoff(
            "question", "schema", None, retries=3, wait=7, sleep=waits.append
        )
    except ValueError as error:
        assert str(error) == "bad prompt"
    else:
        raise AssertionError("ValueError should have been raised")
    assert waits == []


def test_evaluate_compares_generated_rows_against_reference_rows(monkeypatch):
    questions = [
        {
            "id": "Q1",
            "difficulty": "easy",
            "question": "How many customers?",
            "sql": "SELECT count(*) FROM customer",
            "ordered": False,
        },
        {
            "id": "Q2",
            "difficulty": "medium",
            "question": "Customers by country",
            "sql": "SELECT country, count(*) FROM customer GROUP BY country",
            "ordered": True,
        },
    ]
    reference_results = {
        questions[0]["sql"]: {"columns": ["count"], "types": ["number"], "rows": [[59]], "truncated": False},
        questions[1]["sql"]: {
            "columns": ["country", "count"],
            "types": ["text", "number"],
            "rows": [["USA", 13], ["Canada", 8]],
            "truncated": False,
        },
    }
    monkeypatch.setattr(run_eval, "run_query", lambda sql: reference_results[sql])
    answers = {
        "How many customers?": {"sql": "SELECT 59", "columns": ["n"], "rows": [(Decimal("59.0"),)], "attempts": 1, "error": None},
        "Customers by country": {"sql": "SELECT x", "columns": ["country", "n"], "rows": [("Canada", 8), ("USA", 13)], "attempts": 1, "error": None},
    }
    monkeypatch.setattr(run_eval, "generate", lambda question, schema: answers[question])

    results = run_eval.evaluate(questions, "schema")

    assert [r["passed"] for r in results] == [True, False]
    assert [r["reason"] for r in results] == ["pass", "wrong_result"]
    summary = run_eval.summarize(results)
    assert summary == {
        "total": 2,
        "passed": 1,
        "score": 0.5,
        "by_difficulty": {
            "easy": {"passed": 1, "total": 1},
            "medium": {"passed": 0, "total": 1},
        },
    }


def test_evaluate_marks_generation_errors_as_failures(monkeypatch):
    questions = [
        {
            "id": "Q1",
            "difficulty": "hard",
            "question": "Broken",
            "sql": "SELECT 1",
            "ordered": False,
        }
    ]
    monkeypatch.setattr(
        run_eval,
        "run_query",
        lambda sql: {"columns": ["n"], "types": ["number"], "rows": [[1]], "truncated": False},
    )
    monkeypatch.setattr(
        run_eval,
        "generate",
        lambda question, schema: {"sql": None, "columns": None, "rows": None, "attempts": 3, "error": "boom"},
    )

    results = run_eval.evaluate(questions, "schema")

    assert results[0]["passed"] is False
    assert results[0]["reason"] == "error"
    assert results[0]["error"] == "boom"


def test_summarize_reports_score_and_difficulty_breakdown():
    results = [
        {"difficulty": "easy", "passed": True},
        {"difficulty": "easy", "passed": False},
        {"difficulty": "hard", "passed": True},
    ]

    assert run_eval.summarize(results) == {
        "total": 3,
        "passed": 2,
        "score": 0.6667,
        "by_difficulty": {
            "easy": {"passed": 1, "total": 2},
            "hard": {"passed": 1, "total": 1},
        },
    }


def test_save_results_writes_json_with_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path)
    monkeypatch.setenv("MODEL", "google_genai:test-model")
    results = [{"id": "E01", "passed": True, "rows": [(1, Decimal("1.50"), date(2022, 1, 1))]}]
    summary = run_eval.summarize([{"difficulty": "easy", "passed": True}])

    path = run_eval.save_results("baseline", results, summary, question_set="train")

    assert path == tmp_path / "baseline.json"
    saved = run_eval.json.loads(path.read_text(encoding="utf-8"))
    assert saved["label"] == "baseline"
    assert saved["model"] == "google_genai:test-model"
    assert saved["question_set"] == "train"
    assert saved["summary"] == summary
    assert saved["results"][0]["rows"] == [[1, 1.5, "2022-01-01"]]
    assert "date" in saved


def test_main_runs_selected_ids_prints_summary_and_saves(monkeypatch, tmp_path, capsys):
    questions = run_eval.load_questions(run_eval.TRAIN_FILE)
    saved = {}
    seen = []

    def fake_evaluate(selected, schema, delay=0.0):
        seen.extend(q["id"] for q in selected)
        return [
            {
                "id": q["id"],
                "difficulty": q["difficulty"],
                "passed": q["id"] == "E01",
                "reason": "pass" if q["id"] == "E01" else "wrong_result",
            }
            for q in selected
        ]

    def fake_save(label, results, summary, question_set):
        saved["label"] = label
        saved["summary"] = summary
        saved["question_set"] = question_set
        return tmp_path / f"{label}.json"

    monkeypatch.setattr(run_eval, "get_schema", lambda: "schema")
    monkeypatch.setattr(run_eval, "evaluate", fake_evaluate)
    monkeypatch.setattr(run_eval, "save_results", fake_save)

    code = run_eval.main(["--ids", "E01,E02", "--label", "try1"])

    out = capsys.readouterr().out
    assert code == 1
    assert seen == ["E01", "E02"]
    assert "1/2 (50.0%)" in out
    assert "failed: E02" in out
    assert saved["label"] == "try1"
    assert saved["question_set"] == "train"
    assert saved["summary"]["passed"] == 1
    assert questions  # train file loads


def test_load_questions_rejects_unknown_ids(monkeypatch, capsys):
    monkeypatch.setattr(run_eval, "get_schema", lambda: "schema")

    try:
        run_eval.main(["--ids", "NOPE"])
    except SystemExit as error:
        assert "NOPE" in str(error)
    else:
        raise AssertionError("SystemExit should have been raised")
