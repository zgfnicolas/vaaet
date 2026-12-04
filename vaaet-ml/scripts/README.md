# Utilidades manuales

Este directorio contiene herramientas auxiliares de operación, auditoría y
preparación (`notebook_bootstrap.py` actúa únicamente como preflight antes de
ejecutar las celdas de negocio).

- `notebook_bootstrap.py`: resuelve extras sin reinstalar dependencias
  compatibles, refresca los tres paquetes (`vaaet-core`, `vaaet-persistence`,
  `vaaet-ml`) desde el checkout y valida el borde visual real antes del
  preflight de cada notebook.
- `convert-postgres-backup.py`: convierte un backup PostgreSQL a CSV para Colab.
- `export-training-dataset.py`: crea y verifica `vaaet-training-dataset-v1.zip` desde exports CSV administrativos.
- `evaluate-telemetry-exports.py`: compara resultados exportados de telemetría.
- `audit-postgres-database.py`: audita en modo read-only migración, permisos,
  comentarios, constraints, índices, tamaños, integridad y planes PostgreSQL.
- `audit_notebooks.py`: audita estructura, sintaxis e higiene de los notebooks sin modificarlos.
- `vaaet-registry`: comando instalable del paquete que configura el remoto local,
  valida bundles y opera el registro DVC. Su guía está en
  [`docs/ml/dvc-guide.md`](../../docs/ml/dvc-guide.md).

Requieren instalación editable del proyecto. No se admiten scripts temporales,
parches ni modificaciones de `sys.path`.

Las migraciones Alembic y `provision-roles.sql` canónicos viven en
`vaaet-persistence/src/vaaet_persistence/migrations/`; `vaaet-ml/migrations/` es
sólo un wrapper de compatibilidad 4.x y no contiene utilidades de notebook.
