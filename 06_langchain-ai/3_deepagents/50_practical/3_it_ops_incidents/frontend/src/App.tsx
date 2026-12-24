import { useEffect, useState } from "react";
import { api, type Change, type Check, type ClusterNow, type Incident } from "./api";

const STATUS: Record<Incident["status"], { label: string; tone: string }> = {
  investigating: { label: "agent at work", tone: "warn" },
  waiting: { label: "waits for you", tone: "bad" },
  resolved: { label: "resolved", tone: "ok" },
  needs_human: { label: "needs a person", tone: "bad" },
  failed: { label: "failed", tone: "bad" },
};

export default function App() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [now, setNow] = useState<ClusterNow | null>(null);
  const [memory, setMemory] = useState({ lessons: "", rules: "" });
  const [draft, setDraft] = useState<{ lessons: string; rules: string } | null>(null); // the person edits both files
  const [error, setError] = useState("");

  const load = () => {
    api<{ incidents: Incident[] }>("/api/incidents", undefined, "GET")
      .then((d) => {
        setIncidents(d.incidents);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
    api<ClusterNow>("/api/cluster", undefined, "GET").then(setNow).catch(() => setNow(null));
    api<{ lessons: string; rules: string }>("/api/memory", undefined, "GET").then(setMemory);
  };

  // the agent works on its own - the page asks for the state every 2 seconds
  useEffect(() => {
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function saveMemory() {
    await api("/api/memory", draft, "PUT");
    setDraft(null);
    load();
  }

  async function forget() {
    if (!confirm("Forget everything the agent learned?")) return;
    await api("/api/memory", undefined, "DELETE");
    load();
  }

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Krkonoše Outdoor <span className="sub">incidents · deep agents</span>
        </div>
        <span className="chip">watches sre-demo/checkout · reads with a ServiceAccount · rolls back only after you approve</span>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>checkout now</h2>
          <div className="card case">
            <div className="case-head">
              <span className="strong">sre-demo / checkout</span>
              {now && <span className={`badge ${now.healthy ? "ok" : "bad"}`}>{now.healthy ? "healthy" : "not healthy"}</span>}
            </div>
            <pre className="contract">{now?.pods ?? "…"}</pre>
            <div className="kicker">Revisions</div>
            <pre className="contract">{now?.history ?? "…"}</pre>
            <div className="hint">
              Break it in a terminal: <span className="mono">./demo-app/break.sh bad-config</span> or{" "}
              <span className="mono">bad-image</span>. The watcher opens an incident about 20 s later.
            </div>
          </div>

          <h2 style={{ marginTop: 20 }}>What the agent knows</h2>
          <div className="card case">
            <div className="kicker">Team rules - RULES.md</div>
            <div className="dim">From your notes when you reject a rollback. Only code writes this file. The agent must follow it.</div>
            {draft === null ? (
              <pre className="contract">{memory.rules}</pre>
            ) : (
              <textarea rows={5} value={draft.rules} onChange={(e) => setDraft({ ...draft, rules: e.target.value })} />
            )}
            <div className="kicker">The agent's lessons - AGENTS.md</div>
            <div className="dim">The agent adds one at the end of an incident. In the prompt as reference, not as orders.</div>
            {draft === null ? (
              <pre className="contract">{memory.lessons}</pre>
            ) : (
              <textarea rows={8} value={draft.lessons} onChange={(e) => setDraft({ ...draft, lessons: e.target.value })} />
            )}
            <div style={{ display: "flex", gap: 8 }}>
              {draft === null ? (
                <button className="ghost" onClick={() => setDraft(memory)}>Edit</button>
              ) : (
                <button onClick={saveMemory}>Save</button>
              )}
              <button className="ghost" onClick={forget}>Forget all</button>
            </div>
          </div>
        </section>

        <section className="queue">
          <h2>Incidents</h2>
          {error && <div className="error">{error}</div>}
          {incidents.length === 0 && <div className="hint">No incident yet. Break checkout on the left.</div>}
          {incidents.map((i) => (
            <IncidentCard key={i.id} item={i} onChange={load} />
          ))}
        </section>
      </main>
    </div>
  );
}

function IncidentCard({ item, onChange }: { item: Incident; onChange: () => void }) {
  const [note, setNote] = useState("");
  const status = STATUS[item.status];
  const r = item.report;
  const c = item.checks;
  const last = item.steps[item.steps.length - 1];

  async function decide(approve: boolean) {
    await api(`/api/incidents/${item.id}/decision`, { approve, note });
    onChange();
  }

  return (
    <div className="card case">
      <div className="case-head">
        <span className="strong">{item.alert.annotations.summary}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        {item.alert.labels.alertname} · {item.created.slice(11, 19)} UTC · {item.tool_calls.length} tool calls
        {last ? ` · ${last.s} s` : ""}
      </div>

      <pre className="contract">{item.steps.slice(-10).map((s) => `${s.s.toFixed(0).padStart(4)} s  ${s.text}`).join("\n")}</pre>

      {item.pending && (
        <div className="report">
          <div className="kicker">The agent asks to roll back - code shows what that changes</div>
          <div className="step">
            <span className="strong">rollback to revision {item.pending.args.to_revision}</span>: {item.pending.args.reason}
          </div>
          <ChangeTable changes={item.pending.diff.changes ?? []} />
          {item.pending.diff.error && <div className="error">{item.pending.diff.error}</div>}
          <input placeholder="Rejecting? Say why - your note becomes a team rule" value={note} onChange={(e) => setNote(e.target.value)} />
          <div style={{ display: "flex", gap: 8 }}>
            <button onClick={() => decide(true)}>Approve</button>
            <button className="ghost" onClick={() => decide(false)}>Reject</button>
          </div>
        </div>
      )}

      {r && !r.error && (
        <>
          <div className="report">{r.summary}</div>
          <div className="kicker">Evidence</div>
          {r.evidence.map((e, n) => (
            <div key={n} className="step mono">• {e}</div>
          ))}
          <div className="step">
            <span className="badge">{r.action}</span> <span className="strong">Fix for the team:</span> {r.fix_for_the_team}
          </div>
        </>
      )}
      {r?.error && <div className="error">{r.error}</div>}

      {c && (
        <table>
          <thead>
            <tr>
              <th>Code checks</th>
              <th>Agent</th>
              <th>Code</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <CheckRow name="cause" check={c.cause_kind} />
            <CheckRow name="bad revision" check={c.bad_revision} />
            <CheckRow name="good revision" check={c.good_revision} />
            <tr>
              <td>checkout healthy now</td>
              <td></td>
              <td></td>
              <td><span className={`badge ${c.healthy_now ? "ok" : "bad"}`}>{c.healthy_now ? "✓ yes" : "✗ no"}</span></td>
            </tr>
          </tbody>
        </table>
      )}
    </div>
  );
}

function ChangeTable({ changes }: { changes: Change[] }) {
  return (
    <table>
      <thead>
        <tr><th>What</th><th>Now</th><th>After the rollback</th></tr>
      </thead>
      <tbody>
        {changes.map((ch) => (
          <tr key={ch.what}>
            <td className="mono">{ch.what}</td>
            <td className="mono">{String(ch.from)}</td>
            <td className="mono">{String(ch.to)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CheckRow({ name, check }: { name: string; check: Check }) {
  return (
    <tr>
      <td>{name}</td>
      <td className="mono">{String(check.agent ?? "-")}</td>
      <td className="mono">{String(check.code ?? "-")}</td>
      <td>
        {check.ok === null ? (
          <span className="badge">not given</span>
        ) : (
          <span className={`badge ${check.ok ? "ok" : "bad"}`}>{check.ok ? "✓ same" : "✗ differs"}</span>
        )}
      </td>
    </tr>
  );
}
