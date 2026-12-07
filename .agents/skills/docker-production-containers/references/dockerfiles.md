# Dockerfiles de referencia

Ilustrativos: rutas, nombres de miembros del workspace y versiones exactas los fijan `T55` (uv), `T39` (imágenes) y `T30` (web). Reemplazá cada `<digest>` por el real y mantenelo actualizado con PR. Ninguno de estos archivos existe todavía en el repo.

## api / worker (`vaaet-app/api/Dockerfile`)

Contexto de build: la raíz del repo (el workspace uv necesita `uv.lock` y los miembros `vaaet-core` y `vaaet-persistence`).

```dockerfile
# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:<version>@sha256:<digest> AS uv

FROM python:3.12-slim-bookworm@sha256:<digest> AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# 1) Sólo manifiestos: la capa de dependencias se cachea mientras no cambie uv.lock.
COPY pyproject.toml uv.lock ./
COPY vaaet-core/pyproject.toml vaaet-core/
COPY vaaet-persistence/pyproject.toml vaaet-persistence/
COPY vaaet-app/api/pyproject.toml vaaet-app/api/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-workspace --package vaaet-api

# 2) Código. PyTorch CPU-only llega por el índice declarado en pyproject/uv.lock.
COPY vaaet-core/src vaaet-core/src
COPY vaaet-persistence/src vaaet-persistence/src
COPY vaaet-app/api/src vaaet-app/api/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package vaaet-api

FROM python:3.12-slim-bookworm@sha256:<digest> AS runtime
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --system --gid 10001 vaaet \
 && useradd --system --uid 10001 --gid vaaet --no-create-home vaaet
WORKDIR /app
# El venv queda propiedad de root: el proceso no puede reescribir su propio código.
COPY --from=build /app/.venv /app/.venv
COPY contracts /app/contracts
ENV VAAET_CONTRACTS_DIR=/app/contracts

ARG GIT_SHA=unknown
LABEL org.opencontainers.image.source="https://github.com/zgfnicolas/vaaet" \
      org.opencontainers.image.revision=$GIT_SHA \
      org.opencontainers.image.licenses="AGPL-3.0-only"

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]
CMD ["uvicorn", "vaaet_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

- `--no-editable` instala los miembros como paquetes, así el runtime no necesita el árbol de fuentes.
- El `worker` usa esta misma imagen con `command: ["python", "-m", "vaaet_api.worker"]` y su propio healthcheck (por ejemplo, edad del último heartbeat escrita en `/tmp`).
- `start-period` largo: importar TensorFlow y PyTorch y validar el bundle tarda.
- Si `uv sync` necesita compilar algo, agregá herramientas de build sólo en el stage `build`.

## olap-runner y db-migrate (`vaaet-persistence/Dockerfile`)

Misma estructura con `--package vaaet-persistence` y los extras que correspondan (`--extra analytics` para el runner; `--extra admin` para `db-migrate`, que además copia `alembic.ini` y las migraciones). Dos targets en un mismo Dockerfile (`runner`, `migrate`) evitan duplicar el stage de build. `db-migrate` termina con exit 0 y Compose lo trata como `service_completed_successfully`.

## model-init (`docker/model-init/Dockerfile` o la ruta que fije `T39`)

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm@sha256:<digest>
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
# Versión exacta fijada; sin paquetes VAAET (ADR-0044 §6).
# Única excepción a "nada de pip suelto": herramienta externa, versión fijada, sin paquetes VAAET.
RUN pip install --no-cache-dir "dvc[s3]==<version>"
COPY --chmod=0555 model-init.sh /usr/local/bin/model-init.sh
RUN useradd --system --uid 10002 model-init
USER 10002
ENTRYPOINT ["/usr/local/bin/model-init.sh"]
```

`model-init.sh` valida antes de descargar; nunca llames a `dvc get` sin esta guarda:

```sh
#!/bin/sh
set -eu
case "${VAAET_MODEL_REVISION:-}" in
  model/prod-v[0-9]*.[0-9]*.[0-9]*) ;;
  *) echo "VAAET_MODEL_REVISION inválida: se exige model/prod-vX.Y.Z (nunca latest)" >&2; exit 2 ;;
esac
: "${VAAET_REPO_URL:?definir VAAET_REPO_URL}"
exec dvc get "$VAAET_REPO_URL" vaaet-ml/artifacts/traffic-state \
  --rev "$VAAET_MODEL_REVISION" -o /bundle/traffic-state --force
```

Las credenciales S3 llegan como archivo de secreto (por ejemplo `AWS_SHARED_CREDENTIALS_FILE=/run/secrets/registry_s3_credentials`), no como variable visible. Ruta del artefacto, nombre del script y variables son ilustrativos hasta `T39`.

## web (`vaaet-app/web/Dockerfile`)

```dockerfile
# syntax=docker/dockerfile:1
FROM node:26-bookworm-slim@sha256:<digest> AS base
RUN corepack enable
WORKDIR /app

FROM base AS deps
COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build                      # next.config: output: "standalone"

FROM node:26-bookworm-slim@sha256:<digest> AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:3000/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
CMD ["node", "server.js"]
```

`NODE_ENV=production` sólo en runtime: en el stage de build omitiría las devDependencies. La ruta de healthcheck la define `T30`; si no existe, usá la raíz.
