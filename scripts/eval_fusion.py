"""Compare the graph network alone with graph network + code model, on one seed's test split."""
import argparse

import numpy as np
import pandas as pd

from flowsentinel.models.gnn_numpy import load_model, sigmoid
from flowsentinel.models.graph_data import CLASSES, build_graphs, group_split
from flowsentinel.models.metrics import macro_f1, prf

TEXT = ["schema_mismatch", "sfdc_unbounded_query"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="artifacts/gnn_s0.npz")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--code-probs", default="reports/flow_code_probs.csv")
    args = ap.parse_args()

    data = build_graphs()
    _, _, te = group_split(data["groups"], seed=args.seed)
    net, thresholds, classes = load_model(args.model)
    assert classes == CLASSES, "model and dataset classes differ"
    probs = np.stack([sigmoid(net.forward(data["x"][i], data["a"][i], data["flow_idx"][i])[0]) for i in te])
    Y = data["y"][te]

    code = pd.read_csv(args.code_probs).set_index("file").reindex([data["files"][i] for i in te]).fillna(0)
    fused, th = probs.copy(), thresholds.copy()
    for name in TEXT:
        c = CLASSES.index(name)
        fused[:, c] = code[name].to_numpy()
        th[c] = 0.5

    rows = []
    for tag, pr, t in (("gnn_only", probs, thresholds), ("gnn+code", fused, th)):
        pred = (pr >= t).astype(float)
        _, _, f1, _ = prf(Y, pred)
        ap_, ar_, af_, _ = prf((Y.sum(1) > 0).astype(float)[:, None], (pred.sum(1) > 0).astype(float)[:, None])
        rows.append({"system": tag, "macro_f1": macro_f1(Y, pred),
                     **{f"f1_{n}": f1[CLASSES.index(n)] for n in TEXT},
                     "any_precision": ap_[0], "any_recall": ar_[0], "any_f1": af_[0]})
    out = pd.DataFrame(rows).round(3)
    print(out.to_string(index=False))
    out.to_csv("reports/fusion_metrics.csv", index=False)


if __name__ == "__main__":
    main()