"""PubMed through the NCBI E-utilities - free, no key needed (3 requests per second without one).

    search(drug, start, end)  -> the PMIDs that entered PubMed in that week
    fetch(pmids)              -> title, abstract, journal, year, publication types per paper

GVP Module VI: the marketing authorisation holder reviews the literature "no less
frequently than once a week". A week by ENTRY date (`edat`): when the record came
into PubMed, so no paper falls between two weekly searches.

The abstracts are not in this repo - they can be under the publisher's copyright.
The run fetches them, and keeps a copy in a local cache (CACHE_DIR, not in git).
"""

import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL = {"tool": "ai-agents-course", "email": os.environ.get("NCBI_EMAIL", "")}  # NCBI asks for both
CACHE = Path(os.environ.get("CACHE_DIR", Path(__file__).parent / ".cache"))


def _get(path: str, **params) -> httpx.Response:
    time.sleep(0.35)  # stay below 3 requests per second
    params = {**params, **{k: v for k, v in TOOL.items() if v}}
    return httpx.get(f"{EUTILS}/{path}", params=params, timeout=30).raise_for_status()


def search(drug: str, start: str, end: str, limit: int = 200) -> list[str]:
    """start, end: YYYY-MM-DD, both days included."""
    r = _get("esearch.fcgi", db="pubmed", term=drug, datetype="edat", retmode="json", retmax=limit,
             mindate=start.replace("-", "/"), maxdate=end.replace("-", "/"))
    return r.json()["esearchresult"]["idlist"]


def _text(node) -> str:
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def fetch(pmids: list[str]) -> list[dict]:
    papers = []
    for i in range(0, len(pmids), 100):
        root = ET.fromstring(_get("efetch.fcgi", db="pubmed", id=",".join(pmids[i:i + 100]), retmode="xml").content)
        for article in root.iter("PubmedArticle"):
            parts = article.findall(".//Abstract/AbstractText")
            abstract = "\n".join((f"{p.get('Label')}: " if p.get("Label") else "") + _text(p) for p in parts)
            papers.append({
                "pmid": _text(article.find(".//PMID")),
                "title": _text(article.find(".//ArticleTitle")),
                "abstract": abstract,
                "journal": _text(article.find(".//Journal/Title")),
                "year": _text(article.find(".//PubDate/Year")) or _text(article.find(".//PubDate/MedlineDate"))[:4],
                "types": [_text(t) for t in article.findall(".//PublicationType")],
            })
    return papers


def week(drug: str, start: str, end: str) -> list[dict]:
    """The papers of one week, from the cache if this week was fetched before."""
    path = CACHE / f"{drug}-{start}-{end}.json"
    if path.exists():
        return json.loads(path.read_text())
    papers = fetch(search(drug, start, end))
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(papers, indent=1, ensure_ascii=False))
    return papers
