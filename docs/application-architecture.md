# Arquitectura de aplicación web y ciclo HITL — `vaaet-app`

Estado: **Especificación aprobada para implementación por fases** (`vaaet-app/` permanece reservado sin código hasta iniciar la fase correspondiente) · Última actualización: 2026-12-06

Este documento especifica la arquitectura funcional y técnica de la futura aplicación web (`vaaet-app/`), su integración con el almacén analítico Medallón ([analytics-architecture.md](analytics-architecture.md)), el sistema de diseño UX/UI ([design.md](design.md)) y su puente bidireccional con el laboratorio de 5 notebooks (`vaaet-ml/`). Se rige por [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md), [ADR-0022](adr/0022-agpl-public-demo-path.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0037](adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0039](adr/0039-isolated-postgres-olap-medallion-atomic-publication.md), [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0041](adr/0041-direct-postgres-ingestion-and-s3-model-registry.md), [ADR-0044](adr/0044-internal-layered-modular-architecture.md) y [GLOSSARY.md](../GLOSSARY.md). La estructura interna de `vaaet-app/api` y `vaaet-app/web` (capas, worker, SSE, sesión, OpenAPI, Compose) se decide en ADR-0044 y no se repite acá.

---

## 1. Arquitectura lógica: Next.js Frontend + Backend único FastAPI ↔ Laboratorio

