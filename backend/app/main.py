from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.app import models  # noqa: F401  (registra las tablas en el metadata)
from backend.app.api import admin, auth
from backend.app.core.audit_context import (
    capture_request_context,
    reset_request_context,
)
from backend.app.core.config import get_settings
from backend.app.core.database import Base, engine
from backend.app.seed_data import ensure_seed_data

settings = get_settings()


def documentation_urls(environment: str) -> dict[str, str | None]:
    """Expone la documentación interactiva solo en desarrollo local."""
    if environment == "development":
        return {
            "openapi_url": "/openapi.json",
            "docs_url": "/docs",
            "redoc_url": "/redoc",
        }
    return {"openapi_url": None, "docs_url": None, "redoc_url": None}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Path(settings.upload_directory).mkdir(parents=True, exist_ok=True)
    from backend.app.platform import migrate_catalog

    migrate_catalog()
    Base.metadata.create_all(bind=engine)
    ensure_seed_data()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    **documentation_urls(settings.environment),
)
if settings.force_https:
    app.add_middleware(HTTPSRedirectMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
from backend.app.platform import router as platform_router

app.include_router(platform_router, prefix=settings.api_v1_prefix)
from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from backend.app.api.dependencies import current_user


@app.get(settings.public_upload_url + "/{filename:path}")
def private_upload(filename: str, user=Depends(current_user)):
    from backend.app.core.tenancy import tenant

    root = Path(settings.upload_directory).resolve()
    key = tenant.get()
    if key != "legacy":
        root = root / key
    path = (root / filename).resolve()
    if (
        not filename.startswith("inventory/")
        or not path.is_relative_to(root / "inventory")
        or not path.is_file()
    ):
        raise HTTPException(404)
    return FileResponse(path)


@app.middleware("http")
async def resolve_tenant(request, call_next):
    from backend.app.core.tenancy import tenant
    from backend.app.platform import entitlement
    from jose import jwt, JWTError

    key = "legacy"
    try:
        if request.url.path.endswith("/auth/login") and request.method == "POST":
            body = await request.json()
            username = body.get("usuario", "")
            if "/" in username:
                key = username.split("/", 1)[0]
        else:
            bearer = request.headers.get("authorization", "")
            raw = (
                bearer[7:]
                if bearer.lower().startswith("bearer ")
                else request.cookies.get("inventario_access")
            )
            if request.url.path.endswith("/auth/refresh"):
                body = await request.json()
                raw = body.get("refreshToken") or request.cookies.get(
                    "inventario_refresh"
                )
            if raw:
                try:
                    claims = jwt.decode(raw, settings.secret_key, algorithms=["HS256"])
                    key = claims.get("tenant", "legacy")
                except JWTError:
                    return JSONResponse({"detail": "Sesión inválida"}, status_code=401)
        if key != "legacy":
            entitlement(key)
        marker = tenant.set(key)
        try:
            return await call_next(request)
        finally:
            tenant.reset(marker)
    except HTTPException as exc:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(admin.router, prefix=settings.api_v1_prefix)


@app.middleware("http")
async def audit_request_context(request, call_next):
    tokens = capture_request_context(request)
    try:
        return await call_next(request)
    finally:
        reset_request_context(tokens)


@app.get("/health", tags=["Sistema"])
def health() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}
