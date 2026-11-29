"""C-01: renovación y rebaja real del catálogo en ambos órdenes, en MySQL aislado."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from time import monotonic, sleep

from playwright.async_api import async_playwright
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from e2e_qa_phase536 import (
    ADMIN_PW, CHROMIUM_PATH, USER_PW, bulk_seed_assets_mysql,
    mysql_tenant_schema, setup_isolated_mysql, teardown_isolated_mysql, wait_port,
)

PORT = int(os.environ.get("QA537_CATALOG_PORT", "18540"))
BASE = f"http://127.0.0.1:{PORT}"


async def request(page, method, path, data=None):
    response = await getattr(page.request, method)(BASE + "/api/v1" + path, data=data, timeout=30000)
    try:
        return response.status, await response.json()
    except ValueError:
        return response.status, None


async def connect(browser, username, password):
    page = await (await browser.new_context()).new_page()
    status, _ = await request(page, "post", "/auth/login", {"usuario": username, "password": password})
    assert status == 200, status
    return page


def plan_waiters(root, catalog, minimum):
    query = text("""
        SELECT DISTINCT waits.REQUESTING_ENGINE_TRANSACTION_ID AS trx,
            EXISTS (
                SELECT 1 FROM performance_schema.data_locks owned
                WHERE owned.ENGINE_TRANSACTION_ID=waits.REQUESTING_ENGINE_TRANSACTION_ID
                    AND owned.OBJECT_SCHEMA=:cat AND owned.OBJECT_NAME='saas_companies'
                    AND owned.LOCK_TYPE='RECORD' AND owned.LOCK_STATUS='GRANTED'
            ) AS company_lock
        FROM performance_schema.data_lock_waits waits
        JOIN performance_schema.data_locks wanted ON wanted.ENGINE_LOCK_ID=waits.REQUESTING_ENGINE_LOCK_ID
        WHERE wanted.OBJECT_SCHEMA=:cat AND wanted.OBJECT_NAME='saas_plans' AND wanted.LOCK_TYPE='RECORD'
    """)
    end = monotonic() + 7
    with root.connect() as sql:
        while monotonic() < end:
            rows = dict(sql.execute(query, {"cat": catalog}).tuples().all())
            if len(rows) >= minimum:
                return rows
            sleep(0.05)
    raise AssertionError(f"Esperaba {minimum} transacciones bloqueadas en Plan")


async def check_order(browser, root, catalog, prefix, renew_first):
    case_id = "renew" if renew_first else "catalog"
    plan = "plan-" + case_id
    company = "empresa-" + case_id
    owner = await connect(browser, "admin", ADMIN_PW)
    initial = {"name": "Plan " + case_id, "price_monthly_usd": 79, "users": 10, "products": 501, "warehouses": 3}
    status, _ = await request(owner, "put", f"/saas/plans/{plan}", initial)
    assert status == 200, status
    status, _ = await request(owner, "post", "/saas/companies", {
        "id": company, "name": "Empresa " + case_id, "plan_id": plan,
        "admin": "admin", "email": f"{company}@qa.example", "password": USER_PW,
    })
    assert status == 201, status
    schema = mysql_tenant_schema(prefix, company)
    assert bulk_seed_assets_mysql(schema, 500, case_id) == 500
    tenant = await connect(browser, company + "/admin", USER_PW)
    renew = lambda: request(tenant, "post", "/saas/subscription/renew", {
        "payment_method": "card_sim", "simulated_payment_confirmed": True,
    })
    reduce = lambda: request(owner, "put", f"/saas/plans/{plan}", {**initial, "products": 500})
    first, second = (renew, reduce) if renew_first else (reduce, renew)
    with root.connect() as held:
        held = held.execution_options(isolation_level="READ COMMITTED")
        held.execute(text(f"SELECT id FROM `{catalog}`.saas_plans WHERE id=:id FOR UPDATE"), {"id": plan})
        try:
            first_task = asyncio.create_task(first())
            one = await asyncio.to_thread(plan_waiters, root, catalog, 1)
            second_task = asyncio.create_task(second())
            two = await asyncio.to_thread(plan_waiters, root, catalog, 2)
        finally:
            held.rollback()
    first_response, second_response = await asyncio.gather(first_task, second_task)
    ordered_statuses = [first_response[0], second_response[0]]
    assert ordered_statuses == [200, 200], {"http": ordered_statuses, "company_locks": list(two.values())}
    assert set(one) <= set(two) and not any(two.values()), two
    completed = (first_response if renew_first else second_response)[1]
    with root.connect() as sql:
        plan_limit = sql.scalar(text(f"SELECT products FROM `{catalog}`.saas_plans WHERE id=:id"), {"id": plan})
        stock = sql.scalar(text(f"SELECT count(*) FROM `{schema}`.inventory_assets"))
        company_state = sql.execute(text(f"SELECT plan_id, expires FROM `{catalog}`.saas_companies WHERE id=:id"), {"id": company}).one()
        revisions = sql.execute(text(f"""
            SELECT payment_reference, amount_usd, expires FROM `{catalog}`.saas_subscription_revisions
            WHERE company_id=:id AND event_type='Renovación'
        """), {"id": company}).all()
    assert plan_limit == stock == 500
    assert len(revisions) == 1 and revisions[0][0] == completed["payment"]["reference"]
    assert revisions[0][1] == 79 and completed["payment"]["real_charge_usd"] == 0
    assert company_state == (plan, revisions[0][2])
    await owner.context.close()
    await tenant.context.close()
    return {"http": ordered_statuses, "plan_primero_en_SQL": True, "productos": stock,
            "cuota": plan_limit, "revisiones_renovacion": len(revisions), "cargos_reales": 0}


async def main():
    url = make_url(os.environ["TEST_MYSQL_URL"])
    if url.get_backend_name() != "mysql" or url.host not in {"localhost", "127.0.0.1"} or url.port in {None, 3306, 3308}:
        raise RuntimeError("TEST_MYSQL_URL debe apuntar a un MySQL aislado en loopback")
    os.environ["DATABASE_URL_OVERRIDE"] = url.render_as_string(hide_password=False)
    tag = secrets.token_hex(4)
    catalog, prefix = "q537cat_" + tag, "q537cat_" + tag + "_"
    root = create_engine(url, pool_pre_ping=True)
    setup_isolated_mysql(catalog)
    try:
        with tempfile.TemporaryDirectory(prefix="qa537-cat-") as folder:
            env = {**os.environ, "ENVIRONMENT": "development", "MYSQL_TENANT_PREFIX": prefix,
                   "DATABASE_URL_OVERRIDE": url.set(database=catalog).render_as_string(hide_password=False),
                   "UPLOAD_DIRECTORY": folder, "INITIAL_ADMIN_PASSWORD": ADMIN_PW, "SECRET_KEY": secrets.token_hex(32)}
            with open(Path(folder) / "uvicorn.log", "w") as log:
                server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app", "--port", str(PORT)],
                                          stdout=log, stderr=subprocess.STDOUT, env=env)
                try:
                    wait_port("127.0.0.1", PORT, timeout=45)
                    async with async_playwright() as playwright:
                        browser = await playwright.chromium.launch(headless=True, executable_path=CHROMIUM_PATH)
                        results = {}
                        for renew_first in (False, True):
                            name = "renovación_primero" if renew_first else "catálogo_primero"
                            results[name] = await check_order(browser, root, catalog, prefix, renew_first)
                        await browser.close()
                    print(json.dumps(results, ensure_ascii=False, indent=2))
                finally:
                    server.terminate()
                    server.wait(timeout=10)
    finally:
        root.dispose()
        teardown_isolated_mysql(catalog, prefix)


if __name__ == "__main__":
    asyncio.run(main())
