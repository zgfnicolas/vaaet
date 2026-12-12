# Roadmap — VAAET

Última actualización: 2026-12-11

Este roadmap organiza la evolución del proyecto en fases secuenciales con criterios de salida verificables, sin prometer fechas fijas. Este documento es la **fuente canónica** de la asignación de specs a fases ([ADR-0044](adr/0044-internal-layered-modular-architecture.md) §11); el [plan maestro](plans/2026-12-04-vaaet-evolution-master-plan.md) y los issues remiten acá.

| Fase | Specs y tickets |
|---|---|
| 0 | `SPEC-14` (toolchain uv + pnpm y, con `T62`, Python 3.12–3.13 de [ADR-0050](adr/0050-python-3-12-baseline-for-the-monorepo.md)), `SPEC-01`, `SPEC-12` (incluye `T59`–`T61`), `SPEC-02` (`T05`, `T06`, `T07`) |
| 1 | `SPEC-03`, `SPEC-04`, `SPEC-05`, más `T63` (tras `T12` y `T16`), `T08` (tras `T17` y `T03`), `T09` (tras `T63` y `T08`) y `T38` (base de Compose, `SPEC-11`) |
| 2 | `SPEC-06`, `SPEC-07`, `SPEC-08` |
| 3 | `SPEC-09`, `SPEC-10`, más `T57` (retiro de la revisión HITL en notebooks, tras `T22` y `T34`) |
| 4 | `SPEC-11` (salvo `T38`), `SPEC-13` |

`T38` crea en la Fase 1 la base de `docker-compose.yml` (bases de datos y `db-migrate`), y cada ticket que hace ejecutable un servicio lo agrega: `T16` el `olap-runner`, `T20` la `api` y `T25` el `worker` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §9); la SPA de `SPEC-09` no agrega servicio: Vite la sirve en desarrollo y el build entra en la imagen de `caddy` (ADR-0049 §9). `T24` agrega `caddy` de desarrollo para `/media` y `T39` su imagen con la SPA y el TLS de la demo ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §12). `SPEC-11` cierra los perfiles `demo` y `dev-s3`, las imágenes y el CI/CD.

---

## Fase 0 — Toolchain uv + pnpm, laboratorio de 5 notebooks pedagógicos, VS Code + Colab y DVC en Cloudflare R2 (`vaaet-core 0.2.2` · `vaaet-persistence 0.3.3` · `vaaet-ml 4.9.3`)

**Objetivo**: consolidar la evidencia real en el puente, simplificar el laboratorio separando el *bootstrap* inicial del reentrenamiento HITL recurrente (`ADR-0040`), habilitar ejecución idéntica en Colab Web y VS Code, y habilitar auditoría histórica $1..N$ sobre Cloudflare R2.

- Migrar todo lo Python a un workspace **uv** con `uv.lock` único y CI con `uv sync --locked`, y fijar **pnpm** + Node 26 LTS para el frontend (`SPEC-14`, `ADR-0044`).
- Fijar la variante de referencia del detector y los perfiles de ejecución (`SPEC-12`, `ADR-0042`).
- Desacoplar `drive.mount()`, `files.upload()` y `userdata.get()` detrás de un adaptador en `vaaet-ml/src/` para correr idéntico en **Colab Web** y **VS Code (`Google.colab`)** usando únicamente **PostgreSQL directo** y **DVC sobre S3-compatible / Cloudflare R2** (`ADR-0041`).
- Estandarizar la ingesta a **PostgreSQL directo** (el retiro definitivo de lo heredado es `T09`, en la Fase 1) retirando la conversión de backups `.backup → CSV` y los flujos portables de Google Drive (`convert-postgres-backup.py`, `export-training-dataset.py`, `database_backup.py`, `postgres_restore.py`), y profesionalizar `vaaet-registry` retirando `dvc-gdrive` y sumando `doctor --check-remote`, `verify`, `inspect`, `promote` y convención SemVer `model/{pilot|candidate|prod}-vX.Y.Z` (`ADR-0041`).
- Separar `train_traffic_state_classifier.ipynb` en dos notebooks delgados (≤ 20 celdas que invocan las etapas de `vaaet_ml.workflows`, con explicaciones coloquiales de cada celda, variable, gráfico, OKR y KPI; `ADR-0044`):
  1. `02_train_seed_bootstrap.ipynb` (`T07`, Fase 0; uso único que lee `vaaet_raw.traffic_data` en `postgres-oltp` dentro de `BEGIN READ ONLY` + *weak supervision* → `model/pilot-vX.Y.Z`);
  2. `03_retrain_hitl_classifier.ipynb` (`T63`, Fase 1, tras `T12` y `T16`; flujo principal recurrente que lee `gold` en `postgres-olap` filtrado por el **Corte de reentrenamiento** registrado en `vaaet_ops.retraining_cuts`, aplica **Memoria proxy decreciente** por clase, archiva **Instantánea inmutable de entrenamiento** en Parquet en R2/S3 para versiones certificadas y muestra EDA + tablero de OKRs/KPIs + semáforo de gates).
