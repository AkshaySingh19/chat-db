"""Tests for ui.api: calling the /ask endpoint and friendly error messages."""

import pytest
import requests

import api


class FakeResponse:
    def __init__(self, ok=True, payload=None, json_error=None):
        self.ok = ok
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


def test_ask_question_posts_the_question_with_a_60_second_timeout(monkeypatch):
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
            "timeout": 60,
        }
    ]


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
