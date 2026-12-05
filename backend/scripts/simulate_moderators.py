"""Work through part of the review queue as demo moderators, using the
dataset's human labels as the 'correct' ruling. Fills the dashboard and
produces training data for retraining.

usage: python -m scripts.simulate_moderators --n 30 [--api http://localhost:8000]
"""
import argparse
import random

import httpx

from app.ml.dataset import clean_text
from app.registry import base_splits
from scripts.simulate_traffic import as_post

MODS = [("maya", "moderator-demo-pass"), ("leo", "moderator-demo-pass")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--api", default="http://localhost:8000")
    args = ap.parse_args()
    truth = {clean_text(as_post(e.text)): e.label for e in base_splits().traffic}
    rng = random.Random(1)
    with httpx.Client(base_url=args.api, timeout=10) as c:
        tokens = [c.post("/api/auth/login", json={"username": u, "password": p}).json()["token"] for u, p in MODS]
        done = 0
        while done < args.n:
            h = {"Authorization": f"Bearer {tokens[done % len(tokens)]}"}
            item = c.post("/api/queue/next", headers=h, json={}).json()
            if item is None:
                break
            label = truth.get(clean_text(item["post"]["text"]), item["post"]["predicted_label"])
            action = "approve" if label == "clean" or (label == "offensive" and rng.random() < 0.3) else "remove"
            c.post(f"/api/queue/{item['item_id']}/decide", headers=h,
                   json={"action": action, "label": label, "note": ""}).raise_for_status()
            done += 1
    print(f"decided {done} items")


if __name__ == "__main__":
    main()
