---
name: auth-django-sessions-bff-python-ts
description: Diseñar, implementar, probar y revisar la autenticación de VAAET según ADR-0049 — sesión opaca de Django como BFF del mismo origen para la SPA React, cookie __Host-vaaet_session (HttpOnly, Secure, SameSite=Strict) con modelo de sesión propio en PostgreSQL (esquema vaaet_web, user_id, created_at, last_activity, ip, user_agent), 60 min de inactividad y 8 h absolutas verificadas en el servidor, rotación del id en login(), revocación inmediata borrando filas (logout, cambio de rol, desactivación, reset), CSRF de Django con cookie __Host-vaaet_csrf legible por JS y header X-CSRFToken más Origin contra CSRF_TRUSTED_ORIGINS, sin CORS, endpoints /api/v1/auth/{csrf,login,logout,me,sessions}, heartbeat SSE que comprueba la sesión cada 15 s, purga desde el login (como máximo una vez por hora) con advisory lock, SECRET_KEY como archivo montado con SECRET_KEY_FALLBACKS, adaptador de la SPA (credentials same-origin, X-CSRFToken, 401 → /login con next validado), y las costuras reservadas: JWT EdDSA interno o para clientes no navegador (ADR-0048 §1–§3 como referencia) y OIDC con Keycloak o Cognito como backend de Django con tokens en la sesión del servidor. Usala siempre que se toquen sesiones, cookies, login, logout, CSRF, Origin, SESSION_*/CSRF_* de settings, SSE autenticado, /auth/me, las guardas de la SPA, la SECRET_KEY, o se proponga JWT, refresh, OIDC, SSO, Keycloak, Cognito, Better Auth, MFA o Redis para sesiones, aunque no se diga "sesión".
---

# Autenticación de VAAET con sesiones de Django (BFF del mismo origen)

Guía operativa para agentes, derivada de SKL-AUTH-HYBRID-001 y de la sección «Django como BFF» de SKL-DJANGO-ARCH-001, adaptada a [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md). Si discrepan, manda el ADR. Cuentas, contraseñas, bloqueo y permisos: `auth-accounts-passwords-authorization-python-ts`. Estructura de Django: `django-web-architecture-patterns-python`.

## 0. Estado y condiciones de uso

- Decisión aceptada; implementación en `T20` (API), `T31` (login y guardas de la SPA) y `T37` (pantalla de sesiones propias). `vaaet-app/` no tiene código hasta entonces.
- Sin dependencias extra para sesiones y CSRF: son de Django. `django-axes` y `argon2-cffi` (cuentas) requieren aprobación en `T20`. **PyJWT, `django-allauth`, `mozilla-django-oidc`, `django-redis` y `httpx` no se agregan** hasta su disparador (§8).

### Qué se adoptó del esquema híbrido genérico y qué no

| Pieza genérica | En VAAET |
|---|---|
| Navegador con cookie de sesión opaca, nunca un JWT | **Sí**: sesión de Django, `HttpOnly`, `Secure`, `SameSite=Strict` |
| Django como BFF | **Sí**, pero la API es el mismo Django: no hay proxy hacia otros servicios hasta L4 |
| `django-cors-headers` | **No**: mismo origen (Caddy o proxy de Vite) |
| Redis como store de sesiones | **No**: PostgreSQL; Redis con disparador medido |
| JWT internos (variante A) o tokens de proveedor (variante B) | **Reservado** con disparador (§8) |
| `simplejwt` para móviles | **No**: si llega un cliente no navegador, el diseño es el de ADR-0048 §2–§3 con PyJWT y Ninja |

## 1. Reglas duras

- El navegador sólo tiene la cookie de sesión (`HttpOnly`) y la cookie CSRF. Nada de tokens en `localStorage`, `sessionStorage`, memoria JS ni estado de React.
- La sesión se valida **en cada request contra la base**: la fila existe, no venció por inactividad ni por absoluto, y el usuario está activo. Sin caché.
- `login()` siempre (rota el id). Nunca se reutiliza una sesión anónima como autenticada.
- Revocar = **borrar filas** en la misma transacción que el cambio que la causa (rol, desactivación, reset).
- Toda mutación exige token CSRF válido **y** `Origin` igual al origen público. Nunca `csrf_exempt` en `/api/`.
- `SECRET_KEY` sólo como archivo montado; nunca en variables de entorno, imagen, repo ni logs.
- Ids de sesión, tokens CSRF y contraseñas nunca en logs, errores ni métricas.

## 2. Dónde vive cada pieza

