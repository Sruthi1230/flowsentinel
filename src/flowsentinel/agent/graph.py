"""The FlowSentinel agent: analyze -> retrieve -> fix -> verify (critic) -> loop or report."""
from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from lxml import etree

from flowsentinel.analysis import analyze_flow
from flowsentinel.detectors import detect_all
from flowsentinel.fixers import apply_fixes
from flowsentinel.rag.kb import build_docs
from flowsentinel.rag.retriever import Retriever

MAX_ROUNDS = 3


class State(TypedDict, total=False):
    original_path: str
    current_path: str
    workdir: str
    round: int
    analysis: dict
    first_analysis: dict
    advice: dict
    related: list
    applied: dict
    unfixed: list
    patched_path: str
    history: list
    report: dict
    report_md: str


def render_markdown(r):
    lines = [f"# FlowSentinel report: {Path(r['file']).name}", "",
             f"**Status:** {r['status']}  |  **Risk score:** {r['risk']}  |  **Fix rounds:** {r['rounds']}", ""]
    if r["status"] == "clean":
        lines += ["No faults found by the models or the rule checks.", ""]
    for f in r["found"]:
        adv = r["advice"].get(f["fault"], {})
        detail = f"- Found by: {f['found_by']}"
        if f["model_prob"] is not None:
            detail += f" (model probability {f['model_prob']})"
        if f["where"]:
            detail += f", at {f['where']}"
        lines += [f"## {f['fault']}", detail]
        if adv:
            lines += [f"- Why it matters: {adv['cause']}", f"- Recommended fix: {adv['fix']}",
                      f"- Prevention: {adv['prevention']}"]
            lines += [f"- Similar past incident: {inc}" for inc in adv.get("similar_incidents", [])]
        lines += [f"- Applied: {c}" for c in r["fixes_applied"].get(f["fault"], [])]
        if f["fault"] in r["needs_human"]:
            lines.append("- **Not resolved: needs human review.**")
        lines.append("")
    if r["verification"]:
        lines.append("## Verification (critic: models + rules)")
        for v in r["verification"]:
            lines.append(f"- Round {v['round']}: resolved {v['resolved'] or 'none'}, "
                         f"introduced {v['introduced'] or 'none'}, still flagged {v['after'] or 'none'}")
        lines.append("")
    if r["related"]:
        lines.append("## Related known issues")
        lines += [f"- {x['finding']} at {x['where']} resembles {x['similar_issue']}: {x['advice']}" for x in r["related"]]
        lines.append("")
    if r["unseen_elements"]:
        lines += ["## Low confidence",
                  f"Elements never seen in training: {', '.join(r['unseen_elements'])}. "
                  "Treat model scores with caution; rule checks and a human review still apply.", ""]
    if r["patched_file"]:
        lines.append(f"Patched flow written to `{r['patched_file']}`. Review the diff before merging.")
    return "\n".join(lines)


