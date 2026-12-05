"""Post held-back examples to the API as if real users were posting.

Uses the 'traffic' split, which is never used for training or evaluation.
Mixes in clean posts to approximate real traffic (default 80% clean).

usage: python -m scripts.simulate_traffic --n 300 [--rate 5] [--api http://localhost:8000]
"""
import argparse
import html
import random
import re
import time

import httpx

from app.registry import base_splits

_RT = re.compile(r'^\W*(RT\s+)?@\w+:\s*')


def as_post(tweet: str) -> str:
    """Make a dataset tweet read like a forum post: unescape HTML and drop
    leading retweet markers. The words the model sees are unchanged."""
    text = html.unescape(tweet)
    for _ in range(3):
        text = _RT.sub("", text)
    return text.strip(' "\u201c\u201d') or html.unescape(tweet)


HANDLES = ["river_k", "nova22", "j.bennett", "quietfox", "ash_m", "pixelpaul", "dee_codes",
           "marcus.t", "lin_y", "sam_rivers", "kai.o", "zoe_writes", "omar_h", "tess", "bigdan"]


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
