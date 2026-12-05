# ADR-0042 — Perfiles de ejecución del detector, variante de referencia y control de equivalencia

- Estado: aceptada (implementación pendiente en `SPEC-12`, tickets `T41`..`T48`)
- Fecha: 2026-12-05
- Decisor: Facundo Nicolás González
- Reemplaza: regla de selección por duración de ADR-0002 (la familia YOLO 11 sigue vigente)
- Complementa: ADR-0007, ADR-0022, ADR-0026, ADR-0037 y ADR-0041

## Contexto

El detector YOLO de `vaaet-core` se ejecuta con la configuración por defecto de Ultralytics: FP32, sin filtro de clases en la inferencia, dispositivo implícito y sin precalentamiento. Corre sobre todos los cuadros de un pipeline síncrono (`RN-03`). Esa configuración desaprovecha la GPU T4 del laboratorio en Google Colab y resulta costosa en la demo temporal AWS, que opera exclusivamente en CPU (`ADR-0037`, [runbook AWS](../operations/aws-temporary-demo-runbook.md)).

Además, la variante del detector se elige automáticamente según la duración del clip: desde `yolo11x` para clips cortos hasta `yolo11n` para clips de más de 12 h. Esta regla tiene tres problemas:

1. La duración no representa el costo real, que depende de la cantidad total de cuadros y de la resolución.
2. Las variantes extremas tienen una relación costo/beneficio desfavorable: `x` duplica el costo de `l` por +1,3 mAP COCO, y `n` pierde concordancia en vehículos pequeños o lejanos.
3. Variantes distintas producen conteos, ocupación y velocidades con distribuciones diferentes. La variante usada no queda registrada en resultados, manifiestos ni PostgreSQL, así que las 19 `FEATURE_COLS` (`RN-04`) mezclan detectores sin trazabilidad.

El video tampoco se inspecciona antes de procesarlo. Si falta la tasa de cuadros, se asumen 30 fps en silencio, y los videos con tasa variable (VFR) desplazan los tiempos calculados como `frame_index / fps`.

## Opciones consideradas

1. **Perfiles de ejecución que sólo cambian el motor de inferencia, variante de referencia fija con excepciones trazadas, control de equivalencia obligatorio e inspección de video sin transformación, adoptando únicamente técnicas oficiales y probadas** *(elegida)*.
2. Reemplazar Ultralytics por OpenCV DNN con modelos ONNX cuantizados. Los wheels de OpenCV distribuidos por pip carecen de backend CUDA, el soporte INT8 de `cv2.dnn` es parcial y obliga a reimplementar preprocesamiento y NMS. Además no altera la obligación de `RN-14`.
3. Cuantización INT8, migración a YOLO26 o detección en uno de cada N cuadros. Reducen costo, pero alteran la concordancia de detección, la semántica de la telemetría o la distribución de features, y exigen reentrenar el MLP.
4. Selector automático por *benchmark* del hardware. La variante dependería de la carga del entorno, y el mismo clip podría procesarse distinto en dos corridas.
5. Mantener el selector por duración, que conserva la mezcla no trazada de detectores.

## Decisión

### 1. Perfiles de ejecución
- Un **Perfil de ejecución** define exclusivamente el motor de inferencia: backend, precisión numérica y dispositivo.
- Un perfil nunca modifica la variante, los pesos, los umbrales de confianza o NMS, el tamaño de entrada ni las clases admitidas. El tamaño de entrada (`imgsz`) y las clases vehiculares se declaran como constantes contractuales en `vaaet.settings`, porque la exportación a otros backends las fija al exportar.
- El perfil se selecciona de forma explícita y se valida contra el hardware disponible. Si el hardware no lo soporta, la ejecución falla con un error explícito; nunca se recurre a otro perfil en silencio.
- Perfiles definidos:
  - **`lab-gpu`** *(planificado, `T44`)*: PyTorch sobre CUDA, para Google Colab o equipos locales con GPU NVIDIA. Opera en FP32 hasta que el **Control de equivalencia** ejecutado en Colab avale FP16; a partir de ese momento FP16 pasa a ser su precisión predeterminada.
  - **`demo-cpu`** *(planificado, `T44`/`T46`)*: CPU Intel x86 con PyTorch CPU. Si se aprueba la dependencia, usa la exportación oficial de Ultralytics a OpenVINO FP32. Se descartan instancias ARM (Graviton).
  - **`prod-gpu`** *(sólo documentado)*: exportación oficial a TensorRT FP16 sobre instancias GPU NVIDIA (familias `g4dn`, `g5` o `g6`). El motor se compila al desplegar en la misma clase de GPU. La orquestación de trabajos y el escalado por demanda se ubican en la capa de servicio, fuera de `vaaet.vision`, que conserva su pipeline síncrono (`RN-03`). Como restricción propia de este perfil, más estricta que `RN-14`, no se implementa sin licencia Ultralytics Enterprise verificada y hardware para validarlo.
