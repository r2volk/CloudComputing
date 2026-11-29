"""Database-per-tenant isolation, pool budgeting, and transactional quota locking."""

from contextvars import ContextVar
from threading import Lock
import time

from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, inspect, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import engine as legacy_engine
from backend.app.core.pool_budget import attach_mysql_budget, mysql_connection_budget

tenant = ContextVar("tenant", default="legacy")
engines = {}
_engine_meta: dict[str, dict] = {}
_evicted_engine_count = 0
engine_lock = Lock()
_sqlite_write_locks: dict[str, Lock] = {}
_tenant_init_locks: dict[str, Lock] = {}
_initialized_tenants: set[str] = set()
NON_WAREHOUSE_LOCATIONS = {"", "Taller", "Alquilado"}

_QUOTA_NOUNS = {
    "users": ("usuario", "usuarios"),
    "products": ("producto", "productos"),
    "warehouses": ("almacén", "almacenes"),
}


def _quota_limit_message(field: str, limit: int) -> str:
    singular, plural = _QUOTA_NOUNS[field]
    noun = singular if limit == 1 else plural
    return f"Límite del plan alcanzado: máximo {limit} {noun}."


def _sqlite_lock_for(key: str) -> Lock:
    with engine_lock:
        lock = _sqlite_write_locks.get(key)
        if lock is None:
            lock = Lock()
            _sqlite_write_locks[key] = lock
        return lock


def acquire_tenant_write_lock(db: Session, *, refresh_snapshot: bool = False) -> None:
    """Serializa escrituras sensibles a cuotas/correlativos mediante bloqueo transaccional.

    En MySQL usa una fila dedicada (`tenant_quota_locks`) con `SELECT ... FOR UPDATE`,
    que InnoDB mantiene bloqueada exactamente hasta que finaliza el `COMMIT` o `ROLLBACK`
    efectivo en almacenamiento. Las rutas de solo lectura no adquieren este bloqueo.
    """
    key = db.info.get("tenant")
    if not key or key == "legacy":
        return
    if db.info.get("tenant_write_locked"):
        return

    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "mysql":
        from backend.app.models import TenantQuotaLock

        if refresh_snapshot and not db.new and not db.dirty and not db.deleted:
            # Cierra cualquier read-view REPEATABLE READ abierta previamente (p. ej. current_user)
            # antes de esperar por FOR UPDATE, garantizando una vista nueva post-commit anterior.
            db.commit()
            db.info["tenant_write_snapshot_fresh"] = True

        try:
            locked = db.scalar(
                select(TenantQuotaLock.scope)
                .where(TenantQuotaLock.scope == "quota")
                .with_for_update()
            )
            if locked is None:
                db.execute(text("INSERT IGNORE INTO tenant_quota_locks (scope) VALUES ('quota')"))
                db.scalar(
                    select(TenantQuotaLock.scope)
                    .where(TenantQuotaLock.scope == "quota")
                    .with_for_update()
                )
        except OperationalError as exc:
            errno = exc.orig.args[0] if getattr(exc, "orig", None) and getattr(exc.orig, "args", None) else None
            db.rollback()
            if errno == 1205:
                raise HTTPException(
                    503,
                    "El sistema está procesando otra operación sobre esta empresa. Intenta nuevamente en unos segundos.",
                ) from exc
            raise
        db.info["tenant_write_locked"] = True
        return

    if dialect == "sqlite":
        lock = _sqlite_lock_for(key)
        lock.acquire()
        try:
            if refresh_snapshot and not db.new and not db.dirty and not db.deleted:
                db.rollback()
                db.execute(text("BEGIN IMMEDIATE"))
                db.info["tenant_write_snapshot_fresh"] = True
            db.info["sqlite_write_lock"] = lock
            db.info["tenant_write_locked"] = True
        except Exception:
            lock.release()
            raise


def release_tenant_write_lock(db: Session, *, from_session_cleanup: bool = False) -> None:
    """Libera de forma idempotente cualquier bloqueo de escritura adquirido por la sesión."""
    was_locked = bool(db.info.pop("tenant_write_locked", None))
    db.info.pop("tenant_write_snapshot_fresh", None)
    sqlite_lock = db.info.pop("sqlite_write_lock", None)
    if sqlite_lock is not None:
        try:
            sqlite_lock.release()
        except RuntimeError:
            pass

    if not from_session_cleanup and was_locked and db.bind is not None and db.bind.dialect.name == "mysql":
        try:
            if db.in_transaction():
                db.rollback()
        except Exception:
            pass