| Pieza | Lugar |
|---|---|
| Modelo `Session` propio y `SessionStore` | `vaaet_api/accounts/models.py`, `accounts/session_store.py` (esquema `vaaet_web`) |
| Middleware de vencimientos y `last_activity` | `accounts/middleware.py` |
| Endpoints de auth | `accounts/api.py` → `accounts/services.py` |
| `require(Permission.X)` y principal | `platform/security.py` (lee `request.user`) |
| Purga de sesiones vencidas | `accounts/services.py`, ejecutada desde el login como máximo una vez por hora con advisory lock (sin hilos ni tareas en segundo plano) |
| Settings de cookies y CSRF | `config/settings.py` |
| Adaptador de la SPA | `vaaet-app/web/src/shared/api/` |
| Procedimiento de rotación y compromiso de la `SECRET_KEY` | [runbook AWS](../../../docs/operations/aws-temporary-demo-runbook.md#secret_key-de-django) |

Código de referencia: [`references/django-sessions.md`](references/django-sessions.md).

## 3. Flujos

**Arranque de la SPA**: `GET /api/v1/auth/csrf` (`204`, deja `__Host-vaaet_csrf`) → `GET /api/v1/auth/me`: `200` con usuario, rol y permisos, o `401` → pantalla de login.

**Login** (`POST /api/v1/auth/login`, con CSRF, y el login de `/ops/`, que delega en el mismo service): `authenticate()` (Argon2, axes) → si falla o la cuenta está bloqueada, el mismo `401` con `code = "invalid_credentials"` (ADR-0051 §2) → si pasa, `login()` rota el id, guarda `ip`, `user_agent`, `created_at` y `last_activity`, y responde `200` con el mismo cuerpo de `/me`. Django rota también el token CSRF: la SPA lo vuelve a leer de la cookie.

**Request autenticado**: middleware de sesión → middleware de vencimientos (inactividad 60 min, absoluto 8 h; si venció, borra la fila y sigue como anónimo) → marca `must_change_password` (si está activa, `403 password_change_required` salvo `auth/me`, `auth/password` y `auth/logout`; ADR-0051 §1) → `require()` → `401` sin sesión, `403` sin permiso.

**Logout** (`POST /api/v1/auth/logout`, con CSRF): `logout()` borra la fila y la cookie; `204` aunque la sesión ya no exista.

**Sesiones propias**: `GET /api/v1/auth/sessions` lista las del usuario (marca la actual); `DELETE /api/v1/auth/sessions/{id}` borra una propia (otra → `404`). El id expuesto es un identificador opaco derivado (hash), nunca la `session_key`.

**Cambio de la propia contraseña**: `POST /api/v1/auth/password` (CSRF) verifica la actual, valida la nueva, llama a `update_session_auth_hash` (la sesión actual sigue viva con id nuevo) y borra las demás sesiones del usuario en la misma transacción (ADR-0049 §6).

**Cambio de rol, desactivación o reset** (admin `/ops/`): el service actualiza el usuario y borra **todas** sus sesiones en la misma transacción.

**SSE** (`GET /api/v1/events?topics=…`, ADR-0051 §5): se abre con sesión válida; cada 15 s **por reloj**, lleguen o no eventos, re-comprueba la sesión con `sync_to_async` y, como el stream abierto cuenta como actividad, renueva `last_activity` como máximo una vez por minuto (el tope de 8 h sigue; ADR-0051 §4), mediante una función de `accounts.services` que `config/` inyecta en `streams` (las apps no se importan entre sí). Si no vale, emite `session_expired` y cierra. La SPA, al recibirlo, vuelve a `/me` y de ahí a login.

## 4. Settings

```python
SESSION_ENGINE = "vaaet_api.accounts.session_store"
SESSION_COOKIE_NAME = "__Host-vaaet_session" if not DEBUG else "vaaet_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Strict"           # pasa a "Lax" sólo al adoptar OIDC (§8)
SESSION_COOKIE_PATH = "/"                     # requisito de __Host-; sin SESSION_COOKIE_DOMAIN
SESSION_COOKIE_AGE = 8 * 60 * 60              # tope de la cookie; el absoluto real lo controla el middleware
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SAVE_EVERY_REQUEST = False            # last_activity se toca como máximo una vez por minuto

CSRF_COOKIE_NAME = "__Host-vaaet_csrf" if not DEBUG else "vaaet_csrf"
CSRF_COOKIE_HTTPONLY = False                  # la SPA lo lee y lo copia en X-CSRFToken
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_HEADER_NAME = "HTTP_X_CSRFTOKEN"
CSRF_TRUSTED_ORIGINS = [settings.public_origin]
CSRF_USE_SESSIONS = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
# HSTS y CSP los emite Caddy (ADR-0049 §8); no los dupliques con valores distintos.
```

- Django ya compara `Origin` con `CSRF_TRUSTED_ORIGINS` en HTTPS. Para que el chequeo rija también en `dev` y cuando falte `Origin` en una mutación, se agrega un middleware propio que exige `Origin` presente y exacto en `POST/PUT/PATCH/DELETE` bajo `/api/` y `/ops/` (CSRF-01).
- Ninja: las rutas con autenticación por sesión deben conservar la verificación CSRF (`NinjaAPI(csrf=True)` o `django_auth` según la versión fijada en `T20`). Verificalo con un test, no por documentación.

## 5. SPA (React)

- El adaptador de `shared/api` usa `credentials: "same-origin"`, lee la cookie CSRF y agrega `X-CSRFToken` en toda mutación.
- Ante `401`: limpia la caché de TanStack Query y navega a `/login?next=<ruta>`; `next` se acepta sólo si es una ruta relativa que empieza con `/` y no con `//`.
- Ante `403`: vista de sin permiso; nunca reintenta.
- Las guardas de ruta y el menú usan los permisos de `/me`: son UX, la API decide.
- No hay refresh, renovación, Web Locks ni reintentos por credenciales: si la sesión venció, el usuario vuelve a iniciar sesión.

## 6. Observabilidad

- Log estructurado de login correcto, login fallido, bloqueo de axes, logout, revocación y `session_expired`, con `user_id` (o email normalizado sólo en fallidos, sin contraseña) y `request_id`; nunca el id de sesión.
- Métricas: logins fallidos por minuto y cuentas bloqueadas, para detectar fuerza bruta.

## 7. Pruebas

| Criterio (`docs/testing.md`) | Qué demuestra |
|---|---|
| AUTH-01 | Matriz de los 6 roles, `401` sin sesión, bloqueo tras 5 fallos con respuesta genérica, `/ops/` sólo `super_admin` |
| SES-01 | Inactividad 60 min y absoluto 8 h (con reloj controlado), sesión borrada que deja de valer en el siguiente request y en el heartbeat SSE, id nuevo tras login, logout idempotente, cambio de rol que borra todas las sesiones |
| CSRF-01 | Mutación sin token, con token inválido, sin `Origin` o con `Origin` ajeno → `403`; atributos de ambas cookies; sin cabeceras CORS |
| SES-02 | Listado y cierre sólo de sesiones propias; revocación desde `/ops/`; `401` en la SPA → `/login` con `next` validado |

- Los tests de CSRF usan `Client(enforce_csrf_checks=True)`; con el default, el test pasa aunque el CSRF no funcione (control negativo obligatorio).
- Integración contra PostgreSQL 17 real para la tabla de sesiones y la purga con advisory lock.

## 8. Costuras reservadas (cada una con su disparador y ADR)

| Disparador | Diseño | Referencia |
|---|---|---|
| Primer servicio interno consumido por HTTP | Django emite un JWT EdDSA de 1–2 min por llamada desde la sesión válida (`aud` = servicio, `sid` = hash de la sesión), JWKS en `/.well-known/jwks.json`, claves en `signing_keys` | ADR-0048 §1–§2, [`references/jwt-reserved.md`](references/jwt-reserved.md) |
| Primer cliente que no es navegador (móvil, CLI) | Access de 10 min + refresh opaco rotado por familias con detección de reutilización, por `Authorization: Bearer` | ADR-0048 §2–§3 |
| SSO institucional, Keycloak o Cognito | Backend OIDC de Django (Authorization Code + PKCE), tokens del proveedor en la sesión del servidor con renovación bajo lock, identidad `(issuer, subject)`, rol desde claim o grupo; cookie de sesión a `SameSite=Lax` | ADR-0049 §11 |
| Producción o exigencia de MFA | TOTP o passkeys obligatorios para `super_admin` y `admin` (vía `django-allauth` si se adopta) | ADR-0049 §11 |
| Latencia medida o más de un proceso web | Sesiones en Redis (`cached_db` o `cache`) | ADR-0049 §4 |
| Auditoría persistente | Tabla de eventos de autenticación | ADR-0049 §11 |

El navegador **no cambia** en ninguno de esos casos: sigue con la sesión de Django.

## 9. Antipatrones

JWT o refresh en el navegador · tokens en storage o memoria JS · `csrf_exempt` en `/api/` · `CSRF_COOKIE_HTTPONLY=True` (la SPA no puede leerlo y se termina desactivando el CSRF) · `SameSite=None` · `django-cors-headers` · `Origin` deducido de `Host` · confiar sólo en `SameSite` sin CSRF · sesión cacheada sin re-leer la base · `SESSION_SAVE_EVERY_REQUEST=True` (una escritura por request) · absoluto que se extiende con la actividad · login sin `login()` · logout que sólo borra la cookie · cambio de rol sin borrar sesiones en la misma transacción · `session_key` expuesta en `/sessions` o en logs · `SECRET_KEY` en variable de entorno o con default · rotar la `SECRET_KEY` comprometida con fallback · consulta síncrona a la base dentro del event loop del SSE · tests de CSRF con el cliente por defecto · reintroducir `security_version`, `refresh_token_families` o `signing_keys` sin su disparador.
