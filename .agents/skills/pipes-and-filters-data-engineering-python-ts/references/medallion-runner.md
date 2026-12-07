# Runner Medallón: contrato operativo

Resumen operativo de `docs/analytics-architecture.md` §3 y ADR-0039/ADR-0044 §6. Ante cualquier diferencia, manda el documento. Todo esto es **planificado** (`SPEC-04`, `SPEC-05`; código en `vaaet_persistence.olap`, contenedor `olap-runner`).

## Etapas

| # | Etapa | Base / rol | Transacción | Salida | Falla |
|---|---|---|---|---|---|
| 1 | Tomar trabajo | `postgres-olap` | `pg_advisory_lock` por dataset | corrida en `ops.pipeline_run` (`running`) | otra corrida activa → esperar al próximo ciclo |
| 2 | Extraer | `postgres-oltp`, `vaaet_olap_extractor_role` | `REPEATABLE READ, READ ONLY`, `statement_timeout = '60s'` | filas desde `(last_ts - 10 min, '')` hasta `now() - 2 min` | transitoria → backoff + jitter |
| 3 | Cargar `bronze` | `postgres-olap`, `vaaet_olap_runner_role` | **una** transacción: `INSERT … ON CONFLICT DO NOTHING` + `ops.watermark` | `bronze.*` append-only | corte → la próxima corrida converge por overlap |
| 4 | Validar → `silver` / `quarantine` | `postgres-olap` | por lote | `silver.*` tipado; `quarantine.telemetry_rejections` con `rule_violated`, `payload`, `run_id`, `status=pending` | dato inválido → cuarentena, sin reintento |
| 5 | Construir | `postgres-olap` | esquema `gold_v<YYYYMMDDTHHMM>_<short_uuid>` | estrella + SCD2 (`dim_camera_view`, `dim_model_bundle`) | bug → corrida `failed` |
| 6 | Compuertas | `postgres-olap` | lectura | `quality_status` | cualquier compuerta crítica falla → `DROP` del esquema, no se publica |
| 7 | Publicar | `postgres-olap` | **una** transacción: `CREATE OR REPLACE VIEW gold.<t>` para todas las tablas + `ops.publication (previous, version)` | `published` | rollback automático de la transacción |
| 8 | Retención | `postgres-olap` | aparte | se conservan las últimas N=5 versiones | no bloquea la publicación |

## Compuertas críticas

- Validez de tipos y rangos: `float64` finito, `confidence ∈ [0, 1]`, `traffic_state ∈ {0, 1, 2}` (las predicciones nunca son `Accident`; un `Accident` confirmado por una persona viene de `vaaet_feedback.human_validations` con `validated_state = 3` y es válido: no lo mandes a cuarentena ni amplíes la compuerta de predicciones, `RN-05`).
- Unicidad exacta por grano declarado.
- Integridad hecho → dimensión: cero huérfanos.
- Conciliación: `rows_read = rows_accepted + rows_quarantined`.
- SCD2: sin solapamientos ni huecos por clave natural y exactamente una fila con `is_current = true`.

## Disparadores

| Tipo | Origen | Ventana lógica |
|---|---|---|
| `schedule` | cada 30 min (SLO de frescura ≤ 60 min) | desde el watermark |
| `event` | la API inserta en `ops.run_requests` al recibir por `LISTEN/NOTIFY` el cierre de un job o de un lote HITL | desde el watermark |
| `manual` / `backfill` | `POST /api/v1/analytics/runs` (permiso `medallion:operate`) | `logical_start`/`logical_end` explícitos, **nunca `now()`** |
| `rollback` | `POST …/rollback` | repunta `gold.*` a `ops.publication.previous` y marca la corrida `rolled_back` |

El runner consulta `ops.run_requests` en cada ciclo de 60 s. La API nunca ejecuta el pipeline en su proceso.

## Registro por corrida (`ops.pipeline_run`)

`run_id`, `pipeline`, `logical_start`, `logical_end`, `trigger_kind`, `code_version` (Git SHA), `status` (`running | succeeded | failed | published | rolled_back`), `attempt`, `rows_read`, `rows_written`, `rows_quarantined`, `quality_status`, `output_version`, `error_class`, `started_at`, `finished_at`.

## Escenarios de recuperación

| Escenario | Acción |
|---|---|
| Compuerta falla | inspeccionar `ops.pipeline_run` y la cuarentena; los tableros siguen con la versión previa y su antigüedad; corregir y relanzar la ventana lógica |
| Error lógico ya publicado | rollback a `previous`, marcar `rolled_back`, backfill acotado tras el fix |
| Caída a mitad de extracción | re-ejecutar sin limpieza manual: overlap + `ON CONFLICT DO NOTHING` + watermark atómico ⇒ cero duplicados y cero pérdidas |
| Filas corregidas en cuarentena | pasar a `fixed` y reprocesar con un backfill de su ventana; o `discarded` con motivo |

## Pruebas exigidas (salida de la fase 1)

Idempotencia (dos corridas ⇒ mismo estado) · crash entre escritura y watermark · incremental equivalente a full refresh · invariante SCD2 · publicación atómica y rollback · advisory lock con dos corridas simultáneas.
