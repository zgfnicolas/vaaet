# Roles y permisos — VAAET

Estado: **Normativo** (§1 y la parte vigente de §3 describen lo implementado; §2, §4, §5 y los roles marcados *planificado* son objetivo de `SPEC-04`/`SPEC-06`) · Última actualización: 2026-12-12

Este documento define quién opera cada flujo del laboratorio actual (`vaaet-ml`), los perfiles técnicos de PostgreSQL (`vaaet-persistence`) y la matriz RBAC granular de 6 roles aprobada para la futura aplicación web (`vaaet-app`, [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md)).

---

## 1. Roles humanos del laboratorio actual (`vaaet-ml`)

| Rol | Quién es | Entorno de operación |
|---|---|---|
| **Analista de laboratorio** | Persona que procesa clips MP4 autorizados y revisa salidas | Notebooks de recolección e inferencia (Colab Web / VS Code) |
| **Investigador ML** | Persona que prepara datasets, entrena modelos, evalúa deriva y compara bundles | Notebooks de entrenamiento y evaluación; CLI local `vaaet-registry` |
| **Revisor HITL** | Persona designada para auditar predicciones y confirmar incidentes | Interfaz de revisión en notebook de inferencia o paquetes HITL (vigente hasta que `T57` retire la interfaz del notebook, después de la Bandeja HITL web de `T22` y `T34`; luego la revisión ocurre sólo en la web, [ADR-0044](adr/0044-internal-layered-modular-architecture.md)) |
| **Administrador de base de datos** | Responsable de infraestructura, schema y provisión de credenciales; opera la **Identidad administrativa** | CLI local o CI con identidad administrativa fuera de Colab |

---

## 2. Perfiles RBAC granulares aprobados para `vaaet-app` (6 roles)

Definidos en [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md) y precisados por [ADR-0044](adr/0044-internal-layered-modular-architecture.md). **Este documento es la única fuente de la matriz RBAC**; los demás documentos enlazan acá.

| Rol web | Responsabilidad | Alcance principal |
|---|---|---|
| `super_admin` | Gobierno global de la plataforma | Gestión de cuentas y roles en la **Consola `/ops/`**, Gestor de Fuentes de Video (`VideoSourcePort`), rollback OLAP y panel de gobernanza de sólo lectura (`/admin/governance`). Apagar o destruir la demo es una operación de la CLI, no de la interfaz ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §3) |
| `admin` | Administración operativa diaria | Reglas globales de alertas, Gestor de Fuentes de Video (`VideoSourcePort`), visualización de la revisión activa del modelo y supervisión operativa. Cambiar la revisión del modelo es una operación de despliegue (`VAAET_MODEL_REVISION` + reinicio), no una acción de la interfaz |
| `operator` | Monitoreo de tránsito en vivo | Visualización del **Stream de monitoreo**, alternancia de **Superposición visual (HUD)** en `<canvas>` y alertas operativas |
| `hitl_reviewer` | Validación humana sin sesgo | Todo lo de `operator` + **Bandeja HITL** (**Triage prioritario** y **Muestreo ciego**), persistiendo **Etiquetas validadas** y **Accidente confirmado** |
| `data_engineer` | Ingeniería de datos, Medallón y BI | Salud de pipelines (`ops.pipeline_run`, frescura, **Cuarentena de datos**, conciliación, rollback), cubos ROLAP y minería descriptiva/diagnóstica del tránsito |
| `ml_engineer` | Rendimiento, deriva y ciclo ML | Métricas de desempeño y calibración del clasificador (F1, ECE, Kappa), **Deriva de covariables** (PSI/KS), comparación histórica, registro de **Corte de reentrenamiento** y visualización de la revisión activa del modelo |

---

## 3. Perfiles PostgreSQL de mínimo privilegio

Definidos en `vaaet-persistence` ([ADR-0015](adr/0015-postgresql-namespaces-security-and-hitl.md), [ADR-0024](adr/0024-provider-neutral-postgresql-and-schema-as-code.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0039](adr/0039-isolated-postgres-olap-medallion-atomic-publication.md)):

