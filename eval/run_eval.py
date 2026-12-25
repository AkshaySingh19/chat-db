r"""Phase 5 eval harness: compare generated SQL results with reference SQL.

Run from anywhere with the project's virtual environment:
    .venv\Scripts\python.exe eval\run_eval.py --label baseline
    .venv\Scripts\python.exe eval\run_eval.py --set holdout --label holdout_final
"""

import argparse
import json
import os
import sys
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import get_schema, run_query  # noqa: E402
from app.llm import write_sql  # noqa: E402
from app.safety import check  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
TRAIN_FILE = EVAL_DIR / "questions.json"
HOLDOUT_FILE = EVAL_DIR / "holdout.json"
RESULTS_DIR = EVAL_DIR / "results"

MAX_ATTEMPTS = 3
RATE_LIMIT_RETRIES = 4
RATE_LIMIT_WAIT = 30


def _normalize_cell(value):
    """Make values comparable across types: numbers to 2 decimals, dates to ISO."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return round(float(value), 2)
    if isinstance(value, datetime):
        if value.time() == datetime.min.time():
            return value.date().isoformat()
        return value.isoformat(sep="T")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip()
    return value


def _normalize_row(row):
    return tuple(_normalize_cell(value) for value in row)


def _row_sort_key(row):
    """Sort rows that may mix numbers, strings and None in any column."""
    key = []
    for value in row:
        if value is None:
            key.append((0, 0.0, ""))
        elif isinstance(value, (int, float)):
            key.append((1, float(value), ""))
        elif isinstance(value, str):
            key.append((2, 0.0, value))
        else:
            key.append((3, 0.0, str(value)))
    return tuple(key)


def rows_match(expected_rows, actual_rows, ordered=False):
    """True when both results hold the same rows (in order only if ordered)."""
    expected = [_normalize_row(row) for row in expected_rows]
    actual = [_normalize_row(row) for row in actual_rows]
    if ordered:
        return expected == actual
    return sorted(expected, key=_row_sort_key) == sorted(actual, key=_row_sort_key)


def is_rate_limit(error):
    """True when an LLM error (or its chained cause) looks like a rate limit or quota error."""
    parts = []
    current = error
    while current is not None and len(parts) < 5:
        parts.append(str(current))
        current = current.__cause__
    text = " ".join(parts).lower()
    return any(
        marker in text
        for marker in ("429", "resource_exhausted", "rate limit", "quot", "too many requests")
    )


def write_sql_with_backoff(
    question,
    schema,
    error=None,
    *,
    retries=RATE_LIMIT_RETRIES,
    wait=RATE_LIMIT_WAIT,
    sleep=time.sleep,
):
    """Call write_sql, waiting and retrying when the LLM provider rate-limits us."""
    for attempt in range(retries):
        try:
            return write_sql(question, schema, error)
        except Exception as exc:
            if attempt == retries - 1 or not is_rate_limit(exc):
                raise
            print(
                f"    rate limited; waiting {wait}s before retrying...",
                flush=True,
            )
            sleep(wait)


def generate(question, schema):
    """Generate and run SQL with up to 3 attempts, like POST /ask."""
    sql = None
    error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            sql = write_sql_with_backoff(question, schema, error)
            check(sql)
            rows = run_query(sql)["rows"]
            return {
                "sql": sql,
                "rows": rows,
                "attempts": attempt,
                "error": None,
            }
        except Exception as exc:
            error = str(exc)
    return {
        "sql": sql,
        "rows": None,
        "attempts": MAX_ATTEMPTS,
        "error": error,
    }


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value


def evaluate(questions, schema, delay=0.0):
    """Run every question, compare with its reference SQL, and return results."""
    results = []
    total = len(questions)
    for index, item in enumerate(questions, 1):
        if index > 1 and delay:
            time.sleep(delay)
        try:
            expected_rows = run_query(item["sql"])["rows"]
        except Exception as exc:
            raise RuntimeError(f"Reference SQL failed for {item['id']}: {exc}") from exc

        answer = generate(item["question"], schema)
        if answer["rows"] is None:
            passed, reason = False, "error"
        else:
            passed = rows_match(expected_rows, answer["rows"], item["ordered"])
            reason = "pass" if passed else "wrong_result"

        result = {
            "id": item["id"],
            "difficulty": item["difficulty"],
            "question": item["question"],
            "ordered": item["ordered"],
            "reference_sql": item["sql"],
            "generated_sql": answer["sql"],
            "attempts": answer["attempts"],
            "passed": passed,
            "reason": reason,
            "error": answer["error"],
            "expected_rows": _jsonable(expected_rows),
            "actual_rows": _jsonable(answer["rows"]) if answer["rows"] is not None else None,
        }
        results.append(result)

        status = "PASS" if passed else "FAIL"
        print(
            f"[{index:2d}/{total}] {item['id']} {status} "
            f"({item['difficulty']}, attempts={answer['attempts']})",
            flush=True,
        )
        if not passed:
            print(f"    Q:   {item['question']}", flush=True)
            print(f"    SQL: {answer['sql']}", flush=True)
            if answer["error"]:
                print(f"    ERR: {answer['error']}", flush=True)
            else:
                expected_preview = json.dumps(result["expected_rows"][:4], ensure_ascii=False)
                actual_preview = json.dumps(result["actual_rows"][:4], ensure_ascii=False)
                print(f"    expected: {expected_preview}", flush=True)
                print(f"    got:      {actual_preview}", flush=True)
    return results


def summarize(results):
    """Return total score and per-difficulty pass counts."""
    by_difficulty = {}
    for result in results:
        counts = by_difficulty.setdefault(result["difficulty"], {"passed": 0, "total": 0})
        counts["total"] += 1
        counts["passed"] += int(bool(result["passed"]))
    total = len(results)
    passed = sum(int(bool(result["passed"])) for result in results)
    return {
        "total": total,
        "passed": passed,
        "score": round(passed / total, 4) if total else 0.0,
        "by_difficulty": by_difficulty,
    }


def print_summary(summary, results, label=None):
    prefix = f"{label}: " if label else ""
    print(f"\n{prefix}{summary['passed']}/{summary['total']} ({summary['score'] * 100:.1f}%)")
    parts = [
        f"{name} {counts['passed']}/{counts['total']}"
        for name, counts in summary["by_difficulty"].items()
    ]
    if parts:
        print("  " + ", ".join(parts))
    failed = [result["id"] for result in results if not result["passed"]]
    if failed:
        print("  failed: " + ", ".join(failed))


def save_results(label, results, summary, question_set):
    """Write the full run to eval/results/<label>.json and return its path."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{label}.json"
    payload = {
        "label": label,
        "date": datetime.now().isoformat(timespec="seconds"),
        "model": os.environ.get("MODEL"),
        "question_set": question_set,
        "summary": summary,
        "results": _jsonable(results),
    }
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


def load_questions(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run the text-to-SQL accuracy eval.")
    parser.add_argument(
        "--set",
        choices=["train", "holdout"],
        default="train",
        help="questions.json (50 questions) or holdout.json (10 unseen questions)",
    )
    parser.add_argument("--ids", help="Comma-separated question ids, e.g. E01,M01")
    parser.add_argument("--label", help="Save results to eval/results/<label>.json")
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Seconds to wait between questions (useful for free-tier rate limits)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    path = TRAIN_FILE if args.set == "train" else HOLDOUT_FILE
    questions = load_questions(path)
    if args.ids:
        wanted = {part.strip() for part in args.ids.split(",") if part.strip()}
        known = {item["id"] for item in questions}
        unknown = sorted(wanted - known)
        if unknown:
            raise SystemExit(f"Unknown question ids: {', '.join(unknown)}")
        questions = [item for item in questions if item["id"] in wanted]

    schema = get_schema()
    results = evaluate(questions, schema, delay=args.delay)
    summary = summarize(results)
    print_summary(summary, results, label=args.label or args.set)
    if args.label:
        saved_path = save_results(args.label, results, summary, question_set=args.set)
        print(f"Saved results to {saved_path}")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
