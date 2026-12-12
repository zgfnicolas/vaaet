# Esqueleto de `docker-compose.yml`

Ilustrativo: los servicios llegan por tickets (`T38` bases y migrador; `T39` imágenes; `T40` perfil `demo`; cada spec de las fases 1–3 suma los suyos). Valores de memoria y CPU a medir en la instancia demo antes de fijarlos.

```yaml
name: vaaet

x-hardening: &hardening
  init: true
  read_only: true
  tmpfs: ["/tmp:size=256m"]
  cap_drop: [ALL]
  security_opt: ["no-new-privileges:true"]
  restart: unless-stopped

services:
  postgres-oltp:
    image: postgres:17-bookworm@sha256:<digest>
    environment:
      POSTGRES_DB: vaaet
      POSTGRES_USER: vaaet_admin
      POSTGRES_PASSWORD_FILE: /run/secrets/oltp_admin_password
    secrets: [oltp_admin_password]
    volumes: ["oltp_data:/var/lib/postgresql/data"]   # layout de la imagen 17
    networks: [data]
    shm_size: 256m
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U vaaet_admin -d vaaet"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 30s
    stop_grace_period: 60s
    restart: unless-stopped

  postgres-olap:
    # igual que postgres-oltp con su propio volumen olap_data y su propio secreto

  db-migrate:
    image: ${VAAET_PERSISTENCE_IMAGE:?definir imagen por digest}
    command: ["vaaet-db-migrate"]          # provision-roles.sql + ambas cadenas Alembic + manage.py migrate --settings=vaaet_api.config.settings_migrate (vaaet_web) + manage.py bootstrap_super_admin; imagen a fijar en T38/T39
    secrets: [oltp_admin_password, olap_admin_password, bootstrap_super_admin]   # el último sólo hasta el primer login (runbook AWS)
    networks: [data]
    depends_on:
      postgres-oltp: { condition: service_healthy }
      postgres-olap: { condition: service_healthy }
    restart: "no"

  model-init:
    image: ${VAAET_MODEL_INIT_IMAGE:?definir imagen por digest}
    environment:
      VAAET_MODEL_REVISION: ${VAAET_MODEL_REVISION:?model/prod-vX.Y.Z}
      VAAET_REPO_URL: https://github.com/zgfnicolas/vaaet.git
      AWS_SHARED_CREDENTIALS_FILE: /run/secrets/registry_s3_credentials
    secrets: [registry_s3_credentials]
    volumes: ["model_bundle:/bundle"]
    networks: [egress]
    restart: "no"

  api:
    <<: *hardening
    image: ${VAAET_API_IMAGE:?definir imagen por digest}
    environment:
      VAAET_MODEL_REVISION: ${VAAET_MODEL_REVISION}   # la API la valida y rechaza latest
      VAAET_BUNDLE_DIR: /bundle/traffic-state         # nombre ilustrativo: lo fija T39/T20
    # un engine por rol (ADR-0044 §8): app_runtime, reviewer (HITL), olap_reader, olap_operator; ORM de Django con vaaet_web_role
    # la SECRET_KEY se monta como archivo de sólo lectura (ADR-0049 §9), nunca como variable
    secrets: [django_secret_key, web_db_password, api_runtime_db_password, reviewer_db_password, olap_reader_db_password, olap_operator_db_password]
    volumes: ["model_bundle:/bundle:ro", "media:/media:ro"]
    networks: [edge, data]
    depends_on:
      db-migrate: { condition: service_completed_successfully }
      model-init: { condition: service_completed_successfully }
    mem_limit: 2g
    cpus: 1.0
    pids_limit: 256
    stop_grace_period: 15s

  worker:
    <<: *hardening
    image: ${VAAET_API_IMAGE}
    command: ["python", "-m", "vaaet_api.worker"]
    secrets: [api_runtime_db_password, inference_db_password]
    volumes:
      - "model_bundle:/bundle:ro"
      - "detector_weights:/weights"
      - "media:/media"
    networks: [data]
    depends_on:
      db-migrate: { condition: service_completed_successfully }
      model-init: { condition: service_completed_successfully }
    environment:
      OMP_NUM_THREADS: "2"
      TF_NUM_INTRAOP_THREADS: "2"
    mem_limit: 3g
    cpus: 2.0
    stop_grace_period: 10s     # el job en curso se re-encola por heartbeat (ADR-0044 §6)

  olap-runner:
    <<: *hardening
    image: ${VAAET_PERSISTENCE_IMAGE}
    command: ["python", "-m", "vaaet_persistence.olap"]
    secrets: [olap_extractor_db_password, olap_runner_db_password]
    networks: [data]
    depends_on:
      db-migrate: { condition: service_completed_successfully }
    mem_limit: 512m

  minio:
    profiles: [dev-s3]
    image: minio/minio@sha256:<digest>
    ports: ["127.0.0.1:9000:9000"]
    networks: [egress]

  caddy:                                  # todos los perfiles: T24 lo agrega para /media; T39 suma la SPA y el TLS de demo (ADR-0061 §12)
    image: ${VAAET_CADDY_IMAGE:?definir imagen por digest}   # caddy + build de la SPA (ADR-0049 §9)
    ports: ["80:80", "443:443"]            # único servicio publicado
    volumes: ["caddy_data:/data", "media:/srv/media:ro"]   # /media/* tras forward_auth (ADR-0051 §5)
    networks: [edge]
    cap_drop: [ALL]
    cap_add: [NET_BIND_SERVICE]
    restart: unless-stopped

networks:
  edge: {}
  data: { internal: true }
  egress: {}

volumes:
  oltp_data: {}
  olap_data: {}
  model_bundle: {}
  detector_weights: {}
  media: {}
  caddy_data: {}

secrets:
  oltp_admin_password:
    file: ${VAAET_COMPOSE_SECRETS_DIR:-./.secrets}/oltp_admin_password
  # … uno por credencial; el directorio está en .gitignore y en demo lo
  # aprovisiona infra/aws desde SSM Parameter Store
```

