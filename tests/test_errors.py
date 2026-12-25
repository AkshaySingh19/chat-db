"""Tests for app.errors: user-safe messages and server error status codes."""

import psycopg
from psycopg import errors
from sqlglot.errors import ParseError

from app.errors import FIXABLE, message, server_error
from app.llm import LLMUnavailable


def test_query_canceled_returns_friendly_timeout_message():
    err = errors.QueryCanceled("canceling statement due to statement timeout")
    assert isinstance(err, FIXABLE)
    assert message(err) == "The query took too long. Try a smaller one."


def test_sqlglot_error_returns_syntax_message():
    err = ParseError("bad sql")
    assert isinstance(err, FIXABLE)
    assert message(err) == "The SQL could not be read. Check the syntax."


def test_value_error_returns_its_text():
    err = ValueError("Table not allowed: pg_roles")
    assert isinstance(err, FIXABLE)
    assert message(err) == "Table not allowed: pg_roles"


def test_operational_error_maps_to_503():
    http = server_error(psycopg.OperationalError("connection refused"))
    assert http.status_code == 503
    assert http.detail == "The database is unavailable."


def test_llm_unavailable_maps_to_503():
    http = server_error(LLMUnavailable("both failed"))
    assert http.status_code == 503
    assert http.detail == "The AI service is unavailable. You can still edit and run SQL."


def test_unexpected_error_maps_to_500():
    http = server_error(RuntimeError("boom"))
    assert http.status_code == 500
    assert http.detail == "Something went wrong on the server."