- Extender `05_evaluate_models_and_eda.ipynb` (`T08`, Fase 1, tras `T17` y `T03`; *read-only*, `RN-08`) para comparar emparejadamente $1..N$ revisiones históricas desde Cloudflare R2 sobre el mismo `vaaet-human-holdout-v2` con *storytelling* comparativo y verificación de Paradoja de Simpson.
**Criterio de salida**: CI corre con uv y `uv.lock`; los notebooks de esta fase (`01_`, `02_` y `04_`) son delgados y portables entre Colab Web y VS Code; `vaaet-registry` opera sobre R2 y existe el bundle piloto de la semilla (`model/pilot-*`). El bundle certificado y el retiro de Drive se exigen al salir de la Fase 1.

---

## Fase 1 — Extensión síncrona `FrameOverlay` (`vaaet-core`) y Data Warehouse Medallón (`vaaet-persistence[analytics]`)

**Objetivo**: construir los cimientos de visión limpia, almacén analítico aislado (`postgres-olap`) y minería estadística compartida sin romper `RN-01`..`RN-17` (`ADR-0037`, `ADR-0039`).

- Extender `vaaet-core` de forma estrictamente síncrona (`RN-03`) para emitir trazas opcionales por cuadro (`FrameOverlay`) sin quemar píxeles.
- Extender la cadena Alembic OLTP (desde `0008`, después de la `0007` de `T47`) con las tablas de la aplicación (`vaaet_ops.retraining_cuts`, `analysis_jobs`, `hitl_sample`; fuentes y alertas en el esquema nuevo `vaaet_app`, ADR-0053 §6), `review_mode` en `human_validations` ([ADR-0052](adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md)) y los roles SQL de ADR-0044; `provision-roles.sql` crea el esquema `vaaet_web` y `vaaet_web_role`, cuyas tablas de identidad son de Django (ADR-0049 §3).
- Implementar en `vaaet-persistence` una segunda cadena Alembic independiente (`migrations_olap/`) para `postgres-olap` (`bronze`, `silver`, `quarantine.telemetry_rejections`, esquema estrella `gold` con `fct_traffic_minute`, `fct_model_evaluation_minute`, `dim_time`, `dim_camera_view` SCD2, `dim_model_bundle` SCD2 y plano de control `ops.*`).
- Implementar el runner Medallón idempotente en `vaaet_persistence.olap` (contenedor `olap-runner`) (extracción `READ ONLY REPEATABLE READ` con *watermark* atómico, *overlap*, *safety lag*, `pg_advisory_lock`, calidad bloqueante, **Publicación atómica** multi-tabla y rollback) consumiendo [`contracts/sources.yml`](../contracts/sources.yml) y [`contracts/metrics.yml`](../contracts/metrics.yml).
- Implementar los módulos compartidos de minería clásica `float64` en `vaaet_persistence.mining` (extra `[analytics]`) (EDA progresivo + Paradoja de Simpson, STL+MAD, `Isolation Forest`, Clustering+ARI+PCA, Cadenas de Markov y KS+ECE+Kappa); el PSI vive en `vaaet-core` ([ADR-0047](adr/0047-shared-psi-in-core-and-bundle-drift-reference.md)) y lo reutilizan la minería y el laboratorio.

- Completar en el laboratorio `03_retrain_hitl_classifier` (`T63`), con la exclusión de los clips del holdout al armar cada lote ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §1), `05_evaluate_models_and_eda` (`T08`) y el retiro de Drive y de los flujos heredados (`T09`).
- Completar el holdout humano congelado con soporte suficiente por clase (`Normal`, `Reduced`, `Congested`) y promover el primer bundle certificado por decisión humana.

**Criterio de salida**: `03_retrain_hitl_classifier` corre sobre un corte con la exclusión del holdout verificada por prueba; existe un bundle certificado con todos los gates aprobados y Drive está retirado del laboratorio; tests de idempotencia, crash entre escritura y watermark, equivalencia incremental vs. full refresh, SCD2, publicación/rollback y minería estadística en verde sobre PostgreSQL 17.

---

## Fase 2 — Backend único modular `vaaet-app/api` (Django + Django Ninja `/api/v1` + SSE + RBAC de 6 roles)

