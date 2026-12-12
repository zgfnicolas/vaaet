# Modelo de datos PostgreSQL — `vaaet-db-v3`

Estado: **Normativo** (§1–§7 vigentes en `vaaet-persistence==0.3.3`; §8 planificado) · Versión soportada: **PostgreSQL 17** ([ADR-0044](adr/0044-internal-layered-modular-architecture.md)) · Última actualización: 2026-12-12

Alembic es la única autoridad DDL ([ADR-0024](adr/0024-provider-neutral-postgresql-and-schema-as-code.md)), salvo el esquema `vaaet_web`, que gobiernan las migraciones de Django (`RN-12`, §8).
La fuente de verdad del schema son las revisiones `0001` a `0006` en
[`vaaet-persistence/src/vaaet_persistence/migrations/versions/`](../vaaet-persistence/src/vaaet_persistence/migrations/versions/).
Este documento describe relaciones, significado de campos, políticas referenciales y tratamiento de datos sensibles.

---

## 1. Diagrama ER

```mermaid
erDiagram
    TRAFFIC_DATA ||--o{ TELEMETRY_FEATURES : "source_record_id (nullable)"
    TELEMETRY_FEATURES ||--o{ TRAFFIC_PREDICTIONS : "telemetry_feature_id"
    TRAFFIC_PREDICTIONS ||--o{ HUMAN_VALIDATIONS : "prediction_id"
    PIPELINE_RUNS ||--o{ TRAFFIC_DATA : "pipeline_run_id"
    PIPELINE_RUNS ||--o{ TELEMETRY_FEATURES : "pipeline_run_id"
    PIPELINE_RUNS ||--o{ TRAFFIC_PREDICTIONS : "pipeline_run_id"
    PIPELINE_RUNS ||--o{ HUMAN_VALIDATIONS : "pipeline_run_id (nullable)"
    PIPELINE_RUNS ||--o| PERSISTENCE_RECEIPTS : "pipeline_run_id"
    PIPELINE_RUNS ||--o| PIPELINE_RUNS : "reconciles_run_id"

    PIPELINE_RUNS {
      uuid id PK
      text workflow
      text status
      timestamptz started_at
      timestamptz completed_at
      text database_user
      text application_name
      text application_version
      text model_revision
      uuid reconciles_run_id FK
    }
    PERSISTENCE_RECEIPTS {
      uuid pipeline_run_id PK_FK
      text operation
      text fingerprint_algorithm
      char content_fingerprint
      jsonb processed_counts
      jsonb inserted_counts
      timestamptz confirmed_at
      name database_user
    }
    TRAFFIC_DATA {
      bigint id PK
      uuid pipeline_run_id FK
      text clip_id
      text continuity_id
      timestamptz record_time
      text telemetry_schema_version
      text numeric_representation
    }
    TELEMETRY_FEATURES {
      bigint id PK
      bigint source_record_id FK
      uuid pipeline_run_id FK
      text feature_schema_version
      text clip_id
      text continuity_id
      timestamptz record_time
      text numeric_representation
    }
    TRAFFIC_PREDICTIONS {
      bigint id PK
      bigint telemetry_feature_id FK
      uuid pipeline_run_id FK
      smallint traffic_state "0-2"
      text model_version
      text model_revision
      boolean accident_rule_triggered
      text numeric_representation
    }
    HUMAN_VALIDATIONS {
      uuid id PK
      bigint prediction_id FK
      uuid pipeline_run_id FK
      smallint validated_state "0-3"
      text reviewer_id
      timestamptz reviewed_at
      uuid supersedes_validation_id FK
    }
```

---

## 2. Contratos por tabla y clave idempotente

| Tabla | Responsabilidad | Clave idempotente natural |
|---|---|---|
| `vaaet_raw.traffic_data` | Telemetría v3 observada por minuto completo | `(clip_id, record_time)` |
| `vaaet_ml.telemetry_features` | Fotografía inmutable de las 19 `FEATURE_COLS` (excepción deliberada a 3FN para paridad train/serve) | `(pipeline_run_id, clip_id, record_time, feature_schema_version)` |
| `vaaet_ml.traffic_predictions` | Predicción MLP + política temporal (`0–2`; `Accident` prohibido) | `(telemetry_feature_id, model_revision)` |
| `vaaet_feedback.human_validations` | Validación humana *append-only* (`0–3`) | `id` (UUID) + cadena lineal por `supersedes_validation_id` |
| `vaaet_ops.pipeline_runs` | Registro auditable redactado de ejecuciones (`collection`, `inference`, `training`, `review`) | `id` (UUID) |
| `vaaet_ops.persistence_receipts` | Prueba transaccional inmutable del contenido confirmado (`sha256-persistence-contract-v1`) | `pipeline_run_id` |

