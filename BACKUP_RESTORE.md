# Sistema de Respaldos, Verificación, Cifrado y Retención (`BACKUP_RESTORE.md`)

**Proyecto:** Plataforma SaaS Multiempresa de Gestión de Inventario  
**Curso:** Cloud Computing y Continuidad — UPN  
**Fase:** Fase 7 (Producción en Azure y recuperación verificada)

---

## 1. Arquitectura de Respaldos Implementada

El sistema de respaldos está implementado en [`backend/app/core/backups.py`](backend/app/core/backups.py), coordinado por la ventana de mantenimiento [`backend/app/core/maintenance.py`](backend/app/core/maintenance.py) + middleware en [`backend/app/main.py`](backend/app/main.py), y operado desde [`backend/scripts/backup_cli.py`](backend/scripts/backup_cli.py) y rutas Owner en [`backend/app/platform.py`](backend/app/platform.py).

### 1.1 Ventana temporal de mantenimiento y coherencia DB ↔ Fotografías
Para evitar instantáneas inconsistentes entre bases de datos y archivos durante respaldos en caliente:
1. Antes de iniciar el volcado, `create_backup` abre `backup_maintenance_window(...)`:
   - Activa `saas_backup_maintenance` (`active=True`, TTL acotado por defecto `180 s`), marca bandera en proceso y adquiere `fcntl.flock(..., LOCK_EX)` tras esperar el drenaje (`drain_timeout=15 s`) de transacciones y escrituras de archivos ya iniciadas.
   - El middleware `backup_maintenance_write_guard` responde **HTTP `503`** (con cabecera `Retry-After: 5`) a nuevas escrituras (`POST`/`PUT`/`PATCH`/`DELETE`) bajo `/api/v1/`, manteniendo operativas las lecturas (`GET /inventario`, `/health`).
   - Al concluir o ante una excepción, `finally` libera los bloqueos y desactiva mantenimiento. Tras una caída del proceso, el sistema operativo cierra sus descriptores y el TTL permite ignorar la marca residual en MySQL. Si el proceso sigue activo, el vencimiento del TTL deja vigente el bloqueo exclusivo de escritura durante toda la captura. El volcado del catálogo sanea `saas_backup_maintenance` a `active=0`.
   - La API, el CLI y la tarea deben usar el mismo volumen y los mismos archivos de bloqueo bajo `UPLOAD_DIRECTORY`. `flock` protege a los procesos que comparten ese dominio de bloqueo. El entorno inicial usa una instancia y un trabajador. Antes de coordinar procesos en distintos hosts, se debe comprobar que el montaje propague ambos bloqueos y rechazo de escrituras después del TTL.
2. Dentro de esa ventana, se captura en una sola corrida:
   - **Catálogo central (`catalog.sql.gz.enc` / `catalog.sqlite.gz.enc`)** con snapshot transaccional consistente (`REPEATABLE READ` + `START TRANSACTION WITH CONSISTENT SNAPSHOT` en MySQL, `.backup()` en SQLite).
   - **Bases dedicadas de cada empresa (`tenants/<company_id>.sql.gz.enc` / `.sqlite.gz.enc`)**, extrayendo las referencias `photo_url` directamente desde el volcado capturado (nunca desde una lectura posterior separada de MySQL vivo).
   - **Fotografías por empresa (`photos/<company_id>.tar.gz.enc` y `photos/legacy.tar.gz.enc`)**.
3. **Verificación real sobre el volcado restaurable (`verify_backup`):**
   - Valida `SHA-256` contra `manifest.json` y `checksums.sha256`, descifra con la clave externa `AES-256-GCM`, comprueba `gzip`/`tar` sin `path traversal`, inspecciona las referencias de fotografías **dentro del SQL/SQLite descifrado** y las cruza contra `photos/<company_id>.tar.gz.enc`. Si falta cualquier fotografía referenciada o falla la firma, marca el respaldo como **`invalid` (`verified=False`)** y bloquea su restauración.

### 1.2 Cifrado AES-256-GCM y saneamiento estricto de credenciales
- **Cifrado autenticado (`INVENC01` + nonce 12 bytes + `AESGCM`):** todos los volcados y archivos tar de fotografías se guardan cifrados en `.enc`.
- **Custodia independiente de claves:** `resolve_backup_encryption_key` carga `BACKUP_ENCRYPTION_KEY` o `BACKUP_ENCRYPTION_KEY_FILE` (fuera de `BACKUP_DIRECTORY`; en desarrollo usa `~/.config/inventario-saas/backup.key` con `0600`) y rechaza expresamente cualquier intento de almacenar la clave dentro del directorio de respaldos. En `environment="production"` es obligatorio suministrar la clave explícitamente.
- **Saneamiento y rechazo de DSN legados (`_sanitize_company_database_url`):**
  - Referencias legadas `mysql*://usuario:clave@host_local:puerto/<esquema>` se sanean automáticamente antes de serializarse en SQL a `mysql-tenant:<esquema>`.
  - Referencias que apunten a otro servidor o no sean saneables de forma segura **hacen rechazar la generación del respaldo** (`ValueError`).
  - `_assert_no_secrets` verifica que no existan secretos configurados ni patrones `scheme://user:pass@` en manifiestos ni en SQL descifrado.
- **Permisos y aislamiento web:** `0700` en directorios, `0600` en archivos `.enc`/`manifest.json`/`checksums.sha256`/clave, `backend/backups/` excluido en `.gitignore`, sin rutas públicas ni restauración web.
- Los paquetes en construcción permanecen en un directorio provisional hasta publicar juntos el manifiesto, los hashes y los archivos cifrados. La verificación descifra en memoria.
- Los directorios y archivos del respaldo usan permisos `0700` y `0600`, respectivamente. Las copias quedan fuera de las rutas públicas y la restauración se ejecuta desde el CLI.

