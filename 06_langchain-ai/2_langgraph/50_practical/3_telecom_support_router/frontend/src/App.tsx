import { useEffect, useRef, useState } from "react";
import { type Action, type ChatEvent, type ChatMessage, type Customer, TEAM, getJson, logIn, send } from "./api";
import Graph, { type Run } from "./Graph";
import Staff from "./Staff";

// one line in the chat: a message, or a step the customer would not see in a real app
type Line =
  | { kind: "customer"; text: string }
  | { kind: "agent"; department: string; text: string; servedBy?: string; withdrawn?: boolean }
  | { kind: "step"; text: string }
  | { kind: "error"; text: string };

const TEAM_NODES = ["billing", "tech", "sales"]; // after one of them, a new check runs
const POLL_MS = 3000; // while a person must answer: ask for new messages this often

type History = { messages: ChatMessage[]; waiting: boolean };

const toLines = (messages: ChatMessage[]): Line[] =>
  messages.map((m) =>
    m.role === "customer" ? { kind: "customer", text: m.text } : { kind: "agent", department: m.role, text: m.text });

// two views: the customer's chat, and the staff inbox (#staff - open it in a second window)
const viewFromHash = () => (location.hash === "#staff" ? "staff" : "customer");

export default function App() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [demo, setDemo] = useState<string[]>([]);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [actions, setActions] = useState<Action[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<Run | null>(null); // the graph for the newest message
  const [waiting, setWaiting] = useState(false); // the staff node waits for a person
  const [view, setView] = useState(viewFromHash);
  const [inboxCount, setInboxCount] = useState(0);
  const bottom = useRef<HTMLDivElement>(null);

  const add = (line: Line) => setLines((old) => [...old, line]);
  const loadCrm = () => getJson<{ actions: Action[] }>("/api/crm").then((d) => setActions(d.actions));

  useEffect(() => {
    getJson<{ customers: Customer[]; demo: string[] }>("/api/customers").then((d) => {
      setCustomers(d.customers);
      setDemo(d.demo);
    });
    loadCrm();
    const onHash = () => setView(viewFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // the staff inbox count in the header - also while the customer view is open
  useEffect(() => {
    const count = () =>
      getJson<{ asks: { waiting: boolean }[] }>("/api/staff/inbox")
        .then((d) => setInboxCount(d.asks.filter((a) => a.waiting).length))
        .catch(() => {});
    count();
    const timer = setInterval(count, POLL_MS);
    return () => clearInterval(timer);
  }, []);

  // a person answers from another browser: ask for the chat until the answer is there
  useEffect(() => {
    if (!waiting || !customer || view !== "customer") return;
    const timer = setInterval(async () => {
      const history = await getJson<History>("/api/chat").catch(() => null);
      if (!history || history.waiting) return;
      setWaiting(false);
      setLines(toLines(history.messages)); // the steps of the last turns are not saved - only the messages
      setRun((r) => r && { ...r, waiting: false, steps: [...r.steps, "staff"] });
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, customer, view]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" }); // no return: new Chrome returns a Promise here
  }, [lines]);

  // the chat lives in the checkpoint store - after a reload, or on another pod, it is still there
  async function login(c: Customer) {
    logIn(c.id);
    setCustomer(c);
    setRun(null);
    const history = await getJson<History>("/api/chat");
    setLines(toLines(history.messages));
    setWaiting(history.waiting);
  }

  function show(next: "customer" | "staff") {
    location.hash = next === "staff" ? "staff" : "";
    if (next === "customer" && customer) login(customer); // the person may have answered meanwhile
  }

  function onEvent(e: ChatEvent) {
    if (e.type === "node")
      setRun((r) => r && { ...r, steps: [...r.steps, e.node], retry: TEAM_NODES.includes(e.node) ? false : r.retry });
    if (e.type === "route") setRun((r) => r && { ...r, department: e.department });
    if (e.type === "check") setRun((r) => r && { ...r, retry: true });
    if (e.type === "error") setRun((r) => r && { ...r, failed: true });
    if (e.type === "waiting") setRun((r) => r && { ...r, waiting: true });
    if (e.type === "waiting") setWaiting(true);
    if (e.type === "waiting") add({ kind: "step", text: `staff: waits for a person (ticket ${e.ticket}) - open the staff inbox` });
    if (e.type === "route")
      add({ kind: "step", text: e.direct ? `→ ${e.department} (${e.reason} - no router)` : `router → ${e.department} (${e.reason})` });
    if (e.type === "tool") add({ kind: "step", text: `${e.department}.${e.name}(${JSON.stringify(e.args)})` });
    if (e.type === "tool_result") add({ kind: "step", text: `  ← ${e.text.slice(0, 140)}` });
    if (e.type === "reply") add({ kind: "agent", department: e.department, text: e.text, servedBy: e.served_by });
    if (e.type === "error") add({ kind: "error", text: e.text });
    if (e.type === "check") {
      // strike the last answer through: in a real app the customer never sees it - here we show the check work
      setLines((old) => {
        const i = old.map((l) => l.kind).lastIndexOf("agent");
        return [...old.map((l, j) => (j === i ? { ...l, withdrawn: true } : l)), { kind: "step", text: `check: ${e.text}` }];
      });
    }
  }

  async function submit(message: string) {
    if (!message.trim() || busy) return; // one message at a time: two at once would race on one chat
    setText("");
    setBusy(true);
    add({ kind: "customer", text: message });
    setWaiting(false);
    setRun({ steps: [], department: null, retry: false, failed: false, waiting: false });
    await send(message, onEvent);
    setBusy(false);
    loadCrm();
  }

  async function newChat() {
    await getJson("/api/chat/new", "POST");
    setLines([]);
    setRun(null);
    setWaiting(false);
  }

  async function reset() {
    if (!confirm("Delete every chat and every CRM entry?")) return;
    await getJson("/api/admin/reset", "POST");
    setLines([]);
    setRun(null);
    setWaiting(false);
    loadCrm();
  }

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Snezka Mobile <span className="sub">Support · LangGraph router</span>
        </div>
        <nav className="tabs">
          <button className={view === "customer" ? "tab on" : "tab"} onClick={() => show("customer")}>
            Customer chat
          </button>
          <button className={view === "staff" ? "tab on" : "tab"} onClick={() => show("staff")}>
            Staff inbox{inboxCount > 0 && <span className="count">{inboxCount}</span>}
          </button>
        </nav>
        <select value={customer?.id ?? ""} disabled={view === "staff"} onChange={(e) => login(customers.find((c) => c.id === e.target.value)!)}>
          <option value="" disabled>
            Log in as …
          </option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.id})
            </option>
          ))}
        </select>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      {view === "staff" ? (
        <Staff onCount={setInboxCount} />
      ) : (
      <main className="layout">
        <section className="card chat">
          {!customer ? (
            <div className="start hint">
              Log in as a customer (top right). Jana has a high bill and no data in Brno. Eva's data stopped
              yesterday. Pavel pays for more than he uses.
            </div>
          ) : (
            <>
              <div className="row" style={{ marginBottom: 10 }}>
                <span className="strong">{customer.name}</span>
                <span className="dim">
                  {customer.plan} · {customer.postcode}
                </span>
                <button className="ghost" style={{ marginLeft: "auto" }} onClick={newChat} disabled={busy}>
                  New chat
                </button>
              </div>
              <div className="messages">
                {lines.map((line, i) => <ChatLine key={i} line={line} />)}
                {busy && <div className="step">…</div>}
                {!busy && waiting && <div className="step">… a colleague will answer here</div>}
                <div ref={bottom} />
              </div>
              {customer.id === "C-1001" && (
                <div className="suggestions">
                  {demo.map((s) => (
                    <button key={s} className="suggestion" title={s} onClick={() => submit(s)} disabled={busy}>
                      {s}
                    </button>
                  ))}
                </div>
              )}
              <form className="composer" onSubmit={(e) => (e.preventDefault(), submit(text))}>
                <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a message" />
                <button disabled={busy || !text.trim()}>Send</button>
              </form>
            </>
          )}
        </section>

        <aside className="ops">
          {run && (
            <div className="card case" style={{ marginBottom: 14 }}>
              <div className="kicker">The graph · this message</div>
              <Graph run={run} busy={busy} />
              <div className="served">
                {busy ? "running ..." : run.failed ? "stopped - see the error" : run.waiting ? "waits for a person" : "finished"}
              </div>
            </div>
          )}
          <h2>What the agents did</h2>
          <div className="hint" style={{ marginBottom: 10 }}>
            The CRM: every credit, line reset, plan change and ticket. The limits are code, not the prompt.
          </div>
          {actions.length === 0 && <div className="hint">Nothing yet.</div>}
          {actions.map((a) => (
            <div key={a.id} className="card case" style={{ marginBottom: 10, padding: 14 }}>
              <div className="case-head">
                <span className="mono strong">{a.id}</span>
                <span className={`badge ${a.kind === "ticket" ? "warn" : "ok"}`}>{a.kind}</span>
              </div>
              <div className="dim mono" style={{ fontSize: 12 }}>
                {a.customer_id} · {a.created.slice(11, 19)}
              </div>
              <div style={{ fontSize: 13 }}>
                {Object.entries(a.data).map(([k, v]) => `${k}: ${v}`).join(" · ")}
              </div>
            </div>
          ))}
        </aside>
      </main>
      )}
    </div>
  );
}

function ChatLine({ line }: { line: Line }) {
  if (line.kind === "customer") return <div className="bubble user">{line.text}</div>;
  if (line.kind === "step") return <div className="step">{line.text}</div>;
  if (line.kind === "error") return <div className="error">{line.text}</div>;
  return (
    <>
      <div className="served">
        {TEAM[line.department] ?? line.department}
        {line.servedBy && ` · answered by pod ${line.servedBy}`}
      </div>
      <div className="bubble agent" style={line.withdrawn ? { textDecoration: "line-through", opacity: 0.5 } : undefined}>
        {line.text}
      </div>
    </>
  );
}
