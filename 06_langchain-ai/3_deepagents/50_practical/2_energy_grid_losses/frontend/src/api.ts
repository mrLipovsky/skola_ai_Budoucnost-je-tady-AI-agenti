// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Cause = {
  kind: string;
  what: string;
  meters: string[];
  transformer: string | null;
  since: string | null;
  kwh: number | null;
  verdicts: Record<string, string>; // per meter, from code: "ok: ..." or "wrong: ..."
};

export type Check = { agent: number; code: number | null; ok: boolean };

export type Analysis = {
  id: string;
  question: string;
  status: "queued" | "running" | "done" | "failed";
  job: string | null;
  failed_pods?: number;
  created: string;
  progress: {
    events: { seconds: number; text: string }[];
    todos: { content: string; status: "pending" | "in_progress" | "completed" }[];
  };
  result: {
    analysis: { answer: string; district: string; month: string; loss_pct: number; baseline_loss_pct: number };
    checks: { loss_pct: Check; baseline_loss_pct: Check; causes: Cause[] };
    balance: { extra_kwh: number; explained_kwh: number; share: number };
    charts: Record<string, string>; // path -> data: URL
    scripts: Record<string, string>; // path -> the code the model wrote
    seconds: number;
  } | null;
};

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return (await res.json()) as T;
}
