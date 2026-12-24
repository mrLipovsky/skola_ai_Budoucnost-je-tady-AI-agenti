import { useEffect, useRef, useState } from "react";
import { getJson, postStream, type Cart, type ChatEvent } from "./api";

// What the screen shows: the agent's events, plus which pod answered.
type Item = ChatEvent | { type: "served"; pod: string };

const SUGGESTIONS = [
  "Hi! I need trail running shoes for a muddy autumn race. I wear US 9.5 and my budget is 150 EUR.",
  "Do the cheaper ones come in blue?",
  "Great, put them in my cart - blue, in my size.",
  "And if they don't fit, can I send them back?",
  "OK, show me my cart please.",
];

// one browser = one shopper. The id names the chat (thread) AND the cart in the shop's server.
const newShopper = () => `shopper-${Math.random().toString(36).slice(2, 8)}`;

export default function App() {
  const [shopper, setShopper] = useState(() => localStorage.getItem("shopper") ?? newShopper());
  const [items, setItems] = useState<Item[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [busy, setBusy] = useState(false);
  const [text, setText] = useState("");
  const bottom = useRef<HTMLDivElement>(null);

  const add = (item: Item) => setItems((all) => [...all, item]);
  const loadCart = () =>
    getJson<Cart>(`/api/cart/${shopper}`)
      .then(setCart)
      .catch(() => setCart(null));

  // the chat so far comes from the checkpoint store, the cart from the shop's MCP server
  useEffect(() => {
    localStorage.setItem("shopper", shopper);
    getJson<{ events: ChatEvent[] }>(`/api/chat/${shopper}`)
      .then((chat) => setItems(chat.events))
      .catch((error: Error) => setItems([{ type: "error", text: error.message }]));
    loadCart();
  }, [shopper]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" }); // no return: new Chrome returns a Promise here
  }, [items]);

  async function send(message: string) {
    if (!message.trim() || busy) return;
    setText("");
    setBusy(true);
    add({ type: "user", text: message });
    const pod = await postStream(`/api/chat/${shopper}`, { text: message }, add);
    if (pod) add({ type: "served", pod });
    setBusy(false);
    loadCart();
  }

  async function reset() {
    if (!confirm("Delete every chat and empty every cart?")) return;
    await getJson("/api/admin/reset", { method: "POST" });
    setShopper(newShopper());
  }

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">▲</span> Peak &amp; Trail <span className="sub">Outdoor shop</span>
        </div>
        <span className="chip">{shopper}</span>
        <button className="ghost" onClick={() => setShopper(newShopper())}>
          New shopper
        </button>
      </header>

      <main className="layout">
        <section className="chat card">
          <div className="messages">
            {items.length === 0 && <p className="hint">Ask our assistant: what you need, your size, your budget.</p>}
            {items.map((item, i) => (
              <ItemView key={i} item={item} />
            ))}
            {busy && <div className="step dim">the assistant is working…</div>}
            <div ref={bottom} />
          </div>
          <div className="suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="suggestion" disabled={busy} onClick={() => send(s)}>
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
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a message" disabled={busy} />
            <button disabled={busy || !text.trim()}>Send</button>
          </form>
        </section>

        <aside className="ops card">
          <h2>Your cart</h2>
          <p className="dim">Read from the shop's MCP server - the agent's tools change the same cart.</p>
          <table>
            <tbody>
              {cart?.items.map((item, i) => (
                <tr key={i}>
                  <td>
                    {item.name}
                    <div className="dim">
                      {item.color} · EU {item.size_eu} · {item.quantity}×
                    </div>
                  </td>
                  <td className="mono">{item.price_eur * item.quantity} €</td>
                </tr>
              ))}
              {!cart?.items.length && (
                <tr>
                  <td className="dim">empty</td>
                </tr>
              )}
            </tbody>
          </table>
          {cart && cart.items.length > 0 && (
            <p className="mono">
              total {cart.total_eur} € · shipping {cart.shipping_eur ? `${cart.shipping_eur.toFixed(2)} €` : "free"}
            </p>
          )}
          <button className="ghost danger" onClick={reset}>
            Reset demo data
          </button>
        </aside>
      </main>
    </div>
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
    case "served":
      return <div className="served">answered by pod {item.pod}</div>;
    case "error":
      return <div className="error">{item.text}</div>;
    default:
      return null;
  }
}

// the model writes **bold** now and then - show it as bold, the rest as plain text
function Text({ text }: { text: string }) {
  return <>{text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}</>;
}
