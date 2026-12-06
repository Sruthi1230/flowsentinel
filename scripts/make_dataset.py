"""Create labeled synthetic flows by injecting faults into clean base flows."""
import argparse
import copy
import csv
import json
import random
from pathlib import Path

from lxml import etree

from flowsentinel.injectors.noise import add_noise
from flowsentinel.injectors.registry import ALL_INJECTORS, DESTRUCTIVE
from flowsentinel.novelty import element_keys
from flowsentinel.parser.mule_parser import parse_flow


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw_flows")
    ap.add_argument("--out", default="data/synthetic")
    ap.add_argument("--per-flow", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, vocab = [], set()

    for path in sorted(Path(args.raw).glob("*.xml")):
        base = etree.parse(str(path))
        for k in range(args.per_flow):
            tree = copy.deepcopy(base)
            root = tree.getroot()

            # choose which faults to inject: first applicable ones from a shuffled order
            wanted = rng.choice([0, 0, 1, 1, 2])
            order = list(ALL_INJECTORS)
            rng.shuffle(order)
            chosen = []
            for kind in order:
                if len(chosen) >= wanted:
                    break
                if ALL_INJECTORS[kind](copy.deepcopy(root), random.Random(0)) is not None:
                    chosen.append(kind)
            chosen.sort(key=lambda kd: kd not in DESTRUCTIVE)  # destructive first (stable sort)

            applied, locations = [], []
            for kind in chosen:
                where = ALL_INJECTORS[kind](root, rng)
                if where is not None:
                    applied.append(kind)
                    locations.append(f"{kind}@{where}")
            add_noise(root, rng)

            name = f"{path.stem}_v{k:03d}.xml"
            tree.write(str(out / name), xml_declaration=True, encoding="UTF-8", pretty_print=True)
            parse_flow(out / name)  # sanity check: every output must parse
            vocab |= element_keys(root)

            row = {"file": name, "base_flow": path.stem, "n_faults": len(applied)}
            row.update({kind: int(kind in applied) for kind in ALL_INJECTORS})
            row["locations"] = ";".join(locations)
            rows.append(row)

    fields = ["file", "base_flow", "n_faults", *ALL_INJECTORS, "locations"]
    with open(out / "labels.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out / "vocab.json").write_text(json.dumps(sorted(vocab)), encoding="utf-8")

    print(f"{len(rows)} samples written to {out}")
    for kind in ALL_INJECTORS:
        print(f"  {kind}: {sum(r[kind] for r in rows)}")
    print(f"  clean: {sum(r['n_faults'] == 0 for r in rows)}")


if __name__ == "__main__":
    main()