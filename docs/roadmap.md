# Roadmap — VAAET

Última actualización: 2026-12-03

Este roadmap organiza la evolución del proyecto por fases y criterios de salida, sin prometer fechas fijas.

## Ahora — Laboratorio ML consolidado (`vaaet-core 0.2.2` · `vaaet-persistence 0.3.3` · `vaaet-ml 4.9.3`)

Objetivo: completar evidencia real en el puente con telemetría calibrada, validación humana HITL y comparación controlada de modelos.

- Recolección de telemetría con calibración documentada (`VideoViewPlan` cuando aplique) y verificación manual en Google Colab.
- Construcción del holdout humano congelado con suficiente soporte por clase (`Normal`, `Reduced`, `Congested`) y episodios reales.
- Auditoría Champion--Challenger *read-only* y cierre de gates de elegibilidad del [model card](ml/model-card.md) antes de cualquier promoción DVC.
- Validación periódica de backup y restauración PostgreSQL (`vaaet-db-v3`) y auditoría de comprobantes transaccionales.

**Criterio de salida**: un bundle candidato promovido por decisión humana tras superar los gates de procedencia, calibración y F1-macro sobre holdout humano compatible.

## Próximo — Frontera de aplicación y demo pública (`vaaet-app/`)

Objetivo: habilitar una interfaz o servicio acotado sin violar los límites entre core, persistencia y laboratorio ML.

- Definir y aprobar el alcance funcional y el contrato HTTP versionado en `vaaet-app/`.
- Implementar backend usando exclusivamente `vaaet-core` (validación *manifest-first*) y `vaaet-persistence` (identidad DB propia), nunca `vaaet-ml`.
- Completar el [checklist de demo pública AGPL-3.0](governance/agpl-demo-release-checklist.md) (o verificar licencia Ultralytics Enterprise fuera de Git) y el [runbook temporal AWS](operations/aws-temporary-demo-runbook.md) si aplica.

**Criterio de salida**: contrato HTTP versionado aprobado, pruebas de integración end-to-end del backend y evidencia legal/de activos verificada antes del primer despliegue.

## Más adelante — Evolución operacional

- Evaluación de métricas operacionales, observabilidad (`docs/observability.md`) y documento de despliegue (`docs/deployment.md`) cuando exista infraestructura real.
- Análisis de escalado multi-vista o mejoras de cinemática respaldadas por ground truth medido (radar/GPS).
- Revisión de particionamiento PostgreSQL únicamente al superar 10 millones de filas o evidencia medida de planes de consulta.
