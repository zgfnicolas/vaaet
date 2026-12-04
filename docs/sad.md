# Arquitectura de software (SAD) — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-04

Este documento describe la arquitectura implementada y la frontera objetivo aprobada del monorepo VAAET usando la estructura reducida de **arc42** y diagramas **C4 (niveles 1 y 2)**. Las decisiones individuales viven en [`adr/README.md`](adr/README.md), el stack y entornos en [`stack.md`](stack.md), el diseño funcional web en [`web-app-design.md`](web-app-design.md) y el vocabulario canónico en [`GLOSSARY.md`](../GLOSSARY.md).

---

## 1. Objetivos de calidad

En orden de prioridad (ver [RNF en el PRD](prd.md)):

1. **Integridad y conservadurismo operacional**: los datos numéricos preservan `float64`, la validación *manifest-first* precede toda deserialización de modelos y `Accident` nunca se publica automáticamente (`RN-05`, `RN-06`).
2. **Portabilidad y desacoplamiento**: `vaaet-core` es independiente de PostgreSQL, DVC, Drive, R2 y notebooks; `vaaet-persistence` depende sólo del core base (`ADR-0021`, `ADR-0028`).
3. **Seguridad y mínimo privilegio**: secretos fuera de Git y celdas, perfiles SQL separados por workflow y credenciales administrativas fuera de Colab y de la futura API (`RN-12`).
4. **Trazabilidad reproducible**: linaje completo entre raw, 19 features, predicciones, comprobantes transaccionales, revisiones HITL *append-only* y revisiones de bundle (`model_revision`).

## 2. Restricciones

- **Runtime**: Python 3.10–3.13; ejecución del laboratorio en Google Colab (web o vía extensión oficial `Google.colab` en VS Code) con GPU gestionada y no garantizada.
- **Pipeline de visión**: procesamiento finito *Pipe-and-Filter* síncrono y ordenado sin colas ni concurrencia implícita (`RN-03`).
- **Frontera `vaaet-app/`**: reservada sin código ejecutable hasta iniciar la fase correspondiente del [roadmap](roadmap.md); el serving con Ultralytics YOLO exige cumplir la vía pública `AGPL-3.0-only` o licencia Enterprise (`RN-14`, `ADR-0022`).
- **Activos privados y fuentes externas**: videos SISE, calibraciones locales, credenciales y binarios `.pt`/`.keras`/`.joblib` no se versionan en Git ni se exponen en demos públicas; queda descartado el scraping de YouTube en la nube (`ADR-0037`).

## 3. Contexto (C4 nivel 1)

```mermaid
flowchart LR
    OP["Operador / Monitoreo"] --> APP["vaaet-app (Planificada:\nNext.js + FastAPI)"]
    REV["Revisor HITL"] --> APP
    ENG["Analista / Ing. Datos e IA"] --> APP
    ENG --> LAB["Laboratorio vaaet-ml\n(4 Notebooks VS Code / Colab)"]
    ADM["Administrador DB"] --> DB[("PostgreSQL 14+ (vaaet-db-v3)\nOLTP + vaaet_analytics ROLAP")]

    LAB --> COLAB["Google Colab (Runtime GPU efímero)"]
    LAB --> HUB["Ultralytics Hub (Pesos YOLO en runtime)"]
    LAB -. "opt-in por perfil" .-> DB
    LAB -. "bundles v3 atómicos" .-> R2["Cloudflare R2 (DVC vaaet-registry)"]
    APP -. "roles propios" .-> DB
    APP -. "bundle v3 validado" .-> R2
```

## 4. Estrategia de solución

VAAET adopta un **monorepo de tres paquetes Python instalables y una frontera de aplicación planificada**:

- **Core portable (`vaaet-core` → `vaaet`)**: percepción, cinemática, telemetría por minuto, 19 `FEATURE_COLS`, política de estados, carga segura del bundle v3 y futura exportación síncrona de trazas por cuadro (`FrameOverlay`).
- **Persistencia compartida (`vaaet-persistence` → `vaaet_persistence`)**: contratos de configuración, conexiones TLS, SQL cualificado, auditoría, comprobantes, migraciones Alembic y futuro esquema analítico `vaaet_analytics` (`ADR-0038`).
- **Laboratorio MLOps (`vaaet-ml` → `vaaet_ml`)**: cuatro notebooks orquestadores (recolección, entrenamiento `SEED_BOOTSTRAP`/`HITL_RETRAINING`, inferencia y evaluación *read-only* $1..N$), datasets, catálogo HITL, módulos estadísticos clásicos y adaptadores Colab/DVC-R2.
- **Frontera de aplicación (`vaaet-app/`, planificada según `ADR-0037`)**: backend FastAPI (`/api/v1` + SSE) que instala únicamente `vaaet-core` y `vaaet-persistence` (nunca `vaaet-ml`), más frontend Next.js con `<canvas>` HUD, Bandeja HITL sin sesgo y tablero ROLAP/estadístico.

## 5. Contenedores (C4 nivel 2)

```mermaid
flowchart TB
    NB["4 Notebooks (VS Code + Colab)"] --> ML["vaaet-ml (laboratorio Python)"]
    ML --> CORE["vaaet-core (percepción, 19 features, bundle v3)"]
    ML --> PERS["vaaet-persistence (SQLAlchemy + Alembic)"]
    PERS --> CORE
    PERS --> PG[("PostgreSQL 14+\nOLTP + vaaet_analytics")]
    ML -. "DVC CLI" .-> R2[("Cloudflare R2\nvaaet-registry")]

    NEXT["Next.js Web (Planificado)"] -. "/api/v1 + SSE" .-> API["FastAPI + VideoSourcePort (Planificado)"]
    API -. "futuro" .-> CORE
    API -. "futuro" .-> PERS
```

