---
name: auth-hybrid-jwt-refresh-python-ts
description: Diseñar, implementar, probar y revisar la autenticación de VAAET según ADR-0048 — access JWT de 10 min firmado por la API con EdDSA (Ed25519), con kid, JWKS en /.well-known/jwks.json y tabla signing_keys (sólo lectura para la API, rotada por la identidad administrativa); refresh opaco de 256 bits hasheado, rotado en cada uso con detección de reutilización, gracia de 10 s y bloqueo entre pestañas; familias (refresh_token_families, refresh_tokens) con 60 min de inactividad y 8 h absolutas; cookies __Host-vaaet_at y __Secure-vaaet_rt (HttpOnly, Secure, SameSite=Strict); Next.js como frontend del mismo origen que no ve ni guarda tokens; CSRF por Origin en requests autenticadas por cookie y Authorization Bearer para otros clientes; revocación inmediata sin caché en mutaciones, rutas críticas y heartbeats SSE; logout idempotente; endpoints /api/v1/auth/{login,refresh,logout,me,sessions}. Usala siempre que se toquen tokens, JWT, JWKS, claves de firma, refresh, cookies, sesiones, login, logout, CSRF u Origin, SSE autenticado, /auth/me, las guardas de la web, las tablas de refresh o signing_keys (T12, T20, T31, T37), o se proponga OIDC, SSO, un proveedor externo, Better Auth, MFA o un BFF, aunque no se diga "JWT".
---

# Autenticación híbrida en VAAET (ADR-0048)

