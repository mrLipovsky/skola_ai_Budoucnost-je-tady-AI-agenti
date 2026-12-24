// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Facts = {
  loss_date: string;
  peril: string;
  place: string;
  third_party: boolean;
  police_report: boolean;
  estimated_eur: number;
  summary: string;
};

export type PolicyCheck = {
  covered: boolean;
  reason: string;
  holder?: string;
  vehicle?: string;
  product?: string;
  deductible_eur?: number;
  payout_eur?: number;
};

export type Recommendation = { action: "approve" | "reject"; payout_eur: number; reason: string };

export type WaitRequest = {
  claim_id: string;
  recommendation: Recommendation;
  signals: string[];
  question: string;
};

export type Claim = {
  id: string;
  policy_id: string;
  loss_date: string | null;
  status: string;
  payout_eur: number | null;
  created_at: string;
  text: string;
  waiting: WaitRequest | null;
  next: string[];
  facts: Facts | null;
  policy: PolicyCheck | null;
  history: { flags: string[] } | null;
  damage: { consistent: boolean; severity: string; questions: string[] } | null;
  route: string | null;
  signals: string[] | null;
  recommendation: Recommendation | null;
  decision: (Recommendation & { by: string; note: string }) | null;
  letter: string | null;
};

export type Example = { policy_id: string; text: string };

export type RunEvent =
  | { type: "claim"; claim_id: string }
  | { type: "step"; node: string; data: Record<string, unknown> }
  | { type: "waiting"; request: WaitRequest }
  | { type: "error"; text: string };

async function errorText(res: Response): Promise<string> {
  const body = await res.text();
  try {
    return `${res.status}: ${JSON.parse(body).detail}`;
  } catch {
    return `${res.status}: ${body}`;
  }
}

/** POST, then read the graph's steps as they come: one JSON object per line.
 *  Returns the pod that answered (the X-Served-By header). */
export async function postStream(
  path: string,
  body: unknown,
  onEvent: (event: RunEvent) => void,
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
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as RunEvent);
  }
  return res.headers.get("X-Served-By");
}

export async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()) as T;
}
