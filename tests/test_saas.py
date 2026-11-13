"""Integration tests: all data is created in temporary directories, never production."""

import os
import tempfile
from pathlib import Path
import secrets

ROOT = Path(tempfile.mkdtemp(prefix="inventory-saas-tests-"))
if not os.environ.get("TEST_MYSQL_URL"):
    os.environ["MYSQL_PASSWORD"] = ""
    os.environ["DATABASE_URL_OVERRIDE"] = ""
else:
    os.environ["DATABASE_URL_OVERRIDE"] = os.environ["TEST_MYSQL_URL"]
os.environ["SQLITE_PATH"] = str(ROOT / "catalog.db")
os.environ["UPLOAD_DIRECTORY"] = str(ROOT / "uploads")
os.environ["TENANT_DIRECTORY"] = str(ROOT / "tenants")
os.environ["SECRET_KEY"] = secrets.token_hex(32)
os.environ["INITIAL_ADMIN_PASSWORD"] = secrets.token_urlsafe(24)
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

PASSWORD = secrets.token_urlsafe(24)


@pytest.fixture(scope="module")
def clients():
    with TestClient(app) as owner:
        r = owner.post(
            "/api/v1/auth/login",
            json={"usuario": "admin", "password": os.environ["INITIAL_ADMIN_PASSWORD"]},
        )
        assert r.status_code == 200, r.text
        assert r.json()["user"]["owner"]
        for key, plan in [("alpha", "basic"), ("beta", "professional")]:
            r = owner.post(
                "/api/v1/saas/companies",
                json={
                    "id": key,
                    "name": key,
                    "plan_id": plan,
                    "admin": "manager",
                    "email": "manager@example.com",
                    "password": PASSWORD,
                },
            )
            assert r.status_code == 201, r.text
        a, b = TestClient(app), TestClient(app)
        for key, c in [("alpha", a), ("beta", b)]:
            r = c.post(
                "/api/v1/auth/login",
                json={"usuario": key + "/manager", "password": PASSWORD},
            )
            assert r.status_code == 200, r.text
            assert not r.json()["user"]["owner"]
        yield owner, a, b
        a.close()
        b.close()


def product(sku="SHARED", location="Almacén 1"):
    return {"categoriaId": "laptops", "sku": sku, "qr": sku, "ubicacion": location}


def test_independent_inventory_and_id_tampering(clients):
    owner, a, b = clients
    ra = a.post("/api/v1/inventario", json=product())
    rb = b.post("/api/v1/inventario", json=product())
    assert ra.status_code == rb.status_code == 201, (ra.text, rb.text)
    foreign = ra.json()["id"]
    assert b.put("/api/v1/inventario/" + foreign, json=product()).status_code == 404
    assert b.delete("/api/v1/inventario/" + foreign).status_code == 404
    assert a.get("/api/v1/inventario").json()["total"] == 1
    assert b.get("/api/v1/inventario").json()["total"] == 1


def test_owner_permission_and_forged_tenant_header(clients):
    _, a, _ = clients
    assert a.get("/api/v1/saas/companies").status_code == 403
    r = a.get("/api/v1/saas/usage", headers={"X-Tenant-ID": "beta"})
    assert r.json()["company"]["id"] == "alpha"
    assert (
        a.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Owner impostor",
                "email": "other@example.com",
                "usuario": "other",
                "password": PASSWORD,
                "modulos": ["dashboard"],
                "superAdmin": True,
            },
        ).status_code
        == 403
    )


def test_warehouse_limit(clients):
    _, a, b = clients
    assert (
        a.post("/api/v1/inventario", json=product("SECOND", "Almacén 2")).status_code
        == 409
    )
    assert (
        b.post("/api/v1/inventario", json=product("SECOND", "Almacén 2")).status_code
        == 201
    )


def test_product_limit(clients):
    owner, a, _ = clients
    assert (
        owner.put(
            "/api/v1/saas/plans/basic",
            json={"name": "Básico", "users": 3, "products": 1, "warehouses": 1},
        ).status_code
        == 200
    )
    assert a.post("/api/v1/inventario", json=product("EXCESS")).status_code == 409


