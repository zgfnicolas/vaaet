---
name: python-project-configuration
description: Configurar y revisar la toolchain Python de VAAET de forma reproducible y con supply chain endurecida — workspace uv en la raíz con uv.lock único (ADR-0044 §10, SPEC-14, T55/T56), miembros vaaet-core, vaaet-persistence, vaaet-ml y el futuro vaaet-app/api, infra/aws como proyecto uv aislado, .python-version = 3.12 y matriz 3.10–3.13 (con 3.10 ya EOL como decisión pendiente), extras contractuales frente a [dependency-groups] para herramientas, uv sync --locked y uv lock --check en CI, cooldown exclude-newer, no-build, índice explícito para PyTorch CPU, bootstrap de Colab con uv export + uv pip install --system, settings por variables de entorno y SecretStr en la API, pip-audit, Renovate/Dependabot con cooldown, licencias de terceros y apagado ordenado. Usala siempre que se toque un pyproject.toml, uv.lock, .python-version, requires-python, extras, dependency-groups, un workflow que instala Python, el bootstrap de notebooks, la configuración/settings o .env.example, se agregue o actualice una dependencia Python, se prepare T55, T56, T20 o T38/T39, o se discuta pip, venv, uv, lockfiles, versiones de Python o vulnerabilidades de dependencias, aunque no se diga "configuración".
---

# Configuración de proyectos Python en VAAET

