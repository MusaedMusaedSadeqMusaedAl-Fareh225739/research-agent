"""One research cycle: scout -> pick (local, free) -> research (Claude) -> gates -> publish or hold -> digest.

    py run_cycle.py --dry-run          # scout and pick only: no Claude cost, nothing published
    py run_cycle.py                    # full cycle on the best new paper
    py run_cycle.py --paper 2512.01234 # full cycle on a paper you choose
    py run_cycle.py --no-publish       # full cycle, but hold the result for you
"""
from __future__ import annotations

import argparse
import asyncio
import os
import json
import re
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

from ra import agent, gates, publish, scout

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state"
SEEN = STATE / "seen.json"


def log(msg: str) -> None:
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(ROOT / "logs" / f"{datetime.now():%Y-%m-%d}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def digest(entry: str) -> None:
    d = ROOT / "digests" / f"{datetime.now():%G-W%V}.md"
    if not d.exists():
        d.write_text(f"# Research digest, week {datetime.now():%G-W%V}\n", encoding="utf-8")
    with open(d, "a", encoding="utf-8") as f:
        f.write("\n" + entry + "\n")


def slugify(title: str, pid: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", title.lower()).split()[:6]
    return "-".join(words) + "-" + pid.replace(".", "")


async def check_and_review(project, cfg):
    result = gates.check(project)
    verdict = await agent.review(project, cfg["agent"]["reviewer_model"]) if result["passed"] else {"pass": False}
    result["checks"]["review"] = (bool(verdict.get("pass")), f"score {verdict.get('score')}; {verdict.get('problems')}")
    return result, verdict, all(ok for ok, _ in result["checks"].values())


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--paper")
    ap.add_argument("--no-publish", action="store_true")
    a = ap.parse_args()
    for d in ("state", "logs", "digests", "workspace/projects"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    cfg = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    seen = set(json.loads(SEEN.read_text())) if SEEN.exists() else set()

    if a.paper:
        found = scout.fetch_by_id(a.paper)
        pick, reason = found, "chosen by you"
    else:
        s = cfg["scout"]
        papers = scout.fetch_recent(s["categories"], s["keywords"], s["days_back"], s["max_candidates"], seen)
        log(f"scout: {len(papers)} new matching papers")
        if not papers:
            return 0
        ranked = scout.triage(papers, cfg["triage"]["ollama_url"], cfg["triage"]["model"])
        (STATE / f"triage-{datetime.now():%Y-%m-%d}.json").write_text(json.dumps(ranked, indent=1), encoding="utf-8")
        for r in ranked[:5]:
            log(f"  {r['score']:>4} {r['id']}  {r['reason'][:110]}")
        if not ranked:
            return 0
        by_id = {p.id: p for p in papers}
        pick, reason = scout.to_dict(by_id[ranked[0]["id"]]), ranked[0]["reason"]
    log(f"pick: {pick['id']} {pick['title']}  ({reason})")
    if a.dry_run:
        return 0

    project = ROOT / "workspace" / "projects" / slugify(pick["title"], pick["id"])
    project.mkdir(parents=True, exist_ok=False)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=project, check=True)
    (project / ".gitignore").write_text(".venv/\n__pycache__/\n*.pyc\n.cache/\ndata/raw/\n")
    seen.add(pick["id"])
    SEEN.write_text(json.dumps(sorted(seen)))

    hours = float(cfg["agent"].get("max_hours", 8))
    try:
        run = await asyncio.wait_for(agent.research(pick, project, cfg["agent"], log), timeout=hours * 3600)
    except asyncio.TimeoutError:
        log(f"research stopped: {hours:g}-hour limit reached")
        run = {"cost_usd": None, "subtype": "error_time_limit", "is_error": True, "summary": None}
    log(f"research finished: {run['subtype']}, cost ${run['cost_usd'] or 0:.2f}")

    result, verdict, passed = await check_and_review(project, cfg)
    for rnd in range(int(cfg["agent"].get("revise_rounds", 1))):
        if passed or not verdict.get("problems"):
            break
        log(f"review score {verdict.get('score')}: revision round {rnd + 1} for {len(verdict['problems'])} problems")
        try:
            rev = await asyncio.wait_for(agent.revise(project, verdict["problems"], cfg["agent"], log), timeout=2 * 3600)
            run["cost_usd"] = (run["cost_usd"] or 0) + (rev["cost_usd"] or 0)
        except asyncio.TimeoutError:
            log("revision stopped: 2-hour limit reached")
        result, verdict, passed = await check_and_review(project, cfg)
    for name, (ok, detail) in result["checks"].items():
        log(f"  {'PASS' if ok else 'FAIL'} {name}: {detail}")
    (project.parent / f"{project.name}.gates.json").write_text(json.dumps(result, indent=1, default=str))

    status = result.get("status") or {}
    pub = cfg["publish"]
    allowed = pub["auto"] and not a.no_publish and (status.get("status") != "failed" or pub["publish_failed"])
    links = ""
    if passed and allowed:
        patented, holder = publish.patent_info(project)
        if patented:
            publish.apply_patent_terms(project, pick["title"], pick["url"], holder, datetime.now().year)
            log(f"patent mentioned: published under PolyForm Noncommercial with notice ({holder})")
        repo = publish.publish_project(project, pub["github_owner"], status.get("headline", pick["title"]))
        post = publish.publish_post(project, repo, pub["github_owner"], pub["blog_repo"])
        links = f"- Repo: {repo}\n- Post: {post}\n- Cross-post: copy `{project / 'POST.md'}` to Medium/LinkedIn"
        log(f"published: {repo} | {post}")
    else:
        why = "gates failed" if not passed else "publishing off"
        links = f"- HELD ({why}). Project: `{project}`; see `{project.name}.gates.json`"
        log(f"held: {why}")
    cost = (run["cost_usd"] or 0) + (verdict.get("cost_usd") or 0)
    digest(f"## {pick['title']}\n- arXiv {pick['id']} · status: **{status.get('status', 'none')}** · cost ${cost:.2f}\n"
           f"- {status.get('headline', '')}\n{links}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):  # logs may contain any Unicode (e.g. a minus sign from the reviewer)
        stream.reconfigure(encoding="utf-8", errors="replace")
    if os.name == "nt":  # stop Windows from sleeping on idle during the run; ends with this process
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    sys.exit(asyncio.run(main()))
