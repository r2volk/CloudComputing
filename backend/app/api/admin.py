from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import csv
import io
import math
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import case, exists, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from backend.app.api.dependencies import (
    require_any_module,
    require_inventory_write,
    require_module,
    require_plan_feature,
    require_super_admin,
    revalidate_in_flight_authorization,
)
from backend.app.core.audit_context import request_device, request_ip
from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.security import hash_password
from backend.app.core.tenancy import acquire_tenant_write_lock
from backend.app.reports import table_pdf
from backend.app.models import (
    AdminUser,
    AuditLog,
    InventoryAsset,
    InventoryCategory,
    InventoryState,
    InventoryValuationEvent,
    InventoryWarehouse,
    TenantAlertState,
    as_utc,
    new_id,
    utcnow,
)
from backend.app.schemas import (
    ADMIN_MODULES,
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
    AuditIn,
    AuditOut,
    CategoryIn,
    CategoryOut,
    DashboardOut,
    InventoryIn,
    InventoryUpdate,
    InventoryOut,
    InventoryLocationCountOut,
    PaginatedAuditOut,
    PaginatedInventoryOut,
    InventoryStateIn,
    InventoryStateOut,
    InventoryStateUpdate,
    WarehouseIn,
    WarehouseOut,
)


router = APIRouter(tags=["Panel administrativo"])


def conflict(db: Session, message: str) -> None:
    db.rollback()
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def csv_safe_cell(value: object) -> str:
    """Neutraliza celdas que aplicaciones de hojas de cálculo podrían evaluar como fórmulas."""
    if value is None:
        return ""
    text_val = str(value)
    if not text_val:
        return ""
    stripped = text_val.lstrip(" \t\r\n")
    if text_val[0] in ("\t", "\r") or (stripped and stripped[0] in ("=", "+", "-", "@")):
        return "'" + text_val
    return text_val


def csv_safe_row(values) -> list[str]:
    return [csv_safe_cell(v) for v in values]


def audit(db: Session, user: AdminUser, module: str, action: str, element: str, detail: str) -> None:
    retention = get_settings().audit_retention_days
    if retention > 0:
        db.query(AuditLog).filter(AuditLog.occurred_at < utcnow() - timedelta(days=retention)).delete()
    db.add(AuditLog(
        username=user.username,
        user_id=user.id,
        module=module,
        action=action,
        element=element,
        detail=detail,
        ip_address=request_ip.get(),
        device=request_device.get(),
    ))


def user_out(item: AdminUser) -> AdminUserOut:
    modules = sorted(ADMIN_MODULES) if item.is_super_admin else item.modules
    return AdminUserOut(
        id=item.id,
        nombre=item.full_name,
        email=item.email,
        usuario=item.username,
        rol=item.role,
        telefono=item.phone,
        activo=item.is_active,
        modulos=modules,
        superAdmin=item.is_super_admin,
        createdAt=as_utc(item.created_at),
    )


def category_out(item: InventoryCategory) -> CategoryOut:
    return CategoryOut(
        id=item.id,
        label=item.label,
        codigo=item.code,
        iconName=item.icon_name,
        camposBase=item.base_fields or [],
        camposPersonalizados=item.custom_fields,
    )


def inventory_out(item: InventoryAsset) -> InventoryOut:
    return InventoryOut(
        id=item.id,
        categoriaId=item.category_id,
        categoria=item.category.code,
        sku=item.sku,
        qr=item.qr,
        foto=item.photo_url,
        item=item.item,
        marca=item.brand,
        descripcion=item.description,
        numeroSerial=item.serial_number or "",
        procesador=item.processor,
        ghz=item.ghz,
        generacion=item.generation,
        pantalla=item.screen,
        memoriaRam=item.ram,
        memoriaInterna=item.storage,
        tipoMemoriaInterna=item.storage_type,
        modelo=item.model,
        fechaCompra=item.purchase_date,
        facturaGuiaCompra=item.purchase_document,
        precio=item.price,
        proveedor=item.supplier,
        alquiler=item.rentable,
        ubicacion=item.location if item.status == "Venta" else (item.location or "Almacén 1"),
        estado=item.status,
        observaciones=item.notes,
        especificacionesPersonalizadas=item.custom_specs,
        version=item.version or 1,
    )


def audit_out(item: AuditLog) -> AuditOut:
    return AuditOut(
        id=item.id,
        fecha=as_utc(item.occurred_at),
        usuario=item.username,
        modulo=item.module,
        accion=item.action,
        elemento=item.element,
        detalle=item.detail,
        ip=item.ip_address,
        dispositivo=item.device,
    )


MONTH_ABBR_ES = [
    "",
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
]
TECHNICAL_STATUSES = {
    "Revisar",
    "Mantenimiento",
    "Diagnóstico",
    "Reparación",
    "Reemplazo requerido",
    "Reservado para reemplazo",
}
NON_WAREHOUSE_LOCATIONS = {"", "Taller", "Alquilado"}


def ensure_default_warehouses(db: Session) -> list[InventoryWarehouse]:
    """Crea registros iniciales en inventory_warehouses de forma idempotente y segura."""
    existing = list(
        db.scalars(select(InventoryWarehouse).order_by(InventoryWarehouse.code, InventoryWarehouse.name))
    )
    if existing:
        return existing

    # Algunos GET inicializan almacenes de empresas legadas. Esa escritura
    # también debe esperar a que termine el respaldo.
    from backend.app.core.maintenance import acquire_http_write_slot, release_http_write_slot

    lease = acquire_http_write_slot()
    if lease is None:
        return []
    try:
        acquire_tenant_write_lock(db, refresh_snapshot=True)
        existing = list(
            db.scalars(select(InventoryWarehouse).order_by(InventoryWarehouse.code, InventoryWarehouse.name))
        )
        if existing:
            return existing

        asset_locations = [
            loc
            for loc in db.scalars(select(func.distinct(InventoryAsset.location))).all()
            if loc and loc not in NON_WAREHOUSE_LOCATIONS
        ]
        if not asset_locations:
            asset_locations = ["Almacén 1"]

        created: list[InventoryWarehouse] = []
        for idx, loc in enumerate(sorted(asset_locations), start=1):
            wh = InventoryWarehouse(
                code=f"ALM-{idx:02d}",
                name="Almacén Principal" if loc == "Almacén 1" else loc,
                location_key=loc,
                address="Sede registrada",
                manager="Responsable de almacén",
                capacity=500,
                status="Operativo",
            )
            db.add(wh)
            created.append(wh)
        db.commit()
        for wh in created:
            db.refresh(wh)
        return created
    finally:
        release_http_write_slot(lease)


def _year_month_expr(db: Session, column):
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        return func.strftime(text("'%Y-%m'"), column)
    return func.date_format(column, text("'%Y-%m'"))


def _parse_ym(ym_str: str | None) -> tuple[int, int] | None:
    if not ym_str or "-" not in ym_str:
        return None
    try:
        year_s, month_s = ym_str.split("-", 1)
        year, month = int(year_s), int(month_s)
        if 1 <= month <= 12:
            return (year, month)
    except ValueError:
        return None
    return None


def _build_monthly_valuation_history(
    db: Session,
    *,
    category_id: str | None = None,
    ubicacion: str | None = None,
) -> dict:
    """Agrega en SQL movimientos mensuales, eventos de valoración y conciliación legada."""
    ym_audit = _year_month_expr(db, AuditLog.occurred_at)
    month_movs: dict[tuple[int, int], int] = {}
    for ym_str, cnt in db.execute(select(ym_audit, func.count()).group_by(ym_audit)).all():
        ym = _parse_ym(ym_str)
        if ym is not None:
            month_movs[ym] = int(cnt or 0)

    ev_filters = []
    if category_id and category_id != "all":
        ev_filters.append(InventoryValuationEvent.category_id == category_id)
    if ubicacion and ubicacion != "all":
        ev_filters.append(InventoryValuationEvent.location == ubicacion)

    ym_ev = _year_month_expr(db, InventoryValuationEvent.occurred_at)
    ev_stmt = select(
        ym_ev,
        InventoryValuationEvent.event_type,
        func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0),
        func.coalesce(func.sum(InventoryValuationEvent.delta_count), 0),
        func.coalesce(func.sum(InventoryValuationEvent.delta_available), 0),
    )
    if ev_filters:
        ev_stmt = ev_stmt.where(*ev_filters)
    ev_stmt = ev_stmt.group_by(ym_ev, InventoryValuationEvent.event_type)

    month_evs: dict[tuple[int, int], dict] = {}
    for ym_str, ev_type, d_val, d_cnt, d_avail in db.execute(ev_stmt).all():
        ym = _parse_ym(ym_str)
        if ym is None:
            continue
        entry = month_evs.setdefault(
            ym,
            {
                "added": 0,
                "val_delta": Decimal("0.00"),
                "reconciled_val_delta": Decimal("0.00"),
                "cnt_delta": 0,
                "avail_delta": 0,
                "reconciled_legacy": False,
            },
        )
        if ev_type in ("create", "bulk"):
            entry["added"] += int(d_cnt or 0)
        val_dec = Decimal(str(d_val or 0))
        if ev_type == "legacy_opening":
            entry["reconciled_legacy"] = True
            entry["reconciled_val_delta"] += val_dec
        entry["val_delta"] += val_dec
        entry["cnt_delta"] += int(d_cnt or 0)
        entry["avail_delta"] += int(d_avail or 0)

    # Conciliación inicial segura para activos migrados/legados sin evento de apertura.
    ev_open_alias = aliased(InventoryValuationEvent)
    opening_exists = (
        exists()
        .where(
            ev_open_alias.asset_id == InventoryAsset.id,
            ev_open_alias.event_type.in_(("create", "bulk", "legacy_opening")),
        )
        .correlate(InventoryAsset)
    )
    legacy_filters = [~opening_exists]
    if category_id and category_id != "all":
        legacy_filters.append(InventoryAsset.category_id == category_id)
    if ubicacion and ubicacion != "all":
        legacy_filters.append(InventoryAsset.location == ubicacion)

    ym_asset = _year_month_expr(db, InventoryAsset.created_at)
    legacy_rows = db.execute(
        select(
            ym_asset,
            func.count(),
            func.coalesce(func.sum(case((InventoryAsset.status != "Venta", 1), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryAsset.status == "Disponible", 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((InventoryAsset.status != "Venta", InventoryAsset.price), else_=0)),
                0,
            ),
        )
        .where(*legacy_filters)
        .group_by(ym_asset)
    ).all()

    untracked_legacy_count = 0
    untracked_legacy_value = Decimal("0.00")
    if legacy_rows:
        # Descuenta cualquier ajuste ya registrado sobre esos activos sin evento de apertura.
        prior_adj_by_ym: dict[tuple[int, int], tuple[Decimal, int, int]] = {}
        adj_stmt = (
            select(
                ym_asset,
                func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0),
                func.coalesce(func.sum(InventoryValuationEvent.delta_count), 0),
                func.coalesce(func.sum(InventoryValuationEvent.delta_available), 0),
            )
            .join(InventoryAsset, InventoryAsset.id == InventoryValuationEvent.asset_id)
            .where(*legacy_filters)
            .group_by(ym_asset)
        )
        for ym_str, adj_v, adj_c, adj_a in db.execute(adj_stmt).all():
            ym = _parse_ym(ym_str)
            if ym is not None:
                prior_adj_by_ym[ym] = (Decimal(str(adj_v or 0)), int(adj_c or 0), int(adj_a or 0))

        for ym_str, row_cnt, active_cnt, avail_cnt, active_val in legacy_rows:
            untracked_legacy_count += int(row_cnt or 0)
            ym = _parse_ym(ym_str)
            if ym is None:
                continue
            adj_v, adj_c, adj_a = prior_adj_by_ym.get(ym, (Decimal("0.00"), 0, 0))
            open_val = Decimal(str(active_val or 0)) - adj_v
            open_cnt = int(active_cnt or 0) - adj_c
            open_avail = int(avail_cnt or 0) - adj_a
            untracked_legacy_value += open_val
            entry = month_evs.setdefault(
                ym,
                {
                    "added": 0,
                    "val_delta": Decimal("0.00"),
                    "reconciled_val_delta": Decimal("0.00"),
                    "cnt_delta": 0,
                    "avail_delta": 0,
                    "reconciled_legacy": False,
                },
            )
            entry["val_delta"] += open_val
            entry["reconciled_val_delta"] += open_val
            entry["cnt_delta"] += open_cnt
            entry["avail_delta"] += open_avail
            entry["reconciled_legacy"] = True

    legacy_opening_stmt = select(
        func.count(func.distinct(InventoryValuationEvent.asset_id)),
        func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0),
    ).where(InventoryValuationEvent.event_type == "legacy_opening")
    if ev_filters:
        legacy_opening_stmt = legacy_opening_stmt.where(*ev_filters)
    opened_cnt, opened_val = db.execute(legacy_opening_stmt).one()
    legacy_reconciled_assets = untracked_legacy_count + int(opened_cnt or 0)
    legacy_reconciled_value = untracked_legacy_value + Decimal(str(opened_val or 0))

    all_yms = sorted(set(month_movs.keys()) | set(month_evs.keys()))
    cumulative_val = Decimal("0.00")
    cumulative_reconciled_val = Decimal("0.00")
    cumulative_cnt = 0
    cumulative_avail = 0
    seen_val_history = False
    evolution_full: list[dict] = []
    for year, month in all_yms:
        ev_info = month_evs.get((year, month))
        month_has_reconciled = False
        if ev_info is not None:
            seen_val_history = True
            cumulative_val += ev_info["val_delta"]
            cumulative_reconciled_val += ev_info["reconciled_val_delta"]
            cumulative_cnt += ev_info["cnt_delta"]
            cumulative_avail += ev_info["avail_delta"]
            month_has_reconciled = bool(ev_info["reconciled_legacy"])
        total_pen = max(Decimal("0.00"), cumulative_val)
        reconciled_pen = (
            min(total_pen, max(Decimal("0.00"), cumulative_reconciled_val))
            if seen_val_history
            else Decimal("0.00")
        )
        verified_pen = max(Decimal("0.00"), total_pen - reconciled_pen)
        point_reconciled = bool(seen_val_history and (month_has_reconciled or reconciled_pen > 0))
        evolution_full.append(
            {
                "year": year,
                "month_num": month,
                "month": f"{MONTH_ABBR_ES[month]} {year}",
                "movements": month_movs.get((year, month), 0),
                "assets_added": ev_info["added"] if ev_info else 0,
                "availability_pct": (
                    round((max(0, cumulative_avail) / cumulative_cnt) * 100)
                    if seen_val_history and cumulative_cnt > 0
                    else None
                ),
                "cumulative_value_pen": (
                    round(float(total_pen), 2)
                    if seen_val_history
                    else None
                ),
                "verified_value_pen": (
                    round(float(verified_pen), 2)
                    if seen_val_history
                    else None
                ),
                "reconciled_value_pen": (
                    round(float(reconciled_pen), 2)
                    if seen_val_history
                    else None
                ),
                "valuation_source": (
                    ("reconciled" if point_reconciled else "verified")
                    if seen_val_history
                    else None
                ),
                "reconciled_legacy": point_reconciled,
            }
        )

    return {
        "evolution_full": evolution_full,
        "history_complete": legacy_reconciled_assets == 0,
        "legacy_reconciled_assets": legacy_reconciled_assets,
        "legacy_reconciled_value_pen": round(float(legacy_reconciled_value), 2),
        "history_notice": (
            f"Incluye conciliación inicial de {legacy_reconciled_assets} activo(s) legado(s) sin evento de apertura; "
            "las variaciones anteriores a la adopción del libro mayor no son reconstruibles."
            if legacy_reconciled_assets > 0
            else None
        ),
    }


