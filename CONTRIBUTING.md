# Cómo contribuir — Monorepo VAAET

Antes de editar código o notebooks, leé [`AGENTS.md`](AGENTS.md), el [PRD](docs/prd.md), las [reglas de negocio](docs/business-rules.md) y el [ADR aplicable](docs/adr/README.md).

## Entorno de desarrollo

Requisitos: Python 3.10–3.13 y PostgreSQL 17 (opcional, sólo para pruebas marcadas `postgres`).

> **Toolchain decidida** ([ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md) §10): **uv** reemplaza a `pip` y `venv` en todo lo Python (workspace en la raíz, `uv.lock` único, `uv sync --locked` y `uv run …`), y **pnpm** sobre **Node 26 LTS** es el único gestor para JavaScript/TypeScript (`pnpm install --frozen-lockfile`; no se usan npm ni yarn). La migración se implementa en `T55` (`SPEC-14`); hasta entonces rigen los pasos `pip` siguientes.

1. Crear entorno virtual e instalar los tres componentes en orden (no existe paquete instalable en la raíz; vigente hasta `T55`):
   ```bash
   python -m venv .venv && source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -e "./vaaet-core[vision,inference,dev]"
   python -m pip install -e "./vaaet-persistence[admin,dev]"
   python -m pip install -e "./vaaet-ml[training,evaluation,visualization,database,dev]"
   python -m pip check
   ```
2. Para configurar PostgreSQL local, copiar `.env.example` a `.env` (fuera de Git) y completar los perfiles requeridos. Nunca usar credenciales reales ni secretos en notebooks.
3. No crear repositorios Git o remotos DVC anidados ni agregar código a `vaaet-app/` sin alcance y contrato HTTP aprobados.

## Flujo de trabajo entre ramas (GitFlow adaptado)

La rama por defecto del repositorio es **`develop`**. Tanto `main` como `develop` están protegidas por **GitHub Rulesets** (prohibido el push directo, *force-push* y borrado; todo cambio entra por Pull Request con CI en verde).

