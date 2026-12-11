# AGENTS.md — VAAET Persistence

Leé primero el [`AGENTS.md`](../AGENTS.md) raíz, las
[reglas de negocio](../docs/business-rules.md) y el
[modelo de datos](../docs/data-model.md).

Este componente es la única autoridad de acceso PostgreSQL y migraciones de
VAAET: todo el SQL del sistema vive acá, incluido el de la futura API, que sólo
llama funciones, salvo el ORM de Django sobre `vaaet_web` ([ADR-0044](../docs/adr/0044-internal-layered-modular-architecture.md) §3). Puede depender del core base, pero nunca de `vaaet_ml`, TensorFlow, YOLO,
DVC, Google Drive, Colab ni la futura aplicación.

## Invariantes

- Exigí un `DatabaseProfile` explícito y una identidad de aplicación provista
  por el consumidor.
- Construí URLs con `sqlalchemy.URL.create()` y redactá parámetros, secretos y
  certificados en logs y excepciones.
- No reintentes escrituras. Los reintentos automáticos se limitan al health
  check.
- Respetá la propiedad del engine: una operación no dispone un engine recibido.
- Usá nombres SQL completamente cualificados y transacciones para escrituras
  relacionadas.
- Conservá valores continuos como `DOUBLE PRECISION`, conteos como enteros y la
  procedencia `numeric_representation`; no reconstruyas precisión histórica.
- Resolvé feedback por la única cadena terminal válida y aislá conflictos
  históricos del ground truth.
- Conservá la idempotencia de decisiones, los aliases portables verificables y
  la recuperación local definida por
  [`ADR-0030`](../docs/adr/0030-operational-idempotency-and-portable-hitl-coherence.md).
- Traducí todos los fallos externos mediante errores de dominio y el SQLSTATE
  validado conforme a
  [`ADR-0031`](../docs/adr/0031-hitl-integrity-and-coordinated-catalog-publication.md).
- Seleccioná telemetría `CURRENT` o `LEGACY` sin fallback por excepción y
  reconciliá auditorías sólo después de verificar contenido, conforme a
  [`ADR-0032`](../docs/adr/0032-complete-cycle-integrity.md)
  y [`ADR-0033`](../docs/adr/0033-verifiable-persistence-recovery-and-hitl-audit.md).
- Exigí evidencia de auditoría antes del uso supervisado de una decisión,
  conforme a [`ADR-0034`](../docs/adr/0034-uniform-review-audit-evidence.md).
- Registrá el comprobante de cada escritura de datos dentro de su misma
  transacción. Una reconciliación sólo puede cerrar la corrida original si
  coinciden propietario, metadata, fingerprint, soporte y filas almacenadas.
- Alembic es la única autoridad DDL (salvo el esquema `vaaet_web`, que gobiernan las migraciones de Django, ADR-0049 §3). No ejecutes migraciones desde notebooks.
- No modifiques revisiones publicadas; agregá una nueva revisión cuando cambie
  el schema.

## Capas

- Dominio puro: `constants`, `review_domain`.
- Repositorios (funciones sobre `Connection`): `persistence`, `queries`,
  `review_persistence`, `pipeline_runs`, `run_preparation`, `receipts`.
- Infraestructura: `connection`, `settings`. Entrypoints: `audit` y migraciones.
- *Planificado*: `app` (tablas de la aplicación), `semantic`, `olap` (runner
  Medallón), `mining` (extra `[analytics]`) y una segunda cadena Alembic
  independiente `migrations_olap/` para `postgres-olap`.

## Validación

Ejecutá desde este directorio (comandos vigentes hasta `T55`; luego `uv run …`):

```bash
ruff check src tests
lint-imports
pyright src
pytest tests -v --tb=short -m "not postgres"
python -m compileall -q src tests
```

Las pruebas marcadas `postgres` requieren una instancia PostgreSQL 17
desechable y credenciales administrativas efímeras.
