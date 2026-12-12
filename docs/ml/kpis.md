<!-- context: VAAET/docs/ml/kpis.md — Métricas de rendimiento y validación.
Complementa docs/prd.md (requisitos) y docs/ml/bias-and-limitations.md (limitaciones). -->

# Métricas de rendimiento (KPIs) — VAAET

> **Importante:** los objetivos listados aquí son **metas declaradas** pendientes de validación con *ground truth* real (salvo la invariante de `0` estados `Accident` automáticos).

## 1. Matriz de KPIs

| Área | KPI | Objetivo | Método de medición | Estado actual |
|---|---|---|---|---|
| **Detección** | F1-Score vehicular | `>= 0.97` | Matching por frame (`IoU > 0.5`) vs. anotación manual | Pendiente de benchmark anotado |
| **Velocidad** | Error Absoluto Medio (MAE) | `< 5 km/h` | `(1/n) * Σ \|Real - Predicha\|` contra radar o GPS | Pendiente de referencia real |
| **Tracking** | Cambios de ID (ID switches) | Minimizar (~0) | Conteo de cambios de identidad SORT por video | Pendiente de ground truth |
| **Eficiencia** | Throughput (FPS) | Variable | `frames / tiempo` según modelo YOLO y GPU Colab | No publicado |
| **Estacionarios** | Precisión de `is_stationary()` | Alta | TPR / FPR frente a vehículos detenidos reales | Validado cualitativamente |
| **Clasificación** | F1-macro MLP (`0..2`) | `>= 0.88` | `f1_score(..., average='macro')` sobre holdout humano | Pendiente de holdout suficiente |
| **Clasificación** | Precisión y recall por clase (`Normal`/`Reduced`/`Congested`) | Umbrales de promoción en [model-card.md](model-card.md#métricas-y-promoción) (fuente canónica) | Evaluación con intervalos y soporte mínimo por episodio | Congested requiere `>= 100` min / 20 episodios reales |
| **Calibración** | ECE (Expected Calibration Error) | `<= 0.05` | Registrado con temperatura y Brier en bundle v3 | Evaluado por candidato en bundle |
| **Incidentes** | Estados `Accident` automáticos | `0` | Invariante contractual y constraint SQL (`RN-05`) | Vigente |
| **Incidentes** | Candidatos falsos de incidente | `< 1 / 100 h` | Revisión HITL negativa acumulada (~300 h) | Preliminar |

## 2. Fronteras de confusión esperadas

- `Normal ↔ Reduced`: frontera difusa cerca de `40 km/h`.
- `Congested ↔ Reduced`: frontera difusa cerca de `5 km/h`.
- `Normal ↔ Congested`: transición directa automática prohibida por política temporal (`<= 1%` objetivo en matriz de confusión).
- `Accident`: sin casos reales en entrenamiento; no se calcula recall automático y sólo se mide tasa de candidatos falsos y confirmación humana.

## 3. Prerrequisitos para validar en campo

1. **Clip representativo de prueba**: 2–5 minutos del Puente General Manuel Belgrano no utilizado en entrenamiento.
2. **Anotación manual y protocolo**: etiquetado con CVAT/VIA para bounding boxes e IDs, y revisión por ventanas siguiendo el [protocolo de anotación humana](human-annotation-protocol.md).
3. **Comparación objetiva**: script de matching (`IoU > 0.5`) para detección/tracking y mediciones externas (radar o GPS) para calibrar MAE de velocidad.
4. **Promoción**: revisar gates completos en [model card](model-card.md) y restricciones en [sesgos y limitaciones](bias-and-limitations.md).
