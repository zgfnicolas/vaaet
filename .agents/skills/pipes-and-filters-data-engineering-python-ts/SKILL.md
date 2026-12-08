---
name: pipes-and-filters-data-engineering-python-ts
description: Diseñar, implementar, revisar y depurar los flujos por etapas (Pipe-and-Filter) de VAAET — el pipeline de visión síncrono por frame de vaaet-core (FramePacket → PerceptionPacket → TrackingPacket → MotionPacket → RenderedFramePacket en VisionPipelineSession, FrameOverlay como sink planificado en SPEC-03), la cadena de inferencia engineer_features → scaler → model → policy, las etapas batch de vaaet_ml.workflows con manifiestos de etapa, el job del worker por segmento de 60 s y el runner Medallón (extract → bronze → silver/quarantine → build gold_v<ts> → compuertas → publish) — con paquetes inmutables, un solo dueño del estado mutable, sin colas ni hilos en el core (RN-03), orden y continuity_id, idempotencia por clave natural, watermark y comprobantes, reconciliación rows_read = accepted + quarantined, cuarentena como DLQ, reintentos sólo para fallas transitorias, métricas por etapa, buffers acotados y pruebas por filtro y de extremo a extremo. Usala siempre que se agregue, reordene o depure una etapa, filtro, sink, job, workflow de notebook o paso del Medallón, se discuta batch vs streaming, colas, concurrencia, reintentos, backfill, cuarentena o reconciliación de conteos, aunque no se diga "pipeline".
---

# Pipe-and-Filter e ingeniería de datos en VAAET

Guía operativa para agentes. No reemplaza a `AGENTS.md`, ADR-0044 (§1, §2, §4, §6), ADR-0039, `docs/analytics-architecture.md`, `docs/business-rules.md` (`RN-02`, `RN-03`, `RN-08`, `RN-13`), `docs/sad.md` ni `docs/ml/model-artifact-contract.md`: ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

Dónde vive cada etapa lo decide `layered-architecture-python-ts`; el SQL de cada paso, `postgresql-engineering`; cuánto construir, `pragmatic-engineering-complexity-control`; el modelo dimensional, las métricas y la minería, `analytics-engineering-bi-python-ts`; el ciclo del MLP, `ml-lifecycle-tabular-mlp-python`; los notebooks, `notebooks-jupyter-colab-engineering`; el detector y el tracker, `yolo-vehicle-detection-tracking-python`; la velocidad, `trajectory-speed-estimation-cv-python`.

Prioridades: correctitud de los datos → determinismo y trazabilidad → idempotencia y recuperación → simplicidad → rendimiento medido.

## 0. Antes de tocar un pipeline

| Pregunta | Por qué |
|---|---|
| ¿Cuál de los cinco pipelines de §1 es? | cada uno tiene su modelo de ejecución; no se mezclan |
| ¿Cuál es la unidad (frame, minuto, segmento, lote, corrida)? | define la clave de idempotencia y el grano de las métricas |
| ¿Qué etapa es dueña del estado mutable? | sólo una; el resto recibe y devuelve valores inmutables |
| ¿Qué pasa si se corta a la mitad y se repite? | si duplica o pierde, el diseño no está terminado |
| ¿Cómo se reconcilian los conteos? | toda fila leída termina contada en algún lado |
| ¿Toca `FEATURE_COLS`, `continuity_id`, `model_revision` o estados? | contrato fijo: plan + ADR |

### Formato de entrega

- **Diseño**: diagrama de etapas con el tipo de paquete entre cada una, dueño del estado, clave de idempotencia, invariante de conteo y política de error por etapa (tabla *etapa / entrada / salida / falla / qué pasa*).
- **Implementación**: código de la etapa + prueba del filtro aislado + prueba de extremo a extremo o idempotencia.
- **Revisión**: hallazgos por severidad: pérdida o duplicación de datos > violación de contrato (`RN-xx`) > concurrencia implícita > observabilidad > estilo.

## 1. Los pipelines del sistema

