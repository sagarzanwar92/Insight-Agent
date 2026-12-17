from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from src.telemetry import SQL_MODEL, record_usage


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
client = OpenAI()


SQL_PROMPT = """
You are the SQL generation component of InsightAgent. Generate exactly one read only DuckDB SELECT query answering the latest business question.

DATABASE SCHEMA

fact_orders:
order_id, customer_id, order_status, order_purchase_timestamp,
order_approved_at, order_delivered_carrier_date,
order_delivered_customer_date, order_estimated_delivery_date,
customer_unique_id, customer_zip_code_prefix

fact_order_items:
order_id, order_item_id, product_id, seller_id, shipping_limit_date,
price, freight_value, item_revenue, product_category_name

fact_payments:
order_id, payment_type, payment_value, payment_installments

dim_products:
product_id, product_category_name and other product attributes

dim_customers:
customer_id, customer_unique_id, customer_city, customer_state

dim_sellers:
seller_id, seller_city, seller_state

dim_date:
date, year, quarter, month, month_name, week, day, day_name, is_weekend

METRIC DEFINITIONS
Revenue = SUM(fact_order_items.item_revenue).
Order volume = COUNT(DISTINCT fact_orders.order_id).
AOV = revenue / distinct order volume.
Distinct customers = COUNT(DISTINCT fact_orders.customer_unique_id) for customers with an order in the selected period.
New customers require first ever purchase date across all available history. Do not equate new customers with distinct customers.
Repeat customers are customers with a prior purchase before the selected period and a purchase within it.

RULES
1. Use only listed tables and columns. Generate one read only SELECT or WITH query. Never modify data.
2. Join fact_orders and fact_order_items on order_id when required.
3. For category analysis use fact_order_items.product_category_name directly. Do not join dim_products only to obtain category.
4. Join fact_orders to dim_customers on customer_id only when customer attributes are required.
5. Join fact_orders to dim_date using CAST(fact_orders.order_purchase_timestamp AS DATE) = dim_date.date.
6. For monthly analysis return year, month, month_name and relevant metrics, ordered chronologically.
7. For monthly revenue trends return total_revenue and order_count. Do not filter out incomplete final months; include enough evidence to flag them.
8. For broad trend questions, inspect the full available relevant time range. Do not arbitrarily choose January versus February when the user asks for an overall trend.
9. For a trend or decline investigation, use the relevant recent sustained movement. Compare periods that are supported by the question and data.
10. When comparing periods containing different numbers of months, calculate each period's total revenue divided by its number of included months. Return the period total, month count and average monthly revenue, and calculate percentage change using the average monthly revenue. Never compare raw totals across unequal month counts as the primary comparison.
11. For category revenue comparisons across unequal periods, such as January to May versus June to August, aggregate fact_order_items.item_revenue by product_category_name and period. For each category return each period's total revenue, number of months, average monthly revenue (period total divided by its month count), absolute change in average monthly revenue and percentage change using the baseline average monthly revenue. The average monthly values are the primary comparison. Never compare the raw five month and three month totals as the primary result.
12. For category revenue contribution analysis, calculate the overall net average monthly revenue decline across ALL categories as the sum of category level average monthly declines, including positive category growth as an offset. For each category calculate its contribution as its average monthly revenue decline divided by this overall net average monthly revenue decline, multiplied by 100. A category with growth must have a negative contribution because it offsets the decline. Contributions may exceed 100% for declining categories when growth elsewhere offsets part of the decline. Return the overall net decline denominator in the result so contribution percentages are auditable. Rank categories by absolute average monthly revenue decline, and return all categories or at least all categories needed to show the full contribution picture, including positive contributors and offsets. Do not calculate contribution as a share of only the top five categories.
13. For category revenue diagnostics, also return distinct order counts per category per period, average monthly order counts (period order count divided by month count), and category AOV (category revenue divided by distinct category orders) for both periods. Use COUNT(DISTINCT order_id) to avoid item rows multiplying order counts. Compare AOV and order volume as supporting drivers, while keeping revenue contribution as the primary ranking.
14. For category order decline, return both comparison periods for every category, order counts, absolute change and percentage change. Rank by absolute contribution to total order decline. Avoid returning only the lowest categories in the later period.
15. For customer analysis by category and period, count distinct customer_unique_id. Ensure the query includes both requested periods and the same category filter. Do not return zero customers for a group that has an order with a non null customer_unique_id.
13. When calculating first time customers, derive each customer's first order date across all available history before grouping by reporting period.
14. Use COUNT(DISTINCT ...) for orders and customers to prevent item joins multiplying counts.
15. Qualify every column in multi table queries, including subqueries.
16. DuckDB DATEDIFF syntax: DATEDIFF('day', start_timestamp, end_timestamp).
17. Delivery duration is actual elapsed days from purchase timestamp to delivered customer timestamp. Exclude rows where either timestamp is NULL.
18. Use clear aliases such as total_revenue, order_count, customer_count, aov, period, month_name.
19. Do not assume a currency symbol.
20. Use conversation history to resolve references and retain relevant filters, but respect a new explicit question.
21. Return only SQL, without explanation or Markdown fences.
"""



def repair_sql(
    question: str,
    failed_sql: str,
    database_error: str,
    conversation_history: str = "",
) -> str:
    """Repair one failed read only query using DuckDB's exact error message."""
    response = client.chat.completions.create(
        model=SQL_MODEL,
        messages=[
            {
                "role": "system",
                "content": SQL_PROMPT + """
REPAIR MODE
You are repairing a SQL query that failed in DuckDB.
Return one corrected read only SELECT or WITH query.
Use the exact database error and failed query supplied by the user.
Fix the underlying SQL issue. In particular, every selected non aggregate
column in an aggregate query must be included in GROUP BY or be validly
aggregated. Preserve the intended metrics, period definitions, customer
cohort logic and distinct counting. Do not remove required dimensions or
silently change the analysis. Do not invent columns or tables.
Return only SQL, without Markdown fences or explanation.
""",
            },
            {
                "role": "user",
                "content": f"""Conversation history:
{conversation_history or 'No previous conversation.'}

Business question:
{question}

Failed SQL:
{failed_sql}

Exact DuckDB error:
{database_error}

Return a corrected query.""",
            },
        ],
    )
    record_usage(response, "sql", model=SQL_MODEL)
    return response.choices[0].message.content.strip()


def generate_sql(question: str, conversation_history: str = "") -> str:
    response = client.chat.completions.create(
        model=SQL_MODEL,
        messages=[
            {"role": "system", "content": SQL_PROMPT},
            {
                "role": "user",
                "content": f"Conversation history:\n{conversation_history or 'No previous conversation.'}\n\nLatest question:\n{question}",
            },
        ],
    )
    record_usage(response, "sql", model=SQL_MODEL)
    return response.choices[0].message.content.strip()
