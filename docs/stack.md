# Stack tecnológico y entornos — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-04

Este documento fija el stack tecnológico canónico del monorepo VAAET, la topología de entornos, la estrategia de contenedores y las decisiones explícitas contra la sobreingeniería (*KISS / YAGNI*). Para la arquitectura por contenedores C4 consultá [sad.md](sad.md) y para el diseño funcional de la aplicación futura consultá [web-app-design.md](web-app-design.md).

---

## 1. Stack por capa

| Capa | Componente | Tecnología canónica | Rol y justificación |
|---|---|---|---|
| **Visión y core ML** | `vaaet-core` (`vaaet`) | Python 3.10–3.13, OpenCV, Ultralytics YOLO11 (`ultralytics-opencv-headless`), SORT, NumPy, pandas, scikit-learn, TensorFlow/Keras | Core portable sin dependencias de base de datos, red, DVC ni notebooks (`ADR-0021`). Procesamiento *Pipe-and-Filter* síncrono (`RN-03`), 19 `FEATURE_COLS` (`RN-04`) y carga *manifest-first* de bundles v3 (`RN-06`). |
| **Persistencia y ROLAP** | `vaaet-persistence` (`vaaet_persistence`) | PostgreSQL 14+ (CI en PG 17), SQLAlchemy 2, psycopg2, Alembic | Única autoridad DDL (`RN-12`), perfiles de mínimo privilegio, comprobantes transaccionales (`RN-13`), fidelidad `DOUBLE PRECISION` (`float64`) y futuro esquema analítico `vaaet_analytics` (`ADR-0038`). |
| **Laboratorio MLOps** | `vaaet-ml` (`vaaet_ml`) | 4 notebooks Jupyter, DVC (`dvc-s3`), **Cloudflare R2**, Matplotlib/Seaborn, SciPy, Statsmodels | Recolección inicial, entrenamiento `SEED_BOOTSTRAP`/`HITL_RETRAINING`, inferencia batch de laboratorio y evaluación *read-only* Champion–Challenger $1..N$ (`RN-08`). |
| **Backend futuro** | `vaaet-app/api` *(planificado)* | **FastAPI**, Uvicorn, Pydantic v2, Argon2 + JWT, SSE | Contrato HTTP versionado `/api/v1` + Server-Sent Events (SSE). Instala sólo `vaaet-core` y `vaaet-persistence`, nunca `vaaet-ml` (`ADR-0037`). |
| **Frontend futuro** | `vaaet-app/web` *(planificado)* | **Next.js** (App Router, TypeScript), HTML5 `<video>` + `<canvas>` | Monitoreo con **Superposición visual (HUD)** activable en `<canvas>`, Bandeja HITL, alertas y tablero ROLAP/estadístico. Consume exclusivamente `/api/v1` y SSE. |
| **Calidad y CI** | Monorepo | Ruff (`C901 <= 10`), Pyright estricto, pytest (incl. PG 17), GitHub Actions | Verificación automatizada en Python 3.10–3.13, auditoría de notebooks, enlaces Markdown y bloqueo de binarios ML o secretos en Git. |

---

## 2. Entornos operativos (2 entornos, cero multi-nube redundante)

Por criterio *KISS / YAGNI*, VAAET evita plataformas intermedias heterogéneas (Render, Supabase, Vercel) y estandariza exactamente **dos entornos** sobre el mismo `docker-compose.yml`:

| Entorno | Dónde corre | Qué ejecuta | Propósito |
|---|---|---|---|
| **`dev` (local + Colab GPU)** | Máquina del desarrollador + kernel remoto Google Colab | `docker-compose.yml` local con PostgreSQL 17, FastAPI y Next.js; las 4 notebooks se editan y ejecutan desde **VS Code mediante la extensión oficial `Google.colab`** usando GPU remota de Colab | Desarrollo diario, pruebas unitarias/integración, recolección y reentrenamiento sin exigir GPU local. |
| **`demo` (AWS efímero, máx. 7 días)** | Instancia única EC2 en AWS bajo **vía pública `AGPL-3.0-only`** (`ADR-0022`) | Mismo `docker-compose.yml` con perfiles acotados: Canal Replay 24/7 determinista + Worker asíncrono para clips cortos (1–2 min) | Demostración académica acotada frente a la cátedra LSI con apagado programado y limpieza obligatoria ([runbook AWS](operations/aws-temporary-demo-runbook.md)). |

