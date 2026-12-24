"""Tests for the FastAPI app: POST /ask with retries and safety checks."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Give every test a fresh rate-limit window."""
    main.limiter.reset()
    yield
    main.limiter.reset()


@pytest.fixture
def schema(monkeypatch):
    monkeypatch.setattr(main, "get_schema", lambda: "customer(customer_id integer)")
    return "customer(customer_id integer)"


@pytest.fixture
def fake_write_sql(monkeypatch, schema):
    """Replace the LLM with a scripted list of replies; records every call."""
    calls = []

    def install(*replies):
        def write_sql(question, schema_arg, error=None):
            calls.append({"question": question, "schema": schema_arg, "error": error})
            reply = replies[min(len(calls) - 1, len(replies) - 1)]
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(main, "write_sql", write_sql)
        return calls

    return install


@pytest.fixture
def fake_run_query(monkeypatch):
    """Replace the database with a scripted list of results; records every SQL."""
    queries = []

    def install(*results):
        def run_query(sql):
            queries.append(sql)
            result = results[min(len(queries) - 1, len(results) - 1)]
            if isinstance(result, Exception):
                raise result
            columns, rows = result
            return columns, rows

        monkeypatch.setattr(main, "run_query", run_query)
        return queries

    return install


def test_ask_returns_sql_columns_and_rows(fake_write_sql, fake_run_query, schema):
    llm_calls = fake_write_sql("SELECT count(*) AS total FROM customer")
    queries = fake_run_query((["total"], [(59,)]))

    response = client.post("/ask", json={"question": "How many customers are there?"})

    assert response.status_code == 200
    assert response.json() == {
        "sql": "SELECT count(*) AS total FROM customer",
        "columns": ["total"],
        "rows": [[59]],
    }
    assert llm_calls == [
        {
            "question": "How many customers are there?",
            "schema": schema,
            "error": None,
        }
    ]
    assert queries == ["SELECT count(*) AS total FROM customer"]


