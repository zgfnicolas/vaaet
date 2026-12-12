---
name: api-engineering-python-ts
description: Diseñar, implementar, revisar y operar la API REST de VAAET con prácticas de nivel senior — vaaet-app/api en Django + Django Ninja (vistas síncronas, un único SSE async, uvicorn ASGI de un proceso) bajo /api/v1, consumida por el frontend propio del mismo origen — semántica HTTP y códigos por caso, RFC 9457 con mapeo exhaustivo de excepciones y code estable, contrato code-first exportado a contracts/openapi/vaaet-api-v1.json con cliente TS regenerado y gate de drift, DTO Pydantic (schemas de Ninja) con extra="forbid" y schema de respuesta, paginación keyset, concurrencia optimista con ETag/If-Match, idempotencia (claves naturales antes que Idempotency-Key), 202 + recurso de job para analyze-clip y corridas Medallón, LISTEN/NOTIFY como señal con reconciliación, SSE con Last-Event-ID y heartbeat, webhooks salientes de alertas con timeout y redacción, límites de body/upload/limit y carga del worker de concurrencia 1, concurrencia alineada con el pool de SQLAlchemy, timeouts y apagado ordenado, health, logs JSON con request_id, fidelidad float64 y pruebas de contrato, concurrencia y seguridad (BOLA/BFLA/BOPLA). Indica qué estilos y patrones genéricos no aplican (GraphQL, gRPC, WebSocket, OIDC/JWT, multi-tenant, Redis, Kafka, circuit breakers, CORS) y sus disparadores. Usala siempre que se diseñe o revise un endpoint, router Ninja, service o schema de vaaet_api, un código de estado, un error, la paginación, un upload, SSE, un webhook, el contrato OpenAPI o el cliente generado, o se prepare T20–T25, SPEC-06/07/08, aunque no se diga "API".
---

# Ingeniería de la API REST de VAAET

