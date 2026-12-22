from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import (
    APP_BASE_PATH,
    INIT_DB,
    IS_PRODUCTION,
    SEED_DEMO,
    SESSION_SECRET,
    STATIC_DIR,
    require_runtime_config,
)
from .database import Base, SessionLocal, engine
from .routes import router
from .seed import seed_demo


require_runtime_config()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if INIT_DB:
        Base.metadata.create_all(bind=engine)
    if SEED_DEMO:
        if not INIT_DB:
            raise RuntimeError("OD_SEED_DEMO requires OD_INIT_DB=true.")
        with SessionLocal() as db:
            seed_demo(db)
    yield


class ArtifactStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        prefix = APP_BASE_PATH.strip("/")
        if prefix and (path == prefix or path.startswith(prefix + "/")):
            path = path[len(prefix):].lstrip("/")
        if path == "health" or path.startswith("api/"):
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path or "index.html", scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


app = FastAPI(
    title="ОмскДоставка 55 API",
    version="1.0.0",
    description="API диспетчерской и службы доставки по Омску.",
    lifespan=lifespan,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="od_session",
    max_age=12 * 60 * 60,
    same_site="lax",
    https_only=IS_PRODUCTION,
)
app.include_router(router)


def database_health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="База данных недоступна.") from exc


@app.get("/health", include_in_schema=False)
def health():
    return database_health()


@app.get("/api/omskdelivery/health", include_in_schema=False)
def api_health():
    return database_health()


if STATIC_DIR.is_dir() and (STATIC_DIR / "index.html").is_file():
    app.mount("/", ArtifactStaticFiles(directory=str(STATIC_DIR), html=True), name="frontend")
