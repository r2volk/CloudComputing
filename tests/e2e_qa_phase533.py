"""Isolated Playwright + MySQL E2E & concurrency verification for Phase 5.3.3 (R-01..R-06).

Creates temporary databases prefixed with `invtenant_e2e533` on local Docker MySQL,
starts an isolated uvicorn server on port 18533 serving frontend/dist + API,
reproduces/verifies R-01 through R-06 via Chromium, and drops temp DBs on exit.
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
from datetime import datetime, timedelta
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
PORT = 18533
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PW = "AdminTest12345!"
USER_PW = "TenantTest12345!"

# 1x1 valid PNG bytes (68 bytes)
PNG_1X1_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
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


async def api_post(page, path: str, payload: dict) -> tuple[int, dict]:
    res = await page.request.post(f"{BASE_URL}/api/v1{path}", data=payload)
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
    await page.wait_for_url(lambda u: "/login" not in u, timeout=15000)


def bulk_seed_assets_mysql(schema_name: str, target_total: int = 14999) -> int:
    """Bulk-insert assets directly into isolated tenant MySQL schema up to target_total."""
    eng = mysql_admin_engine()
    now = datetime(2026, 11, 20, 10, 0, 0)
    try:
        with eng.connect() as conn:
            current = conn.execute(
                text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
            ).scalar() or 0
            needed = max(0, target_total - int(current))
            if needed == 0:
                return int(current)
            batch_size = 1000
            rows = []
            events = []
            for idx in range(1, needed + 1):
                aid = str(uuid4())
                sku = f"BULK-{idx:05d}"
                qr = f"QR-BULK-{idx:05d}"
                loc = f"Almacén {((idx - 1) % 3) + 1}"
                st = "Disponible" if idx % 4 != 0 else "Alquiler"
                price = round(1000 + (idx % 500) * 3.5, 2)
                rows.append(
                    {
                        "id": aid,
                        "category_id": "laptops",
                        "sku": sku,
                        "qr": qr,
                        "photo_url": "",
                        "brand": "Lenovo",
                        "description": f"Equipo corporativo frontera #{idx}",
                        "serial_number": f"SN-BULK-{idx:05d}",
                        "purchase_document": "F001-BULK",
                        "price": price,
                        "supplier": "Proveedor Carga",
                        "location": loc,
                        "status": st,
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
                        "location": loc,
                        "event_type": "bulk",
                        "delta_value": price,
                        "delta_count": 1,
                        "delta_available": 1 if st == "Disponible" else 0,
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
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
    finally:
        eng.dispose()


def reset_boundary_to_14999(schema_name: str) -> int:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            extras = conn.execute(
                text(
                    f"SELECT id FROM `{schema_name}`.`inventory_assets` "
                    "WHERE sku NOT LIKE 'BULK-%'"
                )
            ).scalars().all()
            for aid in extras:
                conn.execute(
                    text(
                        f"DELETE FROM `{schema_name}`.`inventory_valuation_events` WHERE asset_id=:aid"
                    ),
                    {"aid": aid},
                )
                conn.execute(
                    text(f"DELETE FROM `{schema_name}`.`inventory_assets` WHERE id=:aid"),
                    {"aid": aid},
                )
            return int(
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
    finally:
        eng.dispose()


def sample_lock_waits_sync(schema_name: str, stop_flag: dict, summary: dict) -> None:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            while not stop_flag["stop"]:
                try:
                    rows = conn.execute(
                        text(
                            """
                            SELECT l.OBJECT_NAME, l.LOCK_MODE, COUNT(*) AS cnt
                            FROM performance_schema.data_lock_waits w
                            JOIN performance_schema.data_locks l
                              ON l.ENGINE_LOCK_ID = w.BLOCKING_ENGINE_LOCK_ID
                            WHERE l.OBJECT_SCHEMA = :schema
                            GROUP BY l.OBJECT_NAME, l.LOCK_MODE
                            """
                        ),
                        {"schema": schema_name},
                    ).all()
                    for obj, lock_mode, cnt in rows:
                        key = f"{obj}:{lock_mode}"
                        summary[key] = summary.get(key, 0) + int(cnt)
                except Exception:
                    pass
                time.sleep(0.05)
    finally:
        eng.dispose()


async def run_r01_boundary_iteration(
    browser, schema_name: str, ent_cred: str, iteration: int
) -> dict:
    contexts = [
        await browser.new_context(viewport={"width": 1366, "height": 900}) for _ in range(4)
    ]
    pages = [await ctx.new_page() for ctx in contexts]
    http_events: list[dict] = []

    def attach_listener(idx: int, page):
        async def on_resp(resp):
            if "/api/v1/" in resp.url and (resp.status >= 400 or any(
                p in resp.url for p in ("/inventario", "/almacenes", "/empresa/analitica", "/dashboard", "/saas/usage")
            )):
                path = resp.url.split("/api/v1", 1)[-1].split("?")[0]
                detail_text = ""
                if resp.status >= 400:
                    try:
                        data = await resp.json()
                        detail_text = str(data.get("detail", ""))
                    except Exception:
                        detail_text = ""
                http_events.append(
                    {
                        "ctx": idx,
                        "method": resp.request.method,
                        "path": path,
                        "status": resp.status,
                        "detail": detail_text,
                    }
                )
        page.on("response", on_resp)

    try:
        # Step 1: Log in all 4 browser contexts concurrently
        await asyncio.gather(*(ui_login(pg, ent_cred, USER_PW) for pg in pages))

        # Step 2: Prepare writers on /empresa/inventario (open modal) and readers on light page
        await asyncio.gather(
            pages[0].goto(f"{BASE_URL}/empresa/inventario", wait_until="domcontentloaded"),
            pages[1].goto(f"{BASE_URL}/empresa/inventario", wait_until="domcontentloaded"),
            pages[2].goto(f"{BASE_URL}/empresa/trabajadores", wait_until="domcontentloaded"),
            pages[3].goto(f"{BASE_URL}/empresa/trabajadores", wait_until="domcontentloaded"),
        )
        for idx, pg in enumerate(pages):
            attach_listener(idx, pg)

        # Open Nuevo producto modal in sessions 0 and 1 and fill details
        for idx in (0, 1):
            pg = pages[idx]
            await pg.wait_for_selector("button:has-text('Nuevo producto')", timeout=15000)
            await pg.get_by_role("button", name="Nuevo producto").click()
            dialog = pg.locator("div[role='dialog']")
            await dialog.wait_for(state="visible", timeout=10000)
            await dialog.locator("input[placeholder='Modelo o línea específica']").fill(
                f"Frontera R01 it{iteration} s{idx}"
            )
            await dialog.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("Dell")
            await dialog.locator("input[type='number']").first.fill("2500")

        stop_flag = {"stop": False}
        lock_waits: dict[str, int] = {}
        sampler_task = asyncio.create_task(
            asyncio.to_thread(sample_lock_waits_sync, schema_name, stop_flag, lock_waits)
        )

        async def submit_writer(idx: int) -> dict:
            pg = pages[idx]
            t0 = time.perf_counter()
            try:
                async with pg.expect_response(
                    lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST",
                    timeout=65000,
                ) as resp_info:
                    await pg.locator("div[role='dialog'] button[type='submit']").click()
                resp = await resp_info.value
                elapsed = round(time.perf_counter() - t0, 3)
                body = {}
                try:
                    body = await resp.json()
                except Exception:
                    pass
                return {
                    "ctx": idx,
                    "status": resp.status,
                    "seconds": elapsed,
                    "sku": body.get("sku", ""),
                    "detail": body.get("detail", ""),
                }
            except Exception as exc:
                return {
                    "ctx": idx,
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "sku": "",
                    "detail": f"timeout/error: {type(exc).__name__}",
                }

        async def open_warehouses() -> dict:
            pg = pages[2]
            t0 = time.perf_counter()
            try:
                async with pg.expect_response(
                    lambda r: "/api/v1/almacenes" in r.url and r.request.method == "GET",
                    timeout=65000,
                ) as resp_info:
                    await pg.goto(f"{BASE_URL}/empresa/almacenes", wait_until="domcontentloaded")
                resp = await resp_info.value
                await pg.wait_for_load_state("networkidle", timeout=65000)
                return {
                    "route": "/empresa/almacenes",
                    "status": resp.status,
                    "seconds": round(time.perf_counter() - t0, 3),
                }
            except Exception as exc:
                return {
                    "route": "/empresa/almacenes",
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "error": type(exc).__name__,
                }

        async def open_analytics() -> dict:
            pg = pages[3]
            t0 = time.perf_counter()
            try:
                async with pg.expect_response(
                    lambda r: "/api/v1/empresa/analitica" in r.url and r.request.method == "GET",
                    timeout=65000,
                ) as resp_info:
                    await pg.goto(f"{BASE_URL}/empresa/analitica", wait_until="domcontentloaded")
                resp = await resp_info.value
                await pg.wait_for_load_state("networkidle", timeout=65000)
                return {
                    "route": "/empresa/analitica",
                    "status": resp.status,
                    "seconds": round(time.perf_counter() - t0, 3),
                }
            except Exception as exc:
                return {
                    "route": "/empresa/analitica",
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "error": type(exc).__name__,
                }

        # Execute all 4 operations simultaneously!
        t_start = time.perf_counter()
        try:
            w0_res, w1_res, wh_res, an_res = await asyncio.gather(
                submit_writer(0),
                submit_writer(1),
                open_warehouses(),
                open_analytics(),
            )
            total_wall = round(time.perf_counter() - t_start, 3)
        finally:
            stop_flag["stop"] = True
            await sampler_task

        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                final_count = int(
                    conn.execute(
                        text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                    ).scalar()
                    or 0
                )
        finally:
            eng.dispose()

        http_500s = [e for e in http_events if e["status"] >= 500]
        return {
            "iteration": iteration,
            "wall_seconds": total_wall,
            "writers": [w0_res, w1_res],
            "warehouses": wh_res,
            "analytics": an_res,
            "final_asset_count": final_count,
            "http_500_count": len(http_500s),
            "http_500_events": http_500s[:10],
            "mysql_lock_waits": lock_waits,
        }
    finally:
        for ctx in contexts:
            await ctx.close()


async def run_r01_moderate_concurrency(browser, ent_cred: str) -> dict:
    """8 simultaneous contexts (4 readers + 4 writers) with quota headroom."""
    contexts = [await browser.new_context() for _ in range(8)]
    pages = [await ctx.new_page() for ctx in contexts]
    try:
        for pg in pages:
            await ui_login(pg, ent_cred, USER_PW)

        async def do_read(idx: int, route: str, api_marker: str) -> dict:
            pg = pages[idx]
            t0 = time.perf_counter()
            try:
                async with pg.expect_response(
                    lambda r: api_marker in r.url and r.request.method == "GET",
                    timeout=45000,
                ) as resp_info:
                    await pg.goto(f"{BASE_URL}{route}", wait_until="domcontentloaded")
                resp = await resp_info.value
                return {
                    "ctx": idx,
                    "route": route,
                    "status": resp.status,
                    "seconds": round(time.perf_counter() - t0, 3),
                }
            except Exception as exc:
                return {
                    "ctx": idx,
                    "route": route,
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "error": type(exc).__name__,
                }

        async def do_write(idx: int) -> dict:
            pg = pages[idx]
            t0 = time.perf_counter()
            try:
                st, body = await api_post(
                    pg,
                    "/inventario",
                    {
                        "categoriaId": "laptops",
                        "sku": "",
                        "qr": "",
                        "autoGenerarIdentificadores": True,
                        "marca": "HP",
                        "descripcion": f"Carga moderada #{idx}",
                        "numeroSerial": f"SN-MOD-{idx}-{secrets.token_hex(3)}",
                        "ubicacion": "Almacén 1",
                        "estado": "Disponible",
                        "precio": 1800.0,
                    },
                )
                return {
                    "ctx": idx,
                    "status": st,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "sku": body.get("sku", ""),
                }
            except Exception as exc:
                return {
                    "ctx": idx,
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "sku": "",
                    "error": type(exc).__name__,
                }

        t0 = time.perf_counter()
        results = await asyncio.gather(
            do_read(0, "/empresa", "/dashboard"),
            do_read(1, "/empresa/almacenes", "/almacenes"),
            do_read(2, "/empresa/analitica", "/empresa/analitica"),
            do_read(3, "/empresa/inventario", "/inventario"),
            do_write(4),
            do_write(5),
            do_write(6),
            do_write(7),
        )
        wall = round(time.perf_counter() - t0, 3)
        readers = results[:4]
        writers = results[4:]
        skus = [w["sku"] for w in writers if w["sku"]]
        return {
            "wall_seconds": wall,
            "readers": readers,
            "writers": writers,
            "all_reads_200": all(r["status"] == 200 for r in readers),
            "all_writes_201": all(w["status"] == 201 for w in writers),
            "all_skus_unique": len(skus) == 4 and len(set(skus)) == 4,
        }
    finally:
        for ctx in contexts:
            await ctx.close()


async def test_r02_legacy_history(browser, cat_db: str, tenant_prefix: str) -> dict:
    """Part A: Legacy MRR revision with amount_usd=NULL. Part B: Legacy asset without InventoryValuationEvent."""
    ctx = await browser.new_context()
    try:
        pg = await ctx.new_page()
        st, _ = await api_post(pg, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
        assert st == 200

        # Create 2 companies for clean legacy fixtures: r2mrr (pro) & r2val (ent)
        for cid, cname, plan_id in [
            ("r2mrr", "R2 Legado MRR", "professional"),
            ("r2val", "R2 Legado Valorización", "enterprise"),
        ]:
            st_c, body_c = await api_post(
                pg,
                "/saas/companies",
                {
                    "id": cid,
                    "name": cname,
                    "plan_id": plan_id,
                    "admin": "admin",
                    "email": f"admin+{cid}@example.com",
                    "password": USER_PW,
                },
            )
            assert st_c == 201, f"Create {cid} failed: {st_c} {body_c}"

        # Part A: Insert legacy Oct 2026 revision (amount_usd=NULL) + known basic company Oct 2026 revision ($29)
        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                oct_dt = datetime(2026, 10, 15, 12, 0, 0)
                conn.execute(
                    text(
                        f"UPDATE `{cat_db}`.`saas_companies` "
                        "SET created_at=:dt, starts=:d, expires='2026-12-30' "
                        "WHERE id='r2mrr'"
                    ),
                    {"dt": oct_dt, "d": oct_dt.date()},
                )
                conn.execute(
                    text(
                        f"UPDATE `{cat_db}`.`saas_subscription_revisions` "
                        "SET created_at=:dt, starts=:d, expires='2026-12-30', amount_usd=NULL "
                        "WHERE company_id='r2mrr'"
                    ),
                    {"dt": oct_dt, "d": oct_dt.date()},
                )
        finally:
            eng.dispose()

        _, stats_before_price_change = await api_get(pg, "/saas/stats")
        oct_before = next(
            (m for m in stats_before_price_change["monthly_series"] if m["month"] == "Oct 2026"),
            None,
        )

        # Change current professional plan tariff from $59 -> $71 and recheck Oct 2026
        st_up, _ = await api_put(
            pg,
            "/saas/plans/professional",
            {
                "name": "Profesional",
                "price_monthly_usd": 71,
                "compare_at_usd": 89,
                "tagline": "Temporal R2 test",
                "popular": False,
                "benefits": ["Hasta 10 usuarios"],
                "users": 10,
                "products": 2000,
                "warehouses": 3,
            },
        )
        assert st_up == 200
        _, stats_after_price_change = await api_get(pg, "/saas/stats")
        oct_after = next(
            (m for m in stats_after_price_change["monthly_series"] if m["month"] == "Oct 2026"),
            None,
        )

        # Restore professional plan to $59
        await api_put(
            pg,
            "/saas/plans/professional",
            {
                "name": "Profesional",
                "price_monthly_usd": 59,
                "compare_at_usd": 79,
                "tagline": "Empresas en expansión con varias sedes, trazabilidad y reportes.",
                "popular": False,
                "benefits": [
                    "Hasta 10 usuarios con control por módulos",
                    "Hasta 2,000 productos registrados",
                    "Hasta 3 almacenes conectados",
                    "Estadísticas operativas y comparación entre almacenes",
                    "Reportes avanzados en PDF y CSV",
                ],
                "users": 10,
                "products": 2000,
                "warehouses": 3,
            },
        )

        # Part B: Legacy asset without InventoryValuationEvent on r2val
        await api_post(pg, "/auth/login", {"usuario": "r2val/admin", "password": USER_PW})
        st_a1, a1 = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "LEG-OCT-MOD",
                "qr": "QR-LEG-OCT-MOD",
                "marca": "Dell",
                "descripcion": "Moderno Oct",
                "numeroSerial": "SN-LEG-OCT-MOD",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 125.0,
            },
        )
        assert st_a1 == 201
        st_a2, _ = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "LEG-NOV-MOD",
                "qr": "QR-LEG-NOV-MOD",
                "marca": "HP",
                "descripcion": "Moderno Nov",
                "numeroSerial": "SN-LEG-NOV-MOD",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 1058.0,
            },
        )
        assert st_a2 == 201

        val_schema = mysql_tenant_schema(tenant_prefix, "r2val")
        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                oct_dt = datetime(2026, 10, 15, 11, 0, 0)
                conn.execute(
                    text(
                        f"UPDATE `{val_schema}`.`inventory_valuation_events` "
                        "SET occurred_at=:dt WHERE asset_id=:aid"
                    ),
                    {"dt": oct_dt, "aid": a1["id"]},
                )
                conn.execute(
                    text(
                        f"UPDATE `{val_schema}`.`inventory_assets` "
                        "SET created_at=:dt WHERE id=:aid"
                    ),
                    {"dt": oct_dt, "aid": a1["id"]},
                )
                legacy_id = str(uuid4())
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{val_schema}`.`inventory_assets`
                        (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                         purchase_document, price, supplier, location, status, notes, custom_specs,
                         created_at, updated_at)
                        VALUES
                        (:id, 'laptops', 'LEG-NOEVT-001', 'QR-LEG-NOEVT-001', '', 'Asus',
                         'Activo legado sin evento', 'SN-LEG-NOEVT-001', 'F001-LEG', 300.00,
                         'Proveedor Legado', 'Almacén 1', 'Disponible', '', '{{}}', :dt, :dt)
                        """
                    ),
                    {"id": legacy_id, "dt": oct_dt},
                )
        finally:
            eng.dispose()

        _, an_initial = await api_get(pg, "/empresa/analitica?months=12")
        oct_pt_1 = next(
            (pt for pt in an_initial["monthly_evolution"] if pt["month"] == "Oct 2026"), {}
        )
        last_pt_1 = an_initial["monthly_evolution"][-1] if an_initial["monthly_evolution"] else {}

        # Edit the modern Oct asset today ($125 -> $987) AND edit the legacy asset today ($300 -> $450)
        await api_put(
            pg,
            f"/inventario/{a1['id']}",
            {
                "categoriaId": "laptops",
                "sku": "LEG-OCT-MOD",
                "qr": "QR-LEG-OCT-MOD",
                "marca": "Dell",
                "descripcion": "Moderno Oct actualizado",
                "numeroSerial": "SN-LEG-OCT-MOD",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 987.0,
                "version": a1.get("version", 1),
            },
        )
        await api_put(
            pg,
            f"/inventario/{legacy_id}",
            {
                "categoriaId": "laptops",
                "sku": "LEG-NOEVT-001",
                "qr": "QR-LEG-NOEVT-001",
                "marca": "Asus",
                "descripcion": "Activo legado editado hoy",
                "numeroSerial": "SN-LEG-NOEVT-001",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 450.0,
                "version": 1,
            },
        )
        _, an_after_edit = await api_get(pg, "/empresa/analitica?months=12")
        oct_pt_2 = next(
            (pt for pt in an_after_edit["monthly_evolution"] if pt["month"] == "Oct 2026"), {}
        )
        last_pt_2 = (
            an_after_edit["monthly_evolution"][-1] if an_after_edit["monthly_evolution"] else {}
        )

        return {
            "mrr": {
                "oct_before_price_change": oct_before,
                "oct_after_price_change": oct_after,
                "historical_mrr_complete": stats_after_price_change.get("historical_mrr_complete"),
                "legacy_mrr_missing_months": stats_after_price_change.get(
                    "legacy_mrr_missing_months"
                ),
            },
            "valuation": {
                "before_edit": {
                    "total_valuation_pen": an_initial.get("total_valuation_pen"),
                    "oct_cumulative": oct_pt_1.get("cumulative_value_pen"),
                    "last_cumulative": last_pt_1.get("cumulative_value_pen"),
                    "difference": round(
                        float(an_initial.get("total_valuation_pen") or 0)
                        - float(last_pt_1.get("cumulative_value_pen") or 0),
                        2,
                    ),
                    "history_complete": an_initial.get("history_complete"),
                    "legacy_reconciled_assets": an_initial.get("legacy_reconciled_assets"),
                    "history_notice": an_initial.get("history_notice"),
                },
                "after_edit": {
                    "total_valuation_pen": an_after_edit.get("total_valuation_pen"),
                    "oct_cumulative": oct_pt_2.get("cumulative_value_pen"),
                    "last_cumulative": last_pt_2.get("cumulative_value_pen"),
                    "difference": round(
                        float(an_after_edit.get("total_valuation_pen") or 0)
                        - float(last_pt_2.get("cumulative_value_pen") or 0),
                        2,
                    ),
                    "history_complete": an_after_edit.get("history_complete"),
                    "legacy_reconciled_assets": an_after_edit.get("legacy_reconciled_assets"),
                },
            },
        }
    finally:
        await ctx.close()


