# ADR-0049 — Django + Django Ninja, React SPA y sesiones de Django como BFF

- Estado: Aceptada (implementación pendiente desde `T12`, `T20` y `T30`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-09
- Decisor: Facundo Nicolás González
- Complementa: ADR-0040 (backend único, RBAC de 6 roles, `VideoSourcePort` y notebooks), ADR-0044 (arquitectura por capas) y ADR-0046 §3 (catálogo de permisos)
- Precisa o reemplaza en parte, sin modificar los ADR anteriores:
  - ADR-0040, viñeta «Backend único en FastAPI + Frontend Next.js»: se mantiene el backend único modular, pero el framework pasa a ser Django + Django Ninja y el frontend una SPA React (§1). El resto de ADR-0040 sigue vigente;
  - ADR-0044 §5 (`vaaet-app/api`) y §7 (`vaaet-app/web`): se reemplazan por §2 y §8;
  - ADR-0044 §6, §8, §9, §10 y §12: se precisan en §3, §9 y §2 (worker sin Django, rol SQL de Django, servicios de Compose, pnpm sólo en la SPA y contratos de imports);
  - ADR-0046 §1 (viñeta «Login») y §2: se reemplazan por §5 y §8; §1 y §4 ya estaban reemplazados por ADR-0048, que este ADR reemplaza a su vez (§4 y §6). §3 **sigue vigente**;
  - ADR-0048: **se reemplaza completo**. Su diseño de §1–§3 (firma EdDSA, `kid`, JWKS, `signing_keys`, refresh rotado por familias) queda como referencia del JWT reservado (§10);
  - ADR-0043, viñeta «Secretos»: el secreto de autenticación pasa a ser la `SECRET_KEY` de Django (§9);
  - la regla «Alembic como única autoridad DDL» se precisa con la excepción del esquema `vaaet_web` (§3).

## Contexto

`vaaet-app/` todavía no tiene código: está reservado hasta `T20` (API) y `T30` (web). El diseño vigente combinaba FastAPI, Next.js (App Router, Server Components y `proxy.ts`) y la autenticación híbrida de ADR-0048: access JWT EdDSA, refresh rotado por familias, JWKS, rotación de claves y renovación coordinada entre pestañas. En la revisión del proyecto, la dirección académica señaló que ese stack suma piezas que un proyecto de un solo desarrollador no necesita.

Al revisarlo:
- Next no aporta su renderizado en servidor: la aplicación va detrás de login y con `noindex`, así que el renderizado del servidor, los Server Components y el middleware sólo suman superficie.
- El JWT de ADR-0048 no tiene un consumidor real. El único cliente es el navegador del mismo origen; el worker, el runner OLAP y los notebooks llegan a PostgreSQL por `vaaet-persistence`, no por HTTP.
- Cuentas, contraseñas, sesiones, CSRF, bloqueo por fallos y la consola de usuarios se iban a escribir a mano en `T20` y `T37`, y Django los trae resueltos y auditados.

A la vez hay que mantener lo que el proyecto ya garantiza: `vaaet-persistence` y Alembic como autoridad sobre los datos del laboratorio, la fidelidad `float64`, el contrato OpenAPI con el cliente TypeScript generado, la arquitectura por capas de ADR-0044, el RBAC de 6 roles con el catálogo de permisos, la revocación inmediata y una salida limpia hacia un proveedor OIDC (Keycloak, Cognito).

## Opciones consideradas

1. **Django + Django Ninja, React SPA y sesiones de Django como BFF** *(elegida)*.
2. FastAPI + Next.js + JWT híbrido (ADR-0048): descartada por la complejidad descrita en el contexto.
3. FastAPI + React SPA + sesiones opacas propias: elimina Next, pero obliga a escribir a mano cuentas, sesiones, CSRF, bloqueo y consola de administración.
4. Django con el ORM como dueño de todas las tablas: descartada, porque rompe el laboratorio (los notebooks usan `vaaet-persistence` sin Django) y reparte `RN-09`..`RN-13` entre dos herramientas.
5. Django + DRF: descartada frente a Ninja, porque perdería el estilo Pydantic, los DTO y el contrato OpenAPI ya diseñados.
6. Proveedor de identidad externo (Better Auth, Cognito, Keycloak) desde la demo: descartado por ahora (§11).

## Decisión

### 1. Stack y topología

| Pieza | Decisión |
|---|---|
| Backend | Django 6.x con Python 3.12–3.13. Se migra a la 6.2 LTS cuando salga (abril de 2027), o se arranca con ella si `T20` empieza después |
| API | Django Ninja bajo `/api/v1`, DTO Pydantic, errores RFC 9457 |
| Frontend | React 19 SPA (§8) |
| Servidor | uvicorn (ASGI) con **un solo proceso**: vistas síncronas y una única vista `async` para el SSE (ADR-0044 §6) |
| Mismo origen | Caddy (demo) o el proxy de Vite (desarrollo) sirven la SPA y envían `/api/*` y `/ops/*` a Django. Sin CORS y sin `django-cors-headers` |
| Jobs | Sin cambios respecto de ADR-0044 §6: `vaaet_ops.analysis_jobs` en PostgreSQL, worker propio con concurrencia 1 y `olap-runner` aparte. Sin Celery, Redis ni Tasks framework de Django |

### 2. `vaaet-app/api` (`vaaet_api`)

```
vaaet-app/api/src/vaaet_api/
├── config/              # settings por entorno, urls, asgi (raíz de composición)
├── accounts/            # User, sesión, login/logout/me, admin de usuarios en /ops/
├── streams/  hitl/  alerts/  analytics/  ml_ops/
│   ├── api.py           # router Ninja: DTO, permisos, códigos de estado
│   ├── services.py      # casos de uso: orquestan vaaet_persistence y vaaet, abren la transacción
│   ├── selectors.py     # lecturas compuestas (si hacen falta)
│   └── schemas.py       # DTO Pydantic de entrada y salida
├── platform/            # errores RFC 9457, engines por rol SQL, permisos, logging, /health, /meta/compliance
├── worker/              # entrypoint del worker de jobs (sin Django)
└── openapi_export.py    # exporta contracts/openapi/vaaet-api-v1.json
```

- Paquete `vaaet_api`, miembro del workspace uv, Python `>=3.12,<3.14`. Instala `vaaet-core[vision,inference]` y `vaaet-persistence[analytics]`; nunca `vaaet-ml` (ADR-0040).
- Las apps de dominio no se importan entre sí; lo compartido va a `platform`, que tiene una parte sin Django (settings, engines, `Permission`, errores de dominio) que puede usar el worker, y una parte web (handlers, middleware). Lo que otra app necesita de `accounts` (por ejemplo, comprobar que una sesión sigue vigente desde el SSE) se inyecta desde `config/`, la raíz de composición; la dirección es `platform` ← apps ← `config`. Sólo `accounts` define modelos de Django. Los demás dominios no tienen modelos: leen y escriben con los repositorios de `vaaet-persistence` (§3).
- **Capas frente a MTV**: se mantiene la arquitectura por capas de ADR-0044 (entrypoints → aplicación → dominio ← infraestructura). De MTV, el patrón propio de Django para apps que renderizan HTML, sólo se adopta lo que encaja:

  | MTV | En `vaaet_api` | Capa de ADR-0044 |
  |---|---|---|
  | Template | No hay: la UI es la SPA y la API devuelve JSON. Sólo el admin `/ops/` usa los templates de Django | — |
  | View | Vistas de Ninja en `api.py`: parsean, exigen el permiso, llaman al service y responden | Entrypoint |
  | — | `services.py` y `selectors.py`: casos de uso y transacción | Aplicación |
  | Model | Sólo en `accounts`. Los datos del laboratorio van por `vaaet_persistence` y las reglas viven en `vaaet` | Infraestructura y dominio |

  Excepciones acotadas:
  - `accounts` usa modelos del ORM (active record), porque `User`, sesiones, `django-axes` y el admin dependen de ellos. No tiene reglas del tránsito, y la frontera es el esquema `vaaet_web`;
  - el admin `/ops/` es MTV completo de Django, pero sus acciones llaman a `accounts.services` y no duplican reglas.

  No se adoptan los fat models, la lógica en vistas, schemas o admin, las señales para reglas de negocio ni `ATOMIC_REQUESTS`: la transacción la abre el service.
- **Dos accesos a la base, con fronteras claras**:
  - el ORM de Django, con su propia conexión al esquema `vaaet_web` (`search_path=vaaet_web`), sólo para `accounts`, sesiones, `django-axes` y el admin;
  - los engines SQLAlchemy síncronos por rol SQL (ADR-0044 §8), creados una vez al arrancar, para todo lo demás. Una conexión y una transacción por request en el `service`.
- **Arranque**: antes de aceptar tráfico, el proceso ejecuta `validate_manifest()` del bundle (`RN-06`) y no arranca si falla.
- **Configuración**: `pydantic-settings` con prefijo `VAAET_`, validada al arrancar y compartida con el worker. Los settings de Django se construyen desde ese objeto. Secretos como `SecretStr`, leídos de archivos montados. Las migraciones usan un módulo de settings propio (`config.settings_migrate`) que es el único que lee las credenciales administrativas (`VAAET_ADMIN_DB_*`); el runtime de la API y el worker nunca las cargan (`RN-12`), y un test lo verifica.
- **Logging**: `logging` estándar con JSON a stdout y `request_id` por request; sin secretos, DSN, ids de sesión ni tokens.
- **Errores RFC 9457**: aunque el resto de ADR-0044 §5 se reemplaza, su tabla de mapeo de excepciones a códigos se conserva, con dos precisiones: `401` sin sesión válida, y `403` sin permiso o con CSRF u `Origin` inválidos.
- **Worker**: `python -m vaaet_api.worker` no importa Django ni las apps; usa sólo `vaaet-persistence`, `vaaet` y `platform` sin Django. Un contrato de `import-linter` lo verifica.
- **Contrato**: `contracts/openapi/vaaet-api-v1.json` se exporta con `python -m vaaet_api.openapi_export` desde Ninja. El cliente TypeScript y el gate de drift de CI no cambian.
- **Tipado**: `django-stubs`, con Pyright en modo `standard` para `vaaet-app/api`. `services`, `platform` y los paquetes del core siguen en `strict`.

### 3. Datos: quién es dueño de cada esquema

| Qué | Dueño del DDL | Quién lo usa |
|---|---|---|
| Todo VAAET en `postgres-oltp` (`vaaet_raw`, `vaaet_ml`, `vaaet_feedback`, `vaaet_ops` y las tablas de la app: fuentes, alertas, cortes, jobs) | **Alembic** (`vaaet-persistence`) | Django, worker y notebooks, por `vaaet-persistence` |
| Medallón en `postgres-olap` | **Alembic** (`vaaet-persistence`) | `olap-runner`; Django sólo lee con su rol |
| Esquema `vaaet_web` en `postgres-oltp`: usuarios, sesiones, `django-axes` y log del admin | **Migraciones de Django** | Sólo Django |

- La regla «Alembic como única autoridad DDL fuera de notebooks» queda así: **Alembic es la única autoridad DDL de VAAET, salvo el esquema `vaaet_web`, que gobiernan las migraciones de Django**. Ninguna otra herramienta crea ni altera tablas.
- Ninguna tabla de Alembic tiene clave foránea hacia `vaaet_web`. Las referencias a una persona usan el id del usuario (UUID) o el pseudónimo vigente (`reviewer_id`), así ninguna cadena de migraciones depende del orden de la otra.
- **Roles SQL**:
  - `vaaet_web_role` *(planificado)*: CRUD sólo sobre `vaaet_web`, sin acceso a otros esquemas. Es la conexión del ORM de Django;
  - `vaaet_app_runtime_role` deja de tener las tablas de identidad y conserva el resto de ADR-0044 §8;
  - `db-migrate` ejecuta con la identidad administrativa las cadenas de Alembic y `manage.py migrate` (sólo `vaaet_web`). El aprovisionamiento crea el esquema `vaaet_web` y concede a `vaaet_web_role`, con `ALTER DEFAULT PRIVILEGES`, el acceso a las tablas que creen las migraciones de Django.

### 4. Navegador: sesión de Django

- **Credencial**: una sesión opaca de Django. El navegador nunca recibe un JWT ni un refresh.
- **Cookie**: `__Host-vaaet_session` (`HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`, sin `Domain`). En `dev` se llama `vaaet_session`, sin `Secure`.
- **Almacenamiento**: PostgreSQL, en un modelo de sesión propio (`AbstractBaseSession`) con `user_id`, `created_at`, `last_activity`, `ip` y `user_agent`, indexado por usuario. Redis queda como disparador: latencia medida de la tabla de sesiones, o más de un proceso web.
- **Vencimientos**: 60 min de inactividad y 8 h absolutas desde el login, verificados en el servidor. `last_activity` se renueva como máximo una vez por minuto.
- **Rotación**: `login()` cambia el id de sesión (contra fijación de sesión).
- **Revocación inmediata**: revocar es borrar la fila. Logout borra la actual. Cambiar el rol, desactivar la cuenta o resetear la contraseña borra todas las sesiones del usuario. Cambiar la propia contraseña rota la actual y borra las demás. No hace falta `security_version`.
- **CSRF**:
  - token de Django en la cookie `__Host-vaaet_csrf` (`Secure`, `SameSite=Strict`, `Path=/`, **legible por JS**; en `dev`, `vaaet_csrf`);
  - la SPA lo copia en el header `X-CSRFToken` en toda mutación;
  - además, Django verifica `Origin` contra el origen público (`CSRF_TRUSTED_ORIGINS`);
  - leer el token no es un riesgo: sólo sirve junto con la cookie de sesión, que es `HttpOnly`.
- **SSE**: el stream se abre con una sesión válida, y cada heartbeat (15 s) comprueba en la base, en el threadpool, que la sesión siga vigente. Si no, emite `session_expired` y cierra.
- **Purga**: las sesiones vencidas se borran sin hilos ni tareas en segundo plano: el login ejecuta la purga como máximo una vez por hora, protegida con `pg_try_advisory_lock`. Una sesión vencida ya no sirve aunque su fila siga (el middleware la rechaza); la purga sólo limita cuánto tiempo se conservan `ip` y `user_agent`.

### 5. Cuentas, contraseñas y permisos

- **Usuario**: modelo propio (`AUTH_USER_MODEL = "accounts.User"`) definido antes de la primera migración. Tiene id UUID, email único sin distinguir mayúsculas como login, `role` con `CHECK` sobre los 6 roles de ADR-0040, `is_active` e `is_staff`, este último derivado del rol (sólo `super_admin`), y `reviewer_pseudonym`: el pseudónimo operativo, único, no vacío e inmutable, que se registra como `reviewer_id` en las validaciones HITL hechas desde la web (nunca el email, el nombre ni el UUID; `RN-10`, `RN-11`). Sin `username`, sin nombres obligatorios y sin `PermissionsMixin`. Sin autorregistro.
- **Contraseñas**: Argon2 (`Argon2PasswordHasher` primero) con rehash al iniciar sesión, y los validadores de Django. La política concreta se fija en `T20`.
- **Login**:
  - respuesta genérica, igual exista o no la cuenta (Django ejecuta el hash aunque el usuario no exista);
  - bloqueo con `django-axes`: 5 fallos consecutivos → 15 min, **por cuenta** en la demo y **por cuenta + IP** en producción, requisito previo a producción que conserva la decisión de ADR-0048 §7;
  - riesgo aceptado: un tercero puede bloquear una cuenta a propósito durante 15 min.
- **Roles y permisos**: ADR-0046 §3 sin cambios. Un único rol por usuario, `StrEnum` `Permission` con el mapeo rol → permisos en código (`vaaet_api.platform`) y [`roles.md`](../roles.md) §5 como única fuente. Los endpoints declaran `require(Permission.X)` y fallan cerrados con `403`. **No** se usan `Group` ni los permisos por modelo de Django: no expresan permisos como `hitl:review` o `demo:shutdown`, y duplicarían la fuente.
- **Comprobación**: cada request autenticado lee la sesión y el usuario de la base, así que un cambio de rol o una desactivación rigen en el siguiente request. Desaparece el riesgo aceptado de ADR-0048 de leer con permisos viejos hasta 10 min.

### 6. Endpoints de autenticación

| Endpoint | Permiso | Efecto |
|---|---|---|
| `GET /api/v1/auth/csrf` | público | `204`; emite la cookie CSRF |
| `POST /api/v1/auth/login` | público, con CSRF | Crea la sesión (id nuevo) y emite la cookie |
| `POST /api/v1/auth/logout` | sesión válida | Borra la sesión actual y la cookie; idempotente (`204`) |
| `GET /api/v1/auth/me` | sesión válida | Usuario, rol y permisos efectivos |
| `GET /api/v1/auth/sessions` | sesión válida | Sesiones propias activas |
| `DELETE /api/v1/auth/sessions/{id}` | sesión válida | Cierra una sesión propia |
| `POST /api/v1/auth/password` | sesión válida, con CSRF | Verifica la contraseña actual, valida la nueva con los validadores de Django, rota la sesión actual y borra las demás del usuario en la misma transacción (`204`); `400` sin revelar cuál falló si la actual no coincide |

La gestión de usuarios (alta, rol, desactivación y revocación de todas las sesiones de una cuenta) se hace en el admin de Django (§7), no por la API. Los endpoints `/api/v1/users` aparecen recién cuando un cliente que no sea el admin los necesite.

### 7. Admin de Django en `/ops/`

- Sólo para `super_admin` (`users:manage`) y sólo sobre los modelos propios de `accounts`: usuarios y sesiones.
- Las acciones (cambiar el rol, desactivar, revocar sesiones) llaman a los `services` de `accounts`, no a lógica propia del admin.
- Ruta no obvia (`/ops/`), mismo login, misma sesión y el mismo bloqueo por fallos: el `AdminSite` propio delega su login en el mismo service que `POST /api/v1/auth/login`, y el middleware de vencimientos trata como inválida una sesión sin marca de login (falla cerrado). Reemplaza la pantalla React `/admin/users` (`T37`). El panel de gobernanza AGPL sigue en React, en `/admin/governance` (`super_admin`, `docs/design.md`).
- No se registran en el admin modelos sobre tablas de Alembic (`managed = False`): duplicarían la definición del esquema y saltearían `vaaet-persistence`.

### 8. `vaaet-app/web`: React SPA

```
vaaet-app/web/src/
├── app/                 # entrada, providers, rutas (React Router)
├── features/<dominio>/  # monitor, hitl, alerts, sources, analytics, ml, governance
└── shared/
    ├── ui/              # primitivos del design system (docs/design.md)
    ├── api/             # cliente generado + adaptador (Problem, Result, 401/403, CSRF)
    └── lib/             # formato, tiempo y utilidades transversales
```

- React 19, Vite, React Router y TanStack Query para el estado del servidor. TypeScript estricto, React Compiler y Tailwind. **Node 26 LTS** y **pnpm** (ADR-0044 §10).
- Reglas de imports (ESLint): `app` → `features` → `shared`; una feature sólo importa otra por su `index.ts`; nada importa los tipos generados salvo `shared/api`.
- Cliente `openapi-typescript` + `openapi-fetch` generado en `shared/api/generated/` y versionado. El adaptador agrega `X-CSRFToken` en las mutaciones y `credentials: "same-origin"`. Ante un `401` redirige a `/login` con un `next` relativo validado; ante un `403` muestra la vista de sin permiso.
- Las guardas de ruta y el menú usan los permisos de `GET /api/v1/auth/me`. Son sólo UX: la API decide.
- **Gráficos: ECharts.** Zod sólo para eventos SSE y entradas no tipadas. Pruebas con Vitest, Testing Library y MSW, y Playwright con axe para E2E y accesibilidad.
- **Entrega**: build estático. En la demo, Caddy lo sirve con fallback a `index.html`, `noindex`, `robots.txt` que bloquea el rastreo y cabeceras de seguridad (CSP incluida). El aviso AGPL y el enlace al código se ven en `/login`, `/compliance` y el pie (ADR-0022).
- Desaparecen Next.js, los Server Components, `proxy.ts`, la ruta de renovación y el servicio `web` de Compose.

### 9. Compose, despliegue y secretos

- **Servicios**: `postgres-oltp`, `postgres-olap`, `db-migrate`, `model-init`, `api`, `worker` y `olap-runner`, más `caddy` (perfil `demo`) y `minio` (perfil `dev-s3`). **No hay servicio `web`**: en el perfil `demo`, la imagen de `caddy` se construye en varias etapas e incluye el build de la SPA. En desarrollo, Vite sirve la SPA y hace de proxy hacia Django.
- **`db-migrate`**: Alembic (ambas cadenas) y `manage.py migrate --settings=vaaet_api.config.settings_migrate` para `vaaet_web`, con la identidad administrativa. Es el único servicio que recibe `VAAET_ADMIN_DB_*`. Como `manage.py` necesita `vaaet_api`, qué imagen ejecuta ese paso (la de `api` con un comando propio, o una etapa separada) se decide en `T38`/`T39`; la regla de credenciales no cambia.
- **Secretos**: la `SECRET_KEY` de Django (firma del hash de autenticación de la sesión, el token CSRF y los tokens de reset) vive en un parámetro SSM `SecureString` en la demo, o en un archivo local ignorado por Git en `dev`. Se monta como archivo de sólo lectura en `api`, nunca como variable de entorno ni en la imagen.
- **Rotación de la `SECRET_KEY`**: se rota con `SECRET_KEY_FALLBACKS`. Ante un compromiso, se rota sin fallback y se borran todas las sesiones.

### 10. JWT reservado

Hoy no se implementa ningún JWT. El diseño queda listo para cuando se cumpla un disparador:

| Disparador | Qué se implementa | Referencia |
|---|---|---|
| Primer servicio interno consumido por HTTP | Django emite JWT internos de 1–2 min por llamada, a partir de una sesión válida, con `aud` = el servicio | ADR-0048 §1–§2 |
| Primer cliente que no es navegador (móvil, CLI) | Access de 10 min y refresh opaco rotado por familias, con detección de reutilización | ADR-0048 §2–§3 |

En ambos casos rigen las mismas reglas:
- EdDSA (Ed25519), con `kid` y `typ: at+jwt`;
- JWKS en `/.well-known/jwks.json`;
- claves en `signing_keys` con estados `next` → `active` → `retiring` → `retired` y `compromised`, escritas sólo por la identidad administrativa;
- clave privada en SSM;
- nunca HS256 ni tokens en `localStorage`.

El navegador sigue con la sesión de §4. `T58` (rotación de claves) se pospone hasta el disparador.

### 11. Costuras para crecer

- **OIDC (Keycloak, Cognito)**:
  - un backend de autenticación OIDC de Django (`mozilla-django-oidc` o `django-allauth`, a elegir en su ADR) con Authorization Code + PKCE;
  - los tokens del proveedor se guardan **en la sesión del servidor** y se renuevan con un lock por sesión;
  - los usuarios se vinculan por `(issuer, subject)`, y el rol sale de un claim o grupo del proveedor, mapeado a los 6 roles;
  - al adoptarlo, la cookie de sesión pasa a `SameSite=Lax`, porque con `Strict` no viaja en el redirect de vuelta desde el proveedor; CSRF y `Origin` siguen protegiendo las mutaciones;
  - la sesión, los permisos y los endpoints no cambian.
- **Disparador de OIDC**: el primer requisito de SSO institucional o el pase a producción con un proveedor de identidad.
- **MFA**: fuera de la demo. Obligatoria para `super_admin` y `admin` si se adopta `django-allauth` o si producción la exige (TOTP o passkeys).
- **Otras evoluciones**, cada una con su ADR o ticket: Redis para sesiones, más de un proceso web (requiere mover el fan-out SSE fuera de la memoria), tabla de auditoría de autenticación y permisos por objeto.

## Motivos

- **Menos piezas sin perder garantías**:
  - una sesión opaca del mismo origen da las mismas propiedades de seguridad que ADR-0048 en el navegador: cookie `HttpOnly`, CSRF, revocación inmediata y vencimientos;
  - lo hace sin claves de firma, JWKS, refresh ni coordinación entre pestañas;
  - la revocación ahora rige en todos los requests, no sólo en los críticos.
- **Lo que Django trae resuelto**: usuario, Argon2, sesiones, CSRF con verificación de `Origin`, bloqueo con `django-axes` y la consola de administración. Son piezas maduras que hoy había que escribir y probar a mano.
- **Sin renderizado en servidor que aprovechar**: la aplicación es interna, autenticada y `noindex`. Una SPA se entiende, prueba y despliega más fácil, y elimina un contenedor.
- **El laboratorio no se toca**: `vaaet-persistence` y Alembic siguen siendo la autoridad de los datos de VAAET; Django sólo gobierna sus tablas de identidad. Los notebooks, el worker y el runner no dependen de Django.
- **Escala suficiente**: el cuello de botella es el worker de visión, no el framework web. Un proceso ASGI con SSE alcanza para decenas de usuarios, y las costuras para crecer (Redis, OIDC, JWT internos) están documentadas.
- **Defendible en lo académico**: Django y React son stacks estándar, con documentación y material de evaluación abundantes.

## Consecuencias

- (+) Desaparecen Next.js, el contenedor `web`, `signing_keys`, `refresh_token_families`, `refresh_tokens`, `users.security_version`, el JWKS y `T58` del alcance de la demo.
- (+) La gestión de usuarios usa el admin de Django y no necesita una pantalla propia.
- (+) El contrato OpenAPI, el cliente TS, los DTO, RFC 9457, `require(Permission.X)` y la arquitectura por capas se conservan casi sin cambios.
- (−) Dos herramientas de migración: Alembic para VAAET y Django sólo para `vaaet_web`. Lo mitigan la regla explícita (§3), un rol SQL propio y la ausencia de claves foráneas entre ambas.
- (−) Dos accesos a la base en el mismo proceso: el ORM de Django para `vaaet_web` y SQLAlchemy para el resto. La frontera la verifican `import-linter` y las pruebas.
- (−) El ORM de Django es dinámico: `vaaet-app/api` baja a Pyright `standard`, y la lógica crítica sigue en código `strict`.
- (−) Dependencias nuevas a aprobar en `T20`: Django, Django Ninja, `django-axes`, `argon2-cffi`, `django-stubs` y `pytest-django`.
- (−) La SPA no funciona sin JavaScript. Se acepta, por ser una aplicación interna.
- (−) Un proceso uvicorn con vistas síncronas y SSE no está medido. Criterio de aceptación de `T20`: una prueba de carga del perfil demo con SSE abiertos y requests concurrentes confirma que las vistas síncronas no se bloquean entre sí ni demoran el heartbeat; si falla, se decide con evidencia entre ajustar los hilos de `asgiref`, acotar la concurrencia o servir lo síncrono por WSGI.
- (−) Se reescriben la documentación, las skills y los issues de `SPEC-06`, `SPEC-09`, `SPEC-10` y `SPEC-11`, aunque todavía no existe código que migrar.
