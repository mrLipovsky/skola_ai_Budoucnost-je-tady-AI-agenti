"""The applicant tracking system (ATS) - a stand-in for the real one.

It holds the openings and the CVs, WITH the personal data. The screener Job
asks for the CVs of one opening and removes the personal lines itself before
the model sees them. The names come back only in the UI, after the ranking.
"""

import json
from pathlib import Path

DATA = Path(__file__).parent / "data"
OPENINGS = json.loads((DATA / "openings.json").read_text())["openings"]


def cvs(opening_id: str) -> list[dict]:
    return [{"cv_id": path.stem, "text": path.read_text()}
            for path in sorted((DATA / "cvs").glob(f"CV-{opening_id[4:]}-*.txt"))]


def names() -> dict[str, str]:
    """cv_id -> the candidate's name, read from the 'Name:' line."""
    found = {}
    for path in (DATA / "cvs").glob("*.txt"):
        line = next((l for l in path.read_text().splitlines() if l.startswith("Name:")), "Name: ?")
        found[path.stem] = line.split(":", 1)[1].strip()
    return found
