import { useEffect, useState } from "react";
import { getJson, postStream, type Claim, type Example, type RunEvent } from "./api";
import Graph from "./Graph";

// what already ran before the graph stopped for the adjuster - a decision run starts after these
const BEFORE_ADJUSTER = ["extract", "check_policy", "check_history", "assess_damage", "triage"];

const STATUS_TONE: Record<string, string> = {
  approved: "ok",
  rejected: "bad",
  "waiting for adjuster": "warn",
};

const eur = (n: number | null | undefined) => (n == null ? "-" : `${n.toLocaleString("en")} EUR`);

export default function App() {
  const [examples, setExamples] = useState<Example[]>([]);
  const [policyId, setPolicyId] = useState("MOT-20417");
  const [text, setText] = useState("");
  const [claims, setClaims] = useState<Claim[]>([]);
  const [live, setLive] = useState<{ id: string; done: string[]; waiting: boolean; pod: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () =>
    getJson<{ claims: Claim[] }>("/api/claims")
      .then((data) => setClaims(data.claims))
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    getJson<{ examples: Example[] }>("/api/examples").then((data) => {
      setExamples(data.examples);
      setPolicyId(data.examples[1].policy_id);
      setText(data.examples[1].text);
    });
    load();
    const timer = setInterval(load, 3000); // the adjuster's queue: other people add claims too
    return () => clearInterval(timer);
  }, []);

  // one helper for both doors into the graph: a new claim, and an adjuster's decision
  async function stream(path: string, body: unknown, ranBefore: string[] = []) {
    setBusy(true);
    setError("");
    let id = "";
    const done: string[] = [...ranBefore];
    const onEvent = (event: RunEvent) => {
      if (event.type === "claim") id = event.claim_id;
      if (event.type === "step") done.push(event.node);
      if (event.type === "error") setError(event.text);
      setLive({ id, done: [...done], waiting: event.type === "waiting", pod: null });
    };
    const pod = await postStream(path, body, onEvent);
    setLive((current) => (current ? { ...current, pod } : current));
    setBusy(false);
    load();
  }

  async function reset() {
    if (!confirm("Delete every claim?")) return;
    await getJson("/api/admin/reset", { method: "POST" });
    setLive(null);
    load();
  }

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Elbe Mutual <span className="sub">Car claims · LangGraph</span>
        </div>
        <span className="chip">web server · Deployment × 2</span>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      <main className="layout">
        <section className="ops">
          <div className="card case">
            <h2>Report a claim</h2>
            <select value={policyId} onChange={(e) => setPolicyId(e.target.value)}>
              {[...new Set(examples.map((e) => e.policy_id))].map((id) => (
                <option key={id}>{id}</option>
              ))}
            </select>
            <textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} />
            <div className="row">
              {examples.map((example, i) => (
                <button
                  key={i}
                  className="ghost"
                  onClick={() => {
                    setPolicyId(example.policy_id);
                    setText(example.text);
                  }}
                >
                  {i + 1}
                </button>
              ))}
              <button onClick={() => stream("/api/claims", { policy_id: policyId, text })} disabled={busy || !text.trim()}>
                Send claim
              </button>
            </div>
          </div>

          {live && (
            <div className="card case">
              <div className="kicker">The graph · {live.id}</div>
              <Graph done={live.done} waiting={live.waiting} busy={busy} />
              <div className="served">
                {busy ? "running ..." : live.waiting ? "saved - waits for an adjuster, nothing runs" : "finished"}
                {live.pod && ` · answered by pod ${live.pod}`}
              </div>
            </div>
          )}
          {error && <div className="error">{error}</div>}
        </section>

        <section className="queue">
          <h2>Claims · the adjuster's view</h2>
          {claims.length === 0 && <div className="hint">No claims yet. Send one on the left.</div>}
          {claims.map((claim) => (
            <ClaimCard key={claim.id} claim={claim} busy={busy} onDecide={(body) => stream(`/api/claims/${claim.id}/decision`, body, BEFORE_ADJUSTER)} />
          ))}
        </section>
      </main>
    </div>
  );
}

function ClaimCard({
  claim,
  busy,
  onDecide,
}: {
  claim: Claim;
  busy: boolean;
  onDecide: (body: { action: string; payout_eur: number; note: string }) => void;
}) {
  const [amount, setAmount] = useState(claim.waiting?.recommendation.payout_eur ?? 0);
  const [note, setNote] = useState("");
  const status = claim.waiting ? "waiting for adjuster" : claim.next.length && !claim.decision ? "stopped" : claim.status;
  const f = claim.facts;

  return (
    <div className={`card case ${claim.waiting ? "attention" : ""}`}>
      <div className="case-head">
        <span className="mono strong">{claim.id}</span>
        <span className="mono">{claim.policy_id}</span>
        {claim.policy?.holder && <span className="dim">{claim.policy.holder}</span>}
        <span className={`badge ${STATUS_TONE[status] ?? ""}`}>{status}</span>
      </div>
      {f ? (
        <div className="step">
          <b>{f.peril}</b> · {f.loss_date} · {f.place} · asks {eur(f.estimated_eur)} — {f.summary}
        </div>
      ) : (
        <div className="step dim">{claim.text}</div>
      )}
      {claim.policy && (
        <div className="step">
          {claim.policy.covered ? "✓" : "✗"} {claim.policy.reason}
          {claim.policy.covered && ` Payout ${eur(claim.policy.payout_eur)} after ${eur(claim.policy.deductible_eur)} deductible.`}
        </div>
      )}
      {claim.damage && (
        <div className="step">
          {claim.damage.consistent ? "✓ damage fits the story" : "✗ damage does not fit the story"} · {claim.damage.severity}
          {claim.damage.questions.length > 0 && ` · ask: ${claim.damage.questions.join(" / ")}`}
        </div>
      )}
      {(claim.signals ?? []).map((s) => (
        <div className="step" key={s} style={{ color: "var(--warn)" }}>
          ⚑ {s}
        </div>
      ))}

      {claim.waiting && (
        <div className="confirm">
          <div className="kicker">The code recommends</div>
          <div className="meta">
            <b>{claim.waiting.recommendation.action}</b> {eur(claim.waiting.recommendation.payout_eur)} — {claim.waiting.recommendation.reason}
          </div>
          <div className="row">
            <input type="number" value={amount} onChange={(e) => setAmount(Number(e.target.value))} style={{ maxWidth: 140 }} />
            <span className="dim">EUR</span>
            <input placeholder="note for the letter (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <div className="row">
            <button disabled={busy} onClick={() => onDecide({ action: "approve", payout_eur: amount, note })}>
              Approve {eur(amount)}
            </button>
            <button className="ghost danger" disabled={busy} onClick={() => onDecide({ action: "reject", payout_eur: 0, note })}>
              Reject
            </button>
          </div>
        </div>
      )}

      {claim.decision && (
        <div className="report">
          <div className="kicker">
            {claim.decision.action} {claim.decision.action === "approve" && eur(claim.decision.payout_eur)} · by {claim.decision.by}
          </div>
          {claim.letter && <div style={{ whiteSpace: "pre-wrap", marginTop: 6 }}>{claim.letter}</div>}
        </div>
      )}
    </div>
  );
}
