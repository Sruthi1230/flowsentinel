import numpy as np

from flowsentinel.models.gnn_numpy import GraphNet, bce_with_logits
from flowsentinel.models.graph_data import group_split


def _toy(n=7, f=5, c=4, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, f))
    a = (rng.random((n, n)) < 0.3).astype(float)
    a = ((a + a.T) > 0).astype(float)
    np.fill_diagonal(a, 1.0)
    d = a.sum(1)
    a = a / np.sqrt(d)[:, None] / np.sqrt(d)[None, :]
    return x, a, np.array([0, 3]), (rng.random(c) < 0.5).astype(float)


def _loss(net, x, a, fi, y, pw):
    z, _ = net.forward(x, a, fi)
    return bce_with_logits(z, y, pw)[0]


def test_gradients_match_numeric():
    x, a, fi, y = _toy()
    pw = np.array([1.0, 2.0, 3.0, 1.5])
    net = GraphNet(in_dim=5, hidden=6, n_layers=2, n_classes=4, seed=1)
    z, cache = net.forward(x, a, fi)
    grads = net.backward(bce_with_logits(z, y, pw)[1], cache)

    rng = np.random.default_rng(0)
    eps = 1e-6
    for name, p in net.p.items():
        flat = p.reshape(-1)  # a view, so edits change the parameter
        for j in rng.choice(flat.size, size=min(6, flat.size), replace=False):
            old = flat[j]
            flat[j] = old + eps
            up = _loss(net, x, a, fi, y, pw)
            flat[j] = old - eps
            down = _loss(net, x, a, fi, y, pw)
            flat[j] = old
            numeric = (up - down) / (2 * eps)
            analytic = grads[name].reshape(-1)[j]
            assert abs(numeric - analytic) <= 1e-5 + 1e-4 * abs(numeric), (name, j, numeric, analytic)


def test_baseline_has_no_message_passing_weights():
    net = GraphNet(in_dim=5, n_layers=0, n_classes=4)
    assert set(net.p) == {"Wo", "bo"}


def test_group_split_has_no_leakage():
    groups = np.array([f"f{i % 10}" for i in range(100)])
    tr, va, te = group_split(groups, seed=0)
    sets = [set(groups[i]) for i in (tr, va, te)]
    assert not (sets[0] & sets[1]) and not (sets[0] & sets[2]) and not (sets[1] & sets[2])
    assert len(tr) + len(va) + len(te) == 100