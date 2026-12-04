# ADR-0039 — Almacén OLAP aislado (`postgres-olap`), Capa Medallón, publicación atómica y catálogo `contracts/metrics.yml`

- Estado: aceptada
- Fecha: 2026-12-04
- Decisor: Facundo Nicolás González
- Reemplaza: ADR-0038
- Complementa: ADR-0024, ADR-0028 y ADR-0029

## Contexto

En `ADR-0038` se propuso alojar la analítica ROLAP dentro de un esquema adicional del mismo servidor PostgreSQL transaccional (OLTP). Al aplicar criterios estrictos de ingeniería analítica (`SKL-BI-001`), se identificó que compartir instancia no aísla CPU, memoria, I/O ni conexiones frente a consultas analíticas, extracciones para entrenamiento o procesos de minería estadística, y que la capa de consumo requiere garantías explícitas de idempotencia, cuarentena, calidad bloqueante, publicación atómica multi-tabla y catálogo único de métricas.

Al mismo tiempo, el volumen esperado de VAAET (~525.600 filas/año a razón de una **Ventana operativa** por minuto) no justifica orquestadores pesados (Airflow/Spark), Data Warehouses gestionados ni motores columnares externos (ClickHouse/BigQuery/Snowflake) para un laboratorio académico con demo temporal de una semana.

## Opciones consideradas

1. **Almacén OLAP dedicado en segundo contenedor PostgreSQL liviano (`postgres-olap`) con arquitectura Medallón (`bronze → silver + quarantine → gold`), publicación atómica multi-tabla, runner Python idempotente con *run ledger*, `contracts/metrics.yml` + *allowlist* en FastAPI y extra opcional `vaaet-persistence[analytics]`** *(elegida)*.
2. Mantener vistas materializadas dentro de la misma instancia PostgreSQL OLTP (`ADR-0038`, descartada por falta de aislamiento físico de recursos y ausencia de cuarentena/publicación atómica).
3. Introducir Airflow 3 + dbt + ClickHouse/DuckDB + Cube externo (descartada por sobreingeniería frente al volumen real y restricción operativa de 2 entornos Docker Compose).

## Decisión

- **Aislamiento físico OLTP vs. OLAP**: `docker-compose.yml` separa la base transaccional (`postgres-oltp`, `vaaet-db-v3`) de un segundo contenedor PostgreSQL dedicado a analítica (`postgres-olap`). Ningún tablero, consulta ROLAP ni extracción de minería/entrenamiento ejecuta cargas pesadas directamente sobre el OLTP primario.
- **Extracción incremental idempotente**: un runner Python en `vaaet-persistence[analytics]` lee el OLTP en modo `READ ONLY REPEATABLE READ` con `statement_timeout` acotado, usando *watermark* compuesto `(record_time, id)` con ventana de solapamiento (*overlap*) y retraso de seguridad (*safety lag*), avanzando el *watermark* en la misma transacción de escritura a Bronce.
- **Arquitectura Medallón estricta en `postgres-olap`**:
  - **`bronze`**: ingesta cruda *append-only* idempotente (`ON CONFLICT DO NOTHING`) con `run_id` y linaje de origen.
  - **`silver` + `quarantine`**: tipado estricto `float64`, deduplicación determinista por versión de origen, conciliación exacta de conteos (`leídos = aceptados + cuarentena`) y aislamiento de errores técnicos en `quarantine.telemetry_rejections` con causa (`rule_violated`, `status`), sin borrar nunca valores extremos genuinos del tránsito.
  - **`gold`**: esquema estrella con grano declarado explícitamente en dos hechos separados —`fct_traffic_minute` (grano: 1 fila por **Ventana operativa**) y `fct_model_evaluation_minute` (grano: 1 fila por `(Ventana operativa, model_revision)`)— unidos a tres dimensiones conformadas: `dim_time`, `dim_camera_view` (**SCD Tipo 2**) y `dim_model_bundle` (**SCD Tipo 2**).
- **Publicación atómica, calidad bloqueante y rollback**: cada corrida construye el lote en un esquema versionado (`gold_v<ts>`), ejecuta compuertas críticas de calidad (validez, unicidad, integridad referencial, conciliación y no-solapamiento SCD2) y sólo si pasan repunta todas las vistas públicas `gold.*` y actualiza `ops.publication` dentro de **una única transacción** (rollback inmediato volviendo al puntero `previous`). Los errores críticos bloquean la publicación y mantienen la última versión válida con su antigüedad visible.
- **Disparadores simples sin orquestador pesado**: el runner se protege contra concurrencia mediante `pg_advisory_lock`, opera siempre sobre su ventana lógica (no `now()`), registra `ops.pipeline_run`/`ops.watermark`/`ops.publication` y se dispara por cron (cada 30 min, SLO frescura $\le 60\text{ min}$), por evento al cerrar un clip/lote HITL o manualmente por el rol `data_engineer`.
- **Catálogo único y minería compartida**: `contracts/metrics.yml` y `contracts/sources.yml` viven en la raíz como fuente única de fórmulas, unidades, metas, OKRs y *guardrails*; FastAPI expone una capa semántica con *allowlist* estricta (sin SQL arbitrario ni fórmulas duplicadas en el frontend). Los módulos de minería estadística clásica en Python (`float64`: EDA progresivo, Paradoja de Simpson, STL+MAD, `Isolation Forest`, Clustering+ARI+PCA, Cadenas de Markov y PSI/KS+ECE+Kappa) viven en el extra opcional `vaaet-persistence[analytics]`, compartidos entre `vaaet-app/api` y `vaaet-ml` sin contaminar `vaaet-core`.
- **Fidelidad `float64` hacia el MLP**: el entrenamiento sigue leyendo datos tipados (`DOUBLE PRECISION → DataFrame float64 → paquete sellado typed-csv-v1 / Parquet → np.ndarray (N, 19)`), nunca JSON (`RN-11`, `RN-13`).

## Motivos

- Cumple las reglas de aislamiento OLTP/OLAP, idempotencia, cuarentena, publicación atómica y gobernanza de métricas sin sumar dialectos SQL nuevos ni infraestructura desproporcionada.
- Comparte una única implementación de minería estadística y contratos entre la Web App y los notebooks respetando las fronteras del monorepo (`ADR-0021`, `ADR-0028`).

## Consecuencias

- (+) Aislamiento real de recursos en Docker Compose con rollback instantáneo y frescura auditable en todos los tableros.
- (+) Cero duplicación de fórmulas KPI entre backend, frontend y notebooks.
- (−) Agrega un segundo contenedor PostgreSQL ligero al `docker-compose.yml` y exige migraciones Alembic específicas para `postgres-olap` bajo autoridad exclusiva de `vaaet-persistence`.
