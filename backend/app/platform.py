"""Additive SaaS catalog migration; existing inventory tables are never altered."""

from datetime import date, datetime
import calendar
from contextlib import ExitStack, contextmanager
import json
import logging
from pathlib import Path
import re
import secrets
from threading import Lock
from time import sleep
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    delete,
    func,
    inspect,
    select,
    text,
)
from sqlalchemy.exc import OperationalError, TimeoutError as SQLAlchemyTimeoutError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from backend.app.core.database import engine, is_mysql_lock_conflict
from backend.app.core.config import PROJECT_ROOT
from backend.app.api.dependencies import current_user
from backend.app.models import AdminUser, InventoryAsset, as_utc, utcnow

logger = logging.getLogger(__name__)

DEFAULT_PLANS = [
    (
        "basic",
        "Básico",
        29,
        39,
        3,
        500,
        1,
        "Operaciones comerciales que centralizan su primer almacén en la nube.",
        True,
        [
            "Hasta 3 usuarios con roles asignados",
            "Hasta 500 productos registrados",
            "1 almacén operativo en la nube",
            "Control de inventario y movimientos en tiempo real",
            "Reportes de inventario",
        ],
    ),
    (
        "professional",
        "Profesional",
        59,
        79,
        10,
        2000,
        3,
        "Empresas en expansión con varias sedes, trazabilidad y reportes.",
        False,
        [
            "Hasta 10 usuarios con control por módulos",
            "Hasta 2,000 productos registrados",
            "Hasta 3 almacenes conectados",
            "Estadísticas operativas y comparación entre almacenes",
            "Reportes avanzados en PDF y CSV",
        ],
    ),
    (
        "enterprise",
        "Empresarial",
        200,
        300,
        50,
        15000,
        10,
        "Cadenas y operadores multi-sede con el panel corporativo completo.",
        False,
        [
            "Hasta 50 usuarios simultáneos",
            "Hasta 15,000 productos registrados",
            "Hasta 10 almacenes y sedes regionales",
            "Analítica empresarial, alertas por reglas y auditoría avanzada",
            "Importación masiva de productos",
        ],
    ),
]

LEGACY_SEED_PRODUCTS = {
    "basic": 100,
    "professional": 1000,
    "enterprise": 10000,
}

PLAN_DISPLAY_ORDER = {"basic": 0, "professional": 1, "enterprise": 2}

MONTH_ABBR_ES = [
    "",
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
]

PLAN_CAPABILITIES: dict[str, dict[str, bool]] = {
    "basic": {
        "advanced_stats": False,
        "advanced_reports": False,
        "pdf_reports": False,
        "csv_export": True,
        "advanced_workers": False,
        "bulk_import": False,
        "enterprise_analytics": False,
        "enterprise_alerts": False,
        "enterprise_security": False,
        "executive_reports": False,
    },
    "professional": {
        "advanced_stats": True,
        "advanced_reports": True,
        "pdf_reports": True,
        "csv_export": True,
        "advanced_workers": True,
        "bulk_import": False,
        "enterprise_analytics": False,
        "enterprise_alerts": False,
        "enterprise_security": False,
        "executive_reports": False,
    },
    "enterprise": {
        "advanced_stats": True,
        "advanced_reports": True,
        "pdf_reports": True,
        "csv_export": True,
        "advanced_workers": True,
        "bulk_import": True,
        "enterprise_analytics": True,
        "enterprise_alerts": True,
        "enterprise_security": True,
        "executive_reports": True,
    },
}


def tenant_plan_capabilities(key: str) -> dict[str, bool]:
    if key == "legacy":
        return {
            "advanced_stats": True,
            "advanced_reports": True,
            "pdf_reports": True,
            "csv_export": True,
            "advanced_workers": True,
            "bulk_import": True,
            "enterprise_analytics": True,
            "enterprise_alerts": True,
            "enterprise_security": True,
            "executive_reports": True,
        }
    with PlatformSession() as db:
        c = db.get(Company, key)
        plan_id = c.plan_id if c else "basic"
    return dict(PLAN_CAPABILITIES.get(plan_id, PLAN_CAPABILITIES["basic"]))

RESERVED_COMPANY_IDS = {
    "legacy",
    "admin",
    "owner",
    "root",
    "saas",
    "api",
    "app",
    "empresa",
    "login",
    "register",
    "crear-cuenta",
    "planes",
    "soporte",
    "contacto",
    "producto",
    "system",
    "mysql",
}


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
    price_monthly_usd: Mapped[int] = mapped_column(Integer, default=0)
    compare_at_usd: Mapped[int] = mapped_column(Integer, default=0)
    users: Mapped[int] = mapped_column(Integer)
    products: Mapped[int] = mapped_column(Integer)
    warehouses: Mapped[int] = mapped_column(Integer)
    tagline: Mapped[str] = mapped_column(String(240), default="")
    popular: Mapped[bool] = mapped_column(Boolean, default=False)
    benefits_json: Mapped[str | None] = mapped_column(Text, nullable=True)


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
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utcnow)


class PendingTenantCleanup(Catalog):
    __tablename__ = "saas_pending_tenant_cleanup"

    company_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    database_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SubscriptionRevision(Catalog):
    __tablename__ = "saas_subscription_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("saas_companies.id"))
    plan_id: Mapped[str] = mapped_column(String(40))
    cycle: Mapped[str] = mapped_column(String(10))
    starts: Mapped[date] = mapped_column(Date)
    expires: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utcnow)
    event_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    detail: Mapped[str | None] = mapped_column(String(300), nullable=True)
    amount_usd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(80), nullable=True)
    payment_status: Mapped[str | None] = mapped_column(String(40), nullable=True)


class SaasSecurityEvent(Catalog):
    __tablename__ = "saas_security_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    actor: Mapped[str] = mapped_column(String(120), default="")
    scope: Mapped[str] = mapped_column(String(40), default="Propietario SaaS")
    company_code: Mapped[str] = mapped_column(String(60), default="PLATAFORMA")
    target: Mapped[str] = mapped_column(String(160), default="")
    action: Mapped[str] = mapped_column(String(240))
    detail: Mapped[str] = mapped_column(String(500), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    device: Mapped[str] = mapped_column(String(240), default="")
    result: Mapped[str] = mapped_column(String(40), default="Registrado")


class SaasPlatformSettings(Catalog):
    __tablename__ = "saas_platform_settings"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    platform_name: Mapped[str] = mapped_column(String(160), default="Gestión de Inventario")
    support_email: Mapped[str] = mapped_column(String(190), default="soporte@gestioninventario.cloud")
    billing_currency: Mapped[str] = mapped_column(String(10), default="USD")
    trial_days: Mapped[int] = mapped_column(Integer, default=14)
    allow_self_signup: Mapped[bool] = mapped_column(Boolean, default=True)
    enforce_mfa_for_owners: Mapped[bool] = mapped_column(Boolean, default=False)
    maintenance_banner: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_new_signup: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_payment_failure: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_quota_threshold: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_security_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utcnow)


