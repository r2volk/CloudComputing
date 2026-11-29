"""Global physical MySQL connection budget and session lock-wait configuration."""

from __future__ import annotations

from collections.abc import Callable
from threading import Condition
import weakref

from sqlalchemy import event
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from backend.app.core.config import get_settings


class GlobalConnectionBudgetExceeded(SQLAlchemyTimeoutError):
    """Raised when the process-wide MySQL physical connection budget is exhausted."""


class GlobalMySQLConnectionBudget:
    """Thread-safe coordinator bounding physical DBAPI MySQL connections across all pools."""

    def __init__(self) -> None:
        self._cond = Condition()
        self._seq = 0
        self._permits: dict[int, str] = {}
        self._id_to_permit: dict[int, int] = {}
        self._pending_catalog = 0
        self._pending_tenant = 0
        self._rejections = 0
        self._evict_callback: Callable[[str | None], int] | None = None

    def set_evict_callback(self, callback: Callable[[str | None], int] | None) -> None:
        with self._cond:
            self._evict_callback = callback

    @staticmethod
    def _limits() -> tuple[int, int, float]:
        settings = get_settings()
        budget = max(4, int(settings.mysql_global_connection_budget))
        reserve = min(int(settings.mysql_catalog_pool_size), max(2, budget // 6))
        if reserve >= budget:
            reserve = max(1, budget - 1)
        timeout = max(0.5, float(settings.mysql_pool_timeout))
        return budget, reserve, timeout

    def _counts_locked(self) -> tuple[int, int, int]:
        cat_active = sum(1 for role in self._permits.values() if role == "catalog") + self._pending_catalog
        ten_active = sum(1 for role in self._permits.values() if role == "tenant") + self._pending_tenant
        return cat_active, ten_active, cat_active + ten_active

    def _can_acquire_locked(self, *, is_catalog: bool, budget: int, reserve: int) -> bool:
        cat_active, _ten_active, total_active = self._counts_locked()
        if is_catalog:
            return total_active < budget
        reserved_for_catalog = max(0, reserve - cat_active)
        tenant_cap = max(1, budget - reserved_for_catalog)
        return total_active < tenant_cap

    def acquire_pending(self, *, is_catalog: bool, tenant_key: str | None = None) -> int:
        import time

        budget, reserve, timeout = self._limits()
        deadline = time.monotonic() + timeout
        tried_evict = False

        with self._cond:
            while not self._can_acquire_locked(is_catalog=is_catalog, budget=budget, reserve=reserve):
                remaining = deadline - time.monotonic()
                if not tried_evict and self._evict_callback is not None:
                    tried_evict = True
                    cb = self._evict_callback
                    self._cond.release()
                    evicted = 0
                    try:
                        evicted = int(cb(tenant_key) or 0)
                    finally:
                        self._cond.acquire()
                    if evicted > 0:
                        continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._rejections += 1
                    cat_active, ten_active, total_active = self._counts_locked()
                    raise GlobalConnectionBudgetExceeded(
                        f"Presupuesto global MySQL agotado ({total_active}/{budget}; "
                        f"cat={cat_active}, tenant={ten_active}, reserve={reserve})."
                    )
                self._cond.wait(timeout=min(remaining, 0.25))
                if not self._can_acquire_locked(is_catalog=is_catalog, budget=budget, reserve=reserve):
                    tried_evict = False

            self._seq += 1
            permit_id = self._seq
            if is_catalog:
                self._pending_catalog += 1
            else:
                self._pending_tenant += 1
            return permit_id

    def activate_permit(self, permit_id: int, dbapi_conn, *, is_catalog: bool) -> None:
        role = "catalog" if is_catalog else "tenant"
        conn_id = id(dbapi_conn)
        with self._cond:
            if is_catalog:
                self._pending_catalog = max(0, self._pending_catalog - 1)
            else:
                self._pending_tenant = max(0, self._pending_tenant - 1)
            self._permits[permit_id] = role
            self._id_to_permit[conn_id] = permit_id
        try:
            weakref.finalize(dbapi_conn, self.release_permit, permit_id, conn_id)
        except TypeError:
            pass

    def abort_pending(self, *, is_catalog: bool) -> None:
        with self._cond:
            if is_catalog:
                self._pending_catalog = max(0, self._pending_catalog - 1)
            else:
                self._pending_tenant = max(0, self._pending_tenant - 1)
            self._cond.notify_all()

    def release_permit(self, permit_id: int, conn_id: int | None = None) -> None:
        with self._cond:
            removed = self._permits.pop(permit_id, None) is not None
            if conn_id is not None and self._id_to_permit.get(conn_id) == permit_id:
                self._id_to_permit.pop(conn_id, None)
            if removed:
                self._cond.notify_all()

    def release_conn(self, dbapi_conn) -> None:
        if dbapi_conn is None:
            return
        conn_id = id(dbapi_conn)
        with self._cond:
            permit_id = self._id_to_permit.pop(conn_id, None)
            removed = False
            if permit_id is not None:
                removed = self._permits.pop(permit_id, None) is not None
            if removed:
                self._cond.notify_all()

    def snapshot(self) -> dict[str, int]:
        budget, reserve, _ = self._limits()
        with self._cond:
            cat_active, ten_active, total_active = self._counts_locked()
            return {
                "global_connection_budget": budget,
                "catalog_reserve": reserve,
                "catalog_physical_in_use": cat_active,
                "tenant_physical_in_use": ten_active,
                "physical_in_use": total_active,
                "budget_rejections": self._rejections,
            }


mysql_connection_budget = GlobalMySQLConnectionBudget()


def attach_mysql_budget(engine, *, is_catalog: bool, tenant_key: str | None = None) -> None:
    """Attaches hard global connection accounting and bounded lock-wait timeout to a MySQL engine."""
    if getattr(engine, "_budget_attached", False):
        return
    engine._budget_attached = True

    @event.listens_for(engine, "do_connect")
    def _on_do_connect(dialect, conn_rec, cargs, cparams):
        permit_id = mysql_connection_budget.acquire_pending(
            is_catalog=is_catalog, tenant_key=tenant_key
        )
        try:
            conn = dialect.connect(*cargs, **cparams)
        except Exception as exc:
            mysql_connection_budget.abort_pending(is_catalog=is_catalog)
            if exc.args and exc.args[0] in (1040, 1203):
                raise GlobalConnectionBudgetExceeded("El servidor MySQL no admite más conexiones") from exc
            raise
        mysql_connection_budget.activate_permit(permit_id, conn, is_catalog=is_catalog)
        return conn

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        try:
            cur.execute("SET SESSION innodb_lock_wait_timeout = 15")
        finally:
            cur.close()

    @event.listens_for(engine, "close")
    def _on_close(dbapi_conn, _conn_record):
        mysql_connection_budget.release_conn(dbapi_conn)

    @event.listens_for(engine, "close_detached")
    def _on_close_detached(dbapi_conn):
        mysql_connection_budget.release_conn(dbapi_conn)
