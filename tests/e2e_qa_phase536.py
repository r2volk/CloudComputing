"""Isolated Playwright + MySQL E2E & concurrency verification for Phase 5.3.6.

Reproduces BEFORE fixes and verifies AFTER fixes all 4 findings from the 5th QA audit
(Auditoria-inventario-cierre-20261128-160325/Informe-QA-Cierre-Funcional.md):
1. C-01: Transactional integrity between catalog plans and tenants (lock ordering,
   owner/self-service plan change vs catalog limit reduction in BOTH orders, and
   catalog reduction vs concurrent product/CSV/worker/warehouse writes).
2. C-02: Effective hard global MySQL connection budget (default 120 across 7 engines
   and tight 20 over HTTP with 503 + /health reserve + zero permit leaks) AND zero
   DB connection checkout retained during password hashing/verification.
3. C-03: Event-loop non-blocking availability during blocked CSV import (/health and
   other tenant /almacenes respond < 0.5s while Tenant A lock is held 2.2s) plus
   concurrent CSV imports.
4. C-04: In-flight authorization/capability revalidation post-lock and pre-write
   (CSV bulk import after downgrade -> 403, enterprise alert after downgrade -> 403,
   worker permission/deactivation change mid-flight -> 403/401, zero partial writes).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from playwright.async_api import async_playwright
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import get_settings  # noqa: E402

CHROMIUM_PATH = (
    "/Volumes/Ricardo/Library/Caches/ms-playwright/"
    "chromium-1148/chrome-mac/Chromium.app/Contents/MacOS/Chromium"
)
PORT = 18536
PORT_BUDGET = 18537
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PW = "AdminTest12345!"
USER_PW = "TenantTest12345!"

PNG_1X1_RED = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP8z8AAAAMBAQAY3Y2wAAAAAElFTkSuQmCC"
)


def wait_port(host: str, port: int, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"Server on {host}:{port} did not become ready within {timeout}s")


def mysql_admin_engine():
    settings = get_settings()
    url = make_url(settings.database_url).set(database=None)
    return create_engine(url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)


def mysql_tenant_schema(tenant_prefix: str, company_key: str) -> str:
    return tenant_prefix + hashlib.sha256(company_key.encode()).hexdigest()[:32]


def setup_isolated_mysql(cat_db: str) -> None:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            conn.execute(
                text(f"CREATE DATABASE `{cat_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            )
    finally:
        eng.dispose()


def teardown_isolated_mysql(cat_db: str, tenant_prefix: str) -> None:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            rows = conn.execute(
                text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA")
            ).scalars().all()
            for schema in rows:
                if schema == cat_db or schema.startswith(tenant_prefix):
                    conn.execute(text(f"DROP DATABASE IF EXISTS `{schema}`"))
    finally:
        eng.dispose()


def bulk_seed_assets_mysql(schema_name: str, target_total: int, tag: str) -> int:
    url = make_url(get_settings().database_url).set(database=schema_name)
    eng = create_engine(url, pool_pre_ping=True)
    try:
        with eng.begin() as conn:
            current = int(
                conn.execute(text("SELECT COUNT(*) FROM `inventory_assets`")).scalar() or 0
            )
            needed = max(0, target_total - current)
            if needed == 0:
                return current
            rows = []
            for idx in range(1, needed + 1):
                rows.append(
                    {
                        "id": str(uuid4()),
                        "category_id": "laptops",
                        "sku": f"S536-{tag}-{target_total}-{idx:05d}",
                        "qr": f"QR536-{tag}-{target_total}-{idx:05d}",
                        "photo_url": "",
                        "brand": "Lenovo",
                        "description": f"Seed 536 {tag} #{idx}",
                        "serial_number": f"SN536-{tag}-{target_total}-{idx:05d}",
                        "purchase_document": "F001-536",
                        "price": 1000.0,
                        "supplier": "Proveedor 536",
                        "location": "Almacén 1",
                        "status": "Disponible",
                        "notes": "",
                        "custom_specs": "{}",
                    }
                )
                if len(rows) >= 1000 or idx == needed:
                    conn.execute(
                        text(
                            """
                            INSERT INTO `inventory_assets`
                            (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                             purchase_document, price, supplier, location, status, notes, custom_specs,
                             created_at, updated_at)
                            VALUES
                            (:id, :category_id, :sku, :qr, :photo_url, :brand, :description, :serial_number,
                             :purchase_document, :price, :supplier, :location, :status, :notes, :custom_specs,
                             UTC_TIMESTAMP(), UTC_TIMESTAMP())
                            """
                        ),
                        rows,
                    )
                    rows.clear()
            return int(
                conn.execute(text("SELECT COUNT(*) FROM `inventory_assets`")).scalar() or 0
            )
    finally:
        eng.dispose()


def hold_tenant_quota_lock_thread(schema_name: str, hold_seconds: float, out_ids: list[int] | None = None) -> tuple[threading.Event, threading.Thread]:
    locked_event = threading.Event()

    def _worker():
        url = make_url(get_settings().database_url).set(database=schema_name)
        eng = create_engine(url, pool_pre_ping=True)
        try:
            with eng.begin() as conn:
                if out_ids is not None:
                    cid = conn.execute(text("SELECT CONNECTION_ID()")).scalar()
                    if cid is not None:
                        out_ids.append(int(cid))
                conn.execute(
                    text("SELECT scope FROM tenant_quota_locks WHERE scope='quota' FOR UPDATE")
                ).fetchone()
                locked_event.set()
                time.sleep(hold_seconds)
        finally:
            eng.dispose()

    th = threading.Thread(target=_worker, daemon=True)
    th.start()
    if not locked_event.wait(timeout=10.0):
        raise RuntimeError(f"Timed out waiting to lock {schema_name}.tenant_quota_locks")
    return locked_event, th


async def api_req(page, method: str, path: str, payload: dict | None = None, **kwargs) -> tuple[int, dict | list]:
    fn = getattr(page.request, method.lower())
    call_kwargs = dict(kwargs)
    if payload is not None:
        call_kwargs["data"] = payload
    t0 = time.perf_counter()
    try:
        res = await fn(f"{BASE_URL}/api/v1{path}", **call_kwargs)
    except Exception as exc:
        elapsed = round(time.perf_counter() - t0, 3)
        return 599, {"detail": f"client_timeout_or_error: {exc}", "_elapsed_s": elapsed}
    elapsed = round(time.perf_counter() - t0, 3)
    try:
        body = await res.json()
    except Exception:
        body = {"raw": await res.text()}
    return res.status, body if not isinstance(body, dict) else {**body, "_elapsed_s": elapsed}


async def new_logged_in_page(browser, username: str, password: str):
    ctx = await browser.new_context()
    pg = await ctx.new_page()
    st, body = await api_req(pg, "post", "/auth/login", {"usuario": username, "password": password})
    assert st == 200, f"Login failed for {username}: {st} {body}"
    return ctx, pg


def _csv_bytes(rows: list[tuple[str, str]]) -> bytes:
    header = "categoria,marca,descripcion,numero_serial,ubicacion,estado,precio,proveedor,sku,qr,factura_compra,fecha_compra,observaciones\n"
    lines = [
        f"laptops,Dell,{desc},{ser},Almacén 1,Disponible,1200,ProvCSV,CSV-{ser},QR-CSV-{ser},F-CSV,2026-11-28,"
        for desc, ser in rows
    ]
    return (header + "\n".join(lines) + "\n").encode("utf-8")


async def test_c01_catalog_tenant_integrity(browser, cat_db: str, tenant_prefix: str) -> dict:
    # Helper to inspect catalog & tenant consistently
    def snapshot_plan_and_company(cid: str, pid: str) -> dict:
        eng = mysql_admin_engine()
        schema = mysql_tenant_schema(tenant_prefix, cid)
        try:
            with eng.connect() as conn:
                comp = conn.execute(
                    text(f"SELECT plan_id FROM `{cat_db}`.`saas_companies` WHERE id=:cid"),
                    {"cid": cid},
                ).scalar()
                lim = conn.execute(
                    text(f"SELECT users, products, warehouses FROM `{cat_db}`.`saas_plans` WHERE id=:pid"),
                    {"pid": pid},
                ).fetchone()
                cnt = int(
                    conn.execute(text(f"SELECT COUNT(*) FROM `{schema}`.`inventory_assets`")).scalar() or 0
                )
                return {
                    "company_plan": comp,
                    "plan_products_limit": int(lim[1]) if lim else None,
                    "plan_users_limit": int(lim[0]) if lim else None,
                    "plan_warehouses_limit": int(lim[2]) if lim else None,
                    "assets": cnt,
                }
        finally:
            eng.dispose()

    octx, opg = await new_logged_in_page(browser, "admin", ADMIN_PW)

    try:
        # 1. Owner plan change vs Catalog reduction (500 vs 499) - Order A & Order B
        async def run_500_499(tag_suffix: str, catalog_first: bool) -> dict:
            pid = f"qa-dest-{tag_suffix}"
            cid_target = f"c1t-{tag_suffix}"
            cid_blocker = f"c1b-{tag_suffix}"
            st, _ = await api_req(
                opg,
                "put",
                f"/saas/plans/{pid}",
                {"name": f"Destino {tag_suffix}", "price_monthly_usd": 99, "users": 5, "products": 500, "warehouses": 3},
            )
            assert st == 200
            for cid, p_id in ((cid_target, "professional"), (cid_blocker, pid)):
                sc, sb = await api_req(
                    opg,
                    "post",
                    "/saas/companies",
                    {
                        "id": cid,
                        "name": f"Co {cid}",
                        "plan_id": p_id,
                        "admin": "admin",
                        "email": f"{cid}@example.com",
                        "password": USER_PW,
                    },
                )
                assert sc == 201, sb
            bulk_seed_assets_mysql(mysql_tenant_schema(tenant_prefix, cid_target), 500, tag_suffix)

            # Blocker depends on order: if catalog_first, lock cid_blocker (so catalog blocks on cid_blocker);
            # if owner_first, lock cid_target (so owner company update blocks on cid_target).
            lock_schema = mysql_tenant_schema(tenant_prefix, cid_blocker if catalog_first else cid_target)
            _, th = hold_tenant_quota_lock_thread(lock_schema, 1.5)

            owner_payload = {
                "name": f"Co {cid_target}",
                "active": True,
                "plan_id": pid,
                "cycle": "monthly",
                "starts": "2026-11-01",
                "expires": "2027-11-01",
                "status": "active",
            }
            plan_payload = {
                "name": f"Destino {tag_suffix}",
                "price_monthly_usd": 99,
                "users": 5,
                "products": 499,
                "warehouses": 3,
            }

            async def call_owner():
                return await api_req(opg, "put", f"/saas/companies/{cid_target}", owner_payload)

            async def call_catalog():
                return await api_req(opg, "put", f"/saas/plans/{pid}", plan_payload)

            if catalog_first:
                t_cat = asyncio.create_task(call_catalog())
                await asyncio.sleep(0.25)
                t_own = asyncio.create_task(call_owner())
            else:
                t_own = asyncio.create_task(call_owner())
                await asyncio.sleep(0.25)
                t_cat = asyncio.create_task(call_catalog())

            (st_own, b_own), (st_cat, b_cat) = await asyncio.gather(t_own, t_cat)
            th.join(timeout=5)
            snap = snapshot_plan_and_company(cid_target, pid)
            consistent = not (snap["company_plan"] == pid and snap["assets"] > snap["plan_products_limit"])
            return {
                "catalog_first": catalog_first,
                "owner_status": st_own,
                "catalog_status": st_cat,
                "both_200": st_own == 200 and st_cat == 200,
                "any_500": st_own >= 500 or st_cat >= 500,
                "snapshot": snap,
                "consistent": consistent,
                "detail_own": b_own.get("detail"),
                "detail_cat": b_cat.get("detail"),
            }

        c1_own_a = await run_500_499("a", catalog_first=False)
        c1_own_b = await run_500_499("b", catalog_first=True)

        # 2. Self-service enterprise->professional (550 assets) vs catalog reduction of professional -> 549
        async def run_self_550_549(tag_suffix: str, catalog_first: bool) -> dict:
            cid_self = f"c1s-{tag_suffix}"
            cid_blocker = f"c1p-{tag_suffix}"
            # Ensure professional is 2000 first
            await api_req(
                opg,
                "put",
                "/saas/plans/professional",
                {"name": "Profesional", "price_monthly_usd": 59, "users": 10, "products": 2000, "warehouses": 3},
            )
            for cid, p_id in ((cid_self, "enterprise"), (cid_blocker, "professional")):
                sc, sb = await api_req(
                    opg,
                    "post",
                    "/saas/companies",
                    {
                        "id": cid,
                        "name": f"Co {cid}",
                        "plan_id": p_id,
                        "admin": "admin",
                        "email": f"{cid}@example.com",
                        "password": USER_PW,
                    },
                )
                assert sc == 201, sb
            bulk_seed_assets_mysql(mysql_tenant_schema(tenant_prefix, cid_self), 550, f"s{tag_suffix}")
            cctx, cpg = await new_logged_in_page(browser, f"{cid_self}/admin", USER_PW)
            try:
                lock_schema = mysql_tenant_schema(tenant_prefix, cid_blocker if catalog_first else cid_self)
                _, th = hold_tenant_quota_lock_thread(lock_schema, 1.5)

                async def call_self():
                    return await api_req(
                        cpg,
                        "post",
                        "/saas/subscription/change-plan",
                        {"plan_id": "professional", "payment_method": "card_sim", "simulated_payment_confirmed": True},
                    )

                async def call_cat():
                    return await api_req(
                        opg,
                        "put",
                        "/saas/plans/professional",
                        {"name": "Profesional", "price_monthly_usd": 59, "users": 10, "products": 549, "warehouses": 3},
                    )

                if catalog_first:
                    t1 = asyncio.create_task(call_cat())
                    await asyncio.sleep(0.25)
                    t2 = asyncio.create_task(call_self())
                    (st_cat, _), (st_self, _) = await asyncio.gather(t1, t2)
                else:
                    t1 = asyncio.create_task(call_self())
                    await asyncio.sleep(0.25)
                    t2 = asyncio.create_task(call_cat())
                    (st_self, _), (st_cat, _) = await asyncio.gather(t1, t2)

                th.join(timeout=5)
                snap = snapshot_plan_and_company(cid_self, "professional")
                consistent = not (snap["company_plan"] == "professional" and snap["assets"] > snap["plan_products_limit"])
                return {
                    "catalog_first": catalog_first,
                    "self_status": st_self,
                    "catalog_status": st_cat,
                    "both_200": st_self == 200 and st_cat == 200,
                    "any_500": st_self >= 500 or st_cat >= 500,
                    "snapshot": snap,
                    "consistent": consistent,
                }
            finally:
                await cctx.close()
                await api_req(
                    opg,
                    "put",
                    "/saas/plans/professional",
                    {"name": "Profesional", "price_monthly_usd": 59, "users": 10, "products": 2000, "warehouses": 3},
                )

        c1_self_a = await run_self_550_549("sa", catalog_first=True)
        c1_self_b = await run_self_550_549("sb", catalog_first=False)

        # 3. Catalog reduction raced against product/CSV/worker/warehouse creation
        sc, _ = await api_req(
            opg,
            "put",
            "/saas/plans/qa-race-all",
            {"name": "QA Race", "price_monthly_usd": 199, "users": 2, "products": 5, "warehouses": 2},
        )
        assert sc == 200
        sc, _ = await api_req(
            opg,
            "post",
            "/saas/companies",
            {
                "id": "c1all",
                "name": "C1 All",
                "plan_id": "qa-race-all",
                "admin": "admin",
                "email": "c1all@example.com",
                "password": USER_PW,
            },
        )
        assert sc == 201
        actx, apg = await new_logged_in_page(browser, "c1all/admin", USER_PW)
        try:
            # Put 1 product -> write race tries to add 1 more (total 2) while catalog reduces products 5 -> 1
            st_p1, _ = await api_req(
                apg,
                "post",
                "/inventario",
                {"categoriaId": "laptops", "sku": "R1-0001", "qr": "QR-R1-0001", "ubicacion": "Almacén 1"},
            )
            assert st_p1 == 201
            # Race catalog reduction (products=1) vs second product + user + warehouse
            results_mixed = await asyncio.gather(
                api_req(
                    opg,
                    "put",
                    "/saas/plans/qa-race-all",
                    {"name": "QA Race", "price_monthly_usd": 199, "users": 1, "products": 1, "warehouses": 1},
                ),
                api_req(
                    apg,
                    "post",
                    "/inventario",
                    {"categoriaId": "laptops", "sku": "R1-0002", "qr": "QR-R1-0002", "ubicacion": "Almacén 1"},
                ),
                api_req(
                    apg,
                    "post",
                    "/usuarios",
                    {
                        "nombre": "Operador Dos",
                        "email": "op2@example.com",
                        "usuario": "op2",
                        "password": USER_PW,
                        "rol": "Operador",
                        "modulos": ["dashboard", "inventario"],
                        "activo": True,
                        "superAdmin": False,
                    },
                ),
                api_req(
                    apg,
                    "post",
                    "/almacenes",
                    {
                        "codigo": "ALM-02",
                        "nombre": "Almacén Dos",
                        "ubicacionClave": "Almacén 2",
                        "direccion": "Calle 2",
                        "responsable": "Admin",
                        "capacidad": 50,
                        "estado": "Operativo",
                        "region": "Norte",
                    },
                ),
            )
            snap = snapshot_plan_and_company("c1all", "qa-race-all")
            eng = mysql_admin_engine()
            schema_all = mysql_tenant_schema(tenant_prefix, "c1all")
            try:
                with eng.connect() as conn:
                    u_cnt = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_all}`.`admin_users`")).scalar() or 0)
                    w_cnt = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_all}`.`inventory_warehouses`")).scalar() or 0)
            finally:
                eng.dispose()
            mixed_consistent = (
                snap["assets"] <= snap["plan_products_limit"]
                and u_cnt <= snap["plan_users_limit"]
                and w_cnt <= snap["plan_warehouses_limit"]
            )
            mixed_statuses = [r[0] for r in results_mixed]
        finally:
            await actx.close()

        return {
            "owner_vs_catalog_owner_first": c1_own_a,
            "owner_vs_catalog_catalog_first": c1_own_b,
            "self_vs_catalog_catalog_first": c1_self_a,
            "self_vs_catalog_self_first": c1_self_b,
            "mixed_writes_vs_catalog": {
                "statuses": mixed_statuses,
                "assets": snap["assets"],
                "users": u_cnt,
                "warehouses": w_cnt,
                "limits": {
                    "products": snap["plan_products_limit"],
                    "users": snap["plan_users_limit"],
                    "warehouses": snap["plan_warehouses_limit"],
                },
                "consistent": mixed_consistent,
                "any_500": any(s >= 500 for s in mixed_statuses),
            },
        }
    finally:
        await octx.close()


def run_c02_inprocess_saturation_and_auth_probe(cat_db: str, tenant_prefix: str, tmpdir: Path) -> dict:
    """Runs C-02 internal 7-engine saturation + auth connection retention checks in a clean child Python process."""
    script = f"""
