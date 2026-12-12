# Reglas de negocio — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-12

Cada regla lleva un identificador único (`RN-xx`), su origen normativo y el
módulo donde se aplica. Las reglas prevalecen sobre resúmenes y notebooks.

---

## Visión y telemetría

### RN-01 — Ventanas completas de un minuto
La telemetría observada se agrega estrictamente por ventanas completas de un minuto; cualquier tramo final incompleto se descarta y ante ausencia de detecciones no se fabrican promedios históricos.
- **Origen**: [ADR-0013](adr/0013-on-demand-data-collection-workflow.md), [ADR-0025](adr/0025-calibrated-multi-view-video-segments.md)
- **Se aplica en**: `vaaet-core/src/vaaet/vision/analysis.py`

### RN-02 — Continuidad temporal e intervalos calibrados
Un cambio de vista declarado en `VideoViewPlan` o un hueco temporal superior a 90 segundos inicia un nuevo `continuity_id`, reinicia el estado de flujo óptico, SORT, velocidad, estacionario e histéresis, y descarta cualquier minuto mixto que cruce una transición.
- **Precisión** *(planificado, `T26`)*: en `vaaet-app`, reemplazar la URL de una fuente RTSP/HLS, esté en marcha o detenida, también inicia un nuevo `continuity_id`, igual que un segmento que se descarta sin procesar; lo aplica el worker, y `vaaet-core` sigue sin conocer URLs ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §3, [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §1 y §9, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §9).
- **Origen**: [ADR-0025](adr/0025-calibrated-multi-view-video-segments.md), [ADR-0026](adr/0026-temporal-continuity-and-immutable-model-revisions.md)
- **Se aplica en**: `vaaet-core/src/vaaet/vision/view_plan.py`, `vaaet-core/src/vaaet/vision/analysis.py`

### RN-03 — Pipeline de visión síncrono y ordenado
El procesamiento de video ejecuta filtros *Pipe-and-Filter* síncronos y ordenados con una única sesión mutable por clip; dentro de `vaaet-core` (y de su uso desde notebooks) no se introducen colas, *threads* ni *processes* sin mediciones comparables en Colab y aprobación explícita.
- **Alcance**: la regla rige el pipeline de `vaaet-core`. En `vaaet-app` (planificado, `SPEC-07`) se permite únicamente la cola de jobs persistida en PostgreSQL con concurrencia 1 que define [ADR-0044](adr/0044-internal-layered-modular-architecture.md): cada job ejecuta el pipeline síncrono completo, sin concurrencia interna. La captura RTSP/HLS agrega un proceso hijo FFmpeg que graba segmentos mientras el worker procesa; está fuera del pipeline Python y no lo paraleliza ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §1).
- **Origen**: [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md), [ADR-0044](adr/0044-internal-layered-modular-architecture.md)
- **Se aplica en**: `vaaet-core/src/vaaet/vision/` y, a futuro, el worker de `vaaet-app/api`

---

## Clasificación y estados del tráfico

### RN-04 — Contrato inmutable de 19 features
Las 19 columnas de `FEATURE_COLS` conservan su nombre, orden exacto y semántica tanto en entrenamiento como en inferencia; toda modificación exige un nuevo esquema versionado y ADR aprobado.
- **Origen**: [ADR-0010](adr/0010-mlops-pipeline-19-features.md), [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md)
- **Se aplica en**: `vaaet-core/src/vaaet/settings.py`, `vaaet-core/src/vaaet/features/`

### RN-05 — Política de estados y prohibición de `Accident` automático
El modelo MLP tiene exactamente tres salidas aprendidas (`0: Normal`, `1: Reduced`, `2: Congested`). El estado público `3: Accident` nunca se publica de forma automática: un candidato de incidente conserva `Congested` hasta que una persona lo confirme con nota obligatoria y verificación del contexto temporal.
- **Precisión** *(planificado, `T22`, `T34`)*: en la Bandeja HITL, un `Accident` con «contexto parcial» (falta parte del ±2 min) se puede confirmar sin excepción a esta regla: la nota sigue siendo obligatoria y la persona declara qué parte del contexto faltó ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §9).
- **Origen**: [ADR-0014](adr/0014-hierarchical-traffic-state-and-incident-policy.md)
- **Se aplica en**: `vaaet-core/src/vaaet/inference/traffic_state.py`, `vaaet_feedback.human_validations` (constraint SQL)

```text
Estados automáticos (MLP + política temporal):
  Normal (0) ⇄ Reduced (1) ⇄ Congested (2)   [+ marca candidato de incidente]

Estado humano exclusivo (HITL):
  Predicción automática (0..2) ──[revisión humana con nota + contexto]──▶ Accident (3)
```

---

## Bundle, entrenamiento y evaluación MLOps

