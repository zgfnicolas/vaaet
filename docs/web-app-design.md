# Diseño de aplicación web y ciclo HITL — `vaaet-app`

Estado: **Especificación aprobada para implementación por fases** (`vaaet-app/` permanece reservado sin código hasta iniciar la fase correspondiente) · Última actualización: 2026-12-04

Este documento especifica el diseño funcional y técnico de la futura aplicación web (`vaaet-app/`), su módulo analítico ROLAP/estadístico y su integración bidireccional con el laboratorio de 4 notebooks (`vaaet-ml/`). Se rige por [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md), [ADR-0022](adr/0022-agpl-public-demo-path.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0037](adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0038](adr/0038-rolap-analytics-schema-on-single-postgresql.md) y el vocabulario canónico de [GLOSSARY.md](../GLOSSARY.md).

---

## 1. Arquitectura lógica e interacción Laboratorio ↔ Web App

```mermaid
flowchart LR
    subgraph WEB["vaaet-app (Docker Compose)"]
        NEXT["Next.js Frontend\n(Monitoreo + Canvas HUD + HITL + ROLAP)"]
        API["FastAPI Backend (/api/v1 + SSE)\nInstala vaaet-core + vaaet-persistence"]
        WORKER["VideoSourcePort\nReplay 24/7 + Worker Clips"]
    end

    subgraph DATA["Persistencia y Artefactos"]
        PG[("PostgreSQL 14+ (vaaet-db-v3)\nvaaet_raw | vaaet_ml | vaaet_feedback\nvaaet_ops | vaaet_analytics")]
        R2[("Cloudflare R2\nDVC vaaet-registry")]
    end

    subgraph LAB["Laboratorio vaaet-ml (VS Code + Colab GPU)"]
        NB1["1. Recolección (semilla / vistas)"]
        NB2["2. Entrenamiento (SEED / HITL)"]
        NB3["3. Inferencia batch laboratorio"]
        NB4["4. Evaluación read-only (1..N)"]
    end

    NEXT <-->|"REST /api/v1 + SSE"| API
    API --> WORKER
    WORKER -->|"vaaet-core (síncrono)"| API
    API <-->|"roles de mínimo privilegio"| PG
    R2 -. "bundle v3 validado\n(manifest-first)" .-> API

    PG -->|"DOUBLE PRECISION -> float64\n(effective_human_labels)"| NB2
    NB2 -->|"vaaet-registry push\n(tag Git inmutable)"| R2
    R2 -. "descarga read-only\n(production + históricos)" .-> NB4
    PG -. "lectura read-only" .-> NB4
```

**Reglas de frontera inviolables**:
- Next.js consume **únicamente** `/api/v1/...` y `/api/v1/stream/...` (SSE). Nunca accede a PostgreSQL, DVC, R2, Drive ni módulos Python.
- FastAPI importa únicamente `vaaet` (`vaaet-core`) y `vaaet_persistence`, nunca `vaaet_ml`.
- El laboratorio y la Web App se desacoplan completamente a través de dos contratos inmutables: **PostgreSQL (`vaaet-db-v3`)** y **bundles v3 firmados en DVC/R2**.

---

## 2. Perfiles de acceso (RBAC) y autenticación

Autenticación liviana propia sobre PostgreSQL (`Argon2` + JWT/sesión firmada, sin proveedores externos):

| Perfil web | Capacidades permitidas | Rol PostgreSQL delegado por FastAPI |
|---|---|---|
| `operator` | Ver **Stream de monitoreo**, alternar **Superposición visual (HUD)** en `<canvas>`, consultar centro de alertas y configurar avisos propios | Rol de lectura operacional + escritura acotada de preferencias de alerta |
| `hitl_reviewer` | Todo lo de `operator` + operar **Bandeja HITL** (**Triage prioritario** y **Muestreo ciego**) registrando **Etiquetas validadas** con pseudónimo `reviewer_id` | `vaaet_reviewer_role` (`append-only` en `human_validations` + comprobante `RN-10`) |
| `data_ai_engineer` | Acceso al módulo de Estadística, ELT/ROLAP, minería clásica, panel de **Deriva de covariables** y registro de **Corte de reentrenamiento** | Rol de lectura sobre `vaaet_analytics`, `vaaet_ml`, `vaaet_raw` y `effective_human_labels` |
| `admin` | Gestión de usuarios, carga/activación de bundle v3 validado, refresco manual ELT y apagado seguro | Rol administrativo acotado de aplicación (DDL siempre fuera de la app vía Alembic) |

