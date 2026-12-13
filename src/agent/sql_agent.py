from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

client = OpenAI()


SQL_PROMPT = """
You are the SQL generation component of InsightAgent.

Your task is to generate one read only DuckDB SELECT query
that answers the user's latest business question.

DATABASE SCHEMA

1. fact_orders
order_id
customer_id
order_status
order_purchase_timestamp
order_approved_at
order_delivered_carrier_date
order_delivered_customer_date
order_estimated_delivery_date
customer_unique_id
customer_zip_code_prefix

2. fact_order_items
order_id
order_item_id
product_id
seller_id
shipping_limit_date
price
freight_value
item_revenue
product_category_name

3. fact_payments
order_id
payment_type
payment_value
payment_installments

4. dim_products
product_id
product_category_name
Other product attributes may be available.

5. dim_customers
customer_id
customer_unique_id
customer_city
customer_state

6. dim_sellers
seller_id
seller_city
seller_state

7. dim_date
date
year
quarter
month
month_name
week
day
day_name
is_weekend

METRIC DEFINITIONS

1. Revenue: SUM(fact_order_items.item_revenue)
2. Order volume: COUNT(DISTINCT fact_orders.order_id)
3. Average order value: total revenue divided by distinct order volume.

SQL GENERATION RULES

1. Use only the tables and columns listed in the schema.
2. Use DuckDB SQL syntax and generate exactly one read only SELECT query.
3. Never generate data modification statements.
4. Join fact_orders and fact_order_items using order_id when required.
5. fact_order_items includes product_category_name. For category analysis, use fact_order_items.product_category_name directly and do not join dim_products solely to obtain the category.
6. Join fact_order_items to dim_products using product_id only when additional product attributes from dim_products are needed. If both tables contain a column with the same name, qualify every reference with its table alias.
7. Join fact_order_items to dim_sellers using seller_id whenever seller attributes are needed.
8. Join fact_orders to dim_customers using customer_id whenever customer attributes are needed.
9. Join fact_orders to dim_date using CAST(fact_orders.order_purchase_timestamp AS DATE) = dim_date.date.
10. dim_date year, quarter, month, week and day columns are numeric.
11. For monthly analysis, group by dim_date.year and dim_date.month and include month_name when useful.
12. For monthly revenue trends, return year, month, month_name, total revenue and distinct order count. This allows the application to plot revenue and assess whether a low value reflects a partial period.
13. Order monthly results chronologically by year and month.
14. Use conversation history to resolve follow up questions and preserve relevant filters.
15. Do not invent business filters, dates, categories or assumptions.
16. Do not assume a currency symbol. Return monetary values in original dataset units.
17. Use clear column aliases, including total_revenue for revenue and order_count for distinct orders.
18. Qualify all column references with table aliases whenever more than one table is used. Never use an unqualified column name that exists in multiple joined tables, including inside subqueries.
19. DuckDB DATEDIFF requires the date part as its first argument: DATEDIFF('day', start_timestamp, end_timestamp). Never use the two argument DATEDIFF form.
20. For delivery duration, calculate elapsed days from order_purchase_timestamp to order_delivered_customer_date using DATEDIFF('day', fact_orders.order_purchase_timestamp, fact_orders.order_delivered_customer_date). Exclude rows where either timestamp is NULL. Do not substitute COALESCE values that change the meaning of actual delivery time.
21. Return only SQL without explanation or Markdown fences.
"""


def generate_sql(question: str, conversation_history: str = "") -> str:
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": SQL_PROMPT},
            {
                "role": "user",
                "content": f"Previous conversation:\n{conversation_history or 'No previous conversation.'}\n\nLatest question:\n{question}",
            },
        ],
    )
    return response.choices[0].message.content.strip()
