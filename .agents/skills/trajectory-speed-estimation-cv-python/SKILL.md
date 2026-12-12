---
name: trajectory-speed-estimation-cv-python
description: Trabajar sobre la medición de trayectorias y velocidad vehicular de VAAET (vaaet.vision.speed, view_plan, tracking, optical_flow) — punto de anclaje (contacto con la calzada vs centroide), calibración por VideoViewPlan con escala interpolada por profundidad vs modo heurístico sin calibrar, tiempo por índice de cuadro y FPS declarado, filtro robusto de desplazamientos, compensación de movimiento de cámara, estacionarios, calidad de medición y su efecto sobre las 19 FEATURE_COLS; presupuesto de incertidumbre honesto, y evolución con gates (timestamps del contenedor, homografía con puntos de control y de chequeo, incertidumbre por distancia, validación contra radar o GPS). Usala siempre que se toque speed.py, view_plan.py, tracking.py, optical_flow.py, calibraciones, avg_speed o cualquier feature cinemática, o se hable de km/h, homografía, perspectiva o exactitud de velocidad, aunque no se diga "trayectoria".
---

# Trayectorias y velocidad en VAAET

Guía operativa para agentes, derivada de SKL-SPEED-001 v1.0 y adaptada al repo. La velocidad de VAAET es una **señal estadística** para clasificar el estado de circulación por minuto. No es un cinemómetro ni evidencia sancionatoria.

Fuentes canónicas (ante conflicto, mandan ellas):
- [`docs/business-rules.md`](../../../docs/business-rules.md) (`RN-02`, `RN-03`, `RN-04`);
- ADR-0025 (segmentos calibrados), ADR-0026 (continuidad), ADR-0042 §4 (inspección de video);
- [`docs/ml/kpis.md`](../../../docs/ml/kpis.md) (MAE de velocidad `< 5 km/h` contra radar o GPS, pendiente de referencia);
- [`docs/prd.md`](../../../docs/prd.md) §5 (fuera de alcance: patentes, reconocimiento facial, streaming y multi-cámara simultánea);
- [`vaaet-core/AGENTS.md`](../../../vaaet-core/AGENTS.md).

Delegaciones:

| Tema | Dónde |
|---|---|
| Detector, perfiles de ejecución y tracker | `yolo-vehicle-detection-tracking-python` |
| Orden de las etapas y sesión por clip | `pipes-and-filters-data-engineering-python-ts` |
| Efecto de un cambio sobre el MLP y reentrenamiento | `ml-lifecycle-tabular-mlp-python` |
| Notebooks de validación | `notebooks-jupyter-colab-engineering` |
| Análisis de errores y deriva de features | `analytics-engineering-bi-python-ts` |

Prioridades: no romper el contrato de features → ausencia de sesgo → incertidumbre conocida → identidad estable → simplicidad → rendimiento.

## 0. Contexto fijo de VAAET

| Pregunta de la guía genérica | Respuesta en VAAET |
|---|---|
| Objetos | vehículos (`car`, `truck`, `bus`, `motorcycle`, `bicycle`) |
| Movimiento | sobre la calzada, tratada como plano |
| Cámara | fija y pública, con cambios de vista o zoom **declarados** en `VideoViewPlan`; la detección automática de cambios de cámara está fuera de alcance |
| Video | clips MP4 procesados offline y en orden; luego segmentos de 60 s que FFmpeg graba sin interrupciones y el worker procesa en orden (`SPEC-07`, ADR-0060 §1) |
| Tiempo | índice de cuadro / FPS declarado por el contenedor; sin timestamps de hardware ni PTP |
| Medición | velocidad por track que se agrega por minuto en features |
| Uso | estadístico y operativo; **nunca** probatorio ni sancionatorio |
| Referencia | ninguna todavía: el MAE contra radar o GPS figura como pendiente en `kpis.md` |

Consecuencia: rolling shutter, PTP, GenICam, re-registro por cuadro para cámaras móviles, multi-cámara e IMM **no aplican**.

## 1. Estado actual del código

