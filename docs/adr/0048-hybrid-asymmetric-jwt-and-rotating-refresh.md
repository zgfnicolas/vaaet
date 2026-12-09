# ADR-0048 — Autenticación híbrida: access JWT asimétrico y refresh opaco rotado

- Estado: Aceptada (implementación pendiente en `T12` y `T20`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-08
- Decisor: Facundo Nicolás González
- Complementa: ADR-0040 (RBAC de 6 roles) y ADR-0044 (arquitectura interna)
- Precisa o reemplaza en parte, sin modificar los ADR anteriores:
  - ADR-0046 §1 (sesión opaca, cookie, SSE, rotación, revocación, purga y CSRF) y §4 (endpoints): se reemplazan por este ADR, **salvo la viñeta «Login»** de §1, que sigue vigente con su riesgo aceptado (§7);
  - ADR-0046 §2 (Next.js como frontend): se precisa con el flujo de renovación de §4;
  - ADR-0046 §3 (roles y catálogo de permisos): **sigue vigente** sin cambios;
  - ADR-0043, viñeta «Secretos»: el secreto JWT pasa a ser la clave privada de firma;
  - ADR-0044 §7, viñeta «Sesión»: ya reemplazada por ADR-0046, ahora por este ADR; la topología del mismo origen suma la ruta del JWKS.

## Contexto

ADR-0046 eligió una sesión opaca con estado y descartó el modelo híbrido porque, con una sola API first-party, validar sin consultar la base no aporta. Esa evaluación sigue siendo correcta para la demo tal como está.

El objetivo cambió: la demo debe quedar preparada para pasar a producción y para crecer en arquitectura, con más de una API o servicio, clientes que no son navegador (móvil, CLI, integraciones) o un proveedor de identidad OIDC. Esos escenarios necesitan tokens que cualquier validador pueda verificar con una clave pública, sin compartir un secreto ni consultar la base del emisor.

Nada de autenticación está implementado (`T12`, `T20`, `T31` y `T37` siguen abiertos), así que cambiar ahora sólo cuesta documentación.

Restricciones que se mantienen:
- Next.js no accede a bases ni guarda secretos (ADR-0040/0044);
- topología del mismo origen con Caddy o los `rewrites` de Next;
- revocación inmediata en las operaciones críticas y en los streams SSE;
- plan Free de AWS para la demo (ADR-0043).

## Opciones consideradas

**Modelo**

1. Access JWT corto firmado con clave asimétrica y refresh opaco con estado, rotado y con detección de reutilización *(elegida)*.
2. Mantener la sesión opaca de ADR-0046. Descartada: cualquier validador adicional tendría que consultar la base de sesiones o un servicio de introspección, y habría que rediseñar la autenticación justo cuando aparezca ese validador.
3. JWT sin estado puro, sin refresh con estado. Descartada: no permite logout, revocación ni detección de robo.

**Emisor**

1. Módulo de autenticación dentro de la API FastAPI *(elegida)*.
2. Servicio de autenticación separado. Descartada por ahora: suma un servicio sin un segundo validador que lo justifique. La clave asimétrica permite separarlo después sin cambiar a los validadores.
3. Proveedor externo (Keycloak, Cognito, Auth0, Clerk) o una librería que convierte a Next.js en servidor de identidad (Better Auth). Descartada: pone datos personales en un tercero o rompe la frontera de ADR-0040/0044, y la autorización igual queda del lado de VAAET. Queda prevista como adaptador OIDC (§8).

**Algoritmo**

1. EdDSA (Ed25519) *(elegida)*.
2. HS256. Descartada: quien puede verificar puede falsificar, y la rotación exige coordinar el secreto en todos los validadores.
3. RS256 o ES256. Descartadas como default: tokens o claves más grandes sin una ventaja que se necesite. ES256 queda como alternativa sólo si una herramienta futura no soporta EdDSA, con un ADR que lo registre.

**Transporte en el navegador**

1. Ambos tokens en cookies `HttpOnly` emitidas por la API, sin almacén de tokens en Next *(elegida)*.
2. Semi-BFF con el access en memoria JS. Descartada: expone el access a XSS, un retroceso frente a ADR-0046.
3. BFF completo con tokens guardados en Next. Descartada: Next guardaría secretos (ADR-0040/0044).

**Roles y permisos**

1. Mantener los 6 roles como `CHECK` y el catálogo de permisos en código (ADR-0046 §3) *(elegida)*.
2. Tablas de roles y permisos editables. Descartada por ahora: no hay pantalla ni caso de uso; si aparece, se decide con un ADR nuevo.

## Decisión

### 1. Emisor, firma y claves

- **Emisor**: un módulo de autenticación de `vaaet_api`, ubicado según ADR-0044 §5. `iss` es el origen público de la aplicación.
- **Firma**: EdDSA (Ed25519). Nunca HS256 ni `none`.
- **Clave privada**: nunca en Git, en la base ni en imágenes.
  - en la demo AWS, en SSM Parameter Store `SecureString` de nivel estándar, junto a los demás secretos de ADR-0043;
  - en desarrollo, un archivo local ignorado por Git, referenciado por configuración.
- **Tabla `signing_keys`** en `postgres-oltp`:
  - `kid` (clave primaria), `alg` (`CHECK (alg = 'EdDSA')`), `public_jwk`;
  - `private_ref`: nombre del parámetro SSM o del archivo, nunca su contenido. Queda nulo cuando la clave pasa a `retired` o `compromised` y se borra el parámetro;
  - `status` con `CHECK` sobre `next`, `active`, `retiring`, `retired` y `compromised`;
  - `created_at`, `activated_at`, `retired_at`;
  - **índice único parcial** sobre `status` donde `status = 'active'`: nunca hay dos claves activas.
- **Quién escribe las claves**: `vaaet_app_runtime_role` (API y worker) tiene **sólo `SELECT`** sobre `signing_keys`. Las claves las registra y cambia de estado un comando operativo que corre con la identidad administrativa, fuera de la API, como Alembic. Así, comprometer la API no permite publicar una clave propia.
- **Promoción atómica**: el paso de `next` a `active` y el de la anterior a `retiring` ocurren en una sola transacción, primero la anterior y después la nueva, para no violar el índice ni dejar el sistema sin clave activa.
- **Material privado en la API**: al arrancar, la API carga las claves privadas de las claves `next` y `active` (desde el archivo o el parámetro que indica `private_ref`) y firma sólo con la `active`. Si no tiene la privada de la clave `active`, el login y el refresh responden `503` (falla cerrada). Por eso, después de registrar una clave `next` se reinicia la API antes de promoverla.
- **Validación interna**: la API valida sólo con las claves en estado `active` o `retiring`, nunca `next`, `retired` ni `compromised`. Las lee de `signing_keys` y las guarda en memoria como máximo 60 s; ante un `kid` desconocido, recarga una vez. Una clave marcada `compromised` deja de aceptarse sola en 60 s como máximo; reiniciar la API lo hace inmediato.
- **JWKS**: `GET /.well-known/jwks.json`, público, con `Cache-Control: max-age=300`, publica las claves `next`, `active` y `retiring`. Caddy y los `rewrites` de Next enrutan esa ruta a la API, y el `matcher` del middleware de Next la excluye.
- **Rotación**: `next` → (esperar más que el caché del JWKS) → `active`, y la anterior pasa a `retiring` → (esperar más que el TTL del access) → `retired`. Se hace cada 6 meses o ante sospecha.
- **Compromiso**: la clave pasa a `compromised`, sale del JWKS y se activa una nueva. La API la deja de aceptar en 60 s como máximo y se reinicia igual, para cargar la privada nueva. Un validador externo deja de aceptarla cuando vence su caché del JWKS (hasta 5 min), y ante un `kid` desconocido, como el de la clave nueva activada sin pasar por `next`, debe recargar el JWKS. Las sesiones siguen vivas porque el refresh no depende de la clave de firma. El procedimiento operativo vive en el [runbook de la demo AWS](../operations/aws-temporary-demo-runbook.md#clave-de-firma-de-la-autenticación).

### 2. Access token

- JWT con encabezado `typ: at+jwt` y `kid`. TTL de **10 min**, acotado al vencimiento de la familia: `exp = min(ahora + 10 min, absolute_expires_at)`.
- Claims:
  - `iss`, `sub` (UUID del usuario, nunca el email), `aud` (`vaaet-api`);
  - `exp`, `iat`, `nbf`, `jti`;
  - `sid`: el `id` de la familia de refresh (la «sesión»);
  - `ver`: `users.security_version` al emitir;
  - `role`: uno de los 6 roles de ADR-0040.
- **No incluye** email, nombre, datos personales ni permisos por objeto. Los permisos efectivos se derivan del rol con el catálogo en código (ADR-0046 §3).
- **Validación**: algoritmos en allowlist (nunca el `alg` del token), `iss`, `aud` y `typ` exactos, `exp` y `nbf` con tolerancia de reloj de 30 s, y `kid` conocido. Un token inválido devuelve `401`; un token válido sin permiso, `403`.

### 3. Refresh token

- Opaco, aleatorio de 256 bits (`secrets.token_urlsafe(32)`), guardado como SHA-256. El token en claro no se guarda nunca.
- **Familia** = un login en un dispositivo. Reemplaza a la «sesión» de ADR-0046. En la interfaz y en los endpoints se sigue llamando «sesión».
- **Validez**: la gobierna la familia. Un refresh es válido sólo si es el último de su familia (`used_at` nulo), la familia no está revocada ni vencida, el usuario sigue activo y su `security_version` coincide con la de la familia. La revocación explícita de familias es el mecanismo principal; la comparación de versión es una segunda barrera ante una revocación incompleta.
- **Rotación**, en una sola transacción:
  1. bloquear la fila de la familia con `SELECT … FOR UPDATE` y después la del token por `token_hash`;
  2. comprobar `used_at IS NULL`;
  3. marcar `used_at`, insertar el token hijo y completar `replaced_by`.

  Un índice único sobre `refresh_tokens.parent_id` impide dos hijos del mismo token aunque falle el bloqueo.
- **Requests concurrentes**: dos pestañas o varias requests pueden presentar el mismo refresh antes de recibir la cookie nueva.
  - el cliente web serializa la renovación entre pestañas con la Web Locks API y hace un solo refresh en vuelo;
  - además hay una **gracia de 10 s**: si llega un token ya rotado hace menos de 10 s y su hijo todavía no se usó, la API emite sólo un access nuevo y no toca la cookie del refresh, porque el navegador ya recibió el hijo en la respuesta anterior.
- **Reutilización**: fuera de esa gracia, presentar un token ya rotado revoca la familia completa con motivo `reuse_detected`. La revocación se confirma aunque la respuesta sea `401`, y se registra un evento de seguridad (ver «Eventos»).
  - Riesgo aceptado: si se pierde la respuesta de un refresh y el cliente reintenta pasada la gracia, la familia se revoca y el usuario vuelve a `/login`.
- **Vencimientos** (los mismos de ADR-0046):
  - por inactividad: **60 min**. Cada refresh la renueva, y también el heartbeat SSE, como máximo una vez por minuto, con `idle_expires_at = min(ahora + 60 min, absolute_expires_at)`. El heartbeat hace un `UPDATE` simple de `last_used_at` e `idle_expires_at`, sin el bloqueo de la rotación;
  - absoluto: **8 h**, que nunca se extiende.
- **Tablas** en `postgres-oltp`, en el schema de `users` (lo fija `T12`), que reemplazan a `sessions`:
  - `refresh_token_families`: `id`, `user_id`, `security_version`, `created_at` (momento del login), `last_used_at`, `idle_expires_at`, `absolute_expires_at`, `revoked_at`, `revoked_reason`, `user_agent`, `ip`.
    - `revoked_reason` con `CHECK` sobre `logout`, `user_revoked`, `admin_revoked`, `security_version_changed`, `password_changed` y `reuse_detected`.
  - `refresh_tokens`: `id`, `family_id`, `token_hash` único, `parent_id` único, `created_at`, `used_at`, `replaced_by`.
  - Claves foráneas:
    - `refresh_tokens.family_id` con `ON DELETE CASCADE`: un token no existe sin su familia, y la purga borra ambos en una sola sentencia;
    - `parent_id` y `replaced_by` con `ON DELETE SET NULL`;
    - `refresh_token_families.user_id` con `ON DELETE RESTRICT`. Las cuentas se desactivan, no se borran; borrar una exige purgar antes sus familias.
  - Los índices (por usuario, por vencimiento para la purga y por familia) los fija `T12`.
- **`users.security_version`** (entero, empieza en 1) vuelve al modelo. Se incrementa al cambiar el rol o la contraseña, al desactivar la cuenta y al restablecer la contraseña desde administración.
- **Privilegios** de `vaaet_app_runtime_role`:
  - `SELECT`, `INSERT` y `UPDATE` sobre `users`, `refresh_token_families` y `refresh_tokens`; `T12` evalúa conceder el `UPDATE` de `users` por columna;
  - `DELETE` sólo sobre las dos tablas de refresh, para la purga;
  - `SELECT` sobre `signing_keys` (§1).
  - Riesgo aceptado, como en ADR-0046: el rol lo comparten la API y el worker, así que la API también podría borrar familias. Los eventos de seguridad quedan además en los logs.
- **Purga**: el worker elimina las familias vencidas o revocadas con más de 30 días, con sus tokens. `ip` y `user_agent` son datos personales: sólo sirven para que el usuario reconozca sus sesiones y para auditoría, y no se conservan más allá de esa purga.

### 4. Navegador: cookies emitidas por la API

El JavaScript del navegador nunca ve un token, y Next.js no los guarda.

| Cookie | Contenido | Atributos |
|---|---|---|
| `__Host-vaaet_at` | Access JWT | `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`, sin `Domain` |
| `__Secure-vaaet_rt` | Refresh opaco | `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/api/v1/auth/refresh`, sin `Domain` (host-only) |

- **Duración de las cookies**: en ambas, `Max-Age` es el tiempo que le queda a la familia hasta `absolute_expires_at`, recalculado en cada refresh. El token del access vence antes, por su `exp`. Así, la ausencia de la cookie significa «sin sesión» y un `401` con la cookie presente significa «renovar».
- El refresh sólo viaja a `/api/v1/auth/refresh`: ni a Next ni al resto de la API. Ninguna otra ruta comparte ese prefijo.
- En el perfil `dev` sin TLS, las cookies se llaman `vaaet_at` y `vaaet_rt` y no llevan `Secure`. Los prefijos `__Host-` y `__Secure-` son obligatorios en `demo` y en producción.
- Con `SameSite=Strict`, al entrar desde un enlace externo el navegador no envía las cookies en la primera navegación, y la aplicación muestra `/login` aunque haya sesión. Se acepta como costo de UX.
- **Next.js como frontend del mismo origen** (sin cambios en la frontera):
  - el middleware sólo verifica que exista la cookie del access; si falta, redirige a `/login`. Es una guarda de UX, no de seguridad;
  - los Server Components reenvían la cookie del access, la única que reciben, a la URL interna de la API. Ante un `401`, redirigen **una sola vez** a una ruta cliente que hace un `POST /api/v1/auth/refresh` y vuelve a la página original.
    - la ruta de retorno se valida como ruta relativa del mismo origen, para evitar redirecciones abiertas;
    - si el refresh falla, o si la página vuelve a recibir `401` después de renovar, se va a `/login`;
  - el cliente del navegador, ante un `401`, renueva (con el bloqueo entre pestañas de §3) y reintenta la request una vez;
  - Next no hace mutaciones desde el servidor: toda request mutante sale del navegador hacia `/api/v1`, en el mismo origen;
  - rol y permisos efectivos salen de `GET /api/v1/auth/me`; las guardas de la interfaz son sólo UX.
- **CSRF**:
  - `SameSite=Strict` en ambas cookies;
  - toda request mutante (`POST`, `PUT`, `PATCH`, `DELETE`) **autenticada por cookie**, más el login y el refresh del navegador, se rechaza con `403` si `Origin` falta o no coincide con el origen público;
  - ningún `GET` muta estado.
- **Otros clientes** (móvil, CLI, otra API): el access viaja en `Authorization: Bearer`.
  - si una request trae `Authorization`, la API **ignora las cookies** para autenticarla y no exige `Origin`, salvo en el login y el refresh, que en la demo trabajan con cookies y exigen `Origin` siempre. Un sitio ajeno no puede agregar ese encabezado sin una preflight de CORS, que la API no habilita;
  - la variante de login y refresh con tokens en el cuerpo, en lugar de cookies, se define con el primer cliente que la necesite. La demo no la expone, pero la validación del access acepta ambos transportes desde `T20`.

### 5. Revocación

| Evento | Efecto |
|---|---|
| Logout | Revoca la familia actual y borra ambas cookies |
| Cerrar una sesión propia | Revoca esa familia |
| `super_admin` revoca las sesiones de otra cuenta | Revoca todas las familias del usuario |
| Cambio de rol, desactivación o restablecimiento por administración | `security_version++` y revoca todas las familias del usuario |
| Cambio de la propia contraseña | `security_version++`, revoca las demás familias y crea una familia nueva con la versión nueva, que reemplaza a la actual (cookies nuevas) |
| Reutilización de un refresh fuera de la gracia | Revoca la familia y registra un evento de seguridad |
| Refresh rechazado por cualquier motivo | La respuesta `401` borra ambas cookies |
| Clave de firma comprometida | Sale del JWKS; la API la rechaza desde su reinicio |

**Ventana del access**: la API comprueba **siempre contra PostgreSQL, sin caché**, que la familia `sid` exista, no esté revocada ni vencida y pertenezca al usuario `sub`, que `ver` coincida con `users.security_version` y que `role` coincida con `users.role`. Lo hace en:
- toda request mutante;
- las rutas que exigen `users:manage`, `demo:shutdown`, `medallion:operate` o `hitl:review`;
- cada heartbeat SSE (15 s, ADR-0044 §6). Si la comprobación falla, emite `session_expired` y cierra el stream.
  - Como SQLAlchemy es síncrono (ADR-0044 §5), la consulta se ejecuta en el threadpool, no en el event loop.
  - Un stream abierto sobrevive al `exp` del access, porque el heartbeat valida la familia.
  - Antes de reabrir el `EventSource` (tras `session_expired` o un corte), el cliente renueva el access; ante un `401`, el `EventSource` no reintenta solo.

En esos casos la revocación es inmediata. Las demás lecturas confían en la firma hasta que el access vence. Riesgo aceptado: un usuario revocado, desactivado o con un rol rebajado puede seguir **leyendo** con su rol anterior, por ejemplo con `analytics:read`, `ml:audit` o `model:view`, como máximo 10 min 30 s (TTL más tolerancia de reloj).

**Eventos**: el login fallido, el bloqueo, la reutilización de un refresh, las revocaciones y los cambios de estado de claves se registran como logs JSON estructurados con `request_id`, sin tokens, hashes ni contraseñas. Una tabla de auditoría de autenticación queda como evolución (§8).

### 6. Endpoints

| Endpoint | Permiso | Efecto |
|---|---|---|
| `POST /api/v1/auth/login` | público | Crea la familia y emite ambas cookies |
| `POST /api/v1/auth/refresh` | refresh válido | Rota el refresh y emite un access nuevo; si falla, borra las cookies |
| `POST /api/v1/auth/logout` | access con firma válida, aunque esté vencido | Revoca la familia `sid` y borra las cookies |
| `GET /api/v1/auth/me` | access válido | Usuario, rol y permisos efectivos |
| `GET /api/v1/auth/sessions` | access válido | Familias activas propias |
| `DELETE /api/v1/auth/sessions/{id}` | access válido | Revoca una familia propia |
| `DELETE /api/v1/users/{id}/sessions` | `users:manage` | Revoca todas las familias de otra cuenta |
| `GET /.well-known/jwks.json` | público | Claves públicas vigentes |

El logout acepta un access vencido porque la cookie del refresh no viaja a esa ruta: así se puede cerrar la sesión aunque el access haya expirado. Es idempotente: si la familia ya estaba revocada o vencida, responde `204` y borra las cookies igual. Es la única request mutante en la que una familia no vigente no produce `401`.

### 7. Se mantiene de ADR-0046

- **Login** (viñeta «Login» de ADR-0046 §1):
  - contraseñas con `Argon2id`;
  - respuesta genérica, verificando contra un hash ficticio para que el tiempo no revele si la cuenta existe;
  - bloqueo temporal por cuenta: 5 fallos consecutivos → 15 min (`users.failed_login_count`, `users.locked_until`). Un login exitoso reinicia el contador;
  - riesgo aceptado: un tercero puede bloquear una cuenta a propósito durante 15 min;
  - cada login crea una familia nueva (contra fijación de sesión).
- **Roles y permisos**: ADR-0046 §3 sin cambios. 6 roles como `CHECK`, un único rol por usuario, `StrEnum` `Permission` con el mapeo en código, endpoints con `require(Permission.X)` y [`roles.md`](../roles.md) §5 como única fuente.
- **Limitación por IP**: sigue fuera de la demo. Es un **requisito previo a producción**, que se decide con su propio ticket.

### 8. Costuras para crecer

Lo siguiente queda previsto en el diseño, pero no se implementa:
- **Puerto `Authenticator`**: produce un `Principal` (usuario, rol, permisos, `sid`). Los endpoints dependen sólo del `Principal`. Un proveedor OIDC (Keycloak, Cognito) se agrega como otro adaptador, con usuarios vinculados por `(issuer, subject)`.
- **Servicio de autenticación propio**: separarlo sólo requiere mover el módulo emisor y el JWKS, porque los validadores ya usan la clave pública.
- **Otras evoluciones**, cada una con su ADR o ticket: MFA, passkeys, DPoP para clientes públicos, tabla de auditoría de autenticación, permisos por objeto y roles editables.

## Motivos

- Cualquier validador futuro (otra API, un gateway, un servicio) verifica los tokens con la clave pública, sin compartir secretos ni consultar la base del emisor.
- Clave asimétrica desde el primer día: la rotación se publica en el JWKS y los validadores la toman solos, y una filtración del material de verificación no permite falsificar tokens.
- El navegador conserva la protección de ADR-0046: los tokens van en cookies `HttpOnly` y `SameSite=Strict` y el JavaScript no ve ninguno.
- La revocación sigue siendo inmediata donde importa (escrituras, administración, HITL, SSE). En las demás lecturas la ventana queda acotada a 10 min.
- La autorización no cambia: permisos exigidos por endpoint, con el catálogo en código.

## Consecuencias

- (+) Listo para varias APIs, clientes que no son navegador y un proveedor OIDC, sin cambiar los endpoints.
- (+) Sesiones por dispositivo visibles y revocables, como en ADR-0046, más la detección de refresh robado.
- (−) Más piezas que operar: clave privada, JWKS, comando de rotación con la identidad administrativa y procedimiento de compromiso, que hay que ensayar.
- (−) En las lecturas sin comprobación, un usuario revocado puede seguir leyendo hasta 10 min 30 s con su rol anterior.
- (−) Más complejidad en el cliente web: bloqueo entre pestañas, un único reintento y renovación antes de reabrir SSE.
- (−) Más tests de abuso: algoritmo, `aud`, `typ`, `kid`, reutilización y gracia, CSRF en el refresh y precedencia de `Authorization` sobre las cookies.
- (−) Dependencia nueva en la API para JWT con EdDSA (`PyJWT[crypto]` o equivalente). Se agrega en `T20` con confirmación, como toda dependencia.
- Las migraciones (`T12`) y la implementación (`T20`, `T31`, `T37`) aplican esta decisión; este ADR no crea tablas.
