"""Run integration suite in new isolated MySQL databases; never reuses real catalogs."""

import os
import secrets
import subprocess
import sys
from backend.app.core.mysql_tenants import provision, resolve_url


def main():
    os.environ["MYSQL_TENANT_PREFIX"] = "invtenant_test_" + secrets.token_hex(4) + "_"
    from backend.app.core.config import get_settings

    get_settings.cache_clear()
    stored, e = provision("catalog")
    env = os.environ.copy()
    env["TEST_MYSQL_URL"] = e.url.render_as_string(hide_password=False)
    print("Ejecutando pruebas sobre bases MySQL nuevas y aisladas.", flush=True)
    return subprocess.call(
        [sys.executable, "-m", "pytest", "tests/test_saas.py", "-q", "-x"], env=env
    )


if __name__ == "__main__":
    sys.exit(main())
