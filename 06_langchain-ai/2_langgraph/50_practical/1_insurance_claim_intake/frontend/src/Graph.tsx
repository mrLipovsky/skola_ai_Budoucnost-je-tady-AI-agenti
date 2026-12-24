// The graph, live, as a small SVG flow chart: top to bottom, like the arrows in ../backend/graph.py.
// The graph never changes, so every node has a fixed place - no layout library needed.

const W = 340; // the drawing is scaled to the card width
const H = 24; // node height

type Node = { x: number; y: number; w: number };

const NODES: Record<string, Node> = {
  __start__: { x: 170, y: 8, w: 0 },
  extract: { x: 170, y: 52, w: 84 },
  check_policy: { x: 56, y: 108, w: 104 },
  check_history: { x: 170, y: 108, w: 104 },
  assess_damage: { x: 284, y: 108, w: 104 },
  triage: { x: 170, y: 164, w: 84 },
  fast_track: { x: 95, y: 220, w: 100 },
  adjuster: { x: 215, y: 220, w: 100 },
  settle: { x: 170, y: 276, w: 84 },
  write_letter: { x: 170, y: 332, w: 104 },
  __end__: { x: 170, y: 376, w: 0 },
};

const CHECKS = ["check_policy", "check_history", "assess_damage"];
const BRANCHES = ["fast_track", "adjuster"]; // triage picks ONE of them

const EDGES: [string, string][] = [
  ["__start__", "extract"],
  ...CHECKS.map((c): [string, string] => ["extract", c]), // fan out: the three checks run at the same time
  ...CHECKS.map((c): [string, string] => [c, "triage"]), // fan in: triage waits for all three
  ...BRANCHES.map((b): [string, string] => ["triage", b]),
  ...BRANCHES.map((b): [string, string] => [b, "settle"]),
  ["settle", "write_letter"],
  ["write_letter", "__end__"],
];

const PARENTS = (node: string) => EDGES.filter(([, to]) => to === node).map(([from]) => from);

export default function Graph({ done, waiting, busy }: { done: string[]; waiting: boolean; busy: boolean }) {
  const finished = new Set(["__start__", ...done]);
  if (done.includes("write_letter")) finished.add("__end__");
  const taken = BRANCHES.find((b) => finished.has(b) || (b === "adjuster" && waiting));

  const state = (node: string) => {
    if (node === "adjuster" && waiting) return "waiting";
    if (finished.has(node)) return "done";
    if (taken && BRANCHES.includes(node) && node !== taken) return "skipped";
    // the next step: all parents finished, and the run still goes (a branch is unknown until triage picks it)
    if (busy && !BRANCHES.includes(node) && PARENTS(node).every((p) => finished.has(p))) return "running";
    return "";
  };

  const edgeState = (from: string, to: string) => {
    if (finished.has(from) && (finished.has(to) || state(to) === "waiting")) return "done";
    if (state(to) === "skipped") return "skipped";
    return "";
  };

  return (
    <svg className="flow" viewBox={`0 0 ${W} 384`} role="img" aria-label="The claim graph">
      <defs>
        {["idle", "done"].map((tone) => (
          <marker key={tone} id={`arrow-${tone}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" className={`arrow ${tone}`} />
          </marker>
        ))}
      </defs>

      {EDGES.map(([from, to]) => {
        const a = NODES[from];
        const b = NODES[to];
        const y1 = a.y + (a.w ? H / 2 : 4);
        const y2 = b.y - (b.w ? H / 2 : 4) - 1;
        const mid = (y1 + y2) / 2;
        const tone = edgeState(from, to);
        return (
          <path
            key={`${from}-${to}`}
            d={`M${a.x},${y1} C${a.x},${mid} ${b.x},${mid} ${b.x},${y2}`}
            className={`edge ${tone} ${from === "triage" ? "conditional" : ""}`}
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
            </text>
          </g>
        ))}

      <text x={W - 2} y={164} textAnchor="end" className="flow-note">
        picks one
      </text>
      <text y={NODES.adjuster.y - 4} className="flow-note">
        <tspan x={NODES.adjuster.x + NODES.adjuster.w / 2 + 6}>a person</tspan>
        <tspan x={NODES.adjuster.x + NODES.adjuster.w / 2 + 6} dy={12}>
          decides
        </tspan>
      </text>
    </svg>
  );
}
