"""Consistent, encrypted MySQL 8.4 / SQLite backup, SHA-256 + dump coherence verification, safe retention, and isolated DRP restore."""

from __future__ import annotations

import base64
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
import gzip
import io
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import tarfile
import tempfile
import time
from urllib.parse import urlparse

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import pymysql
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.core.maintenance import backup_maintenance_window
from backend.app.core.mysql_tenants import build_pymysql_ssl_args, strip_ssl_query_params
from backend.app.core.pool_budget import (
    GlobalConnectionBudgetExceeded,
    attach_mysql_budget,
    mysql_connection_budget,
)

logger = logging.getLogger(__name__)

_BACKUP_ID_RE = re.compile(r"^bkp-\d{8}T\d{6}Z-[a-f0-9]{4,16}$")
_SAFE_DB_NAME_RE = re.compile(r"^[A-Za-z0-9_$-]{1,64}$")
_DSN_CRED_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^/\s:@]+:[^@\s]+@")
_ENC_MAGIC = b"INVENC01"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_INSERT_RE = re.compile(
    r"^INSERT\s+INTO\s+`?([A-Za-z0-9_]+)`?\s*\(([^)]+)\)\s*VALUES\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).isoformat()
    return dt.astimezone(UTC).isoformat()


def _parse_iso_utc_naive(raw: str | None) -> datetime:
    if not raw or not isinstance(raw, str):
        return _utcnow_naive()
    normalized = raw.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return _utcnow_naive()
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def _chmod_restrictive(path: Path, *, is_dir: bool) -> None:
    try:
        os.chmod(path, 0o700 if is_dir else 0o600)
    except OSError:
        pass


def resolve_backup_root(backup_dir: str | Path | None = None) -> Path:
    raw = Path(backup_dir) if backup_dir is not None else Path(get_settings().backup_directory)
    root = raw if raw.is_absolute() else PROJECT_ROOT / raw
    root.mkdir(parents=True, exist_ok=True)
    _chmod_restrictive(root, is_dir=True)
    return root.resolve()


def _resolve_upload_root(upload_dir: str | Path | None = None) -> Path:
    raw = Path(upload_dir) if upload_dir is not None else Path(get_settings().upload_directory)
    root = raw if raw.is_absolute() else PROJECT_ROOT / raw
    return root.resolve()


def validate_backup_id(backup_id: str) -> str:
    clean = (backup_id or "").strip()
    if not _BACKUP_ID_RE.fullmatch(clean):
        raise ValueError(f"Identificador de respaldo inválido: {backup_id!r}")
    return clean


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _decode_key_material(raw: str) -> bytes:
    cleaned = raw.strip()
    if re.fullmatch(r"[0-9a-fA-F]{64}", cleaned):
        return bytes.fromhex(cleaned)
    padded = cleaned + ("=" * (-len(cleaned) % 4))
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        try:
            decoded = base64.b64decode(padded.encode("ascii"))
        except Exception as exc:
            raise ValueError("Formato inválido para la clave de cifrado de respaldos.") from exc
    if len(decoded) != 32:
        raise ValueError("La clave de cifrado AES-256-GCM debe tener exactamente 32 bytes.")
    return decoded


def _default_external_key_path(backup_root: Path) -> Path:
    candidates = [
        Path.home() / ".config" / "inventario-saas" / "backup.key",
        Path(tempfile.gettempdir()) / "inventario-saas-keys" / "backup.key",
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(backup_root) and not backup_root.is_relative_to(resolved):
            return resolved
    return (Path(tempfile.gettempdir()) / f"inventario-saas-key-{os.getuid()}.key").resolve()


def _read_key_file(path: Path) -> bytes:
    with path.open("r", encoding="utf-8") as key_file:
        if stat.S_IMODE(os.fstat(key_file.fileno()).st_mode) & 0o077:
            raise RuntimeError("El archivo de clave de cifrado debe ser privado (modo 0600).")
        return _decode_key_material(key_file.read())


def _initialize_key_file(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as key_file:
        key_file.write(base64.urlsafe_b64encode(key).decode("ascii"))
    return key


def resolve_backup_encryption_key(backup_root: Path, *, initialize: bool = True) -> tuple[bytes, str]:
    """Loads or initializes an AES-256-GCM key strictly outside backup_root."""
    settings = get_settings()
    if settings.backup_encryption_key_file:
        raw_p = Path(settings.backup_encryption_key_file)
        key_path = (raw_p if raw_p.is_absolute() else PROJECT_ROOT / raw_p).resolve()
        if key_path.is_relative_to(backup_root) or backup_root.is_relative_to(key_path):
            raise RuntimeError(
                "Bloqueo de seguridad: la clave de cifrado no puede almacenarse dentro del directorio de respaldos."
            )
        if settings.backup_encryption_key:
            key = _decode_key_material(settings.backup_encryption_key)
        elif key_path.is_file():
            key = _read_key_file(key_path)
        elif not initialize or settings.environment == "production":
            raise RuntimeError("El archivo de clave de cifrado configurado no está disponible.")
        else:
            key = _initialize_key_file(key_path)
        return key, hashlib.sha256(key).hexdigest()[:12]

    if settings.backup_encryption_key:
        key = _decode_key_material(settings.backup_encryption_key)
        return key, hashlib.sha256(key).hexdigest()[:12]

    if settings.environment == "production":
        raise RuntimeError(
            "En producción debes configurar BACKUP_ENCRYPTION_KEY o BACKUP_ENCRYPTION_KEY_FILE."
        )

    key_path = _default_external_key_path(backup_root)
    if key_path.is_file():
        key = _read_key_file(key_path)
    elif not initialize:
        raise RuntimeError("El archivo de clave de cifrado no está disponible.")
    else:
        key = _initialize_key_file(key_path)
    return key, hashlib.sha256(key).hexdigest()[:12]


def _encrypt_bytes(plaintext: bytes, dest_enc_path: Path, *, key: bytes, aad: str) -> None:
    nonce = secrets.token_bytes(12)
    ciphertext = _ENC_MAGIC + nonce + AESGCM(key).encrypt(nonce, plaintext, aad.encode("utf-8"))
    dest_enc_path.parent.mkdir(parents=True, exist_ok=True)
    _chmod_restrictive(dest_enc_path.parent, is_dir=True)
    dest_enc_path.write_bytes(ciphertext)
    _chmod_restrictive(dest_enc_path, is_dir=False)


def _decrypt_file_bytes(enc_path: Path, *, key: bytes, aad: str) -> bytes:
    raw = enc_path.read_bytes()
    if len(raw) <= len(_ENC_MAGIC) + 12 or raw[: len(_ENC_MAGIC)] != _ENC_MAGIC:
        raise ValueError(f"Encabezado de cifrado inválido en {enc_path.name}")
    nonce = raw[len(_ENC_MAGIC) : len(_ENC_MAGIC) + 12]
    payload = raw[len(_ENC_MAGIC) + 12 :]
    try:
        return AESGCM(key).decrypt(nonce, payload, aad.encode("utf-8"))
    except Exception as exc:
        raise ValueError(
            f"No se pudo descifrar {enc_path.name}: clave incorrecta o paquete alterado."
        ) from exc


def _assert_no_secrets(payload_text: str, *, extra_secrets: tuple[str, ...] = ()) -> None:
    settings = get_settings()
    candidates = [
        settings.mysql_password,
        settings.secret_key,
        settings.initial_admin_password,
        settings.backup_encryption_key,
        *extra_secrets,
    ]
    for secret in candidates:
        if secret and len(secret) >= 4 and secret in payload_text:
            raise RuntimeError("Se bloqueó la escritura de respaldo por exposición de credenciales.")
    if _DSN_CRED_RE.search(payload_text):
        raise RuntimeError("Se bloqueó la escritura de respaldo por DSN con usuario y contraseña embebidos.")


def _hosts_equivalent(a: str | None, b: str | None) -> bool:
    ha = (a or "127.0.0.1").strip().lower()
    hb = (b or "127.0.0.1").strip().lower()
    if ha == hb:
        return True
    return ha in _LOOPBACK_HOSTS and hb in _LOOPBACK_HOSTS


def _sanitize_company_database_url(
    raw_url: str,
    *,
    company_id: str,
    backend_type: str,
    live_url,
    catalog_name: str,
) -> str:
    value = (raw_url or "").strip()
    if not value:
        raise ValueError(f"Empresa {company_id}: referencia de base de datos vacía.")

    if backend_type == "mysql":
        if value.startswith("mysql-tenant:"):
            schema = value.split(":", 1)[1].strip()
            if not _SAFE_DB_NAME_RE.fullmatch(schema) or schema == catalog_name:
                raise ValueError(f"Empresa {company_id}: esquema mysql-tenant inválido ({schema!r}).")
            return f"mysql-tenant:{schema}"
        try:
            parsed = make_url(value)
        except Exception as exc:
            raise ValueError(f"Empresa {company_id}: referencia de base de datos inválida.") from exc
        if parsed.get_backend_name() != "mysql":
            raise ValueError(f"Empresa {company_id}: backend incompatible con respaldo MySQL.")
        schema = (parsed.database or "").strip()
        if not schema or not _SAFE_DB_NAME_RE.fullmatch(schema) or schema == catalog_name:
            raise ValueError(f"Empresa {company_id}: esquema legado no saneable ({schema!r}).")
        same_server = _hosts_equivalent(parsed.host, live_url.host) and int(
            parsed.port or 3306
        ) == int(live_url.port or 3306)
        if not same_server:
            raise ValueError(
                f"Empresa {company_id}: no se puede sanear un DSN legado que apunta a otro servidor MySQL."
            )
        return f"mysql-tenant:{schema}"

    # SQLite backend
    try:
        parsed = make_url(value)
    except Exception as exc:
        raise ValueError(f"Empresa {company_id}: URL SQLite inválida.") from exc
    if parsed.get_backend_name() != "sqlite" or parsed.username or parsed.password:
        raise ValueError(f"Empresa {company_id}: referencia insegura en modo SQLite.")
    return value


def _extract_photo_filename(url: str) -> str | None:
    if not url or "/inventory/" not in url:
        return None
    parsed_path = urlparse(url).path or url
    name = Path(parsed_path).name
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        return None
    return name


def _archive_photos_directory(
    source_dir: Path,
    tar_gz_enc_path: Path,
    referenced: set[str],
    *,
    key: bytes,
    aad: str,
) -> dict:
    archived_names: list[str] = []
    if source_dir.is_dir():
        files = sorted(
            [p for p in source_dir.iterdir() if p.is_file() and not p.is_symlink()],
            key=lambda p: p.name,
        )
    else:
        files = []

    with io.BytesIO() as compressed:
        with tarfile.open(fileobj=compressed, mode="w:gz") as tf:
            for file_path in files:
                info = tf.gettarinfo(str(file_path), arcname=f"inventory/{file_path.name}")
                info.mode = 0o640
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                with file_path.open("rb") as src:
                    tf.addfile(info, src)
                archived_names.append(file_path.name)
        _encrypt_bytes(compressed.getvalue(), tar_gz_enc_path, key=key, aad=aad)

    archived_set = set(archived_names)
    missing = sorted(referenced - archived_set)
    return {
        "photos_count": len(archived_names),
        "photos_size_bytes": tar_gz_enc_path.stat().st_size,
        "photos_sha256": _sha256_file(tar_gz_enc_path),
        "referenced_photos": len(referenced),
        "missing_referenced_photos": missing,
    }


def _pymysql_connect(url_obj, *, database: str | None = None):
    ssl_args = build_pymysql_ssl_args(url_obj, get_settings())
    return pymysql.connect(
        host=url_obj.host or "127.0.0.1",
        port=int(url_obj.port or 3306),
        user=url_obj.username or "root",
        password=url_obj.password or "",
        database=database,
        charset="utf8mb4",
        use_unicode=True,
        autocommit=False,
        **ssl_args,
    )


@contextmanager
def _budgeted_pymysql_connect(url_obj, *, database: str | None = None, is_catalog: bool = False):
    permit_id = mysql_connection_budget.acquire_pending(is_catalog=is_catalog)
    try:
        conn = _pymysql_connect(url_obj, database=database)
    except Exception as exc:
        mysql_connection_budget.abort_pending(is_catalog=is_catalog)
        if exc.args and exc.args[0] in (1040, 1203):
            raise GlobalConnectionBudgetExceeded("El servidor MySQL no admite más conexiones") from exc
        raise
    mysql_connection_budget.activate_permit(permit_id, conn, is_catalog=is_catalog)
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION innodb_lock_wait_timeout = 15")
        yield conn
    finally:
        try:
            conn.close()
        finally:
            mysql_connection_budget.release_conn(conn)


def _dump_mysql_database_consistent(
    url_obj,
    schema: str,
    dest_enc: Path,
    *,
    key: bytes,
    aad: str,
    is_catalog: bool = False,
    company_url_sanitizer=None,
) -> set[str]:
    if not _SAFE_DB_NAME_RE.fullmatch(schema):
        raise ValueError(f"Nombre de esquema MySQL inválido: {schema!r}")
    dest_enc.parent.mkdir(parents=True, exist_ok=True)
    _chmod_restrictive(dest_enc.parent, is_dir=True)
    referenced_photos: set[str] = set()

    with _budgeted_pymysql_connect(url_obj, database=schema, is_catalog=is_catalog) as conn:
        with conn.cursor() as cur:
            cur.execute("SET NAMES utf8mb4")
            cur.execute("SET TIME_ZONE = '+00:00'")
            cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
            cur.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
            tables = [str(row[0]) for row in cur.fetchall()]

            lines: list[str] = [
                "-- Inventario SaaS logical backup (MySQL 8.4 consistent snapshot)\n",
                f"-- Schema: `{schema}`\n",
                "SET NAMES utf8mb4;\n",
                "SET TIME_ZONE = '+00:00';\n",
                "SET FOREIGN_KEY_CHECKS = 0;\n",
                "SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';\n\n",
            ]

            for tbl in tables:
                safe_tbl = tbl.replace("`", "``")
                cur.execute(f"SHOW CREATE TABLE `{safe_tbl}`")
                create_row = cur.fetchone()
                create_ddl = str(create_row[1])
                lines.append(f"DROP TABLE IF EXISTS `{safe_tbl}`;\n")
                lines.append(create_ddl + ";\n\n")

                cur.execute(f"SELECT * FROM `{safe_tbl}`")
                cols = [desc[0] for desc in (cur.description or [])]
                if not cols:
                    continue
                safe_cols = [c.replace("`", "``") for c in cols]
                col_list = ", ".join(f"`{c}`" for c in safe_cols)
                photo_idx = cols.index("photo_url") if tbl == "inventory_assets" and "photo_url" in cols else -1
                db_url_idx = cols.index("database_url") if tbl == "saas_companies" and "database_url" in cols else -1
                cid_idx = cols.index("id") if tbl == "saas_companies" and "id" in cols else -1
                is_maint_tbl = tbl == "saas_backup_maintenance"
                m_active_idx = cols.index("active") if is_maint_tbl and "active" in cols else -1
                m_tok_idx = cols.index("owner_token") if is_maint_tbl and "owner_token" in cols else -1
                m_exp_idx = cols.index("expires_at") if is_maint_tbl and "expires_at" in cols else -1

                while True:
                    batch = cur.fetchmany(400)
                    if not batch:
                        break
                    value_rows = []
                    for row in batch:
                        row_vals = list(row)
                        if db_url_idx >= 0 and company_url_sanitizer is not None:
                            cid_val = str(row_vals[cid_idx]) if cid_idx >= 0 else ""
                            row_vals[db_url_idx] = company_url_sanitizer(cid_val, str(row_vals[db_url_idx] or ""))
                        if is_maint_tbl:
                            if m_active_idx >= 0:
                                row_vals[m_active_idx] = 0
                            if m_tok_idx >= 0:
                                row_vals[m_tok_idx] = ""
                            if m_exp_idx >= 0:
                                row_vals[m_exp_idx] = None
                        if photo_idx >= 0 and row_vals[photo_idx]:
                            fname = _extract_photo_filename(str(row_vals[photo_idx]))
                            if fname:
                                referenced_photos.add(fname)
                        literals = [conn.literal(val) for val in row_vals]
                        value_rows.append("(" + ", ".join(literals) + ")")
                    lines.append(
                        f"INSERT INTO `{safe_tbl}` ({col_list}) VALUES\n  "
                        + ",\n  ".join(value_rows)
                        + ";\n"
                    )
                lines.append("\n")
            lines.append("SET FOREIGN_KEY_CHECKS = 1;\n")
            conn.commit()

    sql_text = "".join(lines)
    _assert_no_secrets(sql_text)
    _encrypt_bytes(gzip.compress(sql_text.encode("utf-8")), dest_enc, key=key, aad=aad)
    return referenced_photos


def _iter_sql_statements(sql_text: str):
    """Splits SQL script into statements while respecting quotes, escapes, and comments."""
    buf: list[str] = []
    in_single = False
    in_double = False
    in_backtick = False
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < n else ""
        if not in_single and not in_double and not in_backtick:
            if ch == "-" and nxt == "-" and (i + 2 < n and sql_text[i + 2] in (" ", "\t", "\n", "\r")):
                end = sql_text.find("\n", i)
                i = n if end == -1 else end + 1
                continue
            if ch == "#":
                end = sql_text.find("\n", i)
                i = n if end == -1 else end + 1
                continue
            if ch == "/" and nxt == "*":
                end = sql_text.find("*/", i + 2)
                if end == -1:
                    break
                if i + 2 < n and sql_text[i + 2] == "!":
                    buf.append(sql_text[i : end + 2])
                i = end + 2
                continue
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == "`":
                in_backtick = True
            elif ch == ";":
                stmt = "".join(buf).strip()
                buf.clear()
                if stmt:
                    yield stmt
                i += 1
                continue
        else:
            if in_single:
                if ch == "\\" and i + 1 < n:
                    buf.append(ch)
                    buf.append(nxt)
                    i += 2
                    continue
                if ch == "'" and nxt == "'":
                    buf.append("''")
                    i += 2
                    continue
                if ch == "'":
                    in_single = False
            elif in_double:
                if ch == "\\" and i + 1 < n:
                    buf.append(ch)
                    buf.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    in_double = False
            elif in_backtick and ch == "`":
                if nxt == "`":
                    buf.append("``")
                    i += 2
                    continue
                in_backtick = False
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        yield tail


def _parse_sql_string_literal(raw: str, pos: int) -> tuple[str | None, int]:
    """Reads one SQL value token (string literal or unquoted token) starting at pos."""
    n = len(raw)
    while pos < n and raw[pos] in " \t\r\n":
        pos += 1
    if pos >= n:
        return None, pos
    if raw[pos] == "'":
        pos += 1
        out: list[str] = []
        escapes = {"n": "\n", "r": "\r", "t": "\t", "0": "\x00", "\\": "\\", "'": "'", '"': '"'}
        while pos < n:
            ch = raw[pos]
            if ch == "\\" and pos + 1 < n:
                nxt = raw[pos + 1]
                out.append(escapes.get(nxt, nxt))
                pos += 2
                continue
            if ch == "'" and pos + 1 < n and raw[pos + 1] == "'":
                out.append("'")
                pos += 2
                continue
            if ch == "'":
                return "".join(out), pos + 1
            out.append(ch)
            pos += 1
        return "".join(out), pos
    # Unquoted token (NULL, numbers, etc.)
    start = pos
    while pos < n and raw[pos] not in ",)":
        pos += 1
    tok = raw[start:pos].strip()
    return (None if tok.upper() == "NULL" else tok), pos


def _extract_photos_from_mysql_dump(sql_text: str) -> set[str]:
    return {
        filename
        for value in _extract_mysql_dump_column(sql_text, "inventory_assets", "photo_url")
        if (filename := _extract_photo_filename(value))
    }


def _extract_mysql_dump_column(sql_text: str, table: str, column: str) -> set[str]:
    values: set[str] = set()
    for stmt in _iter_sql_statements(sql_text):
        m = _INSERT_RE.match(stmt.strip())
        if not m or m.group(1).lower() != table:
            continue
        cols = [c.strip().strip("`") for c in m.group(2).split(",")]
        if column not in cols:
            continue
        column_idx = cols.index(column)
        values_str = m.group(3)
        i = 0
        n = len(values_str)
        while i < n:
            while i < n and values_str[i] in " \t\r\n,":
                i += 1
            if i >= n or values_str[i] != "(":
                break
            i += 1
            col_i = 0
            while i < n:
                val, i = _parse_sql_string_literal(values_str, i)
                if col_i == column_idx and val:
                    values.add(val)
                while i < n and values_str[i] in " \t\r\n":
                    i += 1
                if i < n and values_str[i] == ",":
                    i += 1
                    col_i += 1
                    continue
                if i < n and values_str[i] == ")":
                    i += 1
                    break
                break
    return values


def _restore_mysql_database(url_obj, schema: str, enc_path: Path, *, key: bytes, aad: str) -> None:
    if not _SAFE_DB_NAME_RE.fullmatch(schema):
        raise ValueError(f"Nombre de esquema MySQL inválido: {schema!r}")
    with _budgeted_pymysql_connect(url_obj, database=None, is_catalog=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
        admin_conn.commit()

    gz_bytes = _decrypt_file_bytes(enc_path, key=key, aad=aad)
    sql_script = gzip.decompress(gz_bytes).decode("utf-8")

    with _budgeted_pymysql_connect(url_obj, database=schema, is_catalog=(schema == url_obj.database)) as conn:
        with conn.cursor() as cur:
            cur.execute("SET NAMES utf8mb4")
            cur.execute("SET TIME_ZONE = '+00:00'")
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            for stmt in _iter_sql_statements(sql_script):
                cur.execute(stmt)
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")
        conn.commit()


def _sqlite_backup_to_gz_enc(
    src_db_path: Path,
    dest_enc: Path,
    *,
    key: bytes,
    aad: str,
    company_url_sanitizer=None,
    inspect_photos: bool = False,
) -> set[str]:
    referenced_photos: set[str] = set()
    with closing(sqlite3.connect(str(src_db_path))) as src, closing(sqlite3.connect(":memory:")) as snap:
        src.backup(snap)
        if company_url_sanitizer is not None:
            rows = snap.execute("SELECT id, database_url FROM saas_companies").fetchall()
            for cid, raw_url in rows:
                clean_ref = company_url_sanitizer(str(cid), str(raw_url or ""))
                if clean_ref != raw_url:
                    snap.execute(
                        "UPDATE saas_companies SET database_url = ? WHERE id = ?",
                        (clean_ref, cid),
                    )
            try:
                snap.execute("UPDATE saas_backup_maintenance SET active = 0, owner_token = '', expires_at = NULL")
            except sqlite3.OperationalError:
                pass
            snap.commit()
        if inspect_photos:
            referenced_photos = _sqlite_referenced_photos(snap)
        dump_sql = "\n".join(snap.iterdump())
        _assert_no_secrets(dump_sql)
        _encrypt_bytes(gzip.compress(snap.serialize()), dest_enc, key=key, aad=aad)
    return referenced_photos


def _sqlite_restore_from_enc(enc_path: Path, dest_db_path: Path, *, key: bytes, aad: str) -> None:
    dest_db_path.parent.mkdir(parents=True, exist_ok=True)
    gz_bytes = _decrypt_file_bytes(enc_path, key=key, aad=aad)
    raw_sqlite = gzip.decompress(gz_bytes)
    dest_db_path.write_bytes(raw_sqlite)
    _chmod_restrictive(dest_db_path, is_dir=False)


def _sqlite_path_from_url(raw_url: str) -> Path:
    url = make_url(raw_url)
    db_path = Path(url.database or "")
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path
    return db_path.resolve()


def _extract_photos_tar_bytes_safe(tar_gz_bytes: bytes, target_tenant_upload_dir: Path) -> int:
    """Restores archived photos safely into <target_uploads>/<company>/inventory/."""
    inv_dir = (target_tenant_upload_dir / "inventory").resolve()
    inv_dir.mkdir(parents=True, exist_ok=True)
    restored = 0
    with tempfile.NamedTemporaryFile("wb", suffix=".tar.gz", delete=False) as tf_tmp:
        tf_tmp.write(tar_gz_bytes)
        tmp_path = Path(tf_tmp.name)
    _chmod_restrictive(tmp_path, is_dir=False)
    try:
        with tarfile.open(tmp_path, "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                member_path = Path(member.name)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(f"Ruta insegura en respaldo de fotografías: {member.name}")
                if len(member_path.parts) != 2 or member_path.parts[0] != "inventory":
                    raise ValueError(f"Estructura inesperada en respaldo de fotografías: {member.name}")
                dest_file = (inv_dir / member_path.name).resolve()
                if not dest_file.is_relative_to(inv_dir):
                    raise ValueError(f"Escape de directorio en fotografía: {member.name}")
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                with extracted, dest_file.open("wb") as out_f:
                    shutil.copyfileobj(extracted, out_f)
                _chmod_restrictive(dest_file, is_dir=False)
                restored += 1
    finally:
        tmp_path.unlink(missing_ok=True)
    return restored


def _mark_restore_verified(root: Path, backup_id: str) -> None:
    """Persists restore-verified status both on local ledger (0600) and catalog DB."""
    from backend.app.platform import PlatformSession, SaasBackupRun

    ledger_path = root / ".restore_verified.json"
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {}
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    now = _utcnow_naive()
    data[backup_id] = _iso_utc(now)
    ledger_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    _chmod_restrictive(ledger_path, is_dir=False)

    try:
        with PlatformSession.begin() as db:
            run = db.get(SaasBackupRun, backup_id)
            if run is not None:
                run.restore_verified_at = now
    except Exception:
        pass


def _load_restore_verified_ids(root: Path) -> set[str]:
    from backend.app.platform import PlatformSession, SaasBackupRun, SaasRecoveryDrill

    ids: set[str] = set()
    ledger_path = root / ".restore_verified.json"
    if ledger_path.is_file():
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                ids.update(str(k) for k in data.keys())
        except Exception:
            pass
    try:
        with PlatformSession() as db:
            for bid in db.scalars(
                select(SaasBackupRun.id).where(SaasBackupRun.restore_verified_at.is_not(None))
            ):
                ids.add(str(bid))
            for bid in db.scalars(
                select(SaasRecoveryDrill.backup_id).where(SaasRecoveryDrill.status == "passed")
            ):
                if bid:
                    ids.add(str(bid))
    except Exception:
        pass
    return ids


def _record_restored_backup_metadata(cat_engine, backup_id: str, manifest: dict, manifest_sha: str) -> None:
    """Seeds verified backup run metadata and clears maintenance locks in restored catalog DB."""
    from sqlalchemy.orm import Session
    from backend.app.platform import SaasBackupMaintenance, SaasBackupRun

    tenants_with_verified = [
        {**t, "integrity_verified": True}
        for t in (manifest.get("companies") or [])
        if isinstance(t, dict)
    ]
    now_naive = _utcnow_naive()
    with Session(cat_engine) as db:
        with db.begin():
            maint = db.get(SaasBackupMaintenance, "backup")
            if maint is not None:
                maint.active = False
                maint.owner_token = ""
                maint.expires_at = None
            if db.get(SaasBackupRun, backup_id) is None:
                db.add(
                    SaasBackupRun(
                        id=backup_id,
                        started_at=_parse_iso_utc_naive(manifest.get("created_at_utc")),
                        finished_at=_parse_iso_utc_naive(manifest.get("finished_at_utc")),
                        duration_seconds=float(manifest.get("duration_seconds") or 0.0),
                        trigger_type=str(manifest.get("trigger_type") or "manual"),
                        actor="restore_cli",
                        backend_type=str(manifest.get("backend_type") or "mysql"),
                        status="completed",
                        integrity_status="verified",
                        verified_at=now_naive,
                        restore_verified_at=now_naive,
                        total_size_bytes=int(manifest.get("total_size_bytes") or 0),
                        databases_count=int(manifest.get("databases_count") or 0),
                        photos_count=int(manifest.get("photos_count") or 0),
                        manifest_sha256=manifest_sha,
                        databases_json=json.dumps(manifest.get("databases_included") or [], ensure_ascii=False),
                        tenants_summary_json=json.dumps(tenants_with_verified, ensure_ascii=False),
                    )
                )


def create_backup(
    *,
    trigger_type: str = "manual",
    actor: str = "system",
    verify: bool = True,
    apply_retention: bool = False,
    backup_dir: str | Path | None = None,
    _maintenance_hook=None,
) -> dict:
    """Creates an encrypted coherent backup inside a backend write-pause maintenance window."""
    from backend.app.core.mysql_tenants import resolve_url
    from backend.app.platform import (
        Company,
        PlatformSession,
        SaasBackupRun,
        record_security_event,
    )

    settings = get_settings()
    root = resolve_backup_root(backup_dir)
    enc_key, key_id = resolve_backup_encryption_key(root)
    upload_root = _resolve_upload_root()

    t0 = time.perf_counter()
    started_at = _utcnow_naive()
    backup_id = f"bkp-{started_at.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    published_dir = root / backup_id
    bundle_dir = root / f".pending-{backup_id}"

    url_obj = make_url(settings.database_url)
    backend_type = "mysql" if url_obj.get_backend_name() == "mysql" else "sqlite"
    catalog_name = (
        (url_obj.database or settings.mysql_database)
        if backend_type == "mysql"
        else _sqlite_path_from_url(settings.database_url).name
    )

    def _sanitize_url(cid: str, raw_db_url: str) -> str:
        return _sanitize_company_database_url(
            raw_db_url,
            company_id=cid,
            backend_type=backend_type,
            live_url=url_obj,
            catalog_name=catalog_name,
        )

    databases_included: list[str] = []
    tenants_summary: list[dict] = []
    files_meta: list[dict] = []
    total_photos = 0
    legacy_missing: list[str] = []

    try:
        with backup_maintenance_window(backup_id, actor=actor):
            bundle_dir.mkdir(parents=True, exist_ok=False)
            _chmod_restrictive(bundle_dir, is_dir=True)

            if _maintenance_hook is not None:
                _maintenance_hook()

            # Validate every registered company's DB reference before dumping
            with PlatformSession() as pdb:
                companies = list(pdb.scalars(select(Company).order_by(Company.id)))
                company_rows = []
                for c in companies:
                    sanitized_ref = _sanitize_url(c.id, c.database_url)
                    company_rows.append(
                        {
                            "id": c.id,
                            "name": c.name,
                            "plan_id": c.plan_id,
                            "raw_database_url": c.database_url,
                            "sanitized_database_url": sanitized_ref,
                        }
                    )

            # 1. Backup central catalog (encrypted, DSNs sanitized)
            if backend_type == "mysql":
                cat_rel = "catalog.sql.gz.enc"
                cat_file = bundle_dir / cat_rel
                legacy_references = _dump_mysql_database_consistent(
                    url_obj,
                    catalog_name,
                    cat_file,
                    key=enc_key,
                    aad=cat_rel,
                    is_catalog=True,
                    company_url_sanitizer=_sanitize_url,
                )
                databases_included.append(catalog_name)
            else:
                cat_src = _sqlite_path_from_url(settings.database_url)
                cat_rel = "catalog.sqlite.gz.enc"
                cat_file = bundle_dir / cat_rel
                legacy_references = _sqlite_backup_to_gz_enc(
                    cat_src,
                    cat_file,
                    key=enc_key,
                    aad=cat_rel,
                    company_url_sanitizer=_sanitize_url,
                    inspect_photos=True,
                )
                databases_included.append(catalog_name)

            files_meta.append(
                {
                    "path": cat_rel,
                    "kind": "catalog_database",
                    "size_bytes": cat_file.stat().st_size,
                    "sha256": _sha256_file(cat_file),
                }
            )

            # 2. Backup each tenant database and its inventory photos under the same paused window
            for crow in company_rows:
                cid = crow["id"]
                if backend_type == "mysql":
                    resolved = resolve_url(crow["sanitized_database_url"])
                    t_schema = resolved.database or ""
                    t_rel = f"tenants/{cid}.sql.gz.enc"
                    t_file = bundle_dir / t_rel
                    referenced_photos = _dump_mysql_database_consistent(
                        url_obj,
                        t_schema,
                        t_file,
                        key=enc_key,
                        aad=t_rel,
                        is_catalog=False,
                    )
                    databases_included.append(t_schema)
                else:
                    t_src = _sqlite_path_from_url(crow["sanitized_database_url"])
                    t_rel = f"tenants/{cid}.sqlite.gz.enc"
                    t_file = bundle_dir / t_rel
                    referenced_photos = _sqlite_backup_to_gz_enc(
                        t_src,
                        t_file,
                        key=enc_key,
                        aad=t_rel,
                        inspect_photos=True,
                    )
                    databases_included.append(t_src.name)

                sql_size = t_file.stat().st_size
                sql_sha = _sha256_file(t_file)
                files_meta.append(
                    {
                        "path": t_rel,
                        "kind": "tenant_database",
                        "company_id": cid,
                        "size_bytes": sql_size,
                        "sha256": sql_sha,
                    }
                )

                photos_rel = f"photos/{cid}.tar.gz.enc"
                photos_file = bundle_dir / photos_rel
                photo_info = _archive_photos_directory(
                    upload_root / cid / "inventory",
                    photos_file,
                    referenced_photos,
                    key=enc_key,
                    aad=photos_rel,
                )
                total_photos += photo_info["photos_count"]
                files_meta.append(
                    {
                        "path": photos_rel,
                        "kind": "tenant_photos",
                        "company_id": cid,
                        "size_bytes": photo_info["photos_size_bytes"],
                        "sha256": photo_info["photos_sha256"],
                    }
                )
                tenants_summary.append(
                    {
                        "company_id": cid,
                        "plan_id": crow["plan_id"],
                        "status": "completed",
                        "size_bytes": sql_size + photo_info["photos_size_bytes"],
                        "sql_size_bytes": sql_size,
                        "sql_sha256": sql_sha,
                        "photos_count": photo_info["photos_count"],
                        "photos_size_bytes": photo_info["photos_size_bytes"],
                        "photos_sha256": photo_info["photos_sha256"],
                        "referenced_photos": photo_info["referenced_photos"],
                        "missing_referenced_photos": photo_info["missing_referenced_photos"],
                        "integrity_verified": False,
                    }
                )

            # Optional legacy uploads archive
            legacy_inv_dir = upload_root / "inventory"
            if legacy_references or (legacy_inv_dir.is_dir() and any(legacy_inv_dir.iterdir())):
                leg_rel = "photos/legacy.tar.gz.enc"
                leg_file = bundle_dir / leg_rel
                leg_info = _archive_photos_directory(
                    legacy_inv_dir,
                    leg_file,
                    legacy_references,
                    key=enc_key,
                    aad=leg_rel,
                )
                legacy_missing = leg_info["missing_referenced_photos"]
                total_photos += leg_info["photos_count"]
                files_meta.append(
                    {
                        "path": leg_rel,
                        "kind": "legacy_photos",
                        "size_bytes": leg_info["photos_size_bytes"],
                        "sha256": leg_info["photos_sha256"],
                    }
                )

        finished_at = _utcnow_naive()
        duration_seconds = round(time.perf_counter() - t0, 3)
        total_size_bytes = sum(int(f["size_bytes"]) for f in files_meta)
        db_photo_coherent = not legacy_missing and all(not t["missing_referenced_photos"] for t in tenants_summary)
        bundle_status = "completed" if db_photo_coherent else "invalid"

        manifest = {
            "backup_id": backup_id,
            "created_at_utc": _iso_utc(started_at),
            "finished_at_utc": _iso_utc(finished_at),
            "duration_seconds": duration_seconds,
            "trigger_type": trigger_type,
            "backend_type": backend_type,
            "status": bundle_status,
            "encryption": {
                "enabled": True,
                "algorithm": "AES-256-GCM",
                "key_id": key_id,
            },
            "databases_included": databases_included,
            "databases_count": len(databases_included),
            "photos_count": total_photos,
            "total_size_bytes": total_size_bytes,
            "coherence": {
                "db_photo_coherent": db_photo_coherent,
                "missing_referenced_total": len(legacy_missing) + sum(len(t["missing_referenced_photos"]) for t in tenants_summary),
            },
            "companies": tenants_summary,
            "files": files_meta,
        }
        manifest_text = json.dumps(manifest, indent=2, ensure_ascii=False)
        _assert_no_secrets(manifest_text)

        manifest_path = bundle_dir / "manifest.json"
        manifest_path.write_text(manifest_text, encoding="utf-8")
        _chmod_restrictive(manifest_path, is_dir=False)
        manifest_sha = _sha256_file(manifest_path)

        checksum_lines = [f"{f['sha256']}  {f['path']}" for f in files_meta]
        checksum_lines.append(f"{manifest_sha}  manifest.json")
        checksums_text = "\n".join(checksum_lines) + "\n"
        _assert_no_secrets(checksums_text)
        checksums_path = bundle_dir / "checksums.sha256"
        checksums_path.write_text(checksums_text, encoding="utf-8")
        _chmod_restrictive(checksums_path, is_dir=False)

        with PlatformSession.begin() as db:
            db.add(
                SaasBackupRun(
                    id=backup_id,
                    started_at=started_at,
                    finished_at=finished_at,
                    duration_seconds=duration_seconds,
                    trigger_type=trigger_type,
                    actor=actor[:120],
                    backend_type=backend_type,
                    status=bundle_status,
                    integrity_status="pending" if db_photo_coherent else "invalid",
                    total_size_bytes=total_size_bytes,
                    databases_count=len(databases_included),
                    photos_count=total_photos,
                    manifest_sha256=manifest_sha,
                    databases_json=json.dumps(databases_included, ensure_ascii=False),
                    tenants_summary_json=json.dumps(tenants_summary, ensure_ascii=False),
                    error_message=(
                        None
                        if db_photo_coherent
                        else "Faltan fotografías referenciadas por los activos respaldados."
                    ),
                )
            )

        bundle_dir.rename(published_dir)
        integrity_result = None
        if verify:
            integrity_result = verify_backup(backup_id, backup_dir=root)
        retention_result = None
        if apply_retention:
            retention_result = apply_retention_policy(backup_dir=root)

        verified_ok = bool(integrity_result["verified"]) if integrity_result else False
        effective_status = "completed" if (db_photo_coherent and (not verify or verified_ok)) else "invalid"

        record_security_event(
            category="Respaldos",
            actor=actor,
            target=backup_id,
            action=f"Respaldo {trigger_type} {'completado' if effective_status == 'completed' else 'inválido'}",
            detail=(
                f"{len(databases_included)} bases, {total_photos} fotos, "
                f"{total_size_bytes} bytes · AES-256-GCM · SHA-256 {manifest_sha[:12]}…"
            ),
            result="Exitoso" if effective_status == "completed" else "Advertencia",
        )

        return {
            "backup_id": backup_id,
            "started_at": _iso_utc(started_at),
            "finished_at": _iso_utc(finished_at),
            "duration_seconds": duration_seconds,
            "trigger_type": trigger_type,
            "backend_type": backend_type,
            "status": effective_status,
            "integrity_status": integrity_result["integrity_status"] if integrity_result else ("pending" if db_photo_coherent else "invalid"),
            "verified": verified_ok,
            "encryption": manifest["encryption"],
            "total_size_bytes": total_size_bytes,
            "databases_count": len(databases_included),
            "databases_included": databases_included,
            "photos_count": total_photos,
            "manifest_sha256": manifest_sha,
            "db_photo_coherent": db_photo_coherent and verified_ok,
            "retention": retention_result,
        }
    except Exception as exc:
        finished_at = _utcnow_naive()
        duration_seconds = round(time.perf_counter() - t0, 3)
        try:
            with PlatformSession.begin() as db:
                if db.get(SaasBackupRun, backup_id) is None:
                    db.add(
                        SaasBackupRun(
                            id=backup_id,
                            started_at=started_at,
                            finished_at=finished_at,
                            duration_seconds=duration_seconds,
                            trigger_type=trigger_type,
                            actor=actor[:120],
                            backend_type=backend_type,
                            status="failed",
                            integrity_status="failed",
                            error_message=str(exc)[:1000],
                        )
                    )
        except Exception:
            logger.exception("No se pudo registrar fallo de respaldo %s", backup_id)
        shutil.rmtree(bundle_dir, ignore_errors=True)
        record_security_event(
            category="Respaldos",
            actor=actor,
            target=backup_id,
            action=f"Fallo en respaldo {trigger_type}",
            detail=str(exc)[:400],
            result="Error",
        )
        raise


def _inspect_sqlite_bytes_referenced_photos(sqlite_bytes: bytes) -> set[str]:
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.deserialize(sqlite_bytes)
        return _sqlite_referenced_photos(conn)


def _sqlite_referenced_photos(conn: sqlite3.Connection) -> set[str]:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'inventory_assets'").fetchone() is None:
        return set()
    return {
        filename
        for (url,) in conn.execute("SELECT DISTINCT photo_url FROM inventory_assets WHERE photo_url IS NOT NULL")
        if (filename := _extract_photo_filename(str(url)))
    }


def verify_backup(backup_id: str, *, backup_dir: str | Path | None = None) -> dict:
    """Verifies SHA-256, AES-256-GCM decryption, archive safety, and DB↔photo coherence from the dumps."""
    from backend.app.platform import PlatformSession, SaasBackupRun

    clean_id = validate_backup_id(backup_id)
    root = resolve_backup_root(backup_dir)
    bundle_dir = (root / clean_id).resolve()
    if not bundle_dir.is_dir():
        raise FileNotFoundError(f"Respaldo no encontrado: {clean_id}")

    manifest_path = bundle_dir / "manifest.json"
    checksums_path = bundle_dir / "checksums.sha256"
    mismatches: list[str] = []
    manifest: dict = {}
    key_unavailable = False

    if not manifest_path.is_file() or not checksums_path.is_file():
        mismatches.append("Falta manifest.json o checksums.sha256")
    else:
        try:
            enc_key, expected_key_id = resolve_backup_encryption_key(root, initialize=False)
        except Exception as exc:
            enc_key = b""
            expected_key_id = ""
            key_unavailable = True
            mismatches.append(f"Error con clave de cifrado: {exc}")

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict) or not manifest:
                raise ValueError("el manifiesto está vacío o no es un objeto")
        except Exception as exc:
            manifest = {}
            mismatches.append(f"manifest.json inválido: {exc}")

        if manifest:
            enc_meta = manifest.get("encryption") or {}
            if not enc_meta.get("enabled") or enc_meta.get("algorithm") != "AES-256-GCM":
                mismatches.append("El paquete no declara cifrado AES-256-GCM obligatorio.")
            elif expected_key_id and enc_meta.get("key_id") != expected_key_id:
                key_unavailable = True
                enc_key = b""
                mismatches.append("El paquete fue cifrado con una clave distinta a la configurada.")

            if manifest.get("backup_id") != clean_id:
                mismatches.append("El identificador del manifiesto no coincide con el directorio.")
            actual_manifest_sha = _sha256_file(manifest_path)
            recorded_hashes: dict[str, str] = {}
            for line in checksums_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                parts = line.split("  ", 1)
                if len(parts) != 2:
                    mismatches.append(f"Línea malformada en checksums.sha256: {line}")
                    continue
                recorded_hashes[parts[1].strip()] = parts[0].strip()

            if recorded_hashes.get("manifest.json") != actual_manifest_sha:
                mismatches.append("SHA-256 de manifest.json no coincide")

            dump_referenced_by_company: dict[str, set[str]] = {}
            archived_by_company: dict[str, set[str]] = {}
            catalog_seen = False
            dump_suffix = {"mysql": ".sql.gz.enc", "sqlite": ".sqlite.gz.enc"}.get(manifest.get("backend_type"))
            if not dump_suffix:
                mismatches.append("Motor de base de datos desconocido.")
            legacy_references: set[str] = set()
            legacy_archived: set[str] = set()
            catalog_companies: set[str] = set()

            for fentry in manifest.get("files", []):
                rel = str(fentry.get("path", ""))
                kind = str(fentry.get("kind", ""))
                cid = str(fentry.get("company_id", ""))
                expected_sha = str(fentry.get("sha256", ""))
                expected_path = {
                    "catalog_database": f"catalog{dump_suffix}",
                    "tenant_database": f"tenants/{cid}{dump_suffix}",
                    "tenant_photos": f"photos/{cid}.tar.gz.enc",
                    "legacy_photos": "photos/legacy.tar.gz.enc",
                }.get(kind)
                if rel != expected_path:
                    mismatches.append(f"Ruta inesperada para {kind}: {rel}")
                    continue
                fpath = (bundle_dir / rel).resolve()
                if not fpath.is_relative_to(bundle_dir) or not fpath.is_file():
                    mismatches.append(f"Archivo faltante o inválido: {rel}")
                    continue
                actual_sha = _sha256_file(fpath)
                if actual_sha != expected_sha or recorded_hashes.get(rel) != actual_sha:
                    mismatches.append(f"SHA-256 alterado en {rel}")
                    continue
                if not enc_key:
                    continue

                try:
                    raw_gz = _decrypt_file_bytes(fpath, key=enc_key, aad=rel)
                    if kind in {"tenant_photos", "legacy_photos"} or rel.endswith(".tar.gz.enc"):
                        names_in_tar: set[str] = set()
                        with tarfile.open(fileobj=io.BytesIO(raw_gz), mode="r:gz") as tf:
                            for member in tf.getmembers():
                                mpath = Path(member.name)
                                if not member.isfile() or len(mpath.parts) != 2 or mpath.parts[0] != "inventory":
                                    mismatches.append(f"Estructura inesperada en {rel}: {member.name}")
                                    break
                                names_in_tar.add(mpath.name)
                        if kind == "tenant_photos" and cid:
                            archived_by_company[cid] = names_in_tar
                        elif kind == "legacy_photos":
                            legacy_archived = names_in_tar
                    else:
                        decompressed = gzip.decompress(raw_gz)
                        if kind == "catalog_database":
                            catalog_seen = True
                            if rel.endswith(".sql.gz.enc"):
                                cat_sql = decompressed.decode("utf-8")
                                _assert_no_secrets(cat_sql)
                                legacy_references = _extract_photos_from_mysql_dump(cat_sql)
                                catalog_companies = _extract_mysql_dump_column(cat_sql, "saas_companies", "id")
                            else:
                                with closing(sqlite3.connect(":memory:")) as conn:
                                    conn.deserialize(decompressed)
                                    legacy_references = _sqlite_referenced_photos(conn)
                                    catalog_companies = {str(row[0]) for row in conn.execute("SELECT id FROM saas_companies")}
                        elif kind == "tenant_database" and cid:
                            if rel.endswith(".sql.gz.enc"):
                                t_sql = decompressed.decode("utf-8")
                                _assert_no_secrets(t_sql)
                                dump_referenced_by_company[cid] = _extract_photos_from_mysql_dump(t_sql)
                            else:
                                dump_referenced_by_company[cid] = _inspect_sqlite_bytes_referenced_photos(
                                    decompressed
                                )
                except Exception as exc:
                    mismatches.append(f"Archivo cifrado o comprimido inválido ({rel}): {exc}")

            if not catalog_seen:
                mismatches.append("El respaldo no contiene la base de datos central del catálogo.")

            # Verify the roster and references from the actual databases, independently of the manifest.
            manifest_company_ids = {str(comp.get("company_id", "")) for comp in manifest.get("companies", [])}
            if catalog_seen and manifest_company_ids != catalog_companies:
                mismatches.append("Las empresas del catálogo no coinciden con el manifiesto.")
            if legacy_references - legacy_archived:
                mismatches.append("Faltan fotografías referenciadas por el inventario del catálogo.")
            for cid in catalog_companies | manifest_company_ids:
                if cid not in dump_referenced_by_company:
                    mismatches.append(f"Falta volcado de base de datos para empresa {cid}.")
                    continue
                if cid not in archived_by_company:
                    mismatches.append(f"Falta archivo de fotografías para empresa {cid}.")
                    continue
                missing_files = sorted(dump_referenced_by_company[cid] - archived_by_company[cid])
                if missing_files:
                    mismatches.append(
                        f"Incoherencia DB↔fotos en {cid}: faltan {len(missing_files)} archivos ({', '.join(missing_files[:5])})"
                    )

    verified = len(mismatches) == 0
    integrity_status = "unavailable" if key_unavailable else ("verified" if verified else "invalid")
    now = _utcnow_naive()

    try:
        with PlatformSession.begin() as db:
            run = db.get(SaasBackupRun, clean_id)
            if run is not None and not key_unavailable:
                run.integrity_status = integrity_status
                run.verified_at = now
                if not verified:
                    run.status = "invalid"
                    run.error_message = "; ".join(mismatches)[:1000]
                elif run.status in {"pending", "invalid"}:
                    run.status = "completed"
                tenants_summary = json.loads(run.tenants_summary_json or "[]")
                for t in tenants_summary:
                    t["integrity_verified"] = verified
                run.tenants_summary_json = json.dumps(tenants_summary, ensure_ascii=False)
    except Exception:
        logger.warning("No se pudo actualizar estado de verificación en catálogo para %s", clean_id)

    return {
        "backup_id": clean_id,
        "verified": verified,
        "integrity_status": integrity_status,
        "verified_at": _iso_utc(now),
        "files_checked": len(manifest.get("files", [])) + 1 if manifest else 0,
        "mismatches": mismatches,
    }


def list_backups(*, backup_dir: str | Path | None = None) -> list[dict]:
    """Lists available local backup bundles ordered newest first."""
    root = resolve_backup_root(backup_dir)
    entries: list[dict] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name, reverse=True):
        if not child.is_dir() or not _BACKUP_ID_RE.fullmatch(child.name):
            continue
        manifest_path = child / "manifest.json"
        if not manifest_path.is_file():
            entries.append(
                {
                    "backup_id": child.name,
                    "created_at_utc": None,
                    "duration_seconds": 0.0,
                    "trigger_type": "unknown",
                    "backend_type": "unknown",
                    "status": "corrupted",
                    "total_size_bytes": 0,
                    "databases_count": 0,
                    "photos_count": 0,
                    "manifest_sha256": "",
                }
            )
            continue
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries.append(
                {
                    "backup_id": child.name,
                    "created_at_utc": data.get("created_at_utc"),
                    "duration_seconds": data.get("duration_seconds", 0.0),
                    "trigger_type": data.get("trigger_type", "manual"),
                    "backend_type": data.get("backend_type", "mysql"),
                    "status": data.get("status", "completed"),
                    "total_size_bytes": data.get("total_size_bytes", 0),
                    "databases_count": data.get("databases_count", 0),
                    "photos_count": data.get("photos_count", 0),
                    "manifest_sha256": _sha256_file(manifest_path),
                }
            )
        except Exception:
            entries.append(
                {
                    "backup_id": child.name,
                    "created_at_utc": None,
                    "duration_seconds": 0.0,
                    "trigger_type": "unknown",
                    "backend_type": "unknown",
                    "status": "corrupted",
                    "total_size_bytes": 0,
                    "databases_count": 0,
                    "photos_count": 0,
                    "manifest_sha256": "",
                }
            )
    entries.sort(key=lambda e: (str(e.get("created_at_utc") or ""), e["backup_id"]), reverse=True)
    return entries


def _quarantine_bundle(root: Path, backup_id: str) -> None:
    quarantine_root = root / ".quarantine"
    quarantine_root.mkdir(parents=True, exist_ok=True)
    _chmod_restrictive(quarantine_root, is_dir=True)
    src = (root / backup_id).resolve()
    if not src.is_relative_to(root) or not src.is_dir():
        return
    dst = quarantine_root / backup_id
    if dst.exists():
        dst = quarantine_root / f"{backup_id}-{secrets.token_hex(2)}"
    shutil.move(str(src), str(dst))
    _chmod_restrictive(dst, is_dir=True)


def apply_retention_policy(
    *,
    keep_count: int | None = None,
    keep_days: int | None = None,
    backup_dir: str | Path | None = None,
) -> dict:
    """Verifies on-disk integrity & coherence, quarantines corrupt bundles, and preserves latest valid + restore-verified backups."""
    from backend.app.platform import PlatformSession, SaasBackupRun

    settings = get_settings()
    root = resolve_backup_root(backup_dir)
    max_keep = max(1, settings.backup_retention_count if keep_count is None else keep_count)
    max_days = max(1, settings.backup_retention_days if keep_days is None else keep_days)
    cutoff = datetime.now(UTC) - timedelta(days=max_days)

    bundles = list_backups(backup_dir=root)
    if not bundles:
        return {
            "kept": 0,
            "kept_ids": [],
            "deleted": [],
            "quarantined": [],
            "protected_ids": [],
            "keep_count": max_keep,
            "keep_days": max_days,
        }

    resolve_backup_encryption_key(root, initialize=False)
    quarantined_ids: list[str] = []
    valid_bundles: list[dict] = []

    for entry in bundles:
        bid = entry["backup_id"]
        ver = verify_backup(bid, backup_dir=root)
        if ver["integrity_status"] == "unavailable":
            raise RuntimeError("Retención suspendida porque falta una clave de verificación. Se conservaron las copias.")
        if not ver["verified"]:
            quarantined_ids.append(bid)
        else:
            valid_bundles.append(entry)

    for bid in quarantined_ids:
        _quarantine_bundle(root, bid)
    if quarantined_ids:
        try:
            with PlatformSession.begin() as db:
                for bid in quarantined_ids:
                    run = db.get(SaasBackupRun, bid)
                    if run is not None:
                        run.status = "corrupted"
                        run.integrity_status = "failed"
        except Exception:
            logger.warning("No se pudo actualizar estado corrupted en catálogo para %s", quarantined_ids)

    if not valid_bundles:
        return {
            "kept": 0,
            "kept_ids": [],
            "deleted": [],
            "quarantined": quarantined_ids,
            "protected_ids": [],
            "keep_count": max_keep,
            "keep_days": max_days,
        }

    restore_verified_ids = _load_restore_verified_ids(root)
    protected_ids: set[str] = {valid_bundles[0]["backup_id"]}
    latest_restore_verified = next(
        (b["backup_id"] for b in valid_bundles if b["backup_id"] in restore_verified_ids),
        None,
    )
    if latest_restore_verified:
        protected_ids.add(latest_restore_verified)

    deleted_ids: list[str] = []
    kept_ids: list[str] = []

    for idx, entry in enumerate(valid_bundles):
        bid = entry["backup_id"]
        created_dt = None
        if entry.get("created_at_utc"):
            try:
                created_dt = datetime.fromisoformat(str(entry["created_at_utc"]).replace("Z", "+00:00"))
                if created_dt.tzinfo is None:
                    created_dt = created_dt.replace(tzinfo=UTC)
            except ValueError:
                created_dt = None
        expired_by_count = idx >= max_keep
        expired_by_age = created_dt is not None and created_dt < cutoff

        if bid not in protected_ids and (expired_by_count or expired_by_age):
            target = (root / bid).resolve()
            if target.is_relative_to(root) and target.is_dir():
                shutil.rmtree(target)
                deleted_ids.append(bid)
        else:
            kept_ids.append(bid)

    if deleted_ids:
        try:
            with PlatformSession.begin() as db:
                for bid in deleted_ids:
                    run = db.get(SaasBackupRun, bid)
                    if run is not None:
                        run.status = "pruned"
        except Exception:
            logger.warning("No se pudo marcar estado pruned en catálogo para %s", deleted_ids)

    return {
        "kept": len(kept_ids),
        "kept_ids": kept_ids,
        "deleted": deleted_ids,
        "quarantined": quarantined_ids,
        "protected_ids": sorted(protected_ids),
        "keep_count": max_keep,
        "keep_days": max_days,
    }


def restore_backup(
    backup_id: str,
    *,
    target_database_url: str,
    target_catalog_db: str | None = None,
    target_tenant_prefix: str = "invrestore_",
    target_upload_dir: str | Path,
    target_tenant_dir: str | Path | None = None,
    backup_dir: str | Path | None = None,
    allow_in_place: bool = False,
) -> dict:
    """Verifies SHA-256/coherence, decrypts, and restores catalog, tenant DBs, and photo archives into target."""
    t0 = time.perf_counter()
    clean_id = validate_backup_id(backup_id)
    root = resolve_backup_root(backup_dir)
    bundle_dir = (root / clean_id).resolve()

    verification = verify_backup(clean_id, backup_dir=root)
    if not verification["verified"]:
        raise RuntimeError(
            f"Restauración abortada: verificación fallida para {clean_id}: {verification['mismatches']}"
        )

    enc_key, _key_id = resolve_backup_encryption_key(root, initialize=False)
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest_sha = _sha256_file(bundle_dir / "manifest.json")
    target_url = make_url(target_database_url)
    target_uploads = Path(target_upload_dir).resolve()

    settings = get_settings()
    live_url = make_url(settings.database_url)
    active_uploads = _resolve_upload_root()
    if not allow_in_place and (
        target_uploads.is_relative_to(active_uploads)
        or active_uploads.is_relative_to(target_uploads)
        or target_uploads.is_relative_to(root)
        or root.is_relative_to(target_uploads)
        or (target_uploads.exists() and (not target_uploads.is_dir() or any(target_uploads.iterdir())))
    ):
        raise RuntimeError(
            "Bloqueo de seguridad: el directorio de fotos debe ser nuevo o estar vacío y separado del activo."
        )

    companies_restored = 0
    photos_restored = 0

    if target_url.get_backend_name() == "mysql":
        if manifest.get("backend_type") != "mysql":
            raise ValueError("El respaldo no corresponde a MySQL.")
        if not target_catalog_db or not _SAFE_DB_NAME_RE.fullmatch(target_catalog_db):
            raise ValueError("Debes indicar target_catalog_db válido para restaurar en MySQL.")
        same_server = _hosts_equivalent(target_url.host, live_url.host) and int(
            target_url.port or 3306
        ) == int(live_url.port or 3306)
        if same_server and target_catalog_db == (live_url.database or settings.mysql_database) and not allow_in_place:
            raise RuntimeError(
                "Bloqueo de seguridad: no se restaura sobre la base activa sin confirmación explícita."
            )

        target_uploads.mkdir(parents=True, exist_ok=True)
        _restore_mysql_database(
            target_url,
            target_catalog_db,
            bundle_dir / "catalog.sql.gz.enc",
            key=enc_key,
            aad="catalog.sql.gz.enc",
        )

        cat_engine = create_engine(
            strip_ssl_query_params(target_url.set(database=target_catalog_db)),
            poolclass=NullPool,
            connect_args=build_pymysql_ssl_args(target_url, settings),
        )
        attach_mysql_budget(cat_engine, is_catalog=True)
        try:
            with cat_engine.connect() as cconn:
                company_ids = [
                    str(r[0])
                    for r in cconn.execute(text("SELECT id FROM saas_companies ORDER BY id")).fetchall()
                ]
            for cid in company_ids:
                t_rel = f"tenants/{cid}.sql.gz.enc"
                sql_enc = bundle_dir / t_rel
                if not sql_enc.is_file():
                    raise FileNotFoundError(f"Falta respaldo de empresa {cid}: {sql_enc.name}")
                new_schema = target_tenant_prefix + hashlib.sha256(cid.encode()).hexdigest()[:32]
                _restore_mysql_database(target_url, new_schema, sql_enc, key=enc_key, aad=t_rel)
                with cat_engine.begin() as cconn:
                    cconn.execute(
                        text("UPDATE saas_companies SET database_url = :ref WHERE id = :cid"),
                        {"ref": "mysql-tenant:" + new_schema, "cid": cid},
                    )
                p_rel = f"photos/{cid}.tar.gz.enc"
                tar_enc = bundle_dir / p_rel
                if tar_enc.is_file():
                    tar_gz_bytes = _decrypt_file_bytes(tar_enc, key=enc_key, aad=p_rel)
                    photos_restored += _extract_photos_tar_bytes_safe(tar_gz_bytes, target_uploads / cid)
                companies_restored += 1

            leg_rel = "photos/legacy.tar.gz.enc"
            leg_enc = bundle_dir / leg_rel
            if leg_enc.is_file():
                tar_gz_bytes = _decrypt_file_bytes(leg_enc, key=enc_key, aad=leg_rel)
                photos_restored += _extract_photos_tar_bytes_safe(tar_gz_bytes, target_uploads)
            _record_restored_backup_metadata(cat_engine, clean_id, manifest, manifest_sha)
        finally:
            cat_engine.dispose()
    else:
        if manifest.get("backend_type") != "sqlite":
            raise ValueError("El respaldo no corresponde a SQLite.")
        dest_cat = _sqlite_path_from_url(target_database_url)
        tenants_dir = Path(target_tenant_dir or (dest_cat.parent / "tenants_restored")).resolve()
        if not allow_in_place and (
            dest_cat.exists()
            or (tenants_dir.exists() and (not tenants_dir.is_dir() or any(tenants_dir.iterdir())))
        ):
            raise RuntimeError("Bloqueo de seguridad: el destino SQLite debe estar vacío y usar un catálogo nuevo.")
        target_uploads.mkdir(parents=True, exist_ok=True)
        _sqlite_restore_from_enc(
            bundle_dir / "catalog.sqlite.gz.enc",
            dest_cat,
            key=enc_key,
            aad="catalog.sqlite.gz.enc",
        )

        tenants_dir.mkdir(parents=True, exist_ok=True)
        sconn = sqlite3.connect(str(dest_cat))
        try:
            company_ids = [
                str(r[0])
                for r in sconn.execute("SELECT id FROM saas_companies ORDER BY id").fetchall()
            ]
            for cid in company_ids:
                t_rel = f"tenants/{cid}.sqlite.gz.enc"
                t_enc = bundle_dir / t_rel
                dest_tenant_db = (tenants_dir / f"{cid}.db").resolve()
                _sqlite_restore_from_enc(t_enc, dest_tenant_db, key=enc_key, aad=t_rel)
                sconn.execute(
                    "UPDATE saas_companies SET database_url = ? WHERE id = ?",
                    ("sqlite:///" + str(dest_tenant_db), cid),
                )
                p_rel = f"photos/{cid}.tar.gz.enc"
                tar_enc = bundle_dir / p_rel
                if tar_enc.is_file():
                    tar_gz_bytes = _decrypt_file_bytes(tar_enc, key=enc_key, aad=p_rel)
                    photos_restored += _extract_photos_tar_bytes_safe(tar_gz_bytes, target_uploads / cid)
                companies_restored += 1
            sconn.commit()
        finally:
            sconn.close()
        leg_rel = "photos/legacy.tar.gz.enc"
        leg_enc = bundle_dir / leg_rel
        if leg_enc.is_file():
            tar_gz_bytes = _decrypt_file_bytes(leg_enc, key=enc_key, aad=leg_rel)
            photos_restored += _extract_photos_tar_bytes_safe(tar_gz_bytes, target_uploads)
        cat_engine = create_engine("sqlite:///" + str(dest_cat), poolclass=NullPool)
        try:
            _record_restored_backup_metadata(cat_engine, clean_id, manifest, manifest_sha)
        finally:
            cat_engine.dispose()

    _mark_restore_verified(root, clean_id)
    restore_seconds = round(time.perf_counter() - t0, 3)
    return {
        "backup_id": clean_id,
        "verified_sha256": True,
        "restore_duration_seconds": restore_seconds,
        "companies_restored": companies_restored,
        "photos_restored": photos_restored,
        "target_catalog_db": target_catalog_db,
    }


def record_recovery_drill(
    *,
    backup_id: str,
    environment: str,
    status: str,
    backup_duration_seconds: float,
    restore_duration_seconds: float,
    rto_observed_seconds: float,
    rpo_observed_lost_records: int,
    companies_restored: int,
    photos_restored: int,
    verified_sql: bool,
    verified_api: bool,
    verified_ui: bool,
    notes: str = "",
) -> dict:
    from backend.app.platform import PlatformSession, SaasBackupRun, SaasRecoveryDrill

    settings = get_settings()
    now = _utcnow_naive()
    drill_id = f"drp-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    with PlatformSession.begin() as db:
        db.add(
            SaasRecoveryDrill(
                id=drill_id,
                executed_at=now,
                backup_id=backup_id,
                environment=environment[:48],
                status=status[:24],
                backup_duration_seconds=backup_duration_seconds,
                restore_duration_seconds=restore_duration_seconds,
                rto_observed_seconds=rto_observed_seconds,
                rto_target_minutes=settings.backup_rto_target_minutes,
                rpo_target_minutes=settings.backup_rpo_target_minutes,
                rpo_observed_lost_records=rpo_observed_lost_records,
                companies_restored=companies_restored,
                photos_restored=photos_restored,
                verified_sql=verified_sql,
                verified_api=verified_api,
                verified_ui=verified_ui,
                notes=notes[:1000],
            )
        )
        if status == "passed" and backup_id:
            run = db.get(SaasBackupRun, backup_id)
            if run is not None and run.restore_verified_at is None:
                run.restore_verified_at = now
    return {"drill_id": drill_id, "executed_at": _iso_utc(now), "status": status}


def _drill_out(drill) -> dict | None:
    if drill is None:
        return None
    return {
        "id": drill.id,
        "executed_at": _iso_utc(drill.executed_at),
        "backup_id": drill.backup_id,
        "environment": drill.environment,
        "status": drill.status,
        "backup_duration_seconds": drill.backup_duration_seconds,
        "restore_duration_seconds": drill.restore_duration_seconds,
        "rto_observed_seconds": drill.rto_observed_seconds,
        "rto_target_minutes": drill.rto_target_minutes,
        "rpo_target_minutes": drill.rpo_target_minutes,
        "rpo_observed_lost_records": drill.rpo_observed_lost_records,
        "companies_restored": drill.companies_restored,
        "photos_restored": drill.photos_restored,
        "verified_sql": bool(drill.verified_sql),
        "verified_api": bool(drill.verified_api),
        "verified_ui": bool(drill.verified_ui),
        "notes": drill.notes,
    }


def get_owner_backup_overview() -> dict:
    """Returns real backup history, integrity status, retention policy, and DRP drill summary for owner."""
    from backend.app.platform import PlatformSession, SaasBackupRun, SaasRecoveryDrill

    settings = get_settings()
    with PlatformSession() as db:
        runs = list(
            db.scalars(select(SaasBackupRun).order_by(SaasBackupRun.started_at.desc()).limit(20))
        )
        last_ok = next((r for r in runs if r.status == "completed" and r.integrity_status == "verified"), None)
        last_drill = db.scalar(
            select(SaasRecoveryDrill).order_by(SaasRecoveryDrill.executed_at.desc()).limit(1)
        )

    history = [
        {
            "id": r.id,
            "started_at": _iso_utc(r.started_at),
            "finished_at": _iso_utc(r.finished_at),
            "duration_seconds": r.duration_seconds,
            "trigger_type": r.trigger_type,
            "actor": r.actor,
            "backend_type": r.backend_type,
            "status": r.status,
            "integrity_status": r.integrity_status,
            "verified_at": _iso_utc(r.verified_at),
            "total_size_bytes": r.total_size_bytes,
            "databases_count": r.databases_count,
            "photos_count": r.photos_count,
            "manifest_sha256": r.manifest_sha256,
            "databases_included": json.loads(r.databases_json or "[]"),
        }
        for r in runs
    ]

    return {
        "supported": True,
        "restore_policy": "CLI administrativa controlada en entorno aislado (sin restauración destructiva en dashboard)",
        "retention_policy": {
            "keep_count": settings.backup_retention_count,
            "keep_days": settings.backup_retention_days,
        },
        "rto_target_minutes": settings.backup_rto_target_minutes,
        "rpo_target_minutes": settings.backup_rpo_target_minutes,
        "last_backup": history[0] if history else None,
        "last_successful_backup": next(
            (h for h in history if h["status"] == "completed" and h["integrity_status"] == "verified"),
            None,
        ),
        "history": history,
        "last_recovery_drill": _drill_out(last_drill),
        "latest_run_id": last_ok.id if last_ok else None,
    }


def get_tenant_backup_overview(company_id: str) -> dict:
    """Returns strictly isolated backup & continuity metadata for a single enterprise tenant."""
    from backend.app.platform import PlatformSession, SaasBackupRun

    settings = get_settings()
    with PlatformSession() as db:
        runs = list(
            db.scalars(
                select(SaasBackupRun)
                .where(
                    SaasBackupRun.status == "completed",
                    SaasBackupRun.integrity_status == "verified",
                )
                .order_by(SaasBackupRun.started_at.desc())
                .limit(12)
            )
        )

    snapshots: list[dict] = []
    for r in runs:
        try:
            tenants_data = json.loads(r.tenants_summary_json or "[]")
        except Exception:
            tenants_data = []
        match = next((t for t in tenants_data if t.get("company_id") == company_id), None)
        if match is None:
            continue
        snapshots.append(
            {
                "backup_id": r.id,
                "created_at": _iso_utc(r.started_at),
                "duration_seconds": r.duration_seconds,
                "status": match.get("status", r.status),
                "integrity_status": r.integrity_status,
                "verified_at": _iso_utc(r.verified_at),
                "size_bytes": int(match.get("size_bytes", 0)),
                "photos_count": int(match.get("photos_count", 0)),
                "referenced_photos": int(match.get("referenced_photos", 0)),
                "missing_referenced_photos": len(match.get("missing_referenced_photos", [])),
                "sql_sha256": str(match.get("sql_sha256", "")),
                "photos_sha256": str(match.get("photos_sha256", "")),
            }
        )

    latest = snapshots[0] if snapshots else None
    if latest is None:
        return {
            "status": "no_backups",
            "supported_in_plan": True,
            "message": "Aún no se registra un respaldo completado para tu empresa.",
            "rto_target_minutes": settings.backup_rto_target_minutes,
            "rpo_target_minutes": settings.backup_rpo_target_minutes,
            "last_backup": None,
            "last_recovery_drill": None,
            "snapshots": [],
        }

    return {
        "status": "active",
        "supported_in_plan": True,
        "message": (
            f"Último respaldo verificado ({latest['created_at']}) con cifrado AES-256-GCM e integridad SHA-256 "
            f"({latest['integrity_status']}). La restauración se gestiona mediante procedimiento administrativo controlado."
        ),
        "rto_target_minutes": settings.backup_rto_target_minutes,
        "rpo_target_minutes": settings.backup_rpo_target_minutes,
        "last_backup": latest,
        "last_recovery_drill": None,
        "snapshots": snapshots,
    }
