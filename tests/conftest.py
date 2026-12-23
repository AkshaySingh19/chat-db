"""Shared pytest fixtures for the chat-db tests."""

import os
from pathlib import Path

import psycopg
import pytest
from dotenv import load_dotenv

# Load .env from the project root before any test reads DATABASE_URL.
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


@pytest.fixture
def database_url() -> str:
    """The read-only reader connection string from .env."""
    return os.environ["DATABASE_URL"]


@pytest.fixture
def reader_connection(database_url):
    """Open a connection as the reader user and always close it afterwards."""
    with psycopg.connect(database_url) as conn:
        yield conn