---

## 3. Diccionario de datos (campos contractuales clave)

> Las medidas continuas, ratios y probabilidades usan `DOUBLE PRECISION` (`float64`); los conteos usan `INTEGER`/`BIGINT` no negativos y las fechas usan `TIMESTAMPTZ` UTC (`RN-13`).

### `vaaet_raw.traffic_data`
| Campo | Tipo | Nulo | Significado / Restricción |
|---|---|---|---|
| `id` | `BIGINT` | No | Identificador surrogate autogenerado |
| `pipeline_run_id` | `UUID` (FK) | No | Corrida de `vaaet_ops.pipeline_runs` que insertó la fila |
| `clip_id` | `TEXT` | No | Identificador del clip fuente (sin separadores de ruta) |
| `continuity_id` | `TEXT` | No | Tramo físico continuo; reinicia por cambio de vista o hueco > 90 s (`RN-02`) |
| `record_time` | `TIMESTAMPTZ` | No | Cierre UTC del minuto completo observado (`RN-01`) |
| `avg_speed` | `DOUBLE PRECISION` | No | Velocidad media robusta en km/h (`>= 0`) |
| `count_car`..`count_bicycle`, `total_vehicles` | `INTEGER` | No | Conteos por clase (`>= 0`) y suma total coherente |
| `near_zero_motion_count`, `stationary_confirmed_count`, `rejected_speed_count`, `recovered_track_count`, `speed_sample_count` | `INTEGER` | Sí | Contadores de calidad cinemática (`>= 0`) |
| `speed_measurement_quality`, `optical_flow_tracking_ratio` | `DOUBLE PRECISION` | Sí | Ratios de calidad en `[0, 1]` |
| `telemetry_schema_version` | `TEXT` | Sí | Versión del contrato de telemetría (ej. `traffic-telemetry-v3`) |
| `numeric_representation` | `TEXT` | No | `float64` (nuevo) o `legacy-rounded` (histórico `NUMERIC`) |

### `vaaet_ml.telemetry_features`
| Campo | Tipo | Nulo | Significado / Restricción |
|---|---|---|---|
| `id` | `BIGINT` | No | Identificador surrogate |
| `source_record_id` | `BIGINT` (FK) | Sí | Enlace a `vaaet_raw.traffic_data` cuando proviene de raw en DB |
| `pipeline_run_id` | `UUID` (FK) | No | Corrida que generó el snapshot |
| `feature_schema_version` | `TEXT` | No | Versión contractual de las 19 features (ej. `traffic-features-v3`) |
| `clip_id`, `continuity_id`, `record_time` | `TEXT` / `TIMESTAMPTZ` | No | Identidad espacio-temporal del minuto |
| `avg_speed`, `total_vehicles`, `count_*`, `heavy_vehicle_ratio`, `delta_speed`, `delta_count`, `transition_flag`, `speed_variance`, `cumulative_delta_speed`, `low_speed_persistence`, `speed_measurement_quality`, `optical_flow_tracking_ratio`, `near_zero_motion_*`, `stationary_confirmed_*`, `rejected_speed_count`, `recovered_track_count`, `speed_sample_count`, `hour_of_day`, `weather_condition` | `DOUBLE PRECISION` / `INTEGER` / `SMALLINT` | Sí (según columna) | Valores del snapshot exacto de features y calidad (`transition_flag IN (0,1)`, `hour_of_day 0..23`) |
| `data_origin`, `synthetic_scenario` | `TEXT` | No | Procedencia (`real` / sintético controlado; defaults `'real'`, `'observed'`) |
| `numeric_representation` | `TEXT` | No | `float64` o `legacy-rounded` |

