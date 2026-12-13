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
os.environ["OPENAI_PLANNER_MODEL"] = get_setting("OPENAI_PLANNER_MODEL", "gpt-6-luna")
os.environ["OPENAI_SQL_MODEL"] = get_setting("OPENAI_SQL_MODEL", "gpt-5.4-mini")
os.environ["OPENAI_ANALYSIS_MODEL"] = get_setting("OPENAI_ANALYSIS_MODEL", "gpt-5.4-mini")
os.environ["OPENAI_RESPONSE_MODEL"] = get_setting("OPENAI_RESPONSE_MODEL", "gpt-6-luna")

st.title("InsightAgent")
st.caption("Your conversational AI business analyst")

if not api_key:
    st.error("OpenAI API key is missing. Configure OPENAI_API_KEY in your local .env file or hosting secrets.")
    st.stop()

from src.agent.agent import run_agent, conversation_manager
from src.tools.database_tools import DATABASE_PATH

if not DATABASE_PATH.exists():
    hf_token = get_setting("HF_TOKEN")
    if not hf_token:
        st.error("Hugging Face access token is missing. Add HF_TOKEN to your hosting secrets.")
        st.stop()

    try:
        from huggingface_hub import hf_hub_download
        import shutil

        downloaded_database = hf_hub_download(
            repo_id="Sagarzanwar92/insightagent-demo-data",
            filename="insight_agent.duckdb",
            repo_type="dataset",
            token=hf_token,
        )
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(downloaded_database, DATABASE_PATH)
    except Exception as exc:
        st.error(f"Unable to download the InsightAgent database: {exc}")
        st.stop()

if not DATABASE_PATH.exists():
    st.error("The InsightAgent database was not found after download.")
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
        parsed_dates = pd.to_datetime(frame[date_col], errors="coerce")
        valid_dates = parsed_dates.notna()
        if valid_dates.sum() < 2:
            return []
        frame = frame.loc[valid_dates].copy()
        parsed_dates = parsed_dates.loc[valid_dates]
        frame["_period"] = parsed_dates.dt.to_period("M").astype(str)
        frame["_period_sort"] = parsed_dates.dt.to_period("M").astype("int64")
        frame = frame.sort_values("_period_sort")
        period_label = "Month"
        rolling_label = "3 month rolling average"

    excluded = {"year", "month", "quarter", "week", "day"}
    metric_columns = []
    for name, original in lowered.items():
        if name in excluded or name in {"month_name", "day_name", "date", "period"}:
            continue
        converted = pd.to_numeric(frame[original], errors="coerce")
        if converted.notna().sum() >= 2:
            frame[original] = converted
            metric_columns.append(original)

    order_count_col = next(
        (original for name, original in lowered.items()
         if "order_count" in name or name in {"orders", "order_volume"}),
        None,
    )
    partial_final_period = False
    if order_count_col is not None and len(frame) >= 4:
        counts = pd.DataFrame({
            "_period": frame["_period"],
            "_count": pd.to_numeric(frame[order_count_col], errors="coerce"),
        }).groupby("_period")["_count"].sum().sort_index()
        prior_median = counts.iloc[:-1].median()
        partial_final_period = bool(
            len(counts) >= 4
            and pd.notna(counts.iloc[-1])
            and pd.notna(prior_median)
            and prior_median > 0
            and counts.iloc[-1] < prior_median * 0.25
        )

    # Render at most one chart, prioritising the metric relevant to the user's question.
    metric_name_lookup = {str(metric).lower(): metric for metric in metric_columns}
    preferred_tokens = (
        ("revenue", ("revenue", "sales")),
        ("delivery", ("delivery", "duration", "days")),
        ("order", ("order_count", "orders", "order_volume")),
        ("customer", ("customer_count", "customers")),
        ("average order value", ("aov", "average_order_value")),
    )
    selected_metric = None
    question_text = str(rows[0]).lower()
    for label, tokens in preferred_tokens:
        if label in question_text:
            selected_metric = next(
                (metric for name, metric in metric_name_lookup.items()
                 if any(token in name for token in tokens)),
                None,
            )
            if selected_metric is not None:
                break
    if selected_metric is None:
        selected_metric = metric_columns[0] if metric_columns else None
    if selected_metric is None:
        return []

    series = frame[["_period", selected_metric]].dropna().copy()
    if series.empty:
        return []
    if series["_period"].duplicated().any():
        metric_name = str(selected_metric).lower()
        aggregation = "mean" if any(
            token in metric_name
            for token in ("average", "avg", "aov", "rate", "ratio", "percent", "margin", "duration", "days")
        ) else "sum"
        series = series.groupby("_period", as_index=False)[selected_metric].agg(aggregation)
    rolling_source = series[selected_metric].copy()
    if partial_final_period:
        rolling_source = rolling_source.where(
            series["_period"] != series["_period"].max()
        )
    series["3 month rolling average"] = rolling_source.rolling(
        window=3, min_periods=3
    ).mean()
    chart = series.rename(
        columns={
            "_period": period_label,
            selected_metric: str(selected_metric).replace("_", " ").title(),
        }
    ).set_index(period_label)
    return [{
        "title": str(selected_metric).replace("_", " ").title(),
        "rolling_label": rolling_label,
        "partial_final_period_excluded": partial_final_period,
        "data": chart.reset_index().to_dict(orient="records"),
    }]