| Pieza | Dónde | Comportamiento |
|---|---|---|
| Punto de anclaje | `tracking.TrackObservation` | centroide del bbox para asociar tracks; **contacto inferior del bbox** (`road_contact`) para medir cuando hay calibración |
| Escala sin calibrar | `speed.estimate_speed` sin `calibration` | `PIXELS_PER_METER` global con factor heurístico de perspectiva por zonas (`PERSPECTIVE_ZONES`) sobre el centroide |
| Escala calibrada | `view_plan.CameraCalibration` | ≥ 2 tramos de longitud conocida a profundidades distintas; escala local interpolada linealmente en `y` y truncada fuera del rango; resolución exacta obligatoria |
| Segmentos | `view_plan.VideoViewPlan` | rangos de cuadros con su calibración; cada cambio reinicia flujo óptico, SORT, suavizado y estacionarios, y abre un `continuity_id` (`RN-02`) |
| Tiempo | `analysis` y `video` leen `CAP_PROP_FPS`; `pipeline` lo usa | `frame_index / fps`, con FPS de `CAP_PROP_FPS` (por defecto 30). ADR-0042 §4 (`T42`) inspecciona FPS, VFR y rotación y hace visible ese valor por defecto |
| Movimiento de cámara | `optical_flow.OpticalFlowEstimator` | movimiento global por flujo óptico, restado a cada desplazamiento |
| Estimador | `speed.estimate_speed` | ventana de `SPEED_ESTIMATION_WINDOW` cuadros, piso de ruido, recorte a 3 × la mediana, distancia total / tiempo; descarta fuera de rangos plausibles por tipo (`SPEED_LIMITS_PER_TYPE`, `SPEED_RANGE`) |
| Resumen y calidad | `robust_speed_summary`, `is_speed_measurement_reliable` | recorte robusto; rechazo por pocos puntos, saltos anómalos, recuperación tras huecos o seguimiento de flujo pobre; alimenta `speed_measurement_quality` |
| Inmovilidad | `is_near_zero_motion`, `is_stationary`, `TrackMotionStateTracker` | desplazamientos en píxeles del **centroide** (aun con calibración activa); la velocidad sólo vota la salida del estado; histéresis de entrada y salida; alimenta `near_zero_motion_ratio` y `stationary_confirmed_ratio` |
| Fusión con MLP | `fuse_speed`, `SpeedRegressor` | existe en `speed.py` pero **no está conectada** al pipeline; su eliminación se sigue en #139 |

Hoy la salida está en **km/h** redondeados a 2 decimales. Las calibraciones reales (`VideoViewPlan`) se cargan fuera de Git, DVC y outputs públicos (ADR-0025).

## 2. Reglas duras

1. **La velocidad es contrato.** Nueve de las 19 `FEATURE_COLS` dependen de la trayectoria o de la velocidad. Siete dependen de la escala y el tiempo: `avg_speed`, `delta_speed`, `speed_variance`, `cumulative_delta_speed`, `low_speed_persistence`, `speed_measurement_quality` y `transition_flag` (umbral sobre `delta_speed`). Las otras dos, `near_zero_motion_ratio` y `stationary_confirmed_ratio`, dependen del anclaje (centroide) y de los umbrales en píxeles, y de la velocidad sólo en el voto de salida. Cambiar el anclaje, la escala, el tiempo, el filtro o los umbrales cambia su distribución (`RN-04`). Por eso exige confirmación, PSI por feature contra la versión anterior sobre los mismos clips (como en el control de equivalencia de ADR-0042 §3) y una decisión explícita sobre si hace falta un corte de reentrenamiento.
2. **Homografía sólo con evidencia** (ADR-0025): una homografía sólo puede cambiar la telemetría si hay calibración geométrica versionada y comparación contra ground truth. Hasta entonces es una alternativa experimental fuera de la telemetría.
3. **Nunca píxeles por cuadro**: toda velocidad pasa por una escala métrica y por tiempo en segundos.
4. **Sin escala inventada**: si un tramo no tiene calibración declarada, no se le asigna una; se reprocesa con un plan corregido (ADR-0025).
5. **Continuidad**: ninguna trayectoria ni velocidad cruza un cambio de segmento o un hueco > 90 s (`RN-02`).
6. **Pipeline síncrono**: sin hilos, colas ni Numba paralelo (`RN-03`); la geometría por punto es barata y el costo está en el detector.
7. **Exactitud sólo con referencia**: no se declara exactitud ni error de velocidad sin una campaña contra radar o GPS (`kpis.md`). Toda afirmación sin referencia se rotula "estimada".
8. **Privacidad**: calibraciones, videos y frames nunca van a Git, DVC ni PostgreSQL; la medición nunca identifica vehículos (ADR-0025 para calibraciones; `docs/data-model.md` y `docs/data-lineage.md` para videos y frames).

## 3. Presupuesto de incertidumbre del método vigente

Sin referencia no hay números de exactitud; lo que sí se puede declarar es la dirección del sesgo de cada fuente.

