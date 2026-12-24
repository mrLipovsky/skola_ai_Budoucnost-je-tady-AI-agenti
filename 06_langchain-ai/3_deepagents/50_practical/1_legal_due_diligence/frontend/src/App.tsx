import { useEffect, useState } from "react";
import { api, text, type ContractRow, type DataRoom, type Flag, type Review } from "./api";

const STATUS: Record<Review["status"], { label: string; tone: string }> = {
  queued: { label: "Job starting", tone: "" },
  running: { label: "agents at work", tone: "warn" },
  done: { label: "memo ready", tone: "ok" },
  failed: { label: "failed", tone: "bad" },
};

const RISK_TONE: Record<string, string> = { high: "bad", medium: "warn", low: "", clean: "ok", "not reviewed": "bad" };

export default function App() {
  const [rooms, setRooms] = useState<DataRoom[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [runner, setRunner] = useState("");
  const [error, setError] = useState("");
  const [open, setOpen] = useState<{ room: string; file: string; clause?: string | null; body: string } | null>(null);

  const load = () =>
    api<{ reviews: Review[] }>("/api/reviews")
      .then((data) => {
        setReviews(data.reviews);
        setError("");
      })
      .catch((e: Error) => setError(e.message));

  // the Job works on its own - the page only asks for the progress every 2 seconds
  useEffect(() => {
    api<{ datarooms: DataRoom[] }>("/api/datarooms").then((data) => setRooms(data.datarooms));
    api<{ runner: string }>("/api/health").then((h) => setRunner(h.runner));
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, []);

  async function review(roomId: string) {
    await api("/api/reviews", { dataroom_id: roomId }).catch((e: Error) => setError(e.message));
    load();
  }

  async function reset() {
    if (!confirm("Delete every review?")) return;
    await api("/api/admin/reset", {});
    load();
  }

  async function show(room: string, file: string, clause?: string | null) {
    const body = await text(`/api/datarooms/${room}/files/${encodeURIComponent(file)}`);
    setOpen({ room, file, clause, body });
  }

  const byId = Object.fromEntries(rooms.map((r) => [r.id, r]));

  return (
    <div>
      <header className="top">
        <div className="brand">
          <span className="logo">●</span> Morava Capital <span className="sub">due diligence · deep agents</span>
        </div>
        <span className="chip">{runner === "kubernetes" ? "one Kubernetes Job per data room" : "local: one process per data room"}</span>
        <button className="ghost" onClick={reset}>
          Reset demo
        </button>
      </header>

      <main className="layout">
        <section className="ops">
          <h2>Data rooms</h2>
          {rooms.map((r) => (
            <div className="card case" key={r.id} style={{ marginBottom: 14 }}>
              <div className="case-head">
                <span className="mono strong">{r.id}</span>
                <span className="badge">{r.files.length} contracts</span>
              </div>
              <div className="strong">{r.target}</div>
              <div className="dim">{r.deal}</div>
              <div className="dim">{r.buyer_note} Closing {r.closing}.</div>
              {r.files.map((f) => (
                <button key={f} className="link mono" onClick={() => show(r.id, f)}>
                  {f}
                </button>
              ))}
              <button onClick={() => review(r.id)}>Review {r.files.length} contracts</button>
            </div>
          ))}
          <div className="hint">
            The lead agent may not open a contract: a reviewer sub-agent reads each one in its own context and returns a
            short review. Code then finds every quote in the contract. A quote it cannot find never counts.
          </div>
        </section>

        <section className="queue">
          {open && <ContractView open={open} onClose={() => setOpen(null)} />}
          <h2>Reviews</h2>
          {error && <div className="error">{error}</div>}
          {reviews.length === 0 && <div className="hint">No review yet. Pick a data room on the left.</div>}
          {reviews.map((r) => (
            <ReviewCard key={r.id} review={r} room={byId[r.dataroom_id]} onShow={show} />
          ))}
        </section>
      </main>
    </div>
  );
}

function ReviewCard({ review, room, onShow }: { review: Review; room?: DataRoom; onShow: (room: string, file: string, clause?: string | null) => void }) {
  const status = STATUS[review.status];
  const r = review.result;
  const p = review.progress;
  const last = p.events[p.events.length - 1];

  return (
    <div className="card case">
      <div className="case-head">
        <span className="mono strong">{review.dataroom_id}</span>
        <span className="dim">{room?.target}</span>
        <span className={`badge ${status.tone}`}>{status.label}</span>
      </div>
      <div className="step dim">
        {review.job ?? "no Job yet"}
        {review.failed_pods ? ` · ${review.failed_pods} failed pod(s), Kubernetes retries` : ""}
        {r ? ` · ${r.contracts.length} contracts in ${r.seconds} s` : last ? ` · ${last.seconds} s: ${last.text}` : ""}
      </div>

      {!r && room && (
        // the index is the plan: one line per contract, lit by the Job's progress updates
        <div className="graph">
          {room.files.map((f) => {
            const state = p.reviewed.includes(f) ? "done" : p.started.includes(f) ? "waiting" : "";
            return (
              <span key={f} className={`node ${state}`} title={state === "done" ? "reviewed" : state ? "a reviewer reads it" : "waiting"}>
                {f.split("_")[0]}
              </span>
            );
          })}
        </div>
      )}

      {r && (
        <>
          <div className="report">{r.memo.summary}</div>
          <Lines title="Blockers (the lead agent)" lines={r.memo.blockers} />
          <Lines title="Consents before closing (code)" lines={r.consents} />
          <Lines title="Next steps" lines={r.memo.next_steps} />
          <table>
            <thead>
              <tr>
                <th>Contract</th>
                <th>Risk</th>
                <th>Red flags (clause found by code)</th>
              </tr>
            </thead>
            <tbody>
              {r.contracts.map((c) => (
                <ContractLine key={c.file} row={c} onShow={(clause) => onShow(review.dataroom_id, c.file, clause)} />
              ))}
            </tbody>
          </table>
          <div className="hint">Click a flag to see its clause. ⚑ = the model quoted words that are not in the contract: ignored.</div>
        </>
      )}
    </div>
  );
}

function Lines({ title, lines }: { title: string; lines: string[] }) {
  if (!lines.length) return null;
  return (
    <div>
      <div className="kicker">{title}</div>
      <ul style={{ margin: "4px 0", paddingLeft: 20 }}>
        {lines.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
    </div>
  );
}

function ContractLine({ row, onShow }: { row: ContractRow; onShow: (clause?: string | null) => void }) {
  return (
    <tr>
      <td>
        <button className="link mono" onClick={() => onShow()}>
          {row.file.split("_")[0]}
        </button>
        <div className="dim">{row.counterparty}</div>
      </td>
      <td>
        <span className={`badge ${RISK_TONE[row.risk]}`}>{row.risk}</span>
      </td>
      <td>
        {row.flags.length === 0 && <span className="dim">{row.risk === "not reviewed" ? "no review came back" : "none"}</span>}
        {row.flags.map((f, i) => (
          <FlagLine key={i} flag={f} onShow={() => onShow(f.clause)} />
        ))}
      </td>
    </tr>
  );
}

function FlagLine({ flag, onShow }: { flag: Flag; onShow: () => void }) {
  return (
    <div className="step" title={`"${flag.quote}"\n\n${flag.why}`} style={{ opacity: flag.verified ? 1 : 0.5 }}>
      <span className={`badge ${RISK_TONE[flag.risk]}`}>{flag.risk}</span> {flag.kind}{" "}
      {flag.verified ? (
        <button className="link mono" onClick={onShow}>
          § {flag.clause}
        </button>
      ) : (
        <span style={{ color: "var(--warn)" }}>⚑ quote not found</span>
      )}
      <div className="dim">{flag.why}</div>
    </div>
  );
}

function ContractView({ open, onClose }: { open: { file: string; clause?: string | null; body: string }; onClose: () => void }) {
  // mark the clause that code found: from "14.2 " to the next numbered line
  const lines = open.body.split("\n");
  let inClause = false;
  return (
    <div className="card case">
      <div className="case-head">
        <span className="mono strong">{open.file}</span>
        <button className="ghost" onClick={onClose}>
          Close
        </button>
      </div>
      <pre className="contract">
        {lines.map((line, i) => {
          if (/^\d+\.\d+\s/.test(line)) inClause = open.clause != null && line.startsWith(`${open.clause} `);
          else if (/^\d+\.\s/.test(line)) inClause = false;
          return (
            <div key={i} className={inClause ? "hit" : undefined}>
              {line || " "}
            </div>
          );
        })}
      </pre>
    </div>
  );
}
