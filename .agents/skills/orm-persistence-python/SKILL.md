---
name: orm-persistence-python
description: Escribir, revisar y evolucionar el código Python que accede a PostgreSQL en VAAET — decisión vigente de SQLAlchemy 2 síncrono en estilo Core con text() y parámetros ligados (sin ORM declarativo, SQLModel, Django ni async), funciones repositorio sobre Connection en vaaet-persistence, propiedad del engine y de la transacción, un engine por rol SQL creado en el lifespan de la API, pool chico y timeouts del DatabaseProfile, mapeo de filas con .mappings() a dataclasses o Pydantic, escrituras en lote, lecturas en streaming, transiciones de estado condicionales, SQLSTATE → PersistenceError, pandas en el borde, tipado con Pyright strict, pruebas contra PostgreSQL 17 real y evolución (psycopg2 → psycopg 3, pin de SQLAlchemy, ORM sólo con ADR). Usala siempre que se agregue o cambie una función de vaaet_persistence, se conecte la API o el worker a la base, se escriba una query desde Python o se proponga un ORM, aunque no se diga "ORM".
---

# Persistencia PostgreSQL desde Python en VAAET

Guía operativa para agentes, derivada de SKL-ARCH-ORM-PY-001 v1.0 y adaptada al repo. Cubre **cómo el código Python habla con PostgreSQL**. El modelado, el SQL, los índices, la concurrencia, las migraciones y los roles están en `postgresql-engineering`. No reemplaza a [`vaaet-persistence/AGENTS.md`](../../../vaaet-persistence/AGENTS.md), [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md), [ADR-0031](../../../docs/adr/0031-hitl-integrity-and-coordinated-catalog-publication.md) ni a [`docs/data-model.md`](../../../docs/data-model.md): ante conflicto, mandan ellos.

Prioridades: integridad → seguridad → correctitud → migrabilidad → observabilidad → rendimiento → simplicidad.

Skills hermanas: `postgresql-engineering`, `fastapi-backend-engineering` (lifespan, dependencias), `layered-architecture-python-ts`, `python-engineering`, `critical-path-testing`.

## 0. Decisión vigente (no la re-discutas)

| Variable | Valor en VAAET |
|---|---|
| Herramienta | **SQLAlchemy 2 en estilo Core**: `text()` con parámetros ligados, `Connection`, `Engine`; sin modelos declarativos ni `Session` |
| Modo | **Síncrono** en todo: laboratorio, API (`def` para endpoints con base) y worker (ADR-0044) |
| Driver | `psycopg2-binary` (`postgresql+psycopg2`) |
| Motor | PostgreSQL 17 (`postgres-oltp`; `postgres-olap` planificado) |
| Dueño del SQL | Sólo `vaaet-persistence` (ADR-0044 §3); la API, el worker y `vaaet-ml` llaman funciones |
| Dueño del DDL | Alembic en `vaaet-persistence` (`RN-12`) |
| Forma de los repositorios | Funciones sobre `Connection`, sin interfaces ni clases repositorio (ADR-0044) |
| Tenancy | Ninguna, sin RLS (`postgresql-engineering` §10); autorización por permiso en la API (ADR-0046 §3) |

¿Por qué no un ORM? El esquema es el contrato (19 features, `DOUBLE PRECISION`, comprobantes, roles por esquema); el SQL explícito y revisable es más fácil de auditar que un Unit of Work, el laboratorio trabaja con `DataFrame` y no con entidades, y las escrituras críticas son lotes con comprobante. Adoptar el ORM declarativo, SQLModel o async requiere un **ADR** con un motivo medible.

## 1. Reglas duras