Guía operativa para agentes, derivada de SKL-AUTH-HYBRID-001 y recortada a lo que VAAET decidió. No reemplaza a [ADR-0048](../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md), ADR-0046 §3 (roles y permisos, vigente), ADR-0040, ADR-0044 §5–§7, [`roles.md`](../../../docs/roles.md), [`data-model.md`](../../../docs/data-model.md), el [runbook de la demo AWS](../../../docs/operations/aws-temporary-demo-runbook.md#clave-de-firma-de-la-autenticación) ni a los issues `SPEC-06` (#51), `T12` (#69), `T20` (#77), `T31` (#88) y `T37` (#94): ante conflicto, mandan ellos. **Los valores (TTL, nombres de cookies, estados, columnas) viven en el ADR; si esta skill los contradice, corregí la skill.**

Prioridades: seguridad → revocabilidad → correctitud → simplicidad operativa → UX → rendimiento.

Skill hermana: `auth-accounts-passwords-authorization-python-ts` (contraseñas, login, cuentas y permisos). Relacionadas: `layered-architecture-python-ts` (dónde vive cada pieza), `postgresql-engineering` (DDL y roles SQL), `nextjs-frontend-engineering` y `typescript-engineering` (renovación en la web), `observability-reliability-python-ts` (eventos), `production-readiness-audit` (gate antes de la demo).

## 0. Estado y condiciones de uso

- **Decidido, no implementado.** `vaaet-app/` no existe y está bloqueado por el hook hasta `T20` (api) y `T30` (web). Las tablas y el repositorio son de `T12` y pasan por Alembic con plan aprobado (`CLAUDE.md`: migraciones y privilegios).
- **Dependencia pendiente**: firmar y validar JWT con EdDSA necesita `PyJWT[crypto]` (o equivalente). Se agrega en `T20` **con confirmación**, como toda dependencia. Hasta entonces, el código de `references/` es forma orientativa.
- ADR-0048 reemplaza la sesión opaca de ADR-0046 (§1 salvo «Login», y §4). No reintroduzcas `vaaet_session` ni la tabla `sessions`.

### Qué se adoptó de un diseño genérico y qué no

| Tema genérico | En VAAET | Motivo |
|---|---|---|
| Emisor | ✅ módulo de `vaaet_api` | un solo validador hoy; separable después sin cambiar validadores |
| Algoritmo | ✅ EdDSA (Ed25519); ES256 sólo con ADR | asimétrica desde el día uno; HS256 descartado |
| Access TTL | ✅ 10 min, `exp ≤ absolute_expires_at` | ADR-0048 §2 |
| Claims | ✅ `iss`, `sub`, `aud=vaaet-api`, `exp`, `iat`, `nbf`, `jti`, `sid`, `ver`, `role` | sin email ni permisos por objeto |
| `scope`, `tid`, `amr`, `acr`, `auth_time` | ❌ | permisos derivados del rol; sin multi-tenant ni MFA |
| Refresh opaco rotado + reutilización | ✅ con gracia de 10 s | ADR-0048 §3 |
| DPoP / mTLS | ❌ | no hay clientes públicos fuera del navegador; evolución |
| Token en memoria JS (SPA sin BFF, semi-BFF) | ❌ | XSS; ambos tokens en cookies `HttpOnly` |
| BFF con almacén de tokens en Next | ❌ | Next no guarda secretos (ADR-0040/0044) |
| Proveedor externo, Better Auth, Keycloak | ❌ | costura OIDC prevista (ADR-0048 §8) |
| Redis para versión o denylist | ❌ | comprobación directa contra PostgreSQL, sin caché |
| Introspección (RFC 7662) | ❌ | la API es emisora y validadora |
| Multi-tenant | ❌ | un despliegue, un rol por usuario |
| Clientes móvil/CLI | ⚠️ sólo `Authorization: Bearer` en la validación | login y refresh por cuerpo se definen con el primer cliente |

## 1. Reglas duras

1. **Firma**: EdDSA con `kid` y `typ: at+jwt`. Allowlist fija `["EdDSA"]`; nunca el `alg` del token, nunca `none`, nunca HS256.
2. **Claves**: la privada nunca en Git, en la base ni en imágenes (SSM `SecureString` en la demo, archivo local ignorado en desarrollo). `signing_keys` guarda la pública y `private_ref`. `vaaet_app_runtime_role` sólo hace `SELECT`; registrar o cambiar estados es de la **identidad administrativa**, fuera de la API.
3. **Validación**: `iss`, `aud`, `typ` exactos; `exp`/`nbf` con 30 s de tolerancia; `kid` de una clave `active` o `retiring` (nunca `next`, `retired` ni `compromised`). Inválido → `401`; válido sin permiso → `403`.
4. **Refresh**: 256 bits aleatorios, SHA-256 en la base, rotado en cada uso. Fuera de la gracia de 10 s, un token ya rotado revoca la familia (`reuse_detected`) y **la revocación se confirma aunque la respuesta sea `401`**.
5. **Vencimientos**: inactividad 60 min (renovada por refresh y heartbeat SSE, como máximo una vez por minuto) y absoluto 8 h, que **nunca** se extiende.
6. **Cookies** emitidas sólo por la API, `HttpOnly`, `Secure`, `SameSite=Strict`, sin `Domain`; el refresh con `Path=/api/v1/auth/refresh`. `Max-Age` = tiempo restante de la familia. El JavaScript del navegador y Next nunca leen tokens.
7. **CSRF**: toda request mutante **sin `Authorization`** (es decir, autenticada por cookie, más login y refresh del navegador) exige `Origin` igual al origen público configurado (nunca deducido de `Host`), o `403`. Si hay `Authorization`, se ignoran las cookies. Ningún `GET` muta.
8. **Revocación inmediata, sin caché** en mutaciones, rutas con `users:manage`, `demo:shutdown`, `medallion:operate` o `hitl:review`, y cada heartbeat SSE: familia vigente y del `sub`, `ver == users.security_version`, `role == users.role`.
9. **Fail closed**: base caída → `503`; sin la privada de la clave `active`, login y refresh → `503`.
10. **Datos personales**: `ip` y `user_agent` de las familias se purgan a los 30 días de vencidas o revocadas. Nunca se loguean tokens, hashes, cookies ni contraseñas.

## 2. Dónde vive cada pieza

Respetá las capas de ADR-0044 (`layered-architecture-python-ts`): la API no escribe SQL propio.

| Pieza | Lugar | Ticket |
|---|---|---|
| DDL de `refresh_token_families`, `refresh_tokens`, `signing_keys`, `users.security_version`, índices, `CHECK`, claves foráneas y grants | migración Alembic `0007+` en `vaaet-persistence` | `T12` |
| Repositorio: crear familia, rotar (con gracia y reutilización), comprobar familia vigente, revocar una o todas, renovar inactividad, purgar, leer claves | `vaaet_persistence` (funciones que reciben `Connection`) | `T12` |
| Llavero (claves en memoria ≤ 60 s), emitir y validar access, cookies, dependencia `current_principal`, guarda de `Origin` | `vaaet_api.core.security` | `T20` |
| Login, refresh, logout, cambio de contraseña, sesiones propias, JWKS | `vaaet_api.auth` (`router` → `service`) | `T20` |
| Revocar sesiones ajenas | `DELETE /api/v1/users/{id}/sessions` (`users:manage`) | `T20`, UI en `T37` |
| Purga periódica | worker | `T20`/`T25` |
| Comando de rotación de claves | herramienta operativa con la identidad administrativa | ticket de la fase 3 del plan |
| `/login`, ruta cliente de renovación, bloqueo entre pestañas, guardas por permiso | `vaaet-app/web` | `T31` |

El esqueleto de código está en [`references/fastapi-hybrid.md`](references/fastapi-hybrid.md).

## 3. Flujos

```text
Login    POST /auth/login (Origin) → credenciales (skill hermana) → familia nueva → access + refresh en cookies
Request  cookie __Host-vaaet_at o Authorization: Bearer → validar JWT → Principal
         mutante/crítica → además comprobar familia, ver y role contra PostgreSQL
Refresh  POST /auth/refresh (Origin, cookie de refresh) → rotar → access nuevo (+ refresh nuevo salvo gracia)
         rechazo → 401 que borra ambas cookies
Logout   POST /auth/logout (Origin, access con firma válida aunque vencido) → revoca sid → 204 y borra cookies, siempre
SSE      abre con access válido; cada 15 s comprueba familia en el threadpool; si falla → session_expired y cierra
```

| Evento | Familia | `security_version` |
|---|---|---|
| Logout / cerrar una sesión propia | revoca esa (`logout` / `user_revoked`) | — |
| `super_admin` revoca otra cuenta | revoca todas (`admin_revoked`) | — |
| Cambio de rol, desactivación, restablecimiento por administración | revoca todas (`security_version_changed`) | `++` |
| Cambio de la propia contraseña | revoca las demás (`password_changed`) y crea una nueva con la versión nueva | `++` |
| Reutilización fuera de la gracia | revoca esa (`reuse_detected`) + evento de seguridad | — |

- Cambio de rol, desactivación y revocación van **en la misma transacción** que el cambio en `users`.
- `GET /auth/sessions` devuelve el `id` de la familia, nunca tokens ni hashes, y marca la actual (`sid`). `DELETE /auth/sessions/{id}` de una familia ajena → `404`.

## 4. Frontend del mismo origen

- El middleware de Next sólo comprueba que exista la cookie del access (UX). Excluí `/.well-known/jwks.json`, `/login` y la ruta de renovación del `matcher`.
- Los Server Components reenvían **sólo** la cookie del access a la URL interna de la API. Ante un `401`, redirigen **una vez** a la ruta cliente de renovación con un `next` relativo validado; si falla o vuelve a dar `401`, `/login`.
- Next **no hace mutaciones desde el servidor**: el `fetch` de Node no agrega `Origin` y la API lo rechazaría. Toda mutación sale del navegador hacia `/api/v1`. No relajes la guarda de `Origin` para que Next "funcione".
- En el navegador, un solo refresh a la vez entre pestañas:

```ts
// lib/api/refresh.ts — la cookie de refresh la envía el navegador; el JS nunca la ve
let inFlight: Promise<boolean> | null = null;   // agrupa los 401 simultáneos de esta pestaña

async function doRefresh(): Promise<boolean> {
  const res = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "same-origin" });
  return res.ok;
}

export function refreshSession(): Promise<boolean> {
  inFlight ??= (
    "locks" in navigator   // Web Locks sólo existe en contextos seguros (no en dev por HTTP en la LAN)
      ? navigator.locks.request("vaaet-refresh", doRefresh)
      : doRefresh()
  ).finally(() => {
    inFlight = null;
  });
  return inFlight;
}
// Ante un 401: refreshSession() y reintentar la request una sola vez; si devuelve false → /login.
// Antes de reabrir un EventSource cerrado (session_expired o corte), llamar a refreshSession().
```

La promesa compartida agrupa los `401` de una pestaña, y el lock serializa entre pestañas: como las cookies se comparten, la segunda pestaña ya envía el refresh nuevo y hace una rotación normal. La gracia de 10 s cubre las requests que ya estaban en vuelo con el token anterior: reciben sólo un access nuevo, y no es un error.

## 5. Claves

| Estado | En el JWKS | Valida | Firma | `private_ref` |
|---|---|---|---|---|
| `next` | ✅ | ❌ | ❌ | cargada al arrancar |
| `active` (una sola, índice único parcial) | ✅ | ✅ | ✅ | cargada al arrancar |
| `retiring` | ✅ | ✅ | ❌ | puede seguir |
| `retired` | ❌ | ❌ | ❌ | nula, parámetro borrado |
| `compromised` | ❌ | ❌ | ❌ | nula, parámetro borrado |

- La promoción `next → active` (y `active → retiring`) va en una transacción, primero la anterior.
- Tras registrar una `next` hay que reiniciar la API para que cargue su privada antes de promoverla. El procedimiento completo (rotación y compromiso) está en el runbook; no lo dupliques acá.

## 6. Observabilidad

Logs JSON con `request_id`, `user_id`, `sid` y motivo: `login.failure` (motivo interno), `account.locked`, `refresh.reuse_detected`, `refresh.grace`, `session.revoked` (motivo), `csrf.rejected`, `jwt.rejected` (tipo de falla, sin el token), `signing_key.status_changed`. Nada de tokens, hashes, cookies ni contraseñas. Una tabla de auditoría de autenticación es evolución (ADR-0048 §8), no la inventes en `T12`.

Métricas útiles: familias activas, refresh por minuto, reutilizaciones (cada una es una alerta), `401` por `exp` frente a firma inválida, `403` de `Origin`, latencia de la comprobación crítica.

## 7. Pruebas

Los casos normativos son `AUTH-01`, `SES-01`, `SES-02`, `JWT-01` y `CSRF-01` de [`docs/testing.md`](../../../docs/testing.md). Además:

| Caso | Esperado |
|---|---|
| Algoritmo | token con `alg: none`, `HS256` firmado con la pública como secreto o `ES256` → `401` |
| `kid` | desconocido → recarga una vez y `401`; de una clave `next` → `401` |
| Gracia | dos `POST /auth/refresh` con el mismo token separados < 10 s (requests en vuelo) → el segundo recibe sólo access y no revoca |
| Concurrencia | dos rotaciones simultáneas en dos conexiones → un solo hijo (`parent_id` único) |
| Reutilización | token rotado presentado a los 11 s → `401`, familia revocada **persistida**, cookies borradas |
| Precedencia | request con `Authorization` válido y cookie de otro usuario → gana el Bearer; sin `Origin` → no `403` |
| Rol rebajado | lectura no crítica con el access viejo → `200` hasta `exp`; mutación → `401` |
| Privada ausente | API sin la privada de la `active` → login y refresh `503` |
| Logout | access vencido o familia ya revocada → `204` y cookies borradas |

Usá un reloj inyectable para vencimientos y gracia; nunca `sleep`. Las pruebas de repositorio corren contra PostgreSQL 17 real (`-m postgres`), con dos conexiones para la concurrencia.

## 8. Antipatrones

`alg` tomado del token o `none` aceptado · HS256 o un secreto compartido · clave privada en el repo, la base, la imagen o un log · `INSERT`/`UPDATE` sobre `signing_keys` desde la API · validar con una clave `next` o `compromised` · access de horas · email, nombre o permisos por objeto en el payload · refresh como JWT o sin estado · refresh sin rotar o sin detección de reutilización · gracia que devuelve un refresh nuevo por un token ya usado · revocación por reutilización que se pierde en un rollback · absoluto que se extiende al rotar · tokens en `localStorage`, `sessionStorage`, estado de React o memoria JS · refresh con `Path=/` · Next que guarda, decodifica o reenvía el refresh · mutaciones desde Server Actions hacia la API · relajar la guarda de `Origin` · `Origin` deducido de `Host` · caché en la comprobación crítica · consulta síncrona a la base dentro del event loop del SSE · logout que sólo borra la cookie · logout que falla con `401` y deja las cookies · cambio de rol sin `security_version++` en la misma transacción · `vaaet_session` o la tabla `sessions` de vuelta.

## 9. Disparadores de evolución (cada uno con ADR o ticket)

| Disparador | Diseño a evaluar |
|---|---|
| Una segunda API o servicio validador | consumir el JWKS con `aud` propia; separar el emisor si hace falta |
| Cliente móvil o CLI | login y refresh con tokens en el cuerpo, almacenamiento en Keychain/Keystore o keyring; DPoP para clientes públicos |
| SSO o login institucional | adaptador OIDC del puerto `Authenticator`, identidad `(issuer, subject)` |
| Segundo factor o reautenticación para `users:manage`/`demo:shutdown` | claims `amr`/`auth_time` y step-up |
| Pase a producción | limitación por IP además del bloqueo por cuenta (requisito previo de ADR-0048 §7) |
| Auditoría persistente | tabla de eventos de autenticación |
| Roles editables o permisos por objeto | ADR nuevo sobre ADR-0046 §3 |
