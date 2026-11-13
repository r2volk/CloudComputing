# MySQL local y migración de datos

El backend usa MySQL 8.4 mediante PyMySQL, sin instalar MySQL en macOS. El catálogo central y el inventario histórico utilizan MYSQL_DATABASE. Cada empresa nueva utiliza otra base del mismo servidor; su nombre se calcula con un hash y MYSQL_TENANT_PREFIX. El catálogo almacena un identificador de base, sin duplicar la contraseña. La selección sigue dependiendo del JWT firmado. SQLite continúa disponible para desarrollo.

## Arranque local

La configuración local ya está en `.env` (no versionado), con credenciales aleatorias para MySQL. No cambies estas contraseñas esperando que cambien las de un volumen ya inicializado: Compose solo crea cuentas en la primera inicialización. El archivo `.env.mysql.example` describe los nombres necesarios para una instalación nueva. Conserva SECRET_KEY e INITIAL_ADMIN_* de tu configuración anterior.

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

Panel: http://127.0.0.1:3001. Salud de la API: http://127.0.0.1:8000/health. El puerto MySQL local es 3308, limitado a loopback. El proyecto Compose `inventario-saas` tiene su propia red y volumen `inventario-saas_mysql_data`. Detener con `docker compose stop`; no eliminar el volumen si quieres conservar los datos.

Para preparar el entorno Python en otra computadora: `python3.13 -m venv .venv-mysql`, activarlo e instalar `pip install -r requirements-dev.txt`.

## Copia segura desde SQLite

Se ejecutó una copia de `backend/inventario.db` al catálogo MySQL local. No se eliminaron ni sobrescribieron bases SQLite. No había empresas SQLite registradas en ese catálogo al copiarlo. Las imágenes permanecen en sus carpetas originales.

La herramienta también copia bases SQLite de empresas registradas, conservando IDs, hashes de contraseñas, roles, inventario, auditoría, planes y revisiones de suscripción. Exige un destino completamente vacío, crea tablas, copia por orden de dependencias y verifica conteos. Se probó una copia con dos empresas, datos de inventario y verificaciones SHA-256 de los archivos origen.

Para otra migración, detener escrituras y hacer respaldo primero. Configurar un catálogo MySQL NUEVO y un MYSQL_TENANT_PREFIX nuevo y ejecutar antes de iniciar la API:

```bash
python -m backend.scripts.migrate_mysql --source /ruta/a/catalogo.sqlite
```

Si el destino contiene datos, se rechaza. Si falla a mitad de proceso, se conservan los datos origen y pueden quedar bases nuevas parciales en destino: inspeccionarlas y elegir otro destino vacío para reintentar. La herramienta no borra ni limpia automáticamente bases. No es una herramienta de sincronización entre dos instalaciones activas.

## Pruebas

```bash
python -m pytest tests/test_saas.py -q
python -m backend.scripts.test_mysql
npm --prefix frontend run build
```

El primer comando comprueba SQLite; el segundo crea bases MySQL de prueba con un prefijo aleatorio, separado del catálogo real, y ejecuta las mismas pruebas más la migración. No elimina automáticamente esas bases, para evitar operaciones destructivas. Los bloqueos transaccionales por empresa en MySQL serializan comprobación y escritura de cuotas.

## Servidor MySQL externo

Configurar MYSQL_HOST, MYSQL_PORT, MYSQL_DATABASE, MYSQL_USER, MYSQL_PASSWORD y MYSQL_TENANT_PREFIX. Alternativamente DATABASE_URL_OVERRIDE acepta una URL SQLAlchemy `mysql+pymysql` con `charset=utf8mb4`; tiene prioridad sobre las variables anteriores. Para TLS puedes añadir los parámetros de conexión `ssl_ca`, `ssl_cert` y `ssl_key` en la URL, según los requisitos del servidor. No publicar esa URL ni el archivo .env.

La cuenta de aplicación necesita permisos sobre el catálogo y permiso para crear y usar las bases dentro del prefijo reservado a esta aplicación. El script `docker/mysql/init.sh` configura esos permisos exclusivamente en el contenedor local. En un servidor externo, el administrador debe concederlos; no se requiere ni se utiliza la cuenta root para ejecutar FastAPI. MYSQL_ROOT_PASSWORD se usa solo para inicialización/administración de Docker. Deben conservarse también SECRET_KEY, CORS_ORIGINS, UPLOAD_DIRECTORY y las demás variables propias de la aplicación.

Para regresar a SQLite en desarrollo, quitar DATABASE_URL_OVERRIDE y dejar MYSQL_PASSWORD vacío; SQLITE_PATH y TENANT_DIRECTORY vuelven a determinar las rutas. Cada catálogo conserva sus propias empresas: no cambiar de motor sin copiar el catálogo correspondiente.

## Resultado verificado

- MySQL: 10 pruebas aprobadas.
- SQLite: 9 aprobadas; la prueba exclusiva de migración a MySQL se omite.
- React/TypeScript: compilación de producción aprobada.
- CRUD de inventario, PDF, CSV, permisos, aislamiento, cuotas, suspensión y migración comprobados.
- Backend y frontend responden localmente; `/health` comprueba una consulta SQL real.

Las dependencias emiten avisos de deprecación de AnyIO y python-jose; no fueron fallos de las pruebas.