| Perfil / Role DB | Base / Workflow | Permisos efectivos |
|---|---|---|
| `vaaet_collection_role` | `postgres-oltp` (recolección) | `SELECT`/`INSERT` en `vaaet_raw.traffic_data`; funciones controladas en `vaaet_ops` |
| `vaaet_inference_role` | `postgres-oltp` (inferencia / Worker) | `SELECT`/`INSERT` en `vaaet_ml.telemetry_features` y `vaaet_ml.traffic_predictions`; funciones controladas en `vaaet_ops` (sin `UPDATE`/`DELETE`) |
| `vaaet_training_role` | `postgres-oltp` / `postgres-olap` (entrenamiento y evaluación) | `SELECT` en `vaaet_raw`, `vaaet_ml`, `vaaet_feedback.effective_human_labels`, vistas `gold.*` y lectura de auditoría en `vaaet_ops`; *(planificado, `T12`)* `INSERT` sólo sobre `vaaet_ops.retraining_cuts`, que ejerce únicamente `vaaet_ml.workflows.cuts`; la evaluación (`05_`) sigue siendo *read-only* (`RN-08`) ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §7) |
| `vaaet_reviewer_role` | `postgres-oltp` (revisión HITL web/notebook) | `SELECT` en `vaaet_feedback.review_queue` y conflictos; `INSERT` *append-only* en `vaaet_feedback.human_validations`; *(planificado, `T12`)* presenta ventanas sólo con `EXECUTE` de `ops.claim_review_window()`, que inserta en `vaaet_ops.hitl_sample` ([ADR-0052](adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md)), y ejecuta `ops.review_inbox_candidates()` y `ops.current_presentation()` ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §4), sin `SELECT` sobre `vaaet_ops.review_holds` ni acceso a `ops.review_hold_status()` ([ADR-0058](adr/0058-media-storage-and-retention.md), [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2); funciones de auditoría/recibo |
| `vaaet_olap_reader_role` *(planificado, Fase 1)* | `postgres-olap` (API, capa semántica) | `SELECT` sobre vistas publicadas `gold.*`, `ops.publication`, `ops.pipeline_run` y `quarantine.*`, siempre en `BEGIN READ ONLY` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §7) |
| `vaaet_olap_watch_role` *(planificado, `T13`)* | `postgres-olap` (worker, sólo **Ciclo de vigilancia**) | Sin `SELECT` sobre tablas: sólo `EXECUTE` de `ops.read_publication_freshness()` (hora de la última publicación y estado de la última corrida), con `default_transaction_read_only`; nunca escribe en `postgres-olap` ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §4) |
| `vaaet_olap_runner_role` *(planificado, Fase 1)* | `postgres-olap` (runner Medallón) | Escritura controlada sobre `bronze`, `silver`, `quarantine`, esquemas `gold_v*` y `ops.*`; consumo de `ops.run_requests` |
| `vaaet_olap_extractor_role` *(planificado, Fase 1)* | `postgres-oltp` (runner Medallón) | `SELECT` dentro de `BEGIN READ ONLY` sobre `vaaet_raw`, `vaaet_ml` y `vaaet_feedback`; sin escritura |
| `vaaet_olap_operator_role` *(planificado: se crea en la Fase 1, `T13`; lo usa la API desde la Fase 2)* | `postgres-olap` (API, apps `analytics` y `streams`) | `INSERT` en `ops.run_requests` (corrida, rollback y pedidos `event` que la API inserta al recibir el `NOTIFY` del worker, [ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §2) y cambio de estado en `quarantine`; sin DDL ni escritura de capas |
| `vaaet_app_runtime_role` *(planificado, Fase 1)* | `postgres-oltp` (API y worker) | en el esquema `vaaet_app`, `SELECT`, `INSERT` y `UPDATE` en fuentes, reglas, destinos, eventos de alertas y `watch_state` (los destinos se desactivan, no se borran), y `DELETE` sólo en fuentes y reglas (ADR-0053 §6; [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §5); en `vaaet_ops`, `SELECT`, `INSERT` y `UPDATE` (sin `DELETE`) en `analysis_jobs`, e `INSERT` y `SELECT` sin `UPDATE`, `DELETE` ni `TRUNCATE` en `retraining_cuts`, `review_holds`, `hold_media` y `media_deletions` ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §1 y §11); en `vaaet_app`, `secret_changes` también es sólo `INSERT` y `SELECT`; no escribe `hitl_sample` ni `pipeline_runs`; `EXECUTE` de `ops.review_hold_status()` y de `ops.purge_operational_rows()`, que es la única vía de borrado de jobs y eventos y que sólo invoca el worker ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2 y §5); `EXECUTE` sobre las funciones de sólo lectura del **Ciclo de vigilancia** (ADR-0054 §4); sin acceso a `vaaet_web` ni escritura en `vaaet_raw`, `vaaet_ml` ni `vaaet_feedback` |
| `vaaet_web_role` *(planificado, Fase 1)* | `postgres-oltp` (ORM de Django) | CRUD sólo sobre el esquema `vaaet_web`: usuarios, sesiones, `django-axes` y log del admin ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §3); sin DDL ni acceso a otros esquemas. El esquema, el rol y los `ALTER DEFAULT PRIVILEGES` los crea `provision-roles.sql` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §7) |
| **Identidad administrativa** (`alembic`) | `postgres-oltp` y `postgres-olap` | Única autorizada para `alembic upgrade head`, `provision-roles.sql` y `manage.py migrate` del esquema `vaaet_web` ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §3), en `db-migrate`; nunca en notebooks ni en la API |

