# Roadmap — VAAET

Última actualización: 2026-12-04

Este roadmap organiza la evolución del proyecto en fases secuenciales con criterios de salida verificables, sin prometer fechas fijas. El detalle operativo de tareas por fase vive en el [plan maestro activo](plans/2026-12-04-vaaet-evolution-master-plan.md).

---

## Fase 0 — Laboratorio ML consolidado y compatibilidad VS Code + Colab (`vaaet-core 0.2.2` · `vaaet-persistence 0.3.3` · `vaaet-ml 4.9.3`)

**Objetivo**: consolidar la evidencia real en el Puente General Manuel Belgrano, eliminar el acoplamiento exclusivo a la UI web de Colab y habilitar auditoría histórica multi-modelo sobre Cloudflare R2.

- Ejecutar las 4 notebooks desde **VS Code con la extensión oficial `Google.colab`** desacoplando `drive.mount()` y `files.upload()` hacia variables de entorno, PostgreSQL y **DVC + Cloudflare R2** (`vaaet-registry`).
- Adelgazar [train_traffic_state_classifier.ipynb](../vaaet-ml/notebooks/training/train_traffic_state_classifier.ipynb) moviendo lógica procedural a `vaaet_ml`, corregir numeración de secciones e incorporar un panel ejecutivo de OKRs/KPIs y semáforo de gates ([model-card.md](ml/model-card.md)).
- Extender [evaluate_models_and_eda.ipynb](../vaaet-ml/notebooks/evaluation/evaluate_models_and_eda.ipynb) (*read-only*, `RN-08`) para comparar el candidato contra el modelo `production` vigente y una lista $1..N$ de revisiones históricas sobre el mismo `vaaet-human-holdout-v2`.
- Completar el holdout humano congelado con soporte suficiente por clase (`Normal`, `Reduced`, `Congested`) y promover el primer bundle candidato por decisión humana.

**Criterio de salida**: las 4 notebooks operan sin fricción en VS Code + Colab, `vaaet-registry` opera sobre Cloudflare R2 y existe un bundle certificado con todos los gates aprobados.

---

## Fase 1 — Extensión síncrona del core y capa analítica ROLAP (`vaaet-core` + `vaaet-persistence`)

**Objetivo**: preparar los contratos de datos y visión que consumirá `vaaet-app` sin romper ninguna regla `RN-01`..`RN-14`.

- Extender `vaaet-core` de forma estrictamente síncrona (`RN-03`) para emitir trazas opcionales por cuadro (`FrameOverlay`) que permitan renderizar la **Superposición visual (HUD)** sin quemar píxeles ([ADR-0037](adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md)).
- Incorporar mediante migración Alembic aprobada (`0007+`, fuera de notebooks, `RN-12`) el esquema **`vaaet_analytics`** con modelo estrella (`fact_traffic_minute`, `dim_time`, `dim_view_segment`, `dim_model_bundle`), vistas materializadas ELT y roles PostgreSQL de lectura/aplicación ([ADR-0038](adr/0038-rolap-analytics-schema-on-single-postgresql.md)).
- Implementar en módulos Python tipados (`float64`) los 4 bloques de estadística y minería clásica (`STL/IQR`, `K-Means/GMM + PCA`, `Cadenas de Markov` y `PSI/KS + ECE + Kappa`).

**Criterio de salida**: pruebas unitarias e integración en PostgreSQL 17 en verde, paridad `float64` verificada y cero dependencias web en `vaaet-core` y `vaaet-persistence`.

---

## Fase 2 — Backend `vaaet-app/api` (FastAPI `/api/v1` + SSE + RBAC + HITL)

**Objetivo**: habilitar la frontera HTTP versionada consumiendo únicamente `vaaet-core` y `vaaet-persistence` (nunca `vaaet-ml`).

- Implementar autenticación RBAC de 4 perfiles (`operator`, `hitl_reviewer`, `data_ai_engineer`, `admin`), carga *manifest-first* del bundle v3 (`RN-06`) y endpoints `/api/v1` especificados en [web-app-design.md](web-app-design.md).
- Implementar `VideoSourcePort` con sus dos adaptadores: **Canal Replay 24/7 determinista** (H.264 limpio + SSE) y **Worker asíncrono** para clips cortos autorizados (1–2 min).
- Implementar el motor de alertas configurables (`JSONB` con *cooldown* + Webhook opcional), la API de **Bandeja HITL** (**Triage prioritario** ciego hasta envío + **Muestreo ciego** 5–10 %) y los endpoints ROLAP/estadísticos.

**Criterio de salida**: contrato OpenAPI `/api/v1` congelado, pruebas de integración end-to-end contra PostgreSQL 17 y `docker-compose.yml` funcional en entorno `dev`.

---

## Fase 3 — Frontend `vaaet-app/web` (Next.js + Canvas HUD + HITL + Tablero ROLAP)

**Objetivo**: entregar la experiencia web completa para monitoreo, supervisión humana y análisis de datos/IA.

- Pantalla de monitoreo con reproductor H.264 limpio, capa `<canvas>` sincronizada por SSE y control instantáneo de **Superposición visual (HUD)**.
- Centro de alertas en tiempo real y pantalla de configuración de reglas/webhooks.
- **Bandeja HITL** con visor de contexto `±2 min`, ocultamiento del juicio del modelo hasta confirmar la **Etiqueta validada** y validación obligatoria de nota + contexto para **Accidente confirmado** (`RN-05`).
- Módulo analítico interactivo con cubos ROLAP, gráficos de los 4 bloques estadísticos clásicos, monitor de **Deriva de covariables** y registro de **Corte de reentrenamiento**.

**Criterio de salida**: recorrido completo validado localmente en `dev` para los 4 perfiles RBAC con enlaces legales AGPL-3.0 y atribución Ultralytics visibles.

---

## Fase 4 — Demostración temporal en AWS (máx. 7 días, vía `AGPL-3.0-only`)

**Objetivo**: desplegar una demostración reproducible y acotada para la cátedra LSI sin costos sorpresivos ni riesgos legales.

- Completar íntegramente el [checklist de demo pública AGPL-3.0](governance/agpl-demo-release-checklist.md) (inventario de activos sin pendientes, tag público inmutable y cero material privado SISE).
- Aprovisionar en AWS la instancia dimensionada con créditos Free Tier siguiendo el [runbook temporal AWS](operations/aws-temporary-demo-runbook.md) (mismo `docker-compose.yml`, alertas de facturación y apagado fuera de horario).
- Ejecutar el cierre y destrucción de recursos al finalizar la ventana de demostración registrando la evidencia de limpieza.

**Criterio de salida**: demostración ejecutada con éxito, recursos AWS eliminados y verificación de facturación cerrada.

---

## Más adelante — Evolución posterior

- Observabilidad operativa dedicada (`docs/observability.md`) y guía de despliegue permanente (`docs/deployment.md`) sólo si el proyecto adopta infraestructura continua.
- Calibración cinemática respaldada por *ground truth* físico (radar/GPS) o detección automática de cambios de encuadre.
- Evaluación de particionamiento mensual de PostgreSQL por `record_time` únicamente al superar 10 millones de filas o evidencia medida de planes de consulta.
