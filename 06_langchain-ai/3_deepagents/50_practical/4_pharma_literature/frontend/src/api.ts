// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Element = { present: boolean; quote: string };

export type Assessment = {
  pmid: string;
  verdict: "valid_case" | "no_case";
  reason: string;
  patient: Element;
  reporter: Element;
  suspect_product: Element;
  adverse_reaction: Element;
  reaction: string;
  serious: string;
};

export type Grading = { result: string; explanation: string; gaps: string[] };

export type Run = {
  id: string;
  week: [string, string];
  trigger: string;
  status: "queued" | "running" | "done" | "failed";
  job: string | null;
  failed_pods?: number;
  created: string;
  progress: { events: { seconds: number; text: string }[]; assessed: Assessment[]; grader: Grading[] };
  result: {
    report: { triage: { pmid: string; decision: string; why: string }[]; summary: string };
    checks: { papers: number; triaged: number; problems: string[] };
    grader: Grading[];
    titles: Record<string, string>;
    seconds: number;
  } | null;
};

export type Case = {
  id: string;
  run_id: string;
  pmid: string;
  title: string;
  assessment: Assessment;
  // per element, from code: "ok", "missing" or "quote not in the abstract"
  code_check: { elements?: Record<string, string>; ok?: boolean };
  status: "to_review" | "confirmed" | "rejected";
  decided_by: string | null;
  note: string | null;
  decided: string | null;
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
