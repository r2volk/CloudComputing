# Informe de Fase 6: Seguridad, Respaldos, Recuperación y Continuidad del Negocio (`Informe-Fase-6.md`)

**Proyecto:** Plataforma SaaS Multiempresa de Gestión de Inventario  
**Curso:** Cloud Computing y Continuidad — UPN  
**Estado:** Implementado en Fase 6 y cerrado con correcciones en [Informe-Fase-6.1.md](Informe-Fase-6.1.md)

> **Nota de cierre tras verificación independiente:** La primera evaluación independiente de Codex rechazó la Fase 6 por concurrencia entre volcado y sustitución de fotos, falta de separación entre retención y copias corruptas, ausencia de cifrado/saneamiento de DSN legados y sobreestimación de estados ISO 27001 (`A.5.12`, `A.5.30`, `A.8.13`). Todos esos hallazgos fueron corregidos en la **Fase 6.1** y documentados en [`Informe-Fase-6.1.md`](Informe-Fase-6.1.md).

---

## 1. Resumen Ejecutivo

Tras la aprobación funcional de la Fase 5.2 (vía verificación independiente de la Fase 5.3.7), en la **Fase 6** se diseñó, implementó y validó un sistema real, verificable y proporcional de **respaldos consistentes, verificación criptográfica `SHA-256`, retención automática, automatización fuera del navegador, recuperación aislada (DRP), monitoreo en paneles Owner/Empresarial y documentación ISO/IEC 27001:2022, BCP y DRP**.

Todo el desarrollo y pruebas destructivas de recuperación se ejecutaron en **entornos aislados y contenedores desechables**, conservando intactas las empresas reales del entorno local (`andina`, `nexus` y `pacifico`) y sin modificar infraestructura ni despliegue en Azure.

---

## 2. Verificación del Entorno Local

- **Motor y servidor en vivo:** MySQL 8.4 Docker en `127.0.0.1:3308` + Uvicorn (`backend.app.main:app`) en `127.0.0.1:8000` + Frontend Vite en `http://localhost:3001`.
- **Migraciones aditivas confirmadas en `inventario_catalog`:**
  `admin_users`, `audit_logs`, `inventory_assets`, `inventory_categories`, `inventory_states`, `inventory_valuation_events`, `inventory_warehouses`, **`saas_backup_runs`**, `saas_companies`, `saas_contact_inquiries`, **`saas_pending_tenant_cleanup`**, `saas_plans`, `saas_platform_settings`, **`saas_recovery_drills`**, `saas_security_events`, `saas_subscription_revisions`, `tenant_alert_states`, `tenant_quota_locks`.
- **Salud y catálogo oficial:**
  - `GET /health` → `200 {"status": "ok"}`.
  - `GET /api/v1/saas/public-plans` → planes oficiales intactos: Básico (`$29`, `500` productos, `3` usuarios, `1` almacén), Profesional (`$59`, `2000`/`10`/`3`), Empresarial (`$200`, `15000`/`50`/`10`).
- **Empresas locales conservadas intactas:**
  - `andina` (`professional`, `active`, `0` activos, `0` almacenes, `1` usuario).
  - `nexus` (`enterprise`, `active`, `0` activos, `1` almacén, `1` usuario).
  - `pacifico` (`basic`, `active`, `0` activos, `0` almacenes, `1` usuario).

---

## 3. Solución Técnica Implementada

### 3.1 Motor de respaldos coherente (`backend/app/core/backups.py`)
- **Snapshot consistente:** MySQL `REPEATABLE READ` + `START TRANSACTION WITH CONSISTENT SNAPSHOT` sobre catálogo central + todas las bases dedicadas de empresas (`tenants/*.sql.gz`) y SQLite `.backup()` para suite local SQLite.
- **Fotografías y coherencia:** archivo `.tar.gz` por empresa de `UPLOAD_DIRECTORY/<company_id>/inventory/` + validación de referencias DB↔fotos (`missing_referenced_photos`).
- **Integridad y seguridad:** `manifest.json` + `checksums.sha256` verificables, detección de manipulación (`verify_backup`), rechazo de secretos en metadatos (`_assert_no_secrets`), permisos `0700`/`0600`, exclusión de `backend/backups/` en `.gitignore` y sin endpoints web públicos ni restauración destructiva desde la UI.
- **Restauración controlada segura (`restore_backup`):** verifica `SHA-256` antes de restaurar, prohíbe sobrescribir el catálogo activo sin bandera explícita, actualiza `saas_companies.database_url` en destino y registra el metadato verificado del respaldo restaurado en `saas_backup_runs`.

