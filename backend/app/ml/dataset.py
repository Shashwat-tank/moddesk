"""Loading, cleaning and splitting labelled moderation data.

The default source is the Davidson et al. (2017) hate-speech dataset
(about 25k labelled tweets, MIT licence). Any CSV with `text` and `label`
columns using the labels below can be used instead, e.g. Jigsaw data
converted with scripts/convert_jigsaw.py.
"""
from __future__ import annotations

import csv
import html
import random
import re
from dataclasses import dataclass
from pathlib import Path

LABELS = ("clean", "offensive", "hate")
_DAVIDSON_CLASS = {"0": "hate", "1": "offensive", "2": "clean"}

_URL = re.compile(r"https?://\S+")
_MENTION = re.compile(r"@\w+")
_RT = re.compile(r"^\s*(rt\s+)+", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Normalise noise that carries no meaning for moderation: HTML entities,
    links, user handles and retweet markers."""
    text = html.unescape(text)
    text = _URL.sub(" URL ", text)
    text = _MENTION.sub(" @user ", text)
    text = _RT.sub("", text)
    return _SPACES.sub(" ", text).strip()


@dataclass
class Example:
    text: str
    label: str


def load_davidson(path: Path) -> list[Example]:
    with open(path, newline="", encoding="utf-8") as f:
        return [Example(row["tweet"], _DAVIDSON_CLASS[row["class"]]) for row in csv.DictReader(f)]


def load_generic(path: Path) -> list[Example]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = [Example(r["text"], r["label"]) for r in csv.DictReader(f)]
    bad = {r.label for r in rows} - set(LABELS)
    if bad:
        raise ValueError(f"unknown labels in {path}: {sorted(bad)}")
    return rows


def load(path: Path) -> list[Example]:
    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f))
    return load_davidson(path) if "tweet" in header else load_generic(path)


@dataclass
class Splits:
    train: list[Example]
    val: list[Example]
    test: list[Example]
    # Held back from training and evaluation: the traffic simulator posts these,
    # so moderator labels on them can be trained on without leaking into test.
    traffic: list[Example]


def stratified_split(examples: list[Example], val: float = 0.15, test: float = 0.15,
                     traffic: float = 0.10, seed: int = 42) -> Splits:
    """Split each label separately so rare classes (hate is ~6%) appear in
    every split in the same proportion. Fixed seed = reproducible test set."""
    rng = random.Random(seed)
    by_label: dict[str, list[Example]] = {}
    for ex in examples:
        by_label.setdefault(ex.label, []).append(ex)
    out = Splits([], [], [], [])
    for label in sorted(by_label):
        items = by_label[label][:]
        rng.shuffle(items)
        n_test, n_val, n_tr = (round(len(items) * x) for x in (test, val, traffic))
        out.test += items[:n_test]
        out.val += items[n_test:n_test + n_val]
        out.traffic += items[n_test + n_val:n_test + n_val + n_tr]
        out.train += items[n_test + n_val + n_tr:]
    for part in (out.train, out.val, out.test, out.traffic):
        rng.shuffle(part)
    return out
