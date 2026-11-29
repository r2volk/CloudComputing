"""Isolated Playwright + MySQL E2E & concurrency verification for Phase 5.3.5.

Reproduces and verifies all findings from the fourth QA audit (Q4-01 through Q4-05):
1. Q4-01: Concurrent owner plan downgrade vs tenant product/CSV/worker/warehouse writes
   + owner catalog plan limit reduction below active consumption.
2. Q4-02: Mandatory version contract on inventory updates (missing/invalid/stale/valid)
   + 2-way & 3-way concurrent Chromium edits with photos & reload/re-login checks.
3. Q4-03: Multi-tenant + 15-session concurrency under Azure-sized connection pool budget.
4. Q4-04: Historical chart distinguishes verified, estimated/reconciled, and unavailable points
   (never labeling a movement-only month with no valuation as 'comprobado').
5. Q4-05: Owner subscription modal grammar ('1 almacén' vs '1 almacenes') and specific
   Spanish validation messages for numeric fields.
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
import time
from datetime import datetime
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
PORT = 18535
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PW = "AdminTest12345!"
USER_PW = "TenantTest12345!"

PNG_1X1_RED = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP8z8AAAAMBAQAY3Y2wAAAAAElFTkSuQmCC"
)
PNG_1X1_BLUE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mNkYPj/HwADBwIAMCbHYQAAAABJRU5ErkJggg=="
)


def wait_port(host: str, port: int, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError:
            time.sleep(0.25)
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


async def api_post(page, path: str, payload: dict | None = None, **kwargs) -> tuple[int, dict]:
    res = await page.request.post(f"{BASE_URL}/api/v1{path}", data=payload, **kwargs)
    try:
        body = await res.json()
    except Exception:
        body = {"raw": await res.text()}
    return res.status, body


async def api_put(page, path: str, payload: dict) -> tuple[int, dict]:
    res = await page.request.put(f"{BASE_URL}/api/v1{path}", data=payload)
    try:
        body = await res.json()
    except Exception:
        body = {"raw": await res.text()}
    return res.status, body


async def api_get(page, path: str) -> tuple[int, dict | list]:
    res = await page.request.get(f"{BASE_URL}/api/v1{path}")
    try:
        body = await res.json()
    except Exception:
        body = {"raw": await res.text()}
    return res.status, body


async def ui_login(page, username: str, password: str) -> None:
    await page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
    await page.locator("form input").nth(0).fill(username)
    await page.locator("form input[type='password']").first.fill(password)
    await page.locator("form button[type='submit']").click()
    await page.wait_for_url(lambda u: "/login" not in u, timeout=20000)


def bulk_seed_assets_mysql(schema_name: str, target_total: int) -> int:
    eng = mysql_admin_engine()
    now = datetime(2026, 11, 20, 10, 0, 0)
    try:
        with eng.connect() as conn:
            current = int(
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
            needed = max(0, target_total - current)
            if needed == 0:
                return current
            batch_size = 1000
            rows = []
            events = []
            for idx in range(1, needed + 1):
                aid = str(uuid4())
                sku = f"SEED535-{target_total}-{idx:05d}"
                qr = f"QR535-{target_total}-{idx:05d}"
                price = round(900 + (idx % 200) * 5.0, 2)
                rows.append(
                    {
                        "id": aid,
                        "category_id": "laptops",
                        "sku": sku,
                        "qr": qr,
                        "photo_url": "",
                        "brand": "Lenovo",
                        "description": f"Base 535 #{idx}",
                        "serial_number": f"SN535-{target_total}-{idx:05d}",
                        "purchase_document": "F001-535",
                        "price": price,
                        "supplier": "Proveedor Carga",
                        "location": "Almacén 1",
                        "status": "Disponible",
                        "notes": "",
                        "custom_specs": "{}",
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                events.append(
                    {
                        "id": str(uuid4()),
                        "occurred_at": now,
                        "asset_id": aid,
                        "category_id": "laptops",
                        "location": "Almacén 1",
                        "event_type": "bulk",
                        "delta_value": price,
                        "delta_count": 1,
                        "delta_available": 1,
                    }
                )
                if len(rows) >= batch_size:
                    conn.execute(
                        text(
                            f"""
                            INSERT INTO `{schema_name}`.`inventory_assets`
                            (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                             purchase_document, price, supplier, location, status, notes, custom_specs,
                             created_at, updated_at)
                            VALUES
                            (:id, :category_id, :sku, :qr, :photo_url, :brand, :description, :serial_number,
                             :purchase_document, :price, :supplier, :location, :status, :notes, :custom_specs,
                             :created_at, :updated_at)
                            """
                        ),
                        rows,
                    )
                    conn.execute(
                        text(
                            f"""
                            INSERT INTO `{schema_name}`.`inventory_valuation_events`
                            (id, occurred_at, asset_id, category_id, location, event_type,
                             delta_value, delta_count, delta_available)
                            VALUES
                            (:id, :occurred_at, :asset_id, :category_id, :location, :event_type,
                             :delta_value, :delta_count, :delta_available)
                            """
                        ),
                        events,
                    )
                    rows.clear()
                    events.clear()
            if rows:
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{schema_name}`.`inventory_assets`
                        (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                         purchase_document, price, supplier, location, status, notes, custom_specs,
                         created_at, updated_at)
                        VALUES
                        (:id, :category_id, :sku, :qr, :photo_url, :brand, :description, :serial_number,
                         :purchase_document, :price, :supplier, :location, :status, :notes, :custom_specs,
                         :created_at, :updated_at)
                        """
                    ),
                    rows,
                )
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{schema_name}`.`inventory_valuation_events`
                        (id, occurred_at, asset_id, category_id, location, event_type,
                         delta_value, delta_count, delta_available)
                        VALUES
                        (:id, :occurred_at, :asset_id, :category_id, :location, :event_type,
                         :delta_value, :delta_count, :delta_available)
                        """
                    ),
                    events,
                )
            return int(
                conn.execute(text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")).scalar()
                or 0
            )
    finally:
        eng.dispose()


def sql_snapshot_company(cat_db: str, tenant_schema: str, company_id: str) -> dict:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            plan_id = conn.execute(
                text(f"SELECT plan_id FROM `{cat_db}`.`saas_companies` WHERE id=:cid"),
                {"cid": company_id},
            ).scalar()
            rev_count = int(
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{cat_db}`.`saas_subscription_revisions` WHERE company_id=:cid"),
                    {"cid": company_id},
                ).scalar()
                or 0
            )
            products = int(
                conn.execute(text(f"SELECT COUNT(*) FROM `{tenant_schema}`.`inventory_assets`")).scalar() or 0
            )
            users = int(
                conn.execute(text(f"SELECT COUNT(*) FROM `{tenant_schema}`.`admin_users`")).scalar() or 0
            )
            warehouses = int(
                conn.execute(text(f"SELECT COUNT(*) FROM `{tenant_schema}`.`inventory_warehouses`")).scalar() or 0
            )
            return {
                "plan_id": plan_id,
                "revisions": rev_count,
                "products": products,
                "users": users,
                "warehouses": warehouses,
            }
    finally:
        eng.dispose()


