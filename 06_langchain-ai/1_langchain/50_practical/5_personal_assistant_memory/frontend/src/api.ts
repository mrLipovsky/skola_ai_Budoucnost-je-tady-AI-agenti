// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type User = { id: string; name: string };

// one chat = one thread in the checkpointer (short-term memory)
export type ChatSummary = { id: string; title: string; updated_at: string };
export type NewChat = { id: string; title: string; thread_id: string };
export type ChatHistory = { id: string; title: string; thread_id: string; events: ChatEvent[] };

// one fact = one item in the store, namespace ("memories", user) (long-term memory)
export type Fact = {
  id: string;
  fact: string;
  previous: string | null;
  chat_id: string;
  chat_title: string | null; // null: the chat is deleted, the fact stays
  learned_at: string;
  updated_at: string;
};

export type ChatEvent =
  | { type: "user"; text: string }
  | { type: "reply"; text: string }
  | { type: "memory"; action: "add" | "update" | "delete"; fact: string; old?: string }
  | { type: "memory_done"; changes: number }
  | { type: "error"; text: string };

async function errorText(res: Response): Promise<string> {
  const body = await res.text();
  try {
    return `${res.status}: ${JSON.parse(body).detail}`;
  } catch {
    return `${res.status}: ${body}`;
  }
}

/** POST, then read the events as they come: one JSON object per line.
 *  Returns the pod that answered (the X-Served-By header). */
export async function postStream(
  path: string,
  body: unknown,
  onEvent: (event: ChatEvent) => void,
): Promise<string | null> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) {
    onEvent({ type: "error", text: await errorText(res) });
    return null;
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as ChatEvent);
  }
  return res.headers.get("X-Served-By");
}

export async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()) as T;
}

export const send = <T,>(method: string, path: string, body?: unknown) =>
  getJson<T>(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });

export const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: "short", timeStyle: "short" });
