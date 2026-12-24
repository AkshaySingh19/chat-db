"""AppTest UI tests for ui/streamlit_app.py (API calls are mocked)."""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

import api

APP = str(Path(__file__).resolve().parents[1] / "ui" / "streamlit_app.py")

BAR_ANSWER = {
    "sql": "SELECT country, count(*) AS customers FROM customer GROUP BY country ORDER BY customers DESC LIMIT 3",
    "columns": ["country", "customers"],
    "rows": [["USA", 13], ["Canada", 8], ["Brazil", 5]],
}

LINE_ANSWER = {
    "sql": "SELECT date_trunc('month', invoice_date) AS month, sum(total) AS total FROM invoice GROUP BY month ORDER BY month",
    "columns": ["month", "total"],
    "rows": [["2024-01-01", 110.5], ["2024-02-01", 250.25], ["2024-03-01", 90.0]],
}


def submit(at, question):
    at.text_input(key="question").set_value(question)
    at.button(key="ask").click()
    return at.run()


def test_initial_page_shows_title_question_box_and_ask_button():
    at = AppTest.from_file(APP).run()

    assert not at.exception
    assert at.title[0].value == "Chat with your database"
    assert at.text_input(key="question").label == "Your question"
    assert at.button(key="ask").label == "Ask"
    assert not at.code
    assert not at.dataframe
    assert not at.echarts_chart
    assert not at.error


def test_submitting_a_question_shows_sql_table_and_bar_chart():
    with patch("api.ask_question", return_value=BAR_ANSWER) as ask:
        at = AppTest.from_file(APP).run()
        submit(at, "Which countries have the most customers?")

    assert not at.exception
    ask.assert_called_once_with("Which countries have the most customers?")
    assert at.code[0].value == BAR_ANSWER["sql"]
    table = at.dataframe[0].value
    assert list(table.columns) == ["country", "customers"]
    assert table.values.tolist() == [["USA", 13], ["Canada", 8], ["Brazil", 5]]
    chart = at.echarts_chart[0]
    assert chart.spec["series"][0]["type"] == "bar"
    assert chart.spec["xAxis"] == {"type": "category"}
    assert "alt" not in chart.spec
    assert "customers by country, highest for USA" in chart.alt
    assert not at.error


def test_time_series_answer_shows_a_line_chart():
    with patch("api.ask_question", return_value=LINE_ANSWER):
        at = AppTest.from_file(APP).run()
        submit(at, "Show monthly invoice totals for 2024")

    assert not at.exception
    chart = at.echarts_chart[0]
    assert chart.spec["series"][0]["type"] == "line"
    assert chart.spec["xAxis"] == {"type": "time"}
    assert "total over month" in chart.alt


def test_answer_without_a_chartable_shape_shows_only_sql_and_table():
    answer = {
        "sql": "SELECT customer_id, first_name, last_name FROM customer WHERE customer_id = 1",
        "columns": ["customer_id", "first_name", "last_name"],
        "rows": [[1, "Luís", "Gonçalves"]],
    }
    with patch("api.ask_question", return_value=answer):
        at = AppTest.from_file(APP).run()
        submit(at, "Who is customer 1?")

    assert not at.exception
    assert at.code[0].value == answer["sql"]
    assert len(at.dataframe) == 1
    assert not at.echarts_chart


def test_empty_result_shows_a_friendly_message_and_no_table_or_chart():
    answer = {
        "sql": "SELECT country, count(*) AS customers FROM customer WHERE country = 'Atlantis' GROUP BY country",
        "columns": ["country", "customers"],
        "rows": [],
    }
    with patch("api.ask_question", return_value=answer):
        at = AppTest.from_file(APP).run()
        submit(at, "How many customers are from Atlantis?")

    assert not at.exception
    assert at.code[0].value == answer["sql"]
    assert at.info[0].value == "The query returned no rows."
    assert not at.dataframe
    assert not at.echarts_chart
    assert not at.error


def test_api_error_is_shown_as_a_friendly_message():
    with patch("api.ask_question", side_effect=api.ApiError("Could not answer that. Try rephrasing.")):
        at = AppTest.from_file(APP).run()
        submit(at, "Delete all customers")

    assert not at.exception
    assert at.error[0].value == "Could not answer that. Try rephrasing."
    assert not at.code
    assert not at.dataframe
    assert not at.echarts_chart


def test_blank_question_shows_a_warning_without_calling_the_api():
    with patch("api.ask_question") as ask:
        at = AppTest.from_file(APP).run()
        submit(at, "   ")

    assert not at.exception
    assert at.warning[0].value == "Please type a question first."
    ask.assert_not_called()
    assert not at.code
    assert not at.error


def test_question_is_stripped_before_calling_the_api():
    with patch("api.ask_question", return_value=BAR_ANSWER) as ask:
        at = AppTest.from_file(APP).run()
        submit(at, "  How many customers are there?  ")

    ask.assert_called_once_with("How many customers are there?")


def test_table_alt_text_describes_the_result():
    with patch("api.ask_question", return_value=BAR_ANSWER):
        at = AppTest.from_file(APP).run()
        submit(at, "Which countries have the most customers?")

    assert at.dataframe[0].alt == "Query results: 3 rows with columns country, customers"


def test_duplicate_column_names_render_table_without_crashing():
    answer = {
        "sql": "SELECT g.name, t.name FROM genre g JOIN track t ON t.genre_id = g.genre_id LIMIT 2",
        "columns": ["name", "name"],
        "rows": [["Rock", "For Those About To Rock"], ["Jazz", "Desafinado"]],
    }
    with patch("api.ask_question", return_value=answer):
        at = AppTest.from_file(APP).run()
        submit(at, "Show genre and track names")

    assert not at.exception
    table = at.dataframe[0].value
    assert list(table.columns) == ["name", "name_2"]
    assert table.values.tolist() == [["Rock", "For Those About To Rock"], ["Jazz", "Desafinado"]]
    assert not at.echarts_chart
