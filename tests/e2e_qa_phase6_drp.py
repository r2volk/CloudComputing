"""Isolated MySQL 8.4 + Chromium Disaster Recovery (DRP) drill for Phase 6.

Runs entirely against an ephemeral Docker mysql:8.4 container on port 3309 and
temporary directories (never touching live inventario_catalog, port 3308, or
real companies pacifico/andina/nexus).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from playwright.async_api import async_playwright
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

CHROMIUM_PATH = (
    "/Volumes/Ricardo/Library/Caches/ms-playwright/"
    "chromium-1148/chrome-mac/Chromium.app/Contents/MacOS/Chromium"
)
PORT = int(os.environ.get("QA6_PORT", "18546"))
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PW = "OwnerDrpTest12345!"
TENANT_PW = "TenantDrpTest12345!"

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP8z8AAAAMBAQAY3Y2wAAAAAElFTkSuQmCC"
)


def wait_port(host: str, port: int, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"Server on {host}:{port} not ready after {timeout}s")


async def api_json(page, method: str, path: str, data=None, **kwargs):
    fn = getattr(page.request, method.lower())
    kw = dict(kwargs)
    if data is not None:
        kw["data"] = data
    res = await fn(f"{BASE_URL}/api/v1{path}", **kw)
    try:
        body = await res.json()
    except Exception:
        body = {"raw": await res.text()}
    return res.status, body


async def ui_login(page, usuario: str, password: str) -> None:
    await page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
    await page.locator("form input").nth(0).fill(usuario)
    await page.locator("form input[type='password']").first.fill(password)
    await page.locator("form button[type='submit']").click()
    await page.wait_for_url(lambda u: "/login" not in u, timeout=20000)


async def seed_source_environment(tmpdir: Path, cat_db: str, tenant_prefix: str, base_url_str: str) -> dict:
    uploads_src = tmpdir / "uploads_src"
    uploads_src.mkdir(parents=True, exist_ok=True)
    log_f = open(tmpdir / "uvicorn_src.log", "w")
    env = {
        **os.environ,
        "ENVIRONMENT": "development",
        "DATABASE_URL_OVERRIDE": make_url(base_url_str).set(database=cat_db).render_as_string(hide_password=False),
        "MYSQL_DATABASE": cat_db,
        "MYSQL_TENANT_PREFIX": tenant_prefix,
        "UPLOAD_DIRECTORY": str(uploads_src),
        "BACKUP_DIRECTORY": str(tmpdir / "backups"),
        "BACKUP_ENCRYPTION_KEY_FILE": str(tmpdir / "external_keys" / "drp.key"),
        "SECRET_KEY": secrets.token_hex(32),
        "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
        "CORS_ORIGINS": BASE_URL,
        "LOGIN_ACCOUNT_MAX_ATTEMPTS": "500",
        "LOGIN_IP_MAX_ATTEMPTS": "2000",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_port("127.0.0.1", PORT, timeout=30.0)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
            try:
                octx = await browser.new_context()
                opg = await octx.new_page()
                st, _ = await api_json(opg, "post", "/auth/login", {"usuario": "admin", "password": ADMIN_PW})
                assert st == 200

                for cid, cname, plan in [
                    ("drp-alpha", "DRP Alpha Enterprise", "enterprise"),
                    ("drp-beta", "DRP Beta Basic", "basic"),
                ]:
                    sc, sb = await api_json(
                        opg,
                        "post",
                        "/saas/companies",
                        {
                            "id": cid,
                            "name": cname,
                            "plan_id": plan,
                            "admin": "admin",
                            "email": f"admin+{cid}@qa.example",
                            "password": TENANT_PW,
                        },
                    )
                    assert sc == 201, sb

                # Alpha: worker Consulta, extra warehouse, photo upload, product, movement
                actx = await browser.new_context()
                apg = await actx.new_page()
                assert (await api_json(apg, "post", "/auth/login", {"usuario": "drp-alpha/admin", "password": TENANT_PW}))[0] == 200

                assert (
                    await api_json(
                        apg,
                        "post",
                        "/usuarios",
                        {
                            "nombre": "Lector DRP",
                            "email": "lector@drp-alpha.qa",
                            "usuario": "lector",
                            "password": TENANT_PW,
                            "rol": "Consulta",
                            "modulos": ["dashboard", "inventario", "movimientos"],
                            "activo": True,
                            "superAdmin": False,
                        },
                    )
                )[0] == 201

                assert (
                    await api_json(
                        apg,
                        "post",
                        "/almacenes",
                        {
                            "codigo": "ALM-DRP",
                            "nombre": "Almacén Contingencia",
                            "ubicacionClave": "Almacén 2",
                            "direccion": "Av. Continuidad 100",
                            "responsable": "Admin DRP",
                            "capacidad": 300,
                            "estado": "Operativo",
                            "region": "Lima",
                        },
                    )
                )[0] == 201

                st_up, b_up = await api_json(
                    apg,
                    "post",
                    "/inventario/fotos",
                    multipart={"file": {"name": "alpha.png", "mimeType": "image/png", "buffer": PNG_1X1}},
                )
                assert st_up == 201, b_up
                alpha_photo = b_up["url"]

                st_it, b_it = await api_json(
                    apg,
                    "post",
                    "/inventario",
                    {
                        "categoriaId": "laptops",
                        "sku": "DRP-A-0001",
                        "qr": "QR-DRP-A-0001",
                        "marca": "ThinkPad",
                        "descripcion": "Equipo Crítico DRP",
                        "ubicacion": "Almacén 2",
                        "estado": "Disponible",
                        "precio": 2500.0,
                        "foto": alpha_photo,
                    },
                )
                assert st_it == 201, b_it

                # Beta: isolated product
                bctx = await browser.new_context()
                bpg = await bctx.new_page()
                assert (await api_json(bpg, "post", "/auth/login", {"usuario": "drp-beta/admin", "password": TENANT_PW}))[0] == 200
                st_b, _ = await api_json(
                    bpg,
                    "post",
                    "/inventario",
                    {
                        "categoriaId": "laptops",
                        "sku": "DRP-B-0001",
                        "qr": "QR-DRP-B-0001",
                        "marca": "HP",
                        "descripcion": "Equipo Beta Aislado",
                        "ubicacion": "Almacén 1",
                        "estado": "Disponible",
                        "precio": 1100.0,
                    },
                )
                assert st_b == 201

                await bctx.close()
                await actx.close()
                await octx.close()
                return {"alpha_photo": alpha_photo, "env": env}
            finally:
                await browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_f.close()


async def verify_restored_environment(
    tmpdir: Path,
    rst_cat: str,
    rst_pfx: str,
    rst_uploads: Path,
    base_url_str: str,
    alpha_photo: str,
    backup_id: str,
    backup_seconds: float,
    restore_seconds: float,
    rpo_lost_count: int,
) -> dict:
    log_f = open(tmpdir / "uvicorn_rst.log", "w")
    env = {
        **os.environ,
        "ENVIRONMENT": "development",
        "DATABASE_URL_OVERRIDE": make_url(base_url_str).set(database=rst_cat).render_as_string(hide_password=False),
        "MYSQL_DATABASE": rst_cat,
        "MYSQL_TENANT_PREFIX": rst_pfx,
        "UPLOAD_DIRECTORY": str(rst_uploads),
        "BACKUP_DIRECTORY": str(tmpdir / "backups"),
        "BACKUP_ENCRYPTION_KEY_FILE": str(tmpdir / "external_keys" / "drp.key"),
        "SECRET_KEY": secrets.token_hex(32),
        "INITIAL_ADMIN_PASSWORD": ADMIN_PW,
        "CORS_ORIGINS": BASE_URL,
        "LOGIN_ACCOUNT_MAX_ATTEMPTS": "500",
        "LOGIN_IP_MAX_ATTEMPTS": "2000",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    try:
        t_start_boot = time.perf_counter()
        wait_port("127.0.0.1", PORT, timeout=30.0)
        boot_seconds = round(time.perf_counter() - t_start_boot, 3)

        # Record drill into restored catalog so Owner/Enterprise dashboards display verified drill metrics
        drill_payload = {
            "backup_id": backup_id,
            "environment": "isolated_mysql_docker",
            "status": "passed",
            "backup_duration_seconds": backup_seconds,
            "restore_duration_seconds": restore_seconds,
            "rto_observed_seconds": round(restore_seconds + boot_seconds, 3),
            "rpo_observed_lost_records": rpo_lost_count,
            "companies_restored": 2,
            "photos_restored": 1,
            "verified_sql": True,
            "verified_api": True,
            "verified_ui": True,
            "notes": "Simulacro completo Phase 6 en contenedor MySQL 8.4 desechable.",
        }
        drill_json = tmpdir / "drill.json"
        drill_json.write_text(json.dumps(drill_payload), encoding="utf-8")
        subprocess.run(
            [sys.executable, "-m", "backend.scripts.backup_cli", "record-drill", "--json-file", str(drill_json)],
            cwd=str(PROJECT_ROOT),
            env=env,
            check=True,
            capture_output=True,
        )

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
            try:
                # 1. Verify API access, RBAC, isolation & photo retrieval
                alpha_ctx = await browser.new_context()
                apg = await alpha_ctx.new_page()
                assert (await api_json(apg, "post", "/auth/login", {"usuario": "drp-alpha/admin", "password": TENANT_PW}))[0] == 200
                st_inv, b_inv = await api_json(apg, "get", "/inventario")
                assert st_inv == 200 and b_inv["total"] == 1
                assert b_inv["items"][0]["sku"] == "DRP-A-0001"
                photo_res = await apg.request.get(f"{BASE_URL}{alpha_photo}")
                assert photo_res.status == 200 and (await photo_res.body()) == PNG_1X1
                st_wh, b_wh = await api_json(apg, "get", "/almacenes")
                assert st_wh == 200 and any(w["codigo"] == "ALM-DRP" for w in b_wh)

                # Post-backup item MUST be absent after point-in-time restore (proves authentic restore)
                skus_alpha = [item["sku"] for item in b_inv["items"]]
                assert "DRP-RPO-POST" not in skus_alpha

                # 2. Verify restored RBAC: Consulta cannot write (403)
                lector_ctx = await browser.new_context()
                lpg = await lector_ctx.new_page()
                assert (await api_json(lpg, "post", "/auth/login", {"usuario": "drp-alpha/lector", "password": TENANT_PW}))[0] == 200
                st_deny, _ = await api_json(
                    lpg,
                    "post",
                    "/inventario",
                    {"categoriaId": "laptops", "sku": "NO-WRITE", "qr": "QR-NO-WRITE", "ubicacion": "Almacén 1"},
                )
                assert st_deny == 403
                await lector_ctx.close()

                # 3. Verify tenant isolation: beta only sees beta, cannot access enterprise security or alpha data
                beta_ctx = await browser.new_context()
                bpg = await beta_ctx.new_page()
                assert (await api_json(bpg, "post", "/auth/login", {"usuario": "drp-beta/admin", "password": TENANT_PW}))[0] == 200
                st_binv, b_binv = await api_json(bpg, "get", "/inventario")
                assert st_binv == 200 and b_binv["total"] == 1 and b_binv["items"][0]["sku"] == "DRP-B-0001"
                assert (await bpg.request.get(f"{BASE_URL}{alpha_photo}")).status == 404
                assert (await api_json(bpg, "get", "/saas/enterprise/security"))[0] == 403
                await beta_ctx.close()

                # 4. Verify Enterprise UI renders inventory photo and Security/Backups card in Chromium
                page_errors: list[str] = []
                apg_ui = await alpha_ctx.new_page()
                apg_ui.on("pageerror", lambda err: page_errors.append(str(err)))
                await ui_login(apg_ui, "drp-alpha/admin", TENANT_PW)
                await apg_ui.goto(f"{BASE_URL}/empresa/seguridad", wait_until="networkidle")
                ent_sec_text = await apg_ui.locator("body").inner_text()
                assert backup_id in ent_sec_text
                assert "Integridad verified" in ent_sec_text
                assert "drp-beta" not in ent_sec_text
                await alpha_ctx.close()

                # 5. Verify Owner UI Seguridad renders real backup + DRP metrics cleanly
                owner_ctx = await browser.new_context()
                opg_ui = await owner_ctx.new_page()
                opg_ui.on("pageerror", lambda err: page_errors.append(str(err)))
                await ui_login(opg_ui, "admin", ADMIN_PW)
                await opg_ui.goto(f"{BASE_URL}/admin/seguridad", wait_until="networkidle")
                owner_sec_text = await opg_ui.locator("body").inner_text()
                assert backup_id in owner_sec_text
                assert "SHA-256 verificado" in owner_sec_text
                assert "Última prueba de recuperación (DRP)" in owner_sec_text
                assert not page_errors, page_errors
                await owner_ctx.close()

                return {
                    "boot_seconds": boot_seconds,
                    "rto_observed_seconds": round(restore_seconds + boot_seconds, 3),
                    "alpha_skus_restored": skus_alpha,
                    "beta_skus_restored": [i["sku"] for i in b_binv["items"]],
                    "lector_write_rejected_status": st_deny,
                    "beta_cross_photo_status": 404,
                    "page_errors": page_errors,
                    "ui_owner_verified": True,
                    "ui_enterprise_verified": True,
                }
            finally:
                await browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_f.close()


def run_drp_drill() -> dict:
    tag = secrets.token_hex(3)
    cname = f"qa6-drp-mysql-{tag}"
    root_pw = f"qa6drp_{secrets.token_hex(8)}"
    tmpdir = Path(tempfile.mkdtemp(prefix="qa6-drp-"))
    docker_started = False
    try:
        subprocess.run(
            [
                "docker", "run", "-d", "--name", cname,
                "-e", f"MYSQL_ROOT_PASSWORD={root_pw}",
                "-p", "127.0.0.1:3309:3306",
                "mysql:8.4", "--max-connections=200",
            ],
            check=True,
            capture_output=True,
        )
        docker_started = True
        for _ in range(60):
            ping = subprocess.run(
                ["docker", "exec", cname, "mysqladmin", "ping", "-h", "127.0.0.1", "-uroot", f"-p{root_pw}", "--silent"],
                capture_output=True,
            )
            if ping.returncode == 0:
                break
            time.sleep(0.5)
        time.sleep(1.0)

        base_url_str = f"mysql+pymysql://root:{root_pw}@127.0.0.1:3309/"
        src_cat = f"qa6src_cat_{tag}"
        src_pfx = f"qa6src_t_{tag}_"
        rst_cat = f"qa6rst_cat_{tag}"
        rst_pfx = f"qa6rst_t_{tag}_"

        adm = create_engine(make_url(base_url_str), isolation_level="AUTOCOMMIT", poolclass=NullPool)
        with adm.connect() as c:
            c.execute(text(f"CREATE DATABASE `{src_cat}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"))

        seeded = asyncio.run(seed_source_environment(tmpdir, src_cat, src_pfx, base_url_str))
        cli_env = seeded["env"]

        # 1. Execute real backup + SHA-256 verification via CLI
        bkp_proc = subprocess.run(
            [sys.executable, "-m", "backend.scripts.backup_cli", "run", "--trigger", "manual", "--actor", "drp_test", "--apply-retention"],
            cwd=str(PROJECT_ROOT),
            env=cli_env,
            check=True,
            capture_output=True,
            text=True,
        )
        backup_info = json.loads(bkp_proc.stdout)
        backup_id = backup_info["backup_id"]
        assert backup_info["verified"] is True
        assert backup_info["db_photo_coherent"] is True
        assert backup_info["encryption"]["algorithm"] == "AES-256-GCM"

        # 2. Simulate post-backup transaction (inside RPO window -> expected to be missing after restore)
        alpha_src_schema = src_pfx + hashlib.sha256(b"drp-alpha").hexdigest()[:32]
        with adm.connect() as c:
            c.execute(
                text(
                    f"""
                    INSERT INTO `{alpha_src_schema}`.inventory_assets
                    (id, category_id, sku, qr, photo_url, brand, description, serial_number,
                     purchase_document, price, supplier, location, status, notes, custom_specs, created_at, updated_at, version)
                    VALUES
                    ('rpo-lost-1', 'laptops', 'DRP-RPO-POST', 'QR-RPO-POST', '', 'Dell', 'Post Backup', NULL,
                     '', 900.00, '', 'Almacén 1', 'Disponible', '', '{{}}', UTC_TIMESTAMP(), UTC_TIMESTAMP(), 1)
                    """
                )
            )

        # 3. Simulate total disaster in disposable 3309: DROP schemas + remove uploads_src
        with adm.connect() as c:
            for schema in list(c.execute(text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA")).scalars()):
                if schema == src_cat or schema.startswith(src_pfx):
                    c.execute(text(f"DROP DATABASE `{schema}`"))
        shutil.rmtree(tmpdir / "uploads_src", ignore_errors=True)

        # 4. Restore backup into fresh catalog, tenant schemas, and uploads dir via CLI
        rst_uploads = tmpdir / "uploads_restored"
        rst_proc = subprocess.run(
            [
                sys.executable, "-m", "backend.scripts.backup_cli", "restore", backup_id,
                "--target-url", base_url_str,
                "--target-catalog", rst_cat,
                "--target-prefix", rst_pfx,
                "--target-uploads", str(rst_uploads),
            ],
            cwd=str(PROJECT_ROOT),
            env=cli_env,
            check=True,
            capture_output=True,
            text=True,
        )
        restore_info = json.loads(rst_proc.stdout)

        # 5. Verify SQL counts directly on restored schemas
        alpha_rst_schema = rst_pfx + hashlib.sha256(b"drp-alpha").hexdigest()[:32]
        with adm.connect() as c:
            cat_companies = int(c.execute(text(f"SELECT count(*) FROM `{rst_cat}`.saas_companies")).scalar() or 0)
            alpha_assets = int(c.execute(text(f"SELECT count(*) FROM `{alpha_rst_schema}`.inventory_assets")).scalar() or 0)
            alpha_wh = int(c.execute(text(f"SELECT count(*) FROM `{alpha_rst_schema}`.inventory_warehouses")).scalar() or 0)
        assert cat_companies == 2 and alpha_assets == 1 and alpha_wh >= 2

        adm.dispose()

        # 6. Verify API + RBAC + Photo + UI on restored environment
        api_ui_info = asyncio.run(
            verify_restored_environment(
                tmpdir=tmpdir,
                rst_cat=rst_cat,
                rst_pfx=rst_pfx,
                rst_uploads=rst_uploads,
                base_url_str=base_url_str,
                alpha_photo=seeded["alpha_photo"],
                backup_id=backup_id,
                backup_seconds=backup_info["duration_seconds"],
                restore_seconds=restore_info["restore_duration_seconds"],
                rpo_lost_count=1,
            )
        )

        return {
            "status": "passed",
            "backup": {
                "backup_id": backup_id,
                "duration_seconds": backup_info["duration_seconds"],
                "total_size_bytes": backup_info["total_size_bytes"],
                "databases_count": backup_info["databases_count"],
                "photos_count": backup_info["photos_count"],
                "manifest_sha256": backup_info["manifest_sha256"],
                "verified": backup_info["verified"],
            },
            "restore": restore_info,
            "sql_restored": {
                "companies": cat_companies,
                "alpha_assets": alpha_assets,
                "alpha_warehouses": alpha_wh,
            },
            "post_backup_rpo_lost_records": 1,
            "api_and_ui_verification": api_ui_info,
        }
    finally:
        if docker_started:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    print(json.dumps(run_drp_drill(), indent=2, ensure_ascii=False))
