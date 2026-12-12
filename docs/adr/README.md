# Índice de Decisiones de Arquitectura (ADR) — VAAET

Los ADR aceptados son inmutables y nunca se renumeran. Para registrar una nueva
decisión, copiá [`0000-template.md`](0000-template.md) usando el siguiente número
consecutivo de 4 dígitos.

**Este índice es la autoridad sobre el estado de cada ADR.** Como los ADR
aceptados no se editan, la línea de estado dentro de un archivo antiguo puede
quedar desactualizada (por ejemplo, ADR-0038 todavía dice «aceptada»); ante
diferencias, rige la columna «Estado» de esta tabla.

Los ADR `0021` a `0047` (salvo las partes reemplazadas que indica la columna «Estado»), y [ADR-0049](0049-django-ninja-react-spa-and-django-sessions.md) a [ADR-0060](0060-capture-lifecycles-and-review-state-for-vaaet-app.md) para el stack de `vaaet-app`, la versión de Python, la Bandeja HITL, sus precisiones de implementación, el catálogo de alertas, sus destinos, las credenciales de cámaras, las fuentes de la demo, la retención de medios, el formato JSON y los ciclos de vida operativos prevalecen sobre la topología actual del monorepo,
licenciamiento AGPL/Enterprise, Registro de Modelos S3/R2, PostgreSQL compartido,
continuidad temporal, integridad HITL, frontera `vaaet-app`, almacén OLAP Medallón,
laboratorio de 5 notebooks, perfiles de ejecución del detector y
aprovisionamiento de la demo AWS. [ADR-0044](0044-internal-layered-modular-architecture.md)
fija la arquitectura interna de cada componente y la toolchain (uv + pnpm). Los nombres vigentes de la auditoría y la rotación de secretos son `secret_changes` y `rotate-secrets-key` (ADR-0056).

