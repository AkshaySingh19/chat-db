"""Build an ECharts bar or line chart from a two-column query result."""

import pandas as pd


def _numbers(series):
    """Return the column as numbers, or None if it is not fully numeric."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    try:
        converted = pd.to_numeric(series, errors="coerce")
    except (TypeError, ValueError):
        return None
    if converted.isna().any():
        return None
    return converted


def _dates(series):
    """Return the column as dates, or None if it is numeric or not fully dates."""
    if _numbers(series) is not None:
        return None
    try:
        converted = pd.to_datetime(series, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        return None
    if converted.isna().any():
        return None
    return converted


def _day(value):
    """Format one date value for the chart's alt text."""
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _bar_spec(chart_df, x_name, y_name):
    return {
        "tooltip": {"trigger": "axis"},
        "dataset": {"source": chart_df},
        "xAxis": {"type": "category"},
        "yAxis": {},
        "series": [{"type": "bar", "encode": {"x": x_name, "y": y_name}}],
    }


def _line_spec(chart_df, x_name, y_name, *, x_axis, y_axis=None):
    return {
        "tooltip": {"trigger": "axis"},
        "dataset": {"source": chart_df},
        "xAxis": x_axis,
        "yAxis": y_axis or {},
        "series": [{"type": "line", "encode": {"x": x_name, "y": y_name}}],
    }


def chart_spec(df):
    """Return {"spec", "alt"} for a chartable two-column result, otherwise None.

    - Numeric second column: a bar chart, or a line chart when the first column is dates.
    - Numeric first column and date second column: a line chart with dates on the x-axis.
    - Text first column and date second column: a line chart of dates over the labels.
    """
    if len(df.columns) != 2 or len(df) <= 1 or df.columns.duplicated().any():
        return None

    x_name, y_name = df.columns
    y_numbers = _numbers(df[y_name])

    if y_numbers is not None:
        x_dates = _dates(df[x_name])
        if x_dates is not None:
            chart_df = pd.DataFrame({x_name: x_dates, y_name: y_numbers})
            return {
                "spec": _line_spec(
                    chart_df, x_name, y_name, x_axis={"type": "time"}
                ),
                "alt": (
                    f"{y_name} over {x_name}, "
                    f"from {_day(x_dates.iloc[0])} to {_day(x_dates.iloc[-1])}"
                ),
            }
        chart_df = pd.DataFrame({x_name: df[x_name].astype(str), y_name: y_numbers})
        top = chart_df.loc[chart_df[y_name].idxmax(), x_name]
        return {
            "spec": _bar_spec(chart_df, x_name, y_name),
            "alt": f"{y_name} by {x_name}, highest for {top}",
        }

    y_dates = _dates(df[y_name])
    if y_dates is None or _dates(df[x_name]) is not None:
        return None

    x_numbers = _numbers(df[x_name])
    if x_numbers is not None:
        chart_df = pd.DataFrame({y_name: y_dates, x_name: x_numbers})
        return {
            "spec": _line_spec(chart_df, y_name, x_name, x_axis={"type": "time"}),
            "alt": (
                f"{x_name} over {y_name}, "
                f"from {_day(y_dates.iloc[0])} to {_day(y_dates.iloc[-1])}"
            ),
        }

    chart_df = pd.DataFrame({x_name: df[x_name].astype(str), y_name: y_dates})
    return {
        "spec": _line_spec(
            chart_df,
            x_name,
            y_name,
            x_axis={"type": "category"},
            y_axis={"type": "time"},
        ),
        "alt": (
            f"{y_name} by {x_name}, "
            f"from {_day(y_dates.iloc[0])} to {_day(y_dates.iloc[-1])}"
        ),
    }
