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
    if (project / "NOTICE.md").is_file():
        body += ("\n\n*The method tested here is patent pending. The code is a research re-implementation, licensed "
                 "for noncommercial use only; see the repository's NOTICE.md.*")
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


# ---------------------------------------------------------------------------------------------
# Patent-pending papers: publish under a non-commercial licence with a clear notice.

PATENT = re.compile(r"patent[- ]pending|patented|patent application|is the subject of a patent", re.I)
LICENCE_TEMPLATE = Path(__file__).resolve().parent / "licences" / "PolyForm-Noncommercial-1.0.0.md"


def patent_info(project: Path) -> tuple[bool, str]:
    """(mentions a patent?, holder). Uses STATUS.json first, then the paper text and PLAN.md."""
    status = {}
    try:
        status = json.loads((project / "STATUS.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    holder = str(status.get("patent_holder") or "").strip() or "the paper's authors"
    if status.get("patent") is True:
        return True, holder
    sources = list((project / "paper_src").glob("*.txt")) + [project / "PLAN.md"]
    for src in sources:
        if src.is_file() and PATENT.search(src.read_text(encoding="utf-8", errors="ignore")):
            return True, holder
    return False, holder


def apply_patent_terms(project: Path, paper_title: str, paper_url: str, holder: str, year: int) -> None:
    notice = (f"This repository is an independent research re-implementation of the method described in "
              f"*{paper_title}* ({paper_url}), written from the paper's public description for evaluation only. "
              f"The method is patent pending by {holder}. This repository does not grant any rights under that "
              f"patent or patent application, and the code is licensed for noncommercial use only "
              f"(PolyForm Noncommercial 1.0.0). It is not affiliated with or endorsed by the paper's authors.")
    (project / "LICENSE").write_text(f"Required Notice: Copyright (c) {year} Musaed Al-Fareh\n\n"
                                     + LICENCE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    (project / "NOTICE.md").write_text(f"# Patent and licence notice\n\n{notice}\n", encoding="utf-8")
    readme = project / "README.md"
    text = readme.read_text(encoding="utf-8")
    text = re.sub(r"\n#+ *Licen[cs]e\b.*?(?=\n#+ |\Z)", "\n", text, flags=re.S | re.I).rstrip()
    readme.write_text(text + f"\n\n## Licence and patent notice\n\n{notice} See [NOTICE.md](NOTICE.md) and "
                      "[LICENSE](LICENSE).\n", encoding="utf-8")
    _commit(project, "Licence: PolyForm Noncommercial 1.0.0 with patent notice")
