from src.agent.planner import create_plan
from src.agent.sql_agent import generate_sql
from src.agent.analysis_agent import analyze_data
from src.agent.response_agent import generate_response
from src.tools.database_tools import query_database
from src.conversation.manager import ConversationManager


conversation_manager = ConversationManager()
MAX_INVESTIGATION_ROUNDS = 3


def _format_history(messages):
    return "\n".join(
        f"{message['role']}: {message['content']}"
        for message in messages
    )


def run_agent(conversation_id: str, user_message: str) -> str:
    """Run one conversational turn and retain context and evidence."""
    if not user_message or not user_message.strip():
        raise ValueError("Please enter a business question.")

    state = conversation_manager.get_or_create(conversation_id)
    history = _format_history(state.messages)
    state.messages.append({"role": "user", "content": user_message.strip()})

    plan = create_plan(question=user_message.strip(), conversation_history=history)
    steps = plan.get("steps", [])
    all_results, all_findings, investigation_log = [], [], []

    if "query_database" in steps or plan.get("requires_database", False):
        current_question = user_message.strip()
        should_analyze = "analyze_data" in steps or plan.get("requires_analysis", False)
        rounds = MAX_INVESTIGATION_ROUNDS if should_analyze else 1

        for _ in range(rounds):
            sql = generate_sql(question=current_question, conversation_history=history)
            results = query_database(sql)
            all_results.extend(results)
            investigation_log.append({"question": current_question, "sql": sql, "results": results})

            if not should_analyze:
                break

            analysis = analyze_data(
                question=user_message.strip(),
                query_results=results,
                conversation_history=history + "\nInvestigation history:\n" + str(investigation_log),
                previous_findings=all_findings,
            )
            all_findings.extend(analysis.get("findings", []))
            next_question = analysis.get("next_question")
            if analysis.get("assessment") == "sufficient" or not analysis.get("investigation_needed", False) or not next_question:
                break
            current_question = next_question

    response_context = history
    if investigation_log:
        response_context += "\nInvestigation history:\n" + str(investigation_log)
    if all_findings:
        response_context += "\nConsolidated findings:\n" + str(all_findings)

    answer = generate_response(
        question=user_message.strip(),
        results=all_results,
        conversation_history=response_context,
    )

    # Keep the latest evidence available to the presentation layer.
    state.context["last_results"] = all_results
    state.context["last_question"] = user_message.strip()
    state.context["last_plan"] = plan
    state.messages.append({"role": "assistant", "content": answer})
    conversation_manager.save(state)
    return answer