- Optimizaciones aplicables a todos los perfiles:
  - filtro de clases vehiculares dentro de la inferencia;
  - dispositivo explícito;
  - precalentamiento en la carga;
  - extracción vectorizada de cajas.

  La lógica de extracción se verifica con pruebas automatizadas de salida idéntica. El filtro de clases y el dispositivo explícito, que operan dentro del runtime, se verifican además con el **Control de equivalencia**.

### 2. Variante de referencia del detector
- La **Variante de referencia del detector** es `yolo11m`.
- Antes de fijarla como predeterminada (`T45`), se mide la deriva de sus features frente al bundle vigente y al **Conjunto reservado (Holdout)**. Ese resultado decide si hace falta un **Corte de reentrenamiento** antes de producir telemetría nueva.
- La duración del clip deja de seleccionar la variante. Al iniciar, el pipeline mide de forma síncrona los primeros cuadros, sin hilos ni procesos auxiliares, y estima la duración total. Si la estimación excede el presupuesto de la sesión, emite un aviso explícito. La estimación nunca cambia la variante.
- Usar otra variante es una excepción explícita de una persona operadora y queda registrada junto con el perfil en los metadatos de la corrida.
- La variante es constante dentro de un `continuity_id`. Un cambio de variante abre una nueva continuidad (`ADR-0026`).
- Los minutos producidos con una variante distinta de la de referencia siguen siendo elegibles para entrenamiento, con tres salvaguardas:
  - la variante y el perfil forman parte del `training_input_lock`, para que el entrenamiento pueda filtrarlos o estratificarlos. Esto implica versionar ese contrato y requiere aprobación al implementarse (`T48`);
  - los holdouts congelados contienen exclusivamente minutos de la variante de referencia (`RN-07`, `RN-08`);
  - la ficha técnica del **Registro de modelos** declara las variantes incluidas, sin modificar el manifiesto del bundle v3 (`RN-06`).
- La persistencia de variante y perfil en `vaaet_ops.pipeline_runs` requiere una migración Alembic (`RN-12`) y se entrega como último bloque del plan (`T47`, `T48`).

### 3. Control de equivalencia
- Todo cambio de perfil, precisión o backend se acepta sólo si supera un **Control de equivalencia** contra una ejecución de referencia FP32 (PyTorch, misma variante) sobre los mismos clips aprobados. La comparación mide concordancia con la referencia, no exactitud contra anotaciones humanas.
- Umbrales iniciales:
  - pérdida de concordancia de detecciones por clase vehicular ≤ 1 punto porcentual;
  - PSI < 0,1 en cada una de las 19 `FEATURE_COLS`;
  - coincidencia del **Estado de circulación** minuto a minuto ≥ 98 %, con `Accident` excluido porque nunca es automático (`RN-05`).
- El conjunto mínimo de clips aprobados, la cantidad mínima de minutos para que el PSI sea estable y el emparejamiento de detecciones se fijan en `T43`.
- Si un perfil adoptado muestra desvíos posteriores, se revierte a la configuración FP32 de referencia sin modificar datos ya persistidos.
- La validación con GPU real en Colab o con CPU real en AWS es manual (`needs-human`) y nunca se reporta como ejecutada en CI.

### 4. Instrumentación e inspección de video
- La métrica de rendimiento separa el tiempo de detección del tiempo de flujo óptico, para medir cada optimización sobre su etapa real.
- Antes de procesar, el core inspecciona el video con OpenCV: tasa de cuadros, cantidad de cuadros, resolución, códec, rotación declarada y VFR. Sólo advierte; nunca transforma el video. La tasa de cuadros asumida por ausencia de metadato deja de ser silenciosa. Los consumidores de la aplicación pueden usar esa inspección para rechazar entradas (`SPEC-07`).

## Motivos

- Optimiza el consumo en cada entorno con técnicas oficiales de Ultralytics, PyTorch, OpenVINO y TensorRT, sin reimplementar preprocesamiento ni posprocesamiento.
- Hace comparable la telemetría del laboratorio y de la demo, porque la variante y los umbrales no dependen del hardware.
- Convierte la "calidad estable" en un criterio verificable antes de adoptar cualquier optimización.
- Deja preparado el perfil de producción sin incorporar dependencias ni código que hoy no puede validarse ni licenciarse.

## Consecuencias

- (+) Mayor rendimiento en la T4 con FP16 y en CPU Intel con OpenVINO, con detecciones equivalentes.
- (+) Variante y perfil trazados en cada corrida, y luego en PostgreSQL.
- (+) Imagen de la demo más liviana al instalar PyTorch CPU-only.
- (−) Los clips cortos dejan de usar `yolo11x` (−3,2 mAP COCO frente a `yolo11m`). Se acepta a cambio de consistencia de features, y puede requerir un **Corte de reentrenamiento** según la deriva medida.
- (−) Los videos muy largos pueden no entrar en una sesión de Colab con la variante de referencia. Se informa antes de procesar y se resuelve segmentando el clip o con una excepción explícita.
- (−) `prod-gpu` queda como deuda documentada hasta contar con licencia Enterprise y hardware de validación.
- (−) Si se aprueba, OpenVINO agrega una dependencia (Apache-2.0) que debe registrarse en el inventario de licencias de terceros. Los modelos exportados deben figurar entre los activos aprobados de la demo.