### RN-06 — Deserialización *manifest-first* del bundle v3
Todo bundle de cuatro archivos (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`) valida su manifiesto, `input_policy`, compatibilidad de features y checksums SHA-256 antes de deserializar cualquier binario.
- **Origen**: [ADR-0012](adr/0012-ml-web-boundary-and-artifact-contract.md), [ADR-0027](adr/0027-complete-bundle-identity-and-hitl-integrity.md), [contrato del bundle](ml/model-artifact-contract.md)
- **Se aplica en**: `vaaet-core/src/vaaet/artifacts/`, `vaaet-core/src/vaaet/inference/`

### RN-07 — Inmutabilidad de revisiones y separación semilla/HITL
Cada bundle se identifica unívocamente por su `model_revision` (SHA-256) e incluye su `training_input_lock`. `SEED_BOOTSTRAP` y `HITL_RETRAINING` son modos explícitos que no contaminan el holdout humano congelado.
- **Origen**: [ADR-0017](adr/0017-seed-bootstrap-and-hitl-retraining.md), [ADR-0018](adr/0018-versioned-frozen-human-holdouts.md), [ADR-0019](adr/0019-immutable-seed-and-hitl-datasets.md), [ADR-0026](adr/0026-temporal-continuity-and-immutable-model-revisions.md)
- **Se aplica en**: `vaaet-ml/src/vaaet_ml/training/`

### RN-08 — Evaluación estrictamente *read-only*
El notebook de evaluación Champion--Challenger audita métricas emparejadas y drift sin crear `pipeline_run`, escribir en PostgreSQL, mutar DVC ni promover modelos automáticamente.
- **Origen**: [ADR-0018](adr/0018-versioned-frozen-human-holdouts.md), [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md)
- **Se aplica en**: `vaaet-ml/notebooks/evaluation/evaluate_models_and_eda.ipynb`, `vaaet-ml/src/vaaet_ml/evaluation/`

---

## HITL y auditoría verificable

### RN-09 — Exclusión de predicciones sin revisar y resolución de cadenas
Las predicciones automáticas sin revisión humana nunca se utilizan como *ground truth*. Las validaciones en `vaaet_feedback.human_validations` son *append-only* y el entrenamiento sólo consume el nodo terminal de cadenas sin conflictos (`effective_human_labels`).
- **Origen**: [ADR-0015](adr/0015-postgresql-namespaces-security-and-hitl.md), [ADR-0029](adr/0029-postgresql-numeric-fidelity-and-hitl-consistency.md)
- **Se aplica en**: `vaaet-persistence/src/vaaet_persistence/review_persistence.py`, vistas `vaaet_feedback.*`

### RN-10 — Bloqueo por evidencia de auditoría pendiente
Ninguna decisión humana se admite para entrenamiento supervisado ni publicación en catálogo HITL sin comprobante de auditoría verificado (`persistence_receipts` y `list_pending_validation_audits`).
- **Origen**: [ADR-0031](adr/0031-hitl-integrity-and-coordinated-catalog-publication.md), [ADR-0033](adr/0033-verifiable-persistence-recovery-and-hitl-audit.md), [ADR-0034](adr/0034-uniform-review-audit-evidence.md)
- **Se aplica en**: `vaaet-persistence/src/vaaet_persistence/receipts.py`, `vaaet-ml/src/vaaet_ml/data/hitl_catalog.py`

### RN-11 — Coherencia de sesión HITL y paquetes tipados sin pérdida
Una sesión de revisión sella todas las columnas exportables del frame y se invalida ante alteraciones; la recuperación de decisiones se vincula estrictamente a la sesión, corrida, clip, minuto, `continuity_id` y `model_revision` originales, serializando ZIP con `typed-csv-v1`.
- **Origen**: [ADR-0030](adr/0030-operational-idempotency-and-portable-hitl-coherence.md), [ADR-0035](adr/0035-review-recovery-and-lossless-packages.md), [ADR-0036](adr/0036-coherent-hitl-sessions-and-typed-integers.md)
- **Se aplica en**: `vaaet-ml/src/vaaet_ml/data/package_codec.py`, `vaaet-ml/src/vaaet_ml/data/review_orchestration.py`

---

## Persistencia PostgreSQL y activos

### RN-12 — Alembic como única autoridad DDL y mínimo privilegio
Los notebooks nunca crean ni alteran tablas. Toda evolución de schema ocurre mediante migraciones versionadas en `vaaet-persistence` ejecutadas por la identidad administrativa fuera de Colab, aplicando TLS y roles separados por workflow. **Única excepción**: el esquema `vaaet_web` (cuentas, sesiones y bloqueos de `vaaet-app`) lo gobiernan las migraciones de Django, ejecutadas por la misma identidad administrativa en `db-migrate`; el esquema, su rol y sus privilegios los crea `provision-roles.sql`, y ninguna tabla de Alembic tiene clave foránea hacia él.
- **Origen**: [ADR-0024](adr/0024-provider-neutral-postgresql-and-schema-as-code.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §3, [ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §7
- **Se aplica en**: `vaaet-persistence/src/vaaet_persistence/migrations/`, `vaaet-persistence/src/vaaet_persistence/settings.py`

### RN-13 — Fidelidad `float64`, modos explícitos y comprobantes transaccionales
Las columnas continuas se almacenan como `DOUBLE PRECISION` con procedencia `numeric_representation` (`float64` vs. `legacy-rounded`); la lectura `CURRENT` vs. `LEGACY` se elige explícitamente sin fallback por excepción, y toda escritura operacional registra su comprobante dentro de la misma transacción.
- **Origen**: [ADR-0029](adr/0029-postgresql-numeric-fidelity-and-hitl-consistency.md), [ADR-0032](adr/0032-complete-cycle-integrity.md), [ADR-0033](adr/0033-verifiable-persistence-recovery-and-hitl-audit.md)
- **Se aplica en**: `vaaet-persistence/src/vaaet_persistence/queries.py`, `vaaet-persistence/src/vaaet_persistence/receipts.py`

---

## Serving y licenciamiento

### RN-14 — Vía obligatoria para ejecución con Ultralytics YOLO
Cualquier ejecución o futuro serving que incorpore `vaaet-core[vision]` con Ultralytics YOLO sólo puede publicarse como demo pública bajo `AGPL-3.0-only` con activos aprobados y el [checklist de publicación](governance/agpl-demo-release-checklist.md) completo, o bajo una licencia comercial Ultralytics Enterprise verificada fuera de Git.
- **Precisión**: los clips subidos durante la demo son una clase de activo aprobada con declaración de derechos, sin redistribución y borrados con el teardown ([ADR-0057](adr/0057-video-sources-enabled-in-the-aws-demo.md) §2).
- **Origen**: [ADR-0022](adr/0022-agpl-public-demo-path.md), [registro de licencias de terceros](governance/third-party-licenses.md)
- **Se aplica en**: Gobernanza del repositorio y futura frontera `vaaet-app/`

---

## Detector y perfiles de ejecución

### RN-15 — Variante de referencia y perfiles de ejecución del detector *(aceptada, pendiente de implementación)*
Una vez implementada, la telemetría se produce con la **Variante de referencia del detector** (`yolo11m`); cualquier otra variante exige una excepción explícita registrada junto con el **Perfil de ejecución** de la corrida, y la duración del clip nunca selecciona la variante. Un perfil sólo cambia el motor de inferencia (backend, precisión y dispositivo), se valida contra el hardware sin recurrir a otro perfil en silencio y se adopta únicamente tras superar el **Control de equivalencia** contra la referencia FP32.
- **Estado**: aceptada; implementación pendiente en `SPEC-12` (hasta entonces el core conserva la selección por duración).
- **Origen**: [ADR-0042](adr/0042-detector-execution-profiles-and-reference-variant.md)
- **Se aplica en**: `vaaet-core/src/vaaet/vision/detector.py`, `vaaet-core/src/vaaet/settings.py`

### RN-16 — Retención de medios *(aceptada, pendiente de implementación)*
La telemetría, los estados, las validaciones y los comprobantes se conservan siempre, aunque se borre el video. El video de una ventana reservada para la Bandeja HITL no se borra antes de validarse o de cumplirse su tope, salvo por borrado manual auditado; el de una ventana validada como `Accident` se conserva y sólo puede borrarlo a mano quien tenga `media:delete_accident` (`super_admin`). «`Accident`» se evalúa sobre la etiqueta efectiva: si se corrige a otra, vuelve a la retención normal desde la corrección. Una reserva sin validar que pierde sus medios cuenta como sin respuesta.
- **Estado**: aceptada; implementación pendiente en `SPEC-07` (`T12`, `T22`, `T25`, `T26`).
- **Origen**: [ADR-0058](adr/0058-media-storage-and-retention.md), [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §3, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §2 y §3
- **Se aplica en**: futuro worker de `vaaet-app` y `vaaet_ops.media_deletions`

### RN-17 — Secretos de integraciones *(aceptada, pendiente de implementación)*
Las URLs completas de los Destinos de alertas y de las cámaras RTSP/HLS sólo se guardan cifradas con el sobre sellado; la API cifra y sólo el worker descifra. Ninguna respuesta, log ni auditoría las devuelve completas.
- **Estado**: aceptada; implementación pendiente en `SPEC-06` y `SPEC-07` (`T12`, `T20`, `T23`, `T24`, `T25`, `T26`).
- **Origen**: [ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md), [ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md)
- **Se aplica en**: futuros `vaaet_api.platform` (cifrado) y worker de `vaaet-app` (descifrado)
