import { useEffect, useState } from "react";
import { api, type RepairOrder, type ServiceRequest } from "./api";

const EXAMPLES = [
  "Hi, this is Jana Novakova. My Tiguan (VIN 3VV2B7AX8KM123456) has the check engine light on and my code reader shows P0420. Is it safe to drive? Can I bring it in next week? And please check if there is any recall on my car.",
  "Hello, Petr Novak here, I drive the family Tiguan (VIN 3VV2B7AX8KM123456). Since this morning the engine shakes and the check engine light flashes. My code reader shows P0301. Can I still drive it to work? When can you take it?",
];

const STATUS: Record<ServiceRequest["status"], { label: string; tone: string }> = {
  queued: { label: "Job starting", tone: "" },
  running: { label: "agent working", tone: "warn" },
  done: { label: "repair order ready", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

export default function App() {
  const [requests, setRequests] = useState<ServiceRequest[]>([]);
  const [text, setText] = useState(EXAMPLES[0]);
  const [error, setError] = useState("");
  const [runner, setRunner] = useState("");

  const load = () =>
    api<{ requests: ServiceRequest[] }>("/api/requests")
      .then((data) => {
        setRequests(data.requests);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the Job works on its own - the page only asks for the status every 2 seconds
  useEffect(() => {
    load();
    api<{ runner: string }>("/api/health").then((h) => setRunner(h.runner));
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function submit() {
    if (!text.trim()) return;
    await api("/api/requests", { text }).catch((e: Error) => setError(e.message));
    load();
  }

  async function reset() {
    if (!confirm("Delete every request?")) return;
    await api("/api/admin/reset", {});
    load();
  }

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Moravia Motors <span className="sub">Service desk</span>
        </div>
        <span className="chip">{runner === "kubernetes" ? "one Kubernetes Job per request" : "local: one process per request"}</span>
      </header>

      <main className="layout">
        <section className="queue">
          <div className="card case">
            <h2>New customer request</h2>
            <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} />
            <div className="row">
              <button onClick={submit} disabled={!text.trim()}>
                Send to the service advisor
              </button>
              {EXAMPLES.map((example, i) => (
                <button key={i} className="ghost" onClick={() => setText(example)}>
                  example {i + 1}
                </button>
              ))}
            </div>
          </div>
          {error && <div className="error">{error}</div>}
          {requests.map((r) => (
            <RequestCard key={r.id} item={r} />
          ))}
        </section>

        <aside className="ops card">
          <h2>How it runs</h2>
          <ol className="flow">
            <li>This page sends the request to the backend.</li>
            <li>
              The backend starts a <b>Job</b>. The Job runs the agent once.
            </li>
            <li>
              The agent sends its <code>RepairOrder</code> back and exits.
            </li>
            <li>This page asks for the status every 2 s.</li>
          </ol>
          <p className="dim">No web request waits for the model. A failed pod is retried by the Job (backoffLimit 2).</p>
          <button className="ghost danger" onClick={reset}>
            Reset demo data
          </button>
        </aside>
      </main>
    </div>
  );
}

function RequestCard({ item }: { item: ServiceRequest }) {
  const status = STATUS[item.status] ?? { label: item.status, tone: "" };
  return (
    <article className="card case">
      <div className="case-head">
        <span className="mono strong">{item.id}</span>
        <span className="dim">{item.created.slice(11, 19)}</span>
        {item.job && <span className="mono dim">{item.job}</span>}
        {!!item.failed_pods && <span className="badge bad">{item.failed_pods} failed pod(s)</span>}
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="dim">{item.text}</div>
      {item.result && <Order order={item.result} />}
    </article>
  );
}

function Order({ order }: { order: RepairOrder }) {
  return (
    <div className="report">
      <div className="case-head">
        <b>{order.vehicle}</b>
        <span className="mono">{order.appointment_id}</span>
        <span className="dim">· slot {order.appointment_slot}</span>
      </div>
      <ul>
        {order.concerns.map((c) => (
          <li key={c.code}>
            <span className="mono">{c.code}</span> {c.meaning} · {c.severity}{" "}
            <span className={`badge ${c.safe_to_drive ? "ok" : "bad"}`}>{c.safe_to_drive ? "safe to drive" : "do not drive"}</span>
          </li>
        ))}
      </ul>
      <div>
        <b>open recalls:</b> <span className="mono">{order.open_recalls.join(", ") || "none"}</span> · <b>estimate:</b>{" "}
        {order.estimate_eur}
      </div>
      <div className="bubble agent">{order.reply_to_customer}</div>
    </div>
  );
}
