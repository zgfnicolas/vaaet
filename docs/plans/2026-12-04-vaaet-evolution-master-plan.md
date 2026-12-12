# Plan maestro de evolución — VAAET (5 Notebooks + Medallón OLAP + `vaaet-app`)

- Fecha: 2026-12-04
- Estado: Activo (ejecutar **una fase por vez** con revisión humana al cierre de cada fase)
- Referencias normativas: [roadmap.md](../roadmap.md), [stack.md](../stack.md), [application-architecture.md](../application-architecture.md), [design.md](../design.md), [analytics-architecture.md](../analytics-architecture.md), [roles.md](../roles.md), [ADR-0037](../adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0039](../adr/0039-isolated-postgres-olap-medallion-atomic-publication.md), [ADR-0040](../adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0041](../adr/0041-direct-postgres-ingestion-and-s3-model-registry.md), [ADR-0044](../adr/0044-internal-layered-modular-architecture.md), [GLOSSARY.md](../../GLOSSARY.md)
- **Precedencia**: la asignación de specs a fases y el orden canónico viven en [roadmap.md](../roadmap.md); la arquitectura interna, los servicios de Compose, los roles SQL y la toolchain (uv + pnpm) en ADR-0044. Ante cualquier diferencia con el detalle de este plan, rigen esos documentos.
- **Detalle desactualizado conocido** (rige lo indicado): el PSI vive en `vaaet-core` ([ADR-0047](../adr/0047-shared-psi-in-core-and-bundle-drift-reference.md), `T43`); Compose nace en la Fase 1 con `T38` (ADR-0051 §9); la Fase 0 sale con el bundle piloto y la certificación pasa a la Fase 1 (`T63`, `T08`, `T09`); el Gestor de Fuentes exige `sources:manage` (`admin` y `super_admin`); el término es **Conector Replay**; faltan acá `T57` y `T59`–`T63` (ver [roadmap.md](../roadmap.md)).

---

## Regla de ejecución

Cada fase se ejecuta en su propia rama/PR, preserva intactas las reglas `RN-01`..`RN-15` y exige validación completa (`ruff`, `pyright`, `pytest`, `compileall`, auditoría de notebooks y `git diff --check`) antes de avanzar a la fase siguiente.

---

## Fase 0 — Laboratorio de 5 notebooks pedagógicos, Colab Web ↔ VS Code y DVC en Cloudflare R2

**Alcance**:
- Desacoplar `drive.mount()`, `files.upload()` y `userdata.get()` en `vaaet-ml/src/` para ejecutar idéntico en **Google Colab Web** y en **VS Code (`Google.colab`)** usando únicamente **PostgreSQL directo** y **Cloudflare R2 / S3** (`ADR-0041`).
- Retirar la ingesta basada en conversión de backups y Google Drive (`convert-postgres-backup.py`, `export-training-dataset.py`, `database_backup.py`, `postgres_restore.py`, `dvc-gdrive`, `RegistryProvider.GDRIVE`) y extender `vaaet-registry` con `doctor --check-remote`, `verify`, `inspect`, `promote` y convención SemVer `model/{pilot|candidate|prod}-vX.Y.Z` (`ADR-0041`).
- *(Desactualizado conocido: los nombres y la fase vigentes están en el [roadmap](../roadmap.md); los notebooks son `01_`..`05_` y el retiro de Drive es `T09`, Fase 1.)*
- Separar `train_traffic_state_classifier.ipynb` en dos notebooks delgados (≤ 20 celdas, lógica dura en `vaaet-ml/src/`, explicación coloquial en cada celda e interpretación explícita de cada métrica, variable, gráfico, OKR y KPI; `ADR-0040`):
  - `train_seed_bootstrap.ipynb` (uso único conectado directamente a `vaaet_raw.traffic_data` en PostgreSQL + *weak supervision* → `model/pilot-vX.Y.Z`);
  - `retrain_hitl_classifier.ipynb` (flujo recurrente principal que lee el **Corte de reentrenamiento** ya validado por humanos desde PostgreSQL, aplica **Memoria proxy decreciente** por clase, archiva **Instantánea inmutable de entrenamiento** en Parquet en R2/S3 para versiones certificadas y muestra tablero ejecutivo de OKRs/KPIs + semáforo de gates).
- Corregir numeración de secciones en `analyze_traffic_video.ipynb` y extender `evaluate_models_and_eda.ipynb` (*read-only*, `RN-08`) para comparar emparejadamente $1..N$ revisiones desde Cloudflare R2 sobre el mismo `vaaet-human-holdout-v2` con *storytelling* comparativo y chequeo de Paradoja de Simpson.
- Actualizar `AGENTS.md` y `test_repository_structure.py` para el conjunto de 5 notebooks.

**Criterio de cierre**: 5 notebooks auditados en verde (`F821` + `audit_notebooks.py`), `vaaet-registry doctor` sobre R2 verificado manualmente y tests de `vaaet-ml` en verde.

---

## Fase 1 — Extensión síncrona `FrameOverlay` (`vaaet-core`) y Data Warehouse Medallón (`vaaet-persistence[analytics]`)