async def test_r03_company_switch(browser, upload_dir: Path, tmp_img: Path) -> dict:
    """Verify session switch Pro -> Basic (-> Ent -> Owner -> Basic) without page.reload."""
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        pg = await ctx.new_page()

        # Seed Pro (two warehouses + asset in Warehouse 2 with photo) & Basic (one asset in Almacén 1)
        await api_post(pg, "/auth/login", {"usuario": "r3pro/admin", "password": USER_PW})
        await api_post(
            pg,
            "/almacenes",
            {
                "codigo": "ALM-02",
                "nombre": "Sede Pro Dos",
                "ubicacionClave": "Sede Pro Dos",
                "direccion": "Av. Pro 200",
                "responsable": "Encargado Pro",
                "capacidad": 200,
                "estado": "Operativo",
            },
        )
        # Upload photo and attach to Pro asset
        with open(tmp_img, "rb") as fh:
            up_res = await pg.request.post(
                f"{BASE_URL}/api/v1/inventario/fotos",
                multipart={"file": {"name": "pro.png", "mimeType": "image/png", "buffer": fh.read()}},
            )
        pro_photo_url = (await up_res.json())["url"]
        await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "PRO-SW-0001",
                "qr": "QR-PRO-SW-0001",
                "foto": pro_photo_url,
                "marca": "Lenovo",
                "descripcion": "Activo Pro Sede 2",
                "numeroSerial": "SN-PRO-SW-0001",
                "ubicacion": "Sede Pro Dos",
                "estado": "Disponible",
                "precio": 3000.0,
            },
        )

        await api_post(pg, "/auth/login", {"usuario": "r3basic/admin", "password": USER_PW})
        await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "BAS-SW-0001",
                "qr": "QR-BAS-SW-0001",
                "marca": "HP",
                "descripcion": "Activo Básico Visible",
                "numeroSerial": "SN-BAS-SW-0001",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 1500.0,
            },
        )

        # Fresh UI context: login to r3pro, filter by 'Sede Pro Dos', view page, then logout + login r3basic WITHOUT reload
        ui_ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
        try:
            u = await ui_ctx.new_page()
            transition_http_errors: list[dict] = []
            photo_404s: list[str] = []
            logout_401s: list[str] = []

            def on_transition_resp(resp):
                if resp.status >= 400:
                    path = resp.url.split(BASE_URL, 1)[-1]
                    transition_http_errors.append(
                        {"method": resp.request.method, "path": path, "status": resp.status}
                    )
                    if "/uploads/inventory/" in path and resp.status == 404:
                        photo_404s.append(path)
                    if "/auth/logout" in path and resp.status == 401:
                        logout_401s.append(path)

            await ui_login(u, "r3pro/admin", USER_PW)
            await u.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
            await u.wait_for_selector("select[aria-label='Filtrar por ubicación']", timeout=8000)
            await u.locator("select[aria-label='Filtrar por ubicación']").select_option("Sede Pro Dos")
            await u.wait_for_selector("text=PRO-SW-0001", timeout=8000)

            # Start recording HTTP anomalies right during SPA logout -> login transition
            u.on("response", on_transition_resp)
            await u.get_by_role("button", name="Cerrar sesión").click()
            await u.wait_for_url(lambda url: "/login" in url or url.rstrip("/") == BASE_URL, timeout=8000)

            # Navigate via UI to /login (no reload!) and log into r3basic/admin
            if "/login" not in u.url:
                await u.get_by_role("button", name="Ir al panel").first.click()
            await u.wait_for_selector("form input[type='password']", timeout=8000)
            await u.locator("form input").nth(0).fill("r3basic/admin")
            await u.locator("form input[type='password']").first.fill(USER_PW)
            await u.locator("form button[type='submit']").click()
            await u.wait_for_url(lambda url: "/app" in url, timeout=10000)

            # Click Inventario in sidebar (SPA navigation, no page.reload)
            await u.locator("aside button:has-text('Inventario')").first.click()
            await u.wait_for_selector("select[aria-label='Filtrar por ubicación']", timeout=8000)
            await u.wait_for_timeout(600)

            inherited_filter = await u.locator("select[aria-label='Filtrar por ubicación']").input_value()
            basic_asset_visible = await u.get_by_text("BAS-SW-0001", exact=True).is_visible()
            pro_asset_visible = await u.locator("text=PRO-SW-0001").first.is_visible()

            return {
                "inherited_location_filter": inherited_filter,
                "filter_reset_to_all": inherited_filter == "all",
                "basic_asset_visible_immediately": basic_asset_visible,
                "pro_asset_leaked": pro_asset_visible,
                "photo_404_count": len(photo_404s),
                "logout_401_count": len(logout_401s),
                "transition_errors": transition_http_errors,
            }
        finally:
            await ui_ctx.close()
    finally:
        await ctx.close()