@event.listens_for(Session, "after_transaction_end")
def _after_session_transaction_end(db: Session, transaction) -> None:
    if not transaction.nested and transaction.parent is None:
        release_tenant_write_lock(db, from_session_cleanup=True)


def ensure_tenant_warehouse_table(target_engine) -> None:
    """Migración aditiva segura para crear tablas y columnas operativas en empresas existentes."""
    from backend.app.models import (
        InventoryValuationEvent,
        InventoryWarehouse,
        TenantAlertState,
        TenantQuotaLock,
    )

    InventoryWarehouse.__table__.create(bind=target_engine, checkfirst=True)
    TenantAlertState.__table__.create(bind=target_engine, checkfirst=True)
    InventoryValuationEvent.__table__.create(bind=target_engine, checkfirst=True)
    TenantQuotaLock.__table__.create(bind=target_engine, checkfirst=True)

    insp = inspect(target_engine)
    if insp.has_table("inventory_assets"):
        cols = {col["name"] for col in insp.get_columns("inventory_assets")}
        if "version" not in cols:
            with target_engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE inventory_assets ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
                )

    with target_engine.begin() as conn:
        if target_engine.dialect.name == "mysql":
            conn.execute(text("INSERT IGNORE INTO tenant_quota_locks (scope) VALUES ('quota')"))
        else:
            conn.execute(text("INSERT OR IGNORE INTO tenant_quota_locks (scope) VALUES ('quota')"))