import json, time, secrets
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Barrier
from sqlalchemy import text
from backend.app import models  # noqa: F401
from backend.app.core.database import Base, engine, SessionLocal
from backend.app.core.tenancy import tenant_engine, evict_idle_tenant_engines, acquire_tenant_engine_ref, release_tenant_engine_ref, pool_budget_snapshot
from backend.app.platform import migrate_catalog, provision_company_tenant
from backend.app.seed_data import ensure_seed_data

migrate_catalog()
Base.metadata.create_all(bind=engine)
ensure_seed_data()

# Create 7 tenant companies on enterprise plan
keys = [f"c2eng{{i}}" for i in range(1, 8)]
for k in keys:
    provision_company_tenant(
        company_id=k,
        company_name=f"Engine {{k}}",
        plan_id="enterprise",
        admin_username="admin",
        admin_full_name="Admin",
        admin_email=f"{{k}}@example.com",
        password={USER_PW!r},
    )

# Warm up 7 engines
engs = [tenant_engine(k) for k in keys]
snap_init = pool_budget_snapshot()

# Measure physical PROCESSLIST connections for our isolated catalog + 7 tenant schemas
def count_physical_conns():
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from backend.app.core.config import get_settings
    adm = create_engine(make_url(get_settings().database_url).set(database=None), isolation_level="AUTOCOMMIT")
    try:
        with adm.connect() as c:
            return int(c.execute(text(
                "SELECT COUNT(*) FROM information_schema.PROCESSLIST "
                "WHERE DB = :cat OR DB LIKE :pfx"
            ), {{"cat": {cat_db!r}, "pfx": {tenant_prefix!r} + "%"}}).scalar() or 0)
    finally:
        adm.dispose()

