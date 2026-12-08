---
name: auth-stateful-sessions-bff-python-ts
description: Diseñar, implementar, probar y revisar las sesiones de VAAET según ADR-0046 — token opaco de 256 bits en la cookie vaaet_session (HttpOnly, SameSite=Lax, Secure en demo) con su SHA-256 en la tabla sessions de postgres-oltp, vencimientos de 60 min de inactividad (renovación como máximo una vez por minuto) y 8 h absolutas, sesión nueva en cada login, logout y revocación del lado del servidor (una, todas, por cambio de rol, desactivación o cambio de contraseña), revalidación en cada heartbeat SSE con session_expired, chequeo de Origin en toda request mutante, fail closed con 503, purga por el worker, endpoints /api/v1/auth/{login,logout,me,sessions}, y Next.js como frontend del mismo origen que cumple el objetivo de un BFF sin guardar tokens. Explica qué partes de un diseño genérico (JWT, refresh, BFF con almacén de tokens, OIDC, Redis, MongoDB, multi-tenant, móvil) no se adoptaron y qué disparadores exigen un ADR nuevo. Usala siempre que se toque la tabla sessions, el repositorio de sesiones (T12), la dependencia de sesión, login, logout, cookies, CSRF u Origin, SSE autenticado, /auth/me o las guardas de la web (T20, T31, T37), o se proponga JWT, refresh tokens, OAuth/OIDC, SSO o un BFF, aunque no se diga "sesión".
---

# Sesiones con estado en VAAET (ADR-0046)

