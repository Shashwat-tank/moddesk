import numpy as np

from app.ml.dataset import Example, clean_text, stratified_split
from app.ml.train import choose_thresholds, prevalence_weights
from app.registry import Verdict, decide, promotion_check


def test_clean_text_normalises_noise():
    assert clean_text("RT @bob: hi &amp; bye http://x.co/abc") == "@user : hi & bye URL"


def test_stratified_split_is_disjoint_and_keeps_proportions():
    data = [Example(f"t{i}", "hate" if i % 10 == 0 else "clean") for i in range(1000)]
    s = stratified_split(data)
    parts = [s.train, s.val, s.test, s.traffic]
    assert sum(map(len, parts)) == 1000
    texts = [e.text for p in parts for e in p]
    assert len(set(texts)) == 1000  # no example in two splits
    for p in parts:
        share = sum(e.label == "hate" for e in p) / len(p)
        assert abs(share - 0.1) < 0.02


def test_split_is_reproducible():
    data = [Example(f"t{i}", "clean") for i in range(100)]
    assert [e.text for e in stratified_split(data).test] == [e.text for e in stratified_split(data).test]


def test_prevalence_weights_reach_target_rate():
    y = np.array([True] * 80 + [False] * 20)
    w = prevalence_weights(y, rate=0.2)
    assert abs(w[y].sum() / w.sum() - 0.2) < 1e-9


def test_thresholds_are_ordered_and_meet_targets():
    rng = np.random.default_rng(0)
    y = rng.random(5000) < 0.5
    scores = np.clip(np.where(y, rng.normal(0.8, 0.15, 5000), rng.normal(0.3, 0.15, 5000)), 0, 1)
    t = choose_thresholds(y, scores)
    assert 0 <= t["review"] <= t["auto_remove"] <= 1
    w = prevalence_weights(y)
    caught = scores >= t["review"]
    assert caught[y].mean() >= 0.95


def test_model_learns_and_explains(trained_model):
    assert trained_model.metrics["accuracy"] > 0.9
    pred = trained_model.predict("those zorblings are vermin")
    assert pred.label == "hate"
    terms = [e["term"] for e in trained_model.explain("those zorblings are vermin")]
    assert any("zorbling" in t or "vermin" in t for t in terms)
    assert trained_model.predict("thanks, great answer").label == "clean"


def test_policy_actions(trained_model):
    t = trained_model.thresholds
    assert decide(trained_model, trained_model.predict("great answer thanks")).action == "publish"
    v: Verdict = decide(trained_model, trained_model.predict("zorblings are subhuman trash"))
    assert v.action in ("review", "auto_remove") and v.priority > 1


def test_promotion_gate():
    cur = {"macro_f1": 0.80, "policy": {"harmful_recall": 0.95}}
    assert promotion_check({"macro_f1": 0.81, "policy": {"harmful_recall": 0.95}}, cur)[0]
    assert not promotion_check({"macro_f1": 0.70, "policy": {"harmful_recall": 0.96}}, cur)[0]
    assert not promotion_check({"macro_f1": 0.82, "policy": {"harmful_recall": 0.90}}, cur)[0]
    assert promotion_check({"macro_f1": 0.5}, {})[0]
