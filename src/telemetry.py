import os
from contextvars import ContextVar
from time import perf_counter

_current_turn = ContextVar("insightagent_turn", default=None)
MODEL_NAME = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")

MODEL_PRICING_PER_MILLION = {
    "gpt-5.4-mini": {"input": 0.75, "output": 4.50},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
}


def start_turn():
    _current_turn.set({
        "started_at": perf_counter(),
        "input_tokens": 0,
        "output_tokens": 0,
        "api_calls": 0,
        "stages": [],
    })


def record_usage(response, stage, model=None):
    turn = _current_turn.get()
    if turn is None:
        return
    usage = getattr(response, "usage", None)
    if usage is None:
        return
    input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    turn["input_tokens"] += input_tokens
    turn["output_tokens"] += output_tokens
    turn["api_calls"] += 1
    turn["stages"].append(stage)


def finish_turn():
    turn = _current_turn.get()
    if turn is None:
        return {}
    elapsed = perf_counter() - turn["started_at"]
    pricing = MODEL_PRICING_PER_MILLION[MODEL_NAME]
    cost = (
        turn["input_tokens"] * pricing["input"]
        + turn["output_tokens"] * pricing["output"]
    ) / 1_000_000
    result = {
        "model": MODEL_NAME,
        "elapsed_seconds": round(elapsed, 2),
        "input_tokens": turn["input_tokens"],
        "output_tokens": turn["output_tokens"],
        "total_tokens": turn["input_tokens"] + turn["output_tokens"],
        "api_calls": turn["api_calls"],
        "estimated_cost_usd": round(cost, 8),
    }
    _current_turn.set(None)
    return result