Guía operativa para agentes, derivada de SKL-API-001 v2.0 y adaptada al repo. No reemplaza a ADR-0037, ADR-0040, [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §5–§9, [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md), [`application-architecture.md`](../../../docs/application-architecture.md) §7, [`testing.md`](../../../docs/testing.md) ni a los issues `SPEC-06` (#51), `SPEC-07` (#52), `SPEC-08` y `T20`–`T25`: ante conflicto, mandan ellos.

Prioridades: correctitud (y reglas `RN-xx`) → seguridad → contrato → resiliencia → observabilidad → rendimiento → simplicidad.

Skills hermanas: `django-web-architecture-patterns-python` (proyecto Django, arranque, transacciones), `layered-architecture-python-ts` (`api` → `services` → `vaaet_persistence`), `auth-django-sessions-bff-python-ts` y `auth-accounts-passwords-authorization-python-ts` (sesión, CSRF, `Origin`, permisos), `pipes-and-filters-data-engineering-python-ts` (worker y Medallón), `postgresql-engineering` (SQL, `SKIP LOCKED`, `LISTEN/NOTIFY`), `typescript-engineering` (cliente generado y SSE en la web), `docker-production-containers` (uvicorn, Caddy, apagado).

## 0. Estado y condiciones de uso

- **Planificado.** `vaaet-app/api` no existe y está bloqueado por el hook hasta `T20`. Esta skill orienta planes y revisiones de `T20`–`T25` y `SPEC-08`.
- **Ya decidido** (no se rediscute sin ADR): un único backend Django + Django Ninja, `/api/v1`, SQLAlchemy **síncrono** fuera de `accounts`, vistas síncronas y un único SSE `async`, **uvicorn de un proceso** (el fan-out SSE vive en memoria), worker de jobs separado con cola en `vaaet_ops.analysis_jobs` y concurrencia 1, `LISTEN/NOTIFY` sin Redis ni broker, RFC 9457, sesión de Django en cookie `HttpOnly` con CSRF y `Origin`, sin CORS (ADR-0049), permisos de `roles.md` §5, contrato exportado con `python -m vaaet_api.openapi_export`.
- Toda librería o herramienta nueva (httpx, stamina, OpenTelemetry, Spectral, oasdiff, Schemathesis, slowapi…) es una dependencia: requiere aprobación y registro de licencia. Por eso aparecen como **propuestas**.
- Toda tabla nueva (claves de idempotencia, versiones para ETag) es una migración de `T12` o posterior: plan aprobado.

### Formato de entrega

Por endpoint: método, ruta, permiso, códigos de estado por caso, esquema de entrada y salida, límites, si es idempotente o reintentable, caché y consistencia. Más el diff de `contracts/openapi/vaaet-api-v1.json` y del cliente generado, y las pruebas. Un patrón condicional (Idempotency-Key, ETag, breaker) entra con un ADR corto o una sección del plan: problema, alternativa más simple descartada, costo, cómo falla y cómo se prueba.

## 1. Estilos: qué hay y qué no

| Necesidad | En VAAET | Estado |
|---|---|---|
| Recursos y comandos del frontend propio | REST/JSON en `/api/v1`, mismo origen | decidido |
| Servidor → navegador en vivo (eventos, overlays, progreso de jobs) | **SSE** con `Last-Event-ID` y heartbeat de 15 s | decidido |
| Avisar a sistemas externos (Telegram/Discord/Slack; sin SMTP, ADR-0051 §6) | **webhooks salientes** del motor de alertas (`T23`) | decidido |
| Video | H.264 servido con `Range`/`206` (`T24`) | decidido |
| GraphQL, gRPC, tRPC/oRPC, WebSocket, SOAP, webhooks entrantes | no se usan | disparadores en §12 |
| La SPA como API | **no**: la SPA React es sólo interfaz; no tiene lógica de negocio, SQL ni secretos (ADR-0040, ADR-0049) | decidido |

La lógica de dominio es una sola (`vaaet`, `vaaet_persistence`, `services.py`); REST, SSE y webhooks son adaptadores.

## 2. Reglas duras

1. **Semántica HTTP**: `GET` seguro y sin efectos; `PUT`/`DELETE` idempotentes; `POST` no idempotente salvo clave (§6). Nunca `200` con `"success": false`.
2. **Errores sólo en `application/problem+json`** con el mapeo de ADR-0044 §5 y un test que recorre **todas** las excepciones públicas de `vaaet.exceptions` y `vaaet_persistence.exceptions`. Sin trazas, SQL, DSN, rutas internas ni nombres de tablas.
3. **Autorización en cada endpoint** con `require(Permission.X)`; privado por defecto (skill de cuentas).
4. **Entrada por allowlist**: modelos Pydantic con `extra="forbid"`, límites de longitud y rango; salida siempre por el schema de respuesta declarado en la operación Ninja (nunca devolver filas o dicts crudos).
5. **Límites en todo**: body y upload (clips ≤ 200 MB y ≤ 120 s, `T25`), `limit` con máximo del servidor, filtros y orden por allowlist, consultas analíticas sólo sobre la allowlist de `contracts/metrics.yml`.
6. **Sin bloquear el event loop**: en `async def` (SSE) no hay llamadas síncronas a la base ni a disco; van por `sync_to_async` de `asgiref` (el threadpool de Django). La CPU pesada (visión, inferencia) **nunca** corre en la API: va al worker.
7. **Timeout en toda llamada saliente** (webhooks): las envía el worker, nunca el request, con hasta 3 intentos con espera exponencial y tope total de 30 s (ADR-0051 §6).
8. **Reglas de negocio primero**: `Accident` sólo humano con nota y contexto (`RN-05`), Bandeja HITL ciega, escrituras HITL append-only con comprobante (`RN-10`), `continuity_id` y `model_revision` inmutables, fidelidad `float64` (`RN-13`). Un endpoint que las viole está mal aunque el contrato HTTP sea impecable.
9. **Logs JSON** con `request_id` y ruta como plantilla; sin cookies, tokens, contraseñas, DSN ni URLs de webhooks.

## 3. Contrato y convenciones

### 3.1 Flujo (code-first)

```text
schemas.py (Pydantic) + api.py (router Ninja) → python -m vaaet_api.openapi_export → contracts/openapi/vaaet-api-v1.json
→ openapi-typescript → vaaet-app/web/src/shared/api/generated/ → CI regenera ambos y falla si hay diff
```

- El JSON exportado y el cliente generado se versionan y cambian **en el mismo PR** que el endpoint.
- **Gate de ruptura natural**: como el cliente se regenera en el mismo PR, `tsc --noEmit` de la web falla ante un cambio incompatible que la web use. No cubre lo que la web todavía no consume: para eso, `oasdiff breaking` contra `develop` es una propuesta razonable.
- *Propuestas* (herramientas nuevas): Spectral con un ruleset corto (operationId, errores documentados, `additionalProperties: false`) y Schemathesis contra la API levantada con PostgreSQL de prueba.
- Cada operación tiene `operation_id` estable (Ninja deriva el nombre de la función: fijá `operation_id` explícito para que el cliente TS no cambie al renombrar), `responses` con los Problem Details posibles y el permiso requerido en la descripción.

### 3.2 Convenciones (a fijar en `T20`)

No hay guía de estilo de API. Proponé en el plan de `T20` un `docs/api/style-guide.md` corto (o una sección de `application-architecture.md`, siguiendo *un tema, un lugar*) con:

- **Nombres JSON**: `snake_case`. Coincide con Pydantic, `contracts/metrics.yml`, las columnas y las 19 `FEATURE_COLS`; el cliente generado lo respeta, sin alias `camelCase` ni capa de traducción (ADR-0059). Hasta que exista el OpenAPI de `T20`, la lista canónica de endpoints, permisos y códigos es `docs/application-architecture.md` §7; después, el OpenAPI (ADR-0060).
- Rutas en plural y minúsculas; acciones de dominio como subrecurso o comando documentado (`POST /api/v1/sources/{id}/control`, `POST /api/v1/analytics/rollback`), no verbos CRUD en la ruta.
- Fechas RFC 3339 en UTC (`TIMESTAMPTZ`); IDs opacos donde no deban ser enumerables.
- **Números**: las features y probabilidades viajan como números JSON (`float64` ida y vuelta, sin redondear en la API, `RN-13`). JSON no admite `NaN` ni `Infinity`: definí si una feature no finita se rechaza, se envía como `null` o no puede existir, y probalo. Verificá en `T20` cómo serializa un `NaN` el renderer de Ninja (`NinjaJSONEncoder`, sobre `json` de la biblioteca estándar, emite `NaN` por defecto, que no es JSON válido) y fijá un renderer con `allow_nan=False` o la conversión explícita.
- Recurso único sin envoltorio; colecciones `{"data": [...], "next_cursor": ...}`.
- Enums (`state`, estados de job, severidad) documentados como extensibles: la web debe tolerar valores nuevos con una rama por defecto.

### 3.3 Versionado

- Un único consumidor propio (la web) que se despliega junto con la API: se evoluciona compatible dentro de `/api/v1` y no se crea `/v2` por un cambio.
- `GET /api/v1/meta/compliance` y `GET /api/v1/health` son públicos: tratalos como contrato estable. `GET /api/v1/meta/governance` (`T21`) exige `governance:view` (ADR-0053 §5).
- `Deprecation` (RFC 9745) y `Sunset` (RFC 8594) sólo si aparecen consumidores externos.

## 4. Semántica y errores

| Caso | Respuesta |
|---|---|
| Creación sincrónica (fuente, regla, corte; las cuentas se crean en `/ops/`) | `201` + `Location` |
| Trabajo diferido (`analyze-clip`, `analytics/runs`, `rollback`) | `202` + `Location` del recurso de seguimiento (§6.2) |
| Sin contenido (logout, revocar sesión) | `204` |
| Sin sesión válida | `401` |
| Sin el permiso | `403` |
| Inexistente o ajeno sin revelar existencia | `404` |
| Regla de negocio o conflicto (`PersistenceConflictError`, validación HITL ya registrada) | `409` |
| Versión desactualizada / falta `If-Match` (si se adopta ETag) | `412` / `428` |
| Upload que excede tamaño | `413` |
| Formato de medio no soportado | `415` |
| Entrada válida en forma pero inválida en dominio (Pydantic, `PersistenceValidationError`, `Accident` sin nota) | `422` |
| Usuario con 2 jobs `queued`/`running` pide otro upload (ADR-0051 §5) | `429` + `Retry-After` |
| Upload de clip sin la declaración «Tengo derecho a usar este video» (ADR-0057 §2) | `422` con `code = "rights_attestation_required"` |
| Crear, reemplazar o arrancar una fuente RTSP/HLS con `VAAET_ENABLE_RTSP_HLS=false` (valor por defecto; la API no arranca con perfil `demo` y `true`; ADR-0057 §1, ADR-0060 §6) | `422` con `code = "source_kind_disabled"`; la SPA consulta `GET /api/v1/sources/kinds` para no ofrecerla |
| Arrancar una fuente archivada (`POST /api/v1/sources/{id}/control`, ADR-0060 §5) | `409`; archivar no se revierte |
| Borrar el video de un job con una ventana `Accident` efectiva sin `media:delete_accident` (ADR-0061 §3) | `403`; `DELETE /sources/{id}/media` omite esas ventanas; cada borrado deja dos filas en `media_deletions` (pedido de la API y resultado del worker) |
| `POST /api/v1/jobs/{id}/cancel` sobre un job que no está `queued` (ADR-0061 §10) | `409` |
| `POST /api/v1/hitl/validations` sobre una ventana ya validada o cuya última presentación es de otra persona (ADR-0061 §4) | `409` con `code = "review_window_taken"`; `media-check` sobre esa ventana, `403` |
| `DELETE /api/v1/jobs/{id}/media` o `/sources/{id}/media` con ventanas pendientes sin `?confirm_pending_review=true` (ADR-0058 §5) | `409` con `code = "media_pending_review"`; con el job `queued`/`running`, `409 job_running`; aceptado, `202` (el worker borra) |
| Pedir medios ya borrados por retención, buffer o a mano (ADR-0058 §3) | `404` en `/media/*`; el job sigue devolviendo sus resultados con `media_deleted_at` |
| Login fallido o cuenta bloqueada | `401` `invalid_credentials`, idénticos (ADR-0051 §2) |
| Cuenta con reset pendiente | `403` `password_change_required`, salvo `auth/me`, `auth/password`, `auth/logout` |
| Base no disponible (`DatabaseOperationError`) | `503` |
| Inesperado | `500` sin detalle |

- Problem Details: `type`, `title`, `status`, `detail` (opcional y redactado), `instance` (ruta) y extensiones `code` (estable, en `SCREAMING_SNAKE_CASE`, la API de máquina) y `request_id`. Validación con `errors: [{field, message}]` **sin** repetir el valor recibido (podría ser una contraseña).
- `type`: decidí en `T20` entre `about:blank` y URIs propias resolubles; no inventes un dominio que no existe.
- Catálogo de `code` en un solo lugar (propuesta: junto a la guía de estilo); la web hace `switch` por `code`, no por `title`.
- Un error se loguea **una vez**, en el handler, con `request_id` y `code`.

Esqueleto del handler, paginación y concurrencia en `references/patterns.md`.

## 5. Recursos: paginación, concurrencia, caché

- **Paginación keyset** para colecciones que crecen (`/alerts/history`, jobs, historial de validaciones; no hay `/users`, ADR-0049 §6): orden total `(created_at, id)`, cursor opaco validado, `limit + 1` para saber si hay siguiente, `limit` acotado por el servidor e índice que empiece por el filtro. Offset sólo para listas chicas y acotadas (fuentes, reglas).
- **Cola HITL**: no es una colección paginable. `GET /hitl/queue?mode=priority|blind` entrega el siguiente ítem (o un lote chico) según las reglas de triage y muestreo; no expone la predicción del MLP antes del `POST`. Asignación concurrente entre revisores: definila (por ejemplo, reserva con `SKIP LOCKED` y vencimiento) antes de implementarla.
- **Concurrencia optimista** (*propuesta*): `ETag` fuerte desde una columna `version` e `If-Match` obligatorio en `PUT /alerts/rules/{id}` y `PATCH /sources/{id}`, donde dos `admin` pueden pisarse. `UPDATE … WHERE version = :v`; `412` si no coincide, `428` si falta. Requiere columna nueva (migración).
- **Caché HTTP**: respuestas autenticadas con `Cache-Control: private, no-store` por defecto. Excepción con valor real: lecturas de `gold` (`/analytics/*`) con `ETag` derivado de la versión publicada en `ops.publication` y `If-None-Match` → `304` (*propuesta*).
- Sin caché de aplicación compartida (no hay Redis). Una caché en memoria del proceso sólo acotada (LRU + TTL) y para datos no críticos; nunca permisos, sesiones ni estado HITL.

## 6. Idempotencia, trabajo diferido y eventos

### 6.1 Idempotencia: primero claves naturales

| Operación | Riesgo de reintento | Estrategia preferida |
|---|---|---|
| `POST /hitl/validations` | doble etiqueta de la misma ventana | clave natural + `UNIQUE` en la escritura append-only → segundo intento `409` (o devolver la existente); verificá la restricción real en `vaaet_persistence` |
| `POST /jobs/analyze-clip` | dos jobs por un mismo upload reintentado | hash SHA-256 del archivo + fuente como clave de deduplicación, o `Idempotency-Key` |
| `POST /analytics/runs`, `/rollback` | corridas duplicadas | el runner ya es idempotente por diseño y usa `pg_advisory_lock`; deduplicar pedidos pendientes iguales |
| `POST /ml/retraining-cuts` | dos cortes por doble clic | clave natural o confirmación explícita; los cortes son inmutables |
| Evaluación de alertas | alertas duplicadas | cooldown atómico por regla y fuente (`T23`), sin SELECT-then-INSERT; `dedup_key` = `{alert_type}:{sujeto}:{balde}` (ADR-0061 §5) |

`Idempotency-Key` genérico (tabla con reserva atómica `INSERT … ON CONFLICT DO NOTHING`, huella del payload, `409` en curso, `422` con otra huella) es la herramienta para cuando no hay clave natural. Es una tabla nueva: proponela sólo donde un reintento produce un efecto dañino que no se puede deduplicar de otra forma. Nunca en memoria del proceso.

### 6.2 Trabajo diferido (async request-reply)

```text
POST /api/v1/jobs/analyze-clip     → 202, Location: /api/v1/jobs/{job_id}
GET  /api/v1/jobs/{job_id}         → 200 {"status": "queued|running|succeeded|failed", ...}
progreso en vivo                   → evento SSE con el id del job
```

- Los estados son los de `analysis_jobs` (ADR-0044 §6); el reintento de jobs huérfanos y el máximo de 3 intentos son del worker. `GET /jobs`, `GET /jobs/{id}` y `POST /jobs/{id}/cancel` exigen `sources:manage` y el progreso llega también por el topic `jobs` del SSE (ADR-0051 §5, ADR-0061 §10). Un huérfano por reinicio vuelve a la cola sin consumir intento (ADR-0061 §8).
- La autorización del recurso de seguimiento es la misma que la de la operación que lo creó.
- `analytics/runs` y `rollback` devuelven `202` porque sólo insertan en `ops.run_requests`; el `olap-runner` ejecuta (la API nunca corre el pipeline).

### 6.3 Eventos: `LISTEN/NOTIFY` como señal, la base como verdad

- `NOTIFY` se emite **en la misma transacción** que el cambio y sólo se entrega si confirma: cumple el papel del outbox sin tabla extra. Lleva una señal chica (`source_id`, tipo, id, < 1 KB) y la API lee el detalle de la base.
- Una notificación se **pierde** si la API no estaba escuchando (reinicio, conexión caída). Al (re)conectar el `LISTEN`, reconciliá leyendo de la base lo ocurrido desde el último id conocido. Sin eso, la web pierde eventos en silencio.
- **Webhooks salientes de alertas** (`T23` entrega la función de envío en `vaaet_api.platform.webhooks`, sin Django y con la biblioteca estándar; ADR-0053 §3): persistí primero el evento de alerta con `delivery_status = 'pending'` (también la prueba de una regla, con `is_test = true`) y un `dedup_key` único; la entrega la hace el worker desde `T25`, tomando los pendientes con `FOR UPDATE SKIP LOCKED`, con timeout corto, hasta 3 intentos con espera exponencial y tope total de 30 s, resultado en `delivery_status` (ADR-0051 §6), sin SMTP, payload redactado (sin secretos, DSN, URLs firmadas ni imágenes) y registro del resultado. Los **Destinos de alertas** los gestiona sólo `super_admin` (`alert_destinations:manage`) en `/api/v1/alerts/destinations` (ADR-0055): la URL entra como campo de sólo escritura (`SecretStr`), se valida, se cifra como JSON `{name, provider, url}` con `nacl.public.SealedBox` y la clave **pública** (la API nunca tiene la privada; no arranca si la recibe) y se guarda en `BYTEA`. Ninguna respuesta la devuelve: sólo nombre, proveedor, pista pública por proveedor (nunca caracteres del token) y estado; el selector de reglas usa `GET …/destinations/options` (`alerts:configure`). El `422` descarta `input` y `ctx` de los errores de validación. Crear, editar, desactivar o activar exige reautenticación en los últimos 5 min (`403 reauthentication_required`); cambiar `name` o `provider` exige reenviar `url`. El worker descifra en memoria, verifica nombre y proveedor contra la fila y nunca loguea `str(exc)` de `urllib`. Destino inactivo → `skipped`. La regla referencia el destino por FK; un destino en uso se desactiva, no se borra, y cada acción deja una fila append-only sin la URL. Sólo se envía a `api.telegram.org`, `discord.com` o `hooks.slack.com` por `https` y puerto 443, validando el host sobre la URL parseada, rechazando credenciales embebidas y con un manejador de `urllib.request` que convierte toda redirección en error; esa allowlist de hosts reemplaza el chequeo DNS contra destinos privados (ADR-0054 §5). El tipo de la regla es uno de los 8 del **Catálogo de alertas** (ADR-0054 §1) y el texto sale de una plantilla por tipo: `incident_candidate` nunca dice «accidente» (`RN-05`). Nunca prometas *exactly-once*: es "al menos una vez" y el receptor debe tolerar duplicados.

## 7. Runtime

- **Threadpool y pool de conexiones alineados.** Las vistas síncronas corren en hilos bajo ASGI, pero `.env.example` fija `VAAET_DB_POOL_SIZE=2` y `VAAET_DB_MAX_OVERFLOW=0` por proceso. Con más de 2 requests concurrentes a la base, el resto espera hasta `VAAET_DB_POOL_TIMEOUT` (30 s) y termina en `503`. En `T20` fijá juntos el tamaño del pool por engine, la conexión del ORM y `--limit-concurrency` de uvicorn, y validalo con una prueba de carga del perfil demo.
- **Un proceso**: no uses `--workers N` (rompe el fan-out SSE en memoria y los ring buffers). Escalar a más procesos exige mover el fan-out (ADR nuevo).
- **SSE**: única vista `async`, `GET /api/v1/events?topics=overlay:{source_id},alerts,jobs` (cada topic con su permiso; `403` antes de abrir), sesión comprobada cada 15 s por reloj y renovación de actividad como máximo una vez por minuto (`auth-django-sessions-bff-python-ts` §3, ADR-0051 §4–§5), ring buffer por topic (900 eventos para `overlay:*`) con id de secuencia global, `Last-Event-ID` (si el id salió del buffer, evento `resync`), heartbeat de 15 s y buffering del proxy desactivado (Caddy `flush_interval -1`). Límite de conexiones SSE por usuario para que una pestaña olvidada no agote recursos.
- **Uploads**: `UploadedFile` de Django (`File` de Ninja) hacia disco temporal en streaming (`FILE_UPLOAD_HANDLERS` con `TemporaryFileUploadHandler`), verificación de tamaño mientras se lee (no confiar en `Content-Length`), límite también en Caddy (`request_body max_size`), validación del contenedor y la duración antes de encolar, y archivo movido al volumen de medios sólo si pasa.
- **Medios**: video y fotogramas no pasan por Django: Caddy sirve `/media/*` con `Range` después de un `forward_auth` a `GET /api/v1/auth/media-check` (`T20`, ADR-0053 §4), que devuelve `204`, `401` o `403` según la sesión y el permiso (`monitor:view` o `hitl:review`; ADR-0051 §5). Sobre `/media/hitl/{prediction_id}/` exige además que la última presentación de esa ventana sea de esa persona, para que nadie recorra ventanas ciegas (ADR-0061 §4).
- **Timeouts**: Caddy ↔ uvicorn (`--timeout-keep-alive` mayor que el idle del proxy), `statement_timeout`/`lock_timeout` de los roles SQL, timeout de webhooks. SSE no lleva timeout de lectura del proxy (sí heartbeat).
- **Apagado**: `--timeout-graceful-shutdown` menor que el `stop_grace_period` de Compose; al recibir SIGTERM, cerrar los streams SSE con un evento para que el apagado no espere conexiones eternas y cerrar el `LISTEN` y los engines.
- **Health**: `GET /api/v1/health`, también para el healthcheck de Compose (ADR-0051 §5). Contenido sugerido: proceso vivo, bundle validado (`RN-06`) y base accesible, redactado y fuera de las métricas de negocio.

## 8. Seguridad (OWASP API Top 10, en lo que aplica)

| Riesgo | En VAAET |
|---|---|
| API1 BOLA | casi todos los recursos son globales y se autorizan por permiso; los que tienen dueño (sesiones propias) filtran por `user_id` en la query y responden `404` si son ajenos |
| API2 autenticación | sesión de Django en cookie `HttpOnly`, CSRF + `Origin` en toda mutación, sesión leída de la base en cada request (`auth-django-sessions-bff-python-ts`) |
| API3 BOPLA | `extra="forbid"` en la entrada; schema de respuesta en la salida; cola HITL sin predicción del MLP; `role`/`is_active` nunca asignables por la API (sólo el admin `/ops/`) |
| API4 consumo de recursos | límites de §2.5, cola del worker acotada, `limit` máximo, allowlist analítica, timeouts SQL |
| API5 BFLA | `require(Permission.X)` y matriz de 6 roles en tests |
| API6 flujos sensibles | login (bloqueo por cuenta), upload de clips (worker de concurrencia 1 = recurso más caro) |
| API7 SSRF | destinos de webhooks: allowlist de hosts (ADR-0054 §5); fuentes RTSP/HLS: primera barrera en la aplicación con la lista cerrada de IP de ADR-0056 §4 (la fuente de la regla; no la copies) y filtro de red en la demo AWS como garantía. La URL completa es de sólo escritura y se cifra como la de un destino; la respuesta devuelve la URL visible (esquema, host y puerto) sólo con `sources:manage`; `kind` es inmutable |
| API8 configuración | sin CORS (mismo origen); `/docs` y `/openapi.json` en `demo` según decisión de `T20`; headers de seguridad en Caddy |
| API9 inventario | un único `/api/v1` documentado en el JSON versionado |
| API10 APIs de terceros | respuestas de webhooks no se procesan más allá del código de estado |

Rate limiting distribuido no aplica (no hay Redis ni varias réplicas); el bloqueo por cuenta del login es de ADR-0049 §5 (`django-axes`); la limitación por IP es requisito previo a producción. Para clips, como máximo 2 jobs `queued` o `running` por usuario y `429` al excedente (ADR-0051 §5); Caddy no aplica rate limit.

## 9. Observabilidad

- Logs JSON con `timestamp`, `level`, `request_id`, `method`, `route` (plantilla), `status`, `duration_ms`, `user_id` y `code`; redacción de cookies y cuerpos sensibles.
- Métricas mínimas aunque no haya stack de métricas: duración por ruta, errores por `code`, ocupación del pool, longitud y edad de la cola de jobs, conexiones SSE abiertas, latencia de `NOTIFY` a SSE. OpenTelemetry/Prometheus son *propuestas* (dependencias y servicios nuevos en una demo de costo cero).
- Cardinalidad acotada: nunca ids ni URLs concretas como etiquetas.

## 10. Pruebas

| Tipo | Qué | Cómo |
|---|---|---|
| Unidad | mapeo de errores, cursor, reglas de cola HITL | pytest |
| API | cada endpoint con `pytest-django` y el cliente de pruebas (de Ninja o de Django con `enforce_csrf_checks=True`) sobre fakes | `testing.md` |
| Integración | endpoints contra PostgreSQL 17 desechable, constraints, roles SQL | marca `postgres` |
| Contrato | export + cliente sin drift; *propuesta*: oasdiff y Schemathesis | CI |
| Seguridad | matriz de 6 roles (`401`/`403`), BOPLA (`extra` rechazado, campos ocultos), sesión ajena `404`, `Origin`, SSRF de webhooks | negativos generados desde `roles.md` |
| Concurrencia | cooldown de alertas sin duplicados; doble validación HITL → una; dos `PUT` con el mismo `ETag` → un `412` (si se adopta) | `ThreadPoolExecutor` contra PostgreSQL real |
| Resiliencia | base caída → `503`; webhook lento o caído no frena la alerta; `LISTEN` reconectado reconcilia | stub HTTP, cortar conexión |
| Carga | perfil `demo-cpu`: SSE abiertos + uploads + lecturas analíticas, p95 por ruta | propuesta (k6/Locust son dependencias) |

Un `200` aislado no prueba idempotencia, autorización ni comportamiento bajo carga.

## 11. Antipatrones

`200` con error o todo `500` · verbos CRUD en la ruta · `GET` con efectos · errores fuera de RFC 9457 o con trazas/SQL · excepción pública sin mapeo · `code` ausente o cambiante · respuesta sin schema declarado · entrada sin `extra="forbid"` · `limit` ilimitado u orden interpolado · contrato o cliente generado desactualizados · `/v2` por un cambio · lógica de negocio en el router o en la SPA · visión o inferencia dentro de la API · llamada síncrona a la base dentro de `async def` · `--workers N` con SSE en memoria · concurrencia sin alinear con un pool de 2 · `csrf_exempt` o CORS · upload leído entero en RAM o confiando en `Content-Length` · `NOTIFY` tratado como entrega garantizada · webhook enviado dentro del request o sin timeout · URL de destino fuera de la allowlist de hosts o con redirecciones seguidas (ADR-0054 §5) · reintentos en varias capas o sin jitter · idempotencia en un dict en memoria · check-then-insert · predicción del MLP antes del `POST` HITL · `NaN` serializado como JSON inválido · redondear features en la API · logs con cookies o URLs de webhooks · métricas con ids · Redis, Kafka, gRPC, GraphQL, WebSocket o breakers sin un problema medido.

## 12. Disparadores para un ADR nuevo

| Situación | Evaluar |
|---|---|
| Consumidores externos (partners, otra app) | API keys hasheadas o OAuth, rate limit por consumidor, deprecación con `Sunset`, contrato con oasdiff obligatorio |
| Más de un proceso o réplica de la API | fan-out SSE fuera del proceso (Redis o `LISTEN` por réplica), rate limit compartido |
| Interacción bidireccional real en vivo | WebSocket |
| Webhooks entrantes | firma HMAC, ventana de tiempo, inbox con `UNIQUE(event_id)` |
| Dependencia remota con fallos sostenidos en el camino del usuario | timeout + breaker + fallback explícito |
| Necesidad medida de menos round trips con vistas muy distintas | BFF de lectura o GraphQL, con límites de costo |

## 13. Definition of Done (nivel senior)

- Endpoints con método, códigos, permiso, límites y esquemas explícitos; contrato y cliente regenerados sin drift.
- RFC 9457 con mapeo exhaustivo probado y `code` estable; nada interno expuesto.
- Matriz de permisos y pruebas BOLA/BFLA/BOPLA verdes; `Origin` probado.
- Paginación keyset donde la colección crece; idempotencia resuelta (clave natural o `Idempotency-Key`) en `POST` con efectos, con prueba concurrente.
- Trabajo pesado en el worker con `202` y recurso de seguimiento; eventos con reconciliación tras reconexión.
- Webhooks con timeout, redacción, validación SSRF y entrega fuera del request.
- Pool y concurrencia de uvicorn alineados y medidos; apagado ordenado con SSE; `GET /api/v1/health`.
- Logs JSON redactados con `request_id`; decisiones pendientes de §3.2 y §7 resueltas en el plan y documentadas en un solo lugar.
