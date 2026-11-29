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
    assert b.put("/api/v1/inventario/" + foreign, json={**product(), "version": 1}).status_code == 404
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
            json={
                "name": "Básico",
                "price_monthly_usd": 29,
                "users": 3,
                "products": 1,
                "warehouses": 1,
            },
        ).status_code
        == 200
    )
    try:
        assert a.post("/api/v1/inventario", json=product("EXCESS")).status_code == 409
    finally:
        assert (
            owner.put(
                "/api/v1/saas/plans/basic",
                json={
                    "name": "Básico",
                    "price_monthly_usd": 29,
                    "users": 3,
                    "products": 500,
                    "warehouses": 1,
                },
            ).status_code
            == 200
        )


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
    payload["version"] = item["version"]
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


def test_react_and_api_routes_stay_separate(clients):
    import re

    with TestClient(app) as anonymous:
        response = anonymous.get("/")
        assert (
            response.status_code == 200
            and "text/html" in response.headers["content-type"]
        )
        assets = re.findall(r'(?:src|href)="(/static/[^\"]+)"', response.text)
        assert assets
        for asset in assets:
            assert anonymous.get(asset).status_code == 200
        assert anonymous.get("/api/v1/nonexistent").status_code == 404
        assert anonymous.get("/static/nonexistent.js").status_code == 404
        assert anonymous.get("/inventario").status_code == 200
        assert (
            anonymous.get("/", cookies={"inventario_access": "invalid"}).status_code
            == 200
        )


def test_production_startup_does_not_migrate_or_seed(clients, monkeypatch):
    import asyncio
    import backend.app.main as main
    import backend.app.platform as platform
    from backend.app.core.database import Base

    def forbidden(*args, **kwargs):
        raise AssertionError("Production startup attempted to write schema or seed")

    monkeypatch.setattr(main.settings, "environment", "production")
    monkeypatch.setattr(main, "ensure_seed_data", forbidden)
    monkeypatch.setattr(platform, "migrate_catalog", forbidden)
    monkeypatch.setattr(Base.metadata, "create_all", forbidden)

    async def verify():
        async with main.lifespan(app):
            pass

    asyncio.run(verify())


def test_public_plans_match_authoritative_catalog(clients):
    with TestClient(app) as anon:
        res = anon.get("/api/v1/saas/public-plans", cookies={"inventario_access": "invalid"})
        assert res.status_code == 200, res.text
        catalog = {item["id"]: item for item in res.json()}
        assert {
            k: catalog["basic"][k]
            for k in ("id", "name", "price_monthly_usd", "compare_at_usd", "users", "products", "warehouses", "popular")
        } == {
            "id": "basic",
            "name": "Básico",
            "price_monthly_usd": 29,
            "compare_at_usd": 39,
            "users": 3,
            "products": 500,
            "warehouses": 1,
            "popular": True,
        }
        assert len(catalog["basic"]["benefits"]) >= 3
        assert {
            k: catalog["professional"][k]
            for k in ("id", "name", "price_monthly_usd", "users", "products", "warehouses")
        } == {
            "id": "professional",
            "name": "Profesional",
            "price_monthly_usd": 59,
            "users": 10,
            "products": 2000,
            "warehouses": 3,
        }
        assert {
            k: catalog["enterprise"][k]
            for k in ("id", "name", "price_monthly_usd", "users", "products", "warehouses")
        } == {
            "id": "enterprise",
            "name": "Empresarial",
            "price_monthly_usd": 200,
            "users": 50,
            "products": 15000,
            "warehouses": 10,
        }


def test_public_registration_end_to_end_and_isolation(clients):
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/saas/register",
            cookies={"inventario_access": "expired-or-forged-token"},
            json={
                "admin_full_name": "María Fernanda Gómez",
                "company_name": "Grupo Logístico Andes",
                "company_code": "andes-corp",
                "email": "mf.gomez@andescorp.com",
                "username": "mfgomez",
                "password": PASSWORD,
                "plan_id": "enterprise",
                "cycle": "monthly",
                "payment_method": "card_sim",
                "simulated_payment_confirmed": True,
                "accept_terms": True,
            },
        )
        assert res.status_code == 201, res.text
        body = res.json()
        assert body["company"]["id"] == "andes-corp"
        assert body["company"]["status"] == "active"
        assert body["company"]["active"] is True
        assert body["plan"]["price_monthly_usd"] == 200
        assert body["payment"]["mode"] == "simulated"
        assert body["payment"]["amount_usd"] == 200
        assert body["payment"]["real_charge_usd"] == 0
        assert body["admin"]["role"] == "Administrador"
        assert body["admin"]["login_identifier"] == "andes-corp/mfgomez"
        assert body["dashboard_route"] == "/empresa"

        login_res = client.post(
            "/api/v1/auth/login",
            json={"usuario": "andes-corp/mfgomez", "password": PASSWORD},
        )
        assert login_res.status_code == 200, login_res.text
        user_json = login_res.json()["user"]
        assert user_json["owner"] is False
        assert user_json["superAdmin"] is False
        assert user_json["rol"] == "Administrador"

        usage_res = client.get("/api/v1/saas/usage")
        assert usage_res.status_code == 200, usage_res.text
        usage = usage_res.json()
        assert usage["company"]["id"] == "andes-corp"
        assert usage["plan"]["price_monthly_usd"] == 200
        assert usage["limits"] == {"users": 50, "products": 15000, "warehouses": 10}
        assert usage["used"]["users"] == 1

        assert client.get("/api/v1/dashboard").status_code == 200
        assert client.get("/api/v1/inventario").json()["total"] == 0
        assert client.get("/api/v1/saas/companies").status_code == 403


def test_public_registration_security_and_validation(clients):
    base_payload = {
        "admin_full_name": "Carlos Ruiz",
        "company_name": "Empresa Segura",
        "company_code": "segura-test",
        "email": "carlos@segura.com",
        "username": "cruiz",
        "password": PASSWORD,
        "plan_id": "basic",
        "cycle": "monthly",
        "payment_method": "transfer_sim",
        "simulated_payment_confirmed": True,
        "accept_terms": True,
    }
    with TestClient(app) as anon:
        # Duplicate existing company
        dup = {**base_payload, "company_code": "andes-corp"}
        assert anon.post("/api/v1/saas/register", json=dup).status_code == 409

        # Reserved IDs cannot be registered
        for reserved in ("legacy", "admin", "owner"):
            assert (
                anon.post(
                    "/api/v1/saas/register",
                    json={**base_payload, "company_code": reserved},
                ).status_code
                == 409
            )

        # Price / superAdmin tampering must be rejected
        for extra in ({"price_monthly_usd": 0}, {"is_super_admin": True}, {"owner": True}):
            assert (
                anon.post(
                    "/api/v1/saas/register",
                    json={**base_payload, **extra},
                ).status_code
                == 422
            )

        # Unconfirmed simulated payment rejected
        assert (
            anon.post(
                "/api/v1/saas/register",
                json={**base_payload, "simulated_payment_confirmed": False},
            ).status_code
            == 422
        )

        # Short password rejected
        assert (
            anon.post(
                "/api/v1/saas/register",
                json={**base_payload, "password": "short"},
            ).status_code
            == 422
        )


def test_public_registration_rollback_on_provisioning_failure(clients, monkeypatch):
    from sqlalchemy import select
    from backend.app.core.database import Base
    from backend.app.platform import Company, PlatformSession, SubscriptionRevision

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated provisioning failure")

    with TestClient(app) as anon:
        monkeypatch.setattr(Base.metadata, "create_all", boom)
        res = anon.post(
            "/api/v1/saas/register",
            json={
                "admin_full_name": "Laura Vega",
                "company_name": "Fallida S.A.",
                "company_code": "fallida-sa",
                "email": "laura@fallida.com",
                "username": "lvega",
                "password": PASSWORD,
                "plan_id": "professional",
                "cycle": "monthly",
                "payment_method": "order_sim",
                "simulated_payment_confirmed": True,
                "accept_terms": True,
            },
        )
        assert res.status_code == 500

    with PlatformSession() as db:
        assert db.get(Company, "fallida-sa") is None
        revs = list(
            db.scalars(
                select(SubscriptionRevision).where(
                    SubscriptionRevision.company_id == "fallida-sa"
                )
            )
        )
        assert revs == []
    assert not (ROOT / "tenants" / "fallida-sa.db").exists()


def test_owner_dashboard_endpoints_mrr_plans_subscriptions_and_settings(clients):
    owner, _, _ = clients

    companies_res = owner.get("/api/v1/saas/companies")
    assert companies_res.status_code == 200, companies_res.text
    companies_list = companies_res.json()
    by_id = {c["id"]: c for c in companies_list}
    assert "andes-corp" in by_id
    assert by_id["andes-corp"]["admin_name"] == "María Fernanda Gómez"
    assert by_id["andes-corp"]["admin_email"] == "mf.gomez@andescorp.com"
    assert by_id["andes-corp"]["users_used"] == 1
    # Never expose private inventory items in company catalog summary
    assert "items" not in by_id["andes-corp"]

    stats_res = owner.get("/api/v1/saas/stats")
    assert stats_res.status_code == 200, stats_res.text
    stats = stats_res.json()
    assert stats["companies"] == len(companies_list)
    assert stats["arr_usd"] == stats["mrr_usd"] * 12
    assert len(stats["monthly_series"]) >= 1
    # Active subscriptions: beta (59) + andes-corp (200) -> 259 (alpha was expired by test_suspension_and_expiration)
    assert stats["mrr_usd"] == 259

    # Update professional plan and verify public-plans sync, then restore
    orig_plans = {p["id"]: p for p in owner.get("/api/v1/saas/plans").json()}
    pro_orig = orig_plans["professional"]
    assert (
        owner.put(
            "/api/v1/saas/plans/professional",
            json={
                "name": "Profesional",
                "price_monthly_usd": 69,
                "compare_at_usd": 89,
                "tagline": pro_orig["tagline"],
                "popular": False,
                "benefits": ["Beneficio de prueba 1", "Beneficio de prueba 2"],
                "users": 12,
                "products": 2500,
                "warehouses": 4,
            },
        ).status_code
        == 200
    )
    try:
        pub = {p["id"]: p for p in owner.get("/api/v1/saas/public-plans").json()}
        assert pub["professional"]["price_monthly_usd"] == 69
        assert pub["professional"]["users"] == 12
        assert pub["professional"]["benefits"] == [
            "Beneficio de prueba 1",
            "Beneficio de prueba 2",
        ]
    finally:
        assert (
            owner.put(
                "/api/v1/saas/plans/professional",
                json={
                    "name": pro_orig["name"],
                    "price_monthly_usd": pro_orig["price_monthly_usd"],
                    "compare_at_usd": pro_orig["compare_at_usd"],
                    "tagline": pro_orig["tagline"],
                    "popular": pro_orig["popular"],
                    "benefits": pro_orig["benefits"],
                    "users": pro_orig["users"],
                    "products": pro_orig["products"],
                    "warehouses": pro_orig["warehouses"],
                },
            ).status_code
            == 200
        )

    # Simulated renewal & subscriptions feed
    andes = by_id["andes-corp"]
    renew_res = owner.put(
        "/api/v1/saas/companies/andes-corp",
        json={
            "name": andes["name"],
            "active": True,
            "plan_id": "enterprise",
            "cycle": "monthly",
            "starts": andes["starts"],
            "expires": "2027-01-28",
            "status": "active",
            "event_type": "Renovación",
            "event_detail": "Renovación mensual simulada de prueba",
            "simulate_payment": True,
            "payment_method": "Simulación SaaS · Renovación test",
        },
    )
    assert renew_res.status_code == 200, renew_res.text
    subs_res = owner.get("/api/v1/saas/subscriptions")
    assert subs_res.status_code == 200, subs_res.text
    subs = subs_res.json()
    assert any(
        e["company_id"] == "andes-corp" and e["type"] == "Renovación"
        for e in subs["events"]
    )
    assert any(p["company_id"] == "andes-corp" for p in subs["payments"])

    # Security overview contains real recorded login & admin audit events and Phase 6 backup readiness
    sec_res = owner.get("/api/v1/saas/security")
    assert sec_res.status_code == 200, sec_res.text
    sec = sec_res.json()
    assert sec["runtime_status"]["backups_supported"] is True
    assert sec["backups"]["supported"] is True
    assert len(sec["access_logs"]) >= 1
    assert len(sec["audit_logs"]) >= 1

    # Settings persistence + allow_self_signup enforcement
    cfg_res = owner.get("/api/v1/saas/settings")
    assert cfg_res.status_code == 200, cfg_res.text
    cfg = cfg_res.json()
    assert cfg["allow_self_signup"] is True
    assert (
        owner.put(
            "/api/v1/saas/settings",
            json={**cfg, "allow_self_signup": False},
        ).status_code
        == 200
    )
    try:
        with TestClient(app) as anon:
            blocked = anon.post(
                "/api/v1/saas/register",
                json={
                    "admin_full_name": "Bloqueado Demo",
                    "company_name": "Bloqueada S.A.",
                    "company_code": "bloqueada-sa",
                    "email": "bloqueada@example.com",
                    "username": "buser",
                    "password": PASSWORD,
                    "plan_id": "basic",
                    "cycle": "monthly",
                    "payment_method": "card_sim",
                    "simulated_payment_confirmed": True,
                    "accept_terms": True,
                },
            )
            assert blocked.status_code == 403
    finally:
        assert owner.put("/api/v1/saas/settings", json=cfg).status_code == 200

    # Owner profile + secure password change
    prof_res = owner.put(
        "/api/v1/saas/owner/profile",
        json={"nombre": "Propietario Verificado", "email": "owner-verified@example.com"},
    )
    assert prof_res.status_code == 200, prof_res.text
    assert prof_res.json()["nombre"] == "Propietario Verificado"

    assert (
        owner.put(
            "/api/v1/saas/owner/password",
            json={
                "current_password": "wrong-password-123",
                "new_password": "NewOwnerPassword2026!",
            },
        ).status_code
        == 400
    )
    new_owner_pwd = "NewOwnerPassword2026!"
    assert (
        owner.put(
            "/api/v1/saas/owner/password",
            json={
                "current_password": os.environ["INITIAL_ADMIN_PASSWORD"],
                "new_password": new_owner_pwd,
            },
        ).status_code
        == 200
    )
    try:
        with TestClient(app) as verify_login:
            assert (
                verify_login.post(
                    "/api/v1/auth/login",
                    json={"usuario": "admin", "password": new_owner_pwd},
                ).status_code
                == 200
            )
    finally:
        assert (
            owner.put(
                "/api/v1/saas/owner/password",
                json={
                    "current_password": new_owner_pwd,
                    "new_password": os.environ["INITIAL_ADMIN_PASSWORD"],
                },
            ).status_code
            == 200
        )


def test_owner_permissions_and_tenant_inventory_privacy(clients):
    owner, _, b = clients
    # Tenant cannot call any owner console endpoint
    for path in (
        "/api/v1/saas/subscriptions",
        "/api/v1/saas/security",
        "/api/v1/saas/settings",
        "/api/v1/saas/owner/profile",
    ):
        assert b.get(path).status_code == 403
    assert (
        b.put(
            "/api/v1/saas/owner/password",
            json={"current_password": PASSWORD, "new_password": PASSWORD + "2"},
        ).status_code
        == 403
    )

    # Owner operates on legacy inventory only and cannot see tenant items even with forged X-Tenant-ID
    secret_sku = "SECRET-TENANT-SKU-999"
    created = b.post("/api/v1/inventario", json=product(secret_sku))
    assert created.status_code == 201, created.text
    owner_inv = owner.get("/api/v1/inventario", headers={"X-Tenant-ID": "beta"})
    assert owner_inv.status_code == 200
    assert all(item["sku"] != secret_sku for item in owner_inv.json()["items"])
    companies_text = owner.get("/api/v1/saas/companies").text
    assert secret_sku not in companies_text


