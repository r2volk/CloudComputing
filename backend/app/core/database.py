from collections.abc import Generator

from sqlalchemy import create_engine, make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.mysql_tenants import build_pymysql_ssl_args, strip_ssl_query_params


def is_mysql_lock_conflict(exc: Exception) -> bool:
    return isinstance(exc, OperationalError) and bool(exc.orig.args) and exc.orig.args[0] in (1205, 1213)


class Base(DeclarativeBase):
    pass


settings = get_settings()
url = make_url(settings.database_url)
_is_sqlite = url.get_backend_name() == "sqlite"
_is_mysql = url.get_backend_name() == "mysql"
engine = create_engine(
    strip_ssl_query_params(url) if _is_mysql else url,
    pool_pre_ping=True,
    pool_recycle=settings.mysql_pool_recycle,
    connect_args=(
        {"check_same_thread": False}
        if _is_sqlite
        else build_pymysql_ssl_args(url, settings) if _is_mysql else {}
    ),
    **(
        {}
        if _is_sqlite
        else {
            "pool_size": settings.mysql_catalog_pool_size,
            "max_overflow": settings.mysql_catalog_max_overflow,
            "pool_timeout": settings.mysql_pool_timeout,
        }
    ),
)
if _is_mysql:
    from backend.app.core.pool_budget import attach_mysql_budget

    attach_mysql_budget(engine, is_catalog=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        release_tenant_engine_ref,
        release_tenant_write_lock,
        tenant,
        tenant_engine,
    )

    key = tenant.get()
    eng = tenant_engine(key)
    acquire_tenant_engine_ref(key)
    db = Session(
        bind=eng,
        autoflush=False,
        expire_on_commit=False,
        info={"tenant": key} if key != "legacy" else {},
    )
    try:
        # Read endpoints execute lock-free under InnoDB MVCC; mutating endpoints
        # acquire a narrow per-tenant row write lock only when needed.
        yield db
    finally:
        try:
            release_tenant_write_lock(db)
            db.close()
        finally:
            release_tenant_engine_ref(key)
