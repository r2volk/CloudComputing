"""Create a verified backup and export its encrypted bundle with App Service identity."""

import argparse
from base64 import b64encode
from datetime import UTC, datetime
from email.utils import format_datetime
import hashlib
import json
import os
import tarfile
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from backend.app.core.backups import apply_retention_policy, create_backup, resolve_backup_root


def container_url():
    value = os.environ["AZURE_BACKUP_BLOB_CONTAINER_URL"].rstrip("/")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not (parsed.hostname or "").endswith(".blob.core.windows.net")
        or parsed.netloc != parsed.hostname
        or len(parsed.path.strip("/").split("/")) != 1
        or not parsed.path.strip("/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Configura la URL HTTPS de un contenedor Blob privado, sin SAS.")
    return value


def managed_identity_token():
    endpoint = os.environ["IDENTITY_ENDPOINT"]
    params = urlencode({"api-version": "2019-08-01", "resource": "https://storage.azure.com/"})
    request = Request(
        f"{endpoint}?{params}", headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]}
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)["access_token"]


def export_bundle(container, backup_id):
    root = resolve_backup_root()
    bundle = root / backup_id
    url = f"{container}/{backup_id}.tar"
    headers = {
        "Authorization": "Bearer " + managed_identity_token(),
        "x-ms-date": format_datetime(datetime.now(UTC), usegmt=True),
        "x-ms-version": "2023-11-03",
    }
    with tempfile.TemporaryFile() as archive:
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for file in sorted(bundle.rglob("*")):
                if file.is_symlink():
                    raise ValueError("El respaldo contiene un enlace simbólico.")
                if file.is_file():
                    if file.suffix != ".enc" and file not in {
                        bundle / "manifest.json",
                        bundle / "checksums.sha256",
                    }:
                        raise ValueError("El respaldo contiene un archivo sin cifrar ajeno al manifiesto.")
                    tar.add(file, arcname=file.relative_to(root).as_posix(), recursive=False)
        size = archive.tell()
        archive.seek(0)
        sha256 = hashlib.file_digest(archive, "sha256").hexdigest()
        archive.seek(0)
        md5 = hashlib.file_digest(archive, lambda: hashlib.md5(usedforsecurity=False)).digest()
        archive.seek(0)
        upload = Request(
            url,
            data=archive,
            method="PUT",
            headers={
                **headers,
                "Content-Type": "application/x-tar",
                "Content-Length": str(size),
                "Content-MD5": b64encode(md5).decode("ascii"),
                "If-None-Match": "*",
                "x-ms-blob-type": "BlockBlob",
                "x-ms-meta-sha256": sha256,
            },
        )
        try:
            with urlopen(upload, timeout=60) as response:
                if response.status != 201:
                    raise RuntimeError("Blob devolvió un estado inesperado.")
        except HTTPError as exc:
            if exc.code != 412:
                raise
        with urlopen(Request(url, headers=headers, method="HEAD"), timeout=20) as response:
            if response.headers.get("x-ms-meta-sha256") != sha256 or response.headers.get("Content-Length") != str(size):
                raise RuntimeError("La exportación no coincide con el tamaño y la huella del paquete.")
    return sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        container = container_url()
        result = create_backup(trigger_type="scheduled", actor="scheduler-azure", verify=True)
        if not result["verified"]:
            raise RuntimeError("El respaldo local no superó la verificación.")
        sha256 = export_bundle(container, result["backup_id"])
        print(json.dumps({"event": "backup_exported", "backup_id": result["backup_id"], "sha256": sha256}))
        apply_retention_policy()
    except Exception as exc:
        print(json.dumps({"event": "backup_failed", "error_type": type(exc).__name__}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
