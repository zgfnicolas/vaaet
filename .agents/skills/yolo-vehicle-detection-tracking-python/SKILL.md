---
name: yolo-vehicle-detection-tracking-python
description: Trabajar sobre la detección y el seguimiento vehicular de VAAET con Ultralytics YOLO (vaaet.vision.detector, tracking, optical_flow, pipeline) — adaptador acotado y carga diferida, pesos COCO preentrenados con filtro de clases vehiculares, umbrales de confianza y NMS, variante de referencia yolo11m y perfiles de ejecución (lab-gpu, demo-cpu con OpenVINO, prod-gpu con TensorRT sólo documentado) con control de equivalencia contra FP32, licencia AGPL-3.0 o Enterprise, tracker por centroide sin mezclar tipos, compensación de movimiento de cámara, pipeline síncrono, privacidad de videos, métricas de detección y tracking, y evolución con gates (benchmark anotado por condiciones, ByteTrack, fine-tuning, YOLO26, FP16/INT8). Usala siempre que se toque detector.py, tracking.py, optical_flow.py, settings de YOLO, perfiles de ejecución, SPEC-12 o cualquier decisión sobre modelos de visión, aunque no se diga "YOLO".
---

# Detección y seguimiento vehicular con YOLO en VAAET

Guía operativa para agentes, derivada de SKL-DLV-YOLO-001 v1.0 y adaptada al repo. En VAAET, YOLO es un **sensor de conteo y trayectorias** que alimenta las 19 features. No es un producto de vigilancia en tiempo real.

Fuentes canónicas (ante conflicto, mandan ellas):
- [`docs/business-rules.md`](../../../docs/business-rules.md) (`RN-03`, `RN-14`, `RN-15`);
- ADR-0003 (SORT liviano), ADR-0022 (vía AGPL), ADR-0042 (perfiles, variante de referencia y control de equivalencia);
- [`docs/plans/2026-12-05-detector-efficiency-plan.md`](../../../docs/plans/2026-12-05-detector-efficiency-plan.md) (`SPEC-12`, `T41`..`T48`);
- [`docs/governance/agpl-demo-release-checklist.md`](../../../docs/governance/agpl-demo-release-checklist.md) y [`docs/governance/third-party-licenses.md`](../../../docs/governance/third-party-licenses.md);
- [`docs/ml/kpis.md`](../../../docs/ml/kpis.md) y [`vaaet-core/AGENTS.md`](../../../vaaet-core/AGENTS.md).

La selección de variante por duración del clip (originada en ADR-0002, hoy reemplazado) sigue en el código hasta que `T45` aplique ADR-0042.

Delegaciones:

| Tema | Dónde |
|---|---|
| Velocidad, calibración y features cinemáticas | `trajectory-speed-estimation-cv-python` |
| Etapas del pipeline y sesión por clip | `pipes-and-filters-data-engineering-python-ts` |
| Capas y `lint-imports` | `layered-architecture-python-ts` |
| Efecto en el MLP y cortes de reentrenamiento | `ml-lifecycle-tabular-mlp-python` |
| Corridas en Colab | `notebooks-jupyter-colab-engineering` |
| Imagen de la API y CPU de la demo | `docker-production-containers`, `aws-demo-cloudformation-boto3` |
| Publicación de la demo | `web-compliance-readiness` |

Prioridades: licencia y contrato de features → correctitud en condiciones reales → reproducibilidad → costo → latencia.

## 0. Contexto fijo de VAAET

| Pregunta de la guía genérica | Respuesta en VAAET |
|---|---|
| Tarea | detección de 5 clases COCO (`car`, `motorcycle`, `bus`, `truck`, `bicycle`) y tracking para conteo y velocidad |
| Escena | cámaras públicas fijas, exteriores, día y noche, con clima registrado en `weather_condition` |
| Hardware | GPU de Colab (`lab-gpu`), CPU Intel x86 en la demo AWS (`demo-cpu`); `prod-gpu` sólo documentado |
| Cámaras | un clip por vez; luego segmentos de 60 s que FFmpeg graba sin interrupciones y el worker procesa en orden, con concurrencia 1 (`SPEC-07`, ADR-0060 §1; en CPU, una cámara a la vez) |
| Presupuesto | throughput por clip dentro de la sesión de Colab o del worker; no hay latencia p99 por cuadro |
| Datos | pesos COCO preentrenados; **no hay dataset propio etiquetado ni fine-tuning** |
| Licencia | Ultralytics AGPL-3.0: sólo demo pública AGPL con activos aprobados, o Enterprise verificada fuera de Git (`RN-14`) |

