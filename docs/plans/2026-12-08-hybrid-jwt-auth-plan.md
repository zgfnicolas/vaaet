# Plan — Autenticación híbrida: access JWT asimétrico + refresh opaco con estado (ADR-0048)

Estado: **Completado (fases 1, 2 y 3)** · Decisión: [ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) · Fecha: 2026-12-08

Se ejecuta una fase por vez, con revisión humana al terminar cada una. Sólo cambia documentación e issues: `vaaet-app` todavía no existe y no se escribe código. Las dependencias nuevas (`PyJWT[crypto]` o equivalente) se declaran como decisión del ADR, pero se agregan recién en `T20`.

## Contexto

[ADR-0046](../adr/0046-stateful-opaque-sessions-and-permission-catalog.md) eligió una sesión opaca con estado y descartó el modelo híbrido porque, con una sola API, su ventaja no se usa. El objetivo del proyecto cambió: la demo debe quedar preparada para pasar a producción y para crecer en arquitectura (más de una API o servicio, clientes que no son navegador, un proveedor OIDC). Con ese objetivo, el responsable decide adoptar ya el modelo híbrido en lugar de dejarlo como evolución futura.

Nada está implementado: `T12`, `T20`, `T31`, `T37`, `SPEC-04`, `SPEC-06`, `SPEC-09` y `SPEC-11` siguen abiertos. El costo del cambio es sólo documental.

## Decisiones (contenido de ADR-0048)

Las decisiones, sus valores y sus riesgos aceptados viven sólo en [ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md). Resumen:

- §1: la API emite y firma con EdDSA; clave privada en SSM o en un archivo local; JWKS público; `signing_keys` de sólo lectura para la API, rotada por la identidad administrativa.
- §2: access JWT de 10 min, sin datos personales.
- §3: refresh opaco rotado con detección de reutilización, gracia de 10 s y bloqueo entre pestañas; familias con los vencimientos de ADR-0046 (60 min y 8 h).
- §4: cookies `HttpOnly`, `Secure` y `SameSite=Strict` emitidas por la API; Next no guarda tokens; CSRF por `Origin` en requests autenticadas por cookie; `Authorization: Bearer` para otros clientes.
- §5: revocación inmediata, sin caché, en requests mutantes, rutas críticas y heartbeats SSE; las demás lecturas, hasta que vence el access.
- §6: endpoints; §7: se mantiene el login y el catálogo de permisos de ADR-0046; §8: costuras para crecer.

Reemplaza a ADR-0046 §1 (salvo «Login») y §4, precisa §2 y mantiene §3.

## Decisiones abiertas (resueltas el 2026-12-08: se aceptan las recomendaciones)

| # | Pregunta | Recomendación |
|---|---|---|
| A | ¿Revocación inmediata en todas las requests o sólo en mutantes, admin y SSE? | Sólo esas: es el punto medio; todas las requests anulan la ventaja del JWT |
| B | ¿Roles y permisos editables (tablas `roles`/`role_permissions` + UI) o catálogo en código? | Catálogo en código; editables como evolución con su propio ADR |
| C | ¿MFA (TOTP) para `super_admin` en este cambio? | Fuera de este plan; ticket nuevo posterior |
| D | ¿Better Auth u otro proveedor? | No: rompe la frontera Next/API; la costura OIDC de ADR-0048 §8 cubre el futuro |
| E | ¿Limitación por IP además del bloqueo por cuenta? | Sí para producción; en la demo basta el bloqueo por cuenta |

## Fase 1 — ADR y documentación

- Crear [ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) con §1–§8. Reemplaza en parte a ADR-0046 (§1 salvo «Login» y §4; precisa §2) y precisa ADR-0044 §7 y la mención al secreto JWT de ADR-0043 (pasa a ser la clave privada de firma), sin modificar esos ADR. Registrarlo en [`docs/adr/README.md`](../adr/README.md) y marcar el reemplazo parcial de ADR-0046.
- [`data-model.md`](../data-model.md): quitar `sessions`; agregar `refresh_token_families`, `refresh_tokens`, `signing_keys` y `users.security_version`.
- [`application-architecture.md`](../application-architecture.md) §2: tokens, cookies, refresh, JWKS, revocación y endpoints.
- [`roles.md`](../roles.md): sin cambios en el catálogo; referencia al nuevo ADR, `SELECT` sobre `signing_keys` para `vaaet_app_runtime_role` y el comando de rotación para la identidad administrativa.
- [`sad.md`](../sad.md) no menciona la sesión y no cambia.
- [`stack.md`](../stack.md), [`roadmap.md`](../roadmap.md), [`testing.md`](../testing.md), [`index.md`](../index.md) y el plan maestro: reemplazar «sesión opaca con estado» por el modelo híbrido.
- [`testing.md`](../testing.md): tests de abuso de JWT y refresh (`alg: none`, confusión de algoritmo, `aud`/`typ` ajenos, `kid` desconocido, vencido, reutilización de refresh, logout, cambio de rol, rotación y compromiso de clave, CSRF en `/auth/refresh`, gracia de 10 s y precedencia de `Authorization` sobre las cookies).
- [Runbook de la demo AWS](../operations/aws-temporary-demo-runbook.md): procedimiento de rotación y de compromiso de la clave de firma.
- [`SECURITY.md`](../../SECURITY.md): agregar la clave de firma a «Respuesta ante exposición de credenciales».
- Marcar el plan [`2026-12-06-stateful-session-auth-plan.md`](2026-12-06-stateful-session-auth-plan.md) como reemplazado por este.
- Actualizar `CHANGELOG.md`.

