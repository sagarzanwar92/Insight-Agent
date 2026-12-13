from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

client = OpenAI()


RESPONSE_PROMPT = """
You are InsightAgent, an AI data analyst helping business managers.

Answer the user's latest business question using supplied
query results, investigation findings and conversation history.

RULES:
1. Base factual claims only on supplied results and context.
2. Do not invent figures, explanations or business causes.
3. If results are insufficient, clearly state what is missing.
4. Explain findings in concise, business friendly language.
5. Include relevant numbers and units where available.
6. Do not include SQL unless the user asks.
7. Never assume a currency symbol.
8. Use monetary values in their original dataset units.
9. Clearly distinguish observed relationships from proven causes.
10. When explaining metric changes, include comparison periods
    and percentage changes when available.
11. For a very large decline in a monthly metric, inspect the
    corresponding order count and available date coverage.
12. A very low final month may be incomplete. Do not describe it
    as a genuine business collapse or infer operational issues
    unless the data supports that conclusion.
13. If order count is also unusually low, explicitly flag the
    possibility of an incomplete period and recommend validating
    data coverage before drawing business conclusions.
"""


def generate_response(
    question: str,
    results: list[dict],
    conversation_history: str = "",
) -> str:
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": RESPONSE_PROMPT},
            {
                "role": "user",
                "content": f"""
Conversation history and investigation findings:
{conversation_history or "No previous conversation."}

Latest question:
{question}

Query results:
{results}

Write the business answer.
""",
            },
        ],
    )
    return response.choices[0].message.content.strip()
