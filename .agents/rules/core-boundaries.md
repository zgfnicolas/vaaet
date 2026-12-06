---
trigger: glob
globs: "vaaet-core/**/*.py"
description: "Reglas de frontera, contrato de features, bundle v3 y pipeline síncrono para vaaet-core."
---

# Reglas de `vaaet-core`

- Mantené `vaaet` como núcleo portable: nunca importes `vaaet_ml`, SQLAlchemy, PostgreSQL, DVC, Google Drive ni dependencias de notebooks o entrenamiento.
- Preservá el nombre, orden y semántica contractuales de las 19 `FEATURE_COLS` y los 4 estados públicos (`Normal`, `Reduced`, `Congested`, `Accident`).
- Validá el artefacto `bundle v3` de forma *manifest-first* antes de deserializar modelos o artefactos pesados (`RN-04`, `RN-06`).
- El MLP sólo aprende `Normal`, `Reduced` y `Congested`; `Accident` nunca se infiere de forma automática y exige validación humana con nota y contexto (`RN-05`).
- Respetá las capas de ADR-0044 §2: el dominio (`features`, `inference/policy`, `vision/{tracking,speed,telemetry,view_plan}`, …) no importa infraestructura (`vision/{video,detector,optical_flow,hud}`, `inference/bundle`, `artifacts`). No agregues nuevos imports de `inference` hacia `vision`.
- Mantené el pipeline de visión *Pipe-and-Filter* estrictamente síncrono (sin colas, hilos ni concurrencia implícita), preservando `continuity_id`, `model_revision` y el contrato privado `VideoViewPlan` (`RN-02`, `RN-03`).
- Cualquier serving con `vaaet-core[vision]` exige demo pública `AGPL-3.0` con activos aprobados y checklist completo, o licencia Ultralytics `Enterprise` verificada fuera de Git (`RN-14`, `ADR-0022`).

Referencias contractuales:
- @vaaet-core/AGENTS.md
- @docs/business-rules.md
- @docs/ml/model-artifact-contract.md
- @docs/adr/0022-agpl-public-demo-path.md
