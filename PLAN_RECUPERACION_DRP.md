# Plan de Recuperación ante Desastres (`PLAN_RECUPERACION_DRP.md`)

**Proyecto:** Plataforma SaaS Multiempresa de Gestión de Inventario  
**Curso:** Cloud Computing y Continuidad — UPN  
**Fase:** Fase 7 — Recuperación de Blob verificada en Azure

---

## 1. Criterios de Activación y Reglas de Seguridad

El DRP se activa ante eliminación accidental o corrupción severa de `inventario_catalog`, bases dedicadas (`invtenant_*`), pérdida simultánea de esquemas y fotografías, o necesidad de retroceder a un punto íntegro verificado.

- **Sin restauración destructiva en web:** no existe botón ni endpoint HTTP para sobrescribir bases activas.
- **Clave externa obligatoria:** las copias están cifradas con `AES-256-GCM`; sin `BACKUP_ENCRYPTION_KEY` o `BACKUP_ENCRYPTION_KEY_FILE` externo válido la verificación y la restauración abortan.
- **Guardas de destino:** `restore_backup` verifica `SHA-256`, descifrado y coherencia SQL↔fotos desde el volcado real, rechaza el catálogo activo efectivo y rechaza directorios de fotos ocupados o solapados con el activo o con el almacén de respaldos.

---

## 2. Procedimiento Técnico Paso a Paso

### Paso 1: Listar y verificar el paquete recuperable en disco
```bash
cd /Volumes/Ricardo/Documentos/CloudComputing/Gestion-de-Inventario-SaaS
.venv-mysql/bin/python -m backend.scripts.backup_cli list
.venv-mysql/bin/python -m backend.scripts.backup_cli verify --latest
```
Si la clave no está disponible, recuperarla desde la custodia antes de aplicar retención. Si se confirma corrupción, aislar esa copia y verificar el respaldo válido anterior. La retención suspende los cambios si la clave falta o es incorrecta.

### Paso 2: Restaurar mediante CLI en destino limpio (con TLS si aplica)
```bash
BACKUP_ENCRYPTION_KEY_FILE=/ruta/externa/backup.key \
.venv-mysql/bin/python -m backend.scripts.backup_cli restore <BACKUP_ID_VERIFICADO> \
  --target-url "mysql+pymysql://admin:<PASS>@<HOST>:<PORT>?ssl_mode=VERIFY_IDENTITY" \
  --target-catalog "<CATALOGO_LIMPIO>" \
  --target-prefix "<PREFIJO_LIMPIO_>" \
  --target-uploads "/ruta/limpia/uploads"
```
Qué ejecuta internamente `restore_backup`:
1. Verifica `SHA-256`, descifra `AES-256-GCM` y comprueba coherencia SQL↔fotos del volcado real.
2. Restaura el catálogo y cada base dedicada (`tenants/<cid>.sql.gz.enc`) usando conexiones contabilizadas en `mysql_connection_budget` y opciones TLS (`build_pymysql_ssl_args`).
3. Reescribe `saas_companies.database_url` a `mysql-tenant:<nuevo_esquema>` (sin credenciales embebidas), sanea `saas_backup_maintenance` a `active=0` y registra el metadato verificado en `saas_backup_runs`.
4. Extrae fotografías de forma segura (`_extract_photos_tar_bytes_safe`, sin `path traversal`) hacia `/ruta/limpia/uploads/<cid>/inventory/`.
5. Marca el `backup_id` como restauración comprobada (`restore_verified_at` + `.restore_verified.json`) para protegerlo en futuras podas.

### Paso 3: Checklist de Validación (SQL + API + UI + Seguridad)
- [ ] `GET /health` → `200 {"status": "ok"}`.
- [ ] Inicio de sesión Owner (`admin`) y empresarial (`<empresa>/<usuario>`) operativo de inmediato (mantenimiento inactivo).
- [ ] Empresas, revisiones de suscripción, inventarios, almacenes y fotografías (`/uploads/...`) idénticos byte a byte.
- [ ] RBAC intacto (`Consulta` recibe `403` al escribir) y aislamiento cruzado (`404` sobre fotos de otra empresa).
- [ ] Ante pérdida total, restaurar PITR a un destino separado y recuperar las fotos del mismo punto temporal. Mantener el origen hasta validar el destino y conmutar.

---

## 3. Evidencia de Simulacros DRP Ejecutados

### 3.1 Medición independiente de referencia (Codex QA Fase 6)
- Respaldo: **`0,377 s`**.
- Restauración hasta primer `HTTP 200` de `/health`: **`25,235 s`**.
- Recuperación funcional completa (confirmando login, inventario, foto byte a byte, 3 empresas, 3 revisiones y RBAC): **`26,195 s`**.
- Pérdida RPO observada tras incidente simulado: **`1` registro posterior**, con límite superior estimado de antigüedad del punto de recuperación de **`7,62 s`** (`7,617625 s`).

### 3.2 Simulacro E2E Fase 6.1 con cifrado AES-256-GCM y mantenimiento (`tests/e2e_qa_phase6_drp.py`)
- Contenedor MySQL 8.4 desechable en puerto `3309`, clave externa fuera de `backups/` (`BACKUP_ENCRYPTION_KEY_FILE`), `POST` incidente RPO + `DROP DATABASE` + borrado de `uploads_src`, restauración vía CLI y verificación en Playwright Chromium (`drp-20261129T031953Z-80ca0ec0`):
  - **Respaldo cifrado (`bkp-20261129T031646Z-4eb69ae3`):** `0,204 s`, `3` bases, `1` foto, `10,407` bytes, `verified: true`, `db_photo_coherent: true`, algoritmo `AES-256-GCM`.
  - **Restauración CLI:** `11,914 s` (`2` empresas, `1` foto PNG), arranque Uvicorn **`1,857 s`**, tiempo técnico CLI + puerto **`13,771 s`**.
  - **Validación funcional y seguridad:** SQL (`2` empresas, `1` activo alpha, `2` almacenes), foto PNG idéntica (`200`), `Consulta` bloqueado (`403`), foto cruzada (`404`), `/admin/seguridad` y `/empresa/seguridad` en Chromium con **`0` errores de página**.

El primer respaldo de la versión anterior en Azure recuperó tres bases y una foto en un MySQL aislado. La restauración de ese paquete fuera de Azure y las mediciones en laboratorio se distinguen del simulacro en Azure en [Informe-Fase-7.md](Informe-Fase-7.md).

### Recuperación desde Blob en Azure

La Web App de producción es `stockvia`. Si el incidente requiere conmutar a la app anterior, aplicar el [procedimiento de reversión entre Web Apps](DEPLOY_AZURE.md#producción-en-stockviaazurewebsitesnet-y-reversión-entre-web-apps) para sincronizar fotografías y evitar dos programadores activos.

Descargar el paquete con una identidad autorizada, verificar SHA-256, recuperar de Key Vault la versión de clave asociada y restaurar en esquemas y directorios nuevos. El simulacro recuperó 12 empresas y cuatro fotos. El primer `/health` respondió a los 28,486 s y la validación de autenticación, inventario, fotos y aislamiento concluyó a los 33,265 s. La antigüedad conservadora del punto recuperado fue de 3,753 s frente a la escritura sintética posterior. Se usó un destino lógico independiente en el mismo servidor B1ms. [Informe de Fase 7](Informe-Fase-7.md)