| Pipeline | Estado | Ejecución | Unidad | Dueño del estado |
|---|---|---|---|---|
| Visión (`vaaet.vision.pipeline`) | vigente | streaming **síncrono** por frame, ordenado | `FramePacket` | `VisionPipelineSession` (una por video) |
| Inferencia (`vaaet.inference.engine`) | vigente | cadena funcional | ventana de minutos de un `continuity_id` | ninguno: funciones puras + bundle cargado |
| Workflows del laboratorio (`vaaet_ml.workflows`) | objetivo (`SPEC-02`, fases de ADR-0044 §4); hoy `vaaet_ml.workflow_state` | batch secuencial por etapas | dataset / corrida | el workflow; etapas `frozen → frozen` |
| Job del worker (`vaaet_api.worker`) | planificado (`SPEC-07`) | cola persistida, concurrencia 1 | segmento de 60 s o clip | fila de `analysis_jobs` |
| Medallón (`olap-runner`) | planificado (`SPEC-04`/`SPEC-05`) | batch incremental cada 30 min + eventos | corrida por dataset | `ops.*` en `postgres-olap` |

### Visión

- Una sesión mutable por video; filtros internos (`_perceive` → `_track` → `_measure_motion` → `_render`) que intercambian paquetes `frozen` validados en `__post_init__`. Se mantiene como **sesión única**: no se convierte en un framework de filtros enchufables (ADR-0044 §2).
- Variación sólo en los extremos, vía `Protocol`: `FrameCapture` (fuente), `Detector`, `FrameWriter` (sink). `FrameOverlay` (`SPEC-03`) se agrega como **sink observador síncrono**: recibe el paquete final, no modifica el flujo y no decide nada.
- Tiempo medido por etapa con `PipelineMetricsCollector.measure(stage, ...)`; no agregues otro mecanismo de métricas.
- El cierre de minuto (`_complete_minute`) es el puente con la telemetría: cada minuto completo produce una fila con el `continuity_id` vigente; un cambio de vista declarado (`VideoViewPlan`) reinicia el estado y rota la continuidad (`RN-02`).

### Inferencia

`engineer_features → scaler → model → policy`, funcional y sin estado oculto. Las 19 `FEATURE_COLS` en orden contractual; el bundle se valida *manifest-first* antes de deserializar (`RN-04`, `RN-06`). La política es conservadora y nunca emite `Accident` (`RN-05`). La ventana móvil se arma con minutos del **mismo** `continuity_id`; mezclar continuidades es un bug de datos, no de rendimiento.

### Workflows del laboratorio

- Un módulo por notebook; cada etapa es `def stage(inp: XInput) -> XOutput` con dataclasses `frozen`, registrada en los manifiestos de etapa de `vaaet_ml.workflow_state` (estado, intento, publicación verificada).
- El notebook ejecuta y muestra etapa por etapa; el orden, los contratos y la lógica viven en código testeado. Lógica en una celda = etapa faltante.
- Evaluación estrictamente *read-only* (`RN-08`); separación `SEED_BOOTSTRAP` / `HITL_RETRAINING` y holdout congelado (`RN-07`).

### Job del worker

`tomar job (SKIP LOCKED) → cargar historia del continuity_id → analyze_video(segmento) → inferir → persistir minuto + comprobante → NOTIFY (< 1 KB) → succeeded`. Heartbeat cada 15 s; huérfanos > 120 s vuelven a `queued`, máximo 3 intentos. Las trazas por cuadro van a JSONL junto al segmento, no por `NOTIFY`. Un hueco > 90 s rota el `continuity_id`.

### Medallón

`extract (READ ONLY, watermark) → bronze (ON CONFLICT DO NOTHING, watermark en la misma transacción) → silver | quarantine → build gold_v<YYYYMMDDTHHMM>_<uuid> → compuertas bloqueantes → publish (swap de vistas) → retención N=5`. Detalle y valores en `references/medallion-runner.md`.

## 2. Reglas de diseño

