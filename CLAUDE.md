@AGENTS.md

## Sólo para Claude Code
- Para cambios en `vaaet-core/src/vaaet/settings.py`, migraciones Alembic, privilegios PostgreSQL, dependencias o límites entre componentes, empezá en plan mode y esperá aprobación.
- Si existe un plan activo en `docs/plans/`, ejecutá únicamente la fase indicada y detenete para revisión humana antes de continuar.
- Antes de abrir un PR, delegá en los subagentes revisores de sólo lectura en `.claude/agents/` o ejecutá `/pr-review-gate`.
- Leé los documentos normativos de `docs/` bajo demanda según la tarea (sin importarlos con `@` para preservar contexto).
- Los bloqueos de secretos, migraciones publicadas y fronteras están respaldados por `.claude/settings.json` y el hook `PreToolUse` en `.claude/hooks/`.
