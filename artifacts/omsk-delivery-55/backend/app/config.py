from __future__ import annotations

import os
from pathlib import Path

APP_ENV = os.getenv("APP_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"
ARTIFACT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = Path(os.getenv("STATIC_DIR", str(ARTIFACT_DIR / "dist" / "public"))).resolve()
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "uploads"))).resolve()
APP_BASE_PATH = os.getenv("APP_BASE_PATH", "/")
DATABASE_URL = os.getenv("DATABASE_URL", "")
SESSION_SECRET = os.getenv("SESSION_SECRET", "")

DEMO_ENABLED = os.getenv(
    "OD_DEMO_ENABLED",
    "false" if IS_PRODUCTION else "true",
).lower() in {"1", "true", "yes", "on"}
INIT_DB = os.getenv("OD_INIT_DB", "false" if IS_PRODUCTION else "true").lower() in {
    "1",
    "true",
    "yes",
    "on",
}
SEED_DEMO = os.getenv("OD_SEED_DEMO", "false" if IS_PRODUCTION else "true").lower() in {
    "1",
    "true",
    "yes",
    "on",
}

MAX_PROOF_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}


def require_runtime_config() -> None:
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required.")
    if not SESSION_SECRET and APP_ENV != "test":
        raise RuntimeError("SESSION_SECRET is required for signed staff sessions.")
    if IS_PRODUCTION and DEMO_ENABLED and not os.getenv("OD_DEMO_PASSWORD"):
        raise RuntimeError(
            "OD_DEMO_PASSWORD must be configured before enabling production demo login."
        )
