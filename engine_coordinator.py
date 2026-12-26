"""Cross-index seven-engine coordinator. Missing inputs always produce WAIT."""
from __future__ import annotations
from typing import Any, Callable

ENGINE_NAMES = (
    "market_regime", "technical", "derivatives", "news_global",
    "risk", "strategy_validation", "combined",
)

def coordinate_indices(index_contexts: dict[str, dict], evaluator: Callable[..., dict]) -> dict[str, dict]:
    """Evaluate each index independently; never share another index's options/context."""
    results = {}
    for index, context in (index_contexts or {}).items():
        if not isinstance(context, dict):
            context = {}
        missing = [name for name in ENGINE_NAMES[:-1] if context.get(name) is None]
        if missing:
            results[index] = {
                "index": index, "decision": "WAIT", "direction": "NEUTRAL",
                "paper_trade_eligible": False, "practice_only_eligible": False,
                "engine_status": {name: ("MISSING" if name in missing else "INPUT PRESENT")
                                  for name in ENGINE_NAMES},
                "missing_inputs": missing,
                "reason": "Required specialist inputs are incomplete; no combined decision is produced.",
            }
            continue
        try:
            evaluated = evaluator(index=index, **context)
            if not isinstance(evaluated, dict):
                raise TypeError("Engine evaluator did not return a dictionary.")
            results[index] = {"index": index, **evaluated}
        except Exception as exc:
            results[index] = {
                "index": index, "decision": "WAIT", "direction": "NEUTRAL",
                "paper_trade_eligible": False, "practice_only_eligible": False,
                "engine_status": {name: "ERROR" for name in ENGINE_NAMES},
                "missing_inputs": [], "reason": f"Engine evaluation failed closed: {type(exc).__name__}: {exc}",
            }
    return results