---

## 4. Matriz de permisos consolidada

La API decide con qué rol SQL ejecuta cada acción (un engine por rol, [ADR-0044](adr/0044-internal-layered-modular-architecture.md) §8): tablas de la aplicación con `vaaet_app_runtime_role`, usuarios y sesiones con `vaaet_web_role` (ORM de Django), Bandeja HITL con `vaaet_reviewer_role`, consultas ROLAP con `vaaet_olap_reader_role` y pedidos de corrida o rollback con `vaaet_olap_operator_role`. El worker usa `vaaet_inference_role`, `vaaet_app_runtime_role` y, sólo para el **Ciclo de vigilancia**, `vaaet_olap_watch_role`.

| Acción | `operator` | `hitl_reviewer` | `data_engineer` | `ml_engineer` | `admin` | `super_admin` | Identidad administrativa |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Ver monitoreo, alternar HUD y ver alertas | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Operar Bandeja HITL y confirmar `Accident` (`3`) | | ✓ | | | | | |
| Consultar cubos ROLAP, cuarentena y minería vial | | | ✓ | ✓ | | ✓ | |
| Disparar corrida Medallón / rollback `gold` y cambiar el estado de la cuarentena | | | ✓ | | | ✓ | |
| Auditar rendimiento/deriva ML y registrar **Corte de reentrenamiento** | | | | ✓ | | ✓ | |
| Entrenar/evaluar en laboratorio y promover bundle DVC | | | | ✓ | | | |
| Configurar alertas globales | | | | | ✓ | ✓ | |
| Gestionar **Destinos de alertas** (URL con token) | | | | | | ✓ | |
| Ver la revisión activa del modelo (sólo lectura) | | | | ✓ | ✓ | ✓ | |
| Gestionar fuentes de video (`VideoSourcePort`), ver y cancelar jobs | | | | | ✓ | ✓ | |
| Borrar el video de una ventana `Accident` | | | | | | ✓ | |
| Gestionar usuarios/roles en la Consola `/ops/` | | | | | | ✓ | |
| Ver el panel de gobernanza (sólo lectura) | | | | | | ✓ | |
| Ejecutar migraciones DDL Alembic y provisionar roles DB | | | | | | | ✓ |

---

## 5. Catálogo de permisos de `vaaet-app`

