# Historial de Cambios — VAAET

Todos los cambios relevantes del proyecto VAAET se documentan en este archivo, siguiendo los estándares de **Semantic Versioning (SemVer)** y la estructura de [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).

## Identificación del Proyecto

| Campo | Detalles |
|---|---|
| **Nombre del Proyecto** | VAAET — Video Advanced Analysis of Traffic |
| **Responsable Técnico** | Facundo Nicolás González |
| **Responsable de Contexto** | Facundo Nicolás González |
| **Repositorio** | [github.com/zgfnicolas/vaaet](https://github.com/zgfnicolas/vaaet) |

---

## [Sin publicar]

### Agregado
- [ADR-0061](docs/adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md), tras la cuarta auditoría de coherencia: estado de medios por reserva (`hold_media`) y copias reanudables; definición única de **Reserva pendiente**; permiso `media:delete_accident`; presentación en la Bandeja con plazo de 15 min y `409`; `watch_state`, formato de `dedup_key`, cooldown y umbral de `hitl_backlog`; alertas del Replay sólo por SSE; regla `job_failed` sembrada; jobs huérfanos sin consumir intento y 15 min de gracia; `GET /api/v1/jobs` y cancelación; `media_deletions` con pedido y resultado; Caddy de desarrollo desde `T24`. Se sincronizan `RN-02`, `RN-16`, `RN-17`, `roles.md`, `data-model.md`, `application-architecture.md`, `stack.md`, `roadmap.md`, `testing.md` (OPS-07 a OPS-14), `design.md`, el glosario, la tabla de licencias y 7 skills. Plan en [`docs/plans/2026-12-12-coherence-audit-4-plan.md`](docs/plans/2026-12-12-coherence-audit-4-plan.md).
- `docs/prd.md` describe la ingesta RTSP/HLS con segmentos de FFmpeg (ADR-0060 §1), y se alinean cinco issues (T12, T20, T25, T26 y T38) con `VAAET_SECRETS_*`, `hitl_sample` sin semilla y segmentos completos.
- [ADR-0059](docs/adr/0059-snake-case-json-for-api-v1.md) (JSON de `/api/v1` en `snake_case`) y [ADR-0060](docs/adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md), tras la tercera auditoría de coherencia: captura RTSP/HLS con FFmpeg como proceso hijo sin hilos en el worker; `review_holds.job_id`, `ops.review_hold_status()` y `ops.review_inbox_candidates()` (la Bandeja no lee `review_holds`); `hitl_sample` sin semilla; auditoría `media_deletions` y `super_admin` para borrar el video de un `Accident`; estados `cancelled` y `expired`, baja lógica de fuentes, eventos `skipped` y purga a 90 días; `VAAET_ENABLE_RTSP_HLS=false` por defecto; variables `VAAET_SECRETS_*` y catálogo único en `docs/stack.md`; Replay sintético; Caddy en todos los perfiles. Nuevas `RN-16` y `RN-17` y precisión de `RN-02`. Se sincronizan `roles.md` §3 como lista canónica de privilegios, `data-model.md` (§6 medios), el SAD, `application-architecture.md` §7 como contrato canónico, `testing.md` (OPS-01 a OPS-06), el contrato del bundle (`drift_reference`), `kpis.md`, `data-lineage.md`, el runbook, el checklist AGPL, el glosario, `.env.example` y 9 archivos de skills. Plan en [`docs/plans/2026-12-12-coherence-audit-3-plan.md`](docs/plans/2026-12-12-coherence-audit-3-plan.md).
- `docs/stack.md` y `docs/application-architecture.md` §3: anotan que, en un hipotético entorno `prod-gpu`, el volumen de medios se reemplazaría por S3 si hiciera falta conservar video más tiempo o compartirlo entre instancias; no es una decisión vigente.
- [ADR-0058](docs/adr/0058-media-storage-and-retention.md): almacenamiento y retención de medios. De un clip subido queda una sola copia reproducible; de RTSP/HLS, un buffer móvil de 10 min. Al cerrar cada ventana, el worker reserva las candidatas a la Bandeja HITL (`vaaet_ops.review_holds`) y conserva su video hasta validarse (tope 30 días); el de un `Accident` validado no caduca; el resto, 7 días. La telemetría se conserva siempre. Borrado manual por clip o por fuente: la API marca y el worker borra. `docs/stack.md` aclara que hay dos entornos (`dev` y `demo`) y que `prod-gpu` es sólo documental. Se propaga a `application-architecture.md`, `data-model.md`, `design.md`, `roles.md`, `testing.md` (MEDIA-05 a MEDIA-09), el runbook AWS, el glosario y 4 skills. Plan en [`docs/plans/2026-12-12-media-retention-plan.md`](docs/plans/2026-12-12-media-retention-plan.md). La alerta `hitl_backlog` no cuenta las ventanas vencidas y la auditoría de errores silenciosos informa la tasa de no respuesta (`application-architecture.md`, `analytics-architecture.md`, skill `ml-lifecycle-tabular-mlp-python`).
- [ADR-0057](docs/adr/0057-video-sources-enabled-in-the-aws-demo.md): en la demo AWS están habilitados el **Conector Replay** (predeterminado) y la **Carga de clips**; el **Conector RTSP/HLS** queda deshabilitado (`VAAET_ENABLE_RTSP_HLS=false`). Los clips subidos son una clase de activo aprobada en el checklist AGPL (precisa `RN-14`): exigen declarar el derecho a usar el video (`422 rights_attestation_required`), no se redistribuyen y se borran con el teardown. Una fuente RTSP/HLS existente queda inactiva mientras el conector esté deshabilitado. Suma `GET /api/v1/sources/kinds`. Confirma los valores por defecto de los destinos de alertas y la rotación del `continuity_id` al reemplazar la URL de una cámara. Se propaga a `application-architecture.md`, `data-model.md`, `design.md`, `testing.md` (DEMO-01 y DEMO-02), el runbook AWS, `business-rules.md` (`RN-14`), el checklist AGPL y el glosario. Plan en [`docs/plans/2026-12-12-demo-video-sources-plan.md`](docs/plans/2026-12-12-demo-video-sources-plan.md).
- [ADR-0056](docs/adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md): credenciales y red de las cámaras RTSP/HLS. Plan en [`docs/plans/2026-12-12-camera-credentials-plan.md`](docs/plans/2026-12-12-camera-credentials-plan.md).
  - La URL completa se cifra con el sobre sellado y las claves de los **Destinos de alertas**; sólo el worker la descifra. La **URL visible** (esquema, host y puerto) sólo la ven quienes tienen `sources:manage`; cualquier cambio exige reenviar la URL y reautenticación reciente; el alta exige declarar la autorización de uso.
  - Red con dos barreras (ADR-0056 §4): validación en la aplicación y filtro de salida en el host de la demo AWS. El worker suma la red `egress` hacia cámaras y webhooks; se fijan las subredes de Compose.
  - La auditoría pasa a `secret_changes` y la rotación a `rotate-secrets-key`.
  - Se propaga a `application-architecture.md`, `data-model.md`, `roles.md`, `design.md`, `prd.md`, `testing.md` (CAM-01 a CAM-04), `stack.md`, el runbook AWS, el glosario y 7 skills.
- [ADR-0055](docs/adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md): los **Destinos de alertas** se gestionan desde la pestaña «Destinos» de `/alerts`, sólo con el permiso nuevo `alert_destinations:manage` (`super_admin`) y reautenticación reciente (`POST /api/v1/auth/reauthenticate`). La URL se guarda cifrada con un sobre sellado ligado a su fila (la API cifra con la clave pública y el worker descifra con la privada), nunca vuelve en una respuesta ni en un error, y la web muestra una pista pública por proveedor. Auditoría append-only aun para el rol de la aplicación, eventos `skipped` con destino inactivo, prueba de destino sin regla y rotación de claves desde el worker. Riesgo residual declarado: una API comprometida puede apuntar un destino a un canal propio. Reemplaza en parte ADR-0054 §5. Dependencia aprobada `pynacl`. Se propaga a `roles.md`, `application-architecture.md`, `data-model.md`, `design.md`, `prd.md` (HU-08), `testing.md` (ALERT-08 a ALERT-12), `stack.md`, el registro de licencias, el runbook AWS, el glosario y 9 skills. Plan en [`docs/plans/2026-12-12-alert-destinations-web-plan.md`](docs/plans/2026-12-12-alert-destinations-web-plan.md).
- [ADR-0054](docs/adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md): **Catálogo de alertas** cerrado de 8 tipos (`incident_candidate`, `accident_confirmed`, `sustained_congestion`, `source_down`, `stale_data`, `job_failed`, `hitl_backlog`, `model_drift`) con audiencia, severidad y plantilla de mensaje sin «accidente» para el candidato (`RN-05`); **Ciclo de vigilancia** del worker para las alertas periódicas; rol `vaaet_olap_watch_role` que sólo ejecuta una función de frescura en `postgres-olap` y funciones `SECURITY DEFINER` con datos mínimos; **Destinos de alertas** por audiencia (su carga como secreto montado la reemplaza ADR-0055), con hosts permitidos de Telegram, Discord y Slack. Se reflejan en `application-architecture.md` §4, `data-model.md`, `roles.md`, `design.md`, `prd.md` (HU-08), `testing.md` (ALERT-02 a ALERT-07), el glosario, el runbook AWS y las skills de API, Django, observabilidad, React y Python. Plan en [`docs/plans/2026-12-12-alert-catalog-plan.md`](docs/plans/2026-12-12-alert-catalog-plan.md).
- [ADR-0053](docs/adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md): precisiones de implementación de `vaaet-app` y del holdout. La exclusión de los clips del holdout se aplica en el laboratorio al armar cada corte; la API encola el disparador `event` del Medallón al recibir el `NOTIFY` del worker; las alertas se entregan en tres partes (`T23` función de envío, `T25` worker, `T24` topic `alerts`); `media-check` pasa a `T20`; `GET /api/v1/meta/governance` en `T21`; esquema nuevo `vaaet_app` para fuentes y alertas; todo envío de webhook (incluida la prueba de una regla) es un evento `pending` que el worker toma, y la función de envío vive en `vaaet_api.platform.webhooks`. §1 reemplaza en parte ADR-0052 §3. Plan en [`docs/plans/2026-12-11-coherence-audit-2-plan.md`](docs/plans/2026-12-11-coherence-audit-2-plan.md).
- [ADR-0050](docs/adr/0050-python-3-12-baseline-for-the-monorepo.md), [ADR-0051](docs/adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) y [ADR-0052](docs/adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md), con su [plan por fases](docs/plans/2026-12-10-coherence-audit-plan.md), surgidos de una auditoría de coherencia de documentación, skills e issues:
  - ADR-0050: todo el monorepo pasa a Python 3.12–3.13 porque el `uv.lock` único no resuelve 3.10/3.11 con Django 6; la implementación queda en un ticket de `SPEC-14`.
  - ADR-0051: política de contraseñas NIST (mínimo 15), primer `super_admin` por `bootstrap_super_admin`, reset con `must_change_password`, protección del último `super_admin`, pseudónimo de revisión generado y cuentas que no se borran; CSRF en toda mutación y `401 invalid_credentials` sin revelar bloqueos; `governance:view` en lugar de `demo:shutdown`; pantalla `/account`; SSE único por topics que cuenta como actividad y comprueba la sesión por reloj; medios servidos por Caddy con `forward_auth`; `GET /api/v1/jobs/{id}`, prueba de webhook, cambio de estado de la cuarentena y `GET /api/v1/health`; webhooks enviados por el worker sin SMTP; `vaaet_web` creado por `provision-roles.sql`; WhiteNoise y las dependencias de prueba y accesibilidad de la SPA aprobadas; Compose armado ticket por ticket desde `T38`.
  - ADR-0052: el Muestreo ciego es uniforme sobre ventanas no priorizadas, se persiste en `vaaet_ops.hitl_sample` con su semilla y alimenta la auditoría de errores silenciosos, no el holdout; `human_validations` gana `review_mode`.
- `GLOSSARY.md`: Fuente de video, Conector (Replay, Carga de clips y RTSP/HLS), Bandeja HITL, Sesión de revisión, Pseudónimo de revisión, Auditoría de errores silenciosos, Regla de alerta, Alerta, Revisión activa del modelo, Consola `/ops/`, Analista de laboratorio e Identidad administrativa.
- `docs/testing.md`: comportamientos ACC-01, SSE-01, MEDIA-01, HITL-04, ALERT-01, JOB-02 y MED-01.
- Skills [`django-web-architecture-patterns-python`](.agents/skills/django-web-architecture-patterns-python/SKILL.md), [`react-interface-engineering`](.agents/skills/react-interface-engineering/SKILL.md) y [`auth-django-sessions-bff-python-ts`](.agents/skills/auth-django-sessions-bff-python-ts/SKILL.md), con enlace en `.claude/skills/` y `agents/openai.yaml`: adaptan SKL-DJANGO-ARCH-001, SKL-REACT-UI-001 y la sección «Django como BFF» a ADR-0049. Cubren el monolito modular Django + Ninja (ORM sólo en `vaaet_web`, engines por rol SQL, worker sin Django, admin `/ops/`), la SPA React (estado, TanStack Query, adaptador con CSRF, guardas como UX) y la sesión de Django (cookies `__Host-`, CSRF + `Origin`, vencimientos, revocación por borrado, heartbeat SSE). El JWT interno, los clientes no navegador, OIDC, outbox y sagas quedan como referencias reservadas con su disparador.
- [ADR-0049](docs/adr/0049-django-ninja-react-spa-and-django-sessions.md): `vaaet-app` pasa a Django + Django Ninja y una SPA React (Vite, React Router, TanStack Query), con la sesión de Django como BFF del mismo origen: cookie `__Host-vaaet_session` `HttpOnly`/`Secure`/`SameSite=Strict` en PostgreSQL, CSRF de Django más `Origin`, revocación inmediata borrando la sesión, Argon2, `django-axes` y el admin de Django en `/ops/` para gestionar usuarios. Django sólo gobierna el esquema `vaaet_web`; Alembic sigue siendo dueño de todo VAAET. El JWT EdDSA queda reservado con disparadores. Reemplaza ADR-0048 y la parte de FastAPI + Next.js de ADR-0040 y ADR-0044. Plan en [`docs/plans/2026-12-09-django-react-stack-plan.md`](docs/plans/2026-12-09-django-react-stack-plan.md). También fija `reviewer_pseudonym` como `reviewer_id` HITL de cada usuario web, un módulo de settings de migración que es el único con credenciales administrativas, la purga de sesiones desde el login sin tareas en segundo plano, el login de `/ops/` por el mismo service, una prueba de carga de uvicorn con SSE como criterio de `T20`, el endpoint `POST /api/v1/auth/password` para cambiar la propia contraseña, la ruta `/admin/governance` del panel AGPL y la relación explícita entre las capas de ADR-0044 y el MTV de Django (§2), con `accounts` y el admin `/ops/` como únicas excepciones.
- `GLOSSARY.md`: sección «Acceso a la aplicación» con **Usuario**, **Rol**, **Permiso** y **Sesión de acceso**.
- [ADR-0048](docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) y su [plan por fases](docs/plans/2026-12-08-hybrid-jwt-auth-plan.md): autenticación híbrida con access JWT EdDSA y refresh opaco rotado. ADR-0049 la reemplazó en este mismo ciclo, antes de implementarla; se conserva como antecedente y como referencia del JWT interno reservado (ADR-0049 §10).
- Skills de visión vehicular, en `.agents/skills/` con enlace en `.claude/skills/` y `agents/openai.yaml`:
  - [`trajectory-speed-estimation-cv-python`](.agents/skills/trajectory-speed-estimation-cv-python/SKILL.md): adapta SKL-SPEED-001 a la velocidad de VAAET, que es una señal estadística y no un cinemómetro. Mapea el anclaje, la calibración por `VideoViewPlan`, el tiempo por FPS declarado, el filtro robusto, la compensación de cámara y la calidad de medición. Declara la velocidad como contrato de nueve de las 19 features. Presenta un presupuesto de incertidumbre honesto y la evolución con gates: campaña contra radar o GPS, timestamps del contenedor, homografía con puntos de chequeo (condicionada por ADR-0025) e incertidumbre por distancia, con recetas en `references/homography-validation.md`. Rolling shutter, PTP, cámaras móviles e IMM quedan fuera de alcance.
  - [`yolo-vehicle-detection-tracking-python`](.agents/skills/yolo-vehicle-detection-tracking-python/SKILL.md): adapta SKL-DLV-YOLO-001 al adaptador YOLO de VAAET. Cubre los pesos COCO con filtro de clases, la variante de referencia y los perfiles de ejecución de ADR-0042 con control de equivalencia, la licencia AGPL o Enterprise (`RN-14`), el tracker por centroide y el pipeline síncrono. Deja como evolución con gates el benchmark anotado por condición, las métricas de tracking, ByteTrack, el umbral por curva PR, el fine-tuning, YOLO26 e INT8. Los runtimes manuales con CuPy, CUDA Graphs, multi-cámara y la vigilancia en vivo quedan fuera.
- [ADR-0047](docs/adr/0047-shared-psi-in-core-and-bundle-drift-reference.md): el PSI pasa a ser una función pública y pura de `vaaet-core`, compartida por `vaaet_ml` y `vaaet_persistence.mining`, y la referencia de deriva se guarda como descriptor opcional `drift_reference` del manifiesto del bundle v3, calculado sobre train real al exportar. La implementación queda pendiente en `SPEC-05`.
- Skills de analítica, ciclo de vida ML y notebooks, en `.agents/skills/` con enlace en `.claude/skills/` y `agents/openai.yaml`:
  - [`analytics-engineering-bi-python-ts`](.agents/skills/analytics-engineering-bi-python-ts/SKILL.md): implementación de la arquitectura analítica ya decidida (ADR-0038, ADR-0039, `docs/analytics-architecture.md`). Cubre grano y aditividad, SCD2, compuertas de calidad, catálogo `contracts/metrics.yml`, capa semántica con allowlist y metadatos de frescura, minería clásica de `SPEC-05` con recetas en `references/mining-recipes.md` (Simpson, STL + z robusto, Isolation Forest, clustering con estabilidad, Markov por `continuity_id`, PSI con KS como tamaño de efecto) y storytelling. Delega el runner Medallón a `pipes-and-filters-data-engineering-python-ts` y deja fuera Airflow, dbt y Cube (ya descartados en `docs/stack.md`), además de lakehouse, multi-tenant y analítica prescriptiva por criterio de la skill.
  - [`ml-lifecycle-tabular-mlp-python`](.agents/skills/ml-lifecycle-tabular-mlp-python/SKILL.md): fusiona las guías genéricas de ciclo de vida ML/DL y de MLP tabular, adaptadas al MLP Keras de tres estados, el bundle v3 *manifest-first*, la semilla vs HITL, el holdout humano congelado, la calibración por temperatura, los gates de elegibilidad, Champion–Challenger y DVC. Mapea cada etapa a su módulo y deja como propuestas una línea base lineal y `HistGradientBoostingClassifier` sin dependencias nuevas, la varianza entre semillas y el monitoreo de producción. PyTorch, ONNX, Optuna, MLflow y GBDT externos quedan fuera.
  - [`notebooks-jupyter-colab-engineering`](.agents/skills/notebooks-jupyter-colab-engineering/SKILL.md): notebooks como orquestadores delgados según ADR-0044 §4 y las reglas que hace cumplir `audit_notebooks.py`, secretos y roles por workflow, Colab y VS Code, y la transición de `SPEC-02` (cinco notebooks, celda `parameters`, `RunConfig`, `manifest.json`, checkpoints atómicos y smoke con `papermill`/`nbmake`, cuyas dependencias se aprueban en ese issue).
- Skill [`observability-reliability-python-ts`](.agents/skills/observability-reliability-python-ts/SKILL.md), con enlace en `.claude/skills/` y `agents/openai.yaml`: observabilidad, confiabilidad y rendimiento a la escala real de VAAET. Logs JSON con `logging` estándar correlacionados por `request_id` y `job_id`, nivel de log por clase de error sobre el mapeo RFC 9457 de ADR-0044, señales operativas leídas de PostgreSQL en lugar de Prometheus, SLOs de `contracts/metrics.yml`, timeouts sin reintento de escrituras, backpressure de la cola y de SSE, y presupuestos de rendimiento medidos. Fusiona la parte aplicable de las guías genéricas de observabilidad y de rendimiento, resiliencia y caché. Deja como propuestas un endpoint de estado operativo para `admin`, SLIs del worker en vivo, `no-store` por defecto en la API autenticada, `Retry-After` en los 503, `X-Request-ID` en la respuesta, `data_version` en la clave de la LRU ROLAP y `request_id` en los jobs; OpenTelemetry, Prometheus, Redis y circuit breakers quedan fuera, con su disparador.
- Skills de pruebas y persistencia, en `.agents/skills/` con enlace en `.claude/skills/` y `agents/openai.yaml`:
  - [`critical-path-testing`](.agents/skills/critical-path-testing/SKILL.md): estrategia de pruebas clásica y dirigida por riesgo sobre `docs/testing.md`. Su inventario crítico (19 features, bundle v3, `Accident` sólo humano, HITL, separación semilla/HITL y holdout, evaluación read-only, comprobantes, `float64`, roles, sesiones, Bandeja HITL ciega y avisos AGPL) queda en `docs/testing.md`. Incluye oráculos independientes, prueba de sensibilidad, unitarios con fakes en el borde, integración contra PostgreSQL 17 real, contratos, E2E de recorridos críticos y estados honestos. Testcontainers, Hypothesis, `pytest-randomly` y mutmut quedan como propuestas que requieren aprobación.
  - [`orm-persistence-python`](.agents/skills/orm-persistence-python/SKILL.md): acceso a PostgreSQL desde Python según la decisión vigente: SQLAlchemy 2 síncrono en estilo Core con `text()`, sin ORM declarativo ni async. Cubre la propiedad del engine y de la transacción, un engine por rol en la API, el mapeo de filas a tipos explícitos, lotes, streaming, SQLSTATE → `PersistenceError` y pruebas. Deja como evolución el pin de SQLAlchemy (con el lock de uv en `T55`) y, con ADR, psycopg 3 y cualquier ORM.
- Skills de flujo Git y GitHub, en `.agents/skills/` con enlace en `.claude/skills/` y `agents/openai.yaml`:
  - [`git-workflow-engineering`](.agents/skills/git-workflow-engineering/SKILL.md): Git Flow del repo: tickets a `develop` con Squash and merge, `release/vX.Y.Z` a `main` con merge commit, tag anotado que dispara `release.yml`, sincronización `main → develop` (con rama `sync/…` si hay conflicto en `CHANGELOG.md`) y hotfix. Incluye nombres de rama ligados a tickets, Conventional Commits en voseo formal, registro de los enlaces de `.claude/skills/` en Windows y recuperación.
  - [`github-repository-governance`](.agents/skills/github-repository-governance/SKILL.md): relevamiento de la configuración real del repositorio y brechas a cerrar con confirmación: métodos de merge por rama, check agregador requerido, secret scanning, push protection, Dependabot y private vulnerability reporting desactivados, actions sin SHA y releases inmutables (relevadas el 2026-12-08).
  - [`github-cli-agentic`](.agents/skills/github-cli-agentic/SKILL.md): `gh` para agentes con niveles N0–N3 alineados con `.claude/settings.json` y `.codex/rules`, recetas de PR, CI rojo, release y sincronización, y particularidades de Windows y del sandbox de Codex.
- Skills de interfaz para `vaaet-app/web`, en `.agents/skills/` con enlace en `.claude/skills/` y `agents/openai.yaml`:
  - [`tailwind-shadcn-design-system`](.agents/skills/tailwind-shadcn-design-system/SKILL.md): implementa `docs/design.md` en Tailwind v4 con `@theme inline`, `data-theme` sin FOUC, los 7 estados, color semántico con ícono y texto, y primitivos de `components/ui`. Propone Base UI directo (sin shadcn/ui ni `tailwind-merge`) sólo para diálogos, drawer, select, tooltip, tabs y popover, con aprobación formal en `T30`.
  - [`ux-laws-react`](.agents/skills/ux-laws-react/SKILL.md): UX para consolas operativas de 6 roles: estado en la URL, estados completos (incluidos en vivo/reconectando, frescura y abstención), Bandeja HITL ciega y por teclado, protección proporcional en acciones de alto impacto y voseo formal.
  - [`semantic-html-seo-a11y`](.agents/skills/semantic-html-seo-a11y/SKILL.md): semántica y WCAG 2.2 AA para el `AppShell`, gráficos con tabla alternativa y HUD con equivalente textual; status reales con streaming; app no indexable, incluida `/compliance` por decisión.
  - [`web-compliance-readiness`](.agents/skills/web-compliance-readiness/SKILL.md): gate de la demo pública: checklist AGPL y `T40`, avisos antes del primer upload, sin terceros en el navegador, datos personales bajo Ley 25.326 con aviso de privacidad en `/login`, minimización, criterio para clips y retención, más dos preguntas ⚖️ para la cátedra (AAIP y permisos de clips), y claims del modelo trazables a la evaluación certificada. Lista lo que no aplica (cookies, analytics, pagos, DMCA/DSA, AI Act art. 50).

- Skill [`api-engineering-python-ts`](.agents/skills/api-engineering-python-ts/SKILL.md) en `.agents/skills/` (con enlace en `.claude/skills/` y `agents/openai.yaml`) para la API REST de `vaaet-app/api` según ADR-0044 §5–§9: semántica HTTP y RFC 9457 con mapeo exhaustivo y `code` estable, contrato exportado con cliente TS sin drift, DTO con `extra="forbid"`, paginación keyset, idempotencia por claves naturales antes que `Idempotency-Key`, `202` con recurso de job, `LISTEN/NOTIFY` con reconciliación, SSE en un proceso, webhooks de alertas con timeout y protección SSRF, y pruebas de contrato, concurrencia y seguridad. Señala decisiones pendientes para `T20`–`T25`: convención JSON, `type` de Problem Details, ruta única de health, `GET /jobs/{id}`, `NaN` en respuestas y alineación del threadpool con `VAAET_DB_POOL_SIZE`. No crea código ni agrega dependencias.
- Skill [`cicd-github-actions`](.agents/skills/cicd-github-actions/SKILL.md) con el estado verificado de los workflows y rulesets, endurecimiento propuesto (`permissions: {}` por job, SHA pinning, `persist-credentials: false`, `timeout-minutes`, `concurrency`), forma de CI con uv, pnpm y gate de drift del contrato, publicación de imágenes de `T53` por digest con attestations como propuesta, y el límite con ADR-0043 (deploy local, sin OIDC desde Actions). Advierte que el check requerido `repository-quality` queda pendiente en PRs que sólo tocan archivos fuera de `paths` (por ejemplo `pyproject.toml` raíz, `uv.lock` o `.nvmrc` de `T55`/`T30`) y propone un job agregador `ci-ok`.
- Skill de cuentas y autorización en `.agents/skills/` (con enlace en `.claude/skills/` y `agents/openai.yaml`), recortada a [ADR-0046](docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3 y a [`roles.md`](docs/roles.md) §5 (la skill de sesión que la acompaña es `auth-django-sessions-bff-python-ts`, según ADR-0049). No habilita código en `vaaet-app/`, no crea migraciones ni agrega dependencias:
  - [`auth-accounts-passwords-authorization-python-ts`](.agents/skills/auth-accounts-passwords-authorization-python-ts/SKILL.md): Argon2id con rehash, login sin enumeración con hash ficticio y bloqueo atómico de 5 fallos, catálogo `Permission` espejo de `roles.md` §5, `require()` con fallo cerrado, privado por defecto verificado por test y roles SQL como segunda barrera. Lista como huecos a decidir en `T20` la política de contraseñas, el alta del primer `super_admin`, el cambio y reset de contraseña, la protección del último `super_admin` y la librería de Argon2.
- Dos skills de configuración de toolchain en `.agents/skills/` (con enlaces en `.claude/skills/` y `agents/openai.yaml`), alineadas con [ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md) §10 y `SPEC-14`. No crean `pyproject.toml` raíz, `uv.lock`, `package.json` ni workflows, ni agregan dependencias:
  - [`python-project-configuration`](.agents/skills/python-project-configuration/SKILL.md): workspace uv con `uv.lock` único, extras contractuales frente a `[dependency-groups]`, `uv sync --locked` por miembro en CI, bootstrap de Colab con `uv export` + `uv pip install --system`, settings y secretos; cooldown `exclude-newer`, `no-build`, índice explícito para PyTorch CPU, `pip-audit` y bots de actualización quedan como propuestas sujetas a aprobación. Señala que Python 3.10 (EOL en octubre de 2026) sigue en la matriz como decisión pendiente.
  - [`js-project-configuration`](.agents/skills/js-project-configuration/SKILL.md): pnpm 11 y Node 26 LTS para `vaaet-app/web` (`T30`), `.nvmrc`, `packageManager` exacto, `pnpm-workspace.yaml` con `allowBuilds`, `strictDepBuilds`, `minimumReleaseAge` y `blockExoticSubdeps`, entorno validado con Zod sin secretos en `NEXT_PUBLIC_*` y job `web` de CI con `--frozen-lockfile`.
- Cuatro skills de proyecto en `.agents/skills/` (con enlaces en `.claude/skills/` y `agents/openai.yaml`), adaptadas al estado vigente y a la evolución planificada. No habilitan código en `vaaet-app/` ni agregan dependencias:
  - [`postgresql-engineering`](.agents/skills/postgresql-engineering/SKILL.md): PostgreSQL 17, modelado relacional y SQL como lenguaje, `DOUBLE PRECISION` para las 19 features, JSONB acotado, roles de mínimo privilegio, Alembic con revisiones inmutables, `SKIP LOCKED`, `LISTEN/NOTIFY` y Medallón; incluye como referencia las diferencias de dialecto con otros motores.
  - [`docker-production-containers`](.agents/skills/docker-production-containers/SKILL.md): imágenes con `uv sync --locked` y pnpm, PyTorch CPU-only, bundle por `model-init` en volumen de sólo lectura, no-root, un solo puerto publicado, TLS hacia PostgreSQL y GHCR bajo AGPL para `SPEC-11`.
  - [`layered-architecture-python-ts`](.agents/skills/layered-architecture-python-ts/SKILL.md): capas internas de cada componente según ADR-0044, Django `api.py` → `services.py` y SPA React `app` → `features` → `shared`, sin repositorios con interfaces sobre `vaaet_persistence`, verificadas con import-linter y ESLint.
  - [`pipes-and-filters-data-engineering-python-ts`](.agents/skills/pipes-and-filters-data-engineering-python-ts/SKILL.md): visión síncrona por frame, cadena de inferencia, etapas de `vaaet_ml.workflows`, job del worker y runner Medallón con idempotencia, cuarentena y reconciliación de conteos, sin colas en el core.
- [ADR-0046](docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md): autenticación de `vaaet-app` con sesiones opacas con estado (tabla `sessions`, cookie `HttpOnly` con token aleatorio, 60 min de inactividad, 8 h absolutas, revocación inmediata y bloqueo tras 5 fallos) en lugar de JWT, y catálogo de permisos en [`roles.md`](docs/roles.md) §5 que los endpoints exigen en lugar de roles. Se sincronizan `data-model.md`, `application-architecture.md`, `stack.md`, `roadmap.md`, `testing.md`, el plan maestro y las skills. En este mismo ciclo, ADR-0048 reemplaza la sesión, la cookie y los endpoints; siguen vigentes el login y el catálogo de permisos.
- Contratos de capas de `vaaet-ml` en `vaaet-ml/.importlinter` (`evaluation` → `training` → `data`/`features`/`metrics`; `vaaet_ml.ui` sólo desde notebooks), `import-linter` como dependencia de desarrollo y paso `lint-imports` en el job `ml` de CI ([ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md) §4).
- Verificación de capas con **import-linter** en `vaaet-core` y `vaaet-persistence` ([ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md) §12): contratos en `.importlinter`, paso `lint-imports` en CI, dependencia de desarrollo nueva registrada en [`third-party-licenses.md`](docs/governance/third-party-licenses.md) y prueba que importa `vaaet.inference` con OpenCV, Ultralytics y torch bloqueados.
- Arquitectura interna y toolchain en [`ADR-0044`](docs/adr/0044-internal-layered-modular-architecture.md), con plan por fases en [`docs/plans/2026-12-06-internal-architecture-plan.md`](docs/plans/2026-12-06-internal-architecture-plan.md):
  - Monolito modular por capas en cada componente, Pipe-and-Filter en visión, inferencia y los nuevos `vaaet_ml.workflows`, y contratos de imports con import-linter y ESLint.
  - Estructura de `vaaet-app/api` (`vaaet_api`, seis dominios `router` → `service` → `vaaet_persistence`, RFC 9457, engines por rol SQL) y de `vaaet-app/web` (`app` → `features` → `components/ui`/`lib`, ECharts, Vitest, Playwright, Zod, cliente OpenAPI sin drift, sesión en cookie `HttpOnly`; el mecanismo lo precisa ADR-0046).
  - Worker de jobs con cola persistida y concurrencia 1, continuidad de fuentes en vivo, SSE con `LISTEN/NOTIFY`, `model-init` para materializar el bundle, `olap-runner`, servicios de Compose y PostgreSQL 17.
  - Roles SQL nuevos, parámetros HITL, fases canónicas del roadmap y cláusula de licencia AGPL del serving.
  - **uv** (workspace raíz, `uv.lock` único) para Python y **pnpm** + Node 26 LTS para JavaScript, con migración en `SPEC-14`.
- Cuatro skills compartidas en `.agents/skills/` (con enlaces simbólicos en `.claude/skills/`, metadatos `agents/openai.yaml` para Codex y mención en [`CONTRIBUTING.md`](CONTRIBUTING.md)), adaptadas a las specs `SPEC-06`..`SPEC-13` de GitHub Issues y a los ADR vigentes: [`monorepo-architecture-python-ts`](.agents/skills/monorepo-architecture-python-ts/SKILL.md) (nivel L0 justificado, grafo de dependencias entre componentes, contratos y disparadores de evolución), [`production-readiness-audit`](.agents/skills/production-readiness-audit/SKILL.md) (auditoría P0–P3 de la demo AGPL con veredicto GO/NO GO), [`pragmatic-engineering-complexity-control`](.agents/skills/pragmatic-engineering-complexity-control/SKILL.md) (puertas de una vía `RN-xx`, triage de casos borde y ADR de complejidad) y [`aws-demo-cloudformation-boto3`](.agents/skills/aws-demo-cloudformation-boto3/SKILL.md) (CloudFormation + boto3 según `ADR-0043`, sin CDK).
- Dos skills de ingeniería de código en `.agents/skills/` (con enlaces en `.claude/skills/` y `agents/openai.yaml`): [`python-engineering`](.agents/skills/python-engineering/SKILL.md) (compatibilidad real 3.10–3.13, Pyright strict, jerarquía `VAAETError`, fidelidad `float64`, pipeline síncrono del core y asyncio acotado sólo en la API, límites de tamaño y adopción gradual de reglas Ruff como propuesta) y [`typescript-engineering`](.agents/skills/typescript-engineering/SKILL.md) (frontend de `SPEC-09`/`SPEC-10`, hoy SPA React con Vite según ADR-0049: tipos generados desde OpenAPI, RFC 9457, sesión `HttpOnly`, guardas de rol como UX, Bandeja HITL ciega, Canvas HUD < 16 ms y SSE acotado; sin habilitar código en `vaaet-app/`).
- Configuración de formato consistente y finales de línea LF en [`.editorconfig`](.editorconfig) y [`.gitattributes`](.gitattributes) para Python, TypeScript/Next.js, SQL, YAML, Docker y Markdown.
- Flujo profesional entre ramas (**GitFlow adaptado** con `develop` como rama por defecto y `main` para producción): soporte de `develop`, `GLOSSARY.md` y `contracts/**` en [`.github/workflows/ci.yml`](.github/workflows/ci.yml), nuevo pipeline de publicación por tags SemVer en [`.github/workflows/release.yml`](.github/workflows/release.yml), actualización de [`CONTRIBUTING.md`](CONTRIBUTING.md) y reglas de protección en GitHub (`protect-main`, `protect-develop`, `protect-immutable-tags`).
- Sistema de diseño UX/UI de estética Vercel en [`docs/design.md`](docs/design.md) (tipografía Geist/Inter + Geist Mono, tokens claro/oscuro, 7 estados interactivos, mobile-first, `<canvas>` HUD, catálogo de componentes e inventario de 9 pantallas) y estandarización de [`docs/application-architecture.md`](docs/application-architecture.md) (renombrado desde `docs/web-app-design.md`).
- Estandarización de ingesta directa desde PostgreSQL y **Registro de modelos** exclusivamente sobre almacenamiento S3-compatible (Cloudflare R2 / AWS S3 / MinIO, retirando Google Drive y conversión de backups): [`ADR-0041`](docs/adr/0041-direct-postgres-ingestion-and-s3-model-registry.md), reescritura en Bash/POSIX de [`docs/ml/dvc-guide.md`](docs/ml/dvc-guide.md) (SemVer `model/{pilot|candidate|prod}-vX.Y.Z`, comandos `doctor --check-remote`, `verify`, `inspect`, `promote` y serving inmutable `VAAET_MODEL_REVISION`) y ampliación de [`GLOSSARY.md`](GLOSSARY.md) a 20 términos canónicos.
- Arquitectura analítica Medallón aislada (`postgres-olap`) y contratos ejecutables: [`ADR-0039`](docs/adr/0039-isolated-postgres-olap-medallion-atomic-publication.md) (reemplaza a `ADR-0038`), [`ADR-0040`](docs/adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md) (backend único modular FastAPI + Next.js Frontend/BFF, RBAC granular de 6 roles y evolución del laboratorio a 5 notebooks pedagógicos), [`docs/analytics-architecture.md`](docs/analytics-architecture.md), [`contracts/metrics.yml`](contracts/metrics.yml), [`contracts/sources.yml`](contracts/sources.yml) y ampliación de [`GLOSSARY.md`](GLOSSARY.md) a 18 términos canónicos (sincronizando `roles.md`, `web-app-design.md`, `stack.md`, `sad.md`, `roadmap.md`, `index.md` y el plan maestro).
- Vocabulario ubicuo del dominio en [`GLOSSARY.md`](GLOSSARY.md), decisiones de arquitectura [`ADR-0037`](docs/adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md) (frontera `vaaet-app` FastAPI + Next.js, `VideoSourcePort` sin scraping de YouTube y HUD en `<canvas>`) y [`ADR-0038`](docs/adr/0038-rolap-analytics-schema-on-single-postgresql.md) (esquema ROLAP `vaaet_analytics` sobre instancia única PostgreSQL y minería estadística clásica), especificaciones [`docs/stack.md`](docs/stack.md) y [`docs/application-architecture.md`](docs/application-architecture.md), y plan maestro por fases en [`docs/plans/2026-12-04-vaaet-evolution-master-plan.md`](docs/plans/2026-12-04-vaaet-evolution-master-plan.md).
- Incorporación de 26 skills reutilizables desde `mattpocock/skills` en `.agents/skills/` con enlaces simbólicos en `.claude/skills/`, manifiesto [`skills-lock.json`](skills-lock.json) y filtrado de bloques de código cercados en la validación de enlaces Markdown ([`.github/workflows/ci.yml`](.github/workflows/ci.yml) y [`vaaet-ml/tests/repository/test_repository_structure.py`](vaaet-ml/tests/repository/test_repository_structure.py)).
- Configuración completa del repositorio para **OpenAI Codex** y unificación del estándar Agent Skills entre Antigravity, Claude Code y Codex: exclusiones en `.gitignore` (`AGENTS.override.md`, `.codex-log/`), sandbox OS y límites en [`.codex/config.toml`](.codex/config.toml), 18 reglas `prefix_rule` en [`.codex/rules/default.rules`](.codex/rules/default.rules), cuatro revisores TOML de sólo lectura en `.codex/agents/`, hook `PreToolUse` en [`.codex/hooks.json`](.codex/hooks.json) y [`.codex/hooks/protect_vaaet_boundaries.py`](.codex/hooks/protect_vaaet_boundaries.py), migración de las 15 skills `vaaet-*` desde `.codex/skills/` a `.agents/skills/`, política manual en [`.agents/skills/pr-review-gate/agents/openai.yaml`](.agents/skills/pr-review-gate/agents/openai.yaml), actualización de [`.github/workflows/ci.yml`](.github/workflows/ci.yml) y pruebas multi-agente en [`vaaet-ml/tests/repository/test_repository_structure.py`](vaaet-ml/tests/repository/test_repository_structure.py).
- Configuración completa del repositorio para **Claude Code**: [`CLAUDE.md`](CLAUDE.md) importando `@AGENTS.md`, exclusiones personales en `.gitignore`, permisos versionados y registro de hook en [`.claude/settings.json`](.claude/settings.json), cinco reglas por ruta en `.claude/rules/`, cuatro subagentes revisores de sólo lectura en `.claude/agents/`, skill manual [`/pr-review-gate`](.claude/skills/pr-review-gate/SKILL.md), hook ejecutable `PreToolUse` en [`.claude/hooks/protect_vaaet_boundaries.py`](.claude/hooks/protect_vaaet_boundaries.py), disparador en [`.github/workflows/ci.yml`](.github/workflows/ci.yml) y pruebas de regresión en [`vaaet-ml/tests/repository/test_repository_structure.py`](vaaet-ml/tests/repository/test_repository_structure.py).
- Configuración del repositorio para **Antigravity CLI (`agy`)**: [`GEMINI.md`](GEMINI.md), skills compartidas en `.agents/skills/`, reglas modulares por alcance en `.agents/rules/`, cuatro subagentes revisores de sólo lectura en `.agents/agents/`, skill manual [`/pr-review-gate`](.agents/skills/pr-review-gate/SKILL.md), hook `PreToolUse` ([`.agents/hooks.json`](.agents/hooks.json) y [`.agents/hooks/protect_vaaet_boundaries.py`](.agents/hooks/protect_vaaet_boundaries.py)), plantilla personal [`docs/antigravity-settings.example.json`](docs/antigravity-settings.example.json), disparadores en [`.github/workflows/ci.yml`](.github/workflows/ci.yml) y pruebas de repositorio en [`vaaet-ml/tests/repository/test_repository_structure.py`](vaaet-ml/tests/repository/test_repository_structure.py).

### Cambiado
- Contrato HTTP: los nombres de los campos JSON de `/api/v1` quedan en `snake_case`, sin alias `camelCase` (`docs/application-architecture.md` §7); se cierra la decisión pendiente de la skill de API. Los planes de las auditorías de coherencia y del catálogo de alertas quedan como completados.
- Segunda auditoría de coherencia: la Fase 0 sale con el bundle piloto de la semilla y la certificación y el retiro de Drive pasan a la Fase 1; `T07` queda con `02_train_seed_bootstrap` y `T63` toma `03_retrain_hitl_classifier`; migraciones de `T12` desde `0008`; excepción del esquema `vaaet_web` explícita en `AGENTS.md`, `vaaet-persistence/AGENTS.md`, `sad.md` y `stack.md`; la API no accede a R2 (`model-init`); comandos de validación por componente unificados; Python 3.10–3.13 anotado «3.12–3.13 desde `T62`»; notas de estado de los ADR 0024, 0037, 0039, 0047, 0050, 0051 y 0052.
- Skills alineadas con la segunda auditoría y ADR-0053: `/account` en `T31`; webhooks sólo desde el worker; Python 3.12–3.13 desde `T62`; pnpm local con `npm install -g`; ejemplos de CI con acciones fijadas por SHA y `persist-credentials: false`; cliente `vaaet-api-v1.d.ts`, `vitest run` y `test:e2e`; PSI del core en `T43`; test HITL síncrono; `.importlinter` por componente; sin `token_hash`; ring buffer SSE por topic; esquema `vaaet_app`, `media-check` en `T20`, `meta/governance` en `T21` y exclusión del holdout en el laboratorio.
- Skills alineadas con ADR-0049 a ADR-0052: sin restos de FastAPI, Next.js ni JWT (`error.tsx`, `main:app`, servicio `web`, `run_in_threadpool`, `UploadFile`, `/users`, logout público); SSE único `GET /api/v1/events` con comprobación de sesión por reloj y reanudación con `resync`; ciclo de vida de cuentas decidido en lugar de «huecos»; Caddy con `/media/*` tras `forward_auth`, CSP con hash y secretos de `api` completos; WhiteNoise; webhooks desde el worker con 3 intentos; un solo script `gen:api`; espera de 7 días para versiones nuevas; referencias a secciones reemplazadas corregidas.
- Documentación alineada con ADR-0049 a ADR-0052: `RN-12` con la excepción explícita del esquema `vaaet_web`; `roles.md`, `application-architecture.md` y `design.md` expresan los endpoints y pantallas por permiso; el roadmap ubica `T09` y `T38` en la Fase 1 y `T57` en la Fase 3; citas de `RN-xx` corregidas; `lint-imports` y Pyright en los comandos de validación de `docs/testing.md` y `CONTRIBUTING.md`; `import-linter` figura como vigente; nombres canónicos de conectores y actores.
- Skills alineadas con ADR-0049: `auth-accounts-passwords-authorization-python-ts` (`User` de Django, Argon2, `django-axes`, revocación por borrado de sesiones, sin `security_version`), `api-engineering-python-ts` (y su handler RFC 9457 para Ninja), `typescript-engineering` (`references/nextjs-bff.md` pasa a `references/spa-client.md`), `js-project-configuration`, `docker-production-containers` (sin servicio `web`; Caddy con el build de la SPA; `db-migrate` con `manage.py migrate`), `layered-architecture-python-ts`, `orm-persistence-python`, `observability-reliability-python-ts`, `production-readiness-audit`, `semantic-html-seo-a11y`, `web-compliance-readiness`, `monorepo-architecture-python-ts`, `postgresql-engineering`, `python-engineering`, `python-project-configuration`, `ux-laws-react`, `tailwind-shadcn-design-system`, `analytics-engineering-bi-python-ts`, `critical-path-testing`, `github-repository-governance` y la lista de `CONTRIBUTING.md`.
- Documentación alineada con ADR-0049: `application-architecture`, `sad`, `stack`, `analytics-architecture`, `design` (la gestión de usuarios pasa al admin `/ops/`), `data-model` (las tablas de identidad salen de Alembic y se documenta el esquema `vaaet_web`), `roles` (`vaaet_web_role`, `manage.py migrate` en `db-migrate`), `testing` (AUTH-01, SES-01, SES-02 y CSRF-01 reescritos; se quita JWT-01), `roadmap`, el plan maestro, `index`, `ml/dvc-guide`, el runbook AWS (rotación y compromiso de la `SECRET_KEY` de Django en lugar de la clave de firma), `SECURITY.md`, `AGENTS.md` (regla de Alembic con la excepción de `vaaet_web`) y la regla de `vaaet-app` en `.claude/rules` y `.agents/rules`.
- Configuración de GitHub alineada con `github-repository-governance`: secret scanning con push protection, alertas y security updates de Dependabot y Private Vulnerability Reporting activados; `develop` admite squash y merge, `main` sólo merge, y rebase queda deshabilitado; el squash usa el título y el cuerpo del PR. `SECURITY.md` y las skills `github-repository-governance`, `git-workflow-engineering` y `cicd-github-actions` reflejan el estado nuevo.
- Skills `ml-lifecycle-tabular-mlp-python` y `pipes-and-filters-data-engineering-python-ts`: delegan en las skills nuevas de visión: la de ML, el detector y la velocidad; la de pipes-and-filters, además el tracker.
- Skill `pipes-and-filters-data-engineering-python-ts`: delega el modelo dimensional, las métricas y la minería, el ciclo del MLP y los notebooks en sus skills nuevas.
- Skills `postgresql-engineering` y `pragmatic-engineering-complexity-control`: la primera agrega una escalera de escala con disparadores (índices, pool, vertical, particionamiento mensual por `record_time` con sus reglas, separación OLTP/OLAP ya hecha) y deja fuera de alcance réplicas, sharding y NoSQL; la segunda pide en los ADR de complejidad la estimación con la cuenta visible y la señal de revisión. Las guías genéricas de bases distribuidas (PostgreSQL y MongoDB) y de diseño de sistemas se descartaron como skills propias por no aplicar a una instancia PostgreSQL única ni agregar método a ADR-0044 y `pragmatic-engineering-complexity-control`.
- `docs/testing.md`: agrega la sección "Inventario crítico" con 16 comportamientos P0/P1, su oráculo (`RN-xx`, ADR o contrato), sus capas y los tests que hoy los cubren, todos pendientes de auditar con prueba de sensibilidad. Señala que RN-08 (evaluación *read-only*) no tiene todavía un test de comportamiento.
- `.github/pull_request_template.md` usa `Closes #` (palabra clave que GitHub reconoce) en lugar de `Cierra #`, para que el issue se cierre al mergear; `CONTRIBUTING.md` define los prefijos de rama admitidos.
- `CONTRIBUTING.md`: documenta cómo resolver conflictos del PR de sincronización `main → develop` con una rama `sync/vX.Y.Z-main-to-develop`, sin tocar `main`.
- `.git-commit-template.txt`: agrega los tipos `build`, `ci` y `revert`, actualiza los scopes (`persistence`, `api`, `web`, `infra`, `skills`, `deps`, `release`, entre otros) y aclara que con Squash and merge el título del PR es el commit de `develop`.
- `docs/design.md` §1, principio 4 eleva la base de accesibilidad de `vaaet-app/web` de WCAG 2.1 AA a **WCAG 2.2 AA** y enumera los criterios nuevos que aplican: foco no tapado por la topbar, objetivos táctiles, alternativa sin arrastre, ayuda en el mismo lugar, entrada no redundante y login que permite pegar contraseñas. También registra en §9 el aviso de privacidad breve de `/login` y que ninguna ruta se indexa.
- Skill `production-readiness-audit`: alineada con la base WCAG 2.2 AA.

- `data-model.md`: nueva sección «Uso de `JSONB`» con los usos permitidos (comprobantes, reglas de alerta, parámetros de fuentes y payload en cuarentena), los obligatorios y los prohibidos; `stack.md` la enlaza al descartar un motor NoSQL.
- `roles.md`: `ml_engineer` recibe el permiso `model:view` (ver la revisión activa del modelo, sólo lectura), porque es quien promueve los bundles y audita la deriva contra el bundle activo. Cambiar la revisión sigue siendo una operación de despliegue.
- `vaaet-ml`: las métricas compartidas pasan de `evaluation.reporting_metrics` a `vaaet_ml.metrics`, `evaluation.dataset_validation` pasa a `data.dataset_validation`, y los widgets (`review_widgets` y `prepare_inference_review`) pasan a `vaaet_ml.ui`. Así se elimina el ciclo `training` ↔ `evaluation` y `data` deja de importar `training`.
- `TrafficStatePrediction` vive en `vaaet.inference.types` (reexportado desde `vaaet.vision.pipeline` y `vaaet.vision.analysis`); `vaaet.inference` ya no importa `vaaet.vision`, por lo que el extra `[inference]` no requiere OpenCV.
- El contrato del bundle v3 (versiones, campos, archivos y revisión) pasa a `vaaet.artifact_contract`, eliminando el ciclo `artifacts` ↔ `artifact_validation`; `vaaet.artifacts` reexporta los mismos nombres.
- Sincronización documental con `ADR-0044`:
  - `RN-03` limitado a `vaaet-core`; PRD con worker y RTSP planificados.
  - [`roles.md`](docs/roles.md) como fuente única del RBAC: fuentes de video para `admin`, revisión activa del modelo sólo lectura, Bandeja HITL sólo para `hitl_reviewer` y roles `vaaet_app_runtime_role`, `vaaet_olap_extractor_role` y `vaaet_olap_operator_role`.
  - Tablas planificadas en [`data-model.md`](docs/data-model.md); [`roadmap.md`](docs/roadmap.md) como fuente canónica de fases.
  - [`stack.md`](docs/stack.md), [`sad.md`](docs/sad.md), [`application-architecture.md`](docs/application-architecture.md), [`analytics-architecture.md`](docs/analytics-architecture.md), [`design.md`](docs/design.md), [`testing.md`](docs/testing.md), [`model-artifact-contract.md`](docs/ml/model-artifact-contract.md), [`dvc-guide.md`](docs/ml/dvc-guide.md) y el runbook AWS.
  - `AGENTS.md` raíz y por componente, reglas de `.claude/` y `.agents/` alineadas, [`CONTRIBUTING.md`](CONTRIBUTING.md) y las skills de monorepo, Python y TypeScript.
  - Convención «vigente / objetivo» en [`docs/index.md`](docs/index.md), plantilla de ADR al formato actual e índice de ADR como autoridad de estado.
  - Comandos `pip` y guías de Drive marcados como vigentes hasta `T55` y `T09`.
- Decisión sobre el despliegue de la demo AWS (implementación pendiente en `SPEC-13`):
  - [`ADR-0043`](docs/adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md) fija una cuenta nueva en plan Free (sin cargos), un stack CloudFormation desplegado con AWS CLI, scripts boto3 en el futuro componente `infra/aws/`, encendido manual, Session Manager, Parameter Store, imágenes GHCR por digest y HTTPS con sslip.io + Caddy.
  - Reescritura de [`docs/operations/aws-temporary-demo-runbook.md`](docs/operations/aws-temporary-demo-runbook.md) y plan por tickets en [`docs/plans/2026-12-05-aws-demo-deployment-plan.md`](docs/plans/2026-12-05-aws-demo-deployment-plan.md).
  - Sincronización de [`docs/stack.md`](docs/stack.md), [`docs/sad.md`](docs/sad.md), [`docs/testing.md`](docs/testing.md), [`docs/roadmap.md`](docs/roadmap.md), el plan maestro, [`docs/governance/agpl-demo-release-checklist.md`](docs/governance/agpl-demo-release-checklist.md), [`docs/governance/third-party-licenses.md`](docs/governance/third-party-licenses.md) (`boto3` propuesto y Caddy), índices de ADR y [`AGENTS.md`](AGENTS.md).
- Decisión sobre el detector YOLO (implementación pendiente en `SPEC-12`):
  - [`ADR-0042`](docs/adr/0042-detector-execution-profiles-and-reference-variant.md) reemplaza la selección por duración de `ADR-0002` por una variante de referencia `yolo11m`, perfiles de ejecución (`lab-gpu`, `demo-cpu`; `prod-gpu` sólo documentado) y un control de equivalencia obligatorio.
  - Nueva regla `RN-15` en [`docs/business-rules.md`](docs/business-rules.md) y rangos `RN-01`..`RN-15` en índices, planes y revisores de arquitectura.
  - Tres términos nuevos en [`GLOSSARY.md`](GLOSSARY.md) y plan por tickets en [`docs/plans/2026-12-05-detector-efficiency-plan.md`](docs/plans/2026-12-05-detector-efficiency-plan.md).
  - Sincronización de [`docs/stack.md`](docs/stack.md), [`docs/sad.md`](docs/sad.md), [`docs/diagrams/model-selection.md`](docs/diagrams/model-selection.md), [`docs/operations/colab-guide.md`](docs/operations/colab-guide.md), [`docs/operations/aws-temporary-demo-runbook.md`](docs/operations/aws-temporary-demo-runbook.md) (instancia x86 Intel y medición de RAM), [`docs/testing.md`](docs/testing.md), [`docs/governance/third-party-licenses.md`](docs/governance/third-party-licenses.md), [`AGENTS.md`](AGENTS.md) y [`vaaet-core/AGENTS.md`](vaaet-core/AGENTS.md).
- Reubicación del auditor de notebooks desde `.agents/skills/vaaet-notebook-orchestration/scripts/audit_notebooks.py` hacia [`vaaet-ml/scripts/audit_notebooks.py`](vaaet-ml/scripts/audit_notebooks.py) (con cabecera SPDX `AGPL-3.0-only` y complejidad `C901 <= 10`) actualizando `AGENTS.md`, `CONTRIBUTING.md`, `docs/testing.md`, CI y pruebas de repositorio.
- Reorganización documental siguiendo la guía estándar del monorepo: `docs/prd.md`, `docs/roles.md`, `docs/business-rules.md`, `docs/sad.md` (arc42 + C4), `docs/data-model.md`, `docs/testing.md`, `docs/roadmap.md`, `docs/adr/`, `docs/plans/`, `AGENTS.md` compacto con punteros y `CHANGELOG.md` + `.env.example` en la raíz.

### Eliminado

- Entorno Alembic duplicado de `vaaet-ml` (`vaaet-ml/alembic.ini` y `vaaet-ml/migrations/`); la única configuración es `vaaet-persistence/alembic.ini`.
- Eliminación de las 15 skills personalizadas con prefijo `vaaet-*` en `.agents/skills/` (se conserva [`/pr-review-gate`](.agents/skills/pr-review-gate/SKILL.md) como gate compartido).

### Corregido

- Se restituye la corrección del literal `:legacy-` en la migración publicada `0003` ([ADR-0045](docs/adr/0045-restore-migration-0003-bind-literal-correction.md)), que se perdió del historial de `develop` junto con los PRs #31–#37. Vuelven también `test_migration_sql.py` y el hash congelado de la revisión, y el job `postgres-integration` vuelve a verde. Fijar SQLAlchemy no lo resolvía, porque 2.0 también falla.
- Se reincorporan las demás correcciones del mismo PR #32 que tampoco estaban en `develop`: identidad del modelo y UUID en el catálogo HITL, tablas de evidencia reconocidas en backups, booleanos nullables al restaurar backups y los tests de integración de privilegios y de esquema.

## [4.9.3] - 2026-09-26

### Corregido

- La sesión HITL sella todas las columnas exportables y se invalida ante
  alteraciones, sin trasladar automáticamente decisiones a otro clip.
- Recuperación y formulario comparten estado; una confirmación avanza el widget
  una vez y no vuelve a enviar el mismo UUID.
- `typed-csv-v1` conserva enteros opcionales y grandes sin conversión a
  `float64`; los nuevos ZIP exigen lector ML 4.9.3.
- Persistence 0.3.3 distingue nulos de texto literal en reintentos de
  validaciones. [ADR-0036](docs/adr/0036-coherent-hitl-sessions-and-typed-integers.md)

## [4.9.2] - 2026-09-26

### Corregido

- Recuperación de decisiones PostgreSQL ligada al intento, corrida, clip,
  minuto, continuidad, revisión del modelo y frame de features originales.
- Los envíos inciertos bloquean la finalización desde el estado compartido de
  sesión; cambiar de clip invalida los callbacks anteriores.
- CSV tipado y fingerprint HITL v3 conservan literalmente textos, nulos y
  `float64`; los ZIP históricos ambiguos quedan sólo para inspección.
- El ZIP local se valida antes de ocupar el destino y las auditorías de 1.200
  corridas se consultan en tres lotes de hasta 500.
- VAAET Persistence 0.3.2 y [ADR-0035](docs/adr/0035-review-recovery-and-lossless-packages.md).

## [4.9.1] - 2026-09-24

### Corregido

- Evidencia de auditoría uniforme en exportación HITL, catálogo, backups y
  entrenamiento; históricos ambiguos conservados sólo para inspección.
- Corridas PostgreSQL de video preparadas con filas, schemas y revisión exactos
  para permitir reconciliar escrituras confirmadas.
- Reintentos de revisión con UUID, fecha y contenido estables, y errores de
  reconciliación PostgreSQL redactados.
- VAAET Persistence 0.3.1 y [ADR-0034](docs/adr/0034-uniform-review-audit-evidence.md).

## [4.9.0] - 2026-09-23

### Añadido

- VAAET Persistence 0.3.0, Alembic `0006`, ADR-0033 y comprobantes
  transaccionales inmutables para telemetría, inferencias y validaciones.
- Reconciliación enlazada mediante `reconciles_run_id`, con verificación exacta
  de corrida, fingerprint, soporte y filas antes de completar la auditoría.
- Recuperación explícita de decisiones humanas pendientes conservando UUID,
  fecha y contenido originales, sin repetir la escritura.

### Cambiado

- La revisión PostgreSQL separa decisiones confirmadas de decisiones guardadas
  con auditoría pendiente; estas últimas no avanzan, no se exportan y no son
  targets de entrenamiento.
- La consolidación resuelve aliases en orden feature → prediction → validation
  antes de comparar referencias históricas equivalentes.
- `export_offline_review_package()` delega en el sellador canónico, exige
  contexto operacional y preserva íntegramente la decisión humana.

### Corregido

- Una corrida ya escrita no puede reconciliarse con contenido, clip, revisión o
  soporte de otra corrida.
- Repetir una validación existente ya no supone que su auditoría está completa.
- El entrenamiento detiene fuentes PostgreSQL que contienen decisiones
  relevantes con auditoría pendiente, en lugar de usar un subconjunto oculto.

## [4.8.3] - 2026-09-16

### Añadido

- ADR-0032, modos explícitos `CURRENT`/`LEGACY` para telemetría PostgreSQL y
  `PipelineRunOutcome` para separar el trabajo confirmado de su auditoría.
- Reconciliación verificable de telemetría, predicciones y revisiones humanas
  que completa lineage sin repetir escrituras.
- Validador único de distribuciones de probabilidad reutilizado por inferencia,
  calibración, entrenamiento y evaluación.

### Corregido

- La consolidación HITL recupera el orden cronológico después de resolver
  identidades y acepta aliases históricos sólo cuando su equivalencia está
  demostrada.
- La exportación de revisión rechaza una `prediction_id` asociada a más de una
  observación y deduplica únicamente repeticiones idénticas.
- Una auditoría incompleta ya no convierte una escritura confirmada en un fallo
  ni activa una segunda escritura durante la recuperación.
- Los errores de la consulta PostgreSQL moderna ya no activan silenciosamente
  una lectura legacy.
- El core rechaza probabilidades no finitas, fuera de rango, de suma cero o que
  no suman uno.

## [4.8.2] - 2026-09-13

### Añadido

- ADR-0031, estado tipado por intento de inferencia y autoridad explícita
  `HitlCatalogPublisher` para modificar el catálogo HITL.
- Regresiones de UUID contradictorios, callbacks obsoletos, exclusión local,
  recuperación remota y fallos secundarios de auditoría.

### Cambiado

- Finalizar una revisión sella primero el ZIP local `pending-sync`; publicarlo
  en Drive es una acción separada del único runtime coordinador.
- Los diagnósticos PostgreSQL traducen fallos externos a errores de dominio con
  SQLSTATE validado y sin conservar causas sensibles en el traceback público.

### Corregido

- Las identidades originales se validan antes de resolver aliases, evitando que
  una etiqueta humana pueda quedar asociada a otro clip o predicción.
- Repetir sólo la clasificación invalida filas, permisos y callbacks anteriores
  antes de ejecutar el modelo.
- Un fallo de disponibilidad del catálogo conserva el paquete local y un fallo
  de manifiesto ya no sustituye la excepción o el resultado principal.

## [4.8.1] - 2026-09-11

### Añadido

- Alembic `0005`, ADR-0030 y manifiestos locales independientes para cada
  intento de persistencia.
- Sincronización reintentable de paquetes HITL locales `pending-sync` sin
  reconstruir sus bytes, UUID, fechas o fingerprint.

### Cambiado

- Las identidades portables normalizan el instante UTC y reconcilian aliases
  históricos únicamente cuando la equivalencia contractual es demostrable.
- Los paquetes HITL nuevos sellan `reviewed_at` mediante el algoritmo de
  fingerprint identificado; los históricos conservan su verificación legado.
- Las escrituras utilizan `INSERT` multi-`VALUES`, contadores de sentencias
  reales y resultados indexados por claves en lugar de orden de retorno.

### Corregido

- `low_speed_persistence=2` generado por el core se acepta como conteo temporal.
- El reviewer serializa correcciones append-only sin requerir `UPDATE` ni
  `FOR KEY SHARE`; los reintentos conservan corrida y fecha originales.
- La clasificación no se publica antes de validar la paridad HUD/batch y un
  fallo de Drive ya no impide crear el paquete HITL local.

## [4.8.0] - 2026-09-09

### Añadido

- Alembic `0004`, ADR-0029 y diagnóstico de cadenas HITL históricas
  conflictivas.
- Procedencia `numeric_representation`, identidad `application_name` y UUID
  portables derivados de claves operacionales verificadas.
- Timeouts finitos, paginación estable de revisión y lecturas HITL
  `REPEATABLE READ`.

### Cambiado

- VAAET Persistence 0.2.0 conserva cálculos continuos como `DOUBLE PRECISION`,
  valida tipos antes de escribir y agrupa inserciones en lotes transaccionales.
- Recolección e inferencia registran la corrida antes de insertar sus filas y
  reutilizan el mismo identificador local/PostgreSQL.
- La etiqueta humana efectiva es el nodo terminal de una única cadena válida;
  conflictos históricos permanecen auditables y fuera del entrenamiento.

### Corregido

- La consulta autoritativa ya no solicita una columna humana inexistente ni
  relaciona features y predicciones por posición.
- Contraseñas y certificados conservan su contenido, los recursos tienen
  ownership explícito y los errores externos se traducen sin filtrar secretos.

## [4.7.0] - 2026-09-08

### Añadido

- Distribución independiente `vaaet-persistence==0.1.0` para configuración,
  conexiones, operaciones, auditoría y migraciones PostgreSQL compartidas.
- Identidad de aplicación aportada por cada consumidor y prueba de integración
  sin instalar ML, Colab, TensorFlow, YOLO, DVC o Drive.
- ADR-0028 y guía operativa común para notebooks y futuros backends.

### Cambiado

- Los notebooks instalan core, persistencia y ML en ese orden y consumen la API
  PostgreSQL compartida; las fachadas `vaaet_ml.data` conservan compatibilidad
  durante VAAET 4.x.
- Alembic, las revisiones históricas byte a byte, roles y auditor administrativo
  tienen una sola ubicación canónica dentro de `vaaet-persistence`.

### Seguridad

- Cada consumidor selecciona un perfil explícito, aporta su identidad y conserva
  pools, TLS, redacción y mínimo privilegio sin reintentar escrituras.
- Se documentan bases separadas por entorno, privilegios por rol creador,
  backups diarios, 30 días de retención, restauración trimestral y RPO de 24 h.

## [4.6.1] - 2026-09-07

### Añadido

- `model_revision_algorithm=sha256-inference-contract-v2`, que incorpora la
  política de entrada a la identidad exacta del bundle.
- Propósito explícito de evaluación histórica para inspeccionar bundles con la
  identidad anterior sin habilitar inferencia operacional, HITL o promoción.
- Contrato puro en el core para comprobar que la evidencia de producción, los
  intervalos agrupados y la metadata de elegibilidad sean coherentes.

### Corregido

- Publicación recuperable del bundle ante fallos de movimiento, instalación,
  validación, restauración o limpieza, con exclusión de escritores concurrentes.
- Normalización de continuidad idempotente ante vistas y huecos temporales.
- Resolución HITL global y lineal entre PostgreSQL, backups y paquetes, con
  deduplicación previa, tipos estrictos y conservación de IDs de procedencia.
- Propagación de errores reales de inferencia; sólo el contexto temporal
  insuficiente conserva el resultado vacío esperado.
- Reportes e intervalos Champion--Challenger basados exclusivamente en clips
  completos, con evidencia insuficiente cuando faltan grupos independientes.

### Cambiado

- `vaaet-core` se publica como 0.2.1 y `vaaet-ml` como 4.6.1.
- Las identidades históricas se conservan sin reescritura y requieren una
  reexportación explícita a otro destino para adoptar el algoritmo corregido.

## [4.6.0] - 2026-09-05

### Añadido

- `continuity_id` contractual para reiniciar features, estados e incidentes
  ante cambios de vista o huecos superiores a 90 segundos.
- `model_revision` SHA-256 para distinguir bundles exactos y preservar
  predicciones y validaciones históricas.
- Notebook read-only de evaluación Champion–Challenger para bundles MLP v3,
  con validación del holdout humano congelado, métricas comparables e intervalos
  bootstrap reproducibles por clip.
- Perfil y comparación de deriva de covariables para cohortes
  `traffic-features-v3`, con controles de calidad, PSI y procedencia.
- Alembic `0003`, holdout humano v2, bundle v3, telemetría/features v3 y
  exportación atómica validada antes de reemplazar la copia DVC.

### Cambiado

- Las métricas distinguen salida `direct_*` del MLP y estado `final_*` después
  de calibración, umbrales e histéresis.
- Los gates de promoción utilizan límites conservadores del 95 % agrupados por
  clip y exposición negativa para las alertas de incidente.
- Las fuentes procesadas sólo aportan targets cuando demuestran validación
  humana explícita; una predicción no revisada no puede convertirse en etiqueta.
- El rol de inferencia conserva únicamente lectura e inserción sobre features y
  predicciones inmutables; ya no puede actualizarlas ni eliminarlas.
- La serialización del manifiesto rechaza JSON no estándar y representa métricas
  no disponibles como `null`, evitando bundles con `NaN` no portable.
- `vaaet-core` se publica como 0.2.0 y `vaaet-ml` como 4.6.0.

## [4.5.4] - 2026-09-02

### Corregido

- Bootstrap de Colab no destructivo: la primera resolución preserva paquetes
  compatibles del runtime y los refrescos de código usan `--no-deps`.
- Limpieza de módulos Pillow y Ultralytics cargados antes de instalar, seguida
  por un smoke test real de `ImageDraw` y `YOLO` antes de registrar el runtime.
- Selección de un único MP4 independiente de la descarga de resultados, con
  validación temprana y staging explícito bajo `/content`.
- Descargas condicionadas por configuración y protección contra persistencia
  de resultados obsoletos después de una ejecución fallida.

## [4.5.3] - 2026-08-22

### Corregido

- Compatibilidad oficial con Python 3.13 en metadata, dependencias condicionales
  de TensorFlow y matriz de CI, conservando Python 3.10–3.12.
- Preflight de runtime en los tres notebooks antes de instalar dependencias.
- Diagnóstico completo y accionable de stdout/stderr cuando `pip` no puede
  instalar VAAET en un runtime administrado de Colab.
- Runtime Colab 2026.07 con Python 3.12.13 documentado como fallback temporal.

## [4.5.2] - 2026-08-19

### Corregido

- Manejo explícito de clips con un único minuto completo: conservan video y
  telemetría sin intentar métricas, persistencia, HITL ni dashboard.
- Esquema contractual de clasificación también para resultados vacíos, evitando
  accesos inválidos a `traffic_state` cuando falta contexto temporal.
- Mensajes y documentación alineados con el mínimo de dos minutos consecutivos
  requerido por las features de diferencias.

## [4.5.1] - 2026-08-19

### Corregido

- Preservación exacta de valores `float64` al recargar CSV contractuales mediante
  el modo `round_trip` de Pandas, evitando falsos cambios de fingerprint.
- Validación del snapshot semilla temporal antes de publicarlo en el store
  inmutable.
- Recuperación idempotente de snapshots válidos que fueron escritos antes de
  crear `current.json`; los paquetes corruptos se conservan y se rechazan con
  un diagnóstico explícito.

## [4.5.0] - 2026-08-10

### Añadido

- Store inmutable `vaaet-seed-bootstrap-v1` con generaciones, fingerprint y
  pointer atómico `current.json`.
- Catálogo `vaaet-dataset-catalog-v1` y un paquete portable por sesión HITL,
  tanto con PostgreSQL como sin él.
- Resolución global de correcciones append-only mediante UUID y exclusión
  contractual de predicciones no revisadas.
- `vaaet-training-input-lock-v1` por entrenamiento y descriptor dentro de
  `model-manifest.json`.
- ADR-0019 para gobernar datasets portables inmutables y locks de entrada.

### Cambiado

- Entrenamiento consume el snapshot semilla vigente y todos los paquetes HITL
  activos del catálogo, en lugar de rutas ZIP mutables.
- Inferencia acumula las decisiones de revisión y ofrece una finalización
  explícita, idempotente y sincronizable con Google Drive.

### Seguridad y calidad

- Escrituras atómicas de pointers y catálogo, validación de rutas relativas,
  checksums SHA-256 y cuarentena catalogable.
- Ciclos, ramas, referencias inválidas y conflictos de etiquetas o features
  detienen la ingestión antes de entrenar.

## [4.4.0] - 2026-08-10

### Añadido

- Contrato portable `vaaet-human-holdout-v1` para congelar validation y test
  humanos con checksums, fingerprint y soporte por clase.
- Almacenamiento versionado en Google Drive mediante `current.json`, creación
  inicial, reutilización exacta y actualizaciones explícitas e idempotentes.
- Descriptor del benchmark en el manifiesto del modelo y comparación restringida
  a candidatos evaluados con el mismo fingerprint.
- ADR-0018 para gobernar el benchmark humano congelado.

### Seguridad y calidad

- Los clips reservados se excluyen completamente de train y nunca se sustituyen
  por una partición efímera cuando Drive falla.
- Accident, weak labels y datos sintéticos quedan fuera del holdout humano.
- Las correcciones contradictorias exigen una nueva generación auditable.

## [4.3.0] - 2026-08-09

### Añadido

- Modos explícitos `SEED_BOOTSTRAP` y `HITL_RETRAINING` sobre un pipeline común.
- Paquete semilla procesado reutilizable y memoria proxy decreciente por clase.
- Comparación reproducible de class weights, oversampling moderado y sintéticos
  de congestión, seleccionada sólo con validation.
- Lifecycle del bundle con modo, supervisión, política de entrada y etapa
  `pilot`, `candidate` o `production`.
- ADR-0017 para gobernar weak-supervision bootstrap y continuous training HITL.

### Cambiado

- El modelo vigente es `mlp-v2.1`; conserva 19 features y tres salidas estables.
- La política legacy neutraliza de forma idéntica en entrenamiento e inferencia
  las evidencias de calidad desconocidas.
- Inferencia identifica y autoriza de forma explícita bundles piloto.

### Seguridad y calidad

- Accident sigue siendo imposible como salida automática y queda reservado a
  validación humana.
- Las predicciones sin revisar nunca ingresan como targets y los sintéticos
  permanecen exclusivamente en train.

## [4.2.2] - 2026-08-09

### Corregido

- `record_time` se normaliza como UTC timezone-aware en adquisición, ingestión,
  sintéticos, auditoría, ingeniería, CSV, contratos y persistencia.
- Los timestamps legacy sin zona se interpretan como hora de Buenos Aires; las
  features `hour_of_day` y `weather_condition` conservan esa semántica local.
- La combinación observada de 2.068 filas reales UTC y 200 sintéticas deja de
  producir timestamps mixtos y completa auditoría e ingeniería de features.

### Pruebas

- Se cubren equivalencia local/UTC, deduplicación por instante, cruce entre
  entrenamiento e inferencia y la regresión completa de 2.268 registros.

## [4.2.1] - 2026-08-09

### Corregido

- La extracción de backups custom usa entradas exactas `TABLE DATA` del catálogo
  de `pg_restore`, preservando compatibilidad con `public.traffic_data` y
  `vaaet_raw.traffic_data` sin pasar nombres calificados a `--table`.
- Una restauración con retorno no exitoso, tabla ausente, tabla raw vacía o SQL
  sin el bloque `COPY` solicitado se detiene con un diagnóstico específico.
- La procedencia de entrenamiento informa tabla legacy/moderna, versión del
  lector y filas importadas.

### Pruebas

- CI genera backups custom legacy y modernos con PostgreSQL 17 y verifica su
  ingestión real de extremo a extremo.

## [4.2.0] - 2026-08-06

### Añadido

- Schema `vaaet_ops` y registro redactado de ejecuciones collection, inference,
  training y review, con fallback JSON cuando PostgreSQL no está disponible.
- Migración incremental `20260806_0002`, comentarios de catálogo, auditor
  read-only y ADR-0016.

### Cambiado

- Los contratos Python usan nombres semánticos para columnas base, calidad,
  metadata y esquema raw canónico; las versiones permanecen en los datos.
- Consultas y vistas activas usan proyecciones explícitas, los UUID de ejecución
  tienen integridad referencial y los roles escriben operaciones mediante
  funciones autorizadas.
- Se eliminaron índices redundantes y se reforzaron etiquetas de estados,
  totales vehiculares y cadenas HITL append-only.

### Seguridad

- La base exclusiva revoca creación pública y aplica default privileges cerrados.
- La continuidad exige cifrado en reposo, 30 días de retención, RPO de 24 horas
  y restauraciones trimestrales verificadas.

## [4.1.0] - 2026-08-04

### Añadido

- Contrato PostgreSQL `vaaet-db-v2` con schemas `vaaet_raw`, `vaaet_ml` y
  `vaaet_feedback`, migración Alembic y cuatro roles de mínimo privilegio.
- Configuración tipada por perfil, TLS, health check redactado y soporte directo
  para Colab Secrets, entorno local y `.env` explícito.
- Ingestión declarativa que combina PostgreSQL, backups, CSV raw y paquetes
  `vaaet-training-dataset-v1.zip` con checksums y procedencia.
- Cola HITL posterior a inferencia, validaciones append-only y exportación offline.
- Integración PostgreSQL 17 en CI para migración, constraints, vistas y grants.

### Cambiado

- Features y predicciones se persisten en tablas separadas; una reinferencia no
  modifica ni elimina feedback humano.
- El entrenamiento sólo acepta etiquetas humanas efectivas 0–2; Accident se
  reserva para evaluar el detector y las predicciones sin revisar quedan excluidas.
- Los notebooks ya no contienen DDL ni lógica propia de credenciales.

### Corregido

- Los clips sin una ventana completa de 60 segundos conservan el video anotado
  y finalizan sin crear telemetría parcial, CSV vacío, escrituras PostgreSQL ni
  sesiones HITL inválidas.

### Deprecado

- Variables `DB_*` y vistas `public.*`, disponibles sólo durante VAAET 4.x.

## [4.0.0] - 2026-08-01

### Cambiado

- Adoptado source layout `src/vaaet/` y distribución Python `vaaet-ml`.
- Formalizados tres workflows: adquisición bajo demanda, entrenamiento e inferencia.
- Extraído el análisis de video anotado a `vaaet.vision.analysis` y reemplazado
  el notebook monolítico por `collect_traffic_telemetry.ipynb`.
- Añadidas deduplicación CSV, persistencia idempotente en `traffic_data`, Secrets
  de Colab, procedencia temporal y ADR-0013.
- Definido bundle portable de cuatro archivos, validado y versionado como unidad con DVC.
- Establecido el límite multi-repo ML/Web mediante ADR-0012.
- Sincronizada CI para Python 3.10–3.12, todos los extras, `pip check`, Ruff,
  pytest, tres notebooks, enlaces, DVC y control de binarios ML.
- Sustituido el clasificador plano de cuatro salidas por `mlp-v2.0`: tres
  estados estables, calibración por validation, histéresis y candidato de incidente.
- Prohibido `Accident` automático; el código 3 requiere override humano validado.
- Migrada telemetría a schema v2 nullable, con contadores por track único y
  semántica temporal reiniciada por clip y hueco.
- Sustituidos SMOTE 1:1 y `validation_split` por test temporal, validation por
  grupos, class weights limitados y gates explícitos de promoción.
- Publicados contrato de bundle v2, ADR-0014, protocolo de anotación humana y
  auditoría obligatoria del dataset.

### Incompatible

- Eliminados imports `src.*`, hacks de `sys.path` y rutas activas heredadas.
- Las rutas y referencias previas sólo se conservan como registro histórico.

## [3.1.0] - 2026-07-23

**Hito:** Estandarización de Documentación 2026

### 🚀 Añadido

- **Documentación:** 20+ documentos nuevos siguiendo plantillas estandarizadas:
  - `docs/SRS.md` — Especificación de Requisitos (IEEE 830)
  - `docs/SAD.md` — Arquitectura de Software (reemplaza DDS.md)
  - `docs/DATA_MODEL.md` — Modelo de Datos y Diccionario
  - `docs/TEST_PLAN.md` — Plan de Pruebas
  - `docs/MODEL_CARD.md` — Model Card estilo HuggingFace
  - `docs/USER_PERSONAS.md` — Perfiles de Usuario
  - `docs/USE_CASES.md` — Casos de Uso del Negocio
  - `docs/RISK_MATRIX.md` — Matriz de Riesgos
  - `docs/DEPLOYMENT.md` — Manual de Despliegue
  - `docs/FEASIBILITY.md` — Estudio de Factibilidad
  - `docs/SECURITY_POLICY.md` — Política de Seguridad y Privacidad
  - `docs/BUSINESS_CANVAS.md` — Business Model Canvas
  - `docs/NDA.md` — Acuerdo de Confidencialidad
  - `docs/SOW.md` — Declaración de Trabajo
  - `docs/PROJECT_PLAN.md` — Plan de Gestión del Proyecto
  - `docs/INDEX.md` — Índice maestro de documentación
- **Infraestructura:**
  - `pyproject.toml` — Configuración de paquete Python (compatible Colab)
  - `.env.example` — Template de variables de entorno
  - `.github/workflows/ci.yml` — Pipeline CI con GitHub Actions
  - `SECURITY.md` — Política de seguridad en raíz
  - `SUPPORT.md` — Canales de soporte
  - `AGENTS.md` — Contexto de ejecución para agentes de IA
  - `llms.txt` — Resumen optimizado para RAG/LLMs
- **ADR:** ADR-010 — Pipeline MLOps con 19 features y señales de calidad
- **Directorios:** `models/perception/`, `artifacts/traffic-state/`, `data/raw/`, `data/processed/`, `data/sample/`

### 🛠️ Cambiado

- **Directorio:** `Docs/` renombrado a `docs/` (convención universal)
- **Idioma:** Toda la documentación migrada a español argentino formal
- **README.md:** Reescrito completamente en español con nueva estructura
- **CONTRIBUTING.md:** Reescrito en español con guías actualizadas
- **CHANGELOG.md:** Migrado a español con secciones de Context Health
- **PRD.md:** Reescrito con historias de usuario en formato Gherkin
- **DDS.md → SAD.md:** Renombrado y reescrito como Documento de Arquitectura de Software
- **USER_GUIDE.md:** Reescrito en español
- **DATA_LINEAGE.md:** Reescrito en español con actualización a 19 features
- **BIAS_AND_LIMITATIONS.md:** Reescrito en español
- **KPIs/KPIs.md:** Reescrito en español

### 🤖 Gestión de Contexto (Context Health)

- Creado `AGENTS.md` con sistema de gobernanza Always/Ask/Never
- Creado `llms.txt` optimizado para consumo por RAG
- Actualización de cross-references entre 30+ documentos
- Eliminación de deuda de contexto: todas las referencias apuntan a archivos existentes
- 10 ADRs documentados y clasificados (activos vs supersedidos)

---

## [3.0.0] - 2025-07-14

**Hito:** Arquitectura modular de tres módulos + Clasificador MLP

### 🚀 Añadido

- Arquitectura de tres módulos con código compartido en `src/` (ADR-009)
- `src/config.py` — Fuente única de verdad para constantes, rutas, umbrales
- `src/db.py` — Factory de engine SQLAlchemy con credenciales por variables de entorno
- `src/features.py` — Feature engineering compartido (9 → 19 columnas)
- `src/labeling.py` — Reglas de auto-etiquetado compartidas (4 estados del tráfico)
- `src/classification.py` — Inferencia compartida + gate conservador de accidentes
- `src/contracts.py` — Contratos de datos tipados con validación
- `src/synthetic.py` — Generador de datos sintéticos para clases raras
- `src/persistence.py` — Persistencia en BD con upsert idempotente
- `src/perception/` — Pipeline de percepción: detector, tracker, velocidad, flujo óptico
- Módulo 2 de producción: `notebooks/inference/analyze_traffic_video.ipynb`
- Scaffold experimental de feedback loop HITL
- Suite de tests: 19 archivos, ~2.556 líneas
- ADR-009: Arquitectura modular de tres etapas

### 🛠️ Cambiado

- Módulo 0 (bootstrap) archivado en `archive/bootstrap-v1/`
- Módulo 1 movido a `notebooks/training/train_traffic_state_classifier.ipynb`
- ADR-001 a ADR-007 supersedidos por ADR-009
- ADR-008: Input(13,) corregido a Input(14,) (14 features canónicas, luego 19)
- Estructura del proyecto reorganizada según principios SOLID, YAGNI, KISS

### 🗑️ Eliminado

- `vaaet.ipynb` (duplicado del notebook bootstrap)
- Estructura de directorios obsoleta: `notebooks/phase_1_perception/`, `notebooks/phase_2_intelligence/`
- `src/utils/` (directorio placeholder)

---

## [2.0.0] - 2025-03-07

**Hito:** Clasificador de estados del tráfico con TensorFlow/Keras

### 🚀 Añadido

- Módulo 1: Clasificador de estados del tráfico con MLP de TensorFlow/Keras
- 4 estados del tráfico: Normal, Reducido, Congestionado, Accidente
- Feature engineering: 9 campos crudos → 14 features de ingeniería
- Auto-etiquetado con reglas de ingeniería de tráfico
- Balanceo de clases con SMOTE (imbalanced-learn)
- 2 tablas nuevas: `telemetry_raw` (14 features + FK), `traffic_classifications` (predicción + HITL)
- Diagrama del pipeline de inteligencia (Mermaid)
- Diagrama ERD extendido con 3 tablas y cadena de FK
- ADR-008: TensorFlow/Keras para clasificación de tráfico

### 🛠️ Cambiado

- Proyecto reestructurado: notebooks/, models/, data/, src/, docs/
- requirements.txt expandido con 7 dependencias nuevas

---

## [1.0.0] - 2025-03-06

**Hito:** Pipeline completo de análisis vehicular — Percepción

### 🚀 Añadido

- Pipeline completo de análisis vehicular para el Puente Gral. Manuel Belgrano
- Detección y clasificación con YOLO 11 (5 variantes: n/s/m/l/x)
- Selección automática de modelo por duración del video
- Tracking persistente con SORT liviano
- Cálculo de velocidad híbrido: 70% física + 30% MLP suavizador
- Compensación de movimiento de cámara vía Flujo Óptico (Lucas-Kanade)
- Corrección de perspectiva adaptativa por coordenada Y
- Detección ultraconservadora de vehículos estacionarios (conjunción AND de 6 criterios)
- Soporte multi-cámara: detección automática de layouts (1, 2, 4 vistas)
- Persistencia opcional en PostgreSQL (AWS RDS) por minuto
- Video de salida con anotaciones, overlays, y HUD informativo
- Generador de video sintético para demos de portfolio
- Interfaz universal de upload (Colab + local)
- Optimización para Google Colab Free/Pro (frame skipping, memory cleanup)

---

## Convención de Commits

- `feat(...)`: Nueva funcionalidad
- `fix(...)`: Corrección de errores
- `docs(...)`: Cambios en documentación
- `refactor(...)`: Mejora de código sin cambios funcionales
- `test(...)`: Adición o modificación de tests

## Versionado

| Tipo de Cambio | Incremento |
|---|---|
| **Mayor (Major)** | Cambios que rompen compatibilidad o arquitectura profunda |
| **Menor (Minor)** | Nuevas funcionalidades sin romper compatibilidad |
| **Parche (Patch)** | Correcciones menores y mantenimiento |

---

Responsable del documento: Facundo Nicolás González
Fecha de revisión: 2026-07-23