```mermaid
flowchart LR
    subgraph WEB["vaaet-app (Docker Compose)"]
        NEXT["Next.js Frontend / BFF liviano\n(UI, ECharts, Canvas HUD, HITL, Tableros)"]
        API["FastAPI Backend Único (/api/v1 + SSE, RFC 9457)\nDominios: auth | streams | hitl | alerts | analytics | ml_ops\nInstala vaaet-core + vaaet-persistence[analytics]"]
        SRC["VideoSourcePort\n1. Replay 24/7 | 2. Carga clips | 3. RTSP/HLS"]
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

    NEXT <-->|"REST /api/v1 + SSE"| API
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
- **Next.js es sólo Frontend / BFF liviano de UI** (`ADR-0040`): maneja SSR, enrutado, gráficos ECharts, `<canvas>` HUD y cookies HTTP-only; nunca contiene lógica de negocio SQL ni accede a PostgreSQL, DVC, R2, Drive ni módulos Python.
- **Todo el backend vive en un único servicio modular FastAPI**: instala únicamente `vaaet-core` y `vaaet-persistence[analytics]` (nunca `vaaet-ml`), valida todo bundle v3 *manifest-first* (`RN-06`) y estandariza errores en **RFC 9457**.

---

## 2. Perfiles de acceso granulares (RBAC de 6 roles)

Autenticación propia en FastAPI sobre `postgres-oltp` con un **modelo híbrido** ([ADR-0048](adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md)); vencimientos, claims y valores viven sólo en el ADR:

- Contraseñas con `Argon2id` y bloqueo temporal por fallos.
- La API emite y firma un **access JWT corto con EdDSA** y publica sus claves públicas en `/.well-known/jwks.json`, ruta que Caddy y los `rewrites` envían a la API y que el middleware de Next excluye. La clave privada vive fuera de Git y de la base, y sólo la identidad administrativa registra o rota claves.
- Un **refresh opaco con estado** (familias en `postgres-oltp`) se rota en cada uso; reutilizar uno ya rotado revoca la familia.
- Ambos viajan en cookies `HttpOnly`, `Secure` y `SameSite=Strict` emitidas por la API; el refresh sólo se envía a `/api/v1/auth/refresh`. Las requests mutantes autenticadas por cookie exigen `Origin` del mismo origen; un cliente que no es navegador usa `Authorization: Bearer`.
- Revocación inmediata en requests mutantes, rutas críticas y heartbeats SSE; las demás lecturas confían en la firma hasta que el access vence.
- Los endpoints exigen **permisos** (`require(Permission.X)`), no roles ([ADR-0046](adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3).
- Next.js nunca ve ni guarda tokens y obtiene rol y permisos de `GET /api/v1/auth/me`.

**La matriz de permisos y el catálogo vigentes viven sólo en [roles.md](roles.md)**; esta tabla resume módulos:

| Perfil web | Responsabilidad principal | Módulos habilitados |
|---|---|---|
| `super_admin` | Gobierno global del sistema | Gestión de cuentas/roles, Gestor de Fuentes de Video, políticas de retención/seguridad, rollback OLAP y apagado seguro de demo |
| `admin` | Operación diaria de plataforma | Reglas globales de alertas, Gestor de Fuentes de Video, visualización de la revisión activa del modelo y supervisión operativa |
| `operator` | Monitoreo en vivo del tránsito | **Stream de monitoreo**, control instantáneo de **Superposición visual (HUD)** en `<canvas>` y centro de alertas operativas |
| `hitl_reviewer` | Supervisión humana del modelo | Todo lo de `operator` + **Bandeja HITL** (**Triage prioritario** y **Muestreo ciego**), emitiendo **Etiquetas validadas** y **Accidente confirmado** |
| `data_engineer` | Ingeniería de datos, DWH y BI | Salud de pipelines Medallón (frescura, cuarentena, conciliación, rollback), cubos ROLAP y minería descriptiva/diagnóstica del tránsito |
| `ml_engineer` | Rendimiento y ciclo de vida ML | Métricas de rendimiento/calibración del modelo (ECE, Kappa, F1, matrices), **Deriva de covariables** (PSI/KS), comparación histórica, registro de **Corte de reentrenamiento** y visualización de la revisión activa del modelo |

---

## 3. Gestor de Fuentes de Video (`VideoSourcePort`) y `<canvas>` HUD

1. **Desacoplamiento de video y HUD**:
   - `vaaet-core` mantiene su pipeline síncrono (`RN-03`) y agrega exportación opcional de trazas por cuadro (`FrameOverlay`: `frame_idx`, `timestamp_ms`, bounding boxes, `track_id`, clase vehicular y velocidad estimada) sin quemar píxeles.
   - El video se sirve en **H.264 limpio** para `<video>` HTML5.
   - FastAPI emite por **SSE** los `FrameOverlay` y cierres de **Ventana operativa** (cada 60 s con **Estado de circulación** `0..2`, confianza y `accident_rule_triggered`). Next.js dibuja la **Superposición visual (HUD)** sobre `<canvas>` con encendido/apagado de latencia cero.
2. **Interfaz general con 3 conectores intercambiables (`super_admin` / `admin`)**:
   - **Conector 1 — Replay de Clips Autorizados** *(predeterminado en Demo AWS)*: bucle continuo determinista a 30 FPS con trazas pre-calculadas por `vaaet-core`.
   - **Conector 2 — Carga manual de Clips (`.mp4` / H.264 acotados)**: procesamiento bajo demanda en el worker de jobs (cola `vaaet_ops.analysis_jobs`, concurrencia 1; clips ≤ 200 MB y ≤ 120 s, ADR-0044) con salida persistida y comprobante transaccional (`RN-13`).
   - **Conector 3 — Conexión RTSP / HLS autenticada**: ingesta segmentada en ventanas cerradas de 60 s, cada una procesada como job por el worker, con reconexión exponencial y rotación automática de `continuity_id` ante cortes > 90 s (`RN-02`) para cámaras autorizadas. Queda prohibido el scraping de YouTube en la nube (`ADR-0037`).

---

## 4. Centro de alertas configurables

- **Reglas configurables en `JSONB`**: cada regla define condición (p. ej. **Candidato de incidente**, `Congested` sostenido $\ge K$ min, frescura `gold` > 60 min o **Deriva de covariables** `PSI > 0,20`), severidad y **ventana anti-spam (*cooldown*)**.
- **Entrega**: centro de notificaciones en vivo por **SSE** + **Webhook saliente opcional** (Telegram, Discord, Slack o SMTP) con carga útil redactada sin URLs firmadas, secretos ni imágenes de video.

---

## 5. Ciclo HITL sin sesgo y puente hacia los 5 Notebooks

1. **Feedback humano centralizado en la Web App (`hitl_reviewer`)**:
   - **Triage prioritario**: encola toda **Ventana operativa** con `accident_rule_triggered = true`, abstención (`decision_abstained`) o `confidence < VAAET_HITL_TRIAGE_CONFIDENCE` (0,60 por defecto). Presenta video con contexto `±2 min` y telemetría objetiva bajo el rótulo neutro *«Revisión prioritaria»*, **ocultando la clase y probabilidades del MLP hasta que el revisor envía su Etiqueta validada**.
   - **Muestreo ciego (`VAAET_HITL_BLIND_RATE`, 10 % por defecto; rango válido 5–10 %)**: encola ventanas rutinarias de alta certeza para auditar errores silenciosos y nutrir el **Conjunto reservado (Holdout)**.
   - Para marcar `3: Accidente confirmado`, la UI y el backend exigen `notes` no vacía y confirmación de contexto temporal (`RN-05`). La escritura es *append-only* en `vaaet_feedback.human_validations` con comprobante transaccional (`RN-10`).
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

| Dominio FastAPI | Endpoints base | Roles mínimos |
|---|---|---|
| `auth` | `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `CRUD /api/v1/users` | Público / `super_admin` |
| `streams` | `GET/POST/PATCH /api/v1/sources`, `POST /api/v1/sources/{id}/control`, `GET /api/v1/sources/{id}/events` (SSE), `POST /api/v1/jobs/analyze-clip` | `operator` (lectura) / `super_admin`, `admin` (gestión) |
| `alerts` | `GET/PUT /api/v1/alerts/rules`, `GET /api/v1/alerts/history` | `operator` / `admin` |
| `hitl` | `GET /api/v1/hitl/queue?mode=priority|blind`, `POST /api/v1/hitl/validations` | `hitl_reviewer` |
| `analytics` | `GET /api/v1/analytics/health`, `POST /api/v1/analytics/query` (*allowlist* `metrics.yml`), `GET /api/v1/analytics/mining/{eda|stl|outliers|clusters|markov}`, `POST /api/v1/analytics/runs`, `POST /api/v1/analytics/rollback` (encolan en `ops.run_requests`; los ejecuta `olap-runner`) | Lectura: `data_engineer`, `ml_engineer`, `super_admin` · corridas/rollback: `data_engineer`, `super_admin` |
| `ml_ops` | `GET /api/v1/ml/performance`, `GET /api/v1/ml/drift`, `GET/POST /api/v1/ml/retraining-cuts`, `GET /api/v1/ml/active-revision` | `ml_engineer`; revisión activa (sólo lectura): `ml_engineer`, `admin`, `super_admin` |
| `platform` (en `core`, no es dominio) | `GET /health`, `GET /api/v1/meta/compliance` | Público |
