"""User-safe error messages and HTTP mapping for SQL and server failures."""

import logging

import psycopg
from fastapi import HTTPException
from psycopg import errors
from sqlglot.errors import SqlglotError

from app.llm import LLMUnavailable

log = logging.getLogger("app")

# Errors the person can fix by changing the SQL or question.
FIXABLE = (
    ValueError,
    SqlglotError,
    psycopg.ProgrammingError,
    psycopg.DataError,
    psycopg.NotSupportedError,
    errors.ReadOnlySqlTransaction,
    errors.QueryCanceled,
)


def message(e):
    """Turn a fixable query or safety error into a message safe to display."""
    if isinstance(e, errors.QueryCanceled):
        return "The query took too long. Try a smaller one."
    if isinstance(e, psycopg.Error):
        return e.diag.message_primary or "The query could not run."
    if isinstance(e, SqlglotError):
        return "The SQL could not be read. Check the syntax."
    return str(e)


def server_error(e):
    """Log an unexpected failure and return a generic HTTP error."""
    log.exception("request failed")
    if isinstance(e, LLMUnavailable):
        return HTTPException(
            503,
            "The AI service is unavailable. You can still edit and run SQL.",
        )
    if isinstance(e, psycopg.OperationalError):
        return HTTPException(503, "The database is unavailable.")
    return HTTPException(500, "Something went wrong on the server.")
