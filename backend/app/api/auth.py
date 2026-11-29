from datetime import datetime
import logging

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.dependencies import current_user
from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.rate_limit import (
    account_login_limiter,
    ip_login_limiter,
    login_client_ip,
)
from backend.app.core.security import (
    create_token,
    decode_token,
    verify_and_update_password,
    verify_dummy_password,
)
from backend.app.models import AdminUser, utcnow
from backend.app.schemas import (
    ADMIN_MODULES,
    LoginRequest,
    RefreshRequest,
    SessionUser,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["Autenticación"])
logger = logging.getLogger(__name__)


def session_user(user: AdminUser) -> SessionUser:
    modules = sorted(ADMIN_MODULES) if user.is_super_admin else user.modules
    return SessionUser(
        id=user.id,
        email=user.email,
        usuario=user.username,
        nombre=user.full_name,
        rol=user.role,
        telefono=user.phone,
        modulos=modules,
        superAdmin=user.is_super_admin,
        owner=user.is_super_admin
        and __import__("backend.app.core.tenancy", fromlist=["tenant"]).tenant.get()
        == "legacy",
    )


def token_response(user: AdminUser) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        accessToken=create_token(user.id, "access", user.token_version),
        refreshToken=create_token(user.id, "refresh", user.token_version),
        expiresIn=settings.access_token_minutes * 60,
        user=session_user(user),
    )


def set_auth_cookies(response: Response, tokens: TokenResponse) -> None:
    settings = get_settings()
    common = {
        "httponly": True,
        "secure": settings.environment == "production" or settings.force_https,
        "samesite": "strict",
        "domain": settings.auth_cookie_domain,
        "path": "/",
    }
    response.set_cookie(
        "inventario_access", tokens.accessToken, max_age=tokens.expiresIn, **common
    )
    response.set_cookie(
        "inventario_refresh",
        tokens.refreshToken,
        max_age=settings.refresh_token_days * 86400,
        **common,
    )