### `vaaet_ml.traffic_predictions`
| Campo | Tipo | Nulo | Significado / Restricción |
|---|---|---|---|
| `id` | `BIGINT` | No | Identificador surrogate |
| `telemetry_feature_id` | `BIGINT` (FK) | No | Snapshot exacto de features evaluado |
| `pipeline_run_id` | `UUID` (FK) | No | Corrida de inferencia |
| `traffic_state`, `state_label` | `SMALLINT`, `TEXT` | No | Estado publicado automático: sólo `0` (`Normal`), `1` (`Reduced`), `2` (`Congested`) (`RN-05`) |
| `confidence`, `model_confidence`, `probability_margin`, `accident_evidence_score` | `DOUBLE PRECISION` | No / Sí | Evidencia probabilística finita en `[0, 1]` |
| `model_version`, `model_revision` | `TEXT` | No | Etiqueta semántica y SHA-256 (`^[0-9a-f]{64}$`) del bundle exacto (`RN-07`) |
| `decision_abstained`, `measurement_reliable`, `accident_rule_triggered`, `accident_alert_started` | `BOOLEAN` | No / Sí | Banderas de abstención y confiabilidad. `accident_rule_triggered` marca cada ventana de un **Candidato de incidente** mientras dura; `accident_alert_started`, sólo la ventana en que empieza (para alertar una vez) |
| `numeric_representation` | `TEXT` | No | `float64` o `legacy-rounded` |

### `vaaet_feedback.human_validations`
| Campo | Tipo | Nulo | Significado / Restricción |
|---|---|---|---|
| `id` | `UUID` | No | Identificador de la validación (PK) |
| `prediction_id` | `BIGINT` (FK) | No | Predicción evaluada |
| `pipeline_run_id` | `UUID` (FK) | Sí | Corrida `review` que persistió la decisión |
| `validated_state` | `SMALLINT` | No | Estado validado por persona: `0..3` (`3 = Accident`) |
| `reviewer_id` | `TEXT` | No | Pseudónimo no vacío del revisor |
| `reviewed_at` | `TIMESTAMPTZ` | No | Marca temporal UTC de la revisión |
| `notes` | `TEXT` | Sí | Obligatoria y no vacía cuando `validated_state = 3` (`RN-05`) |
| `review_source` | `TEXT` | No | Origen de la revisión (default `'colab'`; la Bandeja HITL web usa `'web'`, ADR-0052) |
| `review_mode` *(planificado, `T12`)* | `TEXT` | No | `priority`, `blind` o `lab` (filas existentes: `lab`); modalidad de la revisión (ADR-0052) |
| `incident_context_reviewed` | `BOOLEAN` | No | Obligatorio `TRUE` cuando `validated_state = 3` (`RN-05`) |
| `supersedes_validation_id` | `UUID` (FK) | Sí | Validación previa reemplazada *append-only* (misma predicción, sin bifurcaciones) |

### `vaaet_ops.pipeline_runs` y `vaaet_ops.persistence_receipts`
| Tabla | Campos clave | Significado / Restricción |
|---|---|---|
| `pipeline_runs` | `id`, `workflow`, `status`, `started_at`, `completed_at`, `database_user`, `application_name`, `application_version`, `git_commit`, `model_revision`, `input_rows`, `output_rows`, `error_category`, `reconciles_run_id` | Ciclo de vida (`running`/`succeeded`/`failed`); rechaza material de conexión; `error_category` guarda sólo clase de excepción sin mensajes ni secretos; `reconciles_run_id` enlaza reconciliación verificada. |
| `persistence_receipts` | `pipeline_run_id`, `operation`, `fingerprint_algorithm`, `content_fingerprint`, `processed_counts`, `inserted_counts`, `model_revision`, `confirmed_at`, `database_user` | Comprobante inmutable grabado en la misma transacción (`raw-telemetry`, `classified-telemetry`, `human-validation`) con SHA-256 canónico (`RN-10`, `RN-13`). |

---

## 4. Políticas referenciales (`ON DELETE`)

