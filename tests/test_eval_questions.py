"""Tests for the Phase 5 eval question sets and their reference SQL."""

import json
from collections import Counter
from pathlib import Path

from app.db import run_query
from app.safety import check

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"


def load(filename):
    return json.loads((EVAL_DIR / filename).read_text(encoding="utf-8"))


def test_questions_has_50_questions_with_the_planned_mix():
    questions = load("questions.json")

    assert len(questions) == 50
    assert Counter(q["difficulty"] for q in questions) == {
        "easy": 20,
        "medium": 20,
        "hard": 10,
    }
    assert len({q["id"] for q in questions}) == 50
    assert len({q["question"] for q in questions}) == 50


def test_holdout_has_10_questions_with_the_planned_mix():
    holdout = load("holdout.json")

    assert len(holdout) == 10
    assert Counter(q["difficulty"] for q in holdout) == {
        "easy": 4,
        "medium": 4,
        "hard": 2,
    }
    assert len({q["id"] for q in holdout}) == 10


def test_holdout_questions_are_not_in_the_50_question_set():
    questions = load("questions.json")
    holdout = load("holdout.json")

    assert not {q["question"] for q in questions} & {q["question"] for q in holdout}
    assert not {q["id"] for q in questions} & {q["id"] for q in holdout}


def test_every_question_has_the_required_fields():
    for item in load("questions.json") + load("holdout.json"):
        assert set(item) == {"id", "difficulty", "question", "sql", "ordered"}
        assert isinstance(item["id"], str) and item["id"]
        assert item["difficulty"] in {"easy", "medium", "hard"}
        assert isinstance(item["question"], str) and item["question"].strip()
        assert isinstance(item["sql"], str) and item["sql"].strip()
        assert isinstance(item["ordered"], bool)


def test_every_reference_sql_passes_the_safety_check():
    for item in load("questions.json") + load("holdout.json"):
        check(item["sql"])


def test_every_reference_sql_runs_and_returns_a_usable_result():
    for item in load("questions.json") + load("holdout.json"):
        result = run_query(item["sql"])
        columns, rows = result["columns"], result["rows"]

        assert columns, item["id"]
        assert 0 < len(rows) <= 500, item["id"]
        assert all(len(row) == len(columns) for row in rows), item["id"]
