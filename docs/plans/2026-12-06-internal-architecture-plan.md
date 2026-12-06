# Plan — Arquitectura interna (ADR-0044)

Estado: **Completado** (fases 1, 2, 3 y 4a; la 4b la absorben `T06`/`T07`) · Decisión: [ADR-0044](../adr/0044-internal-layered-modular-architecture.md) · Fecha: 2026-12-06

Se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Fase 1 — ADR y documentación (sin código)

- Crear ADR-0044 y registrarlo en [`docs/adr/README.md`](../adr/README.md).
- Sincronizar documentos normativos con las decisiones del ADR: [`business-rules.md`](../business-rules.md) (alcance de `RN-03`), [`prd.md`](../prd.md), [`roles.md`](../roles.md), [`data-model.md`](../data-model.md), [`application-architecture.md`](../application-architecture.md), [`analytics-architecture.md`](../analytics-architecture.md), [`sad.md`](../sad.md), [`stack.md`](../stack.md), [`roadmap.md`](../roadmap.md), [`testing.md`](../testing.md), [`index.md`](../index.md), `AGENTS.md` raíz y por componente, `.claude/rules/`, `CONTRIBUTING.md` y las skills de arquitectura, Python y TypeScript.
- Actualizar `CHANGELOG.md`.

Verificación: `git diff --check`, enlaces Markdown internos, revisores `docs-sync-reviewer` y `architecture-domain-reviewer`.

## Fase 2 — Issues de GitHub

- Editar SPECs y tickets afectados para citar ADR-0044: nombres canónicos (`VideoSourcePort`, notebooks `0N_`, roles SQL), reemplazo de referencias `SKL-*` inexistentes, dependencias (`blocked_by`) y fases del roadmap.
- Crear `SPEC-14` (toolchain uv + pnpm) con `T55` (workspace uv y CI) y `T56` (bootstrap uv de notebooks), y un ticket bajo `SPEC-06` para retirar la revisión HITL en notebooks tras `T22`.
- Se muestra el diff de cada issue antes de publicarlo.
- Resultado (2026-12-06): 44 issues editados con la sección «Alineación con ADR-0044»; creados `SPEC-14` (#120), `T55` (#121), `T56` (#122) y `T57` (#123) con sus vínculos nativos; `T07` y `T08` movidos al milestone M1.

## Fase 3 — Refactor de `vaaet-core` y `vaaet-persistence`

- `TrafficStatePrediction` a `vaaet/inference/types.py` (reexport en `vision.pipeline`); romper el ciclo `artifacts` ↔ `artifact_validation`.
- Contratos `import-linter` (nueva dependencia de desarrollo) y paso `lint-imports` en CI.
- Test de importación de `vaaet.inference` sin OpenCV.
- Resultado (2026-12-06): contrato del bundle extraído a `vaaet.artifact_contract` (dominio, sin I/O), del que dependen `artifacts` y `artifact_validation`; `features.engineering` deja de importar `artifacts`; contratos en `vaaet-core/.importlinter` (6) y `vaaet-persistence/.importlinter` (3), verdes; pruebas de core (273), persistence (126) y vaaet-ml (593) verdes en Python 3.12.

## Fase 4 — Refactor de `vaaet-ml`

- `vaaet_ml.metrics`, `vaaet_ml.ui` y `vaaet_ml.workflows` (empezando por entrenamiento, con la lógica hoy escrita en celdas).
- Eliminar `vaaet-ml/alembic.ini` y `vaaet-ml/migrations/`.
- Contratos `import-linter`; el notebook de entrenamiento invoca las etapas del workflow. Renombrar y aplanar notebooks queda en `SPEC-02`.
- Se divide en **4a** (capas, `metrics`, `ui`, eliminación del Alembic duplicado y contratos) y **4b** (`vaaet_ml.workflows.training` y notebook de entrenamiento, con validación manual en Colab).
- 4b no se ejecuta en este plan: `vaaet_ml.workflows.training` y la extracción de la lógica de las celdas del notebook de entrenamiento quedan dentro de `T06` y `T07` (`SPEC-02`), que reescriben ese notebook como `02_train_seed_bootstrap` y `03_retrain_hitl_classifier`. Hacerla antes duplicaría trabajo.
- Resultado 4a (2026-12-06): `vaaet_ml.metrics` y `vaaet_ml.ui` creados, `dataset_validation` movido a `data`, sin ciclos entre `training` y `evaluation`; `vaaet-ml/.importlinter` con 3 contratos verdes; pruebas de `vaaet-ml` verdes en Python 3.12. `vaaet_ml.review` no se crea: la revisión en notebooks se retira con `T57`.
- Precisiones de 4a sobre ADR-0044 §4 (sin modificar el ADR): (1) `evaluation` puede leer `training` (holdouts y observabilidad), nunca a la inversa; el contrato `layers` lo exige. (2) La revisión HITL no se mueve a `vaaet_ml.review`: queda en `data/review*.py` hasta que `T57` la retire, para no mover código que se va a eliminar.

Verificación de fases 3–4: validación completa de cada componente, `lint-imports` en verde, revisores `code-qa-reviewer` y `architecture-domain-reviewer`.
