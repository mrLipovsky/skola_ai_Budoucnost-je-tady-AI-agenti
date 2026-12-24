// The service desk API (../backend/server.py). Every path starts with /api:
// the Vite dev server or nginx sends it on to the backend.

export type Concern = { code: string; meaning: string; severity: "low" | "medium" | "high"; safe_to_drive: boolean };

export type RepairOrder = {
  vehicle: string;
  concerns: Concern[];
  open_recalls: string[];
  appointment_id: string;
  appointment_slot: string;
  estimate_eur: string;
  reply_to_customer: string;
};

export type ServiceRequest = {
  id: string;
  text: string;
  status: "queued" | "running" | "done" | "failed";
  job: string | null; // the Kubernetes Job (or the local process) that runs the agent
  failed_pods?: number;
  result: RepairOrder | null;
  created: string;
};

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return (await res.json()) as T;
}
