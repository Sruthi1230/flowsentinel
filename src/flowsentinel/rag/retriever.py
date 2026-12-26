"""BM25 (written in NumPy), dense embeddings and reciprocal-rank-fusion retrieval."""
from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

_TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "was", "were", "it",
        "that", "this", "with", "by", "at", "as", "be", "from", "same", "again", "after", "when",
        "so", "has", "have", "no", "not", "our", "we", "us", "their", "they", "but", "because"}


def _stem(t):
    if len(t) > 4 and t.endswith(("ies", "ied")):
        return t[:-3] + "y"
    for suf in ("ing", "ed", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            return t[: -len(suf)]
    return t


def tokenize(text):
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in STOP]


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.len = np.array([sum(c.values()) for c in self.tf], dtype=float)
        self.avg = self.len.mean() if len(docs) else 0.0
        df = Counter(t for c in self.tf for t in c)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def scores(self, query):
        out = np.zeros(len(self.tf))
        for t in set(tokenize(query)):
            if t not in self.idf:
                continue
            for i, c in enumerate(self.tf):
                f = c.get(t, 0)
                if f:
                    norm = 1 - self.b + self.b * self.len[i] / self.avg
                    out[i] += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * norm)
        return out


class Dense:
    def __init__(self, docs, model_name="sentence-transformers/all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)
        self.emb = self.model.encode(docs, normalize_embeddings=True, show_progress_bar=False)

    def scores(self, query):
        q = self.model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return self.emb @ q


def _order(scores):
    return np.argsort(-scores, kind="stable")


class Retriever:
    """mode: 'bm25', 'dense' or 'hybrid' (reciprocal rank fusion of the two)."""

    def __init__(self, docs, dense=True):
        self.docs = docs
        texts = [d["text"] for d in docs]
        self.bm25 = BM25(texts)
        self.dense = Dense(texts) if dense else None

    def search(self, query, k=5, mode="hybrid", fault=None):
        if self.dense is None or mode == "bm25":
            order = _order(self.bm25.scores(query))
        elif mode == "dense":
            order = _order(self.dense.scores(query))
        else:
            fused = np.zeros(len(self.docs))
            for sc in (self.bm25.scores(query), self.dense.scores(query)):
                ranks = np.empty(len(sc), dtype=int)
                ranks[_order(sc)] = np.arange(len(sc))
                fused += 1.0 / (60 + ranks + 1)
            order = _order(fused)
        if fault is not None:
            order = [i for i in order if self.docs[i]["fault"] == fault]
        return [self.docs[i] | {"rank": r + 1} for r, i in enumerate(order[:k])]