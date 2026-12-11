# Plan — Eficiencia del detector, perfiles de ejecución y perfil de video

- Fecha: 2026-12-05
- Estado: Activo (ejecutar **un ticket por vez** con revisión humana al cierre de cada uno)
- Referencias normativas: [ADR-0042](../adr/0042-detector-execution-profiles-and-reference-variant.md), [business-rules.md](../business-rules.md) (`RN-03`, `RN-04`, `RN-12`, `RN-14`, `RN-15`), [stack.md](../stack.md), [testing.md](../testing.md), [colab-guide.md](../operations/colab-guide.md), [runbook AWS](../operations/aws-temporary-demo-runbook.md), [GLOSSARY.md](../../GLOSSARY.md)
- Spec de seguimiento: `SPEC-12` (#100) en GitHub Issues, tickets `T41`..`T48` (#101..#108) y `T59`..`T61` (#138..#140, agregados por la auditoría de coherencia del 2026-12-10); `T43` implementa además la fase 1 de [ADR-0047](../adr/0047-shared-psi-in-core-and-bundle-drift-reference.md) (módulo PSI del core)
- Avance: 0/11 tickets cerrados
- Relación con el [plan maestro](2026-12-04-vaaet-evolution-master-plan.md): complementa la Fase 1 (`FrameOverlay`, modo sin píxeles quemados) y la Fase 4 (demo AWS) sin alterar su secuencia.

---

## Regla de ejecución

Cada ticket sigue `1 ticket = plan = rama = implementación = PR y merge en develop`, preserva intactas las reglas `RN-01`..`RN-15` y exige la validación completa del componente afectado antes de avanzar. Sólo se adoptan técnicas oficiales y probadas. Quedan fuera de alcance INT8, YOLO26, detección en uno de cada N cuadros, `cv2.dnn` y cambios al bundle v3 o al MLP. Las validaciones con GPU real (Colab) o CPU real (AWS) son manuales (`needs-human`) y nunca se reportan como ejecutadas en CI.

---

## Fase 1 — Optimizaciones neutrales y trazabilidad (`T41`)

- [ ] `T41` (#101) cerrado y mergeado en `develop`

**Alcance**:
- En `vaaet-core/src/vaaet/vision/detector.py`:
  - filtro de clases vehiculares dentro de la inferencia;
  - dispositivo explícito;
  - precalentamiento en `load()`;
  - extracción vectorizada de cajas.
- En `PipelineMetrics`: separar la etapa `perception` en `detection` y `optical_flow`.
- En `VideoAnalysisResult`: metadatos de ejecución (variante, perfil, precisión y versión de Ultralytics).

**Criterio de cierre**:
- la lógica de extracción de cajas produce salidas idénticas, verificadas con un detector falso;
- el filtro de clases y el dispositivo explícito se validan con el control de equivalencia en cuanto `T43` esté disponible;
- `imgsz` y las clases vehiculares quedan declarados como constantes contractuales.

Mergear antes de `T11`, porque ambos tocan `pipeline.py`. La separación de etapas cambia nombres públicos de `PipelineMetrics`: documentar el cambio en el CHANGELOG.

## Fase 2 — Perfil de video (`T42`)

- [ ] `T42` (#102) cerrado y mergeado en `develop`

**Alcance**:
- `inspect_video()` usando únicamente OpenCV: fps, cantidad de cuadros, resolución, fourcc, rotación y detección de VFR mediante `CAP_PROP_POS_MSEC`.
- Sólo emite advertencias.
- El fallback de 30 fps deja de ser silencioso.

**Criterio de cierre**: pruebas con clips sintéticos CFR, VFR y sin fps declarado.

## Fase 3 — Control de equivalencia (`T43`)

- [ ] `T43` (#103) cerrado y mergeado en `develop`

**Alcance**: herramienta *read-only* en `vaaet-ml` que compara una ejecución de referencia contra una candidata sobre clips aprobados, con estos umbrales:
- pérdida de concordancia de detecciones por clase frente a la referencia ≤ 1 punto (no es recall contra anotaciones humanas);
- PSI < 0,1 por feature;
- coincidencia de estados por minuto ≥ 98 %, sin `Accident`.

**Criterio de cierre**:
- pruebas unitarias con ejecuciones sintéticas que superan y que no superan cada umbral;
- conjunto mínimo de clips aprobados, cantidad mínima de minutos para un PSI estable y emparejamiento de detecciones documentados.

## Fase 4 — Perfiles de ejecución y FP16 (`T44`)

- [ ] `T44` (#104) cerrado y mergeado en `develop`

**Alcance**:
- `ExecutionProfile` (`lab-gpu`, `demo-cpu`) con validación de hardware y error explícito sin fallback.
- `lab-gpu` opera en FP32 con FP16 *opt-in*.
- Toca `settings.py`: plan mode y aprobación previa.

**Criterio de cierre**:
- pruebas de selección y rechazo de perfiles;
- FP16 pasa a ser la precisión predeterminada de `lab-gpu` sólo con evidencia manual del control de equivalencia en Colab.

## Fase 5 — Variante de referencia (`T45`)

- [ ] `T45` (#105) cerrado y mergeado en `develop`

**Alcance**:
- `yolo11m` como variante de referencia.
- Antes de fijar `yolo11m` como predeterminada: medir la deriva de sus features frente al bundle vigente y al holdout, y decidir si hace falta un Corte de reentrenamiento.
- Estimación síncrona de duración (sin hilos ni procesos auxiliares) a partir de los primeros cuadros, con aviso (nunca cambia la variante).
- La variante es constante dentro de un `continuity_id`; un cambio de variante abre una nueva continuidad.
- Excepción explícita de variante, registrada en los metadatos.
- `select_model_variant()` queda deprecada sin romper su firma.
- Toca `settings.py`: plan mode y aprobación previa.

**Criterio de cierre**: pruebas de aviso, de excepción registrada y de compatibilidad de la API pública.

## Fase 6 — Perfil `demo-cpu` con OpenVINO FP32 (`T46`)

- [ ] `T46` (#106) cerrado y mergeado en `develop`

**Alcance**:
- Exportación oficial de Ultralytics a OpenVINO FP32 al arrancar el worker, con caché en un volumen no versionado.
- Agrega la dependencia `openvino` (Apache-2.0): requiere aprobación explícita y actualizar el [registro de licencias](../governance/third-party-licenses.md).

**Criterio de cierre**: control de equivalencia frente a PyTorch FP32 en CPU, más medición manual de tiempo y RAM en la instancia AWS elegida.

## Fase 7 — Persistencia de perfil y variante (`T47`, último bloque)

- [ ] `T47` (#107) cerrado y mergeado en `develop`

**Alcance**: migración Alembic que agrega perfil y variante a `vaaet_ops.pipeline_runs`, más el repositorio en `vaaet-persistence`. Requiere plan mode, aprobación (`RN-12`) y actualizar [data-model.md](../data-model.md).

**Criterio de cierre**: suite de persistencia con PostgreSQL 17 desechable (migración, *downgrade* y privilegios).

## Fase 8 — Consumo en el laboratorio (`T48`, último bloque)

- [ ] `T48` (#108) cerrado y mergeado en `develop`

**Alcance**:
- Registrar perfil y variante en el `manifest.json` de la corrida del notebook (no en el manifiesto del bundle v3).
- Incluir variante y perfil en el `training_input_lock` (nueva versión del contrato; requiere aprobación) y permitir filtrar o estratificar el entrenamiento por variante. Los minutos con variante no de referencia siguen siendo elegibles si están trazados (ADR-0042).
- Los holdouts congelados admiten sólo minutos de la variante de referencia.
- La ficha técnica del Registro de modelos declara las variantes incluidas, sin modificar el manifiesto del bundle v3.

**Criterio de cierre**: pruebas de `vaaet-ml` sin `postgres` y auditoría de notebooks en verde.

---

## Ajustes a tickets existentes

| Ticket | Ajuste |
|---|---|
| `T11` (`SPEC-03`) | En modo sin píxeles quemados, `render_encode` no se ejecuta y así se refleja en `PipelineMetrics`. |
| `T25` (`SPEC-07`) | Usar `inspect_video()` para rechazar VFR, rotación o duración fuera de rango, y fijar un tiempo máximo verificable para un clip de 2 min. |
| `T39` (`SPEC-11`) | Imagen `api` con PyTorch CPU-only y caché del modelo exportado (si se aprueba `T46`). |
| `T40` (`SPEC-11`) | Instancia x86 Intel elegible y medición de RAM pico del worker como evidencia. |
