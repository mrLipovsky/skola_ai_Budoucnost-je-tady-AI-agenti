// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type ChatEvent =
  | { type: "user"; text: string }
  | { type: "tool_call"; name: string; args: Record<string, unknown> }
  | { type: "tool_result"; name: string; text: string }
  | { type: "reply"; text: string }
  | { type: "error"; text: string };

export type CartItem = {
  sku: string;
  name: string;
  color: string;
  size_eu: number;
  quantity: number;
  price_eur: number;
};

export type Cart = { items: CartItem[]; total_eur: number; shipping_eur: number };

async function errorText(res: Response): Promise<string> {
  const body = await res.text();
  try {
    return `${res.status}: ${JSON.parse(body).detail}`;
  } catch {
    return `${res.status}: ${body}`;
  }
}

/** POST, then read the agent's steps as they come: one JSON object per line.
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
