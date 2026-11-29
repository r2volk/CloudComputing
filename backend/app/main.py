import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import FileResponse
from starlette.staticfiles import NotModifiedResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from backend.app import models  # noqa: F401  (registra las tablas en el metadata)
from backend.app.api import admin, auth
from backend.app.core.audit_context import (
    capture_request_context,
    reset_request_context,
)
from backend.app.core.config import get_settings
from backend.app.core.database import Base, engine, is_mysql_lock_conflict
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

    if settings.environment == "production":
        # Production uses the previously migrated schema; startup never seeds or migrates.
        from sqlalchemy import inspect
        from backend.app.platform import Catalog

        existing = set(inspect(engine).get_table_names())
        required = set(Base.metadata.tables) | set(Catalog.metadata.tables)
        if required - existing:
            raise RuntimeError(
                "Faltan tablas de producción; ejecutar una migración explícita"
            )
    else:
        migrate_catalog()
        Base.metadata.create_all(bind=engine)
        from backend.app.core.tenancy import ensure_tenant_warehouse_table

        ensure_tenant_warehouse_table(engine)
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

_VALIDATION_FIELD_LABELS = {
    "payment_method": "Método de pago",
    "plan_id": "Plan seleccionado",
    "email": "Correo electrónico",
    "password": "Contraseña",
    "name": "Nombre",
    "company": "Empresa",
    "company_name": "Nombre de empresa",
    "company_code": "Código de empresa",
    "admin_full_name": "Nombre del administrador",
    "username": "Usuario",
    "message": "Mensaje",
    "sku": "SKU",
    "qr": "Código QR",
    "ubicacion": "Ubicación",
    "categoriaId": "Categoría",
    "category_id": "Categoría",
    "filtro": "Filtro de estado",
    "estado": "Estado",
    "page": "Página",
    "page_size": "Tamaño de página",
    "precio": "Precio",
    "nombre": "Nombre",
    "codigo": "Código",
    "capacidad": "Capacidad",
    "version": "Versión",
    "users": "Usuarios",
    "products": "Productos",
    "warehouses": "Almacenes",
    "price_monthly_usd": "Precio mensual",
    "months": "Meses",
}


def _translate_validation_error(err: dict) -> dict:
    msg = str(err.get("msg", "")).strip()
    err_type = str(err.get("type", ""))
    ctx = err.get("ctx") or {}
    loc = [str(part) for part in err.get("loc", []) if part != "body"]
    raw_field = loc[-1] if loc else ""
    field_label = _VALIDATION_FIELD_LABELS.get(raw_field, raw_field)

    if err_type == "missing" or "Field required" in msg:
        es_msg = "Este campo es obligatorio."
    elif "string_pattern_mismatch" in err_type or "should match pattern" in msg.lower():
        es_msg = "El valor seleccionado no es válido para este filtro."
    elif "greater_than_equal" in err_type:
        es_msg = f"El valor debe ser mayor o igual a {ctx.get('ge', 0)}."
    elif "greater_than" in err_type:
        es_msg = f"El valor debe ser mayor que {ctx.get('gt', 0)}."
    elif "less_than_equal" in err_type:
        es_msg = f"El valor debe ser menor o igual a {ctx.get('le', '')}."
    elif "less_than" in err_type:
        es_msg = f"El valor debe ser menor que {ctx.get('lt', '')}."
    elif "int_parsing" in err_type or "int_type" in err_type or "valid integer" in msg.lower():
        es_msg = "Ingresa un número entero válido."
    elif (
        "float_parsing" in err_type
        or "decimal_parsing" in err_type
        or "float_type" in err_type
        or "valid number" in msg.lower()
        or "valid decimal" in msg.lower()
    ):
        es_msg = "Ingresa un número válido."
    elif "bool_parsing" in err_type or "bool_type" in err_type:
        es_msg = "El valor debe ser verdadero o falso."
    elif "string_too_short" in err_type:
        es_msg = f"Debe tener al menos {ctx.get('min_length', 1)} caracteres."
    elif "string_too_long" in err_type:
        es_msg = f"No puede superar {ctx.get('max_length', 255)} caracteres."
    elif ("value_error" in err_type and "email" in err_type) or "valid email" in msg.lower():
        es_msg = "Ingresa una dirección de correo electrónico válida."
    elif "literal_error" in err_type or "enum" in err_type:
        es_msg = "Valor no permitido. Selecciona una de las opciones válidas."
    elif msg.startswith("Value error, "):
        es_msg = msg[len("Value error, "):]
    else:
        es_msg = msg or "Dato inválido."

    if field_label and field_label.lower() not in es_msg.lower():
        readable = f"{field_label}: {es_msg}"
    else:
        readable = es_msg

    return {
        "type": err_type or "value_error",
        "loc": list(err.get("loc", [])),
        "msg": readable,
    }