def _max_cached_tenants(settings) -> int:
    catalog_budget = settings.mysql_catalog_pool_size + settings.mysql_catalog_max_overflow
    per_tenant_budget = max(1, settings.mysql_tenant_pool_size + settings.mysql_tenant_max_overflow)
    available = max(per_tenant_budget, settings.mysql_global_connection_budget - catalog_budget)
    return max(1, available // per_tenant_budget)


def _engine_checkedout(eng) -> int:
    fn = getattr(getattr(eng, "pool", None), "checkedout", None)
    if callable(fn):
        try:
            return int(fn())
        except Exception:
            return 0
    return 0


def acquire_tenant_engine_ref(key: str) -> None:
    if key == "legacy":
        return
    with engine_lock:
        meta = _engine_meta.get(key)
        if meta is not None:
            meta["active_refs"] += 1
            meta["last_used"] = time.monotonic()


def release_tenant_engine_ref(key: str) -> None:
    if key == "legacy":
        return
    with engine_lock:
        meta = _engine_meta.get(key)
        if meta is not None:
            meta["active_refs"] = max(0, int(meta["active_refs"]) - 1)
            meta["last_used"] = time.monotonic()


def _collect_evictable_engines_locked(
    *,
    keep_key: str | None = None,
    ttl_seconds: float | None = None,
    max_cached: int | None = None,
    expired_only: bool = False,
) -> list:
    now = time.monotonic()
    to_dispose = []
    # 1. Evict idle engines past TTL
    if ttl_seconds is not None and ttl_seconds >= 0:
        expired_keys = [
            k
            for k, meta in _engine_meta.items()
            if k != keep_key
            and meta["active_refs"] == 0
            and _engine_checkedout(meta["engine"]) == 0
            and (now - meta["last_used"]) >= ttl_seconds
        ]
        for k in expired_keys:
            meta = _engine_meta.pop(k, None)
            eng = engines.pop(k, None) or (meta["engine"] if meta else None)
            if eng is not None:
                to_dispose.append(eng)

    # 2. Enforce global connection budget using LRU over remaining idle engines
    if not expired_only and max_cached is not None and len(engines) > max_cached:
        idle_candidates = [
            (meta["last_used"], k)
            for k, meta in _engine_meta.items()
            if k != keep_key and meta["active_refs"] == 0 and _engine_checkedout(meta["engine"]) == 0
        ]
        idle_candidates.sort(key=lambda item: item[0])
        for _, k in idle_candidates:
            if len(engines) <= max_cached:
                break
            meta = _engine_meta.pop(k, None)
            eng = engines.pop(k, None) or (meta["engine"] if meta else None)
            if eng is not None:
                to_dispose.append(eng)

    global _evicted_engine_count
    _evicted_engine_count += len(to_dispose)
    return to_dispose


def evict_idle_tenant_engines(
    *,
    keep_key: str | None = None,
    ttl_seconds: float | None = None,
    expired_only: bool = False,
) -> int:
    """Descarta motores de empresas inactivos sin transacciones ni conexiones en uso."""
    settings = get_settings()
    ttl = settings.mysql_tenant_idle_ttl_seconds if ttl_seconds is None else ttl_seconds
    max_cached = _max_cached_tenants(settings)
    with engine_lock:
        to_dispose = _collect_evictable_engines_locked(
            keep_key=keep_key,
            ttl_seconds=ttl,
            max_cached=max_cached,
            expired_only=expired_only,
        )
    for eng in to_dispose:
        eng.dispose()
    return len(to_dispose)


def pool_budget_snapshot() -> dict:
    """Devuelve la configuración vigente y ocupación actual del presupuesto de pools."""
    settings = get_settings()
    with engine_lock:
        total_checked_out = sum(_engine_checkedout(meta["engine"]) for meta in _engine_meta.values())
        active_refs = sum(int(meta["active_refs"]) for meta in _engine_meta.values())
        cached_tenants = len(engines)
        evicted = _evicted_engine_count
    budget_info = mysql_connection_budget.snapshot()
    return {
        "catalog_pool_size": settings.mysql_catalog_pool_size,
        "catalog_max_overflow": settings.mysql_catalog_max_overflow,
        "tenant_pool_size": settings.mysql_tenant_pool_size,
        "tenant_max_overflow": settings.mysql_tenant_max_overflow,
        "pool_timeout": settings.mysql_pool_timeout,
        "global_connection_budget": settings.mysql_global_connection_budget,
        "max_cached_tenants": _max_cached_tenants(settings),
        "cached_tenants": cached_tenants,
        "active_refs": active_refs,
        "total_checked_out": total_checked_out,
        "evicted_engines": evicted,
        "physical_in_use": budget_info["physical_in_use"],
        "catalog_physical_in_use": budget_info["catalog_physical_in_use"],
        "tenant_physical_in_use": budget_info["tenant_physical_in_use"],
        "catalog_reserve": budget_info["catalog_reserve"],
        "budget_rejections": budget_info["budget_rejections"],
    }


mysql_connection_budget.set_evict_callback(
    lambda keep_key: evict_idle_tenant_engines(keep_key=keep_key, ttl_seconds=0)
)


def _init_lock_for(key: str) -> Lock:
    with engine_lock:
        lock = _tenant_init_locks.get(key)
        if lock is None:
            lock = Lock()
            _tenant_init_locks[key] = lock
        return lock


def tenant_engine(key):
    if key == "legacy":
        return legacy_engine
    with engine_lock:
        existing = engines.get(key)
        if existing is not None:
            meta = _engine_meta.get(key)
            if meta is not None:
                meta["last_used"] = time.monotonic()
            return existing

    from backend.app.platform import Company, PlatformSession

    to_dispose = []
    with _init_lock_for(key):
        with engine_lock:
            existing = engines.get(key)
            if existing is not None:
                meta = _engine_meta.get(key)
                if meta is not None:
                    meta["last_used"] = time.monotonic()
                return existing

        # Query catalog and run one-time schema check strictly outside engine_lock
        # so do_connect -> evict_idle_tenant_engines can never deadlock on engine_lock.
        with PlatformSession() as db:
            company = db.get(Company, key)
            if not company:
                raise HTTPException(401, "Empresa desconocida")
            from backend.app.core.mysql_tenants import (
                build_pymysql_ssl_args,
                resolve_url,
                strip_ssl_query_params,
            )

            url = resolve_url(company.database_url)

        settings = get_settings()
        is_sqlite = url.get_backend_name() == "sqlite"
        is_mysql = url.get_backend_name() == "mysql"
        eng = create_engine(
            strip_ssl_query_params(url) if is_mysql else url,
            pool_pre_ping=True,
            pool_recycle=settings.mysql_pool_recycle,
            connect_args=(
                {"check_same_thread": False}
                if is_sqlite
                else build_pymysql_ssl_args(url, settings) if is_mysql else {}
            ),
            **(
                {}
                if is_sqlite
                else {
                    "pool_size": settings.mysql_tenant_pool_size,
                    "max_overflow": settings.mysql_tenant_max_overflow,
                    "pool_timeout": settings.mysql_pool_timeout,
                }
            ),
        )
        if is_mysql:
            attach_mysql_budget(eng, is_catalog=False, tenant_key=key)

        needs_schema_check = key not in _initialized_tenants
        if needs_schema_check:
            try:
                ensure_tenant_warehouse_table(eng)
            except Exception:
                eng.dispose()
                raise
            _initialized_tenants.add(key)

        with engine_lock:
            if key not in engines:
                engines[key] = eng
                _engine_meta[key] = {"engine": eng, "last_used": time.monotonic(), "active_refs": 0}
                to_dispose = _collect_evictable_engines_locked(
                    keep_key=key,
                    ttl_seconds=settings.mysql_tenant_idle_ttl_seconds,
                    max_cached=_max_cached_tenants(settings),
                    expired_only=False,
                )
            else:
                meta = _engine_meta.get(key)
                if meta is not None:
                    meta["last_used"] = time.monotonic()
                eng.dispose()
            result_engine = engines[key]

    for old_eng in to_dispose:
        old_eng.dispose()
    return result_engine


def evict_tenant_engine(key: str) -> None:
    """Descarta y cierra el pool cacheado de un tenant si existe."""
    _initialized_tenants.discard(key)
    with engine_lock:
        meta = _engine_meta.pop(key, None)
        engine = engines.pop(key, None) or (meta["engine"] if meta else None)
    if engine is not None:
        engine.dispose()


@event.listens_for(Session, "before_flush")
def enforce_limits(db, context, instances):
    key = db.info.get("tenant")
    if not key or db.info.get("skip_entitlement"):
        return
    from backend.app.platform import entitlement
    from backend.app.models import AdminUser, InventoryAsset, InventoryWarehouse

    needs_lock = any(
        isinstance(x, (AdminUser, InventoryAsset, InventoryWarehouse))
        for x in (db.new | db.dirty)
    )
    if needs_lock:
        acquire_tenant_write_lock(db, refresh_snapshot=False)

    limits = entitlement(key)
    use_share_read = db.bind is not None and db.bind.dialect.name == "mysql"

    for model, field in ((AdminUser, "users"), (InventoryAsset, "products")):
        added = sum(isinstance(x, model) for x in db.new)
        removed = sum(isinstance(x, model) for x in db.deleted)
        if not added:
            continue
        cnt_stmt = select(func.count()).select_from(model)
        if use_share_read:
            cnt_stmt = cnt_stmt.with_for_update(read=True)
        current_count = db.scalar(cnt_stmt) or 0
        if current_count + added - removed > limits[field]:
            raise HTTPException(409, _quota_limit_message(field, limits[field]))

    wh_added = sum(isinstance(x, InventoryWarehouse) for x in db.new)
    wh_removed = sum(isinstance(x, InventoryWarehouse) for x in db.deleted)
    if wh_added:
        wh_stmt = select(func.count()).select_from(InventoryWarehouse)
        if use_share_read:
            wh_stmt = wh_stmt.with_for_update(read=True)
        current_wh = db.scalar(wh_stmt) or 0
        if current_wh + wh_added - wh_removed > limits["warehouses"]:
            raise HTTPException(409, _quota_limit_message("warehouses", limits["warehouses"]))

    if any(isinstance(x, InventoryAsset) for x in db.new | db.dirty):
        loc_stmt = (
            select(InventoryAsset.location, func.count())
            .where(
                InventoryAsset.location.is_not(None),
                InventoryAsset.location != "",
            )
            .group_by(InventoryAsset.location)
        )
        if use_share_read:
            loc_stmt = loc_stmt.with_for_update(read=True)
        loc_counts = {loc: int(cnt) for loc, cnt in db.execute(loc_stmt).all() if loc}
        for x in db.new:
            if isinstance(x, InventoryAsset) and x.location:
                loc_counts[x.location] = loc_counts.get(x.location, 0) + 1
        for x in db.deleted:
            if isinstance(x, InventoryAsset) and x.location:
                loc_counts[x.location] = loc_counts.get(x.location, 0) - 1
        for x in db.dirty:
            if isinstance(x, InventoryAsset) and x not in db.deleted:
                hist = inspect(x).attrs.location.history
                if hist.deleted and hist.added:
                    old_loc = hist.deleted[0]
                    new_loc = hist.added[0]
                    if old_loc:
                        loc_counts[old_loc] = loc_counts.get(old_loc, 0) - 1
                    if new_loc:
                        loc_counts[new_loc] = loc_counts.get(new_loc, 0) + 1
        locations = {
            loc
            for loc, cnt in loc_counts.items()
            if cnt > 0 and loc not in NON_WAREHOUSE_LOCATIONS
        }
        if len(locations) > limits["warehouses"]:
            raise HTTPException(409, _quota_limit_message("warehouses", limits["warehouses"]))
