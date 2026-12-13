from src.agent.planner import create_plan
from src.agent.sql_agent import generate_sql, repair_sql
from src.agent.analysis_agent import analyze_data
from src.agent.response_agent import generate_response
from src.tools.database_tools import query_database
from src.conversation.manager import ConversationManager
from src.telemetry import start_turn, finish_turn
import json
import re


conversation_manager = ConversationManager()
MAX_HISTORY_CHARS = 12000
MAX_RESULT_ROWS_FOR_LLM = 100
MAX_FINDINGS = 20

APPROVAL_PATTERN = re.compile(
    r"^\s*(?:(?:yes|yeah|yep|sure)(?:[, ]+(?:let'?s investigate(?: that)?|let'?s do that|please|go ahead|do it|proceed))?|go ahead|please do|let'?s do that|let'?s investigate(?: that)?|investigate that|proceed|do it|check that)[.! ]*$",
    re.IGNORECASE,
)


def _format_history(messages):
    recent = messages[-8:]
    formatted = "\n".join(
        f"{message['role']}: {str(message['content'])[:2500]}"
        for message in recent
    )
    return formatted[-MAX_HISTORY_CHARS:]


def _compact_results(results):
    compact = []
    for row in results[:MAX_RESULT_ROWS_FOR_LLM]:
        compact.append({
            str(key): str(value)[:300] if isinstance(value, str) else value
            for key, value in row.items()
        })
    if len(results) > MAX_RESULT_ROWS_FOR_LLM:
        compact.append({
            "_notice": f"Showing {MAX_RESULT_ROWS_FOR_LLM} of {len(results)} rows."
        })
    return compact


def run_agent(conversation_id: str, user_message: str) -> str:
    if not user_message or not user_message.strip():
        raise ValueError("Please enter a business question.")

    start_turn()
    state = conversation_manager.get_or_create(conversation_id)
    history = _format_history(state.messages)
    message = user_message.strip()
    pending = state.context.get("pending_investigation")
    approved = bool(pending and APPROVAL_PATTERN.search(message))

    effective_question = pending if approved else message
    if approved:
        state.context["pending_investigation"] = None
    elif pending:
        # A different question changes direction; discard the stale suggestion.
        state.context["pending_investigation"] = None

    state.messages.append({"role": "user", "content": message})
    plan = create_plan(
        question=effective_question,
        conversation_history=history,
        pending_investigation=pending if not approved else None,
        is_approval=approved,
    )

    results = []
    findings = []
    sql = None
    analysis = {}
    should_query = (
        "query_database" in plan.get("steps", [])
        or plan.get("requires_database", False)
        or approved
    )

    if should_query:
        sql = generate_sql(
            question=effective_question,
            conversation_history=history,
        )
        try:
            results = query_database(sql)
        except Exception as first_error:
            # One bounded repair attempt for SQL syntax or binder errors.
            repaired_sql = repair_sql(
                question=effective_question,
                failed_sql=sql,
                database_error=str(first_error),
                conversation_history=history,
            )
            sql = repaired_sql
            results = query_database(sql)

        compact_results = _compact_results(results)

        if (
            "analyze_data" in plan.get("steps", [])
            or plan.get("requires_analysis", False)
            or approved
        ):
            analysis = analyze_data(
                question=effective_question,
                query_results=compact_results,
                conversation_history=history,
                previous_findings=state.context.get("findings", []),
            )
            findings = analysis.get("findings", [])[-MAX_FINDINGS:]

    suggested = analysis.get("next_question")
    if analysis.get("investigation_needed") and suggested:
        state.context["pending_investigation"] = suggested
    elif approved or analysis.get("assessment") == "sufficient":
        state.context["pending_investigation"] = None

    response_context = {
        "recent_conversation": history,
        "investigation_question": effective_question,
        "investigation_findings": findings,
        "suggested_next_investigation": (
            state.context.get("pending_investigation")
        ),
        "investigation_approved": approved,
    }

    answer = generate_response(
        question=message,
        results=_compact_results(results),
        conversation_history=json.dumps(response_context, default=str),
    )

    state.context["last_telemetry"] = finish_turn()
    state.context["last_results"] = results
    state.context["last_question"] = message
    state.context["last_effective_question"] = effective_question
    state.context["last_plan"] = plan
    state.context["last_sql"] = sql
    state.context["last_analysis"] = analysis
    state.context["last_investigation_log"] = [{
        "question": effective_question,
        "sql": sql,
        "row_count": len(results),
        "results": _compact_results(results),
    }] if sql else []
    state.context["findings"] = findings
    state.messages.append({"role": "assistant", "content": answer})
    conversation_manager.save(state)
    return answer
