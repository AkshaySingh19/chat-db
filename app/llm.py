"""LLM helper: turn a plain-English question into one PostgreSQL SELECT query."""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

model = init_chat_model(os.environ["MODEL"])


def _response_text(response):
    """Get plain text from a LangChain response (.text, or fall back to .content)."""
    text = getattr(response, "text", None)
    if isinstance(text, str):
        return text

    content = getattr(response, "content", None)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


def write_sql(question, schema, error=None):
    """Ask the model for one SELECT query and return just the SQL text."""
    prompt = f"""Write one PostgreSQL SELECT query. Return only SQL.
Schema:
{schema}
Question: {question}"""
    if error:
        prompt += f"\nYour last query failed: {error}\nFix it."
    text = _response_text(model.invoke(prompt))
    return text.replace("```sql", "").replace("```SQL", "").replace("```", "").strip()
