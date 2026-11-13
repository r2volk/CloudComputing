"""Additive SaaS catalog migration; existing inventory tables are never altered."""

from datetime import date
import calendar
from pathlib import Path
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy import String, Integer, Boolean, Date, ForeignKey, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from backend.app.core.database import engine
from backend.app.core.config import PROJECT_ROOT
from backend.app.api.dependencies import current_user
from backend.app.models import AdminUser, InventoryAsset


def subscription_end(start, cycle):
    month = start.month + (12 if cycle == "annual" else 1)
    year = start.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


class Catalog(DeclarativeBase):
    pass


class Plan(Catalog):
    __tablename__ = "saas_plans"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    users: Mapped[int] = mapped_column(Integer)
    products: Mapped[int] = mapped_column(Integer)
    warehouses: Mapped[int] = mapped_column(Integer)


class Company(Catalog):
    __tablename__ = "saas_companies"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    database_url: Mapped[str] = mapped_column(String(1000))
    plan_id: Mapped[str] = mapped_column(ForeignKey("saas_plans.id"))
    cycle: Mapped[str] = mapped_column(String(10), default="monthly")
    starts: Mapped[date] = mapped_column(Date)
    expires: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active")


class SubscriptionRevision(Catalog):
    __tablename__ = "saas_subscription_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("saas_companies.id"))
    plan_id: Mapped[str] = mapped_column(String(40))
    cycle: Mapped[str] = mapped_column(String(10))
    starts: Mapped[date] = mapped_column(Date)
    expires: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))


def revision(c):
    return SubscriptionRevision(
        **{
            k: getattr(c, k)
            for k in ("plan_id", "cycle", "starts", "expires", "status")
        },
        company_id=c.id
    )


PlatformSession = sessionmaker(bind=engine, expire_on_commit=False)


def migrate_catalog():
    Catalog.metadata.create_all(engine)
    with PlatformSession() as db:
        for key, name, u, p, w in [
            ("basic", "Básico", 3, 100, 1),
            ("professional", "Profesional", 10, 1000, 3),
            ("enterprise", "Empresarial", 50, 10000, 10),
        ]:
            if not db.get(Plan, key):
                db.add(Plan(id=key, name=name, users=u, products=p, warehouses=w))
        db.commit()


def entitlement(key):
    with PlatformSession() as db:
        c = db.get(Company, key)
        if (
            not c
            or not c.active
            or c.status != "active"
            or not c.starts <= date.today() <= c.expires
        ):
            raise HTTPException(403, "Empresa suspendida o suscripción no vigente")
        p = db.get(Plan, c.plan_id)
        return {k: getattr(p, k) for k in ("users", "products", "warehouses")}


def owner(user=Depends(current_user)):
    from backend.app.core.tenancy import tenant

    if tenant.get() != "legacy" or not user.is_super_admin:
        raise HTTPException(403, "Acceso exclusivo del propietario")
    return user


class PlanInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    users: int = Field(ge=1, le=100000)
    products: int = Field(ge=1, le=10000000)
    warehouses: int = Field(ge=1, le=10000)


