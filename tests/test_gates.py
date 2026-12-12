import json
import subprocess
from pathlib import Path

from ra import gates


def test_numbers_traceable():
    results = {"hit5": 0.6, "mrr": 0.8213, "n": 215}
    assert gates.untraceable_numbers("hit@5 60.0% and MRR 0.8213 on 215", results) == []
    assert gates.untraceable_numbers("hit@5 rose to 71.2%", results) == ["71.2%"]


def _project(tmp: Path, msg: str) -> Path:
    p = tmp / "proj"
    (p / "results").mkdir(parents=True)
    (p / "tests").mkdir()
    (p / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    (p / "results" / "results.json").write_text(json.dumps({"acc": 0.42}))
    (p / "README.md").write_text("Accuracy 42.0%.")
    (p / "POST.md").write_text("We measured 0.42 accuracy.")
    (p / "PLAN.md").write_text("plan")
    (p / "LICENSE").write_text("MIT")
    (p / "STATUS.json").write_text(json.dumps({"status": "partial", "headline": "h", "paper": "1"}))
    subprocess.run(["git", "init", "-q"], cwd=p, check=True)
    subprocess.run(["git", "add", "-A"], cwd=p, check=True)
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", msg], cwd=p, check=True)
    return p


def test_clean_project_passes(tmp_path):
    r = gates.check(_project(tmp_path, "Add experiment"))
    assert r["passed"], r["checks"]


def test_ai_coauthor_blocks_publish(tmp_path):
    r = gates.check(_project(tmp_path, "Add experiment\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"))
    assert not r["checks"]["no_ai_coauthor"][0]


def test_hook_strips_coauthor(tmp_path):
    p = _project(tmp_path, "first")
    (p / "x.txt").write_text("x")
    subprocess.run(["git", "add", "-A"], cwd=p, check=True)
    hooks = Path(__file__).resolve().parent.parent / "hooks"
    subprocess.run(["git", "-c", f"core.hooksPath={hooks.as_posix()}", "commit", "-q", "-m",
                    "Add x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"], cwd=p, check=True)
    log = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=p, capture_output=True, text=True).stdout
    assert "Co-Authored" not in log and "Add x" in log


def test_versions_and_code_are_not_results():
    text = "Install `pkg==0.36.2`.\n```\npip install hub==0.36.2\n```\nhub 0.36.2 works. Accuracy 0.42."
    assert gates.untraceable_numbers(text, {"acc": 0.42}) == []
    assert gates.untraceable_numbers("Accuracy 0.43.", {"acc": 0.42}) == ["0.43"]
