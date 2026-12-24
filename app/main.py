"""FastAPI app: turn a plain-English question into SQL and return the rows."""

import logging
import os
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, StringConstraints

from app.db import get_schema, run_query
from app.llm import write_sql
from app.rate_limit import SlidingWindowLimiter
from app.safety import check

logger = logging.getLogger(__name__)

app = FastAPI(title="Chat with your Database")

MAX_ATTEMPTS = 3
FAILED_MESSAGE = "Could not answer. Try rephrasing."
RATE_LIMITED_MESSAGE = "Too many questions right now. Please wait a moment and try again."

RATE_LIMIT_REQUESTS = int(os.environ.get("RATE_LIMIT_REQUESTS", "10"))
RATE_LIMIT_WINDOW_SECONDS = float(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60"))

limiter = SlidingWindowLimiter(RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS)


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _client_key(request: Request) -> str:
    """Identify the visitor: the proxy-added (right-most) X-Forwarded-For IP, else the socket."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded.strip():
        # Proxies append the address they saw, so the right-most entry is the
        # visitor. Earlier entries can be supplied by the visitor and must not
        # be trusted (otherwise a spoofed header would bypass the limit).
        return forwarded.split(",")[-1].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@app.get("/health")
def health() -> dict[str, str]:
    """Cheap readiness probe for hosting platforms."""
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Ask, request: Request) -> dict[str, Any]:
    """Answer a question with generated SQL and rows, retrying up to 3 times."""
    if not limiter.allow(_client_key(request)):
        logger.warning("Rate limit hit for %s", _client_key(request))
        raise HTTPException(
            status_code=429,
            detail=RATE_LIMITED_MESSAGE,
            headers={"Retry-After": str(int(RATE_LIMIT_WINDOW_SECONDS))},
        )

    schema, error = get_schema(), None
    for _ in range(MAX_ATTEMPTS):
        try:
            sql = write_sql(body.question, schema, error)
            check(sql)
            columns, rows = run_query(sql)
            # Decimal -> number and date -> ISO string for plain JSON output.
            return jsonable_encoder({"sql": sql, "columns": columns, "rows": rows})
        except Exception as exc:
            error = str(exc)
    logger.warning("Question failed after %d attempts: %s", MAX_ATTEMPTS, error)
    raise HTTPException(status_code=400, detail=FAILED_MESSAGE)
