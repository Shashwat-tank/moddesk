"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import registry
from .config import settings
from .db import Base, SessionLocal, engine
from .routers import audit, auth, metrics, models_admin, posts, queue

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        model = registry.load_active(db)
    if model is None:
        logging.warning("No trained model found. Run: python -m scripts.train_initial")
    elif settings.demo_mode:
        from . import demo
        demo.create_users()
        if demo.is_empty():
            logging.info("Demo mode: seeding sample data %s", demo.seed(posts=1200))
        demo.start_live_traffic()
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
    return {"ok": True, "model_version": version, "demo": settings.demo_mode}


# Single-container deployment: serve the built React app for every non-API path.
if (settings.static_dir / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (settings.static_dir / path).resolve()
        if path and file.is_file() and settings.static_dir.resolve() in file.parents:
            return FileResponse(file)
        return FileResponse(settings.static_dir / "index.html")
