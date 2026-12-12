# Arquitectura analítica, Data Warehousing Medallón y minería de datos — VAAET

Estado: **Normativo — objetivo** (*planificado* en `SPEC-04`/`SPEC-05`; nada de este documento está implementado todavía) · Última actualización: 2026-12-12

Este documento detalla la plataforma analítica de VAAET gobernada por [ADR-0039](adr/0039-isolated-postgres-olap-medallion-atomic-publication.md), con ubicación de código, contenedores y roles definidos en [ADR-0044](adr/0044-internal-layered-modular-architecture.md), y alineada con el vocabulario de [GLOSSARY.md](../GLOSSARY.md). Las definiciones ejecutables viven en [`contracts/metrics.yml`](../contracts/metrics.yml) y [`contracts/sources.yml`](../contracts/sources.yml).

---

## 1. Principios de aislamiento y arquitectura Medallón

Ninguna consulta de tablero, reporte ROLAP, minería estadística ni extracción pesada de reentrenamiento golpea el OLTP primario (`postgres-oltp`). El almacén analítico corre aislado en un segundo contenedor PostgreSQL liviano (`postgres-olap`) dentro del mismo `docker-compose.yml`:

```mermaid
flowchart LR
    OLTP[("postgres-oltp\n(vaaet-db-v3)")] -->|"READ ONLY REPEATABLE READ\nwatermark (ts, id) + overlap + safety lag"| BRONZE["bronze.*\nAppend-only idempotente\nON CONFLICT DO NOTHING"]
    BRONZE -->|"dedupe por versión\ntipado float64 + conciliación"| SILVER["silver.*\nEntidades limpias"]
    BRONZE -. "errores de validez\no integridad" .-> QUAR["quarantine.*\nCuarentena con causa"]
    SILVER -->|"modelo estrella + SCD2\nconstruido en gold_v<ts>"| GATE{"Calidad bloqueante\n(unicidad, FK, conciliación, SCD2)"}
    GATE -->|"OK → swap atómico\nen 1 transacción"| GOLD["gold.*\nVistas estables publicadas\n+ ops.publication"]
    GATE -. "FALLO → DROP gold_v<ts>\nconserva versión previa" .-> KEEP["Última versión válida\n(antigüedad visible)"]
    GOLD --> SEM["API Django: capa semántica\nAllowlist desde contracts/metrics.yml"]
    GOLD --> MIN["vaaet-persistence[analytics]\nMinería clásica Python (float64)"]
    SEM --> UI["React SPA: tableros\n(data_engineer / ml_engineer)"]
    MIN --> UI
    MIN --> LAB["5 Notebooks vaaet-ml\n(VS Code / Colab GPU)"]
```

---

## 2. Modelo dimensional (`Bus Matrix`), grano y SCD2

### 2.1 Grano declarado y tablas de hechos (`gold`)

Para respetar la regla de **no unir hechos de distinto grano sin control de cardinalidad**, el esquema estrella separa los hechos físicos del tránsito de las evaluaciones de modelos:

| Tabla de hechos | Grano declarado | Tipo | Medidas clave |
|---|---|---|---|
| `gold.fct_traffic_minute` | 1 fila por **Ventana operativa** (`clip_id`, `record_time`) | Transaccional por minuto | `avg_speed` (`float64`), conteos vehiculares aditivos (`count_*`, `total_vehicles`), `heavy_vehicle_count`, `speed_measurement_quality`, `measurement_reliable`, `is_extreme`, `outlier_score` |
| `gold.fct_model_evaluation_minute` | 1 fila por `(Ventana operativa, model_revision)` | Transaccional por evaluación | `traffic_state` (`0..2`), `confidence`, `probability_margin`, `decision_abstained`, `accident_rule_triggered`, `validated_state` (`0..3`, nullable si no revisada), `review_mode` (`priority` / `blind` / `lab`, desde `human_validations.review_mode`, [ADR-0052](adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md)) |

