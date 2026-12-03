# Arquitectura de software (SAD) — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-03

Este documento describe la arquitectura implementada del monorepo VAAET usando la
estructura reducida de **arc42** y diagramas **C4 (niveles 1 y 2)**. Las
decisiones individuales viven en [`adr/README.md`](adr/README.md).

---

## 1. Objetivos de calidad

En orden de prioridad (ver [RNF en el PRD](prd.md)):

1. **Integridad y conservadurismo operacional**: los datos numéricos preservan `float64`, la validación *manifest-first* precede toda deserialización de modelos y `Accident` nunca se publica automáticamente (`RN-05`, `RN-06`).
2. **Portabilidad y desacoplamiento**: `vaaet-core` es independiente de PostgreSQL, DVC, Drive y notebooks; `vaaet-persistence` depende sólo del core base (`ADR-0021`, `ADR-0028`).
3. **Seguridad y mínimo privilegio**: secretos fuera de Git y celdas, perfiles SQL separados por workflow y credenciales administrativas fuera de Colab (`RN-12`).
4. **Trazabilidad reproducible**: linaje completo entre raw, 19 features, predicciones, comprobantes transaccionales, revisiones HITL *append-only* y revisiones de bundle (`model_revision`).

## 2. Restricciones

- **Runtime**: Python 3.10–3.13; ejecución batch en Google Colab Free/Pro con GPU gestionada y no garantizada.
- **Pipeline de visión**: procesamiento finito *Pipe-and-Filter* síncrono y ordenado sin colas ni concurrencia implícita (`RN-03`).
- **Frontera reservada**: `vaaet-app/` no contiene código ni endpoints; el serving con Ultralytics YOLO exige cumplir la vía pública `AGPL-3.0-only` o licencia Enterprise (`RN-14`).
- **Activos privados**: videos, calibraciones locales, credenciales y binarios `.pt`/`.keras`/`.joblib` no se versionan con Git.

## 3. Contexto (C4 nivel 1)

```mermaid
flowchart LR
    OP["Operador / Analista"] --> VAAET["Sistema VAAET (Monorepo + Notebooks Colab)"]
    INV["Investigador ML"] --> VAAET
    REV["Revisor HITL"] --> VAAET
    ADM["Administrador DB"] --> DB[("PostgreSQL 14+ (Opcional)")]

    VAAET --> COLAB["Google Colab (Runtime GPU efímero)"]
    VAAET --> HUB["Ultralytics Hub (Pesos YOLO en runtime)"]
    VAAET -. "opt-in por perfil" .-> DB
    VAAET -. "snapshots / HITL / holdouts" .-> DRIVE["Google Drive"]
    VAAET -. "bundles v3 atómicos" .-> DVC["Remoto DVC (vaaet-registry)"]
```

## 4. Estrategia de solución

VAAET adopta un **monorepo de tres paquetes Python instalables y una frontera reservada**:

- **Core portable (`vaaet-core` → `vaaet`)**: percepción, cinemática, telemetría por minuto, 19 `FEATURE_COLS`, política de estados y carga segura del bundle v3.
- **Persistencia compartida (`vaaet-persistence` → `vaaet_persistence`)**: contratos de configuración, conexiones TLS, SQL cualificado, auditoría, comprobantes y migraciones Alembic.
- **Laboratorio MLOps (`vaaet-ml` → `vaaet_ml`)**: cuatro notebooks orquestadores (recolección, entrenamiento `SEED_BOOTSTRAP`/`HITL_RETRAINING`, inferencia y evaluación *read-only*), datasets, catálogo HITL y adaptadores Colab/DVC.
- **Frontera futura (`vaaet-app/`)**: reservada para una eventual API HTTP versionada que consumirá `vaaet-core` y `vaaet-persistence`, nunca `vaaet-ml`.

## 5. Contenedores (C4 nivel 2)

```mermaid
flowchart TB
    NB["Notebooks Colab (vaaet-ml/notebooks/)"] --> ML["vaaet-ml (laboratorio Python)"]
    ML --> CORE["vaaet-core (percepción, 19 features, bundle v3)"]
    ML --> PERS["vaaet-persistence (SQLAlchemy + Alembic)"]
    PERS --> CORE
    PERS --> PG[("PostgreSQL 14+")]
    ML -. "DVC CLI" .-> DVC[("vaaet-registry")]
    APP["vaaet-app (Reservado)"] -. "futuro" .-> CORE
    APP -. "futuro" .-> PERS
```

