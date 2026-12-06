# ADR-0045 — Restitución de la corrección del literal `:legacy-` en la migración `0003`

- Estado: Aceptada (el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-06
- Decisor: Facundo Nicolás González
- Complementa: ADR-0026, ADR-0029, ADR-0030 y ADR-0033
- Precisa o reemplaza en parte: el invariante de bytes de las revisiones publicadas, sólo para `20260905_0003`, sin modificar los ADR anteriores

## Contexto

La revisión Alembic `20260905_0003` asigna `continuity_id` a filas históricas con el literal SQL `':legacy-'`. `op.execute()` envuelve el string en `sqlalchemy.text()`, que interpreta `:legacy` como parámetro. Como ese parámetro no tiene valor, cualquier SQLAlchemy 2.x falla con *A value is required for bind parameter 'legacy'*. Se verificó el 2026-12-06 con 2.0.59, 2.1.9 y 2.1.10. En modo offline (`alembic upgrade --sql`) no hay error, pero el SQL generado contiene `'NULL-'` y produciría `continuity_id` incorrectos.

El 2026-11-15 se aceptó corregir `0003` escapando el literal como `'\\:legacy-'`, en el PR #32 (`9018c2f`). Ese PR incluía un ADR numerado 0037 en `docs/architecture/decisions/` y `vaaet-persistence/tests/unit/test_migration_sql.py`. Los PRs #31–#37 se mergearon a `main`, pero sus commits no forman parte del historial actual de `main` ni de `develop`, que derivan de `b8c45f3` (PR #30). Por eso `develop` nunca tuvo la corrección, y `postgres-integration` falla desde que corre sobre `develop`. El número 0037 lo ocupa hoy otro ADR (frontera `vaaet-app`), así que esta decisión no se puede restituir con su número original.

## Opciones consideradas

1. Restituir byte a byte la versión corregida de `0003`, el test de SQL de migraciones y el hash congelado, y registrar la decisión con un número nuevo *(elegida)*.
2. Fijar `sqlalchemy<2.1`. Descartada: 2.0 falla igual.
3. Dejar `0003` intacta y agregar una revisión correctiva. Descartada: Alembic ejecuta `0003` antes que cualquier revisión nueva, así que la cadena se corta ahí.

## Decisión

- `20260905_0003` vuelve a ser exactamente la versión corregida (SHA-256 `b221f8ef…10a9`). PostgreSQL recibe `':legacy-'` tal como pretendía la revisión original. No cambian el esquema, los datos esperados, la identidad de la revisión ni las demás revisiones.
- El comentario de esa revisión cita «ADR-0037»: se refiere a la decisión del 2026-11-15 que este ADR restituye, no al ADR-0037 vigente. No se edita, para conservar los bytes que ya se habían aprobado.
- `test_migration_sql.py` vuelve a compilar el SQL de cada revisión sin base de datos y rechaza parámetros sin valor y la conversión offline a `'NULL-'`. `test_package_boundary.py` congela el hash corregido.

## Motivos

- Es la única corrección posible: la revisión defectuosa bloquea toda la cadena Alembic online.
- Es segura: ninguna base aplicó `0003` con Alembic online, porque esa ejecución siempre falla.
- Recupera una decisión que ya se había aceptado y que se perdió sin intención.

## Consecuencias

- (+) `postgres-integration` vuelve a validar la cadena completa contra PostgreSQL 17, incluidas `0004`..`0006`.
- (+) El test sin base de datos detecta el mismo error en cualquier revisión futura.
- (−) Se mantiene la única excepción al invariante de bytes de las revisiones publicadas, limitada a `0003`. `RN-12` sigue prohibiendo modificar revisiones publicadas.
- (−) Una base migrada alguna vez con SQL offline generado sin esta corrección tendría `continuity_id` con prefijo `NULL-` y necesitaría una corrección gobernada. No se conoce ninguna.