### 3.2 CLI y Automatización Independiente
- CLI: [`backend/scripts/backup_cli.py`](backend/scripts/backup_cli.py) con subcomandos `run`, `verify`, `list`, `prune`, `restore` y `record-drill`.
- Programador desacoplado del navegador: [`scripts/run_scheduled_backup.sh`](scripts/run_scheduled_backup.sh) + plantilla `launchd` [`scripts/com.inventario.saas.backup.plist.example`](scripts/com.inventario.saas.backup.plist.example).
- Política de retención configurable en [`backend/app/core/config.py`](backend/app/core/config.py) (`14` copias / `30` días).

### 3.3 Conexión Real con Dashboards Owner y Empresarial (sin rediseño visual)
- **Owner (`/admin/seguridad` — [`SecuritySection.tsx`](frontend/src/components/owner/sections/SecuritySection.tsx)):**
  - Consumo real de `GET /api/v1/saas/security`, botón de respaldo manual (`POST /api/v1/saas/backups/run`) y verificación `SHA-256` por fila (`POST /api/v1/saas/backups/{backup_id}/verify`).
  - Muestra último respaldo exitoso, tamaño, duración, cantidad de bases/fotos, resumen `SHA-256`, retención, historial tabular y métricas reales de la última prueba DRP.
- **Empresarial (`/empresa/seguridad` — [`EnterpriseSecuritySection.tsx`](frontend/src/components/enterprise/sections/EnterpriseSecuritySection.tsx)):**
  - Consumo estricto de `GET /api/v1/saas/enterprise/security`, mostrando únicamente la tajada de respaldo propia de la empresa autenticada (`backup_id`, fecha, tamaño propio, fotos, coherencia, `sql_sha256`, `photos_sha256` y resumen del último simulacro DRP), bloqueando cualquier fuga de datos entre empresas.

---

## 4. Simulacro Real DRP y Métricas RTO / RPO

Ejecución real mediante [`tests/e2e_qa_phase6_drp.py`](tests/e2e_qa_phase6_drp.py) sobre contenedor MySQL 8.4 desechable (`127.0.0.1:3309`) + Playwright Chromium:

| Concepto | Valor Objetivo | Valor Medido en Entorno Local (Simulacro DRP) |
| :--- | :--- | :--- |
| **RTO** | **≤ 15 minutos** | **`15.776 segundos`** (`13.489 s` restauración CLI + `2.287 s` arranque Uvicorn) |
| **RPO** | **≤ 60 minutos** | **`1` registro sintético post-respaldo (`DRP-RPO-POST`) perdido** al restaurar al punto del snapshot (`bkp-20261129T014958Z-2033bb1c`, creado en `0.107 s`) |
| **Cobertura validada** | SQL + Fotos + API + RBAC + Aislamiento + UI | `2` empresas, `3` bases MySQL, `1` foto PNG idéntica byte a byte, RBAC `Consulta` bloqueado (`HTTP 403`), aislamiento foto (`HTTP 404`), `/admin/seguridad` y `/empresa/seguridad` verificados en Chromium con `0` errores de página. |

> **Aclaración metodológica:** Los valores medidos reflejan únicamente el volumen de prueba y hardware local. No representan garantía automática de tiempos en Azure.

### Evidencia en vivo en `inventario_catalog` (`127.0.0.1:3308`)
- Respaldo manual CLI: `bkp-20261129T015121Z-3991b4e1` (`0.3 s`, `10,434` bytes, `4` bases, `verified: true`).
- Respaldo programado (`scripts/run_scheduled_backup.sh`): `bkp-20261129T015153Z-c27ead3e` (`0.201 s`, `11,396` bytes, `4` bases, `verified: true`).
- Registro oficial del simulacro en catálogo: `drp-20261129T015127Z-459a128d` (`status: passed`).

### Resultados de Pruebas Finales (tras el último cambio de código)
- **`npm --prefix frontend run build`:** `vite build` (`2384` módulos, `✓ built in 1.02s`, `0` errores TypeScript).
- **`pytest tests/test_saas.py -v` (SQLite):** `50 passed, 1 skipped` (`test_sqlite_copy_preserves_data_and_sources`, omitida cuando no existe BD SQLite heredada), `0` fallos.
- **`pytest tests/test_saas.py -v` (MySQL 8.4 aislado en esquemas temporales `invtenant_qa6cat_*`/`invtenant_qa6t_*`):** `50 passed, 1 skipped`, `0` fallos.
- **`tests/e2e_qa_phase6_drp.py` (Docker MySQL 8.4 desechable `3309` + Playwright Chromium):** `status: passed`, RTO observado `15.776 s`, `0` errores de página.

