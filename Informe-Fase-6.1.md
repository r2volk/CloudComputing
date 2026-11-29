# Informe de Fase 6.1: Cierre de Concurrencia, Custodia, Retención y Preparación para Azure (`Informe-Fase-6.1.md`)

**Proyecto:** Plataforma SaaS Multiempresa de Gestión de Inventario  
**Curso:** Cloud Computing y Continuidad — UPN  
**Referencia de auditoría:** [`Verificacion-QA-Fase-6-20261128-211538/Informe-QA-Fase-6.md`](../Verificacion-QA-Fase-6-20261128-211538/Informe-QA-Fase-6.md)  
**Estado:** Implementado y verificado localmente (listo para iniciar despliegue en Azure Fase 7)

---

## 1. Hallazgos Resueltos en la Fase 6.1

1. **Respaldos coherentes mediante ventana de mantenimiento en backend:**
   - Implementada coordinación de mantenimiento en [`backend/app/core/maintenance.py`](backend/app/core/maintenance.py) (`backup_maintenance_window`, tabla `saas_backup_maintenance` con TTL acotado, contador de escrituras en curso + `fcntl.flock` entre hilos/procesos) e integrada mediante middleware `backup_maintenance_write_guard` en [`backend/app/main.py`](backend/app/main.py).
   - Durante la captura del respaldo: las nuevas escrituras (`POST`/`PUT`/`PATCH`/`DELETE` bajo `/api/v1/`) reciben **HTTP `503`** con `Retry-After: 5`; las lecturas (`GET`) y `/health` permanecen activas; las operaciones ya en vuelo drenan antes de volcar.
   - Recuperación garantizada ante excepciones/cancelaciones (`finally:`) y expiración por TTL (`expires_at`), evitando que el sistema quede atascado en mantenimiento; además los volcados de catálogo y `restore_backup` sanean `saas_backup_maintenance.active = 0` para que ningún entorno restaurado arranque bloqueado.
   - `verify_backup` descifra cada paquete y comprueba las referencias `photo_url` **directamente desde el volcado SQL/SQLite restaurable** frente al `.tar.gz.enc` de fotografías; si falta cualquier foto, marca el respaldo como **`invalid`** (`verified=False`) y aborta su restauración.

2. **Retención segura y cuarentena de copias inválidas:**
   - `apply_retention_policy` ejecuta `verify_backup` real en disco sobre cada paquete antes de podar (no confía solo en filas de catálogo ni fechas).
   - Mueve paquetes alterados, corruptos o incoherentes a `.quarantine/` (`status="corrupted"`).
   - Protege incondicionalmente la **última copia válida** y la **última copia válida cuya restauración haya sido comprobada** (registrada en `saas_backup_runs.restore_verified_at` y `.restore_verified.json`), verificando el escenario donde la copia más nueva fue manipulada y la anterior válida se conserva.

3. **Protección de credenciales, saneamiento de DSN legados y cifrado AES-256-GCM:**
   - `_sanitize_company_database_url` convierte referencias legadas del mismo servidor (`mysql*://user:pass@host:puerto/esquema`) a `mysql-tenant:<esquema>` antes de serializar SQL, y **rechaza** cualquier DSN externo o no saneable (`ValueError`). `_assert_no_secrets` bloquea patrones `scheme://user:pass@` y secretos configurados en manifiestos y volcados.
   - Todos los volcados SQL/SQLite y archivos de fotos se cifran con **`AES-256-GCM`** (`.enc`, cabecera `INVENC01`) usando clave externa (`BACKUP_ENCRYPTION_KEY` / `BACKUP_ENCRYPTION_KEY_FILE`, o `~/.config/inventario-saas/backup.key` con `0600` en desarrollo), prohibiendo guardar la clave dentro de `BACKUP_DIRECTORY`. En `environment="production"` es obligatorio suministrar la clave explícitamente.

4. **Preparación del cliente MySQL para Azure:**
   - [`backend/app/core/mysql_tenants.py`](backend/app/core/mysql_tenants.py) incorpora `build_pymysql_ssl_args` y `strip_ssl_query_params` respetando `ssl_mode` (`VERIFY_IDENTITY`, `VERIFY_CA`, `REQUIRED`, `DISABLED`), `ssl_ca`, `ssl_cert`, `ssl_key`, variables `MYSQL_SSL_CA` / `MYSQL_SSL_MODE` y habilitando validación estricta de certificado + hostname para `*.mysql.database.azure.com`.
   - `backups.py` usa conexiones presupuestadas (`_budgeted_pymysql_connect` y `attach_mysql_budget`) contabilizadas dentro de `mysql_connection_budget` (`MYSQL_GLOBAL_CONNECTION_BUDGET`).

