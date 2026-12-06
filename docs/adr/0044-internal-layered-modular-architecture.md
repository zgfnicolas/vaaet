# ADR-0044 — Arquitectura interna por capas, monolito modular, Pipe-and-Filter y toolchain uv/pnpm

- Estado: aceptada. La implementación se reparte en refactors de `vaaet-core`, `vaaet-persistence` y `vaaet-ml` (plan [`2026-12-06-internal-architecture-plan.md`](../plans/2026-12-06-internal-architecture-plan.md)), en `SPEC-14` (toolchain) y en los tickets de `SPEC-02`..`SPEC-13` que la citan.
- Fecha: 2026-12-06
- Decisor: Facundo Nicolás González
- Complementa: ADR-0009, ADR-0021, ADR-0028, ADR-0037, ADR-0039, ADR-0040, ADR-0041, ADR-0042 y ADR-0043
- Precisa o reemplaza en parte (sin modificar los ADR históricos): ver §13.

## Contexto

Las fronteras **entre** componentes están decididas: core portable y laboratorio (ADR-0021), persistencia compartida (ADR-0028), frontera `vaaet-app` y `VideoSourcePort` (ADR-0037), OLAP Medallón (ADR-0039), backend único FastAPI y Next.js como BFF (ADR-0040), Registro de modelos S3 (ADR-0041). Falta la arquitectura **interna** de cada componente. Una auditoría del código, la documentación y los 67 issues (2026-12-06) encontró:

- Pipe-and-Filter real sólo en visión (`vaaet/vision/pipeline.py`). El entrenamiento es procedural y su orden vive en 30 celdas del notebook.
- Dependencias que violan capas: `vaaet.inference.engine` importa `vaaet.vision.analysis` (el extra `[inference]` arrastra OpenCV); ciclo `artifacts` ↔ `artifact_validation`; ciclo de paquetes `vaaet_ml.training` ↔ `vaaet_ml.evaluation`; `vaaet_ml.data` importa `training.lifecycle` y contiene UI con ipywidgets.
- Unas 20 decisiones sin tomar (estructura de la API y del frontend, worker, SSE, OpenAPI, sesión del BFF, roles SQL de la app, umbrales HITL) y más de 30 contradicciones entre documentos e issues (cantidad de notebooks, roles SQL inexistentes, RBAC, quién materializa el bundle, servicios de Compose, versión de PostgreSQL, alcance de `RN-03`).
- El entorno de desarrollo depende de `pip install -e` en orden manual, sin lockfile, y el frontend no tiene gestor de paquetes elegido.

## Opciones consideradas

1. **Monolito modular por capas en todos los componentes, Pipe-and-Filter donde hay flujo de datos por etapas, puertos sólo donde hay variación real, contratos de imports verificados en CI y toolchain uv + pnpm** *(elegida)*.
2. Arquitectura hexagonal o Clean completa en la API (puertos y repositorios propios para cada dependencia). Duplica a `vaaet-persistence`, que ya es la capa de persistencia y la única autoridad SQL (`RN-12`), y agrega interfaces sin segunda implementación.
3. Dejar la estructura interna a criterio de cada ticket. Es lo que produjo las contradicciones actuales.
4. Mantener `pip` + `venv` y elegir gestor JS más adelante. Sin lockfile, la instalación de TensorFlow, Ultralytics y SQLAlchemy no es reproducible entre máquinas, Colab y CI.

## Decisión

### 1. Estilo general

Cada componente es un **monolito modular por capas**. Las dependencias apuntan sólo hacia abajo:

```
entrypoints (notebooks, CLI, routers HTTP, worker)
        │
aplicación (workflows / casos de uso: orquestan, abren transacciones)
        │
dominio (reglas puras, dataclasses frozen, sin I/O)
        ▲
infraestructura (adaptadores: OpenCV, YOLO, Keras, SQLAlchemy, DVC, filesystem)
```

- La infraestructura implementa lo que el dominio o la aplicación necesitan; el dominio nunca importa infraestructura.
- **Pipe-and-Filter** donde hay datos que fluyen por etapas: visión (streaming síncrono por frame), inferencia (cadena funcional) y workflows del laboratorio (batch secuencial).
- **Puertos (`Protocol`)** sólo donde hay variación real o un fake de test: los existentes en visión e inferencia, `VideoSourcePort` (ADR-0037) y los que justifique una segunda implementación. No se crean repositorios con interfaces sobre `vaaet-persistence`.
- Se verifica con **import-linter** en cada componente Python (contratos de capas y de prohibición, `lint-imports` en CI) y con ESLint `no-restricted-imports` en el frontend.

