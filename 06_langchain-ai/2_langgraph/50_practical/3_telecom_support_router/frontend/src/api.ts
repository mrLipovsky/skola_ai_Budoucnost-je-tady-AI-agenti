// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Customer = { id: string; name: string; plan: string; postcode: string };

export type Action = {
  id: string;
  customer_id: string;
  kind: "credit" | "reset" | "ticket" | "plan change";
  data: Record<string, unknown>;
  created: string;
};

// one line of the stream from POST /api/chat
export type ChatEvent =
  | { type: "node"; node: string } // a step of the graph is done: router, billing, check ...
  | { type: "route"; department: string; reason: string; direct?: boolean } // direct: with a person, no router
  | { type: "tool"; department: string; name: string; args: Record<string, unknown> }
  | { type: "tool_result"; department: string; name: string; text: string }
  | { type: "reply"; department: string; text: string; served_by: string }
  | { type: "check"; text: string } // the last reply was taken back - the team tries again
  | { type: "waiting"; ticket: string } // the staff node waits for a person - the reply comes later
  | { type: "error"; text: string };

// who wrote a message: the department, or a person
export const TEAM: Record<string, string> = {
  billing: "Billing",
  tech: "Tech support",
  sales: "Sales",
  human: "Hand-over to a person",
  staff: "A colleague (a person)",
  agent: "Agent",
};

// one line of a chat, as GET /api/chat and the staff inbox return it
export type ChatMessage = { role: string; text: string };

// a chat in a hand-over, in the staff inbox
export type Ask = {
  customer_id: string;
  name: string;
  plan: string;
  ticket: string;
  reason: string;
  waiting: boolean; // false: the person answered, now the customer is next
  last: string; // the customer's last message
  updated: string;
};

export type StaffChat = {
  customer_id: string;
  name: string;
  plan: string;
  postcode: string;
  ticket: string | null;
  reason: string | null;
  with_person: boolean;
  waiting: boolean;
  messages: ChatMessage[];
};

// who is logged in. A real app sends a session cookie or a JWT - the backend
// reads the customer from it. Never the model, never the chat text.
let customerId = "";
export const logIn = (id: string) => (customerId = id);
const auth = () => ({ "X-Customer-Id": customerId });

async function errorText(res: Response): Promise<string> {
  const body = await res.text();
  try {
    return `${res.status}: ${JSON.parse(body).detail}`;
  } catch {
    return `${res.status}: ${body}`;
  }
}

/** POST a message, then read the steps as they come: one JSON object per line. */
export async function send(text: string, onEvent: (event: ChatEvent) => void): Promise<void> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth() },
    body: JSON.stringify({ text }),
  });
  if (!res.ok || !res.body) {
    onEvent({ type: "error", text: await errorText(res) });
    return;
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
}

export async function getJson<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body === undefined ? auth() : { "Content-Type": "application/json", ...auth() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()) as T;
}
