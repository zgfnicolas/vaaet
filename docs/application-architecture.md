# Arquitectura de aplicación web y ciclo HITL — `vaaet-app`

Estado: **Especificación aprobada para implementación por fases** (`vaaet-app/` permanece reservado sin código hasta iniciar la fase correspondiente) · Última actualización: 2026-12-12

Este documento especifica la arquitectura funcional y técnica de la futura aplicación web (`vaaet-app/`), su integración con el almacén analítico Medallón ([analytics-architecture.md](analytics-architecture.md)), el sistema de diseño UX/UI ([design.md](design.md)) y su puente bidireccional con el laboratorio de 5 notebooks (`vaaet-ml/`). Se rige por [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md), [ADR-0022](adr/0022-agpl-public-demo-path.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0037](adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0039](adr/0039-isolated-postgres-olap-medallion-atomic-publication.md), [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0041](adr/0041-direct-postgres-ingestion-and-s3-model-registry.md), [ADR-0044](adr/0044-internal-layered-modular-architecture.md), [ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md), [ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md), [ADR-0052](adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md) y [GLOSSARY.md](../GLOSSARY.md). La estructura interna de `vaaet-app/api` y `vaaet-app/web` (capas, worker, SSE, OpenAPI, Compose) se decide en ADR-0044, precisada por ADR-0049 para el framework, la SPA y la sesión, y por ADR-0051 para cuentas, superficie HTTP, SSE y medios; no se repite acá.

---

## 1. Arquitectura lógica: React SPA + Backend único Django ↔ Laboratorio

```mermaid
flowchart LR
    subgraph WEB["vaaet-app (Docker Compose)"]
        SPA["React SPA estática (servida por Caddy)\n(UI, ECharts, Canvas HUD, HITL, Tableros)"]
        API["Django + Ninja: backend único y BFF (/api/v1 + SSE, RFC 9457, admin /ops/)\nApps: accounts | streams | hitl | alerts | analytics | ml_ops\nInstala vaaet-core + vaaet-persistence[analytics]"]
        SRC["VideoSourcePort\n1. Conector Replay | 2. Carga de clips | 3. RTSP/HLS"]
        WRK["Worker de jobs\n(analysis_jobs, concurrencia 1)"]
    end

    subgraph DATA["Datos aislados y Artefactos"]
        OLTP[("postgres-oltp\n(vaaet-db-v3)")]
        OLAP[("postgres-olap\nMedallón: bronze -> silver+quarantine -> gold")]
        R2[("Cloudflare R2\nDVC vaaet-registry")]
    end

    subgraph LAB["Laboratorio vaaet-ml (5 Notebooks delgados · VS Code / Colab GPU)"]
        NB1["01_collect_traffic_telemetry"]
        NB2["02_train_seed_bootstrap (uso único)"]
        NB3["03_retrain_hitl_classifier (principal)"]
        NB4["04_analyze_traffic_video"]
        NB5["05_evaluate_models_and_eda (read-only 1..N)"]
    end

    SPA <-->|"mismo origen: REST /api/v1 + SSE\ncookie de sesión HttpOnly + CSRF"| API
    API --> SRC
    SRC --> WRK
    WRK -->|"telemetría y predicciones"| OLTP
    WRK -. "LISTEN/NOTIFY" .-> API
    API <-->|"escrituras y HITL"| OLTP
    OLTP -->|"extractor incremental\nREAD ONLY + watermark"| OLAP
    API -->|"BEGIN READ ONLY\nallowlist contracts/metrics.yml"| OLAP
    R2 -. "model-init: dvc get\n(volumen read-only, manifest-first)" .-> API

    OLAP -->|"Corte de reentrenamiento\nDOUBLE PRECISION -> float64"| NB3
    NB3 -->|"vaaet-registry push\n(tag Git inmutable)"| R2
    R2 -. "descarga read-only\n(production + históricos)" .-> NB5
    OLAP -. "lectura read-only" .-> NB5
```

