"""Fill a fresh database with a week of realistic demo activity, so the
dashboard has history the first time you open it. See app/demo.py.

usage: python -m scripts.seed_demo [--posts 1500] [--days 7]
"""
import argparse

from app.demo import seed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--posts", type=int, default=1500)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--clean-share", type=float, default=0.8)
    args = ap.parse_args()
    print(seed(args.posts, args.days, args.clean_share))


if __name__ == "__main__":
    main()