### Restricciones de hardware y ejecución en Colab desde VS Code

1. **VS Code + extensión `Google.colab`**: las notebooks nunca deben depender de APIs exclusivas de la interfaz web del navegador (`google.colab.userdata.get()`, `google.colab.files.upload()` o `drive.mount()` obligatorio). La configuración se inyecta vía variables de entorno/`.env` fuera de Git y los artefactos/bundles se intercambian mediante **PostgreSQL** y **DVC + Cloudflare R2**.
2. **Dimensionamiento de AWS para la semana de demo**: una instancia `t2.micro`/`t3.micro` (1 vCPU, 1 GB RAM) sufre terminación *Out-Of-Memory* al importar PyTorch (YOLO11) y TensorFlow juntos. La demo temporal debe usar créditos Free Tier en una instancia dimensionada (mínimo 4–8 GB RAM, p. ej. `t3.medium`/`t3.large`) encendida únicamente durante las ventanas de prueba y presentación, con alertas de facturación activas y el Canal Replay sirviendo video H.264 pre-analizado a 30 FPS sin sobrecargar CPU.

---

## 3. Versionado seguro de modelos (DVC + Cloudflare R2)

La gestión de versiones de bundles v3 se apoya en [`vaaet-registry`](ml/dvc-guide.md) con **Cloudflare R2** (almacenamiento S3-compatible sin costos de *egress*) como remoto lógico `vaaet-registry`:

- **Unidad atómica**: DVC versiona únicamente `vaaet-ml/artifacts/traffic-state/` (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`).
- **Identidad inmutable**: cada versión certificada se fija con un commit + tag Git inmutable (`model/mlp-vX.Y`) y su `model_revision` SHA-256 (`RN-07`).
- **Seguridad**: `.dvc/config` es neutral; `.dvc/config.local` (ignorado por Git) almacena el endpoint R2; las credenciales S3 tienen permisos mínimos restringidos al prefijo del bucket privado y nunca se versionan ni se imprimen.
- **Recuperación verificada**: tanto el laboratorio como el futuro backend validan `vaaet.artifacts.validate_manifest()` antes de deserializar cualquier binario (`RN-06`).

---

## 4. Decisiones explícitas anti-sobreingeniería

| Alternativa descartada | Decisión adoptada en VAAET | Motivo |
|---|---|---|
| Servidores separados de Data Warehouse (ClickHouse/BigQuery) o ETL externo (Airflow/Spark) | Esquema **`vaaet_analytics`** dentro del mismo PostgreSQL 14+ (`ADR-0038`) | 1 fila/minuto son ~525.600 filas/año (~80 MB). PostgreSQL ofrece vistas materializadas, `ROLLUP/CUBE` (ROLAP) y garantías ACID sin infraestructura extra. |
| Base de datos NoSQL (MongoDB/DynamoDB) | Columnas **`JSONB`** validadas en PostgreSQL únicamente para metadatos/reglas de alertas | Evita operar un segundo motor y mantiene la integridad referencial; las 19 features permanecen en columnas `DOUBLE PRECISION` estrictas (`RN-13`). |
| Serializar filas de entrenamiento en JSON hacia el MLP | `DOUBLE PRECISION` → `DataFrame float64` → `typed-csv-v1` / Parquet → `np.ndarray (N, 19)` | Preserva fidelidad `float64` y enteros tipados sin inflación ni ambigüedades (`RN-11`, `RN-13`). |
| Scraping 24/7 de YouTube Live + WebSockets/UDP | **`VideoSourcePort`** (Replay determinista en demo + RTSP/HLS autorizado) y **SSE** sobre HTTP | YouTube Data API v3 no entrega video, el scraping viola ToS y bloquea IPs de AWS, y SSE resuelve el push unidireccional sin la complejidad de WebSockets/UDP (`ADR-0037`). |
| Entorno intermedio Render + Supabase + Vercel | Un único `docker-compose.yml` para `dev` local y `demo` AWS | Evita desincronización entre proveedores y triplicar configuración DevOps para una demostración de 7 días. |
