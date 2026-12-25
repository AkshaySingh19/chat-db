"""FastAPI app: schema browser, safe SQL runner, and natural-language /ask endpoint."""

import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, StringConstraints
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.db import get_schema, get_tables, run_query
from app.errors import FIXABLE, message, server_error
from app.llm import write_sql
from app.safety import check


def _client_key(request: Request) -> str:
    """Use the proxy-added (right-most) X-Forwarded-For IP, else the socket address."""
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [part.strip() for part in forwarded.split(",") if part.strip()]
    if parts:
        return parts[-1]
    return get_remote_address(request)


def everyone() -> str:
    return "everyone"


limiter = Limiter(key_func=_client_key)

app = FastAPI(title="Chat with your Database")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("SITE_URL", "http://localhost:5173").rstrip("/")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class Ask(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]


class Run(BaseModel):
    sql: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
    ]


def execute(sql: str) -> dict:
    check(sql)
    return {"sql": sql, **run_query(sql)}


@app.get("/health")
def health() -> dict[str, str]:
    """Cheap readiness probe for hosting platforms."""
    return {"status": "ok"}


@app.get("/schema")
@limiter.limit("30/minute")
def schema(request: Request) -> dict:
    try:
        return {"tables": get_tables()}
    except Exception as e:
        raise server_error(e)


@app.post("/run")
@limiter.limit("20/minute")
@limiter.shared_limit("100/minute", scope="run-all", key_func=everyone)
def run(request: Request, body: Run) -> dict:
    try:
        return execute(body.sql)
    except FIXABLE as e:
        raise HTTPException(400, message(e))
    except Exception as e:
        raise server_error(e)


UNANSWERABLE_MESSAGE = (
    "Ask a question about the Chinook music store "
    "(for example, customers, artists, albums, tracks, genres, or sales)."
)


@app.post("/ask")
@limiter.limit("5/minute")
@limiter.shared_limit("200/day", scope="ask-all", key_func=everyone)
def ask(request: Request, body: Ask) -> dict:
    try:
        context, error = get_schema(), None
        for _ in range(3):
            sql = write_sql(body.question, context, error)
            if sql.strip().upper().startswith("CANNOT_ANSWER"):
                raise HTTPException(400, UNANSWERABLE_MESSAGE)
            try:
                return execute(sql)
            except FIXABLE as e:
                error = message(e)
    except HTTPException:
        raise
    except Exception as e:
        raise server_error(e)
    raise HTTPException(400, "Could not answer. Try rephrasing.")
