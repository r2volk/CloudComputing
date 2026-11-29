"""Provision tenant databases with the configured application account."""

from contextlib import contextmanager, nullcontext
import hashlib
import re
import ssl
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from backend.app.core.config import get_settings
from backend.app.core.pool_budget import GlobalConnectionBudgetExceeded, attach_mysql_budget


_TRUTHY_TLS = {"1", "true", "yes", "on", "required", "verify_ca", "verify_identity"}
_FALSY_TLS = {"0", "false", "no", "off", "disabled"}
_SSL_QUERY_KEYS = (
    "ssl_ca",
    "ssl_cert",
    "ssl_key",
    "ssl_mode",
    "ssl_verify_cert",
    "ssl_verify_identity",
    "ssl_check_hostname",
    "ssl_disabled",
    "ssl",
)


def build_pymysql_ssl_args(url_obj, settings=None) -> dict:
    """Builds PyMySQL-compatible TLS options honoring URL parameters, Settings, and Azure hosts."""
    if url_obj is None:
        return {}
    cfg = settings or get_settings()
    query = dict(getattr(url_obj, "query", {}) or {})
    host = str(getattr(url_obj, "host", "") or "").strip().lower()

    raw_disabled = str(query.get("ssl_disabled") or "").strip().lower()
    raw_mode = str(query.get("ssl_mode") or getattr(cfg, "mysql_ssl_mode", None) or "").strip().upper()
    if raw_disabled in _TRUTHY_TLS or raw_mode == "DISABLED":
        return {"ssl_disabled": True}

    ca_path = str(query.get("ssl_ca") or getattr(cfg, "mysql_ssl_ca", None) or "").strip() or None
    cert_path = str(query.get("ssl_cert") or "").strip() or None
    key_path = str(query.get("ssl_key") or "").strip() or None
    raw_ssl = str(query.get("ssl") or "").strip().lower()
    raw_verify_cert = str(query.get("ssl_verify_cert") or "").strip().lower()
    raw_verify_identity = str(query.get("ssl_verify_identity") or query.get("ssl_check_hostname") or "").strip().lower()

    wants_tls = bool(
        ca_path
        or cert_path
        or raw_mode in {"REQUIRED", "VERIFY_CA", "VERIFY_IDENTITY", "PREFERRED"}
        or (raw_ssl and raw_ssl not in _FALSY_TLS)
        or (raw_verify_cert and raw_verify_cert not in _FALSY_TLS)
        or (raw_verify_identity and raw_verify_identity not in _FALSY_TLS)
        or host.endswith(".mysql.database.azure.com")
    )
    if not wants_tls:
        return {}

    ctx = ssl.create_default_context(cafile=ca_path)
    verify_cert = raw_verify_cert not in _FALSY_TLS
    verify_identity = (
        verify_cert
        and raw_mode != "VERIFY_CA"
        and raw_verify_identity not in _FALSY_TLS
    )
    ctx.check_hostname = verify_identity
    ctx.verify_mode = ssl.CERT_REQUIRED if verify_cert else ssl.CERT_NONE
    if cert_path:
        ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
    return {"ssl": ctx}


def strip_ssl_query_params(url_obj):
    """Removes PyMySQL-incompatible SSL URL query parameters when connect_args carries SSLContext."""
    query = dict(getattr(url_obj, "query", {}) or {})
    cleaned = {k: v for k, v in query.items() if k not in _SSL_QUERY_KEYS}
    return url_obj.set(query=cleaned) if cleaned != query else url_obj


def tenant_url(name):
    settings = get_settings()
    base = make_url(settings.database_url)
    if base.get_backend_name() != "mysql":
        raise ValueError("Se requiere MySQL para esta empresa")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", name):
        raise ValueError("Nombre de base inválido")
    return base.set(database=name)


def schema_name(key, prefix=None):
    prefix = prefix or get_settings().mysql_tenant_prefix
    if not re.fullmatch(r"[a-z][a-z0-9_]*_", prefix):
        raise ValueError("MYSQL_TENANT_PREFIX inválido")
    # El nombre determinista conserva las referencias de tenants existentes.
    return prefix + hashlib.sha256(key.encode()).hexdigest()[:32]


@contextmanager
def _server_connection(url, *, connect_args=None, tenant_key=None):
    merged_args = {**build_pymysql_ssl_args(url), **(connect_args or {})}
    server = create_engine(
        strip_ssl_query_params(url._replace(database=None)),
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
        connect_args=merged_args,
    )
    attach_mysql_budget(server, is_catalog=False, tenant_key=tenant_key)
    try:
        with server.connect() as conn:
            yield conn
    finally:
        server.dispose()


@contextmanager
def provisioning_connection(key):
    name = schema_name(key)
    lock_name = "inventory:provision:" + hashlib.sha256(name.encode()).hexdigest()[:40]
    with _server_connection(tenant_url(name), tenant_key=key) as conn:
        # Este bloqueo solo coordina el ciclo de vida del esquema. Su conexión
        # NullPool se cierra al salir y MySQL libera el bloqueo de la sesión.
        acquired = conn.scalar(
            text("SELECT GET_LOCK(:name, :timeout)"),
            {"name": lock_name, "timeout": get_settings().mysql_pool_timeout},
        )
        if acquired != 1:
            raise GlobalConnectionBudgetExceeded("Aprovisionamiento pendiente para esta empresa")
        yield conn


def provision(
    key, *, base_url=None, connect_args=None, prefix=None, server_conn=None, before_create=None
):
    name = schema_name(key, prefix)
    url = make_url(base_url).set(database=name) if base_url is not None else tenant_url(name)
    reference = "mysql-tenant:" + name
    with (
        nullcontext(server_conn) if server_conn is not None
        else _server_connection(url, connect_args=connect_args, tenant_key=key)
    ) as conn:
        exists = conn.scalar(
            text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:name"),
            {"name": name},
        )
        if exists:
            raise ValueError("La base de destino ya existe; no se sobrescribe")
        if before_create is not None:
            before_create(reference)
        conn.execute(text(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"))

    merged_args = {**build_pymysql_ssl_args(url), **(connect_args or {})}
    provision_engine = create_engine(
        strip_ssl_query_params(url),
        pool_pre_ping=True,
        poolclass=NullPool,
        connect_args=merged_args,
    )
    attach_mysql_budget(provision_engine, is_catalog=False, tenant_key=key)
    return reference, provision_engine


def drop_database(
    stored_url: str, *, base_url=None, connect_args=None, prefix=None, server_conn=None
) -> None:
    """Elimina una base de tenant recién aprovisionada cuando falla el alta."""
    if not stored_url.startswith("mysql-tenant:"):
        return
    prefix = prefix or get_settings().mysql_tenant_prefix
    if not re.fullmatch(r"[a-z][a-z0-9_]*_", prefix):
        raise ValueError("MYSQL_TENANT_PREFIX inválido")
    name = stored_url.split(":", 1)[1]
    if not name.startswith(prefix) or not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", name):
        raise ValueError("Nombre de base tenant inválido para eliminación")
    url = make_url(base_url).set(database=name) if base_url is not None else tenant_url(name)
    with (
        nullcontext(server_conn) if server_conn is not None
        else _server_connection(url, connect_args=connect_args)
    ) as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS `{name}`"))


def resolve_url(value):
    return (
        tenant_url(value.split(":", 1)[1])
        if value.startswith("mysql-tenant:")
        else make_url(value)
    )
