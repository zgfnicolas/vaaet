# Plan: cuarta auditoría de coherencia

Estado: **Completado** (fases 1 a 4; issues publicados el 2026-12-12) · Fecha: 2026-12-12

Tres auditorías de sólo lectura sobre `develop` en `ffc67e4` (documentación, diseño con escenarios de borde y los 76 issues abiertos) no encontraron violaciones de las reglas inviolables. Encontraron catorce huecos de diseño en ADR-0054 a ADR-0060 y una serie de restos mecánicos. El usuario aceptó las 15 recomendaciones (Q1–Q15 de esta ronda, numeradas aquí Q135–Q149). Se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q135 | Tabla append-only `vaaet_ops.hold_media` con el estado de los medios por reserva; el buffer no expulsa segmentos con copia pendiente y el worker reanuda las copias al arrancar (ADR-0061 §1) |
| Q136 | «Pendiente» = sin validar, no vencida y con medios, igual en Bandeja, `hitl_backlog` y auditoría; sin medios cuenta como sin respuesta (ADR-0061 §2) |
| Q137 | Permiso `media:delete_accident` sólo para `super_admin`; `Accident` sobre la etiqueta efectiva; el borrado por fuente omite esas ventanas; un `Accident` corregido vuelve a la retención normal (ADR-0061 §3) |
| Q138 | La carpeta de un clip vive lo que la más larga de sus retenciones; `hitl_expired` sólo si vencieron todas sus ventanas (ADR-0061 §2) |
| Q139 | Presentación con plazo de 15 min; `hitl_sample` admite varias presentaciones; `409` si ya hay validación efectiva; se acepta validar una ventana vencida durante la revisión si hay medios (ADR-0061 §4) |
| Q140 | `vaaet_app.watch_state`, formato de `dedup_key`, purga transaccional, limpieza idempotente y tope de 24 h hacia atrás (ADR-0061 §5) |
| Q141 | Las alertas del Replay no se persisten: SSE con marca «demostración», sin destinos (ADR-0061 §6) |
| Q142 | Cooldown por regla y fuente (por regla en tipos globales); `hitl_backlog` con ≥ 20 pendientes y la más antigua > 24 h (ADR-0061 §5) |
| Q143 | Regla `job_failed` sembrada, única y sin destino; cuenta clips tras 3 intentos y segmentos fallidos; `expired` sólo como métrica (ADR-0061 §7) |
| Q144 | Huérfanos (heartbeat > 2 min) reencolados al arrancar sin consumir intento; telemetría idempotente; 15 min de gracia; retención por reloj (ADR-0061 §8) |
| Q145 | Detener o archivar termina el job en curso y descarta el segmento parcial; reemplazar la URL siempre rota; reservas de fuentes archivadas siguen hasta vencer; `Accident` con contexto parcial, con aviso (ADR-0061 §9) |
| Q146 | `GET /api/v1/jobs` y `POST /api/v1/jobs/{id}/cancel`; `media-check` sobre `hitl/` exige la última presentación a esa persona (ADR-0061 §4 y §10) |
| Q147 | `media_deletions` con fila de pedido (API) y de resultado (worker); purga sólo desde el worker, verificada por prueba (ADR-0061 §11) |
| Q148 | `T24` agrega `caddy` de desarrollo; `T39` la imagen con la SPA, el TLS y la prueba de `Range` (ADR-0061 §12) |
| Q149 | Restos mecánicos en documentos, issues y dependencias nativas de GitHub (fases 2 y 4) |

## Fase 1 — ADR

- [x] ADR-0061 (Q135–Q148).
- [x] Fila y notas de precisión en `docs/adr/README.md`.

## Fase 2 — Documentos

- [x] `business-rules.md`: `RN-02` (reemplazo de URL con la fuente detenida), `RN-16` (`Accident` corregido, reserva sin medios) y `T20` en `RN-17`.
- [x] `roles.md`: permiso `media:delete_accident` en §5; privilegios de `hold_media` y `watch_state`; «CRUD» de `vaaet_app_runtime_role` sin `DELETE` sobre `alert_events`.
- [x] `data-model.md`: `hold_media`, `watch_state`, `hitl_sample` sin único por ventana, `media_deletions` con pedido y resultado, `archive` en `secret_changes`, regla `job_failed` sembrada.
- [x] `application-architecture.md`: endpoints de jobs, `409` de validación, `403` de borrado con `Accident`, `media-check` sobre `hitl/`, alertas del Replay, cooldown y `dedup_key`.
- [x] `stack.md` (`VAAET_MODEL_REVISION` en `api` y `T21`), `roadmap.md` (Caddy, motor de alertas), `third-party-licenses.md` (Caddy), `testing.md` (pruebas nuevas y tickets corregidos), `design.md`, `GLOSSARY.md`, `CHANGELOG.md`, `docs/index.md`.

## Fase 3 — Skills

- [x] Skills de API, Django, PostgreSQL, Docker, observabilidad, UX y auth afectadas por ADR-0061.

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] Decisiones de ADR-0061 en `T12`, `T20`, `T22`, `T23`, `T24`, `T25`, `T26`, `T33`, `T34`, `T39` y las specs padre.
- [x] Contradicciones: #69 (`SELECT` del revisor, `DELETE`, `archive`), #80 (`pending`), #81 y #82 (Replay), #97 (`VAAET_ENABLE_RTSP_HLS`), #56 y #97 (Caddy), #82 (estados).
- [x] Variables sin ticket que las nombre, #55 con `T57`, títulos de #79, #81, #95 y #97.
- [x] Dependencias nativas: `T25` ← `T43`, `T31` ← `T21`, `T17` ← `T12`.

Revisión previa al PR (2026-12-12): los revisores de sólo lectura pidieron precisiones que caben en las decisiones aprobadas y se aplicaron en ADR-0061 y los documentos:
- presentación atómica con `ops.claim_review_window()`;
- `ops.current_presentation()` para validar y para `media-check`;
- `409 review_window_taken`;
- el `Accident` se lee con `ops.review_hold_status()`, sin abrir `vaaet_feedback`;
- `accident_confirmed` sin recorte de 24 h;
- la gracia no avanza `watch_state`;
- «sin respuesta» sólo para reservas sin validar;
- motivo de borrado de la carpeta de un clip y borrado manual de las copias `hitl/`;
- trigger que impide borrar la regla `job_failed`;
- `media_deletions` sin FK;
- `RN-05` con contexto parcial (nota y contexto faltante declarado);
- reencolado en cada ciclo.

Nota de ejecución: `VAAET_CONTRACTS_DIR` pasa de `T21` a `T27` en `docs/stack.md`, que es quien lee `contracts/metrics.yml`.