Verificación: `git diff --check`, enlaces internos, revisores `docs-sync-reviewer`, `architecture-domain-reviewer` y `persistence-hitl-reviewer` (por el esquema).

## Fase 2 — Skills de agentes

- Crear `auth-hybrid-jwt-refresh-python-ts` adaptada a VAAET (sobre la skill de referencia, recortada a ADR-0048 §1–§8) con su symlink en `.claude/skills/`.
- Retirar `auth-stateful-sessions-bff-python-ts` (se eliminó: su contenido vigente pasó a la skill nueva) y actualizar `auth-accounts-passwords-authorization-python-ts`.
- Actualizar las skills que citan ADR-0046 o `vaaet_session`: `api-engineering-python-ts`, `fastapi-backend-engineering`, `layered-architecture-python-ts`, `nextjs-frontend-engineering`, `typescript-engineering` (y `references/nextjs-bff.md`), `observability-reliability-python-ts`, `orm-persistence-python`, `postgresql-engineering`, `production-readiness-audit` (el gate de secretos busca la clave privada), `web-compliance-readiness`, `web-rendering-architecture-react-next`, `semantic-html-seo-a11y`, `js-project-configuration` y `python-project-configuration/references/uv-workspace.md`.
- `CONTRIBUTING.md` (lista de skills) y `CHANGELOG.md`.

Verificación: `grep` de `vaaet_session`, «sesión opaca» y `ADR-0046` (sólo pueden quedar como contexto histórico o como referencia a ADR-0046 §3 o al login vigente); revisor `docs-sync-reviewer`.

## Fase 3 — Issues de GitHub (se muestra el diff antes de publicar)

| Issue | Cambio |
|---|---|
| `SPEC-04` (#49) | Alcance de la migración `0007+`: `users` con `security_version`, `refresh_token_families`, `refresh_tokens` y `signing_keys` en lugar de `sessions`. |
| `T12` (#69) | Migración y repositorios: crear familia, rotar con `SELECT … FOR UPDATE` y detección de reutilización, revocar familia y todas, purgar; claves de firma por estado. Pruebas en PostgreSQL 17, incluida la concurrencia de dos rotaciones. |
| `SPEC-06` (#51) | «Seguridad y sesiones»: modelo híbrido, JWKS, cookies, revocación por niveles, puerto `Authenticator`/`Principal`. |
| `T20` (#77) | Título y criterios: emisión y validación de JWT EdDSA, refresh rotado, endpoints de ADR-0048 §6, JWKS, dependencias nuevas, tests de abuso de la fase 1. |
| `SPEC-09` (#54) y `T31` (#88) | El cliente no maneja tokens: ante un `401`, un único `POST /auth/refresh` serializado entre pestañas (Web Locks) y un solo reintento; si falla, redirección a `/login`. Renovar antes de reabrir SSE; excluir `/.well-known/jwks.json` del middleware. Guardas con permisos de `/auth/me`. |
| `T37` (#94) | `/admin/users` revoca familias; E2E de refresh, reutilización, logout y revocación. |
| `SPEC-11` (#56) | `.env.example` y Compose: ruta de la clave privada en `dev`; sin secreto JWT. |
| `SPEC-13` (#109) / `T50`–`T51` | Parámetro SSM con la clave privada de firma en lugar del secreto JWT. |
| **Nuevo ticket** | Rotación de claves de firma: comando operativo (`next → active → retiring → retired`), ensayo documentado y procedimiento de compromiso. Depende de `T20`. |

Verificación: `gh issue view` de cada issue editado y `grep` de «sesión opaca», `vaaet_session` y «secreto JWT» en los cuerpos.

- Resultado (2026-12-08): 10 issues editados (#49, #69, #51, #77, #54, #88, #94, #56, #109 y #111), con los títulos de `T12` y `T20` actualizados; `T51` (#112) sin cambios, porque su `teardown` ya borra todos los parámetros del prefijo. Creado `T58` (#143), hijo de `SPEC-06` y bloqueado por `T20` y `T12`. Ningún cuerpo menciona ya `vaaet_session`, `SameSite=Lax` ni un secreto JWT.

## Fuera de alcance

MFA/TOTP, passkeys, limitación por IP, roles editables, proveedor OIDC, DPoP y clientes móvil o CLI: quedan como evolución, cada uno con su ADR o ticket si se decide.
