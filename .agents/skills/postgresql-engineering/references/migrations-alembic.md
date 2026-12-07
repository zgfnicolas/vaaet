# Migraciones Alembic en VAAET

Leé esto antes de proponer o revisar una revisión Alembic. Crear o modificar migraciones exige confirmación explícita y plan (`AGENTS.md`, Límites); las revisiones `0001`–`0006` son inmutables (la restitución de `0003` por `ADR-0045` fue una excepción única, no un precedente). `SET LOCAL lock_timeout` en cada revisión es una convención que propone esta skill para revisiones nuevas.

## Convenciones del repo

- Revisiones en `vaaet-persistence/src/vaaet_persistence/migrations/versions/` con nombre `AAAAMMDD_NNNN_descripcion.py`, `revision = "AAAAMMDD_NNNN"` y encabezado SPDX `AGPL-3.0-only`.
- DDL en SQL explícito con `op.execute(...)` (estilo de `0001`–`0006`), nombres cualificados por esquema y constraints con nombre.
- Docstrings en español rioplatense formal que expliquen el porqué del cambio, no el qué.
- La cadena OLAP planificada (`migrations_olap/`, `T13`) es independiente: no comparte `down_revision` con la OLTP.

## Plantilla

```python
# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Crea la cola persistida de jobs del worker (ADR-0044 §6).

Revision ID: 20270110_0007
Revises: 20260920_0006
"""

from __future__ import annotations

from alembic import op

revision = "20270110_0007"
down_revision = "20260920_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega la tabla y su índice parcial sin tocar tablas históricas."""

    op.execute("SET LOCAL lock_timeout = '3s'")
    op.execute(
        """
        CREATE TABLE vaaet_ops.analysis_jobs (
          id UUID NOT NULL DEFAULT gen_random_uuid(),
          status TEXT NOT NULL DEFAULT 'queued',
          attempts SMALLINT NOT NULL DEFAULT 0,
          heartbeat_at TIMESTAMPTZ,
          created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CONSTRAINT pk_analysis_jobs PRIMARY KEY (id),
          CONSTRAINT ck_analysis_jobs_status
            CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
          CONSTRAINT ck_analysis_jobs_attempts CHECK (attempts BETWEEN 0 AND 3)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_analysis_jobs_queued ON vaaet_ops.analysis_jobs (created_at) "
        "WHERE status = 'queued'"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON vaaet_ops.analysis_jobs TO vaaet_app_runtime_role"
    )


def downgrade() -> None:
    """Elimina la cola; no hay datos históricos que preservar."""

    op.execute("DROP TABLE vaaet_ops.analysis_jobs")
```

La plantilla es ilustrativa: columnas definitivas, rol y permisos los fija el ticket aprobado (`T12`). `vaaet_app_runtime_role` todavía no existe: el `GRANT` falla si el rol no se creó antes de migrar, así que `T12` debe definir el orden entre `provision-roles.sql` y Alembic en `db-migrate` (o crear el rol en la propia revisión, con aprobación).

## Locks del DDL frecuente (PostgreSQL 17)

| Operación | Lock / costo | Forma segura |
|---|---|---|
| `ADD COLUMN` nullable o con default constante | `ACCESS EXCLUSIVE` breve, sin reescritura | directo, con `lock_timeout` |
| `ADD COLUMN` con default volátil (`gen_random_uuid()`, `clock_timestamp()`) | reescribe la tabla | agregar nullable → backfill por lotes → `SET DEFAULT` |
| `ALTER COLUMN TYPE` | casi siempre reescribe y reindexa | columna nueva + backfill + cambio de lectores + borrar la vieja (expand/contract) |
| `SET NOT NULL` | escaneo completo con `ACCESS EXCLUSIVE` | `CHECK (c IS NOT NULL) NOT VALID` → `VALIDATE` → `SET NOT NULL` → borrar el check (`NOT NULL NOT VALID` directo es [PG18]) |
| `ADD FOREIGN KEY` | `SHARE ROW EXCLUSIVE` en ambas tablas + validación | `NOT VALID` → `VALIDATE CONSTRAINT` |
| `ADD UNIQUE` / PK | construye el índice bloqueando escrituras | `CREATE UNIQUE INDEX CONCURRENTLY` → `ADD CONSTRAINT … USING INDEX` |
| `CREATE INDEX` | `SHARE` (bloquea escrituras) | `CONCURRENTLY` fuera de transacción |
| `DROP COLUMN` | `ACCESS EXCLUSIVE` breve | primero quitar todo uso en código y vistas |

Un `ACCESS EXCLUSIVE` en espera bloquea a todos los que llegan detrás: `lock_timeout` corto y reintento manual de la migración, no espera indefinida.

## `CONCURRENTLY` en Alembic

Alembic corre cada revisión dentro de una transacción; `CREATE INDEX CONCURRENTLY` no puede. Usá un bloque autocommit y hacé la sentencia idempotente, porque si falla el índice queda `INVALID`:

```python
def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("SET lock_timeout = '3s'")
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_traffic_data_continuity_time "
            "ON vaaet_raw.traffic_data (continuity_id, record_time)"
        )
```

Si queda inválido: `DROP INDEX CONCURRENTLY` y volver a correr.

## Expand → migrate → contract

Sólo hace falta cuando hay consumidores desplegados que no se actualizan en el mismo paso (API, worker, notebooks en Colab con una versión fijada):

1. **Expand**: estructura nueva compatible (columna nullable, tabla nueva, vista de compatibilidad).
2. **Deploy**: el código escribe en lo viejo y lo nuevo, o lee con fallback explícito.
3. **Backfill** por lotes de PK, en una revisión o script aprobado, nunca en un notebook.
4. **Switch**: lectores al esquema nuevo.
5. **Contract**: borrar lo viejo en una revisión posterior.

Precedente vigente: las vistas `public.*` de compatibilidad durante 4.x.

## Preguntas obligatorias antes de aprobar

¿Qué lock toma cada sentencia? · ¿Reescribe la tabla? · ¿Qué pasa si falla a la mitad (DDL transaccional en PostgreSQL salvo `CONCURRENTLY`)? · ¿El código ya desplegado sigue funcionando? · ¿El `downgrade` es real? · ¿Se actualizaron `GRANT`, `provision-roles.sql`, `docs/data-model.md` y `docs/roles.md`? · ¿Hay prueba `-m postgres` que sube y baja?
