# InsightAgent

InsightAgent is a conversational AI business analyst prototype for business leaders. It uses natural language to query the Olist Brazilian e commerce dataset, supports contextual follow up questions, and presents evidence with executive interpretation.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies: `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and add your OpenAI API key.
4. Ensure the DuckDB database exists at `data/database/insight_agent.duckdb`.
5. Start the app: `python -m streamlit run app.py`.

## Build the database

The curated CSV files are excluded from Git. Place these files under `data/curated`: `fact_orders.csv`, `fact_order_items.csv`, `fact_payments.csv`, `dim_products.csv`, `dim_customers.csv`, `dim_sellers.csv`, and `dim_date.csv`.

Then run `python -m src.database.schema` to create the DuckDB database.

## Demo conversation

A recommended executive storyline:

1. What was the monthly revenue trend in 2018?
2. Revenue appears to have weakened since June. What is driving the decline: fewer orders, lower average order value, or product mix?
3. Is the decline concentrated in a few product categories, or is it broad based?
4. For the categories most affected, are fewer customers purchasing or are existing customers ordering less?
5. Based on this analysis, what are the three most important business actions you recommend?

The user can ask any other business question or change direction at any point. InsightAgent suggests at most one evidence based next investigation and waits for explicit user approval before running it. Each trend chart includes the underlying monthly values and a three month rolling average.

## Demo security and hosting

For a private temporary Streamlit deployment, configure these values in Streamlit Community Cloud app secrets:

```toml
OPENAI_API_KEY = "your_api_key"
OPENAI_PLANNER_MODEL = "gpt-6-luna"
OPENAI_SQL_MODEL = "gpt-5.4-mini"
OPENAI_ANALYSIS_MODEL = "gpt-5.4-mini"
OPENAI_RESPONSE_MODEL = "gpt-6-luna"
DEMO_PASSWORD = "a_strong_temporary_password"
```

The password gate is enabled when `DEMO_PASSWORD` is configured. Keep the repository private if it contains any non public data. Never commit `.env`, API keys, or private datasets.

The DuckDB database is intentionally excluded from Git. A hosted deployment also needs the database file at `data/database/insight_agent.duckdb`. Prepare and provide that file through an appropriate private deployment process before publishing the app. Do not assume the app is deployable until the hosted database path is verified.

Use an OpenAI project key dedicated to the demo and set a spending limit in the OpenAI platform. The app's final demo summary reports measured question count, elapsed processing time, API calls, input and output tokens, and estimated API cost by model. The Planner and Response Agent default to gpt-6-luna. The SQL Agent and Analysis Agent default to gpt-5.4-mini. Cost estimation uses each model's standard token rates, including cached input when usage details are returned. Review the rates in src/telemetry.py whenever model configuration or API pricing changes.

## Validation

Run a syntax check before launching:

```powershell
python -m compileall -q app.py src
```

Then run the acceptance questions against the actual local database. Confirm the generated SQL and returned evidence for category and customer comparisons before recording.

## Architecture

The Streamlit interface is separate from the agent engine. The planner, SQL generator, analysis component and response generator each handle a focused part of the workflow. DuckDB access is read only and accepts a single SELECT or WITH statement.
