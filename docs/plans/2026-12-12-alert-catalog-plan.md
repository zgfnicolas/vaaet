# Plan: catálogo cerrado de alertas y destinos por audiencia

Estado: **Completado** (issues publicados; PR #151 mergeado en `develop`) · Fecha: 2026-12-12

Hoy las alertas se describen con ejemplos sueltos («por ejemplo, Candidato de incidente o congestión sostenida»). Este plan las fija como un **catálogo cerrado de 8 tipos**, con destinatario, severidad y política de envío, y resuelve dónde se evalúa cada una. Toca privilegios PostgreSQL y fronteras entre servicios, así que la decisión va en un ADR nuevo (ADR-0054). Se ejecuta una fase por vez y se detiene para revisión humana al terminar cada una.

## Catálogo acordado

| # | Tipo (`alert_type`) | Disparo por defecto (umbral configurable) | Audiencia | Severidad | Webhook |
|---|---|---|---|---|---|
| 1 | `incident_candidate` | `accident_rule_triggered` en una **Ventana operativa** | `operator`, `hitl_reviewer` | crítica | sí, siempre |
| 2 | `accident_confirmed` | un `hitl_reviewer` confirma `Accident` (`RN-05`) | `operator`, `admin` | crítica | sí |
| 3 | `sustained_congestion` | `Congested` ≥ 10 min en una fuente | `operator` | alta | sí |
| 4 | `source_down` | la fuente no entrega video (Replay ilegible o RTSP/HLS sin reconexión) | `admin` | alta | sí |
| 5 | `stale_data` | `gold` sin publicar hace > 60 min o corrida Medallón fallida | `data_engineer` | alta | sí |
| 6 | `job_failed` | un análisis de clip falla tras 3 intentos | `admin` | media | no (sólo web) |
| 7 | `hitl_backlog` | > 20 ventanas de triage pendientes hace > 24 h | `hitl_reviewer` | media | sí, máx. 1 por día |
| 8 | `model_drift` | `PSI > 0,20` en alguna feature, medido una vez por día | `ml_engineer` | media | sí, máx. 1 por día |

Fuera del catálogo (quedan en tableros): abstención alta, filas en cuarentena que no bloquean, caídas de F1/Kappa/ECE. WhatsApp y correo quedan fuera de alcance.

## Decisiones (aprobadas el 2026-12-12)

| # | Decisión |
|---|---|
| Q62 | El catálogo de 8 tipos es cerrado: `alert_rules.alert_type` con `CHECK`; el editor sólo ofrece esos tipos y sus umbrales. Sumar un tipo es un cambio de contrato |
| Q63 | Texto del mensaje por plantilla fija por tipo. `incident_candidate` dice «posible incidente, requiere validación humana» y nunca «accidente» (`RN-05`); sólo `accident_confirmed` dice «accidente». Siempre fuente, hora, estado y enlace a la web; nunca imágenes, video, notas HITL ni el pseudónimo de quien revisó |
| Q64 | Dónde se evalúa: la API en el Conector Replay (1, 3 y 4); el worker al procesar clips y segmentos RTSP/HLS (1, 3, 4 y 6); un **ciclo de vigilancia** del worker cada 60 s, entre jobs y con advisory lock, para 2, 5, 7 y 8, y para enviar los eventos `pending`. La API sigue sin schedulers |
| Q65 | *(Reemplazada por Q71)* El worker recibe `vaaet_olap_reader_role` (sólo `SELECT` en `BEGIN READ ONLY` sobre `ops.pipeline_run` y `ops.publication`) para la alerta 5. Precisa ADR-0053 §2: el worker sigue sin escribir en `postgres-olap` |
| Q66 | Las alertas 2 y 7 leen `vaaet_feedback` y `vaaet_ops.hitl_sample` mediante funciones `SECURITY DEFINER` de sólo lectura (`T12`), ejecutables por `vaaet_app_runtime_role`; el rol no recibe `SELECT` directo sobre esas tablas |
| Q67 | La alerta 8 la calcula el worker con el PSI de `vaaet-core` (`T43`) contra el `drift_reference` del bundle vigente, sobre la telemetría del día |
| Q68 | `alert_events` guarda `alert_type`, `is_test` (reemplaza el `kind = 'test'` de ADR-0053 §3), `dedup_key` único (idempotencia del ciclo) y `delivery_status` |
| Q69 | **Destinos de alertas** como secreto montado (nombre → proveedor y URL), nunca en la base ni en respuestas de la API: las URLs de Telegram, Discord y Slack contienen credenciales. La API sólo expone nombres. Hosts permitidos: `api.telegram.org`, `discord.com`, `hooks.slack.com`, en lugar del chequeo DNS contra destinos privados *(superada en parte por ADR-0055: los destinos se gestionan desde la web)* |
| Q70 | Un destino por audiencia (`operacion`, `revision`, `datos`, `ml`), cada regla elige el suyo. Cambiar destinos es configuración de despliegue, no de la UI *(superada en parte por ADR-0055: los destinos se cambian desde la web)* |
| Q71 | Revisión: el worker no usa `vaaet_olap_reader_role`. Rol nuevo `vaaet_olap_watch_role` que sólo ejecuta `ops.read_publication_freshness()` (`SECURITY DEFINER`); reemplaza en parte ADR-0053 §2. Las funciones devuelven datos mínimos y no son ejecutables por `PUBLIC` |

## Fase 1 — ADR

- [x] ADR-0054 «Catálogo cerrado de alertas, ciclo de vigilancia del worker y destinos por audiencia» (Q62–Q70). Precisa ADR-0051 §6 y ADR-0053 §2 y §3.
- [x] Fila y notas de estado en `docs/adr/README.md` (0051, 0053).

## Fase 2 — Documentos

- [x] `docs/application-architecture.md` §4: tabla del catálogo, plantillas, ciclo de vigilancia y destinos.
- [x] `docs/data-model.md`: columnas de `alert_rules` y `alert_events`, `dedup_key`, funciones `SECURITY DEFINER` nuevas.
- [x] `docs/roles.md`: `vaaet_olap_reader_role` también para el worker (sólo `ops.*`); `EXECUTE` de las funciones nuevas para `vaaet_app_runtime_role`.
- [x] `docs/design.md`: `AlertRuleEditor` con selector de tipo y destino, sin URL editable.
- [x] `docs/prd.md`: historia de usuario por audiencia (alertas que recibe cada rol).
- [x] `docs/testing.md`: pruebas nuevas — catálogo cerrado, texto de `incident_candidate` sin «accidente», idempotencia por `dedup_key`, hosts permitidos, destinos fuera de la API.
- [x] `GLOSSARY.md`: **Catálogo de alertas**, **Destino de alertas**, **Ciclo de vigilancia**.
- [x] Mención de los secretos de destinos en la guía de despliegue (runbook AWS).
- [ ] Plantilla en `.env.example`: diferida a `T38` (#95); desde ADR-0060 existe además un bloque comentado de variables planificadas.
- [x] `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `api-engineering-python-ts`, `django-web-architecture-patterns-python` (§8, ciclo de vigilancia en el worker), `observability-reliability-python-ts`, `react-interface-engineering` y `python-engineering/references/api-edge.md` (SSRF por allowlist de hosts).

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] `SPEC-06` (#51), `T12` (#69: columnas, `dedup_key`, funciones `SECURITY DEFINER`), `T22` (#79: confirmación de accidente como señal), `T23` (#80: catálogo, plantillas, destinos), `T24` (#81: alertas 1, 3 y 4 del Replay), `T25` (#82: alertas del worker y ciclo de vigilancia), `T26` (#83: `source_down` de RTSP/HLS), `T29` (#86: PSI diario), `T33` (#90: editor), `T38`/`T39` (#95/#96: secreto de destinos).

Al terminar cada fase me detengo para que la revises.