### 2. `vaaet-core` (`vaaet`)

| Capa | Módulos |
|---|---|
| Dominio | `settings`, `contracts`, `telemetry`, `continuity`, `timestamps`, `calibration`, `eligibility`, `lifecycle`, `features/*`, `inference/policy`, `inference/traffic_state`, `inference/protocols`, `inference/types` *(nuevo)*, `vision/tracking`, `vision/speed`, `vision/telemetry`, `vision/view_plan` |
| Infraestructura | `vision/video`, `vision/detector`, `vision/optical_flow`, `vision/hud`, `inference/bundle`, `artifacts`, `artifact_validation` |
| Aplicación (pipelines) | `vision/pipeline`, `vision/analysis`, `inference/engine` |

- **Transversales** (usables desde cualquier capa): `exceptions`, `logging`. Los `__init__` de paquete sólo reexportan; `vaaet.inference` reexporta `bundle` y `engine` como API pública, y import-linter lo admite porque el paquete es la fachada de la capa de aplicación.
- La tabla describe el **estado objetivo**: hoy `inference/engine` importa `TrafficStatePrediction` desde `vision.analysis` y existe el ciclo `artifacts` ↔ `artifact_validation`; ambos se corrigen en la fase 3 del plan.
- **Visión**: Pipe-and-Filter síncrono, ordenado, con una sesión mutable por video y paquetes inmutables entre filtros (`FramePacket` → `PerceptionPacket` → `TrackingPacket` → `MotionPacket` → `RenderedFramePacket`). Se mantiene como sesión única con filtros internos; no se convierte en un framework de filtros enchufables. `FrameOverlay` (`SPEC-03`) se agrega como *sink* observador síncrono.
- **Inferencia**: cadena funcional `engineer_features → scaler → model → policy`.
- **Correcciones obligatorias**: `TrafficStatePrediction` se mueve a `vaaet/inference/types.py` (con reexport en `vision.pipeline`), de modo que `import vaaet.inference` no requiera OpenCV; se rompe el ciclo `artifacts` ↔ `artifact_validation`.
- **API pública**: `vaaet.vision.analysis.analyze_video`, `vaaet.inference.{load_traffic_bundle, TrafficStateEngine, LoadedTrafficBundle, BundleLoadPurpose}`, `vaaet.inference.types.TrafficStatePrediction`, `vaaet.artifacts.validate_manifest`. `vaaet.vision` no reexporta nada para no cargar OpenCV al importarse.

### 3. `vaaet-persistence` (`vaaet_persistence`)

| Capa | Módulos |
|---|---|
| Dominio | `constants`, `review_domain` |
| Repositorios (funciones sobre `Connection`) | `persistence`, `queries`, `review_persistence`, `pipeline_runs`, `run_preparation` (depende de los tipos de `pipeline_runs`), `receipts`; a futuro `app` (usuarios, fuentes, alertas, jobs, cortes), `semantic` (SQL de la capa semántica con allowlist), `olap` (runner Medallón) y `mining` |
| Infraestructura | `connection`, `settings` |
| Entrypoints | `audit` (`vaaet-postgres-audit`), migraciones |

- **Todo el SQL del sistema vive acá.** La API y el laboratorio llaman funciones; nunca escriben SQL propio.
- **Dos cadenas Alembic independientes** en este paquete: OLTP (la existente, `migrations/`) y OLAP (`migrations_olap/`, `SPEC-04`). Se elimina el entorno Alembic duplicado de `vaaet-ml` (`vaaet-ml/alembic.ini`, `vaaet-ml/migrations/`).
- **Extras**: `[admin]` (Alembic), `[analytics]` (SciPy, Statsmodels, scikit-learn para `mining`; todavía no existe, lo crea `SPEC-04`/`SPEC-05`). Los extras sólo agregan dependencias: que la API no ejecute DDL ni el runner Medallón lo garantizan los roles SQL (§8) y un contrato de import-linter en la API, no el empaquetado.

### 4. `vaaet-ml` (`vaaet_ml`)

