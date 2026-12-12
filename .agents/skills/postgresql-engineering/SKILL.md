---
name: postgresql-engineering
description: Modelar, escribir, revisar, optimizar y migrar SQL y esquemas PostgreSQL 17 de VAAET (postgres-oltp con vaaet_raw/vaaet_ml/vaaet_feedback/vaaet_ops y el futuro postgres-olap Medallón bronze/silver/quarantine/gold/ops) — modelado relacional y normalización, claves naturales idempotentes, constraints con nombre, tipos (DOUBLE PRECISION para las 19 features por RN-13, TIMESTAMPTZ UTC, JSONB sólo en los usos permitidos), SQL como lenguaje (NULL, JOINs, sargabilidad, keyset), índices ligados a una consulta, EXPLAIN, transacciones y concurrencia (READ ONLY REPEATABLE READ, SKIP LOCKED, advisory locks, LISTEN/NOTIFY), roles de mínimo privilegio y funciones SECURITY DEFINER, migraciones Alembic con lock_timeout y expand/contract, backups y pruebas contra PostgreSQL real. Incluye notas de dialecto SQL estándar frente a otros motores. Usala siempre que se escriba o revise SQL, DDL, una migración Alembic, una consulta lenta, un índice, un rol o permiso, una tabla nueva (analysis_jobs, retraining_cuts, el esquema vaaet_web de Django, alertas, OLAP), o se discuta modelado de datos, normalización, JSONB, aislamiento o elección de tipos, aunque no se diga "PostgreSQL".
---

# Ingeniería PostgreSQL en VAAET

Guía operativa para agentes. No reemplaza a `AGENTS.md`, `vaaet-persistence/AGENTS.md`, `docs/data-model.md`, `docs/roles.md`, `docs/business-rules.md`, `docs/analytics-architecture.md`, `docs/operations/postgresql-guide.md` ni los ADR (0015, 0016, 0024, 0029–0036, 0039, 0044, 0046): ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

Prioridades: correctitud → integridad → seguridad → recuperabilidad → mantenibilidad → observabilidad → rendimiento medido.

## 0. Antes de tocar SQL o esquema

| Dato | Dónde mirarlo | Por qué importa |
|---|---|---|
| Base | `postgres-oltp` (`vaaet-db-v3`, vigente) o `postgres-olap` (planificado, `SPEC-04`) | cadena Alembic, roles y reglas distintas |
| Versión | **PostgreSQL 17**, única soportada (ADR-0044 §9) | lo marcado [PG18] abajo no existe todavía |
| Tabla y clave idempotente | `docs/data-model.md` §2 | define upsert, dedupe y comprobantes |
| Rol que ejecuta | `docs/roles.md` §3 y ADR-0044 §8 | el permiso es parte del diseño, no un detalle |
| Contrato tocado | 19 `FEATURE_COLS`, estados `0..2`/`0..3`, `model_revision`, `continuity_id`, `RN-05`/`RN-09`..`RN-13` | si se toca, es una puerta de una vía: plan + ADR |
| Volumen | ~525.600 filas/año en `traffic_data` por fuente (ADR-0038); `analysis_jobs`: un job por segmento de 60 s, ~525k/año por fuente en vivo (definí retención); sesiones: miles | casi nada justifica particionar ni cachés; sí pensar retención |

**Límites que exigen confirmación explícita** (`AGENTS.md`, `CLAUDE.md`): crear o modificar migraciones, roles o permisos PostgreSQL. Empezá en plan mode y esperá aprobación. Las revisiones publicadas `0001`–`0006` son inmutables (el hook `PreToolUse` las bloquea; la restitución de `0003` por `ADR-0045` fue una excepción única): un cambio de esquema siempre es una revisión nueva. Un esquema propuesto sin migración aprobada se entrega como diseño (DDL + tabla de decisiones), no como archivo en `versions/`.

Si faltan datos y equivocarse es barato, asumí, declarás el supuesto y avanzás; si el supuesto toca un contrato, preguntá.

### Formato de entrega

- **Esquema**: DDL PostgreSQL 17 ejecutable (o la revisión Alembic, si está aprobada) + tabla *decisión / alternativa descartada / motivo* + cada índice con la consulta que lo justifica + rol que lee y rol que escribe.
- **Consulta**: SQL parametrizado dentro de `vaaet_persistence` y el porqué de su forma; si hay rendimiento en juego, cómo verificarlo con `EXPLAIN (ANALYZE, BUFFERS)`.
- **Migración**: revisión con `lock_timeout`, lock esperado, si reescribe la tabla, plan de backfill y `downgrade` (§9).
- **Revisión**: hallazgos por severidad: integridad/seguridad > contratos `RN-xx` > concurrencia/disponibilidad > rendimiento > estilo.

