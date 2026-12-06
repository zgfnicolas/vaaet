---
trigger: glob
globs: "vaaet-ml/**/*.py, vaaet-ml/notebooks/**/*.ipynb"
description: "Reglas para notebooks Colab delgados, evaluación read-only, HITL y datasets en vaaet-ml."
---

# Reglas de `vaaet-ml` y notebooks

- Mantené los notebooks (cuatro vigentes; cinco `01_`..`05_` desde `SPEC-02`) como capa de presentación secuencial, idempotente y delgada: el orden de etapas y la lógica viven en `vaaet_ml.workflows` y en `vaaet`, `vaaet_persistence` o `vaaet_ml`, nunca en celdas (ADR-0044 §4).
- Respetá las capas de `vaaet_ml`: `workflows` → `training`/`evaluation`/`review` → `data`/`features`/`metrics` → infraestructura; `data` no importa `training` y los widgets van en `vaaet_ml.ui`.
- Respetá el orden de instalación editable (`vaaet-core` -> `vaaet-persistence` -> `vaaet-ml`; vigente hasta `T55`, luego workspace uv) y no agregues dependencias ni modifiques remotos DVC sin confirmación explícita.
- Mantené la evaluación estrictamente *read-only* (`RN-08`) y preservá la separación entre `SEED_BOOTSTRAP` y `HITL_RETRAINING`, el conjunto *holdout* congelado (`RN-07`) y el formato `typed-csv-v1` (`RN-11`).
- Prohibido generar auto-ground-truth o aprobar el estado `Accident` sin evidencia verificada, nota y contexto humano (`RN-05`, `RN-10`).
- No ejecutes ni reportes validaciones manuales de Colab, GPU, Drive o TLS como pasadas sin haberlas ejecutado realmente.

Referencias contractuales:
- @vaaet-ml/AGENTS.md
- @docs/business-rules.md
- @docs/ml/model-artifact-contract.md
