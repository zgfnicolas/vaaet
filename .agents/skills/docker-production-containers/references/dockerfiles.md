# Dockerfiles de referencia

Ilustrativos: rutas, nombres de miembros del workspace y versiones exactas los fijan `T55` (uv), `T39` (imágenes) y `T30` (SPA). Reemplazá cada `<digest>` por el real y mantenelo actualizado con PR. Ninguno de estos archivos existe todavía en el repo.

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
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).status == 200 else 1)"]
CMD ["uvicorn", "vaaet_api.config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

- `--no-editable` instala los miembros como paquetes, así el runtime no necesita el árbol de fuentes.
- El `worker` usa esta misma imagen con `command: ["python", "-m", "vaaet_api.worker"]` y su propio healthcheck (por ejemplo, edad del último heartbeat escrita en `/tmp`).
- `start-period` largo: importar TensorFlow y PyTorch y validar el bundle tarda.
- Si `uv sync` necesita compilar algo, agregá herramientas de build sólo en el stage `build`.

## olap-runner y db-migrate (`vaaet-persistence/Dockerfile`)

Misma estructura con `--package vaaet-persistence` y los extras que correspondan (`--extra analytics` para el runner; `--extra admin` para `db-migrate`, que además copia `alembic.ini` y las migraciones). Dos targets en un mismo Dockerfile (`runner`, `migrate`) evitan duplicar el stage de build. `db-migrate` termina con exit 0 y Compose lo trata como `service_completed_successfully`. El paso `manage.py migrate --settings=vaaet_api.config.settings_migrate` para `vaaet_web` necesita Django y `vaaet_api`, que esta imagen no tiene: si corre en la imagen de `api` con un comando propio o en una etapa separada se decide en `T38`/`T39` (ADR-0049 §9).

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

## caddy con la SPA (`vaaet-app/web/Dockerfile`, perfil `demo`)

No hay servicio `web` ni Node en producción (ADR-0049 §9): la imagen de `caddy` se construye en varias etapas e incluye el build estático de la SPA.

```dockerfile
# syntax=docker/dockerfile:1
FROM node:26-bookworm-slim@sha256:<digest> AS base
# Node 26 no trae Corepack: pnpm en la versión exacta de packageManager.
RUN npm install -g pnpm@<versión de packageManager>
WORKDIR /app

FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build                      # vite build → dist/

FROM caddy:2@sha256:<digest> AS runtime
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv/web
```

```caddyfile
# deploy/Caddyfile (extracto, orientativo)
{$VAAET_PUBLIC_HOST} {
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=31536000"
		Content-Security-Policy "default-src 'self'; script-src 'self' 'sha256-<hash del script del tema>'; img-src 'self' data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
		X-Content-Type-Options nosniff
		Referrer-Policy same-origin
		X-Robots-Tag "noindex, nofollow"
	}
	handle /api/* {
		reverse_proxy api:8000 {
			flush_interval -1        # SSE sin buffering
		}
	}
	handle /ops/* {
		reverse_proxy api:8000   # incluye /ops/static/, servido por WhiteNoise (ADR-0051 §8)
	}
	handle /media/* {
		forward_auth api:8000 {
			uri /api/v1/auth/media-check   # recibe las cabeceras originales (cookie, X-Forwarded-Uri); 2xx deja pasar (ADR-0051 §5)
		}
		root * /srv
		file_server                     # Range nativo; Django no sirve medios
	}
	handle {
		root * /srv/web
		@assets path /assets/*
		header @assets Cache-Control "public, max-age=31536000, immutable"
		try_files {path} /index.html  # fallback de rutas de la SPA
		file_server
	}
}
```

- `index.html` sin caché compartida; los assets con hash, inmutables.
- La CSP del admin de Django (`/ops/`) puede necesitar estilos propios: verificala en `T39`, sin relajar la de la SPA.
- El healthcheck de `caddy` no hace falta para la SPA; el de `api` es `GET /api/v1/health` (ADR-0051 §5).
- El hash de `script-src` corresponde al script anti-FOUC del tema (`tailwind-shadcn-design-system`); recalculalo en el build si cambia, y verificá que la CSP coincida con `web-compliance-readiness`.