*Regla de medidas no aditivas*: ratios como `heavy_vehicle_ratio`, `congestion_rate_pct` o `model_f1_macro_hitl` se recalculan siempre desde numerador y denominador agregados en SQL o Python; nunca se promedian porcentajes precalculados.

### 2.2 Dimensiones conformadas y *Bus Matrix*

| Proceso / Hecho | `dim_time` (Tipo 0) | `dim_camera_view` (**SCD Tipo 2**) | `dim_model_bundle` (**SCD Tipo 2**) |
|---|:-:|:-:|:-:|
| `fct_traffic_minute` | ✓ | ✓ | — |
| `fct_model_evaluation_minute` | ✓ | ✓ | ✓ |

- **`dim_time`**: calendario generado en `America/Argentina/Buenos_Aires` (fecha, hora, franja operativa, día de semana, indicador fin de semana/feriado). Los hechos siempre almacenan `TIMESTAMPTZ` en UTC.
- **`dim_camera_view` (SCD Tipo 2)**: registra `camera_view_sk`, `continuity_id`, perfil de calibración y vigencia (`valid_from`, `valid_to`, `is_current`) para analizar el puente *«como estaba calibrado entonces»*.
- **`dim_model_bundle` (SCD Tipo 2)**: registra `model_bundle_sk`, `model_version`, `model_revision` (SHA-256), etapa de ciclo de vida (`pilot`, `candidate`, `production`) y vigencia temporal.
- **Test obligatorio SCD2**: sin solapamientos ni huecos por clave natural y exactamente una fila con `is_current = true`.

### 2.3 Cuarentena vs. valores extremos

- **Errores técnicos → `quarantine.telemetry_rejections`**: filas con clave nula, conteos negativos, `total_vehicles` incoherente o timestamps fuera de dominio se desvían con `rule_violated`, `payload`, `run_id` y `status` (`pending | fixed | discarded`). Nunca se reintentan ciegamente ni se descartan sin registro. La API las lee con `vaaet_olap_reader_role` y cambia su estado con `PATCH /api/v1/analytics/quarantine/{id}` (`medallion:operate`, `vaaet_olap_operator_role`; [ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §3).
- **Valores extremos genuinos → se conservan y marcan**: un pico real de congestión o una caída abrupta de velocidad jamás se borra; se anota con `is_extreme = true` y `outlier_score` para interpretación diagnóstica.

---

## 3. Contrato de ejecución: idempotencia, publicación atómica, disparadores y resiliencia

### 3.1 Plano de control (`ops.*` en `postgres-olap`)
- **`ops.pipeline_run`**: `run_id` (UUID), `pipeline`, `logical_start`, `logical_end`, `trigger_kind` (`schedule | event | manual | backfill`), `code_version` (Git SHA), `status` (`running | succeeded | failed | published | rolled_back`), `attempt`, `rows_read`, `rows_written`, `rows_quarantined`, `quality_status`, `output_version`, `error_class`, `started_at`, `finished_at`.
- **`ops.watermark`**: `source`, `last_ts`, `last_id` (desempate para timestamps iguales), `run_id`, `updated_at`.
- **`ops.publication`**: `dataset`, `version`, `previous`, `published_at`, `run_id`.

### 3.2 Garantías por etapa
1. **Extracción incremental (`vaaet-persistence[analytics]`)**: ejecuta sobre `postgres-oltp` con `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` y `statement_timeout = '60s'`, leyendo desde `(last_ts - overlap, '')` hasta `now() - safety_lag` (10 min de *overlap*, 2 min de *safety lag*). Inserta en `bronze.*` con `ON CONFLICT DO NOTHING` y actualiza `ops.watermark` **en la misma transacción**.
2. **Construcción aislada y calidad bloqueante**: cada corrida materializa el esquema versionado `gold_v<YYYYMMDDTHHMM>_<short_uuid>` y corre las compuertas críticas:
   - Validez de tipos/rangos (`float64` finito, `confidence ∈ [0, 1]`, `traffic_state ∈ {0, 1, 2}`);
   - Unicidad exacta por grano declarado;
   - Integridad referencial hecho → dimensión (cero huérfanos);
   - Conciliación exacta (`rows_read = rows_accepted + rows_quarantined`);
   - Invariante SCD2 (cero vigencias solapadas).
3. **Publicación atómica multi-tabla y rollback**:
   - Si todas las compuertas críticas pasan, una única transacción `BEGIN ... COMMIT` ejecuta `CREATE OR REPLACE VIEW gold.<tabla> AS SELECT * FROM gold_v<ts>.<tabla>` para **todas las tablas simultáneamente** y actualiza `ops.publication (previous = version, version = <nueva>)`.
   - Si falla una compuerta crítica, se descarta `gold_v<ts>`, **no se publica nada** y los consumidores siguen viendo la última versión válida junto con su antigüedad real (`now() - published_at`).
   - **Rollback**: basta una transacción que repunta todas las vistas `gold.*` hacia `ops.publication.previous` (se conservan las últimas $N=5$ versiones antes de limpieza programada).

### 3.3 Disparadores y resiliencia (sin Airflow ni orquestadores pesados)
- **Protección de concurrencia**: `pg_advisory_lock` por dataset impide ejecuciones simultáneas sobre la misma salida.
- **Disparadores soportados**:
  - **Horario (`schedule`)**: timer/cron cada **30 min** (garantiza el SLO de frescura $\le 60\text{ min}$);
  - **Por evento (`event`)**: al finalizar un análisis de clip del worker o un lote de validaciones HITL. El worker emite `NOTIFY` y la API inserta el pedido en `ops.run_requests` con `vaaet_olap_operator_role`; el worker no escribe en `postgres-olap` ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §2) y sólo ejecuta `ops.read_publication_freshness()` con `vaaet_olap_watch_role` para la alerta `stale_data` ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §4);
  - **Manual / Backfill (`manual | backfill`)**: invocado por `data_engineer` indicando explícitamente `logical_start` y `logical_end` (nunca `now()`).