## 1. Dónde vive el SQL

- **Todo el SQL del sistema vive en `vaaet-persistence`** (ADR-0044 §3). `vaaet-ml`, la API y el worker llaman funciones; nunca escriben SQL propio ni DDL. Un notebook nunca crea tablas (`RN-12`).
- Repositorios = funciones, sin interfaces encima (ADR-0044 descartó esa opción). Dos formas conviven:
  - **Escrituras públicas vigentes con auditoría** (`persist_raw_telemetry`, `persist_classified_telemetry`, `persist_human_validation_record`/`persist_human_validation` y sus `reconcile_raw_telemetry`, `reconcile_classified_telemetry`, `reconcile_human_validation`): reciben `engine`/`settings` y **son dueñas de su transacción** (corrida en `pipeline_runs` + datos + comprobante). No las envuelvas en otra transacción: el llamador sólo pasa el engine del rol correcto.
  - **Funciones nuevas sin ciclo de auditoría propio** (consultas, tablas de la app en `vaaet_persistence.app`): reciben una `Connection` y el llamador (service o workflow) abre la transacción, como hacen hoy los helpers internos `_persist_*_rows(connection, …)`.
- SQL con `sqlalchemy.text()` y parámetros ligados (`:clip_id`), nombres completamente cualificados (`vaaet_raw.traffic_data`), columnas explícitas (un test prohíbe `SELECT *`). Identificadores dinámicos sólo desde una allowlist en código (la capa semántica usa `contracts/metrics.yml`); nunca desde input.
- Conexiones con `DatabaseProfile` explícito y `URL.create()`; DSN, contraseñas y certificados redactados en logs y errores. La app nunca conecta como superusuario ni como dueño de los objetos.

## 2. Modelado

Proceso: dominio → entidades, cardinalidad y opcionalidad → invariantes → tablas/PK/FK → tipos → constraints → normalización → consultas críticas → índices. El modelo no se deriva del ORM (acá no hay ORM declarativo).

### 2.1 Relaciones e identidad

| Relación | Implementación |
|---|---|
| 1:N | FK `NOT NULL` en el lado N si la participación es obligatoria; índice si se une o se borra el padre |
| 1:1 | PK del hijo = FK al padre (`persistence_receipts.pipeline_run_id`) |
| N:M | tabla asociativa con PK compuesta + índice en la segunda columna |
| Recursiva | FK a la misma tabla + `CHECK (x <> id)`; la cadena lineal `supersedes_validation_id` es el ejemplo vigente |

- **Surrogate + clave natural `UNIQUE`**: el `id` técnico no exime de proteger la clave de negocio. En VAAET la clave natural es además la clave de idempotencia (`(clip_id, record_time)`, `(telemetry_feature_id, model_revision)`, etc.). Unicidad siempre con `UNIQUE`, nunca con un `SELECT` previo.
- `BIGINT GENERATED ALWAYS AS IDENTITY` para tablas de alto volumen; `UUID` cuando el id se genera fuera de la base o no debe ser enumerable (`pipeline_runs.id`, `human_validations.id`, sesiones). `uuidv7()` es [PG18]: en 17 usá `gen_random_uuid()` y aceptá la fragmentación (los volúmenes son chicos). Nunca `serial` en tablas nuevas.
- Las secuencias tienen huecos: no sirven para numeración correlativa.

### 2.2 Normalización y excepciones deliberadas

OLTP en 3FN como mínimo. Las desnormalizaciones vigentes están documentadas y no se "corrigen":

- `vaaet_ml.telemetry_features` es una **fotografía inmutable** de las 19 features: excepción deliberada a 3FN para paridad train/serve.
- Snapshots históricos (el valor al momento del hecho) no son redundancia.
- El esquema estrella de `gold` y las SCD2 desnormalizan por diseño (ADR-0039); las medidas no aditivas (ratios, porcentajes) se recalculan desde numerador y denominador, nunca se promedian.

Cualquier desnormalización nueva se documenta en `docs/data-model.md` en el mismo PR.

### 2.3 NULL, historia y borrado

