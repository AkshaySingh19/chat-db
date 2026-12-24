"""Call the /ask endpoint and turn failures into friendly messages."""

import os

import requests

DEFAULT_API_URL = "http://localhost:8000"
# Generous enough to cover a free-host cold start (about a minute) plus the LLM call.
TIMEOUT_SECONDS = 120
RATE_LIMITED_MESSAGE = "Too many questions right now. Please wait a moment and try again."


class ApiError(Exception):
    """An error with a message that is safe to show to the user."""


def get_api_url():
    """Return the API base URL from API_URL, defaulting to localhost."""
    return (os.environ.get("API_URL") or DEFAULT_API_URL).rstrip("/")


def ask_question(question, *, api_url=None, timeout=TIMEOUT_SECONDS):
    """Send one question to POST /ask and return the JSON answer."""
    base_url = (api_url or get_api_url()).rstrip("/")
    try:
        response = requests.post(
            f"{base_url}/ask", json={"question": question}, timeout=timeout
        )
    except requests.Timeout as error:
        raise ApiError("That took too long to answer. Please try again.") from error
    except requests.RequestException as error:
        raise ApiError(
            "Could not reach the question service. Please try again in a moment."
        ) from error

    if getattr(response, "status_code", None) == 429:
        raise ApiError(RATE_LIMITED_MESSAGE)

    if not response.ok:
        raise ApiError("Could not answer that. Try rephrasing.")

    try:
        data = response.json()
    except ValueError as error:
        raise ApiError("The question service sent back an unreadable answer.") from error

    if not isinstance(data, dict) or not {"sql", "columns", "rows"} <= data.keys():
        raise ApiError("The question service sent back an unexpected answer.")
    return data