1. **Paquetes inmutables entre etapas** (`@dataclass(frozen=True, slots=True)` con validación en `__post_init__`). Una etapa no muta su entrada.
2. **Un solo dueño del estado mutable** por pipeline (sesión, fila de job, tablas `ops`). Nada de estado global ni cachés de módulo.
3. **Sin colas, hilos, procesos ni `asyncio` dentro de `vaaet-core`** (`RN-03`). La única cola de trabajo de análisis es `vaaet_ops.analysis_jobs` en `vaaet-app` (ADR-0044 §6), con concurrencia 1 porque garantiza el orden por fuente; `ops.run_requests` es sólo la bandeja de pedidos del runner Medallón, que la consume de a una corrida por dataset bajo advisory lock. Paralelizar es una decisión de arquitectura, no una optimización local.
4. **Determinismo**: misma entrada + misma `model_revision` + mismos parámetros ⇒ misma salida. Nada de `now()` dentro de un filtro (inyectá un reloj, como `PipelineMetricsCollector(clock=...)`), nada de orden de diccionarios o sets en la salida, semillas fijadas en entrenamiento.
5. **Contratos explícitos en cada borde**: tipos de paquete en el core; `typed-csv-v1` y `float64` hacia la persistencia (`RN-11`, `RN-13`); `contracts/metrics.yml` hacia la capa semántica. Un cambio de contrato es versionado, no silencioso.
6. **Etapas chicas con un solo motivo de falla dominante**. Si una etapa lee, transforma y escribe, separá la transformación pura para probarla sin I/O.
7. **No inventes infraestructura de streaming**: Kafka, Redis Streams, Celery, Polars, DuckDB, OpenLineage u OpenTelemetry no están en el stack. Proponerlos es agregar dependencias (y probablemente un ADR), con evidencia de que el diseño actual no alcanza para ~525k filas/año.

## 3. Idempotencia y recuperación

| Pipeline | Clave / mecanismo | Qué pasa al repetir |
|---|---|---|
| Visión → telemetría | `(clip_id, record_time)` `UNIQUE` | el minuto ya persistido no se duplica |
| Lote del laboratorio | `persistence_receipts` en la misma transacción + `content_fingerprint` | reintento detectado y reconciliado (`reconciles_run_id`), no reescrito |
| Job del worker | estado de la fila + clave natural del minuto | un job re-encolado reprocesa el segmento sin duplicar |
| Medallón | watermark `(last_ts, last_id)` + overlap 10 min + safety lag 2 min + `ON CONFLICT DO NOTHING` | la corrida repetida converge al mismo resultado |
| Publicación `gold` | swap atómico + `ops.publication.previous` | rollback sin reconstruir |

- La idempotencia la da la clave natural, no el reintento ni un `SELECT` previo.
- Escribir datos y avanzar el watermark (o confirmar el comprobante) en **la misma transacción**. Un corte entre ambos sólo puede causar reprocesamiento, nunca pérdida.
- Backfill = la misma corrida con otro rango, por `ops.run_requests`; nunca un script paralelo con otra lógica.

## 4. Errores: clasificar antes de reaccionar

| Clase | Ejemplo | Reacción |
|---|---|---|
| Dato inválido (contrato roto en una fila) | velocidad negativa, `record_time` fuera de rango, `NaN` en una feature | Medallón: fila a `quarantine.telemetry_rejections` con motivo (`pending` → `fixed`/`discarded`); laboratorio: fallar el lote con mensaje claro (nunca descartar en silencio) |
| Contrato roto en el lote | columnas distintas a `FEATURE_COLS`, bundle con manifiesto inválido | fallar rápido, sin escritura parcial (`RN-06`) |
| Falla transitoria | conexión caída, `40001`, `lock_timeout` | runner Medallón: reintento con backoff exponencial y jitter; worker: el job vuelve a la cola por heartbeat; laboratorio y `vaaet-persistence`: sin reintento automático de escrituras |
| Bug | `KeyError`, tipo inesperado | fallar, registrar en `pipeline_runs`/logs y corregir; nunca a cuarentena |

