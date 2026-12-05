# Stack tecnológico y entornos — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-05

Este documento fija el stack tecnológico canónico del monorepo VAAET, la topología de entornos, la estrategia Docker Compose y las decisiones explícitas contra la sobreingeniería (*KISS / YAGNI*). Para los diagramas C4 consultá [sad.md](sad.md), para la arquitectura de la aplicación [application-architecture.md](application-architecture.md), para el sistema de diseño UX/UI [design.md](design.md) y para el Data Warehouse Medallón [analytics-architecture.md](analytics-architecture.md).

---

## 1. Stack por capa

| Capa | Componente | Tecnología canónica | Rol y justificación |
|---|---|---|---|
| **Visión y core ML** | `vaaet-core` (`vaaet`) | Python 3.10–3.13, OpenCV, Ultralytics YOLO11 (`ultralytics-opencv-headless`), SORT, NumPy, pandas, scikit-learn, TensorFlow/Keras | Core portable sin dependencias de base de datos, red, DVC ni notebooks (`ADR-0021`). Procesamiento *Pipe-and-Filter* síncrono (`RN-03`), 19 `FEATURE_COLS` (`RN-04`), carga *manifest-first* de bundles v3 (`RN-06`) y detector con variante de referencia `yolo11m` más perfiles de ejecución `lab-gpu` (CUDA) y `demo-cpu` (CPU Intel) sujetos a control de equivalencia (`RN-15`, `ADR-0042`; implementación pendiente en `SPEC-12`). |
| **Persistencia, Medallón y minería** | `vaaet-persistence` (`vaaet_persistence` + extra `[analytics]`) | PostgreSQL 14+ (CI en PG 17), SQLAlchemy 2, psycopg2/psycopg, Alembic, SciPy, Statsmodels, scikit-learn | Única autoridad DDL (`RN-12`), perfiles de mínimo privilegio, comprobantes (`RN-13`), fidelidad `float64`, runner Medallón aislado (`postgres-olap`) con publicación atómica (`ADR-0039`) y módulos compartidos de minería estadística clásica. |
| **Laboratorio MLOps** | `vaaet-ml` (`vaaet_ml`) | **5 notebooks** delgados (< 15–20 celdas), DVC (`dvc-s3`), **Cloudflare R2**, Matplotlib/Seaborn | Recolección, entrenamiento semilla de única vez (`train_seed_bootstrap`), reentrenamiento recurrente HITL (`retrain_hitl_classifier`), inferencia batch y evaluación *read-only* $1..N$ (`RN-08`, `ADR-0040`). |
| **Backend único futuro** | `vaaet-app/api` *(planificado)* | **FastAPI**, Uvicorn, Pydantic v2, Argon2 + JWT, SSE, RFC 9457 | Único backend modular (`auth`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops`). Instala sólo `vaaet-core` y `vaaet-persistence[analytics]`, nunca `vaaet-ml` (`ADR-0037`, `ADR-0040`). |
| **Frontend futuro** | `vaaet-app/web` *(planificado)* | **Next.js** (App Router, TypeScript), ECharts / Vega-Lite, HTML5 `<video>` + `<canvas>` | Exclusivamente Frontend / BFF liviano de UI (`ADR-0040`): `<canvas>` HUD, Bandeja HITL, alertas y tableros ROLAP/ML consumiendo únicamente `/api/v1` y SSE. |
| **Contratos y calidad** | Monorepo | `contracts/metrics.yml`, `contracts/sources.yml`, Ruff (`C901 <= 10`), Pyright estricto, pytest (incl. PG 17), GitHub Actions | Catálogo único de KPIs/SLOs, validación Python 3.10–3.13, auditoría de notebooks, enlaces Markdown y bloqueo de binarios ML o secretos en Git. |
| **Aprovisionamiento de la demo** | `infra/aws/` *(planificado, `SPEC-13`)* | AWS CLI ≥ 2.32 (`aws login`), CloudFormation, boto3, Session Manager, SSM Parameter Store, GHCR, Caddy + sslip.io | Crea, opera y destruye la demo sobre una cuenta en plan Free sin cargos. Nunca importa paquetes VAAET ni es importado por ellos (`ADR-0043`). |

---

## 2. Entornos operativos (2 entornos, cero multi-nube redundante)

Por criterio *KISS / YAGNI*, VAAET evita plataformas intermedias heterogéneas (Render, Supabase, Vercel) y estandariza exactamente **dos entornos** sobre el mismo `docker-compose.yml` con 4 servicios (`postgres-oltp`, `postgres-olap`, `api`, `web`):

| Entorno | Dónde corre | Qué ejecuta | Propósito |
|---|---|---|---|
| **`dev` (local + Colab GPU)** | Máquina del desarrollador + kernel remoto Google Colab | `docker-compose.yml` local (`postgres-oltp`, `postgres-olap`, FastAPI, Next.js); los **5 notebooks** se ejecutan por igual desde **VS Code (`Google.colab`)** o **Google Colab Web** usando GPU remota | Desarrollo diario, pruebas unitarias/integración, recolección, reentrenamiento HITL y evaluación $1..N$ sin requerir GPU local. |
| **`demo` (AWS efímero, ventana máx. 7 días con encendido sólo por presentación; planificado)** | Instancia única EC2 en AWS bajo **vía pública `AGPL-3.0-only`** (`ADR-0022`) | Mismo `docker-compose.yml` con perfiles acotados: Canal Replay determinista en bucle continuo mientras la instancia está encendida + Worker asíncrono para clips cortos (1–2 min) | Demostración académica frente a la cátedra LSI sobre una cuenta en plan Free (sin cargos), stack CloudFormation desplegado con `infra/aws/`, encendido manual por presentación y limpieza obligatoria ([runbook AWS](operations/aws-temporary-demo-runbook.md), `ADR-0043`; implementación pendiente en `SPEC-13`). |

### Restricciones de hardware y ejecución dual Colab Web ↔ VS Code

1. **Portabilidad Colab Web ↔ VS Code**: los notebooks nunca llaman directamente a `google.colab.userdata.get()`, `google.colab.files.upload()` ni `drive.mount()` obligatorio; un adaptador en `vaaet-ml/src/` resuelve variables `.env`/entorno, PostgreSQL y **Cloudflare R2** de forma uniforme en ambos clientes.
2. **Dimensionamiento de AWS para la ventana de demo** *(planificado, `ADR-0042`/`ADR-0043`)*: una instancia `t2.micro`/`t3.micro` (1 vCPU, 1 GB RAM) sufre terminación *Out-Of-Memory* al importar PyTorch (YOLO11) y TensorFlow juntos. La demo temporal debe usar créditos Free Tier en una instancia x86 Intel dimensionada (mínimo 4–8 GB RAM; tipo, elegibilidad y perfil `demo-cpu` según el [runbook AWS](operations/aws-temporary-demo-runbook.md) y `ADR-0042`). La instancia permanece apagada y se enciende manualmente sólo para cada presentación, sobre una cuenta en plan Free que no genera cargos (`ADR-0043`), con el Canal Replay sirviendo video H.264 pre-analizado a 30 FPS sin saturar CPU.
3. **Perfil de producción GPU (sólo documentado)**: el perfil `prod-gpu` queda descripto en `ADR-0042` y no se implementa sin licencia Ultralytics Enterprise verificada ni hardware para el control de equivalencia.

---

## 3. Registro de modelos profesional (DVC sobre S3-compatible / Cloudflare R2)

La gestión de versiones de bundles v3 se rige por [ADR-0041](adr/0041-direct-postgres-ingestion-and-s3-model-registry.md) y [`dvc-guide.md`](ml/dvc-guide.md), operando **exclusivamente sobre protocolo S3-compatible** (**Cloudflare R2** como remoto principal sin costos de *egress*, más **AWS S3 / MinIO** para portabilidad y pruebas; Google Drive queda retirado):

- **Unidad atómica**: DVC versiona únicamente `vaaet-ml/artifacts/traffic-state/` (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`).
- **SemVer inmutable por etapa**: `model/pilot-vX.Y.Z`, `model/candidate-vX.Y.Z` y `model/prod-vX.Y.Z` (prohibido usar `latest` o `current.json`).
- **CLI profesional `vaaet-registry`**: `configure`, `doctor --check-remote`, `verify`, `inspect`, `stage`, `push`, `list`, `promote` (compuerta dura de `promotion_blockers == []`) y `get`.
- **Serving inmutable y rollback en 1 paso**: `vaaet-app/api` fija `VAAET_MODEL_REVISION=model/prod-vX.Y.Z`, materializa en volumen local de sólo lectura y valida `vaaet.artifacts.validate_manifest()` (`RN-06`). El rollback revierte el tag sin reconstruir imágenes.
- **Ingesta directa PostgreSQL**: tanto `train_seed_bootstrap` como `retrain_hitl_classifier` leen directamente de PostgreSQL (`float64`), sin convertir backups `.backup` a CSV; para modelos certificados se archiva una **Instantánea inmutable de entrenamiento** en Parquet en el mismo bucket R2/S3.
- **Seguridad y retención**: bucket privado con *Object Versioning* activo, credenciales S3 mínimas al prefijo fuera de Git/notebooks y retención permanente de tags `model/prod-*`.

