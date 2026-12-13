import os
from contextvars import ContextVar
from time import perf_counter

_current_turn = ContextVar("insightagent_turn", default=None)
PLANNER_MODEL = os.getenv("OPENAI_PLANNER_MODEL", "gpt-6-luna")
SQL_MODEL = os.getenv("OPENAI_SQL_MODEL", "gpt-5.4-mini")
ANALYSIS_MODEL = os.getenv("OPENAI_ANALYSIS_MODEL", "gpt-5.4-mini")
RESPONSE_MODEL = os.getenv("OPENAI_RESPONSE_MODEL", "gpt-6-luna")

MODEL_PRICING_PER_MILLION = {
    "gpt-6-luna": {"input": 0.10, "cached_input": 0.01, "output": 0.50},
    "gpt-5.4-mini": {"input": 0.75, "cached_input": 0.075, "output": 4.50},
}

AGENT_MODEL_ALLOCATION = {
    "Planner": PLANNER_MODEL,
    "SQL Agent": SQL_MODEL,
    "Analysis Agent": ANALYSIS_MODEL,
    "Response Agent": RESPONSE_MODEL,
}


def start_turn():
    _current_turn.set({
        "started_at": perf_counter(),
        "input_tokens": 0,
        "output_tokens": 0,
        "api_calls": 0,
        "stages": [],
        "model_usage": {},
    })


def record_usage(response, stage, model=None):
    turn = _current_turn.get()
    if turn is None:
        return
    usage = getattr(response, "usage", None)
    if usage is None:
        return

    model_name = model or "unknown"
    input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    details = getattr(usage, "prompt_tokens_details", None)
    cached_tokens = int(getattr(details, "cached_tokens", 0) or 0) if details else 0
    cached_tokens = min(cached_tokens, input_tokens)

    turn["input_tokens"] += input_tokens
    turn["output_tokens"] += output_tokens
    turn["api_calls"] += 1
    turn["stages"].append(stage)

    entry = turn["model_usage"].setdefault(model_name, {
        "input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
        "api_calls": 0, "stages": [], "estimated_cost_usd": 0.0,
    })
    entry["input_tokens"] += input_tokens
    entry["cached_input_tokens"] += cached_tokens
    entry["output_tokens"] += output_tokens
    entry["api_calls"] += 1
    entry["stages"].append(stage)

    pricing = MODEL_PRICING_PER_MILLION.get(model_name)
    if pricing:
        uncached_tokens = input_tokens - cached_tokens
        entry["estimated_cost_usd"] += (
            uncached_tokens * pricing["input"]
            + cached_tokens * pricing.get("cached_input", pricing["input"])
            + output_tokens * pricing["output"]
        ) / 1_000_000


def finish_turn():
    turn = _current_turn.get()
    if turn is None:
        return {}

    elapsed = perf_counter() - turn["started_at"]
    model_usage = {}
    total_cost = 0.0
    for model_name, entry in turn["model_usage"].items():
        model_cost = entry["estimated_cost_usd"]
        total_cost += model_cost
        model_usage[model_name] = {**entry, "estimated_cost_usd": round(model_cost, 8)}

    result = {
        "elapsed_seconds": round(elapsed, 2),
        "input_tokens": turn["input_tokens"],
        "output_tokens": turn["output_tokens"],
        "total_tokens": turn["input_tokens"] + turn["output_tokens"],
        "api_calls": turn["api_calls"],
        "estimated_cost_usd": round(total_cost, 8),
        "model_usage": model_usage,
    }
    _current_turn.set(None)
    return result
