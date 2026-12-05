"""The toxicity classifier: TF-IDF features + logistic regression.

Why this model: it trains in seconds on a laptop, predicts in well under a
millisecond, and is explainable, because every word has a learned weight per
class. That makes "why was this flagged?" answerable for moderators.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .dataset import LABELS, clean_text


def build_pipeline(c: float = 4.0) -> Pipeline:
    words = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=60_000,
                            sublinear_tf=True, lowercase=True, token_pattern=r"(?u)\b\w[\w']*\b")
    # Character n-grams catch obfuscated spellings ("f*ck", "idiooot").
    chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3,
                            max_features=120_000, sublinear_tf=True, lowercase=True)
    return Pipeline([
        ("features", FeatureUnion([("words", words), ("chars", chars)])),
        ("clf", LogisticRegression(C=c, class_weight="balanced", max_iter=3000)),
    ])


@dataclass
class Prediction:
    label: str
    probabilities: dict[str, float]

    @property
    def harm(self) -> float:
        """Probability the text is harmful in any way (offensive or hate)."""
        return 1.0 - self.probabilities["clean"]


@dataclass
class ToxicityModel:
    pipeline: Pipeline
    version: str
    thresholds: dict[str, float] = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)

    @property
    def classes(self) -> list[str]:
        return list(self.pipeline.named_steps["clf"].classes_)

    def predict(self, text: str) -> Prediction:
        return self.predict_many([text])[0]

    def predict_many(self, texts: list[str]) -> list[Prediction]:
        probs = self.pipeline.predict_proba([clean_text(t) for t in texts])
        out = []
        for row in probs:
            p = {c: float(v) for c, v in zip(self.classes, row)}
            for label in LABELS:  # a class missing from training gets 0
                p.setdefault(label, 0.0)
            out.append(Prediction(max(p, key=p.get), p))
        return out

    def explain(self, text: str, top: int = 6) -> list[dict]:
        """Words that pushed the prediction towards 'harmful'.

        For a linear model, each word's contribution to a class score is
        tf-idf value x learned weight. We compare harmful classes against
        'clean' and return the strongest positive contributors.
        """
        features = self.pipeline.named_steps["features"]
        words: TfidfVectorizer = dict(features.transformer_list)["words"]
        clf: LogisticRegression = self.pipeline.named_steps["clf"]
        x = words.transform([clean_text(text)])
        n_words = len(words.vocabulary_)
        idx = {c: i for i, c in enumerate(clf.classes_)}
        coef = clf.coef_[:, :n_words]  # word block comes first in the union
        harmful = [idx[c] for c in ("offensive", "hate") if c in idx]
        direction = coef[harmful].max(axis=0) - coef[idx["clean"]]
        vocab = words.get_feature_names_out()
        row = x.tocoo()
        contrib = [(vocab[j], float(v * direction[j])) for j, v in zip(row.col, row.data)]
        # Drop placeholders added by clean_text, and weak contributors.
        contrib = [c for c in contrib if c[1] > 0 and not {"user", "url"} & set(c[0].split())]
        contrib.sort(key=lambda c: c[1], reverse=True)
        if contrib:
            floor = contrib[0][1] * 0.15
            contrib = [c for c in contrib if c[1] >= floor]
        return [{"term": t, "weight": round(w, 4)} for t, w in contrib[:top]]

    # --- persistence ----------------------------------------------------
    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pipeline, directory / "pipeline.joblib")
        meta = {"version": self.version, "thresholds": self.thresholds, "metrics": self.metrics}
        (directory / "meta.json").write_text(json.dumps(meta, indent=2))
        return directory

    @classmethod
    def load(cls, directory: Path) -> "ToxicityModel":
        meta = json.loads((directory / "meta.json").read_text())
        return cls(joblib.load(directory / "pipeline.joblib"), meta["version"],
                   meta["thresholds"], meta["metrics"])


def harm_scores(model: ToxicityModel, texts: list[str]) -> np.ndarray:
    return np.array([p.harm for p in model.predict_many(texts)])