---

## 4. Decisiones explícitas anti-sobreingeniería

| Alternativa descartada | Decisión adoptada en VAAET | Motivo |
|---|---|---|
| Airflow 3 + dbt Cloud + ClickHouse + Cube | Segundo contenedor **`postgres-olap`** con Medallón, publicación atómica, runner Python con `advisory lock` y `contracts/metrics.yml` (`ADR-0039`) | 525k filas/año (~80 MB). Garantiza aislamiento real OLTP/OLAP, cuarentena, calidad bloqueante y rollback en 1 transacción sin sumar dialectos SQL ni orquestadores pesados. |
| Dos backends (Next.js API Routes + FastAPI) | **Next.js sólo Frontend/BFF** + **Backend único modular en FastAPI** (`ADR-0040`) | Una sola capa de autenticación/RBAC, reutilización directa de `vaaet-core` y `vaaet-persistence[analytics]`, cero duplicación TS/Python. |
| Base de datos NoSQL separada | Columnas **`JSONB`** validadas en PostgreSQL únicamente para reglas de alertas/metadatos | Evita un segundo motor; las 19 features permanecen en `DOUBLE PRECISION` estrictas (`RN-13`). |
| Serializar filas de entrenamiento en JSON hacia el MLP | `DOUBLE PRECISION` → `DataFrame float64` → `typed-csv-v1` / Parquet → `np.ndarray (N, 19)` | Preserva fidelidad `float64` y enteros tipados sin pérdida (`RN-11`, `RN-13`). |
| Scraping 24/7 de YouTube Live + WebSockets/UDP | **`VideoSourcePort`** (3 conectores: Replay, Carga clips, RTSP/HLS autorizado) + **SSE** (`ADR-0037`) | YouTube Data API v3 no entrega video, el scraping viola ToS y bloquea IPs AWS; SSE cubre el push unidireccional sobre HTTP estándar. |
| Google Drive (`dvc-gdrive`), backups `.backup → CSV` y ZIPs portables | **PostgreSQL directo** (`float64`) + **protocolo S3 exclusivo** (Cloudflare R2 / AWS S3 / MinIO) + snapshot Parquet en R2/S3 (`ADR-0041`) | Elimina OAuth frágil en VS Code/CI, retira conversiones redundantes de backups y habilita *Object Versioning* e inmutabilidad real de modelos. |
| Entorno intermedio Render + Supabase + Vercel | Un único `docker-compose.yml` para `dev` local y `demo` AWS | Evita desincronización multi-nube para una demo de 7 días. |
