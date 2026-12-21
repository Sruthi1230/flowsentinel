
"""Train and evaluate the NumPy graph network. Run from the repo root."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from flowsentinel.models.gnn_numpy import Adam, GraphNet, bce_with_logits, sigmoid
from flowsentinel.models.graph_data import CLASSES, build_graphs, group_split
from flowsentinel.models.metrics import macro_f1, prf, tune_thresholds


def forward_all(net, data, idx):
    return np.stack([
        net.forward(data["x"][i], data["a"][i], data["flow_idx"][i])[0]
        for i in idx
    ])


def mean_loss(z, y, pos_weight):
    return float(np.mean([
        bce_with_logits(z[j], y[j], pos_weight)[0]
        for j in range(len(z))
    ]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="gnn")
    ap.add_argument("--layers", type=int, default=2)
    ap.add_argument("--hidden", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=0.01)
    ap.add_argument("--wd", type=float, default=1e-4)
    ap.add_argument("--patience", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument(
        "--rebuild",
        action="store_true",
        help="re-parse all XML instead of using the cache"
    )
    args = ap.parse_args()

    data = build_graphs(force=args.rebuild)
    Y = data["y"]
    tr, va, te = group_split(data["groups"], seed=args.seed)

    print(
        f"train {len(tr)}  val {len(va)}  test {len(te)}  "
        f"features {data['x'][0].shape[1]}"
    )

    pos = Y[tr].sum(0)
    pos_weight = np.clip(
        (len(tr) - pos) / np.maximum(pos, 1),
        1.0,
        10.0
    )

    net = GraphNet(
        data["x"][0].shape[1],
        args.hidden,
        args.layers,
        len(CLASSES),
        seed=args.seed
    )

    opt = Adam(net.p, lr=args.lr, weight_decay=args.wd)
    rng = np.random.default_rng(args.seed)

    history = []
    best = {"f1": -1.0, "params": None, "epoch": 0}
    stale = 0

    for epoch in range(1, args.epochs + 1):
        order = rng.permutation(tr)
        total = 0.0

        for start in range(0, len(order), args.batch):
            batch = order[start:start + args.batch]
            grads = {
                k: np.zeros_like(v)
                for k, v in net.p.items()
            }

            for i in batch:
                z, cache = net.forward(
                    data["x"][i],
                    data["a"][i],
                    data["flow_idx"][i]
                )

                loss, dz, _ = bce_with_logits(z, Y[i], pos_weight)

                for k, g in net.backward(dz, cache).items():
                    grads[k] += g

                total += loss

            for k in grads:
                grads[k] /= len(batch)

            opt.step(net.p, grads)

        val_z = forward_all(net, data, va)
        val_f1 = macro_f1(
            Y[va],
            (sigmoid(val_z) >= 0.5).astype(float)
        )

        row = {
            "epoch": epoch,
            "train_loss": total / len(tr),
            "val_loss": mean_loss(val_z, Y[va], pos_weight),
            "val_macro_f1": val_f1
        }

        history.append(row)

        print(
            f"epoch {epoch:3d}  "
            f"train {row['train_loss']:.3f}  "
            f"val {row['val_loss']:.3f}  "
            f"val F1 {val_f1:.3f}"
        )

        if val_f1 > best["f1"]:
            best = {
                "f1": val_f1,
                "params": {
                    k: v.copy()
                    for k, v in net.p.items()
                },
                "epoch": epoch
            }
            stale = 0

        else:
            stale += 1

            if stale >= args.patience:
                print(
                    f"early stop at epoch {epoch} "
                    f"(best epoch {best['epoch']})"
                )
                break

    # Restore the best model parameters.
    net.p = best["params"]

    # Tune class-level thresholds using validation data only.
    val_probs = sigmoid(forward_all(net, data, va))
    thresholds = tune_thresholds(Y[va], val_probs)

    # Tune a separate flow-level threshold using validation data only.
    # A flow is considered faulty if at least one fault class is present.
    val_flow_true = (Y[va].sum(1) > 0).astype(float)[:, None]
    val_flow_probs = val_probs.max(1, keepdims=True)

    flow_th = tune_thresholds(
        val_flow_true,
        val_flow_probs
    )[0]

    # Evaluate the model on the test set.
    probs = sigmoid(forward_all(net, data, te))

    # Class-level predictions use individual class thresholds.
    pred = (probs >= thresholds).astype(float)

    p, r, f1, support = prf(Y[te], pred)

    table = pd.DataFrame({
        "class": CLASSES,
        "precision": p,
        "recall": r,
        "f1": f1,
        "support": support,
        "threshold": thresholds
    }).round(3)

    # Flow-level evaluation uses the separately tuned flow threshold.
    any_true = (Y[te].sum(1) > 0).astype(float)[:, None]

    any_pred = (
        probs.max(1, keepdims=True) >= flow_th
    ).astype(float)

    ap_, ar_, af_, _ = prf(any_true, any_pred)

    faulty_fraction_test = float(any_true.mean())

    summary = {
        "tag": args.tag,
        "best_epoch": best["epoch"],
        "test_macro_f1": macro_f1(Y[te], pred),
        "any_fault_precision": float(ap_[0]),
        "any_fault_recall": float(ar_[0]),
        "any_fault_f1": float(af_[0]),
        "flow_threshold": float(flow_th),
        "faulty_fraction_test": faulty_fraction_test,
        "args": vars(args),
    }

    print("\n" + table.to_string(index=False))

    print(
        f"\ntest macro-F1 {summary['test_macro_f1']:.3f} "
        f"| any-fault P {summary['any_fault_precision']:.3f} "
        f"R {summary['any_fault_recall']:.3f} "
        f"F1 {summary['any_fault_f1']:.3f}"
    )

    print(
        f"flow threshold {summary['flow_threshold']:.3f} "
        f"| faulty test fraction {summary['faulty_fraction_test']:.3f}"
    )

    # Save metrics, training history and summary.
    Path("reports").mkdir(exist_ok=True)

    table.to_csv(
        f"reports/{args.tag}_metrics.csv",
        index=False
    )

    pd.DataFrame(history).to_csv(
        f"reports/{args.tag}_history.csv",
        index=False
    )

    Path(
        f"reports/{args.tag}_summary.json"
    ).write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    # Save model parameters and both threshold types.
    net.save(
        f"artifacts/{args.tag}.npz",
        thresholds=thresholds,
        flow_threshold=flow_th,
        classes=np.array(CLASSES),
        hidden=args.hidden,
        n_layers=args.layers,
        in_dim=data["x"][0].shape[1]
    )


if __name__ == "__main__":
    main()