class SaasContactInquiry(Catalog):
    __tablename__ = "saas_contact_inquiries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    full_name: Mapped[str] = mapped_column(String(160))
    company_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(190), index=True)
    plan_id: Mapped[str] = mapped_column(String(40), default="basic")
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="new", index=True)
    owner_notes: Mapped[str] = mapped_column(String(500), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")


class SaasBackupRun(Catalog):
    __tablename__ = "saas_backup_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    trigger_type: Mapped[str] = mapped_column(String(24), default="manual")
    actor: Mapped[str] = mapped_column(String(120), default="system")
    backend_type: Mapped[str] = mapped_column(String(20), default="mysql")
    status: Mapped[str] = mapped_column(String(24), default="completed", index=True)
    integrity_status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    databases_count: Mapped[int] = mapped_column(Integer, default=0)
    photos_count: Mapped[int] = mapped_column(Integer, default=0)
    manifest_sha256: Mapped[str] = mapped_column(String(64), default="")
    databases_json: Mapped[str] = mapped_column(Text, default="[]")
    tenants_summary_json: Mapped[str] = mapped_column(Text, default="[]")
    restore_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class SaasBackupMaintenance(Catalog):
    __tablename__ = "saas_backup_maintenance"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    owner_token: Mapped[str] = mapped_column(String(64), default="")
    backup_id: Mapped[str] = mapped_column(String(64), default="")
    actor: Mapped[str] = mapped_column(String(120), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SaasRecoveryDrill(Catalog):
    __tablename__ = "saas_recovery_drills"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    backup_id: Mapped[str] = mapped_column(String(64), default="")
    environment: Mapped[str] = mapped_column(String(48), default="isolated_mysql_docker")
    status: Mapped[str] = mapped_column(String(24), default="passed")
    backup_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    restore_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    rto_observed_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    rto_target_minutes: Mapped[int] = mapped_column(Integer, default=15)
    rpo_target_minutes: Mapped[int] = mapped_column(Integer, default=60)
    rpo_observed_lost_records: Mapped[int] = mapped_column(Integer, default=0)
    companies_restored: Mapped[int] = mapped_column(Integer, default=0)
    photos_restored: Mapped[int] = mapped_column(Integer, default=0)
    verified_sql: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_api: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_ui: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


def revision(
    c,
    *,
    event_type: str | None = None,
    detail: str | None = None,
    amount_usd: int | None = None,
    payment_reference: str | None = None,
    payment_method: str | None = None,
    payment_status: str | None = None,
):
    return SubscriptionRevision(
        **{
            k: getattr(c, k)
            for k in ("plan_id", "cycle", "starts", "expires", "status")
        },
        company_id=c.id,
        created_at=utcnow(),
        event_type=event_type,
        detail=detail,
        amount_usd=amount_usd,
        payment_reference=payment_reference,
        payment_method=payment_method,
        payment_status=payment_status,
    )


PlatformSession = sessionmaker(bind=engine, expire_on_commit=False)


def _add_missing_columns(table_name: str, column_defs: list[tuple[str, str]]) -> None:
    existing = {col["name"] for col in inspect(engine).get_columns(table_name)}
    missing = [(name, ddl) for name, ddl in column_defs if name not in existing]
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {name} {ddl}"))


def migrate_catalog(*, preserve_existing_plans: bool = False):
    previous_plan_columns = set()
    if preserve_existing_plans:
        schema = inspect(engine)
        if schema.has_table("saas_plans"):
            previous_plan_columns = {col["name"] for col in schema.get_columns("saas_plans")}
    Catalog.metadata.create_all(engine)
    _add_missing_columns(
        "saas_plans",
        [
            ("price_monthly_usd", "INTEGER NOT NULL DEFAULT 0"),
            ("compare_at_usd", "INTEGER NOT NULL DEFAULT 0"),
            ("tagline", "VARCHAR(240) NOT NULL DEFAULT ''"),
            ("popular", "BOOLEAN NOT NULL DEFAULT 0"),
            ("benefits_json", "TEXT NULL"),
        ],
    )
    _add_missing_columns(
        "saas_companies",
        [
            ("created_at", "DATETIME NULL"),
        ],
    )
    _add_missing_columns(
        "saas_subscription_revisions",
        [
            ("created_at", "DATETIME NULL"),
            ("event_type", "VARCHAR(40) NULL"),
            ("detail", "VARCHAR(300) NULL"),
            ("amount_usd", "INTEGER NULL"),
            ("payment_reference", "VARCHAR(64) NULL"),
            ("payment_method", "VARCHAR(80) NULL"),
            ("payment_status", "VARCHAR(40) NULL"),
        ],
    )
    _add_missing_columns(
        "saas_backup_runs",
        [
            ("restore_verified_at", "DATETIME NULL"),
        ],
    )
    with PlatformSession() as db:
        for (
            key,
            name,
            price,
            compare_at,
            u,
            p,
            w,
            tagline,
            popular,
            benefits,
        ) in DEFAULT_PLANS:
            benefits_serialized = json.dumps(benefits, ensure_ascii=False)
            existing = db.get(Plan, key)
            if not existing:
                db.add(
                    Plan(
                        id=key,
                        name=name,
                        price_monthly_usd=price,
                        compare_at_usd=compare_at,
                        users=u,
                        products=p,
                        warehouses=w,
                        tagline=tagline,
                        popular=popular,
                        benefits_json=benefits_serialized,
                    )
                )
            elif preserve_existing_plans:
                if "price_monthly_usd" not in previous_plan_columns:
                    existing.price_monthly_usd = price
                if "compare_at_usd" not in previous_plan_columns:
                    existing.compare_at_usd = compare_at
                if "tagline" not in previous_plan_columns:
                    existing.tagline = tagline
                if "popular" not in previous_plan_columns:
                    existing.popular = popular
                if "benefits_json" not in previous_plan_columns:
                    existing.benefits_json = benefits_serialized
            else:
                if existing.products == LEGACY_SEED_PRODUCTS.get(key):
                    existing.name = name
                    existing.price_monthly_usd = price
                    existing.compare_at_usd = compare_at
                    existing.users = u
                    existing.products = p
                    existing.warehouses = w
                if not existing.price_monthly_usd:
                    existing.price_monthly_usd = price
                if not existing.compare_at_usd:
                    existing.compare_at_usd = compare_at
                if not existing.tagline:
                    existing.tagline = tagline
                if not existing.benefits_json:
                    existing.benefits_json = benefits_serialized
                    existing.popular = popular
        if not db.get(SaasPlatformSettings, "default"):
            db.add(SaasPlatformSettings(id="default"))
        db.commit()


def record_security_event(
    *,
    category: str,
    action: str,
    actor: str = "",
    scope: str = "Propietario SaaS",
    company_code: str = "PLATAFORMA",
    target: str = "",
    detail: str = "",
    result: str = "Registrado",
) -> None:
    """Registra eventos administrativos o de acceso reales en el catálogo central."""
    try:
        from backend.app.core.audit_context import request_device, request_ip

        ip = request_ip.get()[:64]
        device = request_device.get()[:240]
        with PlatformSession() as db:
            db.add(
                SaasSecurityEvent(
                    occurred_at=utcnow(),
                    category=category[:40],
                    actor=(actor or "")[:120],
                    scope=scope[:40],
                    company_code=(company_code or "PLATAFORMA")[:60],
                    target=(target or "")[:160],
                    action=action[:240],
                    detail=(detail or "")[:500],
                    ip_address=ip,
                    device=device,
                    result=result[:40],
                )
            )
            db.commit()
    except Exception:
        logger.exception("No se pudo registrar evento de seguridad SaaS: %s", action)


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
        raise HTTPException(403, "Acceso exclusivo del administrador de plataforma")
    return user


class PlanInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    price_monthly_usd: int | None = Field(default=None, ge=0, le=1000000)
    compare_at_usd: int | None = Field(default=None, ge=0, le=1000000)
    tagline: str | None = Field(default=None, max_length=240)
    popular: bool | None = None
    benefits: list[str] | None = None
    users: int = Field(ge=1, le=100000)
    products: int = Field(ge=1, le=10000000)
    warehouses: int = Field(ge=1, le=10000)


class CompanyInput(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    name: str = Field(min_length=2, max_length=160)
    plan_id: str
    admin: str = Field(min_length=2, max_length=80)
    admin_full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")
    active: bool = True
    status: str = Field(default="active", pattern="^(active|suspended)$")


class PublicRegisterInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    admin_full_name: str = Field(min_length=3, max_length=160)
    company_name: str = Field(min_length=2, max_length=160)
    company_code: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    email: EmailStr
    username: str = Field(pattern=r"^[a-z0-9._-]{3,80}$")
    password: str = Field(min_length=12, max_length=128)
    plan_id: Literal["basic", "professional", "enterprise"]
    cycle: Literal["monthly", "annual"] = "monthly"
    payment_method: Literal["card_sim", "transfer_sim", "order_sim"] = "card_sim"
    simulated_payment_confirmed: bool
    accept_terms: bool

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: str) -> str:
        if len(value.strip()) < 12:
            raise ValueError("La contraseña debe tener al menos 12 caracteres.")
        return value

    @field_validator("simulated_payment_confirmed")
    @classmethod
    def payment_must_be_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Debes confirmar el pago simulado para activar la suscripción.")
        return value

    @field_validator("accept_terms")
    @classmethod
    def terms_must_be_accepted(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Debes aceptar los términos y condiciones del servicio.")
        return value


class SubscriptionInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    active: bool
    plan_id: str
    cycle: str = Field(pattern="^(monthly|annual)$")
    starts: date
    expires: date
    status: str = Field(pattern="^(active|suspended|cancelled|expired)$")
    admin_name: str | None = None
    admin_email: EmailStr | None = None
    event_type: str | None = Field(default=None, max_length=40)
    event_detail: str | None = Field(default=None, max_length=300)
    simulate_payment: bool = False
    payment_method: str | None = Field(default=None, max_length=80)


class PlatformSettingsInput(BaseModel):
    platform_name: str = Field(min_length=2, max_length=160)
    support_email: EmailStr
    billing_currency: Literal["USD"] = "USD"
    trial_days: int = Field(ge=0, le=60)
    allow_self_signup: bool
    enforce_mfa_for_owners: bool
    maintenance_banner: bool
    notify_new_signup: bool
    notify_payment_failure: bool
    notify_quota_threshold: bool
    notify_security_alerts: bool


class OwnerProfileInput(BaseModel):
    nombre: str = Field(min_length=2, max_length=160)
    email: EmailStr


class OwnerPasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def valid_new_password(cls, value: str) -> str:
        if len(value.strip()) < 12:
            raise ValueError("La nueva contraseña debe tener al menos 12 caracteres.")
        return value


router = APIRouter(prefix="/saas", tags=["SaaS"])


def _parse_benefits(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except Exception:
        pass
    return []


def plan_out(p: Plan) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "tagline": p.tagline or "",
        "price_monthly_usd": p.price_monthly_usd or 0,
        "compare_at_usd": p.compare_at_usd or 0,
        "users": p.users,
        "products": p.products,
        "warehouses": p.warehouses,
        "popular": bool(p.popular),
        "benefits": _parse_benefits(p.benefits_json),
    }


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


def _count_tenant_warehouses(local: Session, *, lock_reads: bool = False) -> int:
    from backend.app.core.tenancy import NON_WAREHOUSE_LOCATIONS
    from backend.app.models import InventoryWarehouse

    reg_stmt = select(func.count()).select_from(InventoryWarehouse)
    asset_stmt = select(func.count(func.distinct(InventoryAsset.location))).where(
        InventoryAsset.location.notin_(tuple(NON_WAREHOUSE_LOCATIONS))
    )
    if lock_reads and local.bind is not None and local.bind.dialect.name == "mysql":
        reg_stmt = reg_stmt.with_for_update(read=True)
        asset_stmt = asset_stmt.with_for_update(read=True)

    registered = local.scalar(reg_stmt) or 0
    distinct_asset_wh = local.scalar(asset_stmt) or 0
    return max(registered, distinct_asset_wh)


_PLAN_USAGE_LABELS = {
    "users": ("usuario", "usuarios"),
    "products": ("producto", "productos"),
    "warehouses": ("almacén", "almacenes"),
}

_sqlite_catalog_lock = Lock()


@contextmanager
def _catalog_mutation_guard(db: Session):
    """Serializes SQLite catalog plan/company writes; MySQL uses row locks (Plan -> Company -> Tenant)."""
    is_sqlite = db.bind is not None and db.bind.dialect.name == "sqlite"
    if is_sqlite:
        _sqlite_catalog_lock.acquire()
    try:
        yield
    finally:
        if is_sqlite:
            _sqlite_catalog_lock.release()


def _lock_plan(db: Session, plan_id: str) -> Plan | None:
    """Level 1a lock on a catalog Plan row using locking read on MySQL."""
    stmt = select(Plan).where(Plan.id == plan_id)
    if db.bind is not None and db.bind.dialect.name == "mysql":
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def _lock_company(db: Session, company_id: str) -> Company | None:
    """Level 1b lock on a catalog Company row using locking read on MySQL."""
    stmt = select(Company).where(Company.id == company_id)
    if db.bind is not None and db.bind.dialect.name == "mysql":
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def _lock_companies_on_plan(db: Session, plan_id: str) -> list[Company]:
    """Level 1b locks on all Company rows assigned to a plan in deterministic ID order."""
    stmt = select(Company).where(Company.plan_id == plan_id).order_by(Company.id)
    if db.bind is not None and db.bind.dialect.name == "mysql":
        stmt = stmt.with_for_update()
    return list(db.scalars(stmt))


def _validate_tenant_fits_plan(
    local: Session,
    *,
    target_plan_name: str,
    users_limit: int,
    products_limit: int,
    warehouses_limit: int,
    company_label: str | None = None,
) -> dict[str, int]:
    """Comprueba bajo bloqueo de lectura/escritura que el consumo real quepa en las cuotas destino."""
    lock_reads = local.bind is not None and local.bind.dialect.name == "mysql"
    users_stmt = select(func.count()).select_from(AdminUser)
    products_stmt = select(func.count()).select_from(InventoryAsset)
    if lock_reads:
        users_stmt = users_stmt.with_for_update(read=True)
        products_stmt = products_stmt.with_for_update(read=True)

    used = {
        "users": int(local.scalar(users_stmt) or 0),
        "products": int(local.scalar(products_stmt) or 0),
        "warehouses": int(_count_tenant_warehouses(local, lock_reads=lock_reads)),
    }
    limits = {
        "users": users_limit,
        "products": products_limit,
        "warehouses": warehouses_limit,
    }
    for field in ("users", "products", "warehouses"):
        if used[field] > limits[field]:
            singular, plural = _PLAN_USAGE_LABELS[field]
            used_noun = singular if used[field] == 1 else plural
            if company_label:
                raise HTTPException(
                    409,
                    f"No puedes reducir el Plan {target_plan_name}: la empresa {company_label} tiene {used[field]} {used_noun} y el límite propuesto es {limits[field]}.",
                )
            raise HTTPException(
                409,
                f"No puedes cambiar al Plan {target_plan_name}: tienes {used[field]} {used_noun} y el plan permite {limits[field]}.",
            )
    return used


def company_summary(c: Company) -> dict:
    """Devuelve resumen de plataforma y conteos agregados sin exponer datos privados del inventario."""
    from backend.app.core.tenancy import tenant_engine

    out = company_out(c)
    created_source = c.created_at.date() if c.created_at else c.starts
    out["created_at"] = created_source.isoformat()
    out["admin_name"] = ""
    out["admin_email"] = ""
    out["admin_username"] = ""
    out["users_used"] = 0
    out["products_used"] = 0
    out["warehouses_used"] = 0

    try:
        with Session(tenant_engine(c.id)) as local:
            admin_user = (
                local.scalar(
                    select(AdminUser)
                    .where(AdminUser.role == "Administrador")
                    .order_by(AdminUser.created_at.asc())
                )
                or local.scalar(select(AdminUser).order_by(AdminUser.created_at.asc()))
            )
            if admin_user:
                out["admin_name"] = admin_user.full_name or ""
                out["admin_email"] = admin_user.email or ""
                out["admin_username"] = admin_user.username or ""
            out["users_used"] = (
                local.scalar(select(func.count()).select_from(AdminUser)) or 0
            )
            out["products_used"] = (
                local.scalar(select(func.count()).select_from(InventoryAsset)) or 0
            )
            out["warehouses_used"] = _count_tenant_warehouses(local)
    except Exception:
        logger.warning("No se pudieron leer métricas agregadas del tenant %s", c.id)

    return out


def settings_out(s: SaasPlatformSettings) -> dict:
    return {
        "platform_name": s.platform_name,
        "support_email": s.support_email,
        "billing_currency": s.billing_currency,
        "trial_days": s.trial_days,
        "allow_self_signup": bool(s.allow_self_signup),
        "enforce_mfa_for_owners": bool(s.enforce_mfa_for_owners),
        "maintenance_banner": bool(s.maintenance_banner),
        "notify_new_signup": bool(s.notify_new_signup),
        "notify_payment_failure": bool(s.notify_payment_failure),
        "notify_quota_threshold": bool(s.notify_quota_threshold),
        "notify_security_alerts": bool(s.notify_security_alerts),
    }


def _subscription_is_active(c: Company, today: date | None = None) -> bool:
    today = today or date.today()
    return bool(
        c.active and c.status == "active" and c.starts <= today <= c.expires
    )


def _remember_pending_tenant(company_id: str, reference: str) -> None:
    # El registro sobrevive al rollback del alta y se escribe antes del DDL.
    with PlatformSession.begin() as journal:
        journal.add(PendingTenantCleanup(company_id=company_id, database_reference=reference))


def _recover_pending_tenant(company_id: str, server_conn) -> None:
    from backend.app.core.mysql_tenants import drop_database, schema_name
    from backend.app.core.pool_budget import GlobalConnectionBudgetExceeded

    with PlatformSession.begin() as journal:
        pending = journal.get(PendingTenantCleanup, company_id)
        if pending is None:
            return
        if journal.get(Company, company_id) is not None:
            raise HTTPException(409, "La empresa ya existe y su base no se puede limpiar.")
        if pending.database_reference != "mysql-tenant:" + schema_name(company_id):
            raise HTTPException(409, "La referencia de limpieza requiere revisión.")
        if server_conn.invalidated:
            # Una reconexión ya no tendría el bloqueo del esquema.
            raise GlobalConnectionBudgetExceeded("Limpieza de empresa pendiente")
        drop_database(pending.database_reference, server_conn=server_conn)
        journal.delete(pending)


def provision_company_tenant(
    *,
    company_id: str,
    company_name: str,
    plan_id: str,
    admin_username: str,
    admin_full_name: str,
    admin_email: str,
    password: str,
    cycle: str = "monthly",
    active: bool = True,
    status: str = "active",
    payment_reference: str | None = None,
    payment_method: str | None = None,
) -> tuple[Company, Plan, str]:
    """Crea el catálogo central, aprovisiona la base aislada y registra al administrador."""
    from backend.app.core.config import get_settings
    from backend.app.core.database import Base
    from backend.app.core.mysql_tenants import provision, provisioning_connection
    from backend.app.core.security import hash_password
    from backend.app.core.tenancy import evict_tenant_engine
    from backend.app.models import InventoryCategory, InventoryState, InventoryWarehouse
    from backend.app.schemas import ADMIN_MODULES
    from backend.app.seed_data import CATEGORIES, INVENTORY_STATES
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    normalized_id = company_id.strip().lower()
    normalized_username = admin_username.strip().lower()
    normalized_email = admin_email.strip().lower()
    normalized_company = company_name.strip()
    normalized_full_name = admin_full_name.strip()

    if normalized_id in RESERVED_COMPANY_IDS:
        raise HTTPException(409, "Identificador reservado")
    if "/" in normalized_username or any(ch.isspace() for ch in normalized_username):
        raise HTTPException(422, "El nombre de usuario no puede contener espacios ni barras")

    # Hash password outside any open DB transaction or checked-out connection.
    admin_password_hash = hash_password(password)

    is_mysql = make_url(get_settings().database_url).get_backend_name() == "mysql"
    with ExitStack() as stack:
        server_conn = stack.enter_context(provisioning_connection(normalized_id)) if is_mysql else None
        if server_conn is not None:
            _recover_pending_tenant(normalized_id, server_conn)
        db = stack.enter_context(PlatformSession())
        stack.enter_context(_catalog_mutation_guard(db))
        plan = _lock_plan(db, plan_id)
        if not plan:
            raise HTTPException(422, "Plan desconocido")
        if _lock_company(db, normalized_id):
            raise HTTPException(
                409, "Ya existe una empresa registrada con ese código identificador."
            )

        created_sqlite_path: Path | None = None
        tenant_provision_engine = None
        try:
            if server_conn is not None:
                try:
                    stored_url, tenant_provision_engine = provision(
                        normalized_id,
                        server_conn=server_conn,
                        before_create=lambda reference: _remember_pending_tenant(normalized_id, reference),
                    )
                except ValueError as exc:
                    raise HTTPException(409, str(exc)) from exc
            else:
                root = Path(get_settings().tenant_directory)
                if not root.is_absolute():
                    root = PROJECT_ROOT / root
                root.mkdir(parents=True, exist_ok=True)
                path = root / (normalized_id + ".db")
                try:
                    path.touch(exist_ok=False)
                except FileExistsError as exc:
                    raise HTTPException(
                        409, "Ya existe una empresa registrada con ese código identificador."
                    ) from exc
                created_sqlite_path = path
                stored_url = "sqlite:///" + str(path)
                tenant_provision_engine = create_engine(
                    stored_url, connect_args={"check_same_thread": False}
                )

            Base.metadata.create_all(tenant_provision_engine)
            with Session(tenant_provision_engine) as local:
                local.add(
                    AdminUser(
                        full_name=normalized_full_name,
                        email=normalized_email,
                        username=normalized_username,
                        password_hash=admin_password_hash,
                        role="Administrador",
                        is_super_admin=False,
                        is_active=True,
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
                local.add(
                    InventoryWarehouse(
                        code="ALM-01",
                        name="Almacén Principal",
                        location_key="Almacén 1",
                        address="Sede principal",
                        manager=normalized_full_name,
                        capacity=min(plan.products, 500),
                        status="Operativo",
                    )
                )
                local.commit()

            today = date.today()
            ref = payment_reference or f"SIM-{today.year}-{secrets.token_hex(3).upper()}"
            method_label = payment_method or "Simulación Stockvia"
            c = Company(
                id=normalized_id,
                name=normalized_company,
                database_url=stored_url,
                plan_id=plan.id,
                cycle=cycle,
                starts=today,
                expires=subscription_end(today, cycle),
                status=status,
                active=active,
                created_at=utcnow(),
            )
            db.add(c)
            db.flush()
            db.add(
                revision(
                    c,
                    event_type="Alta inicial",
                    detail=f"Alta en plan {plan.name} (${plan.price_monthly_usd or 0} USD/mes).",
                    amount_usd=plan.price_monthly_usd or 0,
                    payment_reference=ref,
                    payment_method=method_label,
                    payment_status="Aprobado (simulado)",
                )
            )
            if server_conn is not None:
                db.execute(delete(PendingTenantCleanup).where(PendingTenantCleanup.company_id == normalized_id))
            db.commit()
            return c, plan, ref
        except Exception as exc:
            db.rollback()
            evict_tenant_engine(normalized_id)
            if tenant_provision_engine is not None:
                tenant_provision_engine.dispose()
                tenant_provision_engine = None
            if server_conn is not None:
                try:
                    _recover_pending_tenant(normalized_id, server_conn)
                except Exception:
                    logger.exception("Limpieza MySQL pendiente para %s", normalized_id)
            if created_sqlite_path:
                created_sqlite_path.unlink(missing_ok=True)
            if isinstance(exc, (HTTPException, SQLAlchemyTimeoutError)) or is_mysql_lock_conflict(exc):
                raise
            logger.exception("Error aprovisionando empresa %s", normalized_id)
            raise HTTPException(
                500,
                "No se pudo aprovisionar la base de datos de la empresa. No se activó ninguna suscripción.",
            ) from exc
        finally:
            if tenant_provision_engine is not None:
                tenant_provision_engine.dispose()


@router.get("/public-plans")
def public_plans():
    with PlatformSession() as db:
        rows = list(db.scalars(select(Plan)))
        rows.sort(key=lambda item: (PLAN_DISPLAY_ORDER.get(item.id, 99), item.id))
        return [plan_out(p) for p in rows]


@router.get("/plans", dependencies=[Depends(owner)])
def plans():
    with PlatformSession() as db:
        rows = list(db.scalars(select(Plan)))
        rows.sort(key=lambda item: (PLAN_DISPLAY_ORDER.get(item.id, 99), item.id))
        return [plan_out(p) for p in rows]


@router.put("/plans/{key}")
def save_plan(key: str, payload: PlanInput, owner_user=Depends(owner)):
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        acquire_tenant_write_lock,
        release_tenant_engine_ref,
        release_tenant_write_lock,
        tenant_engine,
    )

    if not re.fullmatch("[a-z][a-z0-9-]{1,39}", key):
        raise HTTPException(422, "Identificador inválido")
    with PlatformSession() as db, _catalog_mutation_guard(db), ExitStack() as stack:
        # Lock Level 1a (Plan) first, then Level 1b (Companies), then Level 2 (tenant_quota_locks).
        existing = _lock_plan(db, key)
        p = existing or Plan(id=key, price_monthly_usd=0)
        if existing is not None and (
            payload.users < existing.users
            or payload.products < existing.products
            or payload.warehouses < existing.warehouses
        ):
            companies_on_plan = _lock_companies_on_plan(db, key)
            for comp in companies_on_plan:
                acquire_tenant_engine_ref(comp.id)
                stack.callback(release_tenant_engine_ref, comp.id)
                local = stack.enter_context(Session(tenant_engine(comp.id), info={"tenant": comp.id}))
                acquire_tenant_write_lock(local, refresh_snapshot=True)
                stack.callback(release_tenant_write_lock, local)
                _validate_tenant_fits_plan(
                    local,
                    target_plan_name=payload.name,
                    users_limit=payload.users,
                    products_limit=payload.products,
                    warehouses_limit=payload.warehouses,
                    company_label=comp.name,
                )

        data = payload.model_dump()
        benefits = data.pop("benefits", None)
        for nullable_key in ("price_monthly_usd", "compare_at_usd", "tagline", "popular"):
            if data.get(nullable_key) is None:
                data.pop(nullable_key, None)
        for k, v in data.items():
            setattr(p, k, v)
        if benefits is not None:
            cleaned = [item.strip() for item in benefits if item.strip()]
            p.benefits_json = json.dumps(cleaned, ensure_ascii=False)
        db.add(p)
        # Commit catalog BEFORE ExitStack unwinds tenant write locks.
        db.commit()
        plan_name = p.name
        price = p.price_monthly_usd or 0
        users_limit = p.users
        products_limit = p.products
    record_security_event(
        category="Planes",
        actor=owner_user.username,
        target=plan_name,
        action=f"Plan {plan_name} actualizado",
        detail=f"Tarifa ${price} USD/mes · {users_limit} usuarios · {products_limit} productos.",
        result="Exitoso",
    )
    return {"ok": True}


@router.get("/companies", dependencies=[Depends(owner)])
def companies():
    with PlatformSession() as db:
        cs = list(db.scalars(select(Company)))
        db.expunge_all()
    return [company_summary(c) for c in cs]


@router.post("/companies", status_code=201)
def create_company(payload: CompanyInput, owner_user=Depends(owner)):
    c, plan, ref = provision_company_tenant(
        company_id=payload.id,
        company_name=payload.name,
        plan_id=payload.plan_id,
        admin_username=payload.admin,
        admin_full_name=payload.admin_full_name or payload.admin,
        admin_email=str(payload.email),
        password=payload.password,
        cycle=payload.cycle,
        active=payload.active if payload.status == "active" else False,
        status=payload.status,
        payment_method="Simulación Stockvia · Consola de administración",
    )
    record_security_event(
        category="Empresas",
        actor=owner_user.username,
        company_code=c.id,
        target=c.id,
        action=f"Empresa {c.name} registrada",
        detail=f"Plan {plan.name} · Ref. simulada {ref}.",
        result="Exitoso",
    )
    return company_summary(c)


@router.post("/register", status_code=201)
def register_company(payload: PublicRegisterInput):
    with PlatformSession() as db:
        cfg = db.get(SaasPlatformSettings, "default")
        if cfg and not cfg.allow_self_signup:
            raise HTTPException(
                403,
                "El registro público de nuevas empresas está deshabilitado temporalmente.",
            )

    method_labels = {
        "card_sim": "Tarjeta corporativa simulada",
        "transfer_sim": "Transferencia empresarial simulada",
        "order_sim": "Orden de suscripción simulada",
    }
    c, plan, ref = provision_company_tenant(
        company_id=payload.company_code,
        company_name=payload.company_name,
        plan_id=payload.plan_id,
        admin_username=payload.username,
        admin_full_name=payload.admin_full_name,
        admin_email=str(payload.email),
        password=payload.password,
        cycle=payload.cycle,
        payment_method=method_labels.get(payload.payment_method, payload.payment_method),
    )
    record_security_event(
        category="Empresas",
        actor=payload.username.lower(),
        scope="Portal Empresarial",
        company_code=c.id,
        target=c.id,
        action=f"Alta pública de {c.name}",
        detail=f"Plan {plan.name} · Ref. simulada {ref}.",
        result="Exitoso",
    )
    return {
        "company": company_out(c),
        "plan": plan_out(plan),
        "admin": {
            "full_name": payload.admin_full_name,
            "username": payload.username.lower(),
            "email": str(payload.email).lower(),
            "role": "Administrador",
            "login_identifier": f"{c.id}/{payload.username.lower()}",
        },
        "payment": {
            "mode": "simulated",
            "method": payload.payment_method,
            "reference": ref,
            "amount_usd": plan.price_monthly_usd or 0,
            "real_charge_usd": 0,
        },
        "dashboard_route": "/empresa" if plan.id == "enterprise" else "/app",
    }


@router.put("/companies/{key}")
def update_company(key: str, payload: SubscriptionInput, owner_user=Depends(owner)):
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        acquire_tenant_write_lock,
        release_tenant_engine_ref,
        release_tenant_write_lock,
        tenant_engine,
    )

    if payload.expires < payload.starts:
        raise HTTPException(422, "Fechas inválidas")
    with PlatformSession() as db, _catalog_mutation_guard(db), ExitStack() as stack:
        # Lock hierarchy: Level 1a Plan -> Level 1b Company -> Level 2 tenant_quota_locks.
        next_plan = _lock_plan(db, payload.plan_id)
        if not next_plan:
            raise HTTPException(422, "Plan desconocido")
        c = _lock_company(db, key)
        if not c:
            raise HTTPException(404, "Empresa desconocida")

        prev_active = c.active
        prev_status = c.status
        prev_plan_id = c.plan_id
        prev_expires = c.expires
        prev_plan_name = (
            db.scalar(select(Plan.name).where(Plan.id == prev_plan_id))
            if prev_plan_id != payload.plan_id
            else next_plan.name
        )
        if payload.event_type == "Renovación" and payload.expires <= prev_expires:
            raise HTTPException(409, "La renovación debe extender el vencimiento actual.")
        changing_plan = prev_plan_id != payload.plan_id
        needs_admin_edit = payload.admin_name is not None or payload.admin_email is not None

        local: Session | None = None
        if changing_plan or needs_admin_edit:
            acquire_tenant_engine_ref(c.id)
            stack.callback(release_tenant_engine_ref, c.id)
            local = stack.enter_context(Session(tenant_engine(c.id), info={"tenant": c.id}))
            acquire_tenant_write_lock(local, refresh_snapshot=True)
            stack.callback(release_tenant_write_lock, local)
        if changing_plan and local is not None:
            _validate_tenant_fits_plan(
                local,
                target_plan_name=next_plan.name,
                users_limit=next_plan.users,
                products_limit=next_plan.products,
                warehouses_limit=next_plan.warehouses,
            )

        if needs_admin_edit and local is not None:
            clean_name = payload.admin_name.strip() if payload.admin_name is not None else None
            clean_email = str(payload.admin_email).strip().lower() if payload.admin_email is not None else None
            if clean_name is not None and clean_name != "" and len(clean_name) < 2:
                raise HTTPException(422, "El nombre del administrador debe tener al menos 2 caracteres")
            admin_user = (
                local.scalar(
                    select(AdminUser)
                    .where(AdminUser.role == "Administrador")
                    .order_by(AdminUser.created_at.asc())
                )
                or local.scalar(select(AdminUser).order_by(AdminUser.created_at.asc()))
            )
            if admin_user:
                local.info["skip_entitlement"] = True
                if clean_name and clean_name != admin_user.full_name:
                    admin_user.full_name = clean_name
                if clean_email and clean_email != admin_user.email.lower():
                    conflict = local.scalar(
                        select(AdminUser).where(
                            func.lower(AdminUser.email) == clean_email,
                            AdminUser.id != admin_user.id,
                        )
                    )
                    if conflict:
                        raise HTTPException(
                            409, "El correo ya pertenece a otro usuario de la empresa"
                        )
                    admin_user.email = clean_email
                if local.dirty:
                    local.flush()

        for field in ("name", "active", "plan_id", "cycle", "starts", "expires", "status"):
            setattr(c, field, getattr(payload, field))

        event_type = payload.event_type
        event_detail = payload.event_detail
        if not event_type:
            if not c.active or c.status == "suspended":
                if prev_active and prev_status != "suspended":
                    event_type = "Suspensión"
                    event_detail = "Acceso y suscripción suspendidos desde la consola administrativa."
                else:
                    event_type = "Actualización"
                    event_detail = f"Datos actualizados para {c.name}."
            elif (not prev_active or prev_status == "suspended") and c.active and c.status == "active":
                event_type = "Reactivación"
                event_detail = "Acceso y suscripción reactivados por el administrador de plataforma."
            elif prev_plan_id != c.plan_id:
                event_type = "Cambio de plan"
                event_detail = f"Actualización de {prev_plan_name or prev_plan_id} a {next_plan.name}."
            elif payload.expires > prev_expires:
                event_type = "Renovación"
                event_detail = f"Renovación mensual simulada ({next_plan.name}) vigente hasta {c.expires.isoformat()}."
            else:
                event_type = "Actualización"
                event_detail = f"Datos de {c.name} actualizados."

        amount_usd = None
        pay_ref = None
        pay_method = None
        pay_status = None
        if payload.simulate_payment or event_type in {"Renovación", "Cambio de plan"}:
            amount_usd = next_plan.price_monthly_usd or 0
            pay_ref = f"SIM-{date.today().year}-{secrets.token_hex(3).upper()}"
            pay_method = payload.payment_method or "Simulación Stockvia · Consola de administración"
            pay_status = "Aprobado (simulado)"

        db.add(
            revision(
                c,
                event_type=event_type,
                detail=event_detail,
                amount_usd=amount_usd,
                payment_reference=pay_ref,
                payment_method=pay_method,
                payment_status=pay_status,
            )
        )
        # Confirmar el catálogo primero mientras tenant_quota_locks sigue retenido, luego confirmar flush local.
        db.commit()
        if local is not None and needs_admin_edit:
            local.commit()
        c_id = c.id
        c_name = c.name
        db.expunge(c)

    category = (
        "Suscripciones"
        if event_type in {"Renovación", "Cambio de plan"}
        else "Empresas"
    )
    record_security_event(
        category=category,
        actor=owner_user.username,
        company_code=c_id,
        target=c_id,
        action=f"{event_type}: {c_name}",
        detail=event_detail or "",
        result="Exitoso",
    )
    return company_summary(c)


@router.get("/subscriptions", dependencies=[Depends(owner)])
def subscriptions():
    with PlatformSession() as db:
        companies_map = {c.id: c for c in db.scalars(select(Company))}
        plans_map = {p.id: p for p in db.scalars(select(Plan))}
        revs = list(
            db.scalars(
                select(SubscriptionRevision).order_by(SubscriptionRevision.id.desc())
            )
        )

        events = []
        payments = []
        for r in revs:
            c = companies_map.get(r.company_id)
            p = plans_map.get(r.plan_id)
            company_name = c.name if c else r.company_id
            plan_name = p.name if p else r.plan_id
            event_type = r.event_type or "Alta inicial"
            when_str = (
                r.created_at.strftime("%Y-%m-%d %H:%M")
                if r.created_at
                else r.starts.isoformat()
            )
            amount = (
                r.amount_usd
                if r.amount_usd is not None
                else ((p.price_monthly_usd or 0) if p and event_type == "Alta inicial" else None)
            )
            detail = r.detail or f"Suscripción en plan {plan_name} (vigencia {r.starts.isoformat()} a {r.expires.isoformat()})."

            events.append(
                {
                    "id": f"rev-{r.id}",
                    "company_id": r.company_id,
                    "company_name": company_name,
                    "type": event_type,
                    "detail": detail,
                    "date": when_str,
                    "amount_usd": amount,
                }
            )

            if amount is not None or r.payment_reference:
                payments.append(
                    {
                        "id": f"pay-{r.id}",
                        "reference": r.payment_reference or f"SIM-{r.starts.year}-REV{r.id:04d}",
                        "company_id": r.company_id,
                        "company_name": company_name,
                        "plan_name": plan_name,
                        "amount_usd": amount or 0,
                        "date": r.created_at.date().isoformat() if r.created_at else r.starts.isoformat(),
                        "method": r.payment_method or "Simulación Stockvia · Registro web",
                        "status": r.payment_status or "Aprobado (simulado)",
                    }
                )
        return {"events": events, "payments": payments}


@router.get("/usage")
def usage(user=Depends(current_user)):
    from backend.app.core.tenancy import tenant, tenant_engine

    key = tenant.get()
    if key == "legacy":
        return {"owner": user.is_super_admin, "capabilities": tenant_plan_capabilities("legacy")}
    with PlatformSession() as catalog:
        c = catalog.get(Company, key)
        if (
            not c
            or not c.active
            or c.status != "active"
            or not c.starts <= date.today() <= c.expires
        ):
            raise HTTPException(403, "Empresa suspendida o suscripción no vigente")
        p = catalog.get(Plan, c.plan_id)
        company_data = company_out(c)
        plan_data = plan_out(p) if p else None
        limits_data = {k: getattr(p, k) for k in ("users", "products", "warehouses")} if p else {}
        capabilities_data = dict(PLAN_CAPABILITIES.get(c.plan_id, PLAN_CAPABILITIES["basic"]))

    with Session(tenant_engine(key)) as db:
        used_data = {
            "users": db.scalar(select(func.count()).select_from(AdminUser)) or 0,
            "products": db.scalar(select(func.count()).select_from(InventoryAsset)) or 0,
            "warehouses": _count_tenant_warehouses(db),
        }
    return {
        "company": company_data,
        "plan": plan_data,
        "limits": limits_data,
        "capabilities": capabilities_data,
        "used": used_data,
    }


def tenant_admin(user=Depends(current_user)):
    from backend.app.core.tenancy import tenant

    key = tenant.get()
    if key == "legacy" or user.is_super_admin:
        raise HTTPException(403, "Acción exclusiva para administradores de empresa")
    if user.role != "Administrador" or "configuracion" not in user.modules:
        raise HTTPException(
            403, "Solo el administrador de la empresa puede gestionar la suscripción."
        )
    return user


class TenantRenewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payment_method: Literal["card_sim", "transfer_sim", "order_sim"] = "card_sim"
    simulated_payment_confirmed: bool

    @field_validator("simulated_payment_confirmed")
    @classmethod
    def must_confirm_payment(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Debes confirmar la autorización simulada del pago.")
        return value


class TenantChangePlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: Literal["basic", "professional", "enterprise"]
    payment_method: Literal["card_sim", "transfer_sim", "order_sim"] = "card_sim"
    simulated_payment_confirmed: bool

    @field_validator("simulated_payment_confirmed")
    @classmethod
    def must_confirm_payment(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Debes confirmar el pago simulado para cambiar de plan.")
        return value


SIMULATED_PAYMENT_LABELS = {
    "card_sim": "Tarjeta corporativa simulada",
    "transfer_sim": "Transferencia empresarial simulada",
    "order_sim": "Orden de suscripción simulada",
}


@router.post("/subscription/renew")
def renew_tenant_subscription(
    payload: TenantRenewInput,
    admin_user=Depends(tenant_admin),
):
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        release_tenant_engine_ref,
        tenant,
        tenant_engine,
    )

    key = tenant.get()
    ref = f"SIM-{date.today().year}-{secrets.token_hex(3).upper()}"
    method_label = SIMULATED_PAYMENT_LABELS.get(payload.payment_method, payload.payment_method)
    for attempt in range(3):
        committing = False
        try:
            with PlatformSession() as db, _catalog_mutation_guard(db), ExitStack() as stack:
                # La primera lectura identifica el plan sin bloquear Company.
                plan_id = db.scalar(select(Company.plan_id).where(Company.id == key))
                if plan_id is None:
                    raise HTTPException(403, "Empresa suspendida o inactiva")
                plan = _lock_plan(db, plan_id)
                c = _lock_company(db, key)
                if not c or not c.active or c.status == "suspended":
                    raise HTTPException(403, "Empresa suspendida o inactiva")
                if c.plan_id != plan_id:
                    # Otro cambio de plan ganó. Soltar ambos bloqueos y leer de nuevo.
                    continue
                if not plan:
                    raise HTTPException(422, "Plan desconocido")

                local_engine = tenant_engine(key)
                acquire_tenant_engine_ref(key)
                stack.callback(release_tenant_engine_ref, key)
                local = stack.enter_context(Session(local_engine))
                used = {
                    "users": local.scalar(select(func.count()).select_from(AdminUser)) or 0,
                    "products": local.scalar(select(func.count()).select_from(InventoryAsset)) or 0,
                    "warehouses": _count_tenant_warehouses(local),
                }
                next_expiry = subscription_end(max(date.today(), c.expires), c.cycle)
                c.expires = next_expiry
                c.status = "active"
                c.active = True
                db.add(
                    revision(
                        c,
                        event_type="Renovación",
                        detail=f"Renovación mensual simulada por {admin_user.username} ({plan.name}) vigente hasta {next_expiry.isoformat()}.",
                        amount_usd=plan.price_monthly_usd or 0,
                        payment_reference=ref,
                        payment_method=method_label,
                        payment_status="Aprobado (simulado)",
                    )
                )
                db.flush()
                # No reintentar después de enviar COMMIT, cuyo resultado puede ser incierto.
                committing = True
                db.commit()
            break
        except OperationalError as exc:
            if committing:
                raise HTTPException(
                    503, "No se pudo confirmar la renovación. Revisa el historial antes de reintentar."
                ) from exc
            if not is_mysql_lock_conflict(exc) or attempt == 2:
                raise
            # La sesión anterior ya hizo rollback al salir del contexto.
            sleep(0.025 * (attempt + 1))
    else:
        raise HTTPException(503, "El plan cambió durante la renovación. Intenta nuevamente en unos segundos.")

    record_security_event(
        category="Suscripciones",
        actor=admin_user.username,
        scope="Portal Empresarial",
        company_code=key,
        target=key,
        action=f"Renovación simulada: {c.name}",
        detail=f"Plan {plan.name} renovado hasta {next_expiry.isoformat()} · Ref. {ref}.",
        result="Exitoso",
    )
    return {
        "company": company_out(c),
        "plan": plan_out(plan),
        "limits": {"users": plan.users, "products": plan.products, "warehouses": plan.warehouses},
        "capabilities": dict(PLAN_CAPABILITIES.get(plan.id, PLAN_CAPABILITIES["basic"])),
        "used": used,
        "payment": {
            "mode": "simulated",
            "method": payload.payment_method,
            "reference": ref,
            "amount_usd": plan.price_monthly_usd or 0,
            "real_charge_usd": 0,
        },
        "dashboard_route": "/empresa" if plan.id == "enterprise" else "/app",
    }


@router.post("/subscription/change-plan")
def change_tenant_plan(
    payload: TenantChangePlanInput,
    admin_user=Depends(tenant_admin),
):
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        acquire_tenant_write_lock,
        release_tenant_engine_ref,
        release_tenant_write_lock,
        tenant,
        tenant_engine,
    )

    key = tenant.get()
    with PlatformSession() as db, _catalog_mutation_guard(db), ExitStack() as stack:
        # Lock hierarchy: Level 1a Plan -> Level 1b Company -> Level 2 tenant_quota_locks.
        target_plan = _lock_plan(db, payload.plan_id)
        if not target_plan:
            raise HTTPException(422, "Plan desconocido")
        c = _lock_company(db, key)
        if not c or not c.active or c.status == "suspended":
            raise HTTPException(403, "Empresa suspendida o inactiva")
        prev_plan_name = (
            db.scalar(select(Plan.name).where(Plan.id == c.plan_id))
            if c.plan_id != target_plan.id
            else target_plan.name
        )

        acquire_tenant_engine_ref(key)
        stack.callback(release_tenant_engine_ref, key)
        local = stack.enter_context(Session(tenant_engine(key), info={"tenant": key}))
        acquire_tenant_write_lock(local, refresh_snapshot=True)
        stack.callback(release_tenant_write_lock, local)

        used = _validate_tenant_fits_plan(
            local,
            target_plan_name=target_plan.name,
            users_limit=target_plan.users,
            products_limit=target_plan.products,
            warehouses_limit=target_plan.warehouses,
        )

        c.plan_id = target_plan.id
        if c.expires < date.today():
            c.expires = subscription_end(date.today(), c.cycle)
        c.status = "active"
        c.active = True

        ref = f"SIM-{date.today().year}-{secrets.token_hex(3).upper()}"
        method_label = SIMULATED_PAYMENT_LABELS.get(payload.payment_method, payload.payment_method)
        db.add(
            revision(
                c,
                event_type="Cambio de plan",
                detail=f"Cambio de {prev_plan_name or payload.plan_id} a {target_plan.name} solicitado por {admin_user.username}.",
                amount_usd=target_plan.price_monthly_usd or 0,
                payment_reference=ref,
                payment_method=method_label,
                payment_status="Aprobado (simulado)",
            )
        )
        # Commit catalog BEFORE ExitStack releases tenant write lock.
        db.commit()

    record_security_event(
        category="Suscripciones",
        actor=admin_user.username,
        scope="Portal Empresarial",
        company_code=key,
        target=key,
        action=f"Cambio de plan: {c.name}",
        detail=f"{prev_plan_name or 'Anterior'} → {target_plan.name} · Ref. {ref}.",
        result="Exitoso",
    )
    return {
        "company": company_out(c),
        "plan": plan_out(target_plan),
        "limits": {
            "users": target_plan.users,
            "products": target_plan.products,
            "warehouses": target_plan.warehouses,
        },
        "capabilities": dict(PLAN_CAPABILITIES.get(target_plan.id, PLAN_CAPABILITIES["basic"])),
        "used": used,
        "payment": {
            "mode": "simulated",
            "method": payload.payment_method,
            "reference": ref,
            "amount_usd": target_plan.price_monthly_usd or 0,
            "real_charge_usd": 0,
        },
        "dashboard_route": "/empresa" if target_plan.id == "enterprise" else "/app",
    }


@router.get("/stats", dependencies=[Depends(owner)])
def stats():
    from backend.app.core.tenancy import tenant_engine

    today = date.today()
    with PlatformSession() as db:
        cs = list(db.scalars(select(Company)))
        plans_map = {p.id: p for p in db.scalars(select(Plan))}

        total_users = 0
        total_products = 0
        total_warehouses = 0
        for c in cs:
            try:
                with Session(tenant_engine(c.id)) as local:
                    total_users += (
                        local.scalar(select(func.count()).select_from(AdminUser)) or 0
                    )
                    total_products += (
                        local.scalar(select(func.count()).select_from(InventoryAsset))
                        or 0
                    )
                    total_warehouses += _count_tenant_warehouses(local)
            except Exception:
                logger.warning("No se pudo agregar métricas de %s", c.id)

        active_subs = [c for c in cs if _subscription_is_active(c, today)]
        suspended_subs = [
            c for c in cs if not c.active or c.status in ("suspended", "cancelled")
        ]
        expired_subs = [
            c
            for c in cs
            if c not in active_subs
            and c not in suspended_subs
        ]
        mrr_usd = sum(
            (plans_map[c.plan_id].price_monthly_usd or 0)
            for c in active_subs
            if c.plan_id in plans_map
        )
        arr_usd = mrr_usd * 12
        arpu_usd = round(mrr_usd / len(active_subs)) if active_subs else 0

        # Serie mensual real reconstruida desde revisiones históricas inmutables hasta el cierre de cada mes.
        revs_by_company: dict[str, list[SubscriptionRevision]] = {}
        all_revs = list(
            db.scalars(
                select(SubscriptionRevision).order_by(
                    SubscriptionRevision.created_at.asc(),
                    SubscriptionRevision.id.asc(),
                )
            )
        )
        for rev in all_revs:
            revs_by_company.setdefault(rev.company_id, []).append(rev)

        month_keys: set[tuple[int, int]] = set()
        monthly_buckets: dict[tuple[int, int], list[Company]] = {}
        for c in cs:
            anchor = c.created_at.date() if c.created_at else c.starts
            monthly_buckets.setdefault((anchor.year, anchor.month), []).append(c)
            month_keys.add((anchor.year, anchor.month))
        for rev in all_revs:
            r_date = rev.created_at.date() if rev.created_at else rev.starts
            month_keys.add((r_date.year, r_date.month))

        ordered_months = sorted(month_keys)
        cumulative_companies = 0
        monthly_series = []
        for year, month in ordered_months:
            month_companies = monthly_buckets.get((year, month), [])
            cumulative_companies += len(month_companies)
            month_end_cutoff = date(year, month, calendar.monthrange(year, month)[1])
            is_current_month = (year, month) == (today.year, today.month)
            eval_date = today if is_current_month else month_end_cutoff
            eval_ts = datetime.combine(eval_date, datetime.max.time())

            month_mrr_known = 0
            legacy_missing_count = 0
            churned_in_month = 0
            for c in cs:
                c_created = c.created_at.date() if c.created_at else c.starts
                if c_created > month_end_cutoff:
                    continue
                hist_revs = [
                    r
                    for r in revs_by_company.get(c.id, [])
                    if (r.created_at or datetime.combine(r.starts, datetime.min.time())) <= eval_ts
                ]
                latest_rev = hist_revs[-1] if hist_revs else None
                if latest_rev is not None:
                    rev_active = (
                        latest_rev.status == "active"
                        and latest_rev.starts <= eval_date <= latest_rev.expires
                        and (not is_current_month or c.active)
                    )
                    if rev_active:
                        if latest_rev.amount_usd is not None:
                            month_mrr_known += latest_rev.amount_usd
                        elif is_current_month and latest_rev.plan_id in plans_map:
                            month_mrr_known += plans_map[latest_rev.plan_id].price_monthly_usd or 0
                        else:
                            # Revisión legada de mes cerrado sin importe registrado: no sustituir con la tarifa vigente.
                            legacy_missing_count += 1
                    elif latest_rev.status in ("suspended", "cancelled"):
                        rev_dt = latest_rev.created_at.date() if latest_rev.created_at else latest_rev.starts
                        if (rev_dt.year, rev_dt.month) == (year, month):
                            churned_in_month += 1
                else:
                    # Respaldo solo para el mes en curso; meses cerrados sin revisiones no se recalculan con la tarifa vigente.
                    if _subscription_is_active(c, eval_date):
                        if is_current_month and c.plan_id in plans_map:
                            month_mrr_known += plans_map[c.plan_id].price_monthly_usd or 0
                        else:
                            legacy_missing_count += 1
                    elif (not c.active or c.status in ("suspended", "cancelled")) and (c_created.year, c_created.month) == (year, month):
                        churned_in_month += 1

            mrr_complete = legacy_missing_count == 0
            monthly_series.append(
                {
                    "month": f"{MONTH_ABBR_ES[month]} {year}",
                    "mrr_usd": month_mrr_known if mrr_complete else None,
                    "mrr_known_usd": month_mrr_known,
                    "mrr_complete": mrr_complete,
                    "legacy_missing_count": legacy_missing_count,
                    "companies_total": cumulative_companies,
                    "new_companies": len(month_companies),
                    "churned": churned_in_month,
                }
            )

        return {
            "companies": len(cs),
            "active": sum(1 for c in cs if c.active and c.status != "suspended"),
            "suspended": len(suspended_subs),
            "active_subscriptions": len(active_subs),
            "expired_subscriptions": len(expired_subs),
            "suspended_subscriptions": len(suspended_subs),
            "users": total_users,
            "products": total_products,
            "warehouses": total_warehouses,
            "mrr_usd": mrr_usd,
            "arr_usd": arr_usd,
            "arpu_usd": arpu_usd,
            "historical_mrr_complete": all(item["mrr_complete"] for item in monthly_series),
            "legacy_mrr_missing_months": [
                item["month"] for item in monthly_series if not item["mrr_complete"]
            ],
            "monthly_series": monthly_series,
        }


@router.get("/security", dependencies=[Depends(owner)])
def security_overview():
    from sqlalchemy.engine import make_url
    from backend.app.core.config import get_settings
    from backend.app.core.tenancy import tenant_engine

    with PlatformSession() as db:
        access_rows = list(
            db.scalars(
                select(SaasSecurityEvent)
                .where(SaasSecurityEvent.category == "Acceso")
                .order_by(SaasSecurityEvent.id.desc())
                .limit(100)
            )
        )
        audit_rows = list(
            db.scalars(
                select(SaasSecurityEvent)
                .where(SaasSecurityEvent.category != "Acceso")
                .order_by(SaasSecurityEvent.id.desc())
                .limit(100)
            )
        )
        companies_list = list(db.scalars(select(Company)))
        events_count = (
            db.scalar(select(func.count()).select_from(SaasSecurityEvent)) or 0
        )

    db_backend = make_url(get_settings().database_url).get_backend_name()
    healthy_tenants = 0
    for c in companies_list:
        try:
            with tenant_engine(c.id).connect() as conn:
                conn.execute(text("SELECT 1"))
            healthy_tenants += 1
        except Exception:
            pass

    from backend.app.core.backups import get_owner_backup_overview

    return {
        "access_logs": [
            {
                "id": f"acc-{row.id}",
                "timestamp": row.occurred_at.strftime("%Y-%m-%d %H:%M UTC"),
                "actor": row.actor or "desconocido",
                "scope": row.scope,
                "company_code": row.company_code,
                "ip": row.ip_address or "Local",
                "device": row.device or "Navegador",
                "result": row.result,
                "action": row.action,
            }
            for row in access_rows
        ],
        "audit_logs": [
            {
                "id": f"aud-{row.id}",
                "timestamp": row.occurred_at.strftime("%Y-%m-%d %H:%M UTC"),
                "actor": row.actor or "Propietario SaaS",
                "action": row.action,
                "detail": row.detail,
                "target": row.target or row.company_code,
                "category": row.category,
            }
            for row in audit_rows
        ],
        "runtime_status": {
            "api_status": "Operativo",
            "database_backend": "MySQL 8.4 (Docker)" if db_backend == "mysql" else db_backend.upper(),
            "database_connected": True,
            "companies_total": len(companies_list),
            "tenants_reachable": healthy_tenants,
            "events_count": events_count,
            "backups_supported": True,
        },
        "backups": get_owner_backup_overview(),
    }


@router.post("/backups/run", status_code=201)
def trigger_manual_backup(owner_user=Depends(owner)):
    from backend.app.core.backups import create_backup
    from backend.app.core.maintenance import BackupMaintenanceBusyError

    try:
        result = create_backup(
            trigger_type="api",
            actor=owner_user.username,
            verify=True,
            apply_retention=True,
        )
    except BackupMaintenanceBusyError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    if not result.get("verified") or result.get("status") != "completed":
        raise HTTPException(
            500,
            f"El respaldo {result.get('backup_id', '')} se generó como inválido o incoherente y no fue verificado.",
        )
    return result


@router.post("/backups/{backup_id}/verify")
def verify_existing_backup(backup_id: str, owner_user=Depends(owner)):
    from backend.app.core.backups import verify_backup

    try:
        result = verify_backup(backup_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc

    record_security_event(
        category="Respaldos",
        actor=owner_user.username,
        target=backup_id,
        action="Verificación manual de integridad SHA-256",
        detail=f"Estado: {result['integrity_status']} ({result['files_checked']} archivos).",
        result="Exitoso" if result["verified"] else "Advertencia",
    )
    return result


@router.get("/settings", dependencies=[Depends(owner)])
def get_platform_settings():
    with PlatformSession() as db:
        s = db.get(SaasPlatformSettings, "default")
        if not s:
            s = SaasPlatformSettings(id="default")
            db.add(s)
            db.commit()
        return settings_out(s)


@router.put("/settings")
def update_platform_settings(payload: PlatformSettingsInput, owner_user=Depends(owner)):
    with PlatformSession() as db:
        s = db.get(SaasPlatformSettings, "default") or SaasPlatformSettings(id="default")
        for k, v in payload.model_dump().items():
            setattr(s, k, v)
        s.updated_at = utcnow()
        db.add(s)
        db.commit()
        saved = settings_out(s)
    record_security_event(
        category="Configuración",
        actor=owner_user.username,
        target="Plataforma SaaS",
        action="Configuración global de la plataforma actualizada",
        detail=f"Plataforma: {saved['platform_name']} · Registro público: {'habilitado' if saved['allow_self_signup'] else 'pausado'}.",
        result="Exitoso",
    )
    return saved


@router.get("/owner/profile")
def get_owner_profile(user=Depends(owner)):
    return {
        "nombre": user.full_name,
        "email": user.email,
        "usuario": user.username,
        "rol": user.role,
    }


@router.put("/owner/profile")
def update_owner_profile(payload: OwnerProfileInput, owner_user=Depends(owner)):
    clean_name = payload.nombre.strip()
    clean_email = str(payload.email).strip().lower()
    with Session(engine) as db:
        db_user = db.get(AdminUser, owner_user.id)
        if not db_user or not db_user.is_super_admin:
            raise HTTPException(403, "Acceso exclusivo del administrador de plataforma")
        if clean_email != db_user.email.lower():
            conflict = db.scalar(
                select(AdminUser).where(
                    func.lower(AdminUser.email) == clean_email,
                    AdminUser.id != db_user.id,
                )
            )
            if conflict:
                raise HTTPException(409, "Ese correo ya está en uso por otra cuenta.")
        db_user.full_name = clean_name
        db_user.email = clean_email
        db.commit()
        db.refresh(db_user)
        out = {
            "nombre": db_user.full_name,
            "email": db_user.email,
            "usuario": db_user.username,
            "rol": db_user.role,
        }
    record_security_event(
        category="Configuración",
        actor=out["usuario"],
        target=out["usuario"],
        action="Perfil del administrador de plataforma actualizado",
        detail=f"Nombre: {out['nombre']} · Correo: {out['email']}.",
        result="Exitoso",
    )
    return out


@router.put("/owner/password")
def change_owner_password(
    payload: OwnerPasswordInput,
    response: Response,
    owner_user=Depends(owner),
):
    from backend.app.api.auth import set_auth_cookies, token_response
    from backend.app.core.security import hash_password, verify_and_update_password

    with Session(engine) as db:
        db_user = db.get(AdminUser, owner_user.id)
        if not db_user or not db_user.is_super_admin:
            raise HTTPException(403, "Acceso exclusivo del administrador de plataforma")
        owner_snapshot = {
            "id": db_user.id,
            "username": db_user.username,
            "password_hash": db_user.password_hash,
        }

    # Hash verification and new password derivation run strictly outside open DB sessions.
    verified, _ = verify_and_update_password(
        payload.current_password, owner_snapshot["password_hash"]
    )
    if not verified:
        record_security_event(
            category="Seguridad",
            actor=owner_snapshot["username"],
            target=owner_snapshot["username"],
            action="Intento fallido de cambio de contraseña de administración",
            result="Contraseña inválida",
        )
        raise HTTPException(400, "La contraseña actual es incorrecta.")

    new_password_hash = hash_password(payload.new_password)
    with Session(engine) as db:
        db_user = db.get(AdminUser, owner_snapshot["id"])
        if not db_user or not db_user.is_super_admin:
            raise HTTPException(403, "Acceso exclusivo del administrador de plataforma")
        db_user.password_hash = new_password_hash
        db_user.token_version += 1
        db.commit()
        db.refresh(db_user)
        tokens = token_response(db_user)
        set_auth_cookies(response, tokens)
        username = db_user.username

    record_security_event(
        category="Seguridad",
        actor=username,
        target=username,
        action="Contraseña de administración actualizada",
        detail="Credencial renovada y sesiones previas invalidadas.",
        result="Exitoso",
    )
    return {"ok": True}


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


@router.get("/subscription/history")
def tenant_subscription_history(_admin_user=Depends(tenant_admin)):
    from backend.app.core.tenancy import tenant

    key = tenant.get()
    with PlatformSession() as db:
        plans = {p.id: p.name for p in db.scalars(select(Plan)).all()}
        revisions = db.scalars(
            select(SubscriptionRevision)
            .where(SubscriptionRevision.company_id == key)
            .order_by(SubscriptionRevision.id.desc())
        ).all()
        return [
            {
                "id": r.id,
                "created_at": as_utc(r.created_at).isoformat() if r.created_at else None,
                "event_type": r.event_type or "Registro",
                "plan_id": r.plan_id,
                "plan_name": plans.get(r.plan_id, r.plan_id),
                "cycle": r.cycle,
                "starts": r.starts.isoformat() if r.starts else None,
                "expires": r.expires.isoformat() if r.expires else None,
                "status": r.status,
                "amount_usd": r.amount_usd if r.amount_usd is not None else 0,
                "payment_reference": r.payment_reference or "",
                "payment_method": r.payment_method or "",
                "payment_status": r.payment_status or "",
                "detail": r.detail or "",
            }
            for r in revisions
        ]


@router.get("/enterprise/security")
def enterprise_security_summary(_admin_user=Depends(tenant_admin)):
    from backend.app.core.tenancy import tenant, tenant_engine
    from backend.app.models import AuditLog

    key = tenant.get()
    if not tenant_plan_capabilities(key).get("enterprise_security", False):
        raise HTTPException(403, "Esta funcionalidad es exclusiva del Plan Empresarial")

    with PlatformSession() as db:
        access_rows = db.scalars(
            select(SaasSecurityEvent)
            .where(SaasSecurityEvent.company_code == key)
            .order_by(SaasSecurityEvent.occurred_at.desc(), SaasSecurityEvent.id.desc())
            .limit(100)
        ).all()
        access_events = [
            {
                "id": str(ev.id),
                "occurred_at": as_utc(ev.occurred_at).isoformat(),
                "category": ev.category,
                "actor": ev.actor,
                "action": ev.action,
                "detail": ev.detail,
                "ip": ev.ip_address,
                "device": ev.device,
                "result": ev.result,
            }
            for ev in access_rows
        ]

    with Session(tenant_engine(key)) as local:
        audit_rows = local.scalars(
            select(AuditLog)
            .order_by(AuditLog.occurred_at.desc())
            .limit(50)
        ).all()
        audit_events = [
            {
                "id": a.id,
                "fecha": as_utc(a.occurred_at).isoformat(),
                "usuario": a.username,
                "modulo": a.module,
                "accion": a.action,
                "elemento": a.element,
                "detalle": a.detail,
                "ip": a.ip_address,
                "dispositivo": a.device,
            }
            for a in audit_rows
        ]

    from backend.app.core.backups import get_tenant_backup_overview

    return {
        "company_id": key,
        "isolation_mode": "database_per_tenant",
        "access_events": access_events,
        "audit_events": audit_events,
        "backups": get_tenant_backup_overview(key),
    }


class PublicContactInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=160)
    company: str = Field(min_length=2, max_length=160)
    email: EmailStr
    plan_id: Literal["basic", "professional", "enterprise"] = "basic"
    message: str = Field(min_length=10, max_length=2000)
    website: str = ""


class OwnerContactInquiryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["new", "reviewed", "contacted", "archived"]
    owner_notes: str = Field(default="", max_length=500)


@router.post("/contact", status_code=201)
def submit_contact_inquiry(payload: PublicContactInput, request: Request):
    from backend.app.core.rate_limit import (
        contact_client_ip,
        contact_email_limiter,
        contact_ip_limiter,
    )

    if payload.website.strip():
        raise HTTPException(422, "Solicitud rechazada por validación automática.")

    ip_key = contact_client_ip(request)
    email_key = str(payload.email).strip().lower()
    for limiter, bucket_key in ((contact_ip_limiter, ip_key), (contact_email_limiter, email_key)):
        limit_state = limiter.check(bucket_key)
        if not limit_state.allowed:
            raise HTTPException(
                429,
                "Has enviado varias solicitudes recientemente. Espera unos minutos antes de intentarlo nuevamente.",
                headers={"Retry-After": str(limit_state.retry_after)},
            )

    with PlatformSession() as db:
        row = SaasContactInquiry(
            full_name=payload.name,
            company_name=payload.company,
            email=email_key,
            plan_id=payload.plan_id,
            message=payload.message,
            status="new",
            owner_notes="",
            ip_address=ip_key,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        ref = f"CON-{row.id:05d}"
        created_iso = as_utc(row.created_at).isoformat() if row.created_at else utcnow().isoformat()

    contact_ip_limiter.record(ip_key)
    contact_email_limiter.record(email_key)
    record_security_event(
        category="Contacto",
        actor=email_key,
        scope="Portal público",
        target=ref,
        action=f"Nueva consulta comercial ({payload.company})",
        detail=f"Solicitud {ref} registrada para plan {payload.plan_id}.",
        result="Registrado",
    )
    return {
        "ok": True,
        "id": row.id,
        "reference": ref,
        "created_at": created_iso,
        "delivery_mode": "stored_in_platform",
    }


@router.get("/contact-inquiries", dependencies=[Depends(owner)])
def list_contact_inquiries():
    with PlatformSession() as db:
        plans_map = {p.id: p.name for p in db.scalars(select(Plan)).all()}
        rows = db.scalars(
            select(SaasContactInquiry).order_by(SaasContactInquiry.id.desc()).limit(200)
        ).all()
        return [
            {
                "id": r.id,
                "reference": f"CON-{r.id:05d}",
                "created_at": as_utc(r.created_at).isoformat() if r.created_at else None,
                "name": r.full_name,
                "company": r.company_name,
                "email": r.email,
                "plan_id": r.plan_id,
                "plan_name": plans_map.get(r.plan_id, r.plan_id),
                "message": r.message,
                "status": r.status,
                "owner_notes": r.owner_notes or "",
            }
            for r in rows
        ]


@router.patch("/contact-inquiries/{inquiry_id}")
def update_contact_inquiry(
    inquiry_id: int,
    payload: OwnerContactInquiryUpdate,
    owner_user=Depends(owner),
):
    with PlatformSession() as db:
        row = db.get(SaasContactInquiry, inquiry_id)
        if not row:
            raise HTTPException(404, "Solicitud de contacto no encontrada")
        row.status = payload.status
        row.owner_notes = payload.owner_notes
        db.commit()
        db.refresh(row)
        plans_map = {p.id: p.name for p in db.scalars(select(Plan)).all()}
        ref = f"CON-{row.id:05d}"
        out = {
            "id": row.id,
            "reference": ref,
            "created_at": as_utc(row.created_at).isoformat() if row.created_at else None,
            "name": row.full_name,
            "company": row.company_name,
            "email": row.email,
            "plan_id": row.plan_id,
            "plan_name": plans_map.get(row.plan_id, row.plan_id),
            "message": row.message,
            "status": row.status,
            "owner_notes": row.owner_notes or "",
        }
    record_security_event(
        category="Contacto",
        actor=owner_user.username,
        target=ref,
        action=f"Estado de consulta actualizado ({payload.status})",
        detail=f"Solicitud {ref} marcada como '{payload.status}'.",
        result="Exitoso",
    )
    return out