---

## 3. Módulo de monitoreo en vivo y `VideoSourcePort`

1. **Desacoplamiento de video y HUD**:
   - `vaaet-core` mantiene el pipeline síncrono (`RN-03`) y agrega exportación opcional de trazas por cuadro (`FrameOverlay`: `frame_idx`, `timestamp_ms`, bounding boxes, `track_id`, clase vehicular y velocidad estimada) sin quemar píxeles.
   - El video se sirve en **H.264 limpio** (reproducible nativamente en `<video>` HTML5).
   - FastAPI emite por **SSE** los eventos de cuadro y los cierres de **Ventana operativa** (cada 60 s con **Estado de circulación** `0..2`, confianza y bandera `accident_rule_triggered`).
   - Next.js renderiza las cajas y el panel de estado en un `<canvas>` superpuesto: el botón **Mostrar / Ocultar Superposición visual (HUD)** actúa en el navegador con latencia cero y sin recargar el video.
2. **Dos modos detrás de `VideoSourcePort` (`ADR-0037`)**:
   - **Canal Replay 24/7 determinista** *(predeterminado en Demo AWS)*: reproduce en bucle clips aprobados/redaccionados sincronizados con sus `FrameOverlay` y estados pre-calculados, garantizando 30 FPS estables y cero bloqueos externos.
   - **Worker asíncrono bajo demanda**: recibe clips cortos autorizados (máx. 1–2 min en demo según [runbook AWS](operations/aws-temporary-demo-runbook.md)) o segmentos cerrados RTSP/HLS de 60 s en entorno local autorizado, ejecuta `vaaet-core` y persiste telemetría + predicciones con comprobante transaccional (`RN-13`).

---

## 4. Centro de alertas configurables

- **Reglas configurables en `JSONB`**: cada regla define condición (p. ej. **Candidato de incidente**, `Congested` sostenido $\ge K$ minutos, caída de calidad cinemática o **Deriva de covariables** `PSI > 0,20`), severidad y **ventana anti-spam (*cooldown*)** (p. ej. 15 minutos por condición).
- **Canales de entrega**:
  1. Notificación en tiempo real en la interfaz web mediante **SSE** + historial persistido.
  2. **Webhook saliente opcional** (Telegram, Discord, Slack o correo SMTP) con carga útil redactada (sin URLs firmadas, secretos ni imágenes de video).

---

## 5. Ciclo HITL completo (sin sesgo de confirmación)

El flujo garantiza que ninguna salida automática se convierta en *ground truth* (`RN-09`) y resuelve la tensión entre alerta operativa y anotación ciega ([protocolo de anotación](ml/human-annotation-protocol.md)):

1. **Ingreso a dos colas**:
   - **Triage prioritario**: encola automáticamente toda **Ventana operativa** con `accident_rule_triggered = true`, `decision_abstained = true`, `confidence < umbral` configurable (p. ej. `0,70`) o transición abrupta.
   - **Muestreo ciego (5–10 %)**: encola aleatoriamente ventanas rutinarias de alta confianza para medir falsos negativos silenciosos y nutrir el holdout humano.
2. **Interfaz de revisión en Next.js (`hitl_reviewer`)**:
   - Presenta el recorte de video con contexto temporal obligatorio (`t - 2 min` a `t + 2 min`) y la telemetría objetiva del minuto.
   - Muestra únicamente el motivo neutro (*«Revisión prioritaria»* o *«Muestreo de auditoría»*) y **oculta la clase y probabilidades del MLP hasta que el revisor envía su decisión**.
   - El revisor selecciona una **Etiqueta validada** (`0: Normal`, `1: Reduced`, `2: Congested` o `3: Accidente confirmado`). Si elige `3`, la interfaz y el backend exigen `notes` no vacía y confirmación explícita de contexto (`incident_context_reviewed = true`, `RN-05`).
   - Tras persistir *append-only* en `vaaet_feedback.human_validations` junto con `persistence_receipts` (`RN-10`), la UI revela la predicción original del MLP para feedback visual inmediato sin alterar el voto ya guardado.
