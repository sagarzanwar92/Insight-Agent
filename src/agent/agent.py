from src.agent.planner import create_plan
from src.agent.sql_agent import generate_sql
from src.agent.analysis_agent import analyze_data
from src.agent.response_agent import generate_response
from src.tools.database_tools import query_database
from src.conversation.manager import ConversationManager
import json


conversation_manager = ConversationManager()
MAX_INVESTIGATION_ROUNDS = 3
MAX_HISTORY_CHARS = 12000
MAX_RESULT_ROWS_FOR_LLM = 100
MAX_FINDINGS = 20


def _format_history(messages):
    """Keep a bounded recent conversational window."""
    recent = messages[-8:]
    formatted = "\\n".join(
        f"{message['role']}: {str(message['content'])[:2500]}"
        for message in recent
    )
    return formatted[-MAX_HISTORY_CHARS:]


def _compact_results(results):
    """Prevent large query outputs from exhausting model context."""
    compact = []
    for row in results[:MAX_RESULT_ROWS_FOR_LLM]:
        compact.append({
            str(key): str(value)[:300] if isinstance(value, str) else value
            for key, value in row.items()
        })
    if len(results) > MAX_RESULT_ROWS_FOR_LLM:
        compact.append({
            "_notice": (
                f"Showing {MAX_RESULT_ROWS_FOR_LLM} of {len(results)} rows. "
                "Use an aggregated query for complete analysis."
            )
        })
    return compact


def _compact_findings(findings):
    return findings[-MAX_FINDINGS:]


def run_agent(conversation_id: str, user_message: str) -> str:
    """Run one conversational turn with bounded context and evidence."""
    if not user_message or not user_message.strip():
        raise ValueError("Please enter a business question.")

    state = conversation_manager.get_or_create(conversation_id)
    history = _format_history(state.messages)
    state.messages.append({"role": "user", "content": user_message.strip()})

    plan = create_plan(
        question=user_message.strip(),
        conversation_history=history,
    )
    steps = plan.get("steps", [])
    all_results, all_findings = [], []
    investigation_summaries = []

    if "query_database" in steps or plan.get("requires_database", False):
        current_question = user_message.strip()
        should_analyze = (
            "analyze_data" in steps or plan.get("requires_analysis", False)
        )
        rounds = MAX_INVESTIGATION_ROUNDS if should_analyze else 1

        for _ in range(rounds):
            sql = generate_sql(
                question=current_question,
                conversation_history=history,
            )
            results = query_database(sql)
            all_results.extend(results)
            compact_results = _compact_results(results)

            investigation_summaries.append({
                "question": current_question,
                "result_row_count": len(results),
                "sample_results": compact_results,
            })

            if not should_analyze:
                break

            analysis = analyze_data(
                question=user_message.strip(),
                query_results=compact_results,
                conversation_history=history,
                previous_findings=_compact_findings(all_findings),
            )
            all_findings.extend(analysis.get("findings", []))
            all_findings = _compact_findings(all_findings)

            next_question = analysis.get("next_question")
            if (
                analysis.get("assessment") == "sufficient"
                or not analysis.get("investigation_needed", False)
                or not next_question
            ):
                break
            current_question = next_question

    response_context = {
        "recent_conversation": history,
        "investigation_summaries": investigation_summaries,
        "consolidated_findings": all_findings,
    }

    answer = generate_response(
        question=user_message.strip(),
        results=_compact_results(all_results),
        conversation_history=json.dumps(response_context, default=str),
    )

    # Keep full evidence for the UI, while model prompts receive bounded data.
    state.context["last_results"] = all_results
    state.context["last_question"] = user_message.strip()
    state.context["last_plan"] = plan
    state.messages.append({"role": "assistant", "content": answer})
    conversation_manager.save(state)
    return answer
