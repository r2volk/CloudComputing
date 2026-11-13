"""Database-per-tenant isolation. Tenant selection comes only from verified JWTs."""

from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import Session
from fastapi import HTTPException
from backend.app.core.database import Base, engine as legacy_engine
from backend.app.core.config import PROJECT_ROOT

tenant = ContextVar("tenant", default="legacy")
engines = {}
engine_lock = Lock()


def tenant_engine(key):
    if key == "legacy":
        return legacy_engine
    from backend.app.platform import Company, PlatformSession

    with PlatformSession() as db:
        company = db.get(Company, key)
        if not company:
            raise HTTPException(401, "Empresa desconocida")
        from backend.app.core.mysql_tenants import resolve_url

        url = resolve_url(company.database_url)
    with engine_lock:
        if key not in engines:
            engines[key] = create_engine(
                url,
                pool_pre_ping=True,
                connect_args=(
                    {"check_same_thread": False}
                    if url.get_backend_name() == "sqlite"
                    else {}
                ),
            )
        return engines[key]


@event.listens_for(Session, "before_flush")
def enforce_limits(db, context, instances):
    key = db.info.get("tenant")
    if not key:
        return
    from backend.app.platform import entitlement
    from backend.app.models import AdminUser, InventoryAsset

    limits = entitlement(key)
    for model, field in ((AdminUser, "users"), (InventoryAsset, "products")):
        added = sum(isinstance(x, model) for x in db.new)
        removed = sum(isinstance(x, model) for x in db.deleted)
        if (
            added
            and (db.scalar(select(func.count()).select_from(model)) or 0)
            + added
            - removed
            > limits[field]
        ):
            raise HTTPException(409, "Límite del plan: " + field)
    if any(isinstance(x, InventoryAsset) for x in db.new | db.dirty):
        assets = list(db.scalars(select(InventoryAsset))) + [
            x for x in db.new if isinstance(x, InventoryAsset)
        ]
        locations = {x.location for x in assets if x not in db.deleted and x.location}
        if len(locations) > limits["warehouses"]:
            raise HTTPException(409, "Límite de almacenes del plan")
