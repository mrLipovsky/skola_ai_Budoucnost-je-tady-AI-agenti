// The graph, live, as a small SVG flow chart: top to bottom, like the arrows in ../backend/graph.py.
// The graph never changes, so every node has a fixed place - no layout library needed.
// It shows ONE customer message: each message goes through the router again.

const W = 340; // the drawing is scaled to the card width
const H = 24; // node height

type Node = { x: number; y: number; w: number };

const NODES: Record<string, Node> = {
  __start__: { x: 170, y: 8, w: 0 },
  router: { x: 170, y: 52, w: 64 },
  billing: { x: 50, y: 116, w: 64 },
  tech: { x: 128, y: 116, w: 48 },
  sales: { x: 202, y: 116, w: 52 },
  human: { x: 288, y: 116, w: 60 },
  check: { x: 128, y: 180, w: 56 },
  staff: { x: 288, y: 180, w: 52 },
  __end__: { x: 170, y: 236, w: 0 },
};

const TEAMS = ["billing", "tech", "sales"]; // a LangChain agent each, then the check
const BRANCHES = [...TEAMS, "human"]; // the router picks ONE of them

// [from, to, conditional]: a dashed edge = picked at run time
const EDGES: [string, string, boolean][] = [
  ["__start__", "router", true],
  ["__start__", "staff", true], // in a hand-over: no router - around the right side, see DIRECT
  ...BRANCHES.map((b): [string, string, boolean] => ["router", b, true]),
  ...TEAMS.map((t): [string, string, boolean] => [t, "check", false]),
  ["check", "__end__", true],
  ["human", "staff", false],
  ["staff", "__end__", false],
];

// START -> staff goes around human, into the right side of staff
const DIRECT = `M174,8 C340,8 344,${NODES.staff.y} ${NODES.staff.x + NODES.staff.w / 2 + 2},${NODES.staff.y}`;

export type Run = {
  steps: string[]; // the finished steps of this message, in order
  department: string | null; // what the router picked
  retry: boolean; // check took the reply back - the team runs again
  failed: boolean;
  waiting: boolean; // the staff node waits for a person (interrupt)
};

export default function Graph({ run, busy }: { run: Run; busy: boolean }) {
  const { steps, department, waiting } = run;
  const last = steps.at(-1);
  const direct = department === "staff"; // the chat is with a person: START -> staff
  const ended = !busy && !run.failed && !waiting && (last === "staff" || (last === "check" && !run.retry));
  const finished = new Set(["__start__", ...steps, ...(ended ? ["__end__"] : [])]);
  const path = ["__start__", ...steps, ...(waiting ? ["staff"] : []), ...(ended ? ["__end__"] : [])];
  const taken = new Set(path.slice(1).map((to, i) => `${path[i]}-${to}`));

  // the step that runs now: it follows from the last finished one
  const next = !busy
    ? null
    : !last
      ? direct
        ? "staff"
        : "router"
      : last === "router"
        ? department
        : last === "human"
          ? "staff"
          : TEAMS.includes(last)
            ? "check"
            : last === "check" && run.retry
              ? department
              : null;

  const handover = department === "human" || direct;
  const state = (node: string) => {
    if (node === "staff" && waiting) return "waiting";
    if (node === next) return "running";
    if (finished.has(node)) return "done";
    if (department && BRANCHES.includes(node) && node !== department) return "skipped";
    if (handover && node === "check") return "skipped";
    if (direct && node === "router") return "skipped";
    if (department && !handover && node === "staff") return "skipped";
    return "";
  };

  const edgeState = (from: string, to: string) => {
    if (taken.has(`${from}-${to}`)) return "done";
    if (state(to) === "skipped" || state(from) === "skipped") return "skipped";
    return "";
  };

  const times = (node: string) => steps.filter((s) => s === node).length;

  return (
    <svg className="flow" viewBox={`0 0 ${W} 244`} role="img" aria-label="The support graph">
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
        const y1 = a.y + (a.w ? H / 2 : 4);
        const y2 = b.y - (b.w ? H / 2 : 4) - 1;
        const mid = (y1 + y2) / 2;
        const tone = edgeState(from, to);
        const direct = from === "__start__" && to === "staff";
        return (
          <path
            key={`${from}-${to}`}
            id={direct ? "direct" : undefined}
            d={direct ? DIRECT : `M${a.x},${y1} C${a.x},${mid} ${b.x},${mid} ${b.x},${y2}`}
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

      <text x={NODES.router.x - NODES.router.w / 2 - 8} y={NODES.router.y + 4} textAnchor="end" className="flow-note">
        the model picks one
      </text>
      <text className="flow-note" dy={-3}>
        <textPath href="#direct" startOffset="34%">
          with a person
        </textPath>
      </text>
      <text x={NODES.staff.x} y={NODES.staff.y + 24} textAnchor="middle" className="flow-note">
        a person answers
      </text>
      <text y={NODES.check.y - 4} className="flow-note">
        <tspan x={4}>a credit with no</tspan>
        <tspan x={4} dy={12}>tool call: back to</tspan>
        <tspan x={4} dy={12}>the team, once</tspan>
      </text>
    </svg>
  );
}
