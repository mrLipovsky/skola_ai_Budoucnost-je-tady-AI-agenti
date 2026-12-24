// The incident service API (../service/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the service.

export type Change = { what: string; from: unknown; to: unknown };

export type Check = { agent: unknown; code: unknown; ok: boolean | null }; // null: the agent did not say

export type Incident = {
  id: string;
  status: "investigating" | "waiting" | "resolved" | "needs_human" | "failed";
  created: string;
  finished: string | null;
  alert: { labels: Record<string, string>; annotations: Record<string, string> };
  // what code saw at the alert, before the agent started
  facts: { bad_revision: number; good_revision: number | null; kind: string; changes: Change[] };
  steps: { s: number; text: string }[];
  tool_calls: string[];
  // the rollback that waits for a person, with the diff code computed
  pending: { tool: string; args: { to_revision: number; reason: string }; diff: { changes?: Change[]; error?: string } } | null;
  report: {
    summary: string;
    cause_kind: string;
    bad_revision: number | null;
    good_revision: number | null;
    evidence: string[];
    action: string;
    fix_for_the_team: string;
    error?: string;
  } | null;
  checks: { cause_kind: Check; bad_revision: Check; good_revision: Check; healthy_now: boolean; ok: boolean } | null;
};

export type ClusterNow = { healthy: boolean; pods: string; history: string };

export async function api<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const res = await fetch(path, body === undefined && method === "POST" ? undefined : {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return (await res.json()) as T;
}
