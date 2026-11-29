from collections.abc import Callable

from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import decode_token
from backend.app.core.tenancy import (
    acquire_tenant_engine_ref,
    release_tenant_engine_ref,
    tenant,
    tenant_engine,
)
from backend.app.models import AdminUser

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    access_cookie: str | None = Cookie(default=None, alias="inventario_access"),
) -> AdminUser:
    token = credentials.credentials if credentials else access_cookie
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticación requerida"
        )
    claims = decode_token(token, "access")
    if not claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o vencida",
        )
    key = tenant.get()
    eng = tenant_engine(key)
    acquire_tenant_engine_ref(key)
    try:
        with Session(bind=eng, expire_on_commit=False) as db:
            user = db.get(AdminUser, claims[0])
            if user is not None:
                db.expunge(user)
    finally:
        release_tenant_engine_ref(key)
    if user is None or not user.is_active or claims[1] != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o vencida",
        )
    return user


def require_module(module: str) -> Callable:
    def dependency(user: AdminUser = Depends(current_user)) -> AdminUser:
        if not user.is_super_admin and module not in user.modules:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Módulo no autorizado"
            )
        return user

    return dependency


def require_any_module(*modules: str) -> Callable:
    allowed = set(modules)

    def dependency(user: AdminUser = Depends(current_user)) -> AdminUser:
        if not user.is_super_admin and not allowed.intersection(user.modules):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Módulo no autorizado"
            )
        return user

    return dependency


def require_super_admin(user: AdminUser = Depends(current_user)) -> AdminUser:
    if not user.is_super_admin and (
        user.role != "Administrador" or "configuracion" not in user.modules
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Se requiere administrador"
        )
    return user


def require_inventory_write(user: AdminUser = Depends(require_module("inventario"))) -> AdminUser:
    if not user.is_super_admin and user.role == "Consulta":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El rol Consulta solo tiene permisos de lectura en inventario",
        )
    return user


ENTERPRISE_ONLY_FEATURES = {
    "bulk_import",
    "enterprise_analytics",
    "enterprise_alerts",
    "enterprise_security",
    "executive_reports",
}


def require_plan_feature(feature: str) -> Callable:
    def dependency(user: AdminUser = Depends(current_user)) -> AdminUser:
        from backend.app.core.tenancy import tenant
        from backend.app.platform import tenant_plan_capabilities

        caps = tenant_plan_capabilities(tenant.get())
        if not caps.get(feature, False):
            detail = (
                "Esta funcionalidad es exclusiva del Plan Empresarial"
                if feature in ENTERPRISE_ONLY_FEATURES
                else "Esta funcionalidad requiere Plan Profesional o superior"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=detail,
            )
        return user

    return dependency


def revalidate_in_flight_authorization(
    db: Session,
    actor: AdminUser,
    *,
    required_module: str | None = None,
    required_any_modules: tuple[str, ...] | None = None,
    require_write: bool = False,
    require_admin: bool = False,
    required_feature: str | None = None,
) -> AdminUser:
    """Revalida plan, capacidades y permisos del actor DESPUÉS de adquirir bloqueo de escritura."""
    from backend.app.platform import entitlement, tenant_plan_capabilities

    key = db.info.get("tenant") or tenant.get()
    if key and key != "legacy":
        entitlement(key)
        if required_feature:
            caps = tenant_plan_capabilities(key)
            if not caps.get(required_feature, False):
                detail = (
                    "Esta funcionalidad es exclusiva del Plan Empresarial"
                    if required_feature in ENTERPRISE_ONLY_FEATURES
                    else "Esta funcionalidad requiere Plan Profesional o superior"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=detail,
                )

    stmt = select(AdminUser).where(AdminUser.id == actor.id)
    if db.bind is not None and db.bind.dialect.name == "mysql":
        stmt = stmt.with_for_update(read=True)
    fresh_user = db.scalar(stmt)
    if (
        fresh_user is None
        or not fresh_user.is_active
        or fresh_user.token_version != actor.token_version
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o vencida",
        )
    if require_admin and not fresh_user.is_super_admin and (
        fresh_user.role != "Administrador" or "configuracion" not in fresh_user.modules
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere administrador",
        )
    if required_module and not fresh_user.is_super_admin and required_module not in fresh_user.modules:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Módulo no autorizado",
        )
    if (
        required_any_modules
        and not fresh_user.is_super_admin
        and not set(required_any_modules).intersection(fresh_user.modules)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Módulo no autorizado",
        )
    if require_write and not fresh_user.is_super_admin and fresh_user.role == "Consulta":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El rol Consulta solo tiene permisos de lectura en inventario",
        )
    return fresh_user