def test_warehouses_persistence_limits_and_delete_protection(clients):
    owner, _, _ = clients
    for key, plan in [("p4basic", "basic"), ("p4pro", "professional")]:
        res = owner.post(
            "/api/v1/saas/companies",
            json={
                "id": key,
                "name": f"Warehouse Co {key}",
                "plan_id": plan,
                "admin": "manager",
                "email": f"manager+{key}@example.com",
                "password": PASSWORD,
            },
        )
        assert res.status_code == 201, res.text

    with TestClient(app) as c_basic, TestClient(app) as c_pro:
        assert (
            c_basic.post(
                "/api/v1/auth/login",
                json={"usuario": "p4basic/manager", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert (
            c_pro.post(
                "/api/v1/auth/login",
                json={"usuario": "p4pro/manager", "password": PASSWORD},
            ).status_code
            == 200
        )

        # Basic plan allows 1 warehouse (seeded on provision) and blocks creating a 2nd
        whs_basic = c_basic.get("/api/v1/almacenes")
        assert whs_basic.status_code == 200, whs_basic.text
        assert len(whs_basic.json()) == 1
        over_basic = c_basic.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-02",
                "nombre": "Sede Extra",
                "ubicacionClave": "Almacén 2",
                "direccion": "Av. Secundaria 200",
                "responsable": "Encargado 2",
                "capacidad": 200,
                "estado": "Operativo",
            },
        )
        assert over_basic.status_code == 409, over_basic.text

        # Professional plan allows up to 3 persistent warehouses
        whs_pro = c_pro.get("/api/v1/almacenes")
        assert whs_pro.status_code == 200
        wh1 = whs_pro.json()[0]
        upd_wh1 = c_pro.put(
            f"/api/v1/almacenes/{wh1['id']}",
            json={
                "codigo": wh1["codigo"],
                "nombre": "Almacén Central Andino",
                "ubicacionClave": wh1["ubicacionClave"],
                "direccion": "Calle Logística 101",
                "responsable": "Jefe Central",
                "capacidad": 500,
                "estado": "Operativo",
            },
        )
        assert upd_wh1.status_code == 200, upd_wh1.text
        assert upd_wh1.json()["nombre"] == "Almacén Central Andino"

        wh2_res = c_pro.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-02",
                "nombre": "Bodega Norte",
                "ubicacionClave": "Almacén 2",
                "direccion": "Zona Industrial Norte",
                "responsable": "Coordinador Norte",
                "capacidad": 250,
                "estado": "Operativo",
            },
        )
        assert wh2_res.status_code == 201, wh2_res.text
        wh2 = wh2_res.json()

        wh3_res = c_pro.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-03",
                "nombre": "Bodega Sur",
                "ubicacionClave": "Almacén 3",
                "direccion": "Parque Sur 45",
                "responsable": "Coordinador Sur",
                "capacidad": 250,
                "estado": "Alta ocupación",
            },
        )
        assert wh3_res.status_code == 201, wh3_res.text

        wh4_res = c_pro.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-04",
                "nombre": "Cuarta Bodega",
                "ubicacionClave": "Almacén 4",
                "direccion": "No permitida",
                "responsable": "N/A",
                "capacidad": 100,
                "estado": "Operativo",
            },
        )
        assert wh4_res.status_code == 409, wh4_res.text

        # Assign product to Almacén 2 -> delete must be blocked with 409
        prod_res = c_pro.post("/api/v1/inventario", json=product("WH-LOCK-01", "Almacén 2"))
        assert prod_res.status_code == 201, prod_res.text
        prod_id = prod_res.json()["id"]

        dash = c_pro.get("/api/v1/dashboard")
        assert dash.status_code == 200, dash.text
        dash_body = dash.json()
        assert any(
            loc["ubicacion"] == "Almacén 2" and loc["total"] == 1
            for loc in dash_body["inventarioPorUbicacion"]
        )
        assert len(dash_body["tendenciaMensual"]) >= 1

        blocked_del = c_pro.delete(f"/api/v1/almacenes/{wh2['id']}")
        assert blocked_del.status_code == 409, blocked_del.text

        # Reassign product out of Almacén 2 -> deletion now succeeds
        move_res = c_pro.put(
            f"/api/v1/inventario/{prod_id}",
            json={**product("WH-LOCK-01", "Almacén 1"), "version": 1},
        )
        assert move_res.status_code == 200, move_res.text
        ok_del = c_pro.delete(f"/api/v1/almacenes/{wh2['id']}")
        assert ok_del.status_code == 204, ok_del.text


def test_plan_capabilities_reports_and_worker_roles_enforced_by_backend(clients):
    owner, _, b = clients
    res = owner.post(
        "/api/v1/saas/companies",
        json={
            "id": "p4role",
            "name": "Roles & Capabilities Co",
            "plan_id": "basic",
            "admin": "adminco",
            "email": "admin+p4role@example.com",
            "password": PASSWORD,
        },
    )
    assert res.status_code == 201, res.text

    with TestClient(app) as c_admin:
        assert (
            c_admin.post(
                "/api/v1/auth/login",
                json={"usuario": "p4role/adminco", "password": PASSWORD},
            ).status_code
            == 200
        )
        usage = c_admin.get("/api/v1/saas/usage")
        assert usage.status_code == 200
        caps = usage.json()["capabilities"]
        assert caps["csv_export"] is True
        assert caps["pdf_reports"] is False
        assert caps["advanced_stats"] is False

        # Basic plan allows CSV and rejects PDF reports/exports on server
        assert (
            c_admin.post("/api/v1/inventario", json=product("ROLE-SKU-01")).status_code == 201
        )
        csv_inv = c_admin.get("/api/v1/reportes/inventario/csv")
        assert csv_inv.status_code == 200, csv_inv.text
        assert "ROLE-SKU-01" in csv_inv.text
        assert c_admin.get("/api/v1/movimientos/export?format=csv").status_code == 200
        assert c_admin.get("/api/v1/reportes/inventario/pdf").status_code == 403
        assert c_admin.get("/api/v1/reportes/movimientos/pdf").status_code == 403
        assert c_admin.get("/api/v1/movimientos/export?format=pdf").status_code == 403

        # Consulta role cannot receive configuracion module
        bad_consulta = c_admin.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Consulta Invalida",
                "email": "badc@example.com",
                "usuario": "badconsulta",
                "password": PASSWORD,
                "rol": "Consulta",
                "modulos": ["dashboard", "configuracion"],
            },
        )
        assert bad_consulta.status_code == 422, bad_consulta.text

        # User #2 (Consulta) and #3 (Operador) succeed; #4 exceeds basic user limit (3)
        c_user = c_admin.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Lector Consulta",
                "email": "consulta@example.com",
                "usuario": "consulta1",
                "password": PASSWORD,
                "rol": "Consulta",
                "modulos": ["dashboard", "inventario", "reportes"],
            },
        )
        assert c_user.status_code == 201, c_user.text

        op_user = c_admin.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Operador Bodega",
                "email": "operador@example.com",
                "usuario": "op1",
                "password": PASSWORD,
                "rol": "Operador",
                "modulos": ["dashboard", "inventario", "movimientos"],
            },
        )
        assert op_user.status_code == 201, op_user.text

        over_user = c_admin.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Cuarto Usuario",
                "email": "cuarto@example.com",
                "usuario": "user4",
                "password": PASSWORD,
                "rol": "Operador",
                "modulos": ["dashboard", "inventario"],
            },
        )
        assert over_user.status_code == 409, over_user.text

    # Worker login as Consulta: read allowed, mutations and admin endpoints blocked
    with TestClient(app) as c_consulta:
        assert (
            c_consulta.post(
                "/api/v1/auth/login",
                json={"usuario": "p4role/consulta1", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert c_consulta.get("/api/v1/inventario").status_code == 200
        assert (
            c_consulta.post("/api/v1/inventario", json=product("NO-WRITE-01")).status_code
            == 403
        )
        assert c_consulta.get("/api/v1/usuarios").status_code == 403
        assert c_consulta.get("/api/v1/movimientos").status_code == 403

    # Worker login as Operador: creates item, leaves responsible audit log, cannot manage users or subscription
    with TestClient(app) as c_op:
        assert (
            c_op.post(
                "/api/v1/auth/login",
                json={"usuario": "p4role/op1", "password": PASSWORD},
            ).status_code
            == 200
        )
        created_by_op = c_op.post("/api/v1/inventario", json=product("OP-SKU-01"))
        assert created_by_op.status_code == 201, created_by_op.text
        movs = c_op.get("/api/v1/movimientos")
        assert movs.status_code == 200
        assert any(
            m["elemento"] == "OP-SKU-01" and ("operador" in m["usuario"].lower() or "op1" in m["usuario"].lower())
            for m in movs.json()["items"]
        )
        assert c_op.get("/api/v1/usuarios").status_code == 403
        assert (
            c_op.post(
                "/api/v1/saas/subscription/renew",
                json={"payment_method": "card_sim", "simulated_payment_confirmed": True},
            ).status_code
            == 403
        )

    # Cross-tenant isolation: beta cannot see p4role items
    beta_inv = b.get("/api/v1/inventario", headers={"X-Tenant-ID": "p4role"})
    assert beta_inv.status_code == 200
    assert all(i["sku"] not in {"ROLE-SKU-01", "OP-SKU-01"} for i in beta_inv.json()["items"])


def test_tenant_self_service_renewal_and_plan_upgrade_preserves_data(clients):
    owner, _, _ = clients
    res = owner.post(
        "/api/v1/saas/companies",
        json={
            "id": "p4sub",
            "name": "Upgrade Journey Co",
            "plan_id": "basic",
            "admin": "subadmin",
            "email": "sub@example.com",
            "password": PASSWORD,
        },
    )
    assert res.status_code == 201, res.text

    with TestClient(app) as c_sub:
        assert (
            c_sub.post(
                "/api/v1/auth/login",
                json={"usuario": "p4sub/subadmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert (
            c_sub.post("/api/v1/inventario", json=product("SUB-KEEP-01")).status_code == 201
        )
        for idx in (1, 2):
            assert (
                c_sub.post(
                    "/api/v1/usuarios",
                    json={
                        "nombre": f"Worker {idx}",
                        "email": f"w{idx}@example.com",
                        "usuario": f"worker{idx}",
                        "password": PASSWORD,
                        "rol": "Operador",
                        "modulos": ["dashboard", "inventario"],
                    },
                ).status_code
                == 201
            )

        # Simulated renewal extends validity without real payment
        before_exp = c_sub.get("/api/v1/saas/usage").json()["company"]["expires"]
        renew_res = c_sub.post(
            "/api/v1/saas/subscription/renew",
            json={"payment_method": "card_sim", "simulated_payment_confirmed": True},
        )
        assert renew_res.status_code == 200, renew_res.text
        renew_body = renew_res.json()
        assert renew_body["company"]["expires"] > before_exp
        assert renew_body["payment"]["real_charge_usd"] == 0

        # Self-service simulated upgrade to Professional unlocks PDF, extra users & warehouses while preserving data
        up_pro = c_sub.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "professional",
                "payment_method": "transfer_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert up_pro.status_code == 200, up_pro.text
        assert up_pro.json()["dashboard_route"] == "/app"
        assert up_pro.json()["capabilities"]["pdf_reports"] is True

        inv = c_sub.get("/api/v1/inventario").json()
        assert inv["total"] == 1 and inv["items"][0]["sku"] == "SUB-KEEP-01"
        assert c_sub.get("/api/v1/reportes/inventario/pdf").status_code == 200

        # Now user #4 and warehouse #2 succeed
        assert (
            c_sub.post(
                "/api/v1/usuarios",
                json={
                    "nombre": "Worker 3",
                    "email": "w3@example.com",
                    "usuario": "worker3",
                    "password": PASSWORD,
                    "rol": "Operador",
                    "modulos": ["dashboard", "inventario"],
                },
            ).status_code
            == 201
        )
        assert (
            c_sub.post(
                "/api/v1/almacenes",
                json={
                    "codigo": "ALM-02",
                    "nombre": "Sede 2",
                    "ubicacionClave": "Almacén 2",
                    "direccion": "Av. 2",
                    "responsable": "Encargado 2",
                    "capacidad": 300,
                    "estado": "Operativo",
                },
            ).status_code
            == 201
        )

        # Downgrade to basic must be rejected cleanly with 409 because 4 users / 2 warehouses exceed basic limits
        down_basic = c_sub.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "basic",
                "payment_method": "card_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert down_basic.status_code == 409, down_basic.text

        # Upgrade to enterprise preserves all data and returns /empresa route
        up_ent = c_sub.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "enterprise",
                "payment_method": "order_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert up_ent.status_code == 200, up_ent.text
        assert up_ent.json()["dashboard_route"] == "/empresa"
        inv_ent = c_sub.get("/api/v1/inventario").json()
        assert inv_ent["total"] == 1 and inv_ent["items"][0]["sku"] == "SUB-KEEP-01"


def test_enterprise_bulk_csv_import_validation_atomicity_and_permissions(clients):
    owner, a, b = clients
    res = owner.post(
        "/api/v1/saas/companies",
        json={
            "id": "entco",
            "name": "Enterprise Bulk Corp",
            "plan_id": "enterprise",
            "admin": "entadmin",
            "email": "entadmin@example.com",
            "password": PASSWORD,
        },
    )
    assert res.status_code == 201, res.text

    # Basic & Professional tenants must receive 403 on all Enterprise-exclusive endpoints
    sample_csv = ("file", ("import.csv", b"sku,categoria\nSKU-X,laptops\n", "text/csv"))
    for non_ent in (a, b):
        assert non_ent.get("/api/v1/inventario/importacion/plantilla").status_code == 403
        assert non_ent.post("/api/v1/inventario/importacion/validar", files=[sample_csv]).status_code == 403
        assert non_ent.post("/api/v1/inventario/importacion/confirmar", files=[sample_csv]).status_code == 403
        assert non_ent.get("/api/v1/empresa/analitica").status_code == 403
        assert non_ent.get("/api/v1/empresa/reportes/comparativa?period=30d").status_code == 403
        assert non_ent.get("/api/v1/empresa/reportes/ejecutivo/csv").status_code == 403
        assert non_ent.get("/api/v1/empresa/reportes/ejecutivo/pdf").status_code == 403
        assert non_ent.get("/api/v1/empresa/alertas").status_code == 403
        assert non_ent.get("/api/v1/saas/enterprise/security").status_code == 403

    with TestClient(app) as c_ent:
        assert (
            c_ent.post(
                "/api/v1/auth/login",
                json={"usuario": "entco/entadmin", "password": PASSWORD},
            ).status_code
            == 200
        )

        # Enterprise admin downloads official CSV template
        tpl = c_ent.get("/api/v1/inventario/importacion/plantilla")
        assert tpl.status_code == 200, tpl.text
        assert "sku,qr,categoria" in tpl.text

        # Seed existing product and create Consulta worker
        assert c_ent.post("/api/v1/inventario", json=product("EXIST-01")).status_code == 201
        assert (
            c_ent.post(
                "/api/v1/usuarios",
                json={
                    "nombre": "Consulta Ent",
                    "email": "ce@example.com",
                    "usuario": "entconsulta",
                    "password": PASSWORD,
                    "rol": "Consulta",
                    "modulos": ["dashboard", "inventario", "reportes"],
                },
            ).status_code
            == 201
        )

        # Mixed CSV (1 valid row + duplicate DB SKU + duplicate in-file + unknown category + negative price)
        bad_csv = (
            "sku,qr,categoria,marca,descripcion,numero_serial,ubicacion,estado,precio\n"
            "BULK-GOOD-01,QR-BG-1,laptops,Lenovo,ThinkPad,,Almacén 1,Disponible,2500\n"
            "EXIST-01,QR-EX-1,laptops,HP,Duplicado DB,,Almacén 1,Disponible,1200\n"
            "BULK-DUP-02,QR-BD-2,cat_desconocida,Dell,Invalida,,Almacén 1,Disponible,-50\n"
            "BULK-DUP-02,QR-BD-2,laptops,Dell,Dup interno,,Sede Inexistente,Disponible,100\n"
        ).encode("utf-8")

        val_bad = c_ent.post(
            "/api/v1/inventario/importacion/validar",
            files={"file": ("bad.csv", bad_csv, "text/csv")},
        )
        assert val_bad.status_code == 200, val_bad.text
        vb = val_bad.json()
        assert vb["total_rows"] == 4
        assert vb["valid_count"] == 1
        assert vb["duplicate_count"] >= 2
        assert vb["error_count"] >= 3
        assert vb["can_commit"] is False

        # Atomic rejection: zero rows inserted when errors/duplicates exist
        commit_bad = c_ent.post(
            "/api/v1/inventario/importacion/confirmar",
            files={"file": ("bad.csv", bad_csv, "text/csv")},
        )
        assert commit_bad.status_code in (409, 422), commit_bad.text
        assert c_ent.get("/api/v1/inventario").json()["total"] == 1

        # Clean valid 3-row CSV commits atomically
        good_csv = (
            "sku,qr,categoria,marca,descripcion,numero_serial,ubicacion,estado,precio,proveedor,fecha_compra\n"
            "BULK-101,,laptops,Lenovo,T14,SN-B-101,Almacén 1,Disponible,4200.50,Mayorista,2026-11-01\n"
            "BULK-102,QR-B-102,Monitores,Dell,U2723QE,,Almacén 1,Alquiler,1800,Mayorista,2026-11-02\n"
            "BULK-103,,tablets,Apple,iPad Pro,SN-B-103,Taller,Diagnóstico,3500,Distribuidor,2026-11-03\n"
        ).encode("utf-8")

        val_ok = c_ent.post(
            "/api/v1/inventario/importacion/validar",
            files={"file": ("ok.csv", good_csv, "text/csv")},
        )
        assert val_ok.status_code == 200, val_ok.text
        assert val_ok.json()["can_commit"] is True
        assert val_ok.json()["valid_count"] == 3

        commit_ok = c_ent.post(
            "/api/v1/inventario/importacion/confirmar",
            files={"file": ("ok.csv", good_csv, "text/csv")},
        )
        assert commit_ok.status_code == 201, commit_ok.text
        assert commit_ok.json()["imported"] == 3
        assert c_ent.get("/api/v1/inventario").json()["total"] == 4

        # Re-committing same CSV must be rejected with 409 duplicates
        recommit = c_ent.post(
            "/api/v1/inventario/importacion/confirmar",
            files={"file": ("ok.csv", good_csv, "text/csv")},
        )
        assert recommit.status_code == 409, recommit.text
        assert c_ent.get("/api/v1/inventario").json()["total"] == 4

    # Consulta worker is blocked from bulk import mutations
    with TestClient(app) as c_cons:
        assert (
            c_cons.post(
                "/api/v1/auth/login",
                json={"usuario": "entco/entconsulta", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert c_cons.get("/api/v1/inventario/importacion/plantilla").status_code == 403
        assert (
            c_cons.post(
                "/api/v1/inventario/importacion/confirmar",
                files={"file": ("x.csv", b"sku,categoria\nZ-1,laptops\n", "text/csv")},
            ).status_code
            == 403
        )


def test_enterprise_analytics_reports_alerts_and_security_isolation(clients):
    owner, _, _ = clients
    res = owner.post(
        "/api/v1/saas/companies",
        json={
            "id": "entsec",
            "name": "Enterprise Analytics & Security",
            "plan_id": "enterprise",
            "admin": "secadmin",
            "email": "secadmin@example.com",
            "password": PASSWORD,
        },
    )
    assert res.status_code == 201, res.text

    with TestClient(app) as c_sec:
        assert (
            c_sec.post(
                "/api/v1/auth/login",
                json={"usuario": "entsec/secadmin", "password": PASSWORD},
            ).status_code
            == 200
        )

        # Enterprise plan allows creating up to 10 warehouses (create #2..#4)
        for idx in (2, 3, 4):
            wres = c_sec.post(
                "/api/v1/almacenes",
                json={
                    "codigo": f"ENT-0{idx}",
                    "nombre": f"Sede Regional {idx}",
                    "ubicacionClave": f"Almacén {idx}",
                    "direccion": f"Parque Industrial {idx}",
                    "responsable": f"Gerente {idx}",
                    "capacidad": 500,
                    "estado": "Operativo",
                    "region": f"Zona {idx}",
                },
            )
            assert wres.status_code == 201, wres.text

        # Seed priced & incident assets
        assert (
            c_sec.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "laptops",
                    "sku": "ENT-LAP-01",
                    "qr": "QR-ENT-01",
                    "marca": "Apple",
                    "descripcion": "MacBook Pro",
                    "precio": 2500,
                    "ubicacion": "Almacén 2",
                    "estado": "Reemplazo requerido",
                },
            ).status_code
            == 201
        )
        assert (
            c_sec.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "monitores",
                    "sku": "ENT-MON-01",
                    "qr": "QR-ENT-02",
                    "marca": "Dell",
                    "descripcion": "Monitor 4K",
                    "precio": 1500,
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                },
            ).status_code
            == 201
        )

        # Enterprise analytics returns real SQL-computed metrics
        ana = c_sec.get("/api/v1/empresa/analitica")
        assert ana.status_code == 200, ana.text
        ana_body = ana.json()
        assert ana_body["total_assets"] == 2
        assert ana_body["available_assets"] == 1
        assert ana_body["incident_assets"] == 1
        assert ana_body["availability_pct"] == 50
        assert ana_body["total_valuation_pen"] == 4000.0
        assert len(ana_body["by_warehouse"]) == 4
        assert ana_body["has_history"] is True
        assert ana_body["top_assets"][0]["sku"] == "ENT-LAP-01"

        # Executive reports (period comparison, CSV, PDF)
        comp = c_sec.get("/api/v1/empresa/reportes/comparativa?period=30d")
        assert comp.status_code == 200, comp.text
        assert comp.json()["assets_added_current"] == 2
        assert comp.json()["movements_current"] >= 1

        exec_csv = c_sec.get("/api/v1/empresa/reportes/ejecutivo/csv")
        assert exec_csv.status_code == 200
        assert "4000.00" in exec_csv.text

        exec_pdf = c_sec.get("/api/v1/empresa/reportes/ejecutivo/pdf")
        assert exec_pdf.status_code == 200
        assert exec_pdf.content.startswith(b"%PDF")

        # Persistent alerts center
        al_res = c_sec.get("/api/v1/empresa/alertas")
        assert al_res.status_code == 200, al_res.text
        alerts = al_res.json()
        rep_alert = next(i for i in alerts["items"] if i["id"] == "rep-required")
        assert rep_alert["is_read"] is False
        before_unread = alerts["unread_count"]
        assert before_unread >= 1

        mark_res = c_sec.post(
            "/api/v1/empresa/alertas/rep-required/estado",
            json={"is_read": True},
        )
        assert mark_res.status_code == 200, mark_res.text
        assert mark_res.json()["is_read"] is True

        al_after = c_sec.get("/api/v1/empresa/alertas").json()
        rep_after = next(i for i in al_after["items"] if i["id"] == "rep-required")
        assert rep_after["is_read"] is True
        assert al_after["unread_count"] == before_unread - 1

        # Subscription renewal + real payment history
        renew_res = c_sec.post(
            "/api/v1/saas/subscription/renew",
            json={"payment_method": "transfer_sim", "simulated_payment_confirmed": True},
        )
        assert renew_res.status_code == 200
        hist_res = c_sec.get("/api/v1/saas/subscription/history")
        assert hist_res.status_code == 200
        hist = hist_res.json()
        assert len(hist) >= 2
        assert hist[0]["event_type"] == "Renovación"
        assert hist[0]["amount_usd"] == 200
        assert hist[0]["payment_reference"].startswith("SIM-")

        # Enterprise security: isolated to entsec, real Phase 6 tenant backup overview
        sec_res = c_sec.get("/api/v1/saas/enterprise/security")
        assert sec_res.status_code == 200, sec_res.text
        sec_body = sec_res.json()
        assert sec_body["company_id"] == "entsec"
        assert sec_body["backups"]["supported_in_plan"] is True
        assert sec_body["backups"]["status"] in ("no_backups", "active")
        assert any(ev["actor"] == "secadmin" for ev in sec_body["access_events"])
        sec_text = sec_res.text
        for other_id in ("alpha", "beta", "entco", "PLATAFORMA"):
            assert other_id not in sec_text

        # Non-admin worker on entsec cannot call admin-only security or subscription history
        assert (
            c_sec.post(
                "/api/v1/usuarios",
                json={
                    "nombre": "Op Sec",
                    "email": "opsec@example.com",
                    "usuario": "opsec",
                    "password": PASSWORD,
                    "rol": "Operador",
                    "modulos": ["dashboard", "inventario", "movimientos", "reportes"],
                },
            ).status_code
            == 201
        )

    with TestClient(app) as c_opsec:
        assert (
            c_opsec.post(
                "/api/v1/auth/login",
                json={"usuario": "entsec/opsec", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert c_opsec.get("/api/v1/saas/enterprise/security").status_code == 403
        assert c_opsec.get("/api/v1/saas/subscription/history").status_code == 403


def test_qa02_authoritative_sku_qr_generation_across_pages_and_concurrency(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa2co",
                "name": "QA2 Paginación SAC",
                "plan_id": "professional",
                "admin": "qa2admin",
                "email": "qa2@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa2co/qa2admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        for idx in range(1, 13):
            res = c.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "laptops",
                    "sku": "",
                    "qr": "",
                    "autoGenerarIdentificadores": True,
                    "marca": "Dell",
                    "descripcion": f"Equipo {idx}",
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                    "precio": 1500,
                },
            )
            assert res.status_code == 201, res.text
            assert res.json()["sku"] == f"LAP-{idx:04d}"

        page1 = c.get("/api/v1/inventario?page=1&page_size=10").json()
        assert page1["total"] == 12
        assert page1["pages"] == 2
        assert len(page1["items"]) == 10

        next_id = c.get("/api/v1/inventario/siguiente-identificador?categoria_id=laptops")
        assert next_id.status_code == 200, next_id.text
        assert next_id.json()["sku"] == "LAP-0013"
        assert next_id.json()["qr"] == "QR-LAP-0013"

        # Submitting with stale preview LAP-0001 + autoGenerarIdentificadores=True never collides with 409
        stale_res = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "LAP-0001",
                "qr": "QR-LAP-0001",
                "autoGenerarIdentificadores": True,
                "marca": "Lenovo",
                "descripcion": "Desde otra pestaña con vista previa desactualizada",
                "numeroSerial": "SN-QA02-UNIQUE-1",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 2200,
            },
        )
        assert stale_res.status_code == 201, stale_res.text
        assert stale_res.json()["sku"] == "LAP-0013"
        assert stale_res.json()["qr"] == "QR-LAP-0013"

        # Duplicate serial still returns 409 explicitly
        dup_serial_res = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "",
                "qr": "",
                "autoGenerarIdentificadores": True,
                "marca": "Lenovo",
                "descripcion": "Serial duplicado",
                "numeroSerial": "SN-QA02-UNIQUE-1",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 2200,
            },
        )
        assert dup_serial_res.status_code == 409

        # Explicit non-auto duplicate SKU still returns 409
        assert (
            c.post("/api/v1/inventario", json=product("EXPLICIT-01")).status_code == 201
        )
        assert (
            c.post("/api/v1/inventario", json=product("EXPLICIT-01")).status_code == 409
        )


def test_qa03_subscription_payment_method_contract_and_downgrade_guard(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa3co",
                "name": "QA3 Suscripciones SAC",
                "plan_id": "basic",
                "admin": "qa3admin",
                "email": "qa3@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa3co/qa3admin", "password": PASSWORD},
            ).status_code
            == 200
        )

        # Reject invalid display label (regression check against old 422 bug)
        bad_renew = c.post(
            "/api/v1/saas/subscription/renew",
            json={
                "payment_method": "Tarjeta corporativa simulada (sin cobro real)",
                "simulated_payment_confirmed": True,
            },
        )
        assert bad_renew.status_code == 422

        # All 3 simulated payment literals succeed
        for method in ("card_sim", "transfer_sim", "order_sim"):
            ok_renew = c.post(
                "/api/v1/saas/subscription/renew",
                json={"payment_method": method, "simulated_payment_confirmed": True},
            )
            assert ok_renew.status_code == 200, ok_renew.text

        # Upgrade basic -> enterprise redirects to /empresa
        up_ent = c.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "enterprise",
                "payment_method": "order_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert up_ent.status_code == 200, up_ent.text
        assert up_ent.json()["dashboard_route"] == "/empresa"
        assert up_ent.json()["company"]["plan_id"] == "enterprise"

        # Add a 2nd warehouse so downgrading to basic (limit 1) is blocked cleanly with 409
        wh2 = c.post(
            "/api/v1/almacenes",
            json={
                "nombre": "Sede Sur",
                "codigo": "ALM-SUR",
                "ubicacionClave": "Sede Sur",
                "direccion": "Av Sur 200",
                "responsable": "Luis",
                "capacidad": 400,
                "estado": "Operativo",
                "region": "Sur",
            },
        )
        assert wh2.status_code == 201, wh2.text

        blocked = c.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "basic",
                "payment_method": "card_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert blocked.status_code == 409

        # Downgrade enterprise -> professional (limit 3) succeeds and routes back to /app
        down_pro = c.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "professional",
                "payment_method": "transfer_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert down_pro.status_code == 200, down_pro.text
        assert down_pro.json()["dashboard_route"] == "/app"
        assert down_pro.json()["company"]["plan_id"] == "professional"