def warehouse_out(wh: InventoryWarehouse, counts: dict[str, int] | None = None) -> WarehouseOut:
    counts = counts or {}
    return WarehouseOut(
        id=wh.id,
        codigo=wh.code,
        nombre=wh.name,
        ubicacionClave=wh.location_key,
        direccion=wh.address,
        responsable=wh.manager,
        capacidad=wh.capacity,
        estado=wh.status,
        region=wh.region,
        total=counts.get("total", 0),
        disponibles=counts.get("disponibles", 0),
        alquiler=counts.get("alquiler", 0),
        mantenimiento=counts.get("mantenimiento", 0),
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(_: AdminUser = Depends(require_module("dashboard")), db: Session = Depends(get_db)) -> DashboardOut:
    warehouses = ensure_default_warehouses(db)
    by_status = {
        name: count
        for name, count in db.execute(
            select(InventoryAsset.status, func.count()).group_by(InventoryAsset.status)
        ).all()
        if name != "Venta"
    }
    location_status_rows = db.execute(
        select(InventoryAsset.location, InventoryAsset.status, func.count())
        .group_by(InventoryAsset.location, InventoryAsset.status)
    ).all()
    ordered_locations = list(
        dict.fromkeys([wh.location_key for wh in warehouses] + ["Taller", "Alquilado"])
    )
    inventory_locations = {
        location: {
            "ubicacion": location,
            "total": 0,
            "disponibles": 0,
            "alquiler": 0,
            "mantenimiento": 0,
            "categorias": {},
        }
        for location in ordered_locations
    }
    for location, status, count in location_status_rows:
        if status == "Venta":
            continue
        location_name = location or (warehouses[0].location_key if warehouses else "Almacén 1")
        summary = inventory_locations.setdefault(
            location_name,
            {
                "ubicacion": location_name,
                "total": 0,
                "disponibles": 0,
                "alquiler": 0,
                "mantenimiento": 0,
                "categorias": {},
            },
        )
        summary["total"] += count
        if status == "Disponible":
            summary["disponibles"] += count
        elif status == "Alquiler":
            summary["alquiler"] += count
        elif status in TECHNICAL_STATUSES:
            summary["mantenimiento"] += count

    category_rows = db.execute(
        select(InventoryCategory.label, InventoryAsset.status, func.count())
        .join(InventoryCategory)
        .group_by(InventoryCategory.label, InventoryAsset.status)
    ).all()
    category_totals: dict[str, dict[str, int]] = {}
    for category_label, status, count in category_rows:
        if status == "Venta":
            continue
        category = category_totals.setdefault(category_label, {"total": 0, "disponibles": 0})
        category["total"] += count
        if status == "Disponible":
            category["disponibles"] += count
    categories = [
        {"categoria": label, "total": values["total"], "disponibles": values["disponibles"]}
        for label, values in sorted(category_totals.items(), key=lambda item: (-item[1]["total"], item[0].lower()))
    ]

    location_category_rows = db.execute(
        select(InventoryAsset.location, InventoryCategory.label, InventoryAsset.status, func.count())
        .join(InventoryCategory)
        .group_by(InventoryAsset.location, InventoryCategory.label, InventoryAsset.status)
    ).all()
    for location, category_label, status, count in location_category_rows:
        if status == "Venta":
            continue
        location_name = location or (warehouses[0].location_key if warehouses else "Almacén 1")
        location_entry = inventory_locations.setdefault(
            location_name,
            {
                "ubicacion": location_name,
                "total": 0,
                "disponibles": 0,
                "alquiler": 0,
                "mantenimiento": 0,
                "categorias": {},
            },
        )
        location_categories = location_entry["categorias"]
        category = location_categories.setdefault(category_label, {"categoria": category_label, "total": 0, "disponibles": 0})
        category["total"] += count
        if status == "Disponible":
            category["disponibles"] += count
    for summary in inventory_locations.values():
        summary["categorias"] = sorted(
            summary["categorias"].values(),
            key=lambda category: category["categoria"].lower(),
        )

    inventory_value = db.scalar(
        select(func.coalesce(func.sum(InventoryAsset.price), 0)).where(InventoryAsset.status != "Venta")
    ) or 0
    recent = db.scalars(select(AuditLog).order_by(AuditLog.occurred_at.desc()).limit(10)).all()

    total_assets = sum(by_status.values())
    hist = _build_monthly_valuation_history(db)
    monthly_trend = [
        {
            "month": pt["month"],
            "movements": pt["movements"],
            "availabilityPct": pt["availability_pct"],
        }
        for pt in hist["evolution_full"]
        if pt["movements"] > 0
    ][-12:]

    return DashboardOut(
        inventarioTotal=total_assets,
        inventarioPorEstado=by_status,
        inventarioPorUbicacion=list(inventory_locations.values()),
        categorias=categories,
        valorInventario=float(inventory_value),
        movimientosRecientes=[audit_out(item) for item in recent],
        tendenciaMensual=monthly_trend,
    )


@router.get("/almacenes", response_model=list[WarehouseOut])
def list_warehouses(
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    db: Session = Depends(get_db),
) -> list[WarehouseOut]:
    warehouses = ensure_default_warehouses(db)
    rows = db.execute(
        select(InventoryAsset.location, InventoryAsset.status, func.count())
        .where(InventoryAsset.status != "Venta")
        .group_by(InventoryAsset.location, InventoryAsset.status)
    ).all()
    counts_by_loc: dict[str, dict[str, int]] = {}
    for loc, st, cnt in rows:
        bucket = counts_by_loc.setdefault(
            loc, {"total": 0, "disponibles": 0, "alquiler": 0, "mantenimiento": 0}
        )
        bucket["total"] += cnt
        if st == "Disponible":
            bucket["disponibles"] += cnt
        elif st == "Alquiler":
            bucket["alquiler"] += cnt
        elif st in TECHNICAL_STATUSES:
            bucket["mantenimiento"] += cnt
    return [warehouse_out(wh, counts_by_loc.get(wh.location_key)) for wh in warehouses]


@router.post("/almacenes", response_model=WarehouseOut, status_code=201)
def create_warehouse(
    payload: WarehouseIn,
    actor: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, require_admin=True)
    ensure_default_warehouses(db)
    clean_code = payload.codigo.strip().upper()
    clean_name = payload.nombre.strip()
    clean_loc = (payload.ubicacionClave or clean_name).strip()
    wh = InventoryWarehouse(
        code=clean_code,
        name=clean_name,
        location_key=clean_loc,
        address=payload.direccion.strip(),
        manager=payload.responsable.strip(),
        capacity=payload.capacidad,
        status=payload.estado,
        region=payload.region.strip(),
    )
    db.add(wh)
    audit(db, actor, "Configuración", "Creó", clean_code, f"Creó el almacén {clean_name} ({clean_loc}).")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "Ya existe un almacén con ese código, nombre o ubicación")
    db.refresh(wh)
    return warehouse_out(wh)


@router.put("/almacenes/{warehouse_id}", response_model=WarehouseOut)
def update_warehouse(
    warehouse_id: str,
    payload: WarehouseIn,
    actor: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, require_admin=True)
    wh = db.get(InventoryWarehouse, warehouse_id)
    if wh is None:
        raise HTTPException(404, "Almacén no encontrado")
    old_loc = wh.location_key
    new_loc = (payload.ubicacionClave or old_loc).strip()
    wh.code = payload.codigo.strip().upper()
    wh.name = payload.nombre.strip()
    wh.location_key = new_loc
    wh.address = payload.direccion.strip()
    wh.manager = payload.responsable.strip()
    wh.capacity = payload.capacidad
    wh.status = payload.estado
    wh.region = payload.region.strip()
    if new_loc != old_loc:
        db.execute(
            update(InventoryAsset)
            .where(InventoryAsset.location == old_loc)
            .values(location=new_loc, version=InventoryAsset.version + 1)
        )
        db.execute(
            update(InventoryValuationEvent)
            .where(InventoryValuationEvent.location == old_loc)
            .values(location=new_loc)
        )
    audit(db, actor, "Configuración", "Editó", wh.code, f"Actualizó el almacén {wh.name} ({wh.location_key}).")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "Ya existe otro almacén con ese código, nombre o ubicación")
    db.refresh(wh)
    rows = db.execute(
        select(InventoryAsset.status, func.count())
        .where(InventoryAsset.location == wh.location_key, InventoryAsset.status != "Venta")
        .group_by(InventoryAsset.status)
    ).all()
    counts = {"total": 0, "disponibles": 0, "alquiler": 0, "mantenimiento": 0}
    for st, cnt in rows:
        counts["total"] += cnt
        if st == "Disponible":
            counts["disponibles"] += cnt
        elif st == "Alquiler":
            counts["alquiler"] += cnt
        elif st in TECHNICAL_STATUSES:
            counts["mantenimiento"] += cnt
    return warehouse_out(wh, counts)


@router.delete("/almacenes/{warehouse_id}", status_code=204)
def delete_warehouse(
    warehouse_id: str,
    actor: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> None:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, require_admin=True)
    wh = db.get(InventoryWarehouse, warehouse_id)
    if wh is None:
        raise HTTPException(404, "Almacén no encontrado")
    assigned = (
        db.scalar(
            select(func.count())
            .select_from(InventoryAsset)
            .where(InventoryAsset.location == wh.location_key, InventoryAsset.status != "Venta")
        )
        or 0
    )
    if assigned > 0:
        raise HTTPException(
            409,
            f"No se puede eliminar {wh.name}: todavía contiene {assigned} productos asignados.",
        )
    audit(db, actor, "Configuración", "Eliminó", wh.code, f"Eliminó el almacén {wh.name}.")
    db.delete(wh)
    db.commit()


@router.get("/usuarios", response_model=list[AdminUserOut])
def list_users(_: AdminUser = Depends(require_super_admin), db: Session = Depends(get_db)) -> list[AdminUserOut]:
    return [user_out(item) for item in db.scalars(select(AdminUser).order_by(AdminUser.full_name)).all()]


