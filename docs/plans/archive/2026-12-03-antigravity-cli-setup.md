# Plan: configuración profesional de Antigravity CLI (`agy`) y flujo de revisión con subagentes

Fecha: 2026-12-03 · Rama: `chore/antigravity-cli-setup` · Estado: En revisión (pendiente validación manual en agy)

## Objetivo

Configurar el repositorio VAAET para uso profesional con **Antigravity CLI (`agy`)**
mediante reglas modulares por componente, puente sin duplicación de `.codex/skills/`,
plantilla de permisos personales, 4 subagentes especializados de revisión de sólo
lectura, un skill orquestador manual (`/pr-review-gate`) y un hook `PreToolUse`
portable en Python para proteger secretos, migraciones publicadas y fronteras del
monorepo.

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

### Fase 1 — Base de repo, puente de skills y plantilla personal · Estado: Hecha

- [x] Endurecer [`.gitignore`](../../../.gitignore) agregando `.env.*`, `!.env.example` y `secrets/`.
- [x] Crear `GEMINI.md` en la raíz (~12–15 líneas) únicamente con directivas propias de Antigravity CLI (`/plan` antes de cambios de arquitectura/schema, `research` para exploración, delegación a subagentes revisores antes de PR), sin duplicar ni contradecir `AGENTS.md`.
- [x] Crear `.agents/skills.json` registrando `.codex/skills` en `entries` para reutilizar las 15 skills existentes sin duplicar archivos ni crear symlinks (preservando `.codex/skills/vaaet-notebook-orchestration/scripts/audit_notebooks.py` para CI).
- [x] Crear `docs/antigravity-settings.example.json` como plantilla recomendada para `~/.gemini/antigravity-cli/settings.json` (`enableTerminalSandbox: true`, `allow` para `ruff`/`pyright`/`pytest`/`git status|diff|log`, `ask` para `git push`/`pip install`/`alembic`/`dvc push`, `deny` para `.env`, `.env.*`, `.dvc/config.local`, `*.pem`, `vaaet-ml/data/private/`, `.git/`, `sudo`, `rm -rf`).
- [x] Referenciar `docs/antigravity-settings.example.json`, `/hooks` y `/agents` en una sección breve de [`CONTRIBUTING.md`](../../../CONTRIBUTING.md).

**Criterio de salida**: JSON válido en `.agents/skills.json` y `docs/antigravity-settings.example.json`; `GEMINI.md` <= 20 líneas y sin solapamiento con `AGENTS.md`.

### Fase 2 — Reglas modulares por alcance (`.agents/rules/`) · Estado: Hecha

Crear 5 reglas en `.agents/rules/` con frontmatter YAML válido (`trigger` en `snake_case`, `description` concisa y punteros `@docs/...` sin copiar documentos largos):

- [x] `.agents/rules/core-boundaries.md` (`trigger: glob`, `globs: "vaaet-core/**/*.py"`) — límites de `vaaet-core` (sin `vaaet_ml`, DB, DVC ni Drive), 19 `FEATURE_COLS`, bundle v3 *manifest-first*, Pipe-and-Filter síncrono, `VideoViewPlan` y `Accident` nunca automático.
- [x] `.agents/rules/persistence-and-migrations.md` (`trigger: glob`, `globs: "vaaet-persistence/**/*.py"`) — perfiles explícitos, `URL.create()`, redacción de secretos, Alembic única autoridad DDL sin editar `0001`–`0006`, fidelidad `float64` y comprobantes transaccionales.
- [x] `.agents/rules/ml-and-notebooks.md` (`trigger: glob`, `globs: "vaaet-ml/**/*.py, vaaet-ml/notebooks/**/*.ipynb"`) — notebooks orquestadores delgados, instalación en orden, evaluación *read-only*, separación `SEED_BOOTSTRAP`/`HITL_RETRAINING`, holdout congelado y `typed-csv-v1`.
- [x] `.agents/rules/app-boundary.md` (`trigger: glob`, `globs: "vaaet-app/**"`) — componente reservado sin código, API ni dependencias hasta aprobar alcance, contrato HTTP y vía AGPL-3.0 / Ultralytics Enterprise (`ADR-0022`).
- [x] `.agents/rules/contracts-and-docs-sync.md` (`trigger: model_decision`) — obligatorio al tocar contratos, `RN-xx`, schema o dependencias: exigir ADR nuevo en `docs/adr/`, plan en `docs/plans/` y actualización de `docs/` + `CHANGELOG.md`.

**Criterio de salida**: los 5 archivos `.md` directamente bajo `.agents/rules/`, con frontmatter válido y sin referencias rotas.

### Fase 3 — 4 subagentes de revisión de sólo lectura y skill `/pr-review-gate` · Estado: Hecha

Crear 4 subagentes especializados en `.agents/agents/` (`subagent: true`, `mainAgent: false`, `commandExecutionPolicy: sandbox`, `tools` estrictamente de sólo lectura — `read_file` y `run_command` únicamente, sin `write_file`/`edit_file`):

