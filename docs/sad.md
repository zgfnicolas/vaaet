# Arquitectura de software (SAD) — VAAET

Estado: **Normativo** (lo marcado *planificado* es objetivo aprobado; el resto está vigente) · Última actualización: 2026-12-12

Este documento describe la arquitectura implementada y la frontera objetivo aprobada del monorepo VAAET usando la estructura reducida de **arc42** y diagramas **C4 (niveles 1 y 2)**. Las decisiones individuales viven en [`adr/README.md`](adr/README.md), el stack y entornos en [`stack.md`](stack.md), la arquitectura de aplicación en [`application-architecture.md`](application-architecture.md), el sistema de diseño UX/UI en [`design.md`](design.md), la plataforma analítica Medallón en [`analytics-architecture.md`](analytics-architecture.md) y el vocabulario canónico en [`GLOSSARY.md`](../GLOSSARY.md).

---

## 1. Objetivos de calidad

En orden de prioridad (ver [RNF en el PRD](prd.md)):

1. **Integridad, aislamiento y conservadurismo operacional**: los datos numéricos preservan `float64`, la validación *manifest-first* precede toda deserialización de modelos, `Accident` nunca se publica automáticamente (`RN-05`, `RN-06`) y las cargas analíticas corren aisladas del OLTP primario con publicación atómica (`ADR-0039`).
2. **Portabilidad y desacoplamiento**: `vaaet-core` es independiente de PostgreSQL, DVC, Drive, R2 y notebooks; `vaaet-persistence` depende sólo del core base (`ADR-0021`, `ADR-0028`).
3. **Seguridad y mínimo privilegio**: secretos fuera de Git y celdas, 6 roles RBAC granulares en aplicación (`ADR-0040`), perfiles SQL separados por workflow y credenciales administrativas fuera de Colab y de la API (`RN-12`).
4. **Trazabilidad reproducible**: linaje completo entre raw, 19 features, predicciones, comprobantes transaccionales, revisiones HITL *append-only*, *run ledger* Medallón y revisiones de bundle (`model_revision`).

## 2. Restricciones

- **Runtime**: Python 3.10–3.13 (3.12–3.13 según [ADR-0050](adr/0050-python-3-12-baseline-for-the-monorepo.md), pendiente de `T62`); ejecución del laboratorio por igual en Google Colab Web o en VS Code mediante la extensión oficial `Google.colab` con GPU gestionada y no garantizada.
- **Pipeline de visión**: procesamiento finito *Pipe-and-Filter* síncrono y ordenado sin colas ni concurrencia implícita (`RN-03`).
- **Frontera `vaaet-app/`**: reservada sin código ejecutable hasta iniciar la fase correspondiente del [roadmap](roadmap.md); el serving con Ultralytics YOLO exige cumplir la vía pública `AGPL-3.0-only` o licencia Enterprise (`RN-14`, `ADR-0022`).
- **Activos privados y fuentes externas**: videos SISE, calibraciones locales, credenciales y binarios `.pt`/`.keras`/`.joblib` no se versionan en Git ni se exponen en demos públicas. Los medios que procesa `vaaet-app` (clips subidos y segmentos de cámaras) viven sólo en el volumen `media` del servidor, con la retención de ADR-0058 y `RN-16` y acceso con sesión ([data-model.md](data-model.md) §6, *planificado*); queda descartado el scraping de YouTube en la nube (`ADR-0037`).

## 3. Contexto (C4 nivel 1)

