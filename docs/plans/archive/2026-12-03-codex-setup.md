# Plan: configuración profesional de OpenAI Codex y unificación Agent Skills

Fecha: 2026-12-03 · Rama: `chore/codex-setup` · Estado: En revisión (pendiente validación manual en Codex)

## Objetivo

Configurar el repositorio VAAET para operar al unísono con **Antigravity CLI (`agy`)**, **Claude Code (`claude`)** y **OpenAI Codex (`codex`)** manteniendo a [`AGENTS.md`](../../../AGENTS.md) como fuente común sin duplicación, migrando las 15 skills de dominio hacia el estándar abierto `.agents/skills/`, incorporando reglas `prefix_rule` en `.codex/rules/default.rules`, cuatro subagentes revisores de sólo lectura en `.codex/agents/*.toml` y un hook `PreToolUse` ejecutable en `.codex/hooks/`.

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

### Fase 1 — Base obligatoria de OpenAI Codex · Estado: Hecha

- [x] Agregar exclusiones locales de Codex en `.gitignore` (`AGENTS.override.md` y `.codex-log/`).
- [x] Crear `.codex/config.toml` con `model_reasoning_effort = "medium"`, `approval_policy = "on-request"`, `sandbox_mode = "workspace-write"`, perfil `dev` (`default_permissions = "dev"`) y límites `[agents]` (`max_threads = 4`, `max_depth = 1`), sin fijar ID de modelo ni `[mcp_servers.*]`.

**Criterio de salida**: `.codex/config.toml` válido y tests de repositorio/licencias en verde.

### Fase 2 — Reglas de ejecución (`.codex/rules/default.rules`) y unificación en `.agents/skills/` · Estado: Hecha

- [x] Migrar las 15 skills `vaaet-*` desde `.codex/skills/` hacia `.agents/skills/` y eliminar el puente redundante `.agents/skills.json`.
- [x] Actualizar referencias activas al auditor y ruta de skills en `AGENTS.md`, `CONTRIBUTING.md`, [`docs/testing.md`](../../testing.md), [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml), `vaaet-ml/tests/repository/test_notebook_audit.py`, `vaaet-ml/tests/repository/test_notebook_parity.py`, [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py), `.agents/skills/vaaet-context-engineering/SKILL.md` y `.agents/skills/vaaet-notebook-orchestration/SKILL.md`.
- [x] Agregar `.agents/skills/pr-review-gate/agents/openai.yaml` (`policy.allow_implicit_invocation: false`) y actualizar [`SKILL.md`](../../../.agents/skills/pr-review-gate/SKILL.md) para documentar también la invocación manual `$pr-review-gate` y los nombres TOML en `.codex/agents/`.
- [x] Crear `.codex/rules/default.rules` con `prefix_rule` (`allow` / `prompt` / `forbidden`) y casos `match` / `not_match`.

**Criterio de salida**: auditor de notebooks ejecutable en `.agents/skills/vaaet-notebook-orchestration/scripts/audit_notebooks.py`, cero referencias activas rotas a `.codex/skills/` y reglas `.rules` consistentes.

### Fase 3 — 4 subagentes revisores TOML (`.codex/agents/`) · Estado: Hecha

- [x] `.codex/agents/architecture_domain_reviewer.toml` (`sandbox_mode = "read-only"`, `model_reasoning_effort = "high"`).
- [x] `.codex/agents/persistence_hitl_reviewer.toml` (`sandbox_mode = "read-only"`, `model_reasoning_effort = "high"`).
- [x] `.codex/agents/code_qa_reviewer.toml` (`sandbox_mode = "read-only"`, `model_reasoning_effort = "medium"`).
- [x] `.codex/agents/docs_sync_reviewer.toml` (`sandbox_mode = "read-only"`, `model_reasoning_effort = "low"`).

**Criterio de salida**: los 4 archivos `.toml` son válidos, carecen de clave `model` rígida y declaran `sandbox_mode = "read-only"`.

### Fase 4 — Hook `PreToolUse` en `.codex/hooks.json` y `.codex/hooks/` · Estado: Hecha

- [x] Crear `.codex/hooks/protect_vaaet_boundaries.py` en Python 3 estándar (`+x`, cabecera SPDX `AGPL-3.0-only`, sin dependencia de `jq`) cubriendo protección de secretos (`.env`, `.env.*` permitiendo `.env.example`, `secrets/`, `.dvc/config.local`, `vaaet-ml/data/private/`, `*.pem`, `*.key`, `*.vaaet-view-plan.private.json`), migraciones `0001`–`0006`, `vaaet-app/` (permitiendo `vaaet-app/README.md`), staging de binarios ML, mutaciones por shell sobre `settings.py`, `sudo` y `rm -rf`.
- [x] Crear `.codex/hooks.json` registrando `PreToolUse` hacia `.codex/hooks/protect_vaaet_boundaries.py`.
- [x] Probar el script localmente con casos JSON sintéticos por `stdin`.

**Criterio de salida**: `.codex/hooks.json` válido, script ejecutable y batería sintética en verde.

### Fase 5 — CI, tests multi-agente y documentación · Estado: Hecha (pendiente validación manual en Codex)

- [x] Actualizar [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) reemplazando `.codex/skills/**` por `.codex/**` y `.agents/**` + `".agents/skills/vaaet-notebook-orchestration/scripts/audit_notebooks.py"`.
- [x] Actualizar [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py) con validaciones de Codex compatibilizadas con Python 3.10–3.13 (sin exigir `tomllib` en Python 3.10) manteniendo íntegras las regresiones de Antigravity y Claude Code.
- [x] Actualizar [`CONTRIBUTING.md`](../../../CONTRIBUTING.md), [`docs/index.md`](../../index.md) y [`CHANGELOG.md`](../../../CHANGELOG.md) bajo `## [Sin publicar]`.
- [x] Ejecutar `git diff --check`, verificador de enlaces Markdown internos, `py_compile`, `audit_notebooks.py` y tests de repositorio/licencias.
- [ ] Validación manual posterior en OpenAI Codex: confiar en el workspace (*trusted*), correr `/permissions`, `/mcp` (si aplica) y `$pr-review-gate`.

**Criterio de salida**: validaciones automáticas en verde para los 3 agentes (Antigravity, Claude Code y Codex) y checklist manual documentada.

---

## Pitfalls y notas de diseño

- La matriz de CI (`ci.yml`) corre Python `3.10`–`3.13`; `tomllib` entró recién en Python 3.11, por lo que las pruebas de `test_repository_structure.py` deben parsear TOML con soporte fallback en 3.10.
- Todos los archivos en `.codex/agents/` usan formato **TOML** puro con `sandbox_mode = "read-only"` y sin clave `model` fija.
- El historial de planes anteriores (`2026-12-03-documentation-alignment.md`, `2026-12-03-antigravity-cli-setup.md`) documenta `.codex/skills/` como estado histórico al momento de esas fases y no se altera.

## Notas de revisión

- Decisiones aprobadas antes de iniciar Fase 1:
  1. Migrar las 15 skills `vaaet-*` a `.agents/skills/` y eliminar `.agents/skills.json` actualizando referencias activas.
  2. No fijar `model` en `.codex/config.toml` ni `.codex/agents/*.toml` (solo `model_reasoning_effort`).
  3. Omitir `[mcp_servers.*]` en `.codex/config.toml` por ahora.