| Contenedor / Paquete | Ruta | Tecnología | Responsabilidad y límites |
|---|---|---|---|
| `vaaet-core` (`vaaet`) | `vaaet-core/src/vaaet/` | Python, OpenCV, Ultralytics, TF/Keras, scikit-learn | Visión, telemetría, 19 features, política temporal e inferencia manifest-first. No importa `vaaet_ml`, DB, DVC ni Drive. |
| `vaaet-persistence` (`vaaet_persistence`) | `vaaet-persistence/src/vaaet_persistence/` | SQLAlchemy, psycopg2, Alembic | Perfiles de mínimo privilegio, operaciones idempotentes, comprobantes y única autoridad DDL. |
| `vaaet-ml` (`vaaet_ml`) | `vaaet-ml/src/vaaet_ml/` | Python, pandas, DVC, ipywidgets | Datasets, snapshots, input locks, holdouts, entrenamiento, evaluación read-only y adaptadores Colab. |
| Notebooks Colab | `vaaet-ml/notebooks/` | Jupyter / Colab | Orquestación lineal de los 4 workflows (recolección, entrenamiento, inferencia, evaluación). |
| `vaaet-app` | `vaaet-app/` | Reservado | Sin código, framework ni dependencias en esta etapa. |
| Base de datos (opcional) | Esquemas `vaaet_*` | PostgreSQL 14+ | Raw, features, predicciones, validaciones HITL append-only y linaje operacional. |

### Pipeline interno de visión y vistas calibradas

`vaaet.vision.analysis.analyze_video()` es el límite común entre adquisición e inferencia. Ejecuta filtros síncronos y ordenados (`FramePacket → PerceptionPacket → TrackingPacket → MotionPacket → RenderedFramePacket`) sobre una única sesión por clip y expone métricas inmutables en `VideoAnalysisResult.metrics` (`PipelineMetrics`).

Un `VideoViewPlan` opcional permite declarar tramos offline de cámara o zoom mediante perfiles `CameraCalibration` locales; cada transición o hueco > 90 s cambia `continuity_id`, reinicia el estado temporal y descarta minutos mixtos (`RN-02`). Detalle operativo en la [guía de calibración multi-vista](operations/multi-view-calibration-guide.md).

## 6. Conceptos transversales

- **Carga segura de bundles (`manifest-first`)**: `TrafficStateEngine` y `load_traffic_bundle()` validan `model-manifest.json`, `input_policy` y checksums SHA-256 antes de deserializar binarios (`RN-06`).
- **Continuidad e identidad inmutable**: `continuity_id` separa tramos físicos continuos y `model_revision` (SHA-256) identifica el bundle exacto (`ADR-0026`, `ADR-0027`).
- **Persistencia verificable y redacción**: cuatro perfiles PostgreSQL (`collection`, `inference`, `training`, `review`) con TLS `verify-full` recomendado; `pipeline_runs` registra `error_category` sin secretos ni DSN y `persistence_receipts` prueba cada escritura en su misma transacción (`RN-12`, `RN-13`).
- **Entrenamiento e HITL**: `SEED_BOOTSTRAP` y `HITL_RETRAINING` convergen antes del split registrando un *training input lock*; los paquetes HITL usan `typed-csv-v1` y exigen auditoría verificada antes de entrenar (`RN-10`, `RN-11`).
- **Calidad automatizada**: GitHub Actions valida Python 3.10–3.13 en los tres paquetes, `pip check`, Ruff, Pyright estricto, pytest (incluyendo integración PostgreSQL 17), compilación de los 4 notebooks, enlaces Markdown y ausencia de binarios ML en Git.

## 7. Riesgos y deuda técnica

- **Evidencia operacional pendiente**: los ~2.068 registros históricos son sólo para *bootstrap* piloto; falta holdout humano y ground truth de velocidad/detección para acreditar calidad productiva (ver [sesgos y limitaciones](ml/bias-and-limitations.md)).
- **Dependencia de GPU efímera**: Colab Free/Pro no garantiza acelerador ni duración de sesión; clips extensos requieren particionado manual.
- **Calibración manual offline**: los cambios de cámara/zoom no se detectan automáticamente y exigen `VideoViewPlan` local medido por el operador.
- **Frontera web pendiente**: `vaaet-app/` permanece reservado hasta definir contrato HTTP versionado, storage, workers y cumplimiento de licencia YOLO.

Decisiones históricas y vigentes: [índice de ADRs](adr/README.md) · Diagramas complementarios: [índice de diagramas](diagrams/index.md).