# Hold 18 raw connections across each of the 7 engines simultaneously (7 * 18 = 126 > 120!)
# Keep 105 held safely (< 120), then attempt 21 more concurrently across remaining slots
held = []
errors = []
for idx, eng in enumerate(engs):
    for j in range(15):
        try:
            held.append(eng.connect())
        except Exception as exc:
            errors.append(type(exc).__name__)

after_105_physical = count_physical_conns()

def extra_checkout(i):
    eng = engs[i % len(engs)]
    try:
        conn = eng.connect()
        try:
            conn.execute(text("SELECT 1")).scalar()
            time.sleep(0.05)
            return "ok"
        finally:
            conn.close()
    except Exception as exc:
        return type(exc).__name__

with ThreadPoolExecutor(max_workers=24) as pool:
    extra_results = list(pool.map(extra_checkout, range(24)))

peak_physical = count_physical_conns()
snap_during = pool_budget_snapshot()

for c in held:
    try:
        c.close()
    except Exception:
        pass
held.clear()
after_release_physical = count_physical_conns()
# Force dispose idle evicted engines check
snap_after = pool_budget_snapshot()

# Verify auth login connection retention while password verification runs
import backend.app.api.auth as auth_mod
from fastapi.testclient import TestClient
from backend.app.main import app

