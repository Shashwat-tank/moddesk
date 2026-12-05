"""Train the first model from the labelled CSV and save it to models/<version>.

usage: python -m scripts.train_initial [path/to/data.csv]
"""
import json
import sys
from pathlib import Path

from app.config import settings
from app.ml.dataset import load, stratified_split
from app.ml.train import train_and_evaluate


def main() -> None:
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else settings.dataset_path
    splits = stratified_split(load(data))
    print(f"train={len(splits.train)} val={len(splits.val)} test={len(splits.test)} traffic={len(splits.traffic)}")
    model = train_and_evaluate(splits, version="v1")
    out = model.save(settings.models_dir / model.version)
    print(json.dumps({"thresholds": model.thresholds, **model.metrics}, indent=2))
    print(f"saved to {out}")


if __name__ == "__main__":
    main()
