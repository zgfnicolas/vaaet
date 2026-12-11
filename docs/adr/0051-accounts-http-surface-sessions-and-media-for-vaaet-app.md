# ADR-0051 — Cuentas, superficie HTTP, sesión y medios de `vaaet-app`

- Estado: Aceptada (implementación pendiente desde `T12`, `T20`–`T25`, `T27`, `T29`–`T31` y `T38`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-10
- Decisor: Facundo Nicolás González
- Complementa: ADR-0049 (Django + Ninja, SPA React y sesiones de Django), ADR-0044 (arquitectura por capas) y ADR-0046 §3 (catálogo de permisos)
- Precisa o reemplaza en parte, sin modificar los ADR anteriores:
  - ADR-0049 §3, §4, §5, §6, §7, §8 y §9: aprovisionamiento de `vaaet_web`, sesión con SSE, política de cuentas, códigos HTTP, panel de gobernanza, dependencias aprobadas y estáticos del admin (§1–§4, §8, §9 de este ADR);
  - ADR-0046 §3: `demo:shutdown` se reemplaza por `governance:view` (§3);
  - ADR-0044 §5 (`GET /health` pasa a `GET /api/v1/health`), §6 (un único stream SSE por topics, webhooks desde el worker) y §8 (`vaaet_olap_reader_role` y escritores de `retraining_cuts`) (§5–§7);
  - ADR-0044 §11, párrafo de Compose: cada ticket que hace ejecutable un servicio lo agrega a `docker-compose.yml` (§9).

## Contexto

Una auditoría de coherencia del 2026-12-10, posterior a ADR-0049, encontró en la superficie de `vaaet-app` decisiones que la documentación daba por resueltas sin estarlo, o que se contradecían entre documentos, skills e issues:

- ADR-0049 §5 deja «la política concreta» de contraseñas para `T20`, y tampoco define el alta del primer `super_admin`, el reset, la protección del último `super_admin` ni cómo se genera el pseudónimo de revisión.
- Hay permisos sin acción (`demo:shutdown`, «políticas» de `super_admin`, `model:view` sin pantalla) y acciones sin permiso o sin endpoint (cuarentena, estado de jobs, prueba de webhook, video y fotogramas con sesión).
- ADR-0049 §4 habla de «una única vista async» para SSE, mientras los documentos tenían tres flujos; la sesión de una pestaña que sólo monitorea vencía a los 60 min, y la comprobación cada 15 s sólo ocurría si no llegaban eventos.
- Los webhooks se describían enviados desde el request con SMTP, en otro lugar desde el worker y sin reintentos.
- Los estáticos del admin `/ops/`, la ruta de salud, los códigos HTTP de autenticación, los límites de abuso, la retención de `ip`/`user_agent` y el respaldo de `vaaet_web` no tenían un valor fijado.

## Opciones consideradas

1. **Fijar cada decisión en un ADR único que precisa ADR-0049** *(elegida)*.
2. Editar ADR-0049: descartada porque los ADR aceptados no se modifican.
3. Dejar los valores a cada ticket: descartada porque varios tickets comparten la misma decisión y ya se contradecían.

## Decisión

### 1. Cuentas (precisa ADR-0049 §5 y §7)

- **Política de contraseñas** (NIST SP 800-63B-4): mínimo 15 caracteres; se aceptan al menos 64; sin reglas de composición ni vencimiento periódico; lista de bloqueo con contraseñas comunes, «vaaet», el email y el pseudónimo; se permite pegar. Se implementa con los validadores de Django (largo mínimo, similitud y contraseñas comunes) más un validador propio para la lista del proyecto.
- **Primer `super_admin`**: comando `manage.py bootstrap_super_admin`, idempotente y de un solo uso, ejecutado por `db-migrate` después de las migraciones. Lee email y contraseña de un secreto (parámetro SSM `SecureString` en la demo, archivo ignorado por Git en `dev`). Si ya existe un `super_admin` activo, no hace nada. `createsuperuser` sólo se usa en `dev`.
- **Reset por `super_admin`** (en `/ops/`): asigna una contraseña temporal, marca `must_change_password = true` y borra todas las sesiones del usuario en la misma transacción. Mientras la marca esté activa, toda la API responde `403` con `code = "password_change_required"`, salvo `GET /auth/me`, `POST /auth/password` y `POST /auth/logout`. Cambiar la contraseña limpia la marca.
- **Último `super_admin`**: el service de `accounts` rechaza desactivar, degradar o borrar al último `super_admin` activo, y que un `super_admin` se desactive a sí mismo. Lo verifica con `select_for_update` sobre los `super_admin` activos; el admin `/ops/` pasa por el mismo service.
- **Pseudónimo de revisión** (`reviewer_pseudonym`): lo genera el sistema al crear la cuenta (`rev-` + 8 caracteres base32 al azar), es único, no se edita y un `CHECK` rechaza `@`.
- **Acceso a `/ops/`**: `AdminSite.has_permission` exige una sesión válida y `Permission.USERS_MANAGE`, como cualquier endpoint (permisos, nunca roles). `is_staff`, derivado del rol, queda sólo como requisito técnico de Django.
- **Baja**: las cuentas no se borran, se desactivan (`is_active = false`, con borrado de sesiones). El admin no ofrece borrar usuarios. Así el `reviewer_id` de las validaciones HITL siempre resuelve a una cuenta.

### 2. Endpoints de autenticación (precisa ADR-0049 §6)

- **CSRF en toda mutación**: `POST /auth/login`, `POST /auth/logout`, `POST /auth/password` y `DELETE /auth/sessions/{id}` exigen `X-CSRFToken` y `Origin` válido.
- **Login fallido**: credenciales inválidas y cuenta bloqueada por `django-axes` responden igual, `401` con `code = "invalid_credentials"`, sin revelar el bloqueo.
- **`POST /auth/password`**: errores en `422` RFC 9457 con errores por campo, tanto si la contraseña actual no coincide como si la nueva no pasa la política (reemplaza el `400` de ADR-0049 §6).
- **Pantalla `/account`** en la SPA, para toda sesión válida: lista de sesiones propias con «cerrar» y formulario de cambio de contraseña. Atiende también `password_change_required` (`T31`).

### 3. Permisos (precisa ADR-0046 §3 y ADR-0049 §7)

- `demo:shutdown` se reemplaza por **`governance:view`** (sólo `super_admin`). Apagar o destruir la demo sigue siendo una operación de la CLI (ADR-0043): la instancia no recibe permisos sobre AWS.
- `/admin/governance` (React) es de **sólo lectura** y exige `governance:view`: estado del checklist AGPL, tag publicado, revisión activa del modelo y salud de los servicios (`T31`).
- Se quitan las «políticas de retención/seguridad» de `super_admin`: son configuración y documentación, no una acción de la interfaz.
- En `/ml`, la tarjeta «Revisión activa» exige `model:view` (por eso `admin` la ve) y el resto de la página `ml:audit`. La página muestra sólo revisiones conocidas por la base (`dim_model_bundle` y las `model_revision` registradas); la API no lee `vaaet-registry` ni DVC.
- `PATCH /api/v1/analytics/quarantine/{id}` cambia el estado de una fila de cuarentena (`pending` → `fixed` o `discarded`) con `medallion:operate` (`T27`).

### 4. Sesión (precisa ADR-0049 §4)

- **SSE como actividad**: mientras el stream esté abierto, el heartbeat renueva `last_activity` (como máximo una vez por minuto). El vencimiento absoluto de 8 h sigue rigiendo.
- **Comprobación por reloj**: la sesión se comprueba cada 15 s según el reloj del servidor, lleguen o no eventos.
- **Retención de `ip` y `user_agent`**: se borran con la fila de sesión (logout, revocación, vencimiento) y, como máximo, en la siguiente purga. En la demo, el teardown destruye todo en 7 días o menos. El aviso de privacidad lo dice así.

### 5. Superficie HTTP (precisa ADR-0044 §5 y §6)

| Endpoint | Permiso | Efecto |
|---|---|---|
| `GET /api/v1/health` | público | Salud de la API para Compose y Caddy (reemplaza `GET /health`) |
| `GET /api/v1/events?topics=…` | sesión válida; cada topic con su permiso | Único stream SSE (ver abajo) |
| `GET /api/v1/auth/media-check` | sesión válida y permiso del recurso | `204`/`401`/`403` para el `forward_auth` de Caddy |
| `GET /api/v1/jobs/{id}` | `sources:manage` (el mismo que `POST /api/v1/jobs/analyze-clip`) | Estado de un job de análisis |
| `POST /api/v1/alerts/rules/{id}/test` | `alerts:configure` | Encola un envío de prueba redactado (`202`) |
| `PATCH /api/v1/analytics/quarantine/{id}` | `medallion:operate` | Ver §3 |
| `POST /api/v1/analytics/runs` y `…/rollback` | `medallion:operate` | Sólo encolan en `ops.run_requests`: `202` con el id del pedido; `409` si ya hay un pedido igual pendiente. El `pg_advisory_lock` lo toma el `olap-runner` al ejecutar |

- **SSE**: una sola vista async, `GET /api/v1/events`, con topics `overlay:{source_id}` (`monitor:view`), `alerts` (`monitor:view`) y `jobs` (`sources:manage`). Un topic sin permiso responde `403` antes de abrir el stream. Reemplaza `GET /api/v1/sources/{id}/events`. Cada evento lleva un id de secuencia global del proceso; cada topic conserva un ring buffer (900 eventos para `overlay:*`). Al reconectar con `Last-Event-ID`, se reemiten los eventos posteriores de los topics pedidos; si el id ya salió del buffer, se emite `resync` y la SPA recarga el estado por REST.
- **Medios**: Caddy sirve `/media/*` desde el volumen de medios, en sólo lectura y con soporte de `Range`, después de un `forward_auth` a `GET /api/v1/auth/media-check`. El video de fuentes exige `monitor:view`; los fotogramas y el video de contexto ±2 min de la Bandeja HITL exigen `hitl:review`. Django no sirve archivos de medios. En `dev`, el proxy de Vite apunta `/media` a un servidor equivalente.
- **Límites de abuso**: en el login alcanza el bloqueo por cuenta de `django-axes`. `POST /api/v1/jobs/analyze-clip` admite como máximo 2 jobs `queued` o `running` por usuario; el excedente recibe `429`. Caddy no aplica rate limit.

### 6. Webhooks de alertas (precisa ADR-0044 §6)

- Los envía el **worker**, nunca el request de la API.
- Hasta 3 intentos con espera exponencial y un tope total de 30 s por alerta; el resultado queda en el evento de alerta (`delivery_status`).
- No hay SMTP: la demo no tiene infraestructura de correo.

### 7. Datos y roles SQL (precisa ADR-0049 §3 y ADR-0044 §8)

- **Esquema `vaaet_web`**: lo crean `provision-roles.sql` (ejecutado por `db-migrate`, con la identidad administrativa) junto con `vaaet_web_role` y los `ALTER DEFAULT PRIVILEGES`. Alembic no gobierna nada dentro de `vaaet_web`; sus tablas las crea `manage.py migrate`. `vaaet_web_role` sólo tiene CRUD, sin DDL.
- **`vaaet_olap_reader_role`**: `SELECT` sobre `gold.*`, `ops.publication`, `ops.pipeline_run` y `quarantine.*`. El cambio de estado de la cuarentena usa `vaaet_olap_operator_role`.
- **`vaaet_ops.retraining_cuts`** admite dos escritores, ambos de sólo inserción: el laboratorio con `vaaet_training_role` (`INSERT` sólo sobre esa tabla) y la API con `vaaet_app_runtime_role` (`T29`).
- **Auditoría de acciones**: en la demo no hay tabla propia. Alcanzan el `LogEntry` del admin `/ops/` y los comprobantes HITL. Una tabla de auditoría se agrega con el disparador «producción».
- **Respaldo**: el `pg_dump` lógico de la demo incluye `vaaet_web`, salvo la tabla de sesiones. Las cuentas y sus pseudónimos hacen falta para interpretar las validaciones HITL.

### 8. Dependencias aprobadas (precisa ADR-0049 §8 y §9)

- **`api` (`T20`)**: WhiteNoise sirve los estáticos del admin con `STATIC_URL = "/ops/static/"`, así Caddy sigue enviando todo `/ops/*` a Django.
- **`web` (`T30`)**: Testing Library, MSW, Zod, `eslint-plugin-jsx-a11y` y `@axe-core/playwright`.
- **Espera antes de adoptar versiones nuevas**: 7 días en pnpm (`minimumReleaseAge`), uv (`exclude-newer`) y Dependabot.

### 9. Compose por ticket (precisa ADR-0044 §11)

`T38` pasa a la Fase 1 y crea la base de `docker-compose.yml` (bases de datos y `db-migrate`). Cada ticket que hace ejecutable un servicio lo agrega: `T16` el `olap-runner`, `T20` la `api` y `T25` el `worker`. `SPEC-11` sigue cerrando los perfiles `demo` y `dev-s3`, las imágenes y el CI/CD.

## Motivos

- Cada permiso tiene una acción y cada acción un permiso; nada queda decidido sólo en una skill.
- Las decisiones de seguridad (CSRF, enumeración, último `super_admin`, medios con sesión) quedan verificables por test.
- Un solo proceso uvicorn no debe ocupar hilos con streaming de video ni con envíos de webhooks.
- La operación de la demo sigue sin permisos sobre AWS dentro de la instancia (ADR-0043).

## Consecuencias

- (+) `T20`–`T31` tienen criterios de aceptación concretos para cuentas, sesión, SSE y medios.
- (+) Un `operator` que sólo monitorea no pierde la sesión mientras la pestaña está abierta, dentro de las 8 h.
- (−) Caddy gana una regla `forward_auth`, y la API, un endpoint más en el camino de cada pedido de medios.
- (−) Una dependencia más en `api` (WhiteNoise) y cinco en `web`, todas de uso estándar.
- (−) Sin rate limit en el borde, un abuso distribuido del login sólo lo frena el bloqueo por cuenta; se revisa antes de producción.