---

## 5. Documentación Entregada y Controles ISO/IEC 27001:2022

- [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md): Arquitectura de respaldos, CLI, retención, automatización local y diseño objetivo para Azure.
- [`SEGURIDAD_ISO27001.md`](SEGURIDAD_ISO27001.md): Matriz honesta de 10 controles ISO/IEC 27001:2022 (`5` Implementados, `4` Parcialmente implementados, `1` Pendiente/Delegado), aclarando explícitamente que **no existe certificación formal**.
- [`PLAN_CONTINUIDAD_BCP.md`](PLAN_CONTINUIDAD_BCP.md): BIA, procesos críticos, roles, escenarios de continuidad y tabla comparativa RTO/RPO.
- [`PLAN_RECUPERACION_DRP.md`](PLAN_RECUPERACION_DRP.md): Procedimiento técnico CLI paso a paso, checklist de validación y evidencia real del simulacro.

---

## 6. Archivos Creados / Modificados en Fase 6

- **Backend:**
  - [`backend/app/core/config.py`](backend/app/core/config.py)
  - [`backend/app/core/backups.py`](backend/app/core/backups.py) *(nuevo)*
  - [`backend/app/platform.py`](backend/app/platform.py)
  - [`backend/scripts/backup_cli.py`](backend/scripts/backup_cli.py) *(nuevo)*
- **Frontend:**
  - [`frontend/src/types/ownerDashboard.ts`](frontend/src/types/ownerDashboard.ts)
  - [`frontend/src/types/enterpriseDashboard.ts`](frontend/src/types/enterpriseDashboard.ts)
  - [`frontend/src/lib/ownerApi.ts`](frontend/src/lib/ownerApi.ts)
  - [`frontend/src/pages/OwnerDashboardPage.tsx`](frontend/src/pages/OwnerDashboardPage.tsx)
  - [`frontend/src/components/owner/sections/SecuritySection.tsx`](frontend/src/components/owner/sections/SecuritySection.tsx)
  - [`frontend/src/components/enterprise/sections/EnterpriseSecuritySection.tsx`](frontend/src/components/enterprise/sections/EnterpriseSecuritySection.tsx)
- **Operación, Pruebas y Configuración:**
  - [`.gitignore`](.gitignore)
  - [`scripts/run_scheduled_backup.sh`](scripts/run_scheduled_backup.sh) *(nuevo)*
  - [`scripts/com.inventario.saas.backup.plist.example`](scripts/com.inventario.saas.backup.plist.example) *(nuevo)*
  - [`tests/test_saas.py`](tests/test_saas.py)
  - [`tests/e2e_qa_phase6_drp.py`](tests/e2e_qa_phase6_drp.py) *(nuevo)*
- **Documentación:**
  - [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md), [`SEGURIDAD_ISO27001.md`](SEGURIDAD_ISO27001.md), [`PLAN_CONTINUIDAD_BCP.md`](PLAN_CONTINUIDAD_BCP.md), [`PLAN_RECUPERACION_DRP.md`](PLAN_RECUPERACION_DRP.md), [`Informe-Fase-6.md`](Informe-Fase-6.md).

---

## 7. Prerrequisitos para la Fase 7 (Despliegue en Azure)

1. Provisionar **Azure Database for MySQL Flexible Server** con backups automáticos y PITR habilitado, aplicando el catálogo inicial y prefijo de empresas.
2. Provisionar **Azure Blob Storage privado** (sin acceso público anónimo) para almacenar paquetes exportados por `backup_cli.py` y sincronización de fotografías en producción.
3. Configurar variables de entorno productivas (`SECRET_KEY`, `MYSQL_*`, `UPLOAD_DIRECTORY`, `BACKUP_DIRECTORY`, `BACKUP_RETENTION_*`) en Azure Container Apps / Key Vault.
4. Configurar **Azure Container Apps Job** o **Runbook** programado ejecutando `backup_cli.py run --trigger scheduled --apply-retention`.
5. Repetir un simulacro DRP equivalente contra una base temporal en Azure antes del pase final.
