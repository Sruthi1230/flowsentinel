"""Generate train/val/test text snippets for the code model (split by base group)."""
import argparse
import json
import random
from pathlib import Path

from flowsentinel.code_model.synth import FLOW_FIELDS, make_records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bases", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/snippets")
    ap.add_argument("--include-flow-fields", action="store_true",
                    help="also use the flow generator's 8 field names in training")
    args = ap.parse_args()

    records = make_records(args.bases, args.seed, FLOW_FIELDS if args.include_flow_fields else ())
    groups = sorted({r["group"] for r in records})
    random.Random(args.seed).shuffle(groups)
    n = len(groups)
    split_of = {g: "train" if i < 0.8 * n else "val" if i < 0.9 * n else "test"
                for i, g in enumerate(groups)}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val", "test"):
        rows = [r for r in records if split_of[r["group"]] == split]
        with open(out / f"{split}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        print(f"{split:5s} {len(rows):6d} snippets | schema_mismatch {sum(r['schema_mismatch'] for r in rows)}"
              f" | sfdc_unbounded_query {sum(r['sfdc_unbounded_query'] for r in rows)}")


if __name__ == "__main__":
    main()