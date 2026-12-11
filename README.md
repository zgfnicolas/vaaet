# VAAET — Video Advanced Analysis of Traffic

[![CI](https://github.com/zgfnicolas/vaaet/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/zgfnicolas/vaaet/actions/workflows/ci.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/Python-3.10--3.13-3776AB?logo=python&logoColor=white)](vaaet-core/pyproject.toml)
[![Licencia AGPL-3.0-only](https://img.shields.io/badge/licencia-AGPL--3.0--only-blue.svg)](LICENSE)

Monorepo de visión artificial y MLOps que convierte videos de tránsito vehicular en telemetría por minuto, estados conservadores de circulación y evidencia revisable por una persona. Caso de estudio actual: Puente General Manuel Belgrano.

> **Estado actual:** laboratorio ML con procesamiento batch en Google Colab; no es un sistema autónomo de seguridad ni existe API o Web App implementada (`vaaet-app/` permanece reservado).

## Funcionalidades principales

- Detección YOLO 11, tracking SORT y estimación de velocidad *physics-first* por ventanas completas de un minuto.
- Construcción contractual de 19 `FEATURE_COLS` y clasificación MLP en `Normal`, `Reduced` y `Congested` (`Accident` requiere confirmación humana).
- Segmentación opcional multi-vista calibrada (`VideoViewPlan`), bundle v3 validado *manifest-first* y ciclo de mejora Human-in-the-Loop (HITL).
- Persistencia PostgreSQL opcional con perfiles de mínimo privilegio, comprobantes transaccionales y registro de bundles en DVC (`vaaet-registry`).

## Arquitectura y stack

| Componente | Responsabilidad | Stack principal |
|---|---|---|
| [`vaaet-core/`](vaaet-core/README.md) (`vaaet`) | Percepción, telemetría, 19 features, política temporal e inferencia portable | Python 3.10–3.13 (3.12–3.13 desde `T62`, ADR-0050), OpenCV, YOLO 11, TF/Keras, scikit-learn |
| [`vaaet-persistence/`](vaaet-persistence/README.md) (`vaaet_persistence`) | Configuración, consultas, escrituras idempotentes, auditoría y migraciones | PostgreSQL 17, SQLAlchemy, psycopg2, Alembic |
| [`vaaet-ml/`](vaaet-ml/README.md) (`vaaet_ml`) | Cuatro notebooks Colab, entrenamiento, evaluación read-only, HITL y DVC | Google Colab, pandas, DVC, ipywidgets |
| [`vaaet-app/`](vaaet-app/README.md) | Frontera reservada para futura API HTTP y Web App | Sin código ni dependencias aún |

## Inicio rápido

### En Google Colab (recomendado)

Cada notebook instala `vaaet-core`, `vaaet-persistence` y `vaaet-ml` en orden dentro del runtime efímero (ver [guía de Colab](docs/operations/colab-guide.md)):

| Workflow | Notebook | Entrada principal |
|---|---|---|
| **Recolección** | [collect_traffic_telemetry.ipynb](https://colab.research.google.com/github/zgfnicolas/vaaet/blob/main/vaaet-ml/notebooks/data-collection/collect_traffic_telemetry.ipynb) | Video MP4 (60 s para primera fila) |
| **Entrenamiento** | [train_traffic_state_classifier.ipynb](https://colab.research.google.com/github/zgfnicolas/vaaet/blob/main/vaaet-ml/notebooks/training/train_traffic_state_classifier.ipynb) | Telemetría raw o catálogo HITL |
| **Inferencia** | [analyze_traffic_video.ipynb](https://colab.research.google.com/github/zgfnicolas/vaaet/blob/main/vaaet-ml/notebooks/inference/analyze_traffic_video.ipynb) | Video MP4 + bundle v3 válido |
| **Evaluación (read-only)** | [evaluate_models_and_eda.ipynb](https://colab.research.google.com/github/zgfnicolas/vaaet/blob/main/vaaet-ml/notebooks/evaluation/evaluate_models_and_eda.ipynb) | Dos bundles + holdout congelado |

### Local (Python 3.10–3.13; 3.12–3.13 desde `T62`, ADR-0050)

```bash
git clone https://github.com/zgfnicolas/vaaet.git
cd vaaet
python -m venv .venv && source .venv/bin/activate
python -m pip install -e "./vaaet-core[vision,inference,dev]"
python -m pip install -e "./vaaet-persistence[admin,dev]"
python -m pip install -e "./vaaet-ml[training,evaluation,visualization,database,dev]"
python -m pip check
```

## Documentación

- **Negocio**: [PRD](docs/prd.md) · [Roles y permisos](docs/roles.md) · [Reglas de negocio](docs/business-rules.md)
- **Técnico**: [Arquitectura (SAD)](docs/sad.md) · [Modelo de datos](docs/data-model.md) · [ADRs](docs/adr/README.md) · [Contrato del bundle](docs/ml/model-artifact-contract.md) · [Model card](docs/ml/model-card.md)
- **Operación**: [Google Colab](docs/operations/colab-guide.md) · [PostgreSQL](docs/operations/postgresql-guide.md) · [DVC](docs/ml/dvc-guide.md) · [Pruebas](docs/testing.md)
- **Gestión y agentes**: [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · [Roadmap](docs/roadmap.md) · [AGENTS.md](AGENTS.md) · [SECURITY.md](SECURITY.md) · [SUPPORT.md](SUPPORT.md) · [Índice completo](docs/index.md)

## Estado

En desarrollo — `vaaet-core 0.2.2` · `vaaet-persistence 0.3.3` · `vaaet-ml 4.9.3` (ver [roadmap](docs/roadmap.md)).

## Licencia

[AGPL-3.0-only](LICENSE). El extra `vaaet-core[vision]` incorpora Ultralytics YOLO; una demo pública requiere cumplir el [checklist AGPL](docs/governance/agpl-demo-release-checklist.md) y una aplicación privada o comercial requiere licencia Ultralytics Enterprise fuera de Git (ver [licencias de terceros](docs/governance/third-party-licenses.md)).
