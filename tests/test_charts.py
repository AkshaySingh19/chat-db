"""Tests for ui.charts: choosing and building bar/line charts from query rows."""

from datetime import date, datetime

import pandas as pd
import pytest

from charts import chart_spec


def test_two_columns_with_numeric_second_make_a_bar_chart():
    df = pd.DataFrame([("USA", 13), ("Canada", 8), ("Brazil", 5)], columns=["country", "customers"])

    chart = chart_spec(df)

    assert chart is not None
    spec = chart["spec"]
    assert spec["xAxis"] == {"type": "category"}
    assert spec["yAxis"] == {}
    assert spec["series"] == [{"type": "bar", "encode": {"x": "country", "y": "customers"}}]
    source = spec["dataset"]["source"]
    assert source["country"].tolist() == ["USA", "Canada", "Brazil"]
    assert source["customers"].tolist() == [13, 8, 5]
    assert chart["alt"] == "customers by country, highest for USA"


def test_bar_chart_turns_numeric_labels_into_strings():
    df = pd.DataFrame([(1, 10), (2, 20)], columns=["customer_id", "orders"])

    chart = chart_spec(df)

    source = chart["spec"]["dataset"]["source"]
    assert source["customer_id"].tolist() == ["1", "2"]
    assert chart["spec"]["series"][0]["type"] == "bar"


def test_bar_chart_works_with_numeric_strings_from_json():
    df = pd.DataFrame([("Rock", "1297"), ("Jazz", "300")], columns=["genre", "tracks"])

    chart = chart_spec(df)

    assert chart["spec"]["series"][0]["type"] == "bar"
    assert chart["spec"]["dataset"]["source"]["tracks"].tolist() == [1297, 300]


def test_dates_in_the_first_column_make_a_time_line_chart():
    df = pd.DataFrame(
        [(date(2024, 1, 1), 110.5), (date(2024, 2, 1), 250.25), (date(2024, 3, 1), 90.0)],
        columns=["month", "total"],
    )

    chart = chart_spec(df)

    assert chart is not None
    spec = chart["spec"]
    assert spec["xAxis"] == {"type": "time"}
    assert spec["series"] == [{"type": "line", "encode": {"x": "month", "y": "total"}}]
    assert str(spec["dataset"]["source"]["month"].dtype).startswith("datetime64")
    assert chart["alt"] == "total over month, from 2024-01-01 to 2024-03-01"


def test_iso_date_strings_are_parsed_as_dates():
    df = pd.DataFrame([("2024-01-01", 5), ("2024-02-01", 7)], columns=["month", "total"])

    chart = chart_spec(df)

    assert chart["spec"]["xAxis"] == {"type": "time"}
    assert chart["spec"]["series"][0]["type"] == "line"


def test_year_month_strings_are_parsed_as_dates():
    df = pd.DataFrame([("2024-01", 5), ("2024-02", 7)], columns=["month", "total"])

    chart = chart_spec(df)

    assert chart["spec"]["xAxis"] == {"type": "time"}


def test_dates_in_the_second_column_swap_axes_for_the_line_chart():
    df = pd.DataFrame(
        [(1, datetime(2024, 1, 1)), (2, datetime(2024, 1, 2))],
        columns=["invoice_id", "invoice_date"],
    )

    chart = chart_spec(df)

    assert chart is not None
    spec = chart["spec"]
    assert spec["xAxis"] == {"type": "time"}
    assert spec["series"] == [
        {"type": "line", "encode": {"x": "invoice_date", "y": "invoice_id"}}
    ]
    assert chart["alt"] == "invoice_id over invoice_date, from 2024-01-01 to 2024-01-02"


def test_dates_in_the_second_column_with_text_first_make_a_category_line_chart():
    df = pd.DataFrame(
        [("Alice", date(2020, 1, 1)), ("Bob", date(2021, 6, 1))],
        columns=["employee", "hired_on"],
    )

    chart = chart_spec(df)

    assert chart is not None
    spec = chart["spec"]
    assert spec["xAxis"] == {"type": "category"}
    assert spec["yAxis"] == {"type": "time"}
    assert spec["series"] == [{"type": "line", "encode": {"x": "employee", "y": "hired_on"}}]
    assert chart["alt"] == "hired_on by employee, from 2020-01-01 to 2021-06-01"


@pytest.mark.parametrize(
    "df",
    [
        pd.DataFrame({"only": [1, 2]}),
        pd.DataFrame([("a", 1, 2), ("b", 3, 4)], columns=["x", "y", "z"]),
        pd.DataFrame([("USA", 13)], columns=["country", "customers"]),
        pd.DataFrame(columns=["country", "customers"]),
        pd.DataFrame([("USA", "North America"), ("Canada", "North America")], columns=["country", "region"]),
        pd.DataFrame([("USA", True), ("Canada", False)], columns=["country", "active"]),
        pd.DataFrame([(date(2024, 1, 1), date(2024, 1, 2)), (date(2024, 2, 1), date(2024, 2, 2))], columns=["a", "b"]),
        pd.DataFrame([(1, 10), (2, 20)], columns=["same", "same"]),
    ],
)
def test_results_without_a_clear_chart_return_none(df):
    assert chart_spec(df) is None


def test_single_row_bar_data_has_no_chart():
    df = pd.DataFrame([("USA", 13)], columns=["country", "customers"])

    assert chart_spec(df) is None