```
notebooks/                      (presentación, ≤ 20 celdas, sin lógica)
  └─ vaaet_ml.workflows         (aplicación: un workflow por notebook, etapas explícitas)
       └─ training · evaluation · review          (dominio del laboratorio)
            └─ data · features · metrics          (datos y cálculos compartidos)
                 └─ runtime · dvc_registry · fachadas DB   (infraestructura)
vaaet_ml.ui                     (widgets de notebook; sólo lo importan notebooks)
```

- **Estado actual vs objetivo**: hoy no existen `workflows`, `metrics`, `ui` ni `review`; la revisión HITL vive en `data/review*.py` y se mueve a `vaaet_ml.review` en la fase 4. `vaaet_ml.view_plan` es la carga de planes privados desde el laboratorio (infraestructura) y reutiliza el tipo de dominio `vaaet.vision.view_plan`; no lo duplica.
- **Workflows Pipe-and-Filter batch**: cada notebook tiene un módulo `vaaet_ml.workflows.<nombre>` cuyas etapas son funciones `stage(entrada: dataclass frozen) -> dataclass frozen`, registradas con los manifiestos de etapa existentes (`vaaet_ml.workflow_state`). El notebook ejecuta y muestra etapa por etapa (valor pedagógico), pero el orden, los contratos y la lógica viven en código testeado. Toda lógica hoy escrita en celdas (por ejemplo calibración y compuerta de accidente del notebook de entrenamiento) se mueve a etapas.
- **Correcciones obligatorias**: paquete `vaaet_ml.metrics` (extraído de `evaluation.reporting_metrics`) que rompe el ciclo `training` ↔ `evaluation`; `data/review_widgets.py` pasa a `vaaet_ml.ui`; `data` deja de importar `training`.
- **Notebooks objetivo** (`SPEC-02`), planos y numerados en `vaaet-ml/notebooks/`: `01_collect_traffic_telemetry`, `02_train_seed_bootstrap`, `03_retrain_hitl_classifier`, `04_analyze_traffic_video`, `05_evaluate_models_and_eda`. Hasta que `SPEC-02` los cree rigen los 4 notebooks actuales.
- **Fuentes de datos del entrenamiento**: la semilla lee `vaaet_raw` en `postgres-oltp` una sola vez dentro de `BEGIN READ ONLY`; el reentrenamiento lee `gold` en `postgres-olap` filtrado por un **Corte de reentrenamiento**. El corte es un registro en `postgres-oltp` (`vaaet_ops.retraining_cuts`), creado por la API (`ml_ops`) o, mientras la API no exista, por `vaaet_ml.workflows.cuts.create_retraining_cut`; ambos usan el mismo repositorio de `vaaet_persistence.app`.

### 5. `vaaet-app/api` (`vaaet_api`)

```
vaaet-app/api/src/vaaet_api/
├── main.py              # raíz de composición, lifespan (validación del bundle, engines)
├── core/                # settings, errores RFC 9457, engines por rol, seguridad, logging, platform_router
├── auth/  streams/  hitl/  alerts/  analytics/  ml_ops/
│   ├── router.py        # HTTP: Pydantic, dependencias RBAC, códigos de estado
│   ├── service.py       # casos de uso: orquestan vaaet_persistence y vaaet, abren la transacción
│   └── schemas.py       # DTO Pydantic de entrada y salida
├── worker/              # entrypoint del worker de jobs (§6)
└── openapi_export.py    # exporta contracts/openapi/vaaet-api-v1.json
```

- Paquete `vaaet_api`, miembro del workspace uv, Python `>=3.12,<3.14` en su propia imagen. Instala `vaaet-core[vision,inference]` y `vaaet-persistence[analytics]`; nunca `vaaet-ml` (ADR-0040).
- Los dominios no se importan entre sí; lo compartido va a `core`. `platform_router` en `core` expone `/health` y `/api/v1/meta/compliance` (no es un dominio de negocio).
- **Base de datos**: SQLAlchemy síncrono (como `vaaet-persistence`). Endpoints que tocan la base son `def`; SSE es `async def`. Un engine por rol SQL (§8) creado en `lifespan`; una conexión y transacción por request en el `service`.
- **Configuración**: `pydantic-settings` con prefijo `VAAET_`, validada una vez al arrancar; secretos como `SecretStr`.
- **Logging**: `logging` estándar con formateador JSON a stdout y `request_id` por request; sin secretos, DSN ni tokens. Un error se loguea una vez, en el handler.
- **Errores RFC 9457** (`application/problem+json`), un único módulo de handlers:

