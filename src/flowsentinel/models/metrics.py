
import numpy as np


def prf(y_true, y_pred):
    """Per-column precision, recall, F1 and support."""
    tp = (y_true * y_pred).sum(0)
    fp = ((1 - y_true) * y_pred).sum(0)
    fn = (y_true * (1 - y_pred)).sum(0)

    precision = np.divide(
        tp,
        tp + fp,
        out=np.zeros_like(tp),
        where=(tp + fp) > 0
    )

    recall = np.divide(
        tp,
        tp + fn,
        out=np.zeros_like(tp),
        where=(tp + fn) > 0
    )

    f1 = np.divide(
        2 * precision * recall,
        precision + recall,
        out=np.zeros_like(tp),
        where=(precision + recall) > 0
    )

    return precision, recall, f1, y_true.sum(0)


def macro_f1(y_true, y_pred):
    """Mean F1 over classes that actually occur in y_true."""
    _, _, f1, support = prf(y_true, y_pred)

    mask = support > 0

    return float(f1[mask].mean()) if mask.any() else 0.0


def tune_thresholds(y_true, probs, grid=np.linspace(0.25, 0.95, 15)):
    """Decision threshold that maximises F1 (use validation data only)."""
    th = np.full(y_true.shape[1], 0.5)

    for c in range(y_true.shape[1]):
        if y_true[:, c].sum() == 0:
            continue

        best = -1.0

        for t in grid:
            pred = (probs[:, [c]] >= t).astype(float)
            f1 = prf(y_true[:, [c]], pred)[2][0]

            if f1 > best:
                best, th[c] = f1, t

    return th
