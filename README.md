# Research Agent

**An autonomous agent that reads new AI papers, tests their main claim on a single GPU, and publishes the result, including when the paper does not hold up.**

[![CI](https://github.com/MusaedMusaedSadeqMusaedAl-Fareh225739/research-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/MusaedMusaedSadeqMusaedAl-Fareh225739/research-agent/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.12-blue)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

Most "paper implementation" repos are written once and never checked. This agent runs on a schedule and treats
every paper the same way: state the claim, plan the test before writing code, run it, and publish only what the
evidence supports. A failed reproduction is published as plainly as a successful one.

```
arXiv (cs.CL, cs.IR, cs.LG)
   │  new papers matching your topics
   ▼
pick ─────────── local model on your GPU (qwen3:14b via Ollama), free
   │  best paper for one GPU and about a day of work
   ▼
research ─────── Claude Opus 5.5 through Claude Code, in its own git repo
   │  read paper → check existing work → PLAN.md → code + tests → experiments → README + post
   ▼
checks ───────── plain code, then an independent reviewer (Claude Sonnet 5.5)
   │  tests pass · every number traceable · no secrets · reviewer score ≥ 7
   ▼
publish or hold ─ GitHub repo + research-log blog post, or held with the reason
   ▼
weekly digest
```

## What makes it trustworthy

| Rule | How it is enforced |
|---|---|
| Plan before results | The protocol requires `PLAN.md` (claim, experiment, what counts as reproduced / partial / failed) committed before any experiment runs. |
| No hand-typed numbers | Every % and decimal in the README and post must appear in `results/results.json`, written by code. Checked by `ra/gates.py`. |
| The writer never grades itself | A different model reviews the write-up against a fixed checklist and must score it ≥ 7. |
| The model cannot publish | The research model is denied `git push`, `git remote` and `gh`. Publishing is plain Python that runs only after every check passes. |
| No runaway runs | Experiments must be resumable and run detached; the whole research run stops after 8 hours and is held. |
| Honest failures | `failed` is a first-class status and is published like any other result. |
| Respect for patents | If a paper says its method is patented or patent pending, the code is published under PolyForm Noncommercial 1.0.0 with a patent notice instead of MIT. |

## Quick start

Needs Python 3.12, [Claude Code](https://claude.com/claude-code) (logged in; runs use your subscription, no API
key), [Ollama](https://ollama.com) with `qwen3:14b`, and the GitHub CLI for publishing.

```powershell
git clone https://github.com/MusaedMusaedSadeqMusaedAl-Fareh225739/research-agent
cd research-agent
py -m venv .venv; .venv\Scripts\pip install pytest

.\run.ps1 --dry-run        # find and pick a paper only: free, nothing written
.\run.ps1 --no-publish     # one full research run, result held for you
.\register-task.ps1        # run every Monday and Thursday at 02:00
```

Change topics, models, budgets and publishing in [`config.toml`](config.toml). The research protocol the agent
follows is [`workspace/CLAUDE.md`](workspace/CLAUDE.md).

## Layout

| Path | What it does |
|---|---|
| `run_cycle.py` | One cycle: scout → pick → research → checks → publish or hold → digest |
| `ra/scout.py` | arXiv API search and local-model triage |
| `ra/agent.py` | Runs `claude -p` for research and review; time limit stops the whole process tree |
| `ra/gates.py` | The publishing checks |
| `ra/publish.py` | Creates the GitHub repo and the research-log post |
| `workspace/CLAUDE.md` | The research protocol |
| `hooks/commit-msg` | Keeps AI attribution lines out of every commit the agent makes |

## Status

First research run in progress: an open re-implementation and component ablation of
*Fixed Memory, Long Context: Semantic Gravity Fields* (arXiv 2612.17084). Results will be linked here.

## License

MIT, by Musaed Al-Fareh. Published research repos may use a different licence, for example when a method is
patent pending.
