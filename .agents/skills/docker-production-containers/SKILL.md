---
name: docker-production-containers
description: Diseñar, escribir, revisar y operar las imágenes y el docker-compose.yml de VAAET (SPEC-11: postgres-oltp y postgres-olap en PostgreSQL 17, db-migrate y model-init de un solo uso, api Django (uvicorn ASGI) y worker con YOLO + Keras en CPU, olap-runner, perfiles dev-s3 con MinIO y demo con Caddy, que incluye el build estático de la SPA React (ADR-0049, sin servicio web)) — Dockerfiles multi-stage con uv (uv sync --locked --no-dev --package) y pnpm, PyTorch CPU-only, sin pesos ni bundles embebidos, usuario no-root, secretos como archivos, redes internas y un solo puerto publicado, volúmenes y layout de PostgreSQL 17, healthchecks sin curl, señales y apagado con jobs en curso, límites de memoria para TensorFlow + PyTorch en la instancia demo, logs JSON, escaneo y publicación en GHCR por digest bajo AGPL-3.0. Usala siempre que se escriba o revise un Dockerfile, .dockerignore, docker-compose.yml o un workflow que construye o publica imágenes, se diseñe un servicio nuevo, healthcheck, volumen o red, se prepare T38/T39/T40/T46/T53, o se discuta cómo correr la API, el worker o las bases en contenedores, aunque no se diga "Docker".
---

# Contenedores Docker en VAAET

Guía operativa para agentes. No reemplaza a `AGENTS.md`, `docs/stack.md`, ADR-0022, ADR-0042, ADR-0043, ADR-0044 (§6, §9, §10), `docs/operations/aws-temporary-demo-runbook.md` ni el checklist `docs/governance/agpl-demo-release-checklist.md`: ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

Prioridades: seguridad y licencia → reproducibilidad y trazabilidad → correctitud operativa (señales, salud, estado) → observabilidad → tamaño y velocidad de build.

## 0. Estado y condiciones de uso

- **Hoy no existe ningún Dockerfile ni `docker-compose.yml`.** Llegan por tickets de `SPEC-11`, en este orden: `T38` (bases, `db-migrate` y `.env.example`; bloqueado por `T55`), `T39` (perfil `dev-s3` con MinIO, Dockerfiles de `api`, de `caddy` con la SPA, `olap-runner`, `model-init` y smoke E2E), `T40` (perfil `demo`, verificador AGPL), `T53` (publicación en GHCR). Cada spec de las fases 1–3 agrega a Compose los servicios que introduce.
- Las imágenes Python necesitan `uv.lock` (`T55`, `SPEC-14`); sin él no hay build reproducible. No escribas Dockerfiles con `pip install -e` como atajo.
- `vaaet-app/` está bloqueado por el hook hasta `T20`/`T30`: los Dockerfiles de `api` y de `caddy` con la SPA viven ahí y se crean con esos tickets habilitados.
- Agregar herramientas al CI (hadolint, Trivy, cosign, Renovate) o imágenes base nuevas es agregar dependencias: proponelo con evidencia y esperá aprobación.

Antes de escribir, relevá por servicio: proceso y comando, puerto, cómo se apaga, qué escribe en disco y dónde, qué secretos lee, de qué depende y qué pasa si no está.

### Formato de entrega

Dockerfile + `.dockerignore` + fragmento de `docker-compose.yml`, completos y ejecutables, comentados sólo donde hay una decisión; tabla *imagen base / usuario / filesystem / puertos / volúmenes / secretos / límites* por servicio; comandos de verificación de §11 y cuáles corriste de verdad (si no hay Docker disponible, decilo).

## 1. Servicios (ADR-0044 §9)

