"""Runtime configuration from environment variables."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repository root


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("MODDESK_DATABASE_URL", f"sqlite:///{ROOT / 'backend' / 'moddesk.db'}")
    models_dir: Path = Path(os.getenv("MODDESK_MODELS_DIR", ROOT / "models"))
    dataset_path: Path = Path(os.getenv("MODDESK_DATASET", ROOT / "data" / "davidson_labeled_data.csv"))
    cors_origins: tuple[str, ...] = tuple(os.getenv("MODDESK_CORS_ORIGINS", "http://localhost:5173").split(","))
    # A claimed queue item returns to the queue if not decided within this time.
    claim_timeout_seconds: int = int(os.getenv("MODDESK_CLAIM_TIMEOUT", "300"))


settings = Settings()
