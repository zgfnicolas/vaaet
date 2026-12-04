# Plan: configuración profesional de Claude Code y flujo de revisión por fases

Fecha: 2026-12-03 · Rama: `chore/claude-code-setup` · Estado: En revisión (pendiente validación manual en Claude Code)

## Objetivo

Configurar el repositorio VAAET para uso profesional con **Claude Code** manteniendo
a [`AGENTS.md`](../../../AGENTS.md) como fuente común sin duplicación mediante `@AGENTS.md`,
permisos versionados en `.claude/settings.json`, reglas modulares con `paths:` en
`.claude/rules/`, cuatro subagentes revisores de sólo lectura en `.claude/agents/`,
un skill manual `/pr-review-gate` (`disable-model-invocation: true`) y un hook
`PreToolUse` ejecutable (`exit 2` + `stderr`) en `.claude/hooks/`.

## Contexto que el agente debe leer

- [`AGENTS.md`](../../../AGENTS.md)
- [`CONTRIBUTING.md`](../../../CONTRIBUTING.md)
- [`docs/business-rules.md`](../../business-rules.md)
- [`docs/roles.md`](../../roles.md)
- [`docs/sad.md`](../../sad.md)
- [`docs/data-model.md`](../../data-model.md)
- [`docs/testing.md`](../../testing.md)
- [`docs/adr/README.md`](../../adr/README.md)

---

## Fases

### Fase 1 — Base obligatoria de Claude Code · Estado: Hecha

- [x] Agregar entradas de Claude Code en `.gitignore` (`CLAUDE.local.md`, `.claude/settings.local.json`, `.claude/worktrees/`).
- [x] Actualizar `CLAUDE.md` manteniendo `@AGENTS.md` en la línea 1 y agregando únicamente directivas propias de Claude Code (plan mode, planes por fase, revisores, hooks y lectura bajo demanda sin `@` para docs largos), manteniendo la suma `AGENTS.md` + `CLAUDE.md` por debajo de `200` líneas.
- [x] Crear `.claude/settings.json` con `permissions` (`allow`, `ask`, `deny`, `defaultMode: "default"`) usando sintaxis vigente `Bash(cmd *)` y `Edit(...)` sin bloquear `.env.example` ni `vaaet-app/README.md`.
- [x] Actualizar en [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py) la aserción sobre `CLAUDE.md` para validar `@AGENTS.md` y el presupuesto combinado `< 200` líneas.

**Criterio de salida**: JSON válido en `.claude/settings.json`, suma `< 200` líneas y tests de repositorio en verde.

### Fase 2 — Reglas modulares por ruta (`.claude/rules/`) · Estado: Hecha

Crear 5 reglas bajo `.claude/rules/` usando exclusivamente frontmatter `paths:` y referencias sin `@` hacia la documentación canónica:

- [x] `.claude/rules/core-boundaries.md` (`paths: ["vaaet-core/**/*.py"]`) — portabilidad sin `vaaet_ml`/DB/DVC/Drive, 19 `FEATURE_COLS`, `bundle v3` *manifest-first*, *Pipe-and-Filter* síncrono, `VideoViewPlan`, `Accident` nunca automático y `RN-14`.
- [x] `.claude/rules/persistence-and-migrations.md` (`paths: ["vaaet-persistence/**/*.py"]`) — `DatabaseProfile`, `URL.create()`, redacción de secretos, comprobantes transaccionales, `float64` (`RN-11`) y Alembic sin editar `0001`–`0006` (`RN-12`).
- [x] `.claude/rules/ml-and-notebooks.md` (`paths: ["vaaet-ml/**/*.py", "vaaet-ml/notebooks/**/*.ipynb"]`) — notebooks delgados, orden de instalación, evaluación *read-only*, separación `SEED_BOOTSTRAP`/`HITL_RETRAINING`, *holdout* congelado, `typed-csv-v1` y prohibición de auto-ground-truth.
- [x] `.claude/rules/app-boundary.md` (`paths: ["vaaet-app/**"]`) — componente reservado sin código, API ni dependencias hasta aprobar alcance, contrato HTTP y vía `AGPL-3.0` / Ultralytics `Enterprise` (`ADR-0022`).
- [x] `.claude/rules/contracts-and-docs-sync.md` (`paths: ["docs/**", "*.md", ".env.example", "*/pyproject.toml"]`) — ante cambios de contratos, `RN-xx`, schema o dependencias: exigir ADR nuevo en `docs/adr/`, plan por fases en `docs/plans/` y actualización de `docs/` + `CHANGELOG.md`.

**Criterio de salida**: 5 reglas con `paths:` YAML válidos, sin `@` hacia documentos largos y sin enlaces rotos.

### Fase 3 — 4 subagentes revisores de sólo lectura y skill `/pr-review-gate` · Estado: Hecha