- [x] `.agents/agents/architecture-domain-reviewer.md` (`model: pro`) — audita fronteras del monorepo, `RN-01`..`RN-14`, 19 `FEATURE_COLS`, política `Accident`, Pipe-and-Filter síncrono, PRD y vía AGPL/Enterprise (`ADR-0022`).
- [x] `.agents/agents/persistence-hitl-reviewer.md` (`model: pro`) — audita `vaaet-db-v3`, migraciones Alembic, `ON DELETE RESTRICT`/`CASCADE` justificado, mínimo privilegio/roles (`docs/roles.md`), `float64`, comprobantes, redacción de secretos e integridad HITL (`ADR-0028`..`0036`).
- [x] `.agents/agents/code-qa-reviewer.md` (`model: inherit`) — audita convenciones (inglés en código, español rioplatense formal en docstrings/comentarios), Ruff `C901 <= 10`, Pyright strict, estrategia `docs/testing.md`, higiene de notebooks y ausencia de secretos/binarios ML.
- [x] `.agents/agents/docs-sync-reviewer.md` (`model: flash`) — audita sincronización código ↔ docs (`prd.md`, `roles.md`, `business-rules.md`, `sad.md`, `data-model.md`, `.env.example`, `CHANGELOG.md`, `AGENTS.md` < 150 l., ADRs y enlaces internos).
- [x] `.agents/skills/pr-review-gate/SKILL.md` — skill invocable sólo a pedido con `/pr-review-gate` que inspecciona `git diff main --name-only`, lanza en paralelo los subagentes aplicables y consolida hallazgos (`BLOQUEANTE` / `ADVERTENCIA` / `SUGERENCIA`) con veredicto final sin editar archivos.

**Criterio de salida**: los 4 subagentes carecen de herramientas de escritura y el skill declara explícitamente su invocación manual.

### Fase 4 — Guardrails duros con Hook `PreToolUse` · Estado: Hecha

- [x] Crear `.agents/hooks.json` ejecutando `./hooks/protect_vaaet_boundaries.py` en `PreToolUse` (`matcher: "*"`, `timeout: 10`).
- [x] Crear `.agents/hooks/protect_vaaet_boundaries.py` en Python 3 estándar (con cabecera SPDX `AGPL-3.0-only`, sin dependencia externa de `jq`):
  - **`deny`**: lectura/escritura/comando sobre `.env`, `.env.*` (permitiendo `.env.example`), `secrets/`, `.dvc/config.local`, `*.vaaet-view-plan.private.json`, `*.pem`, `*.key`; edición de migraciones Alembic ya publicadas (`20260804_0001`..`20260920_0006`); creación/edición dentro de `vaaet-app/` (salvo `vaaet-app/README.md`); staging/versionado de `.pt`, `.keras`, `.joblib`, `.h5`; `sudo` y `rm -rf`.
  - **`force_ask`**: `git push`, `git reset --hard`, comandos `alembic`, `dvc push`/`dvc remote` y edición de `vaaet-core/src/vaaet/settings.py`.
- [x] Probar el script localmente con casos JSON sintéticos por `stdin` cubriendo `allow`, `deny` y `force_ask`.

**Criterio de salida**: el hook responde JSON válido con `decision` en `allow` / `deny` / `force_ask` para todos los casos de prueba.

### Fase 5 — CI, tests de repositorio, `CHANGELOG.md` y verificación integral · Estado: Hecha (pendiente validación manual en agy)

- [x] Actualizar [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) agregando `.agents/**` y `GEMINI.md` en `paths` de `push` y `pull_request`.
- [x] Actualizar [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py) para validar: JSON válido en `.agents/hooks.json`, `.agents/skills.json` y `docs/antigravity-settings.example.json`; frontmatter `trigger` válido en `.agents/rules/*.md`; ausencia de `write_file`/`edit_file` en `.agents/agents/*-reviewer.md`; y casos unitarios del hook `protect_vaaet_boundaries.py`.
- [x] Actualizar [`docs/index.md`](../../index.md) y [`CHANGELOG.md`](../../../CHANGELOG.md) bajo `## [Sin publicar]`.
- [x] Ejecutar `git diff --check`, verificación de enlaces Markdown internos, compilación Python (`py_compile`) y tests de repositorio/licencias (`test_repository_structure.py`, `test_license_governance.py`).
- [ ] Validación manual posterior en terminal `agy`: verificar carga con `/agents`, `/hooks` y `/skills reload`.

**Criterio de salida**: todas las validaciones automáticas en verde, `git diff --check` limpio y lista de verificación manual en `agy` documentada.

---

## Pitfalls y notas de diseño

- Antigravity CLI **no lee `AGENTS.md` de subcarpetas** al iniciarse en la raíz; por eso las reglas específicas de `vaaet-core/`, `vaaet-persistence/` y `vaaet-ml/` se expresan en `.agents/rules/*.md` con `trigger: glob`.
- El `cwd` de ejecución de los hooks en `.agents/hooks.json` es la carpeta que contiene `hooks.json` (`.agents/`), por lo que el comando debe apuntar a `./hooks/protect_vaaet_boundaries.py`.
- El hook corre también con `read_file` y `run_command`: debe permitir `.env.example` y no bloquear comandos inocuos de lectura o inspección sobre archivos permitidos.
- En [`vaaet-ml/tests/repository/test_license_governance.py`](../../../vaaet-ml/tests/repository/test_license_governance.py), `protect_vaaet_boundaries.py` debe llevar cabecera SPDX `AGPL-3.0-only` si se ubica bajo un directorio auditado, y nunca debe agregarse la palabra `MIT` en `AGENTS.md`.

## Notas de revisión

- Plan creado en rama independiente `chore/antigravity-cli-setup` para no mezclar configuración de Antigravity CLI con el PR #38 de alineación documental.
