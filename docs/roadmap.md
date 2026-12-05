# Roadmap — VAAET

Última actualización: 2026-12-04

Este roadmap organiza la evolución del proyecto en fases secuenciales con criterios de salida verificables, sin prometer fechas fijas. El detalle operativo por fase vive en el [plan maestro activo](plans/2026-12-04-vaaet-evolution-master-plan.md).

---

## Fase 0 — Laboratorio de 5 notebooks pedagógicos, VS Code + Colab y DVC en Cloudflare R2 (`vaaet-core 0.2.2` · `vaaet-persistence 0.3.3` · `vaaet-ml 4.9.3`)

**Objetivo**: consolidar la evidencia real en el puente, simplificar el laboratorio separando el *bootstrap* inicial del reentrenamiento HITL recurrente (`ADR-0040`), habilitar ejecución idéntica en Colab Web y VS Code, y habilitar auditoría histórica $1..N$ sobre Cloudflare R2.

- Desacoplar `drive.mount()`, `files.upload()` y `userdata.get()` detrás de un adaptador en `vaaet-ml/src/` para correr idéntico en **Colab Web** y **VS Code (`Google.colab`)** usando únicamente **PostgreSQL directo** y **DVC sobre S3-compatible / Cloudflare R2** (`ADR-0041`).
- Estandarizar la ingesta a **PostgreSQL directo** retirando la conversión de backups `.backup → CSV` y los flujos portables de Google Drive (`convert-postgres-backup.py`, `export-training-dataset.py`, `database_backup.py`, `postgres_restore.py`), y profesionalizar `vaaet-registry` retirando `dvc-gdrive` y sumando `doctor --check-remote`, `verify`, `inspect`, `promote` y convención SemVer `model/{pilot|candidate|prod}-vX.Y.Z` (`ADR-0041`).
- Separar `train_traffic_state_classifier.ipynb` en dos notebooks delgados (< 15–20 celdas, toda la lógica dura en `vaaet-ml/src/` y explicaciones coloquiales de cada celda, variable, gráfico, OKR y KPI):
  1. `train_seed_bootstrap.ipynb` (uso único conectado directamente a `vaaet_raw.traffic_data` en PostgreSQL + *weak supervision* → `model/pilot-vX.Y.Z`);
  2. `retrain_hitl_classifier.ipynb` (flujo principal recurrente que lee el **Corte de reentrenamiento** ya validado por humanos desde PostgreSQL, aplica **Memoria proxy decreciente** por clase, archiva **Instantánea inmutable de entrenamiento** en Parquet en R2/S3 para versiones certificadas y muestra EDA + tablero de OKRs/KPIs + semáforo de gates).
- Extender `evaluate_models_and_eda.ipynb` (*read-only*, `RN-08`) para comparar emparejadamente $1..N$ revisiones históricas desde Cloudflare R2 sobre el mismo `vaaet-human-holdout-v2` con *storytelling* comparativo y verificación de Paradoja de Simpson.
- Completar el holdout humano congelado con soporte suficiente por clase (`Normal`, `Reduced`, `Congested`) y promover el primer bundle certificado por decisión humana.

**Criterio de salida**: los 5 notebooks son ultradelgados, portables entre Colab Web y VS Code, `vaaet-registry` opera sobre R2 y existe un bundle certificado con todos los gates aprobados.

---

## Fase 1 — Extensión síncrona `FrameOverlay` (`vaaet-core`) y Data Warehouse Medallón (`vaaet-persistence[analytics]`)

**Objetivo**: construir los cimientos de visión limpia, almacén analítico aislado (`postgres-olap`) y minería estadística compartida sin romper `RN-01`..`RN-15` (`ADR-0037`, `ADR-0039`).

- Extender `vaaet-core` de forma estrictamente síncrona (`RN-03`) para emitir trazas opcionales por cuadro (`FrameOverlay`) sin quemar píxeles.
- Implementar en `vaaet-persistence[analytics]` las migraciones Alembic de `postgres-olap` (`bronze`, `silver`, `quarantine.telemetry_rejections`, esquema estrella `gold` con `fct_traffic_minute`, `fct_model_evaluation_minute`, `dim_time`, `dim_camera_view` SCD2, `dim_model_bundle` SCD2 y plano de control `ops.*`).
- Implementar el runner Medallón idempotente (extracción `READ ONLY REPEATABLE READ` con *watermark* atómico, *overlap*, *safety lag*, `pg_advisory_lock`, calidad bloqueante, **Publicación atómica** multi-tabla y rollback) consumiendo [`contracts/sources.yml`](../contracts/sources.yml) y [`contracts/metrics.yml`](../contracts/metrics.yml).
- Implementar los módulos compartidos de minería clásica `float64` (EDA progresivo + Paradoja de Simpson, STL+MAD, `Isolation Forest`, Clustering+ARI+PCA, Cadenas de Markov y PSI/KS+ECE+Kappa).

