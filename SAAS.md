> Actualización: el sistema también aprovisiona empresas en MySQL. Consulta MYSQL.md para la configuración, migración y verificaciones actuales. Las notas históricas de bloqueo de dependencias que siguen ya fueron resueltas.

# Implementación multiempresa

## Arquitectura y conservación de datos

Se usa una base de datos de inventario por empresa. El catálogo central usa la conexión original y agrega únicamente tablas `saas_*` mediante `migrate_catalog()`. No se modifican ni se borran las tablas originales. La operación es idempotente y se ejecuta al iniciar. No se ha ejecutado contra una base existente durante esta implementación.

El inventario original sigue accesible al propietario mediante «Abrir inventario original». No se mueve automáticamente a una empresa ni se le aplican cuotas; es un espacio de compatibilidad que debe asignarse explícitamente si se quiere convertirlo en empresa comercial. Los superadministradores originales conservan acceso como propietarios.

Las nuevas bases se crean en `TENANT_DIRECTORY` (por defecto `backend/tenants`), con categorías y estados iniciales independientes. No se copia el inventario de otras empresas. Los usuarios, SKU, QR, categorías y estados pueden repetirse entre empresas porque las bases son diferentes. El catálogo guarda la URL de cada base; SQLAlchemy permite una futura conexión PostgreSQL, pero el aprovisionamiento automático actual crea SQLite. La conversión de cada base a PostgreSQL requiere un procedimiento posterior de copia y validación, además del driver.

La empresa solo se selecciona en el login por `codigo/usuario` y después desde el JWT firmado. Cabeceras y parámetros no cambian la empresa. Las fotos están en `UPLOAD_DIRECTORY/<empresa>/inventory`, se sirven con autenticación y se resuelven dentro de la carpeta de la empresa. Las cookies ahora usan path `/` para autenticar las imágenes. Al actualizar desde una sesión antigua, conviene cerrar sesión y volver a entrar.

## Planes y suscripciones

Básico: 3 usuarios, 100 productos, 1 ubicación. Profesional: 10, 1000, 3. Empresarial: 50, 10000, 10.

Los límites cuentan todos los usuarios (incluidos los desactivados), todos los activos (incluidos los vendidos) y las ubicaciones distintas no vacías de los activos. Taller y Alquilado también cuentan como ubicaciones: el modelo actual no tiene un catálogo independiente de almacenes. El límite se comprueba al guardar; las transacciones SQLite se serializan para evitar carreras de altas concurrentes. Al bajar un plan no se borra información: se impiden nuevas altas por encima del límite. El panel muestra consumo y límites y se actualiza cada 15 segundos.

Las suscripciones tienen inicio, vencimiento, ciclo mensual/anual y estado; el vencimiento se calcula por mes/año calendario. No se renuevan ni cobran automáticamente. Una empresa suspendida, cancelada, aún no iniciada o vencida pierde acceso a sus endpoints. Se conserva un historial de cambios de suscripción en `saas_subscription_revisions`, consultable por el propietario en `/api/v1/saas/companies/{codigo}/subscriptions`.

## Ejecución

Recomendado: Python 3.12; Node compatible con las versiones del lockfile. Antes de actualizar una instalación real, detener las escrituras y respaldar la base original y uploads.

Desde la raíz del proyecto:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
# Configurar .env a partir de .env.example si aún no existe.
# Configurar SECRET_KEY e INITIAL_ADMIN_* sin publicarlos.
python -m uvicorn backend.app.main:app --reload --port 8000
```

En otra terminal:

```bash
cd frontend
npm ci
# Crear frontend/.env desde el ejemplo si aún no existe.
npm run dev
```

Iniciar sesión con el usuario propietario original (sin prefijo). Crear dos empresas en el panel SaaS, asignarles planes y administradores. Cerrar sesión y entrar como `codigo/usuario` con la contraseña definida al crear la empresa. Crear el mismo SKU en las dos empresas y comprobar que los registros y reportes son independientes. Para administrar usuarios locales, usar Configuración.

## Verificación

```bash
source .venv/bin/activate
python -m pytest tests/test_saas.py -q
npm --prefix frontend run build
```

Las pruebas usan rutas temporales para catálogo, bases y fotos. Cubren IDs ajenos, SKU repetidos entre empresas, cabeceras manipuladas, permisos, escalada a propietario, cuotas, fotos privadas, suspensión, vencimiento y migración repetida.

Estado de esta sesión: sintaxis Python y revisión de espacios verificadas. La ejecución de pruebas está bloqueada en colección porque no está instalado FastAPI; el build está bloqueado porque falta TypeScript. La red no resuelve PyPI/npm y las dependencias necesarias no están en caché. No se debe interpretar esta implementación como verificada funcionalmente hasta ejecutar ambos comandos con las dependencias instaladas.

Pendientes: verificar ejecución real; automatizar aprovisionamiento PostgreSQL; decidir cómo asignar el inventario histórico a una empresa; modelar almacenes como entidad independiente si se necesitan altas/bajas de almacenes vacíos; desplegar y configurar persistencia y copias de seguridad. No se hizo despliegue ni push.
