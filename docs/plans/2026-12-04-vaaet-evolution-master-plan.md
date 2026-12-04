# Plan maestro de evolución — VAAET (Laboratorio + ROLAP + `vaaet-app`)

- Fecha: 2026-12-04
- Estado: Activo (ejecutar **una fase por vez** con revisión humana al cierre de cada fase)
- Referencias normativas: [roadmap.md](../roadmap.md), [stack.md](../stack.md), [web-app-design.md](../web-app-design.md), [ADR-0037](../adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0038](../adr/0038-rolap-analytics-schema-on-single-postgresql.md), [GLOSSARY.md](../../GLOSSARY.md)

---

## Regla de ejecución

Cada fase se ejecuta en su propia rama/PR, preserva intactas las reglas `RN-01`..`RN-14` y exige validación completa (`ruff`, `pyright`, `pytest`, `compileall`, auditoría de notebooks y `git diff --check`) antes de avanzar a la fase siguiente.

---

## Fase 0 — Laboratorio VS Code + Colab, higiene de notebooks y DVC en Cloudflare R2

**Alcance**:
- Desacoplar `drive.mount()` y `google.colab.files.upload()` en `vaaet-ml` mediante un adaptador portable de rutas/variables que funcione de forma idéntica en **VS Code (`Google.colab`)** y Colab Web.
- Adelgazar `train_traffic_state_classifier.ipynb` (~15–20 celdas declarativas moviendo lógica a `vaaet_ml`), corregir la numeración de secciones en `analyze_traffic_video.ipynb` y `train_traffic_state_classifier.ipynb`, y agregar panel visual de OKRs/KPIs + semáforo de gates ([model-card.md](../ml/model-card.md)).
- Extender `evaluate_models_and_eda.ipynb` (*read-only*, `RN-08`) para comparar un candidato contra el modelo `production` vigente y revisiones históricas $1..N$ desde `vaaet-registry` (Cloudflare R2) sobre el mismo `vaaet-human-holdout-v2`.

**Criterio de cierre**: notebooks auditadas en verde (`F821` + `audit_notebooks.py`), `vaaet-registry doctor` sobre R2 verificado manualmente y tests de `vaaet-ml` en verde.

---

## Fase 1 — Extensión síncrona `FrameOverlay` (`vaaet-core`) y esquema `vaaet_analytics` (`vaaet-persistence`)

**Alcance**:
- Agregar exportación síncrona opcional de trazas por cuadro (`FrameOverlay`) en `vaaet-core/src/vaaet/vision/` sin hilos, colas ni cambios sobre `RN-01`..`RN-04`.
- Diseñar y aprobar la migración Alembic (`0007+`, fuera de notebooks, `RN-12`) para crear el esquema **`vaaet_analytics`** (`fact_traffic_minute`, `dim_time`, `dim_view_segment`, `dim_model_bundle`), función/procedimiento controlado de refresco ELT y roles PostgreSQL de lectura/aplicación (`provision-roles.sql`).
- Implementar en Python tipado (`float64`) los 4 bloques de estadística y minería clásica (`STL/IQR`, `K-Means/GMM + PCA`, `Cadenas de Markov` y `PSI/KS + ECE + Kappa`).

**Criterio de cierre**: tests unitarios e integración contra PostgreSQL 17 en verde, sin dependencias web en `vaaet-core` ni `vaaet-persistence`.

---

## Fase 2 — Backend `vaaet-app/api` (FastAPI `/api/v1` + SSE + RBAC + HITL)

**Alcance**:
- Habilitar `vaaet-app/api` instalando únicamente `vaaet-core` y `vaaet-persistence` (nunca `vaaet-ml`).
- Implementar autenticación RBAC (`Argon2` + JWT/sesión) para los 4 perfiles (`operator`, `hitl_reviewer`, `data_ai_engineer`, `admin`).
- Implementar `VideoSourcePort` (**Canal Replay 24/7 determinista** + **Worker asíncrono** para clips cortos 1–2 min), transmisión SSE de `FrameOverlay`/estados, motor de alertas en `JSONB` con *cooldown* + Webhook opcional, Bandeja HITL (**Triage prioritario** ciego hasta envío + **Muestreo ciego** 5–10 %) y endpoints ROLAP/estadísticos.
- Crear `docker-compose.yml` unificado para entorno `dev` (PostgreSQL 17 + FastAPI + Next.js).

**Criterio de cierre**: contrato OpenAPI `/api/v1` verificado, pruebas de integración API + PostgreSQL 17 en verde y validación *manifest-first* (`RN-06`) probada.

---

## Fase 3 — Frontend `vaaet-app/web` (Next.js + Canvas HUD + HITL + Tablero ROLAP)

**Alcance**:
- Reproductor H.264 limpio con **Superposición visual (HUD)** en `<canvas>` sincronizada por SSE y toggle instantáneo.
- Centro de alertas en vivo + pantalla de configuración de reglas y webhooks.
- **Bandeja HITL** con contexto temporal `±2 min`, ocultamiento del juicio del modelo hasta confirmar **Etiqueta validada** y exigencia de nota + contexto para **Accidente confirmado** (`RN-05`).
- Tablero analítico ROLAP (`ROLLUP/CUBE`), gráficos de los 4 bloques estadísticos clásicos, monitor de **Deriva de covariables** y botón de **Corte de reentrenamiento**.
- Aviso legal visible con enlace al tag público, licencia `AGPL-3.0-only` y atribución a Ultralytics.

**Criterio de cierre**: flujo completo verificado en entorno `dev` Docker Compose para los 4 perfiles RBAC.

---

## Fase 4 — Demo temporal en AWS (máx. 7 días, vía `AGPL-3.0-only`)

**Alcance**:
- Completar todas las filas del [checklist AGPL](../governance/agpl-demo-release-checklist.md) sin estados `Pendiente` y cero material privado SISE.
- Desplegar `docker-compose.yml` en una instancia AWS dimensionada con créditos Free Tier siguiendo [aws-temporary-demo-runbook.md](../operations/aws-temporary-demo-runbook.md) (alertas de facturación y apagado fuera de horario).
- Ejecutar el cierre y destrucción de recursos al finalizar la semana registrando evidencia de limpieza.

**Criterio de cierre**: checklist de cierre del runbook AWS completo y facturación verificada en cero recursos activos.