| Origen | HTTP |
|---|---|
| Validación de entrada (Pydantic) y `PersistenceValidationError` | 422 |
| `PersistenceConflictError` | 409 |
| Sin sesión o sesión inválida | 401 |
| Rol sin permiso | 403 |
| Recurso inexistente | 404 |
| `DatabaseOperationError`, `DatabaseNotConfiguredError` | 503 |
| Cualquier otro `VAAETError` o excepción no prevista | 500 sin detalle interno |

  Un test recorre las excepciones públicas de `vaaet.exceptions` y `vaaet_persistence.exceptions` y exige mapeo explícito.

### 6. Worker, SSE, bundle y Medallón

- **Worker de jobs**: contenedor `worker`, misma imagen que la API, entrypoint `python -m vaaet_api.worker`. Cola persistida en `vaaet_ops.analysis_jobs` (estados `queued`, `running`, `succeeded`, `failed`), tomada con `SELECT … FOR UPDATE SKIP LOCKED`, **concurrencia 1**. Cada job llama a `vaaet-core` de forma síncrona. Procesa clips subidos (`SPEC-07`, conector 2) y segmentos RTSP/HLS de 60 s (conector 3). El worker actualiza `heartbeat_at` cada 15 s mientras procesa; al arrancar, y en cada ciclo, devuelve a `queued` los jobs `running` con `heartbeat_at` de más de 120 s (columnas `heartbeat_at` y `attempts`, máximo 3 intentos antes de `failed`).
- **Continuidad de fuentes en vivo (`RN-02`)**: cada fuente guarda en su fila el `continuity_id` vigente y el `VideoViewPlan` opcional (configuración privada del despliegue, nunca en Git). La concurrencia 1 garantiza que los segmentos de una fuente se procesan en orden. Cada segmento de 60 s alineado al minuto se analiza con `analyze_video` (el estado de tracking y flujo óptico se reinicia por segmento, sin efecto sobre la telemetría por minuto completo) y su minuto se persiste con el `continuity_id` de la fuente. Antes de inferir, el worker carga de `vaaet_ml.telemetry_features` los últimos `rolling_window` minutos del mismo `continuity_id` para que las features con ventana móvil y la política temporal vean la historia. Un hueco > 90 s entre segmentos, una reconexión que lo supere o un cambio de vista declarado rota el `continuity_id`.
- **Alcance de `RN-03`**: la prohibición de colas, threads y procesos rige dentro de `vaaet-core` (y de su uso por notebooks). En `vaaet-app` se permite exactamente esta cola persistida con concurrencia acotada, porque cada job ejecuta el pipeline síncrono completo sin concurrencia interna.
- **SSE**: fan-out en memoria dentro de la API, con Uvicorn de **un solo proceso**. Ring buffer por fuente de 900 eventos (~30 s a 30 FPS) para reanudar con `Last-Event-ID`; heartbeat cada 15 s. El worker notifica eventos (alertas, cierre de ventana, progreso de job) con PostgreSQL `LISTEN/NOTIFY`; no hay Redis ni broker. El `NOTIFY` lleva sólo una señal chica (`source_id`, tipo, id del registro, < 1 KB); la API lee el detalle de la base. Las trazas por cuadro (`FrameOverlay`) no viajan por `NOTIFY`: el worker las escribe como archivo JSONL junto al segmento H.264 en el volumen compartido de medios, y la API las emite por SSE sincronizadas con la reproducción del segmento (el Replay usa trazas precalculadas del mismo formato). El HUD de una fuente en vivo tiene, por lo tanto, la latencia de un segmento (~60 s).
- **Bundle de producción**: un servicio de un solo uso `model-init` (imagen mínima con `dvc[s3]`, sin paquetes VAAET) ejecuta `dvc get` del tag `VAAET_MODEL_REVISION=model/prod-vX.Y.Z` hacia un volumen montado en sólo lectura. La API y el worker sólo ejecutan `validate_manifest()` al arrancar y no arrancan si falla (`RN-06`). Rechazan `latest`. **Rollback**: cambiar `VAAET_MODEL_REVISION` a otro tag `model/prod-*` existente y reiniciar; los tags son inmutables y nunca se mueven.
- **Medallón**: contenedor `olap-runner` (imagen de `vaaet-persistence`) con `pg_advisory_lock`. Respeta los disparadores de ADR-0039: programado cada 30 minutos, por evento y manual/backfill. Los disparadores por evento y manuales llegan como filas en `ops.run_requests` (`postgres-olap`), que el runner consulta en cada ciclo de 60 s: la API inserta `manual`/`backfill`/`rollback` desde `POST /api/v1/analytics/runs` y `…/rollback`, e inserta `event` cuando recibe por `LISTEN/NOTIFY` el cierre de un job del worker o de un lote HITL. La API nunca ejecuta el pipeline en su proceso.

