"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import registry
from .config import settings
from .db import Base, SessionLocal, engine
from .routers import audit, auth, metrics, models_admin, posts, queue

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if registry.load_active(db) is None:
            logging.warning("No trained model found. Run: python -m scripts.train_initial")
    yield


app = FastAPI(title="ModDesk", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, posts.router, queue.router, metrics.router, models_admin.router, audit.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    try:
        version = registry.active_model().version
    except RuntimeError:
        version = None
    return {"ok": True, "model_version": version}
