---
name: cicd-github-actions
description: Diseñar, revisar y endurecer los workflows de GitHub Actions de VAAET (.github/workflows/ci.yml y release.yml, repo público, GitFlow adaptado con develop por defecto, release/* → main, tags inmutables v* y model/prod-*) — permissions mínimos por job, acciones fijadas por SHA, persist-credentials false, timeout-minutes y concurrency, el check requerido repository-quality y la trampa de los paths a nivel de workflow, migración a uv (T55) y job web con pnpm/Node 26 (T30/T38), gate de drift del contrato OpenAPI y del cliente TS, inyección de scripts y pull_request_target, Dependabot/Renovate para github-actions, build único de imágenes en el tag de demo hacia GHCR con etiquetas OCI y digests (T53), attestations y SBOM como propuesta, y el límite con ADR-0043: el deploy a AWS corre desde la CLI local con aws login, no desde Actions con OIDC. Indica qué no aplica (merge queue, environments de producción, canary, OIDC a AWS, DORA) y sus disparadores. Usala siempre que se cree o modifique un workflow, una acción, un check requerido, un ruleset, Dependabot, el publish de imágenes o el release, o se prepare T38, T53, T55, SPEC-11 o SPEC-13, aunque no se diga "CI".
---

# CI/CD con GitHub Actions en VAAET

Guía operativa para agentes, derivada de SKL-DEVOPS-CICD-001 v2.0 y adaptada al repo. No reemplaza a [`CONTRIBUTING.md`](../../../CONTRIBUTING.md) (flujo de ramas), [ADR-0043](../../../docs/adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md), [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §10, [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) §8, [ADR-0022](../../../docs/adr/0022-agpl-public-demo-path.md) ni a `SPEC-11` (#56), `SPEC-13` (#109), `SPEC-14`, `T38` (#95), `T53` (#114) y `T55` (#121): ante conflicto, mandan ellos.

Prioridades: integridad de la cadena de suministro → mínimo privilegio → trazabilidad → recuperabilidad → feedback rápido → costo.

Skills hermanas: `python-project-configuration` (uv en CI), `js-project-configuration` (pnpm/Node en CI, bots), `docker-production-containers` (imágenes, digests), `aws-demo-cloudformation-boto3` (deploy de la demo), `api-engineering-python-ts` (gate de drift del contrato), `production-readiness-audit`.

## 0. Estado actual (verificado el 2026-12-08; re-verificá antes de asumir)

| Aspecto | Estado |
|---|---|
| Repo | Público; rama por defecto `develop` |
| Rulesets | `protect-develop` y `protect-main`: PR, sin force push ni borrado, check requerido **`repository-quality`**; `protect-immutable-tags`: sin update ni borrado de tags |
| Token por defecto | `read`; Actions no puede aprobar PRs |
| `ci.yml` | `push` y `pull_request` a `main`/`develop` con **`paths` a nivel de workflow**; jobs por componente, `postgres-integration`, `dvc-check`, `docs-links`; acciones por tag (`@v4`, `@v5`); sin `permissions`, `timeout-minutes` ni `concurrency`; instala con `pip` (hasta `T55`) |
| `release.yml` | Tag `vX.Y.Z` → valida que esté en `main` y el `CHANGELOG.md`, publica el Release; `permissions: contents: write` a nivel de workflow; hook de deploy pendiente de `SPEC-11` |
| Bots | Dependabot sólo para alertas y security updates (activado 2026-12-08); sin `dependabot.yml` ni Renovate para actualizaciones de versión |
| Deploy | No existe. La demo AWS se despliega desde la CLI local (`aws login` con MFA, ADR-0043), no desde Actions |

Cambiar workflows es infraestructura compartida: proponé el diff y esperá confirmación antes de tocar `.github/`. Rulesets y configuración del repo se cambian en GitHub (no en Git): describí el cambio, no lo ejecutes con `gh api` sin autorización explícita.

## 1. Reglas duras

- `permissions: {}` a nivel de workflow; cada job pide sólo lo que usa (`contents: read` casi siempre; `contents: write` sólo en el job que publica el Release; `packages: write` sólo en el job que publica imágenes).
- Acciones de terceros **fijadas por SHA completo** con comentario de versión, y un bot que las actualice. Las acciones oficiales (`actions/*`) también, por consistencia.
- `actions/checkout` con `persist-credentials: false` salvo en el job que necesite empujar (hoy ninguno).
- `timeout-minutes` en todos los jobs; `concurrency` con `cancel-in-progress` sólo en PRs.
- Nada de `${{ github.event.* }}` (títulos, ramas, mensajes, inputs) dentro de `run:`; pasalo por `env:`.
- Código de PRs de forks nunca corre con secretos ni token de escritura: sin `pull_request_target` con checkout del PR, sin `workflow_run` que ejecute artefactos de PRs.
- CI no tiene secretos hoy y no debe necesitarlos: sin remoto DVC, sin credenciales de AWS, R2 o PostgreSQL real, sin binarios ML (`AGENTS.md`).
- Instalación determinista: `uv sync --locked` (desde `T55`) y `pnpm install --frozen-lockfile` (desde `T30`), con runtime fijado (`.python-version`, `.nvmrc`).
- No se debilita ni se saltea un check para que un PR pase; un test flaky se reporta con issue, no se reintenta en silencio.

## 2. La trampa del check requerido y los `paths`

El ruleset exige `repository-quality`, y `ci.yml` filtra por `paths` **a nivel de workflow**. Un PR que sólo toca archivos fuera de la lista (`pyproject.toml` raíz, `uv.lock`, `.python-version`, `pyrightconfig.json`, `.nvmrc`, `.github/dependabot.yml`, `infra/**`) **no dispara el workflow** y el check queda pendiente: el PR no se puede integrar. Los PR de `T55` y `T30` caen justo en ese caso.

Arreglo recomendado (propuesta para `T38`/`T55`):

1. Quitar `paths` del disparador; filtrar por job (`dorny/paths-filter` por SHA, o comparación con `git diff` en un job `changes`).
2. Un job agregador `ci-ok` con `if: always()` que falla si algún `needs` no terminó en `success` o `skipped`, y requerir **sólo** `ci-ok` en los rulesets.

```yaml
  ci-ok:
    if: always()
    needs: [changes, repository-quality, core, persistence, ml, workspace-integration, package-smoke, typing, docs-links, postgres-integration, dvc-check]
    runs-on: ubuntu-24.04
    timeout-minutes: 2
    permissions: {}
    steps:
      - env:
          RESULTS: ${{ join(needs.*.result, ' ') }}
        run: |
          for r in $RESULTS; do
            case "$r" in success|skipped) ;; *) echo "falló: $r"; exit 1 ;; esac
          done
```

Mientras no se cambie, agregá a la lista de `paths` todo archivo nuevo que afecte el build o la configuración.

## 3. Forma de referencia de `ci.yml` (tras `T55` y `T30`)

```yaml
name: CI
on:
  pull_request:
    branches: [main, develop]
  push:
    branches: [main, develop]

permissions: {}

concurrency:
  group: ci-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  core:
    needs: changes
    if: needs.changes.outputs.python == 'true'
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
    strategy:
      fail-fast: false
      matrix:
        python: ["3.10", "3.11", "3.12", "3.13"]     # 3.12–3.13 desde T62 (#147, ADR-0050) (requires-python del workspace)
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@<sha> # vX.Y.Z
        with:
          enable-cache: true                         # clave derivada de uv.lock
      - run: uv sync --locked --package vaaet-core --extra vision --extra inference --python ${{ matrix.python }}
      - working-directory: vaaet-core
        run: |
          uv run ruff check src tests
          uv run lint-imports
          uv run pyright --project ../pyrightconfig.json
          uv run pytest tests --tb=short

  web:
    needs: changes
    if: needs.changes.outputs.web == 'true'
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
    defaults:
      run:
        working-directory: vaaet-app/web
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        with:
          persist-credentials: false
      - uses: pnpm/action-setup@<sha> # vX.Y.Z   (lee packageManager)
      - uses: actions/setup-node@<sha> # vX.Y.Z
        with:
          node-version-file: vaaet-app/web/.nvmrc
          cache: pnpm
          cache-dependency-path: vaaet-app/web/pnpm-lock.yaml
      - run: pnpm install --frozen-lockfile
      - run: pnpm lint && pnpm typecheck && pnpm test && pnpm build

  contract-drift:          # desde T20/T31: el contrato y el cliente generados no difieren de lo versionado
    needs: changes
    if: needs.changes.outputs.api == 'true' || needs.changes.outputs.web == 'true'
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@<sha> # vX.Y.Z
        with:
          persist-credentials: false
      # … setup uv y pnpm como arriba …
      - run: uv run python -m vaaet_api.openapi_export
      - run: pnpm --dir vaaet-app/web gen:api
      - run: git diff --exit-code -- contracts/openapi vaaet-app/web/src/shared/api/generated
```

- Los comandos de validación por componente son los de `AGENTS.md`; esta forma sólo cambia cómo se instalan.
- `postgres-integration` usa el servicio `postgres:17` de Actions (patrón actual); mantenelo.
- E2E de Playwright con la pila completa: job propio, con `timeout-minutes` generoso y sin bloquear cada PR si supera el presupuesto (decisión de `T38`).

## 4. Seguridad de los workflows

- **Inyección**: `run: echo "${{ github.event.pull_request.title }}"` ejecuta lo que traiga el título. Siempre por `env:`.
- **`pull_request_target`**: no lo uses. Si algún día hace falta (labels automáticos), sin checkout ni ejecución de código del PR.
- **Pinning**: el SHA protege contra un tag movido (caso `tj-actions/changed-files`, 2025), no contra una acción que descarga algo sin fijar (`curl | bash`, `:latest`). Revisá una acción nueva antes de sumarla; preferí oficiales o verificadas.
- **Política del repo (propuesta)**: "Allow GitHub + verified + allowlist" y "Require actions to be pinned to a full-length commit SHA"; aprobación requerida para workflows de contribuidores externos (repo público).
- **Caché**: claves derivadas de lockfiles; nunca secretos en caché; el job que publica imágenes no restaura cachés escritas desde PRs.
- **Runners**: sólo GitHub-hosted. Self-hosted en un repo público está prohibido.
- **Lint de workflows** (propuesta, dependencias de CI a aprobar): `actionlint` y `zizmor` en un job `workflows-lint`.

## 5. Bot de dependencias (propuesta)

```yaml
# .github/dependabot.yml — forma orientativa
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule: { interval: weekly }
    cooldown: { default-days: 7 }
    groups: { actions: { patterns: ["*"] } }
  # uv y pnpm (npm con directory: /vaaet-app/web): ver python-project-configuration §4 y js-project-configuration §4
```

Un solo bot para Actions, Python y JS; elegí Dependabot o Renovate una vez, en el ticket que lo agregue.

## 6. Release y publicación de imágenes

**Release de código** (`release.yml`, ya existe): bajar `contents: write` del workflow al job que publica, agregar `permissions: {}` arriba, `timeout-minutes` y `persist-credentials: false`. El flujo `release/* → main → tag vX.Y.Z → main → develop` de `CONTRIBUTING.md` se mantiene; esta skill **no** propone trunk-based ni merge queue.

**Imágenes de demo (`T53`)**:

- Disparador: el tag público de demo (el nombre exacto lo fija `T53`/ADR-0043). En PRs, el workflow construye sin publicar.
- Build **una vez** por tag; las imágenes se referencian **por digest** (`docker-production-containers`). El tag `vX.Y.Z` en la imagen es para humanos; la identidad es el digest.
- Etiquetas OCI `org.opencontainers.image.source`, `.revision` y `.licenses=AGPL-3.0-only`. Sin pesos YOLO ni bundles dentro de la imagen.
- Los digests publicados se registran como artefacto o en el Release para que `deploy` de `T51` los consuma.
- Permisos del job: `contents: read`, `packages: write`; si se suman attestations, `id-token: write` y `attestations: write` sólo en ese job.
- **Propuestas** (a decidir en `T53`, son gratuitas en repos públicos): `provenance: mode=max` y `sbom: true` en `docker/build-push-action`, `actions/attest-build-provenance`, y escaneo de vulnerabilidades bloqueante con excepciones versionadas con dueño y vencimiento. `deploy` local verificaría con `gh attestation verify oci://…@sha256:… --repo <owner>/vaaet`.
- El gate AGPL (`T40`) y la existencia del tag público inmutable se verifican en `deploy` (ADR-0043, `RN-14`); el workflow de imágenes no lo reemplaza.

**Modelos**: los tags `model/prod-*` son inmutables y los consume `model-init` con `dvc get`; ningún workflow publica ni mueve tags de modelo.

## 7. Deploy, rollback y migraciones

- **Deploy**: hoy es local (`aws login` + boto3/CloudFormation, ADR-0043), sin credenciales de AWS en GitHub. Mover el deploy a Actions con OIDC (rol por environment, `sub` atado a `environment:demo`, nunca `repo:…:*`) exige **ADR nuevo**.
- **Rollback de la app**: volver a desplegar los digests anteriores (mismo camino que el deploy). **Rollback del modelo**: cambiar `VAAET_MODEL_REVISION` a otro `model/prod-*` y reiniciar (ADR-0044 §6).
- **Migraciones**: `db-migrate` antes de levantar `api`/`worker`; nunca en el arranque de la API; expand → contract en releases distintos (`postgresql-engineering`).
- La verificación post-deploy (health, versión expuesta = tag, `/api/v1/meta/compliance`) es parte de `T51`, no de CI.

## 8. Lo que no aplica hoy

| Patrón | Por qué no | Disparador |
|---|---|---|
| Trunk-based, merge queue | GitFlow adaptado decidido; un desarrollador, poco tráfico de PRs | Varios contribuidores con PRs concurrentes |
| Environments protegidos, reviewers de producción | No hay deploy desde Actions | Deploy desde Actions (ADR) |
| OIDC a AWS | ADR-0043: `aws login` local | Ídem |
| Canary, blue-green, feature flags | Demo temporal de una instancia | Producción real |
| Métricas DORA | Proyecto académico de un desarrollador | Equipo y producción |
| CodeQL/Semgrep, gitleaks, OSV-Scanner | No adoptados (son gratis en repos públicos) | Proponer en el ticket de endurecimiento, con aprobación |

## 9. Antipatrones

Workflow sin `permissions` · `contents: write` a nivel de workflow · acciones por tag o rama · `persist-credentials` por defecto · `${{ github.event.* }}` en `run:` · `pull_request_target` con checkout del PR · `paths` a nivel de workflow con check requerido · requerir varios checks que pueden no correr · sin `timeout-minutes` · cancelar un release en curso · `pip install` sin lock después de `T55` · `pnpm install` sin `--frozen-lockfile` · secretos o binarios ML en CI · reconstruir la imagen por entorno o usar `latest` · publicar imágenes desde PRs · credenciales de AWS en GitHub sin ADR · tests flaky reintentados en silencio · cambiar rulesets por API sin autorización.

## 10. Definition of Done de un cambio de workflow

- `permissions: {}` + permisos por job; SHA pinning; `persist-credentials: false`; `timeout-minutes`; `concurrency`.
- Sin interpolación insegura; sin `pull_request_target`.
- El check requerido corre en todo PR (o `paths` actualizado mientras no exista `ci-ok`).
- Instalación con lockfile; mismos comandos de validación que `AGENTS.md`.
- `CHANGELOG.md` actualizado; `CONTRIBUTING.md` si cambia el flujo.
- Probado en un PR real (enlace al run), no sólo con `actionlint` local; lo que no se probó se dice.