```mermaid
flowchart LR
    OP["Operator / Admin / Super Admin"] --> APP["vaaet-app (Planificada:\nReact SPA + Django Backend Único)"]
    REV["HITL Reviewer"] --> APP
    DE["Data Engineer"] --> APP
    MLE["AI/ML Engineer"] --> APP
    MLE --> LAB["Laboratorio vaaet-ml\n(4 notebooks vigentes → 5 planificados · VS Code / Colab GPU)"]
    ADM["Administrador DB"] --> OLTP[("postgres-oltp\n(vaaet-db-v3)")]
    ADM --> OLAP[("postgres-olap\n(Medallón Bronce/Plata/Oro)")]

    LAB --> COLAB["Google Colab (Runtime GPU efímero)"]
    LAB --> HUB["Ultralytics Hub (Pesos YOLO en runtime)"]
    LAB -. "reentrenamiento: gold por Corte" .-> OLAP
    LAB -. "semilla: vaaet_raw READ ONLY" .-> OLTP
    LAB -. "bundles v3 atómicos" .-> R2["Cloudflare R2 (DVC vaaet-registry)"]
    APP -. "escrituras y HITL" .-> OLTP
    APP -. "consultas ROLAP / allowlist" .-> OLAP
    OLTP -. "extractor incremental\nREAD ONLY + watermark" .-> OLAP
    MI["model-init (dvc get)"] -. "bundle v3 desde R2" .-> R2
    MI -. "volumen de sólo lectura" .-> APP
```

## 4. Estrategia de solución

VAAET adopta un **monorepo de tres paquetes Python instalables, contratos declarativos en `contracts/` y una frontera de aplicación planificada**:

- **Core portable (`vaaet-core` → `vaaet`)**: percepción, cinemática, telemetría por minuto, 19 `FEATURE_COLS`, política de estados, carga segura del bundle v3 y futura exportación síncrona de trazas por cuadro (`FrameOverlay`).
- **Persistencia, Medallón y minería compartida (`vaaet-persistence` → `vaaet_persistence`)**: única capa SQL del sistema; contratos de configuración, conexiones TLS, SQL cualificado, auditoría, comprobantes y migraciones Alembic OLTP (vigente). *Planificado*: cadena Alembic OLAP independiente, runner Medallón con publicación atómica, tablas de la aplicación, SQL de la capa semántica y minería estadística clásica en el extra `[analytics]` (`ADR-0028`, `ADR-0039`, `ADR-0044`).
- **Laboratorio MLOps (`vaaet-ml` → `vaaet_ml`)**: evolución hacia **5 notebooks pedagógicos delgados** (≤ 20 celdas: recolección, *bootstrap* semilla de única vez sobre PostgreSQL directo, reentrenamiento HITL recurrente, inferencia batch y evaluación *read-only* $1..N$), datasets, catálogo HITL, CLI `vaaet-registry` exclusivamente S3-compatible (Cloudflare R2 / AWS S3 / MinIO, sin Google Drive) y adaptadores Colab Web ↔ VS Code (`ADR-0040`, `ADR-0041`).
- **Contratos declarativos (`contracts/`)**: `metrics.yml` (catálogo único de KPIs, OKRs, *guardrails* y SLOs) y `sources.yml` (contrato de extracción OLTP → Bronce).
- **Frontera de aplicación (`vaaet-app/`, planificada según `ADR-0037`, `ADR-0040` y `ADR-0044`)**: backend único modular en Django + Django Ninja (`/api/v1` + SSE, RFC 9457, RBAC de 6 roles, sesiones de Django como BFF, [ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md)) con worker de jobs propio, que instala únicamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`), más una SPA React con `<canvas>` HUD, Bandeja HITL sin sesgo y tableros diferenciados para `data_engineer` y `ml_engineer`.
- **Aprovisionamiento de la demo (`infra/aws/`, planificado según `ADR-0043`)**: plantilla CloudFormation y scripts boto3 que crean, operan y destruyen la demo sobre una cuenta AWS en plan Free (instancia `m7i-flex.large` con Docker Compose, Session Manager, Parameter Store e imágenes GHCR por digest). Es un componente de despliegue aislado: no importa paquetes VAAET ni es importado por ellos.

## 5. Contenedores (C4 nivel 2)

```mermaid
flowchart TB
    NB["4 notebooks vigentes → 5 planificados (VS Code / Colab)"] --> ML["vaaet-ml (laboratorio Python)"]
    ML --> CORE["vaaet-core (percepción, 19 features, bundle v3)"]
    ML --> PERS["vaaet-persistence[analytics]\n(SQLAlchemy + Alembic + Medallón + Minería)"]
    PERS --> CORE
    PERS --> OLTP[("postgres-oltp\nvaaet_raw | vaaet_ml\nvaaet_feedback | vaaet_ops")]
    PERS --> OLAP[("postgres-olap\nbronze | silver+quarantine\ngold (swap atómico) | ops")]
    ML -. "DVC CLI" .-> R2[("Cloudflare R2\nvaaet-registry")]

    SPA["React SPA (Planificado)"] -. "/api/v1 + SSE (mismo origen)" .-> API["Django + Ninja, backend único (Planificado)"]
    API -. "futuro" .-> CORE
    API -. "futuro" .-> PERS
    API -. "analysis_jobs + LISTEN/NOTIFY" .-> WRK["Worker de jobs (Planificado)"]
    WRK -. "futuro" .-> CORE
    RUN["olap-runner (Planificado)"] -. "futuro" .-> PERS
    INIT["model-init (Planificado)"] -. "dvc get" .-> R2
