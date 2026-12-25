"""Local CPU inference for the fine-tuned code model."""
from __future__ import annotations

import numpy as np


class CodeModel:
    labels = ["schema_mismatch", "sfdc_unbounded_query"]

    def __init__(self, path="artifacts/codebert"):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(path)
        self.model = AutoModelForSequenceClassification.from_pretrained(path).eval()

    def probs(self, texts, batch=32):
        if not texts:
            return np.zeros((0, len(self.labels)))
        out = []
        with self.torch.no_grad():
            for i in range(0, len(texts), batch):
                enc = self.tok(texts[i:i + batch], truncation=True, max_length=256,
                               padding=True, return_tensors="pt")
                out.append(self.torch.sigmoid(self.model(**enc).logits).numpy())
        return np.concatenate(out)