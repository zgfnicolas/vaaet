---
name: ml-lifecycle-tabular-mlp-python
description: Trabajar sobre el ciclo de vida del clasificador de estados de tránsito de VAAET — MLP Keras de tres estados sobre las 19 FEATURE_COLS, semilla con weak supervision vs reentrenamiento HITL con memoria proxy decreciente, holdout humano congelado, splits agrupados y temporales, balanceo ajustado sólo en train, calibración por temperatura y política de decisión (margen, histéresis, abstención, Accident sólo humano), métricas con bootstrap agrupado, gates de elegibilidad, input lock, informe de observabilidad, comparación Champion–Challenger read-only, bundle v3 manifest-first en DVC, drift por PSI y promoción manual con shadow mode. Fusiona y adapta las guías genéricas de ciclo de vida ML/DL y de MLP tabular. Usala siempre que se toque vaaet_ml.training, vaaet_ml.evaluation, vaaet_ml.metrics, el bundle, holdouts, calibración, umbrales, métricas del modelo o la decisión de promover, aunque no se diga "MLOps".
---

# Ciclo de vida del MLP tabular de VAAET

Guía operativa para agentes, derivada de SKL-MLOPS-001 v1.0 y SKL-MLP-TAB-001 v1.0, fusionadas y adaptadas al repo. El laboratorio ya implementa la mayor parte del ciclo. Esta skill dice **dónde vive cada pieza, qué no se toca y qué falta**; no reemplaza los contratos.

Fuentes canónicas (ante conflicto, mandan ellas): [`vaaet-ml/AGENTS.md`](../../../vaaet-ml/AGENTS.md), [`docs/ml/model-card.md`](../../../docs/ml/model-card.md), [`docs/ml/model-artifact-contract.md`](../../../docs/ml/model-artifact-contract.md), [`docs/ml/training-observability.md`](../../../docs/ml/training-observability.md), [`docs/ml/kpis.md`](../../../docs/ml/kpis.md), [`docs/ml/human-annotation-protocol.md`](../../../docs/ml/human-annotation-protocol.md), [`docs/ml/dvc-guide.md`](../../../docs/ml/dvc-guide.md), `docs/business-rules.md` (`RN-04` a `RN-13`), ADR-0014, ADR-0017, ADR-0018, ADR-0019, ADR-0021 (frontera core/laboratorio), ADR-0026, ADR-0027 y ADR-0031 a ADR-0036 (catálogo HITL).

Delegaciones: notebooks y Colab en `notebooks-jupyter-colab-engineering`; drift, EDA y minería de producción en `analytics-engineering-bi-python-ts`; etapas de inferencia en `pipes-and-filters-data-engineering-python-ts`; pruebas P0 en `critical-path-testing`; detector YOLO y perfiles de ejecución en `yolo-vehicle-detection-tracking-python` (ADR-0042, `RN-15`); velocidad y calibración en `trajectory-speed-estimation-cv-python`.

Prioridades: validez de la evaluación → seguridad operacional (`RN-05`) → valor sobre lo vigente → trazabilidad → costo → sofisticación.

## 0. Lo que ya está decidido (puertas de una vía)

| Pieza | Decisión | Cambiarla exige |
|---|---|---|
| Entradas | 19 `FEATURE_COLS`, nombre, orden y semántica (`RN-04`) | ADR + confirmación |
| Salidas aprendidas | `Normal`, `Reduced`, `Congested`; `Accident` sólo por validación humana (`RN-05`, ADR-0014) | ADR |
| Modelo | MLP Keras `Dense(64)+BN+Dropout(0.3) → Dense(32)+BN+Dropout(0.2) → Dense(3, softmax)` (`build_traffic_state_mlp`) | confirmación (`vaaet-ml/AGENTS.md`: "Ask") |
| Preprocesado | `StandardScaler` ajustado sólo con train, empaquetado en el bundle | ADR (bundle v3) |
| Artefacto | bundle v3: `.keras` + `feature_scaler.joblib` + `label_mapping.joblib` + manifiesto con SHA-256, calibración, umbrales, margen, histéresis | ADR |
| Validación de carga | *manifest-first* antes de cargar Keras o joblib (`RN-06`) | — |
| Registro | DVC con tags inmutables `model/pilot-*`, `model/candidate-*`, `model/prod-*` | ADR |
| Promoción | manual, con gates, holdout humano y shadow mode; nunca automática | ADR |