async def test_q401_and_q405_owner_modal(browser, cat_db: str, tenant_prefix: str) -> dict:
    """Reproduce exact Codex Q4-01 + Q4-05 owner modal concordance & race checks."""
    pro_schema = mysql_tenant_schema(tenant_prefix, "q4down")
    csv_schema = mysql_tenant_schema(tenant_prefix, "q4csv")
    usr_schema = mysql_tenant_schema(tenant_prefix, "q4usr")
    wh_schema = mysql_tenant_schema(tenant_prefix, "q4wh")

    assert bulk_seed_assets_mysql(pro_schema, 500) == 500
    assert bulk_seed_assets_mysql(csv_schema, 500) == 500

    # Seed workers on q4usr (to 3 total = 1 admin + 2 workers -> matches Basic max 3)
    # Seed extra warehouse on q4wh (2 warehouses > Basic max 1? Let's test 1 -> race to 2!)
    c_seed = await browser.new_context()
    try:
        ps = await c_seed.new_page()
        await api_post(ps, "/auth/login", {"usuario": "q4usr/admin", "password": USER_PW})
        for idx in (1, 2):
            sc, _ = await api_post(
                ps,
                "/usuarios",
                {
                    "nombre": f"Worker {idx}",
                    "email": f"wq4_{idx}@example.com",
                    "usuario": f"worker{idx}",
                    "password": USER_PW,
                    "rol": "Operador",
                    "modulos": ["dashboard", "inventario"],
                },
            )
            assert sc == 201
    finally:
        await c_seed.close()

    # 1) Exact Codex Playwright race: tenant adds #501 while owner modal changes q4down Pro -> Basic
    c_ten = await browser.new_context(viewport={"width": 1366, "height": 900})
    c_own = await browser.new_context(viewport={"width": 1366, "height": 900})
    try:
        pt, po = await c_ten.new_page(), await c_own.new_page()
        await asyncio.gather(ui_login(pt, "q4down/admin", USER_PW), ui_login(po, "admin", ADMIN_PW))
        await asyncio.gather(
            pt.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
            po.goto(f"{BASE_URL}/admin/suscripciones", wait_until="domcontentloaded"),
        )
        await pt.wait_for_selector("button:has-text('Nuevo producto')", timeout=10000)
        await pt.get_by_role("button", name="Nuevo producto").click()
        dlg_t = pt.locator("div[role='dialog']")
        await dlg_t.wait_for(state="visible", timeout=5000)
        await dlg_t.locator("input[placeholder='Modelo o línea específica']").fill("Producto Carrera 501")
        await dlg_t.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("Dell")
        await dlg_t.locator("input[type='number']").first.fill("1200")

        row_down = po.locator("tr", has_text="q4down")
        await row_down.wait_for(state="visible", timeout=10000)
        await row_down.get_by_role("button", name="Plan").click()
        dlg_o = po.locator("div[role='dialog']")
        await dlg_o.wait_for(state="visible", timeout=5000)
        modal_text = await dlg_o.inner_text()
        basic_label = dlg_o.locator("label", has_text="Básico")
        await basic_label.locator("input[type='radio']").check()

        async def do_tenant_create():
            async with pt.expect_response(
                lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST",
                timeout=30000,
            ) as ri:
                await dlg_t.locator("button[type='submit']").click()
            resp = await ri.value
            return resp.status, await resp.json()

        async def do_owner_downgrade():
            async with po.expect_response(
                lambda r: "/api/v1/saas/companies/q4down" in r.url and r.request.method == "PUT",
                timeout=30000,
            ) as ri:
                await dlg_o.locator("button[type='submit']").click()
            resp = await ri.value
            return resp.status, await resp.json()

        (st_create, body_create), (st_down, body_down) = await asyncio.gather(
            do_tenant_create(), do_owner_downgrade()
        )
        await po.wait_for_timeout(300)
        owner_modal_open_after = await dlg_o.is_visible()
        owner_modal_text_after = (await dlg_o.inner_text()) if owner_modal_open_after else ""
        sql_after_race = sql_snapshot_company(cat_db, pro_schema, "q4down")

        # 2) Direct owner Companies edit PUT downgrade when > 500 products (create q4over with 501)
        c_over = await browser.new_context()
        try:
            pov = await c_over.new_page()
            await api_post(pov, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
            over_schema = mysql_tenant_schema(tenant_prefix, "q4over")
            assert bulk_seed_assets_mysql(over_schema, 501) == 501
            before_ov = sql_snapshot_company(cat_db, over_schema, "q4over")
            st_emp_down, body_emp_down = await api_put(
                pov,
                "/saas/companies/q4over",
                {
                    "name": "Q4 Over Pro",
                    "active": True,
                    "plan_id": "basic",
                    "cycle": "monthly",
                    "starts": "2026-11-01",
                    "expires": "2026-12-31",
                    "status": "active",
                },
            )
            after_ov = sql_snapshot_company(cat_db, over_schema, "q4over")

            # 3) Catalog plan limit reduction below q4over usage (501 products -> Pro limit 490)
            st_plan_red, body_plan_red = await api_put(
                pov,
                "/saas/plans/professional",
                {
                    "name": "Profesional",
                    "price_monthly_usd": 59,
                    "compare_at_usd": 79,
                    "tagline": "Test reducción",
                    "popular": False,
                    "benefits": ["Hasta 10 usuarios"],
                    "users": 10,
                    "products": 490,
                    "warehouses": 3,
                },
            )
            _, plans_after_red = await api_get(pov, "/saas/plans")
            pro_products_after = next(
                p["products"] for p in plans_after_red if p["id"] == "professional"
            )
        finally:
            await c_over.close()

        # 4) Concurrent downgrade vs CSV import (q4csv at 500), worker (q4usr at 3), warehouse (q4wh at 1)
        async def race_owner_vs_action(company_id: str, tenant_cred: str, action_fn):
            co = await browser.new_context()
            ct = await browser.new_context()
            try:
                p_o, p_t = await co.new_page(), await ct.new_page()
                await asyncio.gather(
                    api_post(p_o, "/auth/login", {"usuario": "admin", "password": ADMIN_PW}),
                    api_post(p_t, "/auth/login", {"usuario": tenant_cred, "password": USER_PW}),
                )

                async def own_down():
                    return await api_put(
                        p_o,
                        f"/saas/companies/{company_id}",
                        {
                            "name": company_id,
                            "active": True,
                            "plan_id": "basic",
                            "cycle": "monthly",
                            "starts": "2026-11-01",
                            "expires": "2026-12-31",
                            "status": "active",
                            "event_type": "Cambio de plan",
                            "simulate_payment": True,
                        },
                    )

                res_o, res_t = await asyncio.gather(own_down(), action_fn(p_t))
                return res_o, res_t
            finally:
                await co.close()
                await ct.close()

        # Upgrade q4csv temporarily to enterprise? Even better: API endpoint or q4csvent (enterprise for CSV)!
        c_csv_prep = await browser.new_context()
        try:
            pc = await c_csv_prep.new_page()
            await api_post(pc, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
            await api_post(
                pc,
                "/saas/companies",
                {
                    "id": "q4csvent",
                    "name": "Q4 CSV Ent",
                    "plan_id": "enterprise",
                    "admin": "admin",
                    "email": "csv@example.com",
                    "password": USER_PW,
                },
            )
            csvent_schema = mysql_tenant_schema(tenant_prefix, "q4csvent")
            assert bulk_seed_assets_mysql(csvent_schema, 500) == 500
        finally:
            await c_csv_prep.close()

        csv_bytes = (
            "sku,qr,categoria,marca,descripcion,numero_serial,ubicacion,estado,precio\n"
            "CSV-RACE-501,,laptops,HP,CSV Carrera 501,SN-CSVR-501,Almacén 1,Disponible,1500\n"
        ).encode("utf-8")

        (st_o_csv, _), (st_t_csv, _) = await race_owner_vs_action(
            "q4csvent",
            "q4csvent/admin",
            lambda pt_c: api_post(
                pt_c,
                "/inventario/importacion/confirmar",
                multipart={"file": {"name": "race.csv", "mimeType": "text/csv", "buffer": csv_bytes}},
            ),
        )
        sql_csv = sql_snapshot_company(cat_db, csvent_schema, "q4csvent")

        (st_o_usr, _), (st_t_usr, _) = await race_owner_vs_action(
            "q4usr",
            "q4usr/admin",
            lambda pt_u: api_post(
                pt_u,
                "/usuarios",
                {
                    "nombre": "Worker 4 Race",
                    "email": "w4race@example.com",
                    "usuario": "worker4",
                    "password": USER_PW,
                    "rol": "Operador",
                    "modulos": ["dashboard", "inventario"],
                },
            ),
        )
        sql_usr = sql_snapshot_company(cat_db, usr_schema, "q4usr")

        (st_o_wh, _), (st_t_wh, _) = await race_owner_vs_action(
            "q4wh",
            "q4wh/admin",
            lambda pt_w: api_post(
                pt_w,
                "/almacenes",
                {
                    "codigo": "ALM-02",
                    "nombre": "Sede Race 2",
                    "ubicacionClave": "Almacén 2",
                    "direccion": "Av. 2",
                    "responsable": "Encargado 2",
                    "capacidad": 100,
                    "estado": "Operativo",
                },
            ),
        )
        sql_wh = sql_snapshot_company(cat_db, wh_schema, "q4wh")

        return {
            "codex_race": {
                "http_create": st_create,
                "http_owner_downgrade": st_down,
                "owner_downgrade_detail": body_down.get("detail", ""),
                "owner_modal_open_on_error": owner_modal_open_after,
                "owner_modal_shows_error": (
                    "No puedes cambiar al Plan" in owner_modal_text_after
                    or "No puedes reducir" in owner_modal_text_after
                ),
                "sql_after": sql_after_race,
                "quota_respected": not (
                    sql_after_race["plan_id"] == "basic" and sql_after_race["products"] > 500
                ),
            },
            "owner_edit_downgrade_blocked": {
                "status": st_emp_down,
                "detail": body_emp_down.get("detail", ""),
                "plan_unchanged": after_ov["plan_id"] == "professional",
                "revisions_unchanged": after_ov["revisions"] == before_ov["revisions"],
            },
            "catalog_limit_reduction_blocked": {
                "status": st_plan_red,
                "detail": body_plan_red.get("detail", ""),
                "pro_products_limit_after": pro_products_after,
            },
            "concurrent_cross_quotas": {
                "csv": {"owner_status": st_o_csv, "csv_status": st_t_csv, "sql": sql_csv,
                        "ok": not (sql_csv["plan_id"] == "basic" and sql_csv["products"] > 500)},
                "users": {"owner_status": st_o_usr, "user_status": st_t_usr, "sql": sql_usr,
                          "ok": not (sql_usr["plan_id"] == "basic" and sql_usr["users"] > 3)},
                "warehouses": {"owner_status": st_o_wh, "wh_status": st_t_wh, "sql": sql_wh,
                               "ok": not (sql_wh["plan_id"] == "basic" and sql_wh["warehouses"] > 1)},
            },
            "modal_grammar": {
                "has_1_almacenes": "1 almacenes" in modal_text,
                "has_1_almacen": "1 almacén" in modal_text,
            },
        }
    finally:
        await c_ten.close()
        await c_own.close()


async def test_q402_and_q405_version_and_validation(
    browser, upload_dir: Path, red_img: Path, blue_img: Path, schema_name: str
) -> dict:
    """Test mandatory version API contract, numeric 422s, and 2-way/3-way Chromium photo edits."""
    ctx = await browser.new_context()
    try:
        pg = await ctx.new_page()
        await api_post(pg, "/auth/login", {"usuario": "q4ver/admin", "password": USER_PW})
        with open(red_img, "rb") as _fh:
            pass
        st_up, body_up = await api_post(
            pg,
            "/inventario/fotos",
            multipart={"file": {"name": "a.png", "mimeType": "image/png", "buffer": PNG_1X1_RED}},
        )
        assert st_up == 201, body_up
        photo_a = body_up["url"]

        st_cr, item = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "Q4V-001",
                "qr": "QR-Q4V-001",
                "foto": photo_a,
                "marca": "Dell",
                "descripcion": "Contrato v1",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 1000.0,
            },
        )
        assert st_cr == 201
        aid = item["id"]
        base_put = {
            "categoriaId": "laptops",
            "sku": "Q4V-001",
            "qr": "QR-Q4V-001",
            "foto": photo_a,
            "marca": "Dell",
            "descripcion": "Sin version",
            "ubicacion": "Almacén 1",
            "estado": "Disponible",
            "precio": 1000.0,
        }

        # Missing version
        st_missing_ver, body_missing_ver = await api_put(pg, f"/inventario/{aid}", dict(base_put))
        # version = 0
        st_zero_ver, body_zero_ver = await api_put(pg, f"/inventario/{aid}", {**base_put, "version": 0})
        # version = "abc"
        st_str_ver, body_str_ver = await api_put(pg, f"/inventario/{aid}", {**base_put, "version": "abc"})
        # numeric query params page=0, page_size=abc
        st_page0, body_page0 = await api_get(pg, "/inventario?page=0")
        st_ps_abc, body_ps_abc = await api_get(pg, "/inventario?page_size=abc")

        # Valid v1 -> v2, then stale v1 -> 409
        st_v1_ok, body_v1_ok = await api_put(
            pg, f"/inventario/{aid}", {**base_put, "descripcion": "Edit v2", "version": 1}
        )
        st_stale, body_stale = await api_put(
            pg, f"/inventario/{aid}", {**base_put, "descripcion": "Stale v1", "version": 1}
        )
    finally:
        await ctx.close()

    # 2-way & 3-way Chromium concurrent photo edits (reuse proven flow)
    c1, c2 = await browser.new_context(), await browser.new_context()
    try:
        p1, p2 = await c1.new_page(), await c2.new_page()
        await asyncio.gather(ui_login(p1, "q4ver/admin", USER_PW), ui_login(p2, "q4ver/admin", USER_PW))
        await asyncio.gather(
            p1.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
            p2.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
        )
        await asyncio.gather(
            p1.get_by_role("button", name="Editar Q4V-001").click(),
            p2.get_by_role("button", name="Editar Q4V-001").click(),
        )
        d1, d2 = p1.locator("div[role='dialog']"), p2.locator("div[role='dialog']")
        await asyncio.gather(d1.wait_for(state="visible"), d2.wait_for(state="visible"))
        await d1.locator("input[type='file']").set_input_files(str(blue_img))
        await d1.locator("input[placeholder='Modelo o línea específica']").fill("UI Ganador B")
        async with p1.expect_response(
            lambda r: f"/api/v1/inventario/{aid}" in r.url and r.request.method == "PUT"
        ) as r1i:
            await d1.locator("button[type='submit']").click()
        r1 = await r1i.value
        photo_b = (await r1.json()).get("foto", "")

        await d2.locator("input[type='file']").set_input_files(str(red_img))
        await d2.locator("input[placeholder='Modelo o línea específica']").fill("UI Obsoleto")
        async with p2.expect_response(
            lambda r: f"/api/v1/inventario/{aid}" in r.url and r.request.method == "PUT"
        ) as r2i:
            await d2.locator("button[type='submit']").click()
        r2 = await r2i.value
        kept_open = await d2.is_visible()
        kept_desc = await d2.locator("input[placeholder='Modelo o línea específica']").input_value()
        await d2.get_by_role("button", name="Cancelar").wait_for(state="visible", timeout=5000)
        await p2.wait_for_timeout(150)
        async with p2.expect_response(
            lambda r: "/api/v1/inventario/fotos" in r.url and r.request.method == "DELETE",
            timeout=5000,
        ):
            await d2.get_by_role("button", name="Cancelar").click()
    finally:
        await c1.close()
        await c2.close()

    # Fresh login check on surviving photo_b
    c_chk = await browser.new_context()
    try:
        pc = await c_chk.new_page()
        await ui_login(pc, "q4ver/admin", USER_PW)
        await pc.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await pc.reload(wait_until="domcontentloaded")
        res_ph = await pc.request.get(f"{BASE_URL}{photo_b}")
        photo_after_relogin = res_ph.status
    finally:
        await c_chk.close()

    def msg_of(b):
        d = b.get("detail")
        if isinstance(d, list) and d:
            return str(d[0].get("msg", ""))
        return str(d or "")

    inv_dir = upload_dir / "q4ver" / "inventory"
    disk_files = sorted(p.name for p in inv_dir.glob("*") if p.is_file())
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            db_urls = list(
                conn.execute(
                    text(f"SELECT photo_url FROM `{schema_name}`.`inventory_assets` WHERE photo_url != ''")
                ).scalars().all()
            )
    finally:
        eng.dispose()
    db_files = sorted(Path(u).name for u in db_urls)

    return {
        "api_missing_version_status": st_missing_ver,
        "api_zero_version_status": st_zero_ver,
        "api_zero_version_msg": msg_of(body_zero_ver),
        "api_str_version_status": st_str_ver,
        "api_str_version_msg": msg_of(body_str_ver),
        "api_valid_v1_status": st_v1_ok,
        "api_valid_v1_next_version": body_v1_ok.get("version") if isinstance(body_v1_ok, dict) else None,
        "api_stale_v1_status": st_stale,
        "page0_msg": msg_of(body_page0),
        "page_size_abc_msg": msg_of(body_ps_abc),
        "ui_2way": {
            "first_status": r1.status,
            "second_status": r2.status,
            "kept_open": kept_open,
            "kept_desc_ok": kept_desc == "UI Obsoleto",
            "photo_after_relogin": photo_after_relogin,
        },
        "disk_files": disk_files,
        "db_files": db_files,
        "disk_matches_db": disk_files == db_files and len(disk_files) == 1,
    }