- `NOT NULL` por defecto; un `NULL` significa una sola cosa por columna. Si hay que distinguir "no aplica", "desconocido" y "pendiente", usá una columna de estado.
- **Append-only donde hay evidencia**: `human_validations` y `persistence_receipts` (`docs/data-model.md` §2). `pipeline_runs` no es append-only: su estado se cierra con `UPDATE` sólo a través de funciones `SECURITY DEFINER` (`finish_pipeline_run`). No hay `UPDATE`/`DELETE` directo de los roles de runtime, y las correcciones son filas nuevas que reemplazan (`supersedes_validation_id`).
- No hay soft delete en el esquema vigente. Si una tabla de la app lo necesitara, toda unicidad pasa a índice único parcial `WHERE deleted_at IS NULL`; preferí estados explícitos (como `analysis_jobs.status`) antes que borrado lógico genérico.
- `ON DELETE`: `RESTRICT` para evidencia, corridas y ground truth; `CASCADE` sólo si el hijo no tiene sentido sin el padre y no hay evidencia humana debajo (ver la justificación de `telemetry_features → traffic_predictions` en `docs/data-model.md` §4). `ON UPDATE CASCADE` casi nunca: si la PK cambia, está mal elegida.

### 2.4 Nombres

`snake_case` sin comillas, tablas en plural, nada de palabras reservadas sin cualificar (`user`, `order`, `level`). FK `<entidad>_id`, instantes `*_at`, booleanos con verbo o adjetivo (`decision_abstained`, `measurement_reliable`). Constraints con nombre explícito (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) en tablas nuevas: los nombres autogenerados varían entre entornos y vuelven ilegibles los SQLSTATE traducidos. `COMMENT ON` para unidades y semántica no obvia.

## 3. Tipos

| Dato | En VAAET | Evitar |
|---|---|---|
| Medidas continuas, ratios, probabilidades, las 19 features | `DOUBLE PRECISION` (`float64`, `RN-11`/`RN-13`) + `numeric_representation` | `NUMERIC` (sólo el histórico `legacy-rounded`), `REAL`, redondear |
| Conteos | `INTEGER`/`BIGINT` con `CHECK (x >= 0)` | `DOUBLE PRECISION` para conteos |
| Estados | `SMALLINT` con `CHECK` (`traffic_state IN (0,1,2)`; `validated_state` `0..3`) | `ENUM` nativo (quitar valores exige reescritura); `Accident` nunca en predicciones (`RN-05`) |
| Instantes | `TIMESTAMPTZ` en UTC; la zona `America/Argentina/Buenos_Aires` sólo en `dim_time` y presentación | `TIMESTAMP` sin zona, fechas en texto |
| Hashes y revisiones | `TEXT` o `CHAR(64)` (como en `persistence_receipts`) con `CHECK (model_revision ~ '^[0-9a-f]{64}$')` | confiar sólo en el largo como validación |
| Texto | `TEXT`; formato con `CHECK` o `DOMAIN` | `VARCHAR(n)` "por performance" |
| Semiestructurado | `JSONB` sólo en los usos permitidos de `docs/data-model.md` (comprobantes, vigente; reglas de alerta, configuración de fuentes y payload en cuarentena, planificados) con `CHECK (jsonb_typeof(col) = 'object')` y esquema tipado en la app | features, relaciones o campos que se filtran/ordenan/unen; un uso nuevo se agrega a la lista en el mismo PR |
| Dinero | no existe en el dominio; si apareciera: `NUMERIC(p,s)` o entero en centavos | `DOUBLE PRECISION` para dinero (es la única regla genérica que acá se invierte) |

Columnas generadas: en 17 sólo `STORED` (las `VIRTUAL` son [PG18]).

## 4. Constraints

Todo invariante que pueda declararse se declara en la base además de en Python: el dominio protege el flujo normal; la base, la concurrencia y los bugs. Ejemplos vigentes: `CHECK` de rangos y conteos, `notes` no vacía y `incident_context_reviewed = TRUE` cuando `validated_state = 3`, coherencia de `total_vehicles`, FK hacia `pipeline_runs`.