Por eso **no aplican** a VAAET:
- **Rendimiento por cuadro:** runtimes invocados a mano con buffers pinned, kernels CuPy, CUDA Graphs, colectores de batch multi-cámara y DeepStream.
- **Monitoreo de infraestructura de inferencia:** NVML/DCGM y Prometheus por cámara.
- **Funciones de vigilancia:** anonimización en vivo y evidencia con cadena de custodia. VAAET no persiste frames (`docs/data-lineage.md`) y excluye lectura de patentes y reconocimiento facial (`docs/prd.md` §5).

## 1. Estado actual del código

| Pieza | Dónde | Comportamiento |
|---|---|---|
| Adaptador | `vision/detector.YOLODetector` | importa `ultralytics` de forma diferida en `load()`; llama al modelo con `conf` e `iou`; convierte cajas a `Detection` inmutables y filtra las 5 clases vehiculares |
| Umbrales | `settings` | `YOLO_CONFIDENCE = 0.5`, `YOLO_NMS_IOU = 0.4` |
| Variante | `select_model_variant` | por duración del clip (regla heredada de ADR-0002); pasa a `yolo11m` fija con excepción explícita al cerrarse `T45` (`RN-15`) |
| Pesos | `YOLO(f"{variant}.pt")` | se descargan de Ultralytics en runtime; nunca se versionan (`docs/operations/colab-guide.md`) |
| Tracker | `vision/tracking.SORTTracker` | asociación voraz por distancia euclídea entre centroides (`TRACKER_MAX_DISTANCE = 100` px), sin mezclar tipos de vehículo, baja a los 60 cuadros perdidos; guarda historial de centroide y de contacto con la calzada |
| Movimiento de cámara | `vision/optical_flow` | movimiento global por flujo óptico sobre una grilla |
| Pipeline | `vision/pipeline`, `vision/analysis` | filtros síncronos en orden con una sesión por clip (`RN-03`); `continuity_id` por segmento (`RN-02`) |
| Capas | ADR-0044 §2 | `detector`, `optical_flow`, `video` y `hud` son infraestructura; `tracking` y `speed` son dominio y no los importan |

## 2. Reglas duras

1. **Licencia** (`RN-14`): ningún serving con `vaaet-core[vision]` fuera de la demo AGPL con checklist completo o de Enterprise verificada. `prod-gpu` además exige Enterprise y hardware para validarlo (ADR-0042).
2. **El detector es contrato de features**: variante, pesos, `imgsz`, clases, umbrales y tracker determinan los conteos y las trayectorias de las 19 `FEATURE_COLS`. Cambiar cualquiera exige confirmación, medir deriva de features (PSI) y decidir si hace falta un corte de reentrenamiento (ADR-0042 §2).
3. **Un perfil sólo cambia el motor** (backend, precisión y dispositivo; resumen de ADR-0042 §3, que es la fuente). Se elige explícitamente, falla si el hardware no lo soporta (nunca cambia de perfil en silencio) y se adopta sólo si supera el **control de equivalencia** contra la referencia FP32 de la misma variante: concordancia de detecciones por clase ≤ 1 pp de pérdida, PSI < 0,1 en cada feature y ≥ 98 % de coincidencia del estado minuto a minuto, con `Accident` excluido porque nunca es automático (ADR-0042 §3, `RN-05`).
4. **Variante constante dentro de un `continuity_id`**; un cambio abre continuidad nueva. Una variante distinta de la de referencia queda registrada con el perfil en los metadatos de la corrida (`RN-15`).
5. **Pipeline síncrono** (`RN-03`): sin hilos, colas, procesos ni batches entre cámaras dentro de `vaaet-core`.
6. **Borde acotado**: `ultralytics` se importa sólo dentro del adaptador y de forma diferida; los tipos de Ultralytics no salen del adaptador (`Detection` es el contrato). El dominio no importa el detector.
7. **Sin binarios en Git**: pesos `.pt`, motores exportados (`.onnx`, OpenVINO, `.engine`), videos y frames nunca se versionan.
8. **Validación manual declarada**: GPU en Colab, CPU real en AWS y el control de equivalencia son `needs-human` y nunca se reportan como ejecutados en CI.

## 3. Lo que sí se adopta de la guía genérica

