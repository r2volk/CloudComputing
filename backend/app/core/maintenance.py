"""Backup maintenance window coordination: pauses new writes, drains in-flight writes, recovers cleanly."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import fcntl
import logging
import os
from pathlib import Path
import secrets
import threading
import time

from sqlalchemy.exc import OperationalError, ProgrammingError

from backend.app.core.config import PROJECT_ROOT, get_settings

logger = logging.getLogger(__name__)


class BackupMaintenanceBusyError(RuntimeError):
    """Raised when another backup maintenance window is active or in-flight writes do not drain in time."""


_LOCK = threading.Lock()
_COND = threading.Condition(_LOCK)
_LOCAL_ACTIVE = False
_LOCAL_OWNER: str | None = None
_IN_FLIGHT_WRITES = 0


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _lock_file_path(*, coordinator: bool = False) -> Path:
    # El bloqueo pertenece al conjunto de fotos. No cambia al rotar las
    # credenciales SQL ni al ejecutar el CLI desde otro directorio.
    uploads = Path(get_settings().upload_directory)
    root = uploads if uploads.is_absolute() else PROJECT_ROOT / uploads
    name = ".backup-coordinator.lock" if coordinator else ".backup-writes.lock"
    return root.resolve() / name


def _open_lock_fd(*, coordinator: bool = False) -> int:
    path = _lock_file_path(coordinator=coordinator)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return fd


def _close_lock_fd(fd: int | None) -> None:
    if fd is None:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(fd)
    except OSError:
        pass


def _read_db_maintenance_active() -> bool:
    from backend.app.platform import PlatformSession, SaasBackupMaintenance

    now = _utcnow_naive()
    try:
        with PlatformSession() as db:
            row = db.get(SaasBackupMaintenance, "backup")
            if row is None or not row.active:
                return False
            if row.expires_at is not None and row.expires_at <= now:
                return False
            return True
    except (OperationalError, ProgrammingError):
        return False


def is_backup_maintenance_active() -> bool:
    """Returns True when an unexpired backup maintenance window is pausing new writes."""
    with _LOCK:
        if _LOCAL_ACTIVE:
            return True
    if _read_db_maintenance_active():
        return True
    fd = _open_lock_fd()
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False
    finally:
        _close_lock_fd(fd)


def _activate_db_maintenance(backup_id: str, actor: str, owner_token: str, ttl_seconds: int) -> None:
    from backend.app.platform import PlatformSession, SaasBackupMaintenance

    now = _utcnow_naive()
    expires = now + timedelta(seconds=max(15, int(ttl_seconds)))
    try:
        with PlatformSession.begin() as db:
            row = db.get(SaasBackupMaintenance, "backup")
            if row is not None and row.active and row.expires_at is not None and row.expires_at > now:
                raise BackupMaintenanceBusyError(
                    f"Ya existe un respaldo en ventana de mantenimiento ({row.backup_id or 'activo'})."
                )
            if row is None:
                row = SaasBackupMaintenance(id="backup")
                db.add(row)
            row.active = True
            row.owner_token = owner_token
            row.backup_id = backup_id[:64]
            row.actor = actor[:120]
            row.started_at = now
            row.expires_at = expires
    except BackupMaintenanceBusyError:
        raise
    except (OperationalError, ProgrammingError) as exc:
        logger.debug("No se pudo registrar mantenimiento en catálogo: %s", exc)


def _deactivate_db_maintenance(owner_token: str) -> None:
    from backend.app.platform import PlatformSession, SaasBackupMaintenance

    try:
        with PlatformSession.begin() as db:
            row = db.get(SaasBackupMaintenance, "backup")
            if row is not None and row.active and (row.owner_token == owner_token or not row.owner_token):
                row.active = False
                row.owner_token = ""
                row.expires_at = _utcnow_naive()
    except Exception:
        logger.exception("Error al limpiar fila de mantenimiento de respaldo en catálogo")


def acquire_http_write_slot() -> tuple[int] | None:
    """Acquires an in-flight write lease, or returns None immediately if maintenance is active."""
    global _IN_FLIGHT_WRITES

    with _LOCK:
        if _LOCAL_ACTIVE:
            return None

    if _read_db_maintenance_active():
        return None

    fd = _open_lock_fd()
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        _close_lock_fd(fd)
        return None

    with _LOCK:
        if _LOCAL_ACTIVE:
            _close_lock_fd(fd)
            return None
        _IN_FLIGHT_WRITES += 1

    # Double-check cross-process DB state after incrementing shared counters to eliminate races.
    if _read_db_maintenance_active():
        with _LOCK:
            _IN_FLIGHT_WRITES = max(0, _IN_FLIGHT_WRITES - 1)
            _COND.notify_all()
        _close_lock_fd(fd)
        return None

    return (fd,)


def release_http_write_slot(handle: tuple[int] | None) -> None:
    """Releases a write lease acquired by acquire_http_write_slot."""
    global _IN_FLIGHT_WRITES
    try:
        if handle:
            _close_lock_fd(handle[0])
    finally:
        with _LOCK:
            _IN_FLIGHT_WRITES = max(0, _IN_FLIGHT_WRITES - 1)
            _COND.notify_all()


@contextmanager
def backup_maintenance_window(
    backup_id: str,
    actor: str = "system",
    *,
    ttl_seconds: int | None = None,
    drain_timeout_seconds: float | None = None,
):
    """Pauses new API writes, drains in-flight DB/file mutations, and always resumes in finally."""
    global _LOCAL_ACTIVE, _LOCAL_OWNER

    settings = get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else settings.backup_maintenance_ttl_seconds
    drain_timeout = (
        drain_timeout_seconds
        if drain_timeout_seconds is not None
        else settings.backup_drain_timeout_seconds
    )
    owner_token = secrets.token_hex(16)
    ex_fd: int | None = None
    coordinator_fd: int | None = None
    db_activated = False
    local_acquired = False

    try:
        with _LOCK:
            if _LOCAL_ACTIVE:
                raise BackupMaintenanceBusyError("Ya existe un respaldo en ejecución en este proceso.")
            _LOCAL_ACTIVE = True
            _LOCAL_OWNER = owner_token
            local_acquired = True

        coordinator_fd = _open_lock_fd(coordinator=True)
        try:
            fcntl.flock(coordinator_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupMaintenanceBusyError("Ya existe un respaldo en este volumen.") from exc

        _activate_db_maintenance(backup_id, actor, owner_token, ttl)
        db_activated = True

        deadline = time.monotonic() + max(0.5, float(drain_timeout))

        # 1. Wait for in-process HTTP write requests to finish cleanly.
        with _LOCK:
            while _IN_FLIGHT_WRITES > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise BackupMaintenanceBusyError(
                        "Tiempo de espera agotado esperando operaciones de escritura en curso."
                    )
                _COND.wait(timeout=min(remaining, 0.2))

        # 2. Acquire exclusive cross-process flock so external processes' in-flight writes finish.
        ex_fd = _open_lock_fd()
        while True:
            try:
                fcntl.flock(ex_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise BackupMaintenanceBusyError(
                        "Tiempo de espera agotado drenando escrituras activas entre procesos."
                    )
                time.sleep(min(0.025, max(0.005, remaining)))

        yield owner_token
    finally:
        if db_activated:
            _deactivate_db_maintenance(owner_token)
        _close_lock_fd(ex_fd)
        if local_acquired:
            with _LOCK:
                if _LOCAL_OWNER == owner_token:
                    _LOCAL_ACTIVE = False
                    _LOCAL_OWNER = None
                    _COND.notify_all()
        _close_lock_fd(coordinator_fd)
