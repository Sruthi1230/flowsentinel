"""Does retrieval put a document about the right fault near the top for held-out symptom queries?"""
import numpy as np
import pandas as pd

from flowsentinel.rag.kb import build_docs, eval_queries
from flowsentinel.rag.retriever import Retriever


def main():
    docs, queries = build_docs(), eval_queries()
    retriever = Retriever(docs)
    rows = []
    for mode in ("bm25", "dense", "hybrid"):
        ranks = []
        for q in queries:
            hits = retriever.search(q["query"], k=len(docs), mode=mode)
            ranks.append(next(h["rank"] for h in hits if h["fault"] == q["fault"]))
        r = np.array(ranks)
        rows.append({"mode": mode, "recall@1": (r <= 1).mean(), "recall@3": (r <= 3).mean(),
                     "recall@5": (r <= 5).mean(), "mrr": (1 / r).mean()})
    out = pd.DataFrame(rows).round(3)
    print(f"{len(queries)} held-out queries over {len(docs)} documents")
    print(out.to_string(index=False))
    out.to_csv("reports/retrieval_metrics.csv", index=False)


if __name__ == "__main__":
    main()