1. **Tickets de desarrollo (`ticket → develop`)**:
   - Creá una rama desde `develop` por cada ticket: `<tipo>/<ticket>-<descripcion>` en minúsculas y ASCII, con `<tipo>` entre `feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `ci`, `build` y `chore` (por ejemplo `feat/t31-appshell-login` o `chore/descripcion` si no hay ticket).
   - Usá **Conventional Commits** en español rioplatense formal (`feat(core): ...`, `fix(persistence): ...`, `docs: ...`, `chore(config): ...`).
   - Abrí un PR hacia **`develop`** completando el [template de PR](.github/pull_request_template.md) e integralo con **Squash and merge** (un ticket = un commit atómico en `develop`).
2. **Publicación a producción (`release/* → main → tag`)**:
   - Cuando `develop` acumule los cambios listos para una versión, creá una rama `release/vX.Y.Z` desde `develop` para cerrar la sección `## [X.Y.Z]` en [`CHANGELOG.md`](CHANGELOG.md) y ajustar versiones si corresponde.
   - Abrí un PR desde `release/vX.Y.Z` hacia **`main`** e integralo con **Create a merge commit** (conserva el ancestro común y evita conflictos falsos al sincronizar).
   - Creá el tag inmutable `git tag -a vX.Y.Z -m "Release vX.Y.Z"` sobre `main` y subilo: el workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) verifica que el tag pertenezca a `main`, valida `CHANGELOG.md` y publica el GitHub Release.
3. **Sincronización post-release (`main → develop`)**:
   - Abrí un PR desde `main` hacia `develop` e integralo con **Create a merge commit** para devolver el `CHANGELOG.md` cerrado y el historial de release a `develop`.
   - Si ese PR tiene conflictos (por ejemplo, entradas nuevas en `## [Sin publicar]`), no los resuelvas sobre `main`, que está protegida: creá `sync/vX.Y.Z-main-to-develop` desde `main`, mergeá `origin/develop` en ella, resolvé conservando la sección `## [X.Y.Z]` y abrí el PR a `develop` con **Create a merge commit**.
4. **Hotfixes urgentes (`hotfix/* → main + develop`)**:
   - Creá `hotfix/vX.Y.Z` desde `main`, integrala en `main` con **Merge commit** (+ tag `vX.Y.Z`) y luego sincronizá hacia `develop` con **Merge commit**.
5. **Protección de tags**: los tags `v*` (releases) y `model/prod-*` (modelos productivos) son inmutables por Ruleset (sin borrado ni sobrescritura).
6. Todos los jobs aplicables de GitHub Actions deben pasar en verde antes de fusionar.

## Estándares de código y documentación interna

- **Idioma**: identificadores, nombres de archivos y código en inglés; comentarios y docstrings propios en español rioplatense formal (forma declarativa en contratos y voseo formal en instrucciones operativas). Documentar sólo contratos, invariantes, efectos laterales y decisiones no evidentes.
- **Estilo y tipado**: Ruff (`C901` max-complexity 10, reglas `N` y `A`) y Pyright en modo estricto desde [`pyrightconfig.json`](pyrightconfig.json).
- **Límites**: `vaaet-core` nunca importa `vaaet_ml`, PostgreSQL, DVC, Drive ni notebooks; `vaaet-persistence` depende sólo del core base; los notebooks sólo orquestan módulos testeados.
- **Activos prohibidos en Git**: videos `.mp4`, calibraciones privadas, `.env`, credenciales y binarios `.pt`, `.keras`, `.joblib` o `.h5`.

## Tests y validación

Ejecutar en el componente afectado antes de cerrar cualquier tarea:

```bash
# vaaet-core/
ruff check src tests
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short
python -m compileall -q src tests

# vaaet-persistence/
ruff check src tests
pyright src
pytest tests -v --tb=short -m "not postgres"
python -m compileall -q src tests

# vaaet-ml/
ruff check src tests scripts
lint-imports
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short -m "not postgres"
python -m compileall -q src tests scripts
ruff check notebooks --select F821
python scripts/audit_notebooks.py notebooks
```

Validar además `git diff --check` desde la raíz y los enlaces Markdown internos. GPU, Drive, YOLO, DVC remoto y PostgreSQL con Secrets se validan manualmente en Colab.

## Documentación

Todo cambio observable actualiza [`CHANGELOG.md`](CHANGELOG.md) bajo `## [Sin publicar]` y los documentos afectados en `docs/` dentro del mismo PR. Los cambios de contratos, 19 features, estados, bundle v3, schema PostgreSQL o serving requieren un ADR nuevo en [`docs/adr/`](docs/adr/README.md) y plan aprobado en [`docs/plans/`](docs/plans/).

## Configuración local para Antigravity CLI (`agy`)

Si trabajás con Antigravity CLI, los permisos son personales y no se versionan en el repositorio. Copiá las reglas recomendadas de [`docs/antigravity-settings.example.json`](docs/antigravity-settings.example.json) a tu `~/.gemini/antigravity-cli/settings.json` (habilita el sandbox de terminal y bloquea lectura/escritura de `.env`, `.dvc/config.local` y `vaaet-ml/data/private/`) y verificá dentro de `agy` con `/permissions`, `/hooks` y `/agents`.

## Configuración para Claude Code

Si trabajás con Claude Code, el equipo comparte [`CLAUDE.md`](CLAUDE.md) (que importa `AGENTS.md`), los permisos y el hook `PreToolUse` en [`.claude/settings.json`](.claude/settings.json), las reglas por ruta en `.claude/rules/`, los cuatro revisores de sólo lectura en `.claude/agents/` y el gate manual [`/pr-review-gate`](.claude/skills/pr-review-gate/SKILL.md). Las skills compartidas viven en `.agents/skills/` y se exponen en `.claude/skills/` mediante enlaces simbólicos; entre ellas, las guías de proyecto [`monorepo-architecture-python-ts`](.agents/skills/monorepo-architecture-python-ts/SKILL.md), [`production-readiness-audit`](.agents/skills/production-readiness-audit/SKILL.md), [`pragmatic-engineering-complexity-control`](.agents/skills/pragmatic-engineering-complexity-control/SKILL.md), [`aws-demo-cloudformation-boto3`](.agents/skills/aws-demo-cloudformation-boto3/SKILL.md), [`python-engineering`](.agents/skills/python-engineering/SKILL.md), [`typescript-engineering`](.agents/skills/typescript-engineering/SKILL.md), [`layered-architecture-python-ts`](.agents/skills/layered-architecture-python-ts/SKILL.md), [`pipes-and-filters-data-engineering-python-ts`](.agents/skills/pipes-and-filters-data-engineering-python-ts/SKILL.md), [`postgresql-engineering`](.agents/skills/postgresql-engineering/SKILL.md), [`docker-production-containers`](.agents/skills/docker-production-containers/SKILL.md), [`python-project-configuration`](.agents/skills/python-project-configuration/SKILL.md), [`js-project-configuration`](.agents/skills/js-project-configuration/SKILL.md), [`auth-stateful-sessions-bff-python-ts`](.agents/skills/auth-stateful-sessions-bff-python-ts/SKILL.md), [`auth-accounts-passwords-authorization-python-ts`](.agents/skills/auth-accounts-passwords-authorization-python-ts/SKILL.md), [`api-engineering-python-ts`](.agents/skills/api-engineering-python-ts/SKILL.md), [`fastapi-backend-engineering`](.agents/skills/fastapi-backend-engineering/SKILL.md), [`nextjs-frontend-engineering`](.agents/skills/nextjs-frontend-engineering/SKILL.md), [`web-rendering-architecture-react-next`](.agents/skills/web-rendering-architecture-react-next/SKILL.md), [`cicd-github-actions`](.agents/skills/cicd-github-actions/SKILL.md), [`tailwind-shadcn-design-system`](.agents/skills/tailwind-shadcn-design-system/SKILL.md), [`ux-laws-react`](.agents/skills/ux-laws-react/SKILL.md), [`semantic-html-seo-a11y`](.agents/skills/semantic-html-seo-a11y/SKILL.md), [`web-compliance-readiness`](.agents/skills/web-compliance-readiness/SKILL.md), [`git-workflow-engineering`](.agents/skills/git-workflow-engineering/SKILL.md), [`github-repository-governance`](.agents/skills/github-repository-governance/SKILL.md), [`github-cli-agentic`](.agents/skills/github-cli-agentic/SKILL.md), [`critical-path-testing`](.agents/skills/critical-path-testing/SKILL.md), [`orm-persistence-python`](.agents/skills/orm-persistence-python/SKILL.md), [`observability-reliability-python-ts`](.agents/skills/observability-reliability-python-ts/SKILL.md), [`analytics-engineering-bi-python-ts`](.agents/skills/analytics-engineering-bi-python-ts/SKILL.md), [`ml-lifecycle-tabular-mlp-python`](.agents/skills/ml-lifecycle-tabular-mlp-python/SKILL.md), [`notebooks-jupyter-colab-engineering`](.agents/skills/notebooks-jupyter-colab-engineering/SKILL.md), [`trajectory-speed-estimation-cv-python`](.agents/skills/trajectory-speed-estimation-cv-python/SKILL.md) y [`yolo-vehicle-detection-tracking-python`](.agents/skills/yolo-vehicle-detection-tracking-python/SKILL.md), que orientan a los agentes sin reemplazar a `AGENTS.md`, `docs/` ni los ADR. Tus preferencias personales quedan fuera de Git en `CLAUDE.local.md` y `.claude/settings.local.json`; al abrir una sesión verificá la carga con `/permissions`, `/hooks`, `/agents` y `/memory`.

## Configuración para OpenAI Codex

Si trabajás con OpenAI Codex, lee de forma nativa [`AGENTS.md`](AGENTS.md) en la raíz y los `AGENTS.md` locales por componente, el sandbox OS (`workspace-write`) y límites de [`.codex/config.toml`](.codex/config.toml), las reglas de comandos en [`.codex/rules/default.rules`](.codex/rules/default.rules), los cuatro revisores TOML de sólo lectura en `.codex/agents/`, el hook `PreToolUse` en [`.codex/hooks.json`](.codex/hooks.json) y el skill compartido [`$pr-review-gate`](.agents/skills/pr-review-gate/SKILL.md). Tus overrides y logs personales quedan ignorados en `AGENTS.override.md` y `.codex-log/`; al confiar en el workspace (*trusted*), verificá `/permissions` y `$pr-review-gate`.
