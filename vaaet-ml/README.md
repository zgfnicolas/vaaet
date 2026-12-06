# VAAET ML 4.9.3

Laboratorio MLOps batch de VAAET (import `vaaet_ml`). Consume el core portable
(`vaaet`) y la persistencia compartida (`vaaet_persistence`) para orquestar
adquisición, entrenamiento, inferencia y evaluación en Google Colab.

## Contenido

- `notebooks/data-collection/collect_traffic_telemetry.ipynb`: recolección opcional de video a telemetría raw.
- `notebooks/training/train_traffic_state_classifier.ipynb`: ingeniería de 19 features (`SEED_BOOTSTRAP` / `HITL_RETRAINING`) y exportación de bundle v3.
- `notebooks/inference/analyze_traffic_video.ipynb`: video anotado, clasificación conservadora y revisión HITL opcional.
- `notebooks/evaluation/evaluate_models_and_eda.ipynb`: auditoría *read-only* Champion--Challenger sobre holdout congelado (no crea `pipeline_run` ni promociona modelos).
- `src/vaaet_ml/`: datos, catálogo HITL, input locks, entrenamiento, evaluación y adaptadores Colab/DVC.
- `data/sample/`: ejemplos pequeños, anónimos y aptos para Git.

## Instalación y validación local

Requiere Python 3.10–3.13. Instalar en orden desde `vaaet-ml/`:

```bash
python -m pip install -e "../vaaet-core[vision,inference,dev]"
python -m pip install -e "../vaaet-persistence[admin,dev]"
python -m pip install -e ".[training,evaluation,visualization,database,dev]"
ruff check src tests scripts
lint-imports
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short -m "not postgres"
```

## Referencias

- [Índice documental](../docs/index.md) · [Guía de Google Colab](../docs/operations/colab-guide.md) · [Presets de notebooks](../docs/operations/notebook-configuration.md)
- [Contrato del bundle v3](../docs/ml/model-artifact-contract.md) · [Model card](../docs/ml/model-card.md) · [Guía DVC](../docs/ml/dvc-guide.md)
- [Guía PostgreSQL](../docs/operations/postgresql-guide.md) · [ADRs](../docs/adr/README.md) · [Licencias de terceros](../docs/governance/third-party-licenses.md)
