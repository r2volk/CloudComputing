"""Prueba MySQL aislada C-02. Ejecutar con TEST_MYSQL_URL de un servidor desechable."""

import json
import os
from contextlib import ExitStack
from pathlib import Path
import secrets
import sys
import tempfile
from time import monotonic, sleep
from unittest.mock import patch

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import TimeoutError as SQLTimeoutError
from sqlalchemy.pool import NullPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def company_payload(key, password):
    return {
        "id": key,
        "name": f"Prueba de presupuesto {key}",
        "plan_id": "professional",
        "admin": "admin",
        "email": f"{key}@qa.example",
        "password": password,
    }


def run(root, user, catalog, prefix, owner_password):
    from fastapi.testclient import TestClient
    from backend.app.core import mysql_tenants, tenancy
    from backend.app.core.database import Base, engine
    from backend.app.core.pool_budget import GlobalConnectionBudgetExceeded, mysql_connection_budget
    from backend.app.main import app

    def physical():
        with root.connect() as sql:
            return sql.scalar(text("SELECT count(*) FROM information_schema.processlist WHERE USER=:user"), {"user": user})

    def saved(key):
        schema = mysql_tenants.schema_name(key)
        queries = {
            "companies": f"SELECT count(*) FROM `{catalog}`.saas_companies WHERE id=:key",
            "revisions": f"SELECT count(*) FROM `{catalog}`.saas_subscription_revisions WHERE company_id=:key",
            "pending": f"SELECT count(*) FROM `{catalog}`.saas_pending_tenant_cleanup WHERE company_id=:key",
            "schema": "SELECT count(*) FROM information_schema.schemata WHERE schema_name=:schema",
        }
        with root.connect() as sql:
            return {k: sql.scalar(text(v), {"key": key, "schema": schema}) for k, v in queries.items()}

    def assert_503(response):
        assert response.status_code == 503, response.status_code
        assert "detail" in response.json()

    keys = [f"pool537-{i}" for i in range(7)]
    pending_key = "pool537-pending"
    pressure_key = "pool537-saturation"
    dba_events = []

    def observe_ddl(_connection, _cursor, statement, _parameters, _context, _executemany):
        if statement.startswith(("CREATE DATABASE", "DROP DATABASE")) and prefix in statement:
            dba_events.append({
                "operation": statement.split()[0], "physical": physical(),
                "accounted": mysql_connection_budget.snapshot()["physical_in_use"],
            })

    try:
        with TestClient(app) as client:
            login = client.post("/api/v1/auth/login", json={"usuario": "admin", "password": owner_password})
            assert login.status_code == 200
            endpoint = "/api/v1/saas/companies"
            for key in keys:
                response = client.post(endpoint, json=company_payload(key, owner_password))
                assert response.status_code == 201, response.status_code

            # Fuerza un fallo posterior a CREATE y luego una limpieza sin capacidad.
            with (
                patch.object(Base.metadata, "create_all", side_effect=SQLTimeoutError("Seed no disponible")),
                patch.object(mysql_tenants, "drop_database", side_effect=GlobalConnectionBudgetExceeded("Limpieza sin capacidad")),
            ):
                assert_503(client.post(endpoint, json=company_payload(pending_key, owner_password)))
            deferred = saved(pending_key)
            assert deferred == {"companies": 0, "revisions": 0, "pending": 1, "schema": 1}, deferred

            event.listen(Engine, "after_cursor_execute", observe_ddl)
            try:
                with ExitStack() as pins:
                    for _ in range(3):
                        pins.enter_context(engine.connect())
                    for i, key in enumerate(keys):
                        tenant_engine = tenancy.tenant_engine(key)
                        tenancy.acquire_tenant_engine_ref(key)
                        pins.callback(tenancy.release_tenant_engine_ref, key)
                        for _ in range(18 if i < 6 else 8):
                            assert pins.enter_context(tenant_engine.connect()).scalar(text("SELECT 1")) == 1
                    assert client.get("/health").status_code == 200
                    snapshot = tenancy.pool_budget_snapshot()
                    assert snapshot["cached_tenants"] == 7 and snapshot["total_checked_out"] == 116, snapshot
                    saturated_physical = physical()
                    assert saturated_physical == snapshot["global_connection_budget"] == 120
                    # Mismo alta administrativa y DDL de limpieza que rebasaban 120.
                    saturation = client.post(endpoint, json=company_payload(pressure_key, owner_password))
                    assert_503(saturation)
                    assert_503(client.post(endpoint, json=company_payload(pending_key, owner_password)))
                    try:
                        mysql_tenants.drop_database("mysql-tenant:" + mysql_tenants.schema_name(pending_key))
                    except GlobalConnectionBudgetExceeded:
                        cleanup_denied = True
                    else:
                        cleanup_denied = False
                    assert cleanup_denied
                    assert physical() == 120 and not dba_events, dba_events
                    assert saved(pressure_key) == {"companies": 0, "revisions": 0, "pending": 0, "schema": 0}
                    assert saved(pending_key) == deferred

                retry = client.post(endpoint, json=company_payload(pending_key, owner_password))
                assert retry.status_code == 201, retry.status_code
                recovered = saved(pending_key)
                assert recovered == {"companies": 1, "revisions": 1, "pending": 0, "schema": 1}, recovered
                assert client.get("/health").status_code == 200
                assert dba_events and {v["operation"] for v in dba_events} == {"CREATE", "DROP"}
                assert all(v["physical"] <= 120 and v["physical"] == v["accounted"] for v in dba_events), dba_events
            finally:
                event.remove(Engine, "after_cursor_execute", observe_ddl)

            # Un esquema existente que el diario no reconoce se deja intacto.
            foreign_key = "pool537-preexisting"
            with root.connect() as sql:
                sql.execute(text(f"CREATE DATABASE `{mysql_tenants.schema_name(foreign_key)}`"))
            collision = client.post(endpoint, json=company_payload(foreign_key, owner_password))
            assert collision.status_code == 409
            assert saved(foreign_key) == {"companies": 0, "revisions": 0, "pending": 0, "schema": 1}
    finally:
        for tenant_engine in list(tenancy.engines.values()):
            tenant_engine.dispose()
        engine.dispose()

    deadline = monotonic() + 3
    while physical() and monotonic() < deadline:
        sleep(0.05)
    assert physical() == 0 and mysql_connection_budget.snapshot()["physical_in_use"] == 0
    return {
        "motores_activos": 7, "pico_en_saturacion": saturated_physical,
        "alta_saturada_http": saturation.status_code, "limpieza_diferida": deferred,
        "alta_reintento_http": retry.status_code, "estado_recuperado": recovered,
        "ddl_tras_liberar": dba_events, "esquema_preexistente_http": collision.status_code,
        "conexiones_finales": physical(),
    }


