import { useEffect, useRef, useState } from "react";
import { type Ask, type StaffChat, TEAM, getJson } from "./api";

// The staff inbox: the people behind the "human" hand-over.
// Each chat here is a run that stopped at interrupt() in the staff node - saved in the
// checkpoint store, no pod waits for it. A reply resumes it with Command(resume=...).
// The customer's browser asks for new messages every few seconds and shows the reply.

const POLL_MS = 3000;

export default function Staff({ onCount }: { onCount: (waiting: number) => void }) {
  const [asks, setAsks] = useState<Ask[]>([]);
  const [open, setOpen] = useState<string | null>(null); // the customer_id of the open chat
  const [chat, setChat] = useState<StaffChat | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const bottom = useRef<HTMLDivElement>(null);

  async function load() {
    const d = await getJson<{ asks: Ask[] }>("/api/staff/inbox");
    setAsks(d.asks);
    onCount(d.asks.filter((a) => a.waiting).length);
    if (open) setChat(await getJson<StaffChat>(`/api/staff/chats/${open}`));
  }

  useEffect(() => {
    load();
    const timer = setInterval(() => load().catch(() => {}), POLL_MS); // a failed poll: try again next time
    return () => clearInterval(timer);
  }, [open]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat?.messages.length]);

  async function reply(close: boolean) {
    if (!open || !text.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      setChat(await getJson<StaffChat>(`/api/staff/chats/${open}/reply`, "POST", { text, close }));
      setText("");
      await load();
    } catch (e) {
      setError(String(e)); // 409: the chat does not wait - the customer wrote again, or another colleague answered
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="layout">
      <section className="card chat">
        {!chat ? (
          <div className="start hint">
            {asks.length
              ? "Open a chat on the right."
              : 'No hand-overs. Log in as a customer and write "I want to talk to a person".'}
          </div>
        ) : (
          <>
            <div className="row" style={{ marginBottom: 10 }}>
              <span className="strong">{chat.name}</span>
              <span className="dim">
                {chat.customer_id} · {chat.plan} · {chat.postcode}
              </span>
              {chat.ticket && <span className="chip" style={{ marginLeft: "auto" }}>{chat.ticket}</span>}
            </div>
            {chat.reason && <div className="hint" style={{ marginBottom: 10, fontSize: 14 }}>Router: {chat.reason}</div>}
            <div className="messages">
              {chat.messages.map((m, i) => (
                <StaffLine key={i} role={m.role} text={m.text} />
              ))}
              <div ref={bottom} />
            </div>
            {chat.waiting ? (
              <>
                <div className="hint" style={{ margin: "10px 0 8px", fontSize: 13 }}>
                  The customer waits for you. <b>Send</b> keeps the chat with you. <b>Send and close</b> gives it back
                  to the agents.
                </div>
                {error && <div className="error" style={{ marginBottom: 8 }}>{error}</div>}
                <form className="composer" onSubmit={(e) => (e.preventDefault(), reply(false))}>
                  <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Answer the customer" />
                  <button disabled={busy || !text.trim()}>Send</button>
                  <button type="button" className="ghost" disabled={busy || !text.trim()} onClick={() => reply(true)}>
                    Send and close
                  </button>
                </form>
              </>
            ) : (
              <div className="hint" style={{ marginTop: 10 }}>
                {chat.with_person ? "You answered. Now the customer is next." : "Closed: the agents answer this chat again."}
              </div>
            )}
          </>
        )}
      </section>

      <aside className="ops">
        <h2>Staff inbox</h2>
        <div className="hint" style={{ marginBottom: 10 }}>
          Chats that the router gave to a person. Each one is a run that waits at <span className="mono">interrupt()</span>.
        </div>
        {asks.length === 0 && <div className="hint">Nothing yet.</div>}
        {asks.map((a) => (
          <button
            key={a.customer_id}
            className={`card case ask ${a.customer_id === open ? "open" : ""} ${a.waiting ? "attention" : ""}`}
            onClick={() => (setOpen(a.customer_id), setError(""), setText(""))}
          >
            <div className="case-head">
              <span className="strong">{a.name}</span>
              <span className="mono dim" style={{ fontSize: 12 }}>{a.ticket}</span>
              <span className={`badge ${a.waiting ? "warn" : "ok"}`}>{a.waiting ? "waits for you" : "answered"}</span>
            </div>
            <div style={{ fontSize: 13 }}>“{a.last}”</div>
          </button>
        ))}
      </aside>
    </main>
  );
}

// the staff's view: the customer on the left, the company (agents and people) on the right
function StaffLine({ role, text }: { role: string; text: string }) {
  if (role === "customer")
    return (
      <>
        <div className="served">Customer</div>
        <div className="bubble agent">{text}</div>
      </>
    );
  return (
    <>
      <div className="served right">{TEAM[role] ?? role}</div>
      <div className={`bubble ${role === "staff" ? "user" : "bot"}`}>{text}</div>
    </>
  );
}
