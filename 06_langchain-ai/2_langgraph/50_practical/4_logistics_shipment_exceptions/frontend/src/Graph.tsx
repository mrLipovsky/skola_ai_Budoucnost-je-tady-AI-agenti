// The graph, live, as a small SVG flow chart: top to bottom, like the arrows in ../backend/graph.py.
// The graph never changes, so every node has a fixed place - no layout library needed.

import type { EventRow } from "./api";

const W = 340; // the drawing is scaled to the card width
const H = 24; // node height

type Node = { x: number; y: number; w: number };

const NODES: Record<string, Node> = {
  __start__: { x: 170, y: 8, w: 0 },
  triage: { x: 170, y: 52, w: 72 },
  gather: { x: 170, y: 108, w: 72 },
  plan: { x: 130, y: 164, w: 64 },
  check: { x: 130, y: 220, w: 64 },
  escalate: { x: 250, y: 276, w: 84 },
  act: { x: 170, y: 332, w: 56 },
  __end__: { x: 170, y: 376, w: 0 },
};

// [from, to, conditional]: a dashed edge = the code picks it at run time
const EDGES: [string, string, boolean][] = [
  ["__start__", "triage", false],
  ["triage", "gather", false],
  ["gather", "plan", true],
  ["gather", "escalate", true],
  ["plan", "check", false],
  ["check", "plan", true], // the loop: a plan that breaks a rule goes back to the model
  ["check", "act", true],
  ["check", "escalate", true],
  ["escalate", "act", false],
  ["act", "__end__", false],
];

export default function Graph({ row }: { row: EventRow }) {
  const steps = row.steps;
  const finished = new Set(["__start__", ...steps]);
  if (row.status === "done") finished.add("__end__");
  const path = ["__start__", ...steps, ...(row.status === "done" ? ["__end__"] : [])];
  const taken = new Set(path.slice(1).map((to, i) => `${path[i]}-${to}`));

  const state = (node: string) => {
    if (row.next.includes(node)) return row.status === "waiting" ? "waiting" : row.status === "running" ? "running" : "";
    if (row.status === "running" && steps.length === 0 && node === "triage") return "running"; // before the first save
    if (finished.has(node)) return "done";
    if (row.status === "done" || row.status === "waiting") return "skipped"; // the run went another way
    return "";
  };

  const edgeState = (from: string, to: string) => {
    if (taken.has(`${from}-${to}`) || (finished.has(from) && state(to) === "waiting" && steps.at(-1) === from)) return "done";
    if (state(to) === "skipped" || state(from) === "skipped") return "skipped";
    return "";
  };

  const times = (node: string) => steps.filter((s) => s === node).length;

  return (
    <svg className="flow" viewBox={`0 0 ${W} 384`} role="img" aria-label="The exception graph">
      <defs>
        {["idle", "done"].map((tone) => (
          <marker key={tone} id={`arrow-${tone}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" className={`arrow ${tone}`} />
          </marker>
        ))}
      </defs>

      {EDGES.map(([from, to, conditional]) => {
        const a = NODES[from];
        const b = NODES[to];
        const tone = edgeState(from, to);
        let d: string;
        if (from === "check" && to === "plan") {
          // back up the left side: out of check, into plan
          const x1 = a.x - a.w / 2;
          const x2 = b.x - b.w / 2 - 1;
          d = `M${x1},${a.y} C${x1 - 40},${a.y} ${x2 - 40},${b.y} ${x2},${b.y}`;
        } else {
          const y1 = a.y + (a.w ? H / 2 : 4);
          const y2 = b.y - (b.w ? H / 2 : 4) - 1;
          const mid = (y1 + y2) / 2;
          d = `M${a.x},${y1} C${a.x},${mid} ${b.x},${mid} ${b.x},${y2}`;
        }
        return (
          <path
            key={`${from}-${to}`}
            d={d}
            className={`edge ${tone} ${conditional ? "conditional" : ""}`}
            markerEnd={`url(#arrow-${tone === "done" ? "done" : "idle"})`}
          />
        );
      })}

      {["__start__", "__end__"].map((node) => (
        <circle key={node} cx={NODES[node].x} cy={NODES[node].y} r={4} className={`terminal ${finished.has(node) ? "done" : ""}`} />
      ))}

      {Object.entries(NODES)
        .filter(([, n]) => n.w)
        .map(([name, n]) => (
          <g key={name} className={`flow-node ${state(name)}`}>
            <rect x={n.x - n.w / 2} y={n.y - H / 2} width={n.w} height={H} rx={6} />
            <text x={n.x} y={n.y} dominantBaseline="central" textAnchor="middle">
              {name}
              {times(name) > 1 && ` ×${times(name)}`}
            </text>
          </g>
        ))}

      <text x={4} y={186} className="flow-note">
        <tspan x={4}>a rule is</tspan>
        <tspan x={4} dy={12}>broken: a</tspan>
        <tspan x={4} dy={12}>new plan</tspan>
        <tspan x={4} dy={12}>(max 3)</tspan>
      </text>
      <text y={NODES.escalate.y - 4} className="flow-note">
        <tspan x={NODES.escalate.x + NODES.escalate.w / 2 + 6}>ops</tspan>
        <tspan x={NODES.escalate.x + NODES.escalate.w / 2 + 6} dy={12}>
          decides
        </tspan>
      </text>
    </svg>
  );
}
