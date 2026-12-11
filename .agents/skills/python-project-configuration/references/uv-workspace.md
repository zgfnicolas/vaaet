# Borradores para `T55` y `T20`

Puntos de partida para el plan, **no** archivos aprobados. Verificá versiones y flags contra la documentación de uv vigente al implementar; todo lo marcado *propuesta* necesita aprobación explícita.

## Índice

1. `pyproject.toml` raíz
2. `pyproject.toml` de un miembro (`vaaet-core`)
3. Job de CI por miembro
4. Auditoría de dependencias (*propuesta*)
5. Settings de `vaaet_api` (`T20`)

## 1. `pyproject.toml` raíz

```toml
# SPDX-License-Identifier: AGPL-3.0-only
# Raíz del workspace uv (ADR-0044 §10). No es un paquete: no declara [project] instalable.

[tool.uv.workspace]
members = ["vaaet-core", "vaaet-persistence", "vaaet-ml"]   # "vaaet-app/api" se agrega en T20
# infra/aws NO es miembro: proyecto uv aislado (ADR-0043).

[tool.uv.sources]
vaaet-core = { workspace = true }
vaaet-persistence = { workspace = true }

[dependency-groups]
# Herramientas de desarrollo: nunca extras, nunca en imágenes.
dev = [
  "ruff>=0.12",
  "pyright>=1.1.400,<2",
  "pytest>=7.4",
  "pytest-cov>=4.1",
  "pandas-stubs>=2.2,<3",
  "import-linter>=2.1,<3",
]

[tool.uv]
required-version = ">=0.9.17,<0.10"     # fijar la minor vigente al implementar
default-groups = ["dev"]
# --- propuestas (§4 de la skill), sólo con aprobación ---
# exclude-newer = "7 days"
# no-build = true

# --- propuesta para la imagen api/worker (T39): torch CPU-only por índice explícito ---
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# [tool.uv.sources]
# torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
# Ojo: esto afecta a todo el workspace, incluido el laboratorio con GPU. Decidir en T39
# junto con docker-production-containers (puede requerir conflicts/extras separados).
```

## 2. Miembro (`vaaet-core/pyproject.toml`, extracto)

```toml
[project]
name = "vaaet-core"
requires-python = ">=3.10,<3.14"
dependencies = ["numpy>=1.26,<2.2", "pandas>=2.2,<3"]

[project.optional-dependencies]       # capacidades de runtime: nombres contractuales
vision = ["ultralytics-opencv-headless>=8.3,<9"]
inference = [
  "joblib>=1.4,<2",
  "scikit-learn>=1.5,<2",
  "tensorflow>=2.19,<2.21; python_version < '3.13'",
  "tensorflow>=2.20,<2.21; python_version >= '3.13'",
]
# El antiguo extra `dev` desaparece: pasa al grupo `dev` de la raíz.
```

En `vaaet-persistence` y `vaaet-ml`, `vaaet-core==0.2.2` queda como requisito y la fuente la da `[tool.uv.sources]` de la raíz.

## 3. Job de CI por miembro

```yaml
  core:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12", "3.13"]   # hasta T62; luego ["3.12", "3.13"] (ADR-0050)
    env:
      UV_PYTHON: ${{ matrix.python-version }}
    steps:
      - uses: actions/checkout@<sha-completo>      # v4, fijada por SHA
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@<sha-completo>    # v7, fijada por SHA; verificar la major vigente
        with:
          version: "0.9.x"                         # versión exacta, igual que required-version
          enable-cache: true
      - run: uv lock --check
      - run: uv sync --locked --package vaaet-core --extra vision --extra inference
        # --package: instala sólo el miembro y sus dependencias → un import no declarado falla
      - working-directory: vaaet-core
        run: |
          uv run ruff check src tests
          uv run lint-imports
          uv run python -m compileall -q src tests
          uv run pytest -v --tb=short -x -m "not postgres"
```

Cachear sólo el caché de uv, nunca `.venv`.

## 4. Auditoría (*propuesta*)

```bash
uv export --locked --no-dev --no-emit-workspace --all-packages --all-extras \
  --format requirements.txt -o .audit-requirements.txt
uvx pip-audit@<versión> -r .audit-requirements.txt --require-hashes --disable-pip --strict
```

Agregar `.audit-requirements.txt` a `.gitignore`. Una vulnerabilidad alta/crítica sin fix se documenta con plan y fecha; no se silencia con `--ignore-vuln` sin comentario.

## 5. Settings de `vaaet_api` (`T20`)

```python
"""Configuración validada al arrancar de vaaet_api."""

from functools import cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAAET_", extra="ignore", frozen=True)

    env: Literal["development", "test", "demo"]
    db_host: str
    db_name: str = "vaaet"
    db_sslmode: Literal["disable", "require", "verify-ca", "verify-full"] = "verify-full"
    db_sslrootcert: str | None = None
    inference_db_user: str
    inference_db_password: SecretStr      # repr y logs muestran '**********'
    port: int = Field(default=8000, ge=1, le=65_535)


@cache
def get_settings() -> ApiSettings:
    return ApiSettings()  # falla al arrancar con la lista de campos inválidos
```

Los nombres y valores permitidos deben salir de `vaaet_persistence.settings` y de los ADR vigentes (ADR-0044 §8 engines por rol, ADR-0049 §2 y §9: ruta del archivo de la `SECRET_KEY` y sus fallbacks, origen público para CSRF, conexión del ORM a `vaaet_web`); este esqueleto sólo muestra la forma. `sslmode=disable` sólo con host local, como ya exige persistence. Test mínimo: una variable inválida produce `ValidationError` que nombra el campo y no imprime el secreto.