**Alcance**:
- Agregar exportación síncrona opcional de trazas por cuadro (`FrameOverlay`) en `vaaet-core/src/vaaet/vision/` sin hilos, colas ni cambios sobre `RN-01`..`RN-04` (`ADR-0037`).
- Incorporar en `vaaet-persistence[analytics]` las migraciones Alembic para **`postgres-olap`** (`bronze`, `silver`, `quarantine.telemetry_rejections`, esquema estrella `gold` con `fct_traffic_minute`, `fct_model_evaluation_minute`, `dim_time`, `dim_camera_view` SCD2, `dim_model_bundle` SCD2, plano de control `ops.*` y roles `vaaet_olap_reader_role` / `vaaet_olap_runner_role`, `ADR-0039`).
- Implementar el runner Medallón idempotente (extracción `READ ONLY REPEATABLE READ`, *watermark* compuesto atómico con *overlap* y *safety lag*, `pg_advisory_lock`, calidad bloqueante, **Publicación atómica** multi-tabla y rollback) consumiendo [`contracts/sources.yml`](../../contracts/sources.yml) y [`contracts/metrics.yml`](../../contracts/metrics.yml).
- Implementar en `vaaet-persistence[analytics]` los módulos compartidos de minería clásica `float64` (EDA progresivo + Paradoja de Simpson, STL+MAD, `Isolation Forest`, Clustering+ARI+PCA, Cadenas de Markov y PSI/KS+ECE+Kappa).

- Las optimizaciones del detector, los perfiles de ejecución y el perfil de video se ejecutan en el [plan de eficiencia del detector](2026-12-05-detector-efficiency-plan.md) (`ADR-0042`, `RN-15`); su `T41` debe mergearse antes de la emisión de `FrameOverlay`, porque ambos tocan `pipeline.py`.

**Criterio de cierre**: pruebas unitarias e integración en PostgreSQL 17 verificando idempotencia, crash entre escritura y watermark, equivalencia incremental vs. full refresh, SCD2 sin solapes, publicación atómica/rollback y minería clásica; cero dependencias web en `vaaet-core` y `vaaet-persistence`.

---

## Fase 2 — Backend único modular `vaaet-app/api` (Django + Django Ninja `/api/v1` + SSE + RBAC de 6 roles)

**Alcance**:
- Habilitar `vaaet-app/api` instalando únicamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`, `ADR-0040`).
- Implementar autenticación con sesiones de Django como BFF (Argon2, cookie `HttpOnly`, CSRF + `Origin`, `django-axes`, `ADR-0049`), RBAC de **6 roles granulares** (`super_admin`, `admin`, `operator`, `hitl_reviewer`, `data_engineer`, `ml_engineer`) y errores **RFC 9457**.
- Implementar el Gestor de Fuentes de Video sobre `VideoSourcePort` (3 conectores: Replay 24/7, Carga manual de clips acotados y RTSP/HLS autenticado de 60 s) + push SSE.
- Implementar alertas `JSONB` con *cooldown* + Webhook opcional, **Bandeja HITL** (**Triage prioritario** ciego hasta envío + **Muestreo ciego** `VAAET_HITL_BLIND_RATE=0.10`), capa semántica con *allowlist* desde `contracts/metrics.yml` y endpoints `ml_ops` (**Corte de reentrenamiento**).
- Entregar `docker-compose.yml` unificado (`postgres-oltp`, `postgres-olap`, `api`; la SPA la sirve Vite en `dev` y Caddy en `demo`, `ADR-0049`) para entorno `dev`.

**Criterio de cierre**: contrato OpenAPI `/api/v1` verificado, pruebas de integración API + `postgres-oltp`/`postgres-olap`, validación *manifest-first* (`RN-06`) y pruebas negativas de autorización entre roles en verde.

---

## Fase 3 — Frontend `vaaet-app/web` (React SPA + Canvas HUD + HITL + Tableros diferenciados)

**Alcance**:
- SPA React estrictamente como interfaz, consumiendo `/api/v1` y SSE en el mismo origen; el BFF es Django (`ADR-0049`).
- Monitoreo con reproductor H.264 limpio, **Superposición visual (HUD)** en `<canvas>` con toggle de latencia cero, centro de alertas y Gestor de Fuentes de Video (`super_admin`).
- **Bandeja HITL** (`hitl_reviewer`) con visor `±2 min`, ocultamiento del juicio del modelo hasta confirmar **Etiqueta validada** y exigencia de nota + contexto para **Accidente confirmado** (`RN-05`).
- Tablero `data_engineer` (salud Medallón, frescura visible, cuarentena, rollback, cubos ROLAP y minería vial) y tablero `ml_engineer` (F1/ECE/Kappa, **Deriva de covariables** PSI/KS, chequeo de Paradoja de Simpson, progreso de memoria proxy y registro de **Corte de reentrenamiento**), separando observado vs. estimado.
- Aviso legal visible con enlace al tag público, licencia `AGPL-3.0-only` y atribución a Ultralytics.

**Criterio de cierre**: flujo completo verificado en entorno `dev` Docker Compose para los 6 roles RBAC.

---

## Fase 4 — Demo temporal en AWS (máx. 7 días, vía `AGPL-3.0-only`)

**Alcance**:
- Completar todas las filas del [checklist AGPL](../governance/agpl-demo-release-checklist.md) sin estados `Pendiente` y cero material privado SISE.
- Desplegar `docker-compose.yml` sobre una cuenta nueva en plan Free (sin cargos) con el stack CloudFormation y los scripts de `infra/aws/`, siguiendo [aws-temporary-demo-runbook.md](../operations/aws-temporary-demo-runbook.md) y el [plan de despliegue AWS](2026-12-05-aws-demo-deployment-plan.md) (encendido manual por presentación; `ADR-0043`).
- Ejecutar el cierre y destrucción de recursos al finalizar la ventana de demo registrando evidencia de limpieza y cerrando la cuenta AWS.
- Usar el perfil de ejecución `demo-cpu` en una instancia x86 Intel elegible según el [plan de eficiencia del detector](2026-12-05-detector-efficiency-plan.md) (`ADR-0042`).

**Criterio de cierre**: checklist de cierre del runbook AWS completo, barrido por tag sin recursos activos y cuenta AWS cerrada.
