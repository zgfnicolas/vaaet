---
name: pr-review-gate
description: Orquesta en paralelo los cuatro subagentes revisores de sólo lectura antes de abrir un PR o cerrar una fase. Usar únicamente mediante /pr-review-gate.
disable-model-invocation: true
allowed-tools: Bash(git status) Bash(git status *) Bash(git diff *) Bash(git log *) Read Grep Glob
---

# Gate de revisión pre-PR (`/pr-review-gate`)

Este skill se ejecuta **únicamente por invocación manual (`/pr-review-gate`)** en la sesión principal de Claude Code (sin aislar en un subagente único, porque coordina subagentes especializados) y opera en **modo estrictamente de sólo lectura**: no creás, editás ni eliminás archivos, ni ejecutás `git commit` o `git push`.

Argumento opcional recibido: `$ARGUMENTS`

## Paso 1 — Determinar el alcance real del cambio

Ejecutá en terminal (sólo lectura):

```bash
git status --short
git diff --name-only main...HEAD
git diff --name-only
```

Combiná los archivos modificados respecto de `main` y cualquier cambio local pendiente. Si no hay cambios para auditar, informalo y detente.

## Paso 2 — Seleccionar subagentes de `.claude/agents/`

Elegí qué subagentes lanzar en paralelo desde la sesión principal según las rutas afectadas (o los cuatro si el usuario pide una auditoría integral):

| Rutas o temas en el diff | Subagente |
|---|---|
| `vaaet-core/**`, `vaaet-app/**`, `AGENTS.md`, `CLAUDE.md`, reglas `RN-xx`, `bundle v3`, pipelines o licencias | `architecture-domain-reviewer` |
| `vaaet-persistence/**`, migraciones Alembic, SQL, roles, secretos o flujos HITL/datasets en `vaaet-ml/**` | `persistence-hitl-reviewer` |
| Cualquier archivo `.py`, `.ipynb`, tests, `pyproject.toml`, `pyrightconfig.json` o workflows CI | `code-qa-reviewer` |
| `docs/**`, `*.md`, `.env.example`, `CHANGELOG.md`, ADRs, `.claude/**` o cambios de contratos/esquema/dependencias | `docs-sync-reviewer` |

## Paso 3 — Delegar en paralelo con alcance concreto

Lanzá en paralelo los subagentes seleccionados pasándoles la lista exacta de archivos modificados pertinentes a su especialidad, el rango de diff aplicable y la exigencia de reportar únicamente evidencia observada (`archivo:línea` y regla o documento infringido).

## Paso 4 — Consolidar hallazgos y emitir veredicto

Unificá los reportes eliminando duplicados y agrupando por severidad:
- **`BLOQUEANTE`**: impide aprobar o abrir PR hasta corregirse.
- **`ADVERTENCIA`**: riesgo o deuda técnica a resolver o justificar explícitamente.
- **`SUGERENCIA`**: mejora opcional sin impacto contractual.

Incluí siempre al final:
- **Veredicto**: `BLOQUEADO` (si existe al menos un `BLOQUEANTE`), `APROBADO CON ADVERTENCIAS` o `APROBADO`.
- **Resumen por revisor**: resultado devuelto por cada subagente ejecutado.

## Paso 5 — Transparencia de verificaciones no ejecutables localmente

Indicá explícitamente qué chequeos no pudieron ejecutarse en el entorno actual (Colab, GPU, Google Drive, TLS PostgreSQL o herramientas ausentes como `ruff`, `pyright` y `pytest`), sin reportarlos nunca como pasados.