- **Ejecución** (ADR-0044): el runner vive en `vaaet_persistence.olap` y corre en el contenedor `olap-runner`. Extrae de `postgres-oltp` con `vaaet_olap_extractor_role` (`BEGIN READ ONLY`) y escribe en `postgres-olap` con `vaaet_olap_runner_role`. Los disparadores `event`, `manual`, `backfill` y los rollback llegan como filas en `ops.run_requests`, que inserta la API con `vaaet_olap_operator_role`; el runner las consume en cada ciclo. La API nunca ejecuta el pipeline.
- **Resiliencia**: fallos transitorios de red/lock aplican reintento con *backoff* exponencial + *jitter*; datos inválidos van a cuarentena sin reintento; caídas a mitad de carga se recuperan por reejecución idempotente gracias al *overlap* + `ON CONFLICT DO NOTHING`.

---

## 4. Minería de datos clásica (`vaaet-persistence[analytics]`)

Toda la analítica estadística corre en Python sobre `DataFrame float64` (módulo `vaaet_persistence.mining`, compartido entre la API y los notebooks de `vaaet-ml`):

1. **EDA progresivo obligatorio** (`univariado → bivariado → multivariado`):
   - *Univariado*: `n`, nulos, media, mediana, IQR, MAD, percentiles (`p01`, `p05`, `p50`, `p95`, `p99`), asimetría y proporción de ceros.
   - *Bivariado*: Spearman (robusta a colas pesadas), Mann–Whitney / Kruskal–Wallis con tamaño de efecto (`Cliff's delta`) y `V de Cramér` para categóricas.
   - *Multivariado*: matriz Spearman, **VIF** (multicolinealidad) y proyección **PCA**.
   - **Chequeo obligatorio de Paradoja de Simpson**: toda comparación de congestión o rendimiento entre modelos/períodos se repite estratificada por franja horaria, proporción de pesados y calidad cinemática; si el signo se invierte, prevalece el reporte estratificado.