def enforce_login_rate_limit(account_key: str, ip_key: str | None) -> None:
    checks = [(account_login_limiter, account_key)]
    if ip_key:
        checks.append((ip_login_limiter, ip_key))
    for limiter, key in checks:
        result = limiter.check(key)
        if not result.allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demasiados intentos fallidos. Inténtalo de nuevo más tarde.",
                headers={"Retry-After": str(result.retry_after)},
            )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> TokenResponse:
    username = payload.usuario.rsplit("/", 1)[-1].lower()
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        release_tenant_engine_ref,
        tenant,
        tenant_engine,
    )
    from backend.app.platform import record_security_event

    tenant_key = tenant.get()
    account_key = tenant_key + "/" + username
    ip_key = login_client_ip(request)
    try:
        enforce_login_rate_limit(account_key, ip_key)
    except HTTPException:
        record_security_event(
            category="Acceso",
            actor=username,
            scope="Propietario SaaS" if tenant_key == "legacy" else "Portal Empresarial",
            company_code="PLATAFORMA" if tenant_key == "legacy" else tenant_key,
            target=account_key,
            action="Intento bloqueado por exceso de fallos",
            result="Bloqueado",
        )
        raise

    eng = tenant_engine(tenant_key)
    acquire_tenant_engine_ref(tenant_key)
    try:
        with Session(bind=eng, autoflush=False, expire_on_commit=False) as db:
            user = db.scalar(
                select(AdminUser).where(
                    func.lower(AdminUser.username) == username,
                )
            )
            user_snapshot = (
                None
                if user is None
                else {
                    "id": user.id,
                    "username": user.username,
                    "password_hash": user.password_hash,
                    "is_active": bool(user.is_active),
                    "is_super_admin": bool(user.is_super_admin),
                }
            )
    finally:
        release_tenant_engine_ref(tenant_key)

    if user_snapshot is None:
        # Keep the work comparable to a real check so the response time does not
        # reveal whether the username exists.
        verify_dummy_password(payload.password)
        account_login_limiter.record(account_key)
        if ip_key:
            ip_login_limiter.record(ip_key)
        logger.warning(
            "Login rechazado: no existe una cuenta con usuario=%r",
            username,
        )
        record_security_event(
            category="Acceso",
            actor=username,
            scope="Propietario SaaS" if tenant_key == "legacy" else "Portal Empresarial",
            company_code="PLATAFORMA" if tenant_key == "legacy" else tenant_key,
            target=account_key,
            action="Inicio de sesión rechazado (usuario no encontrado)",
            result="Contraseña inválida",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas"
        )

    # Verify password strictly outside any open DB transaction or checked-out connection.
    verified, updated_hash = verify_and_update_password(
        payload.password, user_snapshot["password_hash"]
    )
    if not verified:
        account_login_limiter.record(account_key)
        if ip_key:
            ip_login_limiter.record(ip_key)
        logger.warning(
            "Login rechazado: contraseña incorrecta para usuario=%r",
            username,
        )
        record_security_event(
            category="Acceso",
            actor=username,
            scope="Propietario SaaS"
            if tenant_key == "legacy" and user_snapshot["is_super_admin"]
            else "Portal Empresarial",
            company_code="PLATAFORMA" if tenant_key == "legacy" else tenant_key,
            target=account_key,
            action="Inicio de sesión rechazado (contraseña incorrecta)",
            result="Contraseña inválida",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas"
        )
    if not user_snapshot["is_active"]:
        record_security_event(
            category="Acceso",
            actor=username,
            scope="Propietario SaaS"
            if tenant_key == "legacy" and user_snapshot["is_super_admin"]
            else "Portal Empresarial",
            company_code="PLATAFORMA" if tenant_key == "legacy" else tenant_key,
            target=account_key,
            action="Acceso denegado (cuenta desactivada)",
            result="Bloqueado",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta está desactivada",
        )

    account_login_limiter.reset(account_key)
    acquire_tenant_engine_ref(tenant_key)
    try:
        with Session(bind=eng, autoflush=False, expire_on_commit=False) as db:
            db_user = db.get(AdminUser, user_snapshot["id"])
            if db_user is None or not db_user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas"
                )
            if updated_hash is not None:
                db_user.password_hash = updated_hash
            db_user.last_login_at = utcnow()
            db.commit()
            db.refresh(db_user)
            tokens = token_response(db_user)
            logged_username = db_user.username
            logged_super = bool(db_user.is_super_admin)
    finally:
        release_tenant_engine_ref(tenant_key)

    record_security_event(
        category="Acceso",
        actor=logged_username,
        scope="Propietario SaaS"
        if tenant_key == "legacy" and logged_super
        else "Portal Empresarial",
        company_code="PLATAFORMA" if tenant_key == "legacy" else tenant_key,
        target=account_key,
        action="Inicio de sesión exitoso",
        result="Exitoso",
    )
    set_auth_cookies(response, tokens)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias="inventario_refresh"),
    db: Session = Depends(get_db),
) -> TokenResponse:
    token = payload.refreshToken or refresh_cookie
    claims = decode_token(token, "refresh") if token else None
    user = db.get(AdminUser, claims[0]) if claims else None
    if user is None or not user.is_active or claims[1] != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token de sesión inválido o vencido"
        )
    tokens = token_response(user)
    set_auth_cookies(response, tokens)
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    user: AdminUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    """Cierra todas las sesiones de la cuenta invalidando los tokens ya emitidos."""
    managed = db.get(AdminUser, user.id)
    if managed is not None:
        managed.token_version += 1
        db.commit()
    response.delete_cookie(
        "inventario_access", path="/", domain=get_settings().auth_cookie_domain
    )
    response.delete_cookie(
        "inventario_refresh", path="/", domain=get_settings().auth_cookie_domain
    )


@router.get("/me", response_model=SessionUser)
def me(user: AdminUser = Depends(current_user)) -> SessionUser:
    return session_user(user)
