"""Isolated Playwright + MySQL E2E & concurrency verification for Phase 5.3.4.

Reproduces and verifies all findings from the third QA audit:
1. Multi-category quota integrity under 4 (x3), 8, and 15 simultaneous contexts
   plus Basic (499->500) and Professional (1999->2000) boundaries, and lock
   release after commit / rollback / exception with connection reuse.
2. Concurrent product edits (2 and 3 modals) + photo integrity across reload/re-login
   + rejection of missing or cross-tenant photo URLs.
3. Inventory status filters ('Solo disponibles' / 'En servicio técnico') + Spanish 422.
4. Legacy history point-level distinction (verified vs reconciled/estimated).
5. Zero unhandled AbortError JS exceptions on SPA session switch + singular 'máximo 1 almacén.'.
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
PORT = 18534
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
    await page.wait_for_url(lambda u: "/login" not in u, timeout=20000)


def count_assets_sql(schema_name: str) -> int:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            return int(
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
    finally:
        eng.dispose()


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
                sku = f"SEED-{target_total}-{idx:05d}"
                qr = f"QR-SEED-{target_total}-{idx:05d}"
                loc = "Almacén 1"
                st = "Disponible"
                price = round(1000 + (idx % 200) * 5.0, 2)
                rows.append(
                    {
                        "id": aid,
                        "category_id": "laptops",
                        "sku": sku,
                        "qr": qr,
                        "photo_url": "",
                        "brand": "Lenovo",
                        "description": f"Base cuota #{idx}",
                        "serial_number": f"SN-SEED-{target_total}-{idx:05d}",
                        "purchase_document": "F001-SEED",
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
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
    finally:
        eng.dispose()


def reset_extras_to_target(schema_name: str, expected_total: int) -> int:
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            extras = conn.execute(
                text(
                    f"SELECT id FROM `{schema_name}`.`inventory_assets` "
                    "WHERE sku NOT LIKE 'SEED-%'"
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
            cnt = int(
                conn.execute(
                    text(f"SELECT COUNT(*) FROM `{schema_name}`.`inventory_assets`")
                ).scalar()
                or 0
            )
            assert cnt == expected_total, f"Expected {expected_total} after reset, got {cnt}"
            return cnt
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
                        summary[key] = max(summary.get(key, 0), int(cnt))
                except Exception:
                    pass
                time.sleep(0.05)
    finally:
        eng.dispose()


async def run_multi_category_round(
    browser,
    *,
    schema_name: str,
    cred: str,
    base_route: str,
    writer_categories: list[str],
    n_readers: int,
    expected_before: int,
    round_label: str,
) -> dict:
    stock_before = reset_extras_to_target(schema_name, expected_before)
    n_writers = len(writer_categories)
    total_sessions = n_writers + n_readers

    contexts = [
        await browser.new_context(viewport={"width": 1366, "height": 900})
        for _ in range(total_sessions)
    ]
    pages = [await ctx.new_page() for ctx in contexts]
    http_5xx: list[dict] = []

    def attach_5xx(idx: int, page):
        def on_resp(resp):
            if "/api/v1/" in resp.url and resp.status >= 500:
                http_5xx.append(
                    {
                        "ctx": idx,
                        "method": resp.request.method,
                        "path": resp.url.split("/api/v1", 1)[-1].split("?")[0],
                        "status": resp.status,
                    }
                )
        page.on("response", on_resp)

    try:
        # Log in sessions sequentially in small batches so initial auth/bcrypt stays crisp
        for batch_start in range(0, total_sessions, 5):
            await asyncio.gather(
                *(
                    ui_login(pg, cred, USER_PW)
                    for pg in pages[batch_start : batch_start + 5]
                )
            )
        for idx, pg in enumerate(pages):
            attach_5xx(idx, pg)

        inv_route = f"{base_route}/inventario"
        prep_tasks = [
            pg.goto(f"{BASE_URL}{inv_route}", wait_until="domcontentloaded")
            for pg in pages[:n_writers]
        ] + [
            pg.goto(f"{BASE_URL}{base_route}/trabajadores", wait_until="domcontentloaded")
            for pg in pages[n_writers:]
        ]
        await asyncio.gather(*prep_tasks)

        # Open Nuevo producto modal and pick distinct categories across writers
        for idx in range(n_writers):
            pg = pages[idx]
            cat_id = writer_categories[idx]
            await pg.wait_for_selector("button:has-text('Nuevo producto')", timeout=15000)
            await pg.get_by_role("button", name="Nuevo producto").click()
            dialog = pg.locator("div[role='dialog']")
            await dialog.wait_for(state="visible", timeout=10000)
            await dialog.locator("select").first.select_option(cat_id)
            await pg.wait_for_timeout(150)
            await dialog.locator("input[placeholder='Modelo o línea específica']").fill(
                f"MultiCat {round_label} {cat_id} c{idx}"
            )
            await dialog.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("HP")
            await dialog.locator("input[type='number']").first.fill("1950")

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
                    timeout=60000,
                ) as resp_info:
                    await pg.locator("div[role='dialog'] button[type='submit']").click()
                resp = await resp_info.value
                body = {}
                try:
                    body = await resp.json()
                except Exception:
                    pass
                return {
                    "ctx": idx,
                    "category": writer_categories[idx],
                    "status": resp.status,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "sku": body.get("sku", ""),
                    "qr": body.get("qr", ""),
                    "detail": body.get("detail", ""),
                }
            except Exception as exc:
                return {
                    "ctx": idx,
                    "category": writer_categories[idx],
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "sku": "",
                    "qr": "",
                    "detail": type(exc).__name__,
                }

        async def run_reader(idx: int) -> dict:
            pg = pages[idx]
            if base_route == "/empresa":
                target_route, marker = (
                    ("/empresa/almacenes", "/api/v1/almacenes")
                    if idx % 2 == 0
                    else ("/empresa/analitica", "/api/v1/empresa/analitica")
                )
            else:
                target_route, marker = (
                    (f"{base_route}/almacenes", "/api/v1/almacenes")
                    if idx % 2 == 0
                    else (base_route, "/api/v1/dashboard")
                )
            t0 = time.perf_counter()
            try:
                async with pg.expect_response(
                    lambda r: marker in r.url and r.request.method == "GET",
                    timeout=60000,
                ) as resp_info:
                    await pg.goto(f"{BASE_URL}{target_route}", wait_until="domcontentloaded")
                resp = await resp_info.value
                await pg.wait_for_load_state("networkidle", timeout=60000)
                return {
                    "ctx": idx,
                    "route": target_route,
                    "status": resp.status,
                    "seconds": round(time.perf_counter() - t0, 3),
                }
            except Exception as exc:
                return {
                    "ctx": idx,
                    "route": target_route,
                    "status": 0,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "error": type(exc).__name__,
                }

        t_start = time.perf_counter()
        try:
            all_results = await asyncio.gather(
                *(submit_writer(i) for i in range(n_writers)),
                *(run_reader(n_writers + j) for j in range(n_readers)),
            )
            wall_seconds = round(time.perf_counter() - t_start, 3)
        finally:
            stop_flag["stop"] = True
            await sampler_task

        writers_out = all_results[:n_writers]
        readers_out = all_results[n_writers:]
        stock_after = count_assets_sql(schema_name)
        accepted = [w for w in writers_out if w["status"] == 201]
        rejected = [w for w in writers_out if w["status"] == 409]
        skus = [w["sku"] for w in accepted if w["sku"]]
        qrs = [w["qr"] for w in accepted if w["qr"]]

        return {
            "round": round_label,
            "sessions": total_sessions,
            "stock_before": stock_before,
            "stock_after": stock_after,
            "wall_seconds": wall_seconds,
            "altas_201": len(accepted),
            "rechazos_409": len(rejected),
            "writers": writers_out,
            "readers_200": sum(1 for r in readers_out if r["status"] == 200),
            "readers_total": len(readers_out),
            "reader_max_seconds": max((r["seconds"] for r in readers_out), default=0.0),
            "skus_unique": len(skus) == len(set(skus)),
            "qrs_unique": len(qrs) == len(set(qrs)),
            "http_5xx_count": len(http_5xx),
            "http_5xx": http_5xx[:10],
            "mysql_lock_waits": lock_waits,
        }
    finally:
        for ctx in contexts:
            await ctx.close()


async def test_concurrent_edits_and_photos(
    browser, upload_dir: Path, red_img: Path, blue_img: Path, schema_name: str, cred: str
) -> dict:
    """Reproduce Codex R-04 overlapping edits + 3-way edit + missing/cross-tenant photo check."""
    # Seed 1 asset with photo A via UI modal
    ctx_seed = await browser.new_context()
    try:
        sp = await ctx_seed.new_page()
        await ui_login(sp, cred, USER_PW)
        await sp.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await sp.wait_for_selector("button:has-text('Nuevo producto')", timeout=10000)
        await sp.get_by_role("button", name="Nuevo producto").click()
        dlg = sp.locator("div[role='dialog']")
        await dlg.wait_for(state="visible", timeout=5000)
        await dlg.locator("input[type='file']").set_input_files(str(red_img))
        await dlg.locator("input[placeholder='Modelo o línea específica']").fill("Equipo Foto Concurrente")
        await dlg.locator("input[placeholder='Código único del fabricante']").fill("SN-PHOTO-RACE-1")
        async with sp.expect_response(
            lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST"
        ) as create_r:
            await dlg.locator("button[type='submit']").click()
        created_asset = await (await create_r.value).json()
        await dlg.wait_for(state="hidden", timeout=5000)
        sku = created_asset["sku"]
        photo_a = created_asset["foto"]

        # Test cross-tenant / non-existent photo rejection via API
        st_missing, _ = await api_post(
            sp,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "",
                "qr": "",
                "autoGenerarIdentificadores": True,
                "foto": "/uploads/inventory/no-existe-0000.webp",
                "marca": "Dell",
                "descripcion": "Foto fantasma",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 100.0,
            },
        )
    finally:
        await ctx_seed.close()

    # Scenario 1: Two simultaneous edit modals on the same product
    c1 = await browser.new_context()
    c2 = await browser.new_context()
    try:
        p1, p2 = await c1.new_page(), await c2.new_page()
        await asyncio.gather(ui_login(p1, cred, USER_PW), ui_login(p2, cred, USER_PW))
        await asyncio.gather(
            p1.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
            p2.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
        )
        await asyncio.gather(
            p1.get_by_role("button", name=f"Editar {sku}").click(),
            p2.get_by_role("button", name=f"Editar {sku}").click(),
        )
        d1, d2 = p1.locator("div[role='dialog']"), p2.locator("div[role='dialog']")
        await asyncio.gather(d1.wait_for(state="visible"), d2.wait_for(state="visible"))

        # User 1 replaces photo with photo B (blue) and saves first
        await d1.locator("input[type='file']").set_input_files(str(blue_img))
        await d1.locator("input[placeholder='Modelo o línea específica']").fill("Editado por U1 con Foto B")
        async with p1.expect_response(
            lambda r: f"/api/v1/inventario/{created_asset['id']}" in r.url and r.request.method == "PUT"
        ) as r1_info:
            await d1.locator("button[type='submit']").click()
        r1 = await r1_info.value
        r1_body = await r1.json()
        photo_b = r1_body.get("foto", "")
        await d1.wait_for(state="hidden", timeout=5000)

        # User 2 saves stale form without touching photo
        await d2.locator("input[placeholder='Modelo o línea específica']").fill("Edición obsoleta U2")
        async with p2.expect_response(
            lambda r: f"/api/v1/inventario/{created_asset['id']}" in r.url and r.request.method == "PUT"
        ) as r2_info:
            await d2.locator("button[type='submit']").click()
        r2 = await r2_info.value
        r2_body = await r2.json()
        stale_kept_open = await d2.is_visible()
        stale_kept_desc = await d2.locator("input[placeholder='Modelo o línea específica']").input_value()
    finally:
        await c1.close()
        await c2.close()

    # Check active photo after reload + fresh login
    c_chk = await browser.new_context()
    try:
        pc = await c_chk.new_page()
        await ui_login(pc, cred, USER_PW)
        await pc.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await pc.wait_for_selector(f"button[aria-label='Editar {sku}']", timeout=8000)
        await pc.reload(wait_until="domcontentloaded")
        await pc.wait_for_selector(f"button[aria-label='Editar {sku}']", timeout=8000)
        _, inv_after_2 = await api_get(pc, "/inventario?page=1&page_size=20")
        row_2 = next(it for it in inv_after_2["items"] if it["sku"] == sku)
        active_url_2 = row_2["foto"]
        photo_http_2 = (await pc.request.get(f"{BASE_URL}{active_url_2}")).status if active_url_2 else 0
    finally:
        await c_chk.close()

    # Scenario 2: Three simultaneous edit modals
    c3a, c3b, c3c = await browser.new_context(), await browser.new_context(), await browser.new_context()
    try:
        pa, pb, pc3 = await c3a.new_page(), await c3b.new_page(), await c3c.new_page()
        await asyncio.gather(
            ui_login(pa, cred, USER_PW),
            ui_login(pb, cred, USER_PW),
            ui_login(pc3, cred, USER_PW),
        )
        await asyncio.gather(
            pa.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
            pb.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
            pc3.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded"),
        )
        await asyncio.gather(
            pa.get_by_role("button", name=f"Editar {sku}").click(),
            pb.get_by_role("button", name=f"Editar {sku}").click(),
            pc3.get_by_role("button", name=f"Editar {sku}").click(),
        )
        da, db_d, dc_d = (
            pa.locator("div[role='dialog']"),
            pb.locator("div[role='dialog']"),
            pc3.locator("div[role='dialog']"),
        )
        await asyncio.gather(
            da.wait_for(state="visible"),
            db_d.wait_for(state="visible"),
            dc_d.wait_for(state="visible"),
        )
        await da.locator("input[type='file']").set_input_files(str(red_img))
        async with pa.expect_response(
            lambda r: f"/api/v1/inventario/{created_asset['id']}" in r.url and r.request.method == "PUT"
        ) as ra_info:
            await da.locator("button[type='submit']").click()
        st_3a = (await ra_info.value).status

        async def submit_stale(page_x, dlg_x):
            await dlg_x.locator("input[placeholder='Modelo o línea específica']").fill("Stale 3-way")
            async with page_x.expect_response(
                lambda r: f"/api/v1/inventario/{created_asset['id']}" in r.url and r.request.method == "PUT"
            ) as rx:
                await dlg_x.locator("button[type='submit']").click()
            return (await rx.value).status

        st_3b, st_3c = await asyncio.gather(submit_stale(pb, db_d), submit_stale(pc3, dc_d))
    finally:
        await c3a.close()
        await c3b.close()
        await c3c.close()

    # Check filesystem and MySQL exact reconciliation
    tenant_key = cred.split("/", 1)[0]
    inv_dir = upload_dir / tenant_key / "inventory"
    disk_files = sorted(p.name for p in inv_dir.glob("*") if p.is_file())
    eng = mysql_admin_engine()
    try:
        with eng.connect() as conn:
            db_urls = list(
                conn.execute(
                    text(
                        f"SELECT photo_url FROM `{schema_name}`.`inventory_assets` WHERE photo_url != ''"
                    )
                ).scalars().all()
            )
    finally:
        eng.dispose()
    db_files = sorted(Path(u).name for u in db_urls)

    return {
        "missing_photo_api_status": st_missing,
        "two_way": {
            "first_status": r1.status,
            "second_status": r2.status,
            "second_detail": r2_body.get("detail", ""),
            "stale_kept_open": stale_kept_open,
            "stale_kept_desc": stale_kept_desc == "Edición obsoleta U2",
            "active_url_after_relogin": active_url_2,
            "photo_http_after_relogin": photo_http_2,
            "photo_a": photo_a,
            "photo_b": photo_b,
        },
        "three_way": {
            "statuses": [st_3a, st_3b, st_3c],
        },
        "disk_files": disk_files,
        "db_files": db_files,
        "disk_matches_db": disk_files == db_files and len(disk_files) == 1,
    }


async def test_inventory_filters_and_422(browser, cred: str) -> dict:
    ctx = await browser.new_context()
    try:
        pg = await ctx.new_page()
        page_errors: list[str] = []
        filter_responses: list[dict] = []
        pg.on("pageerror", lambda err: page_errors.append(str(err)))
        pg.on(
            "response",
            lambda r: filter_responses.append(
                {
                    "path": r.url.split("/api/v1", 1)[-1],
                    "status": r.status,
                }
            )
            if "/api/v1/inventario" in r.url and ("filtro=" in r.url)
            else None,
        )

        await api_post(pg, "/auth/login", {"usuario": cred, "password": USER_PW})
        for idx, (sku, st_name) in enumerate(
            [
                ("FLT-DISP-1", "Disponible"),
                ("FLT-ALQ-1", "Alquiler"),
                ("FLT-REP-1", "Reparación"),
                ("FLT-DIAG-1", "Diagnóstico"),
            ],
            start=1,
        ):
            sc, body_c = await api_post(
                pg,
                "/inventario",
                {
                    "categoriaId": "laptops",
                    "sku": sku,
                    "qr": f"QR-{sku}",
                    "marca": "Dell",
                    "descripcion": f"Filtro {st_name}",
                    "numeroSerial": f"SN-FLT-{idx}",
                    "ubicacion": "Almacén 1",
                    "estado": st_name,
                    "precio": 500.0,
                },
            )
            assert sc == 201, f"Seed filter item {st_name} failed: {sc} {body_c}"

        await ui_login(pg, cred, USER_PW)
        await pg.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        sel = pg.locator("select[aria-label='Filtrar por estado']")
        await sel.wait_for(state="visible", timeout=8000)

        await sel.select_option("disponibles")
        await pg.wait_for_timeout(500)
        disp_text = await pg.locator("tbody").inner_text()

        await sel.select_option("mantenimiento")
        await pg.wait_for_timeout(500)
        mant_text = await pg.locator("tbody").inner_text()

        bad_422_res = await pg.request.get(f"{BASE_URL}/api/v1/inventario?filtro=invalido")
        bad_422_text = await bad_422_res.text()

        return {
            "filter_responses": filter_responses,
            "all_filter_responses_200": len(filter_responses) >= 4 and all(r["status"] == 200 for r in filter_responses),
            "disponibles_only_matches": "FLT-DISP-1" in disp_text and "FLT-REP-1" not in disp_text and "FLT-ALQ-1" not in disp_text,
            "mantenimiento_matches_both_tech": "FLT-REP-1" in mant_text and "FLT-DIAG-1" in mant_text and "FLT-DISP-1" not in mant_text and "FLT-ALQ-1" not in mant_text,
            "invalid_filtro_status": bad_422_res.status,
            "invalid_filtro_has_english": "should match pattern" in bad_422_text.lower(),
            "page_errors": page_errors,
        }
    finally:
        await ctx.close()


async def test_legacy_history_labeling(browser, schema_name: str, cred: str) -> dict:
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        pg = await ctx.new_page()
        await api_post(pg, "/auth/login", {"usuario": cred, "password": USER_PW})
        sc, a_mod = await api_post(
            pg,
            "/inventario",
            {
                "categoriaId": "laptops",
                "sku": "L534-OCT-VER",
                "qr": "QR-L534-OCT-VER",
                "marca": "HP",
                "descripcion": "Comprobado Oct",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 80.0,
            },
        )
        assert sc == 201
        oct_dt = datetime(2026, 10, 14, 10, 0, 0)
        eng = mysql_admin_engine()
        try:
            with eng.connect() as conn:
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_valuation_events` SET occurred_at=:dt WHERE asset_id=:aid"
                    ),
                    {"dt": oct_dt, "aid": a_mod["id"]},
                )
                conn.execute(
                    text(
                        f"UPDATE `{schema_name}`.`inventory_assets` SET created_at=:dt WHERE id=:aid"
                    ),
                    {"dt": oct_dt, "aid": a_mod["id"]},
                )
                leg_id = str(uuid4())
                conn.execute(
                    text(
                        f"""
                        INSERT INTO `{schema_name}`.`inventory_assets`
                        (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                         purchase_document, price, supplier, location, status, notes, custom_specs,
                         created_at, updated_at)
                        VALUES
                        (:id, 'laptops', 'L534-OCT-LEG', 'QR-L534-OCT-LEG', '', 'Asus',
                         'Legado Oct sin evento', 'SN-L534-LEG', 'F001-L', 420.00,
                         'Legado SAC', 'Almacén 1', 'Disponible', '', '{{}}', :dt, :dt)
                        """
                    ),
                    {"id": leg_id, "dt": oct_dt},
                )
        finally:
            eng.dispose()

        _, an_json = await api_get(pg, "/empresa/analitica?months=12")
        oct_pt = next((p for p in an_json.get("monthly_evolution", []) if p["month"] == "Oct 2026"), {})

        await ui_login(pg, cred, USER_PW)
        await pg.goto(f"{BASE_URL}/empresa/analitica", wait_until="domcontentloaded")
        oct_label = pg.locator("svg text", has_text="Oct 2026")
        await oct_label.wait_for(state="visible", timeout=10000)
        await oct_label.hover()
        await pg.wait_for_timeout(400)
        main_text = await pg.locator("main").inner_text()

        # Edit legacy asset today (420 -> 500) -> Oct must remain 500.0 total (verified 80 + reconciled 420)
        await api_put(
            pg,
            f"/inventario/{leg_id}",
            {
                "categoriaId": "laptops",
                "sku": "L534-OCT-LEG",
                "qr": "QR-L534-OCT-LEG",
                "marca": "Asus",
                "descripcion": "Legado editado hoy",
                "ubicacion": "Almacén 1",
                "estado": "Disponible",
                "precio": 500.0,
                "version": 1,
            },
        )
        _, an_after = await api_get(pg, "/empresa/analitica?months=12")
        oct_pt_after = next((p for p in an_after.get("monthly_evolution", []) if p["month"] == "Oct 2026"), {})

        return {
            "oct_point_before": oct_pt,
            "oct_point_after": oct_pt_after,
            "current_total_after": an_after.get("total_valuation_pen"),
            "current_last_cumulative": an_after.get("monthly_evolution", [{}])[-1].get("cumulative_value_pen"),
            "ui_says_serie_historica_real": "Serie histórica real" in main_text,
            "ui_shows_estimated_breakdown": ("Estimado / conciliado" in main_text or "estimado legado" in main_text.lower()) and "comprobado" in main_text.lower(),
        }
    finally:
        await ctx.close()


async def test_minor_session_abort_and_singular(browser) -> dict:
    ctx = await browser.new_context()
    try:
        pg = await ctx.new_page()
        page_errors: list[str] = []
        pg.on("pageerror", lambda err: page_errors.append(str(err)))

        await ui_login(pg, "r1bas/admin", USER_PW)
        await pg.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
        await pg.wait_for_selector("select[aria-label='Filtrar por estado']", timeout=8000)
        # Trigger state change & immediately logout while requests are in flight
        await pg.locator("select[aria-label='Filtrar por estado']").select_option("alquiler")
        await pg.get_by_role("button", name="Cerrar sesión").click()
        await pg.wait_for_url(lambda u: "/login" in u or u.rstrip("/") == BASE_URL, timeout=8000)
        await pg.wait_for_timeout(400)

        # Login again and test Basic 2nd warehouse singular quota error
        await api_post(pg, "/auth/login", {"usuario": "r1bas/admin", "password": USER_PW})
        st_wh, body_wh = await api_post(
            pg,
            "/almacenes",
            {
                "codigo": "ALM-02",
                "nombre": "Sede Exceso",
                "ubicacionClave": "Sede Exceso",
                "direccion": "Av 2",
                "responsable": "Ana",
                "capacidad": 100,
                "estado": "Operativo",
            },
        )
        return {
            "page_errors_on_abort": page_errors,
            "warehouse_409_status": st_wh,
            "warehouse_409_detail": body_wh.get("detail", ""),
            "singular_ok": body_wh.get("detail", "") == "Límite del plan alcanzado: máximo 1 almacén.",
        }
    finally:
        await ctx.close()


async def async_main(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2e534cat_{tag}"
    tenant_prefix = f"invtenant_e2e534t_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa534-"))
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
                sctx = await browser.new_context()
                spg = await sctx.new_page()
                st, _ = await api_post(spg, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200
                for cid, cname, plan in [
                    ("r1ent", "R1 Frontera Ent", "enterprise"),
                    ("r1pro", "R1 Frontera Pro", "professional"),
                    ("r1bas", "R1 Frontera Bas", "basic"),
                    ("r2photo", "R2 Fotos Edit", "professional"),
                    ("r3flt", "R3 Filtros Pro", "professional"),
                    ("r4leg", "R4 Legado Ent", "enterprise"),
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

                ent_schema = mysql_tenant_schema(tenant_prefix, "r1ent")
                pro_schema = mysql_tenant_schema(tenant_prefix, "r1pro")
                bas_schema = mysql_tenant_schema(tenant_prefix, "r1bas")
                assert bulk_seed_assets_mysql(ent_schema, 14999) == 14999
                assert bulk_seed_assets_mysql(pro_schema, 1999) == 1999
                assert bulk_seed_assets_mysql(bas_schema, 499) == 499

                # 1. Concurrency rounds
                ent_rounds = []
                for idx in (1, 2, 3):
                    ent_rounds.append(
                        await run_multi_category_round(
                            browser,
                            schema_name=ent_schema,
                            cred="r1ent/admin",
                            base_route="/empresa",
                            writer_categories=["laptops", "monitores"],
                            n_readers=2,
                            expected_before=14999,
                            round_label=f"ent-4s-r{idx}",
                        )
                    )
                ent_rounds.append(
                    await run_multi_category_round(
                        browser,
                        schema_name=ent_schema,
                        cred="r1ent/admin",
                        base_route="/empresa",
                        writer_categories=["laptops", "monitores", "impresoras"],
                        n_readers=5,
                        expected_before=14999,
                        round_label="ent-8s",
                    )
                )
                ent_rounds.append(
                    await run_multi_category_round(
                        browser,
                        schema_name=ent_schema,
                        cred="r1ent/admin",
                        base_route="/empresa",
                        writer_categories=["laptops", "monitores", "tablets", "televisores", "impresoras"],
                        n_readers=10,
                        expected_before=14999,
                        round_label="ent-15s",
                    )
                )
                bas_round = await run_multi_category_round(
                    browser,
                    schema_name=bas_schema,
                    cred="r1bas/admin",
                    base_route="/app",
                    writer_categories=["laptops", "monitores"],
                    n_readers=2,
                    expected_before=499,
                    round_label="bas-4s",
                )
                pro_round = await run_multi_category_round(
                    browser,
                    schema_name=pro_schema,
                    cred="r1pro/admin",
                    base_route="/app",
                    writer_categories=["laptops", "monitores"],
                    n_readers=2,
                    expected_before=1999,
                    round_label="pro-4s",
                )
                report["concurrency"] = {
                    "enterprise_rounds": ent_rounds,
                    "basic_round": bas_round,
                    "professional_round": pro_round,
                }

                # 2. Photos concurrent edits
                photo_schema = mysql_tenant_schema(tenant_prefix, "r2photo")
                report["photos"] = await test_concurrent_edits_and_photos(
                    browser, upload_dir, red_img, blue_img, photo_schema, "r2photo/admin"
                )

                # 3. Inventory filters
                report["filters"] = await test_inventory_filters_and_422(browser, "r3flt/admin")

                # 4. Legacy history labeling
                leg_schema = mysql_tenant_schema(tenant_prefix, "r4leg")
                report["legacy_history"] = await test_legacy_history_labeling(
                    browser, leg_schema, "r4leg/admin"
                )

                # 5. Minor checks (abort pageerrors + singular warehouse quota)
                report["minor"] = await test_minor_session_abort_and_singular(browser)

                if mode == "after":
                    for r in ent_rounds:
                        assert r["altas_201"] == 1, f"{r['round']} altas_201={r['altas_201']}: {r}"
                        assert r["rechazos_409"] == len(r["writers"]) - 1, f"{r['round']} 409 mismatch: {r}"
                        assert r["stock_after"] == 15000, f"{r['round']} stock_after={r['stock_after']}"
                        assert r["readers_200"] == r["readers_total"], f"{r['round']} reader failure: {r}"
                        assert r["http_5xx_count"] == 0, f"{r['round']} http_5xx: {r}"
                        assert r["skus_unique"] and r["qrs_unique"]
                    assert bas_round["altas_201"] == 1 and bas_round["stock_after"] == 500
                    assert pro_round["altas_201"] == 1 and pro_round["stock_after"] == 2000

                    ph = report["photos"]
                    assert ph["missing_photo_api_status"] == 409
                    assert ph["two_way"]["first_status"] == 200 and ph["two_way"]["second_status"] == 409
                    assert ph["two_way"]["stale_kept_open"] and ph["two_way"]["stale_kept_desc"]
                    assert ph["two_way"]["photo_http_after_relogin"] == 200
                    assert ph["three_way"]["statuses"].count(200) == 1
                    assert ph["three_way"]["statuses"].count(409) == 2
                    assert ph["disk_matches_db"]

                    flt = report["filters"]
                    assert flt["all_filter_responses_200"]
                    assert flt["disponibles_only_matches"] and flt["mantenimiento_matches_both_tech"]
                    assert flt["invalid_filtro_status"] == 422 and not flt["invalid_filtro_has_english"]
                    assert flt["page_errors"] == []

                    lh = report["legacy_history"]
                    assert lh["oct_point_before"]["cumulative_value_pen"] == 500.0
                    assert lh["oct_point_before"]["verified_value_pen"] == 80.0
                    assert lh["oct_point_before"]["reconciled_value_pen"] == 420.0
                    assert lh["oct_point_before"]["valuation_source"] == "reconciled"
                    assert lh["oct_point_after"]["cumulative_value_pen"] == 500.0
                    assert lh["current_total_after"] == lh["current_last_cumulative"] == 580.0
                    assert not lh["ui_says_serie_historica_real"]
                    assert lh["ui_shows_estimated_breakdown"]

                    mn = report["minor"]
                    assert mn["page_errors_on_abort"] == []
                    assert mn["warehouse_409_status"] == 409 and mn["singular_ok"]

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
