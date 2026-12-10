# Plan: Django + Django Ninja + React SPA con sesiones de Django

Estado: **Fases 1, 2 y 3 completadas y aprobadas (issues publicados el 2026-12-09)** · Decisión: [ADR-0049](../adr/0049-django-ninja-react-spa-and-django-sessions.md) · Fecha: 2026-12-09

Reemplaza el stack FastAPI + Next.js y la autenticación híbrida de [ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md). La motivación, las opciones y las decisiones están en el ADR; este plan sólo ordena el trabajo. `vaaet-app/` sigue sin código: ninguna fase agrega dependencias, scaffolding ni migraciones.

## Decisiones tomadas (sesión del 2026-12-09)

| # | Decisión |
|---|---|
| Q1 | Django 6.x (Python 3.12–3.13); 6.2 LTS cuando salga, o desde el inicio si `T20` arranca después de abril de 2027 |
| Q2 | Django Ninja; se conservan el contrato OpenAPI, el cliente TS generado y el gate de drift |
| Q3 | Navegador con sesión opaca de Django (Django como BFF), cookie `__Host-vaaet_session` `HttpOnly`, `Secure`, `SameSite=Strict`, 60 min de inactividad y 8 h absolutas |
| Q4 | JWT EdDSA reservado: se diseña en el ADR y se implementa con su disparador (primer servicio interno por HTTP o primer cliente que no es navegador) |
| Q5 | Sesiones en PostgreSQL; Redis sólo con disparador medido |
| Q6 | Sin `django-cors-headers`: mismo origen |
| Q7 | Alembic sigue dueño de todo VAAET; Django sólo de su esquema `vaaet_web`, sin FK desde Alembic hacia él |
| Q8 | React 19 SPA (Vite, React Router, TanStack Query, TS estricto, React Compiler, Tailwind, pnpm, Node 26) |
| Q9 | Caddy sirve la SPA y hace de proxy de `/api/*` y `/ops/*`; Django en uvicorn (ASGI), sólo el SSE es `async` |
| Q10 | Jobs sin cambios: `analysis_jobs` en PostgreSQL, worker propio sin Django, runner OLAP aparte |
| Q11 | `vaaet-app/api` con `django-stubs` y Pyright `standard`; `strict` en services y paquetes del core |
| Q12 | `User` propio desde el día uno: login por email, un `role` con `CHECK` sobre los 6 roles |
| Q13 | Catálogo `Permission` en código y `require(Permission.X)`; sin `Group` ni permisos por modelo |
| Q14 | Modelo de sesión propio con `user_id`, `ip`, `user_agent`, `last_activity`; revocar = borrar sesiones; sin `security_version` |
| Q15 | CSRF con cookie `__Host-vaaet_csrf` legible por JS y header `X-CSRFToken`, más `Origin` en toda mutación |
| Q16 | `django-axes` (5 fallos → 15 min por cuenta; cuenta + IP en producción) y Argon2; dependencias con aprobación en `T20` |
| Q17 | Django admin en `/ops/` sólo para `super_admin` y gestión de usuarios; reemplaza la pantalla React `/admin/users` |
| Q18 | OIDC como backend de autenticación de Django, con tokens del proveedor en la sesión del servidor y la cookie de sesión en `SameSite=Lax` al adoptarlo |
| Q19 | MFA fuera de la demo; obligatorio para `super_admin` y `admin` si se adopta `django-allauth` o lo exige producción |
| Q20 | `vaaet_api/config/` y apps `accounts`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops`, `platform` |
| Q21 | Plan por fases después del merge de #144 |

## Fase 1 — ADR y documentación

- [x] Completada y aprobada.

- ADR-0049 y su fila en `docs/adr/README.md`, con las notas de estado de ADR-0040, ADR-0044, ADR-0046 y ADR-0048.
- `AGENTS.md`: regla de Alembic con la excepción del esquema `vaaet_web` y descripción de `vaaet-app/`.
- `GLOSSARY.md`: Usuario, Rol, Permiso y Sesión, sin detalles de implementación.
- `docs/`: `application-architecture`, `sad`, `stack`, `data-model`, `roles`, `testing`, `analytics-architecture`, `design`, `roadmap`, `index`, el plan maestro, el runbook AWS y `ml/dvc-guide`; `SECURITY.md` y `.claude/rules/app-boundary.md`.
- `CHANGELOG.md` bajo `[Sin publicar]`.

## Fase 2 — Skills

- [x] Completada y aprobada; revisores de arquitectura y documentación aprobados con advertencias resueltas.

- Incorporar, adaptadas a VAAET, `django-web-architecture-patterns-python` y `react-interface-engineering`.
- Reescribir `auth-hybrid-jwt-refresh-python-ts` como skill de sesiones de Django (con la variante JWT reservada) y ajustar `auth-accounts-passwords-authorization-python-ts`.
- Retirar o reescribir `fastapi-backend-engineering`, `nextjs-frontend-engineering` y `web-rendering-architecture-react-next`, y alinear el resto (`api-engineering-python-ts`, `layered-architecture-python-ts`, `orm-persistence-python`, `typescript-engineering`, `js-project-configuration`, `docker-production-containers`, `observability-reliability-python-ts`, `production-readiness-audit`, `semantic-html-seo-a11y`, `web-compliance-readiness`, `monorepo-architecture-python-ts`, `postgresql-engineering`, `cicd-github-actions`).

## Fase 3 — Issues de GitHub (se muestra el diff antes de publicar)

- [x] Diff aprobado y 32 issues actualizados el 2026-12-09; `T58` queda pospuesto y abierto.

`SPEC-04`/`T12` (las tablas de identidad salen de Alembic), `SPEC-06` y `T20`–`T25`, `SPEC-09`/`T30`–`T31`, `SPEC-10` y sus tickets, `T37`, `SPEC-11`, `SPEC-13`/`T50`–`T51` y `T58` (pospuesto con su disparador).

## Fuera de alcance

Código en `vaaet-app/`, dependencias nuevas, migraciones, MFA, OIDC, Redis y el JWT interno: cada uno con su ticket o disparador.
