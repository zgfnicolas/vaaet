# Consultas de diagnóstico (PostgreSQL 17)

Ejecutalas con una identidad de sólo lectura sobre el catálogo; nunca pegues su salida con DSN, usuarios reales o datos de filas en issues públicos.

## Plan real

```sql
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT record_time, avg_speed
FROM vaaet_raw.traffic_data
WHERE continuity_id = $1 AND record_time >= $2 AND record_time < $3
ORDER BY record_time;

-- DML: ANALYZE lo ejecuta de verdad
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) UPDATE vaaet_ops.analysis_jobs SET status = 'running' WHERE id = $1;
ROLLBACK;
```

Mirá: filas estimadas vs reales (desvío ×10 → estadísticas), `Rows Removed by Filter` alto (índice mal elegido), `external merge` o `Batches > 1` (sort/hash a disco), `shared read` alto (I/O).

## Transacciones largas o `idle in transaction`

```sql
SELECT pid, usename, application_name, state,
       now() - xact_start AS duration, left(query, 80) AS query
FROM pg_stat_activity
WHERE xact_start < now() - interval '5 minutes'
ORDER BY duration DESC;
```

`application_name` identifica al consumidor (por defecto `vaaet-<perfil>`, por ejemplo `vaaet-inference`): usalo para saber quién retiene.

## Esperas por locks

```sql
SELECT blocked.pid AS blocked_pid, blocking.pid AS blocking_pid,
       left(blocked.query, 60) AS blocked_query, left(blocking.query, 60) AS blocking_query
FROM pg_stat_activity AS blocked
JOIN LATERAL unnest(pg_blocking_pids(blocked.pid)) AS b(pid) ON true
JOIN pg_stat_activity AS blocking ON blocking.pid = b.pid;
```

## Índices sin uso y duplicados

```sql
SELECT indexrelid::regclass AS index_name, idx_scan,
       pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_stat_user_indexes
WHERE idx_scan = 0
ORDER BY pg_relation_size(indexrelid) DESC;
```

Antes de borrar, confirmá que las estadísticas no se resetearon hace poco y que el índice no respalda un `UNIQUE` o una PK.

## Tuplas muertas y autovacuum

```sql
SELECT schemaname, relname, n_dead_tup, n_live_tup, last_autovacuum, last_autoanalyze
FROM pg_stat_user_tables
ORDER BY n_dead_tup DESC
LIMIT 20;
```

Candidatas a vigilar: `vaaet_ops.analysis_jobs` y la tabla de sesiones de `vaaet_web` (en `analysis_jobs`, muchas actualizaciones de `heartbeat_at`; en las sesiones, `last_activity` renovado como máximo una vez por minuto y los borrados de la purga desde el login, como máximo una vez por hora). Si crecen, ajustá autovacuum por tabla y considerá `fillfactor < 100` para favorecer HOT updates.

## Riesgo de wraparound

```sql
SELECT datname, age(datfrozenxid) FROM pg_database ORDER BY 2 DESC;
```

## Consultas más costosas

Requiere la extensión `pg_stat_statements` (habilitarla es un cambio de configuración: pedí aprobación).

```sql
SELECT calls, round(mean_exec_time::numeric, 2) AS mean_ms,
       round(total_exec_time::numeric, 0) AS total_ms, rows, left(query, 80) AS query
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 20;
```
