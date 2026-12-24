"""Call the /ask endpoint and turn failures into friendly messages."""

import requests

API_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 60


class ApiError(Exception):
    """An error with a message that is safe to show to the user."""


def ask_question(question, *, api_url=API_URL, timeout=TIMEOUT_SECONDS):
    """Send one question to POST /ask and return the JSON answer."""
    try:
        response = requests.post(
            f"{api_url}/ask", json={"question": question}, timeout=timeout
        )
    except requests.Timeout as error:
        raise ApiError("That took too long to answer. Please try again.") from error
    except requests.RequestException as error:
        raise ApiError(
            "Could not reach the question service. Please try again in a moment."
        ) from error

    if not response.ok:
        raise ApiError("Could not answer that. Try rephrasing.")

    try:
        data = response.json()
    except ValueError as error:
        raise ApiError("The question service sent back an unreadable answer.") from error

    if not isinstance(data, dict) or not {"sql", "columns", "rows"} <= data.keys():
        raise ApiError("The question service sent back an unexpected answer.")
    return data