**Reglas de frontera inviolables**:
- **La SPA React es sólo interfaz** ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md) §8): enrutado en el cliente, gráficos ECharts y `<canvas>` HUD. No guarda credenciales, no contiene lógica de negocio ni accede a PostgreSQL, DVC, R2, Drive ni módulos Python.
- **Todo el backend vive en un único servicio modular Django + Django Ninja**, que además es el BFF del navegador: instala únicamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`), valida todo bundle v3 *manifest-first* (`RN-06`) y estandariza errores en **RFC 9457**. El ORM de Django sólo toca el esquema `vaaet_web`; todo dato de VAAET pasa por `vaaet-persistence` (ADR-0049 §3).

---

## 2. Perfiles de acceso granulares (RBAC de 6 roles)

Autenticación propia en Django sobre `postgres-oltp` con **sesiones de Django como BFF** ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md)); vencimientos y valores viven sólo en el ADR:

- Contraseñas con Argon2, política NIST (mínimo 15 caracteres, lista de bloqueo, sin composición ni vencimiento) y bloqueo temporal por fallos con `django-axes`; el login responde igual ante credenciales inválidas y cuenta bloqueada ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §1–§2).
- El navegador sólo tiene una **cookie de sesión opaca** (`HttpOnly`, `Secure`, `SameSite=Strict`); la sesión vive en PostgreSQL (esquema `vaaet_web`) y nunca hay un JWT en el navegador.
- Toda mutación exige el token CSRF de Django en `X-CSRFToken` y un `Origin` del mismo origen. Sin CORS.
- Revocar es borrar la sesión: rige en el siguiente request, también en los heartbeats SSE. Cambiar el rol, desactivar la cuenta o resetear la contraseña borra todas las sesiones del usuario.
- Los endpoints exigen **permisos** (`require(Permission.X)`), no roles ([ADR-0046](adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3).
- La SPA obtiene rol y permisos de `GET /api/v1/auth/me`; sus guardas son sólo UX.
- La gestión de usuarios se hace en la **Consola `/ops/`** (admin de Django), con `users:manage`: alta (con **Pseudónimo de revisión** generado), rol, desactivación (las cuentas no se borran), reset con contraseña temporal y revocación de sesiones. El primer `super_admin` lo crea `db-migrate` con `manage.py bootstrap_super_admin`, y nunca se puede desactivar ni degradar al último.
- Cada persona ve y cierra sus sesiones y cambia su contraseña en `/account`; tras un reset, la API sólo admite ese cambio (`password_change_required`).
- El JWT EdDSA queda reservado para servicios internos o clientes que no son navegador, con sus disparadores (ADR-0049 §10).

**La matriz de permisos y el catálogo vigentes viven sólo en [roles.md](roles.md)**; esta tabla resume módulos:

| Perfil web | Responsabilidad principal | Módulos habilitados |
|---|---|---|
| `super_admin` | Gobierno global del sistema | Gestión de cuentas/roles en la Consola `/ops/`, Gestor de Fuentes de Video, rollback OLAP y panel de gobernanza de sólo lectura |
| `admin` | Operación diaria de plataforma | Reglas globales de alertas, Gestor de Fuentes de Video, visualización de la revisión activa del modelo y supervisión operativa |
| `operator` | Monitoreo en vivo del tránsito | **Stream de monitoreo**, control instantáneo de **Superposición visual (HUD)** en `<canvas>` y centro de alertas operativas |
| `hitl_reviewer` | Supervisión humana del modelo | Todo lo de `operator` + **Bandeja HITL** (**Triage prioritario** y **Muestreo ciego**), emitiendo **Etiquetas validadas** y **Accidente confirmado** |
| `data_engineer` | Ingeniería de datos, DWH y BI | Salud de pipelines Medallón (frescura, cuarentena, conciliación, rollback), cubos ROLAP y minería descriptiva/diagnóstica del tránsito |
| `ml_engineer` | Rendimiento y ciclo de vida ML | Métricas de rendimiento/calibración del modelo (ECE, Kappa, F1, matrices), **Deriva de covariables** (PSI/KS), comparación histórica, registro de **Corte de reentrenamiento** y visualización de la revisión activa del modelo |

---

## 3. Gestor de Fuentes de Video (`VideoSourcePort`) y `<canvas>` HUD

1. **Desacoplamiento de video y HUD**:
   - `vaaet-core` mantiene su pipeline síncrono (`RN-03`) y agrega exportación opcional de trazas por cuadro (`FrameOverlay`: `frame_idx`, `timestamp_ms`, bounding boxes, `track_id`, clase vehicular y velocidad estimada) sin quemar píxeles.
   - El video se sirve en **H.264 limpio** para `<video>` HTML5. Caddy lo sirve desde el volumen de medios en `/media/*`, con `Range`, después de validar la **Sesión de acceso** y el permiso con `forward_auth` a `GET /api/v1/auth/media-check` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §5).
   - **Medios y retención** ([ADR-0058](adr/0058-media-storage-and-retention.md)): de un clip subido queda una sola copia reproducible; de RTSP/HLS, un **Buffer móvil** más las ventanas que el worker reserva para la Bandeja HITL al cerrarlas. La telemetría se conserva siempre; el video, según la retención del ADR. Sin medios, la web muestra «Video no disponible». El video vive en disco (volumen `media`), no en S3; S3 queda como opción para un hipotético `prod-gpu` ([stack.md](stack.md)).
   - La API emite por **SSE** (`GET /api/v1/events?topics=overlay:{source_id}`) los `FrameOverlay` y cierres de **Ventana operativa** (cada 60 s con **Estado de circulación** `0..2`, confianza y `accident_rule_triggered`). La SPA dibuja la **Superposición visual (HUD)** sobre `<canvas>` con encendido/apagado de latencia cero.
2. **Interfaz general con 3 conectores intercambiables (`super_admin` / `admin`)**:
   - **Fuentes por entorno**: en la demo AWS están habilitados el Conector Replay (predeterminado) y la Carga de clips; el Conector RTSP/HLS está deshabilitado. El detalle está en [ADR-0057](adr/0057-video-sources-enabled-in-the-aws-demo.md) §1.
   - **Conector 1 — Conector Replay** *(predeterminado en Demo AWS)*: bucle continuo determinista a 30 FPS con trazas pre-calculadas por `vaaet-core`. Sus ventanas son sintéticas: no se escriben en `traffic_predictions`, no entran a la Bandeja HITL y sus alertas se calculan al servir las trazas y se emiten sólo por SSE con la marca «demostración»: no se escriben en `alert_events` ni se envían a destinos ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §7, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §6).
   - **Conector 2 — Conector de Carga de clips (`.mp4` / H.264 acotados)**: procesamiento bajo demanda en el worker de jobs (cola `vaaet_ops.analysis_jobs`, concurrencia 1; clips ≤ 200 MB y ≤ 120 s, ADR-0044; como máximo 2 jobs en cola o en ejecución por usuario, ADR-0051 §5) con salida persistida y comprobante transaccional (`RN-13`). Al subir un clip se declara el derecho a usarlo ([ADR-0057](adr/0057-video-sources-enabled-in-the-aws-demo.md) §2).
   - **Conector 3 — Conector RTSP/HLS** (conexión autenticada): FFmpeg corre como proceso hijo del worker y graba segmentos de 60 s sin interrupciones; cada segmento es un job que el worker procesa en orden, sin hilos (`RN-03`). Un segmento que sale del buffer sin procesarse pasa a `expired` y rota el `continuity_id`; en CPU, una cámara a la vez ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §1). Incluye reconexión exponencial y rotación automática de `continuity_id` ante cortes > 90 s (`RN-02`) para cámaras autorizadas. Queda prohibido el scraping de YouTube en la nube (`ADR-0037`). Detener, deshabilitar o archivar una fuente pasa sus jobs en cola a `cancelled`.
     - **Credenciales** ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §1 a §3): la URL completa se guarda cifrada con el mismo sobre sellado que los **Destinos de alertas** y sólo el worker la descifra. La web muestra la **URL visible** (esquema, host y puerto) sólo a quien tiene `sources:manage`; cualquier cambio de la URL exige reenviarla entera y reautenticación reciente. Al crear la fuente se declara la autorización de uso.
     - **Red** ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) §4 y §5): validación en la aplicación como primera barrera y filtro de salida a nivel de red en la demo AWS como garantía. Entre los servicios de la aplicación, sólo el worker sale a internet, por `egress`, hacia cámaras y webhooks; `model-init` tiene su propia red hacia R2/S3.

---

## 4. Centro de alertas configurables

- **Catálogo de alertas** cerrado ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §1): cada **Regla de alerta** elige uno de estos 8 tipos, ajusta su umbral en `JSONB` validado, su severidad, su **ventana anti-spam (*cooldown*)**, contada por regla y fuente (por regla en `hitl_backlog`, `model_drift` y `job_failed`), y su **Destino de alertas**. `dedup_key` tiene la forma `{alert_type}:{sujeto}:{balde}` ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §5). Sumar un tipo exige un ADR nuevo.

  | # | `alert_type` | Disparo por defecto | Audiencia | Severidad | Envío a destino |
  |---|---|---|---|---|---|
  | 1 | `incident_candidate` | **Candidato de incidente** (`accident_rule_triggered`) | `operator`, `hitl_reviewer` | crítica | sí, siempre |
  | 2 | `accident_confirmed` | **Accidente confirmado** por un `hitl_reviewer` | `operator`, `admin` | crítica | sí |
  | 3 | `sustained_congestion` | `Congested` durante ≥ 10 min | `operator` | alta | sí |
  | 4 | `source_down` | Replay ilegible o RTSP/HLS que agota la reconexión | `admin` | alta | sí |
  | 5 | `stale_data` | `gold` sin publicar hace > 60 min o corrida Medallón fallida | `data_engineer` | alta | sí |
  | 6 | `job_failed` | clip fallido tras 3 intentos o segmento RTSP/HLS fallido; los `expired` no alertan ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §7) | `admin` | media | no, sólo web; regla única sembrada |
  | 7 | `hitl_backlog` | al menos 20 reservas de triage pendientes (sin validar, no vencidas y con medios) y la más antigua con más de 24 h (ADR-0058 §3, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §2 y §5) | `hitl_reviewer` | media | sí, máx. 1 por día |
  | 8 | `model_drift` | **Deriva de covariables** con `PSI > 0,20`, medida una vez por día | `ml_engineer` | media | sí, máx. 1 por día |

- **Mensaje por plantilla** (§2): `incident_candidate` dice «posible incidente, requiere validación humana» y nunca «accidente» (`RN-05`); todo mensaje lleva fuente, hora, estado y enlace a la web, y nunca imágenes, video, notas HITL ni el pseudónimo de quien revisó.
- **Dónde se evalúa** (§3): la API en el Conector Replay (1, 3 y 4), sólo como «demostración» por SSE; el worker al procesar clips y segmentos RTSP/HLS (1, 3, 4 y 6); el **Ciclo de vigilancia** del worker, cuando está libre y al terminar cada job si pasaron ≥ 60 s, para 2, 5, 7 y 8 y para enviar los eventos `pending`. La API no corre tareas periódicas. El ciclo guarda su estado en `vaaet_app.watch_state` y no dispara `stale_data` ni `hitl_backlog` durante los 15 min posteriores a un arranque del worker ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §5 y §8). Mientras el worker procesa un clip, el envío de un aviso puede demorarse hasta lo que dura el job.
- **Entrega**: centro de notificaciones en vivo por **SSE** (topic `alerts`) + envío opcional a un **Destino de alertas** por webhook (Telegram, Discord o Slack; sin SMTP) con carga útil redactada sin URLs firmadas, secretos ni imágenes de video. Todo evento con destino nace `pending` en `vaaet_app.alert_events` (uno sin webhook, como `job_failed`, nace `skipped`; [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §5), con un `dedup_key` único; la prueba de una regla inserta un evento con `is_test = true`. La función de envío la entrega `T23` y el worker toma los pendientes y la ejecuta (`T25`), nunca el request ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §3): hasta 3 intentos con espera exponencial y tope de 30 s, con el resultado en `delivery_status`; `AlertRuleEditor` puede encolar un envío de prueba ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §6).
- **Destinos por audiencia** ([ADR-0054](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) §5): cada **Destino de alertas** (sugeridos: `operacion`, `revision`, `datos`, `ml`) asocia un nombre a Telegram, Discord o Slack y a su URL. Lo gestiona sólo `super_admin` desde la pestaña «Destinos» de `/alerts` (`alert_destinations:manage`, [ADR-0055](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md)). Crear, editar, desactivar o activar un destino exige reautenticación reciente (5 min); cambiar el nombre o el proveedor exige reenviar la URL, porque el cifrado los liga. La URL se guarda cifrada con un sobre sellado ligado a la fila (nombre y proveedor): la API tiene sólo la clave pública y no puede descifrarla; el worker tiene la privada y la descifra en memoria al enviar. La URL nunca vuelve en una respuesta ni en un error: la web muestra proveedor, nombre y una pista pública por proveedor (id del bot y `chat_id`, id del webhook o ids de Slack), y para cambiarla se reemplaza entera. Cada cambio queda en una auditoría append-only, un destino en uso se desactiva, no se borra, y sus eventos pasan a `skipped`. Riesgo residual aceptado: una API comprometida no lee tokens, pero puede apuntar un destino a un canal propio de esos proveedores (ADR-0055, Consecuencias). Sólo se aceptan `api.telegram.org`, `discord.com` y `hooks.slack.com` por `https` y puerto 443, validados sobre la URL parseada al guardar y otra vez al enviar, sin credenciales embebidas y sin seguir redirecciones; el proveedor declarado debe coincidir con el host. Mapeo sugerido: `operator` y `admin` → `operacion`; `hitl_reviewer` → `revision`; `data_engineer` → `datos`; `ml_engineer` → `ml`. Una regla envía a un solo destino: un tipo con dos audiencias (por ejemplo, `incident_candidate` para `operacion` y `revision`) se configura con una regla por destino.

---

## 5. Ciclo HITL sin sesgo y puente hacia los 5 Notebooks

1. **Feedback humano centralizado en la Web App (`hitl_reviewer`)**:
   - **Triage prioritario**: encola toda **Ventana operativa** con `accident_rule_triggered = true`, abstención (`decision_abstained`) o `confidence < VAAET_HITL_TRIAGE_CONFIDENCE` (0,60 por defecto). Presenta video con contexto `±2 min` (en un clip, el clip entero; si falta una parte, «contexto parcial») y telemetría objetiva bajo el rótulo neutro *«Revisión prioritaria»*, **ocultando la clase y probabilidades del MLP hasta que el revisor envía su Etiqueta validada**.
   - **Reserva y vencimiento** ([ADR-0058](adr/0058-media-storage-and-retention.md) §2 y §3): el worker reserva al cerrar cada ventana las que cumplen el triage o salen sorteadas para el muestreo ciego (`vaaet_ops.review_holds`), y conserva sus medios hasta que se validan, con tope. La Bandeja elige sólo entre ventanas reservadas con medios; una ventana vencida (**Evidencia vencida**) cuenta como sin respuesta en la auditoría de errores silenciosos.
   - **Muestreo ciego (`VAAET_HITL_BLIND_RATE`, 10 % por defecto; rango válido 5–10 %)**: elige al azar, con probabilidad uniforme y semilla registrada, ventanas **no priorizadas**, sin filtrar por certeza, para la **auditoría de errores silenciosos**. No alimenta el **Conjunto reservado (Holdout)**, que sigue siendo de clips completos ([ADR-0052](adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md)).
   - La Bandeja no filtra los clips del holdout congelado: la exclusión se aplica en el laboratorio al armar el lote de cada corte ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §1).
   - *(Planificado, `T12` y `T22`)* El worker registra cada reserva (triage o sorteo ciego, con su semilla) en `vaaet_ops.review_holds` y la API registra cada presentación en `vaaet_ops.hitl_sample` ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §2); y cada validación registra su `review_mode` (`priority`, `blind` o `lab`) y `review_source = 'web'`.
   - Para marcar `3: Accidente confirmado`, la UI y el backend exigen `notes` no vacía y confirmación de contexto temporal (`RN-05`). La escritura es *append-only* en `vaaet_feedback.human_validations` (`RN-09`) con comprobante transaccional (`RN-13`).
2. **Disparo controlado del reentrenamiento (`ml_engineer` → Laboratorio)**:
   - No hay reentrenamiento ni promoción automáticos. Cuando el panel de rendimiento/deriva de la web muestra degradación (`PSI > 0,20`, caída en Kappa/F1 o aumento de abstenciones) o suficiente soporte nuevo, `ml_engineer` registra un **Corte de reentrenamiento** (`cut_id` inmutable con timestamp y motivo).
   - Al abrir `03_retrain_hitl_classifier.ipynb` (en **VS Code con extensión `Google.colab`** o en **Colab Web**), el notebook ya recibe el lote con las **Etiquetas validadas** resueltas —nunca interrumpe para pedir feedback humano—, aplica **Memoria proxy decreciente** por clase (`300/300/100`), preserva `float64` sin JSON intermedio (`RN-11`, `RN-13`), muestra un tablero claro de OKRs/KPIs + semáforo de gates y exporta el bundle `candidate`.
   - Luego, `05_evaluate_models_and_eda.ipynb` (*read-only*, `RN-08`) audita el candidato frente al modelo `production` y versiones históricas $1..N$ desde **Cloudflare R2** sobre el mismo **Conjunto reservado (Holdout)** con *storytelling* comparativo y chequeo de Paradoja de Simpson. Sólo si aprueba todas las compuertas, una persona promueve el bundle mediante `vaaet-registry promote` hacia el tag inmutable `model/prod-vX.Y.Z` y el despliegue lo consume fijando `VAAET_MODEL_REVISION=model/prod-vX.Y.Z`: `model-init` lo materializa y API y worker lo validan al arrancar (rollback: otro tag y reinicio, sin `latest`; `ADR-0041`, `ADR-0044`).

---

## 6. Módulos analíticos diferenciados (`data_engineer` vs. `ml_engineer`)

Respaldados por `postgres-olap`, `contracts/metrics.yml` y `vaaet-persistence[analytics]` ([analytics-architecture.md](analytics-architecture.md)):

- **Vista `data_engineer`**: tablero de salud de pipelines (versión `gold` publicada, frescura real, conteos en **Cuarentena de datos**, conciliación y rollback), cubos ROLAP interactivos (`ROLLUP`/`CUBE` desde *allowlist* certificada) y minería descriptiva/diagnóstica (EDA progresivo, STL+MAD, `Isolation Forest`, Clustering+ARI+PCA y Cadenas de Markov con separación explícita observado vs. estimado).
- **Vista `ml_engineer`**: métricas certificadas del modelo (`model_f1_macro_hitl`, `normal_congested_error_pct`, `model_ece`, `abstention_rate_pct`, `false_incident_per_100h`), monitor de **Deriva de covariables** (PSI/KS por feature), análisis estratificado contra Paradoja de Simpson, progreso de **Memoria proxy decreciente** y registro de **Corte de reentrenamiento**.

---

## 7. Contrato HTTP preliminar (`/api/v1`, errores RFC 9457)

Esta sección es la lista canónica de endpoints, permisos y códigos de error hasta que `T20` exporte `contracts/openapi/vaaet-api-v1.json`; desde entonces manda el OpenAPI. Los ADR justifican las decisiones; si un ADR y esta tabla difieren, se corrige la tabla en el mismo PR.

Cada endpoint exige un **permiso** del catálogo de [roles.md](roles.md) §5, nunca un rol. Los detalles de autenticación, SSE, medios y jobs están en ADR-0049 §6 y [ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §2 y §5.

Los nombres de los campos JSON van en `snake_case`, los mismos de la base, `contracts/metrics.yml` y las 19 `FEATURE_COLS`, sin alias por campo. El cliente TypeScript generado los usa tal cual (`data.traffic_state`) ([ADR-0059](adr/0059-snake-case-json-for-api-v1.md)).

| App de Django | Endpoints base | Permiso |
|---|---|---|
| `accounts` | `GET /api/v1/auth/csrf`, `POST /api/v1/auth/login` · `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{id}`, `POST /api/v1/auth/password`, `POST /api/v1/auth/reauthenticate` · `GET /api/v1/auth/media-check` (`forward_auth` de Caddy; `T20`, ADR-0053 §4) | Público · sesión válida · sesión válida y permiso del recurso pedido |
| `accounts` (Consola `/ops/`) | Admin de Django: cuentas, roles, resets y sesiones | `users:manage` |
| `streams` | `GET /api/v1/sources` · `POST/PATCH /api/v1/sources` (la URL de una fuente RTSP/HLS es de sólo escritura, `kind` es inmutable y cambiar la URL exige reautenticación reciente; la URL visible sólo se devuelve con `sources:manage`, [ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md)), `GET /api/v1/sources/kinds` (tipos habilitados en el entorno; con RTSP/HLS deshabilitado, crear, reemplazar o arrancar esas fuentes da `422 source_kind_disabled`, [ADR-0057](adr/0057-video-sources-enabled-in-the-aws-demo.md) §1), `POST /api/v1/sources/{id}/control` (`start`, `stop` o `archive`; archivar es la baja lógica y no se revierte, [ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §5), `DELETE /api/v1/jobs/{id}/media` y `DELETE /api/v1/sources/{id}/media` (reautenticación; `202`, el worker borra; `409 media_pending_review` sin `?confirm_pending_review=true` si hay ventanas pendientes, `409 job_running` si el job está en curso; [ADR-0058](adr/0058-media-storage-and-retention.md) §5), `POST /api/v1/jobs/analyze-clip` (exige la declaración de derechos; sin ella, `422 rights_attestation_required`, ADR-0057 §2), `GET /api/v1/jobs` (por defecto, los de la persona), `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/{id}/cancel` (sólo `queued`; otro estado, `409`; [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §10); borrar el video de una ventana `Accident` exige además `media:delete_accident` (`403`; el borrado por fuente las omite, [ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §3) | `monitor:view` · `sources:manage` |
| `streams` (SSE) | `GET /api/v1/events?topics=overlay:{source_id},alerts,jobs` (única vista async) | `monitor:view` para `overlay:*` y `alerts`; `sources:manage` para `jobs` |
| `alerts` | `GET /api/v1/alerts/history` · `GET/POST /api/v1/alerts/rules`, `PUT /api/v1/alerts/rules/{id}`, `POST /api/v1/alerts/rules/{id}/test` · `GET /api/v1/alerts/destinations/options` · `GET/POST /api/v1/alerts/destinations`, `PUT /api/v1/alerts/destinations/{id}`, `POST /api/v1/alerts/destinations/{id}/deactivate`, `POST /api/v1/alerts/destinations/{id}/activate`, `POST /api/v1/alerts/destinations/{id}/test` | `monitor:view` · `alerts:configure` (reglas y `options`) · `alert_destinations:manage` (destinos; alta, edición, desactivación y activación con reautenticación reciente) |
| `hitl` | `GET /api/v1/hitl/queue?mode=priority|blind` (presenta una ventana y la aparta 15 min), `POST /api/v1/hitl/validations` (`409 review_window_taken` si la ventana ya tiene validación efectiva o si su última presentación no es de esa persona; la presentación se hace con `ops.claim_review_window()`, atómica); contexto ±2 min por `/media/*`, donde `media-check` exige la última presentación a esa persona ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §4) | `hitl:review` |
| `analytics` | `GET /api/v1/analytics/health`, `POST /api/v1/analytics/query` (*allowlist* `metrics.yml`), `GET /api/v1/analytics/mining/{eda|stl|outliers|clusters|markov}`, `GET /api/v1/analytics/quarantine` · `POST /api/v1/analytics/runs`, `POST /api/v1/analytics/rollback` (sólo encolan en `ops.run_requests`: `202`, o `409` si hay un pedido igual pendiente), `PATCH /api/v1/analytics/quarantine/{id}` | `analytics:read` · `medallion:operate` |
| `ml_ops` | `GET /api/v1/ml/active-revision` · `GET /api/v1/ml/performance`, `GET /api/v1/ml/drift`, `GET/POST /api/v1/ml/retraining-cuts` | `model:view` · `ml:audit` |
| `platform` (no es dominio) | `GET /api/v1/health`, `GET /api/v1/meta/compliance` | Público |
| `platform` (panel de gobernanza) | `GET /api/v1/meta/governance` (`T21`): datos de `/admin/governance`, es decir checklist AGPL, tag publicado, revisión activa y salud, en sólo lectura ([ADR-0053](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) §5) | `governance:view` |
