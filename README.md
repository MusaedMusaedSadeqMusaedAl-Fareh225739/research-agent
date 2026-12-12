# Research agent

Reads new AI papers, tests the best one on this PC's GPU, and publishes the result when every check passes.

```
arXiv ──► pick (local qwen3:14b, free) ──► research run (Claude Opus 5.5, own repo)
      ──► checks (code) + review (Claude Sonnet 5.5) ──► publish (GitHub repo + research blog) or hold
      ──► weekly digest in digests/
```

## What runs without you
- Picks a paper, reads it, checks existing implementations, writes a plan, implements, runs experiments, writes
  README + blog post. Protocol: `workspace/CLAUDE.md`.
- Publishes **only if all checks pass**: status file valid, required files present, tests pass, every % / decimal
  in README and post is found in `results/results.json`, all work committed, no secrets, no files over 50 MB,
  no AI co-author line anywhere in git history, and an independent reviewer model scores it ≥ 7.
- Publishing is plain code (`ra/publish.py`), never the model. The agent itself cannot push or run `gh`.

## What stays with you
- Cross-posting to Medium / LinkedIn: each digest entry points to the ready `POST.md`.
- Anything held: the digest says which check failed.

## No AI attribution
`workspace/.claude/settings.json` turns off Claude Code's co-author line, `hooks/commit-msg` strips any that slip
through (applied to the agent's git only), and the checks refuse to publish a history that contains one.

## Setup
No API key: the agent runs the `claude` command (Claude Code) on your Claude subscription login, so runs count
against your subscription's usage limits. Stay logged in (`claude` → `/login` if it ever asks).

1. Try it: `.\run.ps1 --dry-run` (scout and pick only), then `.\run.ps1 --no-publish` (one full run, result held).
2. Schedule: `.\register-task.ps1` (Monday and Thursday 02:00).

`max_budget_usd` in `config.toml` caps the estimated usage per paper (default $8 equivalent).