| ID | Título | Fecha | Estado |
|---|---|---|---|
| [0001](0001-monolithic-notebook.md) | Notebook Monolítico sobre Módulos Python | 2026-03-06 | Reemplazada por ADR-0009 / ADR-0013 |
| [0002](0002-adaptive-yolo11-model-selection.md) | YOLO 11 con Selección Adaptativa por Duración | 2026-03-06 | Reemplazada por ADR-0009 / ADR-0042 (implementación pendiente) |
| [0003](0003-sort-over-deepsort.md) | SORT sobre DeepSORT/ByteTrack | 2026-03-06 | Reemplazada por ADR-0009 (SORT sigue vigente en core) |
| [0004](0004-mlp-speed-smoother.md) | MLP como Suavizador (No Estimador Primario) | 2026-03-06 | Reemplazada por ADR-0009 (suavizador sigue vigente en core) |
| [0005](0005-postgresql-aws-rds.md) | PostgreSQL (AWS RDS) sobre SQLite/Local | 2026-03-06 | Reemplazada por ADR-0015 / ADR-0024 |
| [0006](0006-conservative-stationary-detection.md) | Detección de Estacionarios Ultra-Conservadora | 2026-03-06 | Reemplazada por ADR-0009 (lógica preservada en core) |
| [0007](0007-google-colab-runtime.md) | Google Colab como Entorno de Ejecución Principal | 2026-03-06 | Reemplazada por ADR-0009 (Colab sigue vigente) |
| [0008](0008-keras-traffic-state-classifier.md) | TensorFlow/Keras para Clasificación de Estado de Tráfico | 2026-03-07 | Aceptada (actualizada por ADR-0021; la API no instala `vaaet-ml` según ADR-0040/0044) |
| [0009](0009-modular-three-stage-architecture.md) | Arquitectura Modular en Tres Etapas | 2026-03-10 | Aceptada (rutas actualizadas por ADR-0021) |
| [0010](0010-mlops-pipeline-19-features.md) | Pipeline MLOps con 19 Features y Señales de Calidad | 2026-07-23 | Aceptada |
| [0011](0011-dvc-model-registry.md) | DVC como Model Registry | 2026-07-30 | Aceptada (remotos sustituidos por ADR-0023) |
| [0012](0012-ml-web-boundary-and-artifact-contract.md) | Límite ML/Web y contrato portable de artefactos | 2026-08-01 | Aceptada (topología sustituida por ADR-0020/0021) |
| [0013](0013-on-demand-data-collection-workflow.md) | Workflow de adquisición de datos bajo demanda | 2026-08-01 | Aceptada (actualizada por ADR-0025) |
| [0014](0014-hierarchical-traffic-state-and-incident-policy.md) | Clasificación jerárquica del flujo e incidentes | 2026-08-02 | Aceptada (actualizada por ADR-0026; destino del Muestreo ciego precisado por ADR-0052) |
| [0015](0015-postgresql-namespaces-security-and-hitl.md) | PostgreSQL modular, mínimo privilegio e ingestión HITL | 2026-08-04 | Aceptada (actualizada por ADR-0024/0028) |
| [0016](0016-postgresql-hardening-and-pipeline-runs.md) | Hardening PostgreSQL y registro de ejecuciones | 2026-08-06 | Aceptada |
| [0017](0017-seed-bootstrap-and-hitl-retraining.md) | Inicio semilla y reentrenamiento HITL | 2026-08-09 | Aceptada (actualizada por ADR-0027) |
| [0018](0018-versioned-frozen-human-holdouts.md) | Holdout humano congelado y versionado | 2026-08-10 | Aceptada (actualizada por ADR-0026) |
| [0019](0019-immutable-seed-and-hitl-datasets.md) | Datasets semilla y HITL inmutables | 2026-08-10 | Aceptada (actualizada por ADR-0027) |
| [0020](0020-single-git-monorepo-and-application-boundary.md) | Monorepo Git único y límite de aplicación | 2026-08-25 | Aceptada (actualizada por ADR-0021) |
| [0021](0021-portable-core-and-ml-laboratory-boundary.md) | Core portable y laboratorio ML separados | 2026-08-27 | Aceptada (actualizada por ADR-0028) |
| [0022](0022-agpl-public-demo-path.md) | Vía AGPL-3.0 para demo web pública | 2026-08-27 | Aceptada (precisado por ADR-0057: los clips subidos son una clase de activo aprobada) |
| [0023](0023-provider-neutral-dvc-registry.md) | Registro DVC portable por configuración local | 2026-08-30 | Aceptada (actualizada por ADR-0027 y ADR-0041) |
| [0024](0024-provider-neutral-postgresql-and-schema-as-code.md) | PostgreSQL portable y migraciones como código | 2026-08-30 | Aceptada (actualizada por ADR-0028/0029; excepción del esquema `vaaet_web` de Django por ADR-0049 §3) |
| [0025](0025-calibrated-multi-view-video-segments.md) | Segmentos multi-vista con calibración explícita | 2026-08-30 | Aceptada (actualizada por ADR-0026) |
| [0026](0026-temporal-continuity-and-immutable-model-revisions.md) | Continuidad temporal y revisiones inmutables del modelo | 2026-09-05 | Aceptada (actualizada por ADR-0027) |
| [0027](0027-complete-bundle-identity-and-hitl-integrity.md) | Identidad completa, publicación recuperable e integridad HITL | 2026-09-07 | Aceptada |
| [0028](0028-shared-postgresql-persistence-layer.md) | Persistencia PostgreSQL compartida | 2026-09-08 | Aceptada |
| [0029](0029-postgresql-numeric-fidelity-and-hitl-consistency.md) | Fidelidad numérica e integridad HITL en PostgreSQL | 2026-09-09 | Aceptada |
| [0030](0030-operational-idempotency-and-portable-hitl-coherence.md) | Idempotencia operacional y coherencia HITL portable | 2026-09-11 | Aceptada |
| [0031](0031-hitl-integrity-and-coordinated-catalog-publication.md) | Integridad HITL y publicación coordinada del catálogo | 2026-09-13 | Aceptada |
| [0032](0032-complete-cycle-integrity.md) | Integridad determinista del ciclo completo | 2026-09-15 | Aceptada |
| [0033](0033-verifiable-persistence-recovery-and-hitl-audit.md) | Recuperación verificable y auditoría HITL completa | 2026-09-20 | Aceptada |
| [0034](0034-uniform-review-audit-evidence.md) | Evidencia uniforme de auditoría HITL | 2026-09-24 | Aceptada |
| [0035](0035-review-recovery-and-lossless-packages.md) | Recuperación vinculada a la sesión y paquetes sin pérdida | 2026-09-26 | Aceptada |
| [0036](0036-coherent-hitl-sessions-and-typed-integers.md) | Sesiones HITL coherentes y enteros tipados preservados | 2026-09-26 | Aceptada |
| [0037](0037-web-app-boundary-video-source-port-and-canvas-hud.md) | Frontera `vaaet-app`, `VideoSourcePort` sin scraping de YouTube y HUD desacoplado en `<canvas>` | 2026-12-04 | Aceptada (conectores precisados por ADR-0040/0044; stack FastAPI + Next.js reemplazado por ADR-0049; Muestreo ciego precisado por ADR-0052) |
| [0038](0038-rolap-analytics-schema-on-single-postgresql.md) | Esquema analítico ROLAP (`vaaet_analytics`) sobre instancia única PostgreSQL | 2026-12-04 | Reemplazada por ADR-0039 |
| [0039](0039-isolated-postgres-olap-medallion-atomic-publication.md) | Almacén OLAP aislado (`postgres-olap`), Capa Medallón, publicación atómica y catálogo `contracts/metrics.yml` | 2026-12-04 | Aceptada (la capa semántica vive en la API Django, ADR-0049; el PSI vive en `vaaet-core`, ADR-0047; disparador `event` precisado por ADR-0053) |
| [0040](0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md) | Backend único modular en FastAPI, RBAC de 6 roles y laboratorio de 5 notebooks pedagógicos | 2026-12-04 | Aceptada (rutas de notebooks y fuente de la semilla precisadas por ADR-0044; framework FastAPI + Next.js reemplazado por ADR-0049) |
| [0041](0041-direct-postgres-ingestion-and-s3-model-registry.md) | Estandarización de ingesta directa desde PostgreSQL y Registro de Modelos profesional sobre almacenamiento S3-compatible | 2026-12-04 | Aceptada (materialización del bundle precisada por ADR-0044) |
| [0042](0042-detector-execution-profiles-and-reference-variant.md) | Perfiles de ejecución del detector, variante de referencia y control de equivalencia | 2026-12-05 | Aceptada (orquestación de jobs precisada por ADR-0044) |
| [0043](0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md) | Aprovisionamiento de la demo AWS con AWS CLI + SDK sobre una cuenta en plan Free | 2026-12-05 | Aceptada (precisa para la demo los límites de facturación de ADR-0022; materialización precisada por ADR-0044; secreto de autenticación: la `SECRET_KEY` de Django según ADR-0049; user-data precisado por ADR-0056 §4: reglas de salida `DOCKER-USER` e `INPUT`; §3, clips aprobados, precisado por ADR-0057: incluye los subidos con declaración de derechos) |
| [0044](0044-internal-layered-modular-architecture.md) | Arquitectura interna por capas, monolito modular, Pipe-and-Filter y toolchain uv/pnpm | 2026-12-06 | Aceptada (§5 y §7 reemplazados por ADR-0049; §6, §8, §9, §10 y §12 precisados por ADR-0049; §5, §6, §8 y §11 precisados por ADR-0051; §10, versión de Python, precisada por ADR-0050; privilegios de `vaaet_app_runtime_role` de §8 precisados por ADR-0053 §6, sin usuarios; el orden de tickets de §11 lo rige `docs/roadmap.md`; lectura de `postgres-olap` por el worker habilitada por ADR-0054 §4; §6 y §9 precisados por ADR-0054, ADR-0058 y ADR-0060 (Ciclo de vigilancia, medios, captura por proceso hijo, estados `cancelled` y `expired`, catálogo de variables en `docs/stack.md`)) |
| [0045](0045-restore-migration-0003-bind-literal-correction.md) | Restitución de la corrección del literal `:legacy-` en la migración `0003` | 2026-12-06 | Aceptada |
| [0046](0046-stateful-opaque-sessions-and-permission-catalog.md) | Sesiones opacas con estado y catálogo de permisos | 2026-12-06 | Aceptada (§1 salvo la viñeta «Login», y §4, reemplazados por ADR-0048 y luego por ADR-0049; viñeta «Login» de §1 y §2 reemplazadas por ADR-0049; §3, roles y catálogo de permisos, vigente con el catálogo en `vaaet_api.platform` según ADR-0049 §5 y `demo:shutdown` reemplazado por `governance:view` según ADR-0051) |
| [0047](0047-shared-psi-in-core-and-bundle-drift-reference.md) | PSI compartido en el core y perfil de referencia de deriva en el bundle | 2026-12-08 | Aceptada (fase 1, módulo del core, en `T43`; el resto en `SPEC-05`) |
| [0048](0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) | Autenticación híbrida: access JWT asimétrico y refresh opaco rotado | 2026-12-08 | Reemplazada por ADR-0049 (§1–§3 quedan como referencia del JWT reservado) |
| [0049](0049-django-ninja-react-spa-and-django-sessions.md) | Django + Django Ninja, React SPA y sesiones de Django como BFF | 2026-12-09 | Aceptada (implementación pendiente desde `T12`, `T20` y `T30`; §3–§9 precisados por ADR-0051; versión de Python según ADR-0050; §6 precisado por ADR-0055 (`POST /api/v1/auth/reauthenticate`)) |
| [0050](0050-python-3-12-baseline-for-the-monorepo.md) | Python 3.12–3.13 como base de todo el monorepo | 2026-12-10 | Aceptada (implementación pendiente en `T62`) |
| [0051](0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) | Cuentas, superficie HTTP, sesión y medios de `vaaet-app` | 2026-12-10 | Aceptada (implementación pendiente desde `T12`, `T20`–`T25`, `T27`, `T29`–`T31` y `T38`; §3, §5, §6 y §7 precisados por ADR-0053; §6 precisado además por ADR-0054; §8, dependencias aprobadas, precisado por ADR-0055 con `pynacl`; §2 precisado por ADR-0055 (reautenticación); §5 precisado por ADR-0057, ADR-0058 y ADR-0060 (`GET /api/v1/sources/kinds`, borrado de medios, Caddy en todos los perfiles); formato JSON fijado por ADR-0059) |
| [0052](0052-persisted-hitl-selection-and-blind-sampling-audit.md) | Selección HITL persistida y Muestreo ciego como auditoría de errores silenciosos | 2026-12-10 | Aceptada (implementación pendiente en `T12` y `T22`; §3 reemplazado en parte por ADR-0053 §1: la Bandeja no excluye el holdout, lo excluye el lote del corte; §1 precisado por ADR-0058: el sorteo ciego ocurre en el worker al cerrar la ventana) |
| [0053](0053-implementation-precisions-for-vaaet-app-and-holdout.md) | Precisiones de implementación de `vaaet-app` y del holdout | 2026-12-11 | Aceptada (implementación pendiente desde `T12`, `T20`–`T25` y `T63`; §2 reemplazado en parte por ADR-0054 §4 (el worker ejecuta una función de lectura en `postgres-olap`); §3 precisado por ADR-0054; §6 precisado por ADR-0055 §3 (auditoría de destinos append-only); §6 precisado por ADR-0058 y ADR-0060 (`review_holds`, `media_deletions`, `ops.review_hold_status()`, `ops.review_inbox_candidates()` y `ops.purge_operational_rows()`)) |
| [0054](0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) | Catálogo cerrado de alertas, ciclo de vigilancia del worker y destinos por audiencia | 2026-12-12 | Aceptada (implementación pendiente desde `T12`, `T22`–`T26`, `T29`, `T33`, `T38` y `T39`; §5, destinos como secreto montado, reemplazado en parte por ADR-0055; §4 precisado por ADR-0055 (`destination_id`, `delivery_error_code` y valores de `delivery_status`); el Ciclo de vigilancia suma la limpieza de medios (ADR-0058)) |
| [0055](0055-web-managed-alert-destinations-with-sealed-box-encryption.md) | Destinos de alertas gestionados desde la web con cifrado de sobre sellado | 2026-12-12 | Aceptada (implementación pendiente desde `SPEC-06`: `T12`, `T20`, `T23`, `T25`, `T33`, `T37`, `T38` y `T39`; §1, §2, §3 y §7 precisados por ADR-0056: reautenticación también para `admin`, claves, auditoría (`secret_changes`) y rotación (`rotate-secrets-key`) compartidas con las cámaras; §2 y §3 precisados por ADR-0060: variables `VAAET_SECRETS_*` y `destination_id` nulo sólo en `job_failed`) |
| [0056](0056-camera-credentials-and-network-policy-for-rtsp-hls.md) | Credenciales y red de las cámaras RTSP/HLS | 2026-12-12 | Aceptada (implementación pendiente desde `SPEC-07`, `SPEC-11` (`T39`) y `SPEC-13` (`T50`); en la demo AWS el conector RTSP/HLS está deshabilitado por ADR-0057; §2 y §3 precisados por ADR-0060: estado y baja lógica de fuentes, y la rotación por reemplazo de URL pasa a `RN-02`) |
| [0057](0057-video-sources-enabled-in-the-aws-demo.md) | Fuentes de video habilitadas en la demo AWS | 2026-12-12 | Aceptada (implementación pendiente desde `SPEC-07` y `SPEC-11` (`T40`)); precisa `RN-14`, el checklist AGPL y ADR-0051 §5 · §2 precisado por ADR-0058: borrado manual también en la demo · §1 precisado por ADR-0060: `VAAET_ENABLE_RTSP_HLS` vale `false` por defecto |
| [0058](0058-media-storage-and-retention.md) | Almacenamiento y retención de medios | 2026-12-12 | Aceptada (implementación pendiente desde `SPEC-07` y `SPEC-11`; §2, §4 y §5 precisados por ADR-0060: `hitl_sample` sin semilla, la limpieza espera al job en curso, borrado auditado en `media_deletions`) |
| [0059](0059-snake-case-json-for-api-v1.md) | Campos JSON en `snake_case` para `/api/v1` | 2026-12-12 | Aceptada (implementación pendiente desde `T20`) |
| [0060](0060-capture-lifecycles-and-review-state-for-vaaet-app.md) | Captura continua, ciclos de vida y estado de revisión de `vaaet-app` | 2026-12-12 | Aceptada (implementación pendiente desde `SPEC-06`, `SPEC-07` y `SPEC-11`) |
