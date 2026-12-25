"""Tests for the FastAPI app: /health, /schema, /run, /ask, CORS, and slowapi limits."""

from datetime import date
from decimal import Decimal

import importlib.util

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main
from app.llm import CannotAnswer, LLMUnavailable

client = TestClient(main.app)


def _result(columns, rows, types=None, truncated=False):
    return {
        "columns": columns,
        "types": types or ["text"] * len(columns),
        "rows": rows,
        "truncated": truncated,
    }


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Give every test a fresh slowapi storage window."""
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
            return result

        monkeypatch.setattr(main, "run_query", run_query)
        return queries

    return install


def test_health_returns_ok(fake_run_query):
    queries = fake_run_query(_result(["?column?"], [[1]], types=["number"]))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert queries == ["SELECT 1"]


def test_health_returns_503_when_db_down(fake_run_query):
    fake_run_query(psycopg.OperationalError("connection refused"))
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is unavailable."}


@pytest.mark.parametrize("env_value", ["production", "Production", " PRODUCTION "])
def test_docs_hidden_in_production(monkeypatch, env_value):
    monkeypatch.setenv("ENV", env_value)
    spec = importlib.util.spec_from_file_location("app_main_prod_check", main.__file__)
    prod_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prod_mod)
    prod_client = TestClient(prod_mod.app)
    assert prod_client.get("/docs").status_code == 404
    assert prod_client.get("/openapi.json").status_code == 404
    assert prod_client.get("/redoc").status_code == 404


def test_schema_returns_tables(monkeypatch):
    tables = [{"name": "customer", "columns": [{"name": "customer_id", "type": "integer"}]}]
    monkeypatch.setattr(main, "get_tables", lambda: tables)

    response = client.get("/schema")

    assert response.status_code == 200
    assert response.json() == {"tables": tables}


def test_schema_maps_db_outage_to_503(monkeypatch):
    def boom():
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(main, "get_tables", boom)

    response = client.get("/schema")

    assert response.status_code == 503
    assert response.json() == {"detail": "The database is unavailable."}


def test_run_returns_sql_columns_types_rows_and_truncated(fake_run_query):
    queries = fake_run_query(_result(["count"], [[59]], types=["number"], truncated=False))

    response = client.post("/run", json={"sql": "SELECT count(*) FROM customer"})

    assert response.status_code == 200
    assert response.json() == {
        "sql": "SELECT count(*) FROM customer",
        "columns": ["count"],
        "types": ["number"],
        "rows": [[59]],
        "truncated": False,
    }
    assert queries == ["SELECT count(*) FROM customer"]


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM genre",
        "SELECT 1; SELECT 2",
        "SELECT pg_sleep(600)",
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT set_config('statement_timeout','0',false)",
    ],
)
def test_run_rejects_unsafe_sql_with_400(fake_run_query, sql):
    queries = fake_run_query(_result(["x"], [[1]]))

    response = client.post("/run", json={"sql": sql})

    assert response.status_code == 400
    assert queries == []


def test_run_maps_query_timeout_to_400_message(fake_run_query):
    fake_run_query(psycopg.errors.QueryCanceled("canceling statement due to statement timeout"))

    response = client.post(
        "/run",
        json={"sql": "SELECT count(*) FROM generate_series(1,100000) a, generate_series(1,100000) b"},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "The query took too long. Try a smaller one."}


def test_run_rate_limit_blocks_after_20_requests_per_minute(fake_run_query):
    fake_run_query(_result(["n"], [[1]], types=["number"]))

    for _ in range(20):
        assert client.post("/run", json={"sql": "SELECT 1"}).status_code == 200

    assert client.post("/run", json={"sql": "SELECT 1"}).status_code == 429


def test_ask_returns_sql_columns_types_rows_and_truncated(fake_write_sql, fake_run_query, schema):
    llm_calls = fake_write_sql("SELECT count(*) AS total FROM customer")
    queries = fake_run_query(_result(["total"], [[59]], types=["number"]))

    response = client.post("/ask", json={"question": "How many customers are there?"})

    assert response.status_code == 200
    assert response.json() == {
        "sql": "SELECT count(*) AS total FROM customer",
        "columns": ["total"],
        "types": ["number"],
        "rows": [[59]],
        "truncated": False,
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
    queries = fake_run_query(_result(["count"], [[59]], types=["number"]))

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
    fake_run_query(
        ValueError('column "bad_column" does not exist'),
        _result(["count"], [[59]], types=["number"]),
    )

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert len(llm_calls) == 2
    assert llm_calls[1]["error"] == 'column "bad_column" does not exist'


def test_ask_gives_up_after_three_attempts(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("DELETE FROM customer")
    queries = fake_run_query(_result(["count"], [[59]], types=["number"]))

    response = client.post("/ask", json={"question": "Delete all customers"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert len(llm_calls) == 3
    assert queries == []


def test_ask_returns_500_when_model_fails(fake_write_sql, fake_run_query):
    fake_write_sql(RuntimeError("model is unavailable"))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong on the server."}


def test_ask_returns_503_when_llm_unavailable(fake_write_sql, fake_run_query):
    fake_write_sql(LLMUnavailable("both models failed"))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 503
    assert response.json() == {
        "detail": "The AI service is unavailable. You can still edit and run SQL."
    }


@pytest.mark.parametrize("flag", ["false", "False", "FALSE", "0", " off "])
def test_ask_paused_when_ask_enabled_false(monkeypatch, fake_write_sql, fake_run_query, flag):
    monkeypatch.setenv("ASK_ENABLED", flag)
    llm_calls = fake_write_sql("SELECT count(*) FROM customer")

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Questions are paused. You can still run SQL."
    }
    assert llm_calls == []


@pytest.mark.parametrize("question", ["12345 !!", "!!! ???", "42 + 42"])
def test_ask_refuses_questions_with_no_letters(fake_write_sql, fake_run_query, question):
    llm_calls = fake_write_sql("SELECT 1")

    response = client.post("/ask", json={"question": question})

    assert response.status_code == 400
    assert response.json() == {
        "detail": "I can only answer questions about the music store data, "
        "such as sales, customers, tracks or artists."
    }
    assert llm_calls == []


def test_ask_retries_when_sql_does_not_read_real_table(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql(
        "SELECT 'aldnjsahdaj', 0 WHERE false",
        "SELECT count(*) FROM customer",
    )
    queries = fake_run_query(_result(["count"], [[59]], types=["number"]))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert len(llm_calls) == 2
    assert llm_calls[1]["error"] == "The query must read from the schema tables."
    assert queries == ["SELECT count(*) FROM customer"]


def test_ask_gives_up_when_sql_never_reads_real_table(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("SELECT 1")
    queries = fake_run_query(_result(["x"], [[1]]))

    response = client.post("/ask", json={"question": "what is 1+1"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert len(llm_calls) == 3
    assert queries == []


def test_ask_rejects_unanswerable_question_without_retrying(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql(CannotAnswer())
    queries = fake_run_query(_result(["x"], [[1]]))

    response = client.post("/ask", json={"question": "aldnjsahdaj"})

    assert response.status_code == 400
    assert response.json() == {
        "detail": "I can only answer questions about the music store data, "
        "such as sales, customers, tracks or artists."
    }
    assert len(llm_calls) == 1
    assert queries == []


def test_ask_fetches_schema_once_per_request(monkeypatch, fake_write_sql, fake_run_query):
    schema_calls = []
    monkeypatch.setattr(
        main,
        "get_schema",
        lambda: schema_calls.append(1) or "customer(customer_id integer)",
    )
    fake_write_sql("DELETE FROM customer", "SELECT count(*) FROM customer")
    fake_run_query(_result(["count"], [[59]], types=["number"]))

    response = client.post("/ask", json={"question": "How many customers?"})

    assert response.status_code == 200
    assert len(schema_calls) == 1


def test_ask_serializes_decimal_and_date_rows(fake_write_sql, fake_run_query):
    fake_write_sql("SELECT sum(total) AS total, min(invoice_date) AS day FROM invoice")
    fake_run_query(
        _result(["total", "day"], [[float(Decimal("523.06")), date(2020, 1, 1)]], types=["number", "date"])
    )

    response = client.post("/ask", json={"question": "Total and first invoice date?"})

    assert response.status_code == 200
    assert response.json()["rows"] == [[523.06, "2020-01-01"]]


@pytest.mark.parametrize("question", ["", "   ", "hi", "a"])
def test_ask_rejects_blank_or_too_short_question(question):
    assert client.post("/ask", json={"question": question}).status_code == 422


def test_ask_requires_question_field():
    assert client.post("/ask", json={}).status_code == 422


def test_ask_rejects_oversized_question():
    assert client.post("/ask", json={"question": "x" * 501}).status_code == 422


@pytest.mark.parametrize("sql", ["", "   "])
def test_run_rejects_blank_sql(sql):
    assert client.post("/run", json={"sql": sql}).status_code == 422


def test_run_rejects_oversized_sql():
    assert client.post("/run", json={"sql": "SELECT 1 " + ("x" * 5000)}).status_code == 422


def test_ask_returns_429_after_5_requests_per_minute(fake_write_sql, fake_run_query):
    llm_calls = fake_write_sql("SELECT count(*) AS total FROM customer")
    fake_run_query(_result(["total"], [[59]], types=["number"]))

    for _ in range(5):
        assert client.post("/ask", json={"question": "How many customers?"}).status_code == 200

    assert client.post("/ask", json={"question": "How many customers?"}).status_code == 429
    assert len(llm_calls) == 5


def test_rate_limit_is_counted_per_visitor_using_rightmost_xff(fake_write_sql, fake_run_query):
    fake_write_sql("SELECT count(*) AS total FROM customer")
    fake_run_query(_result(["total"], [[59]], types=["number"]))

    first = {"X-Forwarded-For": "198.51.100.7, 203.0.113.1"}
    trailing = {"X-Forwarded-For": "203.0.113.1, "}
    spoofed = {"X-Forwarded-For": "198.51.100.99, 203.0.113.1"}
    second = {"X-Forwarded-For": "203.0.113.2"}
    for _ in range(5):
        assert client.post("/ask", json={"question": "How many?"}, headers=first).status_code == 200

    assert client.post("/ask", json={"question": "How many?"}, headers=trailing).status_code == 429
    assert client.post("/ask", json={"question": "How many?"}, headers=spoofed).status_code == 429
    assert client.post("/ask", json={"question": "How many?"}, headers=second).status_code == 200


def test_ask_answers_using_real_database(monkeypatch):
    monkeypatch.setattr(
        main,
        "write_sql",
        lambda question, schema, error=None: "SELECT count(*) AS total FROM customer",
    )

    response = client.post("/ask", json={"question": "How many customers are there?"})

    assert response.status_code == 200
    assert response.json() == {
        "sql": "SELECT count(*) AS total FROM customer",
        "columns": ["total"],
        "types": ["number"],
        "rows": [[59]],
        "truncated": False,
    }


def test_delete_all_customers_returns_400_and_changes_nothing(monkeypatch):
    llm_calls = []

    def fake_write_sql(question, schema, error=None):
        llm_calls.append({"question": question, "error": error})
        return "DELETE FROM customer"

    monkeypatch.setattr(main, "write_sql", fake_write_sql)
    before = main.run_query("SELECT count(*) FROM customer")["rows"]

    response = client.post("/ask", json={"question": "Delete all customers"})

    after = main.run_query("SELECT count(*) FROM customer")["rows"]
    assert response.status_code == 400
    assert response.json() == {"detail": "Could not answer. Try rephrasing."}
    assert before == [[59]]
    assert after == before
    assert len(llm_calls) == 3
    assert llm_calls[0]["error"] is None
    assert "single SELECT" in llm_calls[1]["error"]
    assert "single SELECT" in llm_calls[2]["error"]
