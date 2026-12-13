# InsightAgent

InsightAgent is a conversational AI business analyst prototype. It uses natural language to query the Olist Brazilian e commerce dataset and supports contextual follow up questions.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies: `python -m pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and add your OpenAI API key.
4. Ensure the database exists at `data/database/insight_agent.duckdb`.
5. Start the app: `streamlit run app.py`

## Build the database

The curated CSV files are excluded from Git. Place these files under `data/curated`: `fact_orders.csv`, `fact_order_items.csv`, `fact_payments.csv`, `dim_products.csv`, `dim_customers.csv`, `dim_sellers.csv`, and `dim_date.csv`.

Then run `python -m src.database.schema` to create the DuckDB database.

## Demo experience

Ask a business question, then follow up using the conversation context. Example: monthly revenue trend, largest decline, categories contributing to the decline, and states most affected.

## Configuration

Set `OPENAI_API_KEY` in your local `.env` file or hosting platform secrets. Never commit API keys or customer data.

The first interface is Streamlit. The agent engine remains separate so a Teams interface can be added later.