5. **Automatización y alineación documental honesta:**
   - [`scripts/com.inventario.saas.backup.plist.example`](scripts/com.inventario.saas.backup.plist.example) ajustado a **`StartInterval = 1800` (30 minutos)** con retención por defecto de **`48` copias** (`24 h`), [`scripts/run_scheduled_backup.sh`](scripts/run_scheduled_backup.sh) y [`scripts/backup_scheduler_loop.sh`](scripts/backup_scheduler_loop.sh) verificados en entorno aislado sin depender de navegador abierto.
   - Actualizados [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md), [`SEGURIDAD_ISO27001.md`](SEGURIDAD_ISO27001.md) (corrigiendo `A.5.12`, `A.5.30` y `A.8.13` a **Parcialmente implementado** según evidencia real y manteniendo declaración explícita de no certificación ISO 27001), [`PLAN_CONTINUIDAD_BCP.md`](PLAN_CONTINUIDAD_BCP.md), [`PLAN_RECUPERACION_DRP.md`](PLAN_RECUPERACION_DRP.md) e [`Informe-Fase-6.md`](Informe-Fase-6.md).

---

## 2. Mediciones RTO / RPO y Evidencia en Entorno Local

- **Mediciones independientes de Codex (conservadas):**
  - Recuperación funcional completa: **`26,195 s`** (primer `/health` en **`25,235 s`**, restauración `22,104 s`, respaldo **`0,377 s`**).
  - Pérdida de registro post-respaldo: **`1` registro**, con límite superior estimado de antigüedad del punto de recuperación de **`7,62 s`** (`7,617625 s`).
- **Simulacro DRP E2E Fase 6.1 ([`tests/e2e_qa_phase6_drp.py`](tests/e2e_qa_phase6_drp.py)) con MySQL 8.4 desechable (`3309`), cifrado `AES-256-GCM` con clave externa y Playwright Chromium (`drp-20261129T031953Z-80ca0ec0`):**
  - Respaldo (`bkp-20261129T031646Z-4eb69ae3`): **`0,204 s`**, `3` bases, `1` foto, `10,407` bytes, `verified: true`, `db_photo_coherent: true`.
  - Restauración CLI: **`11,914 s`** + arranque Uvicorn **`1,857 s`** = **`13,771 s`** técnicos CLI + puerto (`2` empresas, `1` foto PNG byte a byte, RBAC `403`, aislamiento cruzado `404`, `0` errores de página en `/admin/seguridad` y `/empresa/seguridad`).
- **Aclaración operativa:** El **RPO de 60 minutos** continúa siendo un **objetivo operativo** hasta activar y verificar el job programado en **Azure** (Fase 7).

### Evidencia en el entorno local en vivo (`127.0.0.1:3308` / `127.0.0.1:8000`)
- Respaldo cifrado `AES-256-GCM` generado y verificado: **`bkp-20261129T031948Z-0ada1dae`** (`0,234 s`, `12,213` bytes, `4` bases: `inventario_catalog`, `andina`, `nexus`, `pacifico`, `verified: true`), con copias antiguas sin cifrar separadas en `.quarantine/`.
- Clave externa verificada en `~/.config/inventario-saas/backup.key` (`0600`), permisos `0700`/`0600` en `backend/backups/`.
- Panel `/admin/seguridad` comprobado en Playwright Chromium (`0` errores) y vista aislada de `nexus` (`last_recovery_drill: null`) verificada.
- Empresas `andina`, `nexus` y `pacifico` conservadas intactas.

---

## 3. Pruebas Ejecutadas Tras el Último Cambio de Código

| Prueba / Verificación | Alcance | Resultado Observado |
| :--- | :--- | :--- |
| **`npm --prefix frontend run build`** | Compilación TypeScript + Vite producción (`2384` módulos) | **Exitoso** (`✓ built in 927ms`, `0` errores) |
| **`pytest tests/test_saas.py -v` (SQLite)** | Suite completa `57` pruebas (Fases 1–5, 6 y 6.1) | **`56 passed, 1 skipped`** (`test_sqlite_copy_preserves_data_and_sources` omitida sin BD SQLite heredada), **`0` fallos** |
| **`pytest tests/test_saas.py -k phase6 -v` (MySQL 8.4)** | `8` pruebas Fase 6 + 6.1 contra `127.0.0.1:3308` en esquemas temporales `invtenant_qa61cat_*` / `invtenant_qa61t_*` (con `TEST_MYSQL_URL`) | **`8 passed`**, **`0` fallos** *(corrida previa completa en MySQL había aprobado `56/57` antes del ajuste de ruta MySQL en `test_phase61_safe_retention...`)* |
| **`tests/e2e_qa_phase6_drp.py`** | DRP completo MySQL `3309` + cifrado `AES-256-GCM` + CLI + Playwright Chromium | **`status: passed`**, **`0` errores de página** |
| **Control CLI / Script programado** | `backup_scheduler_loop.sh` (2 ciclos aislados sin navegador), `backup_cli run/verify/list/record-drill` | **Exitoso** (archivos `INVENC01` `AES-256-GCM`, retención aplicada) |