@app.exception_handler(RequestValidationError)
async def spanish_validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": [_translate_validation_error(err) for err in exc.errors()]},
    )


@app.exception_handler(SQLAlchemyTimeoutError)
async def pool_budget_timeout_exception_handler(
    _request: Request, _exc: SQLAlchemyTimeoutError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Capacidad temporal de base de datos alcanzada. Intenta nuevamente en unos segundos."
        },
    )


@app.exception_handler(OperationalError)
async def catalog_lock_conflict_handler(request: Request, exc: OperationalError):
    if (
        request.method in {"POST", "PUT"}
        and request.url.path.startswith(settings.api_v1_prefix + "/saas/")
        and is_mysql_lock_conflict(exc)
    ):
        return JSONResponse(
            status_code=503,
            content={"detail": "La operación de catálogo está ocupada. Intenta nuevamente en unos segundos."},
        )
    raise exc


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
async def backup_maintenance_write_guard(request: Request, call_next):
    from backend.app.core.maintenance import (
        acquire_http_write_slot,
        release_http_write_slot,
    )

    api_prefix = settings.api_v1_prefix + "/"
    exempt_write_paths = {
        settings.api_v1_prefix + "/saas/backups/run",
    }
    if (
        request.method not in {"POST", "PUT", "PATCH", "DELETE"}
        or not request.url.path.startswith(api_prefix)
        or request.url.path in exempt_write_paths
    ):
        return await call_next(request)

    lease = await anyio.to_thread.run_sync(acquire_http_write_slot)
    if lease is None:
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": "5"},
            content={
                "detail": "Respaldo en curso: escrituras pausadas temporalmente por mantenimiento. Intenta nuevamente en unos segundos."
            },
        )
    try:
        return await call_next(request)
    finally:
        await anyio.to_thread.run_sync(release_http_write_slot, lease)


@app.middleware("http")
async def resolve_tenant(request, call_next):
    from backend.app.core.tenancy import tenant
    from backend.app.platform import entitlement
    from jose import jwt, JWTError

    protected = request.url.path.startswith(
        settings.api_v1_prefix + "/"
    ) or request.url.path.startswith(settings.public_upload_url + "/")
    if not protected:
        return await call_next(request)
    public_saas_paths = {
        settings.api_v1_prefix + "/saas/public-plans",
        settings.api_v1_prefix + "/saas/register",
        settings.api_v1_prefix + "/saas/contact",
    }
    if request.url.path in public_saas_paths:
        marker = tenant.set("legacy")
        try:
            return await call_next(request)
        finally:
            tenant.reset(marker)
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
            await anyio.to_thread.run_sync(entitlement, key)
        marker = tenant.set(key)
        try:
            return await call_next(request)
        finally:
            tenant.reset(marker)
    except HTTPException as exc:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    except SQLAlchemyTimeoutError:
        return JSONResponse(
            {
                "detail": "Capacidad temporal de base de datos alcanzada. Intenta nuevamente en unos segundos."
            },
            status_code=503,
        )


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


# Registered last so API, uploads and health always take precedence.
class ReactFiles(StaticFiles):
    async def get_response(self, path, scope):
        first = path.lstrip("/").split("/", 1)[0]
        if first in {"api", "uploads", "health", "docs", "redoc", "openapi.json"}:
            raise HTTPException(404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or Path(path).suffix:
                raise
            return await super().get_response("index.html", scope)

    def file_response(self, full_path, stat_result, scope, status_code=200):
        file = Path(full_path)
        if file.suffix == ".html":
            response = FileResponse(file, stat_result=stat_result, status_code=status_code)
            response.headers["Cache-Control"] = "no-cache, max-age=0, must-revalidate"
            etag = f'"{sha256(file.read_bytes()).hexdigest()}"'
            response.headers["ETag"] = etag
            # Deployments can reuse modification times. Only validate HTML by content.
            validators = Headers(scope=scope).get("if-none-match", "").split(",")
            if any(tag.strip().removeprefix("W/") in {etag, "*"} for tag in validators):
                return NotModifiedResponse(response.headers)
            return response

        response = super().file_response(full_path, stat_result, scope, status_code)
        if file.parent == Path(self.directory).resolve() / "static" and re.fullmatch(
            r".+-[A-Za-z0-9_-]{8}\.(?:js|css)", file.name
        ):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", ReactFiles(directory=frontend_dist, html=True), name="react")