2. **Anomalías temporales y multivariadas**:
   - **STL + Z-robusto (MAD)** sobre series de velocidad/flujo (`|z| > 3,5` marcado con contexto de valor esperado y desvío);
   - **`Isolation Forest`** (con `RobustScaler`) sobre features continuas para detectar combinaciones raras (p. ej. alta velocidad junto a alta tasa de estacionarios) útiles para auditar reglas de negocio y calidad de visión.
3. **Descubrimiento de patrones y dinámica vial**:
   - **Clustering (`K-Means` / `GMM`) validado por estabilidad bootstrap (`ARI` promedio + `Silhouette`)** para descubrir regímenes empíricos del puente y contrastarlos contra las 3 clases del MLP;
   - **Cadenas de Markov empíricas**: matriz de transición `Normal ⇄ Reduced ⇄ Congested` y distribución de tiempos de permanencia por estado.
4. **Fiabilidad y deriva del modelo (`ml_engineer`)**:
   - **PSI** (implementación única en `vaaet-core`, [ADR-0047](adr/0047-shared-psi-in-core-and-bundle-drift-reference.md)) y test **Kolmogorov–Smirnov (KS)** por feature contra la línea base del bundle vigente;
   - **auditoría de errores silenciosos**: tasa de desacuerdo modelo–persona en las ventanas del **Muestreo ciego**, con intervalo de confianza (ADR-0052), junto a la tasa de no respuesta: las ventanas ciegas reservadas que vencieron sin validarse (**Evidencia vencida**, ADR-0058 §3) no entran al desacuerdo, pero se informan para no ocultar un sesgo;
   - **ECE** (calibración), tasa de abstención, **Kappa de Cohen** y **F1-macro** sobre `effective_human_labels`.
5. **Regla de visualización y storytelling**:
   - Toda vista de la SPA y de los notebooks declara unidad, período, filtros, definición desde `contracts/metrics.yml`, frescura y completitud; separa explícitamente lo **observado** de lo **estimado/simulado** y nunca presenta correlaciones como causalidad.

---

## 5. Capa semántica con *allowlist* en la API

La API carga al iniciar `contracts/metrics.yml` (desde `VAAET_CONTRACTS_DIR`), construye el SQL con `vaaet_persistence.semantic` y valida cada consulta analítica contra la *allowlist* cerrada de métricas y dimensiones permitidas, y cachea resultados en un LRU en proceso con TTL de 300 s:
- Cero SQL arbitrario desde la interfaz web.
- Todas las consultas sobre `postgres-olap` corren en `BEGIN READ ONLY` con `SET LOCAL statement_timeout = '10s'`.
- Toda respuesta HTTP incluye metadatos obligatorios: `data_version` (desde `ops.publication`), `published_at`, `staleness_seconds`, `quality_status`, `filters` y `metrics` (unidad y dirección favorable).
- Errores estandarizados en formato **RFC 9457** (`application/problem+json`).

---

## 6. Runbook resumido de recuperación (fallos, backfill y rollback)

| Incidente | Acción operativa (`data_engineer` / `super_admin`) |
|---|---|
| **Fallo en calidad bloqueante** | Inspeccionar `ops.pipeline_run` y `quarantine.telemetry_rejections`; los tableros siguen operando sobre la versión publicada previa. Corregir regla o dato y relanzar la ventana lógica. |
| **Error lógico ya publicado en `gold`** | Ejecutar transacción de rollback repuntando `gold.*` a `ops.publication.previous`, marcar el run como `rolled_back` y lanzar *backfill* acotado tras el fix. |
| **Caída a mitad de extracción** | Reejecutar el runner sin limpieza manual: el *overlap* + `ON CONFLICT DO NOTHING` + *watermark* atómico garantiza `0` duplicados y `0` pérdidas. |
| **Restauración de `postgres-olap`** | Restaurar último `pg_dump --format=custom` o reconstruir desde `postgres-oltp` vía *backfill* por ventanas lógicas con concurrencia `1`. |
