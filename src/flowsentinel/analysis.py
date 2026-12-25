"""One call that runs every FlowSentinel component on a Mule flow."""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from lxml import etree

from flowsentinel.code_model.infer import CodeModel
from flowsentinel.code_model.snippets import extract_snippets
from flowsentinel.models.gnn_numpy import load_model, sigmoid
from flowsentinel.models.graph_data import FLOW_COL, normalized_adjacency
from flowsentinel.novelty import lint, novelty_report
from flowsentinel.parser.mule_parser import parse_flow


@lru_cache(maxsize=2)
def _models(gnn_path, code_path):
    net, thresholds, classes = load_model(gnn_path)
    return net, thresholds, classes, CodeModel(code_path)


def analyze_flow(xml_path, gnn_path="artifacts/gnn_s0.npz", code_path="artifacts/codebert",
                 vocab_path="data/synthetic/vocab.json"):
    net, thresholds, classes, code = _models(gnn_path, code_path)
    fg = parse_flow(xml_path)
    probs = sigmoid(net.forward(fg.x, normalized_adjacency(fg.adj),
                                np.flatnonzero(fg.x[:, FLOW_COL] > 0.5))[0])
    th = thresholds.copy()

    root = etree.parse(str(xml_path)).getroot()
    snippets = extract_snippets(root)
    code_probs = code.probs([s["text"] for s in snippets])
    where = {}
    for j, name in enumerate(code.labels):  # the code model replaces the graph model for text faults
        c = classes.index(name)
        th[c] = 0.5
        if len(snippets):
            probs[c] = code_probs[:, j].max()
            if probs[c] >= 0.5:
                where[name] = snippets[int(code_probs[:, j].argmax())]["where"]
        else:
            probs[c] = 0.0

    faults = [{"fault": classes[c], "prob": round(float(probs[c]), 3), "where": where.get(classes[c])}
              for c in np.argsort(-probs) if probs[c] >= th[c]]
    return {
        "file": str(xml_path),
        "risk": round(float(probs.max()), 3),
        "faults": faults,
        "rule_findings": lint(root),
        "novelty": novelty_report(xml_path, vocab_path) if Path(vocab_path).exists() else None,
    }


if __name__ == "__main__":
    print(json.dumps(analyze_flow(sys.argv[1]), indent=2))