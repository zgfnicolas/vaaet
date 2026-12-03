---
name: pr-review-gate
description: >-
  Orquesta en paralelo los subagentes revisores de sólo lectura antes de abrir un PR o cerrar una fase.
  Invocar únicamente a pedido explícito del usuario (/pr-review-gate en Antigravity CLI o $pr-review-gate en OpenAI Codex);
  no activar automáticamente en tareas ordinarias de desarrollo.
---

# Gate de revisión pre-PR (`/pr-review-gate` / `$pr-review-gate`)

Este skill es de **invocación manual explícita** (Antigravity CLI: `/pr-review-gate`; OpenAI Codex: `$pr-review-gate`, respaldado por `agents/openai.yaml`) y opera en **modo estrictamente de sólo lectura**: no creás, editás ni eliminás archivos, y no ejecutás `git commit` ni `git push`.

## Paso 1 — Determinar el alcance real del cambio

Ejecutá en terminal (sólo lectura):

```bash
git status --short
git diff --name-only main...HEAD
git diff --name-only
```

Si la rama aún no diverge de `main` o hay trabajo local sin commitear, combiná la lista de archivos modificados y sin seguimiento relevantes para definir el alcance exacto. Si no hay cambios para auditar, informalo y detente.

## Paso 2 — Seleccionar subagentes aplicables

Elegí qué subagentes lanzar en paralelo (en Antigravity CLI vía `invoke_subagent`; en OpenAI Codex delegando en los subagentes TOML de `.codex/agents/`) según las rutas afectadas (si el usuario pide una revisión integral, lanzá los cuatro):

| Rutas o temas en el diff | Antigravity (`.agents/agents/`) | Codex (`.codex/agents/`) |
|---|---|---|
| `vaaet-core/**`, `vaaet-app/**`, `AGENTS.md`, reglas `RN-xx`, `bundle v3`, pipelines o licencias | `architecture-domain-reviewer` | `architecture_domain_reviewer` |
| `vaaet-persistence/**`, migraciones Alembic, SQL, roles, secretos o flujos HITL/datasets en `vaaet-ml/**` | `persistence-hitl-reviewer` | `persistence_hitl_reviewer` |
| Cualquier archivo `.py`, `.ipynb`, tests, `pyproject.toml`, `pyrightconfig.json` o workflows CI | `code-qa-reviewer` | `code_qa_reviewer` |
| `docs/**`, `*.md`, `.env.example`, `CHANGELOG.md`, ADRs, `.agents/**`, `.codex/**` o cambios de contratos/esquema | `docs-sync-reviewer` | `docs_sync_reviewer` |

## Paso 3 — Delegar en paralelo con alcance concreto

Lanzá en un mismo turno los subagentes seleccionados pasándoles:
- La lista exacta de archivos modificados pertinentes a su especialidad.
- El comando de diff aplicable (`git diff main...HEAD -- <rutas>` y/o `git diff -- <rutas>`).
- La exigencia de citar únicamente evidencia observada (`archivo:línea`, símbolo o regla infringida) y no proponer ni aplicar ediciones.

## Paso 4 — Consolidar hallazgos y emitir veredicto

Unificá los reportes de todos los subagentes eliminando duplicados y agrupando por severidad:
- **`BLOQUEANTE`**: impide aprobar o abrir PR hasta corregirse.
- **`ADVERTENCIA`**: riesgo o deuda técnica a resolver o justificar explícitamente.
- **`SUGERENCIA`**: mejora opcional sin impacto contractual.

Incluí siempre un bloque final con:
- **Veredicto**: `BLOQUEADO` (si existe al menos 1 `BLOQUEANTE`), `APROBADO CON ADVERTENCIAS` (sin bloqueantes, con advertencias) o `APROBADO`.
- **Resumen por revisor**: estado devuelto por cada subagente ejecutado.

## Paso 5 — Transparencia de verificaciones no ejecutables localmente

Indicá explícitamente qué validaciones no pudieron ejecutarse en el entorno actual (por ejemplo, Colab, GPU, Google Drive, TLS PostgreSQL o herramientas ausentes como `pytest`/`ruff`/`pyright`), sin reportarlas nunca como pasadas.