**Criterio de salida**: tests de idempotencia, crash entre escritura y watermark, equivalencia incremental vs. full refresh, SCD2, publicación/rollback y minería estadística en verde sobre PostgreSQL 17.

---

## Fase 2 — Backend único modular `vaaet-app/api` (FastAPI `/api/v1` + SSE + RBAC de 6 roles)

**Objetivo**: habilitar el único servicio backend consumiendo exclusivamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`, `ADR-0040`).

- Implementar autenticación (`Argon2` + JWT/sesión HTTP-only), RBAC de **6 roles granulares** (`super_admin`, `admin`, `operator`, `hitl_reviewer`, `data_engineer`, `ml_engineer`) y errores **RFC 9457**.
- Implementar el **Gestor de Fuentes de Video** sobre `VideoSourcePort` con sus 3 conectores (Replay 24/7 determinista, Carga manual de clips acotados y RTSP/HLS autenticado de 60 s) y push SSE.
- Implementar motor de alertas configurables (`JSONB` + *cooldown* + Webhook opcional), **Bandeja HITL** (**Triage prioritario** ciego hasta envío + **Muestreo ciego** 5–10 %), capa semántica con *allowlist* desde `contracts/metrics.yml` y endpoints de `ml_ops` (**Corte de reentrenamiento**).
- Entregar `docker-compose.yml` unificado con los 4 servicios (`postgres-oltp`, `postgres-olap`, `api`, `web`).

**Criterio de salida**: contrato OpenAPI `/api/v1` congelado, pruebas de integración end-to-end contra `postgres-oltp` y `postgres-olap`, validación *manifest-first* (`RN-06`) y pruebas negativas de autorización entre roles en verde.

---

## Fase 3 — Frontend `vaaet-app/web` (Next.js UI/BFF + Canvas HUD + HITL + Tableros diferenciados)

**Objetivo**: entregar la interfaz web completa diferenciada por rol, consumiendo exclusivamente `/api/v1` y SSE.

- Monitoreo con reproductor H.264 limpio, **Superposición visual (HUD)** en `<canvas>` activable con latencia cero, centro de alertas y Gestor de Fuentes de Video (`super_admin`).
- **Bandeja HITL** (`hitl_reviewer`) con visor `±2 min`, ocultamiento del juicio del modelo hasta confirmar la **Etiqueta validada** y exigencia de nota + contexto para **Accidente confirmado** (`RN-05`).
- Tablero `data_engineer` (salud Medallón, frescura visible, cuarentena, rollback, cubos ROLAP y minería vial) y tablero `ml_engineer` (F1/ECE/Kappa, **Deriva de covariables** PSI/KS, chequeo de Paradoja de Simpson, progreso de memoria proxy y registro de **Corte de reentrenamiento**), separando siempre observado vs. estimado.
- Aviso legal visible con enlace al tag público, licencia `AGPL-3.0-only` y atribución a Ultralytics.

**Criterio de salida**: recorrido completo validado en `dev` Docker Compose para los 6 roles RBAC.

---

## Fase 4 — Demostración temporal en AWS (máx. 7 días, vía `AGPL-3.0-only`)

**Objetivo**: desplegar una demostración reproducible y acotada para la cátedra LSI sin costos sorpresivos ni riesgos legales.

- Completar íntegramente el [checklist de demo pública AGPL-3.0](governance/agpl-demo-release-checklist.md) sin filas `Pendiente` y cero material privado SISE.
- Aprovisionar en AWS, sobre una cuenta nueva en plan Free (sin cargos), el stack CloudFormation de `infra/aws/` siguiendo [aws-temporary-demo-runbook.md](operations/aws-temporary-demo-runbook.md) (mismo `docker-compose.yml`, encendido manual por presentación; `ADR-0043`, `SPEC-13`).
- Ejecutar el cierre y destrucción de recursos al finalizar la ventana registrando evidencia de limpieza.

**Criterio de salida**: demostración ejecutada con éxito, recursos AWS eliminados y verificados por barrido de tags, y cuenta AWS cerrada.

---

## Más adelante — Evolución posterior

- Observabilidad operativa dedicada (`docs/observability.md`) y despliegue permanente (`docs/deployment.md`) sólo ante infraestructura continua.
- Calibración cinemática respaldada por *ground truth* físico (radar/GPS) o detección automática de cambios de encuadre.
- Evaluación de particionamiento mensual de PostgreSQL por `record_time` al superar 10 millones de filas o evidencia medida de planes de consulta.
