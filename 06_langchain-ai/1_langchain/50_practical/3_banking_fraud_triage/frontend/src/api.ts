// The fraud queue API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Step = { tool: string; args?: Record<string, unknown>; result?: string };

export type Report = {
  alert_id: string;
  verdict: "fraud" | "genuine" | "unclear";
  risk: "low" | "medium" | "high";
  evidence: string[];
  actions_taken: string[];
  next_step: string;
};

export type Case = {
  alert_id: string;
  customer: string;
  card_id: string;
  rule: string;
  rule_score: number;
  status: "new" | "waiting" | "running" | "fraud" | "genuine" | "unclear";
  proposed: { name: string; args: { card_id: string; reason: string }; description: string } | null;
  report: Report | null;
  steps: Step[];
  updated_at: string | null;
};

export type Run = { name: string; started: string; status: "running" | "succeeded" | "failed" };

export type Decision = { type: "approve" | "edit" | "reject"; text?: string };

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    let detail = text;
    try {
      detail = JSON.parse(text).detail;
    } catch {
      // not JSON - keep the text
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}
