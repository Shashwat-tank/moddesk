"""Test setup: a small synthetic dataset and a throwaway database, so the
suite runs in seconds without the real data."""
import csv
import os
import random
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="moddesk-test-"))
# Set MODDESK_TEST_DATABASE_URL to run the suite against PostgreSQL instead of SQLite.
os.environ["MODDESK_DATABASE_URL"] = os.getenv("MODDESK_TEST_DATABASE_URL", f"sqlite:///{TMP / 'test.db'}")
os.environ["MODDESK_MODELS_DIR"] = str(TMP / "models")
os.environ["MODDESK_DATASET"] = str(TMP / "data.csv")


def _make_dataset(path: Path, n: int = 600) -> None:
    rng = random.Random(0)
    clean = ["great answer thanks", "i love this recipe", "see you at the game tonight",
             "what a lovely morning", "this helped me a lot", "congrats on the new job"]
    offensive = ["shut up you clown", "this is crap and you are dumb", "what a stupid take loser"]
    hate = ["those zorblings are vermin", "all zorblings should leave", "zorblings are subhuman trash"]
    rows = []
    for i in range(n):
        r = rng.random()
        label, pool = ("clean", clean) if r < 0.5 else ("offensive", offensive) if r < 0.8 else ("hate", hate)
        rows.append({"text": f"{rng.choice(pool)} {rng.choice(['', 'today', 'honestly', 'lol'])}", "label": label})
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["text", "label"])
        w.writeheader()
        w.writerows(rows)


_make_dataset(TMP / "data.csv")


@pytest.fixture(scope="session")
def trained_model():
    from app.config import settings
    from app.ml.dataset import load, stratified_split
    from app.ml import train as train_mod

    train_mod.C_GRID = (4.0,)  # one fit keeps the suite fast
    model = train_mod.train_and_evaluate(stratified_split(load(settings.dataset_path)), version="v1")
    model.save(settings.models_dir / "v1")
    return model


@pytest.fixture(scope="session")
def client(trained_model):
    from fastapi.testclient import TestClient

    from app.main import app
    from scripts.create_users import main as create_users

    create_users()
    with TestClient(app) as c:
        yield c


def login(client, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def mod(client):
    return login(client, "maya", "moderator-demo-pass")


@pytest.fixture(scope="session")
def mod2(client):
    return login(client, "leo", "moderator-demo-pass")


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin", "admin-demo-pass")