- [x] `.claude/agents/architecture-domain-reviewer.md` (`model: sonnet`, `tools: Read, Grep, Glob, Bash(git diff *), Bash(git log *), Bash(git status*)`, `disallowedTools: Edit, Write, MultiEdit, NotebookEdit`, sin `isolation: worktree`).
- [x] `.claude/agents/persistence-hitl-reviewer.md` (`model: sonnet`, mismas herramientas de sólo lectura, sin `isolation: worktree`).
- [x] `.claude/agents/code-qa-reviewer.md` (`model: inherit`, herramientas de sólo lectura + validadores pasivos `ruff check`/`pyright`, sin `isolation: worktree`).
- [x] `.claude/agents/docs-sync-reviewer.md` (`model: haiku`, herramientas de sólo lectura, sin `isolation: worktree`).
- [x] `.claude/skills/pr-review-gate/SKILL.md` (`name: pr-review-gate`, `disable-model-invocation: true`, `allowed-tools` de inspección y reporte deduplicado `BLOQUEANTE` / `ADVERTENCIA` / `SUGERENCIA` + veredicto final).

**Criterio de salida**: los 4 subagentes carecen de `Edit`/`Write` y de `isolation: worktree`; el skill declara `disable-model-invocation: true`.

### Fase 4 — Hook `PreToolUse` ejecutable (`.claude/hooks/`) · Estado: Hecha

- [x] Crear `.claude/hooks/protect_vaaet_boundaries.py` en Python 3 estándar (cabecera SPDX `AGPL-3.0-only`, `+x`, sin dependencia de `jq`): leer `.tool_name` / `.tool_input` desde `stdin`, responder `exit 2` con explicación por `stderr` al bloquear y `exit 0` al permitir.
  - Cubrir excepciones y reglas complejas no expresables en `deny` estático: `.env` / `.env.*` (permitiendo `.env.example`), `vaaet-app/**` (permitiendo `vaaet-app/README.md`), mutaciones por `Bash` sobre migraciones publicadas (`0001`–`0006`), `settings.py`, staging de binarios ML, `secrets/`, `.dvc/config.local`, `*.pem`/`*.key`/`*.vaaet-view-plan.private.json`, `sudo` y `rm -rf`.
- [x] Registrar `hooks.PreToolUse` en `.claude/settings.json` con `"matcher": "Read|Edit|Write|MultiEdit|NotebookEdit|Bash"` y `"command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/protect_vaaet_boundaries.py"`.
- [x] Probar el script localmente con casos JSON sintéticos de Claude Code por `stdin` verificando códigos de salida (`0` vs `2`) y mensajes en `stderr`.

**Criterio de salida**: `protect_vaaet_boundaries.py` ejecutable, registrado en `.claude/settings.json` y validado con casos `exit 0` y `exit 2`.

### Fase 5 — CI, tests de repositorio, `CHANGELOG.md` y verificación integral · Estado: Hecha (pendiente validación manual en Claude Code)

- [x] Actualizar [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) agregando `".claude/**"` en `paths` de `push` y `pull_request`.
- [x] Actualizar [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py) con validaciones de `.claude/settings.json`, `.claude/rules/*.md`, `.claude/agents/*-reviewer.md`, `.claude/skills/pr-review-gate/SKILL.md` y casos unitarios `exit 0`/`exit 2` del hook.
- [x] Actualizar [`CONTRIBUTING.md`](../../../CONTRIBUTING.md), [`docs/index.md`](../../index.md) y [`CHANGELOG.md`](../../../CHANGELOG.md) bajo `## [Sin publicar]`.
- [x] Ejecutar `git diff --check`, verificador de enlaces Markdown internos, `py_compile` y suites de repositorio/licencias.
- [ ] Validación manual posterior en sesión de Claude Code: verificar `/permissions`, `/hooks`, `/agents` y `/memory`.

**Criterio de salida**: todas las validaciones automáticas en verde y checklist manual de Claude Code documentada.

---

## Pitfalls y notas de diseño

- En `.claude/settings.json`, **`deny` gana siempre**: no usar `Read(./.env.*)` ni `Edit(./vaaet-app/**)` en `deny` porque impedirían leer `.env.example` o editar `vaaet-app/README.md`; esas reglas con excepción se implementan en el hook `PreToolUse`.
- Para bloquear escritura de archivos en `settings.json`, la sintaxis vigente es `Edit(ruta)`; `Bash(...)` usa espacios (`Bash(git diff *)`), no la sintaxis heredada `Bash(cmd:*)`.
- En hooks de Claude Code, sólo `exit 2` bloquea la acción enviando `stderr` al modelo; `exit 1` deja pasar la acción.
- No `@`-importar documentos largos en `CLAUDE.md` ni en `.claude/rules/`, y no crear `.claude/worktrees/` manualmente (solo declararlo en `.gitignore`).
- Los subagentes revisores son de sólo lectura y **no** deben usar `isolation: worktree` porque auditan los cambios reales del árbol de trabajo.

## Notas de revisión

- Decisiones aprobadas antes de iniciar Fase 1:
  1. Omitir `.mcp.json` por ahora (sin servidores MCP compartidos activos; GitHub opera vía `gh` CLI).
  2. Asignación de modelos en `.claude/agents/`: `sonnet` para `architecture-domain-reviewer` y `persistence-hitl-reviewer`; `inherit` para `code-qa-reviewer`; `haiku` para `docs-sync-reviewer`.
  3. Sólo hook `PreToolUse` de protección de fronteras/secretos (sin `PostToolUse` de formato automático).