def test_qa04_historical_mrr_and_enterprise_valuation_do_not_rewrite_past(clients):
    from datetime import date, datetime, timedelta
    from sqlalchemy import update as sa_update
    from backend.app.core.tenancy import tenant_engine
    from backend.app.models import AuditLog, InventoryAsset, InventoryValuationEvent
    from backend.app.platform import MONTH_ABBR_ES, Company, PlatformSession, SubscriptionRevision

    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa4co",
                "name": "QA4 Analítica SAC",
                "plan_id": "basic",
                "admin": "qa4admin",
                "email": "qa4@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    first_this = date.today().replace(day=1)
    last_prev = first_this - timedelta(days=1)
    mid_prev = last_prev.replace(day=min(15, last_prev.day))
    prev_dt = datetime(mid_prev.year, mid_prev.month, mid_prev.day, 12, 0, 0)
    prev_label = f"{MONTH_ABBR_ES[mid_prev.month]} {mid_prev.year}"
    two_prev = (last_prev.replace(day=1) - timedelta(days=1))
    two_prev_dt = datetime(two_prev.year, two_prev.month, min(15, two_prev.day), 12, 0, 0)
    two_prev_label = f"{MONTH_ABBR_ES[two_prev.month]} {two_prev.year}"

    with PlatformSession() as pdb:
        pdb.execute(
            sa_update(Company)
            .where(Company.id == "qa4co")
            .values(created_at=prev_dt, starts=mid_prev)
        )
        pdb.execute(
            sa_update(SubscriptionRevision)
            .where(SubscriptionRevision.company_id == "qa4co")
            .values(created_at=prev_dt, starts=mid_prev)
        )
        pdb.commit()

    before_stats = owner.get("/api/v1/saas/stats").json()["monthly_series"]
    prev_mrr_before = next(p["mrr_usd"] for p in before_stats if p["month"] == prev_label)

    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa4co/qa4admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        # Upgrade qa4co today from basic ($29) -> enterprise ($200)
        up = c.post(
            "/api/v1/saas/subscription/change-plan",
            json={
                "plan_id": "enterprise",
                "payment_method": "card_sim",
                "simulated_payment_confirmed": True,
            },
        )
        assert up.status_code == 200, up.text

        after_stats = owner.get("/api/v1/saas/stats").json()["monthly_series"]
        prev_mrr_after = next(p["mrr_usd"] for p in after_stats if p["month"] == prev_label)
        assert prev_mrr_after == prev_mrr_before

        # Seed asset with historical price 1250 in prev_month, plus an AuditLog only month in two_prev
        created = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "",
                "qr": "",
                "autoGenerarIdentificadores": True,
                "marca": "Apple",
                "descripcion": "MacBook Pro Histórico",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 1250,
            },
        )
        assert created.status_code == 201, created.text
        asset = created.json()

        with tenant_engine("qa4co").begin() as conn:
            conn.execute(
                sa_update(InventoryAsset)
                .where(InventoryAsset.id == asset["id"])
                .values(created_at=prev_dt)
            )
            conn.execute(
                sa_update(AuditLog)
                .where(AuditLog.element == asset["sku"])
                .values(occurred_at=prev_dt)
            )
            conn.execute(
                sa_update(InventoryValuationEvent)
                .where(InventoryValuationEvent.asset_id == asset["id"])
                .values(occurred_at=prev_dt)
            )
            conn.execute(
                AuditLog.__table__.insert().values(
                    id="audit-only-two-prev",
                    occurred_at=two_prev_dt,
                    user_id=None,
                    username="qa4admin",
                    module="Sistema",
                    action="Configuración",
                    element="QA4",
                    detail="Evento previo sin datos de inventario",
                    ip_address="",
                    device="",
                )
            )

        an_before = c.get("/api/v1/empresa/analitica?months=6").json()
        prev_point_before = next(
            p for p in an_before["monthly_evolution"] if p["month"] == prev_label
        )
        two_prev_point = next(
            p for p in an_before["monthly_evolution"] if p["month"] == two_prev_label
        )
        assert prev_point_before["cumulative_value_pen"] == 1250.0
        # Month with no valuation events must report None rather than reconstructing from current price
        assert two_prev_point["cumulative_value_pen"] is None
        assert two_prev_point["availability_pct"] is None

        # Edit asset price today to 4900 -> past month and prior comparativa must remain 1250.0
        ed = c.put(
            f"/api/v1/inventario/{asset['id']}",
            json={**asset, "precio": 4900},
        )
        assert ed.status_code == 200, ed.text

        an_after = c.get("/api/v1/empresa/analitica?months=6").json()
        prev_point_after = next(
            p for p in an_after["monthly_evolution"] if p["month"] == prev_label
        )
        assert prev_point_after["cumulative_value_pen"] == 1250.0

        comp = c.get("/api/v1/empresa/reportes/comparativa?period=30d").json()
        # Even if asset is in current vs previous window depending on calendar day, total current valuation is 4900
        assert an_after["total_valuation_pen"] == 4900.0
        assert comp["assets_added_current"] + comp["assets_added_previous"] == 1
        assert comp["value_added_current"] + comp["value_added_previous"] == 1250.0