| Fuente | Efecto en VAAET | Mitigación vigente | Brecha |
|---|---|---|---|
| Modo sin calibrar | escala global y perspectiva heurística por zonas: el error depende de la cámara | ninguna; es el modo por defecto sin `VideoViewPlan` | registrar el modo de calibración por corrida (#140) |
| Interpolación lineal en `y` | ignora la perspectiva lateral (`x`) y la dirección del carril; la escala real crece de forma no lineal con la profundidad | referencias a varias profundidades | homografía (§4) |
| Contacto inferior del bbox | sombras, paragolpes y carga desplazan el borde; el error crece con la distancia | recorte robusto | ninguna |
| Centroide sin calibrar | punto a media altura del vehículo: sesgo de escala multiplicativo | factor de perspectiva heurístico | usar `road_contact` también sin calibración (propuesta, cambia features) |
| FPS declarado | con VFR o cuadros perdidos, Δt no es `n / fps` | inspección de `T42` (sólo advierte) | timestamps del contenedor (§4) |
| Movimiento de cámara | vibración o zoom no declarado crean velocidad falsa | compensación global por flujo óptico; cambios de vista declarados | ninguna (detección automática fuera de alcance) |
| Identidad | un cambio de ID crea saltos | rechazo de saltos > 4 × la mediana; reinicio tras huecos | medir cambios de ID (`kpis.md`) |
| Filtro | ventana fija y recorte: retraso y sesgo hacia abajo en aceleraciones | descarte por rangos plausibles | evaluar con referencia antes de cambiarlo |

Propagación de primer orden para razonar sobre un cambio: `σ_v / v ≈ sqrt((σ_D / D)² + (σ_Δt / Δt)²)`. `σ_D` combina el error de las dos posiciones extremas (≈ √2 · σ_pos si son independientes) y, con escala interpolada, crece con la distancia a la cámara. El error de escala es sistemático: no se reduce promediando pasadas.

## 4. Evolución con gates

Ninguna de estas mejoras está aprobada. Cada una necesita un issue propio y confirmación; las que cambian la telemetría pasan además por la regla 1 y, si tocan contratos, por un ADR.

| Mejora | Valor | Costo y gate |
|---|---|---|
| **Campaña de validación** contra radar o GPS sincronizado: pasadas por bin de velocidad, distancia y franja horaria; sesgo, desvío y U95 por bin | es el requisito previo para cualquier afirmación de exactitud y para elegir entre las mejoras siguientes | manual (`needs-human`, #140); referencias y videos fuera de Git |
| **Timestamps del contenedor** (`CAP_PROP_POS_MSEC` de OpenCV, sin dependencias nuevas) en lugar de `n / fps`, con detección de saltos y retrocesos | elimina el sesgo por VFR y por cuadros perdidos | cambia Δt → regla 1 |
| **Homografía al plano**: puntos de control redundantes y distribuidos, residuos en metros, error en puntos de chequeo no usados, `undistortPoints` sobre puntos y no sobre imágenes | corrige la perspectiva lateral y la no linealidad | nueva forma de `CameraCalibration` → ADR por cambio de contrato; ADR-0025 exige además calibración geométrica versionada y comparación contra ground truth; regla 1 |
| **Incertidumbre por distancia**: propagar `σ_px` con el jacobiano de la homografía y descartar mediciones en zonas donde el presupuesto no cierra | publicar calidad con criterio físico | depende de la homografía |
| **Kalman de velocidad constante** o regresión local con tiempos reales | menos retraso y σ por track | sólo si la validación muestra que el filtro actual no alcanza |
| **Tramos de medición (tripwires)** con interpolación sub-cuadro | velocidad media por tramo con máxima trazabilidad | requiere la homografía y distancias medidas en el terreno |

Recetas para la homografía, el error de chequeo, la propagación de covarianza y el reporte de validación en [`references/homography-validation.md`](references/homography-validation.md).

## 5. Pruebas

| Prueba | Qué garantiza |
|---|---|
| Trayectoria sintética con escala conocida | `estimate_speed` recupera la velocidad dentro de una tolerancia, con y sin calibración |
| Calibración | rechazo de resolución distinta, referencias fuera del cuadro, ids repetidos o una sola profundidad; interpolación y truncado |
| Continuidad | ninguna velocidad cruza un cambio de segmento ni un hueco > 90 s |
| Robustez | saltos anómalos y recuperación tras huecos se marcan como no confiables |
| Inmovilidad | histéresis de entrada y salida con secuencias construidas |
| Cambio de método | PSI de las nueve features cinemáticas contra la versión anterior sobre los mismos clips (manual hasta #138, que reutiliza el control de `T43`, pensado sólo para el detector) |

Los tests usan secuencias sintéticas y fakes; nunca videos reales ni calibraciones privadas en el repo.

## 6. Antipatrones

Contrato: cambiar el anclaje, la escala, el tiempo o un umbral "porque es más correcto" sin medir el efecto en las features · fusionar el MLP de velocidad sin decisión explícita.

Geometría: asignar una escala a un tramo sin calibración · homografía con exactamente 4 puntos y sin puntos de chequeo · tratar la interpolación por profundidad como si fuera una homografía · rectificar imágenes completas para proyectar unos pocos puntos.

Tiempo: suponer FPS constante sin mirar VFR · usar el tiempo de procesamiento como tiempo de captura.

Exactitud: "precisión de ±X km/h" sin campaña de referencia · usar la velocidad para sancionar o identificar vehículos.

Operación: trayectorias que cruzan un `continuity_id` · calibraciones o videos commiteados.

## 7. Definition of Done

- El cambio dice qué pieza de §1 toca y qué fuente de §3 mejora.
- Si cambia la telemetría: PSI de las nueve features cinemáticas, decisión sobre el corte de reentrenamiento y, si cambia un contrato, ADR.
- Tests sintéticos de la regla nueva; ningún dato privado en el repo.
- Afirmaciones de exactitud sólo con campaña de referencia; si no existe, se declara pendiente.