Las recetas genéricas de PyTorch, `torch.compile`, ONNX Runtime, OpenVINO, TensorRT, Optuna, MLflow, W&B, LightGBM/XGBoost/CatBoost, embeddings categóricos o RealMLP/TabM **no aplican**: el stack es TensorFlow/Keras y scikit-learn (`vaaet-core[inference]`), y las 19 features son numéricas. Incorporar cualquiera es una dependencia nueva con aprobación y, si toca el bundle, ADR.

## 1. Mapa del ciclo en el código

| Etapa | Dónde | Notas |
|---|---|---|
| Features | `vaaet.features` (core) | una sola implementación para entrenamiento y serving |
| Datos de entrenamiento | `vaaet_ml.data` (`datasets`, `hitl_catalog`, `seed_artifacts`, `training_input_lock`) | semilla una sola vez; HITL por catálogo publicado |
| Splits | `vaaet_ml.training.partitions` sobre `vaaet_ml.data.datasets.grouped_temporal_train_validation_test_split` | test: clips reales posteriores y congelados; validation: grupos completos; train: el resto, único con sintéticos |
| Holdout humano | `vaaet_ml.training.holdout*` | snapshot con checksums y fingerprint; sus clips nunca entran a train (ADR-0018) |
| Balanceo | `vaaet_ml.training.balancing`, `selection` | class weights con tope, oversampling moderado; sin SMOTE 1:1 |
| Supervisión | `vaaet_ml.training.lifecycle` | memoria proxy decreciente hasta 0 a 300/300/100 etiquetas humanas |
| Validación cruzada | `vaaet_ml.training.cross_validation` | `StratifiedGroupKFold`; escalado reiniciado por fold; sólo registros reales |
| Modelo | `vaaet_ml.training.modeling` | compila y valida forma |
| Métricas | `vaaet_ml.metrics` | F1-macro, error Normal↔Congested, ECE top-label, Brier, bootstrap agrupado, costo de confusión, política de decisión en validation |
| Elegibilidad | `vaaet_ml.training.eligibility` | gates sobre límites agrupados del 95 % |
| Calibración | `vaaet.calibration` (core), aplicada por la política del manifiesto | temperatura ajustada en validation |
| Bundle | `vaaet_ml.training.bundle_export`, `vaaet.artifacts`, `vaaet.artifact_validation` | manifiesto, `production_eligible`, `promotion_blockers` |
| Observabilidad | `vaaet_ml.training.observability`, `docs/ml/training-observability.md` | informe por corrida; no agrega gates |
| Comparación | `vaaet_ml.evaluation.champion_challenger` | read-only (`RN-08`); bootstrap pareado; sólo holdouts compatibles |
| Drift | `vaaet_ml.evaluation.drift` | PSI por feature contra la cohorte de referencia |

Antes de escribir una función nueva, buscá en esta tabla: casi todo ya existe.

## 2. Reglas duras

