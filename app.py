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

def get_setting(name, default=None):
    try:
        return st.secrets.get(name, os.getenv(name, default))
    except Exception:
        return os.getenv(name, default)


def require_demo_password():
    expected = get_setting("DEMO_PASSWORD")
    if not expected:
        return
    if st.session_state.get("demo_authenticated"):
        return
    st.title("InsightAgent")
    st.caption("Private portfolio demonstration")
    password = st.text_input("Demo password", type="password")
    if st.button("Enter demo", type="primary"):
        if password == expected:
            st.session_state.demo_authenticated = True
            st.rerun()
        st.error("Incorrect password.")
    st.stop()


require_demo_password()

api_key = get_setting("OPENAI_API_KEY")
if api_key:
    os.environ["OPENAI_API_KEY"] = api_key

st.title("InsightAgent")
st.caption("Your conversational AI business analyst")

if not api_key:
    st.error("OpenAI API key is missing. Configure OPENAI_API_KEY in your local .env file or hosting secrets.")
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


def make_trend_charts(rows):
    """Create a separate trend chart for each numeric metric, with its three month rolling average."""
    if not rows:
        return []

    frame = pd.DataFrame(rows)
    if frame.empty:
        return []

    lowered = {str(column).lower(): column for column in frame.columns}
    if "year" in lowered and "month" in lowered:
        year_col, month_col = lowered["year"], lowered["month"]
        frame["_period_sort"] = (
            pd.to_numeric(frame[year_col], errors="coerce") * 100
            + pd.to_numeric(frame[month_col], errors="coerce")
        )
        frame["_period"] = (
            frame[year_col].astype(str)
            + "-"
            + pd.to_numeric(frame[month_col], errors="coerce").astype("Int64").astype(str).str.zfill(2)
        )
        frame = frame.sort_values("_period_sort")
        period_label = "Month"
        rolling_label = "3 month rolling average"
    else:
        date_col = next(
            (lowered[name] for name in ("date", "period", "month", "week", "day") if name in lowered),
            None,
        )
        if date_col is None:
            return []
        frame["_period"] = frame[date_col].astype(str)
        frame = frame.sort_values("_period")
        period_label = "Period"
        rolling_label = "3 period rolling average"

    excluded = {"year", "month", "quarter", "week", "day"}
    metric_columns = []
    for name, original in lowered.items():
        if name in excluded or name in {"month_name", "day_name", "date", "period"}:
            continue
        converted = pd.to_numeric(frame[original], errors="coerce")
        if converted.notna().sum() >= 2:
            frame[original] = converted
            metric_columns.append(original)

    charts = []
    for metric in metric_columns:
        series = frame[["_period", metric]].dropna().copy()
        if series.empty:
            continue
        series["3 month rolling average"] = series[metric].rolling(
            window=3, min_periods=3
        ).mean()
        chart = series.rename(
            columns={
                "_period": period_label,
                metric: str(metric).replace("_", " ").title(),
            }
        ).set_index(period_label)
        charts.append({
            "title": str(metric).replace("_", " ").title(),
            "rolling_label": rolling_label,
            "data": chart.reset_index().to_dict(orient="records"),
        })
    return charts


def render_charts(charts):
    for item in charts or []:
        chart_frame = pd.DataFrame(item["data"])
        if chart_frame.empty:
            continue
        chart_frame = chart_frame.set_index(chart_frame.columns[0])
        st.subheader(item["title"] + " trend")
        st.caption("Monthly values alongside the three month rolling average.")
        st.line_chart(chart_frame, height=300)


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
    st.markdown("**Suggested opening question**")
    st.markdown("What was the monthly revenue trend in 2018?")
    st.caption("You can ask any business question or change direction at any time.")

for message in st.session_state.chat_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        render_charts(message.get("charts", []))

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
                trend_words = (
                    "trend", "monthly", "over time", "by month",
                    "daily", "weekly", "quarterly", "across months",
                )
                charts = (
                    make_trend_charts(state.context.get("last_results", []))
                    if any(term in prompt.lower() for term in trend_words)
                    else []
                )
                st.markdown(answer)
                render_charts(charts)

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": answer,
                    "charts": charts,
                })
            except Exception as exc:
                st.error(f"Unable to complete the analysis: {exc}")
