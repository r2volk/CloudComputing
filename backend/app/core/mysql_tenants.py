"""Provision tenant databases with the configured application account."""

import re
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from backend.app.core.config import get_settings


def tenant_url(name):
    settings = get_settings()
    base = make_url(settings.database_url)
    if base.get_backend_name() != "mysql":
        raise ValueError("Se requiere MySQL para esta empresa")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", name):
        raise ValueError("Nombre de base inválido")
    return base.set(database=name)


def provision(key, *, base_url=None, connect_args=None, prefix=None):
    settings = get_settings()
    prefix = prefix or settings.mysql_tenant_prefix
    if not re.fullmatch(r"[a-z][a-z0-9_]*_", prefix):
        raise ValueError("MYSQL_TENANT_PREFIX inválido")
    # Hex avoids collisions between hyphens and underscores; SHA256 fits MySQL's limit.
    import hashlib

    name = prefix + hashlib.sha256(key.encode()).hexdigest()[:32]
    url = make_url(base_url).set(database=name) if base_url is not None else tenant_url(name)
    server = create_engine(url._replace(database=None), isolation_level="AUTOCOMMIT", connect_args=connect_args or {})
    try:
        with server.connect() as conn:
            exists = conn.scalar(
                text(
                    "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:name"
                ),
                {"name": name},
            )
            if exists:
                raise ValueError("La base de destino ya existe; no se sobrescribe")
            conn.execute(
                text(
                    f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
                )
            )
    finally:
        server.dispose()
    return "mysql-tenant:" + name, create_engine(url, pool_pre_ping=True, connect_args=connect_args or {})


def resolve_url(value):
    return (
        tenant_url(value.split(":", 1)[1])
        if value.startswith("mysql-tenant:")
        else make_url(value)
    )
