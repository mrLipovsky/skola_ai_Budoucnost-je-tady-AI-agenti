// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Opening = {
  id: string;
  title: string;
  location: string;
  must_have: Record<string, string>;
  nice_to_have: Record<string, string>;
  min_years?: Record<string, number>;
  cvs: number;
};

export type Check = {
  met: boolean;
  evidence: string[];
  ignored: string[]; // the model quoted it, but it is not in the CV (or only in the SUMMARY)
  dropped: boolean; // the model said yes, the code found no proof
  years?: number;
  jobs?: string[];
};

export type CvResult = {
  cv_id: string;
  name: string; // added by the backend AFTER the ranking - the model never saw it
  qualified: boolean;
  score: number;
  checks: Record<string, Check>;
  strengths: string;
  concerns: string;
};

export type Screening = {
  id: string;
  opening_id: string;
  status: "queued" | "running" | "done" | "failed";
  job: string | null;
  failed_pods?: number;
  created: string;
  // what the Job reported so far: the finished graph steps, every CV id (after load), the screened ones
  progress: { steps: string[]; cvs: string[]; screened: string[] } | null;
  result: {
    ranking: string[];
    shortlist: string[];
    summary: string;
    results: CvResult[];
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
