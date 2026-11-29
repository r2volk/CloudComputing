# Informe final · SaaS de gestión de inventario

Proyecto universitario de Cloud Computing y Continuidad, UPN. La aplicación integra React, FastAPI y MySQL 8.4, con un catálogo central y una base independiente por empresa. Ofrece planes Básico, Profesional y Empresarial, más un panel de propietario SaaS. La contratación y renovación usan pagos simulados.

## Resultados de la entrega

- Las fases 1 a 6 fueron aceptadas. La Fase 7 publicó la versión definitiva en Azure App Service B1 y MySQL Flexible Server B1ms, en Chile Central.
- Se conservó la información de Azure durante la migración. Las 18 tablas originales mantuvieron las mismas huellas. Se comprobó la autenticación del propietario y el funcionamiento de los tres planes en Chromium.
- La continuidad combina respaldos nativos de MySQL, copias cifradas con AES-256-GCM, custodia de claves en Key Vault y exportación a Blob privado por identidad administrada. Se comprobaron dos ciclos automáticos consecutivos y una restauración funcional en Azure.
- En el ejercicio aislado, el servicio volvió a estar disponible técnicamente en 28,5 s y pasó las validaciones funcionales en 33,3 s. El punto de recuperación probado fue de 3,8 s frente a la escritura sintética posterior. Estos tiempos corresponden a un ensayo sobre el servidor disponible.

## Entrega

- [Aplicación pública](https://inventario-saas-cloud-upn-bvg4efg3gjfga0dj.chilecentral-01.azurewebsites.net/)
- [Informe de la Fase 7](Informe-Fase-7.md)
- [Despliegue y reversión](DEPLOY_AZURE.md)
- [Respaldos y custodia](BACKUP_RESTORE.md)
- [Continuidad del negocio](PLAN_CONTINUIDAD_BCP.md)
- [Recuperación ante desastres](PLAN_RECUPERACION_DRP.md)
