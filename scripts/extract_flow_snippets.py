"""Pull every text snippet out of the synthetic flows so the code model can score them."""
import json
from pathlib import Path

import pandas as pd
from lxml import etree

from flowsentinel.code_model.snippets import extract_snippets


def main():
    df = pd.read_csv("data/synthetic/labels.csv")
    out = Path("data/snippets")
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out / "flow_snippets.jsonl", "w", encoding="utf-8") as f:
        for fname in df["file"]:
            root = etree.parse(f"data/synthetic/{fname}").getroot()
            for s in extract_snippets(root):
                f.write(json.dumps({"file": fname, **s}) + "\n")
                n += 1
    df[["file", "base_flow", "schema_mismatch", "sfdc_unbounded_query"]].to_csv(
        out / "flow_labels.csv", index=False)
    print(f"{n} snippets from {len(df)} flows")


if __name__ == "__main__":
    main()