- `UNIQUE NULLS NOT DISTINCT` (PG15+) cuando `NULL` debe contar como valor.
- Unicidad condicional con índice único parcial.
- No superposición de rangos con `EXCLUDE USING gist` (requiere `btree_gist`: es una extensión nueva, pedí aprobación). Las SCD2 del OLAP verifican "sin solapamientos ni huecos y una sola fila vigente" con test y compuerta de calidad; un `EXCLUDE` sería la versión declarativa.
- `DEFERRABLE INITIALLY DEFERRED` sólo para ciclos reales o cargas que validan al `COMMIT`.

## 5. SQL como lenguaje

- Orden lógico: `FROM/JOIN → WHERE → GROUP BY → HAVING → SELECT (y ventanas) → DISTINCT → ORDER BY → LIMIT`. Por eso un alias del `SELECT` no existe en `WHERE` y una ventana se filtra envolviéndola en CTE.
- **NULL**: `x = NULL` nunca es verdadero (`IS NULL`); `NOT IN (subconsulta)` con un `NULL` devuelve cero filas (usá `NOT EXISTS`); `COUNT(col)` ignora `NULL`; `IS DISTINCT FROM` para comparar tratando `NULL` como valor.
- **LEFT JOIN**: filtrar la tabla derecha en `WHERE` lo convierte en `INNER`; el filtro va en el `ON`. `DISTINCT` para "arreglar" duplicados casi siempre tapa un fan-out: corregí la cardinalidad (crítico al unir hechos de distinto grano en `gold`).
- **Sargabilidad**: rangos semiabiertos `record_time >= :start AND record_time < :end`, no `date_trunc(...) = ...` ni `BETWEEN` sobre instantes; nada de funciones sobre la columna indexada salvo índice de expresión idéntico.
- **Paginación keyset** para listados que crecen (cola HITL, eventos, auditoría): `WHERE (reviewed_at, id) < (:last_at, :last_id) ORDER BY reviewed_at DESC, id DESC LIMIT 50`, con índice en el mismo orden y desempate por columna única.
- **Upsert**: `INSERT … ON CONFLICT (clave natural) DO NOTHING` (idempotencia de ingesta) o `DO UPDATE` sólo donde el dominio admite reemplazo; nunca en tablas append-only. `RETURNING` para obtener ids sin un segundo viaje; `MERGE … RETURNING` existe en 17 pero no evita la carrera de unicidad.
- Ingesta masiva: `executemany`/multi-row o `COPY`; nunca una fila por viaje. Top-N por grupo con `DISTINCT ON` o `LATERAL … LIMIT`.

## 6. Índices

Cada índice responde tres preguntas: ¿qué consulta real mejora?, ¿el planner lo usa?, ¿cuánto cuesta en escrituras? Sin respuesta, no se crea.

- Compuestos: primero igualdad, después orden, al final rango (`(continuity_id, record_time)` para la ventana móvil del worker). "La más selectiva primero" es un mito.
- Las FK no se indexan solas: indexalas si se unen o si se borra/actualiza el padre.
- Parciales para colas: `CREATE INDEX … ON vaaet_ops.analysis_jobs (created_at) WHERE status = 'queued'`.
- `INCLUDE` sólo con un index-only scan medido; `BRIN` sobre `record_time` sólo si el volumen lo justifica (hoy no).
- Detectá índices sin uso y duplicados antes de agregar otro (`references/diagnostics.md`).

## 7. Diagnóstico de consultas lentas

Orden, sin empezar por "más RAM" ni por cachés: SLO y frecuencia → `EXPLAIN (ANALYZE, BUFFERS)` real → ¿filas estimadas ≈ reales? (si no, `ANALYZE`/`CREATE STATISTICS`) → ¿el seq scan es incorrecto o lo correcto? → ¿falta índice u orden de columnas? → ¿sort/hash a disco? (`work_mem` por rol, no global) → ¿esperas por locks? → ¿N+1 desde Python? → ¿el problema es el modelo? Un `EXPLAIN ANALYZE` de DML sólo dentro de `BEGIN … ROLLBACK`. Sin `enable_*` ni hints en producción. Consultas de diagnóstico en `references/diagnostics.md`.

## 8. Transacciones y concurrencia

Transacciones cortas y sin I/O externa adentro (ni HTTP, ni webhooks, ni DVC, ni inferencia). Patrones vigentes y planificados:

| Caso | Patrón |
|---|---|
| Escritura de un lote del laboratorio | una transacción: datos + comprobante `persistence_receipts` en la misma transacción (`RN-13`) |
| Extracción hacia el OLAP | `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` + `statement_timeout = '60s'`; watermark en la misma transacción que la carga a `bronze` |
| Lectura de la semilla | `BEGIN READ ONLY` sobre `vaaet_raw` |
| Capa semántica | `BEGIN READ ONLY` + `SET LOCAL statement_timeout = '10s'` |
| Cola de jobs | `SELECT … FOR UPDATE SKIP LOCKED` con concurrencia 1, `heartbeat_at` cada 15 s y recuperación de huérfanos > 120 s (máx. 3 intentos) |
| Ejecución única del runner | `pg_advisory_lock` por dataset (con `pg_try_advisory_xact_lock` si debe liberarse al terminar la transacción) |
| Señal del worker a la API | `NOTIFY` con payload < 1 KB (`source_id`, tipo, id); se entrega recién al `COMMIT`, así que nunca anuncia algo que se revierte |
| Publicación OLAP | una transacción que repunta todas las vistas `gold.*` y actualiza `ops.publication` |
| Transición de estado con invariante | `UPDATE … WHERE id = :id AND status = :esperado` (0 filas = conflicto) o `FOR UPDATE`; nunca leer y escribir sin condición |

- `READ COMMITTED` por defecto; `REPEATABLE READ` para lecturas coherentes de varias consultas; `SERIALIZABLE` sólo con un invariante entre filas que no se puede bloquear, y entonces con reintento de la transacción completa ante `40001`/`40P01`.
- **Reintentos**: `vaaet-persistence` no reintenta escrituras (sólo el health check). La idempotencia la dan las claves naturales y los comprobantes, no el reintento. El runner OLAP sí reintenta fallas transitorias con backoff y jitter porque su carga es idempotente por diseño (overlap + `ON CONFLICT DO NOTHING`). Un reintento nuevo en otro lugar se justifica por escrito.
- Timeouts por defecto del perfil: `statement_timeout` 120 s (rango 1–3600), `lock_timeout` 5 s (1–60), `connect_timeout` 10 s (1–60), fijados en la conexión; pool `pool_size + max_overflow ≤ 5`. `settings.py` rechaza valores fuera de rango. `transaction_timeout` existe desde 17 si hace falta acotar una transacción entera.
- Errores: traducí el SQLSTATE validado a la jerarquía `PersistenceError` (`ADR-0031`); nunca expongas el mensaje ni los parámetros del driver.

## 9. Migraciones Alembic

- Alembic es la única autoridad DDL (`RN-12`). Dos cadenas independientes en `vaaet-persistence`: OLTP (`migrations/`, vigente) y OLAP (`migrations_olap/`, planificada en `T13`). Las ejecuta `db-migrate` con la identidad administradora, nunca la app ni un notebook.
- Revisiones publicadas no se editan; una corrección es una revisión nueva. `ADR-0045` es la **única excepción** (restituyó `0003` in situ con su hash fijado, porque Alembic ejecuta `0003` antes que cualquier revisión correctiva): no es precedente para editar otras revisiones.
- Toda revisión nueva (convención que propone esta skill; `0001`–`0006` no la aplicaban): `SET LOCAL lock_timeout = '3s'` al inicio, lock analizado por sentencia, `downgrade` real o explicación de por qué no es reversible, y pruebas `-m postgres` que suben y bajan.
- DDL que bloquea en tablas con datos: `NOT VALID` + `VALIDATE CONSTRAINT`, `CREATE INDEX CONCURRENTLY` dentro de `op.get_context().autocommit_block()`, columna nueva + backfill por lotes + cambio, nunca `ALTER COLUMN TYPE` directo sobre `traffic_data`. Expand → migrate → contract cuando hay consumidores desplegados. Tabla de locks y plantilla de revisión en `references/migrations-alembic.md`.
- Una revisión que crea tablas también crea sus `GRANT` y actualiza `provision-roles.sql`, `docs/data-model.md` y `docs/roles.md` en el mismo PR.

## 10. Seguridad

