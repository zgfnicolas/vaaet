# Plan: coherencia de documentación, skills e issues tras ADR-0049

Estado: **Completado** (PR #148 mergeado en `develop`; continúa en [`2026-12-11-coherence-audit-2-plan.md`](2026-12-11-coherence-audit-2-plan.md)) · Fecha: 2026-12-10

Tres auditorías de sólo lectura (documentación y ADR, skills, issues) encontraron contradicciones, ambigüedades y huecos después de adoptar ADR-0049. Las decisiones salen de una sesión `/grill-with-docs` del 2026-12-10. Como ADR-0049 ya está aceptado y los ADR aprobados no se modifican, las decisiones nuevas van en ADR nuevos que lo precisan.

Fuera de alcance: código en `vaaet-app/`, migraciones y dependencias instaladas. La subida de Python (Q8) se decide acá, pero los cambios de `requires-python` y de la matriz de CI se hacen en un ticket propio.

## Decisiones tomadas

### Cuentas (ronda 1)

| # | Decisión |
|---|---|
| Q1 | Política de contraseñas NIST SP 800-63B-4: mínimo 15, aceptar ≥ 64, sin composición ni vencimiento, lista de bloqueo (comunes, «vaaet», email y pseudónimo), pegar permitido |
| Q2 | Primer `super_admin` con `manage.py bootstrap_super_admin`, de un solo uso, ejecutado por `db-migrate`; lee email y contraseña de un secreto (SSM en la demo) y se niega si ya existe uno activo; `createsuperuser` sólo en `dev` |
| Q3 | Reset por `super_admin` en `/ops/`: contraseña temporal, `must_change_password = true` y borrado de sesiones; hasta cambiarla, la API responde `403 password_change_required` salvo `auth/me`, `auth/password` y `auth/logout` |
| Q4 | Prohibido desactivar, degradar o borrar al último `super_admin` activo, y desactivarse a sí mismo (`select_for_update` en el service, también desde `/ops/`) |
| Q5 | `reviewer_pseudonym` lo genera el sistema (`rev-` + 8 caracteres base32 al azar), no se edita y un `CHECK` rechaza `@` |
| Q6 | Las cuentas no se borran, se desactivan; el admin no ofrece borrar |
| Q7 | Todo queda en documentación normativa (no como propuesta en una skill) |

### Plataforma, superficie HTTP y datos (ronda 2)

| # | Decisión |
|---|---|
| Q8 | Python 3.12–3.13 para todo el monorepo (3.10 sin soporte desde 2026-10; 3.11 hasta 2027-10; Colab en 3.12); ADR nuevo y ticket de implementación |
| Q9 | `provision-roles.sql` (ejecutado por `db-migrate`) crea el esquema `vaaet_web`, `vaaet_web_role` y los `ALTER DEFAULT PRIVILEGES`; Alembic no gobierna nada dentro de `vaaet_web`; `RN-12` gana la excepción explícita |
| Q10 | `demo:shutdown` se reemplaza por `governance:view` (sólo `super_admin`); `/admin/governance` es de sólo lectura (checklist AGPL, tag publicado, revisión activa, salud); apagar sigue por CLI (ADR-0043) |
| Q11 | Se quitan de `roles.md` las «políticas de retención/seguridad»; en `/ml`, la tarjeta «Revisión activa» exige `model:view` y el resto `ml:audit`; `PATCH /api/v1/analytics/quarantine/{id}` con `medallion:operate` (T27) |
| Q12 | `/ml` muestra sólo revisiones conocidas por la base (`dim_model_bundle`, `model_revision`), sin catálogo de `vaaet-registry` |
| Q13 | Ruta `/account` (toda sesión válida): sesiones propias y cambio de contraseña, incluido `password_change_required` (T31) |
| Q14 | Un SSE abierto cuenta como actividad: el heartbeat renueva `last_activity` como máximo una vez por minuto; el tope de 8 h sigue |
| Q15 | La sesión se comprueba cada 15 s por reloj, haya o no eventos |
| Q16 | `ip` y `user_agent` se borran con la sesión o en la siguiente purga; en la demo, todo se destruye en el teardown (≤ 7 días); el aviso de privacidad lo dice |
| Q17 | Una sola vista SSE: `GET /api/v1/events?topics=overlay:{source_id},alerts,jobs`, filtrada por permiso, con `Last-Event-ID` sobre el ring buffer de 900; reemplaza `/sources/{id}/events` |
| Q18 | Caddy sirve `/media/*` desde el volumen tras `forward_auth` a `GET /api/v1/auth/media-check` (sesión y permiso) |
| Q19 | `GET /api/v1/jobs/{id}` (mismo permiso que el upload) y `POST /api/v1/alerts/rules/{id}/test` con `alerts:configure` (T25, T23) |
| Q20 | Webhooks enviados por el worker: hasta 3 intentos con espera exponencial y tope de 30 s; resultado en `delivery_status`; sin SMTP |
| Q21 | Migración `0007+` (T12): `human_validations.review_mode` (`priority`/`blind`/`lab`), `review_source = 'web'` para la Bandeja, y `vaaet_ops.hitl_sample` (ventana, modo, selección, semilla) |
| Q22 | Muestreo ciego aleatorio uniforme sobre ventanas no priorizadas; alimenta la auditoría de errores silenciosos, no el holdout, que sigue siendo de clips completos congelados |
| Q23 | WhiteNoise en `api` con `STATIC_URL = "/ops/static/"` (dependencia aprobada para `T20`) |
| Q24 | Login con credenciales inválidas o cuenta bloqueada: `401 invalid_credentials` idéntico; `POST /auth/password`: `422` por campo; CSRF en toda mutación, incluidos logout y `DELETE /sessions/{id}` |
| Q25 | Sin tabla de auditoría de acciones en la demo (`LogEntry` de `/ops/` y comprobantes HITL alcanzan); evolución con disparador «producción» |
| Q26 | Login: bloqueo por cuenta de `django-axes`; clips: máximo 2 jobs en cola por usuario, excedente `429` (T25); sin rate limit en Caddy |
| Q27 | Aprobadas para `T30`: Testing Library, MSW, Zod, `eslint-plugin-jsx-a11y`, `@axe-core/playwright`; espera de 7 días para versiones nuevas en pnpm, uv y Dependabot |
| Q28 | Glosario: Sesión de acceso / Sesión de revisión; Fuente de video; Conector Replay, Conector de Carga de clips, Conector RTSP/HLS; Bandeja HITL; Regla de alerta; Alerta; Revisión activa del modelo; Pseudónimo de revisión; Consola `/ops/`; Analista de laboratorio; Identidad administrativa |
| Q29 | El `pg_dump` lógico de la demo incluye `vaaet_web`, salvo la tabla de sesiones |

Hecho del código (sin decisión): el Candidato de incidente es `accident_rule_triggered` (cada ventana del episodio); `accident_alert_started` marca sólo la ventana inicial y sirve para alertar una vez (`vaaet/inference/policy.py`).

### Issues (ronda 3)

| # | Decisión |
|---|---|
| Q30 | `vaaet_olap_reader_role` lee `gold.*`, `ops.publication`, `ops.pipeline_run` y `quarantine.*`; el cambio de estado de la cuarentena usa `vaaet_olap_operator_role` (corrige T13) |
| Q31 | `model-init` usa `dvc get` en una imagen mínima sin paquetes VAAET (ADR-0044); se corrigen SPEC-01 y T03 |
| Q32 | Sin alertas ni variables de facturación en T40 y SPEC-11; el costo cero lo garantizan el plan Free, el teardown y `verify-teardown` |
| Q33 | La ruta de salud es `GET /api/v1/health`, también para el healthcheck de Compose |
| Q34 | T38 se adelanta a la Fase 1 y crea la base de Compose (bases y `db-migrate`); T16 agrega `olap-runner`, T20 `api` y T25 `worker` |
| Q35 | T12 queda bloqueado por T47: T47 toma la revisión `0007` y T12 sigue desde la `0008` |
| Q36 | T48 queda bloqueado por T04 y T05; T04 indexa por la versión del lock y lee v1 y v2 |
| Q37 | #138, #139 y #140 pasan a SPEC-12 como T59, T60 y T61 (Fase 0); la persistencia de #140 se integra en T47; T57 entra al roadmap en la Fase 3 |
| Q38 | Bloqueo de `dvc gc` y verificación de Object Versioning en T02; `--historical-evaluation` en T03; T08 bloqueado por T03 |
| Q39 | T11 suma criterios de H.264 (`avc1`, `faststart`, sin píxeles quemados) y el empaquetado versionado del paquete Replay; T24 bloqueado por T11 |
| Q40 | Brier, tasa de abstención, falsos por 100 h e intervalos de confianza van a T17; T29 bloqueado por T17 |
| Q41 | La regla de pnpm sale de SPEC-14 y queda en T30 |
| Q42 | T57 retira sólo la interfaz HITL del notebook y sus tests de UI; los tests de invariantes de `vaaet-persistence` (HITL-01) quedan; T09 deja de retirar el flujo HITL; `roles.md` dice «hasta T57» |
| Q43 | T25: un clip de 2 min en `demo-cpu` tarda como máximo 2 veces su duración (ajustable con T46); T32: dibujo del HUD medido con `performance.now()` en Playwright, p95 < 16 ms en el equipo de CI; se quita «API HTTP versionada y aprobada» de T54 y SPEC-13 |
| Q44 | `runs` y `rollback` sólo encolan en `ops.run_requests` (`202` con el id; `409` si hay un pedido igual pendiente); el lock lo toma el `olap-runner` |
| Q45 | PSI según ADR-0047 (módulo de dominio en `vaaet-core`): T43 implementa la fase 1 de ADR-0047 (prueba de equivalencia y módulo) y T17 y `vaaet_ml.evaluation.drift` lo reutilizan |
| Q46 | `retraining_cuts` admite dos escritores de sólo inserción: el laboratorio con `vaaet_training_role` (`INSERT` sólo en esa tabla) y la API con `vaaet_app_runtime_role` (T29) |

Correcciones mecánicas de issues (sin decisión): títulos de T38, SPEC-04, T06 y la sección del runbook en T58; `SECRET_KEY` en lugar de la clave de firma en SPEC-11; historia de usuarios Argon2 y `vaaet_olap_extractor_role` en SPEC-04; `vaaet_web_role` sólo CRUD en T12; IDs de `docs/testing.md` citados donde corresponden (HITL-02, HITL-03, JOB-01, AGPL-01, SES-02, EVAL-01); bloqueos nativos faltantes (#138 por T43, T14 por T12, T25 por T13); orden del roadmap (T06/T07, T09 en la Fase 1, T07 tras T12 y T16); T37 configura el admin y T20 sólo lo crea; `reviewer_pseudonym` generado (Q5) en T37; `pytest-django` en lugar de `httpx.AsyncClient` en SPEC-08; «Fuera de alcance» de SPEC-02 alineado con `gold`.

## Fase 1 — ADR

- [x] Completada; pendiente de revisión.

- [ADR-0050](../adr/0050-python-3-12-baseline-for-the-monorepo.md): Python 3.12–3.13 como base del monorepo (Q8).
- [ADR-0051](../adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md): cuentas, superficie HTTP, sesión y medios (Q1–Q7, Q9–Q20, Q23–Q27, Q29, Q30, Q33, Q34, Q44, Q46); precisa ADR-0049 §3–§9, ADR-0046 §3 y ADR-0044 §5, §6, §8 y §11.
- [ADR-0052](../adr/0052-persisted-hitl-selection-and-blind-sampling-audit.md): selección HITL persistida y Muestreo ciego (Q21–Q22).
- Índice `docs/adr/README.md`: filas nuevas y estados de 0018, 0037, 0044, 0046 y 0049.
- Sin ADR (alinean con ADR vigentes o son de ticket): Q28 (glosario), Q31 (ADR-0044 §6), Q32 (ADR-0043), Q35–Q43 y Q45 (ADR-0047).

## Fase 2 — Documentación normativa y correcciones mecánicas

- [x] Completada; pendiente de revisión.

- `business-rules.md` (`RN-12` con la excepción de `vaaet_web`), `data-model.md`, `roles.md`, `testing.md` (siete comportamientos nuevos y comandos iguales a `AGENTS.md`), `design.md` y `application-architecture.md` (por permiso), `analytics-architecture.md`, `roadmap.md`, `prd.md`, `stack.md`, `sad.md`, `index.md`, runbook AWS, `AGENTS.md`, `CONTRIBUTING.md`, `GLOSSARY.md` y `CHANGELOG.md`.
- Quedan para `T62` (#147), como pide `docs/index.md` para las guías: las menciones de Python 3.10–3.13 en `README.md`, `CONTRIBUTING.md`, `colab-guide.md`, `model-card.md`, `vaaet-ml/AGENTS.md` y CI.

## Fase 3 — Skills

- [x] Completada; pendiente de revisión.

- 30 archivos de 24 skills: los 40 hallazgos de la auditoría (restos de FastAPI, Next.js y JWT; contradicciones entre skills; referencias a secciones reemplazadas) y las decisiones de ADR-0050 a ADR-0052 (ciclo de vida de cuentas, SSE único por topics con comprobación por reloj, medios con `forward_auth`, webhooks desde el worker, WhiteNoise, CSP con hash, espera de 7 días, Muestreo ciego uniforme, `vaaet_web` por `provision-roles.sql`).
- Las skills de Python siguen describiendo el piso 3.10 vigente y anuncian el cambio de ADR-0050; `T62` (#147) las actualiza.

## Fase 4 — Issues de GitHub (se muestra el diff antes de publicar)

- [x] Títulos, cuerpos y dependencias según Q1–Q46 y las correcciones mecánicas de la ronda 3: 54 issues, 15 títulos, 13 dependencias nativas; #138–#140 como T59–T61 bajo SPEC-12.
- [x] Ticket nuevo para implementar Q8 bajo `SPEC-14`: `T62` (#147).

Al terminar cada fase me detengo para que la revises.
