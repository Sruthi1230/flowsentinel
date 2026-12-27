"""Run the agent on one flow and write a report."""
import argparse
import json
from pathlib import Path

from flowsentinel.agent.graph import FlowSentinelAgent
from flowsentinel.agent.llm import summarize


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml")
    ap.add_argument("--out", default="reports/agent")
    ap.add_argument("--no-summary", action="store_true")
    ap.add_argument("--no-dense", action="store_true", help="BM25 only, faster start-up")
    args = ap.parse_args()

    state = FlowSentinelAgent(dense=not args.no_dense).run(args.xml, workdir=args.out)
    md = state["report_md"]
    if not args.no_summary:
        md = summarize(state["report"]) + "\n\n" + md
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(args.xml).stem
    (out / f"{stem}_report.md").write_text(md, encoding="utf-8")
    (out / f"{stem}_report.json").write_text(json.dumps(state["report"], indent=2), encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()