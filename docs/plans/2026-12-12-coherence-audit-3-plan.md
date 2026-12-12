# Plan: tercera auditoría de coherencia

Estado: **Completado** (fases 1 a 4; issues publicados el 2026-12-12) · Fecha: 2026-12-12

Tres auditorías de sólo lectura (documentación, arquitectura y reglas, y los 76 issues abiertos) sobre `develop` en `e6dc6a1` no encontraron violaciones de las reglas inviolables, pero sí huecos de diseño de ADR-0054 a ADR-0058 y unas 40 desalineaciones de texto. El usuario aceptó las 15 recomendaciones (Q119–Q133). Se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q119 | Captura RTSP/HLS con FFmpeg como proceso hijo que graba segmentos de 60 s sin parar; el worker los procesa en orden, sin hilos; copia, limpieza y heartbeat entre segmentos; la limpieza espera al job en curso; segmentos no procesados que salen del buffer pasan a `expired` y rotan el `continuity_id`; una cámara por worker en CPU (ADR-0060 §1) |
| Q120 | `review_holds.job_id` (FK) y función `ops.review_hold_status()` de sólo lectura para worker, API y Bandeja (ADR-0060 §2) |
| Q121 | `hitl_sample` sin semilla, sólo presentación; `HITL-04` sobre `review_holds`; `hitl_backlog` cuenta reservas de triage sin validar ni vencer; `VAAET_HITL_*` pasan a `T25`/`T26` (ADR-0060 §2) |
| Q122 | Tabla append-only `media_deletions`; borrar el video de un `Accident` validado exige `super_admin` (ADR-0060 §3) |
| Q123 | Se mantiene la visibilidad con `monitor:view`; `data-model.md` §6 y el SAD documentan la retención y la Ley 25.326 (ADR-0060 §4) |
| Q124 | Estados `cancelled` y `expired` en jobs; `status` y `archived_at` en fuentes; `skipped` para eventos sin webhook; `destination_id` nulo sólo en `job_failed`; purga a 90 días con `ops.purge_operational_rows()` (ADR-0060 §5) |
| Q125 | `VAAET_ENABLE_RTSP_HLS=false` por defecto y la API no arranca con `demo` + `true` (ADR-0060 §6) |
| Q126 | Renombre a `VAAET_SECRETS_*`; catálogo único de variables en `docs/stack.md`; `.env.example` con bloque de planificadas (ADR-0060 §6) |
| Q127 | ADR-0059: `snake_case` en el JSON de `/api/v1` |
| Q128 | `application-architecture.md` §7 es la lista canónica de endpoints hasta que exista el OpenAPI de `T20`, que pasa a mandar |
| Q129 | `docs/ml/model-card.md` es la fuente canónica de los umbrales de promoción por clase; `kpis.md` la referencia; `metrics.yml` no cambia |
| Q130 | `RN-16` (retención de medios), `RN-17` (secretos de integraciones) y precisión de `RN-02` (ADR-0060 §9) |
| Q131 | Las ventanas del Replay son sintéticas: sin `traffic_predictions`, sin Bandeja y con alertas «demostración» sin destinos (ADR-0060 §7) |
| Q132 | Caddy en todos los perfiles, a cargo de `T39` (ADR-0060 §8) |
| Q133 | `T22` no depende de `T25`: se prueba con reservas de prueba (ADR-0060 §10) |
| Q134 | Tras la revisión previa al PR: la Bandeja usa `ops.review_inbox_candidates()` (sin semilla ni etiquetas) y no lee `review_holds`; `review_holds.job_id` es `ON DELETE RESTRICT`; las funciones nuevas tienen `search_path` fijo y `REVOKE … FROM PUBLIC`; FFmpeg recibe la URL fuera de `argv` (ADR-0060 §1, §2 y §5) |

## Fase 1 — ADR

- [x] ADR-0059 (`snake_case`) y ADR-0060 (Q119–Q126, Q130–Q133).
- [x] Filas y notas de precisión en `docs/adr/README.md`, incluidas las que faltaban (0022, 0044, 0051 y 0053 por ADR-0057 y ADR-0058; 0056 por `RN-02`).

