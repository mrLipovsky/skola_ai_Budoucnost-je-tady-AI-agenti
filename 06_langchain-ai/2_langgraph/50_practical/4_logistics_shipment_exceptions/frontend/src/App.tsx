import { useEffect, useState } from "react";
import { api, type CarrierEvent, type EventRow } from "./api";
import Graph from "./Graph";

const STATUS: Record<EventRow["status"], { label: string; tone: string }> = {
  queued: { label: "in the queue", tone: "" },
  running: { label: "a worker runs it", tone: "warn" },
  waiting: { label: "waits for ops", tone: "bad" },
  done: { label: "done", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

export default function App() {
  const [examples, setExamples] = useState<CarrierEvent[]>([]);
  const [rows, setRows] = useState<EventRow[]>([]);
  const [queue, setQueue] = useState(0);
  const [log, setLog] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(""); // the event the graph shows - the newest one sent, or a clicked card

  const note = (line: string) => setLog((old) => [line, ...old].slice(0, 6));

  const load = () =>
    Promise.all([api<{ events: EventRow[] }>("/api/events"), api<{ waiting: number }>("/api/queue")])
      .then(([e, q]) => {
        setRows(e.events);
        setQueue(q.waiting);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the workers run on their own - the page only asks for the status every 2 seconds
  useEffect(() => {
    api<{ examples: CarrierEvent[] }>("/api/examples").then((d) => setExamples(d.examples));
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  // what a carrier's system does: POST the event to our webhook
  async function send(event: CarrierEvent) {
    const start = performance.now();
    try {
      const r = await api<{ duplicate?: boolean }>("/api/webhooks/carrier", event);
      const ms = Math.round(performance.now() - start);
      note(`${event.event_id}: ${r.duplicate ? "duplicate - ignored" : "202 queued"} in ${ms} ms`);
      setSelected(event.event_id);
    } catch (e) {
      note(`${event.event_id}: ${(e as Error).message}`);
    }
    load();
  }

  async function storm() {
    const stamp = Date.now().toString(36);
    const copies = Array.from({ length: 10 }, (_, i) => ({
      ...examples[i % 2],
      event_id: `${examples[i % 2].event_id}-${stamp}-${i + 1}`,
    }));
    await Promise.all(copies.map(send));
  }

  async function decide(eventId: string, optionId: string, text: string) {
    await api(`/api/events/${eventId}/decision`, { option_id: optionId, note: text }).catch((e: Error) =>
      setError(e.message),
    );
    load();
  }

  async function reset() {
    if (!confirm("Delete every event and empty the queue?")) return;
    await api("/api/admin/reset", {});
    setLog([]);
    load();
  }

  const count = (s: EventRow["status"]) => rows.filter((r) => r.status === s).length;
  const shown = rows.find((r) => r.id === selected) ?? rows[0];

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Danube Freight <span className="sub">Exceptions desk · LangGraph + Celery</span>
        </div>
        <span className="chip">queue: {queue}</span>
        <span className="chip">running: {count("running")}</span>
        <span className="chip">waiting for ops: {count("waiting")}</span>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>Carrier webhooks</h2>
          <div className="hint" style={{ marginBottom: 10 }}>
            Plays the carriers' systems. Each button POSTs one event to <span className="mono">/api/webhooks/carrier</span>.
          </div>
          {examples.map((e) => (
            <div key={e.event_id} className="card case" style={{ marginBottom: 10, padding: 14 }}>
              <div className="case-head">
                <span className="mono strong">{e.event_id}</span>
                <span className="badge">{e.code}</span>
                <span className="dim mono">{e.shipment_id}</span>
              </div>
              <div style={{ fontSize: 13 }}>{e.text}</div>
              <button onClick={() => send(e)}>Send</button>
            </div>
          ))}
          <div className="row" style={{ flexWrap: "wrap" }}>
            <button onClick={() => examples.forEach(send)}>Send all 4</button>
            <button className="ghost" onClick={storm} title="10 new events at once: watch the queue">
              Storm: 10 more
            </button>
          </div>
          {log.map((line, i) => (
            <div key={i} className="step">
              {line}
            </div>
          ))}

          {shown && (
            <div className="card case" style={{ marginTop: 14 }}>
              <div className="kicker">The graph · {shown.id}</div>
              <Graph row={shown} />
              <div className="served">
                {STATUS[shown.status].label}
                {shown.worker && ` · ${shown.worker}`} · click an event to see its graph
              </div>
            </div>
          )}
        </section>

        <section className="queue">
          <h2>Events</h2>
          {error && <div className="error">{error}</div>}
          {rows.length === 0 && <div className="hint">No events yet. Send one on the left.</div>}
          {rows.map((r) => (
            <EventCard key={r.id} row={r} selected={r.id === shown?.id} onSelect={() => setSelected(r.id)} onDecide={decide} />
          ))}
        </section>
      </main>
    </div>
  );
}

function EventCard({
  row,
  selected,
  onSelect,
  onDecide,
}: {
  row: EventRow;
  selected: boolean;
  onSelect: () => void;
  onDecide: (id: string, option: string, note: string) => void;
}) {
  const [text, setText] = useState("");
  const status = STATUS[row.status];
  return (
    <div
      className={`card case ${row.status === "waiting" ? "attention" : ""} ${selected ? "selected" : ""}`}
      style={{ marginBottom: 12, cursor: "pointer" }}
      onClick={onSelect}
    >
      <div className="case-head">
        <span className="mono strong">{row.id}</span>
        <span className="badge">{row.code}</span>
        <span className="dim mono">{row.shipment_id}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        {row.worker ?? "no worker yet"}
        {row.status === "running" && row.next.length > 0 && ` · at step ${row.next.join(", ")}`}
      </div>
      {row.plans.map((p, i) => (
        <div key={i} className="step" title={p.reason} style={{ whiteSpace: "normal" }}>
          plan {i + 1}: <b>{p.option_id}</b> {p.problems.length === 0 ? "✓" : `✗ ${p.problems.join(" ")}`}
        </div>
      ))}
      {row.waiting && (
        <div className="confirm">
          <div className="kicker">Ops decides</div>
          <div>{row.waiting.why}</div>
          {row.waiting.options.map((o) => (
            <button key={o.id} className="ghost" style={{ textAlign: "left" }} onClick={() => onDecide(row.id, o.id, text)}>
              {o.text} · {o.eta ? `arrives ${o.eta.replace("T", " ")}` : "no delivery"} · {o.cost_eur} EUR
            </button>
          ))}
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Note for the customer (optional)" />
        </div>
      )}
      {row.outcome && (
        <div className="report">
          <b>{row.outcome.by === "agent" ? "Agent booked" : "Ops booked"}:</b> {row.outcome.booked} ·{" "}
          {row.outcome.cost_eur} EUR{row.outcome.eta && ` · arrives ${row.outcome.eta.replace("T", " ")}`}
          <div className="dim" style={{ marginTop: 6 }}>
            To the customer: {row.outcome.customer_message}
          </div>
        </div>
      )}
    </div>
  );
}
