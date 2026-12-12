# Plan: almacenamiento y retención de medios, y entornos

Estado: **Aprobado; fases 1 a 4 completadas; correcciones de revisión (Q115–Q118) aplicadas, issues republicados** · Fecha: 2026-12-12

Ningún documento fija qué guarda el worker en el volumen de medios ni cuánto tiempo. Además, `docs/stack.md` dice «exactamente dos entornos» y menciona el perfil de producción aparte, lo que puede confundir. Este plan fija la retención en un ADR nuevo (ADR-0058) y aclara los entornos. Se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q110 | De un clip subido se guarda una sola copia reproducible (MP4 `faststart`, sin recodificar si ya es H.264 compatible) más su JSONL; el upload temporal se borra |
| Q111 | El video y el JSONL se conservan `VAAET_MEDIA_RETENTION_DAYS` (7); los que tienen ventanas pendientes en la Bandeja HITL, hasta validarse o hasta `VAAET_MEDIA_HITL_MAX_DAYS` (30). La telemetría en PostgreSQL se conserva siempre. `admin` puede borrar a mano antes. La limpieza la hace el worker en su Ciclo de vigilancia |
| Q112 | De RTSP/HLS se guarda un buffer móvil de 10 min por fuente y los segmentos de las ventanas que elige la Bandeja HITL con su ±2 min; el resto se descarta |
| Q113 | Entornos: dos (`dev` vigente y `demo` planificado) y uno sólo documentado (`prod-gpu`, ADR-0042), sin implementación hasta tener licencia Enterprise y hardware de validación |
| Q114 | Derivadas de Q111 (precisadas por Q115–Q118): borrado manual con `DELETE /api/v1/jobs/{id}/media` (reautenticación, `409 media_pending_review` si hay ventanas pendientes sin confirmar); `analysis_jobs` suma `media_deleted_at` y `media_deleted_reason`; la Bandeja excluye ventanas sin medios sin tocar `hitl_sample` |
| Q115 | Revisión: el worker reserva al cerrar cada ventana las que cumplen el triage o salen sorteadas para el ciego (`vaaet_ops.review_holds`, precisa ADR-0052 §1); para RTSP/HLS copia sus segmentos con contexto después de procesar los 2 min siguientes; la API sigue escribiendo `hitl_sample` y elige sólo entre reservadas con medios; contexto parcial indicado |
| Q116 | Revisión: el video de una ventana validada como `Accident` se conserva mientras exista la validación (sólo borrado manual o teardown) |
| Q117 | Revisión: la API marca el borrado (`DELETE /api/v1/jobs/{id}/media` y `/sources/{id}/media`, `202`, `?confirm_pending_review=true`, `409 job_running`) y el worker borra; la expulsión del buffer ocurre por segmento (`buffer_evicted`) |
| Q118 | Revisión: ventana pendiente = reservada sin Etiqueta validada; al vencer cuenta como sin respuesta en la auditoría ciega y no en `hitl_backlog` |

## Fase 1 — ADR

- [x] ADR-0058 «Almacenamiento y retención de medios» (Q110–Q112, Q114).
- [x] Fila en `docs/adr/README.md`.

## Fase 2 — Documentos

- [x] `docs/stack.md`: dos entornos y `prod-gpu` sólo documentado (Q113).
- [x] `docs/application-architecture.md` §3 y §7; `docs/data-model.md` (`analysis_jobs`); `docs/design.md` (borrar medios, «Video no disponible»); `docs/testing.md`; `docs/roles.md` (`sources:manage` incluye borrar medios).
- [x] Runbook AWS, `GLOSSARY.md` (**Buffer móvil**, **Evidencia vencida**), `docs/index.md` y `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `docker-production-containers` (volumen `media`), `api-engineering-python-ts`, `observability-reliability-python-ts` y `ux-laws-react`.

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] `T12` (columnas), `T22` (Bandeja sin medios), `T24` (borrado manual), `T26` (buffer y segmentos), `T25` (reempaquetado, borrado del temporal y limpieza), `T33` (UI), `T39` (volumen y variables) y `SPEC-07`.

Al terminar cada fase me detengo para que la revises.