3. **Empalme hacia el reentrenamiento (manual y controlado)**:
   - No existe reentrenamiento automático por cron.
   - Cuando el panel de fiabilidad detecta **Deriva de covariables** (`PSI > 0,20`, caída en Kappa de Cohen o aumento de abstenciones) o suficiente volumen nuevo de **Etiquetas validadas**, `data_ai_engineer` registra un **Corte de reentrenamiento**.
   - Desde **VS Code + extensión Google Colab**, ejecuta `train_traffic_state_classifier.ipynb` en modo `HITL_RETRAINING` leyendo exclusivamente `vaaet_feedback.effective_human_labels` con auditoría verificada (`RN-09`, `RN-10`) y preservando `float64` hasta `StandardScaler` y Keras (nunca JSON).
   - Luego ejecuta `evaluate_models_and_eda.ipynb` (*read-only*, `RN-08`) comparando el candidato contra el modelo `production` vigente y revisiones históricas recuperadas de **Cloudflare R2** sobre el mismo `vaaet-human-holdout-v2` congelado. Sólo si supera todos los gates de [model-card.md](ml/model-card.md), una persona promueve y etiqueta el bundle con `vaaet-registry` (`git tag model/mlp-vX.Y`).

---

## 6. Módulo de Estadística, ELT, ROLAP y Minería de Datos Clásica

Diseñado para perfiles analíticos (`data_ai_engineer`) sobre una única instancia PostgreSQL (`ADR-0038`):

### 6.1 Pipeline ELT y esquema estrella (`vaaet_analytics`)
- **Extract & Load**: las corridas normales ya persisten `vaaet_raw.traffic_data`, `vaaet_ml.telemetry_features`, `vaaet_ml.traffic_predictions` y `vaaet_feedback.human_validations`.
- **Transform (intra-PostgreSQL)**: refresco controlado de vistas y vistas materializadas dimensionales en `vaaet_analytics`:
  - `fact_traffic_minute`: métricas cinemáticas `float64`, conteos vehiculares, estado automático, certeza, abstención y **Etiqueta validada** efectiva (si existe).
  - `dim_time`: fecha, hora local (`America/Argentina/Buenos_Aires`), día de semana, franja operativa y bandera laboral/fin de semana.
  - `dim_view_segment`: `clip_id`, `continuity_id` y calidad de medición.
  - `dim_model_bundle`: `model_version`, `model_revision` y etapa de ciclo de vida.
- **ROLAP nativo**: consultas parametrizadas con `GROUP BY ROLLUP / CUBE` y funciones de ventana para *drill-down*, *roll-up* y *slice & dice* en el tablero web.

### 6.2 Cuatro bloques de estadística y minería clásica (Python `float64`)
1. **Patrones temporales y anomalías (STL + IQR)**: descomposición estacional por hora y día de semana con bandas intercuartílicas para detectar congestiones atípicas y degradación de velocidad.
2. **Descubrimiento de regímenes viales (`K-Means` / `GMM` + PCA 2D)**: agrupamiento no supervisado sobre features continuas para contrastar regímenes empíricos del puente contra las 3 clases del MLP.
3. **Dinámica de estados (Cadenas de Markov empíricas)**: matriz de transición `Normal ⇄ Reduced ⇄ Congested` y distribución empírica de duración de episodios de congestión.
4. **Fiabilidad y deriva del modelo**: **PSI** y test **Kolmogorov–Smirnov (KS)** por feature, **ECE** (*Expected Calibration Error*), tasa de abstención y **Kappa de Cohen + F1 por clase** frente a **Etiquetas validadas**.

---

## 7. Contrato HTTP preliminar (`/api/v1`)

| Grupo | Endpoints base | Propósito |
|---|---|---|
| **Auth** | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Sesión y perfil RBAC |
| **Monitoreo** | `GET /api/v1/streams`, `POST /api/v1/streams/{id}/control`, `GET /api/v1/streams/{id}/events` (SSE), `POST /api/v1/jobs/analyze-clip` | Control del canal Replay, stream de HUD/estados SSE y worker de clips cortos |
| **Alertas** | `GET/PUT /api/v1/alerts/rules`, `GET /api/v1/alerts/history` | Configuración `JSONB` con *cooldown* e historial |
| **HITL** | `GET /api/v1/hitl/queue?mode=priority|blind`, `POST /api/v1/hitl/validations` | Bandeja ciega hasta envío y escritura *append-only* con comprobante |
| **Analítica** | `GET /api/v1/analytics/rolap`, `GET /api/v1/analytics/mining/{stl|clusters|markov|drift}`, `POST /api/v1/analytics/retraining-cuts` | Cubos ROLAP, 4 bloques estadísticos y registro de **Corte de reentrenamiento** |
| **Gobernanza** | `GET /api/v1/health`, `GET /api/v1/meta/compliance` | Salud de BD/bundle vigente, tag público, licencia `AGPL-3.0-only` y atribución Ultralytics |
