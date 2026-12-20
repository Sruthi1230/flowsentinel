"""Score one Mule XML file with the trained graph network."""
from __future__ import annotations

import sys

import numpy as np

from flowsentinel.models.gnn_numpy import load_model, sigmoid
from flowsentinel.models.graph_data import FLOW_COL, normalized_adjacency
from flowsentinel.parser.mule_parser import parse_flow


def score_flow(xml_path, model_path="artifacts/gnn.npz"):
    net, thresholds, classes = load_model(model_path)
    fg = parse_flow(xml_path)
    a = normalized_adjacency(fg.adj)
    flow_idx = np.flatnonzero(fg.x[:, FLOW_COL] > 0.5)
    probs = sigmoid(net.forward(fg.x, a, flow_idx)[0])
    rows = [{"fault": c, "prob": round(float(p), 3), "flagged": bool(p >= t)}
            for c, p, t in zip(classes, probs, thresholds)]
    return sorted(rows, key=lambda r: -r["prob"])


if __name__ == "__main__":
    for row in score_flow(sys.argv[1])[:8]:
        print(row)