| Servicio | Imagen | Rol SQL / acceso | Ciclo de vida | Publica puerto |
|---|---|---|---|---|
| `postgres-oltp` | `postgres:17` por digest | — | permanente, volumen nombrado | sólo `127.0.0.1` en desarrollo |
| `postgres-olap` | `postgres:17` por digest | — | permanente, reconstruible por backfill | sólo `127.0.0.1` en desarrollo |
| `db-migrate` | imagen de `vaaet-persistence` con `[admin]` para Alembic; `manage.py migrate` necesita Django y `vaaet_api.accounts` (imagen de `api` o un segundo paso, a fijar en `T38`/`T39`) | identidad administradora | un solo uso: ambas cadenas Alembic + `provision-roles.sql` (incluye el esquema `vaaet_web` y `vaaet_web_role`) + `manage.py migrate --settings=vaaet_api.config.settings_migrate` sólo para `vaaet_web` (ADR-0049 §3 y §9; único servicio con `VAAET_ADMIN_DB_*`), idempotente | no |
| `model-init` | mínima con `dvc[s3]`, **sin paquetes VAAET** | credenciales S3 de lectura | un solo uso: `dvc get` del tag `VAAET_MODEL_REVISION` a un volumen | no |
| `api` | `vaaet_api` (`vaaet-core[vision,inference]`, `vaaet-persistence[analytics]`, extra planificado en `SPEC-04`/`SPEC-05`) | engines por rol (ADR-0044 §8) | permanente, uvicorn **un proceso** (`vaaet_api.config.asgi`) | no (detrás de Caddy, o del proxy de Vite en desarrollo) |
| `worker` | **misma imagen que `api`**, entrypoint `python -m vaaet_api.worker` | `vaaet_inference_role`, `vaaet_app_runtime_role`, `vaaet_olap_watch_role` (sólo Ciclo de vigilancia) | permanente, concurrencia 1; FFmpeg como proceso hijo graba los segmentos RTSP/HLS, sin hilos en el pipeline (ADR-0060 §1) | no |
| `olap-runner` | imagen de `vaaet-persistence[analytics]` | `vaaet_olap_extractor_role` + `vaaet_olap_runner_role` | permanente, ciclo de 60 s + programado cada 30 min | no |
| `minio` | perfil `dev-s3` | — | desarrollo | `127.0.0.1` |
| `caddy` | todos los perfiles (TLS sólo en `demo`); imagen multi-stage con el `dist/` de la SPA | sirve la SPA y hace de proxy de `/api/*` y `/ops/*` a `api` | TLS (sslip.io) | **único** con `80`/`443` |

El archivo se llama `docker-compose.yml` porque así lo fijan ADR-0044, `docs/stack.md` y los tickets; no lo renombres a `compose.yaml` sin decisión. `vaaet-ml` nunca tiene imagen: es laboratorio (ADR-0040).

## 2. Reglas duras

- **Construir una vez, promover por digest.** La imagen se construye en CI y se despliega por `@sha256:`; nunca build en la instancia demo ni imágenes distintas por entorno.
- **Nada pesado ni privado embebido**: ni bundles (`.keras`, `.joblib`, manifiestos), ni pesos YOLO (`.pt`), ni exportaciones OpenVINO, ni videos, ni planes `*.vaaet-view-plan.private.json`, ni `.env`. El bundle llega por `model-init` a un volumen montado **read-only**; los pesos y la caché OpenVINO (`T46`) a volúmenes propios.
- **No-root** y código no escribible por el proceso; escritura sólo en volúmenes y `tmpfs` declarados.
- **Secretos como archivos** (`/run/secrets/…`), nunca en `ARG`, capas ni en el repo. Ojo con el estado actual: `vaaet_persistence.settings` hoy lee **sólo variables de entorno** (`VAAET_DB_HOST`, `VAAET_DB_NAME`, `VAAET_DB_SSLMODE`, `VAAET_DB_SSLROOTCERT`… y credenciales por perfil `VAAET_<PERFIL>_DB_USER`/`_PASSWORD`, por ejemplo `VAAET_INFERENCE_DB_PASSWORD`); no existe `VAAET_DATABASE_URL` ni soporte `*_FILE`. Agregar lectura desde archivo es un cambio en `settings.py` (plan mode según `CLAUDE.md`) que debe decidirse en `T38`/`T39`; hasta entonces, no inventes nombres de variables.
- Claves del sobre sellado de los **Destinos de alertas** y de las cámaras (ADR-0055 §2, ADR-0056 §2): la pública se monta sólo en `api` y la privada sólo en `worker`; nunca las dos en el mismo servicio. Las URLs de los destinos y las credenciales de cámaras no son secretos de Compose: viven cifradas en la base.
- Sin `privileged`, sin `docker.sock`, sin `network_mode: host`.
- **Un solo puerto hacia afuera** (Caddy, en todos los perfiles). Las bases nunca publican puertos fuera de loopback: Docker saltea UFW/firewalld.
- **TLS hacia PostgreSQL**: `settings.py` acepta `sslmode=disable` sólo con host `localhost`/`127.0.0.1`/`::1` y por defecto exige `verify-full` con CA (`VAAET_DB_SSLROOTCERT`). Dentro de Compose el host es `postgres-oltp`, así que hace falta TLS en el contenedor de PostgreSQL con una CA propia montada como secreto (preferido) o una excepción `require` explícita y documentada; relajar la regla de `settings.py` es una decisión de seguridad para `T38`, no un ajuste del compose.
- PID 1 maneja señales: forma exec + `init: true`.
- Logs JSON a stdout, sin DSN, tokens ni rutas privadas, con rotación en el host.
- **Licencia**: `api` y `worker` ejecutan Ultralytics YOLO. Una imagen accesible por terceros sólo se publica por la vía pública `AGPL-3.0-only` con el checklist completo y activos aprobados, o con licencia Enterprise verificada fuera de Git (`RN-14`, ADR-0022).