async def test_r04_orphan_photos(browser, upload_dir: Path, tmp_img: Path) -> dict:
    """Verify retries with same photo + failed save cancel do not leave orphan files."""
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        pg = await ctx.new_page()
        await ui_login(pg, "r4pro/admin", USER_PW)

        # Baseline existing product WITH a photo (must never be deleted!)
        with open(tmp_img, "rb") as fh:
            up_res = await pg.request.post(
                f"{BASE_URL}/api/v1/inventario/fotos",
                multipart={"file": {"name": "base.png", "mimeType": "image/png", "buffer": fh.read()}},
            )
        base_photo_url = (await up_res.json())["url"]
        st_b, _ = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "",
                "qr": "",
                "autoGenerarIdentificadores": True,
                "foto": base_photo_url,
                "marca": "Dell",
                "descripcion": "Base con foto",
                "numeroSerial": "SN-DUP-BASE-R4",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 2000.0,
            },
        )
        assert st_b == 201

        tenant_upload_dir = upload_dir / "r4pro" / "inventory"
        initial_disk_files = len(list(tenant_upload_dir.glob("*")))

        upload_posts: list[int] = []
        delete_calls: list[int] = []

        def track_photo_net(resp):
            if "/api/v1/inventario/fotos" in resp.url:
                if resp.request.method == "POST":
                    upload_posts.append(resp.status)
                elif resp.request.method == "DELETE":
                    delete_calls.append(resp.status)

        pg.on("response", track_photo_net)

        await pg.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await pg.wait_for_selector("button:has-text('Nuevo producto')", timeout=8000)

        # Scenario 1: Attach photo, trigger 409 on duplicate serial, fix serial, save once!
        await pg.get_by_role("button", name="Nuevo producto").click()
        dialog = pg.locator("div[role='dialog']")
        await dialog.wait_for(state="visible", timeout=5000)
        await dialog.locator("input[type='file']").set_input_files(str(tmp_img))
        await dialog.locator("input[placeholder='Modelo o línea específica']").fill("Reintento foto R4")
        await dialog.locator("input[placeholder='Código único del fabricante']").fill("SN-DUP-BASE-R4")

        async with pg.expect_response(
            lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST"
        ) as r409:
            await dialog.locator("button[type='submit']").click()
        assert (await r409.value).status == 409
        await dialog.locator("text=El número serial ya está registrado").wait_for(state="visible", timeout=4000)

        # Fix serial and save again
        await dialog.locator("input[placeholder='Código único del fabricante']").fill("SN-UNIQ-R4-OK")
        async with pg.expect_response(
            lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST"
        ) as r201:
            await dialog.locator("button[type='submit']").click()
        assert (await r201.value).status == 201
        await dialog.wait_for(state="hidden", timeout=5000)

        files_after_retry = len(list(tenant_upload_dir.glob("*")))

        # Scenario 2: Open modal, attach photo, trigger 409, then click Cancelar -> no orphan should remain!
        await pg.get_by_role("button", name="Nuevo producto").click()
        dialog = pg.locator("div[role='dialog']")
        await dialog.wait_for(state="visible", timeout=5000)
        await dialog.locator("input[type='file']").set_input_files(str(tmp_img))
        await dialog.locator("input[placeholder='Modelo o línea específica']").fill("Cancelado con foto")
        await dialog.locator("input[placeholder='Código único del fabricante']").fill("SN-DUP-BASE-R4")
        async with pg.expect_response(
            lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST"
        ) as r409_b:
            await dialog.locator("button[type='submit']").click()
        assert (await r409_b.value).status == 409
        await dialog.get_by_role("button", name="Cancelar").click()
        await dialog.wait_for(state="hidden", timeout=5000)
        await pg.wait_for_timeout(400)

        files_after_cancel = len(list(tenant_upload_dir.glob("*")))
        _, inv_list = await api_get(pg, "/inventario?page=1&page_size=50")
        db_photo_refs = sum(1 for it in inv_list["items"] if it.get("foto"))
        base_file_still_exists = (tenant_upload_dir / Path(base_photo_url).name).exists()

        return {
            "initial_disk_files": initial_disk_files,
            "upload_post_calls": upload_posts,
            "delete_photo_calls": delete_calls,
            "files_after_retry": files_after_retry,
            "files_after_cancel": files_after_cancel,
            "db_photo_refs": db_photo_refs,
            "base_photo_preserved": base_file_still_exists,
        }
    finally:
        await ctx.close()


