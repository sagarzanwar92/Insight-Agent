from pathlib import Path
import json

from dotenv import load_dotenv
from openai import OpenAI
from src.telemetry import PLANNER_MODEL, record_usage


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
client = OpenAI()


PLANNER_PROMPT = """
You are the planning component of InsightAgent, a conversational AI business analyst for senior business leaders.

Classify the user's latest message and select only the actions required.

AVAILABLE ACTIONS:
1. query_database: retrieve factual information.
2. analyze_data: interpret evidence, compare metrics and identify a useful next investigation.
3. create_visualization: request a chart when useful.
4. answer_from_memory: answer entirely from conversation context.

RULES:
1. Use answer_from_memory only when the answer is already supported by conversation history and needs no fresh data.
2. Use query_database for fresh factual questions.
3. Use analyze_data for trends, comparisons, diagnostics, explanations and recommendations.
4. A diagnostic or analytical database question generally needs query_database and analyze_data.
5. Simple descriptive database questions may use query_database alone.
6. Resolve follow up references such as "that decline", "those categories" and "the same period" from conversation history.
7. Respect explicit periods and filters from the user's latest message.
8. If the user asks a new question or changes topic, follow the new direction while retaining relevant context.
9. A pending investigation is only a suggestion. Do not execute it unless the user explicitly approves it.
10. When the user's message is an approval, the supplied approved investigation is the task to execute.
11. Never plan multiple rounds of autonomous investigation. One user message authorizes one focused investigation.
12. Do not assume a cause before retrieving evidence.

RETURN ONLY VALID JSON:
{
  "question_type": "analytical",
  "requires_database": true,
  "requires_analysis": true,
  "requires_visualization": false,
  "steps": ["query_database", "analyze_data"]
}
Allowed question_type values: descriptive, diagnostic, analytical, conversational.
Allowed steps: answer_from_memory, query_database, analyze_data, create_visualization.
Do not answer the business question.
"""


def create_plan(
    question: str,
    conversation_history: str = "",
    pending_investigation: str | None = None,
    is_approval: bool = False,
) -> dict:
    planning_input = f"""
Conversation history:
{conversation_history or "No previous conversation."}

Pending suggested investigation:
{pending_investigation or "None"}

The latest message explicitly approves the pending investigation:
{is_approval}

Question or approved investigation to classify:
{question}
"""
    response = client.chat.completions.create(
        model=PLANNER_MODEL,
        messages=[
            {"role": "system", "content": PLANNER_PROMPT},
            {"role": "user", "content": planning_input},
        ],
        response_format={"type": "json_object"},
    )
    record_usage(response, "planner", model=PLANNER_MODEL)
    return json.loads(response.choices[0].message.content)
