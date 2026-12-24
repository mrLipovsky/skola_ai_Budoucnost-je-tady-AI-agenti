import { useEffect, useState } from "react";
import { api, type Case, type Grading, type Run } from "./api";

const STATUS: Record<Run["status"], { label: string; tone: string }> = {
  queued: { label: "Job starting", tone: "" },
  running: { label: "agents at work", tone: "warn" },
  done: { label: "report ready", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

const ELEMENTS = [
  ["patient", "identifiable patient"],
  ["reporter", "identifiable reporter"],
  ["suspect_product", "suspect product"],
  ["adverse_reaction", "adverse reaction"],
] as const;

export default function App() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [cases, setCases] = useState<Case[]>([]);
  const [week, setWeek] = useState("2026-10-12");
  const [doctor, setDoctor] = useState(() => localStorage.getItem("doctor") ?? "");
  const [error, setError] = useState("");

  const load = () => {
    api<{ runs: Run[] }>("/api/runs")
      .then((d) => {
        setRuns(d.runs);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
    api<{ cases: Case[] }>("/api/cases").then((d) => setCases(d.cases));
  };

  // the Job works on its own - the page asks for the progress every 2 seconds
  useEffect(() => {
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function start() {
    await api("/api/runs", { start: week }).catch((e: Error) => setError(e.message));
    load();
  }

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Sněžka Pharma <span className="sub">literature monitoring · semaglutide · deep agents</span>
        </div>
        <span className="chip">every Monday 06:00 a CronJob checks last week · a doctor decides every case</span>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>Weekly checks</h2>
          <div className="card case">
            <div className="step">
              Week from <input type="date" value={week} onChange={(e) => setWeek(e.target.value)} /> (7 days)
            </div>
            <button onClick={start}>Check this week now</button>
            <div className="hint">
              PubMed, papers that entered in that week. 2026-10-12 is the test week: 60 papers, 2 cases a person found.
            </div>
          </div>
          {error && <div className="error">{error}</div>}
          {runs.map((r) => (
            <RunCard key={r.id} run={r} />
          ))}
        </section>

        <section className="queue">
          <h2>The doctor's queue</h2>
          <div className="card case">
            <div className="step">
              Signed in as <input placeholder="your name" value={doctor} onChange={(e) => {
                setDoctor(e.target.value);
                localStorage.setItem("doctor", e.target.value);
              }} />
            </div>
            <div className="hint">A case goes to the authority only after you confirm it. Your name and note are kept.</div>
          </div>
          {cases.length === 0 && <div className="hint">No case yet. Run a check on the left.</div>}
          {cases.map((c) => (
            <CaseCard key={c.id} item={c} doctor={doctor} onChange={load} />
          ))}
        </section>
      </main>
    </div>
  );
}

function RunCard({ run }: { run: Run }) {
  const status = STATUS[run.status];
  const r = run.result;
  const grader = r?.grader ?? run.progress.grader;
  const last = run.progress.events[run.progress.events.length - 1];
  const counts = r ? r.report.triage.reduce<Record<string, number>>((n, t) => ({ ...n, [t.decision]: (n[t.decision] ?? 0) + 1 }), {}) : {};

  return (
    <div className="card case">
      <div className="case-head">
        <span className="strong">{run.week[0]} – {run.week[1]}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        by {run.trigger} · {run.job ?? "no Job yet"}
        {run.failed_pods ? ` · ${run.failed_pods} failed pod(s), Kubernetes retries` : ""}
        {r ? ` · ${r.seconds} s` : last ? ` · ${last.seconds} s: ${last.text}` : ""}
      </div>
      {r && (
        <>
          <div className="report">{r.report.summary}</div>
          <div className="step">
            {r.checks.triaged} of {r.checks.papers} papers triaged ·{" "}
            {Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(" · ")}
          </div>
        </>
      )}
      {run.progress.assessed.length > 0 && (
        <div>
          <div className="kicker">The case assessor, one paper each</div>
          {run.progress.assessed.map((a) => (
            <div key={a.pmid} className="step">
              <span className={`badge ${a.verdict === "valid_case" ? "warn" : ""}`}>{a.verdict}</span>{" "}
              <span className="mono">{a.pmid}</span> <span className="dim">{a.reason}</span>
            </div>
          ))}
        </div>
      )}
      {grader.length > 0 && <GraderBox grader={grader} />}
      {r && r.checks.problems.length > 0 && (
        <div>
          <div className="kicker">Code found</div>
          {r.checks.problems.map((p) => (
            <div key={p} className="step error">{p}</div>
          ))}
        </div>
      )}
    </div>
  );
}

function GraderBox({ grader }: { grader: Grading[] }) {
  return (
    <div>
      <div className="kicker">The grader (RubricMiddleware) - {grader.length} round(s)</div>
      {grader.map((g, i) => (
        <div key={i} className="step">
          <span className={`badge ${g.result === "satisfied" ? "ok" : g.result === "needs_revision" ? "warn" : "bad"}`}>{g.result}</span>{" "}
          <span className="dim">{g.explanation}</span>
          {g.gaps.map((gap) => (
            <div key={gap} className="dim mono">↳ {gap}</div>
          ))}
        </div>
      ))}
    </div>
  );
}

function CaseCard({ item, doctor, onChange }: { item: Case; doctor: string; onChange: () => void }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const a = item.assessment;

  async function decide(decision: "confirmed" | "rejected") {
    await api(`/api/cases/${item.id}/decision`, { decision, doctor, note })
      .then(onChange)
      .catch((e: Error) => setError(e.message));
  }

  return (
    <div className="card case">
      <div className="case-head">
        <a className="strong" href={`https://pubmed.ncbi.nlm.nih.gov/${item.pmid}/`} target="_blank" rel="noreferrer">
          PMID {item.pmid}
        </a>
        <span className={`badge ${item.status === "confirmed" ? "ok" : item.status === "rejected" ? "" : "warn"}`}>
          {item.status === "to_review" ? "to review" : item.status}
        </span>
      </div>
      <div className="step">{item.title}</div>
      <div className="report">
        <span className="strong">{a.reaction}</span> · {a.serious} - {a.reason}
      </div>
      <table>
        <thead>
          <tr><th>Element (GVP VI)</th><th>Quote from the abstract</th><th>Code</th></tr>
        </thead>
        <tbody>
          {ELEMENTS.map(([key, label]) => {
            const verdict = item.code_check.elements?.[key] ?? "?";
            return (
              <tr key={key}>
                <td>{label}</td>
                <td className="mono">{a[key].quote || "-"}</td>
                <td><span className={`badge ${verdict === "ok" ? "ok" : "bad"}`}>{verdict === "ok" ? "✓ found" : verdict}</span></td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {item.status === "to_review" ? (
        <>
          <input placeholder="a note (why - kept with your decision)" value={note} onChange={(e) => setNote(e.target.value)} />
          <div style={{ display: "flex", gap: 8 }}>
            <button disabled={doctor.trim().length < 2} onClick={() => decide("confirmed")}>Confirm the case</button>
            <button className="ghost" disabled={doctor.trim().length < 2} onClick={() => decide("rejected")}>Not a case</button>
          </div>
          {doctor.trim().length < 2 && <div className="hint">Write your name above to decide.</div>}
        </>
      ) : (
        <div className="step dim">
          {item.status} by {item.decided_by} at {item.decided?.slice(0, 16).replace("T", " ")} UTC{item.note ? ` - ${item.note}` : ""}
        </div>
      )}
      {error && <div className="error">{error}</div>}
    </div>
  );
}
