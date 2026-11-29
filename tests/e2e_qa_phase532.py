"""Isolated Playwright + MySQL E2E verification for Phase 5.3.2 (QA-05..QA-09).

Creates temporary databases prefixed with `invtenant_e2e532` on local Docker MySQL,
starts an isolated uvicorn server on port 18521 serving frontend/dist + API,
reproduces/verifies QA-05 through QA-09 via Chromium, and drops temp DBs on exit.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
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
PORT = 18521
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


def api_get_raw(page, path: str) -> tuple[int, str]:
    res = page.request.get(f"{BASE_URL}/api/v1{path}")
    return res.status, res.text()


def ui_login(page, username: str, password: str) -> None:
    page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
    page.locator("form input").nth(0).fill(username)
    page.locator("form input[type='password']").first.fill(password)
    page.locator("form button[type='submit']").click()
    page.wait_for_url(lambda u: "/login" not in u, timeout=12000)


def check_category_button_hit_target(page, width: int, height: int) -> dict:
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(150)
    page.get_by_role("button", name="Nuevo producto").click()
    btn = page.get_by_role("button", name="Agregar nueva categoría")
    btn.wait_for(state="visible", timeout=5000)
    btn.scroll_into_view_if_needed()
    box = btn.bounding_box()
    assert box is not None, "Missing bounding box for Agregar nueva categoría"
    cx = box["x"] + box["width"] / 2.0
    cy = box["y"] + box["height"] / 2.0
    hit = page.evaluate(
        """([x, y]) => {
            const el = document.elementFromPoint(x, y);
            if (!el) return { tag: null, insideDialog: false, matchesButton: false };
            const dialog = el.closest('[role="dialog"]');
            const btn = el.closest('button');
            return {
                tag: el.tagName,
                insideHeader: Boolean(el.closest('header')),
                insideDialog: Boolean(dialog),
                buttonText: btn ? btn.textContent.trim() : null,
            };
        }""",
        [cx, cy],
    )
    clicked_ok = False
    if hit["insideDialog"] and hit.get("buttonText") and "Agregar nueva categoría" in hit["buttonText"]:
        btn.click()
        clicked_ok = page.get_by_role("button", name="Crear categoría").is_visible()
    page.keyboard.press("Escape")
    page.wait_for_selector("div[role='dialog']", state="hidden", timeout=4000)
    return {
        "viewport": f"{width}x{height}",
        "inside_header": hit["insideHeader"],
        "inside_dialog": hit["insideDialog"],
        "clicked_ok": clicked_ok,
    }


def run_suite(mode: str) -> dict:
    tag = secrets.token_hex(3)
    cat_db = f"invtenant_e2e532cat_{tag}"
    tenant_prefix = f"invtenant_e2e532t_{tag}_"
    tmpdir = Path(tempfile.mkdtemp(prefix="e2e-qa532-"))
    setup_isolated_mysql(cat_db)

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

    results: dict = {"mode": mode, "qa05": {}, "qa06": {}, "qa07": {}, "qa08": {}, "qa09": {}}

    try:
        wait_port("127.0.0.1", PORT, timeout=25.0)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
            try:
                # Seed companies across all 3 tiers
                seed_ctx = browser.new_context()
                seed_page = seed_ctx.new_page()
                st, _ = api_post(seed_page, "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200
                for key, name, plan in [
                    ("qa5basic", "QA5 Básico SAC", "basic"),
                    ("qa5pro", "QA5 Pro SAC", "professional"),
                    ("qa5ent", "QA5 Corp SAC", "enterprise"),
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

                # ---------------- QA-05: Dynamic Plan Catalog Sync ----------------
                # Owner edits enterprise plan temporarily: $217, 14,000 products, 9 warehouses
                st_plan, body_plan = api_put(
                    seed_page,
                    "/saas/plans/enterprise",
                    {
                        "name": "Empresarial",
                        "price_monthly_usd": 217,
                        "compare_at_usd": 300,
                        "tagline": "Plan Empresarial ajustado temporalmente",
                        "popular": False,
                        "benefits": [
                            "Hasta 50 usuarios simultáneos",
                            "Hasta 14,000 productos registrados",
                            "Hasta 9 almacenes regionales",
                        ],
                        "users": 50,
                        "products": 14000,
                        "warehouses": 9,
                    },
                )
                assert st_plan == 200, f"Plan update failed: {st_plan} {body_plan}"

                ent_ctx = browser.new_context(viewport={"width": 1440, "height": 950})
                try:
                    page = ent_ctx.new_page()
                    ui_login(page, "qa5ent/admin", USER_PW)
                    page.locator("header").first.wait_for(state="visible", timeout=8000)
                    page.wait_for_timeout(600)
                    header_text = page.locator("header").first.inner_text()
                    overview_text = page.locator("main").inner_text()

                    page.goto(f"{BASE_URL}/empresa/inventario", wait_until="domcontentloaded")
                    page.wait_for_selector("button:has-text('Nuevo producto')", timeout=8000)
                    page.wait_for_timeout(400)
                    inv_text = page.locator("main").inner_text()

                    page.goto(f"{BASE_URL}/empresa/almacenes", wait_until="domcontentloaded")
                    page.wait_for_selector("text=Red de almacenes corporativos", timeout=8000)
                    page.wait_for_timeout(400)
                    wh_text = page.locator("main").inner_text()

                    page.goto(f"{BASE_URL}/empresa/suscripcion", wait_until="domcontentloaded")
                    page.wait_for_selector("text=Plan contratado y cuotas", timeout=8000)
                    page.wait_for_timeout(400)
                    sub_text = page.locator("main").inner_text()

                    # Public pages sync check (/planes, /crear-cuenta, /soporte)
                    page.goto(f"{BASE_URL}/soporte", wait_until="domcontentloaded")
                    page.wait_for_selector("#contact-plan", timeout=8000)
                    page.wait_for_timeout(400)
                    contact_plan_html = page.locator("#contact-plan").inner_text()

                    page.goto(f"{BASE_URL}/planes", wait_until="domcontentloaded")
                    page.wait_for_selector("text=Empresarial", timeout=8000)
                    page.wait_for_timeout(400)
                    planes_text = page.locator("main").inner_text()

                    results["qa05"] = {
                        "header_has_217": "$217" in header_text,
                        "overview_has_14000_and_9": ("14,000" in overview_text or "14.000" in overview_text) and ("9 almacenes" in overview_text or "Hasta 9" in overview_text),
                        "inventory_has_14000": "14,000" in inv_text,
                        "warehouses_has_9_not_10": ("de 9 almacenes" in wh_text and "/9)" in wh_text),
                        "subscription_has_217_and_9": "$217" in sub_text and ("/ 9" in sub_text or "9 almacenes" in sub_text),
                        "contact_select_has_217": "$217" in contact_plan_html,
                        "planes_has_217": "$217" in planes_text,
                    }
                finally:
                    ent_ctx.close()

                # Restore official Enterprise plan ($200, 50, 15000, 10)
                st_restore, _ = api_put(
                    seed_page,
                    "/saas/plans/enterprise",
                    {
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
                )
                assert st_restore == 200

                # ---------------- QA-06: Modal stacking / header click interception ----------------
                qa6_res = {}
                for tier_label, cred, inv_route in [
                    ("basic", "qa5basic/admin", "/app/inventario"),
                    ("professional", "qa5pro/admin", "/app/inventario"),
                    ("enterprise", "qa5ent/admin", "/empresa/inventario"),
                ]:
                    c6 = browser.new_context()
                    try:
                        p6 = c6.new_page()
                        ui_login(p6, cred, USER_PW)
                        p6.goto(f"{BASE_URL}{inv_route}", wait_until="domcontentloaded")
                        p6.wait_for_selector("button:has-text('Nuevo producto')", timeout=8000)
                        qa6_res[tier_label] = [
                            check_category_button_hit_target(p6, 1440, 950),
                            check_category_button_hit_target(p6, 768, 1024),
                            check_category_button_hit_target(p6, 390, 844),
                        ]
                    finally:
                        c6.close()
                results["qa06"] = qa6_res

                # ---------------- QA-07: Real Contact Form + MySQL persistence + Owner view ----------------
                c7 = browser.new_context()
                try:
                    p7 = c7.new_page()
                    p7.goto(f"{BASE_URL}/soporte", wait_until="domcontentloaded")
                    p7.wait_for_selector("#contact-name", timeout=8000)
                    p7.locator("#contact-name").fill("Lucía Paredes")
                    p7.locator("#contact-company").fill("Distribuidora Pacífico Sur")
                    p7.locator("#contact-email").fill("lucia@pacifico-sur.example.com")
                    p7.locator("#contact-plan").select_option("professional")
                    p7.locator("#contact-message").fill("Necesitamos migrar 3 almacenes este mes.")

                    contact_requests = []

                    def on_contact_req(req):
                        if "/saas/contact" in req.url and req.request.method if hasattr(req, "request") else req.method == "POST":
                            contact_requests.append(req.url)

                    p7.on(
                        "request",
                        lambda req: contact_requests.append(f"{req.method} {req.url}")
                        if "/saas/contact" in req.url
                        else None,
                    )
                    p7.locator("#contacto button[type='submit']").click()
                    p7.wait_for_selector("#contacto h3", timeout=6000)
                    conf_title = p7.locator("#contacto h3").inner_text()
                    conf_body = p7.locator("#contacto").inner_text()

                    owner_saw_inquiry = False
                    owner_status_updated = False
                    if mode == "after":
                        # Verify via owner API & Owner UI that inquiry persisted in MySQL and cannot be read anonymously
                        anon_st, _ = api_get_raw(p7, "/saas/contact-inquiries")
                        ui_login(p7, "admin", ADMIN_PW)
                        p7.goto(f"{BASE_URL}/admin/empresas", wait_until="domcontentloaded")
                        p7.wait_for_selector("text=Distribuidora Pacífico Sur", timeout=8000)
                        owner_saw_inquiry = True
                        # Mark inquiry reviewed via Owner API & verify status update persists
                        st_list, list_raw = api_get_raw(p7, "/saas/contact-inquiries")
                        if st_list == 200:
                            inquiries = json.loads(list_raw)
                            match = next((i for i in inquiries if i["email"] == "lucia@pacifico-sur.example.com"), None)
                            if match:
                                res_patch = p7.request.patch(
                                    f"{BASE_URL}/api/v1/saas/contact-inquiries/{match['id']}",
                                    data={"status": "contacted", "owner_notes": "Atendido por QA"},
                                )
                                owner_status_updated = (res_patch.status == 200 and res_patch.json()["status"] == "contacted")
                        results["qa07"]["anon_blocked_status"] = anon_st

                    results["qa07"].update(
                        {
                            "post_requests": contact_requests,
                            "confirmation_title": conf_title,
                            "claims_email_sent": "correo enviado" in conf_body.lower() or "email enviado" in conf_body.lower(),
                            "owner_saw_inquiry": owner_saw_inquiry,
                            "owner_status_updated": owner_status_updated,
                        }
                    )
                finally:
                    c7.close()

                # ---------------- QA-08: CSV Formula Injection Neutralization ----------------
                c8 = browser.new_context()
                try:
                    p8 = c8.new_page()
                    st8, _ = api_post(p8, "/auth/login", {"usuario": "qa5ent/admin", "password": USER_PW})
                    assert st8 == 200
                    st_a, _ = api_post(
                        p8,
                        "/inventario",
                        {
                            "categoriaId": "laptops",
                            "sku": "CSV-SEC-0001",
                            "qr": "QR-CSV-SEC-0001",
                            "marca": "=CMD|'/C calc'!A0",
                            "descripcion": "+SUM(1,2)",
                            "numeroSerial": "-10+20",
                            "proveedor": "@HYPERLINK(\"http://evil.invalid\")",
                            "ubicacion": "Almacén 1",
                            "estado": "Reemplazo requerido",
                            "precio": 100.0,
                        },
                    )
                    assert st_a == 201

                    _, inv_csv = api_get_raw(p8, "/reportes/inventario/csv")
                    _, mov_csv = api_get_raw(p8, "/movimientos/export?format=csv")
                    _, exec_csv = api_get_raw(p8, "/empresa/reportes/ejecutivo/csv")

                    inv_rows = list(csv.reader(io.StringIO(inv_csv.lstrip("\ufeff"))))
                    sec_row = next(r for r in inv_rows if r[0] == "CSV-SEC-0001")
                    results["qa08"] = {
                        "brand_cell": sec_row[3],
                        "desc_cell": sec_row[4],
                        "serial_cell": sec_row[5],
                        "supplier_cell": sec_row[9],
                        "formula_neutralized": all(cell.startswith("'") for cell in (sec_row[3], sec_row[4], sec_row[5], sec_row[9])),
                        "mov_csv_ok": len(mov_csv.splitlines()) >= 2,
                        "exec_csv_ok": "Valorización" in exec_csv,
                    }

                    # ---------------- QA-09: Validation Spanish, Singular/Plural, No Mojibake ----------------
                    res_422 = p8.request.post(
                        f"{BASE_URL}/api/v1/saas/subscription/renew",
                        data={"payment_method": "bad_method", "simulated_payment_confirmed": True},
                    )
                    body_422 = res_422.text()
                    _, alerts_raw = api_get_raw(p8, "/empresa/alertas")
                    alerts_json = json.loads(alerts_raw)
                    rep_alert = next((i for i in alerts_json["items"] if i["id"] == "rep-required"), {})

                    res_401 = p8.request.post(
                        f"{BASE_URL}/api/v1/auth/login",
                        data={"usuario": "admin", "password": "WrongPassword999"},
                    )
                    body_401 = res_401.text()

                    res_422_json = res_422.json()
                    msg_422 = " ".join(str(d.get("msg", "")) for d in res_422_json.get("detail", [])) if isinstance(res_422_json.get("detail"), list) else str(res_422_json.get("detail", ""))
                    results["qa09"] = {
                        "val_422_msg": msg_422,
                        "val_422_has_english": "input should be" in body_422.lower(),
                        "val_422_msg_has_raw_field": "payment_method" in msg_422.lower(),
                        "singular_alert_title": rep_alert.get("title", ""),
                        "singular_ok": rep_alert.get("title", "") == "1 equipo marcado para reemplazo",
                        "auth_401_has_mojibake": "Ã" in body_401,
                    }
                finally:
                    c8.close()

                seed_page.close()
                seed_ctx.close()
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
    print(json.dumps(run_suite(args.mode), indent=2, ensure_ascii=False))