| Relación | Política real en migraciones | Motivo |
|---|---|---|
| `traffic_data → telemetry_features` | `ON DELETE RESTRICT` | Evita borrar telemetría base referenciada por snapshots de features. |
| `telemetry_features → traffic_predictions` | `ON DELETE CASCADE` | Justificación: una predicción no tiene validez aislada sin su snapshot exacto de 19 features; además, cualquier predicción con revisión HITL queda bloqueada por el `RESTRICT` hijo en `human_validations`, evitando borrados silenciosos de evidencia humana. |
| `traffic_predictions → human_validations` | `ON DELETE RESTRICT` | El *ground truth* humano es inmutable y nunca puede borrarse por cascada. |
| `human_validations → human_validations` (`supersedes_validation_id`) | `NO ACTION` | Preserva íntegra la cadena *append-only* de correcciones. |
| `review_holds → analysis_jobs` *(planificado, `T12`)* | `ON DELETE RESTRICT` | Una reserva HITL es append-only y conserva su job; la purga filtra los jobs con reservas antes de borrar ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2 y §5). |
| `alert_rules → alert_destinations` *(planificado, `T12`)* | `ON DELETE RESTRICT` | Un destino en uso se desactiva, no se borra ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §3). |
| `pipeline_runs → traffic_data / telemetry_features / traffic_predictions / human_validations / persistence_receipts / pipeline_runs` | `ON DELETE RESTRICT` | Garantiza trazabilidad completa y auditoría de ejecuciones y comprobantes. |

---

## 5. Vistas y funciones operativas

- `vaaet_feedback.effective_human_labels`: único nodo terminal válido por predicción (excluye cadenas con conflictos).
- `vaaet_feedback.review_queue`: cola de revisión con estado vigente y bandera `validation_conflict`.
- `vaaet_feedback.human_validation_conflicts`: detecta grafos históricos inválidos y los aísla del entrenamiento supervisado (`RN-09`).
- `public.traffic_data`, `public.telemetry_raw`, `public.traffic_classifications`: vistas de compatibilidad *read-only* durante 4.x (no usar en código nuevo).
- *(Planificado, `T12`)* Funciones `SECURITY DEFINER` de sólo lectura y `STABLE` para el **Ciclo de vigilancia** del worker: accidentes confirmados desde un instante (sólo id de validación, fuente, minuto y momento; sin probabilidades, notas ni pseudónimo) y conteo de reservas de triage sin validar ni vencer por antigüedad, leído de `review_holds` (sólo conteo y antigüedad), con `REVOKE EXECUTE … FROM PUBLIC` y `EXECUTE` sólo para `vaaet_app_runtime_role`. Además, con las mismas garantías (`search_path` fijo, `REVOKE EXECUTE … FROM PUBLIC`), `ops.review_hold_status()` (`STABLE`; estado de cada reserva: validada, `Accident`, con medios, vencida) sólo para `vaaet_app_runtime_role`; `ops.review_inbox_candidates()` (`STABLE`; reservas sin validar, no vencidas y con medios, sin semilla ni etiquetas), `ops.claim_review_window()` (`VOLATILE`; elige e inserta la presentación en una transacción, con lock por ventana) y `ops.current_presentation()` (`STABLE`; última presentación y si hay validación efectiva, sin etiqueta ni notas) sólo para `vaaet_reviewer_role`, que no lee `review_holds` ni inserta directo en `hitl_sample`; y `ops.purge_operational_rows()` para `vaaet_app_runtime_role`: purga diaria de eventos en estado final por `created_at` y luego de jobs terminados por `finished_at`, con más de `VAAET_OPS_RETENTION_DAYS`, sin jobs con reservas ni referenciados por eventos vivos; su propietario tiene `DELETE` sólo sobre `analysis_jobs` y `alert_events` ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2 y §5). En `postgres-olap`, `ops.read_publication_freshness()` para `vaaet_olap_watch_role` (`T13`) ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §4).
- `vaaet_ops.start_pipeline_run`, `finish_pipeline_run`, `record_persistence_receipt`, `read_pipeline_run_audit_state`, `complete_verified_reconciliation` y `vaaet_feedback.list_pending_validation_audits`: funciones `SECURITY DEFINER` con `search_path` fijo que evitan `UPDATE`/`DELETE` directo de tablas históricas.

---

## 6. Datos sensibles y privados (Ley 25.326)

