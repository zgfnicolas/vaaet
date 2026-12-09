# Plan — Sesiones con estado y permisos granulares (ADR-0046)

Estado: **Completado (fases 1 y 2); sesión, cookie y endpoints reemplazados por [ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) y su [plan](2026-12-08-hybrid-jwt-auth-plan.md)** · Decisión: [ADR-0046](../adr/0046-stateful-opaque-sessions-and-permission-catalog.md) · Fecha: 2026-12-06

Se ejecuta una fase por vez, con revisión humana al terminar cada una. Sólo cambia documentación e issues: `vaaet-app` todavía no existe y no se escribe código.

## Contexto

[ADR-0044](../adr/0044-internal-layered-modular-architecture.md) §7 decidió un JWT HS256 de 8 h en la cookie `vaaet_session`, revocable sólo en bloque mediante `users.token_version`. La matriz de [`roles.md`](../roles.md) describe acciones por rol, pero no hay un catálogo de permisos. Tampoco existen tabla de sesiones, logout del lado del servidor ni revocación de una sesión puntual.

## Decisiones propuestas (contenido de ADR-0046)

### D1. Sesión opaca con estado, sin JWT

- **Cookie**: `vaaet_session`. Contiene un token aleatorio de 256 bits (`secrets.token_urlsafe(32)`) y lleva `HttpOnly`, `SameSite=Lax`, `Path=/` y `Secure` en `demo`. La emite sólo la API.
- **Tabla de sesiones**: `sessions`, en `postgres-oltp`, en el mismo schema que `users` (lo fija `T12`). Columnas:
  - `id`, `user_id`;
  - `token_hash`: SHA-256 del token, único. El token en claro no se guarda nunca;
  - `created_at`, `last_seen_at`;
  - `idle_expires_at`, `absolute_expires_at`;
  - `revoked_at`, `revoked_reason`;
  - `user_agent`, `ip`.
- **Vencimientos**:
  - por inactividad: **60 min**, renovado como máximo una vez por minuto para no escribir en cada request. La reconexión SSE cuenta como actividad;
  - absoluto: **8 h**, igual que hoy.
- **Rotación**: el login emite siempre una sesión nueva (contra fijación). Cambiar el rol, desactivar la cuenta o cambiar la contraseña revoca todas las sesiones del usuario.
- **Logout**: marca `revoked_at` y borra la cookie. Las sesiones vencidas se purgan con una tarea periódica del worker.
- **Se elimina** `users.token_version`, porque la revocación pasa a ser por sesión. **Se elimina** el secreto JWT de la configuración: no hay firma, así que no hay clave que rotar.
- **CSRF**: se mantiene la verificación de `Origin` en requests mutantes, más `SameSite=Lax`.
- **Login**:
  - contraseñas con `Argon2id`;
  - respuesta genérica ante credenciales inválidas;
  - bloqueo temporal por cuenta: **5 fallos → 15 min** (`users.failed_login_count`, `users.locked_until`).

### D2. Next.js como frontend del mismo origen: el BFF ya está cubierto

Sin cambios respecto de ADR-0044 §7:
- el navegador llama a `/api/v1` en el mismo origen;
- Next nunca guarda tokens ni secretos y reenvía la cookie desde los Server Components;
- el middleware sólo verifica que la cookie exista;
- el rol y los permisos salen de `GET /api/v1/auth/me`.

Se descarta un BFF con almacén de tokens en Next, porque sólo se justifica con un proveedor de identidad externo y contradice ADR-0040/0044.

### D3. Roles como enum y permisos como catálogo en código

- **Roles**: `users.role` con `CHECK` sobre los 6 valores de ADR-0040. Se elige `CHECK` en lugar de un `ENUM` de PostgreSQL porque se migra más fácil. Cada usuario tiene un solo rol.
- **Permisos**: `StrEnum` `Permission` en `vaaet_api.core.security`, con el mapeo rol → permisos versionado en código. Catálogo inicial, derivado de la matriz de `roles.md`:

  | Permiso | Acción |
  |---|---|
  | `monitor:view` | monitoreo, HUD y alertas |
  | `hitl:review` | Bandeja HITL y confirmación de `Accident` |
  | `analytics:read` | ROLAP, cuarentena y minería |
  | `medallion:operate` | corrida y rollback de `gold` |
  | `ml:audit` | rendimiento, deriva y Corte de reentrenamiento |
  | `alerts:configure` | reglas de alertas |
  | `model:view` | ver la revisión activa del modelo |
  | `sources:manage` | fuentes de video |
  | `users:manage` | usuarios, roles y revocación de sesiones ajenas |
  | `demo:shutdown` | apagado de la demo |

