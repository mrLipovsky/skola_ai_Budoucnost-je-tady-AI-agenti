"""The queue worker: takes carrier events from Redis and runs the graph for each.

    uv run celery -A worker worker --pool threads --concurrency 2 --loglevel info

The web server only puts a message into Redis and answers the carrier at once.
The workers take the messages at their own pace - the model server never gets
more than (workers x concurrency) calls at the same time, even when a storm
brings 500 events in a minute. More work: more worker pods, nothing else.

At least once, never lost:
- acks_late: Redis deletes a message only AFTER the task finished. A worker
  that dies in the middle leaves it there, and Redis gives it to another
  worker after the visibility timeout.
- so a task can run twice. It is safe: the graph saves each step under
  thread_id = event_id, and a second run goes on from the last saved step -
  or does nothing if the event is done or waits for ops.
"""

import json
import os
import threading

from celery import Celery
from celery.utils.log import get_task_logger
from langgraph.types import Command

import events
from checkpointer import get_checkpointer
from graph import build_graph

app = Celery("logistics", broker=os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
app.conf.update(
    task_acks_late=True,  # the message stays in Redis until the task is done
    worker_prefetch_multiplier=1,  # take one message per thread, not 4 - a slow model call holds no extra events
    task_ignore_result=True,  # the result is in the checkpoint store, not in Redis
    # an unacked message comes back after this many seconds. It MUST be longer than the
    # longest task (3 plans x 60 s x 2 tries, see graph.py), or two workers run one event
    broker_transport_options={"visibility_timeout": int(os.environ.get("VISIBILITY_TIMEOUT", 600))},
    broker_connection_retry_on_startup=True,
)
_graph = None
_lock = threading.Lock()
log = get_task_logger(__name__)  # each node in the worker's log: kubectl -n logistics logs -f deploy/worker


def graph():
    global _graph
    with _lock:  # the first tasks start in parallel threads - build it once
        if _graph is None:
            events.init()
            _graph = build_graph(get_checkpointer())
    return _graph


def run(event_id: str, payload, config: dict) -> None:
    # sync: each step is saved BEFORE the next one starts - a killed worker loses no step
    for update in graph().stream(payload, config, stream_mode="updates", durability="sync"):
        for node, output in update.items():
            log.info("%s %s %s", event_id, node, json.dumps(output, ensure_ascii=False, default=str)[:300])


def finish(event_id: str, config: dict, worker: str) -> None:
    state = graph().get_state(config)
    if state.interrupts:
        events.update(event_id, status="waiting", worker=worker)
    else:
        events.update(event_id, status="done", worker=worker, outcome=state.values["outcome"])


# a model timeout or a database blip: try again in 10, 20 s - from the last saved step
@app.task(bind=True, autoretry_for=(Exception,), max_retries=2, retry_backoff=10)
def process(self, event_id: str) -> None:
    config = {"configurable": {"thread_id": event_id}}
    state = graph().get_state(config)
    if state.interrupts or (state.values and not state.next):
        # waits for ops, or done - a duplicate delivery. Or a retry after finish() failed:
        # the run is saved, but the row still says "running" - write it again
        if events.get(event_id)["status"] == "running":
            finish(event_id, config, self.request.hostname)
        return
    # the worker's name: celery@<pod> in Kubernetes - the UI shows who ran the event
    events.update(event_id, status="running", worker=self.request.hostname)
    # no saved steps = a new event. Saved steps = a worker died here: None means "go on"
    payload = None if state.next else {"event": events.get(event_id)}
    run(event_id, payload, config)
    finish(event_id, config, self.request.hostname)


@app.task(bind=True, autoretry_for=(Exception,), max_retries=2, retry_backoff=10)
def resume(self, event_id: str, decision: dict) -> None:
    config = {"configurable": {"thread_id": event_id}}
    state = graph().get_state(config)
    if not state.interrupts:
        # decided already - a double click, or a second delivery. Or a retry after finish() failed
        if not state.next and events.get(event_id)["status"] == "running":
            finish(event_id, config, self.request.hostname)
        return
    events.update(event_id, status="running", worker=self.request.hostname)
    log.info("%s ops decided: %s", event_id, json.dumps(decision, ensure_ascii=False))
    run(event_id, Command(resume=decision), config)
    finish(event_id, config, self.request.hostname)
