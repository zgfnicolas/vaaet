# SQL estándar y diferencias entre motores

VAAET usa sólo PostgreSQL 17. Esta referencia sirve para responder dudas de dialecto, portar una consulta desde otro motor o revisar SQL copiado de documentación ajena. Elegir otro motor para VAAET sería un ADR.

## Tipos

| Dato | PostgreSQL | MySQL / MariaDB | SQL Server | Oracle | SQLite |
|---|---|---|---|---|---|
| ID secuencial | `BIGINT GENERATED ALWAYS AS IDENTITY` | `BIGINT AUTO_INCREMENT` | `BIGINT IDENTITY(1,1)` | `NUMBER(19) GENERATED ALWAYS AS IDENTITY` | `INTEGER PRIMARY KEY` |
| UUID | `uuid` | `BINARY(16)` (MariaDB 10.7+: `UUID`) | `UNIQUEIDENTIFIER` | `RAW(16)` | `BLOB` o `TEXT` |
| Texto Unicode | `text` | `VARCHAR(n)` con `utf8mb4` | `NVARCHAR(n)` | `VARCHAR2(n CHAR)` con AL32UTF8 | `TEXT` |
| Decimal exacto | `numeric(p,s)` | `DECIMAL(p,s)` | `DECIMAL(p,s)` | `NUMBER(p,s)` | no tiene: entero en unidad mínima |
| Instante | `timestamptz` | `DATETIME(6)` en UTC | `datetimeoffset` | `TIMESTAMP WITH TIME ZONE` | `TEXT` ISO-8601 UTC |
| Booleano | `boolean` | `BOOLEAN` (= `TINYINT(1)`) | `BIT` | `BOOLEAN` (23ai) | `INTEGER` 0/1 |
| JSON | `jsonb` | `JSON` | `NVARCHAR(MAX)` + `ISJSON` | `JSON` (21c+) | `TEXT` + funciones |

Trampas: en Oracle `''` es `NULL`; en SQL Server `timestamp`/`rowversion` no es una fecha; la collation por defecto de MySQL ignora mayúsculas y acentos (afecta `UNIQUE`); SQLite acepta texto en columnas `INTEGER` salvo tablas `STRICT`.

## Constraints

| Tema | Comportamiento |
|---|---|
| `CHECK` | lo aplican todos; MySQL < 8.0.16 lo ignoraba |
| FK en SQLite | desactivadas salvo `PRAGMA foreign_keys = ON` por conexión |
| `UNIQUE` con `NULL` | PostgreSQL, MySQL, SQLite y Oracle admiten varios `NULL`; SQL Server uno solo |
| Unicidad condicional | PostgreSQL/SQLite: índice parcial; SQL Server: índice filtrado; MySQL: columna generada + `UNIQUE`; Oracle: índice por función |
| `DEFERRABLE` | PostgreSQL, Oracle, SQLite |
| Exclusión de rangos | sólo PostgreSQL (`EXCLUDE`) |

## Construcciones

| Construcción | PostgreSQL | MySQL 8 | SQL Server | Oracle | SQLite |
|---|---|---|---|---|---|
| CTE recursiva | `WITH RECURSIVE` | `WITH RECURSIVE` | `WITH` | `WITH` | `WITH RECURSIVE` |
| Top-N por grupo | `LATERAL`, `DISTINCT ON` | `LATERAL`, ventanas | `APPLY` | `LATERAL`/`APPLY` | ventanas |
| Limitar filas | `LIMIT` / `FETCH FIRST` | `LIMIT` | `TOP` / `OFFSET … FETCH` | `FETCH FIRST` | `LIMIT` |
| Concatenar | `\|\|` | `CONCAT()` | `+` / `CONCAT()` | `\|\|` | `\|\|` |
| Upsert | `ON CONFLICT` | `ON DUPLICATE KEY UPDATE` | `MERGE` + `HOLDLOCK` | `MERGE` | `ON CONFLICT` |
| Comparar con `NULL` como valor | `IS DISTINCT FROM` | `<=>` | `IS DISTINCT FROM` (2022+) | `DECODE`/`NVL` | `IS` |
| Plan real | `EXPLAIN (ANALYZE, BUFFERS)` | `EXPLAIN ANALYZE` | plan real + `STATISTICS IO, TIME` | `DBMS_XPLAN.DISPLAY_CURSOR` | `EXPLAIN QUERY PLAN` |

Identificadores sin comillas: PostgreSQL los pasa a minúsculas, Oracle a mayúsculas.

## Aislamiento por defecto

| Motor | Nivel | Nota |
|---|---|---|
| PostgreSQL | `READ COMMITTED` | MVCC; `SERIALIZABLE` real (SSI) |
| MySQL InnoDB | `REPEATABLE READ` | gap locks: más deadlocks en inserts concurrentes |
| SQL Server | `READ COMMITTED` con locks | lectores bloquean escritores salvo RCSI |
| Oracle | `READ COMMITTED` | su `SERIALIZABLE` es snapshot (admite write skew) |
| SQLite | `SERIALIZABLE` | un escritor por vez |

## DDL transaccional

PostgreSQL, SQL Server y SQLite revierten una migración fallida entera; MySQL y Oracle hacen commit implícito por sentencia. Una migración portada desde esos motores puede tener supuestos de idempotencia que en PostgreSQL sobran, y al revés.
