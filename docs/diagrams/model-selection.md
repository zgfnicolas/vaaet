# Variante de referencia del detector y perfiles de ejecución

> **Diagrama objetivo**: decisión aceptada en [ADR-0042](../adr/0042-detector-execution-profiles-and-reference-variant.md) (`RN-15`); implementación pendiente en `SPEC-12`. Hasta entonces el core conserva la selección por duración de `vaaet.settings.YOLO_MODEL_VARIANTS`.

Con la decisión implementada, la duración del clip deja de seleccionar la variante YOLO: cada corrida usa la **Variante de referencia del detector** (`yolo11m`), salvo una excepción explícita, y el **Perfil de ejecución** sólo cambia el motor de inferencia.

```mermaid
flowchart TD
    A["Video"] --> P{"Perfil de ejecución explícito"}
    P -->|"lab-gpu"| G["PyTorch CUDA (FP16 tras control de equivalencia)"]
    P -->|"demo-cpu"| C["CPU Intel: PyTorch CPU u OpenVINO FP32"]
    P -->|"hardware no compatible"| F["Error explícito (sin fallback silencioso)"]
    G & C --> V{"¿Excepción explícita de variante?"}
    V -->|"No"| R["yolo11m (referencia)"]
    V -->|"Sí"| E["Variante elegida por una persona"]
    R & E --> T["Registrar variante y perfil de la corrida"]
    T --> W["Medir primeros cuadros y estimar duración total"]
    W --> B{"¿Supera el presupuesto de la sesión?"}
    B -->|"Sí"| AV["Aviso antes de continuar (nunca cambia la variante)"]
    B -->|"No"| I["Detección vehicular"]
    AV --> I
```

Los pesos `.pt` y los modelos exportados (OpenVINO, TensorRT) no se versionan en Git. No se prometen FPS concretos: dependen del perfil, la resolución y la carga del runtime. El perfil `prod-gpu` (TensorRT FP16) está documentado en ADR-0042 y no se implementa sin licencia Ultralytics Enterprise (`RN-14`).
