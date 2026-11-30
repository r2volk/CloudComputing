# Despliegue en Azure

## Infraestructura comprobada

La suscripción Azure for Students tiene un App Service Linux B1 y un servidor MySQL Flexible Server 8.4 B1ms en Chile Central, dentro de `CC-inventario-saas`. La aplicación de producción `stockvia` usa Python 3.12, HTTPS y un trabajador Uvicorn. Sus fotografías residen en `/home/inventario/uploads`. El servidor MySQL exige TLS y conserva respaldos nativos durante siete días. El límite observado por SQL fue de 171 conexiones. [Sitio público](https://stockvia.azurewebsites.net/)

La preproducción usa una segunda Web App en el **mismo plan B1** y un catálogo con credenciales y prefijo separados en el MySQL existente. La aplicación de pruebas deniega el acceso público por defecto y quedó detenida tras la validación. B1 carece de slots. Las Web Apps `stockvia`, `inventario-saas-cloud-upn` y `inventario-saas-upn-preprod` comparten la misma instancia del plan. En operación ordinaria solo `stockvia` está activa. [Slots de App Service](https://learn.microsoft.com/en-us/azure/app-service/deploy-staging-slots) · [Costos del plan](https://learn.microsoft.com/en-us/azure/app-service/overview-manage-costs)

La custodia usa Key Vault Standard `invupn-kv-9cf69b3b` y StorageV2 LRS `invupnbackup9cf69b3b`. Cada aplicación usa su identidad asignada por el sistema, una versión de clave de cifrado propia y un contenedor privado distinto. El almacenamiento rechaza el acceso anónimo y las claves compartidas. La inmutabilidad protege cada copia durante siete días y el borrado temporal conserva objetos y contenedores siete días.

## Preparar el paquete y la migración

```bash
npm --prefix frontend run build
python3 scripts/package_azure.py --output /ruta/privada/candidate.zip
```

El paquete usa una lista permitida y contiene el backend, dependencias, el frontend compilado y las herramientas de migración y respaldo. Registrar su SHA-256 antes de publicar. FastAPI sirve React y las rutas SPA. El arranque en producción exige el esquema preparado y deja la migración a una operación explícita. Ejecutar con la conexión del entorno ya cargada mediante un mecanismo de secretos.

Si Oryx se detiene al resolver el SDK, preparar las dependencias como ruedas Linux x86-64 para Python 3.12 mediante `pip install --target` con `--platform manylinux2014_x86_64 --python-version 3.12 --implementation cp --abi cp312 --only-binary=:all: --no-compile`. Pasar el directorio a `package_azure.py --python-packages`, usar `scripts/azure_start.sh` y desactivar el build remoto para ese paquete. El ZIP contiene bibliotecas de producción en `.python_packages` y excluye entornos virtuales.

Para publicar fuera de `wwwroot`, envolver el ZIP anterior con `scripts/bootstrap_azure_package.py --release <zip> --output <zip-arranque>`. Cargar el envoltorio mediante Kudu autenticado con Microsoft Entra hacia un directorio de revisión distinto en `/home/site`. El comando de arranque usa la ruta absoluta de `scripts/azure_start.sh` dentro de esa revisión. El envoltorio valida SHA-256 y descomprime en el contenedor. La reversión selecciona el arranque y los ajustes anteriores, conservados en un paquete cifrado. [API REST de Kudu](https://github.com/projectkudu/kudu/wiki/rest-api)

```bash
python -m backend.scripts.migrate_deployment --expect-catalog <catalogo>
python -m backend.scripts.migrate_deployment --expect-catalog <catalogo> --apply
```

El primer comando inspecciona el catálogo y las bases registradas. El segundo crea tablas faltantes y agrega columnas conservando los valores existentes. Repetir la inspección y comparar las huellas de las columnas originales antes de reabrir escrituras. El script histórico `backend/scripts/migrate_azure.py` copia datos locales a un destino vacío y se reserva para ese escenario.

## Condiciones para publicar y revertir

1. Conservar el artefacto Oryx anterior, su configuración cifrada y un respaldo restaurable del catálogo, las empresas y las fotografías. Tomar la copia final en la ventana de corte y conservar la clave privada aparte. Suspender el cambio si hay referencias de fotos que no coinciden.
2. Mantener una instancia y `uvicorn --workers 1`. Habilitar HTTPS, limitar CORS al origen público y conservar `SECRET_KEY`. Usar FQDN, `MYSQL_SSL_MODE=VERIFY_IDENTITY` y `MYSQL_SSL_CA`. Probar el certificado desde el mismo contenedor que la API y el CLI. El presupuesto por proceso es 48 para la API y 48 para su programador, 12 para administración y 12 para cada uno de los dos procesos de preproducción mientras estén activos. La suma es 132 sobre el límite observado de 171. En operación ordinaria, mantener preproducción detenida y reservar al menos 63 conexiones si no hay otros procesos.
3. Guardar las fotos en una ruta persistente. Custodiar `BACKUP_ENCRYPTION_KEY` en Key Vault con identidad administrada y conservar la versión de clave correspondiente a las copias. Usar Blob privado fuera del volumen de la aplicación, con retención protegida. Programar cada 30 minutos, comprobar exclusión de `flock` tras vencer el TTL, dos ciclos consecutivos y alertas antes de cortar. [Key Vault en App Service](https://learn.microsoft.com/en-us/azure/app-service/app-service-key-vault-references)
4. Mantener suspendidas las escrituras durante el corte. Verificar el paquete anterior y el candidato, ejecutar la migración, publicar y validar arranque, `/health`, rutas SPA e integridad. Ante un fallo, conservar el estado y volver al artefacto Oryx anterior y a la configuración cifrada preservada. Verificar en preproducción el procedimiento concreto de reinstalación del artefacto. Si hay pérdida de datos, restaurar a un destino aislado y conciliar las escrituras hechas después del punto de recuperación antes de redirigir tráfico.
5. Habilitar el público solo después de comprobar restauración, TLS, coordinación y persistencia en Azure. Medir RTO desde el incidente de prueba hasta la recuperación funcional y RPO como antigüedad del último punto recuperado. PITR restaura MySQL en otro servidor y precisa fotos del mismo punto. [Respaldo y recuperación nativos](https://learn.microsoft.com/en-us/azure/mysql/flexible-server/concepts-backup-restore)

## Programador preparado para el contenedor web

Usar `bash scripts/azure_start.sh` como comando de inicio y habilitar Always On. Con `AZURE_BACKUP_SCHEDULER=true`, el proceso inicia la tarea a los minutos 00 y 30 UTC dentro del mismo contenedor que Uvicorn. Configurar `AZURE_BACKUP_BLOB_CONTAINER_URL` con una URL HTTPS de contenedor sin SAS. La identidad administrada requiere acceso de datos a ese contenedor. El exportador comprueba la copia cifrada local, escribe el Blob con condición de no sobrescritura y vuelve a comprobar tamaño y huella. Los eventos `backup_exported` y `backup_failed` sirven para validar el alertado. Los dos ciclos de preproducción se ejecutaron a las 05:00 y 05:30 UTC con Blob real y verificación independiente de SHA-256 y AES-256-GCM. Producción usa Always On y su propio contenedor y clave.

En preproducción, la redirección interna de FastAPI causó un HTTP 307 en el extremo HTTPS. El ingreso de App Service quedó a cargo de la redirección con HTTPS Only. Con `ENVIRONMENT=production` las cookies de autenticación conservan el atributo Secure.

## Producción en stockvia.azurewebsites.net y reversión entre Web Apps

El dominio corto sirve Stockvia directamente desde la Web App `stockvia`, con la revisión `i7-934a179e6bbf`. El traslado reutilizó el App Service Plan Linux B1 `ASP-CCinventariosaas-8f7a` en Chile Central, MySQL B1ms, Key Vault y StorageV2 LRS. La nueva identidad tiene lectura de los tres secretos de producción y acceso de datos al contenedor privado `produccion`. Las referencias versionadas se conservaron. CORS permite `https://stockvia.azurewebsites.net`. Las cookies son seguras y se emiten para el nuevo host durante el inicio de sesión.

Se verificó un respaldo manual previo y una copia automática en Blob. Durante la pausa de tráfico se copiaron los archivos de `uploads` y `backups-kv` con SHA-256 y se excluyeron los archivos de bloqueo. Las huellas de 67 tablas de negocio coincidieron, las nueve empresas se conservaron y las referencias de fotografías gestionadas apuntaron a archivos existentes. MySQL siguió en el mismo servidor y no se aplicaron migraciones. El ciclo programado del 30 de noviembre de 2026 a las 00:30 UTC exportó un paquete de diez bases y tres fotos desde `stockvia`. Se descargó desde Blob privado y su SHA-256 coincidió. La Web App anterior permaneció detenida durante el ciclo.

La Web App anterior `inventario-saas-cloud-upn` permanece detenida con el ingreso restringido y su volumen anterior intacto. Para revertir entre aplicaciones:

1. Restringir el ingreso público a ambas aplicaciones y esperar el drenaje de las escrituras. Hacer una copia verificada del estado actual. Copiar los archivos de `/home/inventario/uploads` y, para conservar la verificación local, `/home/inventario/backups-kv` desde la aplicación que recibió las últimas escrituras. Excluir los archivos de bloqueo de la API y del programador.
2. Preparar la aplicación anterior con ingreso restringido y el programador desactivado durante la copia. Sincronizar altas, cambios y bajas de archivos. Conservar el volumen anterior aparte hasta terminar la validación. Verificar las huellas y comprobar cada foto referenciada por MySQL. Mantener el catálogo vigente y las mismas claves de firma y cifrado.
3. Detener `stockvia` antes de habilitar el programador de la aplicación anterior. Verificar arranque, TLS, `/health`, autenticación, inventario, fotos y la tarea de respaldos. Abrir el ingreso de la aplicación anterior cuando supere las comprobaciones. La reversión utiliza su [URL anterior](https://inventario-saas-cloud-upn-bvg4efg3gjfga0dj.chilecentral-01.azurewebsites.net/).