def test_qa05_plan_catalog_sync_and_official_restore(clients):
    owner, a, _ = clients
    assert (
        owner.put(
            "/api/v1/saas/plans/enterprise",
            json={
                "name": "Empresarial",
                "price_monthly_usd": 217,
                "compare_at_usd": 300,
                "tagline": "Ajustado temporalmente",
                "popular": False,
                "benefits": ["Hasta 50 usuarios", "Hasta 14,000 productos", "Hasta 9 almacenes"],
                "users": 50,
                "products": 14000,
                "warehouses": 9,
            },
        ).status_code
        == 200
    )
    pub = owner.get("/api/v1/saas/public-plans")
    assert pub.status_code == 200
    ent_pub = next(p for p in pub.json() if p["id"] == "enterprise")
    assert ent_pub["price_monthly_usd"] == 217
    assert ent_pub["products"] == 14000
    assert ent_pub["warehouses"] == 9

    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa5co",
                "name": "QA5 Sync SAC",
                "plan_id": "enterprise",
                "admin": "qa5admin",
                "email": "qa5@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa5co/qa5admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        u = c.get("/api/v1/saas/usage")
        assert u.status_code == 200
        body = u.json()
        assert body["plan"]["price_monthly_usd"] == 217
        assert body["limits"]["products"] == 14000
        assert body["limits"]["warehouses"] == 9

    # Restore official Enterprise catalog values ($200, 50, 15000, 10)
    assert (
        owner.put(
            "/api/v1/saas/plans/enterprise",
            json={
                "name": "Empresarial",
                "price_monthly_usd": 200,
                "compare_at_usd": 300,
                "tagline": "Cadenas y operadores multi-sede con el panel corporativo completo.",
                "popular": False,
                "benefits": [
                    "Hasta 50 usuarios simultáneos",
                    "Hasta 15,000 productos registrados",
                    "Hasta 10 almacenes y sedes regionales",
                    "Analítica empresarial, alertas por reglas y auditoría avanzada",
                    "Importación masiva de productos",
                ],
                "users": 50,
                "products": 15000,
                "warehouses": 10,
            },
        ).status_code
        == 200
    )


def test_qa07_contact_inquiry_persistence_rate_limit_and_owner_privacy(clients):
    from backend.app.core.rate_limit import contact_email_limiter, contact_ip_limiter

    contact_ip_limiter.reset_all()
    contact_email_limiter.reset_all()
    owner, a, _ = clients

    with TestClient(app) as anon:
        # Anonymous cannot read inquiries
        assert anon.get("/api/v1/saas/contact-inquiries").status_code == 401
        # Tenant cannot read owner inquiries
        assert a.get("/api/v1/saas/contact-inquiries").status_code == 403

        # Short message rejected cleanly in Spanish
        short_res = anon.post(
            "/api/v1/saas/contact",
            json={
                "name": "Carlos",
                "company": "Empresa Norte",
                "email": "carlos@norte.example.com",
                "plan_id": "basic",
                "message": "Hola",
            },
        )
        assert short_res.status_code == 422
        assert "input should" not in short_res.text.lower()

        # Valid inquiry persisted in catalog
        ok_res = anon.post(
            "/api/v1/saas/contact",
            json={
                "name": "Carlos Mendoza",
                "company": "Empresa Norte",
                "email": "carlos@norte.example.com",
                "plan_id": "professional",
                "message": "Requerimos cotizar 3 almacenes para nuestro equipo.",
            },
        )
        assert ok_res.status_code == 201, ok_res.text
        body = ok_res.json()
        assert body["ok"] is True
        assert body["reference"].startswith("CON-")
        assert body["delivery_mode"] == "stored_in_platform"
        inq_id = body["id"]

        # Rate limit blocks spam (>3 same email)
        for idx in range(2):
            assert (
                anon.post(
                    "/api/v1/saas/contact",
                    json={
                        "name": "Carlos Mendoza",
                        "company": "Empresa Norte",
                        "email": "carlos@norte.example.com",
                        "plan_id": "basic",
                        "message": f"Seguimiento comercial número {idx + 1} por favor.",
                    },
                ).status_code
                == 201
            )
        assert (
            anon.post(
                "/api/v1/saas/contact",
                json={
                    "name": "Carlos Mendoza",
                    "company": "Empresa Norte",
                    "email": "carlos@norte.example.com",
                    "plan_id": "basic",
                    "message": "Cuarto intento consecutivo de contacto spam.",
                },
            ).status_code
            == 429
        )

    inquiries = owner.get("/api/v1/saas/contact-inquiries")
    assert inquiries.status_code == 200
    found = next(i for i in inquiries.json() if i["id"] == inq_id)
    assert found["company"] == "Empresa Norte"
    assert found["status"] == "new"

    patch_res = owner.patch(
        f"/api/v1/saas/contact-inquiries/{inq_id}",
        json={"status": "contacted", "owner_notes": "Atendido en pruebas"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "contacted"

    contact_ip_limiter.reset_all()
    contact_email_limiter.reset_all()


def test_qa08_csv_formula_injection_neutralization(clients):
    import csv
    import io

    owner, _, b = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa8co",
                "name": "QA8 CSV SAC",
                "plan_id": "enterprise",
                "admin": "qa8admin",
                "email": "qa8@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa8co/qa8admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        res = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "SAFE-0001",
                "qr": "QR-SAFE-0001",
                "marca": "=CMD|'/C calc'!A0",
                "descripcion": "+2+3",
                "numeroSerial": "-100",
                "proveedor": "@SUM(A1:A2)",
                "ubicacion": "Almacén 1",
                "estado": "Reemplazo requerido",
                "precio": 99.5,
            },
        )
        assert res.status_code == 201, res.text

        # Inventory CSV
        inv_csv = c.get("/api/v1/reportes/inventario/csv")
        assert inv_csv.status_code == 200
        inv_rows = list(csv.reader(io.StringIO(inv_csv.text.lstrip("\ufeff"))))
        row = next(r for r in inv_rows if r[0] == "SAFE-0001")
        assert row[3] == "'=CMD|'/C calc'!A0"
        assert row[4] == "'+2+3"
        assert row[5] == "'-100"
        assert row[9] == "'@SUM(A1:A2)"
        assert row[8] == "99.50"

        # Movements CSV
        mov_csv = c.get("/api/v1/movimientos/export?format=csv")
        assert mov_csv.status_code == 200
        assert "SAFE-0001" in mov_csv.text

        # Executive CSV
        exec_csv = c.get("/api/v1/empresa/reportes/ejecutivo/csv")
        assert exec_csv.status_code == 200
        assert "QA8 CSV SAC" in exec_csv.text

    # Existing pro CSV still works too
    assert b.get("/api/v1/reportes/inventario/csv").status_code == 200


def test_qa09_spanish_validation_singular_alert_and_clean_encoding(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "qa9co",
                "name": "QA9 Copy SAC",
                "plan_id": "enterprise",
                "admin": "qa9admin",
                "email": "qa9@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        bad_login = c.post(
            "/api/v1/auth/login",
            json={"usuario": "qa9co/qa9admin", "password": "wrongpassword999"},
        )
        assert bad_login.status_code == 401
        assert "Ã" not in bad_login.text
        assert "inválidas" in bad_login.text

        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "qa9co/qa9admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        bad_val = c.post(
            "/api/v1/saas/subscription/renew",
            json={"payment_method": "invalido", "simulated_payment_confirmed": True},
        )
        assert bad_val.status_code == 422
        assert "input should" not in bad_val.text.lower()
        assert "valor no permitido" in bad_val.text.lower()

        assert (
            c.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "laptops",
                    "sku": "",
                    "qr": "",
                    "autoGenerarIdentificadores": True,
                    "marca": "Dell",
                    "descripcion": "Único equipo",
                    "ubicacion": "Almacén 1",
                    "estado": "Reemplazo requerido",
                    "precio": 500,
                },
            ).status_code
            == 201
        )
        alerts = c.get("/api/v1/empresa/alertas").json()["items"]
        rep = next(a for a in alerts if a["id"] == "rep-required")
        assert rep["title"] == "1 equipo marcado para reemplazo"


def test_phase533_r01_r06_concurrent_reads_quota_boundary_and_spanish_messages(clients):
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal
    from uuid import uuid4
    from sqlalchemy.orm import Session
    from backend.app.core.tenancy import tenant_engine
    from backend.app.models import InventoryAsset

    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "r1co",
                "name": "R1 Concurrencia SAC",
                "plan_id": "basic",
                "admin": "r1admin",
                "email": "r1@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    # Fill r1co to 499 items under official basic limit (500) so 2 concurrent writers race for slot 500
    with Session(tenant_engine("r1co")) as sdb:
        sdb.bulk_save_objects(
            [
                InventoryAsset(
                    id=str(uuid4()),
                    category_id="laptops",
                    sku=f"R1SEED-{i:04d}",
                    qr=f"QR-R1SEED-{i:04d}",
                    photo_url="",
                    brand="HP",
                    description=f"Seed {i}",
                    serial_number=f"SN-R1SEED-{i:04d}",
                    purchase_document="F-R1",
                    price=Decimal("100.00"),
                    supplier="Prov",
                    location="Almacén 1",
                    status="Disponible",
                    notes="",
                    custom_specs={},
                )
                for i in range(499)
            ]
        )
        sdb.commit()

    def write_worker(idx: int):
        with TestClient(app) as wc:
            wc.post(
                "/api/v1/auth/login",
                json={"usuario": "r1co/r1admin", "password": PASSWORD},
            )
            return wc.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "laptops",
                    "sku": "",
                    "qr": "",
                    "autoGenerarIdentificadores": True,
                    "marca": "Dell",
                    "descripcion": f"Race {idx}",
                    "numeroSerial": f"SN-R1-{idx}",
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                    "precio": 200.0,
                },
            )

    def read_worker(path: str):
        with TestClient(app) as rc:
            rc.post(
                "/api/v1/auth/login",
                json={"usuario": "r1co/r1admin", "password": PASSWORD},
            )
            return rc.get(path)

    with ThreadPoolExecutor(max_workers=6) as pool:
        f_w1 = pool.submit(write_worker, 1)
        f_w2 = pool.submit(write_worker, 2)
        f_r1 = pool.submit(read_worker, "/api/v1/dashboard")
        f_r2 = pool.submit(read_worker, "/api/v1/almacenes")
        f_r3 = pool.submit(read_worker, "/api/v1/inventario")
        w1, w2 = f_w1.result(), f_w2.result()
        r1, r2, r3 = f_r1.result(), f_r2.result(), f_r3.result()

    assert r1.status_code == r2.status_code == r3.status_code == 200
    assert sorted([w1.status_code, w2.status_code]) == [201, 409]
    rejected = w1 if w1.status_code == 409 else w2
    detail = rejected.json()["detail"]
    assert "products" not in detail.lower()
    assert "productos" in detail.lower()

    # Users quota Spanish message (basic allows 3 total: 1 admin + 2 operators)
    with TestClient(app) as uc:
        uc.post(
            "/api/v1/auth/login",
            json={"usuario": "r1co/r1admin", "password": PASSWORD},
        )
        for op_idx in (1, 2):
            assert (
                uc.post(
                    "/api/v1/usuarios",
                    json={
                        "nombre": f"Op {op_idx}",
                        "email": f"op{op_idx}@example.com",
                        "usuario": f"op{op_idx}",
                        "password": PASSWORD,
                        "rol": "Operador",
                        "modulos": ["inventario"],
                    },
                ).status_code
                == 201
            )
        u_rej = uc.post(
            "/api/v1/usuarios",
            json={
                "nombre": "Op Tres",
                "email": "op3@example.com",
                "usuario": "op3",
                "password": PASSWORD,
                "rol": "Operador",
                "modulos": ["inventario"],
            },
        )
        assert u_rej.status_code == 409
        assert "users" not in u_rej.json()["detail"].lower()
        assert "usuarios" in u_rej.json()["detail"].lower()


def test_phase533_r02_legacy_mrr_not_rewritten_by_plan_price_change(clients):
    from datetime import datetime
    from sqlalchemy import update
    from backend.app.platform import Company, PlatformSession, SubscriptionRevision

    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "r2mrrt",
                "name": "R2 Legado Test",
                "plan_id": "professional",
                "admin": "r2mrradmin",
                "email": "r2mrr@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    with PlatformSession() as pdb:
        oct_dt = datetime(2026, 10, 10, 12, 0, 0)
        pdb.execute(
            update(Company)
            .where(Company.id == "r2mrrt")
            .values(created_at=oct_dt, starts=oct_dt.date())
        )
        pdb.execute(
            update(SubscriptionRevision)
            .where(SubscriptionRevision.company_id == "r2mrrt")
            .values(created_at=oct_dt, starts=oct_dt.date(), amount_usd=None)
        )
        pdb.commit()

    stats1 = owner.get("/api/v1/saas/stats").json()
    oct1 = next(m for m in stats1["monthly_series"] if m["month"] == "Oct 2026")
    assert oct1["mrr_usd"] is None
    assert oct1["mrr_complete"] is False
    assert stats1["historical_mrr_complete"] is False
    assert "Oct 2026" in stats1["legacy_mrr_missing_months"]

    # Change current Professional price ($59 -> $77); Oct 2026 must NOT retroactively change
    assert (
        owner.put(
            "/api/v1/saas/plans/professional",
            json={
                "name": "Profesional",
                "price_monthly_usd": 77,
                "compare_at_usd": 99,
                "users": 10,
                "products": 2000,
                "warehouses": 3,
            },
        ).status_code
        == 200
    )
    try:
        stats2 = owner.get("/api/v1/saas/stats").json()
        oct2 = next(m for m in stats2["monthly_series"] if m["month"] == "Oct 2026")
        assert oct2["mrr_usd"] is None
        assert oct2["mrr_complete"] is False
    finally:
        assert (
            owner.put(
                "/api/v1/saas/plans/professional",
                json={
                    "name": "Profesional",
                    "price_monthly_usd": 59,
                    "compare_at_usd": 79,
                    "users": 10,
                    "products": 2000,
                    "warehouses": 3,
                },
            ).status_code
            == 200
        )


