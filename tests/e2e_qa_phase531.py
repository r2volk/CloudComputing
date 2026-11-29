"""Isolated Playwright + MySQL E2E verification for Phase 5.3.1 (QA-01..QA-04).

Creates temporary databases prefixed with `invtenant_e2e` on local Docker MySQL,
starts an isolated uvicorn server on port 18520 serving the built frontend/dist + API,
reproduces/verifies QA-01 through QA-04 via Chromium, and drops temp DBs on exit.
"""

from __future__ import annotations

import argparse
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
from datetime import date, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright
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
PORT = 18520
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PW = "AdminTest12345!"
USER_PW = "TenantTest12345!"


def wait_port(host: str, port: int, timeout: float = 20.0) -> None:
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


def api_post(page, path: str, payload: dict) -> tuple[int, dict]:
    res = page.request.post(f"{BASE_URL}/api/v1{path}", data=payload)
    try:
        body = res.json()
    except Exception:
        body = {"raw": res.text()}
    return res.status, body


def api_put(page, path: str, payload: dict) -> tuple[int, dict]:
    res = page.request.put(f"{BASE_URL}/api/v1{path}", data=payload)
    try:
        body = res.json()
    except Exception:
        body = {"raw": res.text()}
    return res.status, body


def api_get(page, path: str) -> tuple[int, dict]:
    res = page.request.get(f"{BASE_URL}/api/v1{path}")
    try:
        body = res.json()
    except Exception:
        body = {"raw": res.text()}
    return res.status, body


def ui_login(page, username: str, password: str) -> None:
    page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
    user_input = page.locator("form input").nth(0)
    pass_input = page.locator("form input[type='password']").first
    user_input.fill(username)
    pass_input.fill(password)
    page.locator("form button[type='submit']").click()
    page.wait_for_url(lambda u: "/login" not in u, timeout=12000)


def measure_idle_requests(context, username: str, password: str, route_path: str, seconds: float = 5.0) -> dict:
    page = context.new_page()
    try:
        ui_login(page, username, password)
        if not page.url.endswith(route_path):
            page.goto(f"{BASE_URL}{route_path}", wait_until="domcontentloaded")
        # Wait initial settle 1.2s so initial render requests finish before measuring idle window
        page.wait_for_timeout(1200)
        counts: dict[str, int] = {}
        total = 0

        def on_req(req):
            nonlocal total
            if "/api/v1/" in req.url:
                total += 1
                ep = req.url.split("/api/v1", 1)[1].split("?")[0]
                key = f"{req.method} {ep}"
                counts[key] = counts.get(key, 0) + 1

        page.on("request", on_req)
        page.wait_for_timeout(int(seconds * 1000))
        page.remove_listener("request", on_req)
        return {"total": total, "by_endpoint": counts}
    finally:
        page.close()


def prev_month_anchor() -> tuple[date, str]:
    first_this = date.today().replace(day=1)
    last_prev = first_this - timedelta(days=1)
    mid_prev = last_prev.replace(day=min(15, last_prev.day))
    abbr = {
        1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
        7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
    }
    return mid_prev, f"{abbr[mid_prev.month]} {mid_prev.year}"


