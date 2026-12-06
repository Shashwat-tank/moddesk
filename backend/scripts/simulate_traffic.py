"""Post held-back examples to the API as if real users were posting.

Uses the 'traffic' split, which is never used for training or evaluation.
Mixes in clean posts to approximate real traffic (default 80% clean).

usage: python -m scripts.simulate_traffic --n 300 [--rate 5] [--api http://localhost:8000]
"""
import argparse
import random
import time

import httpx

from app.demo import HANDLES, as_post
from app.registry import base_splits

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--rate", type=float, default=0, help="posts per second (0 = as fast as possible)")
    ap.add_argument("--clean-share", type=float, default=0.8)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    pool = base_splits().traffic
    clean = [e for e in pool if e.label == "clean"]
    harmful = [e for e in pool if e.label != "clean"]
    counts: dict[str, int] = {}
    with httpx.Client(base_url=args.api, timeout=10) as client:
        for _ in range(args.n):
            ex = rng.choice(clean if rng.random() < args.clean_share else harmful)
            r = client.post("/api/posts", json={"author": rng.choice(HANDLES), "text": as_post(ex.text)})
            r.raise_for_status()
            action = r.json()["action"]
            counts[action] = counts.get(action, 0) + 1
            if args.rate:
                time.sleep(1 / args.rate)
    print(counts)


if __name__ == "__main__":
    main()