async def test_r05_modal_focus_trap(browser) -> dict:
    """Verify Tab/Shift+Tab stay inside modal and Escape returns focus to opener across 3 viewports."""
    results = {}
    viewports = [(1440, 900), (768, 1024), (390, 844)]

    # 1. InventoryModal + ClientModal on tenant
    ctx = await browser.new_context()
    try:
        pg = await ctx.new_page()
        await ui_login(pg, "r4pro/admin", USER_PW)
        await pg.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await pg.wait_for_selector("button:has-text('Nuevo producto')", timeout=8000)

        inv_checks = []
        for w, h in viewports:
            await pg.set_viewport_size({"width": w, "height": h})
            opener = pg.get_by_role("button", name="Nuevo producto")
            await opener.focus()
            await opener.click()
            dialog = pg.locator("div[role='dialog']")
            await dialog.wait_for(state="visible", timeout=5000)
            await pg.wait_for_timeout(120)

            save_btn = dialog.locator("button[type='submit']")
            await save_btn.focus()
            await pg.keyboard.press("Tab")
            after_tab_inside = await pg.evaluate(
                "() => Boolean(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
            )
            after_tab_tag = await pg.evaluate(
                "() => document.activeElement ? document.activeElement.tagName + ':' + (document.activeElement.getAttribute('aria-label') || document.activeElement.textContent.trim().slice(0,25)) : null"
            )
            # Shift+Tab back from first focusable element should stay inside dialog
            await pg.keyboard.press("Shift+Tab")
            after_shift_inside = await pg.evaluate(
                "() => Boolean(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
            )
            await pg.keyboard.press("Escape")
            await dialog.wait_for(state="hidden", timeout=4000)
            await pg.wait_for_timeout(120)
            restored_to_opener = await pg.evaluate(
                "() => document.activeElement ? document.activeElement.textContent.includes('Nuevo producto') : false"
            )
            inv_checks.append(
                {
                    "viewport": f"{w}x{h}",
                    "after_tab_inside": after_tab_inside,
                    "after_tab_target": after_tab_tag,
                    "after_shift_inside": after_shift_inside,
                    "restored_to_opener": restored_to_opener,
                }
            )
        results["inventory_modal"] = inv_checks

        # ClientModal check ("Categorías y estados")
        await pg.set_viewport_size({"width": 1440, "height": 900})
        cfg_btn = pg.get_by_role("button", name="Categorías y estados")
        await cfg_btn.focus()
        await cfg_btn.click()
        dialog = pg.locator("div[role='dialog']")
        await dialog.wait_for(state="visible", timeout=5000)
        await pg.wait_for_timeout(120)
        await pg.keyboard.press("Shift+Tab")
        c_shift_inside = await pg.evaluate(
            "() => Boolean(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
        )
        await pg.keyboard.press("Tab")
        c_tab_inside = await pg.evaluate(
            "() => Boolean(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
        )
        await pg.keyboard.press("Escape")
        await dialog.wait_for(state="hidden", timeout=4000)
        await pg.wait_for_timeout(120)
        c_restored = await pg.evaluate(
            "() => document.activeElement ? document.activeElement.textContent.includes('Categorías y estados') : false"
        )
        results["client_modal"] = {
            "after_shift_inside": c_shift_inside,
            "after_tab_inside": c_tab_inside,
            "restored_to_opener": c_restored,
        }
    finally:
        await ctx.close()

    # OwnerModal check
    o_ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        opg = await o_ctx.new_page()
        await ui_login(opg, "admin", ADMIN_PW)
        await opg.goto(f"{BASE_URL}/admin/empresas", wait_until="domcontentloaded")
        new_co_btn = opg.get_by_role("button", name="Nueva empresa").first
        await new_co_btn.wait_for(state="visible", timeout=8000)
        await new_co_btn.focus()
        await new_co_btn.click()
        odlg = opg.locator("div[role='dialog']")
        await odlg.wait_for(state="visible", timeout=5000)
        await opg.wait_for_timeout(120)
        await opg.keyboard.press("Shift+Tab")
        o_shift_inside = await opg.evaluate(
            "() => Boolean(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
        )
        await opg.keyboard.press("Escape")
        await odlg.wait_for(state="hidden", timeout=4000)
        await opg.wait_for_timeout(120)
        o_restored = await opg.evaluate(
            "() => document.activeElement ? document.activeElement.textContent.includes('Nueva empresa') : false"
        )
        results["owner_modal"] = {
            "after_shift_inside": o_shift_inside,
            "restored_to_opener": o_restored,
        }
    finally:
        await o_ctx.close()

    return results


