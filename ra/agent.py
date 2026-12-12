"""The two Claude calls: the research run (Opus, with tools) and the independent review (Sonnet, no tools)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "hooks"


def _git_env() -> dict[str, str]:
    # Applies the commit-msg hook to the agent's git only: strips any AI co-author line from its commits.
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": HOOKS.as_posix()}


async def research(paper: dict, project: Path, cfg: dict, log) -> dict:
    rel = project.relative_to(ROOT / "workspace").as_posix()
    prompt = (
        f"Paper for this run: {paper['title']} ({paper['url']}).\n"
        f"Your project folder is `{rel}` (already a git repo). Work only inside it.\n"
        "Follow the research protocol in CLAUDE.md step by step and finish with STATUS.json."
    )
    options = ClaudeAgentOptions(
        model=cfg["model"],
        cwd=str(ROOT / "workspace"),
        setting_sources=["project"],  # loads workspace/CLAUDE.md and workspace/.claude/settings.json
        system_prompt={"type": "preset", "preset": "claude_code"},
        permission_mode=cfg["permission_mode"],
        disallowed_tools=["Bash(git push *)", "Bash(gh *)", "Bash(git remote *)"],
        max_budget_usd=float(cfg["max_budget_usd"]),
        max_turns=int(cfg["max_turns"]),
        env=_git_env(),
    )
    result = {"cost_usd": None, "subtype": None, "is_error": None, "summary": None}
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if getattr(block, "text", None):
                    log(block.text.strip()[:400])
        elif isinstance(msg, ResultMessage):
            result.update(cost_usd=msg.total_cost_usd, subtype=msg.subtype, is_error=msg.is_error, summary=msg.result)
    return result


REVIEW = """You are a strict technical reviewer. Below are a research project's results file, README and blog post.
Check: (1) every claim is supported by results.json, (2) limits are stated honestly, (3) the paper and its authors are
credited, (4) nothing is overstated or hype, (5) a reader could rerun it from the README, (6) it is worth an
engineer's time. Reply with JSON only: {{"pass": true|false, "score": 0-10, "problems": ["..."]}}.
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

    options = ClaudeAgentOptions(
        model=model, setting_sources=[], max_turns=1, max_budget_usd=1.0, cwd=str(project),
        disallowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch", "WebSearch", "Task"],
        system_prompt="Review the material given. Do not use tools.",
    )
    text, cost = "", None
    prompt = REVIEW.format(results=read("results/results.json", 20000), readme=read("README.md", 30000),
                           post=read("POST.md", 20000))
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, ResultMessage):
            text, cost = msg.result or "", msg.total_cost_usd
    m = re.search(r"\{.*\}", text, re.S)
    try:
        verdict = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        verdict = {}
    verdict.setdefault("pass", False)
    verdict["cost_usd"] = cost
    return verdict
