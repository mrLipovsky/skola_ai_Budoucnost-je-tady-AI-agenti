// The backend API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type DataRoom = {
  id: string;
  target: string;
  deal: string;
  buyer_note: string;
  closing: string;
  files: string[];
};

export type Flag = {
  kind: string;
  quote: string;
  risk: "high" | "medium" | "low";
  why: string;
  clause: string | null; // found by code in the contract - not by the model
  verified: boolean; // false = the quote is not in the contract, so it does not count
};

export type ContractRow = {
  file: string;
  counterparty: string;
  annual_value_eur?: number | null;
  risk: "high" | "medium" | "low" | "clean" | "not reviewed";
  flags: Flag[];
  summary: string;
};

export type Review = {
  id: string;
  dataroom_id: string;
  status: "queued" | "running" | "done" | "failed";
  job: string | null;
  failed_pods?: number;
  created: string;
  progress: {
    events: { seconds: number; text: string }[];
    started: string[];
    reviewed: string[];
    todos: { content: string; status: string }[];
  };
  result: {
    memo: { summary: string; blockers: string[]; next_steps: string[] };
    consents: string[];
    contracts: ContractRow[];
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

export async function text(path: string): Promise<string> {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return res.text();
}