Guía operativa para agentes, derivada de SKL-AUTH-STATEFUL-001 y recortada a lo que VAAET decidió. No reemplaza a [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md), ADR-0040, ADR-0044 §6–§7, [`roles.md`](../../../docs/roles.md), [`data-model.md`](../../../docs/data-model.md) ni a los issues `SPEC-06` (#51), `T12` (#69), `T20` (#77), `T31` (#88) y `T37` (#94): ante conflicto, mandan ellos.

Prioridades: seguridad → revocabilidad → correctitud → simplicidad operativa → UX → rendimiento.

Skill hermana: `auth-accounts-passwords-authorization-python-ts` (contraseñas, login, cuentas y permisos). Relacionadas: `layered-architecture-python-ts` (dónde vive cada pieza), `postgresql-engineering` (DDL y roles SQL), `typescript-engineering` (sesión en la web), `production-readiness-audit` (gate antes de la demo).

## 0. Estado y condiciones de uso

- **Decidido, no implementado.** `vaaet-app/` no existe y está bloqueado por el hook hasta `T20` (api) y `T30` (web). La migración y el repositorio de `sessions` son de `T12` y pasan por Alembic con plan aprobado (`CLAUDE.md`: migraciones y privilegios).
- La forma (cookie, columnas, vencimientos, endpoints, CSRF) está fijada por ADR-0046. **Cambiar cualquiera de esos valores es enmendar el ADR**, no un detalle de implementación.
- Cualquier librería nueva (por ejemplo, para cookies firmadas o CSRF) es una dependencia: requiere aprobación. Lo que sigue se resuelve con la stdlib (`secrets`, `hashlib`), FastAPI y SQLAlchemy.

### Qué se adoptó de un diseño genérico y qué no

| Tema genérico | En VAAET | Motivo |
|---|---|---|
| ID opaco ≥ 128 bits, hash en el store | ✅ 256 bits, SHA-256 en `sessions.token_hash` | ADR-0046 §1 |
| Store PostgreSQL | ✅ `postgres-oltp`, mismo schema que `users` (lo fija `T12`) | una sola API con PostgreSQL al lado |
| Redis / MongoDB como store | ❌ | no existen en el stack; agregarlos es dependencia + infraestructura |
| Timeouts idle + absoluto | ✅ 60 min / 8 h | ADR-0046 §1 |
| `security_version` en `users` | ❌ se revoca explícitamente cada sesión | ADR-0046 eliminó `token_version`; no reintroduzcas una columna equivalente |
| `amr`/`aal`, step-up, MFA | ❌ no hay segundo factor | fuera de alcance; disparador en §9 |
| JWT, refresh tokens, híbrido | ❌ descartado | ADR-0046, opción 2 |
| BFF con almacén de tokens | ❌ descartado | sólo tiene sentido con un IdP externo y contradice ADR-0040/0044 (opción 3) |
| OIDC / proveedor externo / SSO | ❌ | autenticación propia; disparador en §9 |
| Multi-tenant (`active_tenant_id`) | ❌ | un único despliegue, un rol por usuario |
| Prefijo `__Host-` | ⚠️ no decidido | ver §3 |
| CSRF con Fetch Metadata | ⚠️ capa extra opcional | lo obligatorio es `Origin` (§5) |
| Sesiones en apps móviles | ❌ no hay app móvil | — |

## 1. Reglas duras

1. **Token aleatorio de 256 bits** (`secrets.token_urlsafe(32)`), emitido **sólo por la API**. La base guarda `token_hash` (SHA-256, `UNIQUE`); el token en claro no se persiste ni se loguea nunca.
2. **Validación en cada request** del lado de la API: sesión existente, no revocada, `idle_expires_at > now()`, `absolute_expires_at > now()` y usuario activo. Si falla: `401` en `application/problem+json`.
3. **Inactividad 60 min, absoluto 8 h.** `last_seen_at`/`idle_expires_at` se renuevan como máximo una vez por minuto con `idle_expires_at = min(now + 60 min, absolute_expires_at)`. El absoluto **nunca** se extiende.
4. **Rotación**: el login crea siempre una sesión nueva (contra fijación), aunque la request traiga una cookie válida. Revocar esa sesión previa es una recomendación de esta skill (ADR-0046 sólo exige la sesión nueva); confirmala en el plan de `T20`.
5. **Revocación inmediata**:
   - logout → `revoked_at` en la sesión actual y cookie borrada;
   - cambio de rol o desactivación de la cuenta → todas las sesiones del usuario;
   - cambio de la propia contraseña → todas **las demás** sesiones, y la actual se rota (sesión nueva, cookie nueva).
6. **SSE**: la API revalida la sesión en cada heartbeat (15 s). Si dejó de valer, emite `session_expired` y cierra el stream. El heartbeat cuenta como actividad (con el mismo throttling); el absoluto de 8 h sigue aplicando.
7. **CSRF**: toda request `POST`/`PUT`/`PATCH`/`DELETE`, **incluido el login**, sin `Origin` o con un `Origin` distinto del origen público configurado → `403`. Ningún `GET` muta estado.
8. **Fail closed**: si `postgres-oltp` no responde al validar, `503`; nunca se deja pasar.
9. **Mínimo privilegio**: la API opera `users` y `sessions` con `vaaet_app_runtime_role` (`SELECT`/`INSERT`/`UPDATE` en ambas, `DELETE` sólo en `sessions` para la purga). Nunca el rol administrativo.
10. **Datos personales**: `ip` y `user_agent` sólo sirven para que el usuario reconozca sus sesiones y para auditoría; se borran con la purga (sesiones vencidas o revocadas hace más de 30 días).

## 2. Dónde vive cada pieza

Respetá las capas de ADR-0044 (`layered-architecture-python-ts`): la API no escribe SQL propio.

| Pieza | Lugar | Ticket |
|---|---|---|
| DDL de `sessions` y columnas de bloqueo en `users` | migración Alembic `0007+` en `vaaet-persistence` | `T12` |
| Repositorio: crear, buscar vigente por `token_hash`, renovar con tope, revocar una, revocar todas (opcionalmente salvo una), purgar | `vaaet_persistence` (funciones que reciben `Connection`) | `T12` |
| Generar token, hashear, armar/borrar cookie, dependencia `current_session`, chequeo de `Origin` | `vaaet_api.core.security` | `T20` |
| Login, logout, cambio de contraseña, listar/cerrar sesiones propias | `vaaet_api.auth` (`router` → `service`) | `T20` |
| Revocar sesiones ajenas | `DELETE /api/v1/users/{id}/sessions` con `users:manage` | `T20`, UI en `T37` |
| Purga periódica | worker (`vaaet_api.worker`) | `T20`/`T25` |
| `/login`, guardas por permiso, redirección ante `401` | `vaaet-app/web` | `T31` |

El esqueleto de código está en `references/fastapi-session.md`.

## 3. Cookie

```text
Set-Cookie: vaaet_session=<token>; HttpOnly; SameSite=Lax; Path=/; Secure (sólo en demo)
```

- Sin `Domain` (cookie del host exacto) y sin `Max-Age`/`Expires` salvo que se decida persistir entre reinicios del navegador; el vencimiento real lo controla la base.
- Ni el JavaScript del navegador ni Next.js la leen o la generan; Next sólo la **reenvía**.
- **`__Host-` no está decidido.** Endurece la cookie (obliga `Secure`, `Path=/` y sin `Domain`), pero exige `Secure` también en desarrollo y cambia el nombre fijado por el ADR. Si lo proponés, hacelo como enmienda de ADR-0046 y verificá que `http://localhost` de desarrollo lo acepte en los navegadores objetivo.
- `SameSite=Lax` permite llegar autenticado desde un enlace externo y bloquea la cookie en mutaciones cross-site; no reemplaza el chequeo de `Origin`.

## 4. Ciclo de vida

| Evento | Efecto en `sessions` | Cookie |
|---|---|---|
| Login exitoso | `INSERT` nueva; si llegó una cookie válida, `revoked_reason = 'rotated_on_login'` | nueva |
| Request autenticada | lectura; `UPDATE` de `last_seen_at`/`idle_expires_at` si pasó ≥ 1 min | — |
| Vencida (idle o absoluto) | se trata como inexistente (`401`); la purga la borra después | la web redirige a `/login` |
| Logout | `revoked_reason = 'logout'` | borrada |
| `DELETE /auth/sessions/{id}` | revoca **sólo si es del usuario**; si no, `404` (no revelar existencia) | — |
| Cambio de la propia contraseña | revoca las demás (`'password_changed'`) y rota la actual | nueva |
| Cambio de rol / desactivación | revoca todas (`'role_changed'` / `'user_disabled'`) | — |
| `DELETE /users/{id}/sessions` | revoca todas (`'admin_revoked'`) | — |
| Purga | `DELETE` de vencidas o revocadas hace > 30 días | — |

- Cambio de rol, desactivación y revocación deben ocurrir **en la misma transacción** que el cambio en `users`: si la revocación falla, el cambio de rol tampoco se confirma.
- `GET /auth/sessions` devuelve un identificador de la fila (`id`), nunca el token ni el hash, y marca cuál es la actual.
- Los motivos de la tabla son **sugeridos** (ADR-0046 no los enumera). Fijá un conjunto cerrado en `T12`, documentalo en el `COMMENT ON COLUMN` de `T12` y no inventes nuevos sin actualizarlo.

## 5. CSRF y el frontend del mismo origen

- **Regla del ADR**: mutante sin `Origin` o con `Origin` ≠ origen público → `403` (`application/problem+json`). El origen público es configuración de la API (no se deduce del header `Host`).
- `Sec-Fetch-Site` puede sumarse como capa extra (`same-origin` o `none`). Es una mejora menor; si se agrega, que sea **además** del chequeo de `Origin`, no en su lugar.
- **Ojo con Next.js** (a resolver en `SPEC-09`/`T31`): las mutaciones que Next reenvía desde el servidor (Server Actions, Route Handlers) salen con el `fetch` de Node, que **no** agrega `Origin`, y la API las rechazaría con `403`. Hay dos caminos:
  - el navegador llama directo a `/api/v1` del mismo origen (Caddy o `rewrites`), y entonces es el navegador el que pone `Origin`. Es lo más simple y lo que describe ADR-0044 §7;
  - o Next verifica el `Origin` de la request entrante y lo reenvía explícitamente.

  No resuelvas esto relajando el chequeo de la API.
- Next cumple el objetivo de un BFF sin almacén de tokens: el navegador nunca toca credenciales y habla con un único origen. El middleware de Next sólo verifica que la cookie exista; la autorización real es siempre de la API, y las guardas de la UI son UX.

## 6. Observabilidad

- Logs JSON con `request_id`, `user_id`, motivo y resultado: `session.created`, `session.revoked` (motivo), `session.expired`, `csrf.rejected`, `login.failure` (motivo interno, nunca expuesto). Nunca el token, el hash completo, la cookie ni la contraseña.
- **No hay tabla de eventos de auth decidida.** Si hace falta auditoría persistente de sesiones más allá de la propia `sessions`, es una tabla nueva (migración) que se propone en el plan de `T12`/`T20`.
- Métricas útiles: sesiones activas, revocaciones por motivo, `401` por vencimiento, `403` de `Origin` y latencia de la validación (una consulta indexada por request).

## 7. Pruebas (criterios de `T20`)

| Caso | Esperado |
|---|---|
| Fijación | cookie presente antes del login → después del login el token cambió y el viejo da `401` |
| Logout | reusar la cookie → `401` |
| Cambio de rol / desactivación | todas las sesiones del usuario dan `401` en el siguiente request |
| Cambio de contraseña | las demás sesiones dan `401`; la actual sigue con cookie nueva |
| Inactividad | sin actividad > 60 min → `401` |
| Absoluto | con actividad continua > 8 h → `401` |
| Throttling | dos requests dentro del mismo minuto → una sola escritura |
| SSE | sesión revocada con stream abierto → `session_expired` a más tardar en el siguiente heartbeat |
| `Origin` | mutante sin `Origin` o ajeno → `403`; mismo origen → OK; el login también |
| Sesión ajena | `DELETE /auth/sessions/{id}` de otro usuario → `404` y no la revoca (código recomendado por esta skill; `T20` no lo fija) |
| Store caído | base sin respuesta → `503`, nunca `200` |
| Purga | borra sólo vencidas o revocadas hace > 30 días |

Usá un reloj inyectable para los vencimientos; nunca `sleep`. Las pruebas del repositorio corren contra PostgreSQL 17 real (`-m postgres`).

## 8. Antipatrones

Token predecible, de menos de 256 bits o generado fuera de la API · token en claro en la base, en logs o en la URL · JWT o refresh "para no consultar la base" · `security_version`/`token_version` de vuelta · escribir `last_seen_at` en cada request · extender el absoluto · no rotar en el login · logout que sólo borra la cookie · cambio de rol sin revocar en la misma transacción · aceptar mutaciones sin `Origin` o deducir el origen del header `Host` · relajar el chequeo de `Origin` para que Next funcione · `GET` que muta · fail open si la base falla · tokens o datos de sesión en `localStorage` o en estado de React · autorización sólo en el middleware de Next · `SessionMiddleware` de Starlette (cookie firmada del lado del cliente) como sesión · conservar `ip`/`user_agent` más allá de la purga · revelar con `403` que existe una sesión ajena.

## 9. Disparadores para revisar ADR-0046

No adoptes ninguno de estos diseños sin un ADR nuevo:

| Disparador | Diseño a evaluar |
|---|---|
| Una segunda API o servicio que deba validar sesiones sin consultar `postgres-oltp` | access JWT corto + refresh opaco rotado |
| SSO institucional o login con un proveedor externo | la API como cliente OIDC confidencial (PKCE, `state`, `nonce`, identidad `(iss, sub)`) que crea **su** sesión; recién ahí podría justificarse un BFF con tokens del proveedor |
| Requisito de segundo factor o de reautenticación para acciones críticas (`users:manage`, `demo:shutdown`) | columnas `authenticated_at`/`amr` en `sessions` y step-up |
| Tráfico que haga de la validación por request un cuello de botella medido | caché con invalidación, antes que Redis |
| App móvil | token opaco en `Authorization: Bearer`, guardado en Keychain/Keystore |