### 1.3 Política de retención segura (`apply_retention_policy`)
Antes de podar, el motor verifica en disco (`verify_backup`) cada paquete:
1. Una copia cuya corrupción se comprueba se separa a `backend/backups/.quarantine/` (`status="corrupted"`) y se excluye de los puntos recuperables. Una clave ausente o distinta suspende la retención y conserva las copias en su sitio.
2. Nunca se elimina la **última copia válida y coherente**.
3. Se conserva protegida al menos **una copia válida cuya restauración haya sido comprobada** (registrada en `.restore_verified.json` y `saas_backup_runs.restore_verified_at` / `saas_recovery_drills`).
4. Por defecto conserva `BACKUP_RETENTION_COUNT = 48` (equivalente a 24 horas con ciclos de 30 minutos) y `BACKUP_RETENTION_DAYS = 30`.

---

## 2. Cliente MySQL TLS, Presupuesto y Automatización

- **TLS compartido (`build_pymysql_ssl_args` en [`backend/app/core/mysql_tenants.py`](backend/app/core/mysql_tenants.py)):** tanto las utilidades de tenant como `backup` y `restore` respetan parámetros TLS de URL (`ssl_mode=VERIFY_IDENTITY|VERIFY_CA|REQUIRED|DISABLED`, `ssl_ca`, `ssl_cert`, `ssl_key`) y variables `MYSQL_SSL_CA` / `MYSQL_SSL_MODE`, aplicando `ssl.CERT_REQUIRED` y verificación de hostname por defecto para hosts `*.mysql.database.azure.com`.
- **Presupuesto de conexiones:** las conexiones directas PyMySQL y de catálogo usadas por `backups.py` adquieren y liberan permisos dentro de `mysql_connection_budget` (`_budgeted_pymysql_connect`, `attach_mysql_budget`). `MYSQL_GLOBAL_CONNECTION_BUDGET` se aplica por proceso, de modo que la API y cualquier CLI concurrente deben repartirse el presupuesto del servidor junto con la reserva operativa.
- **Automatización independiente del navegador:**
  - Script: [`scripts/run_scheduled_backup.sh`](scripts/run_scheduled_backup.sh) (`umask 077`, `--trigger scheduled --apply-retention`).
  - Plantilla `launchd`: [`scripts/com.inventario.saas.backup.plist.example`](scripts/com.inventario.saas.backup.plist.example) con `StartInterval = 1800` (30 minutos, dejando margen ante retrasos o un ciclo fallido respecto al RPO objetivo de 60 minutos).
  - Bucle de apoyo para pruebas aisladas/laboratorio: [`scripts/backup_scheduler_loop.sh`](scripts/backup_scheduler_loop.sh).
  - **Estado operativo:** la programación de Azure funciona con Always On dentro del contenedor del trabajador web. Dos ciclos consecutivos en preproducción exportaron y verificaron copias reales.

### Entorno local y despliegue en Azure

En Azure, la Web App `stockvia` es la única aplicación de producción y ejecuta el programador. `/home/inventario/uploads` conserva las fotografías tras reinicios. La API y el programador coordinan sus bloqueos en el mismo contenedor. Key Vault protege las claves y Blob recibe los respaldos mediante identidad administrada. [Despliegue en Azure](DEPLOY_AZURE.md)
| Componente | Entorno Local (Verificado en Fase 6.1) | Configuración en Azure |
| :--- | :--- | :--- |
| **Aplicación web** | Uvicorn local + Vite | **Azure App Service** con Key Vault para secretos, URLs y clave de cifrado |
| **Base de datos** | MySQL 8.4 Docker (`127.0.0.1:3308`) | **Azure Database for MySQL Flexible Server** con TLS `VERIFY_IDENTITY` y **PITR** activado |
| **Fotografías** | Directorio local `backend/uploads` | Volumen persistente privado de App Service en `/home/inventario/uploads` |
| **Almacenamiento de copias** | `backend/backups/` (`0700`/`0600`) | **Fuera del volumen principal de la app**: **Azure Blob Storage privado** cifrado con retención protegida/inmutable (solo acceso por identidad administrada / SAS mínima) |
| **Programador** | Scripts listos (`30 min`), verificados en entorno aislado | Tarea integrada al inicio de App Service, a los minutos :00 y :30 UTC. Exporta a Blob paquetes verificados. Azure Monitor tiene alertas de fallos de exportación y copias atrasadas. |

---

## 3. Manual CLI (`backend/scripts/backup_cli.py`)
```bash
# Respaldo cifrado AES-256-GCM + verificación + retención segura
.venv-mysql/bin/python -m backend.scripts.backup_cli run --trigger manual --actor admin --apply-retention

# Verificar último respaldo o uno específico (SHA-256 + descifrado + coherencia volcado↔fotos)
.venv-mysql/bin/python -m backend.scripts.backup_cli verify --latest
.venv-mysql/bin/python -m backend.scripts.backup_cli verify --backup-id <backup_id>

# Listar y aplicar retención segura
.venv-mysql/bin/python -m backend.scripts.backup_cli list
.venv-mysql/bin/python -m backend.scripts.backup_cli prune --keep-count 48 --keep-days 30

# Restauración aislada en destino limpio (requiere clave externa configurada)
.venv-mysql/bin/python -m backend.scripts.backup_cli restore <backup_id> \
  --target-url "mysql+pymysql://root:<PASS>@127.0.0.1:3309" \
  --target-catalog "inventario_catalog_restored" \
  --target-prefix "invrest_" \
  --target-uploads "/ruta/limpia/uploads"
```
