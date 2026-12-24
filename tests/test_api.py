"""Tests for ui.api: calling the /ask endpoint and friendly error messages."""

import pytest
import requests

import api


class FakeResponse:
    def __init__(self, ok=True, payload=None, json_error=None, status_code=200):
        self.ok = ok
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


def test_ask_question_posts_the_question_with_a_120_second_timeout(monkeypatch):
    calls = []
    payload = {"sql": "SELECT 1", "columns": ["x"], "rows": [[1]]}

    def fake_post(url, json, timeout):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(ok=True, payload=payload)

    monkeypatch.setattr(api.requests, "post", fake_post)

    data = api.ask_question("How many customers are there?")

    assert data == payload
    assert calls == [
        {
            "url": "http://localhost:8000/ask",
            "json": {"question": "How many customers are there?"},
            "timeout": 120,
        }
    ]


def test_ask_question_reads_the_api_url_from_the_environment(monkeypatch):
    calls = []

    def fake_post(url, json, timeout):
        calls.append(url)
        return FakeResponse(ok=True, payload={"sql": "SELECT 1", "columns": ["x"], "rows": [[1]]})

    monkeypatch.setenv("API_URL", "https://chat-db-api.onrender.com/")
    monkeypatch.setattr(api.requests, "post", fake_post)

    api.ask_question("How many customers are there?")

    assert calls == ["https://chat-db-api.onrender.com/ask"]


def test_ask_question_falls_back_to_localhost_without_api_url(monkeypatch):
    calls = []

    def fake_post(url, json, timeout):
        calls.append(url)
        return FakeResponse(ok=True, payload={"sql": "SELECT 1", "columns": ["x"], "rows": [[1]]})

    monkeypatch.delenv("API_URL", raising=False)
    monkeypatch.setattr(api.requests, "post", fake_post)

    api.ask_question("How many customers are there?")

    assert calls == ["http://localhost:8000/ask"]


def test_ask_question_turns_rate_limit_into_friendly_message(monkeypatch):
    monkeypatch.setattr(
        api.requests, "post", lambda *a, **k: FakeResponse(ok=False, status_code=429)
    )

    with pytest.raises(api.ApiError, match="Too many questions right now"):
        api.ask_question("How many customers are there?")


def test_ask_question_accepts_a_custom_api_url_and_timeout(monkeypatch):
    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, timeout))
        return FakeResponse(ok=True, payload={"sql": "SELECT 1", "columns": ["x"], "rows": [[1]]})

    monkeypatch.setattr(api.requests, "post", fake_post)

    api.ask_question("question", api_url="http://api.example:9000", timeout=5)

    assert calls == [("http://api.example:9000/ask", 5)]


def test_ask_question_turns_http_error_into_friendly_message(monkeypatch):
    monkeypatch.setattr(api.requests, "post", lambda *a, **k: FakeResponse(ok=False, payload={"detail": "Could not answer."}))

    with pytest.raises(api.ApiError, match="Could not answer that. Try rephrasing."):
        api.ask_question("Delete all customers")


def test_ask_question_turns_timeout_into_friendly_message(monkeypatch):
    def fake_post(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(api.requests, "post", fake_post)

    with pytest.raises(api.ApiError, match="took too long"):
        api.ask_question("question")


def test_ask_question_turns_connection_error_into_friendly_message(monkeypatch):
    def fake_post(*args, **kwargs):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(api.requests, "post", fake_post)

    with pytest.raises(api.ApiError, match="Could not reach the question service"):
        api.ask_question("question")


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(ok=True, json_error=ValueError("bad json")),
        FakeResponse(ok=True, payload=["not", "a", "dict"]),
        FakeResponse(ok=True, payload={"sql": "SELECT 1", "columns": ["x"]}),
    ],
)
def test_ask_question_rejects_unreadable_or_incomplete_responses(monkeypatch, response):
    monkeypatch.setattr(api.requests, "post", lambda *a, **k: response)

    with pytest.raises(api.ApiError):
        api.ask_question("question")