1. **Encuadre antes de mirar resultados**: los objetivos y gates de `docs/ml/model-card.md` §"Métricas y promoción" son el criterio. No se ajustan después de ver un candidato; si cambian, cambia el documento en un PR aparte.
2. **Sin fuga**: splits agrupados por clip y temporales; scaler, class weights, balanceo, calibración y selección de umbrales se aprenden sólo con su partición; el test se usa una vez por candidato.
3. **Semilla ≠ evidencia**: las métricas de un bundle semilla sólo miden fidelidad a la weak supervision; métricas de producción sólo sobre holdout humano real, agrupado y congelado (`RN-07`, ADR-0017/0018).
4. **Sin auto-ground-truth**: etiquetas humanas sólo con evidencia verificada (`RN-09`..`RN-11`); los sintéticos no revelan su origen ni entran a validation o test.
5. **Calibración y política**: los umbrales se aplican sobre probabilidades calibradas por temperatura; margen, histéresis y abstención viven en el manifiesto; una sospecha de incidente queda `Congested` con `accident_rule_triggered` (`RN-05`).
6. **Comparaciones con intervalos**: bootstrap agrupado por clip (nunca por fila: los minutos de un clip no son independientes), por clase y con el error Normal↔Congested como métrica de seguridad.
7. **Artefactos**: nunca cargar `.keras` o `.joblib` sin validar el manifiesto y sus SHA-256; sólo bundles del registro DVC propio. Nunca versionar binarios en Git.
8. **Reproducibilidad**: input lock antes del cómputo costoso; semillas declaradas; runtime declarado (versión de TensorFlow, GPU o CPU). Mismo lock = misma selección de datos; los pesos pueden variar por runtime.
9. **Promoción humana**: sin reentrenamiento programado ni promoción automática; `production_eligible` es condición necesaria, no suficiente.

## 3. Brechas frente a las guías genéricas (propuestas)

Cada una requiere aprobación; las que agregan dependencias o tocan el bundle, además, ADR.

| Brecha | Propuesta | Costo |
|---|---|---|
| **Sin línea base simple** en la comparación: hoy el candidato se mide contra gates y contra otros bundles MLP | Reportar en el informe de observabilidad una regresión logística multinomial y un `HistGradientBoostingClassifier` (ambos en scikit-learn, sin dependencias nuevas) entrenados con el mismo split, pesos y lock. Si el MLP no los supera con IC, es un hallazgo para la revisión humana, no un gate nuevo | bajo |
| Varianza entre semillas | Entrenar 3–5 semillas del mismo lock y reportar media y dispersión en el informe de observabilidad; no cambia el bundle ni agrega gates | cómputo |
| Monitoreo de producción | Drift por PSI sobre `telemetry_features` de la API contra el descriptor opcional `drift_reference` del manifiesto, calculado sobre train real al exportar, con el PSI compartido de `vaaet-core` (ADR-0047; hoy `vaaet_ml.evaluation.drift` compara cohortes que arma el llamador); tasa de abstención y de `accident_rule_triggered` por día (`SPEC-05`, `SPEC-08`) | planificado |
| Señales de calibración en producción | ECE y abstención sobre `effective_human_labels` de la muestra ciega. Esa muestra es uniforme sobre las ventanas **no priorizadas** (ADR-0052): estima los errores silenciosos fuera del triage, no la calibración global, y no alimenta el holdout ni sirve como evidencia de promoción Las ventanas ciegas vencidas sin validar (ADR-0058) se informan como no respuesta, no se descartan en silencio. | planificado (`SPEC-05`) |

## 4. Cómo trabajar cada tipo de cambio

**Cambio en datos o etiquetas** → regenerar el input lock, verificar que ningún clip del holdout entra a train, revisar el soporte por clase (`build_classification_support_table`) y si `Congested` alcanza 100 minutos de 20 episodios; si no, la clase sigue experimental.

**Cambio de hiperparámetros de entrenamiento** (épocas, batch, early stopping, pesos) → mismo lock, misma partición, presupuesto igual para las variantes comparadas; si se aprueba la propuesta de §3, reportar media y dispersión entre semillas; decidir sobre validation, nunca sobre test.

**Cambio en calibración o política de decisión** → ajustar sobre validation; reportar ECE, Brier, abstención, error Normal↔Congested y falsos candidatos por hora con límites del 95 %; el manifiesto registra los valores nuevos.

**Cambio en métricas o gates** → test que muestre el gate fallando con un caso construido; el documento de la model card y el código cambian juntos.

