"""FastAPI app: turn a plain-English question into SQL and return the rows."""

import logging
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, StringConstraints

from app.db import get_schema, run_query
from app.llm import write_sql
from app.safety import check

logger = logging.getLogger(__name__)

app = FastAPI(title="Chat with Your Database")

MAX_ATTEMPTS = 3
FAILED_MESSAGE = "Could not answer. Try rephrasing."


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


@app.post("/ask")
def ask(body: Ask) -> dict[str, Any]:
    """Answer a question with generated SQL and rows, retrying up to 3 times."""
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
