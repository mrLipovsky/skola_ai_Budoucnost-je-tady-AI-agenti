import { useEffect, useState } from "react";
import { getJson, send, when, type ChatSummary, type Fact, type User } from "./api";
import ChatView from "./ChatView";
import MemoryView from "./MemoryView";

// Where you are lives in the URL, so a reload keeps it: #/jana/07f6b59c (a chat) or #/jana/memory.
const [, startUser, startPlace] = location.hash.split("/");

// The screen: the top bar (user + view), the chats on the left, a chat or the memory page in the middle.
export default function App() {
  const [users, setUsers] = useState<User[]>([]);
  const [userId, setUserId] = useState(() => startUser || localStorage.getItem("user") || "jana");
  const [chats, setChats] = useState<ChatSummary[]>([]);
  // null = a new chat, not saved yet
  const [chatId, setChatId] = useState<string | null>(startPlace && startPlace !== "memory" ? startPlace : null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [view, setView] = useState<"chat" | "memory">(startPlace === "memory" ? "memory" : "chat");
  const [newName, setNewName] = useState<string | null>(null); // the "New user" form, when open
  const [error, setError] = useState<string | null>(null);

  const user = users.find((u) => u.id === userId);
  const fail = (e: Error) => setError(e.message);
  const loadUsers = () => getJson<User[]>("/api/users").then(setUsers).catch(fail);
  const loadChats = () => getJson<ChatSummary[]>(`/api/users/${userId}/chats`).then(setChats).catch(fail);
  const loadFacts = () => getJson<Fact[]>(`/api/users/${userId}/memories`).then(setFacts).catch(fail);

  useEffect(() => {
    loadUsers();
  }, []);

  // another user = another set of chats AND another set of facts
  function switchUser(id: string) {
    setUserId(id);
    setChatId(null);
    setView("chat");
    setError(null);
  }

  // a user from an old visit can be gone - then take the first one
  useEffect(() => {
    if (users.length && !user) switchUser(users[0].id);
  }, [users]);

  useEffect(() => {
    localStorage.setItem("user", userId);
    loadChats();
    loadFacts();
  }, [userId]);

  useEffect(() => {
    history.replaceState(null, "", `#/${userId}/${view === "memory" ? "memory" : (chatId ?? "")}`);
  }, [userId, chatId, view]);

  async function createUser(e: React.FormEvent) {
    e.preventDefault();
    if (!newName?.trim()) return;
    const created = await send<User>("POST", "/api/users", { name: newName }).catch(fail);
    setNewName(null);
    if (created) {
      await loadUsers();
      switchUser(created.id);
    }
  }

  async function deleteUser() {
    if (!user || !confirm(`Delete ${user.name}: every chat and every fact?`)) return;
    await send("DELETE", `/api/users/${user.id}`).catch(fail);
    const rest = users.filter((u) => u.id !== user.id);
    setUsers(rest);
    if (rest.length) switchUser(rest[0].id);
  }

  async function deleteChat(id: string) {
    if (!confirm("Delete this chat? The facts learned in it stay in the memory.")) return;
    await send("DELETE", `/api/users/${userId}/chats/${id}`).catch(fail);
    if (id === chatId) setChatId(null);
    loadChats();
    loadFacts();
  }

  function openChat(id: string | null) {
    setChatId(id);
    setView("chat");
  }

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">◉</span> Pal <span className="sub">a personal assistant that remembers</span>
        </div>

        {newName === null ? (
          <div className="row">
            <label className="dim" htmlFor="user">
              User
            </label>
            <select id="user" value={userId} onChange={(e) => switchUser(e.target.value)}>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
            <button className="ghost" onClick={() => setNewName("")}>
              + New user
            </button>
          </div>
        ) : (
          <form className="row" onSubmit={createUser}>
            <input autoFocus value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Name" />
            <button disabled={!newName.trim()}>Create</button>
            <button type="button" className="ghost" onClick={() => setNewName(null)}>
              Cancel
            </button>
          </form>
        )}

        <nav className="tabs">
          <button className={view === "chat" ? "tab on" : "tab"} onClick={() => setView("chat")}>
            Chats
          </button>
          <button className={view === "memory" ? "tab on" : "tab"} onClick={() => setView("memory")}>
            Memory <span className="count">{facts.length}</span>
          </button>
        </nav>
      </header>

      {error && (
        <div className="error banner" onClick={() => setError(null)}>
          {error}
        </div>
      )}

      <main className="layout">
        <aside className="sidebar">
          <button onClick={() => openChat(null)}>+ New chat</button>
          <div className="chats">
            {chats.map((chat) => (
              <div
                key={chat.id}
                className={chat.id === chatId && view === "chat" ? "chat-row on" : "chat-row"}
                onClick={() => openChat(chat.id)}
              >
                <div className="chat-title">{chat.title}</div>
                <div className="chat-meta">{when(chat.updated_at)}</div>
                <button
                  className="x"
                  title="Delete the chat"
                  onClick={(e) => {
                    e.stopPropagation();
                    deleteChat(chat.id);
                  }}
                >
                  ×
                </button>
              </div>
            ))}
            {chats.length === 0 && <p className="hint">No chats yet.</p>}
          </div>
          <p className="note">
            <b>Short-term memory.</b> Every chat is one thread in the checkpointer. A new chat starts empty.
          </p>
        </aside>

        {view === "chat" && user && (
          <ChatView
            key={userId}
            user={user}
            chatId={chatId}
            onCreated={(id) => {
              setChatId(id);
              loadChats();
            }}
            onTurnDone={() => {
              loadChats();
              loadFacts();
            }}
            onShowMemory={() => setView("memory")}
          />
        )}
        {view === "memory" && user && (
          <MemoryView
            user={user}
            facts={facts}
            chats={chats.length}
            onOpenChat={openChat}
            onDeleteFact={async (id) => {
              await send("DELETE", `/api/users/${userId}/memories/${id}`).catch(fail);
              loadFacts();
            }}
            onDeleteUser={deleteUser}
          />
        )}
      </main>
    </div>
  );
}