- Roles de grupo por capacidad (`vaaet_collection_role`, `vaaet_inference_role`, `vaaet_training_role`, `vaaet_reviewer_role`; planificados `vaaet_app_runtime_role` y `vaaet_olap_*`). Un login por consumidor, miembro sólo del grupo que necesita; un engine por rol en la API.
- Como en `provision-roles.sql`: `REVOKE CREATE ON SCHEMA public FROM PUBLIC` (no `REVOKE ALL`: rompería las vistas de compatibilidad `public.*` y `public.alembic_version`) y `REVOKE ALL` sobre los esquemas `vaaet_*`; `GRANT` por esquema y tabla; `ALTER DEFAULT PRIVILEGES` para tablas futuras. Ningún rol de runtime con `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `BYPASSRLS` ni ownership.
- Funciones `SECURITY DEFINER` con `search_path` fijo: las vigentes fijan `pg_catalog` seguido de los esquemas exactos que usan (por ejemplo `pg_catalog, vaaet_ops` o `pg_catalog, vaaet_feedback, vaaet_ml, vaaet_ops`); en funciones nuevas agregá `pg_temp` **al final** (`pg_catalog, <esquema>, pg_temp`). Nombres cualificados adentro y `REVOKE EXECUTE … FROM PUBLIC`.
- Sin RLS: VAAET no es multi-tenant y la autorización por permiso vive en la API (ADR-0046 §3, `docs/roles.md` §5). Adoptar RLS sería un ADR.
- `sslmode=verify-full` con CA verificable en endpoints remotos (`require` cifra pero no autentica al servidor). Bases en red privada; en Compose, red interna sin puertos publicados (skill `docker-production-containers`).
- `pipeline_runs` y los logs nunca guardan DSN, mensajes del driver ni secretos; `reviewer_id` es un pseudónimo (Ley 25.326).
- Autenticación (ADR-0049 §3): usuarios, sesiones y `django-axes` viven en el esquema `vaaet_web`, gobernado por las migraciones de Django y accedido sólo por `vaaet_web_role`. `provision-roles.sql` (no una revisión de Alembic) crea el esquema, `vaaet_web_role` (sólo CRUD, sin DDL) y los privilegios, con `ALTER DEFAULT PRIVILEGES` para las tablas que cree Django; Alembic no gobierna nada dentro de `vaaet_web` (`RN-12`, ADR-0051 §7). Ninguna tabla de Alembic tiene FK hacia `vaaet_web`: se referencia el UUID del usuario. La tabla de sesiones se indexa por usuario y por vencimiento (purga desde el login). El backup de la demo incluye `vaaet_web` salvo los datos de la tabla de sesiones (`--exclude-table-data`, ADR-0051 §7).
- HITL web (ADR-0052, `T12`): `human_validations.review_mode` (`priority`/`blind`/`lab`, `CHECK`, filas existentes `lab`) `vaaet_ops.hitl_sample` append-only (presentación: una fila por ventana, con modo y momento, sin semilla) con `INSERT` para `vaaet_reviewer_role`, y `vaaet_ops.review_holds` append-only (reserva del worker: `prediction_id`, `job_id`, modo, semilla y momento). El estado de cada reserva sale de `ops.review_hold_status()` (sólo worker y API) y la Bandeja lee sus candidatas con `ops.review_inbox_candidates()` (sin semilla ni etiquetas; `vaaet_reviewer_role` no lee `review_holds`); ambas `SECURITY DEFINER` de sólo lectura, sin abrir `vaaet_feedback` (ADR-0058, ADR-0060 §2). `hitl_sample` admite varias presentaciones por ventana (sin único); la vigente dura 15 min; `ops.claim_review_window()` elige e inserta la presentación en una transacción con `pg_advisory_xact_lock` por ventana, y `ops.current_presentation()` informa la última presentación sin etiqueta (ADR-0061 §4). Otras piezas de `T12`: `hold_media` append-only (estado de medios por reserva), `watch_state` (estado del Ciclo de vigilancia), la regla `job_failed` sembrada y única con `CHECK` `alert_type = 'job_failed'` ⇔ `destination_id IS NULL`, `media_deletions` append-only con fila de pedido y de resultado, estados `cancelled`/`expired` en `analysis_jobs`, `video_sources.status` y `ops.purge_operational_rows()` (ADR-0060 §3 y §5). Los privilegios canónicos están en `docs/roles.md` §3. La cadena OLTP sigue desde `0008`, después de la `0007` de `T47`.

## 11. Operación

- Backups lógicos: `pg_dump --format=custom` por esquema (comando en `docs/data-model.md` §7). Un backup sin restauración probada no es evidencia; medí el tiempo de restauración. PITR con WAL no está en el alcance (demo de 7 días en una sola instancia); si se pasa a producción, RPO/RTO van a un ADR.
- `postgres-olap` es reconstruible desde el OLTP por backfill; el OLTP no.
- Autovacuum siempre activo; `VACUUM FULL` y `REINDEX` no son mantenimiento programado.
- Pool chico por proceso (`pool_size=2`, sin overflow por defecto); más conexiones no es más throughput.

### 11.1 Escalera de escala

Cada escalón se sube sólo con una métrica que muestre que el anterior no alcanza, y desde el escalón 4 con ADR:

1. Consultas e índices (§6–§7, `pg_stat_statements`).
2. Pool y presupuesto de conexiones (ver el punto anterior a esta sección).
3. Instancia más grande (vertical); en la demo, otro tipo de EC2 sólo si el plan Free lo admite (ADR-0043).
4. Particionamiento declarativo por rango mensual de `record_time`, con el umbral y el criterio de `docs/data-model.md` (ADR-0038). Su diseño concreto requiere ADR; como guía técnica de PostgreSQL, la clave primaria y los índices únicos deben incluir la columna de partición, las consultas calientes la filtran para que haya *pruning* (verificalo con `EXPLAIN`) y las particiones futuras se crean antes de necesitarlas, por migración o job con alerta. Retención: `DETACH PARTITION … CONCURRENTLY`, nunca `DELETE` masivo.
5. Separación funcional: ya hecha, OLTP y `postgres-olap` aislados (ADR-0039).
6. Réplica de lectura, replicación lógica, sharding (Citus o por aplicación) o un motor NoSQL: fuera de alcance. VAAET no tiene tenants ni volumen que lo justifiquen y `docs/stack.md` §4 descarta NoSQL. Si se reabre, el ADR declara qué lecturas toleran datos viejos y cómo se garantiza leer lo recién escrito.

## 12. Pruebas

- Siempre contra PostgreSQL 17 real (`pytest -m postgres`, instancia desechable); nunca SQLite.
- Por tabla nueva: constraints (casos válidos e inválidos), permisos por rol (el rol que no debe escribir recibe `insufficient_privilege`), idempotencia (correr dos veces no duplica) y `upgrade`/`downgrade`.
- Concurrencia con dos conexiones donde importa: doble toma de un job, doble validación, publicación OLAP simultánea.
- OLAP (criterio de salida de la fase 1): idempotencia, crash entre escritura y watermark, incremental vs full refresh equivalentes, SCD2, publicación y rollback.

## 13. Antipatrones del repo

SQL fuera de `vaaet-persistence` · DDL en notebooks o desde la app · editar una revisión publicada · `SELECT *` · concatenar identificadores o valores · `REAL`/`NUMERIC`/JSON en el camino de las features · `TIMESTAMP` sin zona · `ENUM` para estados públicos · unicidad por `SELECT` previo · `UPDATE`/`DELETE` sobre evidencia append-only · `CASCADE` hacia validaciones humanas · reintentar escrituras a ciegas · transacción abierta durante inferencia, DVC o HTTP · `NOTIFY` con payloads grandes · índice sin consulta que lo justifique · particionar o cachear sin medición · `SECURITY DEFINER` sin `search_path` fijo · app conectada como dueño o superusuario · `sslmode=require` creyendo que verifica · probar contra SQLite · features de [PG18] en una base 17.

## 14. Definition of Done

- PK en toda tabla; FK o excepción documentada; clave natural `UNIQUE`; invariantes en `CHECK`; `ON DELETE` justificado.
- Tipos de §3 (`DOUBLE PRECISION` y orden de `FEATURE_COLS` preservados; `TIMESTAMPTZ` UTC).
- SQL parametrizado, cualificado y sin `SELECT *`; cada índice ligado a una consulta.
- Transacción y aislamiento explícitos por caso de uso; comprobante en la misma transacción cuando aplica.
- Migración aprobada, con `lock_timeout`, `downgrade` y pruebas `-m postgres`; permisos y `provision-roles.sql` actualizados.
- `docs/data-model.md`, `docs/roles.md` y `CHANGELOG.md` sincronizados; ADR si cambia un contrato.

## Referencias del skill

- `references/migrations-alembic.md` — locks del DDL frecuente, plantilla de revisión, `autocommit_block` y expand/contract.
- `references/diagnostics.md` — consultas de diagnóstico (transacciones largas, locks, índices sin uso, tuplas muertas, wraparound).
- `references/sql-dialects.md` — SQL estándar frente a MySQL, SQL Server, Oracle y SQLite, para portar consultas o responder dudas de dialecto.