### 7. `vaaet-app/web`

```
vaaet-app/web/src/
├── app/                 # rutas App Router finas: componen features, sin lógica
├── features/<dominio>/  # monitor, hitl, alerts, sources, analytics, ml, admin: componentes, hooks, lógica pura
├── components/ui/       # primitivos del design system (docs/design.md)
└── lib/
    ├── api/             # cliente generado + adaptador (Problem, Result, 401)
    └── …                # formato, tiempo y utilidades transversales
```

- Next.js App Router, TypeScript estricto, Tailwind. **Node 26 LTS** y **pnpm** (§10). Versiones exactas de Next, React y TypeScript fijadas en el lockfile al hacer el scaffold (`T30`).
- Reglas de imports (ESLint): `app` → `features` → `components/ui` y `lib`; una feature no importa otra feature; nada importa los tipos generados salvo `lib/api`.
- **Gráficos: ECharts** como única librería (se descarta Vega-Lite). Pruebas: **Vitest** para lógica pura y **Playwright** para E2E y accesibilidad (axe). **Zod** sólo para validar en runtime eventos SSE y entradas no tipadas.
- **Topología same-origin**: Caddy (perfil `demo`) o los `rewrites` de Next (desarrollo) enrutan `/api/*` a la API. El navegador llama a `/api/v1` en el mismo origen, sin CORS. Los Server Components llaman a la URL interna de la API reenviando la cookie.
- **Sesión**: JWT HS256 en la cookie `vaaet_session` (`HttpOnly`, `SameSite=Lax`, `Secure` en `demo`), vencimiento de 8 h, revocación con `users.token_version`. Next nunca tiene el secreto: el middleware sólo verifica la presencia de la cookie y el rol se obtiene de `GET /api/v1/auth/me`. La API rechaza requests mutantes cuyo `Origin` no coincide (CSRF).
- **Contrato**: `contracts/openapi/vaaet-api-v1.json` se exporta con `python -m vaaet_api.openapi_export` y se versiona; el cliente se genera con `openapi-typescript` + `openapi-fetch` en `src/lib/api/generated/` y también se versiona. CI regenera ambos y falla si hay diferencias.

### 8. Roles SQL de la aplicación

Además de los roles existentes de [`docs/roles.md`](../roles.md):

| Rol | Clúster | Uso |
|---|---|---|
| `vaaet_app_runtime_role` *(planificado)* | `postgres-oltp` | API y worker: usuarios, fuentes, reglas y eventos de alertas, jobs, cortes de reentrenamiento (schema `vaaet_ops`/tablas de la app) |
| `vaaet_reviewer_role` *(existente)* | `postgres-oltp` | API: escritura HITL append-only |
| `vaaet_inference_role` *(existente)* | `postgres-oltp` | Worker: telemetría y predicciones |
| `vaaet_olap_extractor_role` *(planificado)* | `postgres-oltp` | `olap-runner`: `SELECT` en `BEGIN READ ONLY` sobre `vaaet_raw`, `vaaet_ml`, `vaaet_feedback` |
| `vaaet_olap_runner_role` *(planificado)* | `postgres-olap` | `olap-runner`: escritura de capas y publicación |
| `vaaet_olap_reader_role` *(planificado)* | `postgres-olap` | API: lectura de `gold.*`, `ops.publication` y vistas de salud |
| `vaaet_olap_operator_role` *(planificado)* | `postgres-olap` | API: `INSERT` en `ops.run_requests` y cambio de estado de cuarentena |

### 9. Compose, RBAC y valores operativos