@router.post("/usuarios", response_model=AdminUserOut, status_code=201)
def create_user(payload: AdminUserCreate, actor: AdminUser = Depends(require_super_admin), db: Session = Depends(get_db)) -> AdminUserOut:
    from backend.app.core.tenancy import tenant
    if payload.superAdmin and tenant.get() != "legacy":
        raise HTTPException(403, "Solo el propietario puede crear propietarios")
    if payload.rol != "Administrador" and "configuracion" in payload.modulos:
        raise HTTPException(
            422,
            "Solo el rol Administrador puede acceder a configuración y usuarios",
        )
    # Hash password before acquiring write lock or checking out a DB connection.
    password_hash = hash_password(payload.password)
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, require_admin=True)
    modules = sorted(ADMIN_MODULES) if payload.superAdmin else payload.modulos
    item = AdminUser(
        full_name=payload.nombre,
        email=payload.email.lower(),
        username=payload.usuario,
        password_hash=password_hash,
        role=payload.rol,
        phone=payload.telefono,
        is_active=payload.activo,
        is_super_admin=payload.superAdmin,
        modules=modules,
    )
    db.add(item)
    audit(db, actor, "Configuración", "Creó", payload.usuario, f"Creó la cuenta administrativa {payload.usuario}.")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "El correo o usuario ya está registrado")
    db.refresh(item)
    return user_out(item)


@router.patch("/usuarios/{user_id}", response_model=AdminUserOut)
def update_user(user_id: str, payload: AdminUserUpdate, actor: AdminUser = Depends(require_super_admin), db: Session = Depends(get_db)) -> AdminUserOut:
    changes = payload.model_dump(exclude_unset=True)
    # Hash replacement password before opening DB transaction or write lock.
    new_password_hash = hash_password(changes["password"]) if "password" in changes else None
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, require_admin=True)
    item = db.get(AdminUser, user_id)
    if item is None:
        raise HTTPException(404, "Usuario no encontrado")
    if item.role == "Administrador" and (changes.get("activo") is False or ("rol" in changes and changes["rol"] != "Administrador")):
        remaining = db.scalar(select(func.count()).select_from(AdminUser).where(AdminUser.role == "Administrador", AdminUser.is_active.is_(True), AdminUser.id != item.id)) or 0
        if not remaining:
            raise HTTPException(409, "Debe quedar un administrador activo")
    if changes.get("activo") is False:
        if item.id == actor.id:
            raise HTTPException(400, "No puedes desactivar tu propia cuenta")
        if item.is_super_admin:
            remaining_superadmins = db.scalar(
                select(func.count())
                .select_from(AdminUser)
                .where(
                    AdminUser.is_super_admin.is_(True),
                    AdminUser.is_active.is_(True),
                    AdminUser.id != item.id,
                )
            ) or 0
            if remaining_superadmins == 0:
                raise HTTPException(400, "Debe quedar al menos un superadministrador activo")
    before = (item.email, item.username, item.password_hash, item.role, item.modules, item.is_active)
    if "nombre" in changes: item.full_name = changes["nombre"]
    if "email" in changes: item.email = changes["email"].lower()
    if "usuario" in changes: item.username = changes["usuario"]
    if new_password_hash is not None: item.password_hash = new_password_hash
    if "rol" in changes: item.role = changes["rol"]
    if "telefono" in changes: item.phone = changes["telefono"]
    if "activo" in changes: item.is_active = changes["activo"]
    if item.is_super_admin:
        item.modules = sorted(ADMIN_MODULES)
    elif "modulos" in changes:
        if item.role != "Administrador" and "configuracion" in changes["modulos"]:
            raise HTTPException(
                422,
                "Solo el rol Administrador puede acceder a configuración y usuarios",
            )
        item.modules = changes["modulos"]
    elif item.role != "Administrador" and "configuracion" in item.modules:
        item.modules = [m for m in item.modules if m != "configuracion"]
    if before != (item.email, item.username, item.password_hash, item.role, item.modules, item.is_active):
        item.token_version += 1
    audit(db, actor, "Configuración", "Editó", item.username, f"Actualizó la cuenta {item.username}.")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "El correo o usuario ya está registrado")
    db.refresh(item)
    return user_out(item)


@router.delete("/usuarios/{user_id}", status_code=204)
def delete_user(user_id: str, actor: AdminUser = Depends(require_super_admin), db: Session = Depends(get_db)) -> None:
    item = db.get(AdminUser, user_id)
    if item is None:
        raise HTTPException(404, "Usuario no encontrado")
    if item.id == actor.id:
        raise HTTPException(400, "No puedes eliminar tu propia cuenta")
    if item.role == "Administrador":
        remaining = db.scalar(select(func.count()).select_from(AdminUser).where(AdminUser.role == "Administrador", AdminUser.is_active.is_(True), AdminUser.id != item.id)) or 0
        if not remaining:
            raise HTTPException(409, "Debe quedar un administrador activo")
    if item.is_super_admin:
        total_superadmins = db.scalar(
            select(func.count()).select_from(AdminUser).where(AdminUser.is_super_admin.is_(True))
        ) or 0
        if total_superadmins <= 1:
            raise HTTPException(400, "No se puede eliminar el último superadministrador")

    db.execute(update(AuditLog).where(AuditLog.user_id == item.id).values(user_id=None))
    audit(db, actor, "Configuración", "Eliminó", item.username, f"Eliminó la cuenta {item.username}.")
    db.delete(item)
    db.commit()


@router.get("/inventario/categorias", response_model=list[CategoryOut])
def categories(
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    return [category_out(item) for item in db.scalars(select(InventoryCategory).order_by(InventoryCategory.code)).all()]


@router.post("/inventario/categorias", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryIn, actor: AdminUser = Depends(require_inventory_write), db: Session = Depends(get_db)) -> CategoryOut:
    item = InventoryCategory(
        id=payload.id,
        label=payload.label,
        code=payload.codigo,
        icon_name=payload.iconName,
        base_fields=payload.camposBase,
        custom_fields=[field.model_dump() for field in payload.camposPersonalizados],
    )
    db.add(item)
    audit(db, actor, "Inventario", "Agregó", payload.id, f"Agregó la categoría {payload.label}.")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "El id, nombre o código de categoría ya existe")
    return category_out(item)


@router.delete("/inventario/categorias/{category_id}", status_code=204)
def delete_category(
    category_id: str,
    actor: AdminUser = Depends(require_inventory_write),
    db: Session = Depends(get_db),
) -> None:
    item = db.get(InventoryCategory, category_id)
    if item is None:
        raise HTTPException(404, "Categoría no encontrada")
    if db.scalar(select(func.count()).select_from(InventoryAsset).where(InventoryAsset.category_id == category_id)):
        raise HTTPException(409, "La categoría tiene activos registrados")
    audit(db, actor, "Inventario", "Eliminó", item.id, f"Eliminó la categoría {item.label}.")
    db.delete(item)
    db.commit()


def inventory_state_out(item: InventoryState) -> InventoryStateOut:
    return InventoryStateOut(nombre=item.name, inmutable=item.is_immutable, orden=item.sort_order)


@router.get("/inventario/estados", response_model=list[InventoryStateOut])
def inventory_states(
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    db: Session = Depends(get_db),
) -> list[InventoryStateOut]:
    rows = db.scalars(
        select(InventoryState)
        .where(InventoryState.name != "Taller")
        .order_by(InventoryState.sort_order, InventoryState.name)
    ).all()
    return [inventory_state_out(item) for item in rows]


@router.post("/inventario/estados", response_model=InventoryStateOut, status_code=201)
def create_inventory_state(
    payload: InventoryStateIn,
    actor: AdminUser = Depends(require_inventory_write),
    db: Session = Depends(get_db),
) -> InventoryStateOut:
    if payload.nombre.casefold() == "taller":
        raise HTTPException(422, "Taller es una ubicación, no un estado de inventario")
    if db.get(InventoryState, payload.nombre) is not None:
        raise HTTPException(409, "Ese estado ya existe")
    order = db.scalar(select(func.max(InventoryState.sort_order))) or 0
    item = InventoryState(name=payload.nombre, sort_order=order + 1)
    db.add(item)
    audit(db, actor, "Inventario", "Agregó", payload.nombre, f"Agregó el estado {payload.nombre}.")
    db.commit()
    db.refresh(item)
    return inventory_state_out(item)


@router.patch("/inventario/estados/{state_name}", response_model=InventoryStateOut)
def update_inventory_state(
    state_name: str,
    payload: InventoryStateUpdate,
    actor: AdminUser = Depends(require_inventory_write),
    db: Session = Depends(get_db),
) -> InventoryStateOut:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
    item = db.get(InventoryState, state_name)
    if item is None:
        raise HTTPException(404, "Estado no encontrado")
    if item.is_immutable:
        raise HTTPException(409, "El estado es inmutable")
    if payload.nombre.casefold() == "taller":
        raise HTTPException(422, "Taller es una ubicación, no un estado de inventario")
    if payload.nombre != state_name and db.get(InventoryState, payload.nombre) is not None:
        raise HTTPException(409, "Ese estado ya existe")
    replacement = InventoryState(
        name=payload.nombre,
        is_immutable=False,
        sort_order=item.sort_order,
        created_at=item.created_at,
    )
    db.add(replacement)
    db.flush()
    db.execute(
        update(InventoryAsset)
        .where(InventoryAsset.status == state_name)
        .values(status=payload.nombre, version=InventoryAsset.version + 1)
    )
    db.delete(item)
    audit(db, actor, "Inventario", "Editó", state_name, f"Renombró el estado {state_name} a {payload.nombre}.")
    db.commit()
    return inventory_state_out(replacement)


@router.delete("/inventario/estados/{state_name}", status_code=204)
def delete_inventory_state(
    state_name: str,
    actor: AdminUser = Depends(require_inventory_write),
    db: Session = Depends(get_db),
) -> None:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
    item = db.get(InventoryState, state_name)
    if item is None:
        raise HTTPException(404, "Estado no encontrado")
    if item.is_immutable:
        raise HTTPException(409, "El estado es inmutable")
    if db.scalar(select(func.count()).select_from(InventoryAsset).where(InventoryAsset.status == state_name)):
        raise HTTPException(409, "El estado está en uso")
    audit(db, actor, "Inventario", "Eliminó", state_name, f"Eliminó el estado {state_name}.")
    db.delete(item)
    db.commit()


TALLER_STATUSES = (
    "Taller",
    "Mantenimiento",
    "Diagnóstico",
    "Reparación",
    "Reemplazo requerido",
    "Reservado para reemplazo",
    "Revisar",
)


def apply_inventory_status_filters(query, estado: str | None, filtro: str | None):
    """Aplica filtros de estado sobre la consulta completa, antes de paginar."""
    if estado:
        query = query.where(InventoryAsset.status == estado)
    if filtro == "disponibles":
        query = query.where(InventoryAsset.status == "Disponible")
    elif filtro == "alquiler":
        query = query.where(func.lower(InventoryAsset.status).like("%alquiler%"))
    elif filtro == "oficina":
        query = query.where(or_(
            InventoryAsset.location.in_(("Almacén 1", "Almacén 2", "Almacén 3")),
            func.lower(InventoryAsset.status).like("%oficina%"),
            func.lower(InventoryAsset.status).like("%almacén%"),
            func.lower(InventoryAsset.status).like("%almacen%"),
        ))
    elif filtro in ("taller", "mantenimiento"):
        query = query.where(or_(
            InventoryAsset.location == "Taller",
            InventoryAsset.status.in_(TALLER_STATUSES),
        ))
    return query


