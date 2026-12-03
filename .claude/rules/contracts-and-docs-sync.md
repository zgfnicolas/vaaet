---
paths:
  - "docs/**"
  - "*.md"
  - ".env.example"
  - "*/pyproject.toml"
---

# Sincronización de contratos, decisiones y documentación

- Si la tarea altera contratos de features o `bundle v3`, reglas `RN-xx`, esquema PostgreSQL, límites entre componentes, dependencias o arquitectura:
  - Registrá la decisión en un ADR nuevo bajo `docs/adr/` usando `docs/adr/0000-template.md` y actualizá `docs/adr/README.md` (sin modificar ADRs históricos ya aprobados).
  - Trabajá mediante un plan por fases en `docs/plans/` y avanzá una fase por vez con revisión humana.
  - Mantené sincronizados los documentos afectados siguiendo el principio *un tema, un lugar*: `docs/prd.md`, `docs/roles.md`, `docs/business-rules.md`, `docs/sad.md`, `docs/data-model.md` y `docs/ml/model-artifact-contract.md`.
  - Actualizá `CHANGELOG.md` bajo la sección `## [Sin publicar]` antes de dar por cerrada la tarea.

Documentación general (leer bajo demanda): `AGENTS.md`, `CHANGELOG.md`, `docs/index.md`.