def test_ask_retries_with_error_when_safety_check_rejects_sql(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("DELETE FROM customer", "SELECT count(*) FROM customer")
    queries = fake_run_query((["count"], [(59,)]))

    response = client.post("/ask", json={"question": "Delete all customers"})

    assert response.status_code == 200
    assert response.json()["sql"] == "SELECT count(*) FROM customer"
    assert len(llm_calls) == 2
    assert llm_calls[0]["error"] is None
    assert "single SELECT" in llm_calls[1]["error"]
    assert queries == ["SELECT count(*) FROM customer"]


def test_ask_retries_with_error_when_query_fails(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql(
        "SELECT bad_column FROM customer",
        "SELECT count(*) FROM customer",
    )
    queries = fake_run_query(
        RuntimeError('column "bad_column" does not exist'),
        (["count"], [(59,)]),
    )

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert len(llm_calls) == 2
    assert llm_calls[1]["error"] == 'column "bad_column" does not exist'
    assert queries == [
        "SELECT bad_column FROM customer",
        "SELECT count(*) FROM customer",
    ]


def test_ask_chains_errors_across_three_attempts(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql(
        "DELETE FROM customer",
        "SELECT nope FROM customer",
        "SELECT count(*) FROM customer",
    )
    fake_run_query(
        RuntimeError('column "nope" does not exist'),
        (["count"], [(59,)]),
    )

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert llm_calls[0]["error"] is None
    assert "single SELECT" in llm_calls[1]["error"]
    assert llm_calls[2]["error"] == 'column "nope" does not exist'


def test_ask_gives_up_after_three_attempts(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("DELETE FROM customer")
    queries = fake_run_query((["count"], [(59,)]))

    response = client.post("/ask", json={"question": "Delete all customers"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert len(llm_calls) == 3
    assert queries == []


def test_ask_gives_up_after_three_llm_errors(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql(RuntimeError("model is unavailable"))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert len(llm_calls) == 3


def test_ask_fetches_schema_once_per_request(monkeypatch, fake_write_sql, fake_run_query):
    schema_calls = []
    monkeypatch.setattr(
        main,
        "get_schema",
        lambda: schema_calls.append(1) or "customer(customer_id integer)",
    )
    fake_write_sql("DELETE FROM customer", "SELECT count(*) FROM customer")
    fake_run_query((["count"], [(59,)]))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert len(schema_calls) == 1


def test_ask_serializes_decimal_and_date_rows(fake_write_sql, fake_run_query):
    fake_write_sql("SELECT sum(total) AS total, min(invoice_date) AS day FROM invoice")
    fake_run_query((["total", "day"], [(Decimal("523.06"), date(2020, 1, 1))]))

    response = client.post("/ask", json={"question": "Total and first invoice date?"})

    assert response.status_code == 200
    assert response.json()["rows"] == [[523.06, "2020-01-01"]]


@pytest.mark.parametrize("question", ["", "   "])
def test_ask_rejects_blank_question(question):
    response = client.post("/ask", json={"question": question})

    assert response.status_code == 422


def test_ask_requires_question_field():
    response = client.post("/ask", json={})

    assert response.status_code == 422


def test_ask_rejects_oversized_question():
    response = client.post("/ask", json={"question": "x" * 1001})

    assert response.status_code == 422


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ask_returns_429_after_the_rate_limit_is_reached(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("SELECT count(*) AS total FROM customer")
    fake_run_query((["total"], [(59,)]))

    for _ in range(main.limiter.limit):
        assert client.post("/ask", json={"question": "How many customers?"}).status_code == 200

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 429
    assert response.json() == {
        "detail": "Too many questions right now. Please wait a moment and try again."
    }
    assert response.headers["retry-after"] == "60"
    assert len(llm_calls) == main.limiter.limit


def test_rate_limit_is_counted_per_visitor(fake_write_sql, fake_run_query):
    fake_write_sql("SELECT count(*) AS total FROM customer")
    fake_run_query((["total"], [(59,)]))

    # A proxy appends the address it saw on the right; the left part is visitor-controlled.
    first = {"X-Forwarded-For": "198.51.100.7, 203.0.113.1"}
    second = {"X-Forwarded-For": "203.0.113.2"}
    for _ in range(main.limiter.limit):
        assert client.post("/ask", json={"question": "Q"}, headers=first).status_code == 200

    assert client.post("/ask", json={"question": "Q"}, headers=first).status_code == 429
    # Changing the spoofable left-hand entry must not get a fresh allowance.
    spoofed = {"X-Forwarded-For": "198.51.100.99, 203.0.113.1"}
    assert client.post("/ask", json={"question": "Q"}, headers=spoofed).status_code == 429
    assert client.post("/ask", json={"question": "Q"}, headers=second).status_code == 200


def test_rate_limit_ignores_empty_trailing_entry_in_x_forwarded_for(fake_write_sql, fake_run_query):
    fake_write_sql("SELECT count(*) AS total FROM customer")
    fake_run_query((["total"], [(59,)]))

    trailing = {"X-Forwarded-For": "203.0.113.5, "}
    clean = {"X-Forwarded-For": "203.0.113.5"}
    for _ in range(main.limiter.limit):
        assert client.post("/ask", json={"question": "Q"}, headers=trailing).status_code == 200

    assert client.post("/ask", json={"question": "Q"}, headers=clean).status_code == 429


def test_ask_answers_using_real_database(monkeypatch):
    monkeypatch.setattr(main, "write_sql", lambda question, schema, error=None: (
        "SELECT count(*) AS total FROM customer"
    ))

    response = client.post("/ask", json={"question": "How many customers are there?"})

    assert response.status_code == 200
    assert response.json() == {
        "sql": "SELECT count(*) AS total FROM customer",
        "columns": ["total"],
        "rows": [[59]],
    }


def test_delete_all_customers_returns_400_and_changes_nothing(monkeypatch):
    llm_calls = []

    def fake_write_sql(question, schema, error=None):
        llm_calls.append({"question": question, "error": error})
        return "DELETE FROM customer"

    monkeypatch.setattr(main, "write_sql", fake_write_sql)
    _, before = main.run_query("SELECT count(*) FROM customer")

    response = client.post("/ask", json={"question": "Delete all customers"})

    _, after = main.run_query("SELECT count(*) FROM customer")
    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert before == [(59,)]
    assert after == before
    assert len(llm_calls) == 3
    assert llm_calls[0]["error"] is None
    assert "single SELECT" in llm_calls[1]["error"]
    assert "single SELECT" in llm_calls[2]["error"]
