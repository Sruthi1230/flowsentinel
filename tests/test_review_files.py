import importlib.util
from pathlib import Path


def _load():
    spec = importlib.util.spec_from_file_location("review_files", Path("scripts/review_files.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_render_table_diff_and_skips():
    report = {"status": "fixed", "found": [{"fault": "missing_timeout", "found_by": "both"}],
              "advice": {"missing_timeout": {"cause": "No timeout.", "fix": "Set one."}}}
    md = _load().render([{"file": "a.xml", "report": report, "diff": "-x\n+y"},
                         {"file": "pom.xml", "skipped": "not a Mule configuration file"}])
    assert "| `a.xml` | issues found, patch suggested | missing_timeout |" in md
    assert "```diff" in md and "Skipped `pom.xml`" in md