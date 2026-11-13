from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    connect_args=(
        {"check_same_thread": False}
        if settings.database_url.startswith("sqlite")
        else {}
    ),
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    from backend.app.core.tenancy import tenant, tenant_engine
    from sqlalchemy import text

    key = tenant.get()
    db = Session(
        bind=tenant_engine(key),
        autoflush=False,
        expire_on_commit=False,
        info={"tenant": key} if key != "legacy" else {},
    )
    try:
        # Serialize tenant transactions on SQLite so concurrent inserts cannot bypass quotas.
        if key != "legacy" and db.bind.dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
        if key != "legacy" and db.bind.dialect.name == "mysql":
            from backend.app.models import InventoryState
            from sqlalchemy import select

            db.execute(
                select(InventoryState)
                .order_by(InventoryState.name)
                .limit(1)
                .with_for_update()
            ).first()
        yield db
    finally:
        db.close()
