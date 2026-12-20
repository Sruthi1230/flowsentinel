"""Turn parsed flows into arrays the NumPy model trains on."""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from flowsentinel.injectors.registry import ALL_INJECTORS
from flowsentinel.parser.mule_parser import TYPE_INDEX, parse_flow

CLASSES = list(ALL_INJECTORS)
FLOW_COL = TYPE_INDEX["flow"]


def normalized_adjacency(adj: np.ndarray) -> np.ndarray:
    """D^-1/2 (A + A^T + I) D^-1/2 with binary edges."""
    a = ((adj + adj.T) > 0).astype(np.float64)
    np.fill_diagonal(a, 1.0)
    d_inv_sqrt = 1.0 / np.sqrt(a.sum(axis=1))
    return a * d_inv_sqrt[:, None] * d_inv_sqrt[None, :]


def build_graphs(labels_csv="data/synthetic/labels.csv", xml_dir="data/synthetic",
                 cache="data/processed/graphs.pkl", force=False):
    cache = Path(cache)
    if cache.exists() and not force:
        with open(cache, "rb") as f:
            data = pickle.load(f)
        if data["classes"] == CLASSES:
            return data

    df = pd.read_csv(labels_csv)
    missing = [c for c in CLASSES if c not in df.columns]
    if missing:
        raise ValueError(f"labels.csv is missing columns {missing}; regenerate the dataset")

    xs, ahats, flow_idx = [], [], []
    for fname in df["file"]:
        fg = parse_flow(Path(xml_dir) / fname)
        xs.append(fg.x)
        ahats.append(normalized_adjacency(fg.adj))
        flow_idx.append(np.flatnonzero(fg.x[:, FLOW_COL] > 0.5))

    data = {
        "x": xs, "a": ahats, "flow_idx": flow_idx,
        "y": df[CLASSES].to_numpy(dtype=np.float64),
        "groups": df["base_flow"].to_numpy(),
        "files": df["file"].tolist(),
        "classes": CLASSES,
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    with open(cache, "wb") as f:
        pickle.dump(data, f)
    return data


def group_split(groups, seed=0, frac=(0.7, 0.15, 0.15)):
    """Split by base flow so variants of one flow never appear in both train and test."""
    uniq = np.unique(groups)
    rng = np.random.default_rng(seed)
    rng.shuffle(uniq)
    n_tr = int(round(frac[0] * len(uniq)))
    n_va = int(round(frac[1] * len(uniq)))
    parts = [set(uniq[:n_tr]), set(uniq[n_tr:n_tr + n_va]), set(uniq[n_tr + n_va:])]
    return tuple(np.array([i for i, g in enumerate(groups) if g in part]) for part in parts)