async def async_main(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2e533cat_{tag}"
    tenant_prefix = f"invtenant_e2e533t_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa533-"))
    upload_dir = tmpdir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    tmp_img = tmpdir / "sample.png"
    tmp_img.write_bytes(PNG_1X1_BYTES)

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
            "LOGIN_ACCOUNT_MAX_ATTEMPTS": "200",
            "LOGIN_IP_MAX_ATTEMPTS": "1000",
        }
    )

    log_path = tmpdir / "uvicorn.log"
    log_file = open(log_path, "w")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
        ],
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
                # Seed main companies
                sctx = await browser.new_context()
                spg = await sctx.new_page()
                st, _ = await api_post(spg, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200
                for cid, cname, plan in [
                    ("r1ent", "R1 Frontera SAC", "enterprise"),
                    ("r1mod", "R1 Moderada SAC", "enterprise"),
                    ("r3pro", "R3 Empresa Pro", "professional"),
                    ("r3basic", "R3 Empresa Basica", "basic"),
                    ("r4pro", "R4 Fotos Pro", "professional"),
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
                    assert sc == 201, f"Seed {cid} failed: {sc} {sb}"
                await sctx.close()

                # Seed 14,999 assets in r1ent
                r1_schema = mysql_tenant_schema(tenant_prefix, "r1ent")
                seeded_count = bulk_seed_assets_mysql(r1_schema, 14999)
                assert seeded_count == 14999

                # ---------------- R-01 Benchmark A (1 iteration in before, 3 in after) ----------------
                boundary_iterations = []
                iters = (1,) if mode == "before" else (1, 2, 3)
                for it in iters:
                    res_it = await run_r01_boundary_iteration(browser, r1_schema, "r1ent/admin", it)
                    boundary_iterations.append(res_it)
                    if it < iters[-1]:
                        assert reset_boundary_to_14999(r1_schema) == 14999

                # Moderate 8-session concurrency benchmark on r1mod
                mod_res = await run_r01_moderate_concurrency(browser, "r1mod/admin")
                report["r01"] = {
                    "boundary_iterations": boundary_iterations,
                    "moderate_concurrency": mod_res,
                }

                # ---------------- R-02 Legacy History ----------------
                report["r02"] = await test_r02_legacy_history(browser, cat_db, tenant_prefix)

                # ---------------- R-03 Company Switch ----------------
                report["r03"] = await test_r03_company_switch(browser, upload_dir, tmp_img)

                # ---------------- R-04 Orphan Photos ----------------
                report["r04"] = await test_r04_orphan_photos(browser, upload_dir, tmp_img)

                # ---------------- R-05 Modal Focus Trap ----------------
                report["r05"] = await test_r05_modal_focus_trap(browser)

                # ---------------- R-06 Spanish Quota Message ----------------
                first_w_details = [
                    w.get("detail", "")
                    for w in boundary_iterations[0]["writers"]
                    if w["status"] == 409
                ]
                quota_detail = first_w_details[0] if first_w_details else ""
                report["r06"] = {
                    "product_quota_detail": quota_detail,
                    "has_english_products": "products" in quota_detail.lower(),
                }

                if mode == "after":
                    for it_res in boundary_iterations:
                        w_statuses = sorted(w["status"] for w in it_res["writers"])
                        assert w_statuses == [201, 409], f"Bad write statuses: {it_res}"
                        assert it_res["warehouses"]["status"] == 200, f"Warehouses failed: {it_res}"
                        assert it_res["analytics"]["status"] == 200, f"Analytics failed: {it_res}"
                        assert it_res["http_500_count"] == 0, f"HTTP 500 detected: {it_res}"
                        assert it_res["final_asset_count"] == 15000, f"Final count != 15000: {it_res}"
                    assert mod_res["all_reads_200"] and mod_res["all_writes_201"] and mod_res["all_skus_unique"]

                    # R-02 assertions
                    oct_b = report["r02"]["mrr"]["oct_before_price_change"]
                    oct_a = report["r02"]["mrr"]["oct_after_price_change"]
                    assert oct_b["mrr_usd"] is None and oct_b["mrr_complete"] is False
                    assert oct_a["mrr_usd"] == oct_b["mrr_usd"]
                    val_b = report["r02"]["valuation"]["before_edit"]
                    val_a = report["r02"]["valuation"]["after_edit"]
                    assert val_b["difference"] == 0.0 and val_a["difference"] == 0.0
                    assert val_b["history_complete"] is False and val_b["legacy_reconciled_assets"] >= 1
                    assert val_b["oct_cumulative"] == val_a["oct_cumulative"] == 425.0

                    # R-03 assertions
                    assert report["r03"]["filter_reset_to_all"]
                    assert report["r03"]["basic_asset_visible_immediately"]
                    assert not report["r03"]["pro_asset_leaked"]
                    assert report["r03"]["photo_404_count"] == 0
                    assert report["r03"]["logout_401_count"] == 0

                    # R-04 assertions
                    assert len(report["r04"]["upload_post_calls"]) == 2  # 1 for retry scenario + 1 for cancel scenario (NO duplicate upload on retry!)
                    assert report["r04"]["files_after_retry"] == report["r04"]["initial_disk_files"] + 1
                    assert report["r04"]["files_after_cancel"] == report["r04"]["files_after_retry"]
                    assert report["r04"]["files_after_cancel"] == report["r04"]["db_photo_refs"]
                    assert report["r04"]["base_photo_preserved"]

                    # R-05 assertions
                    for chk in report["r05"]["inventory_modal"]:
                        assert chk["after_tab_inside"] and chk["after_shift_inside"] and chk["restored_to_opener"], f"R-05 fail: {chk}"
                    assert report["r05"]["client_modal"]["after_shift_inside"] and report["r05"]["client_modal"]["after_tab_inside"] and report["r05"]["client_modal"]["restored_to_opener"]
                    assert report["r05"]["owner_modal"]["after_shift_inside"] and report["r05"]["owner_modal"]["restored_to_opener"]

                    # R-06 assertions
                    assert not report["r06"]["has_english_products"] and quota_detail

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