La cuarentena es la DLQ del sistema: se puede consultar, corregir y reprocesar, y entra en la reconciliación. Un `except Exception: continue` dentro de un filtro es pérdida de datos.

## 5. Reconciliación y observabilidad

- **Invariante de conteo** por corrida: `rows_read = accepted + quarantined` (Medallón); `processed_counts` vs `inserted_counts` en el comprobante (laboratorio). Si no cierra, la corrida falla aunque no haya excepciones.
- Compuertas de calidad **bloqueantes** antes de publicar: validez de tipos y rangos, unicidad por grano, cero huérfanos hecho → dimensión, conciliación exacta y cero vigencias SCD2 solapadas. Un `gold_v…` que no pasa no se publica.
- Métricas por etapa con el mecanismo existente (`PipelineMetrics`, `pipeline_runs`, `ops.*`, manifiestos de etapa): duración, filas de entrada/salida/rechazadas, `model_revision`, `continuity_id`. Logs estructurados con `run_id`/`job_id`, sin rutas privadas ni secretos.
- **Buffers acotados** en todo borde asíncrono: ring buffer SSE de 900 eventos por fuente, heartbeat 15 s, `NOTIFY` < 1 KB. Del lado web, el consumidor SSE también acota su buffer y reconecta con `Last-Event-ID` (`typescript-engineering`).

## 6. Pruebas

- **Filtro aislado**: entrada construida a mano → salida esperada; casos límite (frame vacío, track que aparece y desaparece, minuto incompleto, `NaN`).
- **Fakes en los puertos** (`Detector`, `FrameCapture`, `FrameWriter`) para probar la sesión sin video ni YOLO.
- **Extremo a extremo** con un video o lote chico versionado como fixture público; comparar telemetría con tolerancia explícita sólo donde la física lo justifica.
- **Idempotencia**: correr dos veces ⇒ mismo estado. **Crash**: cortar entre escritura y watermark ⇒ la siguiente corrida converge. **Equivalencia**: incremental vs full refresh ⇒ mismo `gold` (criterio de salida del Medallón).
- **Contrato**: el orden y nombre de `FEATURE_COLS` y el formato de paquete se verifican con tests, no con comentarios.
- Validaciones de Colab, GPU o Drive no se reportan como ejecutadas si no se corrieron.

## 7. Antipatrones del repo

Colas, hilos, `multiprocessing` o `asyncio` en `vaaet-core` · worker con concurrencia > 1 · filtro que muta su entrada · estado global o caché de módulo · `now()` dentro de un filtro · convertir la sesión de visión en un framework de plugins · lógica de etapa en celdas · `except: continue` · descartar filas sin cuarentena ni conteo · reintentar errores de datos o bugs · reintentar escrituras en `vaaet-persistence` · watermark fuera de la transacción de carga · backfill con lógica distinta a la corrida normal · publicar `gold` con compuertas fallidas · mezclar `continuity_id` en la ventana móvil · emitir `Accident` automáticamente · trazas por frame por `NOTIFY` · buffers sin límite · Kafka/Polars/DuckDB/OpenLineage sin ADR.

## 8. Definition of Done

- Diagrama de etapas con paquetes, dueño del estado, clave de idempotencia e invariante de conteo actualizado en el doc dueño (`docs/sad.md`, `docs/analytics-architecture.md` o el workflow).
- Etapas puras probadas aisladas; prueba de extremo a extremo e idempotencia en verde.
- Política de error por etapa explícita; cuarentena y reconciliación cubiertas cuando aplica.
- Métricas por etapa con el mecanismo existente; sin concurrencia implícita nueva.
- `lint-imports`, Pyright y pruebas del componente en verde; `CHANGELOG.md` actualizado.

## Referencias del skill

- `references/medallion-runner.md` — contrato operativo del runner Medallón: disparadores, transacciones, watermark, cuarentena, compuertas, publicación y rollback.