| Contenedor / Paquete | Ruta | Tecnología | Responsabilidad y límites |
|---|---|---|---|
| `vaaet-core` (`vaaet`) | `vaaet-core/src/vaaet/` | Python, OpenCV, Ultralytics, TF/Keras, scikit-learn | Visión, telemetría, 19 features, política temporal e inferencia *manifest-first*. No importa `vaaet_ml`, DB, DVC, R2 ni Drive. |
| `vaaet-persistence` (`vaaet_persistence`) | `vaaet-persistence/src/vaaet_persistence/` | SQLAlchemy, psycopg2, Alembic | Perfiles de mínimo privilegio, operaciones idempotentes, comprobantes y única autoridad DDL (incluyendo futuro `vaaet_analytics`). |
| `vaaet-ml` (`vaaet_ml`) | `vaaet-ml/src/vaaet_ml/` | Python, pandas, SciPy, Statsmodels, DVC | Datasets, snapshots, input locks, holdouts, entrenamiento, evaluación *read-only* y adaptadores Colab/R2. |
| Notebooks | `vaaet-ml/notebooks/` | Jupyter / VS Code + Colab | Orquestación lineal de exactamente 4 workflows (recolección, entrenamiento, inferencia, evaluación). |
| `vaaet-app` | `vaaet-app/` | Reservado (target: FastAPI + Next.js) | Sin código ni dependencias aún; diseño normativo en [web-app-design.md](web-app-design.md) y `ADR-0037`. |
| Base de datos | Esquemas `vaaet_*` | PostgreSQL 14+ (instancia única) | Raw, features, predicciones, validaciones HITL *append-only*, linaje operacional y futuro esquema ROLAP `vaaet_analytics` (`ADR-0038`). |

### Pipeline interno de visión y vistas calibradas

`vaaet.vision.analysis.analyze_video()` es el límite común entre adquisición e inferencia. Ejecuta filtros síncronos y ordenados (`FramePacket → PerceptionPacket → TrackingPacket → MotionPacket → RenderedFramePacket`) sobre una única sesión por clip y expone métricas inmutables en `VideoAnalysisResult.metrics` (`PipelineMetrics`).

Un `VideoViewPlan` opcional permite declarar tramos offline de cámara o zoom mediante perfiles `CameraCalibration` locales; cada transición o hueco > 90 s cambia `continuity_id`, reinicia el estado temporal y descarta minutos mixtos (`RN-02`). Detalle operativo en la [guía de calibración multi-vista](operations/multi-view-calibration-guide.md).

## 6. Conceptos transversales

- **Carga segura de bundles (`manifest-first`)**: `TrafficStateEngine` y `load_traffic_bundle()` validan `model-manifest.json`, `input_policy` y checksums SHA-256 antes de deserializar binarios (`RN-06`).
- **Continuidad e identidad inmutable**: `continuity_id` separa tramos físicos continuos y `model_revision` (SHA-256) identifica el bundle exacto (`ADR-0026`, `ADR-0027`).
- **Persistencia verificable y analítica sin duplicar motores**: perfiles PostgreSQL separados con TLS `verify-full` recomendado, `pipeline_runs` redactado, comprobantes `persistence_receipts` en la misma transacción (`RN-12`, `RN-13`) y esquema analítico ROLAP `vaaet_analytics` intra-PostgreSQL (`ADR-0038`).
- **Entrenamiento e HITL sin sesgo**: `SEED_BOOTSTRAP` y `HITL_RETRAINING` convergen registrando un *training input lock*; el pasaje OLTP → MLP conserva `float64` sin JSON intermedio (`typed-csv-v1` / Parquet); la futura bandeja web aplica **Triage prioritario** ciego hasta envío más **Muestreo ciego** (`RN-09`..`RN-11`).
- **Calidad automatizada**: GitHub Actions valida Python 3.10–3.13 en los tres paquetes, `pip check`, Ruff, Pyright estricto, pytest (incluyendo integración PostgreSQL 17), compilación de los 4 notebooks, enlaces Markdown y ausencia de binarios ML en Git.

## 7. Riesgos y deuda técnica

- **Evidencia operacional pendiente**: los ~2.068 registros históricos son sólo para *bootstrap* piloto; falta holdout humano y *ground truth* de velocidad/detección para acreditar calidad productiva (ver [sesgos y limitaciones](ml/bias-and-limitations.md)).
- **Dependencia de GPU efímera**: Colab Free/Pro no garantiza acelerador ni duración de sesión; clips extensos requieren particionado manual.
- **Calibración manual offline**: los cambios de cámara/zoom no se detectan automáticamente y exigen `VideoViewPlan` local medido por el operador.
- **Implementación de `vaaet-app/` y `vaaet_analytics`**: diseño aprobado en `ADR-0037` y `ADR-0038`, pendiente de ejecución por fases según el [roadmap](roadmap.md) y cumplimiento previo del [checklist AGPL](governance/agpl-demo-release-checklist.md).

Decisiones históricas y vigentes: [índice de ADRs](adr/README.md) · Stack y entornos: [stack.md](stack.md) · Diseño web: [web-app-design.md](web-app-design.md) · Diagramas complementarios: [índice de diagramas](diagrams/index.md).
