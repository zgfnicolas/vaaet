---
trigger: model_decision
description: "Aplicar cuando una tarea modifica contratos de dominio, reglas de negocio RN-xx, esquema de datos, arquitectura, dependencias o límites entre componentes."
---

# Sincronización de contratos, decisiones y documentación

- Si la tarea altera contratos de features o `bundle v3`, reglas `RN-xx`, esquema PostgreSQL, límites entre componentes, dependencias o arquitectura:
  - Registrá o actualizá la decisión en un ADR nuevo bajo `docs/adr/` usando @docs/adr/0000-template.md y actualizá @docs/adr/README.md (nunca edites ADRs históricos aprobados sin instrucción explícita).
  - Trabajá mediante un plan por fases en `docs/plans/` y ejecutá una fase por vez con revisión humana.
  - Mantené sincronizados los documentos afectados siguiendo la regla *un tema, un lugar*: @docs/prd.md, @docs/roles.md, @docs/business-rules.md, @docs/sad.md, @docs/data-model.md y @docs/ml/model-artifact-contract.md.
  - Actualizá @CHANGELOG.md bajo la sección `## [Sin publicar]` antes de dar por cerrada la tarea.

Referencias generales:
- @AGENTS.md
- @CHANGELOG.md