## 3. Dockerfiles

Ejemplos completos en `references/dockerfiles.md` (api/worker, olap-runner, model-init, caddy con la SPA). Decisiones que no se negocian:

**Python (uv):**
- Base `python:3.12-slim-bookworm@sha256:…` para `api`/`worker` (piso 3.12 en `vaaet_api`, ADR-0044 §5); `olap-runner` y `db-migrate` usan la misma minor para compartir caché.
- Stage de build con el binario de `uv` copiado de su imagen oficial por digest; `uv sync --locked --no-dev --no-install-workspace --package <miembro>` primero (sólo manifiestos y `uv.lock`, para cachear dependencias) y después el código con `uv sync --locked --no-dev --no-editable --package <miembro>`. `--mount=type=cache,target=/root/.cache/uv`. `UV_COMPILE_BYTECODE=1`, `UV_LINK_MODE=copy`.
- **PyTorch CPU-only** desde el índice oficial de PyTorch, declarado en `pyproject.toml`/`uv.lock` (no con `pip install` suelto en el Dockerfile). Sin librerías CUDA en `demo-cpu` (ADR-0042: perfil `demo-cpu`, `T44`/`T46`; imagen en `T39`). Como el `uv.lock` es único para todo el workspace y el laboratorio usa GPU, fijar el índice CPU sólo para la imagen (índices por extra/grupo con `conflicts` de uv o similar) es una decisión de dependencias de `T55`/`T39` que requiere aprobación; no la resuelvas en silencio.
- Runtime: copia sólo el `.venv` y el código; `PATH=/app/.venv/bin:$PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`; usuario numérico propio; `CMD` en forma exec (`["uvicorn", "vaaet_api.config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]`).
- `opencv-python-headless` (ya es la variante del core): sin `libgl` ni X11 en la imagen. Paquetes de sistema en una sola capa con `--no-install-recommends` y limpieza de listas.

**SPA (pnpm):** Node 26 por digest sólo en los stages de build, pnpm instalado en la versión exacta de `packageManager` (Node 26 ya no trae Corepack; ver `js-project-configuration`), `pnpm install --frozen-lockfile`, `vite build`; la imagen final es `caddy` con `dist/` copiado. No hay Node en runtime.

**Metadatos:** labels OCI `org.opencontainers.image.source` (repo público), `revision` (SHA), `licenses="AGPL-3.0-only"`. Estos labels corresponden a la **vía pública AGPL** (ADR-0022) y sólo valen con el checklist completo; en `demo`, `source` apunta al tag público que expone `/api/v1/meta/compliance`. Una imagen bajo licencia Enterprise es otra vía, con sus propios metadatos, y no se publica en GHCR público.

**`.dockerignore` por allowlist** (`*` y re-incluir manifiestos, `uv.lock`, `src/`, `contracts/` si la imagen los lleva). Como mínimo fuera: `.git`, `.env*` salvo `.env.example`, `.venv`, `node_modules`, `vaaet-ml/data/`, `vaaet-ml/artifacts/`, `*.pt`, `*.keras`, `*.joblib`, `*.h5`, `*.mp4`, `*.private.json`, `*.pem`, `*.key`, `.dvc/cache`.

## 4. Compose por entorno

Esqueleto en `references/compose.md`. Reglas:

