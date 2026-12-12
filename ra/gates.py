"""Checks a project must pass before anything is published. Plain code, no model, except the final review."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
                    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
COAUTHOR = re.compile(r"co-authored-by:.*(claude|anthropic)|generated with.*claude", re.I)
REPORTED = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d+)?)\s?%|(?<![\w.])(0\.\d{2,})(?![\d]|\.\d)")
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)  # commands, versions and identifiers are not reported results


def _numbers_in(obj, acc: set[float]) -> set[float]:
    if isinstance(obj, bool):
        return acc
    if isinstance(obj, (int, float)):
        acc.add(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _numbers_in(v, acc)
    return acc


def untraceable_numbers(text: str, results: dict) -> list[str]:
    """Percentages and decimals in the write-up that no value in results.json explains."""
    vals = _numbers_in(results, set())
    bad = []
    for m in REPORTED.finditer(CODE.sub(" ", text)):
        pct, dec = m.group(1), m.group(2)
        x = float(pct) if pct else float(dec)
        nd = len((pct or dec).split(".")[1]) if "." in (pct or dec) else 0
        ok = any(abs(round(v * (100 if pct else 1), nd) - x) < 1e-9 or abs(round(v, nd) - x) < 1e-9 for v in vals)
        if not ok:
            bad.append(m.group(0).strip())
    return sorted(set(bad))


def check(project: Path) -> dict:
    """Returns {"passed": bool, "checks": {name: (ok, detail)}}."""
    c: dict[str, tuple[bool, str]] = {}

    status = {}
    try:
        status = json.loads((project / "STATUS.json").read_text(encoding="utf-8"))
        c["status"] = (status.get("status") in {"reproduced", "partial", "failed"}, str(status.get("status")))
    except Exception as e:  # noqa: BLE001
        c["status"] = (False, f"STATUS.json missing or invalid: {e}")

    for f in ("README.md", "POST.md", "PLAN.md", "LICENSE", "results/results.json"):
        c[f"file:{f}"] = ((project / f).is_file(), "present" if (project / f).is_file() else "missing")

    results = {}
    try:
        results = json.loads((project / "results/results.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    for f in ("README.md", "POST.md"):
        p = project / f
        if p.is_file() and results:
            bad = untraceable_numbers(p.read_text(encoding="utf-8"), results)
            c[f"numbers:{f}"] = (not bad, "all traceable to results.json" if not bad else f"not in results.json: {bad[:8]}")

    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=project, capture_output=True, text=True).stdout.split("\n")
    dirty = [d for d in dirty if d.strip()]
    has_commits = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project, capture_output=True).returncode == 0
    c["committed"] = (has_commits and not dirty, "all work committed" if has_commits and not dirty
                      else f"uncommitted: {dirty[:5]}" if dirty else "no commits")

    if (project / "tests").is_dir():
        py = project / ".venv/Scripts/python.exe"
        cmd = [str(py) if py.exists() else sys.executable, "-m", "pytest", "-q", "-x"]
        try:
            r = subprocess.run(cmd, cwd=project, capture_output=True, text=True, timeout=900)
            c["tests"] = (r.returncode == 0, (r.stdout.strip().splitlines() or ["no output"])[-1])
        except subprocess.TimeoutExpired:
            c["tests"] = (False, "timed out")
    else:
        c["tests"] = (False, "no tests/ folder")

    log = subprocess.run(["git", "log", "--format=%B"], cwd=project, capture_output=True, text=True).stdout
    c["no_ai_coauthor"] = (not COAUTHOR.search(log), "clean" if not COAUTHOR.search(log) else "AI attribution in history")

    files = subprocess.run(["git", "ls-files"], cwd=project, capture_output=True, text=True).stdout.split()
    leaks, big = [], []
    for f in files:
        p = project / f
        if p.stat().st_size > 50_000_000:
            big.append(f)
        elif p.stat().st_size < 2_000_000:
            try:
                if SECRET.search(p.read_text(encoding="utf-8", errors="ignore")):
                    leaks.append(f)
            except OSError:
                pass
    c["no_secrets"] = (not leaks, "clean" if not leaks else f"possible secrets in {leaks}")
    c["no_huge_files"] = (not big, "ok" if not big else f"files over 50 MB: {big}")

    return {"passed": all(ok for ok, _ in c.values()), "checks": c, "status": status}
