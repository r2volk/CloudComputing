# Gestión de Inventario SaaS

Plataforma SaaS multiempresa para la gestión de inventario, almacenes, movimientos y reportes operativos y ejecutivos.

## Arquitectura general

- **Backend:** FastAPI (`backend/app/main.py`) con autenticación JWT en cookies `HttpOnly` (`SameSite=Strict`), aislamiento de base de datos por empresa (`database-per-tenant`) y catálogo central en `backend/app/platform.py`.
- **Frontend:** React + Vite + TypeScript + Tailwind CSS v4 (`frontend/`).
- **Motor de base de datos:** SQLite por defecto en desarrollo (`SQLITE_PATH`) o MySQL 8.4 multiempresa (consulta [MYSQL.md](MYSQL.md)).

---

## Planes comerciales vigentes

| Plan | Precio mensual | Usuarios | Productos | Almacenes | Alcance principal |
| --- | --- | ---: | ---: | ---: | --- |
| **Básico** | $29 USD/mes | 3 | 500 | 1 | Inventario, movimientos en tiempo real y exportación CSV. |
| **Profesional** | $59 USD/mes | 10 | 2,000 | 3 | Estadísticas operativas, comparativa multi-almacén y exportación PDF. |
| **Empresarial** | $200 USD/mes | 50 | 15,000 | 10 | Suite `/empresa` con analítica histórica, alertas, importación CSV masiva y reportes ejecutivos. |

Los precios, cuotas y beneficios se administran desde el catálogo central (`/api/v1/saas/plans`) y se sincronizan dinámicamente en landing, registro, onboarding y paneles de cliente.

---

## Funcionalidades principales

- **Portal público y onboarding (`/`, `/planes`, `/soporte`, `/crear-cuenta`):** comparativa dinámica de planes, contratación con pago simulado (sin cargos reales), aprovisionamiento automático de base aislada y canal de contacto persistente (`POST /api/v1/saas/contact`) con protección contra bots y abuso.
- **Consola del propietario SaaS (`/admin`):** métricas MRR/ARR con reconstrucción histórica mediante revisiones (marcando meses cerrados con registros legados sin importe como no disponibles en lugar de usar tarifas vigentes), gestión de empresas, planes, suscripciones, consultas de contacto recibidas (`GET/PATCH /api/v1/saas/contact-inquiries`), auditoría y ajustes globales.
- **Panel Básico y Profesional (`/app`):** dashboard, inventario paginado con generación autoritativa de SKU/QR, reutilización y limpieza segura de fotografías ante reintentos/cancelación, aislamiento de estado al cambiar de empresa, almacenes persistentes (`inventory_warehouses`), movimientos, reportes CSV/PDF (según plan), trabajadores por módulos y suscripción.
- **Suite Empresarial (`/empresa`):** 10 secciones ejecutivas con analítica histórica basada en eventos inmutables (`inventory_valuation_events`) y conciliación explícita de activos legados sin evento de apertura, alertas con persistencia de lectura (`tenant_alert_states`), importación masiva atómica CSV, reportes ejecutivos PDF/CSV y seguridad por empresa.

---

## Puesta en marcha local

### 1. Backend

```bash
python3.13 -m venv .venv-mysql
source .venv-mysql/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn backend.app.main:app --reload --port 8000
```

La API escucha en `http://127.0.0.1:8000` (healthcheck en `/health`).

### 2. Frontend

```bash
cd frontend
npm ci
npm run build
npm run dev
```

El frontend de desarrollo escucha en `http://localhost:3001`.

---

## Seguridad e integridad

- Aislamiento estricto por empresa derivado exclusivamente de claims JWT firmados.
- Neutralización de inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`) en todas las exportaciones CSV.
- Control de tasa por IP y correo en login y en formulario de contacto público (`saas_contact_inquiries`).
- Validaciones en servidor traducidas a español y preservación de formularios ante conflictos.

---

## Pruebas automatizadas

```bash
.venv-mysql/bin/python -m pytest tests/test_saas.py -v
npm --prefix frontend run build
```

Consulta [SAAS.md](SAAS.md) y [MYSQL.md](MYSQL.md) para los detalles de multiempresa, migraciones y verificación en MySQL aislado.

## Despliegue y continuidad

[Stockvia en producción](https://stockvia.azurewebsites.net/) se sirve desde Azure App Service.

La configuración observada del App Service, el paquete y el procedimiento de publicación y reversión están en [DEPLOY_AZURE.md](DEPLOY_AZURE.md). El estado de la actualización se registra en [Informe-Fase-7.md](Informe-Fase-7.md).