```

| Contenedor / Paquete | Ruta | Tecnología | Responsabilidad y límites |
|---|---|---|---|
| `vaaet-core` (`vaaet`) | `vaaet-core/src/vaaet/` | Python, OpenCV, Ultralytics, TF/Keras, scikit-learn | Visión, telemetría, 19 features, política temporal e inferencia *manifest-first*. No importa `vaaet_ml`, DB, DVC, R2 ni Drive. |
| `vaaet-persistence` (`vaaet_persistence`) | `vaaet-persistence/src/vaaet_persistence/` | SQLAlchemy, psycopg2/psycopg, Alembic; SciPy y Statsmodels en `[analytics]` *(planificado)* | Única capa SQL y autoridad DDL (salvo el esquema `vaaet_web` de Django, ADR-0049 §3), perfiles de mínimo privilegio, comprobantes. *Planificado*: cadena OLAP, runner Medallón y minería estadística compartida. |
| `vaaet-ml` (`vaaet_ml`) | `vaaet-ml/src/vaaet_ml/` | Python, pandas, DVC | Datasets, snapshots, input locks, holdouts, entrenamiento, evaluación *read-only* $1..N$ y adaptadores Colab Web ↔ VS Code / R2. |
| Notebooks | `vaaet-ml/notebooks/` | Jupyter / VS Code + Colab | Presentación delgada (≤ 20 celdas) que invoca las etapas de `vaaet_ml.workflows`: 4 notebooks vigentes, evolucionando a 5 (`01_`..`05_`) en `SPEC-02` (`ADR-0040`, `ADR-0044`). |
| Contratos | `contracts/` | YAML | `metrics.yml` y `sources.yml` como fuente única para la API, dashboards y notebooks (`ADR-0039`). |
| `vaaet-app` | `vaaet-app/` | Reservado (target: Django + Django Ninja y React SPA, ADR-0049) | Sin código ni dependencias aún; diseño normativo en [application-architecture.md](application-architecture.md), [design.md](design.md), `ADR-0037`, `ADR-0040` y `ADR-0049`. |
| Bases de datos | `postgres-oltp` / `postgres-olap` | PostgreSQL 17 (2 contenedores en Compose, *planificado*) | OLTP transaccional aislado del almacén analítico Medallón (`ADR-0039`). |

### Arquitectura interna de los componentes

Cada componente es un **monolito modular por capas** (entrypoints → aplicación → dominio ← infraestructura) con **Pipe-and-Filter** donde hay flujo de datos por etapas: visión (streaming síncrono por frame, vigente), inferencia (cadena funcional, vigente) y workflows del laboratorio (batch por etapas, *planificado*). El detalle por componente, la estructura de `vaaet-app/api` y `vaaet-app/web`, el worker, SSE, la materialización del bundle y la toolchain uv + pnpm viven en [ADR-0044](adr/0044-internal-layered-modular-architecture.md); las dependencias entre capas se verifican con import-linter y ESLint (*planificado*).

### Pipeline interno de visión y vistas calibradas

`vaaet.vision.analysis.analyze_video()` es el límite común entre adquisición e inferencia. Ejecuta filtros síncronos y ordenados (`FramePacket → PerceptionPacket → TrackingPacket → MotionPacket → RenderedFramePacket`) sobre una única sesión por clip y expone métricas inmutables en `VideoAnalysisResult.metrics` (`PipelineMetrics`).

Un `VideoViewPlan` opcional permite declarar tramos offline de cámara o zoom mediante perfiles `CameraCalibration` locales; cada transición o hueco > 90 s cambia `continuity_id`, reinicia el estado temporal y descarta minutos mixtos (`RN-02`). Detalle operativo en la [guía de calibración multi-vista](operations/multi-view-calibration-guide.md).

## 6. Conceptos transversales

- **Carga segura de bundles (`manifest-first`)**: `TrafficStateEngine` y `load_traffic_bundle()` validan `model-manifest.json`, `input_policy` y checksums SHA-256 antes de deserializar binarios (`RN-06`).
- **Continuidad e identidad inmutable**: `continuity_id` separa tramos físicos continuos y `model_revision` (SHA-256) identifica el bundle exacto (`ADR-0026`, `ADR-0027`).
- **Persistencia verificable y Medallón atómico**: perfiles PostgreSQL separados con TLS `verify-full`, comprobantes `persistence_receipts` en la misma transacción (`RN-12`, `RN-13`), aislamiento `postgres-oltp` / `postgres-olap`, cuarentena con causa, calidad bloqueante y swap atómico multi-tabla (`ADR-0039`).
- **Entrenamiento e HITL sin sesgo**: *Bootstrap* semilla de única vez (`SEED_BOOTSTRAP`) separado del reentrenamiento recurrente (`HITL_RETRAINING`) —ambos conectados directamente a PostgreSQL sin conversión de backups ni CSVs manuales (`ADR-0041`)—, **Memoria proxy decreciente** por clase (`300/300/100`), pasaje `float64` sin JSON intermedio (`RN-11`, `RN-13`), **Instantánea inmutable de entrenamiento** en Parquet en R2/S3 para versiones certificadas y Bandeja HITL web con **Triage prioritario** ciego hasta envío + **Muestreo ciego** (`RN-09`, `RN-10`).
- **Detector con variante de referencia y perfiles de ejecución** *(planificado)*: la telemetría usará una variante YOLO de referencia y un perfil explícito (`lab-gpu` en Colab, `demo-cpu` en la demo AWS) que sólo cambiará el motor de inferencia y se adoptará tras un control de equivalencia (`RN-15`, `ADR-0042`; implementación pendiente en `SPEC-12`).
- **Calidad automatizada**: GitHub Actions valida Python 3.10–3.13 en los tres paquetes, `pip check` (reemplazado por `uv sync --locked` en `T55`), Ruff, Pyright estricto, pytest (incluyendo integración PostgreSQL 17), compilación de notebooks, enlaces Markdown y ausencia de binarios ML en Git.

## 7. Riesgos y deuda técnica

- **Evidencia operacional pendiente**: los ~2.068 registros históricos son sólo para *bootstrap* piloto; falta holdout humano y *ground truth* de velocidad/detección para acreditar calidad productiva (ver [sesgos y limitaciones](ml/bias-and-limitations.md)).
- **Dependencia de GPU efímera**: Colab Free/Pro no garantiza acelerador ni duración de sesión; clips extensos requieren particionado manual.
- **Calibración manual offline**: los cambios de cámara/zoom no se detectan automáticamente y exigen `VideoViewPlan` local medido por el operador.
- **Deuda de capas conocida**: todavía no existe `vaaet_ml.workflows` y parte de la lógica de entrenamiento sigue escrita en celdas; se corrige en `T06`/`T07` (`02_train_seed_bootstrap`) y `T63` (`03_retrain_hitl_classifier`) (`SPEC-02`). Los contratos de capas de los tres componentes se verifican con `lint-imports` en CI.
- **Implementación de `postgres-olap` y `vaaet-app/`**: diseño aprobado en `ADR-0037`, `ADR-0039` y `ADR-0040`, pendiente de ejecución por fases según el [roadmap](roadmap.md) y cumplimiento previo del [checklist AGPL](governance/agpl-demo-release-checklist.md).

Decisiones: [índice de ADRs](adr/README.md) · Stack: [stack.md](stack.md) · App: [application-architecture.md](application-architecture.md) · UX/UI: [design.md](design.md) · Analítica Medallón: [analytics-architecture.md](analytics-architecture.md) · Diagramas: [índice de diagramas](diagrams/index.md).