## Notas

- **Variables de conexión**: los nombres de secretos del esqueleto son ilustrativos. Hoy `vaaet_persistence.settings` lee `VAAET_DB_HOST`, `VAAET_DB_PORT`, `VAAET_DB_NAME`, `VAAET_DB_SSLMODE`, `VAAET_DB_SSLROOTCERT` y credenciales por perfil (`VAAET_INFERENCE_DB_USER`/`_PASSWORD`, `VAAET_REVIEW_DB_…`, etc.), sólo desde el entorno. Pasar a secretos en archivo (`*_FILE`) y definir los perfiles de la app (`app_runtime`, `olap_*`) es trabajo de `T38`/`T39`/`T20` con cambio aprobado en `settings.py`.
- **TLS**: con host `postgres-oltp`, `sslmode=disable` es rechazado por `settings.py`. Configurá TLS en los contenedores de PostgreSQL (certificado de servidor + CA montada como secreto y `VAAET_DB_SSLMODE=verify-full`) o documentá una excepción `require` aprobada.

- Desarrollo: un `docker-compose.override.yml` (fuera de `demo`) puede construir imágenes locales, desactivar `read_only` para recarga en caliente y publicar `api` en `127.0.0.1`. Docker no publica puertos de contenedores que están sólo en una red `internal: true`: para acceder a `postgres-*` desde el host, agregá en el override una red no interna **sólo a la base** con `ports: ["127.0.0.1:5432:5432"]`, o usá `docker compose exec postgres-oltp psql …`. Nunca quites `internal` de `data` ni publiques en `0.0.0.0`.
- Nombres de comandos (`vaaet-db-migrate`, `python -m vaaet_persistence.olap`), variables (`VAAET_BUNDLE_DIR`) y secretos del esqueleto son ilustrativos hasta `T38`/`T39`/`T13`.
- `read_only` + `tmpfs` de 256 MB puede quedarse corto para las cachés de TensorFlow/PyTorch/Ultralytics: medí y redirigí `HOME`, `YOLO_CONFIG_DIR` y `MPLCONFIGDIR` a `/tmp` antes de fijar el tamaño.
- `db-migrate` corre con `restart: "no"`; si falla, `api` y `worker` no arrancan, que es lo esperado.
- La API necesita `data` para PostgreSQL y `edge` para recibir tráfico; no necesita salida a Internet.
- `model-init` es el único que sale a R2/S3. `minio` reemplaza a R2 en `dev-s3`.
- Validá siempre con `docker compose -f docker-compose.yml --profile demo config --quiet`.