@router.get("/inventario", response_model=PaginatedInventoryOut)
def inventory(
    category_id: str | None = None,
    estado: str | None = None,
    filtro: str | None = Query(
        default=None, pattern="^(disponibles|alquiler|oficina|taller|mantenimiento)$"
    ),
    ubicacion: str | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    db: Session = Depends(get_db),
) -> PaginatedInventoryOut:
    query = select(InventoryAsset).join(InventoryCategory)
    if category_id: query = query.where(InventoryAsset.category_id == category_id)
    query = apply_inventory_status_filters(query, estado, filtro)
    if ubicacion: query = query.where(InventoryAsset.location == ubicacion)
    if search:
        term = f"%{search}%"
        query = query.where(
            InventoryAsset.sku.like(term)
            | InventoryAsset.serial_number.like(term)
            | InventoryAsset.description.like(term)
            | InventoryAsset.brand.like(term)
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(InventoryAsset.sku).offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedInventoryOut(
        items=[inventory_out(item) for item in rows],
        total=total,
        page=page,
        pageSize=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/inventario/resumen-ubicaciones", response_model=list[InventoryLocationCountOut])
def inventory_location_counts(
    category_id: str | None = None,
    estado: str | None = None,
    filtro: str | None = Query(
        default=None, pattern="^(disponibles|alquiler|oficina|taller|mantenimiento)$"
    ),
    _: AdminUser = Depends(require_any_module("dashboard", "inventario")),
    db: Session = Depends(get_db),
) -> list[InventoryLocationCountOut]:
    """Totales por ubicación de todo el inventario, independientes de la paginación."""
    query = select(InventoryAsset.location, InventoryAsset.status, func.count())
    if category_id:
        query = query.where(InventoryAsset.category_id == category_id)
    query = apply_inventory_status_filters(query, estado, filtro)
    query = query.group_by(InventoryAsset.location, InventoryAsset.status)
    counts: dict[str, dict[str, int]] = {}
    for location, status, total in db.execute(query).all():
        summary = counts.setdefault(location, {"total": 0, "disponibles": 0})
        summary["total"] += total
        if status == "Disponible":
            summary["disponibles"] += total
    return [
        InventoryLocationCountOut(ubicacion=location, total=values["total"], disponibles=values["disponibles"])
        for location, values in sorted(counts.items())
    ]


@router.get("/inventario/por-qr", response_model=InventoryOut)
def inventory_by_qr(
    codigo: str = Query(min_length=1, max_length=160),
    _: AdminUser = Depends(require_any_module("dashboard", "inventario")),
    db: Session = Depends(get_db),
) -> InventoryOut:
    normalized = codigo.strip()
    item = db.scalar(select(InventoryAsset).join(InventoryCategory).where(InventoryAsset.qr == normalized))
    if item is None:
        raise HTTPException(404, "No existe un producto asociado a este código QR")
    return inventory_out(item)


def _read_upload_sync(upload: UploadFile, max_bytes: int, too_large_message: str) -> bytes:
    """Lee archivos subidos desde rutas síncronas en worker thread sin bloquear el event loop."""
    buf = bytearray()
    try:
        while chunk := upload.file.read(1024 * 1024):
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise HTTPException(413, too_large_message)
        return bytes(buf)
    finally:
        upload.file.close()


@router.post("/inventario/fotos", status_code=201)
def upload_inventory_photo(
    file: UploadFile = File(...),
    _: AdminUser = Depends(require_inventory_write),
) -> dict[str, str]:
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/avif": ".avif"}
    content_type = file.content_type or ""
    extension = allowed.get(content_type)
    if extension is None:
        raise HTTPException(415, "Formato de foto no permitido")
    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    from backend.app.core.tenancy import tenant
    directory = Path(settings.upload_directory) / (tenant.get() if tenant.get() != "legacy" else "") / "inventory"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{uuid4().hex}{extension}"
    total = 0
    try:
        with path.open("wb") as destination:
            while chunk := file.file.read(1024 * 1024):
                total += len(chunk)
                if total > limit:
                    raise HTTPException(413, f"La foto supera el límite de {settings.max_upload_mb} MB")
                destination.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()
    return {"url": f"{settings.public_upload_url.rstrip('/')}/inventory/{path.name}"}


def remove_unreferenced_inventory_photo(db: Session, url: str) -> bool:
    """Elimina un archivo de foto solo si ningún producto activo o vendido lo referencia."""
    marker = "/inventory/"
    if not url or marker not in url:
        return False
    filename = Path(url.split("?", 1)[0]).name
    if not filename or filename in (".", "..") or "/" in filename or "\\" in filename:
        return False
    referenced = db.scalar(
        select(InventoryAsset.id)
        .where(
            or_(
                InventoryAsset.photo_url == url,
                InventoryAsset.photo_url.like(f"%/inventory/{filename}"),
            )
        )
        .limit(1)
    )
    if referenced is not None:
        return False
    from backend.app.core.tenancy import tenant

    inv_dir = (
        Path(get_settings().upload_directory)
        / (tenant.get() if tenant.get() != "legacy" else "")
        / "inventory"
    ).resolve()
    target = (inv_dir / filename).resolve()
    if not target.is_relative_to(inv_dir):
        return False
    if target.is_file():
        target.unlink(missing_ok=True)
        return True
    return False


def _validate_inventory_photo_url(raw_url: str) -> str:
    """Verifica que una foto local exista y pertenezca al directorio de la empresa actual."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    parsed_path = urlparse(cleaned).path or cleaned
    settings = get_settings()
    public_prefix = settings.public_upload_url.rstrip("/")
    is_local_upload = (
        "/inventory/" in parsed_path
        or parsed_path.startswith(public_prefix + "/")
        or parsed_path.startswith("/uploads/")
    )
    if not is_local_upload:
        if parsed_path.startswith("/"):
            raise HTTPException(422, "Ruta de fotografía inválida.")
        return cleaned

    marker = "/inventory/"
    if marker not in parsed_path:
        raise HTTPException(409, "La fotografía asociada no es válida o ya no existe.")
    filename = parsed_path.split(marker, 1)[1]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", filename) or filename in (".", ".."):
        raise HTTPException(422, "Nombre de archivo de fotografía inválido.")

    from backend.app.core.tenancy import tenant

    inv_dir = (
        Path(settings.upload_directory)
        / (tenant.get() if tenant.get() != "legacy" else "")
        / "inventory"
    ).resolve()
    target = (inv_dir / filename).resolve()
    if not target.is_relative_to(inv_dir) or not target.is_file():
        raise HTTPException(
            409,
            "La fotografía asociada ya no existe o pertenece a otra empresa. Sube una imagen nueva o recarga el producto.",
        )
    return f"{public_prefix}/inventory/{filename}"


@router.delete("/inventario/fotos")
def delete_unreferenced_inventory_photo(
    url: str = Query(..., min_length=1),
    _: AdminUser = Depends(require_inventory_write),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    deleted = remove_unreferenced_inventory_photo(db, url)
    db.commit()
    return {"deleted": deleted}


_CATEGORY_SKU_PREFIXES = {
    "laptops": "LAP",
    "computadoras": "PC",
    "monitores": "MON",
    "tablets": "TAB",
    "televisores": "TV",
    "impresoras": "IMP",
    "proyectores": "PRO",
}


def _category_sku_prefix(category: InventoryCategory) -> str:
    if category.id in _CATEGORY_SKU_PREFIXES:
        return _CATEGORY_SKU_PREFIXES[category.id]
    raw = unicodedata.normalize("NFKD", category.label)
    letters = "".join(
        ch for ch in raw if not unicodedata.combining(ch) and ch.isascii() and ch.isalnum()
    ).upper()[:3]
    return letters or f"C{category.code}"


def _next_sku_and_qr(db: Session, category: InventoryCategory) -> tuple[str, str]:
    prefix = _category_sku_prefix(category)
    sku_pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    qr_pattern = re.compile(rf"^QR-{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    sku_rows = db.scalars(
        select(InventoryAsset.sku).where(InventoryAsset.sku.like(f"{prefix}-%"))
    ).all()
    qr_rows = db.scalars(
        select(InventoryAsset.qr).where(InventoryAsset.qr.like(f"QR-{prefix}-%"))
    ).all()
    max_num = 0
    used_skus: set[str] = set()
    used_qrs: set[str] = set()
    for sku_val in sku_rows:
        if sku_val:
            su = sku_val.strip().upper()
            used_skus.add(su)
            m = sku_pattern.match(su)
            if m:
                max_num = max(max_num, int(m.group(1)))
    for qr_val in qr_rows:
        if qr_val:
            qu = qr_val.strip().upper()
            used_qrs.add(qu)
            mq = qr_pattern.match(qu)
            if mq:
                max_num = max(max_num, int(mq.group(1)))
    seq = max_num + 1
    while True:
        candidate_sku = f"{prefix}-{seq:04d}"
        candidate_qr = f"QR-{candidate_sku}"
        if candidate_sku.upper() not in used_skus and candidate_qr.upper() not in used_qrs:
            return candidate_sku, candidate_qr
        seq += 1


def _valuation_metrics(price: Decimal | float | None, status_name: str) -> tuple[Decimal, int, int]:
    active_val = Decimal(str(price or 0)) if status_name != "Venta" else Decimal("0.00")
    active_cnt = 1 if status_name != "Venta" else 0
    avail_cnt = 1 if status_name == "Disponible" else 0
    return active_val, active_cnt, avail_cnt


def _record_valuation_event(
    db: Session,
    *,
    asset_id: str,
    category_id: str,
    location: str,
    event_type: str,
    delta_value: Decimal,
    delta_count: int,
    delta_available: int,
    occurred_at: datetime | None = None,
) -> None:
    if delta_value == 0 and delta_count == 0 and delta_available == 0:
        return
    db.add(
        InventoryValuationEvent(
            occurred_at=occurred_at or utcnow(),
            asset_id=asset_id,
            category_id=category_id,
            location=location or "",
            event_type=event_type,
            delta_value=delta_value,
            delta_count=delta_count,
            delta_available=delta_available,
        )
    )


def _ensure_legacy_opening_event(db: Session, item: InventoryAsset) -> None:
    """Registra una sola vez la apertura de activos legados sin evento inicial."""
    existing_open = db.scalar(
        select(InventoryValuationEvent.id)
        .where(
            InventoryValuationEvent.asset_id == item.id,
            InventoryValuationEvent.event_type.in_(("create", "bulk", "legacy_opening")),
        )
        .limit(1)
    )
    if existing_open is not None:
        return
    old_val, old_cnt, old_avail = _valuation_metrics(item.price, item.status)
    prior_adj = db.execute(
        select(
            func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0),
            func.coalesce(func.sum(InventoryValuationEvent.delta_count), 0),
            func.coalesce(func.sum(InventoryValuationEvent.delta_available), 0),
        ).where(InventoryValuationEvent.asset_id == item.id)
    ).one()
    open_val = old_val - Decimal(str(prior_adj[0] or 0))
    open_cnt = old_cnt - int(prior_adj[1] or 0)
    open_avail = old_avail - int(prior_adj[2] or 0)
    if open_val == 0 and open_cnt == 0 and open_avail == 0:
        return
    db.add(
        InventoryValuationEvent(
            occurred_at=item.created_at or utcnow(),
            asset_id=item.id,
            category_id=item.category_id,
            location=item.location or "",
            event_type="legacy_opening",
            delta_value=open_val,
            delta_count=open_cnt,
            delta_available=open_avail,
        )
    )


def apply_inventory(
    item: InventoryAsset,
    payload: InventoryIn,
    *,
    sku: str | None = None,
    qr: str | None = None,
    photo_url: str | None = None,
) -> None:
    item.category_id = payload.categoriaId
    item.sku = (sku if sku is not None else payload.sku).strip()
    item.qr = (qr if qr is not None else payload.qr).strip()
    item.photo_url = payload.foto if photo_url is None else photo_url
    item.item = payload.item
    item.brand = payload.marca
    item.description = payload.descripcion
    item.serial_number = payload.numeroSerial.strip() or None
    item.processor = payload.procesador
    item.ghz = payload.ghz
    item.generation = payload.generacion
    item.screen = payload.pantalla
    item.ram = payload.memoriaRam
    item.storage = payload.memoriaInterna
    item.storage_type = payload.tipoMemoriaInterna
    item.model = payload.modelo
    item.purchase_date = payload.fechaCompra
    item.purchase_document = payload.facturaGuiaCompra
    item.price = payload.precio
    rentable = payload.alquiler
    if isinstance(rentable, str):
        rentable = rentable.strip().lower() in {"sí", "si", "true", "1", "yes"}
    item.supplier = payload.proveedor
    item.rentable = rentable
    item.location = payload.ubicacion
    item.status = payload.estado
    item.notes = payload.observaciones
    item.custom_specs = payload.especificacionesPersonalizadas


@router.get("/inventario/siguiente-identificador")
def next_inventory_identifier(
    categoria_id: str = Query(..., min_length=1),
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    category = db.get(InventoryCategory, categoria_id)
    if category is None:
        raise HTTPException(422, "Categoría inexistente")
    sku, qr = _next_sku_and_qr(db, category)
    return {"sku": sku, "qr": qr, "prefix": _category_sku_prefix(category)}


@router.post("/inventario", response_model=InventoryOut, status_code=201)
def create_inventory(payload: InventoryIn, actor: AdminUser = Depends(require_inventory_write), db: Session = Depends(get_db)) -> InventoryOut:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
    category = db.get(InventoryCategory, payload.categoriaId)
    if category is None:
        raise HTTPException(422, "Categoría inexistente")
    if payload.estado and db.get(InventoryState, payload.estado) is None:
        raise HTTPException(422, "Estado de inventario inexistente")

    validated_photo = _validate_inventory_photo_url(payload.foto)
    clean_serial = payload.numeroSerial.strip() or None
    if clean_serial and db.scalar(select(InventoryAsset.id).where(InventoryAsset.serial_number == clean_serial)):
        raise HTTPException(409, "El número serial ya está registrado")

    auto_assign = payload.autoGenerarIdentificadores or not payload.sku.strip() or not payload.qr.strip()
    if auto_assign:
        item = InventoryAsset()
        for attempt in range(12):
            acquire_tenant_write_lock(db, refresh_snapshot=True)
            actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
            next_sku, next_qr = _next_sku_and_qr(db, category)
            item = InventoryAsset(id=new_id(), version=1)
            apply_inventory(item, payload, sku=next_sku, qr=next_qr, photo_url=validated_photo)
            db.add(item)
            val, cnt, avail = _valuation_metrics(item.price, item.status)
            _record_valuation_event(
                db,
                asset_id=item.id,
                category_id=item.category_id,
                location=item.location,
                event_type="create",
                delta_value=val,
                delta_count=cnt,
                delta_available=avail,
            )
            audit(db, actor, "Inventario", "Agregó", item.sku, f"Agregó el producto {item.sku} · {item.description}.")
            try:
                db.commit()
                break
            except IntegrityError:
                db.rollback()
                if clean_serial and db.scalar(select(InventoryAsset.id).where(InventoryAsset.serial_number == clean_serial)):
                    raise HTTPException(409, "El número serial ya está registrado")
                if attempt == 11:
                    raise HTTPException(409, "No se pudo asignar un SKU y código QR único tras múltiples intentos")
        db.refresh(item)
        return inventory_out(item)

    explicit_sku = payload.sku.strip()
    explicit_qr = payload.qr.strip()
    item = InventoryAsset(id=new_id(), version=1)
    apply_inventory(item, payload, sku=explicit_sku, qr=explicit_qr, photo_url=validated_photo)
    db.add(item)
    val, cnt, avail = _valuation_metrics(item.price, item.status)
    _record_valuation_event(
        db,
        asset_id=item.id,
        category_id=item.category_id,
        location=item.location,
        event_type="create",
        delta_value=val,
        delta_count=cnt,
        delta_available=avail,
    )
    audit(db, actor, "Inventario", "Agregó", explicit_sku, f"Agregó el producto {explicit_sku} · {payload.descripcion}.")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "El SKU, QR o número serial ya está registrado")
    db.refresh(item)
    return inventory_out(item)


@router.put("/inventario/{item_id}", response_model=InventoryOut)
def update_inventory(item_id: str, payload: InventoryUpdate, actor: AdminUser = Depends(require_inventory_write), db: Session = Depends(get_db)) -> InventoryOut:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
    item = db.get(InventoryAsset, item_id)
    if item is None:
        raise HTTPException(404, "Activo no encontrado")
    if item.status == "Venta":
        raise HTTPException(409, "El producto fue vendido y ya no pertenece al inventario; no se puede editar")
    current_version = item.version or 1
    if payload.version != current_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este producto fue modificado por otro usuario mientras lo editabas. Recarga los datos antes de guardar para no perder cambios ni fotografías.",
        )
    if db.get(InventoryCategory, payload.categoriaId) is None:
        raise HTTPException(422, "Categoría inexistente")
    if payload.estado and db.get(InventoryState, payload.estado) is None:
        raise HTTPException(422, "Estado de inventario inexistente")
    if not payload.sku.strip() or not payload.qr.strip():
        raise HTTPException(422, "El SKU y código QR no pueden estar vacíos")

    validated_photo = _validate_inventory_photo_url(payload.foto)
    _ensure_legacy_opening_event(db, item)
    old_photo = item.photo_url
    old_cat = item.category_id
    old_loc = item.location
    old_val, old_cnt, old_avail = _valuation_metrics(item.price, item.status)

    apply_inventory(item, payload, photo_url=validated_photo)
    item.version = current_version + 1
    new_val, new_cnt, new_avail = _valuation_metrics(item.price, item.status)
    if (old_cat, old_loc) != (item.category_id, item.location):
        _record_valuation_event(
            db,
            asset_id=item.id,
            category_id=old_cat,
            location=old_loc,
            event_type="adjust",
            delta_value=-old_val,
            delta_count=-old_cnt,
            delta_available=-old_avail,
        )
        _record_valuation_event(
            db,
            asset_id=item.id,
            category_id=item.category_id,
            location=item.location,
            event_type="adjust",
            delta_value=new_val,
            delta_count=new_cnt,
            delta_available=new_avail,
        )
    else:
        _record_valuation_event(
            db,
            asset_id=item.id,
            category_id=item.category_id,
            location=item.location,
            event_type="adjust",
            delta_value=new_val - old_val,
            delta_count=new_cnt - old_cnt,
            delta_available=new_avail - old_avail,
        )

    audit(db, actor, "Inventario", "Modificó", item.sku, f"Modificó el producto {item.sku}.")
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "El SKU, QR o número serial ya está registrado")
    db.refresh(item)
    if old_photo and old_photo != item.photo_url:
        acquire_tenant_write_lock(db, refresh_snapshot=True)
        remove_unreferenced_inventory_photo(db, old_photo)
        db.commit()
    return inventory_out(item)


@router.delete("/inventario/{item_id}", status_code=204)
def delete_inventory(item_id: str, actor: AdminUser = Depends(require_inventory_write), db: Session = Depends(get_db)) -> None:
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(db, actor, required_module="inventario", require_write=True)
    item = db.get(InventoryAsset, item_id)
    if item is None:
        raise HTTPException(404, "Activo no encontrado")
    if item.status == "Venta":
        raise HTTPException(409, "El producto fue vendido y ya no pertenece al inventario; no se puede eliminar")
    _ensure_legacy_opening_event(db, item)
    photo = item.photo_url
    old_val, old_cnt, old_avail = _valuation_metrics(item.price, item.status)
    _record_valuation_event(
        db,
        asset_id=item.id,
        category_id=item.category_id,
        location=item.location,
        event_type="delete",
        delta_value=-old_val,
        delta_count=-old_cnt,
        delta_available=-old_avail,
    )
    audit(db, actor, "Inventario", "Eliminó", item.sku, f"Eliminó el producto {item.sku}.")
    db.delete(item)
    db.commit()
    if photo:
        acquire_tenant_write_lock(db, refresh_snapshot=True)
        remove_unreferenced_inventory_photo(db, photo)
        db.commit()


def movement_query(
    module: str | None,
    desde: date | None,
    hasta: date | None,
    search: str | None,
    action: str | None = None,
):
    query = select(AuditLog)
    if module:
        query = query.where(AuditLog.module == module)
    if action:
        query = query.where(AuditLog.action == action)
    if desde:
        query = query.where(AuditLog.occurred_at >= datetime.combine(desde, datetime.min.time()))
    if hasta:
        query = query.where(AuditLog.occurred_at < datetime.combine(hasta + timedelta(days=1), datetime.min.time()))
    if search:
        term = f"%{search.strip()}%"
        query = query.where(or_(
            AuditLog.username.like(term),
            AuditLog.action.like(term),
            AuditLog.element.like(term),
            AuditLog.detail.like(term),
        ))
    return query


@router.get("/movimientos", response_model=PaginatedAuditOut)
def movements(
    module: str | None = None,
    action: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: AdminUser = Depends(require_module("movimientos")),
    db: Session = Depends(get_db),
) -> PaginatedAuditOut:
    query = movement_query(module, desde, hasta, search, action)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(AuditLog.occurred_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedAuditOut(
        items=[audit_out(item) for item in rows],
        total=total,
        page=page,
        pageSize=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/movimientos/export")
def export_movements(
    format: str = Query("csv", pattern="^(csv|pdf)$"),
    module: str | None = None,
    action: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    search: str | None = None,
    _: AdminUser = Depends(require_any_module("movimientos", "reportes")),
    db: Session = Depends(get_db),
):
    from backend.app.core.tenancy import tenant
    from backend.app.platform import tenant_plan_capabilities

    if format == "pdf" and not tenant_plan_capabilities(tenant.get()).get("pdf_reports", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La exportación PDF requiere Plan Profesional o superior",
        )
    rows = db.scalars(movement_query(module, desde, hasta, search, action).order_by(AuditLog.occurred_at.desc()).limit(5000)).all()
    if format == "pdf":
        return movements_pdf_response(rows, module, desde, hasta, search)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Fecha", "Usuario", "Módulo", "Acción", "Elemento", "Detalle", "IP", "Dispositivo"])
    for item in rows:
        writer.writerow(csv_safe_row([item.occurred_at.isoformat(), item.username, item.module, item.action, item.element, item.detail, item.ip_address, item.device]))
    return Response(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=movimientos.csv"},
    )


def movements_pdf_response(rows, module, desde, hasta, search) -> Response:
    data = [
        [
            item.occurred_at.strftime("%d/%m/%Y %H:%M"),
            item.username,
            item.module,
            item.action,
            item.element,
            item.detail,
            f"{item.ip_address or '-'} / {item.device or '-'}",
        ]
        for item in rows
    ]
    columns = [
        ("Fecha", 0.9), ("Usuario", 1.0), ("Módulo", 0.8), ("Acción", 0.8),
        ("Elemento", 1.1), ("Detalle", 2.4), ("IP / dispositivo", 1.5),
    ]
    summary = [("Total", len(rows)), ("Módulo", module or "Todos")]
    subtitle = f"Período: {desde or 'inicio'} al {hasta or 'hoy'} · Módulo: {module or 'Todos'} · Búsqueda: {search or 'Sin filtro'}"
    return Response(
        table_pdf("Historial de movimientos", subtitle, columns, data, summary),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=movimientos-{date.today().isoformat()}.pdf"},
    )


@router.post("/movimientos", response_model=AuditOut, status_code=201)
def create_movement(
    payload: AuditIn,
    actor: AdminUser = Depends(require_any_module("movimientos", "inventario")),
    db: Session = Depends(get_db),
) -> AuditOut:
    item = AuditLog(
        username=actor.username,
        user_id=actor.id,
        module=payload.modulo,
        action=payload.accion,
        element=payload.elemento,
        detail=payload.detalle,
        ip_address=request_ip.get(),
        device=request_device.get(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return audit_out(item)


@router.get("/reportes/inventario/csv")
def inventory_report_csv(
    categoria_id: str | None = None,
    estado: str | None = None,
    ubicacion: str | None = None,
    _: AdminUser = Depends(require_module("reportes")),
    db: Session = Depends(get_db),
):
    query = select(InventoryAsset).join(InventoryCategory)
    if categoria_id:
        query = query.where(InventoryAsset.category_id == categoria_id)
    if estado:
        query = query.where(InventoryAsset.status == estado)
    if ubicacion:
        query = query.where(InventoryAsset.location == ubicacion)
    assets = db.scalars(query.order_by(InventoryAsset.sku)).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["SKU", "QR", "Categoría", "Marca", "Descripción", "Serial", "Ubicación", "Estado", "Precio", "Proveedor"]
    )
    for item in assets:
        writer.writerow(
            csv_safe_row(
                [
                    item.sku,
                    item.qr,
                    item.category.label if item.category else item.category_id,
                    item.brand,
                    item.description,
                    item.serial_number or "",
                    item.location or "",
                    item.status,
                    f"{item.price or 0:.2f}",
                    item.supplier or "",
                ]
            )
        )
    return Response(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=inventario-{date.today().isoformat()}.csv"
        },
    )


@router.get("/reportes/inventario/pdf")
def inventory_report_pdf(
    categoria_id: str | None = None,
    estado: str | None = None,
    ubicacion: str | None = None,
    _: AdminUser = Depends(require_module("reportes")),
    __: AdminUser = Depends(require_plan_feature("pdf_reports")),
    db: Session = Depends(get_db),
):
    query = select(InventoryAsset).join(InventoryCategory)
    if categoria_id:
        query = query.where(InventoryAsset.category_id == categoria_id)
    if estado:
        query = query.where(InventoryAsset.status == estado)
    if ubicacion:
        query = query.where(InventoryAsset.location == ubicacion)
    assets = db.scalars(query.order_by(InventoryAsset.sku)).all()
    rows = [
        [
            item.sku,
            item.category.label,
            item.description,
            item.brand,
            item.location or "-",
            item.status,
            item.serial_number or "-",
            f"{item.price:,.2f}",
            item.supplier or "-",
        ]
        for item in assets
    ]
    columns = [
        ("SKU", 0.8), ("Categoría", 0.9), ("Descripción", 2.0), ("Marca", 0.8),
        ("Ubicación", 0.9), ("Estado", 0.9), ("Serial", 1.1), ("Precio", 0.7), ("Proveedor", 1.2),
    ]
    summary = [
        ("Total", len(assets)),
        ("Disponibles", sum(item.status == "Disponible" for item in assets)),
        ("Alquilados", sum(item.status == "Alquiler" for item in assets)),
        ("Valor", f"S/ {sum((item.price or 0) for item in assets):,.2f}"),
    ]
    subtitle = f"Categoría: {categoria_id or 'Todas'} · Estado: {estado or 'Todos'} · Ubicación: {ubicacion or 'Todas'}"
    pdf = table_pdf("Reporte de inventario", subtitle, columns, rows, summary)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=reporte-inventario-{date.today().isoformat()}.pdf"},
    )


@router.get("/reportes/movimientos/pdf")
def movements_report_pdf(
    module: str | None = None,
    action: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    search: str | None = None,
    _: AdminUser = Depends(require_module("reportes")),
    __: AdminUser = Depends(require_plan_feature("advanced_reports")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(movement_query(module, desde, hasta, search, action).order_by(AuditLog.occurred_at.desc()).limit(5000)).all()
    return movements_pdf_response(rows, module, desde, hasta, search)


# ---------------------------------------------------------------------------
# Phase 5.2 Enterprise-exclusive endpoints
# ---------------------------------------------------------------------------

def _normalize_csv_header(raw: str) -> str:
    clean = (
        raw.replace("\ufeff", "")
        .strip()
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
    )
    return "_".join(clean.replace("-", " ").replace("/", " ").split())


CSV_HEADER_ALIASES = {
    "sku": "sku",
    "codigo_sku": "sku",
    "qr": "qr",
    "codigo_qr": "qr",
    "categoria": "categoria",
    "categoria_id": "categoria",
    "marca": "marca",
    "descripcion": "descripcion",
    "descripcion_del_equipo": "descripcion",
    "numero_serial": "numero_serial",
    "serial": "numero_serial",
    "num_serial": "numero_serial",
    "ubicacion": "ubicacion",
    "almacen": "ubicacion",
    "estado": "estado",
    "precio": "precio",
    "precio_compra": "precio",
    "proveedor": "proveedor",
    "fecha_compra": "fecha_compra",
    "fecha_de_compra": "fecha_compra",
    "factura": "factura",
    "factura_guia": "factura",
    "factura_guia_compra": "factura",
    "observaciones": "observaciones",
}


def _parse_and_validate_inventory_csv(raw_bytes: bytes, db: Session) -> dict:
    from backend.app.core.tenancy import tenant
    from backend.app.platform import entitlement

    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(413, "El archivo CSV supera el tamaño máximo de 5 MB.")
    if not raw_bytes.strip():
        raise HTTPException(422, "El archivo CSV está vacío.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise HTTPException(422, "El archivo CSV debe incluir fila de encabezados y al menos una fila de datos.")

    sample = "\n".join(lines[:5])
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    if not reader.fieldnames:
        raise HTTPException(422, "No se detectaron encabezados válidos en el CSV.")

    mapped_headers: dict[str, str] = {}
    for raw_col in reader.fieldnames:
        canonical = CSV_HEADER_ALIASES.get(_normalize_csv_header(raw_col or ""))
        if canonical and canonical not in mapped_headers:
            mapped_headers[canonical] = raw_col

    if "sku" not in mapped_headers or "categoria" not in mapped_headers:
        raise HTTPException(
            422,
            "El archivo CSV debe incluir como mínimo las columnas 'sku' y 'categoria'. Descarga la plantilla oficial.",
        )

    tenant_key = tenant.get()
    limits = entitlement(tenant_key) if tenant_key != "legacy" else {"users": 50, "products": 15000, "warehouses": 10}
    warehouses = ensure_default_warehouses(db)
    allowed_locations: dict[str, str] = {w.location_key.lower(): w.location_key for w in warehouses}
    allowed_locations["taller"] = "Taller"
    allowed_locations["alquilado"] = "Alquilado"
    default_location = warehouses[0].location_key if warehouses else "Almacén 1"

    categories_rows = db.scalars(select(InventoryCategory)).all()
    categories_by_key: dict[str, InventoryCategory] = {}
    for cat in categories_rows:
        categories_by_key[cat.id.lower()] = cat
        categories_by_key[cat.label.lower()] = cat

    states_by_key: dict[str, str] = {
        s.name.lower(): s.name for s in db.scalars(select(InventoryState)).all()
    }
    if not states_by_key:
        states_by_key["disponible"] = "Disponible"

    existing_skus = {str(s).lower() for s in db.scalars(select(InventoryAsset.sku)).all() if s}
    existing_qrs = {str(q).lower() for q in db.scalars(select(InventoryAsset.qr)).all() if q}
    existing_serials = {
        str(sn).lower() for sn in db.scalars(select(InventoryAsset.serial_number)).all() if sn
    }
    current_products = db.scalar(select(func.count()).select_from(InventoryAsset)) or 0
    existing_wh_locations = {
        loc
        for loc in db.scalars(select(func.distinct(InventoryAsset.location))).all()
        if loc and loc not in NON_WAREHOUSE_LOCATIONS
    }

    seen_skus: set[str] = set()
    seen_qrs: set[str] = set()
    seen_serials: set[str] = set()
    new_wh_locations: set[str] = set()

    valid_records: list[dict] = []
    preview_rows: list[dict] = []
    errors: list[dict] = []
    duplicate_count = 0
    total_rows = 0

    def get_val(row: dict, key: str) -> str:
        col = mapped_headers.get(key)
        if not col:
            return ""
        val = row.get(col)
        return str(val).strip() if val is not None else ""

    for row_num, raw_row in enumerate(reader, start=2):
        if not any(str(v or "").strip() for v in raw_row.values()):
            continue
        total_rows += 1
        row_errors: list[str] = []

        sku = get_val(raw_row, "sku")
        if not sku:
            row_errors.append("El SKU es obligatorio.")
        elif len(sku) > 80:
            row_errors.append("El SKU supera los 80 caracteres.")
        elif sku.lower() in existing_skus:
            duplicate_count += 1
            row_errors.append(f"SKU '{sku}' ya existe en el inventario.")
        elif sku.lower() in seen_skus:
            duplicate_count += 1
            row_errors.append(f"SKU '{sku}' está duplicado dentro del archivo CSV.")
        else:
            seen_skus.add(sku.lower())

        qr = get_val(raw_row, "qr") or (f"QR-{sku}" if sku else "")
        if len(qr) > 160:
            row_errors.append("El código QR supera los 160 caracteres.")
        elif qr:
            if qr.lower() in existing_qrs:
                duplicate_count += 1
                row_errors.append(f"Código QR '{qr}' ya existe en el inventario.")
            elif qr.lower() in seen_qrs:
                duplicate_count += 1
                row_errors.append(f"Código QR '{qr}' está duplicado en el CSV.")
            else:
                seen_qrs.add(qr.lower())

        raw_serial = get_val(raw_row, "numero_serial")
        serial_number = raw_serial or None
        if serial_number:
            if len(serial_number) > 160:
                row_errors.append("El número serial supera los 160 caracteres.")
            elif serial_number.lower() in existing_serials:
                duplicate_count += 1
                row_errors.append(f"Serial '{serial_number}' ya existe en el inventario.")
            elif serial_number.lower() in seen_serials:
                duplicate_count += 1
                row_errors.append(f"Serial '{serial_number}' está duplicado en el CSV.")
            else:
                seen_serials.add(serial_number.lower())

        raw_cat = get_val(raw_row, "categoria")
        category = categories_by_key.get(raw_cat.lower()) if raw_cat else None
        if category is None:
            row_errors.append(
                f"Categoría desconocida o vacía ('{raw_cat}'). Usa el ID o nombre exacto."
            )

        raw_loc = get_val(raw_row, "ubicacion") or default_location
        location = allowed_locations.get(raw_loc.lower())
        if location is None:
            row_errors.append(
                f"Almacén/ubicación '{raw_loc}' no está registrado en tu empresa."
            )
        elif location not in NON_WAREHOUSE_LOCATIONS:
            new_wh_locations.add(location)

        raw_state = get_val(raw_row, "estado") or "Disponible"
        status_name = states_by_key.get(raw_state.lower())
        if status_name is None:
            row_errors.append(f"Estado '{raw_state}' no existe en la configuración de tu empresa.")

        raw_price = get_val(raw_row, "precio") or "0"
        cleaned_price = raw_price.replace("S/", "").replace("$", "").replace(",", "").strip()
        price_val = Decimal("0.00")
        try:
            price_val = Decimal(cleaned_price or "0")
            if price_val < 0:
                row_errors.append("El precio no puede ser negativo.")
        except InvalidOperation:
            row_errors.append(f"Precio inválido '{raw_price}'.")

        raw_date = get_val(raw_row, "fecha_compra")
        purchase_dt: date | None = None
        if raw_date:
            parsed_dt: date | None = None
            for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    parsed_dt = datetime.strptime(raw_date, fmt).date()
                    break
                except ValueError:
                    continue
            if parsed_dt is None:
                row_errors.append(f"Fecha inválida '{raw_date}' (usa YYYY-MM-DD).")
            else:
                purchase_dt = parsed_dt

        brand = get_val(raw_row, "marca")[:100]
        description = get_val(raw_row, "descripcion")[:300]
        supplier = get_val(raw_row, "proveedor")[:160]
        document = get_val(raw_row, "factura")[:100]
        notes = get_val(raw_row, "observaciones")

        if row_errors:
            for err in row_errors:
                errors.append({"row": row_num, "sku": sku or "—", "error": err})
        else:
            record = {
                "category_id": category.id,  # type: ignore[union-attr]
                "category_label": category.label,  # type: ignore[union-attr]
                "sku": sku,
                "qr": qr,
                "brand": brand,
                "description": description,
                "serial_number": serial_number,
                "location": location or default_location,
                "status": status_name or "Disponible",
                "price": price_val,
                "supplier": supplier,
                "purchase_date": purchase_dt,
                "purchase_document": document,
                "notes": notes,
            }
            valid_records.append(record)
            if len(preview_rows) < 30:
                preview_rows.append(
                    {
                        "row": row_num,
                        "sku": sku,
                        "qr": qr,
                        "categoria": category.label,  # type: ignore[union-attr]
                        "marca": brand or "—",
                        "descripcion": description or "—",
                        "ubicacion": record["location"],
                        "estado": record["status"],
                        "precio": float(price_val),
                    }
                )

    projected_products = current_products + len(valid_records)
    quota_exceeded = projected_products > limits["products"]
    warehouse_limit_exceeded = len(existing_wh_locations | new_wh_locations) > limits["warehouses"]
    if quota_exceeded:
        errors.append(
            {
                "row": 0,
                "sku": "CUOTA",
                "error": f"La importación ({len(valid_records)} filas) supera la cuota máxima de {limits['products']} productos (actuales: {current_products}).",
            }
        )
    if warehouse_limit_exceeded:
        errors.append(
            {
                "row": 0,
                "sku": "ALMACENES",
                "error": f"Las ubicaciones del archivo superan el máximo de {limits['warehouses']} almacenes del plan.",
            }
        )

    can_commit = (
        total_rows > 0
        and len(valid_records) > 0
        and len(errors) == 0
        and not quota_exceeded
        and not warehouse_limit_exceeded
    )
    return {
        "total_rows": total_rows,
        "valid_count": len(valid_records),
        "error_count": len(errors),
        "duplicate_count": duplicate_count,
        "can_commit": can_commit,
        "quota_exceeded": quota_exceeded,
        "quota": {
            "current": current_products,
            "limit": limits["products"],
            "remaining": max(0, limits["products"] - current_products),
            "projected": projected_products,
        },
        "errors": errors[:100],
        "preview": preview_rows,
        "_valid_records": valid_records,
    }


@router.get("/inventario/importacion/plantilla")
def download_bulk_import_template(
    _: AdminUser = Depends(require_inventory_write),
    __: AdminUser = Depends(require_plan_feature("bulk_import")),
    db: Session = Depends(get_db),
):
    warehouses = ensure_default_warehouses(db)
    loc = warehouses[0].location_key if warehouses else "Almacén 1"
    categories = db.scalars(select(InventoryCategory).order_by(InventoryCategory.code)).all()
    cat1 = categories[0].id if categories else "laptops"
    cat2 = categories[1].id if len(categories) > 1 else cat1

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "sku",
            "qr",
            "categoria",
            "marca",
            "descripcion",
            "numero_serial",
            "ubicacion",
            "estado",
            "precio",
            "proveedor",
            "fecha_compra",
            "factura",
            "observaciones",
        ]
    )
    writer.writerow(
        csv_safe_row(
            [
                "LAP-CORP-1001",
                "QR-LAP-CORP-1001",
                cat1,
                "Lenovo",
                "ThinkPad T14 Gen 4",
                "SN-CORP-1001",
                loc,
                "Disponible",
                "4500.00",
                "Proveedor Mayorista",
                date.today().isoformat(),
                "F001-001001",
                "Carga masiva empresarial",
            ]
        )
    )
    writer.writerow(
        csv_safe_row(
            [
                "MON-CORP-1002",
                "",
                cat2,
                "Dell",
                "UltraSharp 27 QHD",
                "",
                loc,
                "Disponible",
                "1650.00",
                "Proveedor Mayorista",
                date.today().isoformat(),
                "F001-001002",
                "QR autogenerado si se deja vacío",
            ]
        )
    )
    return Response(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=plantilla-importacion-empresarial.csv"
        },
    )


@router.post("/inventario/importacion/validar")
def validate_bulk_inventory_csv(
    file: UploadFile = File(...),
    _: AdminUser = Depends(require_inventory_write),
    __: AdminUser = Depends(require_plan_feature("bulk_import")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_bytes = _read_upload_sync(
        file,
        settings.max_upload_mb * 1024 * 1024,
        f"El archivo CSV supera el límite de {settings.max_upload_mb} MB",
    )
    parsed = _parse_and_validate_inventory_csv(raw_bytes, db)
    parsed.pop("_valid_records", None)
    return parsed


@router.post("/inventario/importacion/confirmar", status_code=201)
def commit_bulk_inventory_csv(
    file: UploadFile = File(...),
    actor: AdminUser = Depends(require_inventory_write),
    __: AdminUser = Depends(require_plan_feature("bulk_import")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_bytes = _read_upload_sync(
        file,
        settings.max_upload_mb * 1024 * 1024,
        f"El archivo CSV supera el límite de {settings.max_upload_mb} MB",
    )
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(
        db,
        actor,
        required_module="inventario",
        require_write=True,
        required_feature="bulk_import",
    )
    parsed = _parse_and_validate_inventory_csv(raw_bytes, db)
    records = parsed.pop("_valid_records", [])
    if parsed["quota_exceeded"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "La importación excede la cuota de productos o almacenes del plan.",
                **parsed,
            },
        )
    if parsed["duplicate_count"] > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"Se detectaron {parsed['duplicate_count']} duplicados; no se importó ningún producto.",
                **parsed,
            },
        )
    if not parsed["can_commit"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"El archivo contiene {parsed['error_count']} errores de validación; corrígelos antes de importar.",
                **parsed,
            },
        )

    for rec in records:
        asset_id = new_id()
        db.add(
            InventoryAsset(
                id=asset_id,
                category_id=rec["category_id"],
                sku=rec["sku"],
                qr=rec["qr"],
                brand=rec["brand"],
                description=rec["description"],
                serial_number=rec["serial_number"],
                location=rec["location"],
                status=rec["status"],
                price=rec["price"],
                supplier=rec["supplier"],
                purchase_date=rec["purchase_date"],
                purchase_document=rec["purchase_document"],
                notes=rec["notes"],
            )
        )
        val, cnt, avail = _valuation_metrics(rec["price"], rec["status"])
        _record_valuation_event(
            db,
            asset_id=asset_id,
            category_id=rec["category_id"],
            location=rec["location"],
            event_type="bulk",
            delta_value=val,
            delta_count=cnt,
            delta_available=avail,
        )

    audit(
        db,
        actor,
        "Inventario",
        "Agregó",
        f"CSV-{len(records)}",
        f"Importación masiva atómica de {len(records)} productos desde CSV.",
    )
    try:
        db.commit()
    except IntegrityError:
        conflict(db, "Conflicto de SKU, código QR o serial durante la importación masiva.")

    return {
        "imported": len(records),
        "total_rows": parsed["total_rows"],
        "skus": [r["sku"] for r in records[:25]],
    }


@router.get("/empresa/analitica")
def enterprise_analytics(
    category_id: str | None = None,
    ubicacion: str | None = None,
    months: int = Query(6, ge=1, le=24),
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    __: AdminUser = Depends(require_plan_feature("enterprise_analytics")),
    db: Session = Depends(get_db),
):
    warehouses = ensure_default_warehouses(db)
    categories = {c.id: c.label for c in db.scalars(select(InventoryCategory).order_by(InventoryCategory.code)).all()}

    asset_filters = [InventoryAsset.status != "Venta"]
    if category_id and category_id != "all":
        asset_filters.append(InventoryAsset.category_id == category_id)
    if ubicacion and ubicacion != "all":
        asset_filters.append(InventoryAsset.location == ubicacion)

    status_rows = db.execute(
        select(InventoryAsset.status, func.count(), func.coalesce(func.sum(InventoryAsset.price), 0))
        .where(*asset_filters)
        .group_by(InventoryAsset.status)
    ).all()

    total_assets = 0
    available_assets = 0
    rented_assets = 0
    incident_assets = 0
    total_valuation_dec = Decimal("0.00")
    status_agg: dict[str, int] = {}
    for st, cnt, val in status_rows:
        c_int = int(cnt or 0)
        total_assets += c_int
        status_agg[st] = status_agg.get(st, 0) + c_int
        if st == "Disponible":
            available_assets += c_int
        elif st == "Alquiler":
            rented_assets += c_int
        elif st in TECHNICAL_STATUSES:
            incident_assets += c_int
        total_valuation_dec += Decimal(str(val or 0))

    availability_pct = round((available_assets / total_assets) * 100) if total_assets else 0
    total_valuation_pen = float(total_valuation_dec)

    cat_rows = db.execute(
        select(
            InventoryAsset.category_id,
            func.count(),
            func.coalesce(func.sum(case((InventoryAsset.status == "Disponible", 1), else_=0)), 0),
            func.coalesce(func.sum(InventoryAsset.price), 0),
        )
        .where(*asset_filters)
        .group_by(InventoryAsset.category_id)
    ).all()
    by_category = sorted(
        [
            {
                "category_id": cid,
                "category": categories.get(cid, cid),
                "count": int(cnt or 0),
                "available": int(avail or 0),
                "total_value_pen": float(val or 0),
            }
            for cid, cnt, avail, val in cat_rows
        ],
        key=lambda row: (-row["total_value_pen"], -row["count"], row["category"].lower()),
    )
    by_status = [
        {"status": st, "count": cnt}
        for st, cnt in sorted(status_agg.items(), key=lambda item: -item[1])
    ]

    default_loc = warehouses[0].location_key if warehouses else "Almacén 1"
    wh_rows = db.execute(
        select(
            InventoryAsset.location,
            func.count(),
            func.coalesce(func.sum(case((InventoryAsset.status == "Disponible", 1), else_=0)), 0),
        )
        .where(*asset_filters)
        .group_by(InventoryAsset.location)
    ).all()
    wh_counts: dict[str, dict[str, int]] = {}
    for raw_loc, cnt, avail in wh_rows:
        loc = raw_loc or default_loc
        w_entry = wh_counts.setdefault(loc, {"used": 0, "available": 0})
        w_entry["used"] += int(cnt or 0)
        w_entry["available"] += int(avail or 0)

    by_warehouse = []
    for wh in warehouses:
        if ubicacion and ubicacion != "all" and wh.location_key != ubicacion:
            continue
        wc = wh_counts.get(wh.location_key, {"used": 0, "available": 0})
        cap = max(wh.capacity, 1)
        by_warehouse.append(
            {
                "code": wh.code,
                "name": wh.name,
                "region": wh.region,
                "location_key": wh.location_key,
                "used": wc["used"],
                "available": wc["available"],
                "capacity": wh.capacity,
                "occupancy_pct": min(100, round((wc["used"] / cap) * 100)),
            }
        )

    top_rows = db.scalars(
        select(InventoryAsset)
        .where(*asset_filters)
        .order_by(InventoryAsset.price.desc(), InventoryAsset.sku.asc())
        .limit(10)
    ).all()
    top_assets = [
        {
            "id": a.id,
            "sku": a.sku,
            "marca": a.brand,
            "descripcion": a.description,
            "categoria_id": a.category_id,
            "categoria": categories.get(a.category_id, a.category_id),
            "ubicacion": a.location,
            "estado": a.status,
            "precio": float(a.price or 0),
        }
        for a in top_rows
    ]

    hist = _build_monthly_valuation_history(
        db,
        category_id=category_id,
        ubicacion=ubicacion,
    )
    monthly_evolution = [
        {
            "month": pt["month"],
            "movements": pt["movements"],
            "assets_added": pt["assets_added"],
            "availability_pct": pt["availability_pct"],
            "cumulative_value_pen": pt["cumulative_value_pen"],
            "verified_value_pen": pt["verified_value_pen"],
            "reconciled_value_pen": pt["reconciled_value_pen"],
            "valuation_source": pt["valuation_source"],
            "reconciled_legacy": pt["reconciled_legacy"],
        }
        for pt in hist["evolution_full"][-months:]
    ]
    return {
        "total_assets": total_assets,
        "available_assets": available_assets,
        "rented_assets": rented_assets,
        "incident_assets": incident_assets,
        "availability_pct": availability_pct,
        "total_valuation_pen": total_valuation_pen,
        "by_category": by_category,
        "by_status": by_status,
        "by_warehouse": by_warehouse,
        "top_assets": top_assets,
        "monthly_evolution": monthly_evolution,
        "has_history": len(monthly_evolution) > 0,
        "history_complete": hist["history_complete"],
        "legacy_reconciled_assets": hist["legacy_reconciled_assets"],
        "legacy_reconciled_value_pen": hist["legacy_reconciled_value_pen"],
        "history_notice": hist["history_notice"],
        "categories": [{"id": cid, "label": lbl} for cid, lbl in categories.items()],
        "warehouses": [w.location_key for w in warehouses],
    }


@router.get("/empresa/reportes/comparativa")
def enterprise_period_comparison(
    period: str = Query("30d", pattern="^(30d|90d|180d)$"),
    _: AdminUser = Depends(require_module("reportes")),
    __: AdminUser = Depends(require_plan_feature("executive_reports")),
    db: Session = Depends(get_db),
):
    days = {"30d": 30, "90d": 90, "180d": 180}[period]
    now = utcnow()
    cur_start = now - timedelta(days=days)
    prev_start = now - timedelta(days=days * 2)

    mov_cur = (
        db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.occurred_at >= cur_start))
        or 0
    )
    mov_prev = (
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.occurred_at >= prev_start, AuditLog.occurred_at < cur_start)
        )
        or 0
    )
    assets_cur = (
        db.scalar(
            select(func.coalesce(func.sum(InventoryValuationEvent.delta_count), 0)).where(
                InventoryValuationEvent.event_type.in_(("create", "bulk")),
                InventoryValuationEvent.occurred_at >= cur_start,
            )
        )
        or 0
    )
    assets_prev = (
        db.scalar(
            select(func.coalesce(func.sum(InventoryValuationEvent.delta_count), 0)).where(
                InventoryValuationEvent.event_type.in_(("create", "bulk")),
                InventoryValuationEvent.occurred_at >= prev_start,
                InventoryValuationEvent.occurred_at < cur_start,
            )
        )
        or 0
    )
    val_cur = float(
        db.scalar(
            select(func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0)).where(
                InventoryValuationEvent.event_type.in_(("create", "bulk")),
                InventoryValuationEvent.occurred_at >= cur_start,
            )
        )
        or 0
    )
    val_prev = float(
        db.scalar(
            select(func.coalesce(func.sum(InventoryValuationEvent.delta_value), 0)).where(
                InventoryValuationEvent.event_type.in_(("create", "bulk")),
                InventoryValuationEvent.occurred_at >= prev_start,
                InventoryValuationEvent.occurred_at < cur_start,
            )
        )
        or 0
    )

    warehouses = ensure_default_warehouses(db)
    wh_rows = db.execute(
        select(InventoryAsset.location, func.count())
        .where(InventoryAsset.status != "Venta")
        .group_by(InventoryAsset.location)
    ).all()
    wh_count_map = {loc: cnt for loc, cnt in wh_rows}
    top_warehouses = sorted(
        [
            {
                "name": wh.name,
                "location_key": wh.location_key,
                "count": wh_count_map.get(wh.location_key, 0),
                "capacity": wh.capacity,
            }
            for wh in warehouses
        ],
        key=lambda x: -x["count"],
    )[:5]

    mov_delta = round(((mov_cur - mov_prev) / mov_prev) * 100, 1) if mov_prev > 0 else None
    return {
        "period": period,
        "days": days,
        "movements_current": mov_cur,
        "movements_previous": mov_prev,
        "movements_delta_pct": mov_delta,
        "assets_added_current": assets_cur,
        "assets_added_previous": assets_prev,
        "value_added_current": val_cur,
        "value_added_previous": val_prev,
        "has_previous_data": bool(mov_prev > 0 or assets_prev > 0),
        "top_warehouses": top_warehouses,
    }


def _executive_summary_data(db: Session) -> dict:
    from backend.app.core.tenancy import tenant
    from backend.app.platform import Company, Plan, PlatformSession

    warehouses = ensure_default_warehouses(db)
    categories = {c.id: c.label for c in db.scalars(select(InventoryCategory)).all()}
    status_rows = db.execute(
        select(InventoryAsset.status, func.count(), func.coalesce(func.sum(InventoryAsset.price), 0))
        .where(InventoryAsset.status != "Venta")
        .group_by(InventoryAsset.status)
    ).all()
    total = 0
    available = 0
    rented = 0
    incidents = 0
    valuation = 0.0
    for st, cnt, val in status_rows:
        c_int = int(cnt or 0)
        total += c_int
        if st == "Disponible":
            available += c_int
        elif st == "Alquiler":
            rented += c_int
        elif st in TECHNICAL_STATUSES:
            incidents += c_int
        valuation += float(val or 0)
    users_count = db.scalar(select(func.count()).select_from(AdminUser)) or 0

    company_name = "Corporación Empresarial"
    plan_name = "Empresarial"
    limits = {"users": 50, "products": 15000, "warehouses": 10}
    key = tenant.get()
    if key != "legacy":
        with PlatformSession() as pdb:
            c = pdb.get(Company, key)
            if c:
                company_name = c.name
                p = pdb.get(Plan, c.plan_id)
                if p:
                    plan_name = p.name
                    limits = {"users": p.users, "products": p.products, "warehouses": p.warehouses}

    cat_summary: dict[str, dict] = {}
    for cid, cnt, avail, val in db.execute(
        select(
            InventoryAsset.category_id,
            func.count(),
            func.coalesce(func.sum(case((InventoryAsset.status == "Disponible", 1), else_=0)), 0),
            func.coalesce(func.sum(InventoryAsset.price), 0),
        )
        .where(InventoryAsset.status != "Venta")
        .group_by(InventoryAsset.category_id)
    ).all():
        lbl = categories.get(cid, cid)
        entry = cat_summary.setdefault(lbl, {"total": 0, "disponibles": 0, "valor": 0.0})
        entry["total"] += int(cnt or 0)
        entry["disponibles"] += int(avail or 0)
        entry["valor"] += float(val or 0)

    wh_summary = {
        loc: int(cnt or 0)
        for loc, cnt in db.execute(
            select(InventoryAsset.location, func.count())
            .where(InventoryAsset.status != "Venta")
            .group_by(InventoryAsset.location)
        ).all()
    }

    return {
        "company_name": company_name,
        "plan_name": plan_name,
        "limits": limits,
        "users_count": users_count,
        "warehouses_count": len(warehouses),
        "total_assets": total,
        "available_assets": available,
        "rented_assets": rented,
        "incident_assets": incidents,
        "valuation": valuation,
        "categories": cat_summary,
        "warehouses": [
            (wh.code, wh.name, wh.location_key, wh_summary.get(wh.location_key, 0), wh.capacity)
            for wh in warehouses
        ],
    }


@router.get("/empresa/reportes/ejecutivo/csv")
def executive_report_csv(
    _: AdminUser = Depends(require_module("reportes")),
    __: AdminUser = Depends(require_plan_feature("executive_reports")),
    db: Session = Depends(get_db),
):
    data = _executive_summary_data(db)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Sección", "Indicador", "Detalle", "Valor"])
    writer.writerow(csv_safe_row(["Organización", "Empresa", data["plan_name"], data["company_name"]]))
    writer.writerow(csv_safe_row(["Cuotas", "Usuarios", f"Límite {data['limits']['users']}", str(data["users_count"])]))
    writer.writerow(csv_safe_row(["Cuotas", "Productos", f"Límite {data['limits']['products']}", str(data["total_assets"])]))
    writer.writerow(csv_safe_row(["Cuotas", "Almacenes", f"Límite {data['limits']['warehouses']}", str(data["warehouses_count"])]))
    writer.writerow(csv_safe_row(["Inventario", "Disponibles / Alquiler / Incidencias", f"{data['available_assets']} / {data['rented_assets']} / {data['incident_assets']}", str(data["total_assets"])]))
    writer.writerow(csv_safe_row(["Valorización", "Valor total del inventario (PEN)", "Suma precio compra", f"{data['valuation']:.2f}"]))
    for cat_name, vals in sorted(data["categories"].items()):
        writer.writerow(csv_safe_row(["Categoría", cat_name, f"{vals['disponibles']} disponibles / {vals['total']} total", f"{vals['valor']:.2f}"]))
    for code, name, loc_key, used, cap in data["warehouses"]:
        writer.writerow(csv_safe_row(["Almacén", f"{code} · {name}", loc_key, f"{used} / {cap}"]))
    return Response(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=resumen-ejecutivo-{date.today().isoformat()}.csv"},
    )


@router.get("/empresa/reportes/ejecutivo/pdf")
def executive_report_pdf(
    _: AdminUser = Depends(require_module("reportes")),
    __: AdminUser = Depends(require_plan_feature("executive_reports")),
    db: Session = Depends(get_db),
):
    data = _executive_summary_data(db)
    rows: list[list[str]] = [
        ["Organización", data["company_name"], f"Plan {data['plan_name']}", "Activo"],
        ["Usuarios activos", f"{data['users_count']}", f"Límite {data['limits']['users']}", "-"],
        ["Almacenes registrados", f"{data['warehouses_count']}", f"Límite {data['limits']['warehouses']}", "-"],
    ]
    for cat_name, vals in sorted(data["categories"].items()):
        rows.append([f"Categoría: {cat_name}", f"{vals['total']} uds.", f"{vals['disponibles']} disp.", f"S/ {vals['valor']:,.2f}"])
    for code, name, loc_key, used, cap in data["warehouses"]:
        rows.append([f"Sede: {code} - {name}", f"{used} uds.", loc_key, f"Cap. {cap}"])
    columns = [("Concepto", 2.4), ("Cantidad", 1.1), ("Referencia", 1.8), ("Valor / Cap.", 1.5)]
    summary = [
        ("Activos", data["total_assets"]),
        ("Disponibles", data["available_assets"]),
        ("Alquilados", data["rented_assets"]),
        ("Valor", f"S/ {data['valuation']:,.2f}"),
    ]
    pdf = table_pdf(
        f"Reporte Ejecutivo - {data['company_name']}",
        f"Plan {data['plan_name']} · Fecha de corte {date.today().isoformat()}",
        columns,
        rows,
        summary,
    )
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=reporte-ejecutivo-{date.today().isoformat()}.pdf"},
    )


class AlertStateIn(BaseModel):
    is_read: bool


@router.get("/empresa/alertas")
def enterprise_alerts(
    _: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    __: AdminUser = Depends(require_plan_feature("enterprise_alerts")),
    db: Session = Depends(get_db),
):
    from backend.app.core.tenancy import tenant
    from backend.app.platform import Company, Plan, PlatformSession

    warehouses = ensure_default_warehouses(db)
    status_counts = {
        st: cnt
        for st, cnt in db.execute(select(InventoryAsset.status, func.count()).group_by(InventoryAsset.status)).all()
        if st != "Venta"
    }
    wh_counts = {
        loc: cnt
        for loc, cnt in db.execute(
            select(InventoryAsset.location, func.count())
            .where(InventoryAsset.status != "Venta")
            .group_by(InventoryAsset.location)
        ).all()
    }
    total_products = sum(status_counts.values())
    total_users = db.scalar(select(func.count()).select_from(AdminUser)) or 0

    limits = {"users": 50, "products": 15000, "warehouses": 10}
    expires_date: date | None = None
    key = tenant.get()
    if key != "legacy":
        with PlatformSession() as pdb:
            c = pdb.get(Company, key)
            if c:
                expires_date = c.expires
                p = pdb.get(Plan, c.plan_id)
                if p:
                    limits = {"users": p.users, "products": p.products, "warehouses": p.warehouses}

    read_states = {
        s.alert_key: s for s in db.scalars(select(TenantAlertState)).all()
    }

    raw_alerts: list[dict] = []
    replacement_count = status_counts.get("Reemplazo requerido", 0) + status_counts.get("Reservado para reemplazo", 0)
    if replacement_count > 0:
        raw_alerts.append(
            {
                "id": "rep-required",
                "severity": "Crítica",
                "category": "Incidencias",
                "title": (
                    "1 equipo marcado para reemplazo"
                    if replacement_count == 1
                    else f"{replacement_count} equipos marcados para reemplazo"
                ),
                "detail": "Existen activos en estado 'Reemplazo requerido' o 'Reservado para reemplazo' que requieren atención.",
                "action_route": "/empresa/inventario",
                "action_label": "Revisar en inventario",
            }
        )

    incident_total = sum(status_counts.get(st, 0) for st in TECHNICAL_STATUSES)
    if incident_total > 0:
        raw_alerts.append(
            {
                "id": "tech-incidents",
                "severity": "Atención",
                "category": "Incidencias",
                "title": (
                    "1 activo en servicio técnico o revisión"
                    if incident_total == 1
                    else f"{incident_total} activos en servicio técnico o revisión"
                ),
                "detail": "Incluye equipos en Diagnóstico, Reparación, Mantenimiento o Revisar.",
                "action_route": "/empresa/inventario",
                "action_label": "Filtrar incidencias",
            }
        )

    for wh in warehouses:
        used = wh_counts.get(wh.location_key, 0)
        cap = max(wh.capacity, 1)
        pct = round((used / cap) * 100)
        if pct >= 80:
            raw_alerts.append(
                {
                    "id": f"wh-cap-{wh.code.lower()}",
                    "severity": "Crítica" if pct >= 95 else "Atención",
                    "category": "Capacidad",
                    "title": f"{wh.name} al {pct}% de su capacidad ({used}/{wh.capacity})",
                    "detail": (
                        f"1 producto asignado en {wh.location_key}."
                        if used == 1
                        else f"{used} productos asignados en {wh.location_key}."
                    ),
                    "action_route": "/empresa/almacenes",
                    "action_label": "Ver almacenes",
                }
            )

    if total_users / max(limits["users"], 1) >= 0.8:
        raw_alerts.append(
            {
                "id": "quota-users",
                "severity": "Atención",
                "category": "Capacidad",
                "title": f"Consumo elevado de usuarios ({total_users}/{limits['users']})",
                "detail": "Tu organización supera el 80% de la cuota de cuentas activas del plan.",
                "action_route": "/empresa/trabajadores",
                "action_label": "Gestionar equipo",
            }
        )

    if total_products / max(limits["products"], 1) >= 0.8:
        raw_alerts.append(
            {
                "id": "quota-products",
                "severity": "Atención",
                "category": "Capacidad",
                "title": f"Consumo elevado de productos ({total_products}/{limits['products']})",
                "detail": "Superaste el 80% de la cuota de catálogo contratada.",
                "action_route": "/empresa/suscripcion",
                "action_label": "Ver suscripción",
            }
        )

    if len(warehouses) / max(limits["warehouses"], 1) >= 0.8:
        raw_alerts.append(
            {
                "id": "quota-warehouses",
                "severity": "Informativa",
                "category": "Capacidad",
                "title": f"{len(warehouses)} de {limits['warehouses']} almacenes en uso",
                "detail": "Te acercas al límite máximo de sedes registradas en tu plan.",
                "action_route": "/empresa/almacenes",
                "action_label": "Ver almacenes",
            }
        )

    if expires_date is not None:
        diff_days = (expires_date - date.today()).days
        if diff_days <= 14:
            raw_alerts.append(
                {
                    "id": "sub-expiry",
                    "severity": "Crítica" if diff_days <= 3 else "Atención",
                    "category": "Suscripción",
                    "title": f"Suscripción próxima a vencer ({expires_date.isoformat()})",
                    "detail": (
                        f"Restan {diff_days} días antes del vencimiento."
                        if diff_days >= 0
                        else "La fecha de vigencia registrada ya expiró."
                    ),
                    "action_route": "/empresa/suscripcion",
                    "action_label": "Renovar suscripción",
                }
            )

    if not raw_alerts:
        raw_alerts.append(
            {
                "id": "op-healthy",
                "severity": "Informativa",
                "category": "Operativa",
                "title": "Operación sin incidencias ni desbordes de cuota",
                "detail": "Todos los indicadores reales de inventario, sedes y vigencia están en rangos saludables.",
                "action_route": None,
                "action_label": None,
            }
        )

    items = []
    unread_count = 0
    for alert in raw_alerts:
        st = read_states.get(alert["id"])
        is_read = bool(st.is_read) if st else False
        if not is_read and alert["severity"] != "Informativa":
            unread_count += 1
        items.append(
            {
                **alert,
                "is_read": is_read,
                "read_by": st.read_by if st and st.is_read else None,
                "read_at": as_utc(st.read_at).isoformat() if st and st.is_read and st.read_at else None,
            }
        )

    return {"items": items, "unread_count": unread_count, "total_count": len(items)}


@router.post("/empresa/alertas/{alert_key}/estado")
def update_enterprise_alert_state(
    alert_key: str,
    payload: AlertStateIn,
    actor: AdminUser = Depends(require_any_module("dashboard", "inventario", "reportes")),
    __: AdminUser = Depends(require_plan_feature("enterprise_alerts")),
    db: Session = Depends(get_db),
):
    clean_key = alert_key.strip()[:120]
    if not clean_key:
        raise HTTPException(422, "Identificador de alerta inválido.")
    acquire_tenant_write_lock(db, refresh_snapshot=True)
    actor = revalidate_in_flight_authorization(
        db,
        actor,
        required_any_modules=("dashboard", "inventario", "reportes"),
        required_feature="enterprise_alerts",
    )
    state = db.get(TenantAlertState, clean_key)
    now = utcnow()
    if state is None:
        state = TenantAlertState(
            alert_key=clean_key,
            is_read=payload.is_read,
            read_by=actor.username if payload.is_read else "",
            read_at=now if payload.is_read else None,
        )
        db.add(state)
    else:
        state.is_read = payload.is_read
        state.read_by = actor.username if payload.is_read else ""
        state.read_at = now if payload.is_read else None
    db.commit()
    db.refresh(state)
    return {
        "alert_key": state.alert_key,
        "is_read": state.is_read,
        "read_by": state.read_by or None,
        "read_at": as_utc(state.read_at).isoformat() if state.read_at else None,
    }
