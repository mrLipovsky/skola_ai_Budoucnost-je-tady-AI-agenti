import { useEffect, useState } from "react";
import { api, type CvResult, type Opening, type Screening } from "./api";
import Graph from "./Graph";

const STATUS: Record<Screening["status"], { label: string; tone: string }> = {
  queued: { label: "Job starting", tone: "" },
  running: { label: "screening the CVs", tone: "warn" },
  done: { label: "shortlist ready", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

export default function App() {
  const [openings, setOpenings] = useState<Opening[]>([]);
  const [screenings, setScreenings] = useState<Screening[]>([]);
  const [runner, setRunner] = useState("");
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(""); // the screening the graph shows - the newest one, or a clicked card

  const load = () =>
    api<{ screenings: Screening[] }>("/api/screenings")
      .then((data) => {
        setScreenings(data.screenings);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the Job works on its own - the page only asks for the status every 2 seconds
  useEffect(() => {
    api<{ openings: Opening[] }>("/api/openings").then((data) => setOpenings(data.openings));
    api<{ runner: string }>("/api/health").then((h) => setRunner(h.runner));
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function screen(openingId: string) {
    await api<Screening>("/api/screenings", { opening_id: openingId })
      .then((s) => setSelected(s.id))
      .catch((e: Error) => setError(e.message));
    load();
  }

  async function reset() {
    if (!confirm("Delete every screening?")) return;
    await api("/api/admin/reset", {});
    load();
  }

  const byId = Object.fromEntries(openings.map((o) => [o.id, o]));
  const shown = screenings.find((s) => s.id === selected) ?? screenings[0];

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Pilsen Robotics <span className="sub">CV screening · LangGraph</span>
        </div>
        <span className="chip">{runner === "kubernetes" ? "one Kubernetes Job per opening" : "local: one process per opening"}</span>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>Openings</h2>
          {openings.map((o) => (
            <div className="card case" key={o.id} style={{ marginBottom: 14 }}>
              <div className="case-head">
                <span className="mono strong">{o.id}</span>
                <span className="badge">{o.cvs} CVs</span>
              </div>
              <div className="strong">{o.title}</div>
              <div className="dim">{o.location}</div>
              <div className="step">
                <b>Must:</b> {Object.entries(o.must_have).map(([id, t]) => `${id} ${t}`).join(" · ")}
              </div>
              <div className="step">
                <b>Nice:</b> {Object.entries(o.nice_to_have).map(([id, t]) => `${id} ${t}`).join(" · ")}
              </div>
              <button onClick={() => screen(o.id)}>Screen {o.cvs} CVs</button>
            </div>
          ))}
          <div className="hint">
            The model never sees a name, a birth year or a photo: the Job removes those lines in code. The names come back
            here, after the ranking. Nobody is rejected by the machine - you decide who is invited.
          </div>

          {shown && (
            <div className="card case" style={{ marginTop: 14 }}>
              <div className="kicker">
                The graph · {shown.opening_id} · {shown.job ?? "no Job yet"}
              </div>
              <Graph screening={shown} cvCount={byId[shown.opening_id]?.cvs ?? 0} />
              <div className="served">{STATUS[shown.status].label} · click a screening to see its graph</div>
            </div>
          )}
        </section>

        <section className="queue">
          <h2>Screenings</h2>
          {error && <div className="error">{error}</div>}
          {screenings.length === 0 && <div className="hint">Nothing screened yet. Pick an opening on the left.</div>}
          {screenings.map((s) => (
            <ScreeningCard
              key={s.id}
              screening={s}
              opening={byId[s.opening_id]}
              selected={s.id === shown?.id}
              onSelect={() => setSelected(s.id)}
            />
          ))}
        </section>
      </main>
    </div>
  );
}

function ScreeningCard({
  screening,
  opening,
  selected,
  onSelect,
}: {
  screening: Screening;
  opening?: Opening;
  selected: boolean;
  onSelect: () => void;
}) {
  const status = STATUS[screening.status];
  const r = screening.result;
  const rows: CvResult[] = r ? r.ranking.map((id) => r.results.find((x) => x.cv_id === id)!).filter(Boolean) : [];
  const ids = opening ? [...Object.keys(opening.must_have), ...Object.keys(opening.nice_to_have)] : [];

  return (
    <div className={`card case ${selected ? "selected" : ""}`} style={{ cursor: "pointer" }} onClick={onSelect}>
      <div className="case-head">
        <span className="mono strong">{screening.opening_id}</span>
        <span className="dim">{opening?.title}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        {screening.job ?? "no Job yet"}
        {screening.failed_pods ? ` · ${screening.failed_pods} failed pod(s), Kubernetes retries` : ""}
        {r && ` · ${r.results.length} CVs in ${r.seconds} s`}
      </div>
      {r && (
        <>
          <div className="report">{r.summary}</div>
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Candidate</th>
                <th>Score</th>
                {ids.map((id) => (
                  <th key={id}>{id}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={row.cv_id} style={r.shortlist.includes(row.cv_id) ? { background: "var(--ok-soft)" } : undefined}>
                  <td>{i + 1}</td>
                  <td>
                    <div className="strong">{row.name}</div>
                    <div className="mono dim">{row.cv_id}</div>
                  </td>
                  <td className="mono">
                    {row.score}
                    {!row.qualified && <div className="dim">must-have missing</div>}
                  </td>
                  {ids.map((id) => {
                    const c = row.checks[id];
                    const proof = [...(c?.jobs ?? []), ...(c?.evidence ?? [])].join("\n");
                    const ignored = c?.ignored?.length ? `\nIgnored (not in the CV, or only in the SUMMARY):\n${c.ignored.join("\n")}` : "";
                    return (
                      <td key={id} title={proof + ignored} className="mono">
                        {c?.met ? "✓" : "✗"}
                        {c?.years !== undefined && <span className="dim"> {c.years}y</span>}
                        {c?.ignored?.length ? <span style={{ color: "var(--warn)" }}> ⚑</span> : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="hint">Green = shortlist. Hover a cell for the proof. ⚑ = the model quoted something the code could not find in the CV.</div>
        </>
      )}
    </div>
  );
}