- **Uso en endpoints**: declaran `require(Permission.X)`, nunca un rol, y fallan cerrados con `403`.
- **Test de la matriz**: un test compara el mapeo con la matriz publicada en `roles.md`.
- **Sin tablas** de roles ni de permisos: no hay una pantalla para editarlos, y cambiarlos requiere un ADR.

### D4. Endpoints de sesión

- `POST /api/v1/auth/login`, `POST /api/v1/auth/logout` y `GET /api/v1/auth/me`. Esta última devuelve el usuario, el rol y los **permisos efectivos**.
- `GET /api/v1/auth/sessions` y `DELETE /api/v1/auth/sessions/{id}`: el usuario ve y cierra sus propias sesiones.
- `DELETE /api/v1/users/{id}/sessions`: `super_admin` revoca todas las sesiones de otra cuenta (`users:manage`).

## Fase 1 — ADR y documentación

- Crear `docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md` con D1–D4. Precisa ADR-0044 §7 y la mención al secreto JWT de ADR-0043, sin modificar esos ADR. Registrarlo en [`docs/adr/README.md`](../adr/README.md).
- [`roles.md`](../roles.md): catálogo de permisos y su mapeo por rol junto a la matriz existente. Sigue siendo la única fuente.
- [`data-model.md`](../data-model.md): `sessions` y las columnas `role` (`CHECK`), `failed_login_count` y `locked_until` de `users`; quitar `token_version`.
- [`application-architecture.md`](../application-architecture.md) §2: sesión opaca con estado, permisos y endpoints de sesión.
- [`stack.md`](../stack.md), [`roadmap.md`](../roadmap.md), [`testing.md`](../testing.md) y el plan maestro: reemplazar «JWT» por sesión con estado.
- Agregar a la matriz de pruebas: revocación inmediata, vencimientos, bloqueo por fallos, fijación de sesión y `403` por permiso.
- Skills `typescript-engineering` y `production-readiness-audit`: la sesión ya no es un JWT; el gate de secretos deja de buscar un secreto JWT de la app.
- Actualizar `CHANGELOG.md`.

Verificación: `git diff --check`, enlaces Markdown internos, revisores `docs-sync-reviewer` y `architecture-domain-reviewer`.

## Fase 2 — Issues de GitHub (se muestra el diff antes de publicar)

Se editan los issues existentes. No se crean tickets nuevos: el trabajo entra en los que ya cubren autenticación.

| Issue | Cambio |
|---|---|
| `SPEC-04` (#49) | Tablas `users` (con `CHECK` de rol y bloqueo por fallos) y `sessions` en el alcance de la migración `0007+`. |
| `T12` (#69) | Migración y repositorio de `sessions`: crear, buscar por `token_hash`, tocar `last_seen_at` con throttling, revocar, revocar todas y purgar; pruebas en PostgreSQL 17. |
| `SPEC-06` (#51) | «Seguridad y sesiones»: sesión opaca con estado, catálogo de permisos, `require(Permission)`, bloqueo por fallos y rotación en login. Se quita el JWT. |
| `T20` (#77) | Título y criterios: sesiones en lugar de JWT; endpoints de D4; tests de revocación inmediata, vencimientos, fijación, bloqueo y matriz de permisos con `401`/`403`. |
| `SPEC-09` (#54) y `T31` (#88) | Las guardas usan los **permisos** de `/auth/me`; ante un `401`, redirección a `/login`. Sin lógica de refresh. |
| `T37` (#94) | `/admin/users` permite revocar las sesiones de un usuario; E2E de logout y revocación. |
| `SPEC-11` (#56) | `.env.example` ya no incluye un secreto JWT. |

Verificación: `gh issue view` de cada issue editado y `grep` de «JWT» en los cuerpos (sólo puede quedar en contexto histórico).
