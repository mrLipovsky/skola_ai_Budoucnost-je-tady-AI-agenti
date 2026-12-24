"""Knowing what the agent cost and how long it took.

The gateway already logs spend per request, and that is the right place for
billing. What it cannot tell you is which CONVERSATION a request belonged to -
it sees HTTP calls, not threads. This middleware closes that gap, because the
question an operator actually asks is "why did thread abc cost $4" and not
"what did request 91827 cost".
"""

import time
from collections import defaultdict

from langchain.agents.middleware import AgentMiddleware
from langgraph.config import get_config


def _current_thread_id() -> str:
    """Which conversation is this model call part of?

    >> `request.runtime` DOES NOT CARRY THE CONFIG, which is the obvious first
    >> guess and the reason the first version of this file recorded every call
    >> under "unknown" and reported an empty usage block for every thread. The
    >> Runtime object exposes context, store and streaming - not the
    >> RunnableConfig.
    >>
    >> `get_config()` reads it from the contextvar LangGraph sets around the
    >> running step, which is the supported way to reach it from inside a node
    >> or middleware. It raises outside a graph run, hence the guard.
    """
    try:
        config = get_config()
    except RuntimeError:
        return "unknown"
    return (config.get("configurable") or {}).get("thread_id", "unknown")


class UsageTracker(AgentMiddleware):
    """Accumulate tokens, latency and model-call count per thread.

    In-process and therefore lost on restart, which is fine for a lesson and
    not fine for a service - the real version writes these to the same place
    as your other metrics. What matters here is WHERE the numbers come from:
    `wrap_model_call` sees every model call the agent makes, including the
    ones inside a retry, which is exactly the number that surprises people
    when the bill arrives.
    """

    name = "usage_tracker"

    def __init__(self) -> None:
        super().__init__()
        self.by_thread: dict[str, dict] = defaultdict(
            lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
        )

    def _record(self, request, response, elapsed: float) -> None:
        stats = self.by_thread[_current_thread_id()]
        stats["calls"] += 1
        stats["seconds"] += elapsed

        message = getattr(response, "result", None)
        # response.result is a list of messages; usage lives on the AIMessage.
        messages = message if isinstance(message, list) else [message]
        for msg in messages:
            usage = getattr(msg, "usage_metadata", None)
            if usage:
                stats["input_tokens"] += usage.get("input_tokens", 0)
                stats["output_tokens"] += usage.get("output_tokens", 0)

    def wrap_model_call(self, request, handler):
        started = time.monotonic()
        response = handler(request)
        self._record(request, response, time.monotonic() - started)
        return response

    async def awrap_model_call(self, request, handler):
        started = time.monotonic()
        response = await handler(request)
        self._record(request, response, time.monotonic() - started)
        return response

    def snapshot(self, thread_id: str) -> dict:
        return dict(self.by_thread.get(thread_id, {}))