| Dato / Activo | Clasificación | Tratamiento en VAAET |
|---|---|---|
| Videos fuente `.mp4` (cámaras SISE) | Material con posibles datos identificables (vehículos/patentes) | Nunca se almacena en PostgreSQL ni en Git; procesamiento local/Colab efímero con acceso restringido. |
| Medios de `vaaet-app` (clips subidos, segmentos RTSP/HLS y JSONL) *(planificado)* | Material con posibles datos identificables (vehículos, patentes, personas) | Sólo en el volumen `media` del servidor, nunca en PostgreSQL, Git ni S3. Retención de [ADR-0058](adr/0058-media-storage-and-retention.md) y `RN-16`: 7 días por defecto, hasta validarse con tope de 30 si hay revisión pendiente, y sin plazo para un `Accident` validado. Acceso con sesión y `monitor:view` (o `hitl:review` para las copias de revisión); borrado manual auditado en `media_deletions`; en la demo, el teardown borra todo. VAAET no lee patentes ni reconoce rostros ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §4). |
| `reviewer_id` | Identificador operativo | Se carga un pseudónimo, nunca DNI, email ni nombre legal real: en el laboratorio, `VAAET_REVIEWER_ID`; en la Bandeja HITL, el **Pseudónimo de revisión** de la cuenta, generado por el sistema (ADR-0051 §1). |
| `ip` y `user_agent` de las sesiones de acceso *(planificado)* | Dato personal técnico | Se borran con la sesión o, como máximo, en la siguiente purga; en la demo, el teardown destruye todo en 7 días o menos (ADR-0051 §4). |
| Planes multi-vista `*.vaaet-view-plan.private.json` | Configuración privada de geometría/cámara | Excluidos de Git y DVC (`.gitignore`); cargados localmente por el consumidor. |
| Credenciales DB y certificados TLS | Secretos de infraestructura | Sólo en Colab Secrets o `.env` local; conexiones con `verify-full` recomendado; nunca registrados en `pipeline_runs`. |

---

## 7. Roles, normalización y backups

- **Roles de grupo vigentes**: `vaaet_collection_role`, `vaaet_inference_role`, `vaaet_training_role`, `vaaet_reviewer_role`. Los roles planificados de la aplicación y del almacén OLAP (`vaaet_app_runtime_role`, `vaaet_olap_*`) y el detalle de permisos viven en [roles y permisos](roles.md). El administrador ejecuta `alembic upgrade head` y [`provision-roles.sql`](../vaaet-persistence/src/vaaet_persistence/migrations/provision-roles.sql), que también creará el esquema `vaaet_web`, `vaaet_web_role` y sus `ALTER DEFAULT PRIVILEGES` (`T12`, ADR-0051 §7).
- **Particionamiento**: no se particiona antes de 10 millones de filas o evidencia medida por tamaño/planes; llegado el caso se evaluará particionamiento mensual por `record_time`.
- **Backups**: `pg_dump --format=custom --no-owner --no-acl --schema=vaaet_raw --schema=vaaet_ml --schema=vaaet_feedback --schema=vaaet_ops --file=vaaet-db-v3.backup`. Cuando exista `vaaet-app`, el respaldo de la demo agrega `--schema=vaaet_web` y excluye los datos de la tabla de sesiones (`--exclude-table-data`): las cuentas y sus pseudónimos hacen falta para interpretar las validaciones HITL (ADR-0051 §7). La guía operativa completa vive en [`postgresql-guide.md`](operations/postgresql-guide.md).


### Uso de `JSONB`

No hay motor NoSQL: los datos semiestructurados acotados van en columnas `JSONB` de PostgreSQL. Así comparten transacción, roles SQL, backups y migraciones con las tablas relacionales.

- **Usos permitidos**:
  - conteos de los comprobantes (`vaaet_ops.persistence_receipts.processed_counts` e `inserted_counts`, vigente desde `0006`);
  - reglas de alerta (*planificado*, `SPEC-04`/`SPEC-06`);
  - parámetros de configuración de cada fuente de video (*planificado*, `SPEC-04`/`SPEC-07`);
  - payload crudo en cuarentena del almacén OLAP (*planificado*, `SPEC-04`).
- **Obligatorio**:
  - `CHECK (jsonb_typeof(columna) = 'object')` en la tabla;
  - en la aplicación, validación del contenido con un esquema tipado (Pydantic en la API) antes de escribir.
- **Prohibido**:
  - las 19 `FEATURE_COLS`, que siguen en `DOUBLE PRECISION` (`RN-13`);
  - relaciones entre entidades, que van en columnas con FK;
  - todo campo que se filtre, ordene o una con otras tablas de forma habitual, que va en una columna propia.
- **Cuándo revisar la regla**: un uso nuevo de `JSONB` se agrega a esta lista en el mismo PR que lo introduce. Un motor NoSQL se decide con un ADR nuevo.

---

## 8. Tablas planificadas por ADR-0044 *(planificado)*

