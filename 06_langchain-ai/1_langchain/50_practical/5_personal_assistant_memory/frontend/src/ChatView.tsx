import { useEffect, useRef, useState } from "react";
import { getJson, postStream, send, type ChatEvent, type ChatHistory, type NewChat, type User } from "./api";

// What the screen shows: the events, plus which pod answered.
type Item = ChatEvent | { type: "served"; pod: string };

// a demo in 3 chats: tell Pal two things, open a NEW chat and ask, change a fact, ask in a new chat again
const SUGGESTIONS = [
  "Hi! I live in Brno and I have a dog called Rex.",
  "He is a beagle. And I drive a Skoda Octavia.",
  "What is the name of my dog?",
  "I sold the Octavia. I have a new car now, a Subaru Impreza!",
  "Which car do I drive?",
];

type Props = {
  user: User;
  chatId: string | null;
  onCreated: (chatId: string) => void;
  onTurnDone: () => void;
  onShowMemory: () => void;
};

export default function ChatView({ user, chatId, onCreated, onTurnDone, onShowMemory }: Props) {
  const [items, setItems] = useState<Item[]>([]);
  const [title, setTitle] = useState("New chat");
  const [thread, setThread] = useState<string | null>(null);
  const [phase, setPhase] = useState<"idle" | "reply" | "memory">("idle");
  const [text, setText] = useState("");
  const justCreated = useRef<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const add = (item: Item) => setItems((all) => [...all, item]);

  // an old chat: its messages come from the checkpointer (the thread's last checkpoint)
  useEffect(() => {
    if (chatId === null) {
      setItems([]);
      setTitle("New chat");
      setThread(null);
      return;
    }
    if (chatId === justCreated.current) {
      justCreated.current = null; // created by sendMessage() below - the messages are on screen
      return;
    }
    getJson<ChatHistory>(`/api/users/${user.id}/chats/${chatId}`)
      .then((chat) => {
        setItems(chat.events);
        setTitle(chat.title);
        setThread(chat.thread_id);
      })
      .catch((error: Error) => setItems([{ type: "error", text: error.message }]));
  }, [user.id, chatId]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" }); // no return: new Chrome returns a Promise here
  }, [items, phase]);

  async function sendMessage(message: string) {
    if (!message.trim() || phase !== "idle") return;
    setText("");
    setPhase("reply");
    add({ type: "user", text: message });
    try {
      let id = chatId;
      if (id === null) {
        // the first message of a new chat creates it - and its thread
        const chat = await send<NewChat>("POST", `/api/users/${user.id}/chats`);
        id = justCreated.current = chat.id;
        setThread(chat.thread_id);
        setTitle(message.slice(0, 60));
        onCreated(id);
      }
      const pod = await postStream(`/api/users/${user.id}/chats/${id}`, { text: message }, (event) => {
        if (event.type === "reply") setPhase("memory"); // the reply is here, the memory manager runs now
        add(event);
      });
      if (pod) add({ type: "served", pod });
    } catch (error) {
      add({ type: "error", text: String(error) });
    }
    setPhase("idle");
    onTurnDone();
  }

  return (
    <section className="chat card">
      <div className="chat-head">
        <h2>{title}</h2>
        <span className="chip" title="the checkpointer saves this chat under this id">
          thread_id {thread ?? "- made by the first message"}
        </span>
      </div>

      <div className="messages">
        {items.length === 0 && (
          <p className="hint">
            A new chat starts empty - short-term memory belongs to one chat. But Pal still knows what {user.name} told
            it in other chats: that is long-term memory. Try the suggestions below, one by one.
          </p>
        )}
        {items.map((item, i) => (
          <ItemView key={i} item={item} onShowMemory={onShowMemory} />
        ))}
        {phase === "reply" && <div className="step dim">Pal is writing…</div>}
        {phase === "memory" && <div className="step dim">the memory manager checks the message…</div>}
        <div ref={bottom} />
      </div>

      <div className="suggestions">
        {SUGGESTIONS.map((s) => (
          <button key={s} className="suggestion" disabled={phase !== "idle"} onClick={() => sendMessage(s)}>
            {s}
          </button>
        ))}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(text);
        }}
      >
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={`Write to Pal as ${user.name}`}
          disabled={phase !== "idle"}
        />
        <button disabled={phase !== "idle" || !text.trim()}>Send</button>
      </form>
    </section>
  );
}

function ItemView({ item, onShowMemory }: { item: Item; onShowMemory: () => void }) {
  switch (item.type) {
    case "user":
      return <div className="bubble user">{item.text}</div>;
    case "reply":
      return (
        <div className="bubble agent">
          <Text text={item.text} />
        </div>
      );
    case "memory":
      return (
        <button className={`mem ${item.action}`} onClick={onShowMemory} title="open the memory page">
          <span className="tag">{LABEL[item.action]}</span>
          {item.action === "delete" ? <s>{item.fact}</s> : item.fact}
          {item.old && <span className="was"> · was: {item.old}</span>}
        </button>
      );
    case "memory_done":
      return item.changes === 0 ? <div className="mem none">memory: nothing new to keep</div> : null;
    case "served":
      return <div className="served">answered by pod {item.pod}</div>;
    case "error":
      return <div className="error">{item.text}</div>;
    default:
      return null;
  }
}

const LABEL = { add: "+ remembered", update: "~ updated", delete: "− forgot" };

// the model writes **bold** now and then - show it as bold, the rest as plain text
function Text({ text }: { text: string }) {
  return <>{text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}</>;
}
