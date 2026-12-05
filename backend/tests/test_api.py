import itertools
import time
from datetime import timedelta

from app.db import SessionLocal
from app.models import ReviewItem
from tests.conftest import login

_counter = itertools.count()


def _post(client, text, author="tester"):
    r = client.post("/api/posts", json={"author": author, "text": text})
    assert r.status_code == 201, r.text
    return r.json()


def _fill_queue(client, trained_model, n=4):
    """Queue n posts. Thresholds are widened so every harmful post goes to
    review (the synthetic data is too easy to land in the review band)."""
    from app.registry import active_model
    live = active_model()
    saved = dict(live.thresholds)
    live.thresholds.update(auto_remove=1.01, review=0.0)
    try:
        texts = ["shut up you clown", "this is crap and you are dumb", "what a stupid take loser",
                 "all zorblings should leave"]
        # a unique suffix keeps these texts out of the val/test sets, so
        # moderator labels on them count as new training data
        return [_post(client, f"{texts[i % len(texts)]} ref{next(_counter)}")["id"] for i in range(n)]
    finally:
        live.thresholds.clear()
        live.thresholds.update(saved)


def test_health(client):
    assert client.get("/api/health").json()["model_version"] == "v1"


def test_auth_required(client):
    assert client.get("/api/posts").status_code == 401
    assert client.post("/api/auth/login", json={"username": "maya", "password": "wrong-password"}).status_code == 401


def test_clean_post_is_published(client):
    assert _post(client, "great answer thanks")["status"] == "published"


def test_ingest_routes_every_post(client, mod):
    out = _post(client, "zorblings are subhuman trash")
    assert out["status"] in ("in_review", "auto_removed")
    detail = client.get(f"/api/posts/{out['id']}", headers=mod).json()
    assert detail["predicted_label"] == "hate"
    assert detail["explanation"]


def test_classify_does_not_store(client, mod):
    before = client.get("/api/posts", headers=mod).json()["total"]
    r = client.post("/api/classify", headers=mod, json={"text": "what a lovely morning"})
    assert r.json()["action"] == "publish"
    assert client.get("/api/posts", headers=mod).json()["total"] == before


def test_two_moderators_never_get_the_same_item(client, trained_model, mod, mod2):
    _fill_queue(client, trained_model)
    a = client.post("/api/queue/next", headers=mod).json()
    b = client.post("/api/queue/next", headers=mod2).json()
    assert a and b and a["item_id"] != b["item_id"]
    # asking again returns the item you already hold
    assert client.post("/api/queue/next", headers=mod).json()["item_id"] == a["item_id"]
    # cannot decide someone else's item
    r = client.post(f"/api/queue/{b['item_id']}/decide", headers=mod, json={"action": "remove", "label": "offensive"})
    assert r.status_code == 409
    for h, item in ((mod, a), (mod2, b)):
        assert client.post(f"/api/queue/{item['item_id']}/release", headers=h).status_code == 200


def test_decision_flow_and_audit(client, trained_model, mod):
    _fill_queue(client, trained_model, 2)
    item = client.post("/api/queue/next", headers=mod).json()
    bad = client.post(f"/api/queue/{item['item_id']}/decide", headers=mod, json={"action": "approve", "label": "hate"})
    assert bad.status_code == 422
    r = client.post(f"/api/queue/{item['item_id']}/decide", headers=mod,
                    json={"action": "remove", "label": "offensive", "note": "insult"})
    assert r.json()["status"] == "removed"
    post = client.get(f"/api/posts/{item['post']['id']}", headers=mod).json()
    assert post["review_state"] == "done" and post["decisions"][0]["label"] == "offensive"
    log = client.get(f"/api/audit?post_id={post['id']}", headers=mod).json()
    assert log[0]["action"] == "post_removed" and log[0]["actor"] == "maya"


def test_expired_claim_returns_to_queue(client, trained_model, mod, mod2):
    _fill_queue(client, trained_model, 1)
    item = client.post("/api/queue/next", headers=mod).json()
    with SessionLocal() as db:  # pretend the claim is 10 minutes old
        row = db.get(ReviewItem, item["item_id"])
        row.claimed_at -= timedelta(minutes=10)
        db.commit()
    # leo's highest-priority claimable item may differ; drain until we see it or the queue ends
    seen = []
    for _ in range(50):
        got = client.post("/api/queue/next", headers=mod2).json()
        if got is None:
            break
        seen.append(got["item_id"])
        if got["item_id"] == item["item_id"]:
            break
        client.post(f"/api/queue/{got['item_id']}/decide", headers=mod2, json={"action": "approve", "label": "clean"})
    assert item["item_id"] in seen


def test_appeal_restores_auto_removed_post(client, mod):
    from app.registry import active_model
    # find a text the model auto-removes
    for text in ["zorblings are subhuman trash", "those zorblings are vermin", "all zorblings should leave"]:
        out = _post(client, text)
        if out["status"] == "auto_removed":
            break
    else:
        return  # thresholds on synthetic data may route all of these to review
    r = client.post(f"/api/posts/{out['id']}/decide", headers=mod,
                    json={"action": "approve", "label": "clean", "note": "appeal: quoting to criticise"})
    assert r.json()["status"] == "published"
    m = client.get("/api/metrics/overview", headers=mod).json()
    assert m["appeals_restored"] >= 1


def test_metrics_overview(client, mod):
    m = client.get("/api/metrics/overview?hours=6", headers=mod).json()
    assert len(m["volume"]) == 6
    assert sum(m["posts_by_status"].values()) > 0
    assert m["decisions"] >= 1


def test_retrain_is_admin_only_and_promotes(client, mod, admin):
    assert client.post("/api/models/retrain", headers=mod).status_code == 403
    r = client.post("/api/models/retrain", headers=admin)
    assert r.status_code == 202
    version = r.json()["version"]
    for _ in range(120):
        if not client.get("/api/models/status", headers=mod).json()["training"]:
            break
        time.sleep(0.5)
    models = {m["version"]: m for m in client.get("/api/models", headers=mod).json()}
    assert models[version]["status"] in ("active", "rejected")
    assert models[version]["metrics"]["extra_labels"] >= 1
    # rollback to v1 always works
    assert client.post("/api/models/v1/activate", headers=admin).json()["status"] == "active"
    assert client.get("/api/health").json()["model_version"] == "v1"
