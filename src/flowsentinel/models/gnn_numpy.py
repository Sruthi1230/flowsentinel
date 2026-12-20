"""A graph neural network in pure NumPy: forward pass, backprop and Adam."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def bce_with_logits(z, y, pos_weight):
    """Weighted binary cross-entropy for one sample. Returns (loss, dLoss/dz, probabilities)."""
    p = sigmoid(z)
    eps = 1e-12
    loss = -(pos_weight * y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)).sum()
    dz = -pos_weight * y * (1 - p) + (1 - y) * p
    return loss, dz, p


class GraphNet:
    """GCN layers -> pooled readout -> linear multi-label head. n_layers=0 is the no-structure baseline."""

    def __init__(self, in_dim, hidden=32, n_layers=2, n_classes=18, seed=0):
        rng = np.random.default_rng(seed)
        dims = [in_dim] + [hidden] * n_layers
        self.n_layers = n_layers
        self.p = {}
        for i in range(n_layers):
            self.p[f"W{i}"] = rng.normal(0.0, np.sqrt(2.0 / dims[i]), (dims[i], dims[i + 1]))
            self.p[f"b{i}"] = np.zeros(dims[i + 1])
        out_dim = 4 * dims[-1]
        self.p["Wo"] = rng.normal(0.0, np.sqrt(1.0 / out_dim), (out_dim, n_classes))
        self.p["bo"] = np.zeros(n_classes)

    def forward(self, x, a, flow_idx):
        cache = {"a": a, "flow_idx": flow_idx, "ax": [], "pre": []}
        h = x
        for i in range(self.n_layers):
            ah = a @ h
            pre = ah @ self.p[f"W{i}"] + self.p[f"b{i}"]
            h = np.maximum(pre, 0.0)
            cache["ax"].append(ah)
            cache["pre"].append(pre)

        n, d = h.shape
        cols = np.arange(d)
        arg_max = h.argmax(axis=0)
        g_mean, g_max = h.mean(axis=0), h[arg_max, cols]
        if len(flow_idx):
            hf = h[flow_idx]
            arg_min = hf.argmin(axis=0)
            g_fmean, g_fmin = hf.mean(axis=0), hf[arg_min, cols]
        else:
            arg_min, g_fmean, g_fmin = None, np.zeros(d), np.zeros(d)

        g = np.concatenate([g_mean, g_max, g_fmean, g_fmin])
        z = g @ self.p["Wo"] + self.p["bo"]
        cache.update(g=g, n=n, d=d, arg_max=arg_max, arg_min=arg_min)
        return z, cache

    def backward(self, dz, cache):
        grads = {"Wo": np.outer(cache["g"], dz), "bo": dz.copy()}
        dg = self.p["Wo"] @ dz
        n, d = cache["n"], cache["d"]
        cols = np.arange(d)
        d_mean, d_max, d_fmean, d_fmin = dg[:d], dg[d:2 * d], dg[2 * d:3 * d], dg[3 * d:]

        dh = np.zeros((n, d))
        dh += d_mean[None, :] / n                      # mean pool: every row gets an equal share
        dh[cache["arg_max"], cols] += d_max            # max pool: only the winning row
        fi = cache["flow_idx"]
        if len(fi):
            dh[fi] += d_fmean[None, :] / len(fi)
            dh[fi[cache["arg_min"]], cols] += d_fmin

        for i in reversed(range(self.n_layers)):
            dpre = dh * (cache["pre"][i] > 0)          # ReLU gate
            grads[f"W{i}"] = cache["ax"][i].T @ dpre
            grads[f"b{i}"] = dpre.sum(axis=0)
            dh = cache["a"].T @ (dpre @ self.p[f"W{i}"].T)
        return grads

    def save(self, path, **extra):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, **self.p, **extra)


def load_model(path):
    z = np.load(path, allow_pickle=False)
    classes = [str(c) for c in z["classes"]]
    net = GraphNet(int(z["in_dim"]), int(z["hidden"]), int(z["n_layers"]), len(classes))
    for k in net.p:
        net.p[k] = z[k].copy()
    return net, z["thresholds"], classes


class Adam:
    def __init__(self, params, lr=1e-2, b1=0.9, b2=0.999, eps=1e-8, weight_decay=0.0):
        self.lr, self.b1, self.b2, self.eps, self.wd = lr, b1, b2, eps, weight_decay
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}
        self.t = 0

    def step(self, params, grads):
        self.t += 1
        for k in params:
            g = grads[k] + (self.wd * params[k] if k.startswith("W") else 0.0)
            self.m[k] = self.b1 * self.m[k] + (1 - self.b1) * g
            self.v[k] = self.b2 * self.v[k] + (1 - self.b2) * g * g
            m_hat = self.m[k] / (1 - self.b1 ** self.t)
            v_hat = self.v[k] / (1 - self.b2 ** self.t)
            params[k] -= self.lr * m_hat / (np.sqrt(v_hat) + self.eps)