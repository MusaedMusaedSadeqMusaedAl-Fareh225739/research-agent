"""Publishing is plain code, never the model: a GitHub repo per project plus a post on your research blog."""
from __future__ import annotations

import json
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(cmd: list[str], cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout.strip()


def _commit(cwd: Path, message: str) -> None:
    _run(["git", "add", "-A"], cwd)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=cwd).returncode != 0:
        _run(["git", "commit", "-q", "-m", message], cwd)  # no AI attribution, ever


def repo_name(slug: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")[:90]


def publish_project(project: Path, owner: str, description: str) -> str:
    name = repo_name(project.name)
    full = f"{owner}/{name}"
    exists = subprocess.run(["gh", "repo", "view", full], capture_output=True).returncode == 0
    if exists:
        raise RuntimeError(f"{full} already exists; not overwriting")
    _run(["gh", "repo", "create", full, "--public", "--source", str(project), "--remote", "origin",
          "--push", "--description", description[:340]])
    subprocess.run(["gh", "repo", "edit", full, "--add-topic", "paper-reproduction", "--add-topic", "llm"],
                   capture_output=True)
    return f"https://github.com/{full}"


def _ensure_blog(owner: str, blog: str) -> Path:
    local = ROOT / "state" / blog
    full = f"{owner}/{blog}"
    if (local / ".git").is_dir():
        _run(["git", "pull", "-q", "--rebase"], local)
        return local
    if subprocess.run(["gh", "repo", "view", full], capture_output=True).returncode == 0:
        _run(["gh", "repo", "clone", full, str(local)])
        return local
    (local / "docs" / "posts").mkdir(parents=True, exist_ok=True)
    (local / "docs" / "_config.yml").write_text("title: Research log\ndescription: Papers tested on one GPU, "
                                                "results published as they come.\ntheme: jekyll-theme-minimal\n")
    (local / "docs" / "index.md").write_text("# Research log\n\nNew AI papers, tested on a single 12 GB GPU with "
                                             "open models. Every result links to code you can rerun.\n\n"
                                             "<!-- posts -->\n", encoding="utf-8")
    (local / "README.md").write_text(f"# Research log\n\nPublished at https://{owner.lower()}.github.io/{blog}/\n")
    _run(["git", "init", "-q", "-b", "main"], local)
    _commit(local, "Start research log")
    _run(["gh", "repo", "create", full, "--public", "--source", str(local), "--remote", "origin", "--push",
          "--description", "Research log: new AI papers tested on one GPU"])
    subprocess.run(["gh", "api", "-X", "POST", f"repos/{full}/pages", "-f", "source[branch]=main",
                    "-f", "source[path]=/docs"], capture_output=True)
    return local


def publish_post(project: Path, repo_url: str, owner: str, blog: str) -> str:
    status = json.loads((project / "STATUS.json").read_text(encoding="utf-8"))
    local = _ensure_blog(owner, blog)
    slug = repo_name(project.name)
    today = date.today().isoformat()
    body = (project / "POST.md").read_text(encoding="utf-8")
    label = {"reproduced": "Reproduced", "partial": "Partly reproduced", "failed": "Did not reproduce"}[status["status"]]
    post = (f"---\ntitle: \"{status.get('headline', slug).replace(chr(34), '')}\"\ndate: {today}\n---\n\n"
            f"**{label}** · paper: [arXiv {status.get('paper', '')}](https://arxiv.org/abs/{status.get('paper', '')})"
            f" · code: [{repo_url.split('/')[-1]}]({repo_url})\n\n{body}\n")
    (local / "docs" / "posts" / f"{today}-{slug}.md").write_text(post, encoding="utf-8")
    index = local / "docs" / "index.md"
    line = f"- {today} · **{label}** · [{status.get('headline', slug)}](posts/{today}-{slug}.html)\n"
    index.write_text(index.read_text(encoding="utf-8").replace("<!-- posts -->\n", "<!-- posts -->\n" + line, 1),
                     encoding="utf-8")
    _commit(local, f"Post: {slug}")
    _run(["git", "push", "-q", "origin", "main"], local)
    return f"https://{owner.lower()}.github.io/{blog}/posts/{today}-{slug}.html"
