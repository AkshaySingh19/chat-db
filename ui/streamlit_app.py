"""Chat with Your Database: a small Streamlit interface for the /ask API."""

import pandas as pd
import streamlit as st

import api
import charts

st.set_page_config(page_title="Chat with your database", page_icon=":material/chat:")

st.title("Chat with your database")
st.caption(
    "Ask a question about the Chinook music store in plain English. "
    "The app writes the SQL, runs it read-only, and shows the results and a chart."
)

with st.form("ask_form", border=False):
    question = st.text_input(
        "Your question",
        key="question",
        placeholder="e.g. How many customers are there?",
    )
    submitted = st.form_submit_button(
        "Ask", key="ask", type="primary", width="stretch"
    )

if submitted:
    question = question.strip()
    if not question:
        st.warning("Please type a question first.")
    else:
        with st.spinner("Writing and running SQL..."):
            try:
                data = api.ask_question(question)
            except api.ApiError as error:
                st.error(str(error))
            else:
                st.subheader("Generated SQL")
                st.code(data["sql"], language="sql", wrap_lines=True)

                df = pd.DataFrame(data["rows"], columns=data["columns"])
                st.subheader("Results")
                if df.empty:
                    st.info("The query returned no rows.")
                else:
                    row_word = "row" if len(df) == 1 else "rows"
                    st.dataframe(
                        df,
                        alt=(
                            f"Query results: {len(df)} {row_word} with columns "
                            f"{', '.join(map(str, df.columns))}"
                        ),
                    )
                    chart = charts.chart_spec(df)
                    if chart is not None:
                        st.echarts_chart(chart["spec"], alt=chart["alt"])