- Todo SQL con `sqlalchemy.text()` y parámetros `:nombre`; nunca f-strings, `%` ni `.format()` para armar SQL. Identificadores dinámicos sólo desde una allowlist en código.
- Nombres completamente cualificados (`vaaet_raw.traffic_data`) y columnas explícitas (un test prohíbe `SELECT *`).
- Un `DatabaseProfile` explícito por consumidor y URL con `URL.create()`; credenciales, DSN, parámetros y certificados nunca en logs ni excepciones.
- **Propiedad del engine**: quien lo crea lo dispone; una función que lo recibe no lo cierra.
- **Propiedad de la transacción**: las escrituras públicas con auditoría (`persist_*`, `reconcile_*`) son dueñas de su transacción; las funciones nuevas reciben una `Connection` y el llamador abre la transacción. No anides transacciones.
- No se reintentan escrituras (sólo el health check). La idempotencia la dan las claves naturales y los comprobantes.
- Comprobante de cada escritura de datos en la misma transacción (`RN-13`).
- Valores continuos como `float` de Python → `DOUBLE PRECISION`; nunca `Decimal` ni redondeos para las features. Tiempos `datetime` con `tzinfo=UTC` → `TIMESTAMPTZ`.
- Sin construir parámetros desde `**payload` externo: los valores se arman campo a campo desde un modelo validado.
- Nunca `metadata.create_all()` ni DDL desde Python fuera de Alembic; nunca migraciones desde notebooks.
- Pruebas de persistencia contra PostgreSQL 17 real.

## 2. Engines y conexiones por consumidor

| Consumidor | Engine | Transacción |
|---|---|---|
| Notebook o workflow del laboratorio | `get_engine(settings)` con el perfil del workflow; se dispone al terminar | La función pública (`persist_*`) o el workflow con `engine.begin()` |
| API (`T20`+) | **Un engine por rol SQL**, creado en `lifespan` y dispuesto al cerrar | Una conexión y transacción por request, abierta en el `service` (`with engine.begin() as conn:`) |
| Worker (`SPEC-07`) | Engine propio del rol del worker | Una transacción corta por toma de job y otra por resultado |
| Migraciones | Identidad administradora, `NullPool`, sólo `db-migrate` | La de Alembic |

- Pool y timeouts: los valores canónicos están en `postgresql-engineering` §8. Resumen: `QueuePool` con `pool_size + max_overflow ≤ 5` y `pool_pre_ping=True`, o `NullPool` donde corresponda; timeouts (`statement_timeout`, `lock_timeout`, `connect_timeout`) fijados por conexión y validados en `settings.py`.
- **API**: los endpoints `def` corren en el threadpool de Starlette (40 hilos por defecto). Con `pool_size` chico, las requests esperan conexión: acotá el threadpool o fijá un `pool_timeout` corto que se traduzca a `503` con `Retry-After`, y medilo. Es una decisión abierta de `T20`.
- Presupuesto de conexiones: suma de (procesos × `pool_size + max_overflow`) de API, worker y runner OLAP + migraciones + admin, por debajo del 80 % de `max_connections`.
- Engines creados dentro del proceso que los usa (después de cualquier fork), nunca globales al importar.

## 3. Forma de una función repositorio

```python
# vaaet_persistence/app/refresh_families.py — forma orientativa. La tabla y su
# schema los fija T12 (ADR-0048); `<schema_app>` es un marcador, no un nombre decidido.
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

_TOUCH_FAMILY_SQL = text(
    """
    UPDATE <schema_app>.refresh_token_families
       SET last_used_at = :now,
           idle_expires_at = LEAST(:new_idle_expires_at, absolute_expires_at)
     WHERE id = :family_id
       AND revoked_at IS NULL
       AND idle_expires_at > :now
       AND absolute_expires_at > :now
    RETURNING user_id, absolute_expires_at
    """
)


@dataclass(frozen=True, slots=True)
class ActiveFamily:
    user_id: UUID
    absolute_expires_at: datetime


def touch_family(
    connection: Connection,
    *,
    family_id: UUID,
    now: datetime,
    new_idle_expires_at: datetime,
) -> ActiveFamily | None:
    """Renueva la inactividad de una familia vigente; ``None`` si está revocada o vencida."""

    row = (
        connection.execute(
            _TOUCH_FAMILY_SQL,
            {
                "family_id": family_id,
                "now": now,
                "new_idle_expires_at": new_idle_expires_at,
            },
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return ActiveFamily(user_id=row["user_id"], absolute_expires_at=row["absolute_expires_at"])
```

El ejemplo muestra la forma, no la consulta completa (la usa el heartbeat SSE de ADR-0048 §3; la rotación del refresh está en `auth-hybrid-jwt-refresh-python-ts`). ADR-0048 exige además que el usuario siga activo y que coincida `security_version` (condición sobre `users`, cuyas columnas fija `T12`), y la renovación como máximo una vez por minuto la decide el llamador antes de invocar la función. `LEAST` garantiza que el vencimiento por inactividad nunca supere al absoluto.