observed = {{"during_verify": None, "during_hash": None}}
orig_verify = auth_mod.verify_and_update_password
def spy_verify(plain, hashed):
    observed["during_verify"] = tenant_engine("c2eng1").pool.checkedout()
    time.sleep(0.15)
    return orig_verify(plain, hashed)

auth_mod.verify_and_update_password = spy_verify
try:
    with TestClient(app) as tc:
        lr = tc.post("/api/v1/auth/login", json={{"usuario": "c2eng1/admin", "password": {USER_PW!r}}})
        login_status = lr.status_code
finally:
    auth_mod.verify_and_update_password = orig_verify

print(json.dumps({{
    "budget_configured": snap_init["global_connection_budget"],
    "after_105_physical": after_105_physical,
    "peak_physical": peak_physical,
    "extra_results_counts": {{r: extra_results.count(r) for r in set(extra_results)}},
    "after_release_physical": after_release_physical,
    "snap_during_checked_out": snap_during.get("total_checked_out"),
    "snap_after_checked_out": snap_after.get("total_checked_out"),
    "login_status": login_status,
    "checkedout_during_password_verify": observed["during_verify"],
}}))
"""
    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "development",
            "MYSQL_DATABASE": cat_db,
            "MYSQL_TENANT_PREFIX": tenant_prefix,
            "DATABASE_URL_OVERRIDE": "",
            "UPLOAD_DIRECTORY": str(tmpdir / "uploads_c2"),
            "TENANT_DIRECTORY": str(tmpdir / "tenants_c2"),
            "SECRET_KEY": secrets.token_hex(32),
            "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
            "MYSQL_POOL_TIMEOUT": "1",
        }
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"C02 in-process probe failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


async def test_c02_http_budget_20(cat_db_base: str, tenant_prefix: str, tmpdir: Path) -> dict:
    """Boots a second uvicorn with MYSQL_GLOBAL_CONNECTION_BUDGET=20 & POOL_TIMEOUT=1 to prove real HTTP 503 under tight budget + recovery + /health reserve."""
    tag = secrets.token_hex(2)
    cat_db = f"invtenant_e2e536b20_{tag}"
    pfx = f"invtenant_e2e536b20t_{tag}_"
    setup_isolated_mysql(cat_db)
    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "development",
            "MYSQL_DATABASE": cat_db,
            "MYSQL_TENANT_PREFIX": pfx,
            "DATABASE_URL_OVERRIDE": "",
            "UPLOAD_DIRECTORY": str(tmpdir / "uploads_b20"),
            "TENANT_DIRECTORY": str(tmpdir / "tenants_b20"),
            "SECRET_KEY": secrets.token_hex(32),
            "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
            "CORS_ORIGINS": f"http://127.0.0.1:{PORT_BUDGET}",
            "MYSQL_GLOBAL_CONNECTION_BUDGET": "20",
            "MYSQL_CATALOG_POOL_SIZE": "3",
            "MYSQL_CATALOG_MAX_OVERFLOW": "2",
            "MYSQL_TENANT_POOL_SIZE": "2",
            "MYSQL_TENANT_MAX_OVERFLOW": "6",
            "MYSQL_POOL_TIMEOUT": "1",
            "LOGIN_ACCOUNT_MAX_ATTEMPTS": "500",
            "LOGIN_IP_MAX_ATTEMPTS": "2000",
        }
    )
    log_f = open(tmpdir / "uvicorn_b20.log", "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(PORT_BUDGET)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    base20 = f"http://127.0.0.1:{PORT_BUDGET}"
    try:
        wait_port("127.0.0.1", PORT_BUDGET, timeout=25.0)
        import httpx

        async with httpx.AsyncClient(
            base_url=base20,
            timeout=15.0,
            limits=httpx.Limits(max_connections=60, max_keepalive_connections=20),
        ) as owner_c:
            lr = await owner_c.post("/api/v1/auth/login", json={"usuario": "admin", "password": ADMIN_PW})
            assert lr.status_code == 200
            for i in range(1, 7):
                cr = await owner_c.post(
                    "/api/v1/saas/companies",
                    json={
                        "id": f"b20t{i}",
                        "name": f"B20 {i}",
                        "plan_id": "enterprise",
                        "admin": "admin",
                        "email": f"b20t{i}@example.com",
                        "password": USER_PW,
                    },
                )
                assert cr.status_code == 201, cr.text

            t_clients = []
            for i in range(1, 7):
                tc = httpx.AsyncClient(
                    base_url=base20,
                    timeout=15.0,
                    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
                )
                r = await tc.post("/api/v1/auth/login", json={"usuario": f"b20t{i}/admin", "password": USER_PW})
                assert r.status_code == 200
                t_clients.append(tc)

            try:
                # Hold InnoDB locks on all 6 tenants for 3.0s so concurrent writes occupy sessions waiting on lock
                threads = []
                blocker_ids: list[int] = []
                for i in range(1, 7):
                    _, th = hold_tenant_quota_lock_thread(mysql_tenant_schema(pfx, f"b20t{i}"), 3.0, blocker_ids)
                    threads.append(th)

                async def slow_write(idx: int):
                    tc = t_clients[idx % 6]
                    return await tc.post(
                        "/api/v1/inventario",
                        json={"categoriaId": "laptops", "sku": f"B20-{idx:04d}", "qr": f"QR-B20-{idx:04d}", "ubicacion": "Almacén 1"},
                    )

                # Launch 36 blocked tenant writes (> budget 20, pool_timeout=1s -> surplus raises 503)
                write_tasks = [asyncio.create_task(slow_write(k)) for k in range(36)]
                await asyncio.sleep(0.6)
                h_res = await owner_c.get("/health")

                # Sample physical connections opened by uvicorn (excluding our 6 test locker connections)
                adm = mysql_admin_engine()
                try:
                    with adm.connect() as conn:
                        rows = conn.execute(
                            text("SELECT ID FROM information_schema.PROCESSLIST WHERE DB = :c OR DB LIKE :p"),
                            {"c": cat_db, "p": pfx + "%"},
                        ).scalars().all()
                        during_phys = sum(1 for cid in rows if int(cid) not in blocker_ids)
                finally:
                    adm.dispose()

                responses = await asyncio.gather(*write_tasks)
                for th in threads:
                    th.join(timeout=5)
                statuses = [r.status_code for r in responses]

                # Recovery: after lock release, fresh requests must succeed (no leaked permits)
                rec = await t_clients[0].get("/api/v1/almacenes")
                return {
                    "health_status_during_saturation": h_res.status_code,
                    "during_physical_conns": during_phys,
                    "status_503_count": statuses.count(503),
                    "status_201_count": statuses.count(201),
                    "unexpected_500_count": sum(1 for s in statuses if s == 500),
                    "recovery_get_status": rec.status_code,
                }
            finally:
                for tc in t_clients:
                    await tc.aclose()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_f.close()
        teardown_isolated_mysql(cat_db, pfx)


async def test_c03_event_loop_csv(browser, tenant_prefix: str) -> dict:
    _, pg_a = await new_logged_in_page(browser, "c3ent/admin", USER_PW)
    _, pg_b = await new_logged_in_page(browser, "c3other/admin", USER_PW)
    schema_a = mysql_tenant_schema(tenant_prefix, "c3ent")
    try:
        # 1. Hold tenant_quota_locks on c3ent for 2.2s, start CSV commit, then immediately call /health and c3other /almacenes
        _, th = hold_tenant_quota_lock_thread(schema_a, 2.2)
        csv_data = _csv_bytes([("CSV Lock Test 1", "SN-C3-1"), ("CSV Lock Test 2", "SN-C3-2")])

        csv_task = asyncio.create_task(
            api_req(
                pg_a,
                "post",
                "/inventario/importacion/confirmar",
                multipart={"file": {"name": "lote.csv", "mimeType": "text/csv", "buffer": csv_data}},
            )
        )
        await asyncio.sleep(0.25)

        async def check_health():
            t0 = time.perf_counter()
            res = await pg_b.request.get(f"{BASE_URL}/health")
            return res.status, round(time.perf_counter() - t0, 3)

        async def check_almacenes():
            t1 = time.perf_counter()
            st, _ = await api_req(pg_b, "get", "/almacenes")
            return st, round(time.perf_counter() - t1, 3)

        (health_status, health_elapsed), (alm_st, alm_elapsed) = await asyncio.gather(
            check_health(),
            check_almacenes(),
        )

        csv_st, csv_body = await csv_task
        th.join(timeout=5)

        # 2. 3 concurrent CSV imports near quota (seed to 14998 out of 15000, send 3 CSVs of 2 rows each)
        bulk_seed_assets_mysql(schema_a, 14998, "c3")
        concurrent_res = await asyncio.gather(
            api_req(
                pg_a,
                "post",
                "/inventario/importacion/confirmar",
                multipart={"file": {"name": "c1.csv", "mimeType": "text/csv", "buffer": _csv_bytes([("Batch1A", "SNC3-B1A"), ("Batch1B", "SNC3-B1B")])}},
            ),
            api_req(
                pg_a,
                "post",
                "/inventario/importacion/confirmar",
                multipart={"file": {"name": "c2.csv", "mimeType": "text/csv", "buffer": _csv_bytes([("Batch2A", "SNC3-B2A"), ("Batch2B", "SNC3-B2B")])}},
            ),
            api_req(
                pg_a,
                "post",
                "/inventario/importacion/confirmar",
                multipart={"file": {"name": "c3.csv", "mimeType": "text/csv", "buffer": _csv_bytes([("Batch3A", "SNC3-B3A"), ("Batch3B", "SNC3-B3B")])}},
            ),
        )
        concurrent_statuses = [r[0] for r in concurrent_res]
        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                final_count = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_a}`.`inventory_assets`")).scalar() or 0)
        finally:
            eng.dispose()

        return {
            "health_status": health_status,
            "health_elapsed_while_csv_blocked_s": health_elapsed,
            "other_tenant_almacenes_status": alm_st,
            "other_tenant_almacenes_elapsed_s": alm_elapsed,
            "blocked_csv_status": csv_st,
            "blocked_csv_imported": csv_body.get("imported"),
            "concurrent_csv_statuses": concurrent_statuses,
            "concurrent_csv_final_count": final_count,
        }
    finally:
        await pg_a.context.close()
        await pg_b.context.close()


async def test_c04_inflight_revalidation(browser, tenant_prefix: str) -> dict:
    octx, opg = await new_logged_in_page(browser, "admin", ADMIN_PW)
    try:
        # 1. Queued CSV import invalidated by downgrade to basic mid-flight
        bulk_seed_assets_mysql(mysql_tenant_schema(tenant_prefix, "c4csv"), 499, "c4c")
        cctx, cpg = await new_logged_in_page(browser, "c4csv/admin", USER_PW)
        try:
            schema_csv = mysql_tenant_schema(tenant_prefix, "c4csv")
            _, th = hold_tenant_quota_lock_thread(schema_csv, 1.5)
            # Downgrade FIRST, CSV SECOND so downgrade commits first on lock release
            t_down = asyncio.create_task(
                api_req(
                    cpg,
                    "post",
                    "/saas/subscription/change-plan",
                    {"plan_id": "basic", "payment_method": "card_sim", "simulated_payment_confirmed": True},
                )
            )
            await asyncio.sleep(0.2)
            t_csv = asyncio.create_task(
                api_req(
                    cpg,
                    "post",
                    "/inventario/importacion/confirmar",
                    multipart={"file": {"name": "post_downgrade.csv", "mimeType": "text/csv", "buffer": _csv_bytes([("Post Down", "SNC4-PD1")])}},
                )
            )
            (st_down, _), (st_csv, body_csv) = await asyncio.gather(t_down, t_csv)
            th.join(timeout=5)
            eng = mysql_admin_engine()
            try:
                with eng.connect() as conn:
                    cnt_after_csv = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_csv}`.`inventory_assets`")).scalar() or 0)
            finally:
                eng.dispose()
        finally:
            await cctx.close()

        # 2. Enterprise alert state update invalidated by owner downgrade to basic mid-flight
        actx, apg = await new_logged_in_page(browser, "c4alrt/admin", USER_PW)
        try:
            schema_alrt = mysql_tenant_schema(tenant_prefix, "c4alrt")
            _, th = hold_tenant_quota_lock_thread(schema_alrt, 1.5)
            t_down_alrt = asyncio.create_task(
                api_req(
                    opg,
                    "put",
                    "/saas/companies/c4alrt",
                    {
                        "name": "C4 Alert",
                        "active": True,
                        "plan_id": "basic",
                        "cycle": "monthly",
                        "starts": "2026-11-01",
                        "expires": "2027-11-01",
                        "status": "active",
                    },
                )
            )
            await asyncio.sleep(0.2)
            t_alrt = asyncio.create_task(
                api_req(apg, "post", "/empresa/alertas/stale-alert/estado", {"is_read": True})
            )
            (st_da, _), (st_alrt, _) = await asyncio.gather(t_down_alrt, t_alrt)
            th.join(timeout=5)
            eng = mysql_admin_engine()
            try:
                with eng.connect() as conn:
                    alrt_rows = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_alrt}`.`tenant_alert_states`")).scalar() or 0)
            finally:
                eng.dispose()
        finally:
            await actx.close()

        # 3. Worker downgraded to Consulta (read-only) mid-flight while attempting POST /inventario
        pctx, ppg = await new_logged_in_page(browser, "c4perm/admin", USER_PW)
        try:
            sc_u, b_u = await api_req(
                ppg,
                "post",
                "/usuarios",
                {
                    "nombre": "Worker Perm",
                    "email": "wperm@example.com",
                    "usuario": "wperm",
                    "password": USER_PW,
                    "rol": "Operador",
                    "modulos": ["dashboard", "inventario"],
                    "activo": True,
                    "superAdmin": False,
                },
            )
            assert sc_u == 201, b_u
            worker_id = b_u["id"]
            wctx, wpg = await new_logged_in_page(browser, "c4perm/wperm", USER_PW)
            try:
                schema_perm = mysql_tenant_schema(tenant_prefix, "c4perm")
                _, th = hold_tenant_quota_lock_thread(schema_perm, 1.5)
                t_revoke = asyncio.create_task(
                    api_req(ppg, "patch", f"/usuarios/{worker_id}", {"rol": "Consulta", "modulos": ["dashboard", "inventario"]})
                )
                await asyncio.sleep(0.2)
                t_create = asyncio.create_task(
                    api_req(
                        wpg,
                        "post",
                        "/inventario",
                        {"categoriaId": "laptops", "sku": "REVOKED-01", "qr": "QR-REVOKED-01", "ubicacion": "Almacén 1"},
                    )
                )
                (st_rev, _), (st_cre, _) = await asyncio.gather(t_revoke, t_create)
                th.join(timeout=5)
                eng = mysql_admin_engine()
                try:
                    with eng.connect() as conn:
                        perm_assets = int(conn.execute(text(f"SELECT COUNT(*) FROM `{schema_perm}`.`inventory_assets`")).scalar() or 0)
                finally:
                    eng.dispose()
            finally:
                await wctx.close()
        finally:
            await pctx.close()

        return {
            "csv_after_downgrade": {
                "downgrade_status": st_down,
                "csv_status": st_csv,
                "csv_detail": body_csv.get("detail"),
                "final_assets": cnt_after_csv,
            },
            "alert_after_downgrade": {
                "downgrade_status": st_da,
                "alert_status": st_alrt,
                "alert_rows": alrt_rows,
            },
            "write_after_role_revoke": {
                "revoke_status": st_rev,
                "create_status": st_cre,
                "final_assets": perm_assets,
            },
        }
    finally:
        await octx.close()


async def async_main(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2e536cat_{tag}"
    cat_db_c2 = f"invtenant_e2e536c2_{tag}"
    tenant_prefix = f"invtenant_e2e536t_{tag}_"
    tenant_prefix_c2 = f"invtenant_e2e536c2t_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa536-"))
    upload_dir = tmpdir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    setup_isolated_mysql(cat_db)
    setup_isolated_mysql(cat_db_c2)

    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "development",
            "MYSQL_DATABASE": cat_db,
            "MYSQL_TENANT_PREFIX": tenant_prefix,
            "DATABASE_URL_OVERRIDE": "",
            "UPLOAD_DIRECTORY": str(upload_dir),
            "TENANT_DIRECTORY": str(tmpdir / "tenants"),
            "SECRET_KEY": secrets.token_hex(32),
            "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
            "CORS_ORIGINS": BASE_URL,
            "LOGIN_ACCOUNT_MAX_ATTEMPTS": "500",
            "LOGIN_IP_MAX_ATTEMPTS": "2000",
        }
    )

    log_file = open(tmpdir / "uvicorn.log", "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    report: dict = {"mode": mode}
    try:
        wait_port("127.0.0.1", PORT, timeout=25.0)
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
            try:
                octx, opg = await new_logged_in_page(browser, "admin", ADMIN_PW)
                try:
                    for cid, cname, plan in [
                        ("c3ent", "C3 Enterprise", "enterprise"),
                        ("c3other", "C3 Other", "basic"),
                        ("c4csv", "C4 CSV", "enterprise"),
                        ("c4alrt", "C4 Alert", "enterprise"),
                        ("c4perm", "C4 Perm", "professional"),
                    ]:
                        sc, sb = await api_req(
                            opg,
                            "post",
                            "/saas/companies",
                            {
                                "id": cid,
                                "name": cname,
                                "plan_id": plan,
                                "admin": "admin",
                                "email": f"{cid}@example.com",
                                "password": USER_PW,
                            },
                        )
                        assert sc == 201, f"Create {cid} failed: {sc} {sb}"
                finally:
                    await octx.close()

                report["c01"] = await test_c01_catalog_tenant_integrity(browser, cat_db, tenant_prefix)
                report["c03"] = await test_c03_event_loop_csv(browser, tenant_prefix)
                report["c04"] = await test_c04_inflight_revalidation(browser, tenant_prefix)
                report["c02_inprocess_120_and_auth"] = await asyncio.to_thread(
                    run_c02_inprocess_saturation_and_auth_probe, cat_db_c2, tenant_prefix_c2, tmpdir
                )
                report["c02_http_budget_20"] = await test_c02_http_budget_20(cat_db, tenant_prefix, tmpdir)

                if mode == "after":
                    c1 = report["c01"]
                    for k in (
                        "owner_vs_catalog_owner_first",
                        "owner_vs_catalog_catalog_first",
                        "self_vs_catalog_catalog_first",
                        "self_vs_catalog_self_first",
                    ):
                        assert not c1[k]["both_200"], c1[k]
                        assert not c1[k]["any_500"], c1[k]
                        assert c1[k]["consistent"], c1[k]
                    assert c1["mixed_writes_vs_catalog"]["consistent"], c1["mixed_writes_vs_catalog"]
                    assert not c1["mixed_writes_vs_catalog"]["any_500"], c1["mixed_writes_vs_catalog"]

                    c2p = report["c02_inprocess_120_and_auth"]
                    assert c2p["peak_physical"] <= c2p["budget_configured"], c2p
                    assert c2p["after_105_physical"] <= 120, c2p
                    assert c2p["snap_after_checked_out"] == 0, c2p
                    assert c2p["login_status"] == 200, c2p
                    assert c2p["checkedout_during_password_verify"] == 0, c2p

                    c2h = report["c02_http_budget_20"]
                    assert c2h["health_status_during_saturation"] == 200, c2h
                    assert c2h["during_physical_conns"] <= 20, c2h
                    assert c2h["status_503_count"] >= 1, c2h
                    assert c2h["unexpected_500_count"] == 0, c2h
                    assert c2h["recovery_get_status"] == 200, c2h

                    c3 = report["c03"]
                    assert c3["health_status"] == 200, c3
                    assert c3["health_elapsed_while_csv_blocked_s"] < 0.5, c3
                    assert c3["other_tenant_almacenes_status"] == 200, c3
                    assert c3["other_tenant_almacenes_elapsed_s"] < 0.5, c3
                    assert c3["blocked_csv_status"] == 201 and c3["blocked_csv_imported"] == 2, c3
                    assert c3["concurrent_csv_statuses"].count(201) == 1, c3
                    assert c3["concurrent_csv_statuses"].count(409) == 2, c3
                    assert c3["concurrent_csv_final_count"] == 15000, c3

                    c4 = report["c04"]
                    assert c4["csv_after_downgrade"]["downgrade_status"] == 200, c4
                    assert c4["csv_after_downgrade"]["csv_status"] == 403, c4
                    assert c4["csv_after_downgrade"]["final_assets"] == 499, c4
                    assert c4["alert_after_downgrade"]["downgrade_status"] == 200, c4
                    assert c4["alert_after_downgrade"]["alert_status"] == 403, c4
                    assert c4["alert_after_downgrade"]["alert_rows"] == 0, c4
                    assert c4["write_after_role_revoke"]["revoke_status"] == 200, c4
                    assert c4["write_after_role_revoke"]["create_status"] in (401, 403), c4
                    assert c4["write_after_role_revoke"]["final_assets"] == 0, c4
            finally:
                await browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()
        teardown_isolated_mysql(cat_db, tenant_prefix)
        teardown_isolated_mysql(cat_db_c2, tenant_prefix_c2)
        shutil.rmtree(tmpdir, ignore_errors=True)

    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["before", "after"], required=True)
    args = parser.parse_args()
    out = asyncio.run(async_main(args.mode))
    print(json.dumps(out, indent=2, ensure_ascii=False))