- **Redes**: `edge` (caddy ↔ api) y `data` con `internal: true` (api, worker, olap-runner, db-migrate ↔ postgres-*). `model-init` necesita salida a R2/S3: va en una red propia con egress, no en `data`. El worker también necesita salida (cámaras RTSP/HLS y webhooks): suma una red `egress` sin `internal` y con `enable_ipv6: false`, que no comparte con `model-init`; `api`, `olap-runner` y `db-migrate` nunca tienen salida. Las subredes de `edge`, `data` y `egress` se fijan con `ipam`, y en la demo AWS el user-data instala reglas `DOCKER-USER` que limitan `egress` a IP públicas (topología y reglas en ADR-0056 §4 y §5).
- **Orden de arranque**: `postgres-*` healthy → `db-migrate` (`service_completed_successfully`) → `model-init` (`service_completed_successfully`) → `api`/`worker`/`olap-runner`. `depends_on` ordena el arranque; no reemplaza reconexión con backoff en la app.
- **Perfiles**: por defecto (desarrollo, con `caddy` sirviendo `/media` y `VAAET_ENABLE_RTSP_HLS=true`), `dev-s3` (agrega `minio`), `demo` (`caddy` con TLS; `VAAET_ENABLE_RTSP_HLS` queda en su valor por defecto, `false`, y la API no arranca si vale `true`). Caddy está en todos los perfiles: `T24` agrega el de desarrollo para `/media` y `T39` la imagen con la SPA y el TLS (ADR-0060 §6 y §8, ADR-0061 §12). Las variables están catalogadas en `docs/stack.md`. Producción no existe: el perfil `prod-gpu` está sólo documentado (ADR-0042).
- Desarrollo publica bases y API en `127.0.0.1`; `demo` sólo `caddy`.
- `demo` usa `-f docker-compose.yml` explícito y sólo hace `pull` por digest.

## 5. Persistencia

| Volumen | Monta | Notas |
|---|---|---|
| `oltp_data`, `olap_data` | `/var/lib/postgresql/data` | layout de la imagen **17** (la 18 cambió a `/var/lib/postgresql`); verificá antes de cualquier upgrade mayor, que además es un ADR |
| `model_bundle` | escribe `model-init`; `api`/`worker` con `:ro` | rollback = cambiar `VAAET_MODEL_REVISION` y reiniciar; los tags no se mueven |
| `detector_weights`, `openvino_cache` | `worker` (y `api` si analiza) | se llenan al arrancar desde fuentes aprobadas; nunca en la imagen |
| `media` | `worker` escribe segmentos H.264 + JSONL de `FrameOverlay`; `api` lee las trazas y `caddy` sirve el video en `/media/*` tras `forward_auth` (ADR-0051 §5) | compartido; sólo el `worker` escribe y borra (la API marca los pedidos de borrado); carpetas `jobs/` y `hitl/`, retención según ADR-0058 |
| `minio_data` | perfil `dev-s3` | sólo desarrollo |

Nada de negocio en la capa escribible del contenedor. Un volumen no es un backup: `pg_dump` según la skill `postgresql-engineering`. En `demo` las bases en un solo host son punto único de falla, aceptado para una ventana de 7 días (ADR-0043).

## 6. Salud, señales y ciclo de vida

- **Healthchecks sin `curl`**: `python -c` con `urllib.request` contra `/api/v1/health` (api) o un script del paquete; `pg_isready` para PostgreSQL.
- Liveness barata y sin base de datos (evita reinicios en cascada). La API sólo queda *ready* después de validar el bundle con `validate_manifest()`; si falla, **no arranca** (`RN-06`) y el contenedor sale con código distinto de 0.
- Docker standalone no reinicia contenedores `unhealthy`; `restart: unless-stopped` actúa cuando el proceso termina. Si la app detecta un estado irrecuperable, que salga.
- **Apagado**: SIGTERM → dejar de aceptar → cerrar streams SSE → cerrar engines → exit 0.
  - `api`: `stop_grace_period` ≥ tiempo de drenar requests (≈ 15 s).
  - `worker`: no hace falta esperar a que termine un clip de hasta 120 s. Al recibir SIGTERM deja de tomar jobs y sale; el job en curso queda `running` con `heartbeat_at` viejo y se re-encola a los 120 s (ADR-0044 §6). Por eso el job debe ser idempotente por `(clip_id, record_time)`.
  - `olap-runner`: corta entre corridas; una corrida interrumpida se repite por overlap + `ON CONFLICT DO NOTHING`.
  - `postgres-*`: `stop_grace_period: 60s`.

## 7. Recursos

La instancia demo es x86 Intel de 4–8 GB (ADR-0042, `docs/stack.md`): importar PyTorch y TensorFlow juntos ya consume buena parte. Fijá `mem_limit`, `cpus` y `pids_limit` en todos los servicios y medí antes de elegir números; punto de partida: `worker` el mayor presupuesto, `api` (que también carga el bundle) el segundo, `olap-runner` y `caddy` chicos, bases con `shm_size: 256m`. Que el runtime conozca el límite: TensorFlow y PyTorch con hilos acotados a los `cpus` asignados (`OMP_NUM_THREADS`, `TF_NUM_INTRAOP_THREADS`). Detectá OOM con `docker inspect -f '{{.State.OOMKilled}}'`. Disco: imágenes con TF + torch pesan varios GB; podá con `docker image prune` por antigüedad y vigilá `docker system df`.

