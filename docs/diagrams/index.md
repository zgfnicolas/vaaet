# Diagramas de arquitectura

- [Pipeline completo](pipeline-flow.md)
- [Entrenamiento e inteligencia](intelligence-pipeline.md)
- [Variante de referencia del detector y perfiles de ejecución](model-selection.md)
- [Cálculo de velocidad](speed-calculation.md)
- [Arquitectura general (C4 contexto y contenedores)](../sad.md)
- [Modelo de datos PostgreSQL (diagrama ER y diccionario)](../data-model.md)

El diagrama multi-cámara simultánea fue retirado porque describe una capacidad
no implementada. El soporte actual es un plan offline y secuencial de vistas
calibradas; consultá el [diagrama de velocidad](speed-calculation.md) y
[ADR-0025](../adr/0025-calibrated-multi-view-video-segments.md).