def render_charts(charts):
    for item in charts or []:
        chart_frame = pd.DataFrame(item["data"])
        if chart_frame.empty:
            continue
        chart_frame = chart_frame.set_index(chart_frame.columns[0])
        st.subheader(item["title"] + " trend")
        caption = "Monthly values alongside the " + item["rolling_label"] + "."
        if item.get("partial_final_period_excluded"):
            caption += " The unusually low final period is excluded from the rolling average because its order count suggests incomplete coverage."
        st.caption(caption)
        st.line_chart(chart_frame, height=300)


if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = str(uuid.uuid4())

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

if "demo_usage" not in st.session_state:
    st.session_state.demo_usage = []

if "show_demo_metrics" not in st.session_state:
    st.session_state.show_demo_metrics = False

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
    if st.button("Show demo performance summary", use_container_width=True):
        st.session_state.show_demo_metrics = True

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
                prompt_lower = prompt.lower()
                trend_words = (
                    "trend", "over time", "month by month", "changed over",
                    "change over", "performance over", "across the year",
                )
                explicit_chart_request = any(
                    term in prompt_lower
                    for term in ("show a chart", "show me a chart", "plot", "visualize", "graph")
                )
                requests_time_series = any(term in prompt_lower for term in trend_words)
                charts = (
                    make_trend_charts(state.context.get("last_results", []))
                    if requests_time_series or explicit_chart_request
                    else []
                )
                st.markdown(answer)
                render_charts(charts)

                telemetry = state.context.get("last_telemetry", {})
                if telemetry:
                    st.session_state.demo_usage.append(telemetry)

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": answer,
                    "charts": charts,
                })
            except Exception as exc:
                st.error(f"Unable to complete the analysis: {exc}")


if st.session_state.show_demo_metrics:
    from src.telemetry import AGENT_MODEL_ALLOCATION

    st.divider()
    st.header("Demo performance")
    usage = st.session_state.demo_usage
    total_questions = len(usage)
    total_seconds = sum(item.get("elapsed_seconds", 0) for item in usage)
    input_tokens = sum(item.get("input_tokens", 0) for item in usage)
    output_tokens = sum(item.get("output_tokens", 0) for item in usage)
    total_tokens = sum(item.get("total_tokens", 0) for item in usage)
    api_calls = sum(item.get("api_calls", 0) for item in usage)
    estimated_cost = sum(item.get("estimated_cost_usd", 0) for item in usage)

    metric_cols = st.columns(4)
    metric_cols[0].metric("Estimated API cost", f"${estimated_cost:.5f}")
    metric_cols[1].metric("Total tokens", f"{total_tokens:,}")
    metric_cols[2].metric("Questions answered", total_questions)
    metric_cols[3].metric("API calls", api_calls)

    st.subheader("Optimised model allocation")
    economical_model = "gpt-6-luna"
    advanced_model = "gpt-5.4-mini"
    economical_agents = [name for name, model in AGENT_MODEL_ALLOCATION.items() if model == economical_model]
    advanced_agents = [name for name, model in AGENT_MODEL_ALLOCATION.items() if model == advanced_model]

    allocation_cols = st.columns(2)
    allocation_cols[0].markdown(
        "### 50%\n**Economical**\n\n"
        + economical_model
        + "\n\n"
        + " · ".join(economical_agents)
    )
    allocation_cols[1].markdown(
        "### 50%\n**Advanced**\n\n"
        + advanced_model
        + "\n\n"
        + " · ".join(advanced_agents)
    )

    with st.expander("Token usage and cost breakdown"):
        detail_cols = st.columns(3)
        detail_cols[0].metric("Input tokens", f"{input_tokens:,}")
        detail_cols[1].metric("Output tokens", f"{output_tokens:,}")
        detail_cols[2].metric("Processing time", f"{total_seconds:.1f} sec")

        model_totals = {}
        for item in usage:
            for model_name, model_data in item.get("model_usage", {}).items():
                entry = model_totals.setdefault(model_name, {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "api_calls": 0,
                    "estimated_cost_usd": 0.0,
                })
                for key in ("input_tokens", "output_tokens", "api_calls"):
                    entry[key] += model_data.get(key, 0)
                entry["estimated_cost_usd"] += model_data.get("estimated_cost_usd", 0)

        if model_totals:
            st.dataframe(
                [
                    {
                        "Model": model_name,
                        "API calls": values["api_calls"],
                        "Input tokens": values["input_tokens"],
                        "Output tokens": values["output_tokens"],
                        "Estimated cost (USD)": round(values["estimated_cost_usd"], 6),
                    }
                    for model_name, values in model_totals.items()
                ],
                hide_index=True,
                use_container_width=True,
            )

    st.caption(
        "Model selection is matched to task complexity. Cost estimates use standard token rates, "
        "including cached input where usage details are returned. Actual billing may vary."
    )