## 8. Logs y observabilidad

`/etc/docker/daemon.json` en la instancia: `"log-driver": "local"` con `max-size`/`max-file`, `"live-restore": true`, `"no-new-privileges": true`. La app escribe JSON a stdout con `request_id` (API) o `run_id`/`job_id` (worker, runner). Se diagnostica sin entrar al contenedor: `docker compose ps|logs|stats|events`. Prometheus, Loki u OpenTelemetry no están en el stack (`docs/stack.md`): proponerlos es agregar dependencias.

## 9. CI/CD y publicación

- Pipeline objetivo (`T39`, `T53`): lint (Ruff/Pyright/ESLint) → tests → `docker build` por servicio con caché → smoke E2E en frío con `docker compose up --wait` → push a GHCR **sólo al crear el tag de demo** → registrar digests.
- Tags legibles (`demo-vX.Y.Z`, `git-<sha>`) y despliegue por digest; nunca `latest` como identidad.
- Escaneo de CVE (Trivy/Grype), hadolint, SBOM/provenance (`--sbom=true --provenance=mode=max`) y firma con cosign: **propuestas** que agregan herramientas; si se adoptan, política con excepciones con vencimiento y verificación de firma al desplegar (firmar sin verificar no protege nada).
- Las imágenes se rehacen cuando cambia `uv.lock`, `pnpm-lock.yaml` o el digest de la base.

## 10. Antipatrones del repo

Bundle, `.pt` o caché OpenVINO dentro de la imagen · `pip install` suelto o `pip install -e` en un Dockerfile de paquetes VAAET (la única excepción es `model-init`, que instala sólo `dvc[s3]` con versión fijada y sin paquetes VAAET) · CUDA en la imagen `demo-cpu` · `vaaet-ml` instalado en `api`/`worker` · más de un proceso Uvicorn (rompe el fan-out SSE en memoria) · `worker` con concurrencia > 1 · bases con `ports:` fuera de loopback · secretos en `environment:` o `ARG` · `.env` en el contexto de build · `postgres:17` sin digest o volumen en la ruta de la 18 · `latest` en `VAAET_MODEL_REVISION` o en imágenes · `curl` sólo para el healthcheck · liveness que depende de la base · API que arranca con un bundle inválido · build en la instancia demo · publicar en GHCR sin checklist AGPL · `compose.override.yaml` aplicado en `demo` · contenedor tratado como VM (`docker exec` + `apt install`).

## 11. Verificación antes de aprobar

```bash
docker build --check .
docker compose -f docker-compose.yml config --quiet
docker run --rm --entrypoint id IMAGE                          # uid != 0
docker run --rm --read-only --tmpfs /tmp IMAGE                 # arranca con FS read-only
docker history --no-trunc IMAGE | grep -iE 'secret|token|password|dsn'   # vacío
docker image inspect IMAGE --format '{{.Config.User}} {{json .Config.Healthcheck}}'
docker compose up -d --wait && time docker compose stop api worker
docker compose ps --format '{{.Name}} {{.Ports}}'              # sólo caddy (demo) o loopback (dev)
```

Pruebas de falla del smoke: bundle corrupto (la API no arranca), `postgres-oltp` reiniciado (la API reconecta), worker matado a mitad de un job (el job se re-encola y no duplica filas), `down` + `up` (los datos siguen), secreto faltante (error claro sin imprimir el valor).

## 12. Definition of Done

- Imagen multi-stage con `uv sync --locked` o `pnpm --frozen-lockfile`, base por digest, labels OCI, no-root, sin secretos ni artefactos pesados (verificado).
- Servicio con red, volúmenes, límites, `init`, healthcheck sin dependencias externas y apagado probado.
- Sólo el puerto previsto publicado (verificado en el host).
- Smoke E2E en frío en verde; comandos de §11 ejecutados y reportados tal como salieron.
- `.env.example`, `docs/stack.md`, runbook y checklist AGPL sincronizados; `CHANGELOG.md` actualizado.

## Referencias del skill

- `references/dockerfiles.md` — Dockerfiles de referencia: api/worker con uv y PyTorch CPU, olap-runner, model-init y caddy con la SPA (pnpm en el build).
- `references/compose.md` — esqueleto de `docker-compose.yml` con redes, perfiles, volúmenes, secretos y orden de arranque.
