import { when, type Fact, type User } from "./api";

type Props = {
  user: User;
  facts: Fact[];
  chats: number;
  onOpenChat: (chatId: string) => void;
  onDeleteFact: (factId: string) => void;
  onDeleteUser: () => void;
};

// The long-term memory of one user: every item in the store's namespace ("memories", user).
export default function MemoryView({ user, facts, chats, onOpenChat, onDeleteFact, onDeleteUser }: Props) {
  return (
    <section className="memory card">
      <h2>What Pal remembers about {user.name}</h2>
      <p className="dim">
        Long-term memory: the store, namespace <code>("memories", "{user.id}")</code>. Every chat of {user.name}{" "}
        reads it - also a new one.
      </p>

      <div className="two">
        <div className="box">
          <div className="kicker">short-term · checkpointer</div>
          <div className="big">{chats}</div>
          <div className="dim">chats - each one a thread, with all its messages</div>
        </div>
        <div className="box accent">
          <div className="kicker">long-term · store</div>
          <div className="big">{facts.length}</div>
          <div className="dim">facts - in every chat, for as long as they are true</div>
        </div>
      </div>

      <p className="how">
        <b>How a fact gets here.</b> After every message, the memory manager (one more model call) reads the message and
        the saved facts. It proposes changes: add, update, delete. Code checks them and writes the store.
      </p>

      <table>
        <thead>
          <tr>
            <th>Fact</th>
            <th>Learned in</th>
            <th>When</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {facts.map((fact) => (
            <tr key={fact.id}>
              <td>
                {fact.fact}
                {fact.previous && <div className="dim was">was: {fact.previous}</div>}
              </td>
              <td>
                {fact.chat_title ? (
                  <a href="#" onClick={(e) => (e.preventDefault(), onOpenChat(fact.chat_id))}>
                    {fact.chat_title}
                  </a>
                ) : (
                  <span className="dim">a deleted chat</span>
                )}
              </td>
              <td className="mono nowrap">
                {when(fact.learned_at)}
                {fact.previous && <div className="dim">updated {when(fact.updated_at)}</div>}
              </td>
              <td>
                <button className="x" title="Forget this fact" onClick={() => onDeleteFact(fact.id)}>
                  ×
                </button>
              </td>
            </tr>
          ))}
          {facts.length === 0 && (
            <tr>
              <td colSpan={4} className="dim">
                Nothing yet. Tell Pal something about {user.name} in a chat.
              </td>
            </tr>
          )}
        </tbody>
      </table>

      <button className="ghost danger" onClick={onDeleteUser}>
        Delete {user.name} - every chat and every fact
      </button>
    </section>
  );
}
