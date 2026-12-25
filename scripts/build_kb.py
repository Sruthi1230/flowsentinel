import json
from pathlib import Path

from flowsentinel.rag.kb import build_docs


def main():
    docs = build_docs()
    Path("data/kb").mkdir(parents=True, exist_ok=True)
    with open("data/kb/docs.jsonl", "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d) + "\n")
    print(f"{len(docs)} documents written to data/kb/docs.jsonl")


if __name__ == "__main__":
    main()