def test_phase533_r02_legacy_assets_reconciled_and_closed_months_immutable(clients):
    from datetime import datetime
    from decimal import Decimal
    from sqlalchemy import update
    from sqlalchemy.orm import Session
    from backend.app.core.tenancy import tenant_engine
    from backend.app.models import InventoryAsset, InventoryValuationEvent

    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "r2valt",
                "name": "R2 Val Legado",
                "plan_id": "enterprise",
                "admin": "r2vadmin",
                "email": "r2v@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "r2valt/r2vadmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        oct_asset = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "R2-OCT-0001",
                "qr": "QR-R2-OCT-0001",
                "marca": "Dell",
                "descripcion": "Moderno Oct",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 125.0,
            },
        ).json()
        c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "R2-NOV-0001",
                "qr": "QR-R2-NOV-0001",
                "marca": "HP",
                "descripcion": "Moderno Nov",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 1058.0,
            },
        )

        # Backdate Oct asset and insert a migrated legacy asset without opening InventoryValuationEvent
        oct_dt = datetime(2026, 10, 12, 9, 0, 0)
        with Session(tenant_engine("r2valt")) as ldb:
            ldb.execute(
                update(InventoryValuationEvent)
                .where(InventoryValuationEvent.asset_id == oct_asset["id"])
                .values(occurred_at=oct_dt)
            )
            ldb.execute(
                update(InventoryAsset)
                .where(InventoryAsset.id == oct_asset["id"])
                .values(created_at=oct_dt)
            )
            legacy_asset = InventoryAsset(
                id="legacy-r2-asset-1",
                category_id="laptops",
                sku="R2-LEG-0001",
                qr="QR-R2-LEG-0001",
                photo_url="",
                brand="Asus",
                description="Activo migrado sin evento",
                serial_number="SN-R2-LEG-1",
                purchase_document="F001-LEG",
                price=Decimal("300.00"),
                supplier="Legado SAC",
                location="Almacén 1",
                status="Disponible",
                notes="",
                custom_specs={},
                created_at=oct_dt,
                updated_at=oct_dt,
            )
            ldb.add(legacy_asset)
            ldb.commit()

        an1 = c.get("/api/v1/empresa/analitica?months=12").json()
        assert an1["total_valuation_pen"] == 1483.0
        oct_pt1 = next(m for m in an1["monthly_evolution"] if m["month"] == "Oct 2026")
        assert oct_pt1["cumulative_value_pen"] == 425.0
        assert an1["monthly_evolution"][-1]["cumulative_value_pen"] == 1483.0
        assert an1["history_complete"] is False
        assert an1["legacy_reconciled_assets"] == 1
        assert an1["history_notice"]

        # Edit both the legacy asset and Oct modern asset today -> Oct must remain 425.0, current must match
        assert (
            c.put(
                "/api/v1/inventario/legacy-r2-asset-1",
                json={
                    "categoriaId": "laptops",
                    "sku": "R2-LEG-0001",
                    "qr": "QR-R2-LEG-0001",
                    "marca": "Asus",
                    "descripcion": "Activo migrado actualizado",
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                    "precio": 450.0,
                    "version": 1,
                },
            ).status_code
            == 200
        )
        an2 = c.get("/api/v1/empresa/analitica?months=12").json()
        oct_pt2 = next(m for m in an2["monthly_evolution"] if m["month"] == "Oct 2026")
        assert oct_pt2["cumulative_value_pen"] == 425.0
        assert an2["total_valuation_pen"] == 1633.0
        assert an2["monthly_evolution"][-1]["cumulative_value_pen"] == 1633.0
        assert an2["history_complete"] is False


def test_phase533_r04_unreferenced_photo_cleanup_protects_saved_assets(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "r4co",
                "name": "R4 Fotos SAC",
                "plan_id": "basic",
                "admin": "r4admin",
                "email": "r4@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00"
        b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "r4co/r4admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        up_saved = c.post(
            "/api/v1/inventario/fotos",
            files={"file": ("saved.png", png_bytes, "image/png")},
        )
        assert up_saved.status_code == 201
        saved_url = up_saved.json()["url"]

        up_temp = c.post(
            "/api/v1/inventario/fotos",
            files={"file": ("temp.png", png_bytes, "image/png")},
        )
        assert up_temp.status_code == 201
        temp_url = up_temp.json()["url"]

        assert (
            c.post(
                "/api/v1/inventario",
                json={
                    "categoriaId": "laptops",
                    "sku": "R4-SAVED-1",
                    "qr": "QR-R4-SAVED-1",
                    "foto": saved_url,
                    "marca": "Dell",
                    "descripcion": "Con foto",
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                    "precio": 500.0,
                },
            ).status_code
            == 201
        )

        # Saved photo MUST NOT be deleted
        refused = c.delete("/api/v1/inventario/fotos", params={"url": saved_url})
        assert refused.status_code == 200
        assert refused.json()["deleted"] is False
        assert c.get(saved_url).status_code == 200

        # Unreferenced temp photo IS deleted
        cleaned = c.delete("/api/v1/inventario/fotos", params={"url": temp_url})
        assert cleaned.status_code == 200
        assert cleaned.json()["deleted"] is True
        assert c.get(temp_url).status_code == 404


def test_phase534_optimistic_concurrency_version_and_photo_validation(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p534photo",
                "name": "P534 Fotos SAC",
                "plan_id": "basic",
                "admin": "p534admin",
                "email": "p534@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00"
        b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "p534photo/p534admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        missing_res = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "P534-MISS-1",
                "qr": "QR-P534-MISS-1",
                "foto": "/uploads/p534photo/inventory/no-existe-0000.webp",
                "marca": "Dell",
                "descripcion": "Foto inexistente",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 100.0,
            },
        )
        assert missing_res.status_code == 409, missing_res.text

        up_a = c.post("/api/v1/inventario/fotos", files={"file": ("a.png", png_bytes, "image/png")})
        up_b = c.post("/api/v1/inventario/fotos", files={"file": ("b.png", png_bytes, "image/png")})
        up_c = c.post("/api/v1/inventario/fotos", files={"file": ("c.png", png_bytes, "image/png")})
        assert up_a.status_code == 201 and up_b.status_code == 201 and up_c.status_code == 201
        url_a, url_b, url_c = up_a.json()["url"], up_b.json()["url"], up_c.json()["url"]

        created = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "P534-OCC-1",
                "qr": "QR-P534-OCC-1",
                "foto": url_a,
                "marca": "Dell",
                "descripcion": "Original",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 900.0,
            },
        )
        assert created.status_code == 201, created.text
        item = created.json()
        assert item["version"] == 1

        # First edit wins (version 1 -> 2), swaps url_a -> url_b
        win = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "P534-OCC-1",
                "qr": "QR-P534-OCC-1",
                "foto": url_b,
                "marca": "Dell",
                "descripcion": "Ganador v2",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 900.0,
                "version": 1,
            },
        )
        assert win.status_code == 200, win.text
        assert win.json()["version"] == 2
        assert win.json()["foto"] == url_b
        assert c.get(url_b).status_code == 200

        # Stale edit carrying version=1 MUST be rejected with 409 without clobbering url_b
        stale = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "P534-OCC-1",
                "qr": "QR-P534-OCC-1",
                "foto": url_c,
                "marca": "Dell",
                "descripcion": "Obsoleto",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 900.0,
                "version": 1,
            },
        )
        assert stale.status_code == 409, stale.text
        assert c.get(url_b).status_code == 200
        current = c.get("/api/v1/inventario").json()["items"][0]
        assert current["version"] == 2
        assert current["descripcion"] == "Ganador v2"
        assert current["foto"] == url_b


def test_phase534_inventory_filters_and_spanish_422(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p534flt",
                "name": "P534 Filtros SAC",
                "plan_id": "basic",
                "admin": "fltadmin",
                "email": "flt@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "p534flt/fltadmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        for idx, (sku, estado) in enumerate(
            [
                ("F534-DISP", "Disponible"),
                ("F534-ALQ", "Alquiler"),
                ("F534-REP", "Reparación"),
                ("F534-DIAG", "Diagnóstico"),
            ],
            start=1,
        ):
            assert (
                c.post(
                    "/api/v1/inventario",
                    json={
                        "categoriaId": "laptops",
                        "sku": sku,
                        "qr": f"QR-{sku}",
                        "marca": "HP",
                        "descripcion": f"Filtro {idx}",
                        "ubicacion": "Almacén 1",
                        "estado": estado,
                        "precio": 300.0,
                    },
                ).status_code
                == 201
            )

        disp = c.get("/api/v1/inventario?filtro=disponibles")
        assert disp.status_code == 200, disp.text
        assert [i["sku"] for i in disp.json()["items"]] == ["F534-DISP"]

        mant = c.get("/api/v1/inventario?filtro=mantenimiento")
        assert mant.status_code == 200, mant.text
        assert {i["sku"] for i in mant.json()["items"]} == {"F534-REP", "F534-DIAG"}

        assert c.get("/api/v1/inventario/resumen-ubicaciones?filtro=disponibles").status_code == 200
        assert c.get("/api/v1/inventario/resumen-ubicaciones?filtro=mantenimiento").status_code == 200

        bad = c.get("/api/v1/inventario?filtro=invalido")
        assert bad.status_code == 422, bad.text
        assert "should match pattern" not in bad.text.lower()


def test_phase534_legacy_valuation_breakdown_and_singular_warehouse_quota(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p534wh",
                "name": "P534 Almacen SAC",
                "plan_id": "basic",
                "admin": "whadmin",
                "email": "wh534@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c_basic:
        assert (
            c_basic.post(
                "/api/v1/auth/login",
                json={"usuario": "p534wh/whadmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        # Singular grammar on Basic plan warehouse cap (max 1)
        wh_409 = c_basic.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-02",
                "nombre": "Sede Secundaria",
                "ubicacionClave": "Almacén 2",
                "direccion": "Av. Secundaria 200",
                "responsable": "Encargado 2",
                "capacidad": 100,
                "estado": "Operativo",
            },
        )
        assert wh_409.status_code == 409, wh_409.text
        assert "máximo 1 almacén." in wh_409.json()["detail"]
        assert "1 almacenes" not in wh_409.json()["detail"]

    # Breakdown of verified vs reconciled legacy valuation
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p534leg",
                "name": "P534 Legacy SAC",
                "plan_id": "enterprise",
                "admin": "legadmin",
                "email": "leg@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "p534leg/legadmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        ver = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "L534-VER",
                "qr": "QR-L534-VER",
                "marca": "Lenovo",
                "descripcion": "Comprobado",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 80.0,
            },
        )
        assert ver.status_code == 201
        ver_id = ver.json()["id"]

        from datetime import datetime, timezone
        from decimal import Decimal
        from uuid import uuid4
        from sqlalchemy.orm import Session
        from backend.app.core.tenancy import tenant_engine
        from backend.app.models import InventoryAsset, InventoryValuationEvent

        oct_dt = datetime(2026, 10, 14, 10, 0, 0, tzinfo=timezone.utc)
        leg_id = str(uuid4())
        with Session(tenant_engine("p534leg")) as db:
            ev = db.query(InventoryValuationEvent).filter(InventoryValuationEvent.asset_id == ver_id).first()
            ev.occurred_at = oct_dt
            ver_row = db.query(InventoryAsset).filter(InventoryAsset.id == ver_id).first()
            ver_row.created_at = oct_dt
            db.add(
                InventoryAsset(
                    id=leg_id,
                    category_id="laptops",
                    sku="L534-LEG",
                    qr="QR-L534-LEG",
                    photo_url="",
                    brand="Asus",
                    description="Legado sin evento",
                    serial_number="SN-LEG-534",
                    purchase_document="F-1",
                    price=Decimal("420.00"),
                    supplier="Legado",
                    location="Almacén 1",
                    status="Disponible",
                    notes="",
                    custom_specs={},
                    created_at=oct_dt,
                    updated_at=oct_dt,
                )
            )
            db.commit()

        an = c.get("/api/v1/empresa/analitica?months=12").json()
        oct_pt = next(m for m in an["monthly_evolution"] if m["month"] == "Oct 2026")
        assert oct_pt["cumulative_value_pen"] == 500.0
        assert oct_pt["verified_value_pen"] == 80.0
        assert oct_pt["reconciled_value_pen"] == 420.0
        assert oct_pt["valuation_source"] == "reconciled"
        assert oct_pt["reconciled_legacy"] is True

        upd = c.put(
            f"/api/v1/inventario/{leg_id}",
            json={
                "categoriaId": "laptops",
                "sku": "L534-LEG",
                "qr": "QR-L534-LEG",
                "marca": "Asus",
                "descripcion": "Legado editado",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 500.0,
                "version": 1,
            },
        )
        assert upd.status_code == 200
        an_after = c.get("/api/v1/empresa/analitica?months=12").json()
        oct_after = next(m for m in an_after["monthly_evolution"] if m["month"] == "Oct 2026")
        assert oct_after["cumulative_value_pen"] == 500.0
        assert an_after["total_valuation_pen"] == 580.0
        assert an_after["monthly_evolution"][-1]["cumulative_value_pen"] == 580.0


def test_phase535_q401_owner_downgrade_and_plan_limit_reduction_blocked(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p535own",
                "name": "P535 Propietario SAC",
                "plan_id": "professional",
                "admin": "p535admin",
                "email": "p535own@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "p535own/p535admin", "password": PASSWORD},
            ).status_code
            == 200
        )
        # Seed 2 warehouses & 4 users (exceeds Basic limits: 3 users, 1 warehouse)
        assert (
            c.post(
                "/api/v1/almacenes",
                json={
                    "codigo": "ALM-535",
                    "nombre": "Sede 2 P535",
                    "ubicacionClave": "Almacén 2",
                    "direccion": "Av. 2",
                    "responsable": "Encargado",
                    "capacidad": 100,
                    "estado": "Operativo",
                },
            ).status_code
            == 201
        )
        for idx in (1, 2, 3):
            assert (
                c.post(
                    "/api/v1/usuarios",
                    json={
                        "nombre": f"User {idx}",
                        "email": f"u535_{idx}@example.com",
                        "usuario": f"u535_{idx}",
                        "password": PASSWORD,
                        "rol": "Operador",
                        "modulos": ["dashboard", "inventario"],
                    },
                ).status_code
                == 201
            )

    comp = next(row for row in owner.get("/api/v1/saas/companies").json() if row["id"] == "p535own")
    revs_before = len(owner.get("/api/v1/saas/companies/p535own/subscriptions").json())

    # Owner downgrade to basic MUST be rejected with 409, leaving plan & history intact
    down_res = owner.put(
        "/api/v1/saas/companies/p535own",
        json={
            "name": comp["name"],
            "active": True,
            "plan_id": "basic",
            "cycle": comp["cycle"],
            "starts": comp["starts"],
            "expires": comp["expires"],
            "status": "active",
            "event_type": "Cambio de plan",
            "simulate_payment": True,
        },
    )
    assert down_res.status_code == 409, down_res.text
    assert "No puedes cambiar al Plan Básico" in down_res.json()["detail"]

    comp_after = next(row for row in owner.get("/api/v1/saas/companies").json() if row["id"] == "p535own")
    assert comp_after["plan_id"] == "professional"
    assert len(owner.get("/api/v1/saas/companies/p535own/subscriptions").json()) == revs_before

    # Reducing Professional users limit below 4 via catalog MUST be rejected with 409
    pro_plan = next(p for p in owner.get("/api/v1/saas/plans").json() if p["id"] == "professional")
    red_res = owner.put(
        "/api/v1/saas/plans/professional",
        json={
            "name": pro_plan["name"],
            "price_monthly_usd": pro_plan["price_monthly_usd"],
            "compare_at_usd": pro_plan["compare_at_usd"],
            "tagline": pro_plan["tagline"],
            "popular": pro_plan["popular"],
            "benefits": pro_plan["benefits"],
            "users": 3,
            "products": pro_plan["products"],
            "warehouses": pro_plan["warehouses"],
        },
    )
    assert red_res.status_code == 409, red_res.text
    assert "P535 Propietario SAC" in red_res.json()["detail"]
    pro_after = next(p for p in owner.get("/api/v1/saas/plans").json() if p["id"] == "professional")
    assert pro_after["users"] == 10