def test_user_limits_and_permissions(clients):
    _, a, _ = clients
    for i in range(2):
        r = a.post(
            "/api/v1/usuarios",
            json={
                "nombre": "User test",
                "email": f"u{i}@example.com",
                "usuario": f"user{i}",
                "password": PASSWORD,
                "rol": "Consulta",
                "modulos": ["reportes"],
            },
        )
        assert r.status_code == 201, r.text
    assert (
        a.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Excess user",
                "email": "excess@example.com",
                "usuario": "excess",
                "password": PASSWORD,
                "modulos": ["dashboard"],
            },
        ).status_code
        == 409
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "alpha/user0", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert c.get("/api/v1/usuarios").status_code == 403
        assert c.post("/api/v1/inventario", json=product("DENIED")).status_code == 403


def test_photos_are_private_and_isolated(clients):
    _, a, b = clients
    r = a.post(
        "/api/v1/inventario/fotos",
        files={"file": ("photo.png", b"test-image", "image/png")},
    )
    assert r.status_code == 201, r.text
    url = r.json()["url"]
    assert a.get(url).status_code == 200
    assert b.get(url).status_code == 404
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code == 401


def test_inventory_update_delete_and_reports(clients):
    _, _, b = clients
    rows = b.get("/api/v1/inventario").json()["items"]
    item = next(r for r in rows if r["sku"] == "SHARED")
    payload = product()
    payload["marca"] = "Updated brand"
    r = b.put("/api/v1/inventario/" + item["id"], json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["marca"] == "Updated brand"
    pdf = b.get("/api/v1/reportes/inventario/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert b.get("/api/v1/movimientos/export?format=csv").status_code == 200
    second = next(r for r in rows if r["sku"] == "SECOND")
    assert b.delete("/api/v1/inventario/" + second["id"]).status_code == 204
    assert b.get("/api/v1/inventario").json()["total"] == 1


def test_suspension_and_expiration(clients):
    owner, a, _ = clients
    c = owner.get("/api/v1/saas/companies").json()[0]
    c["active"] = False
    assert owner.put("/api/v1/saas/companies/" + c["id"], json=c).status_code == 200
    assert a.get("/api/v1/inventario").status_code == 403
    c.update(active=True, starts="2020-01-01", expires="2020-02-01")
    assert owner.put("/api/v1/saas/companies/" + c["id"], json=c).status_code == 200
    assert a.get("/api/v1/inventario").status_code == 403


def test_additive_migration_idempotent(clients):
    from backend.app.platform import migrate_catalog, PlatformSession, Company

    owner, _, _ = clients
    before = owner.get("/api/v1/inventario").json()["total"]
    migrate_catalog()
    migrate_catalog()
    assert owner.get("/api/v1/inventario").json()["total"] == before
    with PlatformSession() as db:
        assert db.get(Company, "alpha").name == "alpha"


@pytest.mark.skipif(
    not os.environ.get("TEST_MYSQL_URL"), reason="Requires isolated MySQL test runner"
)
def test_sqlite_copy_preserves_data_and_sources(clients, tmp_path):
    import hashlib
    import subprocess
    import sys
    from sqlalchemy import create_engine, select
    from backend.app.core.database import engine, Base
    from backend.app.core.tenancy import tenant_engine
    from backend.app.platform import Catalog, Company
    from backend.app.core.mysql_tenants import provision
    from backend.scripts.migrate_mysql import copy_tables

    sqlite = create_engine("sqlite:///" + str(tmp_path / "source.db"))
    copy_tables(engine, sqlite, Base.metadata)
    paths = [tmp_path / "source.db"]
    replacements = {}
    with engine.connect() as conn:
        for c in conn.execute(select(Company.__table__)).mappings():
            path = tmp_path / (c["id"] + ".db")
            paths.append(path)
            local = create_engine("sqlite:///" + str(path))
            copy_tables(tenant_engine(c["id"]), local, Base.metadata)
            replacements[c["id"]] = "sqlite:///" + str(path)

    def rewrite(name, rows):
        if name == "saas_companies":
            for r in rows:
                r["database_url"] = replacements[r["id"]]
        return rows

    copy_tables(engine, sqlite, Catalog.metadata, rewrite)
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    _, target = provision("migration-target")
    env = os.environ.copy()
    env["DATABASE_URL_OVERRIDE"] = target.url.render_as_string(hide_password=False)
    env["MYSQL_TENANT_PREFIX"] = os.environ["MYSQL_TENANT_PREFIX"] + "m_"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.scripts.migrate_mysql",
            "--source",
            str(tmp_path / "source.db"),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert before == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    with target.connect() as conn:
        assert len(list(conn.execute(select(Company.__table__)))) == 2
    again = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.scripts.migrate_mysql",
            "--source",
            str(tmp_path / "source.db"),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert again.returncode != 0  # refuses to overwrite populated destination
