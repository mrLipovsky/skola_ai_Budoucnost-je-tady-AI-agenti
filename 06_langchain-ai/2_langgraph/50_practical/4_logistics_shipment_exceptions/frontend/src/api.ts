// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the API pods.

export type CarrierEvent = {
  event_id: string;
  shipment_id: string;
  code: string;
  text: string;
  received: string;
};

export type Option = { id: string; text: string; eta: string | null; cost_eur: number };

export type CheckedPlan = { option_id: string; reason: string; customer_message: string; problems: string[] };

export type EventRow = CarrierEvent & {
  id: string;
  status: "queued" | "running" | "waiting" | "done" | "failed";
  worker: string | null; // celery@<pod> - who ran it last
  steps: string[]; // the graph steps that finished, in order - "plan" twice = the loop ran
  next: string[]; // the graph step the run stands at
  plans: CheckedPlan[];
  escalate: string | null;
  waiting: { why: string; options: Option[]; plans: CheckedPlan[] } | null;
  outcome: {
    booked: string;
    cost_eur: number;
    eta: string | null;
    by: "agent" | "ops";
    customer_message: string;
    plans_tried: number;
  } | null;
};

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const text = await res.text();
  if (!res.ok) {
    let detail = text;
    try {
      detail = JSON.parse(text).detail;
    } catch {
      /* not JSON */
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return JSON.parse(text) as T;
}