def test_phase535_q402_mandatory_version_and_bulk_rename_version_bump(clients):
    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p535ver",
                "name": "P535 Version SAC",
                "plan_id": "professional",
                "admin": "veradmin",
                "email": "ver535@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as c:
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"usuario": "p535ver/veradmin", "password": PASSWORD},
            ).status_code
            == 200
        )
        wh = c.post(
            "/api/v1/almacenes",
            json={
                "codigo": "ALM-V2",
                "nombre": "Sede Renombre",
                "ubicacionClave": "Almacén Ren",
                "direccion": "Av. Test",
                "responsable": "Resp",
                "capacidad": 50,
                "estado": "Operativo",
            },
        ).json()
        st_name = "EstadoTemp535"
        assert c.post("/api/v1/inventario/estados", json={"nombre": st_name}).status_code == 201

        created = c.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "Q42-001",
                "qr": "QR-Q42-001",
                "marca": "Dell",
                "descripcion": "Obligatorio v1",
                "ubicacion": "Almacén Ren",
                "estado": st_name,
                "precio": 500.0,
            },
        )
        assert created.status_code == 201
        item = created.json()
        assert item["version"] == 1

        # Missing version MUST return 422
        missing_r = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "Q42-001",
                "qr": "QR-Q42-001",
                "marca": "Dell",
                "descripcion": "Sin version",
                "ubicacion": "Almacén Ren",
                "estado": st_name,
                "precio": 500.0,
            },
        )
        assert missing_r.status_code == 422, missing_r.text

        # version=0 MUST return 422 with minimum hint, NOT literal dropdown wording
        zero_r = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "Q42-001",
                "qr": "QR-Q42-001",
                "marca": "Dell",
                "descripcion": "Version cero",
                "ubicacion": "Almacén Ren",
                "estado": st_name,
                "precio": 500.0,
                "version": 0,
            },
        )
        assert zero_r.status_code == 422, zero_r.text
        zero_msg = zero_r.json()["detail"][0]["msg"]
        assert "1" in zero_msg and "opciones válidas" not in zero_msg

        # Warehouse location rename and state rename bump version on affected assets
        assert (
            c.put(
                f"/api/v1/almacenes/{wh['id']}",
                json={
                    "codigo": "ALM-V2",
                    "nombre": "Sede Renombre",
                    "ubicacionClave": "Almacén Renombrado",
                    "direccion": "Av. Test",
                    "responsable": "Resp",
                    "capacidad": 50,
                    "estado": "Operativo",
                },
            ).status_code
            == 200
        )
        assert (
            c.patch(
                f"/api/v1/inventario/estados/{st_name}",
                json={"nombre": "EstadoTempRen"},
            ).status_code
            == 200
        )
        current = c.get("/api/v1/inventario").json()["items"][0]
        assert current["version"] == 3

        # Stale version 1 -> 409 without incrementing version; valid version 3 -> 200 (version 4)
        stale_r = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "Q42-001",
                "qr": "QR-Q42-001",
                "marca": "Dell",
                "descripcion": "Obsoleto",
                "ubicacion": "Almacén Renombrado",
                "estado": "EstadoTempRen",
                "precio": 500.0,
                "version": 1,
            },
        )
        assert stale_r.status_code == 409
        ok_r = c.put(
            f"/api/v1/inventario/{item['id']}",
            json={
                "categoriaId": "laptops",
                "sku": "Q42-001",
                "qr": "QR-Q42-001",
                "marca": "Dell",
                "descripcion": "Vigente",
                "ubicacion": "Almacén Renombrado",
                "estado": "EstadoTempRen",
                "precio": 500.0,
                "version": 3,
            },
        )
        assert ok_r.status_code == 200 and ok_r.json()["version"] == 4


def test_phase535_q403_pool_budget_and_safe_idle_eviction(clients):
    from sqlalchemy.orm import Session
    from backend.app.core.config import get_settings
    from backend.app.core.tenancy import (
        acquire_tenant_engine_ref,
        engines,
        evict_idle_tenant_engines,
        pool_budget_snapshot,
        release_tenant_engine_ref,
        tenant_engine,
    )

    owner, _, _ = clients
    for tid in ("p535p1", "p535p2"):
        assert (
            owner.post(
                "/api/v1/saas/companies",
                json={
                    "id": tid,
                    "name": f"Pool {tid}",
                    "plan_id": "basic",
                    "admin": "admin",
                    "email": f"{tid}@example.com",
                    "password": PASSWORD,
                },
            ).status_code
            == 201
        )
    s = get_settings()
    assert (s.mysql_catalog_pool_size, s.mysql_catalog_max_overflow) == (4, 8)
    assert (s.mysql_tenant_pool_size, s.mysql_tenant_max_overflow, s.mysql_pool_timeout) == (2, 16, 25)

    e1 = tenant_engine("p535p1")
    _ = tenant_engine("p535p2")
    acquire_tenant_engine_ref("p535p1")
    try:
        with Session(e1):
            evicted = evict_idle_tenant_engines(ttl_seconds=0)
            # Active transaction/ref on p535p1 MUST NOT be evicted, while idle p535p2 IS evicted
            assert evicted >= 1
            assert "p535p1" in engines
            assert "p535p2" not in engines
    finally:
        release_tenant_engine_ref("p535p1")

    snap = pool_budget_snapshot()
    assert snap["global_connection_budget"] == 120
    assert snap["active_refs"] == 0


def test_phase535_q405_spanish_numeric_validation_messages(clients):
    _, _, b = clients
    bad_page = b.get("/api/v1/inventario?page=0")
    assert bad_page.status_code == 422
    msg_page = bad_page.json()["detail"][0]["msg"]
    assert "1" in msg_page and "opciones válidas" not in msg_page

    bad_size = b.get("/api/v1/inventario?page_size=abc")
    assert bad_size.status_code == 422
    msg_size = bad_size.json()["detail"][0]["msg"]
    assert "entero" in msg_size.lower() and "opciones válidas" not in msg_size


