// The graph, live, as a small SVG flow chart: top to bottom, like the arrows in ../agent/graph.py.
// The Job reports each finished step to the backend (POST /progress); the page polls it.
// Send makes one screen_cv branch per CV, so the middle row has as many nodes as the opening has CVs.

import type { Screening } from "./api";

const W = 340; // the drawing is scaled to the card width
const H = 24; // node height
const ROW = 124; // the screen_cv row

type Node = { x: number; y: number; w: number; label: string };

export default function Graph({ screening, cvCount }: { screening: Screening; cvCount: number }) {
  const progress = screening.progress ?? { steps: [], cvs: [], screened: [] };
  const all = screening.status === "done"; // the result is in: every step ran
  const cvs = progress.cvs.length ? progress.cvs : Array.from({ length: cvCount }, (_, i) => `CV-${i + 1}`);
  const slot = (W - 8) / Math.max(cvs.length, 1);

  const nodes: Record<string, Node> = {
    __start__: { x: 170, y: 8, w: 0, label: "" },
    load: { x: 170, y: 52, w: 56, label: "load" },
    ...Object.fromEntries(
      cvs.map((id, i) => [id, { x: 4 + slot * (i + 0.5), y: ROW, w: Math.min(72, slot - 6), label: `CV ${id.split("-").pop()}` }]),
    ),
    rank: { x: 170, y: 196, w: 56, label: "rank" },
    write_summary: { x: 170, y: 252, w: 112, label: "write_summary" },
    __end__: { x: 170, y: 296, w: 0, label: "" },
  };

  const edges: [string, string][] = [
    ["__start__", "load"],
    ...cvs.map((id): [string, string] => ["load", id]), // fan out: one Send per CV
    ...cvs.map((id): [string, string] => [id, "rank"]), // fan in: rank waits for every branch
    ["rank", "write_summary"],
    ["write_summary", "__end__"],
  ];

  const finished = new Set(all ? Object.keys(nodes) : ["__start__", ...progress.steps, ...progress.screened]);
  const running = screening.status === "running";
  const allScreened = cvs.every((id) => finished.has(id));

  const state = (node: string) => {
    if (finished.has(node)) return "done";
    if (!running) return "";
    if (node === "load") return "running";
    if (cvs.includes(node)) return finished.has("load") ? "running" : ""; // all branches at once (max_concurrency)
    if (node === "rank") return allScreened ? "running" : "";
    if (node === "write_summary") return finished.has("rank") ? "running" : "";
    return "";
  };

  return (
    <svg className="flow" viewBox={`0 0 ${W} 304`} role="img" aria-label="The screening graph">
      <defs>
        {["idle", "done"].map((tone) => (
          <marker key={tone} id={`arrow-${tone}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" className={`arrow ${tone}`} />
          </marker>
        ))}
      </defs>

      {edges.map(([from, to]) => {
        const a = nodes[from];
        const b = nodes[to];
        const y1 = a.y + (a.w ? H / 2 : 4);
        const y2 = b.y - (b.w ? H / 2 : 4) - 1;
        const mid = (y1 + y2) / 2;
        const tone = finished.has(from) && finished.has(to) ? "done" : "";
        return (
          <path
            key={`${from}-${to}`}
            d={`M${a.x},${y1} C${a.x},${mid} ${b.x},${mid} ${b.x},${y2}`}
            className={`edge ${tone} ${from === "load" ? "conditional" : ""}`}
            markerEnd={`url(#arrow-${tone === "done" ? "done" : "idle"})`}
          />
        );
      })}

      {["__start__", "__end__"].map((node) => (
        <circle key={node} cx={nodes[node].x} cy={nodes[node].y} r={4} className={`terminal ${finished.has(node) ? "done" : ""}`} />
      ))}

      {Object.entries(nodes)
        .filter(([, n]) => n.w)
        .map(([name, n]) => (
          <g key={name} className={`flow-node ${state(name)}`}>
            <rect x={n.x - n.w / 2} y={n.y - H / 2} width={n.w} height={H} rx={6} />
            <text x={n.x} y={n.y} dominantBaseline="central" textAnchor="middle">
              {n.label}
            </text>
          </g>
        ))}

      <text y={nodes.load.y - 6} className="flow-note">
        <tspan x={206}>Send: one screen_cv</tspan>
        <tspan x={206} dy={12}>per CV, at the same time</tspan>
      </text>
      <text x={206} y={nodes.rank.y + 4} className="flow-note">
        waits for every CV
      </text>
    </svg>
  );
}