## Fase 2 — Documentos

- [x] `business-rules.md`: `RN-02`, `RN-16`, `RN-17`.
- [x] `roles.md` §3 como lista canónica de privilegios (`review_holds`, `media_deletions`, funciones nuevas, excepción de `secret_changes`, `vaaet_olap_watch_role` en el worker); `data-model.md` §8 enlaza en lugar de repetir.
- [x] `data-model.md`: `review_holds.job_id`, `hitl_sample` sin semilla, `media_deletions`, estados de jobs, `video_sources.status`, `destination_id` nulo, funciones, §6 medios.
- [x] `application-architecture.md` §3, §5 y §7: captura, Replay sintético, `hitl_sample`, `skipped`, §7 canónico, `GET /api/v1/sources/kinds` y fuentes archivadas.
- [x] `sad.md`: privacidad de medios, worker con `egress`, diagrama con «4 notebooks vigentes → 5 planificados».
- [x] `stack.md`: catálogo único de variables; `.env.example` con bloque de planificadas.
- [x] `testing.md`: `HITL-04` sobre `review_holds`, pruebas nuevas de captura, purga, estados y auditoría de borrado, y tickets en filas que los omiten (`ALERT-08`, `MEDIA-09`, `CAM-03`).
- [x] `docs/ml/model-artifact-contract.md`: descriptor `drift_reference` (ADR-0047, planificado); `kpis.md` remite a `model-card.md`.
- [x] `data-lineage.md`: línea de estado y marcas de planificado.
- [x] Runbook AWS: ancla `clave-de-firma-de-la-autenticación` y verificación de reglas de red; checklist AGPL: borrado manual y copias `hitl/`.
- [x] `third-party-licenses.md` (`pynacl` también cifra cámaras), `design.md` (`/sources` con `kinds` y fuentes archivadas), `GLOSSARY.md` (términos faltantes y usos prohibidos de «Webhook» y «Admin»), fechas de «Última actualización», `CONTRIBUTING.md:95`, `CHANGELOG.md`, `docs/index.md`, planes con casillas diferidas o nombres viejos.

## Fase 3 — Skills

- [x] Skills de API, Django, PostgreSQL, Docker, observabilidad, UX y ML afectadas por ADR-0059 y ADR-0060.

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] Contradicciones: `T25` (#82, credenciales OLAP), `T23` (#80, `is_test` y `destination_id`), `T22` (#79, sorteo), `T33` (#90, destino por id; «contexto parcial» pasa a `T34`), `T24` y `SPEC-07` (#81, #52, sin `media-check`), `T38` (#95, título), `SPEC-11` (#56, MinIO y «Caddy/Nginx»).
- [x] Decisiones de ADR-0059 y ADR-0060 en `T12`, `T20`, `T22`, `T23`, `T24`, `T25`, `T26`, `T33`, `T34`, `T39`, `T40` y las specs padre (`SPEC-04`, `06`, `07`, `08`, `10`, `11`, `13`).
- [x] Dependencias: `T25` ← `T43`; `T31` ← `T21`; `T17` ← `T12`.
- [x] Piezas sin dueño: listener `LISTEN/NOTIFY` → `ops.run_requests`; extracción OLAP de `review_mode` y vencidas; logs de Caddy sin cuerpos; diálogo de reautenticación compartido (`T31`); secretos del `user-data` (`T50`); `CAM-04` en `T54`.
- [x] IDs de prueba faltantes en `T33`, `T40`, `T39`, `T25`, `T20` y `T54`; hosts de YouTube completos en `SPEC-07`; `T26` no toma ventanas deshabilitadas.

Nota de ejecución: la regla de logs de Caddy no tiene ADR; `T39` (#96) cita la skill `observability-reliability-python-ts`, que la fija para uvicorn. `DEMO-01` suma `T26` en `testing.md`.
