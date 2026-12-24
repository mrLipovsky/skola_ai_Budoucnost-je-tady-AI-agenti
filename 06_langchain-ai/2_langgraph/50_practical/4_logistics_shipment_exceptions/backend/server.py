"""The exceptions desk's web server: the carriers' webhook and the API for the ops UI.

No model is called here. A carrier event goes into the database and into the
Redis queue, and the carrier gets "202 Accepted" in milliseconds. The workers
(worker.py) run the graph later. The UI asks for the status every 2 seconds.

    uv run server.py    # http://localhost:8104 - needs Redis (see the README)

    POST /api/webhooks/carrier   {"event_id", "shipment_id", "code", "text", "received"} -> 202, queued
    GET  /api/events                                  -> the events, with each plan the graph tried
    POST /api/events/{id}/decision {"option_id", "note"} -> ops decides an escalated event
    GET  /api/queue                                   -> how many events wait in Redis
    GET  /api/examples                                -> the 4 demo events
"""

import os
import socket

import redis
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import events
import rules
import worker
from checkpointer import get_checkpointer
from graph import build_graph

POD = socket.gethostname()
queue = redis.Redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
graph = build_graph(get_checkpointer())  # only to READ the runs - the workers run them
events.init()

app = FastAPI(title="Danube Freight - exceptions desk")


class CarrierEvent(BaseModel):
    event_id: str
    shipment_id: str
    code: str
    text: str
    received: str


class Decision(BaseModel):
    option_id: str
    note: str = ""


@app.post("/api/webhooks/carrier", status_code=202)
def carrier_webhook(event: CarrierEvent):
    if event.shipment_id not in rules.SHIPMENTS:
        raise HTTPException(422, f"Unknown shipment {event.shipment_id}.")
    if not events.add(event.model_dump()):  # carriers send the same event again - one run is enough
        return JSONResponse({"event_id": event.event_id, "duplicate": True}, status_code=200)
    worker.process.delay(event.event_id)  # into Redis - a worker picks it up
    return {"event_id": event.event_id, "queued": True, "served_by": POD}


@app.get("/api/events")
def list_events():
    rows = []
    for row in events.latest():
        config = {"configurable": {"thread_id": row["id"]}}
        state = graph.get_state(config)
        values = state.values
        # each saved checkpoint names the step that came next: oldest first, that is the path the run took
        history = [s.next for s in reversed(list(graph.get_state_history(config)))]
        rows.append(row | {
            "steps": [node for nxt in history[:-1] for node in nxt if node != "__start__"],  # finished steps, in order
            "next": list(state.next),  # the step the run stands at - "plan" while the model thinks
            "plans": values.get("plans", []),
            "waiting": state.interrupts[0].value if state.interrupts else None,
            "escalate": values.get("escalate"),
        })
    return {"events": rows, "served_by": POD}


@app.post("/api/events/{event_id}/decision", status_code=202)
def decide(event_id: str, body: Decision):
    state = graph.get_state({"configurable": {"thread_id": event_id}})
    if not state.interrupts:
        raise HTTPException(409, "This event does not wait for ops.")
    if body.option_id not in [o["id"] for o in state.interrupts[0].value["options"]]:
        raise HTTPException(400, f"'{body.option_id}' is not an option of this event.")
    events.update(event_id, status="queued")
    worker.resume.delay(event_id, body.model_dump())  # a worker goes on from the interrupt
    return {"event_id": event_id, "queued": True}


@app.get("/api/queue")
def queue_length():
    return {"waiting": queue.llen("celery"), "served_by": POD}  # "celery" = Celery's default queue in Redis


@app.get("/api/examples")
def examples():
    return {"examples": rules.EXAMPLES, "shipments": rules.SHIPMENTS}


@app.post("/api/admin/reset")
def reset():
    queue.delete("celery")
    for event_id in events.clear():
        graph.checkpointer.delete_thread(event_id)
    return {"reset": True}


@app.get("/api/health")
def health():
    queue.ping()  # fails if Redis is gone
    events.latest(1)  # fails if the database is gone
    return {"status": "ok", "served_by": POD}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8104)))
