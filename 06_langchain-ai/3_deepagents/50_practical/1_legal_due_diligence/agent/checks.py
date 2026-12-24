"""What code decides after the agents: is every quote real, where is it, which
flags an amendment removes, which documents to ask the seller for, and which
contracts need a consent before closing.

A lawyer who cites a clause that does not exist is in trouble. So the model
only gives the quote, and code finds it in the contract and reads the clause
number from there. A quote that code cannot find is kept, but marked - it
never counts as a red flag.

The same rule for an amendment: the model says "this deletes clause 14.2",
and code removes that flag only if the amendment really names clause 14.2.
"""

import re

RANK = {"high": 3, "medium": 2, "low": 1}
CONSENT_KINDS = {"change_of_control", "assignment"}
CLAUSE = re.compile(r"^(\d+\.\d+)\s")


def _norm(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def clauses(contract: str) -> list[tuple[str, str]]:
    """[("14.2", "if the provider undergoes ..."), ...] - a clause runs until the next number."""
    found: list[tuple[str, list[str]]] = [("-", [])]  # the title and the parties
    for line in contract.splitlines():
        match = CLAUSE.match(line)
        if match:
            found.append((match.group(1), [line[match.end():]]))
        else:
            found[-1][1].append(line)
    return [(number, _norm(" ".join(lines))) for number, lines in found]


def locate(quote: str, contract: str) -> str | None:
    """The clause number of the quote, or None if the words are not in the contract."""
    quote = CLAUSE.sub("", quote.strip().strip('"').strip())  # the model sometimes copies the number too
    # "A ... B": every part must be in the same clause, in this order
    parts = [_norm(p) for p in re.split(r"\.\.\.|…", quote)]
    parts = [p.strip(" .,;") for p in parts if len(p.strip(" .,;")) >= 12]
    if not parts:
        return None
    for number, text in clauses(contract):
        position = 0
        for part in parts:
            position = text.find(part, position)
            if position < 0:
                break
        else:
            return number
    return None


def name_of(path: str) -> str:
    """/dataroom/CUS-01_bohemia_retail_msa.txt -> CUS-01_bohemia_retail_msa.txt"""
    return path.strip().removeprefix("/dataroom/").strip(" .,")


def base_of(name: str, index: list[str]) -> str | None:
    """The contract of the index that a file belongs to, by its number: CUS-01-A1_... -> CUS-01_..."""
    number = name.split("_")[0].rsplit("-", 1)[0]
    return next((n for n in index if n.split("_")[0] == number), None)


def _flags(review: dict, text: str) -> list[dict]:
    flags = []
    for flag in review["flags"]:
        clause = locate(flag["quote"], text)
        flags.append({**flag, "clause": clause, "verified": clause is not None, "removed_by": None})
    return flags


def _risk(flags: list[dict]) -> str:
    live = [f for f in flags if f["verified"] and not f["removed_by"]]
    return max(live, key=lambda f: RANK[f["risk"]])["risk"] if live else "clean"


def removed_clauses(amendment: dict, base_text: str, text: str) -> list[str]:
    """The clauses of the base contract that the amendment removes - if code agrees.

    A clause counts only if it is in the base contract AND the amendment names it
    ("clause 14.2"). The model can mean well and still pick the wrong number."""
    numbers = {number for number, _ in clauses(base_text)}
    return [c for c in amendment.get("removes", [])
            if c in numbers and re.search(rf"\bclause {re.escape(c)}\b", text, re.IGNORECASE)]


def check(reviews: dict[str, dict], amendments: dict[str, dict], files: dict[str, str], index: list[str]) -> list[dict]:
    """One row per file: each contract of the index, then the amendments of that contract,
    then any file of the data room that belongs to no contract of the index."""
    rows: dict[str, dict] = {}
    for name in index:
        review = reviews.get(name)
        if review is None:
            rows[name] = {"file": name, "counterparty": "?", "risk": "not reviewed", "flags": [], "summary": "", "amends": None}
            continue
        flags = _flags(review, files[name])
        rows[name] = {**review, "file": name, "flags": flags, "risk": _risk(flags), "amends": None}
    for name in files:
        if name in index:
            continue
        base = base_of(name, index)
        review = amendments.get(name)
        counterparty = rows[base]["counterparty"] if base else "?"
        if review is None:
            rows[name] = {"file": name, "counterparty": counterparty, "risk": "not reviewed", "flags": [],
                          "summary": "", "amends": base}
            continue
        flags = _flags(review, files[name])
        rows[name] = {"file": name, "counterparty": counterparty, "flags": flags, "risk": _risk(flags),
                      "summary": review["summary"], "amends": base, "removes": []}
        if base:  # the amendment takes a flag away from its contract - only where code agrees
            gone = removed_clauses(review, files[base], files[name])
            rows[name]["removes"] = gone
            for flag in rows[base]["flags"]:
                if flag["verified"] and flag["clause"] in gone:
                    flag["removed_by"] = name
            rows[base]["risk"] = _risk(rows[base]["flags"]) if base in reviews else rows[base]["risk"]
    order = [n for name in index for n in [name] + [m for m in files if m not in index and base_of(m, index) == name]]
    return [rows[n] for n in order] + [rows[n] for n in rows if n not in order]


def requests(reviews: dict[str, dict], files: dict[str, str]) -> list[str]:
    """Code writes the request list for the seller: every document that a review names
    and the data room does not have."""
    lines, seen = [], set()
    for name, review in reviews.items():
        for doc in review.get("related", []):
            if doc.get("path") and name_of(doc["path"]) in files:
                continue
            key = (name, doc["name"].strip().lower())
            if key not in seen:
                seen.add(key)
                lines.append(f"{name.split('_')[0]}: {doc['name']} - {doc['why']}")
    return lines


def consents(rows: list[dict]) -> list[str]:
    """Code, not the model, writes the list of consents to get before closing."""
    needed = []
    for row in rows:
        for flag in row["flags"]:
            if flag["verified"] and not flag.get("removed_by") and flag["kind"] in CONSENT_KINDS and flag["risk"] != "low":
                needed.append(f"{row['file']}: written consent of {row['counterparty']} (clause {flag['clause']})")
                break
    return needed


def score(rows: list[dict], wanted_requests: list[str], expected: dict) -> list[str]:
    """Terminal only: what the agents found of what is planted (expected.json)."""
    by_file = {row["file"]: row for row in rows}
    found, missed = 0, []
    for name, planted in expected["flags"].items():
        clauses_found = {f["clause"] for f in by_file.get(name, {}).get("flags", []) if f["verified"]}
        for clause in planted:
            if clause in clauses_found:
                found += 1
            else:
                missed.append(f"{name.split('_')[0]} {clause}")
    total = sum(len(v) for v in expected["flags"].values())
    lines = [f"planted red flags found: {found} of {total}" + (f" - missed: {', '.join(missed)}" if missed else "")]
    for name, planted in expected["removed"].items():
        gone = {f["clause"] for f in by_file.get(name, {}).get("flags", []) if f.get("removed_by")}
        lines.append(f"flags an amendment removes: {len(gone & set(planted))} of {len(planted)} ({name.split('_')[0]} {', '.join(planted)})")
    for name, words in expected["requests"].items():
        hit = any(r.startswith(name.split("_")[0] + ":") and words in r.lower() for r in wanted_requests)
        extra = len(wanted_requests) - int(hit)
        lines.append(f"missing document requested: {'yes' if hit else 'NO'} ({name.split('_')[0]} {words})"
                     + (f" · {extra} more request(s)" if extra else ""))
    return lines
