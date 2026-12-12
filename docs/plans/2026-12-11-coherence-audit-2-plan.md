# Plan: segunda auditoría de coherencia (docs, skills e issues)

Estado: **Completado** (issues publicados, `T63` es #149; PR #150 mergeado en `develop`) · Fecha: 2026-12-11

Continúa [`2026-12-10-coherence-audit-plan.md`](2026-12-10-coherence-audit-plan.md) (PR #148, mergeado). Una segunda pasada de sólo lectura sobre `develop` (`03af73a`) encontró 14 puntos que requerían decisión (Q47–Q60) y unos 45 arreglos mecánicos. Se ejecuta una fase por vez y se detiene para revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q47 | La exclusión de los clips del holdout congelado se aplica en el laboratorio al armar el lote del corte; la API no la conoce (el holdout es una instantánea congelada que una validación web no altera) |
| Q48 | El worker emite `NOTIFY`; la API inserta el pedido `event` en `ops.run_requests` con `vaaet_olap_operator_role` |
| Q49 | Salida de la Fase 0: uv, registro en R2, notebooks portables y bundle piloto de la semilla. El bundle certificado y el retiro de Drive (`T09`) pasan a la salida de la Fase 1 |
| Q50 | `T07` queda sólo con `02_train_seed_bootstrap` (Fase 0); ticket nuevo `T63` con `03_retrain_hitl_classifier` (Fase 1, bloqueado por `T12` y `T16`) |
| Q51 | `03_retrain` lee `gold` (`fct_model_evaluation_minute`) filtrado por el corte, con `vaaet_training_role` en sólo lectura |
| Q52 | `T38`: bases de datos, `db-migrate` y `.env.example`. `dev-s3` pasa a `T39`; cada ticket agrega su job de CI |
| Q53 | `T23`: reglas, evaluación, cooldown y función de envío con `delivery_status` (probada con stub). `T25` la ejecuta en el worker; `T24` emite el topic `alerts` |
| Q54 | `GET /api/v1/auth/media-check` pasa a `T20` |
| Q55 | `GET /api/v1/meta/governance` (`governance:view`) en `T21` |
| Q56 | Esquema nuevo `vaaet_app` para `video_sources`, `alert_rules` y `alert_events`, con CRUD de `vaaet_app_runtime_role` sólo ahí; `vaaet_ops` conserva jobs, cortes, `hitl_sample` y `pipeline_runs` |
| Q57 | `T57` pasa a `SPEC-10`; `T58` se cierra como *not planned* (el diseño queda en ADR-0048) |
| Q58 | M2 «Backend Django + Ninja (/api/v1 + SSE)», M3 «Frontend SPA React»; milestone = fase del roadmap (excepción: `T46` en M4) |
| Q59 | Cliente generado `vaaet-api-v1.d.ts` y script `test:e2e` |
| Q60 | Q47, Q48 y Q53–Q56 se registran en ADR-0053 |
| Q61 | Revisión: las reglas se evalúan donde nacen los estados (API para Replay, worker para clips); todo envío, incluida la prueba, es un evento `pending` en `vaaet_app.alert_events` que el worker toma con `FOR UPDATE SKIP LOCKED`. La función de envío vive en `vaaet_api.platform.webhooks` con la biblioteca estándar. ADR-0053 §1 reemplaza en parte ADR-0052 §3 |

## Fase 1 — ADR

- [x] ADR-0053 «Precisiones de implementación de `vaaet-app` y del holdout» (Q47, Q48, Q53–Q56) y su fila y notas de estado en `docs/adr/README.md`.
- [x] Notas de estado en el índice: 0037 y 0039 (reemplazo por ADR-0049 y precisión del PSI por ADR-0047), 0024 (excepción `vaaet_web`), 0047 (implementación en `T43`), 0050 (`T62`), y 0045–0047 en la lista de ADR que prevalecen.

## Fase 2 — Documentos normativos

- [x] `roadmap.md`: criterios de salida de las Fases 0 y 1 (Q49), `T07`/`T63` (Q50), `T38` (Q52), `T57` y `T59`–`T63` coherentes.
- [x] `data-model.md`: esquema `vaaet_app` (Q56), migraciones `0008+` de `T12`.
- [x] `roles.md`: `vaaet_app_runtime_role` sobre `vaaet_app`, fase de `vaaet_olap_operator_role`, rol de lectura de `gold` del laboratorio.
- [x] `application-architecture.md`: `media-check` en `T20`, `meta/governance`, `POST /alerts/rules`, holdout fuera de la API, disparador `event` (Q48).
- [x] `analytics-architecture.md` (Q48), `testing.md` (HITL-04, extras de instalación), `sad.md` (la API no accede a R2), `stack.md` (Canal Replay, plan Free, excepción `vaaet_web`), `AGENTS.md` y `vaaet-persistence/AGENTS.md` (excepción `vaaet_web`), `dvc-guide.md` (Drive vigente hasta `T09`).
- [x] Python 3.10–3.13 anotado «hasta `T62`» en `README.md`, `vaaet-ml/AGENTS.md`, `colab-guide.md` y `model-card.md`.
- [x] Comandos de validación por componente iguales en `AGENTS.md`, `CONTRIBUTING.md` y los `AGENTS.md` de cada componente.
- [x] Planes: estado final del plan de coherencia (mergeado), del plan del detector (`T59`–`T61`) y nota de desactualización en el plan maestro.
- [x] `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `/account` en `T31` (no `T37`); webhooks sólo desde el worker; Python «decisión pendiente» → `T62`; pnpm con `npm install -g pnpm@<versión>`; acciones por SHA y `persist-credentials: false` en los ejemplos; cliente `.d.ts` y `test:e2e` (Q59); Vitest; PSI en `T43`; tests síncronos con el cliente de Django; import-linter vigente; webhooks con 3 intentos y 30 s; sin `token_hash`; ring buffer por topic; avisos de `T62`.
- [x] Reflejar ADR-0053 donde corresponda (esquema `vaaet_app`, `media-check` en `T20`, `meta/governance`, holdout en el laboratorio).

## Fase 4 — Issues de GitHub (se muestra el diff antes de publicar)

- [x] Cuerpos según Q47–Q59 y los arreglos mecánicos (POST de reglas, `T39`/`T16` sin solapamiento, `T40` sin scripts AWS, SPEC-06 sin usuarios en SPEC-04, `require(Permission.X)`, nombres de notebooks, títulos de padre, ADR-0046 §3, IDs `MEDIA-01` y `AGPL-01`, criterios medibles, líneas duplicadas en #91 y #93, `needs-human` en `T62`, relación `T62`–`T55`, `is_blocking` de SPEC-11).
- [x] Ticket nuevo `T63`; `T57` bajo `SPEC-10`; `T58` cerrado como *not planned*.
- [x] Milestones renombrados y reasignados (Q58).

Al terminar cada fase me detengo para que la revises.
