"""Training, evaluation and threshold selection."""
from __future__ import annotations

import time
from datetime import datetime, timezone

import numpy as np
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix, f1_score,
    precision_recall_curve, precision_recall_fscore_support, roc_auc_score,
)

from .dataset import LABELS, Example, Splits, clean_text
from .model import ToxicityModel, build_pipeline, harm_scores

# Policy targets, chosen on the validation set:
AUTO_REMOVE_PRECISION = 0.98  # auto-removals must be right at least 98% of the time
REVIEW_RECALL = 0.95          # auto + review must catch at least 95% of harmful posts
# The research dataset is ~83% harmful; real traffic is mostly clean. Precision
# depends on that base rate, so thresholds are tuned as if harmful content were
# this share of traffic (each example is re-weighted to match).
PRODUCTION_HARMFUL_RATE = 0.20
C_GRID = (1.0, 4.0, 10.0)


def prevalence_weights(y_harmful: np.ndarray, rate: float = PRODUCTION_HARMFUL_RATE) -> np.ndarray:
    pos = y_harmful.mean()
    if pos in (0.0, 1.0):
        return np.ones(len(y_harmful))
    return np.where(y_harmful, rate / pos, (1 - rate) / (1 - pos))


def fit(train: list[Example], version: str | None = None, c: float = 4.0) -> ToxicityModel:
    pipe = build_pipeline(c)
    pipe.fit([clean_text(e.text) for e in train], [e.label for e in train])
    version = version or datetime.now(timezone.utc).strftime("v%Y%m%d-%H%M%S")
    return ToxicityModel(pipe, version)


def choose_thresholds(y_harmful: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    """Pick two cut-offs on the harm score from the precision/recall curve:
    * auto_remove: lowest score whose precision >= AUTO_REMOVE_PRECISION
    * review:      highest score that still keeps recall >= REVIEW_RECALL
    Posts between the two go to human review."""
    precision, recall, thr = precision_recall_curve(
        y_harmful, scores, sample_weight=prevalence_weights(y_harmful))
    # precision/recall have one more entry than thr; drop the last point.
    precision, recall = precision[:-1], recall[:-1]
    ok_auto = np.where(precision >= AUTO_REMOVE_PRECISION)[0]
    auto = float(thr[ok_auto[0]]) if len(ok_auto) else 1.0
    ok_review = np.where(recall >= REVIEW_RECALL)[0]
    review = float(thr[ok_review[-1]]) if len(ok_review) else 0.5
    review = min(review, auto)
    return {"auto_remove": round(auto, 4), "review": round(review, 4)}


def evaluate(model: ToxicityModel, test: list[Example]) -> dict:
    texts = [e.text for e in test]
    y_true = [e.label for e in test]
    preds = model.predict_many(texts)
    y_pred = [p.label for p in preds]
    scores = np.array([p.harm for p in preds])
    y_harm = np.array([lbl != "clean" for lbl in y_true])

    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=list(LABELS), zero_division=0)
    per_class = {
        lbl: {"precision": round(float(p[i]), 4), "recall": round(float(r[i]), 4),
              "f1": round(float(f[i]), 4), "support": int(s[i])}
        for i, lbl in enumerate(LABELS)
    }
    metrics = {
        "n_test": len(test),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=list(LABELS), average="macro",
                                         zero_division=0)), 4),
        "per_class": per_class,
        "confusion_matrix": {"labels": list(LABELS),
                             "matrix": confusion_matrix(y_true, y_pred, labels=list(LABELS)).tolist()},
    }
    if y_harm.any() and not y_harm.all():
        metrics["harmful_roc_auc"] = round(float(roc_auc_score(y_harm, scores)), 4)
        metrics["harmful_pr_auc"] = round(float(average_precision_score(y_harm, scores)), 4)
    if model.thresholds:
        metrics["policy"] = policy_outcome(y_harm, scores, model.thresholds)
    return metrics


def policy_outcome(y_harm: np.ndarray, scores: np.ndarray, t: dict[str, float]) -> dict:
    """What the thresholds would do to traffic with the production harmful
    rate (test examples re-weighted to that mix)."""
    w = prevalence_weights(y_harm)
    auto = scores >= t["auto_remove"]
    review = (scores >= t["review"]) & ~auto
    share = lambda mask: round(float(w[mask].sum() / w.sum()), 4)
    caught = (auto | review) & y_harm
    return {
        "assumed_harmful_rate": PRODUCTION_HARMFUL_RATE,
        "auto_removed_share": share(auto),
        "review_share": share(review),
        "published_share": share(~auto & ~review),
        "auto_remove_precision": round(float(w[auto & y_harm].sum() / w[auto].sum()), 4) if auto.any() else None,
        "harmful_recall": round(float(caught.sum() / max(y_harm.sum(), 1)), 4),
        "missed_harmful_share_of_published": (
            round(float(w[~auto & ~review & y_harm].sum() / w[~auto & ~review].sum()), 4)
            if (~auto & ~review).any() else None),
        "n": len(scores),
    }


def train_and_evaluate(splits: Splits, extra_train: list[Example] | None = None,
                       version: str | None = None) -> ToxicityModel:
    """Full run: fit on train (+ moderator labels), tune thresholds on val,
    report on the untouched test set."""
    start = time.perf_counter()
    train = splits.train + (extra_train or [])
    # Model selection: pick regularisation strength C by validation macro-F1.
    best_c, best_f1, search = C_GRID[0], -1.0, {}
    val_y = [e.label for e in splits.val]
    for c in C_GRID:
        cand = fit(train, version, c)
        f1 = f1_score(val_y, [p.label for p in cand.predict_many([e.text for e in splits.val])],
                      labels=list(LABELS), average="macro", zero_division=0)
        search[str(c)] = round(float(f1), 4)
        if f1 > best_f1:
            best_c, best_f1, model = c, f1, cand
    val_scores = harm_scores(model, [e.text for e in splits.val])
    model.thresholds = choose_thresholds(np.array([e.label != "clean" for e in splits.val]), val_scores)
    model.metrics = evaluate(model, splits.test)
    model.metrics["model_selection"] = {"param": "C", "val_macro_f1": search, "chosen": best_c}
    model.metrics["train_size"] = len(splits.train) + len(extra_train or [])
    model.metrics["extra_labels"] = len(extra_train or [])
    model.metrics["train_seconds"] = round(time.perf_counter() - start, 1)
    return model