class FlowSentinelAgent:
    def __init__(self, gnn_path="artifacts/gnn_s0.npz", code_path="artifacts/codebert", dense=True):
        self.gnn_path, self.code_path = gnn_path, code_path
        self.retriever = Retriever(build_docs(), dense=dense)
        self.graph = self._build()

    # ---- tools -------------------------------------------------------------------------
    def _analyze_path(self, path):
        a = analyze_flow(path, self.gnn_path, self.code_path)
        a["rule_faults"] = sorted(detect_all(etree.parse(str(path)).getroot()))
        a["all_faults"] = sorted({f["fault"] for f in a["faults"]} | set(a["rule_faults"]))
        return a

    def analyze(self, path):
        """Public entry point: models + rules on one file, without fixing anything."""
        return self._analyze_path(path)
    
    # ---- graph nodes -------------------------------------------------------------------
    def _n_analyze(self, s):
        a = self._analyze_path(s["current_path"])
        return {"analysis": a, "first_analysis": a}

    def _route_analyze(self, s):
        return "retrieve" if s["analysis"]["all_faults"] else "report"

    def _n_retrieve(self, s):
        a = s["analysis"]
        where = {f["fault"]: f.get("where") for f in a["faults"]}
        advice = dict(s.get("advice") or {})
        for name in a["all_faults"]:
            if name in advice:
                continue
            hits = self.retriever.search(f"{name.replace('_', ' ')} {where.get(name) or ''}", k=3, fault=name)
            advice[name] = {
                "cause": hits[0]["cause"], "fix": hits[0]["fix"], "prevention": hits[0]["prevention"],
                "similar_incidents": [h["text"].split(" Root cause:")[0] for h in hits if h["kind"] == "incident"][:2],
            }
        related, seen = [], set(a["all_faults"])
        for f in a["rule_findings"]:
            hit = self.retriever.search(f"{f['detail']} {f['rule'].replace('_', ' ')}", k=1)[0]
            if hit["fault"] not in seen:
                seen.add(hit["fault"])
                related.append({"finding": f["rule"], "where": f["where"],
                                "similar_issue": hit["fault"], "advice": hit["fix"]})
        return {"advice": advice, "related": related}

    def _n_fix(self, s):
        rnd = s["round"] + 1
        tree = etree.parse(s["current_path"])
        done, unfixed = apply_fixes(tree.getroot(), s["analysis"]["all_faults"])
        out = Path(s["workdir"]) / f"{Path(s['original_path']).stem}_fixed_r{rnd}.xml"
        out.parent.mkdir(parents=True, exist_ok=True)
        tree.write(str(out), xml_declaration=True, encoding="UTF-8", pretty_print=True)
        applied = {k: list(v) for k, v in s["applied"].items()}
        for k, v in done.items():
            applied.setdefault(k, []).extend(v)
        return {"round": rnd, "patched_path": str(out), "applied": applied,
                "unfixed": sorted(set(s["unfixed"]) | set(unfixed))}

    def _n_verify(self, s):  # the critic: re-analyse the patched flow with models and rules
        new = self._analyze_path(s["patched_path"])
        before, after = set(s["analysis"]["all_faults"]), set(new["all_faults"])
        entry = {"round": s["round"], "before": sorted(before), "after": sorted(after),
                 "resolved": sorted(before - after), "introduced": sorted(after - before)}
        return {"current_path": s["patched_path"], "analysis": new, "history": s["history"] + [entry]}

    def _route_verify(self, s):
        fixable = [f for f in s["analysis"]["all_faults"] if f not in s["unfixed"]]
        return "retrieve" if fixable and s["round"] < MAX_ROUNDS else "report"

    def _n_write_report(self, s):
        first, last = s["first_analysis"], s["analysis"]
        initial, remaining = first["all_faults"], last["all_faults"]
        resolved = set(initial) - set(remaining)
        status = ("clean" if not initial else "fixed" if not remaining
                  else "partially_fixed" if resolved else "needs_human")
        by_model = {f["fault"]: f for f in first["faults"]}
        found = []
        for name in initial:
            m, by_rules = by_model.get(name), name in first["rule_faults"]
            found.append({"fault": name,
                          "found_by": "both" if m and by_rules else "models" if m else "rules",
                          "model_prob": m["prob"] if m else None,
                          "where": m["where"] if m else None})
        report = {
            "file": s["original_path"], "status": status, "risk": first["risk"], "found": found,
            "advice": s.get("advice", {}), "related": s.get("related", []),
            "fixes_applied": s["applied"], "needs_human": sorted(remaining), "rounds": s["round"],
            "verification": s["history"],
            "patched_file": s.get("patched_path") if s["applied"] else None,
            "model_faults_after": [f["fault"] for f in last["faults"]],
            "rule_faults_after": last["rule_faults"],
            "unseen_elements": (first.get("novelty") or {}).get("unseen_elements", []),
        }
        return {"report": report, "report_md": render_markdown(report)}

    def _build(self):
        g = StateGraph(State)
        g.add_node("analyze", self._n_analyze)
        g.add_node("retrieve", self._n_retrieve)
        g.add_node("fix", self._n_fix)
        g.add_node("verify", self._n_verify)
        g.add_node("write_report", self._n_write_report)  # a node may not share a name with a state key
        g.add_edge(START, "analyze")
        g.add_conditional_edges("analyze", self._route_analyze,
                                {"retrieve": "retrieve", "report": "write_report"})
        g.add_edge("retrieve", "fix")
        g.add_edge("fix", "verify")
        g.add_conditional_edges("verify", self._route_verify,
                                {"retrieve": "retrieve", "report": "write_report"})
        g.add_edge("write_report", END)
        return g.compile()

    def run(self, xml_path, workdir="reports/agent"):
        return self.graph.invoke({"original_path": str(xml_path), "current_path": str(xml_path),
                                  "workdir": workdir, "round": 0, "applied": {}, "unfixed": [], "history": []})