class CompanyInput(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    name: str = Field(min_length=2, max_length=160)
    plan_id: str
    admin: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")


class SubscriptionInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    active: bool
    plan_id: str
    cycle: str = Field(pattern="^(monthly|annual)$")
    starts: date
    expires: date
    status: str = Field(pattern="^(active|suspended|cancelled|expired)$")


router = APIRouter(prefix="/saas", tags=["SaaS"])


def company_out(c):
    return {
        k: getattr(c, k)
        for k in (
            "id",
            "name",
            "active",
            "plan_id",
            "cycle",
            "starts",
            "expires",
            "status",
        )
    }


@router.get("/plans", dependencies=[Depends(owner)])
def plans():
    with PlatformSession() as db:
        return [
            {
                k: getattr(p, k)
                for k in ("id", "name", "users", "products", "warehouses")
            }
            for p in db.scalars(select(Plan))
        ]


@router.put("/plans/{key}", dependencies=[Depends(owner)])
def save_plan(key: str, payload: PlanInput):
    if not re.fullmatch("[a-z][a-z0-9-]{1,39}", key):
        raise HTTPException(422, "Identificador inválido")
    with PlatformSession() as db:
        p = db.get(Plan, key) or Plan(id=key)
        for k, v in payload.model_dump().items():
            setattr(p, k, v)
        db.add(p)
        db.commit()
    return {"ok": True}


@router.get("/companies", dependencies=[Depends(owner)])
def companies():
    with PlatformSession() as db:
        return [company_out(c) for c in db.scalars(select(Company))]


@router.post("/companies", status_code=201, dependencies=[Depends(owner)])
def create_company(payload: CompanyInput):
    from backend.app.core.database import Base
    from backend.app.core.security import hash_password
    from backend.app.seed_data import CATEGORIES, INVENTORY_STATES
    from backend.app.models import InventoryCategory, InventoryState
    from backend.app.schemas import ADMIN_MODULES
    from sqlalchemy import create_engine

    if payload.id == "legacy":
        raise HTTPException(409, "Identificador reservado")
    from backend.app.core.config import get_settings

    from backend.app.core.config import get_settings
    from backend.app.core.mysql_tenants import provision
    from sqlalchemy.engine import make_url

    with PlatformSession() as db:
        if db.get(Company, payload.id):
            raise HTTPException(409, "Empresa ya existente")
        if not db.get(Plan, payload.plan_id):
            raise HTTPException(422, "Plan desconocido")
        if make_url(get_settings().database_url).get_backend_name() == "mysql":
            try:
                stored_url, e = provision(payload.id)
            except ValueError as exc:
                raise HTTPException(409, str(exc))
        else:
            root = Path(get_settings().tenant_directory)
            if not root.is_absolute():
                root = PROJECT_ROOT / root
            root.mkdir(parents=True, exist_ok=True)
            path = root / (payload.id + ".db")
            try:
                path.touch(exist_ok=False)
            except FileExistsError:
                raise HTTPException(409, "Empresa ya existente")
            stored_url = "sqlite:///" + str(path)
            e = create_engine(stored_url, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        with Session(e) as local:
            local.add(
                AdminUser(
                    full_name=payload.admin,
                    email=str(payload.email),
                    username=payload.admin,
                    password_hash=hash_password(payload.password),
                    role="Administrador",
                    is_super_admin=False,
                    modules=sorted(ADMIN_MODULES),
                )
            )
            for key, label, code, icon in CATEGORIES:
                local.add(
                    InventoryCategory(id=key, label=label, code=code, icon_name=icon)
                )
            for i, (name, immutable) in enumerate(INVENTORY_STATES):
                local.add(
                    InventoryState(name=name, is_immutable=immutable, sort_order=i)
                )
            local.commit()
        c = Company(
            id=payload.id,
            name=payload.name,
            database_url=stored_url,
            plan_id=payload.plan_id,
            cycle=payload.cycle,
            starts=date.today(),
            expires=subscription_end(date.today(), payload.cycle),
            status="active",
            active=True,
        )
        db.add(c)
        db.flush()
        db.add(revision(c))
        db.commit()
        return company_out(c)


@router.put("/companies/{key}", dependencies=[Depends(owner)])
def update_company(key: str, payload: SubscriptionInput):
    if payload.expires < payload.starts:
        raise HTTPException(422, "Fechas inválidas")
    with PlatformSession() as db:
        c = db.get(Company, key)
        if not c:
            raise HTTPException(404, "Empresa desconocida")
        if not db.get(Plan, payload.plan_id):
            raise HTTPException(422, "Plan desconocido")
        for k, v in payload.model_dump().items():
            setattr(c, k, v)
        db.add(revision(c))
        db.commit()
        return company_out(c)


@router.get("/usage")
def usage(user=Depends(current_user)):
    from backend.app.core.tenancy import tenant, tenant_engine

    key = tenant.get()
    if key == "legacy":
        return {"owner": user.is_super_admin}
    with PlatformSession() as catalog, Session(tenant_engine(key)) as db:
        c = catalog.get(Company, key)
        return {
            "company": company_out(c),
            "limits": entitlement(key),
            "used": {
                "users": db.scalar(select(func.count()).select_from(AdminUser)),
                "products": db.scalar(select(func.count()).select_from(InventoryAsset)),
                "warehouses": db.scalar(
                    select(func.count(func.distinct(InventoryAsset.location)))
                ),
            },
        }


@router.get("/stats", dependencies=[Depends(owner)])
def stats():
    from backend.app.core.tenancy import tenant_engine

    with PlatformSession() as db:
        cs = list(db.scalars(select(Company)))
        result = {
            "companies": len(cs),
            "active": sum(c.active for c in cs),
            "users": 0,
            "products": 0,
        }
        for c in cs:
            with Session(tenant_engine(c.id)) as local:
                for key, model in [("users", AdminUser), ("products", InventoryAsset)]:
                    result[key] += (
                        local.scalar(select(func.count()).select_from(model)) or 0
                    )
        return result


@router.get("/companies/{key}/subscriptions", dependencies=[Depends(owner)])
def subscription_history(key: str):
    with PlatformSession() as db:
        return [
            {
                k: getattr(r, k)
                for k in (
                    "id",
                    "company_id",
                    "plan_id",
                    "cycle",
                    "starts",
                    "expires",
                    "status",
                )
            }
            for r in db.scalars(
                select(SubscriptionRevision)
                .where(SubscriptionRevision.company_id == key)
                .order_by(SubscriptionRevision.id)
            )
        ]