def run_suite(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2ecat_{tag}"
    tenant_prefix = f"invtenant_e2et_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa531-"))
    setup_isolated_mysql(cat_db)

    settings = get_settings()
    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "development",
            "MYSQL_DATABASE": cat_db,
            "MYSQL_TENANT_PREFIX": tenant_prefix,
            "DATABASE_URL_OVERRIDE": "",
            "UPLOAD_DIRECTORY": str(tmpdir / "uploads"),
            "TENANT_DIRECTORY": str(tmpdir / "tenants"),
            "SECRET_KEY": secrets.token_hex(32),
            "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
            "CORS_ORIGINS": BASE_URL,
            "LOGIN_ACCOUNT_MAX_ATTEMPTS": "100",
            "LOGIN_IP_MAX_ATTEMPTS": "500",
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

    results: dict = {"mode": mode, "qa01": {}, "qa02": {}, "qa03": {}, "qa04": {}}

    try:
        wait_port("127.0.0.1", PORT, timeout=25.0)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
            try:
                # 0) Authenticate owner via API context and provision 3 isolated test companies
                seed_ctx = browser.new_context()
                seed_page = seed_ctx.new_page()
                st, _ = api_post(seed_page, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200, f"Owner login failed: {st}"
                for key, name, plan in [
                    ("e2ebasic", "E2E Básico SAC", "basic"),
                    ("e2epro", "E2E Pro SAC", "professional"),
                    ("e2eent", "E2E Corp SAC", "enterprise"),
                    ("e2ehist", "E2E Hist SAC", "basic"),
                ]:
                    st, body = api_post(
                        seed_page,
                        "/saas/companies",
                        {
                            "id": key,
                            "name": name,
                            "plan_id": plan,
                            "admin": "admin",
                            "email": f"admin+{key}@example.com",
                            "password": USER_PW,
                        },
                    )
                    assert st == 201, f"Create {key} failed: {st} {body}"

                # Seed 11 Laptops in e2ebasic (page size = 10 -> 2 pages, page 1 lacks LAP-0011)
                basic_ctx = browser.new_context()
                b_page = basic_ctx.new_page()
                st, _ = api_post(b_page, "/auth/login", {"usuario": "e2ebasic/admin", "password": USER_PW})
                assert st == 200
                for idx in range(1, 12):
                    sku = f"LAP-{idx:04d}"
                    qr = f"QR-{sku}"
                    st, body = api_post(
                        b_page,
                        "/inventario",
                        {
                            "categoriaId": "laptops",
                            "sku": sku,
                            "qr": qr,
                            "marca": "Dell",
                            "descripcion": f"Laptop semilla {idx}",
                            "ubicacion": "Almacén 1",
                            "estado": "Disponible",
                            "precio": 2500.0,
                        },
                    )
                    assert st == 201, f"Seed product {sku} failed: {st} {body}"
                b_page.close()
                basic_ctx.close()
                seed_page.close()
                seed_ctx.close()

                # ---------------- QA-01: Idle request loops ----------------
                for label, user, route in [
                    ("basic_dashboard", "e2ebasic/admin", "/app"),
                    ("pro_dashboard", "e2epro/admin", "/app"),
                    ("pro_almacenes", "e2epro/admin", "/app/almacenes"),
                    ("ent_dashboard", "e2eent/admin", "/empresa"),
                ]:
                    ctx = browser.new_context()
                    try:
                        results["qa01"][label] = measure_idle_requests(ctx, user, USER_PW, route, seconds=5.0)
                    finally:
                        ctx.close()

                # ---------------- QA-02: Paginated SKU/QR generation + modal preservation ----------------
                qa2_ctx = browser.new_context()
                try:
                    page = qa2_ctx.new_page()
                    ui_login(page, "e2ebasic/admin", USER_PW)
                    page.goto(f"{BASE_URL}/app/inventario", wait_until="domcontentloaded")
                    page.wait_for_selector("button:has-text('Nuevo producto')", timeout=8000)
                    page.wait_for_selector("tbody tr", timeout=8000)

                    if mode == "before":
                        # Click Nuevo producto on page 1 -> old code generates duplicate LAP-0011 and gets 409
                        post_statuses = []

                        def on_resp_b(resp):
                            if resp.url.endswith("/api/v1/inventario") and resp.request.method == "POST":
                                post_statuses.append(resp.status)

                        page.on("response", on_resp_b)
                        page.get_by_role("button", name="Nuevo producto").click()
                        sku_val = page.locator("input[placeholder='Ej. LAP-0003']").input_value()
                        page.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("Lenovo QA")
                        page.locator("input[placeholder='Modelo o línea específica']").fill("Test QA02 item")
                        page.get_by_role("button", name="Guardar producto").click()
                        page.wait_for_timeout(1200)
                        page.remove_listener("response", on_resp_b)
                        modal_still_open = page.locator("button:has-text('Guardar producto')").is_visible()
                        results["qa02"] = {
                            "prefilled_sku": sku_val,
                            "post_statuses": post_statuses,
                            "modal_still_open_on_error": modal_still_open,
                        }
                    else:
                        # Create 15 laptops sequentially from page 1 of paginated inventory (LAP-0012 .. LAP-0026)
                        created_skus = []
                        failed = []
                        for step_i in range(15):
                            page.get_by_role("button", name="Nuevo producto").click()
                            page.wait_for_selector("button:has-text('Guardar producto')", timeout=5000)
                            # Wait for auto SKU value (at least LAP-0012)
                            page.wait_for_timeout(300)
                            sku_val = page.locator("input[placeholder='Ej. LAP-0003']").input_value()
                            page.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("Lenovo QA")
                            page.locator("input[placeholder='Modelo o línea específica']").fill(f"Batch QA02 {step_i+1}")
                            with page.expect_response(
                                lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST",
                                timeout=8000,
                            ) as resp_info:
                                page.get_by_role("button", name="Guardar producto").click()
                            resp = resp_info.value
                            if resp.status == 201:
                                created_skus.append(resp.json().get("sku"))
                            else:
                                failed.append((resp.status, resp.text()))
                            page.wait_for_selector("div[role='dialog']", state="hidden", timeout=5000)

                        # Now verify error keeps modal open and preserves input (duplicate serial test)
                        # First register an item with a unique serial, then try registering another with the SAME serial
                        dup_serial = f"SN-KEEP-{secrets.token_hex(3)}"
                        st_s, _ = api_post(
                            page,
                            "/inventario",
                            {
                                "categoriaId": "laptops",
                                "sku": "",
                                "qr": "",
                                "marca": "Dell",
                                "descripcion": "Serial anchor",
                                "numeroSerial": dup_serial,
                                "ubicacion": "Almacén 1",
                                "estado": "Disponible",
                                "precio": 100.0,
                            },
                        )
                        assert st_s == 201
                        page.get_by_role("button", name="Nuevo producto").click()
                        page.wait_for_timeout(300)
                        page.locator("input[placeholder='Ej. HP, Lenovo, Samsung']").fill("Marca Preserved")
                        page.locator("input[placeholder='Modelo o línea específica']").fill("Desc Preserved")
                        page.locator("input[placeholder='Código único del fabricante']").fill(dup_serial)
                        with page.expect_response(
                            lambda r: r.url.endswith("/api/v1/inventario") and r.request.method == "POST",
                            timeout=8000,
                        ) as err_resp_info:
                            page.get_by_role("button", name="Guardar producto").click()
                        err_resp = err_resp_info.value
                        page.wait_for_timeout(300)
                        modal_open_after_err = page.locator("button:has-text('Guardar producto')").is_visible()
                        preserved_desc = (
                            page.locator("input[placeholder='Modelo o línea específica']").input_value()
                            if modal_open_after_err
                            else ""
                        )
                        if modal_open_after_err:
                            page.get_by_role("button", name="Cancelar").click()

                        results["qa02"] = {
                            "prefilled_first_sku": created_skus[0] if created_skus else None,
                            "created_count": len(created_skus),
                            "last_created_sku": created_skus[-1] if created_skus else None,
                            "failed": failed,
                            "dup_serial_status": err_resp.status,
                            "modal_still_open_on_error": modal_open_after_err,
                            "preserved_description": preserved_desc,
                        }
                finally:
                    qa2_ctx.close()

                # ---------------- QA-03: Subscriptions renewal & plan changes across 3 tiers ----------------
                qa3_res: dict = {}

                # 3A: Basic -> renew + upgrade to Professional
                c_basic = browser.new_context()
                try:
                    page = c_basic.new_page()
                    ui_login(page, "e2ebasic/admin", USER_PW)
                    page.goto(f"{BASE_URL}/app/suscripcion", wait_until="domcontentloaded")
                    page.wait_for_selector("button:has-text('Renovar periodo')", timeout=8000)

                    page.get_by_role("button", name="Renovar periodo (simulado)").click()
                    with page.expect_response(
                        lambda r: r.url.endswith("/api/v1/saas/subscription/renew") and r.request.method == "POST",
                        timeout=8000,
                    ) as renew_r:
                        page.get_by_role("button", name="Confirmar pago simulado").click()
                    qa3_res["basic_renew_status"] = renew_r.value.status

                    if mode == "after":
                        page.wait_for_timeout(300)
                        page.get_by_role("button", name="Mejorar a Profesional").click()
                        with page.expect_response(
                            lambda r: r.url.endswith("/api/v1/saas/subscription/change-plan")
                            and r.request.method == "POST",
                            timeout=8000,
                        ) as upg_r:
                            page.get_by_role("button", name="Confirmar Plan Profesional").click()
                        qa3_res["basic_to_pro_status"] = upg_r.value.status
                finally:
                    c_basic.close()

                # 3B: Pro -> renew + upgrade to Enterprise (redirects to /empresa)
                c_pro = browser.new_context()
                try:
                    page = c_pro.new_page()
                    ui_login(page, "e2epro/admin", USER_PW)
                    page.goto(f"{BASE_URL}/app/suscripcion", wait_until="domcontentloaded")
                    page.wait_for_selector("button:has-text('Renovar periodo')", timeout=8000)

                    page.get_by_role("button", name="Renovar periodo (simulado)").click()
                    with page.expect_response(
                        lambda r: r.url.endswith("/api/v1/saas/subscription/renew") and r.request.method == "POST",
                        timeout=8000,
                    ) as pro_renew_r:
                        page.get_by_role("button", name="Confirmar pago simulado").click()
                    qa3_res["pro_renew_status"] = pro_renew_r.value.status

                    if mode == "after":
                        page.wait_for_timeout(300)
                        page.get_by_role("button", name="Escalar a Empresarial (simulado)").click()
                        with page.expect_response(
                            lambda r: r.url.endswith("/api/v1/saas/subscription/change-plan")
                            and r.request.method == "POST",
                            timeout=8000,
                        ) as pro_ent_r:
                            page.get_by_role("button", name="Confirmar Plan Empresarial").click()
                        qa3_res["pro_to_ent_status"] = pro_ent_r.value.status
                        page.wait_for_url(lambda u: "/empresa" in u, timeout=8000)
                        qa3_res["pro_to_ent_url"] = page.url.replace(BASE_URL, "")
                finally:
                    c_pro.close()

                # 3C: Enterprise -> renew + downgrade to Basic when over warehouse limit (409) + downgrade to Pro (200 -> /app)
                c_ent = browser.new_context()
                try:
                    page = c_ent.new_page()
                    ui_login(page, "e2eent/admin", USER_PW)
                    page.goto(f"{BASE_URL}/empresa/suscripcion", wait_until="domcontentloaded")
                    page.wait_for_selector("button:has-text('Renovar periodo')", timeout=8000)

                    page.get_by_role("button", name="Renovar periodo (simulado)").click()
                    with page.expect_response(
                        lambda r: r.url.endswith("/api/v1/saas/subscription/renew") and r.request.method == "POST",
                        timeout=8000,
                    ) as ent_renew_r:
                        page.get_by_role("button", name="Confirmar pago simulado").click()
                    qa3_res["ent_renew_status"] = ent_renew_r.value.status

                    if mode == "after":
                        # Close modal if open
                        page.wait_for_timeout(300)
                        # Create a 2nd warehouse in e2eent so downgrade to basic (limit 1) must be blocked with 409!
                        st_wh, _ = api_post(
                            page,
                            "/almacenes",
                            {
                                "nombre": "Almacén Norte",
                                "codigo": "ALM-N2",
                                "ubicacionClave": "Sede Norte",
                                "direccion": "Av Norte 100",
                                "responsable": "Ana",
                                "capacidad": 500,
                                "estado": "Operativo",
                                "region": "Norte",
                            },
                        )
                        assert st_wh == 201, f"Warehouse 2 failed: {st_wh}"

                        # Open downgrade modal via "Cambiar a Profesional ($59)", select "basic" first (blocked 409)
                        page.get_by_role("button", name="Cambiar a Profesional ($59)").click()
                        page.locator("div[role='dialog'] select").first.select_option("basic")
                        with page.expect_response(
                            lambda r: r.url.endswith("/api/v1/saas/subscription/change-plan")
                            and r.request.method == "POST",
                            timeout=8000,
                        ) as dg_block_r:
                            page.get_by_role("button", name="Confirmar cambio de plan").click()
                        qa3_res["ent_downgrade_blocked_status"] = dg_block_r.value.status
                        # Modal stays open with 409 error; switch select to "professional" (limit 3) and confirm -> /app
                        page.locator("div[role='dialog'] select").first.select_option("professional")
                        with page.expect_response(
                            lambda r: r.url.endswith("/api/v1/saas/subscription/change-plan")
                            and r.request.method == "POST",
                            timeout=8000,
                        ) as dg_ok_r:
                            page.get_by_role("button", name="Confirmar cambio de plan").click()
                        qa3_res["ent_downgrade_pro_status"] = dg_ok_r.value.status
                        page.wait_for_url(lambda u: "/app" in u, timeout=8000)
                        qa3_res["ent_downgrade_pro_url"] = page.url.replace(BASE_URL, "")
                finally:
                    c_ent.close()

                results["qa03"] = qa3_res

                # ---------------- QA-04: Historical MRR & Enterprise Asset Valuation ----------------
                qa4_res: dict = {}
                prev_day, prev_label = prev_month_anchor()
                prev_dt = datetime(prev_day.year, prev_day.month, prev_day.day, 12, 0, 0)

                # Backdate e2ehist company + initial revision in MySQL to prev_month
                eng_cat = mysql_admin_engine()
                try:
                    with eng_cat.connect() as conn:
                        conn.execute(
                            text(
                                f"UPDATE `{cat_db}`.saas_companies SET created_at=:dt, starts=:d WHERE id='e2ehist'"
                            ),
                            {"dt": prev_dt, "d": prev_day},
                        )
                        conn.execute(
                            text(
                                f"UPDATE `{cat_db}`.saas_subscription_revisions SET created_at=:dt, starts=:d WHERE company_id='e2ehist'"
                            ),
                            {"dt": prev_dt, "d": prev_day},
                        )
                finally:
                    eng_cat.dispose()

                # Check owner stats BEFORE plan upgrade, upgrade e2ehist via tenant change-plan, check stats AFTER
                owner_ctx = browser.new_context()
                h_upgrade_ctx = browser.new_context()
                try:
                    o_page = owner_ctx.new_page()
                    st, _ = api_post(o_page, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                    assert st == 200
                    _, stats_before = api_get(o_page, "/saas/stats")
                    prev_mrr_before = next(
                        (p["mrr_usd"] for p in stats_before["monthly_series"] if p["month"] == prev_label),
                        None,
                    )

                    hu_page = h_upgrade_ctx.new_page()
                    st_hu, _ = api_post(hu_page, "/auth/login", {"usuario": "e2ehist/admin", "password": USER_PW})
                    assert st_hu == 200
                    st_up, up_body = api_post(
                        hu_page,
                        "/saas/subscription/change-plan",
                        {
                            "plan_id": "enterprise",
                            "payment_method": "card_sim",
                            "simulated_payment_confirmed": True,
                        },
                    )
                    assert st_up == 200, f"e2ehist upgrade failed: {st_up} {up_body}"

                    _, stats_after = api_get(o_page, "/saas/stats")
                    prev_mrr_after = next(
                        (p["mrr_usd"] for p in stats_after["monthly_series"] if p["month"] == prev_label),
                        None,
                    )
                    qa4_res["mrr_prev_month_label"] = prev_label
                    qa4_res["mrr_prev_before_upgrade"] = prev_mrr_before
                    qa4_res["mrr_prev_after_upgrade"] = prev_mrr_after
                finally:
                    h_upgrade_ctx.close()
                    owner_ctx.close()

                # Now check Enterprise historical asset valuation on e2ehist (now enterprise)
                hist_tenant_db = tenant_prefix + hashlib.sha256(b"e2ehist").hexdigest()[:32]
                h_ctx = browser.new_context()
                try:
                    h_page = h_ctx.new_page()
                    st, _ = api_post(h_page, "/auth/login", {"usuario": "e2ehist/admin", "password": USER_PW})
                    assert st == 200
                    st_a, asset = api_post(
                        h_page,
                        "/inventario",
                        {
                            "categoriaId": "laptops",
                            "sku": "",
                            "qr": "",
                            "marca": "Apple",
                            "descripcion": "Asset hist QA04",
                            "ubicacion": "Almacén 1",
                            "estado": "Disponible",
                            "precio": 1000.0,
                        },
                    )
                    if mode == "before" and st_a == 422:
                        st_a, asset = api_post(
                            h_page,
                            "/inventario",
                            {
                                "categoriaId": "laptops",
                                "sku": "LAP-0001",
                                "qr": "QR-LAP-0001",
                                "marca": "Apple",
                                "descripcion": "Asset hist QA04",
                                "ubicacion": "Almacén 1",
                                "estado": "Disponible",
                                "precio": 1000.0,
                            },
                        )
                    assert st_a == 201, f"Hist asset seed failed: {st_a} {asset}"

                    # Backdate the asset creation audit log & valuation event (if table exists) to prev_month
                    eng_t = mysql_admin_engine()
                    try:
                        with eng_t.connect() as conn:
                            conn.execute(
                                text(
                                    f"UPDATE `{hist_tenant_db}`.inventory_assets SET created_at=:dt WHERE id=:id"
                                ),
                                {"dt": prev_dt, "id": asset["id"]},
                            )
                            conn.execute(
                                text(
                                    f"UPDATE `{hist_tenant_db}`.audit_logs SET occurred_at=:dt WHERE element=:sku"
                                ),
                                {"dt": prev_dt, "sku": asset["sku"]},
                            )
                            has_val_tbl = conn.scalar(
                                text(
                                    "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=:db AND TABLE_NAME='inventory_valuation_events'"
                                ),
                                {"db": hist_tenant_db},
                            )
                            if has_val_tbl:
                                conn.execute(
                                    text(
                                        f"UPDATE `{hist_tenant_db}`.inventory_valuation_events SET occurred_at=:dt WHERE asset_id=:id"
                                    ),
                                    {"dt": prev_dt, "id": asset["id"]},
                                )
                    finally:
                        eng_t.dispose()

                    _, an_before = api_get(h_page, "/empresa/analitica?months=6")
                    val_before = next(
                        (
                            pt.get("cumulative_value_pen")
                            for pt in an_before.get("monthly_evolution", [])
                            if pt.get("month") == prev_label
                        ),
                        None,
                    )

                    # Edit asset price today from 1000 -> 5000
                    st_ed, _ = api_put(
                        h_page,
                        f"/inventario/{asset['id']}",
                        {
                            "categoriaId": "laptops",
                            "sku": asset["sku"],
                            "qr": asset["qr"],
                            "marca": "Apple",
                            "descripcion": "Asset hist QA04",
                            "ubicacion": "Almacén 1",
                            "estado": "Disponible",
                            "precio": 5000.0,
                            "version": asset.get("version", 1),
                        },
                    )
                    assert st_ed == 200
                    _, an_after = api_get(h_page, "/empresa/analitica?months=6")
                    val_after = next(
                        (
                            pt.get("cumulative_value_pen")
                            for pt in an_after.get("monthly_evolution", [])
                            if pt.get("month") == prev_label
                        ),
                        None,
                    )
                    qa4_res["val_prev_month_label"] = prev_label
                    qa4_res["val_prev_before_price_edit"] = val_before
                    qa4_res["val_prev_after_price_edit"] = val_after
                finally:
                    h_ctx.close()

                results["qa04"] = qa4_res
            finally:
                browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()
        teardown_isolated_mysql(cat_db, tenant_prefix)
        shutil.rmtree(tmpdir, ignore_errors=True)

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["before", "after"], required=True)
    args = parser.parse_args()
    out = run_suite(args.mode)
    print(json.dumps(out, indent=2, ensure_ascii=False))
