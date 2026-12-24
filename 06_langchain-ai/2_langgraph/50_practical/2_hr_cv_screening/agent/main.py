"""Screen every CV of one job opening, then exit - the program in each Kubernetes Job.

    uv run main.py            # OPN-101, the Python engineer: 6 CVs
    uv run main.py OPN-102    # the QA engineer: 4 CVs

In a Job the backend sets OPENING_ID, INPUT_URL (where to get the CVs),
PROGRESS_URL (where to report each finished step - the UI draws the graph live),
RESULT_URL and RESULT_TOKEN (where to send the shortlist). In the terminal
the CVs come from ../backend/data and the result is only printed.
Exit code 0 = done. Any error = exit code 1 = the Job tries again.
"""

import json
import os
import sys
import time

import httpx

from graph import build_graph

START = time.time()
opening_id = sys.argv[1] if sys.argv[1:] else os.environ.get("OPENING_ID", "OPN-101")
# how many CVs the model reads at the same time - the model server must keep up
max_concurrency = int(os.environ.get("MAX_CONCURRENCY", "4"))



def report(step: dict) -> None:
    """Tell the backend that a step is done. Best effort: a lost step only dims the UI, it must not fail the Job."""
    if not os.environ.get("PROGRESS_URL"):
        return
    try:
        httpx.post(os.environ["PROGRESS_URL"], json=step, headers={"X-Result-Token": os.environ.get("RESULT_TOKEN", "")},
                   timeout=5).raise_for_status()
    except httpx.HTTPError as error:
        print(f"progress not sent: {error}")


graph = build_graph()
final = {}
for update in graph.stream({"opening_id": opening_id}, {"max_concurrency": max_concurrency}, stream_mode="updates"):
    for node, output in update.items():
        output = output or {}
        final |= {k: v for k, v in output.items() if k != "results"}
        if node == "load":
            print(f"[{time.time() - START:5.1f}s] load: {output['opening']['title']} - {len(output['cvs'])} CVs, "
                  f"personal lines removed")
            report({"node": node, "cvs": [cv["cv_id"] for cv in output["cvs"]]})
        elif node == "screen_cv":
            r = output["results"][0]
            final.setdefault("results", []).append(r)
            dropped = [rid for rid, c in r["checks"].items() if c["dropped"]]
            print(f"[{time.time() - START:5.1f}s] screen_cv {r['cv_id']}: score {r['score']:3d} "
                  f"{'qualified' if r['qualified'] else 'not qualified'}"
                  + (f" · evidence not in the CV for {', '.join(dropped)}" if dropped else ""))
            report({"node": node, "cv_id": r["cv_id"]})
        else:
            print(f"[{time.time() - START:5.1f}s] {node}")
            report({"node": node})

print(f"\nSHORTLIST: {', '.join(final['shortlist']) or 'nobody'}\n\n{final['summary']}")
print(f"\n{len(final['results'])} CVs in {time.time() - START:.1f} s (max_concurrency={max_concurrency})")

# started by the web backend? Then send the result back. A failed POST = exit code 1 = a retry.
if os.environ.get("RESULT_URL"):
    result = {"opening_id": opening_id, "ranking": final["ranking"], "shortlist": final["shortlist"],
              "summary": final["summary"], "results": final["results"], "seconds": round(time.time() - START, 1)}
    httpx.post(os.environ["RESULT_URL"], json=result, headers={"X-Result-Token": os.environ.get("RESULT_TOKEN", "")},
               timeout=30).raise_for_status()
    print(f"sent to {os.environ['RESULT_URL']}")
elif "--json" in sys.argv:
    print(json.dumps(final["results"], indent=2))