- SQL como constante de módulo (`_NOMBRE_SQL`), revisable y testeable.
- Argumentos keyword-only; el reloj (`now`) entra como parámetro para que el test lo controle.
- Resultado mapeado a un `dataclass(frozen=True, slots=True)` o a un modelo Pydantic en el borde de la API; nunca `Row` crudos fuera de `vaaet_persistence`.
- `.mappings().one()`, `.one_or_none()`, `.scalar_one()` o `.all()` según la cardinalidad esperada; un resultado inesperado es un error, no un `None` silencioso.
- Tipado estricto con Pyright: tipos explícitos en la firma y en el mapeo de cada columna.

## 4. Patrones de escritura y lectura

| Necesidad | Patrón |
|---|---|
| Lote de filas | `connection.execute(text(…), list_of_dicts)` delega en `cursor.executemany` de psycopg2: un viaje por fila, válido para lotes moderados y siempre dentro de una sola transacción (nunca un commit por fila). Para volumen, `insert()` de Core (habilita *insertmanyvalues* de SQLAlchemy 2, que no aplica a `text()`) o `COPY`; medí antes de cambiar |
| Idempotencia | `INSERT … ON CONFLICT (clave natural) DO NOTHING` + comprobante; un conflicto es "ya procesado" |
| Transición de estado | `UPDATE … WHERE id = :id AND status = :esperado RETURNING …`; 0 filas → conflicto de estado. Hoy `PersistenceConflictError` significa "colisión idempotente con contenido distinto": usarla para esto o crear un error propio se decide al implementarlo (ADR-0031) |
| Tomar un job | `SELECT … FOR UPDATE SKIP LOCKED LIMIT 1` en una transacción corta |
| Lectura grande | `connection.execution_options(stream_results=True, yield_per=1000)`: cursor de servidor con nombre, dentro de una transacción abierta; no se combina con `executemany` |
| Lectura coherente de varias consultas | `connection.execution_options(isolation_level="REPEATABLE READ")` antes de la primera sentencia; el nivel se restablece al devolver la conexión al pool |
| Sólo lectura | `SET TRANSACTION READ ONLY` al inicio |
| `DataFrame` | Validar fila a fila en el borde (como `_validate_raw_row`) y convertir a dicts con tipos nativos; no usar `DataFrame.to_sql` (no controla nombres cualificados, tipos ni comprobantes) |
| Cargas masivas futuras (OLAP) | `COPY` del driver, con aprobación; evaluar junto con psycopg 3 |

Sin I/O externo dentro de una transacción (regla de `postgresql-engineering` §8). Una notificación al resto del sistema sale con `NOTIFY` (se entrega al `COMMIT`).

## 5. Errores

- Capturá `SQLAlchemyError` en el borde de `vaaet_persistence` y traducí con `safe_sqlstate()` a la jerarquía `PersistenceError` (`DatabaseOperationError`, `PersistenceConflictError`, `PersistenceValidationError`, `DatabaseSchemaVersionError`…), conforme a ADR-0031.
- Mapeo vigente (por función, no global): `23505` → `PersistenceConflictError` en `pipeline_runs`; `23505`/`23514` → `PersistenceConflictError` en la validación humana (`review_persistence`); todo lo demás → `DatabaseOperationError` con su `sqlstate` validado. Seguí ese patrón en funciones nuevas.
- **Propuesta** (requiere decidirla junto con ADR-0031 antes de usarla): categorías para la API como `23503`/`23502` → validación, `40001`/`40P01` → conflicto de concurrencia sin reintento automático, `55P03`/`57014` → base ocupada (`503` con `Retry-After`) y `42501` → error de configuración. Hoy no existen excepciones de dominio para ellas.
- El nombre de la constraint (convención de nombres de `postgresql-engineering`) decide el error de dominio, dentro del adaptador.
- Nunca propagues el mensaje, los parámetros ni el SQL del driver; registrá SQLSTATE, constraint, operación y duración.
- La API traduce `PersistenceError` a RFC 9457 en su mapeo exhaustivo (`fastapi-backend-engineering`).

## 6. Seguridad

| Seguro | Prohibido con input externo |
|---|---|
| `text("… :param")` con dict de parámetros | `text(f"…")`, concatenación, `%`, `.format()` |
| Allowlist en código para columnas y orden | `ORDER BY` o nombres de columna desde la request |
| Valores campo a campo desde Pydantic validado | `**payload` hacia los parámetros |

