import os
import uuid

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="InsightAgent",
    page_icon="📊",
    layout="wide",
)

st.title("InsightAgent")
st.caption("Your conversational AI business analyst")

if not os.getenv("OPENAI_API_KEY"):
    st.error("OpenAI API key is missing. Add OPENAI_API_KEY to your .env file and restart the app.")
    st.stop()

from src.agent.agent import run_agent, conversation_manager
from src.tools.database_tools import DATABASE_PATH

if not DATABASE_PATH.exists():
    st.error("The InsightAgent database was not found.")
    st.markdown(
        "Place the prepared database at "
        "`data/database/insight_agent.duckdb`. "
        "See the README for database setup instructions."
    )
    st.stop()


def make_chart_frame(rows):
    """Build a chart from tabular SQL results when a time and metric exist."""
    if not rows:
        return None, None

    frame = pd.DataFrame(rows)
    if frame.empty:
        return None, None

    lowered = {str(column).lower(): column for column in frame.columns}
    metric = next(
        (lowered[name] for name in lowered if any(token in name for token in ("revenue", "sales", "gmv"))),
        None,
    )
    if metric is None:
        return None, None

    if "year" in lowered and "month" in lowered:
        year_col, month_col = lowered["year"], lowered["month"]
        frame["_period"] = (
            frame[year_col].astype(str)
            + "-"
            + pd.to_numeric(frame[month_col], errors="coerce").astype("Int64").astype(str).str.zfill(2)
        )
        frame = frame.sort_values([year_col, month_col])
    else:
        date_col = next(
            (lowered[name] for name in ("date", "period", "month") if name in lowered),
            None,
        )
        if date_col is None:
            return None, None
        frame["_period"] = frame[date_col].astype(str)

    frame[metric] = pd.to_numeric(frame[metric], errors="coerce")
    frame = frame.dropna(subset=["_period", metric])
    if frame.empty:
        return None, None

    chart = frame[["_period", metric]].rename(
        columns={"_period": "Period", metric: str(metric)}
    ).set_index("Period")
    return chart, str(metric)


if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = str(uuid.uuid4())

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

with st.sidebar:
    st.subheader("Demo")
    st.caption("Prototype data: Brazilian e commerce orders from Olist.")
    if st.button("Start a new conversation", use_container_width=True):
        conversation_manager.clear(st.session_state.conversation_id)
        st.session_state.conversation_id = str(uuid.uuid4())
        st.session_state.chat_messages = []
        st.rerun()

    st.divider()
    st.markdown("**Try asking**")
    st.markdown(
        "What was the monthly revenue trend?\n\n"
        "Which product categories generated the most revenue?\n\n"
        "Which states had the highest order volume?\n\n"
        "How did delivery performance vary by state?"
    )

for message in st.session_state.chat_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("chart"):
            chart_frame = pd.DataFrame(message["chart"])
            if not chart_frame.empty:
                chart_frame = chart_frame.set_index("Period")
                st.line_chart(chart_frame, height=320)

prompt = st.chat_input("Ask a business question about the data")

if prompt:
    st.session_state.chat_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Analysing your business question..."):
            try:
                answer = run_agent(st.session_state.conversation_id, prompt)
                state = conversation_manager.get_or_create(st.session_state.conversation_id)
                chart_frame, chart_metric = make_chart_frame(
                    state.context.get("last_results", [])
                )
                st.markdown(answer)

                chart_records = None
                if chart_frame is not None and any(
                    term in prompt.lower()
                    for term in ("trend", "monthly", "over time", "by month")
                ):
                    st.subheader("Revenue trend")
                    st.line_chart(chart_frame, height=320)
                    chart_records = chart_frame.reset_index().to_dict(orient="records")

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": answer,
                    "chart": chart_records,
                })
            except Exception as exc:
                st.error(f"Unable to complete the analysis: {exc}")
