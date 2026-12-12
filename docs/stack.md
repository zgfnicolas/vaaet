# Stack tecnológico y entornos — VAAET

Estado: **Normativo** (las filas y secciones marcadas *planificado* son objetivo; el resto está vigente) · Última actualización: 2026-12-12

Este documento fija el stack tecnológico canónico del monorepo VAAET (la arquitectura interna de cada componente y la toolchain se deciden en [ADR-0044](adr/0044-internal-layered-modular-architecture.md)), la topología de entornos, la estrategia Docker Compose y las decisiones explícitas contra la sobreingeniería (*KISS / YAGNI*). Para los diagramas C4 consultá [sad.md](sad.md), para la arquitectura de la aplicación [application-architecture.md](application-architecture.md), para el sistema de diseño UX/UI [design.md](design.md) y para el Data Warehouse Medallón [analytics-architecture.md](analytics-architecture.md).

---

## 1. Stack por capa

| Capa | Componente | Tecnología canónica | Rol y justificación |
|---|---|---|---|
| **Visión y core ML** | `vaaet-core` (`vaaet`) | Python 3.10–3.13 (3.12–3.13 desde `T62`, ADR-0050), OpenCV, Ultralytics YOLO11 (`ultralytics-opencv-headless`), SORT, NumPy, pandas, scikit-learn, TensorFlow/Keras | Core portable sin dependencias de base de datos, red, DVC ni notebooks (`ADR-0021`). Procesamiento *Pipe-and-Filter* síncrono (`RN-03`), 19 `FEATURE_COLS` (`RN-04`), carga *manifest-first* de bundles v3 (`RN-06`) y detector con variante de referencia `yolo11m` más perfiles de ejecución `lab-gpu` (CUDA) y `demo-cpu` (CPU Intel) sujetos a control de equivalencia (`RN-15`, `ADR-0042`; *planificado* en `SPEC-12`: el código vigente todavía selecciona la variante por duración). |
| **Persistencia, Medallón y minería** | `vaaet-persistence` (`vaaet_persistence`; extra `[analytics]` *planificado* en `SPEC-04`/`SPEC-05`) | **PostgreSQL 17** (única versión soportada), SQLAlchemy 2, psycopg2/psycopg, Alembic; SciPy, Statsmodels y scikit-learn en `[analytics]` | Única autoridad SQL y DDL (`RN-12`; salvo el esquema `vaaet_web` de Django, ADR-0049 §3) con dos cadenas Alembic (OLTP y OLAP), perfiles de mínimo privilegio, comprobantes (`RN-13`), fidelidad `float64`; *planificado*: runner Medallón (`vaaet_persistence.olap`, `ADR-0039`), minería (`vaaet_persistence.mining`), tablas de la aplicación y SQL de la capa semántica. |
| **Laboratorio MLOps** | `vaaet-ml` (`vaaet_ml`) | 4 notebooks vigentes → **5 notebooks** delgados (≤ 20 celdas) *planificados* en `SPEC-02`, workflows por etapas (`vaaet_ml.workflows`, `ADR-0044`), DVC (`dvc-s3`), **Cloudflare R2**, Matplotlib/Seaborn | Recolección, entrenamiento semilla de única vez (`train_seed_bootstrap`), reentrenamiento recurrente HITL (`retrain_hitl_classifier`), inferencia batch y evaluación *read-only* $1..N$ (`RN-08`, `ADR-0040`). |
| **Backend único futuro** | `vaaet-app/api` (`vaaet_api`) *(planificado)* | Python 3.12–3.13, **Django 6.x + Django Ninja**, uvicorn (ASGI, un proceso), Pydantic v2 + pydantic-settings, WhiteNoise (estáticos del admin en `/ops/static/`, ADR-0051), SQLAlchemy síncrono vía `vaaet-persistence`, sesiones de Django en PostgreSQL con cookie `HttpOnly`, CSRF + `Origin`, Argon2 y `django-axes` (ADR-0049), PyNaCl para los Destinos de alertas y las credenciales de cámaras (ADR-0055, ADR-0056), SSE, RFC 9457 | Monolito modular por capas: apps `accounts`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops` y `platform` con `api` → `services` → `vaaet_persistence`/`vaaet`, admin de Django en `/ops/` para usuarios y un worker de jobs sin Django en contenedor propio. El ORM de Django sólo gobierna el esquema `vaaet_web`. Instala sólo `vaaet-core` y `vaaet-persistence[analytics]`, nunca `vaaet-ml` (`ADR-0037`, `ADR-0040`, `ADR-0044`, `ADR-0049`). |
| **Frontend futuro** | `vaaet-app/web` *(planificado)* | **React 19 SPA** (Vite, React Router, TanStack Query, TypeScript estricto, React Compiler, Tailwind), Node 26 LTS, pnpm, **ECharts**, HTML5 `<video>` + `<canvas>`, Vitest, Testing Library, MSW, Zod, Playwright con `@axe-core/playwright`, `eslint-plugin-jsx-a11y` (ADR-0051 §8) | Interfaz servida como archivos estáticos por Caddy en el mismo origen que la API (`ADR-0049`), organizada en `app/` → `features/` → `shared/`: `<canvas>` HUD, Bandeja HITL, alertas y tableros ROLAP/ML consumiendo únicamente `/api/v1` y SSE con un cliente generado desde OpenAPI. |
| **Toolchain** | Monorepo | **uv** (workspace en la raíz, `uv.lock` único) para todo lo Python; **pnpm** para todo lo JavaScript/TypeScript | Reemplaza a `pip`/`venv` (`ADR-0044`); la migración es `SPEC-14` (`T55`, `T56`). Hasta su cierre rigen los comandos `pip install -e` de [`AGENTS.md`](../AGENTS.md). |
| **Contratos y calidad** | Monorepo | `contracts/metrics.yml`, `contracts/sources.yml`, `contracts/openapi/vaaet-api-v1.json` *(planificado)*, Ruff (`C901 <= 10`), Pyright estricto, import-linter, pytest (incl. PG 17), GitHub Actions | Catálogo único de KPIs/SLOs, validación Python 3.10–3.13 (3.12–3.13 desde `T62`, ADR-0050), auditoría de notebooks, enlaces Markdown y bloqueo de binarios ML o secretos en Git. |
| **Aprovisionamiento de la demo** | `infra/aws/` *(planificado, `SPEC-13`)* | AWS CLI ≥ 2.32 (`aws login`), CloudFormation, boto3, Session Manager, SSM Parameter Store, GHCR, Caddy + sslip.io | Crea, opera y destruye la demo sobre una cuenta en plan Free sin cargos. Nunca importa paquetes VAAET ni es importado por ellos (`ADR-0043`). |

---

## 2. Entornos operativos (2 entornos, cero multi-nube redundante)

Por criterio *KISS / YAGNI*, VAAET evita plataformas intermedias heterogéneas (Render, Supabase, Vercel) y estandariza **dos entornos** sobre el mismo `docker-compose.yml` *(planificado, `SPEC-11`)*. Servicios ([ADR-0044](adr/0044-internal-layered-modular-architecture.md) §9, precisado por ADR-0049): `postgres-oltp` y `postgres-olap` (`postgres:17`), `db-migrate` y `model-init` (de un solo uso), `api`, `worker` y `olap-runner`; el perfil `dev-s3` agrega `minio` y el perfil `demo` agrega `caddy` (TLS), que además sirve el build de la SPA ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §9):

| Entorno | Dónde corre | Qué ejecuta | Propósito |
|---|---|---|---|
| **`dev` (local + Colab GPU)** | Máquina del desarrollador + kernel remoto Google Colab | `docker-compose.yml` local (perfil por defecto o `dev-s3`); los notebooks del laboratorio (4 vigentes, 5 planificados) se ejecutan por igual desde **VS Code (`Google.colab`)** o **Google Colab Web** usando GPU remota | Desarrollo diario, pruebas unitarias/integración, recolección, reentrenamiento HITL y evaluación $1..N$ sin requerir GPU local. |
| **`demo` (AWS efímero, ventana máx. 7 días con encendido sólo por presentación; planificado)** | Instancia única EC2 en AWS bajo **vía pública `AGPL-3.0-only`** (`ADR-0022`) | Mismo `docker-compose.yml` con perfil `demo`: Conector Replay determinista en bucle continuo mientras la instancia está encendida + worker de jobs con concurrencia 1 para clips cortos (≤ 120 s) | Demostración académica frente a la cátedra LSI sobre una cuenta en plan Free (sin cargos), stack CloudFormation desplegado con `infra/aws/`, encendido manual por presentación y limpieza obligatoria ([runbook AWS](operations/aws-temporary-demo-runbook.md), `ADR-0043`; implementación pendiente en `SPEC-13`). |
| **`prod-gpu` (sólo documentado)** | No existe: no hay infraestructura, perfil de Compose ni código | Descripto en [ADR-0042](adr/0042-detector-execution-profiles-and-reference-variant.md) (TensorRT FP16 sobre GPU NVIDIA) | Referencia para una producción futura; no se implementa sin licencia Ultralytics Enterprise verificada ni hardware para el control de equivalencia (ver restricción 3) |

El tercero, `prod-gpu`, es sólo documental: no se despliega ni se prueba, y no cuenta como entorno del proyecto. Si alguna vez se implementara y hiciera falta conservar video más tiempo o compartirlo entre varias instancias, el volumen de medios ([ADR-0058](adr/0058-media-storage-and-retention.md)) se reemplazaría por almacenamiento de objetos S3; hoy no está previsto ni decidido.

### Restricciones de hardware y ejecución dual Colab Web ↔ VS Code

1. **Portabilidad Colab Web ↔ VS Code**: los notebooks nunca llaman directamente a `google.colab.userdata.get()`, `google.colab.files.upload()` ni `drive.mount()` obligatorio; un adaptador en `vaaet-ml/src/` resuelve variables `.env`/entorno, PostgreSQL y **Cloudflare R2** de forma uniforme en ambos clientes.
2. **Dimensionamiento de AWS para la ventana de demo** *(planificado, `ADR-0042`/`ADR-0043`)*: una instancia `t2.micro`/`t3.micro` (1 vCPU, 1 GB RAM) sufre terminación *Out-Of-Memory* al importar PyTorch (YOLO11) y TensorFlow juntos. La demo temporal debe usar una cuenta en plan Free en una instancia x86 Intel dimensionada (mínimo 4–8 GB RAM; tipo, elegibilidad y perfil `demo-cpu` según el [runbook AWS](operations/aws-temporary-demo-runbook.md) y `ADR-0042`). La instancia permanece apagada y se enciende manualmente sólo para cada presentación, sobre una cuenta en plan Free que no genera cargos (`ADR-0043`), con el Conector Replay sirviendo video H.264 pre-analizado a 30 FPS sin saturar CPU.
3. **Perfil de producción GPU (sólo documentado)**: el perfil `prod-gpu` queda descripto en `ADR-0042` y no se implementa sin licencia Ultralytics Enterprise verificada ni hardware para el control de equivalencia.

---

### Variables de entorno de `vaaet-app` *(planificado)*

Catálogo único de las variables `VAAET_*` de `vaaet-app` ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §6). Las de PostgreSQL del laboratorio están en `.env.example`, que espeja este catálogo con un bloque comentado de planificadas. Ninguna lleva secretos en línea: las claves y credenciales se montan como archivos.

| Variable | Por defecto | Servicio | Origen | Ticket |
|---|---|---|---|---|
| `VAAET_MODEL_REVISION` | obligatoria (`model/prod-vX.Y.Z`) | `model-init`, `api`, `worker` | ADR-0041, ADR-0044 §6 | `T21`, `T39` |
| `VAAET_CONTRACTS_DIR` | ruta de `contracts/` en la imagen | `api` | ADR-0044 §9 | `T27` |
| `VAAET_HITL_TRIAGE_CONFIDENCE` | `0.60` | `worker` | ADR-0044 §9, ADR-0060 §2 | `T25`, `T26` |
| `VAAET_HITL_BLIND_RATE` | `0.10` (rango 0,05–0,10) | `worker` | ADR-0052, ADR-0060 §2 | `T25`, `T26` |
| `VAAET_SECRETS_PUBLIC_KEY_FILE` | archivo montado | `api` | ADR-0055 §2, ADR-0060 §6 | `T20` |
| `VAAET_SECRETS_PRIVATE_KEYS_DIR` | directorio montado | `worker` | ADR-0055 §2, ADR-0060 §6 | `T25` |
| `VAAET_ENABLE_RTSP_HLS` | `false` (`true` en desarrollo; la API no arranca con `demo` + `true`) | `api`, `worker` | ADR-0057 §1, ADR-0060 §6 | `T24`, `T26`, `T40` |
| `VAAET_MEDIA_RETENTION_DAYS` | `7` | `worker` | ADR-0058 §6 | `T25`, `T39` |
| `VAAET_MEDIA_HITL_MAX_DAYS` | `30` | `worker` | ADR-0058 §6 | `T25`, `T39` |
| `VAAET_OPS_RETENTION_DAYS` | `90` | `worker` | ADR-0060 §5 | `T12`, `T25` |
| `VAAET_COMPOSE_SECRETS_DIR` | `./.secrets` | Compose (interpolación, no la leen los servicios) | skill `docker-production-containers` (`references/compose.md`) | `T38` |

## 3. Registro de modelos profesional (DVC sobre S3-compatible / Cloudflare R2)

La gestión de versiones de bundles v3 se rige por [ADR-0041](adr/0041-direct-postgres-ingestion-and-s3-model-registry.md) y [`dvc-guide.md`](ml/dvc-guide.md), operando **exclusivamente sobre protocolo S3-compatible** (**Cloudflare R2** como remoto principal sin costos de *egress*, más **AWS S3 / MinIO** para portabilidad y pruebas; Google Drive queda retirado, con retiro del código vigente *planificado* en `T09`):

- **Unidad atómica**: DVC versiona únicamente `vaaet-ml/artifacts/traffic-state/` (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`).
- **SemVer inmutable por etapa**: `model/pilot-vX.Y.Z`, `model/candidate-vX.Y.Z` y `model/prod-vX.Y.Z` (prohibido usar `latest` o `current.json`).
- **CLI profesional `vaaet-registry`**: `configure`, `doctor --check-remote`, `verify`, `inspect`, `stage`, `push`, `list`, `promote` (compuerta dura de `promotion_blockers == []`) y `get`.
- **Serving inmutable y rollback en 1 paso** *(planificado)*: el servicio de un solo uso `model-init` descarga con `dvc get` el tag `VAAET_MODEL_REVISION=model/prod-vX.Y.Z` a un volumen de sólo lectura; `api` y `worker` validan `vaaet.artifacts.validate_manifest()` al arrancar y no arrancan si falla (`RN-06`, `ADR-0044`). El rollback cambia `VAAET_MODEL_REVISION` a otro tag `model/prod-*` existente y reinicia, sin reconstruir imágenes; los tags nunca se mueven.
- **Ingesta directa PostgreSQL**: `02_train_seed_bootstrap` lee `vaaet_raw` en `postgres-oltp` (una vez, `BEGIN READ ONLY`) y `03_retrain_hitl_classifier` lee `gold` en `postgres-olap` filtrado por un **Corte de reentrenamiento** (`ADR-0044`), siempre en `float64`, sin convertir backups `.backup` a CSV; para modelos certificados se archiva una **Instantánea inmutable de entrenamiento** en Parquet en el mismo bucket R2/S3.
- **Seguridad y retención**: bucket privado con *Object Versioning* activo, credenciales S3 mínimas al prefijo fuera de Git/notebooks y retención permanente de tags `model/prod-*`.

