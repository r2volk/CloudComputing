# MySQL local y migración de datos

El backend opera con MySQL 8.4 mediante PyMySQL y SQLAlchemy, manteniendo SQLite como respaldo para desarrollo sin servidor externo. El catálogo central y las empresas aprovisionadas residen en esquemas independientes sobre el mismo servidor MySQL (`MYSQL_DATABASE` para el catálogo central y `<MYSQL_TENANT_PREFIX><hash>` por empresa).

## Arranque local

La configuración local se define en `.env` (no versionado). El contenedor Docker de MySQL expone el puerto `3308` en loopback (`127.0.0.1`).

```bash
docker compose up -d mysql
source .venv-mysql/bin/activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

En otra terminal:

```bash
cd frontend
npm ci
npm run dev
```

- Frontend: `http://localhost:3001`
- API y healthcheck: `http://127.0.0.1:8000/health`

## Tablas y migraciones aditivas

Al arrancar en entorno de desarrollo o al conectar con una base de empresa existente (`ensure_tenant_warehouse_table()`):
- El catálogo central ejecuta `migrate_catalog()`, creando tablas nuevas (`saas_contact_inquiries`, etc.) y agregando columnas aditivas faltantes sin alterar datos existentes.
- Cada base de empresa crea de forma segura `inventory_warehouses`, `tenant_alert_states`, `tenant_quota_locks`, `inventory_valuation_events` y la columna `inventory_assets.version` si aún no existen.

## Migración desde SQLite a MySQL

Para migrar un catálogo SQLite y sus empresas a un destino MySQL vacío:

```bash
python -m backend.scripts.migrate_mysql --source /ruta/a/catalogo.sqlite
```

La herramienta exige destino vacío, conserva IDs, hashes, roles, inventario, almacenes, auditoría y revisiones de suscripción, y valida conteos al finalizar.

## Pruebas automatizadas en SQLite y MySQL aislado

```bash
# Suite completa en SQLite temporal aislado
.venv-mysql/bin/python -m pytest tests/test_saas.py -v

# Compilación y verificación de tipos del frontend
npm --prefix frontend run build
```

Para ejecutar la suite completa contra MySQL aislado sin tocar `inventario_catalog` ni las empresas reales (`pacifico`, `andina`, `nexus`), configura `TEST_MYSQL_URL` y `MYSQL_TENANT_PREFIX` apuntando a un catálogo temporal bajo `invtenant_` y elimínalo al concluir.

Las pruebas end-to-end con navegador real (Playwright + Chromium) en `tests/e2e_qa_phase531.py`, `tests/e2e_qa_phase532.py`, `tests/e2e_qa_phase533.py`, `tests/e2e_qa_phase534.py`, `tests/e2e_qa_phase535.py` y `tests/e2e_qa_phase536.py` (integridad catálogo-empresa `Plan → Company → Tenant`, techo físico duro global en `pool_budget.py`, cero retención de conexiones al verificar contraseñas, rutas CSV/upload en worker threads sin bloquear el event loop y revalidación in-flight tras bloqueo) provisionan bases temporales aisladas `invtenant_e2e*`, verifican flujos completos en UI y limpian las bases temporales en el bloque `finally`.

## Configuración recomendada de conexiones para Azure App Service B1 + MySQL B1ms

| Variable de entorno | Valor recomendado (piloto inicial) | Propósito |
| --- | ---: | --- |
| Proceso backend (`uvicorn --workers`) | `1` | Evitar multiplicar pools por worker sobre B1/B1ms |
| `MYSQL_CATALOG_POOL_SIZE` | `4` | Pool base del catálogo central en reposo |
| `MYSQL_CATALOG_MAX_OVERFLOW` | `8` | Ráfaga controlada del catálogo (máx. 12) |
| `MYSQL_TENANT_POOL_SIZE` | `2` | Pool base por empresa activa en reposo |
| `MYSQL_TENANT_MAX_OVERFLOW` | `16` | Ráfaga por empresa ante picos SPA (máx. 18; retorna a 2 en reposo) |
| `MYSQL_POOL_TIMEOUT` | `25` | Espera máxima (segundos) para absorber picos de 15 pestañas SPA sin abortos |
| `MYSQL_POOL_RECYCLE` | `1800` | Reciclado de conexiones inactivas (segundos) |
| `MYSQL_GLOBAL_CONNECTION_BUDGET` | `120` | Techo global del proceso (`6` empresas en ráfaga plena simultánea; deja >50 libres sobre ~171 de B1ms) |
| `MYSQL_TENANT_IDLE_TTL_SECONDS` | `600` | Expulsión segura de pools inactivos sin transacciones activas ni conexiones prestadas |

### Resultado de calibración empírica (15 pestañas SPA reales sobre 14,999 activos)
- **`4+2` (catálogo) / `2+3` (empresa) / `10s`**: tras eliminar dobles checkouts en `dependencies.py` y `platform.py`, superó carga multiempresa de 6 tenants y hasta 8 pestañas SPA simultáneas, pero en 15 pestañas SPA falló con **`97` HTTP `500`** (`readers_200: 2/10`, `56.76s`).
- **`4+6` / `2+12` / `15s` (budget `96`)**: redujo fallos a **`19` HTTP `500`** (`readers_200: 8/10`, `25.42s`; 2 escritores agotaron los `15s` a los `19.99s` y `20.51s`).
- **`4+8` / `2+16` / `25s` (budget `120`)**: mantiene exactamente **`4 + 2×N`** conexiones en reposo (**10 conexiones** para 3 empresas), pico teórico de 3 empresas bajo carga `12 + 3×18 = 66` (< 40% del límite por defecto **171** de Azure B1ms) y absorbe picos de 15 pestañas SPA sin errores. Para cargas menores por empresa puede reducirse `MYSQL_TENANT_MAX_OVERFLOW` y `MYSQL_POOL_TIMEOUT` por variable de entorno sin tocar código.

### Comprobaciones obligatorias antes del despliegue en Azure
1. Verificar el parámetro `max_connections` efectivo de la instancia Azure Database for MySQL Flexible Server B1ms elegida y confirmar reserva libre para administración y monitoreo.
2. Medir con carga multiempresa en el par B1 + B1ms las métricas de conexiones abiertas (`Threads_connected` / `SHOW PROCESSLIST`), latencia p95/p99, ausencia de errores HTTP 500 o timeouts de `QueuePool`, uso de CPU y créditos de ráfaga de B1ms.
3. Ajustar `MYSQL_TENANT_POOL_SIZE` / `MYSQL_GLOBAL_CONNECTION_BUDGET` o escalar nivel si el número de empresas simultáneas activas supera el presupuesto configurado.