**Comparar candidatos** → `vaaet_ml.evaluation.champion_challenger` con el mismo holdout (fingerprint igual); si los holdouts difieren, la comparación no es automática y se dice.

**Análisis de errores** → casos que el candidato falla y el champion acertaba, por clase, franja horaria y calidad cinemática; repetir con estratos (Simpson, `analytics-engineering-bi-python-ts` §4).

## 5. Monitoreo y reentrenamiento

- Señales: PSI por feature (alerta `> 0,20` en `SPEC-05`), distribución de probabilidades y de abstención, tasa de `accident_rule_triggered`, ECE y F1-macro sobre etiquetas humanas de la muestra ciega. Son señales operativas para decidir si investigar; la evidencia para promover sigue siendo el holdout humano congelado (regla 3).
- Reentrenar es una decisión humana disparada por evidencia (drift sostenido, caída sobre etiquetas humanas, suficiente soporte HITL nuevo). Siempre pasa por el mismo arnés: lock, holdout, gates, comparación y shadow mode. Al armar el lote de un corte (`03_retrain_hitl_classifier`, `T63`), excluí las ventanas de clips del holdout congelado: la API no conoce el holdout y la Bandeja no las filtra (ADR-0053 §1).
- Rollback: cambiar `VAAET_MODEL_REVISION` a otro tag `model/prod-*` existente (ADR-0044 §6); los tags nunca se mueven.

## 6. Pruebas

| Prueba | Qué garantiza |
|---|---|
| Forma del modelo | `build_traffic_state_mlp` rechaza otra cantidad de features o salidas |
| Sin fuga | un clip del holdout o de test nunca aparece en train; el scaler se ajusta sólo con train |
| Sintéticos | nunca en validation ni test; su peso de `Congested` tiene tope |
| Memoria proxy | decrece hasta 0 en los umbrales de la model card y no altera el holdout |
| Bootstrap | intervalos agrupados por clip; misma semilla, mismo resultado |
| Calibración | la temperatura no cambia el ranking; ECE con caso conocido |
| Política | `Accident` nunca sale automáticamente; histéresis y margen con secuencias construidas |
| Gates | cada gate de elegibilidad falla con su caso |
| Bundle | manifiesto alterado, SHA-256 distinto o `latest` se rechazan antes de deserializar |
| Champion–Challenger | no crea `pipeline_run` ni escribe (`RN-08`): hoy sólo hay un control estático del notebook (`docs/testing.md`, `EVAL-01`), falta un test de comportamiento |

## 7. Antipatrones

Encuadre: ajustar gates después de ver el candidato · reportar métricas de la semilla como desempeño real · accuracy con clases desbalanceadas.

Datos: split aleatorio por fila · scaler o pesos ajustados con todos los datos · sintéticos en validation o test · cola de triage HITL como muestra representativa · holdout modificado sin generación nueva.

Modelo y decisión: cambiar la arquitectura "para probar" sin confirmación · umbral 0,5 por defecto · probabilidades sin calibrar · `Accident` como clase aprendida.

Evaluación: bootstrap por fila · comparar candidatos con holdouts distintos · tocar test varias veces.

Producción: cargar joblib sin manifiesto · tag `latest` · mover un tag publicado · promover sin shadow mode · reentrenar por calendario.

## 8. Definition of Done

- El cambio cita qué pieza de la tabla §1 toca y qué contrato de §0 respeta.
- Lock, holdout (fingerprint) y semillas registrados; sin fuga probada.
- Métricas con intervalos agrupados, por clase, con error Normal↔Congested, ECE y falsos por hora.
- Calibración y política en el manifiesto; `Accident` sólo humano.
- Model card y documentos de `docs/ml/` actualizados si cambió el criterio, el modelo o el bundle.
- Validaciones manuales (GPU, Colab, DVC remoto) declaradas como pendientes si no se ejecutaron.