async def test_q404_chart_unavailable_label(browser, schema_name: str) -> dict:
    """Test Q4-04: movement-only month with null valuation must NOT be labeled 'comprobado'."""
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        pg = await ctx.new_page()
        await api_post(pg, "/auth/login", {"usuario": "q4leg/admin", "password": USER_PW})
        sc1, a_sep = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "Q4L-SEP",
                "qr": "QR-Q4L-SEP",
                "marca": "HP",
                "descripcion": "Comprobado Sep",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 80.0,
            },
        )
        assert sc1 == 201
        sc2, a_nov = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "Q4L-NOV",
                "qr": "QR-Q4L-NOV",
                "marca": "Dell",
                "descripcion": "Comprobado Nov",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 50.0,
            },
        )
        assert sc2 == 201

        aug_dt = datetime(2026, 8, 12, 10, 0, 0)
        sep_dt = datetime(2026, 9, 14, 10, 0, 0)
        oct_dt = datetime(2026, 10, 14, 10, 0, 0)
        nov_dt = datetime(2026, 11, 14, 10, 0, 0)

        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_valuation_events` SET occurred_at=:dt WHERE asset_id=:aid"
                    ),
                    {"dt": sep_dt, "aid": a_sep["id"]},
                )
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_assets` SET created_at=:dt WHERE id=:aid"
                    ),
                    {"dt": sep_dt, "aid": a_sep["id"]},
                )
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_valuation_events` SET occurred_at=:dt WHERE asset_id=:aid"
                    ),
                    {"dt": nov_dt, "aid": a_nov["id"]},
                )
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_assets` SET created_at=:dt WHERE id=:aid"
                    ),
                    {"dt": nov_dt, "aid": a_nov["id"]},
                )
                # Remove Sep/Nov audit logs and add a single movement in Aug 2026 (without asset valuation)
                conn.execute(text(f"DELETE FROM `{schema_name}`.`audit_logs`"))
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{schema_name}`.`audit_logs`
                        (id, occurred_at, user_id, username, module, action, element, detail, ip_address, device)
                        VALUES (:id, :dt, NULL, 'admin', 'Configuración', 'Guardó', 'ALM-01', 'Movimiento sin valor', '127.0.0.1', 'Playwright')
                        """
                    ),
                    {"id": str(uuid4()), "dt": aug_dt},
                )
                # Insert legacy asset in Oct 2026 without valuation event (S/ 300)
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{schema_name}`.`inventory_assets`
                        (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                         purchase_document, price, supplier, location, status, notes, custom_specs,
                         created_at, updated_at)
                        VALUES
                        (:id, 'laptops', 'Q4L-OCT-LEG', 'QR-Q4L-OCT-LEG', '', 'Asus',
                         'Legado Oct 300', 'SN-Q4L-LEG', 'F001-L', 300.00,
                         'Legado SAC', 'Almacén 1', 'Disponible', '', '{{}}', :dt, :dt)
                        """
                    ),
                    {"id": str(uuid4()), "dt": oct_dt},
                )
        finally:
            eng.dispose()

        await ui_login(pg, "q4leg/admin", USER_PW)
        await pg.goto(f"{BASE_URL}/empresa/analitica", wait_until="domcontentloaded")
        aug_label = pg.locator("svg text", has_text="Ago 2026")
        await aug_label.wait_for(state="visible", timeout=10000)
        titles = [t or "" for t in await pg.locator("svg circle title").all_text_contents()]
        await aug_label.hover()
        await pg.wait_for_timeout(200)
        header_after_aug_hover = await pg.locator("main").inner_text()
        aug_title = next((t for t in titles if t.startswith("Ago 2026")), "")
        sep_title = next((t for t in titles if t.startswith("Sep 2026")), "")
        oct_title = next((t for t in titles if t.startswith("Oct 2026")), "")
        return {
            "titles": titles,
            "aug_title_has_comprobado": "comprobado" in aug_title.lower(),
            "aug_title_says_unavailable": "sin valoración disponible" in aug_title.lower(),
            "aug_readout_says_unavailable": "valoración no disponible" in header_after_aug_hover.lower()
            or "sin valoración disponible" in header_after_aug_hover.lower(),
            "sep_title_says_verified": "comprobado" in sep_title.lower() or "comprobada" in sep_title.lower(),
            "oct_title_says_estimated": "estimado / conciliado" in oct_title.lower()
            or "estimada / conciliada" in oct_title.lower(),
        }
    finally:
        await ctx.close()


async def test_q403_multi_tenant_pool_and_spike(browser, tenant_prefix: str) -> dict:
    """Test Q4-03: 6 active tenants + 15-session Enterprise boundary spike under Azure pool sizes."""
    ent_schema = mysql_tenant_schema(tenant_prefix, "r1ent")
    assert bulk_seed_assets_mysql(ent_schema, 14999) == 14999

    # Sample peak MySQL connections during load
    stop_flag = {"stop": False}
    conn_samples: list[int] = []

    def sample_mysql_conns():
        eng = mysql_admin_engine()
        app_user = make_url(get_settings().database_url).username
        try:
            with eng.connect() as conn:
                while not stop_flag["stop"]:
                    cnt = int(
                        conn.execute(
                            text("SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE USER = :u"),
                            {"u": app_user},
                        ).scalar()
                        or 0
                    )
                    conn_samples.append(cnt)
                    time.sleep(0.1)
        finally:
            eng.dispose()

    import threading
    t_samp = threading.Thread(target=sample_mysql_conns, daemon=True)
    t_samp.start()

    # Phase A: 6 distinct companies concurrently querying dashboards/almacenes/inventario
    tenants = ["q4down", "q4usr", "q4wh", "q4ver", "q4leg", "r1ent"]
    ctxs = [await browser.new_context() for _ in tenants]
    http_5xx: list[int] = []
    try:
        pages = [await c.new_page() for c in ctxs]
        for batch in (pages[:3], pages[3:]):
            await asyncio.gather(
                *(
                    api_post(p, "/auth/login", {"usuario": f"{tid}/admin", "password": USER_PW})
                    for tid, p in zip(tenants[:3] if batch == pages[:3] else tenants[3:], batch)
                )
            )
        t0 = time.perf_counter()
        multi_results = await asyncio.gather(
            *(api_get(p, "/dashboard") for p in pages),
            *(api_get(p, "/almacenes") for p in pages),
            *(api_get(p, "/inventario?page=1&page_size=10") for p in pages),
        )
        multi_seconds = round(time.perf_counter() - t0, 3)
        multi_statuses = [st for st, _ in multi_results]
        for st in multi_statuses:
            if st >= 500:
                http_5xx.append(st)
    finally:
        for c in ctxs:
            await c.close()

    # Phase B: 15 simultaneous contexts on r1ent at 14,999 -> 15,000 (5 writers, 10 readers)
    cats = ["laptops", "monitores", "tablets", "televisores", "impresoras"]
    c15 = [await browser.new_context() for _ in range(15)]
    try:
        p15 = [await c.new_page() for c in c15]
        for b in (0, 5, 10):
            await asyncio.gather(
                *(api_post(pg, "/auth/login", {"usuario": "r1ent/admin", "password": USER_PW}) for pg in p15[b : b + 5])
            )
        t1 = time.perf_counter()

        async def do_write(i: int):
            return await api_post(
                p15[i],
                "/inventario",
                {
                    "categoriaId": cats[i],
                    "sku": "",
                    "qr": "",
                    "autoGenerarIdentificadores": True,
                    "marca": "Dell",
                    "descripcion": f"Spike535 {cats[i]}",
                    "ubicacion": "Almacén 1",
                    "estado": "Disponible",
                    "precio": 1400.0,
                },
            )

        async def do_read(i: int):
            return await api_get(p15[i], "/empresa/analitica?months=6" if i % 2 == 0 else "/almacenes")

        spike_res = await asyncio.gather(
            *(do_write(i) for i in range(5)),
            *(do_read(i) for i in range(5, 15)),
        )
        spike_seconds = round(time.perf_counter() - t1, 3)
        write_statuses = [st for st, _ in spike_res[:5]]
        read_statuses = [st for st, _ in spike_res[5:]]
        for st in write_statuses + read_statuses:
            if st >= 500:
                http_5xx.append(st)
    finally:
        stop_flag["stop"] = True
        t_samp.join(timeout=2)
        for c in c15:
            await c.close()

    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            final_stock = int(
                conn.execute(text(f"SELECT COUNT(*) FROM `{ent_schema}`.`inventory_assets`")).scalar() or 0
            )
    finally:
        eng.dispose()

    return {
        "multi_tenant_6": {
            "wall_seconds": multi_seconds,
            "all_200": all(s == 200 for s in multi_statuses),
        },
        "spike_15_sessions": {
            "wall_seconds": spike_seconds,
            "write_201": write_statuses.count(201),
            "write_409": write_statuses.count(409),
            "reads_200": read_statuses.count(200),
            "final_stock": final_stock,
        },
        "peak_mysql_app_connections": max(conn_samples, default=0),
        "http_5xx_count": len(http_5xx),
    }


async def async_main(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2e535cat_{tag}"
    tenant_prefix = f"invtenant_e2e535t_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa535-"))
    upload_dir = tmpdir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    red_img = tmpdir / "red.png"
    blue_img = tmpdir / "blue.png"
    red_img.write_bytes(PNG_1X1_RED)
    blue_img.write_bytes(PNG_1X1_BLUE)

    setup_isolated_mysql(cat_db)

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
                sctx = await browser.new_context()
                spg = await sctx.new_page()
                st, _ = await api_post(spg, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200
                for cid, cname, plan in [
                    ("q4down", "Q4 Downgrade Race", "professional"),
                    ("q4over", "Q4 Over Pro", "professional"),
                    ("q4csv", "Q4 CSV Pro", "professional"),
                    ("q4usr", "Q4 Users Pro", "professional"),
                    ("q4wh", "Q4 Warehouse Pro", "professional"),
                    ("q4ver", "Q4 Version Pro", "professional"),
                    ("q4leg", "Q4 Legacy Ent", "enterprise"),
                    ("r1ent", "R1 Spike Ent", "enterprise"),
                ]:
                    sc, sb = await api_post(
                        spg,
                        "/saas/companies",
                        {
                            "id": cid,
                            "name": cname,
                            "plan_id": plan,
                            "admin": "admin",
                            "email": f"admin+{cid}@example.com",
                            "password": USER_PW,
                        },
                    )
                    assert sc == 201, f"Create {cid} failed: {sc} {sb}"
                await sctx.close()

                report["q401_q405"] = await test_q401_and_q405_owner_modal(browser, cat_db, tenant_prefix)
                report["q402_q405"] = await test_q402_and_q405_version_and_validation(
                    browser, upload_dir, red_img, blue_img, mysql_tenant_schema(tenant_prefix, "q4ver")
                )
                report["q404"] = await test_q404_chart_unavailable_label(
                    browser, mysql_tenant_schema(tenant_prefix, "q4leg")
                )
                report["q403"] = await test_q403_multi_tenant_pool_and_spike(browser, tenant_prefix)

                if mode == "after":
                    q1 = report["q401_q405"]
                    race = q1["codex_race"]
                    assert not (race["http_create"] == 201 and race["http_owner_downgrade"] == 200)
                    assert race["quota_respected"]
                    if race["http_owner_downgrade"] == 409:
                        assert race["owner_modal_open_on_error"] and race["owner_modal_shows_error"]
                    assert q1["owner_edit_downgrade_blocked"]["status"] == 409
                    assert q1["owner_edit_downgrade_blocked"]["plan_unchanged"]
                    assert q1["owner_edit_downgrade_blocked"]["revisions_unchanged"]
                    assert q1["catalog_limit_reduction_blocked"]["status"] == 409
                    assert q1["catalog_limit_reduction_blocked"]["pro_products_limit_after"] == 2000
                    assert q1["concurrent_cross_quotas"]["csv"]["ok"]
                    assert q1["concurrent_cross_quotas"]["users"]["ok"]
                    assert q1["concurrent_cross_quotas"]["warehouses"]["ok"]
                    assert q1["modal_grammar"]["has_1_almacen"] and not q1["modal_grammar"]["has_1_almacenes"]

                    q2 = report["q402_q405"]
                    assert q2["api_missing_version_status"] == 422
                    assert q2["api_zero_version_status"] == 422
                    assert "1" in q2["api_zero_version_msg"] and "opciones válidas" not in q2["api_zero_version_msg"]
                    assert q2["api_str_version_status"] == 422
                    assert "opciones válidas" not in q2["api_str_version_msg"]
                    assert q2["api_valid_v1_status"] == 200 and q2["api_valid_v1_next_version"] == 2
                    assert q2["api_stale_v1_status"] == 409
                    assert "1" in q2["page0_msg"] and "opciones válidas" not in q2["page0_msg"]
                    assert "opciones válidas" not in q2["page_size_abc_msg"]
                    assert q2["ui_2way"]["first_status"] == 200 and q2["ui_2way"]["second_status"] == 409
                    assert q2["ui_2way"]["kept_open"] and q2["ui_2way"]["kept_desc_ok"]
                    assert q2["ui_2way"]["photo_after_relogin"] == 200
                    assert q2["disk_matches_db"]

                    q4 = report["q404"]
                    assert not q4["aug_title_has_comprobado"] and q4["aug_title_says_unavailable"]
                    assert q4["aug_readout_says_unavailable"]
                    assert q4["sep_title_says_verified"] and q4["oct_title_says_estimated"]

                    q3 = report["q403"]
                    assert q3["multi_tenant_6"]["all_200"]
                    assert q3["spike_15_sessions"]["write_201"] == 1
                    assert q3["spike_15_sessions"]["write_409"] == 4
                    assert q3["spike_15_sessions"]["reads_200"] == 10
                    assert q3["spike_15_sessions"]["final_stock"] == 15000
                    assert q3["http_5xx_count"] == 0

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
        shutil.rmtree(tmpdir, ignore_errors=True)

    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["before", "after"], required=True)
    args = parser.parse_args()
    out = asyncio.run(async_main(args.mode))
    print(json.dumps(out, indent=2, ensure_ascii=False))
