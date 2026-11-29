"""Inspect or apply additive schema changes before starting an existing MySQL deployment."""

import argparse
import json
import re

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from backend.app.core.config import get_settings
from backend.app.core.database import Base, engine
from backend.app.core.mysql_tenants import build_pymysql_ssl_args, resolve_url, strip_ssl_query_params
from backend.app.core.pool_budget import attach_mysql_budget
from backend.app.core.tenancy import ensure_tenant_warehouse_table
from backend.app.platform import Catalog, migrate_catalog


def schema_gaps(bind, tables):
    inspector = inspect(bind)
    existing = set(inspector.get_table_names())
    missing = {}
    for table in tables:
        if table.name not in existing:
            missing[table.name] = "create"
            continue
        columns = {column["name"] for column in inspector.get_columns(table.name)}
        absent = sorted(set(table.columns.keys()) - columns)
        if absent:
            missing[table.name] = absent
    return missing


def migrate(expected_catalog, apply):
    settings = get_settings()
    url = make_url(settings.database_url)
    if url.get_backend_name() != "mysql" or url.database != expected_catalog:
        raise ValueError("El catálogo MySQL efectivo debe coincidir con --expect-catalog.")
    core = list(Base.metadata.tables.values())
    catalog_tables = core + list(Catalog.metadata.tables.values())
    with engine.connect() as connection:
        references = list(connection.scalars(text("SELECT database_url FROM saas_companies")))
    targets = {}
    for reference in references:
        tenant = resolve_url(reference)
        if (
            tenant.get_backend_name() != "mysql"
            or (tenant.host, tenant.port or 3306) != (url.host, url.port or 3306)
            or tenant.database == expected_catalog
            or not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", tenant.database or "")
            or tenant.database in targets
        ):
            raise ValueError("El catálogo contiene una referencia de empresa fuera del destino esperado.")
        targets[tenant.database] = url.set(database=tenant.database)

    def visit_tenants(operation):
        results = {}
        for index, tenant_url in enumerate(targets.values(), 1):
            bind = create_engine(
                strip_ssl_query_params(tenant_url),
                poolclass=NullPool,
                connect_args=build_pymysql_ssl_args(tenant_url, settings),
            )
            attach_mysql_budget(bind, is_catalog=False)
            try:
                results[f"empresa_{index}"] = operation(bind)
            finally:
                bind.dispose()
        return results

    def inspect_all():
        return {"catalog": schema_gaps(engine, catalog_tables), **visit_tenants(lambda bind: schema_gaps(bind, core))}

    def migrate_inventory(bind):
        Base.metadata.create_all(bind)
        ensure_tenant_warehouse_table(bind)

    before = inspect_all()
    if not apply:
        return {"mode": "inspect", "pending": before}
    migrate_catalog(preserve_existing_plans=True)
    migrate_inventory(engine)
    visit_tenants(migrate_inventory)
    after = inspect_all()
    if any(after.values()):
        raise RuntimeError("Quedan campos sin migración aditiva: " + json.dumps(after, ensure_ascii=False))
    return {"mode": "apply", "changes": before, "remaining": after}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-catalog", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(migrate(args.expect_catalog, args.apply), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