def main():
    url = make_url(os.environ["TEST_MYSQL_URL"])
    if url.get_backend_name() != "mysql" or url.host not in {"localhost", "127.0.0.1"} or url.port in {None, 3306, 3308}:
        raise RuntimeError("TEST_MYSQL_URL debe apuntar a un MySQL aislado en loopback")
    tag = secrets.token_hex(4)
    catalog = f"q537cap_{tag}"
    prefix = f"q537cap_{tag}_"
    user = f"q537_{tag}"
    password = secrets.token_hex(24)
    owner_password = secrets.token_hex(24)
    root = create_engine(url._replace(database=None), isolation_level="AUTOCOMMIT", poolclass=NullPool)
    try:
        with root.connect() as sql:
            sql.execute(text(f"CREATE DATABASE `{catalog}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"))
            sql.exec_driver_sql("CREATE USER %s@%s IDENTIFIED BY %s", (user, "%", password))
            sql.execute(text(f"GRANT ALL PRIVILEGES ON `{catalog}`.* TO '{user}'@'%'"))
            prefix_pattern = prefix.replace("_", r"\_")
            sql.execute(text(f"GRANT ALL PRIVILEGES ON `{prefix_pattern}%`.* TO '{user}'@'%'"))
        with tempfile.TemporaryDirectory(prefix="qa537-") as folder:
            os.environ.update(
                ENVIRONMENT="development", MYSQL_TENANT_PREFIX=prefix, MYSQL_GLOBAL_CONNECTION_BUDGET="120",
                MYSQL_POOL_TIMEOUT="1", MYSQL_CATALOG_POOL_SIZE="4", MYSQL_CATALOG_MAX_OVERFLOW="8",
                MYSQL_TENANT_POOL_SIZE="2", MYSQL_TENANT_MAX_OVERFLOW="16",
                DATABASE_URL_OVERRIDE=url.set(database=catalog, username=user, password=password).render_as_string(hide_password=False),
                SECRET_KEY=secrets.token_hex(32), INITIAL_ADMIN_PASSWORD=owner_password, UPLOAD_DIRECTORY=folder,
            )
            print(json.dumps(run(root, user, catalog, prefix, owner_password), ensure_ascii=False, indent=2))
    finally:
        with root.connect() as sql:
            schemas = list(sql.execute(text("SELECT schema_name FROM information_schema.schemata")).scalars())
            for schema in schemas:
                if schema == catalog or schema.startswith(prefix):
                    sql.execute(text(f"DROP DATABASE IF EXISTS `{schema}`"))
            sql.execute(text(f"DROP USER IF EXISTS '{user}'@'%'"))
        root.dispose()


if __name__ == "__main__":
    main()
