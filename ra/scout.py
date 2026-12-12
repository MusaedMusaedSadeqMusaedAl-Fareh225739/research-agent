"""Find new arXiv papers and pick the best one to work on (the pick runs on the local GPU, free)."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

ATOM = "{http://www.w3.org/2005/Atom}"
UA = "research-agent/0.1 (personal research tool)"


@dataclass
class Paper:
    id: str
    title: str
    summary: str
    published: str
    categories: list[str]
    url: str


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_recent(categories: list[str], keywords: list[str], days_back: int, limit: int, seen: set[str]) -> list[Paper]:
    cats = " OR ".join(f"cat:{c}" for c in categories)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": f"({cats})", "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 400}
    )
    root = ET.fromstring(_get(url))
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
    kw = [k.lower() for k in keywords]
    out: list[Paper] = []
    for e in root.findall(f"{ATOM}entry"):
        pid = e.findtext(f"{ATOM}id", "").rsplit("/abs/", 1)[-1]
        base_id = re.sub(r"v\d+$", "", pid)
        published = e.findtext(f"{ATOM}published", "")
        if not pid or base_id in seen or datetime.fromisoformat(published.replace("Z", "+00:00")) < cutoff:
            continue
        title = " ".join(e.findtext(f"{ATOM}title", "").split())
        summary = " ".join(e.findtext(f"{ATOM}summary", "").split())
        text = f"{title} {summary}".lower()
        if not any(k in text for k in kw):
            continue
        out.append(Paper(base_id, title, summary, published[:10],
                         [c.get("term") for c in e.findall(f"{ATOM}category")], f"https://arxiv.org/abs/{base_id}"))
    return out[:limit]


TRIAGE_PROMPT = """You choose which new AI paper a solo engineer should reproduce or test this week.
His niche: RAG, LLM evaluation, efficient open-weight models. His machine: one 12 GB GPU, local models up to ~14B,
about one day of agent work. A good pick has a clear, testable claim, an experiment that fits that machine,
open data, and a result practitioners care about. Avoid papers that need large-scale training or closed APIs.

Score each paper 0-10 and give a one-line reason. Papers:
{papers}"""

SCHEMA = {
    "type": "object",
    "properties": {"scores": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "score": {"type": "number"}, "reason": {"type": "string"}},
        "required": ["id", "score", "reason"]}}},
    "required": ["scores"],
}


def triage(papers: list[Paper], ollama_url: str, model: str) -> list[dict]:
    """Rank papers with a local model. Returns [{id, score, reason}] best first."""
    ranked: list[dict] = []
    for i in range(0, len(papers), 15):  # small batches keep the local model accurate
        batch = papers[i:i + 15]
        listing = "\n\n".join(f"[{p.id}] {p.title}\n{p.summary[:900]}" for p in batch)
        body = json.dumps({"model": model, "stream": False, "think": False, "format": SCHEMA,
                           "options": {"temperature": 0}, "messages": [
                               {"role": "user", "content": TRIAGE_PROMPT.format(papers=listing)}]}).encode()
        req = urllib.request.Request(f"{ollama_url}/api/chat", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            content = json.loads(r.read())["message"]["content"]
        valid = {p.id for p in batch}
        ranked += [s for s in json.loads(content).get("scores", []) if s.get("id") in valid]
    return sorted(ranked, key=lambda s: -float(s["score"]))


def to_dict(p: Paper) -> dict:
    return asdict(p)


def fetch_by_id(pid: str) -> dict:
    root = ET.fromstring(_get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": pid})))
    e = root.find(f"{ATOM}entry")
    if e is None or not e.findtext(f"{ATOM}title"):
        raise SystemExit(f"arXiv paper {pid} not found")
    base_id = re.sub(r"v\d+$", "", e.findtext(f"{ATOM}id", "").rsplit("/abs/", 1)[-1])
    return asdict(Paper(base_id, " ".join(e.findtext(f"{ATOM}title", "").split()),
                        " ".join(e.findtext(f"{ATOM}summary", "").split()), e.findtext(f"{ATOM}published", "")[:10],
                        [c.get("term") for c in e.findall(f"{ATOM}category")], f"https://arxiv.org/abs/{base_id}"))
