import { useEffect, useRef, useState } from "react";
import { getJson, postStream, type ChatEvent, type ConfirmEvent, type Thread } from "./api";

// What the screen shows: the agent's events, plus two of our own.
type Item = ChatEvent | { type: "served"; pod: string } | { type: "answer"; approve: boolean };

const SUGGESTIONS = [
  "My flight MA 412 to Lisbon today was cancelled! Booking K7XQ2P. I have a meeting in Lisbon tomorrow at 9. What can you do?",
  "The one via Frankfurt is fine, book it.",
  "Do I get any money for this? If yes, please file the claim.",
];

const time = (t: string) => t.slice(11, 16); // "2026-10-23 14:05" -> "14:05"

export default function App() {
  const [booking, setBooking] = useState(() => localStorage.getItem("booking") ?? "");
  const [items, setItems] = useState<Item[]>([]);
  const [pending, setPending] = useState<ConfirmEvent | null>(null);
  const [busy, setBusy] = useState(false);
  const [text, setText] = useState("");
  const [opsOpen, setOpsOpen] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  const add = (item: Item) => setItems((all) => [...all, item]);

  // open a booking: the chat so far comes from the checkpoint store, also after days
  useEffect(() => {
    if (!booking) return;
    localStorage.setItem("booking", booking);
    getJson<{ events: ChatEvent[]; pending: ConfirmEvent | null }>(`/api/chat/${booking}`)
      .then((chat) => {
        setItems(chat.events);
        setPending(chat.pending);
      })
      .catch((error: Error) => setItems([{ type: "error", text: error.message }]));
  }, [booking]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" }); // no return: new Chrome returns a Promise here
  }, [items, pending]);

  async function run(path: string, body: unknown) {
    setBusy(true);
    const pod = await postStream(path, body, (event) =>
      event.type === "confirm" ? setPending(event) : add(event),
    );
    if (pod) add({ type: "served", pod });
    setBusy(false);
  }

  async function send(message: string) {
    if (!message.trim() || busy || pending) return;
    setText("");
    add({ type: "user", text: message });
    await run(`/api/chat/${booking}`, { text: message });
  }

  async function answer(approve: boolean) {
    setPending(null);
    add({ type: "answer", approve });
    await run(`/api/chat/${booking}/confirm`, { approve });
  }

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">✈</span> Moldau Air <span className="sub">Help with your trip</span>
        </div>
        {booking && <span className="chip">booking {booking}</span>}
        <button className="ghost" onClick={() => setOpsOpen(!opsOpen)}>
          Operations
        </button>
      </header>

      <main className="layout">
        {!booking ? (
          <BookingForm onOpen={setBooking} />
        ) : (
          <section className="chat card">
            <div className="messages">
              {items.length === 0 && <p className="hint">Tell us what happened. The assistant can rebook you and file your claim.</p>}
              {items.map((item, i) => (
                <ItemView key={i} item={item} />
              ))}
              {pending && <ConfirmCard event={pending} onAnswer={answer} />}
              {busy && <div className="step dim">the assistant is working…</div>}
              <div ref={bottom} />
            </div>
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} className="suggestion" disabled={busy || !!pending} onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
            <form
              className="composer"
              onSubmit={(e) => {
                e.preventDefault();
                send(text);
              }}
            >
              <input
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={pending ? "Please answer the confirmation first" : "Write a message"}
                disabled={busy || !!pending}
              />
              <button disabled={busy || !!pending || !text.trim()}>Send</button>
            </form>
          </section>
        )}
        {opsOpen && <Operations onReset={() => setBooking("")} />}
      </main>
    </div>
  );
}

function BookingForm({ onOpen }: { onOpen: (ref: string) => void }) {
  const [ref, setRef] = useState("K7XQ2P");
  return (
    <form
      className="card start"
      onSubmit={(e) => {
        e.preventDefault();
        if (ref.trim()) onOpen(ref.trim().toUpperCase());
      }}
    >
      <h1>Your flight is cancelled</h1>
      <p>We are sorry. Enter your booking reference, and our assistant finds you a new flight.</p>
      <div className="row">
        <input value={ref} onChange={(e) => setRef(e.target.value)} maxLength={6} />
        <button>Open</button>
      </div>
    </form>
  );
}

function ItemView({ item }: { item: Item }) {
  switch (item.type) {
    case "user":
      return <div className="bubble user">{item.text}</div>;
    case "reply":
      return (
        <div className="bubble agent">
          <Text text={item.text} />
        </div>
      );
    case "tool_call":
      return (
        <div className="step">
          → {item.name}({Object.values(item.args).join(", ")})
        </div>
      );
    case "tool_result":
      return (
        <div className="step dim" title={item.text}>
          ← {item.name}
        </div>
      );
    case "answer":
      return <div className="bubble user">{item.approve ? "Yes, change my ticket." : "No."}</div>;
    case "served":
      return <div className="served">answered by pod {item.pod}</div>;
    case "error":
      return <div className="error">{item.text}</div>;
    default:
      return null;
  }
}

function ConfirmCard({ event, onAnswer }: { event: ConfirmEvent; onAnswer: (approve: boolean) => void }) {
  const o = event.option;
  return (
    <div className="confirm">
      <div className="kicker">{event.text}</div>
      {o ? (
        <>
          <div className="flights">{o.flights.join("  →  ")}</div>
          <div className="meta">
            {o.via.length > 0 && <>via {o.via.join(", ")} · </>}
            departs {time(o.departure)} · arrives {time(o.arrival)} · {o.arrives_hours_later_than_planned} h later than planned
          </div>
        </>
      ) : (
        <div className="meta">option {event.option_id}</div>
      )}
      <div className="row">
        <button onClick={() => onAnswer(true)}>Yes, change my ticket</button>
        <button className="ghost" onClick={() => onAnswer(false)}>
          No
        </button>
      </div>
    </div>
  );
}

// the model writes **bold** now and then - show it as bold, the rest as plain text
function Text({ text }: { text: string }) {
  return <>{text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}</>;
}

function Operations({ onReset }: { onReset: () => void }) {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [pod, setPod] = useState("");

  useEffect(() => {
    const load = () =>
      getJson<{ threads: Thread[]; served_by: string }>("/api/admin/threads")
        .then((data) => {
          setThreads(data.threads);
          setPod(data.served_by);
        })
        .catch(() => setThreads([]));
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  async function reset() {
    if (!confirm("Delete every chat and put the demo booking back?")) return;
    await getJson("/api/admin/reset", { method: "POST" });
    localStorage.removeItem("booking");
    onReset();
  }

  return (
    <aside className="ops card">
      <h2>Operations</h2>
      <p className="dim">Every chat in the checkpoint store. A paused chat is a saved row, not a running process.</p>
      <table>
        <thead>
          <tr>
            <th>Booking</th>
            <th>Messages</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {threads.map((t) => (
            <tr key={t.thread_id}>
              <td className="mono">{t.thread_id}</td>
              <td>{t.messages}</td>
              <td>{t.waiting_for ? <span className="badge warn">waits for {t.waiting_for}</span> : <span className="badge">idle</span>}</td>
            </tr>
          ))}
          {threads.length === 0 && (
            <tr>
              <td colSpan={3} className="dim">
                no chats yet
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <p className="served">read by pod {pod}</p>
      <button className="ghost danger" onClick={reset}>
        Reset demo data
      </button>
    </aside>
  );
}