- **Servicios** de `docker-compose.yml`: `postgres-oltp` y `postgres-olap` (`postgres:17`), `db-migrate` (un solo uso: ambas cadenas Alembic con la identidad administradora), `model-init` (un solo uso), `api`, `worker`, `olap-runner`, `web`. **Perfiles**: por defecto (desarrollo), `dev-s3` (agrega `minio`), `demo` (agrega `caddy`). La única versión soportada de PostgreSQL es **17**.
- **RBAC** (fuente única: `docs/roles.md`): Bandeja HITL sólo para `hitl_reviewer`; gestión de fuentes de video para `admin` y `super_admin`; lectura ROLAP y minería para `data_engineer`, `ml_engineer` y `super_admin`; la revisión activa del modelo es visible para `admin` y `super_admin`, pero cambiarla es una operación de despliegue (§6), no una acción de la interfaz.
- **Valores**:

| Parámetro | Valor |
|---|---|
| Muestreo ciego HITL | `VAAET_HITL_BLIND_RATE=0.10` (rango válido 0,05–0,10) |
| Triage prioritario | `decision_abstained` o `accident_rule_triggered` o `confidence < VAAET_HITL_TRIAGE_CONFIDENCE=0.60` |
| Carga de clips | ≤ 200 MB y ≤ 120 s |
| Caché de consultas ROLAP | LRU en proceso, TTL 300 s |
| Catálogos `contracts/*.yml` | copiados a la imagen; ruta en `VAAET_CONTRACTS_DIR` |

- **Licencia del serving (`RN-14`, ADR-0022)**: `api` y `worker` instalan `vaaet-core[vision]` y ejecutan Ultralytics YOLO. Toda imagen o despliegue accesible por terceros (demo AWS incluida) sólo se publica por la vía pública `AGPL-3.0-only` con el [checklist AGPL](../governance/agpl-demo-release-checklist.md) completo y activos aprobados, o con licencia Ultralytics Enterprise verificada fuera de Git. `vaaet_api` y `vaaet-app/web` se distribuyen bajo `AGPL-3.0-only` y exponen el enlace al código en `/api/v1/meta/compliance` y en la interfaz. Ninguna decisión de este ADR relaja ADR-0022.
- **Revisión HITL en notebooks**: sigue vigente hasta que se publique la Bandeja HITL web (`T22`); después se retira con un ticket propio bajo `SPEC-06`.

### 10. Toolchain: uv para Python, pnpm para JavaScript

- **uv reemplaza a `pip`, `python -m venv` y `pip install -e`** en todo lo Python (core, persistence, ml, api, worker, olap-runner, scripts):
  - Workspace uv en la raíz (`pyproject.toml` raíz con `[tool.uv.workspace]`), miembros `vaaet-core`, `vaaet-persistence`, `vaaet-ml` y, al crearse, `vaaet-app/api`; dependencias internas con `{ workspace = true }`.
  - Un único `uv.lock` versionado (una versión por dependencia en todo el repo).
  - `.python-version` = 3.12 para desarrollo; CI prueba 3.10–3.13 con `uv sync --locked --python 3.x`.
  - Desarrollo: `uv sync --locked --all-packages --extra …`; comandos con `uv run ruff`, `uv run pyright`, `uv run pytest`, `uv run alembic`, `uv run lint-imports`.
  - Herramientas de desarrollo (Ruff, Pyright, pytest, import-linter) en `[dependency-groups]`.
  - Imágenes Docker: `uv sync --locked --no-dev --package <miembro>`.
  - Colab: el bootstrap instala con `uv pip install --system` sobre el kernel de Colab (que no admite venv). VS Code usa el `.venv` de uv.
  - `infra/aws` es un proyecto uv aislado, fuera del workspace (no importa paquetes VAAET, ADR-0043).
- **pnpm** es el único gestor para JavaScript/TypeScript (hoy sólo `vaaet-app/web`): `pnpm-lock.yaml` en `vaaet-app/web`, `pnpm install --frozen-lockfile` en CI, `packageManager` y `engines` en `package.json`, `.nvmrc` = 26. No se usan npm ni yarn.
- **Transición**: los comandos `pip install -e` actuales rigen hasta que se cierre `T55` (`SPEC-14`), que migra CI y reemplaza las instrucciones en el mismo PR.

### 11. Fases del roadmap (orden canónico)

