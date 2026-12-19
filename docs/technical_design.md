# InsightAgent: Architecture and Technical Design

## 1. Purpose

InsightAgent is a conversational AI business analyst prototype designed to help business leaders ask questions about business performance in natural language and receive evidence based answers.

The public demonstration uses the Brazilian e commerce dataset published by Olist. The application combines a Streamlit interface, a Python agent workflow, OpenAI language models and a read only DuckDB database.

The design focuses on four outcomes:

- Reduce the manual effort involved in translating business questions into data queries.
- Keep analytical answers grounded in retrieved database evidence.
- Support contextual follow up questions within a conversation.
- Make model usage, latency and estimated API cost observable.

## 2. High level architecture

```text
Business user
    |
    v
Streamlit application
    |
    v
Agent orchestration
    |
    +--> Planner
    |
    +--> SQL Agent ------> DuckDB (read only)
    |                         |
    |<------------------------+
    |
    +--> Analysis Agent
    |
    +--> Response Agent
    |
    v
Business answer and optional trend chart

Telemetry is collected across model calls during each user turn.
Conversation state is maintained in the application process.
```

The workflow is coordinated in Python by `src/agent/agent.py`. The components are separate modules with focused responsibilities. The current implementation is a bounded sequential workflow rather than an autonomous, open ended agent loop.

## 3. Agent responsibilities

### Planner

The Planner classifies the latest message and selects the required actions. It can route a request to database retrieval, analysis, visualization intent or an answer supported by conversation context.

It receives recent conversation history and any pending suggested investigation. It is instructed to wait for explicit user approval before executing a suggested next investigation.

### SQL Agent

The SQL Agent generates a single DuckDB query using the schema and metric definitions supplied in its prompt.

The query layer accepts only one read only `SELECT` or `WITH` statement. It opens DuckDB in read only mode and rejects multiple statements.

If the first query fails, the orchestration makes one bounded repair attempt. The SQL repair component receives the original question, failed SQL and database error, and is instructed to preserve the intended analysis.

### Analysis Agent

The Analysis Agent interprets the query results against the business question. Its instructions emphasise comparable periods, consistent metric definitions, evidence based findings and the distinction between observed relationships and proven causes.

It can suggest at most one useful next investigation. That suggestion is stored as pending conversation context and is only run after explicit user approval.

### Response Agent

The Response Agent turns the evidence and analysis context into a concise business facing answer. Its response instructions prioritise the main takeaway, scannable findings, clear caveats and recommendations whose expected impact is supported by the supplied evidence.

## 4. Conversation handling

The application assigns a conversation identifier and stores messages and context in an in memory `ConversationManager`.

The orchestration formats a bounded recent history for model context. It uses the latest eight messages and caps the formatted history length. Query results passed to the language model are compacted to at most 100 rows, with a notice when additional rows exist.

A suggested investigation is stored as pending context. A later explicit approval triggers that investigation. A different question clears the stale suggestion so the conversation can change direction.

The current session manager is process local. Conversation state is not a persistent cross session store.

## 5. Data access and analytical controls

The application uses DuckDB for analytical queries against the curated Olist dataset.

Key controls in the current implementation include:

- Read only database connections.
- Only one `SELECT` or `WITH` statement per query.
- Rejection of multiple SQL statements.
- Explicit table and column guidance in the SQL generation prompt.
- Metric definitions for revenue, order volume, average order value and customer counts.
- Distinct counting guidance to avoid inflated order and customer counts after joins.
- Comparison rules for periods with unequal numbers of months.
- One bounded SQL repair attempt after a query error.

The SQL prompt and analysis prompt also encode domain specific rules for category contribution, customer cohorts and trend interpretation. These rules are intended to reduce common analytical errors such as comparing unequal period totals or treating distinct customers as new customers.

## 6. Model allocation and cost observability

Model selection is configurable through environment variables.

| Component | Configuration variable | Current default |
|---|---|---|
| Planner | `OPENAI_PLANNER_MODEL` | `gpt-6-luna` |
| SQL Agent | `OPENAI_SQL_MODEL` | `gpt-5.4-mini` |
| Analysis Agent | `OPENAI_ANALYSIS_MODEL` | `gpt-5.4-mini` |
| Response Agent | `OPENAI_RESPONSE_MODEL` | `gpt-6-luna` |

The allocation uses different model configurations for planning and response generation versus SQL generation and evidence analysis. This is a configurable design choice that can be evaluated against answer quality, latency and cost.

The telemetry module records available token usage, API call counts, elapsed processing time and estimated cost by model. Cost is calculated from the configured per token rates, including cached input when usage details are available. These are application estimates and may differ from provider billing.

## 7. Application and hosting

The user interface is implemented in Streamlit. It manages the conversation experience, renders assistant responses, displays trend charts when requested and presents a session performance summary.

The hosted demo can obtain its DuckDB database from a private Hugging Face dataset repository when the database file is not present locally. Access credentials and model configuration are supplied through environment variables or hosting secrets.

Sensitive credentials and the private database are intentionally kept outside the public Git repository. The repository includes an example environment configuration for local setup.

## 8. Design choices and tradeoffs

| Design choice | Rationale | Current tradeoff |
|---|---|---|
| Focused agent components | Separates planning, retrieval, analysis and communication responsibilities | Adds model calls and orchestration complexity |
| Bounded sequential workflow | Makes the execution path easier to inspect and control | Less flexible than a fully dynamic agent graph |
| DuckDB read only access | Provides local analytical querying while limiting write risk | Limited to the curated dataset and single database |
| One SQL repair attempt | Recovers from some query syntax or binding errors without unbounded retries | Some failures still require a revised question or query strategy |
| Explicit approval for follow up investigation | Keeps the user in control of additional analysis | Requires an extra interaction for deeper investigation |
| Configurable model allocation | Allows cost and capability tradeoffs by task | Requires ongoing evaluation as models and pricing change |
| In memory conversation state | Keeps the prototype simple to deploy | Sessions are not durable across process restarts |

## 9. Evaluation and operational considerations

The application exposes a session summary with questions answered, API calls, token usage, elapsed processing time and estimated API cost. These metrics help assess the runtime profile of a demonstration session.

They do not, by themselves, establish analytical accuracy or production readiness. A broader evaluation should include:

- A versioned set of business questions with expected query results.
- SQL execution success and metric correctness.
- Evidence consistency between query results and generated explanations.
- Follow up resolution and conversation context retention.
- Recommendation relevance and factual support.
- Latency and estimated cost across repeated runs.
- Failure handling for missing data, invalid questions and model errors.

Before using the system with additional datasets or business users, schema grounding, access controls, data privacy, observability, concurrency, persistent session storage and systematic evaluation should be reviewed for that deployment context.

## 10. Key implementation references

- `app.py`: Streamlit application, configuration, database download, chart rendering and session metrics.
- `src/agent/agent.py`: Main orchestration flow.
- `src/agent/planner.py`: Planning prompt and model call.
- `src/agent/sql_agent.py`: SQL generation and bounded repair.
- `src/agent/analysis_agent.py`: Evidence analysis and next investigation suggestion.
- `src/agent/response_agent.py`: Business facing response generation.
- `src/conversation/manager.py`: In memory conversation state management.
- `src/tools/database_tools.py`: Read only DuckDB query execution and statement checks.
- `src/telemetry.py`: Token, API call, timing and estimated cost instrumentation.
