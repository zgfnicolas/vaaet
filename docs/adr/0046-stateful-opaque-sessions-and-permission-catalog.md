# ADR-0046 — Sesiones opacas con estado y catálogo de permisos

- Estado: Aceptada (el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-06
- Decisor: Facundo Nicolás González
- Complementa: ADR-0040 (RBAC de 6 roles) y ADR-0044 (arquitectura interna)
- Precisa o reemplaza en parte, sin modificar los ADR anteriores:
  - ADR-0044 §7, viñeta «Sesión»: se reemplaza el JWT por una sesión opaca con estado.
  - ADR-0043 §«Secretos»: desaparece el secreto JWT.

## Contexto

ADR-0044 §7 decidió un JWT HS256 de 8 h en la cookie `HttpOnly` `vaaet_session`, revocable sólo en bloque con `users.token_version`. Con ese diseño:
- no hay logout del lado del servidor;
- no se puede cerrar una sesión puntual;
- un cambio de rol recién se aplica cuando se emite un token nuevo.

Además, la matriz de [`roles.md`](../roles.md) describe acciones por rol, pero no existe un catálogo de permisos que los endpoints puedan exigir.

La aplicación es first-party y same-origin: Next.js y la API comparten origen a través de Caddy o de los `rewrites`. Hay una sola API con PostgreSQL al lado y ningún proveedor de identidad externo. En ese contexto, la ventaja del JWT (validar sin consultar una base) no se aprovecha, y su costo (gestión de clave, revocación diferida) sí.

## Opciones consideradas

1. Sesión opaca con estado en `postgres-oltp` y permisos como catálogo en código *(elegida)*.
2. Access JWT corto con refresh token opaco rotado. Descartada: suma rotación de claves, detección de reuso y una ventana en la que un token revocado sigue siendo válido, sin una ganancia medible con una sola API.
3. BFF con almacén de tokens en Next.js. Descartada: sólo se justifica con un proveedor de identidad externo y contradice ADR-0040/0044, porque Next no accede a bases ni guarda secretos.
4. Tablas de roles y permisos editables. Descartada: no hay una pantalla para editarlos, los roles los fija ADR-0040 y cambiarlos requiere un ADR. Sumarían superficie de ataque sin un caso de uso.

## Decisión

### 1. Sesión opaca con estado

- **Cookie**: `vaaet_session`. Contiene un token aleatorio de 256 bits (`secrets.token_urlsafe(32)`) y lleva `HttpOnly`, `SameSite=Lax`, `Path=/` y `Secure` en `demo`. La emite sólo la API; ni el JavaScript del navegador ni Next.js pueden leerla o generarla.
- **Tabla `sessions`** en `postgres-oltp`, en el mismo schema que `users` (lo fija `T12`). `vaaet_app_runtime_role` tiene `SELECT`, `INSERT` y `UPDATE` sobre `users` y `sessions`, y `DELETE` sólo sobre `sessions`, para la purga. Columnas:
  - `id`, `user_id`;
  - `token_hash`: SHA-256 del token, único. El token en claro no se guarda nunca;
  - `created_at`, `last_seen_at`;
  - `idle_expires_at`, `absolute_expires_at`;
  - `revoked_at`, `revoked_reason`;
  - `user_agent`, `ip`.
- **Validación**: en cada request la API busca la sesión por `token_hash` y exige que no esté revocada ni vencida y que el usuario siga activo. Si falla, responde `401`.
- **Vencimientos**:
  - por inactividad: **60 min**. `last_seen_at` e `idle_expires_at` se renuevan como máximo una vez por minuto, con `idle_expires_at = min(ahora + 60 min, absolute_expires_at)`;
  - absoluto: **8 h**, que nunca se extiende.
- **SSE**: un stream abierto es una sola request larga.
  - La API revalida la sesión en cada heartbeat (cada 15 s, ADR-0044 §6). Si está revocada o vencida, emite un evento `session_expired` y cierra el stream; el cliente redirige a `/login`.
  - Un stream abierto cuenta como actividad: el heartbeat renueva la inactividad con el mismo throttling, para que un `operator` que sólo mira el monitoreo no pierda la sesión. El vencimiento absoluto de 8 h sigue aplicando.
- **Rotación y revocación**:
  - el login crea siempre una sesión nueva (contra fijación de sesión);
  - el logout marca `revoked_at` y borra la cookie;
  - cambiar el rol o desactivar la cuenta revoca todas las sesiones del usuario;
  - cambiar la propia contraseña revoca todas las demás sesiones y rota la actual (sesión nueva y cookie nueva).

  La revocación es inmediata, también para streams SSE abiertos (a más tardar en el siguiente heartbeat).
- **Purga**: el worker elimina periódicamente las sesiones vencidas o revocadas con más de 30 días. `ip` y `user_agent` son datos personales: sólo se usan para que el usuario reconozca sus sesiones y para auditoría, y no se conservan más allá de esa purga.
- **Se eliminan** `users.token_version` y el secreto JWT. Sin firma, no hay clave que rotar ni que filtrar.
- **CSRF**:
  - `SameSite=Lax`;
  - toda request mutante (`POST`, `PUT`, `PATCH`, `DELETE`), incluido el login, se rechaza con `403` si `Origin` falta o no coincide con el origen público;
  - ningún `GET` muta estado.
- **Login**:
  - contraseñas con `Argon2id`;
  - respuesta genérica ante credenciales inválidas, usuario inexistente o cuenta bloqueada. Para no revelar si una cuenta existe, se verifica igual contra un hash Argon2id ficticio, de modo que el tiempo de respuesta sea equivalente;
  - bloqueo temporal por cuenta: **5 fallos consecutivos → 15 min** (`users.failed_login_count`, `users.locked_until`). Un login exitoso reinicia el contador.
  - Riesgo aceptado: un tercero puede bloquear una cuenta a propósito durante 15 min. A la escala de la demo no se agrega limitación por IP; si hiciera falta, se decide con un ADR nuevo.

### 2. Next.js como frontend del mismo origen

Sin cambios respecto de ADR-0044 §7:
- el navegador llama a `/api/v1` en el mismo origen;
- los Server Components reenvían la cookie a la URL interna de la API;
- el middleware de Next sólo verifica que la cookie exista;
- el rol y los permisos efectivos salen de `GET /api/v1/auth/me`, y las guardas de la interfaz son sólo UX.

Así se cumple el objetivo de un BFF (el navegador nunca toca credenciales y habla con un único backend de su origen) sin un almacén de tokens en Next.

### 3. Roles como enum y permisos como catálogo en código

- **Roles**: `users.role` con un `CHECK` sobre los 6 valores de ADR-0040. Se elige `CHECK` en lugar de `ENUM` de PostgreSQL porque se migra más fácil. Cada usuario tiene un único rol.
- **Permisos**: un `StrEnum` `Permission` en `vaaet_api.core.security`, con el mapeo rol → permisos versionado en código. El catálogo y el mapeo publicados viven en [`roles.md`](../roles.md) §5, que sigue siendo la única fuente.
- **Endpoints**: declaran `require(Permission.X)`, nunca un rol, y fallan cerrados con `403`. Un test compara el mapeo en código con `roles.md`.

### 4. Endpoints de sesión

| Endpoint | Permiso | Efecto |
|---|---|---|
| `POST /api/v1/auth/login` | público | Crea la sesión y emite la cookie |
| `POST /api/v1/auth/logout` | sesión válida | Revoca la sesión actual y borra la cookie |
| `GET /api/v1/auth/me` | sesión válida | Usuario, rol y permisos efectivos |
| `GET /api/v1/auth/sessions` | sesión válida | Sesiones activas propias |
| `DELETE /api/v1/auth/sessions/{id}` | sesión válida | Revoca una sesión propia |
| `DELETE /api/v1/users/{id}/sessions` | `users:manage` | Revoca todas las sesiones de otra cuenta |

## Motivos

- Es el esquema que recomienda la *Session Management Cheat Sheet* de OWASP para aplicaciones web first-party: un identificador aleatorio en una cookie `HttpOnly`/`Secure`/`SameSite`, vencimientos por inactividad y absoluto, regeneración al iniciar sesión e invalidación del lado del servidor.
- La revocación inmediata y la sesión por dispositivo se resuelven con una consulta indexada por request. Con una sola API y PostgreSQL al lado, su costo es despreciable.
- Exigir permisos, y no roles, da granularidad sin introducir tablas editables ni una interfaz de administración de permisos.

## Consecuencias

- (+) Logout real, cierre de sesiones puntuales, cambio de rol aplicado en el siguiente request y auditoría de sesiones por usuario.
- (+) Desaparecen el secreto JWT y su rotación.
- (−) Cada request consulta `sessions`, y la renovación por inactividad escribe como máximo una vez por minuto por sesión.
- (−) Si en el futuro hubiera varias APIs o un proveedor de identidad externo, habría que revisar esta decisión con un ADR nuevo.
- Las migraciones (`T12`) y la implementación (`T20`, `T31`, `T37`) aplican esta decisión; este ADR no crea tablas.
