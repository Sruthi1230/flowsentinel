"""Review Mule XML files (used by CI). Writes a Markdown comment; exits 1 depending on --fail-on."""
import argparse
import sys
import tempfile
from pathlib import Path

from lxml import etree

from flowsentinel.agent.graph import FlowSentinelAgent
from flowsentinel.service import BadXML, validate, xml_diff

STATUS = {"clean": "clean", "fixed": "issues found, patch suggested",
          "partially_fixed": "needs human review", "needs_human": "needs human review"}


def review(path, agent, workdir):
    text = Path(path).read_text(encoding="utf-8")
    try:
        validate(text)
    except BadXML as exc:
        return {"file": path, "skipped": str(exc)}
    if etree.QName(etree.fromstring(text.encode("utf-8"))).localname != "mule":
        return {"file": path, "skipped": "not a Mule configuration file"}
    report = agent.run(path, workdir=workdir)["report"]
    patched = Path(report["patched_file"]).read_text(encoding="utf-8") if report["patched_file"] else None
    return {"file": path, "report": report, "diff": xml_diff(text, patched) if patched else ""}


def render(results):
    reviewed = [r for r in results if "report" in r]
    lines = ["## FlowSentinel review", ""]
    if not reviewed:
        lines.append("No Mule flow files to review in this change.")
    else:
        lines += ["| File | Result | Issues |", "|---|---|---|"]
        for r in reviewed:
            issues = ", ".join(f["fault"] for f in r["report"]["found"]) or "none"
            lines.append(f"| `{r['file']}` | {STATUS[r['report']['status']]} | {issues} |")
        lines.append("")
        for r in reviewed:
            rep = r["report"]
            if not rep["found"]:
                continue
            lines += [f"<details><summary><b>{r['file']}</b>: {len(rep['found'])} issue(s)</summary>", ""]
            for f in rep["found"]:
                adv = rep["advice"].get(f["fault"], {})
                lines.append(f"- **{f['fault']}** (found by {f['found_by']}): "
                             f"{adv.get('cause', '')} Fix: {adv.get('fix', '')}")
            if r["diff"]:
                diff = r["diff"] if len(r["diff"]) <= 4000 else r["diff"][:4000] + "\n... (truncated)"
                lines += ["", "Suggested patch:", "", "```diff", diff, "```"]
            lines += ["", "</details>", ""]
    lines += [f"- Skipped `{r['file']}`: {r['skipped']}" for r in results if "skipped" in r]
    lines += ["", "_Scores come from models trained on synthetic faults. Review every suggested patch "
                  "before applying it._"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--out", default="comment.md")
    ap.add_argument("--fail-on", choices=["none", "found", "unresolved"], default="found")
    ap.add_argument("--dense", action="store_true", help="use the embedding model for retrieval")
    args = ap.parse_args()

    results = []
    if args.files:
        agent = FlowSentinelAgent(dense=args.dense)
        with tempfile.TemporaryDirectory() as tmp:
            results = [review(f, agent, tmp) for f in args.files]
    comment = render(results)
    Path(args.out).write_text(comment, encoding="utf-8")
    print(comment)

    statuses = [r["report"]["status"] for r in results if "report" in r]
    if args.fail_on == "found" and any(s != "clean" for s in statuses):
        sys.exit(1)
    if args.fail_on == "unresolved" and any(s in ("partially_fixed", "needs_human") for s in statuses):
        sys.exit(1)


if __name__ == "__main__":
    main()