| Práctica | Forma en VAAET |
|---|---|
| Paridad tras exportar | control de equivalencia de ADR-0042 §3 (`T43`), sobre clips aprobados |
| FP16 en GPU | precisión por defecto de `lab-gpu` sólo después de que el control la avale (`T44`) |
| OpenVINO en CPU Intel | exportación oficial de Ultralytics en `demo-cpu`, si se aprueba la dependencia (`T46`) |
| TensorRT | sólo `prod-gpu`, documentado; compilado en la misma clase de GPU al desplegar |
| Precalentamiento, dispositivo explícito, filtro de clases dentro de la inferencia, extracción vectorizada | optimizaciones neutrales de `T41`, verificadas con pruebas de salida idéntica |
| Separar tiempos por etapa | detección y flujo óptico medidos por separado (ADR-0042 §4) |
| Inspección del video | FPS, cantidad de cuadros, resolución, códec, rotación y VFR; sólo advierte (`T42`) |
| No asumir NMS-free | YOLO11 aplica NMS dentro de Ultralytics; cualquier export se verifica con el control |

## 4. Evolución con gates

Nada de esto está aprobado. Cada punto necesita un issue y confirmación; los que cambian la telemetría pasan por la regla 2, y los que agregan dependencias o cambian contratos necesitan además un ADR.

| Mejora | Valor | Gate |
|---|---|---|
| **Benchmark de detección anotado** por condición (día/noche, clima, distancia, cámara), con matching `IoU > 0.5` | es el requisito para medir el KPI de F1 `≥ 0,97` (`kpis.md`, hoy pendiente) y para cualquier decisión de modelo | anotación con licencia y privacidad resueltas; datos fuera de Git |
| **Métricas de tracking** (IDF1, cambios de ID) sobre secuencias anotadas | mide la brecha del tracker voraz actual | requiere el benchmark |
| **ByteTrack/BoT-SORT o asociación con Kalman** | menos cambios de ID con oclusiones | sólo si las métricas muestran el problema; cambia trayectorias → regla 2 |
| **Umbral operativo por curva precisión-recall** en lugar de `0,5` fijo, quizá por clase | mejor balance según el costo de error | requiere el benchmark; cambia conteos → regla 2 |
| **Fine-tuning o destilación** sobre datos propios | clases y condiciones locales | dataset con licencia, split por cámara y día (nunca cuadros del mismo video en train y validación), ADR y corte de reentrenamiento |
| **YOLO26** u otra familia | menos postprocesado | ADR que reemplace la variante de referencia, medición de deriva y corte de reentrenamiento |
| **INT8** | menor costo | conjunto de calibración que cubra todas las condiciones, más el control de equivalencia; queda fuera hasta que haya benchmark |
| **SAHI o tiling** para vehículos lejanos | recall a distancia | costo multiplicado por el número de tiles; sólo si el benchmark muestra el problema |

## 5. Pruebas

| Prueba | Qué garantiza |
|---|---|
| Adaptador con modelo falso | extracción de cajas, filtro de clases y descarte de valores inválidos sin cargar Ultralytics ni descargar pesos |
| Tracker | asociación por distancia creciente, sin mezclar tipos, bajas por cuadros perdidos, ids estables con secuencias construidas |
| Continuidad | cambio de segmento o de variante reinicia tracker y flujo óptico |
| Capas | `lint-imports` impide que el dominio importe `detector` u `optical_flow` |
| Control de equivalencia | manual en Colab o AWS, con su informe; nunca en CI |

## 6. Antipatrones

Licencia: servir YOLO fuera de la vía AGPL o Enterprise · versionar pesos o motores exportados.

Contrato: cambiar variante, umbrales, `imgsz` o tracker sin medir la deriva de features · elegir la variante por la duración del clip después de `T45` · mezclar variantes dentro de un `continuity_id`.

Perfiles: caer en silencio a otro perfil · adoptar FP16, OpenVINO o TensorRT sin control de equivalencia · comparar perfiles con clips distintos.

Arquitectura: hilos, colas o batches multi-cámara en el core · tipos de Ultralytics fuera del adaptador · dominio que importa el detector.

Evaluación: declarar F1 o recall sin benchmark anotado · validar con cuadros del mismo video que se usó para ajustar umbrales.

Privacidad: persistir frames o recortes · usar el detector para patentes o personas.

## 7. Definition of Done

- El cambio dice qué pieza de §1 toca y qué regla de §2 respeta.
- Si cambia el detector, el perfil o el tracker: control de equivalencia o PSI de features, y decisión sobre el corte de reentrenamiento.
- Pruebas con modelo falso; ninguna descarga de pesos en CI.
- Licencia revisada para cualquier forma de serving.
- Validaciones manuales (GPU, CPU real, control de equivalencia) declaradas como pendientes si no se ejecutaron.
