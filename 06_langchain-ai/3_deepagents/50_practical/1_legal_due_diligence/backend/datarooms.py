"""The virtual data room: the deals and their contracts (a stand-in for
Intralinks, Datasite or a SharePoint folder). Plain files in ./data.
"""

import json
from pathlib import Path

DATA = Path(__file__).parent / "data"
ROOMS: dict[str, dict] = json.loads((DATA / "datarooms.json").read_text())


def files(dataroom_id: str) -> dict[str, str]:
    """{"CUS-01_bohemia_retail_msa.txt": "MASTER SUBSCRIPTION AGREEMENT ...", ...}"""
    return {p.name: p.read_text() for p in sorted((DATA / "datarooms" / dataroom_id).glob("*.txt"))}
