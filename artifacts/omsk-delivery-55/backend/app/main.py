from __future__ import annotations

from contextlib import asynccontextmanager
import os
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles
from starlette.responses import PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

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
from .migrations import ensure_profile_columns


require_runtime_config()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if INIT_DB:
        Base.metadata.create_all(bind=engine)
    ensure_profile_columns()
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
            response = await super().get_response(path or "index.html", scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            response = await super().get_response("index.html", scope)
            path = "index.html"
        filename = path.rsplit("/", 1)[-1]
        if path.startswith("assets/") and any(len(part) >= 8 for part in filename.split(".")):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.startswith("images/") or path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".woff2")):
            response.headers["Cache-Control"] = "public, max-age=604800, stale-while-revalidate=86400"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


app = FastAPI(
    title="ОмскДоставка 55 API",
    version="1.0.0",
    description="API диспетчерской и службы доставки по Омску.",
    lifespan=lifespan,
)
app.add_middleware(GZipMiddleware, minimum_size=500)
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


def public_site_base(request: Request) -> str:
    configured = os.environ.get("PUBLIC_APP_URL") or os.environ.get("SITE_URL")
    prefix = (os.environ.get("APP_BASE_PATH") or os.environ.get("BASE_PATH") or "").strip()
    prefix = f"/{prefix.strip('/')}" if prefix.strip("/") else ""
    if configured:
        parsed = urlsplit(configured)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise RuntimeError("PUBLIC_APP_URL or SITE_URL must be an absolute HTTP(S) URL.")
        path = parsed.path.rstrip("/")
        if prefix and not path.endswith(prefix):
            path += prefix
        return f"{parsed.scheme}://{parsed.netloc}{path}"
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc)).split(",")[0].strip()
    path = request.scope.get("root_path", "").rstrip("/")
    if prefix and not path.endswith(prefix):
        path += prefix
    return f"{scheme}://{host}{path}"


@app.get("/robots.txt", include_in_schema=False)
def robots_txt(request: Request) -> PlainTextResponse:
    base = public_site_base(request)
    site_path = urlsplit(base).path.rstrip("/")
    blocked = ["/login", "/dashboard", "/dispatch", "/orders", "/courier", "/finance", "/containers", "/retention"]
    lines = ["User-agent: *", f"Allow: {site_path}/", *(f"Disallow: {site_path}{path}" for path in blocked), "Disallow: /api/", f"Sitemap: {base}/sitemap.xml"]
    return PlainTextResponse("\n".join(lines) + "\n", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(request: Request) -> Response:
    from xml.sax.saxutils import escape

    base = public_site_base(request)
    urls = "".join(f"<url><loc>{escape(base + path if path != '/' else base + '/')}</loc><changefreq>weekly</changefreq></url>" for path in ("/", "/track"))
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


if APP_BASE_PATH.strip("/"):
    app.add_api_route(f"{APP_BASE_PATH.rstrip('/')}/robots.txt", robots_txt, methods=["GET"], include_in_schema=False)
    app.add_api_route(f"{APP_BASE_PATH.rstrip('/')}/sitemap.xml", sitemap_xml, methods=["GET"], include_in_schema=False)


if STATIC_DIR.is_dir() and (STATIC_DIR / "index.html").is_file():
    app.mount("/", ArtifactStaticFiles(directory=str(STATIC_DIR), html=True), name="frontend")
