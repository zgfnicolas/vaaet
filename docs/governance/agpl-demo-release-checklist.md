# Checklist de publicación: demo pública AGPL-3.0

Este checklist se completa para cada demostración web que ejecute
`vaaet-core[vision]`. Es un gate operativo de ADR-0022, no asesoramiento legal
ni autorización para publicar activos de terceros.

## 1. Identidad de la demo

- [ ] Nombre, responsable, fecha y ventana de demostración registrados.
- [ ] Commit inmutable y tag público registrados; el árbol está limpio.
- [ ] La web muestra un enlace visible al código fuente del tag y a
      `AGPL-3.0-only`, junto con la atribución a Ultralytics.
- [ ] El repositorio público contiene instrucciones reproducibles de instalación,
      ejecución, configuración sin secretos y pruebas.

## 2. Código y dependencias

- [ ] La API, worker, frontend, scripts de build y configuración de despliegue
      correspondientes están disponibles en el repositorio público.
- [ ] El backend/worker instala únicamente `vaaet-core` y `vaaet-persistence`
      (con identidad PostgreSQL propia, `ADR-0028`/`ADR-0037`), ejecuta
      `vaaet.artifacts.validate_manifest()` antes de deserializar un bundle y la
      web consume exclusivamente HTTP versionado (`/api/v1` + SSE).
- [ ] `vaaet-ml`, DVC, R2, Drive y rutas de artefactos no se incorporan al
      runtime de serving, y el navegador nunca accede directamente a PostgreSQL.
- [ ] La versión de `ultralytics-opencv-headless`, su licencia upstream y su
      atribución están registradas en el release.

## 3. Inventario de activos

Completá una fila por activo efectivo de la demo antes de habilitarla. Un estado
`pendiente`, una procedencia desconocida o la falta de permiso bloquean el
despliegue.

| Activo | Versión/checksum | Procedencia y licencia | Redistribuible | Estado |
| --- | --- | --- | --- | --- |
| Dependencia YOLO | Pendiente | Ultralytics, AGPL-3.0/Enterprise | Según upstream | Pendiente |
| Peso YOLO base | Pendiente | URL y términos upstream | Verificar antes de publicar | Pendiente |
| Peso YOLO ajustado | N/A si no existe | Dataset, entrenamiento y licencia | Requiere revisión explícita | N/A |
| Bundle v3 MLP | Pendiente | Manifiesto, checksum y lineage | Requiere revisión explícita | Pendiente |
| Video de muestra | Pendiente | Sintético, redaccionado o con permiso | Requiere revisión explícita | Pendiente |
| Clips subidos en ejecución | Por clip: declaración auditada en el job | Declarados con derecho de uso por `admin` o `super_admin` ([ADR-0057](../adr/0057-video-sources-enabled-in-the-aws-demo.md) §2) | No: sin descarga pública ni copia fuera de la instancia, incluidas las copias de revisión (`hitl/`); se borran por retención, a mano con reautenticación ([ADR-0058](../adr/0058-media-storage-and-retention.md)) o con el teardown | Aprobado como clase si se cumplen las condiciones de ADR-0057 §2 |
| Dataset de entrenamiento | N/A salvo que sea necesario y redistribuible | Propietario y licencia | No publicar por defecto | N/A |

No adjuntes en Git videos SISE, datos HITL, secretos, credenciales, DSN,
remotos DVC ni evidencia comercial. Un activo aprobado se referencia mediante
su identificador público, checksum y ubicación autorizada; no mediante una ruta
privada.

## 4. Validación previa

- [ ] Ruff, pruebas, compileall, auditoría de notebooks, enlaces y
      `git diff --check` correctos para el tag.
- [ ] El código público reconstruye el runtime de demo sin secretos y el worker
      rechaza un bundle cuyo manifiesto no sea válido.
- [ ] Las imágenes desplegadas se publicaron en GitHub Container Registry
      público desde el tag público y se referencian por digest
      ([ADR-0043](../adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md)).
- [ ] La interfaz ofrece los avisos legales, enlace a fuente y enlace a licencia
      antes de que un usuario envíe un video.
- [ ] El [runbook AWS temporal](../operations/aws-temporary-demo-runbook.md)
      está completado y su limpieza tiene responsable y hora límite.

## 5. Cierre

- [ ] Recursos AWS, objetos temporales, credenciales efímeras y logs de demo
      eliminados o rotados según el runbook.
- [ ] Se registró sólo evidencia no sensible: tag, fecha, estado de limpieza y
      resultado de los gates.
