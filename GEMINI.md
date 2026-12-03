# GEMINI.md — Directivas específicas para Antigravity CLI (`agy`)

Las reglas generales, comandos y límites del monorepo viven en [`AGENTS.md`](AGENTS.md).
Este archivo define únicamente el flujo operativo propio de Antigravity CLI:

- Antes de modificar `vaaet-core/src/vaaet/settings.py`, migraciones Alembic, permisos PostgreSQL, dependencias o límites entre componentes, generá un plan con `/plan` y esperá aprobación.
- Si trabajás sobre un plan activo en `docs/plans/`, ejecutá sólo la fase indicada y detenete para revisión humana.
- Usá el subagente integrado `research` para búsquedas amplias de código y no contaminar el contexto principal.
- Antes de abrir un PR, ejecutá `/pr-review-gate` (o delegá en los subagentes revisores de `.agents/agents/`) para auditar reglas de negocio, persistencia/HITL, QA y sincronización con `docs/`.