Las crean migraciones `0008+` de la cadena OLTP (`SPEC-04`, `T12`, después de la `0007` de `T47`) y la cadena OLAP independiente (`migrations_olap/`, `T13`). Sus columnas definitivas se fijan en esas migraciones; acá se registra su propósito y su dueño.

| Tabla | Base | Propósito | Escribe (privilegios en [roles.md](roles.md) §3) |
|---|---|---|---|
| `vaaet_ops.retraining_cuts` | `postgres-oltp` | **Corte de reentrenamiento** inmutable (`cut_id`, timestamp, motivo, autor) que delimita el lote del notebook `03_retrain_hitl_classifier` | Sólo inserción: `vaaet_training_role` (laboratorio, `vaaet_ml.workflows.cuts`) y `vaaet_app_runtime_role` (API `ml_ops`, `T29`) (ADR-0051 §7) |
| `vaaet_ops.hitl_sample` | `postgres-oltp` | Presentación en la Bandeja HITL, append-only: una fila por presentación: ventana (`prediction_id`, sin restricción única), persona, modo copiado de la reserva y momento; sin semilla, que vive en `review_holds`. Una ventana tiene a lo sumo una presentación vigente (15 min), que controla `ops.review_inbox_candidates()` (ADR-0052, [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §4) | `vaaet_reviewer_role` (API `hitl`) |
| `vaaet_ops.review_holds` | `postgres-oltp` | Reservas de ventanas para la Bandeja HITL que el worker hace al cerrarlas, append-only: ventana (`prediction_id`, una sola vez), `job_id` (FK a `analysis_jobs`, `ON DELETE RESTRICT`), modo (`priority`/`blind`), semilla y momento; definen qué medios se conservan ([ADR-0058](adr/0058-media-storage-and-retention.md) §2) | `vaaet_app_runtime_role` (worker) |
| `vaaet_ops.hold_media` | `postgres-oltp` | Estado de los medios de cada reserva, append-only: `prediction_id` (FK a `review_holds`), evento (`copy_done`, `copy_failed`, `deleted`), motivo del borrado (`retention`, `hitl_expired`, `manual`) y momento; el worker reanuda al arrancar las copias sin `copy_done` ni `copy_failed` ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §1) | `vaaet_app_runtime_role` (worker) |
| `vaaet_ops.media_deletions` | `postgres-oltp` | Auditoría append-only de los borrados manuales de video, sin FK a `analysis_jobs` ni a `video_sources` porque la purga borra jobs: dos filas por borrado: el pedido (la API, al responder `202`: quién, cuándo, alcance `job` o `source` con su id y si se confirmó con revisiones pendientes) y el resultado (el worker: `completed` o `failed`) ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §3, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §11) | `vaaet_app_runtime_role` (API y worker) |
| `vaaet_ops.analysis_jobs` | `postgres-oltp` | Cola de jobs del worker (`queued`, `running`, `succeeded`, `failed`, `cancelled`, `expired`; [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §5), tomada con `FOR UPDATE SKIP LOCKED`, concurrencia 1; incluye `heartbeat_at` y `attempts` para recuperar jobs huérfanos, y en los jobs de clips subidos `rights_attested_by` (UUID del usuario, sin FK) y `rights_attested_at`, exigidos por un `CHECK` según el tipo de job ([ADR-0057](adr/0057-video-sources-enabled-in-the-aws-demo.md) §2), y, para medios, `media_deleted_at`, `media_deleted_reason` (`retention`, `hitl_expired`, `buffer_evicted`, `manual`), `media_delete_requested_at` y `media_delete_requested_by` (UUID, sin FK; [ADR-0058](adr/0058-media-storage-and-retention.md)) | `vaaet_app_runtime_role` (API y worker) |
| `vaaet_app.video_sources`, `vaaet_app.alert_rules`, `vaaet_app.alert_events` | `postgres-oltp` | Tablas de la aplicación en el esquema `vaaet_app` ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §6; `SPEC-06`, `SPEC-07`); `video_sources` usa un `source_id` UUID generado por la API y guarda `kind` (inmutable), la URL visible (esquema, host y puerto), la URL completa cifrada (`BYTEA`, sobre sellado ligado a `source_id` y `kind`) y su `key_id`, con un `CHECK` que exige el cifrado sólo si `kind = 'rtsp_hls'`, y `status` (`active`, `stopped`, `archived`) con `archived_at` para la baja lógica ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §2 y §3); reglas con `alert_type` (`CHECK` sobre los 8 tipos del catálogo), umbral en `JSONB` validado y FK al destino (`ON DELETE RESTRICT`), nula si y sólo si `alert_type = 'job_failed'`; la migración siembra la única regla `job_failed` (índice único parcial), que un trigger `BEFORE DELETE` impide borrar ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §7); el evento suma `destination_id` (copiado de la regla al crearlo), `delivery_error_code` y sólo una prueba (`is_test`) puede no tener regla ni tipo ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §5 y §6); el evento de alerta guarda `alert_type`, `is_test`, `dedup_key` `UNIQUE` y `delivery_status` (`pending`, `sent`, `failed` o `skipped`; `pending` hasta que el worker lo toma; un evento sin webhook nace `skipped`, [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §5; ADR-0051 §6, [ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §4) | CRUD de `vaaet_app_runtime_role`, sólo en `vaaet_app` |
| `vaaet_app.alert_destinations` | `postgres-oltp` | **Destinos de alertas**: nombre único, proveedor, URL cifrada (`BYTEA`, sobre sellado que liga nombre y proveedor), `key_id` (SHA-256 truncado de la clave pública), pista pública por proveedor, `is_active`, autor y fechas ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §2 y §3) | CRUD de `vaaet_app_runtime_role`, sin `DELETE` efectivo de un destino referenciado (`RESTRICT`) |
| `vaaet_app.secret_changes` | `postgres-oltp` | Auditoría append-only y polimórfica de los secretos que cargan las personas: `subject_type` (`alert_destination` o `video_source`) y `subject_id` sin FK, quién, cuándo, acción (destinos: `create`, `update`, `deactivate`, `activate`, `test`, `rotate`; fuentes: `create`, `update`, `rotate`, `archive`), nombre y pista o URL visible, y la declaración de autorización al crear una fuente; nunca la URL completa ni su ruta ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) §3, [ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §6) | Sólo `INSERT` y `SELECT` para `vaaet_app_runtime_role` (`REVOKE UPDATE, DELETE, TRUNCATE` y trigger que falla; precisa ADR-0053 §6) |
| `vaaet_app.watch_state` | `postgres-oltp` | Estado del **Ciclo de vigilancia**: una fila por tarea periódica (`task`, `last_run_at`, `cursor`), para que un reinicio no repita ni salte tareas; tope de 24 h hacia atrás ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §5) | `vaaet_app_runtime_role` (worker) |
| `ops.run_requests` | `postgres-olap` | Pedidos de corrida Medallón (incluidos los `event` que la API inserta al recibir el `NOTIFY` del worker, ADR-0053 §2) o rollback de `gold` emitidos por la API y consumidos por `olap-runner` | `vaaet_olap_operator_role` (inserta), `vaaet_olap_runner_role` (consume) |