| Fase | Contenido |
|---|---|
| 0 | `SPEC-14` (toolchain), `SPEC-01`, `SPEC-12`, `SPEC-02` (`T05`, `T06`, `T09`) |
| 1 | `SPEC-03`, `SPEC-04`, `SPEC-05`, más `T07` (tras `T12`) y `T08` (tras `T17`) |
| 2 | `SPEC-06`, `SPEC-07`, `SPEC-08` |
| 3 | `SPEC-09`, `SPEC-10` |
| 4 | `SPEC-11`, `SPEC-13` |

Cada spec agrega a `docker-compose.yml` los servicios que introduce; `SPEC-11` cierra los perfiles `demo` y `dev-s3`, las imágenes y el CI/CD. [`docs/roadmap.md`](../roadmap.md) es la fuente canónica de esta asignación.

### 12. Verificación de la arquitectura

- `lint-imports` por componente en CI con contratos de capas y prohibiciones (core no importa `vaaet_ml`, `sqlalchemy` ni `vaaet_persistence`; persistence no importa `vaaet_ml`; la API no importa `vaaet_ml`, `vaaet_persistence.olap` ni `alembic`; los dominios de la API no se importan entre sí).
- Test que importa `vaaet.inference` sin OpenCV instalado.
- ESLint `no-restricted-imports` en el frontend.
- El hook `PreToolUse` mantiene bloqueado `vaaet-app/` hasta que `T20` (api) y `T30` (web) lo habiliten como parte de su criterio de aceptación.

### 13. Qué precisa o reemplaza de ADR anteriores

| ADR | Texto anterior | Queda así |
|---|---|---|
| ADR-0020 | La API instala `vaaet-ml` | Nunca instala `vaaet-ml` (ya precisado por ADR-0040; se confirma) |
| ADR-0037 | Dos variantes de `VideoSourcePort` | Tres conectores (ADR-0040), ejecutados por el worker de §6 salvo Replay |
| ADR-0040 | Semilla "sobre CSV crudo" | Lee `vaaet_raw` en PostgreSQL (ADR-0041 y §4) |
| ADR-0040 | Cinco notebooks sin ruta | Rutas y nombres de §4 |
| ADR-0041 | FastAPI materializa el bundle | `model-init` materializa; API y worker validan (§6) |
| ADR-0042 | Orquestación de jobs "en la capa de servicio" | Worker de §6 |
| ADR-0043 | "El worker materializa `VAAET_MODEL_REVISION`" | `model-init` materializa (§6) |
| ADR-0037, ADR-0040 | Gestor de Fuentes de Video sólo para `super_admin`; `admin` activa bundles | Fuentes de video para `admin` y `super_admin`; `admin` sólo ve la revisión activa (§9) |
| ADR-0039 | Disparadores por evento y manuales sin mecanismo definido | Llegan como filas de `ops.run_requests` (§6); cadencia programada de 30 min sin cambios |

## Motivos

- Formaliza lo que el código ya hace bien (Pipe-and-Filter de visión, `vaaet-persistence` como capa de datos, notebooks como orquestadores) y corrige lo que se desvió, en lugar de imponer un estilo nuevo.
- Las capas con dependencias verificadas evitan que un cambio en infraestructura (OpenCV, Keras, SQLAlchemy) arrastre al dominio, y permiten instalar sólo lo necesario por extra.
- Una sola capa de persistencia (`RN-12`) y una sola capa de autorización (ADR-0040) evitan duplicar SQL, reglas y pruebas entre API, laboratorio y frontend.
- Una cola persistida con concurrencia 1, `LISTEN/NOTIFY` y fan-out en memoria cubren la escala real (un puente, una demo de 7 días) sin Redis ni broker.
- uv y pnpm dan instalaciones reproducibles con lockfile y un comando por tarea, en desarrollo, CI, Colab e imágenes.

## Consecuencias

- (+) Cada decisión que los tickets dejaban abierta tiene una respuesta única; los issues y documentos citan este ADR.
- (+) Las violaciones de capas se detectan en CI, no en revisión.
- (+) `import vaaet.inference` deja de requerir OpenCV.
- (−) Refactors en core y laboratorio (mover tipos, extraer `metrics`, `ui` y `workflows`) con reexports temporales.
- (−) Nueva dependencia de desarrollo (`import-linter`) y migración de toolchain (`SPEC-14`) que toca CI, documentación y bootstrap de notebooks.
- (−) Uvicorn de un solo proceso limita el throughput de la API; es suficiente para la demo y se revisa si se pasa a producción.
