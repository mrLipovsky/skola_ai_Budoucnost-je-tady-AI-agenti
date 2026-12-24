import { useEffect, useState } from "react";
import { api, type Analysis, type Check } from "./api";

const STATUS: Record<Analysis["status"], { label: string; tone: string }> = {
  queued: { label: "Job starting", tone: "" },
  running: { label: "analyst at work", tone: "warn" },
  done: { label: "answer ready", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

const TODO = { pending: "○", in_progress: "◐", completed: "●" };

export default function App() {
  const [questions, setQuestions] = useState<string[]>([]);
  const [files, setFiles] = useState<{ name: string; kb: number; rows: number }[]>([]);
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [question, setQuestion] = useState("");
  const [runner, setRunner] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    api<{ analyses: Analysis[] }>("/api/analyses")
      .then((data) => {
        setAnalyses(data.analyses);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the Job works on its own - the page only asks for the progress every 2 seconds
  useEffect(() => {
    api<{ questions: string[] }>("/api/questions").then((d) => {
      setQuestions(d.questions);
      setQuestion(d.questions[0]);
    });
    api<{ files: typeof files }>("/api/data").then((d) => setFiles(d.files));
    api<{ runner: string }>("/api/health").then((h) => setRunner(h.runner));
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function ask() {
    await api("/api/analyses", { question }).catch((e: Error) => setError(e.message));
    load();
  }

  async function reset() {
    if (!confirm("Delete every analysis?")) return;
    await api("/api/admin/reset", {});
    load();
  }

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Beskydy Grid <span className="sub">loss analysis · deep agents</span>
        </div>
        <span className="chip">
          {runner === "kubernetes" ? "a Job + a sandbox Pod per question" : "local: a process + a sandbox container per question"}
        </span>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>Ask the analyst</h2>
          <div className="card case">
            {questions.map((q) => (
              <button key={q} className="suggestion" style={{ whiteSpace: "normal" }} onClick={() => setQuestion(q)}>
                {q}
              </button>
            ))}
            <textarea rows={4} value={question} onChange={(e) => setQuestion(e.target.value)} />
            <button onClick={ask} disabled={question.trim().length < 10}>
              Ask
            </button>
          </div>
          <h2 style={{ marginTop: 20 }}>The data</h2>
          <div className="card case">
            {files.map((f) => (
              <div key={f.name} className="step">
                <span className="mono">{f.name}</span> <span className="dim">{f.rows.toLocaleString()} rows · {f.kb} KB</span>
              </div>
            ))}
            <div className="hint">
              6 districts, 180 smart meters, one row per day, January to October 2026. The agent gets a copy in its sandbox.
            </div>
          </div>
        </section>

        <section className="queue">
          <h2>Analyses</h2>
          {error && <div className="error">{error}</div>}
          {analyses.length === 0 && <div className="hint">No analysis yet. Ask a question on the left.</div>}
          {analyses.map((a) => (
            <AnalysisCard key={a.id} item={a} />
          ))}
        </section>
      </main>
    </div>
  );
}

function AnalysisCard({ item }: { item: Analysis }) {
  const status = STATUS[item.status];
  const r = item.result;
  const p = item.progress;
  const commands = p.events.filter((e) => e.text.startsWith("$ ")).slice(-6);
  const last = p.events[p.events.length - 1];

  return (
    <div className="card case">
      <div className="case-head">
        <span className="strong">{item.question}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        {item.job ?? "no Job yet"}
        {item.failed_pods ? ` · ${item.failed_pods} failed pod(s), Kubernetes retries` : ""}
        {r ? ` · ${r.seconds} s · ${Object.keys(r.scripts).length} scripts` : last ? ` · ${last.seconds} s: ${last.text}` : ""}
      </div>

      {p.todos.length > 0 && (
        <div>
          <div className="kicker">The agent's plan (write_todos)</div>
          {p.todos.map((t, i) => (
            <div key={i} className="step">
              {TODO[t.status] ?? "○"} {t.content}
            </div>
          ))}
        </div>
      )}

      {!r && commands.length > 0 && (
        <pre className="contract">{commands.map((c) => `${c.seconds.toFixed(0).padStart(4)} s  ${c.text}`).join("\n")}</pre>
      )}

      {r && (
        <>
          <div className="report">{r.analysis.answer}</div>
          <table>
            <thead>
              <tr>
                <th>{r.analysis.district} · {r.analysis.month}</th>
                <th>Agent</th>
                <th>Code</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <CheckRow name="loss %" check={r.checks.loss_pct} />
              <CheckRow name="baseline, Jan–Sep %" check={r.checks.baseline_loss_pct} />
              <tr>
                <td>extra loss explained</td>
                <td className="mono">{r.balance.explained_kwh.toLocaleString()} kWh</td>
                <td className="mono">{r.balance.extra_kwh.toLocaleString()} kWh</td>
                <td>
                  <span className={`badge ${r.balance.share >= 0.75 ? "ok" : "warn"}`}>{Math.round(r.balance.share * 100)} %</span>
                </td>
              </tr>
            </tbody>
          </table>

          <div className="kicker">Causes - each meter checked by code</div>
          {r.checks.causes.map((c, i) => (
            <div key={i} className="step">
              <span className="badge">{c.kind}</span> {c.what}
              {c.kwh != null && <span className="dim"> · {Math.round(c.kwh).toLocaleString()} kWh</span>}
              {Object.entries(c.verdicts).length > 0 && (
                <div className="dim mono">
                  {Object.entries(c.verdicts).map(([meter, verdict]) => (
                    <span key={meter} style={{ color: verdict.startsWith("ok") ? "var(--ok)" : "var(--bad)", marginRight: 10 }} title={verdict}>
                      {verdict.startsWith("ok") ? "✓" : "✗"} {meter}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}

          {Object.entries(r.charts).map(([path, src]) => (
            <figure key={path} style={{ margin: 0 }}>
              <img src={src} alt={path} style={{ maxWidth: "100%", borderRadius: 8 }} />
              <figcaption className="dim mono">{path}</figcaption>
            </figure>
          ))}

          <details>
            <summary className="dim">The {Object.keys(r.scripts).length} scripts the model wrote and ran in the sandbox</summary>
            {Object.entries(r.scripts).map(([path, code]) => (
              <div key={path}>
                <div className="mono strong">{path}</div>
                <pre className="contract">{code}</pre>
              </div>
            ))}
          </details>
        </>
      )}
    </div>
  );
}

function CheckRow({ name, check }: { name: string; check: Check }) {
  return (
    <tr>
      <td>{name}</td>
      <td className="mono">{check.agent.toFixed(2)}</td>
      <td className="mono">{check.code?.toFixed(2) ?? "?"}</td>
      <td>
        <span className={`badge ${check.ok ? "ok" : "bad"}`}>{check.ok ? "✓ same" : "✗ differs"}</span>
      </td>
    </tr>
  );
}
