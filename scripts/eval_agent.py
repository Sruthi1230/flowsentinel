"""Run the agent on test-split flows and measure how often it detects and fixes injected faults."""
import argparse
import random
from collections import defaultdict

import pandas as pd

from flowsentinel.agent.graph import FlowSentinelAgent
from flowsentinel.injectors.registry import ALL_INJECTORS
from flowsentinel.models.graph_data import build_graphs, group_split


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=150, help="faulty flows to run")
    ap.add_argument("--clean", type=int, default=50, help="clean flows to run")
    args = ap.parse_args()

    data = build_graphs()
    _, _, te = group_split(data["groups"], seed=args.seed)
    labels = pd.read_csv("data/synthetic/labels.csv").set_index("file")
    files = [data["files"][i] for i in te]
    rng = random.Random(args.seed)
    faulty = [f for f in files if labels.loc[f, "n_faults"] > 0]
    clean = [f for f in files if labels.loc[f, "n_faults"] == 0]
    rng.shuffle(faulty)
    rng.shuffle(clean)
    batch = faulty[:args.n] + clean[:args.clean]

    agent = FlowSentinelAgent(gnn_path=f"artifacts/gnn_s{args.seed}.npz", dense=False)
    rows, per = [], defaultdict(lambda: [0, 0, 0])
    for k, f in enumerate(batch, 1):
        truth = {c for c in ALL_INJECTORS if labels.loc[f, c] == 1}
        report = agent.run(f"data/synthetic/{f}", workdir="reports/agent_eval")["report"]
        found = {x["fault"] for x in report["found"]}
        remaining = set(report["needs_human"])
        introduced = {x for v in report["verification"] for x in v["introduced"]} - truth
        rows.append({"file": f, "faulty": bool(truth), "truth": ";".join(sorted(truth)),
                     "status": report["status"], "rounds": report["rounds"],
                     "detected_all": truth <= found, "truth_cleared": not (truth & remaining),
                     "introduced_new": bool(introduced), "fully_clean_after": not remaining})
        for c in truth:
            per[c][0] += 1
            per[c][1] += c in found
            per[c][2] += c not in remaining
        if k % 25 == 0:
            print(f"{k}/{len(batch)} flows done")

    df = pd.DataFrame(rows)
    fa, cl = df[df.faulty], df[~df.faulty]
    print(f"\nfaulty flows: {len(fa)} | all true faults detected {fa.detected_all.mean():.3f} | "
          f"true faults cleared {fa.truth_cleared.mean():.3f} | fully clean after {fa.fully_clean_after.mean():.3f} | "
          f"new faults introduced {fa.introduced_new.mean():.3f}")
    print(f"clean flows:  {len(cl)} | left untouched (status clean) {(cl.status == 'clean').mean():.3f}")
    table = pd.DataFrame([{"fault": c, "flows": n, "detected": round(d / n, 3), "cleared": round(r / n, 3)}
                          for c, (n, d, r) in sorted(per.items())])
    print(table.to_string(index=False))
    df.to_csv("reports/agent_eval.csv", index=False)
    table.to_csv("reports/agent_eval_per_fault.csv", index=False)


if __name__ == "__main__":
    main()