---

## 4. Decisiones explícitas anti-sobreingeniería

| Alternativa descartada | Decisión adoptada en VAAET | Motivo |
|---|---|---|
| Airflow 3 + dbt Cloud + ClickHouse + Cube | Segundo contenedor **`postgres-olap`** con Medallón, publicación atómica, runner Python con `advisory lock` y `contracts/metrics.yml` (`ADR-0039`) | 525k filas/año (~80 MB). Garantiza aislamiento real OLTP/OLAP, cuarentena, calidad bloqueante y rollback en 1 transacción sin sumar dialectos SQL ni orquestadores pesados. |
| Dos backends (API Routes de un framework web + un servicio Python) | **Frontend sin lógica de negocio** + **backend único modular** (`ADR-0040`; hoy Django + Django Ninja y React SPA, `ADR-0049`) | Una sola capa de autenticación/RBAC, reutilización directa de `vaaet-core` y `vaaet-persistence[analytics]`, cero duplicación TS/Python. |
| FastAPI + Next.js (SSR, Server Components) + JWT híbrido con refresh rotado y JWKS (`ADR-0048`) | **Django + Django Ninja**, **React SPA** estática y **sesión de Django** como BFF del mismo origen (`ADR-0049`) | La app es interna, autenticada y `noindex`: el SSR no aporta. Django trae usuario, Argon2, sesiones revocables, CSRF con `Origin`, bloqueo y admin; el JWT no tenía consumidor y queda reservado con disparadores. |
| Redis para sesiones, `django-cors-headers`, Celery | Sesiones en PostgreSQL, mismo origen sin CORS, cola `analysis_jobs` en PostgreSQL (`ADR-0049`) | Un servicio menos que operar; Redis entra sólo con latencia medida o más de un proceso web. |
| Base de datos NoSQL separada | Columnas **`JSONB`** validadas en PostgreSQL para datos semiestructurados acotados ([usos permitidos](data-model.md#uso-de-jsonb)) | Evita un segundo motor con su backup, credenciales y migraciones, y mantiene la atomicidad con las tablas relacionales; las 19 features permanecen en `DOUBLE PRECISION` estrictas (`RN-13`). |
| Serializar filas de entrenamiento en JSON hacia el MLP | `DOUBLE PRECISION` → `DataFrame float64` → `typed-csv-v1` / Parquet → `np.ndarray (N, 19)` | Preserva fidelidad `float64` y enteros tipados sin pérdida (`RN-11`, `RN-13`). |
| Scraping 24/7 de YouTube Live + WebSockets/UDP | **`VideoSourcePort`** (3 conectores: Replay, Carga clips, RTSP/HLS autorizado) + **SSE** (`ADR-0037`) | YouTube Data API v3 no entrega video, el scraping viola ToS y bloquea IPs AWS; SSE cubre el push unidireccional sobre HTTP estándar. |
| Google Drive (`dvc-gdrive`), backups `.backup → CSV` y ZIPs portables | **PostgreSQL directo** (`float64`) + **protocolo S3 exclusivo** (Cloudflare R2 / AWS S3 / MinIO) + snapshot Parquet en R2/S3 (`ADR-0041`) | Elimina OAuth frágil en VS Code/CI, retira conversiones redundantes de backups y habilita *Object Versioning* e inmutabilidad real de modelos. |
| Entorno intermedio Render + Supabase + Vercel | Un único `docker-compose.yml` para `dev` local y `demo` AWS | Evita desincronización multi-nube para una demo de 7 días. |
