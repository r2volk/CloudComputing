# Implementación multiempresa (SaaS)

> Para la configuración y operación sobre MySQL 8.4 local o externo, consulta [MYSQL.md](MYSQL.md).

## Arquitectura y conservación de datos

Cada empresa cliente utiliza una base de datos aislada e independiente (`tenant_engine`), mientras que el catálogo central (`PlatformSession`) mantiene las tablas `saas_*` mediante migración aditiva e idempotente (`migrate_catalog()`).

Las tablas operativas principales por empresa son:
- `admin_users`, `inventory_categories`, `inventory_states`, `inventory_assets`, `audit_logs`.
- `inventory_warehouses`: catálogo persistente de almacenes y sedes por empresa.
- `tenant_alert_states`: estado de lectura/resolución de alertas por empresa.
- `tenant_quota_locks`: fila transaccional de serialización para altas, importaciones, almacenes, usuarios y cambios de plan.
- `inventory_valuation_events`: libro mayor inmutable de variaciones de stock, disponibilidad y valorización para evitar reconstrucciones retroactivas de meses pasados.

En el catálogo central se incluyen además:
- `saas_plans`, `saas_companies`, `saas_subscription_revisions`, `saas_security_events`, `saas_platform_settings`.
- `saas_contact_inquiries`: almacenamiento persistente de solicitudes comerciales enviadas desde `/soporte`, consultables únicamente por el propietario SaaS.

## Aislamiento y seguridad

- La selección de empresa ocurre únicamente en `/api/v1/auth/login` mediante `codigo/usuario` y en las peticiones posteriores mediante el claim `tenant` del JWT firmado en cookies `HttpOnly` (`path=/`).
- Las fotografías de inventario se almacenan bajo `UPLOAD_DIRECTORY/<empresa>/inventory` y solo se sirven tras validar autenticación y pertenencia al tenant.
- Todas las exportaciones CSV neutralizan celdas potencialmente interpretables como fórmulas de hoja de cálculo (`=`, `+`, `-`, `@`, `\t`, `\r`).

## Planes comerciales y cuotas autoritativas

| Plan | Precio mensual | Usuarios | Productos | Almacenes |
| --- | ---: | ---: | ---: | ---: |
| **Básico** | $29 USD | 3 | 500 | 1 |
| **Profesional** | $59 USD | 10 | 2,000 | 3 |
| **Empresarial** | $200 USD | 50 | 15,000 | 10 |

- Las cuotas se verifican transaccionalmente en el servidor (`enforce_limits` en `backend/app/core/tenancy.py` y `_validate_tenant_fits_plan` compartido por autoservicio, consola del propietario y edición de límites de planes en `backend/app/platform.py`). Toda mutación entre catálogo y empresas respeta un orden estricto de bloqueos (`Plan` → `Company` → `tenant_quota_locks` ordenados por identificador de empresa) y las escrituras sensibles revalidan plan, capacidades y permisos del actor después de obtener el bloqueo (`revalidate_in_flight_authorization`).
- Las consultas de lectura (`GET`) operan sin bloqueos exclusivos bajo InnoDB MVCC; únicamente las escrituras sensibles a cuotas, correlativos, fotografías, estado de alertas o reducciones de plan adquieren el bloqueo transaccional por fila en `tenant_quota_locks` (mantenido hasta el `commit`/`rollback` efectivo de DBAPI), mientras que los endpoints bloqueantes de subida/importación masiva CSV operan en worker threads síncronos sin bloquear el event loop ni retener conexiones durante el hashing/verificación de contraseñas. Toda actualización de inventario exige obligatoriamente `version` (`InventoryUpdate`, rechazando omisiones con `422` y conflictos con `409`).
- El dimensionamiento de conexiones MySQL es configurable por entorno (`MYSQL_CATALOG_POOL_SIZE`, `MYSQL_TENANT_POOL_SIZE`, `MYSQL_GLOBAL_CONNECTION_BUDGET`, `MYSQL_TENANT_IDLE_TTL_SECONDS`, etc.) con techo físico duro por proceso (`GlobalMySQLConnectionBudget` con reserva para catálogo y HTTP `503` acotado ante saturación real) y expulsión segura LRU/TTL únicamente sobre motores inactivos sin transacciones ni conexiones activas.
- Al descender de plan se valida que el consumo real actual de usuarios, productos y almacenes quepa en el plan destino (devolviendo HTTP `409` en caso contrario).
- Las renovaciones y cambios de plan registran `SubscriptionRevision` inmutables (con pagos simulados mediante `card_sim`, `transfer_sim` o `order_sim`), permitiendo reconstruir el MRR histórico desde el momento en que existen registros con `amount_usd`.
- **Alcance sobre registros legados:** si existen revisiones legadas de meses cerrados sin importe (`amount_usd IS NULL`) o activos migrados sin evento de apertura (`InventoryValuationEvent`), el sistema **no** sustituye tarifas actuales para meses pasados (marca el mes como dato histórico no disponible/incompleto) y concilia el saldo inicial de activos legados desde su fecha de creación señalando explícitamente que variaciones previas a la adopción del libro mayor no son reconstruibles.
- La asignación de SKU y código QR es autoritativa en el servidor (`GET /api/v1/inventario/siguiente-identificador` y `POST /api/v1/inventario`), con reintentos seguros ante concurrencia y paginación.
- La subida de fotografías reutiliza la imagen cargada al reintentar tras un error de validación/conflicto y elimina archivos temporales no referenciados al cancelar (`DELETE /api/v1/inventario/fotos`), sin borrar fotos asociadas a productos guardados.

## Verificación

```bash
.venv-mysql/bin/python -m pytest tests/test_saas.py -v
npm --prefix frontend run build
```

Las pruebas unitarias e de integración cubren aislamiento cruzado, cuotas máximas y descensos bloqueados, aprovisionamiento público con rollback, sincronización de catálogo, analítica histórica inmutable, neutralización CSV, formulario de contacto y seguridad de roles.