def test_phase536_c01_catalog_reduction_and_plan_change_stay_consistent(clients):
    """C-01: Catalog plan reductions and concurrent tenant plan changes stay consistent under unified locking."""
    from concurrent.futures import ThreadPoolExecutor

    owner, _, _ = clients
    assert (
        owner.put(
            "/api/v1/saas/plans/qa536-p1",
            json={"name": "QA 536 P1", "price_monthly_usd": 79, "users": 5, "products": 2, "warehouses": 2},
        ).status_code
        == 200
    )
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p536c1",
                "name": "Phase 536 C1",
                "plan_id": "enterprise",
                "admin": "admin",
                "email": "p536c1@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    c = TestClient(app)
    try:
        assert c.post("/api/v1/auth/login", json={"usuario": "p536c1/admin", "password": PASSWORD}).status_code == 200
        for idx in (1, 2):
            assert (
                c.post(
                    "/api/v1/inventario",
                    json={"categoriaId": "laptops", "sku": f"C1-{idx}", "qr": f"QR-C1-{idx}", "ubicacion": "Almacén 1"},
                ).status_code
                == 201
            )

        def assign_company():
            return owner.put(
                "/api/v1/saas/companies/p536c1",
                json={
                    "name": "Phase 536 C1",
                    "active": True,
                    "plan_id": "qa536-p1",
                    "cycle": "monthly",
                    "starts": "2026-11-01",
                    "expires": "2027-11-01",
                    "status": "active",
                },
            ).status_code

        def shrink_plan():
            return owner.put(
                "/api/v1/saas/plans/qa536-p1",
                json={"name": "QA 536 P1", "price_monthly_usd": 79, "users": 5, "products": 1, "warehouses": 2},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(assign_company)
            f2 = pool.submit(shrink_plan)
            st_assign, st_shrink = f1.result(), f2.result()

        assert not (st_assign == 200 and st_shrink == 200)
        assert st_assign in (200, 409) and st_shrink in (200, 409)
        usage = c.get("/api/v1/saas/usage").json()
        assert usage["used"]["products"] <= usage["limits"]["products"]
    finally:
        c.close()


def test_phase536_c02_auth_does_not_hold_checkout_and_budget_enforced(clients, monkeypatch):
    """C-02: Auth verification holds zero DB connections and GlobalMySQLConnectionBudget enforces limits."""
    from backend.app.core.pool_budget import GlobalConnectionBudgetExceeded, GlobalMySQLConnectionBudget
    from backend.app.core.tenancy import pool_budget_snapshot, tenant_engine
    import backend.app.api.auth as auth_mod

    observed = {"checkedout": None}
    orig_verify = auth_mod.verify_and_update_password

    def spy_verify(plain, hashed):
        observed["checkedout"] = tenant_engine("beta").pool.checkedout()
        return orig_verify(plain, hashed)

    monkeypatch.setattr(auth_mod, "verify_and_update_password", spy_verify)
    client = TestClient(app)
    try:
        r = client.post("/api/v1/auth/login", json={"usuario": "beta/manager", "password": PASSWORD})
        assert r.status_code == 200
        assert observed["checkedout"] == 0
    finally:
        client.close()

    # Budget coordinator rejects overflow cleanly while reserving catalog headroom.
    from types import SimpleNamespace
    import backend.app.core.pool_budget as pb_mod

    monkeypatch.setattr(
        pb_mod,
        "get_settings",
        lambda: SimpleNamespace(mysql_global_connection_budget=5, mysql_catalog_pool_size=2, mysql_pool_timeout=0.5),
    )
    budget = GlobalMySQLConnectionBudget()

    class DummyConn:
        pass

    held = []
    # Reserve is 2 for catalog, so tenants can hold at most 5 - 2 = 3 connections.
    for _ in range(3):
        pid = budget.acquire_pending(is_catalog=False, tenant_key="t1")
        conn = DummyConn()
        budget.activate_permit(pid, conn, is_catalog=False)
        held.append(conn)
    with pytest.raises(GlobalConnectionBudgetExceeded):
        budget.acquire_pending(is_catalog=False, tenant_key="t1")

    # Reserved catalog connections can still acquire up to total budget 5.
    for _ in range(2):
        pid = budget.acquire_pending(is_catalog=True)
        conn = DummyConn()
        budget.activate_permit(pid, conn, is_catalog=True)
        held.append(conn)
    with pytest.raises(GlobalConnectionBudgetExceeded):
        budget.acquire_pending(is_catalog=True)

    for conn in held:
        budget.release_conn(conn)
    assert budget.snapshot()["physical_in_use"] == 0
    assert "physical_in_use" in pool_budget_snapshot()


def test_phase536_c03_csv_and_upload_routes_are_sync():
    """C-03: Blocking DB/file upload and bulk CSV endpoints are synchronous worker-pool routes, never async def."""
    import inspect
    from backend.app.api import admin as admin_mod

    for fn_name in ("upload_inventory_photo", "validate_bulk_inventory_csv", "commit_bulk_inventory_csv"):
        fn = getattr(admin_mod, fn_name)
        assert not inspect.iscoroutinefunction(fn), f"{fn_name} must not run on the asyncio event loop"


def test_phase536_c04_inflight_revalidation_blocks_revoked_access(clients):
    """C-04: Post-lock authorization revalidation rejects CSV after downgrade and writes after role downgrade."""
    import io
    from backend.app.core.database import Session
    from backend.app.core.tenancy import tenant, tenant_engine
    from backend.app.api.dependencies import revalidate_in_flight_authorization
    from backend.app.models import AdminUser
    from sqlalchemy import select

    owner, _, _ = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p536c4",
                "name": "Phase 536 C4",
                "plan_id": "enterprise",
                "admin": "admin",
                "email": "p536c4@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    c = TestClient(app)
    try:
        assert c.post("/api/v1/auth/login", json={"usuario": "p536c4/admin", "password": PASSWORD}).status_code == 200
        # Capture actor snapshot before plan downgrade & role change
        marker = tenant.set("p536c4")
        try:
            with Session(tenant_engine("p536c4"), info={"tenant": "p536c4"}, expire_on_commit=False) as s:
                actor = s.scalar(select(AdminUser).where(AdminUser.username == "admin"))
                assert actor is not None
                s.expunge(actor)
        finally:
            tenant.reset(marker)

        # Downgrade to basic -> bulk_import and enterprise_alerts must now be rejected post-lock
        assert (
            c.post(
                "/api/v1/saas/subscription/change-plan",
                json={"plan_id": "basic", "payment_method": "card_sim", "simulated_payment_confirmed": True},
            ).status_code
            == 200
        )

        marker = tenant.set("p536c4")
        try:
            with Session(tenant_engine("p536c4"), info={"tenant": "p536c4"}) as s:
                from fastapi import HTTPException

                with pytest.raises(HTTPException) as exc_csv:
                    revalidate_in_flight_authorization(
                        s,
                        actor,
                        required_module="inventario",
                        require_write=True,
                        required_feature="bulk_import",
                    )
                assert exc_csv.value.status_code == 403

                with pytest.raises(HTTPException) as exc_alert:
                    revalidate_in_flight_authorization(
                        s,
                        actor,
                        required_any_modules=("dashboard", "inventario", "reportes"),
                        required_feature="enterprise_alerts",
                    )
                assert exc_alert.value.status_code == 403

                # Downgrade actor role in DB while retaining stale actor token_version=0 -> rejected with 401/403
                db_actor = s.get(AdminUser, actor.id)
                assert db_actor is not None
                db_actor.role = "Consulta"
                s.commit()

                with pytest.raises(HTTPException) as exc_role:
                    revalidate_in_flight_authorization(
                        s,
                        actor,
                        required_module="inventario",
                        require_write=True,
                    )
                assert exc_role.value.status_code == 403
        finally:
            tenant.reset(marker)

        # HTTP alert endpoint also returns 403 after downgrade
        r_alert = c.post("/api/v1/empresa/alertas/test-c4/estado", json={"is_read": True})
        assert r_alert.status_code == 403
        r_csv = c.post(
            "/api/v1/inventario/importacion/confirmar",
            files={"file": ("x.csv", io.BytesIO(b"categoria,sku\nlaptops,X-1\n"), "text/csv")},
        )
        assert r_csv.status_code == 403
    finally:
        c.close()


@pytest.mark.parametrize("errno", [1205, 1213])
def test_phase537_catalog_renewal_retries_without_duplicate_payment(clients, monkeypatch, errno):
    from pymysql.err import OperationalError as MySQLError
    from sqlalchemy import select
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session

    from backend.app.platform import Company, PlatformSession, SubscriptionRevision

    owner, _, _ = clients
    key = f"renew537-{errno}"
    assert owner.post(
        "/api/v1/saas/companies",
        json={"id": key, "name": key, "plan_id": "professional", "admin": "manager",
              "email": f"{key}@example.com", "password": PASSWORD},
    ).status_code == 201

    calls = 0
    always_fail = False
    original_flush = Session.flush

    def fail_contended_renewal(session, *args, **kwargs):
        nonlocal calls
        if any(
            isinstance(row, SubscriptionRevision) and row.company_id == key and row.event_type == "Renovación"
            for row in session.new
        ):
            calls += 1
            if calls == 1 or always_fail:
                raise OperationalError("FLUSH", None, MySQLError(errno, "Contención de prueba"))
        return original_flush(session, *args, **kwargs)

    def renewals():
        with PlatformSession() as db:
            company = db.get(Company, key)
            revisions = db.execute(
                select(SubscriptionRevision.payment_reference, SubscriptionRevision.expires).where(
                    SubscriptionRevision.company_id == key,
                    SubscriptionRevision.event_type == "Renovación",
                )
            ).all()
            return company.expires, revisions

    monkeypatch.setattr(Session, "flush", fail_contended_renewal)
    with TestClient(app) as tenant:
        assert tenant.post(
            "/api/v1/auth/login",
            json={"usuario": f"{key}/manager", "password": PASSWORD},
        ).status_code == 200
        url = "/api/v1/saas/subscription/renew"
        payload = {"payment_method": "card_sim", "simulated_payment_confirmed": True}
        response = tenant.post(url, json=payload)
        assert response.status_code == 200, response.text
        assert calls == 2
        expires, rows = renewals()
        assert rows == [(response.json()["payment"]["reference"], expires)]

        always_fail = True
        response = tenant.post(url, json=payload)
        assert response.status_code == 503, response.text
        assert calls == 5
        assert renewals() == (expires, rows)

        company = tenant.get("/api/v1/saas/usage").json()["company"]
        replay = owner.put(
            f"/api/v1/saas/companies/{key}",
            json={**{k: company[k] for k in ("name", "active", "plan_id", "cycle", "starts", "expires", "status")},
                  "event_type": "Renovación", "simulate_payment": True},
        )
        assert replay.status_code == 409, replay.text
        assert renewals() == (expires, rows)


@pytest.mark.parametrize("errno", [1040, 1203])
def test_phase537_mysql_connection_limit_releases_pending_permit(monkeypatch, errno):
    from pymysql.err import OperationalError
    from sqlalchemy import create_engine

    from backend.app.core.pool_budget import (
        GlobalConnectionBudgetExceeded,
        attach_mysql_budget,
        mysql_connection_budget,
    )

    simulated = create_engine("mysql+pymysql://localhost/qa537")
    attach_mysql_budget(simulated, is_catalog=False)
    original = mysql_connection_budget.snapshot()["physical_in_use"]

    def reject_connection(*_args, **_kwargs):
        raise OperationalError(errno, "Límite de conexión simulado")

    monkeypatch.setattr(simulated.dialect, "connect", reject_connection)
    try:
        with pytest.raises(GlobalConnectionBudgetExceeded):
            simulated.connect()
        assert mysql_connection_budget.snapshot()["physical_in_use"] == original
    finally:
        simulated.dispose()


def test_phase6_backup_generation_integrity_tamper_and_retention(clients, tmp_path):
    """Fase 6: Generación real de respaldo, manifiesto SHA-256, detección de manipulación y retención."""
    import json
    import time
    from backend.app.core.backups import apply_retention_policy, create_backup, verify_backup
    from backend.app.core.config import get_settings

    bkp_root = tmp_path / "bkp-store"
    b1 = create_backup(trigger_type="manual", actor="qa6", verify=True, backup_dir=bkp_root)
    assert b1["status"] == "completed"
    assert b1["verified"] is True
    assert b1["databases_count"] >= 2

    bundle_dir = bkp_root / b1["backup_id"]
    manifest_raw = (bundle_dir / "manifest.json").read_text(encoding="utf-8")
    checksums_raw = (bundle_dir / "checksums.sha256").read_text(encoding="utf-8")
    settings = get_settings()
    for secret_val in (settings.secret_key, settings.mysql_password, settings.initial_admin_password):
        if secret_val and len(secret_val) >= 4:
            assert secret_val not in manifest_raw
            assert secret_val not in checksums_raw

    manifest = json.loads(manifest_raw)
    assert manifest["backup_id"] == b1["backup_id"]
    assert len(manifest["files"]) >= 2

    # Create a second backup so retention can prune b1 while keeping newest
    time.sleep(1.05)
    b2 = create_backup(trigger_type="scheduled", actor="launchd", verify=True, backup_dir=bkp_root)
    assert b2["verified"] is True

    # Tamper b1 payload and verify tamper detection rejects restoration/verification
    first_rel = manifest["files"][0]["path"]
    (bundle_dir / first_rel).write_bytes(b"corrupted-tampered-bytes")
    tamper_res = verify_backup(b1["backup_id"], backup_dir=bkp_root)
    assert tamper_res["verified"] is False
    assert tamper_res["mismatches"]

    # Retention separates corrupted bundle b1 into .quarantine and keeps latest valid backup b2
    prune_res = apply_retention_policy(keep_count=1, keep_days=30, backup_dir=bkp_root)
    assert prune_res["kept"] == 1
    assert b2["backup_id"] in prune_res["kept_ids"]
    assert b1["backup_id"] in prune_res["quarantined"]
    assert (bkp_root / ".quarantine" / b1["backup_id"]).is_dir()


def test_phase6_backup_restore_and_security_access_control(clients, tmp_path, monkeypatch, request):
    """Fase 6: Restauración aislada preserva datos/fotos y los dashboards aplican control estricto de acceso."""
    import hashlib
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from backend.app.core.backups import restore_backup
    from backend.app.core.config import get_settings

    monkeypatch.setenv("BACKUP_DIRECTORY", str(tmp_path / "bkp-store"))
    get_settings.cache_clear()
    request.addfinalizer(get_settings.cache_clear)
    owner, a, b = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p6ent",
                "name": "Phase 6 Ent",
                "plan_id": "enterprise",
                "admin": "admin",
                "email": "p6ent@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )

    with TestClient(app) as tc_ent:
        assert tc_ent.post("/api/v1/auth/login", json={"usuario": "p6ent/admin", "password": PASSWORD}).status_code == 200
        # Upload a real PNG photo and attach it to an inventory item
        png_1x1 = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
            b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        up = tc_ent.post("/api/v1/inventario/fotos", files={"file": ("item.png", png_1x1, "image/png")})
        assert up.status_code == 201, up.text
        photo_url = up.json()["url"]
        cre = tc_ent.post(
            "/api/v1/inventario",
            json={
                "categoriaId": "laptops",
                "sku": "P6-0001",
                "qr": "QR-P6-0001",
                "ubicacion": "Almacén 1",
                "foto": photo_url,
                "descripcion": "Laptop Respaldo F6",
            },
        )
        assert cre.status_code == 201, cre.text

        # Unauthorized callers cannot trigger or verify backups
        anon = TestClient(app)
        try:
            assert anon.post("/api/v1/saas/backups/run").status_code == 401
            assert anon.get("/api/v1/saas/security").status_code == 401
            assert anon.get("/api/v1/saas/enterprise/security").status_code == 401
            assert anon.get("/uploads/../../backups/manifest.json").status_code in (401, 404)
        finally:
            anon.close()

        assert a.post("/api/v1/saas/backups/run").status_code == 403
        assert b.post("/api/v1/saas/backups/run").status_code == 403
        assert b.get("/api/v1/saas/enterprise/security").status_code == 403
        assert tc_ent.post("/api/v1/saas/backups/run").status_code == 403
        assert tc_ent.get("/api/v1/saas/security").status_code == 403

        # Trigger backup as owner via API
        run_res = owner.post("/api/v1/saas/backups/run")
        assert run_res.status_code == 201, run_res.text
        run_body = run_res.json()
        assert run_body["verified"] is True
        assert run_body["photos_count"] >= 1

        # El resultado global del simulacro solo se expone al propietario.
        from backend.app.core.backups import record_recovery_drill

        record_recovery_drill(
            backup_id=run_body["backup_id"], environment="isolated_test", status="passed",
            backup_duration_seconds=0.1, restore_duration_seconds=1, rto_observed_seconds=2,
            rpo_observed_lost_records=1, companies_restored=3, photos_restored=1,
            verified_sql=True, verified_api=True, verified_ui=True,
        )
        owner_sec = owner.get("/api/v1/saas/security").json()
        assert owner_sec["backups"]["last_recovery_drill"]["rpo_observed_lost_records"] == 1
        assert owner_sec["runtime_status"]["backups_supported"] is True
        assert owner_sec["backups"]["last_successful_backup"]["id"] == run_body["backup_id"]
        assert "restore" not in " ".join(owner_sec["backups"].get("history", [{}])[0].keys())

        # Verify enterprise dashboard shows ONLY p6ent's own slice
        ent_sec = tc_ent.get("/api/v1/saas/enterprise/security")
        assert ent_sec.status_code == 200
        ent_json = ent_sec.json()
        assert ent_json["backups"]["last_recovery_drill"] is None
        assert ent_json["backups"]["status"] == "active"
        assert ent_json["backups"]["last_backup"]["backup_id"] == run_body["backup_id"]
        assert ent_json["backups"]["last_backup"]["photos_count"] >= 1
        assert "beta" not in ent_sec.text and "alpha" not in ent_sec.text

        # Now restore the backup created on default backup directory into an isolated target
        restore_uploads = tmp_path / "restored_uploads"
        settings = get_settings()
        base_url = make_url(settings.database_url)
        occupied = tmp_path / "occupied_uploads"
        occupied.mkdir()
        marker = occupied / "existing.png"
        marker.write_bytes(b"existing file")
        with pytest.raises(RuntimeError, match="directorio de fotos"):
            restore_backup(
                run_body["backup_id"],
                target_database_url=settings.database_url,
                target_catalog_db="unused_destination",
                target_upload_dir=occupied,
            )
        assert marker.read_bytes() == b"existing file"
        if base_url.get_backend_name() == "mysql":
            tag = hashlib.sha256(run_body["backup_id"].encode()).hexdigest()[:6]
            rst_cat = f"invtenant_p6rstcat_{tag}"
            rst_pfx = f"invtenant_p6rst_{tag}_"
            adm = create_engine(base_url.set(database=None), isolation_level="AUTOCOMMIT")
            rst = restore_backup(
                run_body["backup_id"],
                target_database_url=base_url.set(database=None).render_as_string(hide_password=False),
                target_catalog_db=rst_cat,
                target_tenant_prefix=rst_pfx,
                target_upload_dir=restore_uploads,
            )
            try:
                assert rst["companies_restored"] >= 3
                assert rst["photos_restored"] >= 1
                p6_schema = rst_pfx + hashlib.sha256(b"p6ent").hexdigest()[:32]
                with adm.connect() as conn:
                    cnt = conn.execute(
                        text(f"SELECT count(*) FROM `{p6_schema}`.inventory_assets WHERE sku='P6-0001'")
                    ).scalar()
                    assert cnt == 1
            finally:
                with adm.connect() as conn:
                    for s in list(conn.execute(text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA")).scalars()):
                        if s == rst_cat or s.startswith(rst_pfx):
                            conn.execute(text(f"DROP DATABASE IF EXISTS `{s}`"))
                adm.dispose()
        else:
            rst_cat_file = tmp_path / "restored_catalog.db"
            rst_tenants_dir = tmp_path / "restored_tenants"
            rst = restore_backup(
                run_body["backup_id"],
                target_database_url="sqlite:///" + str(rst_cat_file),
                target_upload_dir=restore_uploads,
                target_tenant_dir=rst_tenants_dir,
            )
            assert rst["companies_restored"] >= 3
            assert rst["photos_restored"] >= 1
            import sqlite3
            conn = sqlite3.connect(str(rst_tenants_dir / "p6ent.db"))
            try:
                cnt = conn.execute("SELECT count(*) FROM inventory_assets WHERE sku='P6-0001'").fetchone()[0]
                assert cnt == 1
            finally:
                conn.close()

        # Verify restored PNG photo bytes match
        photo_fname = photo_url.split("/inventory/", 1)[1]
        assert (restore_uploads / "p6ent" / "inventory" / photo_fname).read_bytes() == png_1x1


def test_phase61_maintenance_window_pauses_writes_and_recovers_on_failure(clients, tmp_path):
    """Fase 6.1: Pausa de escrituras durante respaldo, lecturas vivas y recuperación garantizada ante fallos."""
    import threading
    from datetime import timedelta
    from backend.app.core.backups import create_backup
    from backend.app.core.maintenance import (
        BackupMaintenanceBusyError,
        _utcnow_naive,
        backup_maintenance_window,
        is_backup_maintenance_active,
    )
    from backend.app.platform import PlatformSession, SaasBackupMaintenance

    owner, _a, _b = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p61maint",
                "name": "Phase 6.1 Maint",
                "plan_id": "professional",
                "admin": "admin",
                "email": "p61maint@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    with TestClient(app) as tc_maint:
        assert tc_maint.post("/api/v1/auth/login", json={"usuario": "p61maint/admin", "password": PASSWORD}).status_code == 200
        bkp_root = tmp_path / "maint-bkp"
        entered = threading.Event()
        proceed = threading.Event()
        results: dict = {}

        def hook():
            entered.set()
            assert proceed.wait(timeout=10), "Timeout waiting inside maintenance hook"

        def run_bkp():
            results["bkp"] = create_backup(
                trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root, _maintenance_hook=hook
            )

        th = threading.Thread(target=run_bkp, daemon=True)
        th.start()
        assert entered.wait(timeout=10)
        try:
            assert is_backup_maintenance_active() is True
            # Concurrent writes MUST receive 503 with Retry-After while reads remain operational
            write_res = tc_maint.post("/api/v1/inventario", json=product(sku="MAINT-BLOCK", location="Almacén 1"))
            assert write_res.status_code == 503, write_res.text
            assert write_res.headers.get("retry-after") == "5"
            assert tc_maint.get("/api/v1/inventario").status_code == 200
            assert owner.get("/health").status_code == 200
            # Concurrent backup attempt fails safely with 409 busy
            assert owner.post("/api/v1/saas/backups/run").status_code == 409
        finally:
            proceed.set()
            th.join(timeout=15)

        assert results["bkp"]["verified"] is True
        assert is_backup_maintenance_active() is False
        assert tc_maint.post("/api/v1/inventario", json=product(sku="MAINT-AFTER", location="Almacén 1")).status_code == 201

        # Exception inside backup MUST release maintenance window immediately
        def exploding_hook():
            assert is_backup_maintenance_active() is True
            raise RuntimeError("Fallo simulado en mitad de respaldo")

        with pytest.raises(RuntimeError, match="Fallo simulado"):
            create_backup(trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root, _maintenance_hook=exploding_hook)
        assert is_backup_maintenance_active() is False
        assert tc_maint.post("/api/v1/inventario", json=product(sku="MAINT-REC", location="Almacén 1")).status_code == 201

        # Expired orphan row in saas_backup_maintenance MUST NOT leave system stuck permanently
        with PlatformSession.begin() as db:
            row = db.get(SaasBackupMaintenance, "backup")
            assert row is not None
            row.active = True
            row.owner_token = "dead-process-token"
            row.expires_at = _utcnow_naive() - timedelta(seconds=5)
        assert is_backup_maintenance_active() is False
        with backup_maintenance_window("bkp-20261129T000000Z-aaaa1111", actor="qa61"):
            assert is_backup_maintenance_active() is True
        assert is_backup_maintenance_active() is False
        with pytest.raises(BackupMaintenanceBusyError):
            with backup_maintenance_window("bkp-20261129T000001Z-bbbb2222", actor="qa61"):
                with backup_maintenance_window("bkp-20261129T000002Z-cccc3333", actor="qa61"):
                    pass


def test_phase61_concurrent_photo_replacement_keeps_backup_coherent_and_detects_incomplete(
    clients, tmp_path, monkeypatch, request
):
    """Fase 6.1: Escenario Codex (sustitución de foto durante respaldo) produce copia coherente y rechazo si incompleta."""
    import hashlib
    import json
    import tarfile
    import threading
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from backend.app.core.backups import (
        create_backup,
        list_backups,
        resolve_backup_encryption_key,
        restore_backup,
        verify_backup,
    )
    from backend.app.core.config import get_settings

    bkp_root = tmp_path / "photo-coherence-bkp"
    monkeypatch.setenv("BACKUP_DIRECTORY", str(bkp_root))
    get_settings.cache_clear()
    request.addfinalizer(get_settings.cache_clear)

    owner, _a, _b = clients
    assert (
        owner.post(
            "/api/v1/saas/companies",
            json={
                "id": "p61photo",
                "name": "Phase 6.1 Photo",
                "plan_id": "professional",
                "admin": "admin",
                "email": "p61photo@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 201
    )
    png_1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
        b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    png_2 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02\x00\x00\x00\x02"
        b"\x08\x02\x00\x00\x00\xfd\xd4\x9as\x00\x00\x00\x12IDATx\x9cc\xf8\xcf"
        b"\xc0\xc0\xc0\xc0\xc0\x00\x00\x1a\x03\x01\x01\xbc\x1a\x95\xba\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with TestClient(app) as tc_photo:
        assert tc_photo.post("/api/v1/auth/login", json={"usuario": "p61photo/admin", "password": PASSWORD}).status_code == 200
        up1 = tc_photo.post("/api/v1/inventario/fotos", files={"file": ("uno.png", png_1, "image/png")})
        assert up1.status_code == 201, up1.text
        url1 = up1.json()["url"]
        item = tc_photo.post(
            "/api/v1/inventario",
            json={**product(sku="P61-PHOTO", location="Almacén 1"), "foto": url1},
        )
        assert item.status_code == 201
        item_data = item.json()

        # Attempt concurrent photo replacement while backup runs inside maintenance window
        entered = threading.Event()
        allow_finish = threading.Event()
        replace_statuses: list[int] = []
        bkp_out: dict = {}

        def slow_hook():
            entered.set()
            assert allow_finish.wait(timeout=10)

        def do_bkp():
            bkp_out["res"] = create_backup(
                trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root, _maintenance_hook=slow_hook
            )

        th = threading.Thread(target=do_bkp, daemon=True)
        th.start()
        assert entered.wait(timeout=10)
        try:
            assert list_backups(backup_dir=bkp_root) == []
            up2 = tc_photo.post("/api/v1/inventario/fotos", files={"file": ("dos.png", png_2, "image/png")})
            replace_statuses.append(up2.status_code)
            upd = tc_photo.put(
                f"/api/v1/inventario/{item_data['id']}",
                json={**product(sku="P61-PHOTO", location="Almacén 1"), "foto": url1, "version": item_data["version"]},
            )
            replace_statuses.append(upd.status_code)
        finally:
            allow_finish.set()
            th.join(timeout=15)

        assert replace_statuses == [503, 503]
        res = bkp_out["res"]
        assert res["status"] == "completed"
        assert res["verified"] is True
        assert res["db_photo_coherent"] is True

        # Now forge an incomplete backup where photo tar lacks the referenced photo from SQL (even with valid SHA!)
        bundle = bkp_root / res["backup_id"]
        enc_key, _ = resolve_backup_encryption_key(bkp_root)
        manifest_path = bundle / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        photo_tar_rel = "photos/p61photo.tar.gz.enc"
        empty_tar_tmp = tmp_path / "empty.tar.gz"
        with tarfile.open(empty_tar_tmp, "w:gz"):
            pass
        nonce = b"123456789012"
        enc_empty = b"INVENC01" + nonce + AESGCM(enc_key).encrypt(nonce, empty_tar_tmp.read_bytes(), photo_tar_rel.encode())
        (bundle / photo_tar_rel).write_bytes(enc_empty)
        new_sha = hashlib.sha256(enc_empty).hexdigest()
        for f in manifest["files"]:
            if f["path"] == photo_tar_rel:
                f["sha256"] = new_sha
                f["size_bytes"] = len(enc_empty)
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        m_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        chk_lines = [f"{f['sha256']}  {f['path']}" for f in manifest["files"]]
        chk_lines.append(f"{m_sha}  manifest.json")
        (bundle / "checksums.sha256").write_text("\n".join(chk_lines) + "\n", encoding="utf-8")

        # Even with re-signed SHA-256, verify_backup MUST inspect dumped SQL vs tar and reject!
        incoh = verify_backup(res["backup_id"], backup_dir=bkp_root)
        assert incoh["verified"] is False
        assert incoh["integrity_status"] == "invalid"
        assert any("Incoherencia DB↔fotos" in msg for msg in incoh["mismatches"])
        with pytest.raises(RuntimeError, match="Restauración abortada"):
            restore_backup(
                res["backup_id"],
                target_database_url="sqlite:///" + str(tmp_path / "never.db"),
                target_upload_dir=tmp_path / "never_uploads",
                backup_dir=bkp_root,
            )

        from backend.app.core.backups import _resolve_upload_root

        photo_path = _resolve_upload_root() / "p61photo" / "inventory" / url1.rsplit("/", 1)[-1]
        held_photo = tmp_path / "held-photo.png"
        photo_path.rename(held_photo)
        try:
            missing = create_backup(trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root)
        finally:
            held_photo.rename(photo_path)
        assert missing["status"] == "invalid"
        assert missing["verified"] is False
        assert missing["db_photo_coherent"] is False


def test_phase61_safe_retention_preserves_valid_and_restore_verified_over_corrupt_latest(clients, tmp_path):
    """Fase 6.1: Retención separa copia reciente corrupta y conserva la anterior válida + la de restauración comprobada."""
    import hashlib
    import json
    import time
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from backend.app.core.backups import (
        apply_retention_policy,
        create_backup,
        restore_backup,
    )
    from backend.app.core.config import get_settings

    bkp_root = tmp_path / "safe-ret"
    b1 = create_backup(trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root)
    assert b1["verified"] is True

    # Mark b1 as restore-verified via an actual isolated restore (works on both SQLite and MySQL)
    settings = get_settings()
    base_url = make_url(settings.database_url)
    if base_url.get_backend_name() == "mysql":
        tag = hashlib.sha256(b1["backup_id"].encode()).hexdigest()[:6]
        rst_cat = f"invtenant_p61retcat_{tag}"
        rst_pfx = f"invtenant_p61ret_{tag}_"
        adm = create_engine(base_url.set(database=None), isolation_level="AUTOCOMMIT")
        try:
            rst = restore_backup(
                b1["backup_id"],
                target_database_url=base_url.set(database=None).render_as_string(hide_password=False),
                target_catalog_db=rst_cat,
                target_tenant_prefix=rst_pfx,
                target_upload_dir=tmp_path / "rst1_up",
                backup_dir=bkp_root,
            )
            assert rst["verified_sha256"] is True
        finally:
            with adm.connect() as conn:
                for s in list(conn.execute(text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA")).scalars()):
                    if s == rst_cat or s.startswith(rst_pfx):
                        conn.execute(text(f"DROP DATABASE IF EXISTS `{s}`"))
            adm.dispose()
    else:
        rst = restore_backup(
            b1["backup_id"],
            target_database_url="sqlite:///" + str(tmp_path / "rst1.db"),
            target_upload_dir=tmp_path / "rst1_up",
            target_tenant_dir=tmp_path / "rst1_t",
            backup_dir=bkp_root,
        )
        assert rst["verified_sha256"] is True

    time.sleep(1.05)
    b2 = create_backup(trigger_type="scheduled", actor="scheduler", verify=True, backup_dir=bkp_root)
    assert b2["verified"] is True

    # Tamper newest b2! Retention with keep_count=1 must quarantine b2 and KEEP valid b1!
    m2 = json.loads((bkp_root / b2["backup_id"] / "manifest.json").read_text(encoding="utf-8"))
    (bkp_root / b2["backup_id"] / m2["files"][0]["path"]).write_bytes(b"tampered-newest")

    ret1 = apply_retention_policy(keep_count=1, keep_days=30, backup_dir=bkp_root)
    assert b2["backup_id"] in ret1["quarantined"]
    assert b1["backup_id"] in ret1["kept_ids"]
    assert (bkp_root / b1["backup_id"]).is_dir()
    assert (bkp_root / ".quarantine" / b2["backup_id"]).is_dir()

    # Now create b3 (newest valid) and b4 (even newer valid); keep_count=1 must keep BOTH b4 (latest valid) and b1 (restore-verified)!
    time.sleep(1.05)
    b3 = create_backup(trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root)
    time.sleep(1.05)
    b4 = create_backup(trigger_type="manual", actor="qa61", verify=True, backup_dir=bkp_root)
    ret2 = apply_retention_policy(keep_count=1, keep_days=30, backup_dir=bkp_root)
    assert b4["backup_id"] in ret2["kept_ids"]
    assert b1["backup_id"] in ret2["kept_ids"]
    assert b3["backup_id"] in ret2["deleted"]


def test_phase61_legacy_dsn_sanitization_rejection_and_aes_encryption(clients, tmp_path, monkeypatch):
    """Fase 6.1: Saneamiento de DSN legado en MySQL, rechazo de DSN externo, y cifrado AES-256-GCM con clave externa."""
    from sqlalchemy.engine import make_url
    from backend.app.core.backups import (
        _assert_no_secrets,
        _sanitize_company_database_url,
        resolve_backup_encryption_key,
    )

    live_url = make_url("mysql+pymysql://inventario_app:SuperSecretPass!@127.0.0.1:3308/inventario_catalog")

    # 1. Synthetic legacy DSN on same host/port with credentials MUST sanitize to mysql-tenant:<schema>
    sanitized = _sanitize_company_database_url(
        "mysql+pymysql://legacy_user:LegacySecret123!@localhost:3308/invtenant_abc123",
        company_id="legacy-co",
        backend_type="mysql",
        live_url=live_url,
        catalog_name="inventario_catalog",
    )
    assert sanitized == "mysql-tenant:invtenant_abc123"
    assert "LegacySecret123!" not in sanitized

    # 2. External unsanitizable legacy DSN MUST reject backup generation
    with pytest.raises(ValueError, match="otro servidor"):
        _sanitize_company_database_url(
            "mysql+pymysql://ext_user:ExtSecret999!@db-externo.ejemplo.com:3306/otro_tenant",
            company_id="external-co",
            backend_type="mysql",
            live_url=live_url,
            catalog_name="inventario_catalog",
        )

    # 3. _assert_no_secrets rejects embedded DSN credentials in SQL
    with pytest.raises(RuntimeError, match="DSN con usuario y contraseña"):
        _assert_no_secrets("INSERT INTO saas_companies VALUES ('x', 'mysql+pymysql://u:Pass123@host/db');")

    # 4. Encryption key cannot live inside backup directory
    bkp_root = tmp_path / "enc-root"
    bkp_root.mkdir()
    key_inside = bkp_root / "bad.key"
    from backend.app.core.config import get_settings

    old_file = get_settings().backup_encryption_key_file
    try:
        object.__setattr__(get_settings(), "backup_encryption_key_file", str(key_inside))
        with pytest.raises(RuntimeError, match="dentro del directorio de respaldos"):
            resolve_backup_encryption_key(bkp_root)
    finally:
        object.__setattr__(get_settings(), "backup_encryption_key_file", old_file)

    # 4b. Encrypted bundle rejects wrong decryption key and verifies clean restore when valid
    from backend.app.core.backups import _decrypt_file_bytes, apply_retention_policy, create_backup, verify_backup
    enc_dir_sw = tmp_path / "sw-bkp"
    sw_res = create_backup(trigger_type="manual", actor="qa61-enc", verify=True, backup_dir=enc_dir_sw)
    assert sw_res["verified"] is True
    assert sw_res["encryption"]["algorithm"] == "AES-256-GCM"
    first_enc = next((enc_dir_sw / sw_res["backup_id"]).glob("*.enc"))
    assert first_enc.read_bytes().startswith(b"INVENC01")
    with pytest.raises(ValueError, match="descifrar"):
        _decrypt_file_bytes(first_enc, key=b"x" * 32, aad=first_enc.name)

    import base64

    configured_settings = get_settings()
    with monkeypatch.context() as temporary_key:
        temporary_key.setattr(
            configured_settings, "backup_encryption_key", base64.urlsafe_b64encode(b"x" * 32).decode()
        )
        unavailable = verify_backup(sw_res["backup_id"], backup_dir=enc_dir_sw)
        assert unavailable["verified"] is False
        assert unavailable["integrity_status"] == "unavailable"
        with pytest.raises(RuntimeError, match="Retención suspendida"):
            apply_retention_policy(keep_count=1, backup_dir=enc_dir_sw)
        assert first_enc.is_file()
        assert not (enc_dir_sw / ".quarantine").exists()

    missing_key_file = tmp_path / "missing-backup.key"
    with monkeypatch.context() as temporary_key:
        temporary_key.setattr(configured_settings, "backup_encryption_key", "")
        temporary_key.setattr(configured_settings, "backup_encryption_key_file", str(missing_key_file))
        assert verify_backup(sw_res["backup_id"], backup_dir=enc_dir_sw)["integrity_status"] == "unavailable"
        assert not missing_key_file.exists()
        with pytest.raises(RuntimeError, match="no está disponible"):
            apply_retention_policy(keep_count=1, backup_dir=enc_dir_sw)
        missing_key_file.write_text(base64.urlsafe_b64encode(b"x" * 32).decode(), encoding="utf-8")
        missing_key_file.chmod(0o644)
        with pytest.raises(RuntimeError, match="modo 0600"):
            resolve_backup_encryption_key(enc_dir_sw, initialize=False)
        assert first_enc.is_file()
    assert verify_backup(sw_res["backup_id"], backup_dir=enc_dir_sw)["verified"] is True

    # 5. End-to-end check on active backend: when MySQL is configured, a synthetic legacy DSN row is sanitized inside encrypted SQL
    import gzip
    from backend.app.platform import Company, PlatformSession

    settings = get_settings()
    base_url = make_url(settings.database_url)
    if base_url.get_backend_name() == "mysql":
        enc_dir = tmp_path / "mysql-leg-bkp"
        legacy_secret = "LegacyDsnSecret987!"
        with PlatformSession.begin() as db:
            comp = db.get(Company, "p61maint") or db.get(Company, "p6ent")
            assert comp is not None
            orig_ref = comp.database_url
            schema = orig_ref.split(":", 1)[1] if orig_ref.startswith("mysql-tenant:") else make_url(orig_ref).database
            comp.database_url = (
                f"mysql+pymysql://legacy_u:{legacy_secret}@{base_url.host or '127.0.0.1'}:{base_url.port or 3306}/{schema}"
            )
            cid_target = comp.id
        try:
            res = create_backup(trigger_type="manual", actor="qa61-dsn", verify=True, backup_dir=enc_dir)
            assert res["verified"] is True
            key_bytes, _ = resolve_backup_encryption_key(enc_dir)
            cat_enc = enc_dir / res["backup_id"] / "catalog.sql.gz.enc"
            assert legacy_secret.encode() not in cat_enc.read_bytes()
            sql_text = gzip.decompress(_decrypt_file_bytes(cat_enc, key=key_bytes, aad="catalog.sql.gz.enc")).decode("utf-8")
            assert legacy_secret not in sql_text
            assert f"mysql-tenant:{schema}" in sql_text
        finally:
            with PlatformSession.begin() as db:
                comp = db.get(Company, cid_target)
                if comp is not None:
                    comp.database_url = orig_ref


def test_phase61_tls_config_and_connection_budget_accounting():
    """Fase 6.1: Cliente MySQL respeta opciones TLS / Azure Flexible Server y valida presupuesto de conexiones."""
    import ssl
    from sqlalchemy.engine import make_url
    from backend.app.core.mysql_tenants import build_pymysql_ssl_args, strip_ssl_query_params

    azure_url = make_url(
        "mysql+pymysql://adm:pw@mi-servidor.mysql.database.azure.com:3306/inventario_catalog?ssl_mode=VERIFY_IDENTITY"
    )
    ssl_args = build_pymysql_ssl_args(azure_url)
    assert "ssl" in ssl_args
    ctx = ssl_args["ssl"]
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True

    cleaned = strip_ssl_query_params(azure_url)
    assert "ssl_mode" not in dict(cleaned.query)

    verify_ca_url = make_url("mysql+pymysql://u:p@db.internal:3306/cat?ssl_mode=VERIFY_CA")
    ctx_ca = build_pymysql_ssl_args(verify_ca_url)["ssl"]
    assert ctx_ca.verify_mode == ssl.CERT_REQUIRED
    assert ctx_ca.check_hostname is False

    local_url = make_url("mysql+pymysql://u:p@127.0.0.1:3308/inventario_catalog?charset=utf8mb4")
    assert build_pymysql_ssl_args(local_url) == {}


def test_azure_tenant_engine_passes_identity_verification_to_pymysql(monkeypatch):
    from contextlib import nullcontext
    import ssl
    from types import SimpleNamespace

    from backend.app import platform
    from backend.app.core import tenancy

    tenant = "azure-tls-fixture"
    company = SimpleNamespace(
        database_url="mysql+pymysql://example@mysql-fixture.mysql.database.azure.com/fixture?ssl_mode=VERIFY_IDENTITY"
    )
    monkeypatch.setattr(
        platform, "PlatformSession", lambda: nullcontext(SimpleNamespace(get=lambda model, key: company))
    )
    monkeypatch.setattr(tenancy, "engines", {})
    monkeypatch.setattr(tenancy, "_engine_meta", {})
    monkeypatch.setattr(tenancy, "_initialized_tenants", {tenant})

    engine_factory = tenancy.create_engine
    arguments = {}

    def capture_engine(url, **kwargs):
        arguments.update(kwargs)
        return engine_factory(url, **kwargs)

    monkeypatch.setattr(tenancy, "create_engine", capture_engine)
    engine = tenancy.tenant_engine(tenant)
    try:
        context = arguments["connect_args"]["ssl"]
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname is True
        assert "ssl_mode" not in engine.url.query
    finally:
        engine.dispose()


def test_phase61_isolated_automated_scheduler_execution(clients, tmp_path):
    """Fase 6.1: Ejecución automática real del script programado en entorno aislado sin navegador."""
    import json
    import subprocess
    import sys
    from backend.app.core.config import PROJECT_ROOT

    iso_cat = tmp_path / "sched_cat.db"
    iso_ten = tmp_path / "sched_tenants"
    iso_bkp = tmp_path / "sched_backups"
    iso_up = tmp_path / "sched_uploads"
    iso_key = tmp_path / "sched_keys" / "backup.key"
    iso_ten.mkdir(parents=True)
    iso_up.mkdir(parents=True)

    env = {
        **os.environ,
        "ENVIRONMENT": "development",
        "MYSQL_PASSWORD": "",
        "DATABASE_URL_OVERRIDE": "",
        "SQLITE_PATH": str(iso_cat),
        "TENANT_DIRECTORY": str(iso_ten),
        "UPLOAD_DIRECTORY": str(iso_up),
        "BACKUP_DIRECTORY": str(iso_bkp),
        "BACKUP_ENCRYPTION_KEY_FILE": str(iso_key),
        "BACKUP_RETENTION_COUNT": "1",
        "SECRET_KEY": "s" * 48,
        "INITIAL_ADMIN_PASSWORD": "SchedTestPassword123!",
        "BACKUP_PYTHON_BIN": sys.executable,
    }
    # Bootstrap minimal catalog schema in isolated sqlite once via Python CLI migrate_catalog
    subprocess.run(
        [sys.executable, "-c", "from backend.app.platform import migrate_catalog; migrate_catalog()"],
        cwd=str(PROJECT_ROOT),
        env=env,
        check=True,
    )
    proc = subprocess.run(
        ["bash", str(PROJECT_ROOT / "scripts" / "backup_scheduler_loop.sh")],
        cwd=str(PROJECT_ROOT),
        env={**env, "INTERVAL_SECONDS": "2", "MAX_RUNS": "2"},
        check=True,
        capture_output=True,
        text=True,
    )
    # Two cycles run cleanly without any browser open, leaving 1 retained encrypted backup (keep_count=1)
    list_proc = subprocess.run(
        [sys.executable, "-m", "backend.scripts.backup_cli", "list", "--backup-dir", str(iso_bkp)],
        cwd=str(PROJECT_ROOT),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    listed = json.loads(list_proc.stdout)
    assert len(listed) == 1
    assert listed[0]["trigger_type"] == "scheduled"
    bundle_dir = iso_bkp / listed[0]["backup_id"]
    enc_files = list(bundle_dir.glob("*.enc"))
    assert enc_files
    assert not enc_files[0].read_bytes().startswith(b"\x1f\x8b")
    assert enc_files[0].read_bytes().startswith(b"INVENC01")