- Cada consumidor con su rol mínimo; la app nunca como dueña de los objetos ni como superusuario.
- `echo=False` siempre; logs sin SQL con parámetros.

## 7. Arquitectura

- `vaaet_persistence` es infraestructura: el dominio (`vaaet` core, `review_domain`) no importa SQLAlchemy.
- La API recibe `Connection` o `Engine` por dependencia desde `lifespan`; los `routers` no ven SQL ni `Row`.
- Tablas de la aplicación en el módulo planificado `vaaet_persistence.app`; capa semántica (`semantic`) y runner Medallón (`olap`) con su propia cadena Alembic.
- Propuesta para `T20`: un contrato `lint-imports` en `vaaet_api` que prohíba importar `sqlalchemy` fuera de la composición (`main.py`, dependencias), para que el SQL siga sólo en `vaaet_persistence`.

## 8. Observabilidad

- Logs estructurados por operación: nombre, filas, duración, SQLSTATE y `pipeline_run_id` cuando existe (patrón `_log_write_metrics`).
- Conteo de sentencias por request en la API (evento `before_cursor_execute`) para detectar consultas en bucle; propuesta para `T20`.
- En la base: `pg_stat_statements` y `EXPLAIN (ANALYZE, BUFFERS)` para queries críticas (`postgresql-engineering` §7).

## 9. Pruebas

- Unitarios: validación de filas, mapeo de resultados y traducción de errores con `Connection` falsa o `SQLAlchemyError` construido; sin reimplementar el SQL.
- Integración (`pytest -m postgres`) contra PostgreSQL 17 desechable con migraciones reales: constraints, permisos por rol, idempotencia, comprobante en la misma transacción, transición condicional con dos conexiones y `upgrade`/`downgrade`.
- Aislamiento entre tests: base desechable por corrida o transacción externa con rollback; las funciones dueñas de su transacción se prueban con limpieza explícita de sus filas.
- Testcontainers para levantar la base desde pytest es **propuesta** (dependencia nueva).
- Estrategia y prueba de sensibilidad: `critical-path-testing`.

## 10. Evolución

| Cambio | Estado | Condición |
|---|---|---|
| Pin de SQLAlchemy | Hoy `sqlalchemy>=2,<3` | Fijar `~=2.0` (o la serie que se pruebe) en el lock de uv (`T55`); un salto de serie (2.1) con la suite completa y las notas de versión leídas |
| psycopg2 → psycopg 3 | Propuesta | Dependencia nueva + ADR: cambia la URL (`postgresql+psycopg`), `safe_sqlstate()` (hoy lee `orig.pgcode`; psycopg 3 expone `sqlstate`), los `connect_args` y habilita `COPY` moderno y pool propio |
| ORM declarativo / SQLModel | No | Sólo con ADR y motivo medible |
| Async (asyncpg, `AsyncEngine`) | No | ADR-0044 fijó síncrono; cambiarlo es un ADR |
| Otro dueño del DDL | Nunca | `RN-12` |

## 11. Antipatrones

`text(f"…")` · `SELECT *` · nombres sin esquema · `Row` crudos fuera del paquete · cerrar un engine recibido · transacciones anidadas sobre `persist_*` · reintentar escrituras · `DataFrame.to_sql` · `Decimal` o redondeo en features · `datetime` sin zona · engine global al importar · un engine compartido entre roles · I/O externo dentro de la transacción · `create_all()` · SQLite en tests · mocks de SQLAlchemy en tests de persistencia · proponer ORM o async sin ADR.

## 12. Definition of Done

- SQL con `text()`, parámetros ligados, nombres cualificados y columnas explícitas.
- Propiedad del engine y de la transacción respetadas; comprobante en la misma transacción para datos.
- Resultados mapeados a tipos explícitos; errores traducidos por SQLSTATE sin filtrar mensajes del driver.
- Pyright strict, Ruff y `lint-imports` en verde; pruebas `-m postgres` contra PostgreSQL 17 con constraints, roles, idempotencia y concurrencia donde aplica.
- Cambios de esquema hechos por Alembic, con `docs/data-model.md` y `docs/roles.md` actualizados en el mismo PR.
