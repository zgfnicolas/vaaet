# Herramientas para la evolución del monorepo

Leé este archivo sólo cuando un disparador de la §8 de `SKILL.md` se cumpla o el usuario pida comparar herramientas. uv (§3) y pnpm (§1) ya están decididos por ADR-0044 §10; Turborepo y Nx siguen siendo evolución con ADR nuevo. Las versiones son orientativas: verificá la vigente al implementar.

## Contenido

1. Primera app TS (`vaaet-app/web`) sin orquestador
2. Contrato OpenAPI y cliente TS sin drift
3. Workspace uv (Python)
4. L1 — pnpm workspace + Turborepo
5. L2 — Nx
6. Cache remoto
7. Trampas conocidas

## 1. Primera app TS sin orquestador

- `vaaet-app/web/package.json` con `"private": true`, lockfile versionado y `packageManager` fijado; instalación en CI con `pnpm install --frozen-lockfile` (pnpm es el único gestor JS, ADR-0044).
- Node 26 LTS fijado en `vaaet-app/web/.nvmrc` y `engines`, no en la raíz mientras sea la única app TS.
- Job de CI propio con `working-directory: vaaet-app/web`: `lint`, `tsc --noEmit`, tests, `vite build`.
- Vocabulario de scripts alineado con Python para que el día de mañana un orquestador los lea sin renombrar: `lint`, `typecheck`, `test`, `test:e2e`, `build`, `contracts:generate`.

## 2. Contrato OpenAPI y cliente TS

```yaml
# extracto de job de CI (propuesta)
- name: Exportar OpenAPI desde Django Ninja
  run: uv run python -m vaaet_api.openapi_export
  working-directory: vaaet-app/api
- name: Generar cliente TS
  run: pnpm exec openapi-typescript ../../contracts/openapi/vaaet-api-v1.json -o src/shared/api/generated/vaaet-api-v1.d.ts
  working-directory: vaaet-app/web
- name: Sin drift
  run: git diff --exit-code contracts/openapi/ vaaet-app/web/src/shared/api/generated/
- name: Sin breaking changes no intencionales
  run: oasdiff breaking "origin/develop:contracts/openapi/vaaet-api-v1.json" contracts/openapi/vaaet-api-v1.json --fail-on ERR
```

El export debe ser determinista (orden de claves estable, sin timestamps) o el chequeo de drift dará falsos positivos. Los problemas RFC 9457 se modelan como esquema `application/problem+json` reutilizable.

## 3. Workspace uv

Sólo si la instalación por `pip -e` en orden se vuelve frágil (resoluciones distintas entre jobs, conflictos con TF/Ultralytics).

```toml
# pyproject.toml raíz virtual (sin [project])
[tool.uv.workspace]
members = ["vaaet-core", "vaaet-persistence", "vaaet-ml", "vaaet-app/api"]

[tool.uv.sources]
vaaet-core = { workspace = true }
vaaet-persistence = { workspace = true }
```

Consecuencias a evaluar en el ADR:
- **Una sola resolución** para todos los miembros: TensorFlow, Ultralytics y Django deben convivir en un único `uv.lock` para 3.10–3.13. Si no resuelve, workspaces separados.
- **`.venv` compartido**: un miembro puede importar lo que declara otro (dependencia fantasma). Exige deptry por miembro y tests de la imagen final con sólo sus dependencias.
- CI: `uv sync --locked --package <miembro>` por job para seguir probando fronteras.
- Imagen de `api`: `uv sync --frozen --no-dev --package <api> --no-editable` copiando sólo los manifiestos necesarios.

## 4. L1 — pnpm workspace + Turborepo

Disparador: ≥ 2 paquetes TS internos compartidos (p. ej. `ui` y `api-client`) o CI lento pese a filtros por ruta.

- `pnpm-workspace.yaml` con `catalog:` para versiones compartidas (React, TypeScript, zod).
- `turbo.json` con `inputs`, `outputs` y `env` declarados; tareas con efectos (`deploy`, `test:integration`, migraciones) con `"cache": false`.
- Proyectos Python se ven en Turbo sólo mediante un `package.json` envoltorio cuyas dependencias internas son espejo del `pyproject.toml`. Ese espejo es deuda: requiere un script que compare ambos y falle en CI. Si los espejos se multiplican, es señal de Nx o de dejar Python fuera de Turbo.
- `turbo boundaries` para tags (`type:app`, `type:ui`, `type:util`) en TS; Python sigue con import-linter.
- Affected: `TURBO_SCM_BASE=${{ github.event.pull_request.base.sha || github.event.before }}` con `fetch-depth: 0`, más corrida periódica con `--force`.

## 5. L2 — Nx

Disparador: varios equipos, polyglot gobernado, generators o CI distribuido.

- `project.json` por proyecto Python con targets `uv run …`, `tags` (`type:app`, `lang:python`, `scope:*`) e `implicitDependencies` si no se infieren.
- `@nx/enforce-module-boundaries` con `depConstraints` para TS; Python con import-linter.
- `nrwl/nx-set-shas` para la base correcta; `nx affected -t lint typecheck test build`; full run con `--skip-nx-cache`.

## 6. Cache remoto

Sólo con orquestador. Firmado (`remoteCache.signature` en Turbo), escritura únicamente desde CI de `develop`/`main`, PRs en sólo lectura (`local:rw,remote:r`), sin secretos en artefactos y con fallback si el cache cae. Nunca cachear deploy, migraciones, publish ni tests con PostgreSQL real.

## 7. Trampas conocidas

- Affected con `HEAD^1` o checkout superficial.
- Confiar sólo en affected sin corrida completa periódica.
- Variables de entorno que cambian el build sin declararse (Turbo 2 corre en modo estricto y no las pasa).
- Paquetes TS "JIT" (exports a `.ts`) consumidos por Node en runtime sin bundler.
- Dependencias de la raíz usadas implícitamente por una app.
- Dos apps Python con versiones incompatibles en el mismo workspace uv.