Guía operativa para agentes, derivada de SKL-PY-CONFIG-001 y adaptada al repo. No reemplaza a `AGENTS.md`, [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §10, `docs/stack.md`, `docs/testing.md` ni a los issues `SPEC-14` (#120), `T55` (#121) y `T56` (#122): ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

**Principio rector:** un clon limpio + una instalación congelada producen el mismo entorno en la laptop, en Colab, en CI y en la imagen. Prioridades: reproducibilidad → seguridad de la supply chain → correctitud → simplicidad → velocidad.

Skills hermanas: `python-engineering` (sintaxis 3.10–3.13, Pyright, Ruff), `monorepo-architecture-python-ts` (fronteras y CI por componente), `docker-production-containers` (Dockerfiles uv), `js-project-configuration` (contraparte pnpm).

## 0. Estado y condiciones de uso

Leé esto antes de proponer cambios: el repo está **en transición**.

| Tema | Hoy (`develop`) | Decidido / planificado |
|---|---|---|
| Instalación | `pip install -e` en orden core → persistence → ml, sin lockfile | workspace uv + `uv.lock` único (`T55`) |
| Herramientas de dev | extra `dev` en cada `pyproject.toml` | `[dependency-groups]` (`T55`, criterio de aceptación) |
| Dependencias internas | `vaaet-core==0.2.2`, `vaaet-persistence==0.3.3` | `{ workspace = true }` en `[tool.uv.sources]` |
| CI | `actions/setup-python@v5` + pip, matriz 3.10–3.13 | `astral-sh/setup-uv`, `uv sync --locked --python 3.x`, un job por miembro con `--package` |
| Notebooks | bootstrap con pip | `uv export` + `uv pip install --system` en Colab; `.venv` del workspace en VS Code (`T56`) |
| `pyproject.toml` raíz, `.python-version`, `uv.lock` | **no existen** | los crea `T55` |

Consecuencias:

- **Hasta que `T55` se cierre rigen los comandos `pip` de `AGENTS.md`.** No mezcles: no agregues un `uv.lock` parcial, ni `uv pip install` en CI, ni instrucciones uv en la documentación antes de ese PR.
- `T55` **cambia dependencias y CI**: exige plan aprobado (`CLAUDE.md`). Esta skill orienta ese plan; no lo sustituye.
- Agregar una dependencia, una herramienta de CI (pip-audit, deptry, Renovate, Dependabot) o una opción de resolución que cambie qué se instala (`exclude-newer`, `no-build`, índices) **es agregar o cambiar dependencias**: proponelo con evidencia y esperá aprobación (`AGENTS.md`, Límites).
- Toda dependencia nueva se registra en [`docs/governance/third-party-licenses.md`](../../../docs/governance/third-party-licenses.md) y debe ser compatible con `AGPL-3.0-only`.

### Formato de entrega

Archivos completos y comentados (sólo donde hay una decisión) entre: `pyproject.toml` raíz y de miembros, `.python-version`, cambios en `.github/workflows/ci.yml`, bootstrap de notebooks, `.env.example`, `renovate.json`/`dependabot.yml` si fue aprobado. Cada desviación de esta guía con su motivo, y la lista de comandos de §8 que corriste de verdad (si no hay uv disponible o no se corrió en Colab, decilo).

## 1. Runtime: qué versiones de Python

El rango no lo eligen las preferencias, lo eligen **las wheels de TensorFlow y Ultralytics y el kernel de Colab**:

| Ámbito | Versión | Fuente |
|---|---|---|
| Desarrollo local (`.python-version`) | `3.12` | ADR-0044 §10 |
| `vaaet-core`, `vaaet-persistence`, `vaaet-ml` | `requires-python = ">=3.10,<3.14"` | `pyproject.toml` vigentes; CI prueba 3.10–3.13 |
| `vaaet-app/api` (`vaaet_api`) | `>=3.12,<3.14` | ADR-0044 §5 |
| Imágenes Docker | `python:3.12-slim-bookworm` por digest | `docker-production-containers` |
| Colab | la versión del kernel de Colab al momento de correr | se verifica en cada sesión; no se fija |

Hechos que debés señalar, no resolver por tu cuenta:

- **Python 3.10 llegó a EOL en octubre de 2026** y sigue en la matriz y en `requires-python`. Retirarlo cambia el contrato de soporte (`AGENTS.md` declara 3.10–3.13, Pyright usa `pythonVersion: "3.10"`, Ruff `py310`): es una decisión con ADR o enmienda de ADR-0044, no un ajuste de `T55`. Si tocás versiones, mencionalo como riesgo y preguntá.
- **Conflicto latente al sumar `vaaet-app/api` al workspace**: uv usa la **intersección** de los `requires-python` de todos los miembros para un único `uv.lock`. Con `vaaet_api` en `>=3.12` (ADR-0044 §5) dentro del workspace (ADR-0044 §10), el workspace pasa a `>=3.12` y la matriz 3.10–3.11 de SPEC-14 deja de poder sincronizar. No lo resuelvas en silencio: antes de `T20`, decidí con el responsable entre (a) que `vaaet_api` declare `>=3.10` aunque sólo se pruebe y despliegue en 3.12+, (b) retirar 3.10–3.11 de la matriz (ligado al EOL de 3.10) o (c) dejar `vaaet_api` fuera del workspace, que contradice ADR-0044 §10 y necesita ADR.
- **3.14 no está habilitado** (`<3.14`). Antes de proponerlo verificá que TensorFlow, Ultralytics/PyTorch y psycopg publiquen wheels para 3.14 en Linux y en Colab; si no, no hay discusión. Agregar 3.14 como job no bloqueante de compatibilidad es una propuesta razonable, sujeta a aprobación.
- Builds *free-threaded* (`3.14t`): fuera de alcance.
- Si se usa el Python gestionado por uv, la versión de patch se fija con `uv python pin`; en Docker y en CI con Python de la imagen, `UV_PYTHON_DOWNLOADS=never` evita que uv descargue otro intérprete.

## 2. Reglas duras

1. **Siempre en un entorno virtual** (el `.venv` del workspace). Nunca `sudo pip`, `pip install --user` ni `--break-system-packages`. Única excepción documentada: **el kernel de Colab**, que no admite venv, instala con `uv pip install --system` a partir de los requisitos exportados del lock (`T56`).
2. **Un solo lockfile**: `uv.lock` en la raíz, versionado, con hashes, nunca editado a mano. Ni `requirements.txt` paralelos, ni `pip freeze`, ni un lock por componente. `infra/aws` tiene su propio `uv.lock` porque está **fuera** del workspace (ADR-0043): es la única excepción.
3. **Instalación congelada** en CI, Docker y bootstrap: `uv sync --locked` (falla si el lock no corresponde a los `pyproject.toml`). `--frozen` sólo en pasos posteriores a uno que ya verificó el lock.
4. **Versión de uv fijada** en los tres lugares: `[tool.uv] required-version` en el `pyproject.toml` raíz, `version:` en `astral-sh/setup-uv` y la imagen `ghcr.io/astral-sh/uv:<versión>@sha256:…` en Docker.
5. **Extras ≠ herramientas.** Los extras (`vision`, `inference`, `admin`, `analytics`, `training`, `evaluation`, `database`, `visualization`) son **capacidades de runtime contractuales**: otros componentes y las imágenes dependen de sus nombres. Las herramientas (Ruff, Pyright, pytest, pytest-cov, pandas-stubs, import-linter, pip-audit) van en `[dependency-groups]` y nunca llegan a una imagen.
6. **Fronteras intactas**: `vaaet-core` no depende de `vaaet_persistence` ni de `vaaet_ml`; `vaaet-persistence` sólo del core base; `vaaet_api` nunca instala `vaaet-ml` (ADR-0040). El workspace no cambia el grafo: cada job de CI por miembro instala con `--package <miembro>` para que un import no declarado siga fallando.
7. **Sin herramientas mezcladas**: nada de Poetry, PDM, pip-tools ni `uv pip install` sobre un entorno gestionado por `uv sync` (salvo Colab, regla 1). Un `uv.toml` junto al `pyproject.toml` hace que uv ignore `[tool.uv]`: no lo crees.
8. **Secretos fuera de Git, imágenes, notebooks y logs**: `.env` real nunca se versiona; en Colab, el panel *Secrets*. La API los tipa como `SecretStr` (§6).

## 3. Workspace uv (`T55`)

El borrador completo del `pyproject.toml` raíz, de un miembro y del job de CI está en `references/uv-workspace.md`. Decisiones clave:

```toml
# pyproject.toml raíz — no es un paquete instalable: sólo workspace y herramientas
[tool.uv.workspace]
members = ["vaaet-core", "vaaet-persistence", "vaaet-ml"]   # + "vaaet-app/api" con T20 (ver §1: requires-python)

[tool.uv.sources]
vaaet-core = { workspace = true }
vaaet-persistence = { workspace = true }

[dependency-groups]
dev = ["ruff>=0.12", "pyright>=1.1.400,<2", "pytest>=7.4", "pytest-cov>=4.1", "pandas-stubs>=2.2,<3", "import-linter>=2.1,<3"]

[tool.uv]
required-version = ">=0.9.17,<0.10"   # verificar la versión vigente al implementar
```

- **Versiones**: cotas inferiores con techo sólo ante una incompatibilidad conocida (los techos actuales de NumPy `<2.2`, TensorFlow `<2.21` y pandas `<3` existen por compatibilidad: no los quites sin probar). La exactitud la da `uv.lock`.
- **TensorFlow por versión de Python**: los marcadores `python_version < '3.13'` del core deben sobrevivir; `uv lock` resuelve para todo el rango de `requires-python`, así que un lock que no resuelve 3.10–3.13 **detiene el ticket** y se revisa el ADR; no se crean workspaces paralelos (SPEC-14).
- **Pines internos `==0.2.2`**: con `{ workspace = true }` el requisito se satisface con la versión del miembro; si un pin choca con un bump de versión, aflojalo a cota inferior en el mismo PR y decilo.
- **Comandos de desarrollo**: `uv sync --locked --all-packages --all-extras` (o los extras de cada tarea), y `uv run ruff`, `uv run pyright`, `uv run pytest`, `uv run alembic`, `uv run lint-imports`.
- **Agregar/actualizar**: `uv add --package vaaet-ml <dep>` o `uv add --package vaaet-core --optional vision <dep>`; actualizaciones puntuales con `uv lock --upgrade-package <dep>` y el diff de `uv.lock` revisado en el PR. Nunca `uv lock --upgrade` completo sin pedirlo.

## 4. Supply chain por capas

Todo lo de esta sección es **propuesta** salvo que ya esté en el repo: presentalo en el plan de `T55` (o en un ticket propio) con su costo y esperá aprobación.

| Capa | Control propuesto | Evita | Nota VAAET |
|---|---|---|---|
| Resolución | `[tool.uv] exclude-newer = "7 days"` | versiones maliciosas recién publicadas | duraciones relativas requieren uv ≥ 0.9.17; va en el `pyproject.toml`, no sólo por CLI |
| Fuentes | índice explícito por paquete (`explicit = true` + `[tool.uv.sources]`) | dependency confusion | caso real: **PyTorch CPU-only** para la imagen `api`/`worker`; Colab y el laboratorio usan el torch CUDA del entorno |
| Build | `no-build = true` | código arbitrario de sdists | antes de activarlo, `uv lock` y listá qué paquetes sólo publican sdist; si aparece alguno, se decide en el plan (wheel propio, reemplazo o excepción documentada), nunca se desactiva "para que funcione" |
| Lock | `uv lock --check` + `uv sync --locked` en CI | deriva entre `pyproject.toml` y lock | criterio de aceptación de `T55` |
| Integridad | hashes de `uv.lock` | artefactos alterados | automático con uv |
| Vulnerabilidades | `pip-audit` sobre `uv export --no-dev` | advisories conocidos (no malware nuevo) | herramienta nueva: registrar licencia |
| Superficie | `deptry` (sin uso / faltantes) | dependencias fantasma | `monorepo-architecture-python-ts` ya la lista como propuesta |
| Acciones de CI | `uses: …@<sha>` con comentario de versión | acciones alteradas | hoy se fijan por tag (`@v4`, `@v5`) |

Excepción de seguridad dentro del cooldown: `exclude-newer-package = { <paquete> = false }` en un PR con el CVE y la fecha de retiro, nunca `--exclude-newer` por CLI.

**Bots de actualización** (no existe ninguno hoy): Renovate o Dependabot con `minimumReleaseAge`/`cooldown` **igual o mayor** que `exclude-newer`, agrupando minor/patch y con majors manuales. TensorFlow, Ultralytics, NumPy y pandas deberían ir en PRs individuales: cambian resultados numéricos y pueden romper la equivalencia de inferencia (`RN-15`) y la fidelidad float64.

**Overrides** (`override-dependencies`, `constraint-dependencies`): sólo con comentario `# CVE/motivo; quitar cuando …; fecha; responsable`. Sin motivo vigente, se borran.

## 5. Notebooks y Colab (`T56`)

- Colab no admite venv: el bootstrap instala uv, exporta requisitos **desde el lock** y los instala en el sistema:
  ```bash
  uv export --frozen --no-dev --no-emit-workspace --package vaaet-ml --extra training --extra visualization -o /tmp/vaaet-requirements.txt
  uv pip install --system -r /tmp/vaaet-requirements.txt
  uv pip install --system --no-deps -e ./vaaet-core -e ./vaaet-persistence -e ./vaaet-ml
  ```
  Ajustá los extras a los del notebook; revisá los flags contra la versión de uv fijada.
- Cuidado con lo preinstalado en Colab (torch CUDA, TensorFlow): si el lock fija otra versión, la reinstalación puede romper la GPU. Documentá qué paquetes se respetan del kernel y por qué; no lo silencies.
- VS Code: detectar el `.venv` del workspace y no reinstalar. La celda de bootstrap es idempotente.
- La ejecución real en Colab con GPU y en VS Code es validación manual (`needs-human`): nunca la reportes como ejecutada si no la hiciste.

## 6. Configuración y entorno

- **`vaaet-persistence`** lee hoy **sólo variables de entorno** con dataclasses propias (`vaaet_persistence/settings.py`): `VAAET_DB_HOST`, `VAAET_DB_SSLMODE`, `VAAET_DB_SSLROOTCERT`… y credenciales por perfil `VAAET_<PERFIL>_DB_USER`/`_PASSWORD`. `python-dotenv` se usa sólo si se pasa `env_file`. No lo migres a pydantic-settings ni agregues `*_FILE` sin plan: cambiar settings exige plan mode (`CLAUDE.md`) y ya está atado a `T38`/`T39`.
- **`vaaet-core/src/vaaet/settings.py`**: plan mode obligatorio antes de tocarlo.
- **`vaaet_api`** (`T20`): Pydantic v2 + **pydantic-settings** (decidido en `docs/stack.md`), validación al arrancar, `frozen=True`, secretos como `SecretStr`, test que rechaza configuración inválida. Reutilizá los nombres `VAAET_*` existentes en lugar de inventar otros (no existe `VAAET_DATABASE_URL`). Esqueleto en `references/uv-workspace.md`.
- `.env.example` en la raíz es la plantilla única, con valores ficticios y comentario por variable; cada variable nueva entra ahí en el mismo PR.
- Loguear sólo un resumen (perfil, host sin credenciales, sslmode); nunca `os.environ`, DSN ni `model_dump()` sin excluir secretos.

## 7. Artefactos y ciclo de vida

- Imágenes: `uv sync --locked --no-dev --package <miembro> --no-editable` en multi-stage, sin uv ni pip en el runtime, no-root, bytecode precompilado (`UV_COMPILE_BYTECODE=1`). Detalle y ejemplos en `docker-production-containers`; no los dupliques acá.
- API: uvicorn **un proceso** (`vaaet_api.config.asgi`) con `--timeout-graceful-shutdown` menor que el `stop_grace_period` de Compose; recursos liberados al recibir SIGTERM.
- Worker de jobs: concurrencia 1, `SIGTERM` → deja de tomar jobs, termina o devuelve el job en curso dentro del timeout; una excepción no manejada termina el proceso con código ≠ 0. La semántica de reintentos e idempotencia está en `pipes-and-filters-data-engineering-python-ts`.
- `vaaet-core` no tiene ciclo de vida propio: es síncrono y sin colas (`RN-03`).
- No se publica nada en PyPI: los releases son tags y GitHub Releases (`release.yml`). Si algún día se publica, trusted publishing (OIDC), sin tokens de larga vida.

## 8. Verificación

Después de `T55`, desde la raíz:

```bash
uv lock --check
uv sync --locked --all-packages --all-extras
uv run --package vaaet-core ruff check vaaet-core/src vaaet-core/tests
uv run lint-imports            # desde cada miembro con .importlinter
uv run pyright --project pyrightconfig.json
uv run pytest vaaet-core/tests -m "not postgres"
git diff --check
```

Antes de `T55` rigen los comandos de `AGENTS.md`. Para un cambio de dependencia, además: diff de `uv.lock` revisado, licencia registrada, matriz 3.10–3.13 verde y `CHANGELOG.md` bajo `## [Sin publicar]`.

## 9. Antipatrones

`pip install -e` reintroducido en documentación después de `T55` (hay un test que lo detecta) · instalar fuera de un venv fuera de Colab · `uv.lock` sin versionar o editado a mano · un lock por componente · `requirements.txt` paralelo como fuente de verdad · `uv sync` sin `--locked` en CI · `--frozen` sin verificar antes · uv sin versión fijada · herramientas de test como extra o en la imagen · extras renombrados sin revisar quién los consume · `vaaet-ml` instalado en la imagen de la API · un workspace paralelo para esquivar un conflicto de TensorFlow · quitar techos de NumPy/TensorFlow "porque sí" · `uv lock --upgrade` completo sin pedirlo · actualizar TensorFlow/Ultralytics junto con otras cosas · desactivar `no-build` o el cooldown para destrabar un lock · `--extra-index-url` para torch · credenciales en `pyproject.toml` o en la imagen · `.env` real versionado o dentro de una imagen · secretos como `str` en la API · loguear `os.environ` · retirar Python 3.10 o agregar 3.14 sin decisión · reportar Colab/GPU como validado sin haberlo corrido.

## 10. Definition of Done

- `.python-version` y `requires-python` coherentes con §1; versión de uv fijada en `pyproject.toml`, CI y Docker.
- `uv.lock` único versionado; `uv lock --check` y `uv sync --locked` en CI; jobs por miembro con `--package`.
- Herramientas en `[dependency-groups]`; extras contractuales intactos.
- Controles de §4 aplicados **sólo** si fueron aprobados, con licencias registradas.
- Bootstrap de Colab desde el lock e idempotente; validación manual declarada como pendiente si no se hizo.
- `.env.example` al día; settings validados al arrancar donde corresponde; nada sensible en logs, Git ni imágenes.
- `AGENTS.md`, `CONTRIBUTING.md`, `docs/testing.md` y reglas de agentes sincronizados; `CHANGELOG.md` actualizado.