### Esquema `vaaet_web` (Django, ADR-0049)

Las tablas de identidad **no** son de Alembic: las crean y migran las migraciones de Django en el esquema `vaaet_web` de `postgres-oltp` ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §3), con la identidad administrativa en `db-migrate`. El esquema, `vaaet_web_role` y sus privilegios los crea `provision-roles.sql` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §7). Las usa sólo Django, con `vaaet_web_role`. Ninguna tabla de Alembic tiene clave foránea hacia este esquema: las referencias a una persona usan el id del usuario (UUID) o el pseudónimo `reviewer_id`.

| Tabla | Propósito |
|---|---|
| Usuario (`accounts.User`) | Cuenta de la aplicación: id UUID, email único sin distinguir mayúsculas, hash Argon2, `role` con `CHECK` sobre los 6 roles de ADR-0040, `is_active`, `is_staff` (derivado del rol), `must_change_password` (reset por `super_admin`) y `reviewer_pseudonym` (lo genera el sistema: `rev-` + 8 caracteres base32, único, inmutable y sin `@`; es el `reviewer_id` de sus validaciones HITL, nunca el email ni el nombre). Las cuentas no se borran, se desactivan (ADR-0051 §1) |
| Sesión (`accounts.Session`) | Sesión opaca de Django con `user_id` (indexado), `created_at`, `last_activity`, `ip` y `user_agent`; revocar es borrar la fila |
| Tablas de `django-axes` | Intentos y bloqueos de login por cuenta (y por IP en producción) |
| Log del admin y `contenttypes` | Tablas del framework que usa el admin de Django (`/ops/`) |

Las columnas definitivas las fija `T20`.
