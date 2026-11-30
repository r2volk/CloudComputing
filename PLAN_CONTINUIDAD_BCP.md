# Plan de Continuidad del Negocio (`PLAN_CONTINUIDAD_BCP.md`)

**Proyecto:** Plataforma SaaS Multiempresa de Gestión de Inventario  
**Curso:** Cloud Computing y Continuidad — UPN  
**Fase:** Fase 7 — Continuidad verificada en Azure

---

## 1. Propósito y Alcance del BCP
Asegurar la continuidad de operación y la integridad de los datos de inventario, fotografías, usuarios y suscripciones de las empresas clientes ante interrupciones técnicas, fallas de almacenamiento o corrupción lógica, separando estrictamente lo **demostrado en laboratorio local** de lo **planificado para producción en Azure (Fase 7)**.

---

## 2. Análisis de Impacto al Negocio (BIA)

| Proceso Crítico | Descripción Operativa | Impacto ante Interrupción | Prioridad |
| :--- | :--- | :--- | :--- |
| **PC-01: Autenticación, Catálogo y Aislamiento Multiempresa** | Inicio de sesión Owner/empresa (`<empresa>/<usuario>`), validación de suscripción vigente y ruteo por empresa. | Bloquea acceso general a la plataforma. | **Crítica (P1)** |
| **PC-02: Gestión de Inventario, Almacenes y Cuotas** | Altas, ediciones, consultas paginadas, movimientos y bloqueo de cuotas bajo concurrencia. | Detiene la operación diaria de stock de los clientes. | **Crítica (P1)** |
| **PC-03: Custodia y Servido de Fotografías de Activos** | Carga y lectura autenticada bajo `/uploads/...` aislada por empresa. | Impide verificación visual en auditorías físicas. | **Alta (P2)** |
| **PC-04: Respaldos Cifrados, Retención y Supervisión Owner** | Ejecución controlada vía CLI/programador, verificación `SHA-256` + coherencia y monitoreo en `/admin/seguridad`. | Degrada capacidad de auditoría y recuperación ante futuros incidentes; durante una ventana activa de respaldo las escrituras pausan unos milisegundos/segundos con `HTTP 503` (`Retry-After: 5`) preservando lecturas activas. | **Media (P3)** *(impacto breve controlado durante ventana de mantenimiento)* |

---

## 3. Objetivos RTO y RPO vs. Mediciones Reales en Laboratorio

> **Regla de honestidad técnica:** Las mediciones observadas corresponden únicamente a hardware y volúmenes de laboratorio local (sin incluir tiempos humanos de detección de incidente, movilización ni conmutación DNS/tráfico en Azure). El **RPO de 60 minutos es el objetivo operativo**. Los ciclos automáticos y el ensayo aislado en Azure se verificaron con el alcance que indica la tabla.

| Métrica | Objetivo Operativo | Evidencia en Verificación Independiente de Codex | Evidencia en Simulacro E2E Fase 6.1 (`tests/e2e_qa_phase6_drp.py`) | Simulacro aislado en Azure (Fase 7) |
| :--- | :--- | :--- | :--- | :--- |
| **RTO** | **≤ 15 minutos** | **`26,195 s`** hasta confirmación funcional completa (`login`, inventario, foto y RBAC); primer `/health` en **`25,235 s`** (con `22,104 s` restauración; respaldo en **`0,377 s`**). | **`13,771 s`** técnicos CLI + arranque puerto (`11,914 s` restauración cifrada `AES-256-GCM` + `1,857 s` arranque; respaldo **`0,204 s`**). | 28,486 s hasta salud y 33,265 s hasta recuperación funcional de una copia en Blob en el mismo servidor. |
| **RPO** | **≤ 60 minutos** *(objetivo operativo)* | **`1` registro perdido** post-respaldo, con antigüedad máxima estimada del punto de **`7,62 s`** (`7,617625 s`) en ese simulacro puntual. | **`1` registro sintético post-respaldo (`DRP-RPO-POST`) perdido** al restaurar snapshot puntual. | Dos ciclos reales a los minutos :00 y :30 UTC. El punto recuperado tenía una antigüedad conservadora de 3,753 s en el simulacro. |

---

## 4. Roles, Escenarios y Estrategia de Continuidad

| Rol | Responsabilidades en Contingencia |
| :--- | :--- |
| **Owner / Coordinador de Continuidad** | Declara contingencia, revisa estado en `/admin/seguridad`, autoriza restauración controlada y notifica a administradores de empresas. |
| **Operador de Infraestructura y BD** | Custodia clave externa de cifrado (`Key Vault` / `0600`), verifica integridad `SHA-256` y coherencia SQL↔fotos, ejecuta `backup_cli restore` en destino limpio. |
| **Validador QA / Seguridad** | Comprueba `/health`, conteos SQL, fotografías byte a byte, RBAC (`403`) y aislamiento cruzado (`404`) antes de habilitar tráfico. |

### Controles ante escenarios clave
1. **Concurrencia durante copias de seguridad:** ventana temporal de mantenimiento en backend (`503` con `Retry-After: 5` a escrituras nuevas, drenaje de escrituras/fotos activas y lecturas vivas). Ante falla/caída de proceso, `finally:` + TTL (`180 s`) garantizan reanudación automática.
2. **Corrupción de copias recientes:** `apply_retention_policy` verifica en disco cada paquete, mueve los inválidos a `.quarantine/` y protege incondicionalmente la última copia válida y la última con restauración comprobada.
3. **Estrategia de almacenamiento objetivo en Azure (Fase 7):**
   - App Service con fotografías en el volumen persistente privado `/home/inventario/uploads`.
   - Copias portables cifradas almacenadas **fuera del volumen de la aplicación** en **Azure Blob Storage privado cifrado** con retención protegida.
   - Ejecución cada 30 minutos en el mismo dominio de bloqueo que la API y monitoreo de fallos o copias atrasadas.
   - Producción opera en `stockvia`. La Web App anterior se conserva detenida. Si se necesita conmutar, seguir el [procedimiento de reversión](DEPLOY_AZURE.md#producción-en-stockviaazurewebsitesnet-y-reversión-entre-web-apps).
