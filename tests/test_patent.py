import subprocess

from ra import gates, publish
from tests.test_gates import _project


def test_patent_paper_gets_noncommercial_licence(tmp_path):
    p = _project(tmp_path, "Add experiment")
    (p / "README.md").write_text("# Demo\n\nAccuracy 42.0%.\n\n## License\n\nMIT\n")
    (p / ".gitignore").write_text("paper_src/\n.pytest_cache/\n__pycache__/\n")
    subprocess.run(["git", "add", "-A"], cwd=p, check=True)
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "readme"], cwd=p, check=True)
    (p / "paper_src").mkdir()
    (p / "paper_src" / "paper.txt").write_text("The method described here is patent pending.")

    patented, holder = publish.patent_info(p)
    assert patented and holder == "the paper's authors"
    publish.apply_patent_terms(p, "Some Paper", "https://arxiv.org/abs/1", holder, 2026)

    licence = (p / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("Required Notice: Copyright (c) 2026 Musaed Al-Fareh")
    assert "PolyForm Noncommercial License 1.0.0" in licence
    readme = (p / "README.md").read_text(encoding="utf-8")
    assert "## Licence and patent notice" in readme and "\nMIT\n" not in readme
    assert "patent pending by the paper's authors" in (p / "NOTICE.md").read_text(encoding="utf-8")
    r = gates.check(p)
    assert r["passed"], {k: v for k, v in r["checks"].items() if not v[0]}


def test_no_patent_keeps_mit(tmp_path):
    p = _project(tmp_path, "Add experiment")
    assert publish.patent_info(p) == (False, "the paper's authors")