**Objetivo**: habilitar el único servicio backend consumiendo exclusivamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`, `ADR-0040`).

- Implementar `vaaet_api` como monolito modular por capas (`ADR-0044`): autenticación con sesiones de Django como BFF (Argon2, cookie `HttpOnly`, CSRF + `Origin`, `django-axes` y admin `/ops/` para usuarios, `ADR-0049`), RBAC de **6 roles granulares** con permisos (`super_admin`, `admin`, `operator`, `hitl_reviewer`, `data_engineer`, `ml_engineer`) y errores **RFC 9457**.
- Implementar el **Gestor de Fuentes de Video** sobre `VideoSourcePort` con sus 3 conectores (**Conector Replay** determinista, **Conector de Carga de clips** acotados y **Conector RTSP/HLS** autenticado de 60 s) y un único stream SSE por topics ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §5); los conectores 2 y 3 se ejecutan en el worker de jobs (`vaaet_ops.analysis_jobs`, concurrencia 1).
- Implementar el **Catálogo de alertas** cerrado de 8 tipos ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md)) con **Destinos de alertas** gestionados desde la web y cifrados con sobre sellado ([ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md)), **Bandeja HITL** (**Triage prioritario** ciego hasta envío + **Muestreo ciego** uniforme `VAAET_HITL_BLIND_RATE=0.10` que sortea el worker al reservar, para la auditoría de errores silenciosos), capa semántica con *allowlist* desde `contracts/metrics.yml` y endpoints de `ml_ops` (**Corte de reentrenamiento**).
- Exportar y versionar el contrato `contracts/openapi/vaaet-api-v1.json`.

**Criterio de salida**: contrato OpenAPI `/api/v1` congelado, pruebas de integración end-to-end contra `postgres-oltp` y `postgres-olap`, validación *manifest-first* (`RN-06`) y pruebas negativas de autorización entre roles en verde.

---

## Fase 3 — Frontend `vaaet-app/web` (React SPA + Canvas HUD + HITL + Tableros diferenciados)

**Objetivo**: entregar la interfaz web completa diferenciada por rol, consumiendo exclusivamente `/api/v1` y SSE.

- Monitoreo con reproductor H.264 limpio, **Superposición visual (HUD)** en `<canvas>` activable con latencia cero, centro de alertas y Gestor de Fuentes de Video (`sources:manage`).
- `/account` (sesiones propias y cambio de contraseña) y el panel de gobernanza de sólo lectura (`governance:view`); cuentas y roles en la **Consola `/ops/`**.
- **Bandeja HITL** (`hitl_reviewer`) con visor `±2 min`, ocultamiento del juicio del modelo hasta confirmar la **Etiqueta validada** y exigencia de nota + contexto para **Accidente confirmado** (`RN-05`).
- Tablero `data_engineer` (salud Medallón, frescura visible, cuarentena, rollback, cubos ROLAP y minería vial) y tablero `ml_engineer` (F1/ECE/Kappa, **Deriva de covariables** PSI/KS, chequeo de Paradoja de Simpson, progreso de memoria proxy y registro de **Corte de reentrenamiento**), separando siempre observado vs. estimado.
- Cliente generado desde OpenAPI (`openapi-typescript` + `openapi-fetch`) con verificación de *drift* en CI; capas `app/` → `features/` → `shared/` (`ADR-0049` §8).
- Aviso legal visible con enlace al tag público, licencia `AGPL-3.0-only` y atribución a Ultralytics.

**Criterio de salida**: recorrido completo validado en `dev` Docker Compose para los 6 roles RBAC.

---

## Fase 4 — Demostración temporal en AWS (máx. 7 días, vía `AGPL-3.0-only`)

**Objetivo**: desplegar una demostración reproducible y acotada para la cátedra LSI sin costos sorpresivos ni riesgos legales.

- Cerrar `docker-compose.yml` (iniciado por `T38` en la Fase 1) con los perfiles `demo` (TLS de Caddy, que llega con `T39`; Caddy está en todos los perfiles desde `T24`) y `dev-s3` (MinIO), imágenes por desplegable construidas con `uv sync --no-dev --package` y pnpm, y CI/CD (`SPEC-11`).
- Completar íntegramente el [checklist de demo pública AGPL-3.0](governance/agpl-demo-release-checklist.md) sin filas `Pendiente` y cero material privado SISE.
- Aprovisionar en AWS, sobre una cuenta nueva en plan Free (sin cargos), el stack CloudFormation de `infra/aws/` siguiendo [aws-temporary-demo-runbook.md](operations/aws-temporary-demo-runbook.md) (mismo `docker-compose.yml`, encendido manual por presentación; `ADR-0043`, `SPEC-13`).
- Ejecutar el cierre y destrucción de recursos al finalizar la ventana registrando evidencia de limpieza.

**Criterio de salida**: demostración ejecutada con éxito, recursos AWS eliminados y verificados por barrido de tags, y cuenta AWS cerrada.

---

## Más adelante — Evolución posterior

- Observabilidad operativa dedicada (`docs/observability.md`) y despliegue permanente (`docs/deployment.md`) sólo ante infraestructura continua.
- Calibración cinemática respaldada por *ground truth* físico (radar/GPS) o detección automática de cambios de encuadre.
- Evaluación de particionamiento mensual de PostgreSQL por `record_time` al superar 10 millones de filas o evidencia medida de planes de consulta.