Los endpoints de la API exigen **permisos**, nunca roles ([ADR-0046](adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, vigente con [ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md)). El `StrEnum` `Permission` de `vaaet_api.platform` y su mapeo rol → permisos deben coincidir con esta tabla; un test lo verifica. Cada usuario tiene un único rol, y `GET /api/v1/auth/me` devuelve sus permisos efectivos.

| Permiso | Acción de la matriz (§4) | `operator` | `hitl_reviewer` | `data_engineer` | `ml_engineer` | `admin` | `super_admin` |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|
| `monitor:view` | Ver monitoreo, alternar HUD y ver alertas | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `hitl:review` | Operar Bandeja HITL y confirmar `Accident` | | ✓ | | | | |
| `analytics:read` | Consultar cubos ROLAP, cuarentena y minería vial | | | ✓ | ✓ | | ✓ |
| `medallion:operate` | Disparar corrida Medallón / rollback `gold` y cambiar el estado de la cuarentena | | | ✓ | | | ✓ |
| `ml:audit` | Auditar rendimiento/deriva ML y registrar Corte de reentrenamiento | | | | ✓ | | ✓ |
| `alerts:configure` | Configurar alertas globales | | | | | ✓ | ✓ |
| `alert_destinations:manage` | Gestionar los **Destinos de alertas** en `/alerts`: crear, editar, probar, desactivar y activar, y cargar la URL con su token; las acciones que cambian un destino exigen reautenticación reciente ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §1) | | | | | | ✓ |
| `model:view` | Ver la revisión activa del modelo (sólo lectura) | | | | ✓ | ✓ | ✓ |
| `sources:manage` | Gestionar fuentes de video (`VideoSourcePort`), ver y cancelar jobs, y borrar los medios de un clip o de una fuente; sin `media:delete_accident`, borrar un clip con una ventana `Accident` responde `403` y el borrado por fuente omite esas ventanas ([ADR-0058](adr/0058-media-storage-and-retention.md)), incluidas las credenciales de cámaras RTSP/HLS y la **URL visible**, que sólo ven quienes tienen este permiso; cambiarlas exige reautenticación reciente ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §1 y §3) | | | | | ✓ | ✓ |
| `media:delete_accident` | Borrar el video de una ventana cuya etiqueta efectiva es `Accident` ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §3) | | | | | | ✓ |
| `users:manage` | Gestionar usuarios y roles, y revocar sesiones de otras cuentas, en la Consola `/ops/` | | | | | | ✓ |
| `governance:view` | Ver el panel de gobernanza (sólo lectura) | | | | | | ✓ |

Las filas «Entrenar/evaluar en laboratorio y promover bundle DVC» y «Ejecutar migraciones DDL» de §4 no son acciones de la aplicación web y no tienen permiso.

Toda **Sesión de acceso** válida (ADR-0049 §4) puede ver y cerrar sus propias sesiones, cambiar su contraseña en `/account` y reautenticarse (`POST /api/v1/auth/reauthenticate`, [ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §1), sin un permiso adicional. `users:manage` se ejerce en la **Consola `/ops/`** (el admin de Django), que gestiona cuentas, roles, resets y la revocación de sesiones de otras cuentas; `AdminSite.has_permission` exige ese permiso ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §1). Con `password_change_required`, la cuenta sólo puede cambiar su contraseña, consultar `/auth/me` y cerrar sesión hasta cambiarla. No se usan los `Group` ni los permisos por modelo de Django.

---

## 6. Reglas inviolables

- **Separación DDL**: ni notebooks ni la API ejecutan `CREATE TABLE`/`ALTER TABLE` de esquema productivo ni cargan credenciales administrativas (`VAAET_ADMIN_DB_*`, `RN-12`).
- **Confirmación de `Accident`**: ningún usuario ni rol automático puede publicar estado `3` sin validación humana explícita en `human_validations` con `notes` no vacía e `incident_context_reviewed = TRUE` (`RN-05`).
- **Separación de evaluación**: el notebook de evaluación es estrictamente *read-only* (`RN-08`).
- **Identidad de revisión**: `reviewer_id` registra un pseudónimo operativo no vacío, nunca DNI, email ni nombre legal real: `VAAET_REVIEWER_ID` en el laboratorio y el **Pseudónimo de revisión** generado por el sistema en la Bandeja HITL ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §1).
- **Aislamiento del navegador**: la SPA React nunca guarda credenciales ni accede directamente a `postgres-oltp`, `postgres-olap`, DVC, Cloudflare R2, Drive ni módulos Python.
