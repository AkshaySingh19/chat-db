"""Tests for app.llm: prompt building, response text extraction and fence stripping."""

from types import SimpleNamespace

import pytest

from app import llm


class FakeModel:
    """Stand-in for the chat model: records prompts and returns a canned response."""

    def __init__(self, response):
        self.response = response
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return self.response


@pytest.fixture
def fake_model(monkeypatch):
    def install(response):
        model = FakeModel(response)
        monkeypatch.setattr(llm, "model", model)
        return model

    return install


def test_write_sql_returns_plain_sql(fake_model):
    fake_model(SimpleNamespace(text="SELECT count(*) FROM customer"))

    sql = llm.write_sql("How many customers are there?", "customer(customer_id integer)")

    assert sql == "SELECT count(*) FROM customer"


def test_write_sql_sends_schema_and_question_to_model(fake_model):
    model = fake_model(SimpleNamespace(text="SELECT 1"))
    schema = "customer(customer_id integer, country character varying)"

    llm.write_sql("How many customers are from Brazil?", schema)

    prompt = model.prompts[0]
    assert schema in prompt
    assert "How many customers are from Brazil?" in prompt
    assert "only" in prompt.lower()
    assert "SELECT" in prompt


def test_write_sql_appends_previous_error_on_retry(fake_model):
    model = fake_model(SimpleNamespace(text="SELECT 1"))

    llm.write_sql(
        "How many customers?",
        "customer(customer_id integer)",
        error='column "foo" does not exist',
    )

    prompt = model.prompts[0]
    assert 'column "foo" does not exist' in prompt
    assert "Fix" in prompt


def test_write_sql_strips_sql_code_fence(fake_model):
    fake_model(SimpleNamespace(text="```sql\nSELECT count(*) FROM customer;\n```"))

    sql = llm.write_sql("How many customers?", "customer(customer_id integer)")

    assert sql == "SELECT count(*) FROM customer;"


def test_write_sql_strips_plain_code_fence(fake_model):
    fake_model(SimpleNamespace(text="```\nSELECT 1\n```"))

    sql = llm.write_sql("question", "schema")

    assert sql == "SELECT 1"


def test_write_sql_falls_back_to_content_when_text_is_missing(fake_model):
    fake_model(SimpleNamespace(content="SELECT 2"))

    sql = llm.write_sql("question", "schema")

    assert sql == "SELECT 2"


def test_write_sql_reads_text_blocks_from_list_content(fake_model):
    fake_model(SimpleNamespace(content=[{"type": "text", "text": "SELECT 3"}]))

    sql = llm.write_sql("question", "schema")

    assert sql == "SELECT 3"
