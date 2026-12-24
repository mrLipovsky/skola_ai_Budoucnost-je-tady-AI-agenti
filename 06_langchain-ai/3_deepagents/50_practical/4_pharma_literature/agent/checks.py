"""What code checks after the agents and the grader - the facts, not the judgment.

    quotes     every quote of a case is in that paper's abstract, word for word
    coverage   every paper of the week is triaged exactly once
    product    the suspect-product quote names our product

The grader judges what code cannot: is this one patient? is the effect unwanted?
Code checks what the grader may only believe: is the quote really there?
"""

import re

ELEMENTS = ("patient", "reporter", "suspect_product", "adverse_reaction")


def _norm(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-")
    return re.sub(r"\s+", " ", text).strip().lower()


def found(quote: str, text: str) -> bool:
    """The quote is in the text: every part of "A ... B", in this order."""
    parts = [p.strip(" .,;\"'") for p in re.split(r"\.\.\.|…", _norm(quote))]
    parts = [p for p in parts if len(p) >= 4]
    position, text = 0, _norm(text)
    for part in parts:
        position = text.find(part, position)
        if position < 0:
            return False
    return bool(parts)


def check(report: dict, assessments: dict[str, dict], papers: dict[str, dict], drug: str) -> dict:
    """The cases are the case-assessor's valid_case answers - code takes them, not the lead."""
    triaged = [t["pmid"].strip() for t in report["triage"]]
    sent = [t["pmid"].strip() for t in report["triage"] if t["decision"] == "assessed"]
    not_sent = [pmid for pmid in sent if pmid not in assessments]
    missing = [pmid for pmid in papers if pmid not in triaged]
    twice = sorted({pmid for pmid in triaged if triaged.count(pmid) > 1})
    unknown = sorted({pmid for pmid in triaged if pmid not in papers})

    cases = []
    for case in (a for a in assessments.values() if a["verdict"] == "valid_case"):
        paper = papers.get(case["pmid"].strip())
        text = f"{paper['title']}\n{paper['abstract']}" if paper else ""
        verdicts = {}
        for name in ELEMENTS:
            element = case[name]
            if not element["present"] or not element["quote"]:
                verdicts[name] = "missing"
            else:
                verdicts[name] = "ok" if found(element["quote"], text) else "quote not in the abstract"
        if verdicts["suspect_product"] == "ok" and drug not in _norm(case["suspect_product"]["quote"]):
            verdicts["suspect_product"] = f"the quote does not name {drug}"
        cases.append({"pmid": case["pmid"], "elements": verdicts,
                      "ok": paper is not None and all(v == "ok" for v in verdicts.values())})

    problems = [f"{pmid}: not triaged" for pmid in missing] + [f"{pmid}: triaged twice" for pmid in twice] + \
               [f"{pmid}: triaged 'assessed', but never sent to the case-assessor" for pmid in not_sent] + \
               [f"{pmid}: not a paper of this week" for pmid in unknown] + \
               [f"case {c['pmid']} {name}: {v}" for c in cases for name, v in c["elements"].items() if v != "ok"]
    return {"papers": len(papers), "triaged": len(set(triaged) & set(papers)), "missing": missing,
            "not_sent": not_sent, "cases": cases, "problems": problems}


def score(assessments: dict[str, dict], expected: dict) -> dict:
    """Terminal only: the cases a person found in the test week (expected.json)."""
    want = set(expected["cases"])
    got = {pmid for pmid, a in assessments.items() if a["verdict"] == "valid_case"}
    return {"found": sorted(want & got), "missed": sorted(want - got), "extra": sorted(got - want)}
