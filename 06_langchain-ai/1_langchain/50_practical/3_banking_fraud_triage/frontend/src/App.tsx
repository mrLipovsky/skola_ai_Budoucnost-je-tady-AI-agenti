import { useEffect, useState } from "react";
import { api, type Case, type Decision, type Run } from "./api";

const STATUS: Record<Case["status"], { label: string; tone: string }> = {
  waiting: { label: "waits for you", tone: "warn" },
  running: { label: "running", tone: "" },
  new: { label: "not triaged yet", tone: "" },
  fraud: { label: "fraud", tone: "bad" },
  genuine: { label: "genuine · closed", tone: "ok" },
  unclear: { label: "unclear · call", tone: "warn" },
};

export default function App() {
  const [cases, setCases] = useState<Case[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runner, setRunner] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    Promise.all([api<{ cases: Case[] }>("/api/cases"), api<{ runs: Run[]; runner: string }>("/api/runs")])
      .then(([c, r]) => {
        setCases(c.cases);
        setRuns(r.runs);
        setRunner(r.runner);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the night run writes into the same database - poll it, so new cases show up
  useEffect(() => {
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  async function runNow() {
    await api("/api/runs", {}).catch((e: Error) => setError(e.message));
    load();
  }

  async function reset() {
    if (!confirm("Delete every triage run? The alerts become new again.")) return;
    await api("/api/admin/reset", {});
    load();
  }

  const waiting = cases.filter((c) => c.status === "waiting").length;

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">◆</span> Vltava Bank <span className="sub">Fraud queue</span>
        </div>
        {waiting > 0 && <span className="badge warn">{waiting} wait for a decision</span>}
        <button onClick={runNow} disabled={runs[0]?.status === "running"}>
          Run triage now
        </button>
      </header>

      <main className="layout">
        <section className="queue">
          {error && <div className="error">{error}</div>}
          {cases.map((c) => (
            <CaseCard key={c.alert_id} item={c} onDecided={load} />
          ))}
        </section>

        <aside className="ops card">
          <h2>Night runs</h2>
          <p className="dim">
            {runner === "kubernetes"
              ? "Jobs of the CronJob night-triage - at 02:00, or from the button."
              : "Local mode: the button starts night_run.py as a process."}
          </p>
          <table>
            <tbody>
              {runs.map((r) => (
                <tr key={r.name}>
                  <td className="mono">{r.name}</td>
                  <td>
                    <span className={`badge ${r.status === "succeeded" ? "ok" : r.status === "failed" ? "bad" : ""}`}>
                      {r.status}
                    </span>
                  </td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td className="dim">no runs yet</td>
                </tr>
              )}
            </tbody>
          </table>
          <button className="ghost danger" onClick={reset}>
            Reset demo data
          </button>
        </aside>
      </main>
    </div>
  );
}

function CaseCard({ item, onDecided }: { item: Case; onDecided: () => void }) {
  const [mode, setMode] = useState<"edit" | "reject" | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const status = STATUS[item.status];

  async function decide(decision: Decision) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/cases/${item.alert_id}/decision`, decision); // the paused run goes on to its report
      setMode(null);
      onDecided();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <article className={`card case ${item.status === "waiting" ? "attention" : ""}`}>
      <div className="case-head">
        <span className="mono strong">{item.alert_id}</span>
        <span>{item.customer}</span>
        <span className="dim">· score {item.rule_score}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="dim">{item.rule}</div>

      {item.proposed && (
        <div className="confirm">
          <div className="kicker">{item.proposed.description}</div>
          <div className="flights">
            {item.proposed.name}({item.proposed.args.card_id})
          </div>
          <div className="meta">reason: {item.proposed.args.reason}</div>
          {mode ? (
            <>
              <textarea
                rows={2}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={mode === "edit" ? "The reason for the block" : "Why not? The agent reads this note."}
              />
              <div className="row">
                <button disabled={busy || !text.trim()} onClick={() => decide({ type: mode, text })}>
                  {mode === "edit" ? "Block with this reason" : "Reject the block"}
                </button>
                <button className="ghost" onClick={() => setMode(null)} disabled={busy}>
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <div className="row">
              <button disabled={busy} onClick={() => decide({ type: "approve" })}>
                Approve the block
              </button>
              <button
                className="ghost"
                disabled={busy}
                onClick={() => {
                  setMode("edit");
                  setText(item.proposed!.args.reason);
                }}
              >
                Edit the reason
              </button>
              <button
                className="ghost danger"
                disabled={busy}
                onClick={() => {
                  setMode("reject");
                  setText("");
                }}
              >
                Reject
              </button>
            </div>
          )}
          {busy && <div className="step dim">the agent continues the paused run…</div>}
          {error && <div className="error">{error}</div>}
        </div>
      )}

      {item.report && (
        <div className="report">
          <div>
            <b>{item.report.verdict}</b> · risk {item.report.risk}
          </div>
          <ul>
            {item.report.evidence.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
          {item.report.actions_taken.length > 0 && <div className="dim">done: {item.report.actions_taken.join(" · ")}</div>}
          <div>
            <b>next:</b> {item.report.next_step}
          </div>
        </div>
      )}

      {item.steps.length > 0 && (
        <button className="link" onClick={() => setOpen(!open)}>
          {open ? "hide" : "show"} the audit trail ({item.steps.length} steps)
        </button>
      )}
      {open &&
        item.steps.map((s, i) => (
          <div key={i} className="step" title={s.result}>
            {s.result === undefined ? `→ ${s.tool}(${Object.values(s.args ?? {}).join(", ")})` : `← ${s.tool}: ${s.result}`}
          </div>
        ))}
    </article>
  );
}
