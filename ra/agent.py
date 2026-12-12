"""The two Claude runs, through the Claude Code CLI (`claude -p`), so they use your Claude subscription login.
No API key. Usage counts against your subscription's limits.

- research: Claude Opus 5.5 with tools, in the project folder
- review:   Claude Sonnet 5.5 without tools, grading the write-up it did not write
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "hooks"
DENY = ["Bash(git push *)", "Bash(gh *)", "Bash(git remote *)"]


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # never fall back to per-use billing; use the subscription login
    # Commit-msg hook for the agent's git only: strips any AI co-author line from its commits.
    env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": HOOKS.as_posix()})
    return env


def _claude() -> str:
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("The `claude` command was not found. Install Claude Code and log in with `claude`.")
    return exe


async def _run(args: list[str], prompt: str, cwd: Path, log=None) -> dict:
    """Runs `claude -p` with stream-json output; returns the final result event."""
    proc = await asyncio.create_subprocess_exec(
        _claude(), "-p", "--output-format", "stream-json", "--verbose", *args,
        cwd=str(cwd), env=_env(), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=50_000_000,
    )
    proc.stdin.write(prompt.encode("utf-8"))
    await proc.stdin.drain()
    proc.stdin.close()
    final: dict = {}
    try:
        await _read(proc, final, log)
    except asyncio.CancelledError:  # time limit reached: stop Claude and everything it started
        if os.name == "nt":
            await (await asyncio.create_subprocess_exec("taskkill", "/T", "/F", "/PID", str(proc.pid),
                                                        stdout=asyncio.subprocess.DEVNULL,
                                                        stderr=asyncio.subprocess.DEVNULL)).wait()
        else:
            proc.kill()
        raise
    err = (await proc.stderr.read()).decode("utf-8", "replace")
    await proc.wait()
    if not final:
        final = {"subtype": "error_no_result", "is_error": True, "result": err[-2000:]}
    return final


async def _read(proc, final: dict, log) -> None:
    async for raw in proc.stdout:
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant" and log:
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "text" and block.get("text", "").strip():
                    log(block["text"].strip()[:400])
                elif block.get("type") == "tool_use":
                    inp = block.get("input", {})
                    log(f"  > {block.get('name')} {str(inp.get('command') or inp.get('file_path') or inp.get('url') or '')[:160]}")
        elif ev.get("type") == "result":
            final.update(ev)


async def research(paper: dict, project: Path, cfg: dict, log) -> dict:
    rel = project.relative_to(ROOT / "workspace").as_posix()
    prompt = (
        f"Paper for this run: {paper['title']} ({paper['url']}).\n"
        f"Your project folder is `{rel}` (already a git repo). Work only inside it.\n"
        "Follow the research protocol in CLAUDE.md step by step and finish with STATUS.json."
    )
    args = ["--model", cfg["model"], "--permission-mode", cfg["permission_mode"],
            "--setting-sources", "project",  # workspace/CLAUDE.md + workspace/.claude/settings.json
            "--disallowed-tools", *DENY, "--max-budget-usd", str(cfg["max_budget_usd"]),
            "--no-session-persistence"]
    r = await _run(args, prompt, ROOT / "workspace", log)
    return {"cost_usd": r.get("total_cost_usd"), "subtype": r.get("subtype"), "is_error": r.get("is_error"),
            "summary": r.get("result")}


async def revise(project: Path, problems: list, cfg: dict, log) -> dict:
    """One revision round: hand the reviewer's problems back to the research model."""
    rel = project.relative_to(ROOT / "workspace").as_posix()
    listed = "\n".join(f"{i}. {p}" for i, p in enumerate(problems, 1))
    prompt = (
        f"Your project folder is `{rel}`. Its write-up was held by an independent reviewer. Problems found:\n\n"
        f"{listed}\n\n"
        "Fix every problem that is correct. Prefer making claims match the evidence over adding new experiments. "
        "If a fix needs a number, compute it with code and write it to results/results.json (short analyses only, "
        "for example a paired bootstrap or per-task coverage from the existing samples; no new long runs). "
        "If you think a problem is wrong, say why in PLAN.md's decision log instead of changing the text. "
        "Keep following CLAUDE.md. Commit when done."
    )
    args = ["--model", cfg["model"], "--permission-mode", cfg["permission_mode"], "--setting-sources", "project",
            "--disallowed-tools", *DENY, "--max-budget-usd", str(cfg.get("revise_budget_usd", 3.0)),
            "--no-session-persistence"]
    r = await _run(args, prompt, ROOT / "workspace", log)
    return {"cost_usd": r.get("total_cost_usd"), "subtype": r.get("subtype"), "is_error": r.get("is_error")}


REVIEW = """You are a strict technical reviewer. Below are a research project's results file, README and blog post.
Check: (1) every claim is supported by results.json, (2) limits are stated honestly, (3) the paper and its authors are
credited, (4) nothing is overstated or hype, (5) a reader could rerun it from the README, (6) it is worth an
engineer's time. Do not use any tools. Reply with JSON only: {{"pass": true|false, "score": 0-10, "problems": ["..."]}}.
Pass only if score >= 7 and there are no factual problems.

results/results.json:
{results}

README.md:
{readme}

POST.md:
{post}"""


async def review(project: Path, model: str) -> dict:
    def read(name: str, n: int) -> str:
        p = project / name
        return p.read_text(encoding="utf-8")[:n] if p.is_file() else "(missing)"

    prompt = REVIEW.format(results=read("results/results.json", 120000), readme=read("README.md", 30000),
                           post=read("POST.md", 20000))
    args = ["--model", model, "--setting-sources", "", "--no-session-persistence",
            "--disallowed-tools", "Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch", "WebSearch", "Task"]
    r = await _run(args, prompt, project)
    m = re.search(r"\{.*\}", r.get("result") or "", re.S)
    try:
        verdict = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        verdict = {}
    verdict.setdefault("pass", False)
    verdict["cost_usd"] = r.get("total_cost_usd")
    return verdict
