---
name: fastapi-backend-engineering
description: Implementar, revisar y operar el backend FastAPI de VAAET (vaaet-app/api, paquete vaaet_api, Python >=3.12, bloqueado hasta T20) según ADR-0044 §5–§9 — dominios auth/streams/hitl/alerts/analytics/ml_ops con router → service → vaaet_persistence, create_app + lifespan (validate_manifest, un engine SQLAlchemy síncrono por rol SQL), pydantic-settings con prefijo VAAET_ y SecretStr, DI con Annotated, endpoints def con DB y SSE async def, la trampa del commit después del yield, threadpool vs pool de conexiones, nada bloqueante en el event loop (LISTEN/NOTIFY con psycopg2, uploads de 200 MB), errores de dominio → RFC 9457 sin HTTPException en service, autorización por permiso y por recurso, worker de jobs analysis_jobs con concurrencia 1 en lugar de BackgroundTasks/Celery, tareas periódicas con advisory lock, Uvicorn de un proceso detrás de Caddy, health, logs JSON con request_id y pruebas con TestClient, dependency_overrides y PostgreSQL 17 desechable. Indica qué recetas genéricas no aplican (SQLAlchemy async, JWT/PyJWT, Redis, Celery/ARQ, httpx con retries, Testcontainers, OpenTelemetry, multi-tenant, --workers N). Usala siempre que se escriba o revise main.py, lifespan, settings, dependencias, routers, services, el worker o los tests de vaaet_api, o se prepare T20–T25, SPEC-06/07/08, aunque no se diga "FastAPI".
---

# Ingeniería del backend FastAPI de VAAET

Guía operativa para agentes, derivada de SKL-PRO-FASTAPI-001 v2.0 y adaptada al repo. No reemplaza a [ADR-0040](../../../docs/adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §5–§10, [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0048](../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md), [`application-architecture.md`](../../../docs/application-architecture.md), [`testing.md`](../../../docs/testing.md) ni a `SPEC-06` (#51), `SPEC-07` (#52), `SPEC-08` y `T20`–`T25`: ante conflicto, mandan ellos.

Prioridades: correctitud (y reglas `RN-xx`) → seguridad → claridad → robustez → observabilidad → rendimiento → simplicidad.

Reparto con las skills hermanas (esta skill cubre **cómo se arma el servicio FastAPI**; no dupliques el resto):

| Tema | Skill |
|---|---|
| Contrato HTTP, códigos, RFC 9457 y `EXCEPTION_MAP`, paginación, SSE, webhooks, límites, OWASP API | `api-engineering-python-ts` (y su `references/patterns.md`) |
| Capas `router` → `service` → `vaaet_persistence` | `layered-architecture-python-ts` |
| Tokens, cookies, `Origin`, contraseñas, `require(Permission.X)` | `auth-hybrid-jwt-refresh-python-ts`, `auth-accounts-passwords-authorization-python-ts` |
| SQL, `SKIP LOCKED`, `LISTEN/NOTIFY`, roles, Alembic | `postgresql-engineering` (DDL sólo en `vaaet-persistence`, `RN-12`) |
| Worker y Medallón como etapas | `pipes-and-filters-data-engineering-python-ts` |
| Lenguaje y estilo Python | `python-engineering`; workspace uv y extras: `python-project-configuration` |
| Imagen, Uvicorn, Caddy, Compose | `docker-production-containers` |

## 0. Estado y condiciones de uso

- `vaaet-app/api` **no existe** hasta `T20`; no crees archivos ahí antes (hook `PreToolUse`). Antes, usá esta guía para planificar o revisar.
- `vaaet_api` exige Python `>=3.12,<3.14` y es miembro del workspace uv. Sumarlo al workspace choca con la matriz 3.10–3.11 (ver `python-project-configuration`); se resuelve en `T55`/`T20`, no en un PR de feature.
- Dependencias decididas: FastAPI, Starlette, Pydantic 2, `pydantic-settings`, Uvicorn, SQLAlchemy 2 **síncrono** con el driver de `vaaet-persistence` (`psycopg2-binary` hoy), `vaaet-core[vision,inference]`, `vaaet-persistence[analytics]`. La librería de Argon2 está pendiente (`auth-accounts-passwords-authorization-python-ts`). **Cualquier otra** (httpx para webhooks, `stamina`, `asgi-lifespan`, Testcontainers, `structlog`, OpenTelemetry) requiere aprobación y registro de licencia.
- Comentarios y docstrings en español rioplatense formal (`AGENTS.md`).

## 1. Reglas duras

- **Routers delgados**: parsear → dependencia de permiso → `service` → `response_model`. Sin SQL, sin `commit`, sin `vaaet-core` directo en el router.
- **SQL sólo en `vaaet_persistence`** (funciones que reciben `Connection`). `vaaet_api` no define modelos ORM ni tablas.
- El `service` abre **una** transacción por caso de uso y confirma **antes** de devolver. Nunca `commit` en el código de salida de una dependencia `yield` (corre después de enviar la respuesta).
- `service` y `vaaet_persistence` no importan `fastapi`, `starlette` ni `HTTPException`; los errores se traducen en el handler único de `core/errors.py`.
- **Endpoints que tocan la base: `def`** (threadpool). SSE: `async def`, sin I/O bloqueante en el loop.
- Recursos (engines, bundle validado, catálogos de `contracts/`) en `lifespan`; nada pesado al importar.
- Configuración tipada y validada al arrancar; secretos como `SecretStr`, nunca en logs.
- Todo input con límites; toda salida con schema explícito (`api-engineering-python-ts` §2).
- Trabajo durable en `analysis_jobs` (worker), nunca en `BackgroundTasks`.
- Uvicorn de **un solo proceso**: el fan-out SSE vive en memoria (ADR-0044 §6). `--workers N` lo rompe.

## 2. Estructura (ADR-0044 §5)

```
vaaet-app/api/src/vaaet_api/
├── main.py              # create_app(), lifespan, middleware, handlers, include_router
├── core/
│   ├── settings.py      # Settings(BaseSettings), prefijo VAAET_
│   ├── db.py            # Engines (uno por rol SQL), dependencias get_engines
│   ├── errors.py        # EXCEPTION_MAP, problem(), install_error_handlers
│   ├── security.py      # current_session, Permission, ROLE_PERMISSIONS, require(), chequeo de Origin
│   ├── logging.py       # formateador JSON, request_id
│   ├── middleware.py    # request_id, límite de body
│   └── platform_router.py  # /health, /api/v1/meta/compliance
├── auth/ streams/ hitl/ alerts/ analytics/ ml_ops/
│   ├── router.py · service.py · schemas.py
├── worker/__main__.py   # python -m vaaet_api.worker
└── openapi_export.py
```

- Los dominios no se importan entre sí; lo compartido va a `core`. `lint-imports` lo hace cumplir (contrato a declarar en `T20`).
- Sin `repository.py` en la API: el repositorio es `vaaet_persistence`.
- Sin `utils.py` sin dueño.

## 3. Configuración

```python
# core/settings.py — forma orientativa; nombres finales en T20
from functools import lru_cache
from typing import Literal
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAAET_", extra="ignore")

    env: Literal["development", "test", "demo"] = "development"   # vocabulario compartido con python-project-configuration
    public_origin: str                                   # para el chequeo de Origin y como `iss` del access (ADR-0048)
    model_revision: str                                  # model/prod-vX.Y.Z; rechaza "latest"
    model_dir: str
    contracts_dir: str
    db_pool_size: int = Field(default=2, ge=1, le=20)
    db_max_overflow: int = Field(default=0, ge=0)
    db_pool_timeout: int = Field(default=30, ge=1)
    threadpool_tokens: int = Field(default=40, ge=1)     # alinear con el pool: ver §6
    max_upload_bytes: int = 200 * 1024 * 1024            # ADR-0044 §9
    hitl_blind_rate: float = Field(default=0.10, ge=0.05, le=0.10)
    # DSN y credenciales por rol: SecretStr, nunca con default


@lru_cache
def get_settings() -> Settings:
    return Settings()  # falla al arrancar si falta o es inválida una variable
```

- Las variables `VAAET_DB_*` ya existentes (`.env.example`, `vaaet_persistence.settings`) se **reutilizan**; no dupliques nombres. Si la API necesita settings por rol, extendé la convención en `T20` y actualizá `.env.example` en el mismo PR.
- `.env` sólo local y fuera de Git. En tests, `app.dependency_overrides[get_settings]` o variables del entorno de test.

## 4. `create_app` y `lifespan`

```python
# main.py — forma orientativa
from contextlib import asynccontextmanager
import anyio
from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    anyio.to_thread.current_default_thread_limiter().total_tokens = settings.threadpool_tokens
    validate_bundle_or_die(settings)          # validate_manifest() (RN-06): si falla, no arranca
    engines = build_engines(settings)         # un Engine síncrono por rol SQL (ADR-0044 §8)
    app.state.engines = engines
    app.state.streams = StreamHub()           # fan-out SSE en memoria
    listener = start_notify_listener(engines, app.state.streams)   # hilo dedicado, ver §6
    try:
        yield
    finally:
        app.state.streams.close()             # corta los SSE abiertos para un apagado ordenado
        listener.stop()
        for engine in engines.all():
            engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="VAAET API", version=__version__, lifespan=lifespan,
                  docs_url=..., redoc_url=..., openapi_url=...)   # exposición en demo: pendiente
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_upload_bytes)
    install_error_handlers(app)
    app.include_router(platform_router)
    for router in (auth.router, streams.router, hitl.router, alerts.router, analytics.router, ml_ops.router):
        app.include_router(router, prefix="/api/v1")
    return app
```

- Factory para tests sin efectos de import; `app = create_app()` sólo en el módulo que importa Uvicorn.
- `validate_bundle_or_die`: la API y el worker no arrancan con un bundle inválido o con `latest` (`RN-06`, ADR-0044 §6).
- Middleware ASGI puro (no `BaseHTTPMiddleware`) en el camino de SSE y uploads.
- **Sin CORS**: same-origin (ADR-0044 §7). Agregar `CORSMiddleware` es un cambio de topología.
- **Exposición de `/docs`, `/redoc`, `/openapi.json` en `demo`: pendiente** (ver `api-engineering-python-ts`). No la resuelvas en silencio.

## 5. Dependencias y transacciones

```python
# core/db.py
from typing import Annotated
from fastapi import Depends, Request

def get_engines(request: Request) -> Engines:
    return request.app.state.engines

EnginesDep = Annotated[Engines, Depends(get_engines)]

# alerts/router.py
@router.patch("/alerts/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(rule_id: int, body: AlertRulePatch, engines: EnginesDep,
                principal: Annotated[Principal, Depends(require(Permission.ALERTS_CONFIGURE))]) -> AlertRuleOut:
    return AlertRuleOut.model_validate(service.update_rule(engines, principal, rule_id, body.to_command()))

# alerts/service.py — sin FastAPI
def update_rule(engines: Engines, actor: Principal, rule_id: int, cmd: UpdateRule) -> AlertRule:
    with engines.app_runtime.begin() as conn:          # commit al salir; rollback ante excepción
        rule = persistence.alerts.get_rule(conn, rule_id)
        if rule is None:
            raise NotFound("alert_rule")
        updated = persistence.alerts.update_rule(conn, rule_id, cmd)
        persistence.audit.record(conn, actor.user_id, "alert_rule.updated", rule_id)
    return updated
```

- Dependencias que sólo ensamblan objetos pueden ser `async def` (sin salto de hilo); las que hacen I/O síncrono, `def`.
- FastAPI cachea una dependencia por request: `current_session` se resuelve una vez aunque varias dependencias la pidan.
- Una dependencia `yield` que captura una excepción la **re-lanza**; si la traga, el handler RFC 9457 nunca la ve.
- **Sin llamadas HTTP dentro de una transacción** (webhooks de alertas: después del commit, o desde el worker).
- Elegí el engine del **rol** que corresponde (`vaaet_reviewer_role` para HITL, `vaaet_olap_reader_role` para gold, etc.): es la segunda barrera de autorización (ADR-0044 §8).

## 6. Concurrencia: threadpool, pool y event loop

| Situación | Forma correcta en VAAET |
|---|---|
| Endpoint que consulta o escribe PostgreSQL | `def` (threadpool de AnyIO) |
| SSE | `async def` que lee de colas en memoria del `StreamHub`; nunca consulta la base en el loop |
| `LISTEN/NOTIFY` con `psycopg2` (bloqueante) | Un **hilo dedicado** con su propia conexión que hace `select()` y publica en el hub con `loop.call_soon_threadsafe`; reconexión con reconciliación desde la base (`api-engineering-python-ts` §6) |
| Lectura de detalle tras un `NOTIFY` dentro de SSE | `await anyio.to_thread.run_sync(...)` o resolver en el hilo del listener |
| Upload de clip (≤ 200 MB) | Endpoint `def` que copia `UploadFile` a disco por bloques calculando SHA-256 en el mismo pase; nada de `await file.read()` completo |
| Inferencia (`vaaet-core`, YOLO) | **Nunca** en la API: va al worker (ADR-0044 §6) |
| Webhook saliente de alertas | Fuera de la transacción, con timeout explícito; mecanismo (worker vs. API) lo fija `T23` |

- **Threadpool vs. pool**: 40 hilos contra `VAAET_DB_POOL_SIZE=2` y `MAX_OVERFLOW=0` hace que las requests esperen hasta `POOL_TIMEOUT=30` s. Alineá `threadpool_tokens` con el pool (o el pool con la carga) y medilo; decisión de `T20`.
- En desarrollo, `PYTHONASYNCIODEBUG=1` detecta callbacks lentos en el loop.
- El worker no usa asyncio: bucle síncrono `SELECT … FOR UPDATE SKIP LOCKED`, latido cada 15 s, concurrencia 1.

## 7. Errores, autenticación y autorización

- Excepciones de dominio propias en `core` (`NotAuthenticated`, `Forbidden`, `NotFound`, …) y las de `vaaet.exceptions` y `vaaet_persistence.exceptions` se traducen en **un** módulo con mapeo explícito y testeado. Formato, códigos y test: `api-engineering-python-ts` §4 y `references/patterns.md` §1 y §6. No crees un segundo esquema de categorías.
- `RequestValidationError` → `422` sin el valor recibido (puede ser una contraseña). `raise … from exc` para conservar la causa. Un error se loguea una vez, en el handler.
- **Autenticación**: access JWT EdDSA de 10 min + refresh opaco rotado en cookies `HttpOnly` (ADR-0048), con `Authorization: Bearer` aceptado y con precedencia sobre las cookies. `PyJWT[crypto]` se agrega en `T20` con confirmación. Código de referencia en `auth-hybrid-jwt-refresh-python-ts` `references/fastapi-hybrid.md`.
- **Autorización**: grueso con `require(Permission.X)` en el router; fino por recurso en el `service` (por ejemplo, `DELETE /auth/sessions/{id}` sólo si la familia es del usuario, si no `404`). Mutaciones y permisos críticos usan el principal comprobado contra la base. No hay tenants.
- Chequeo de `Origin` en toda request mutante sin `Authorization` (ADR-0048 §4); nunca se relaja para que Next "funcione".

## 8. Trabajo en background y periódico

| Necesidad | Mecanismo en VAAET |
|---|---|
| Analizar un clip o un segmento RTSP/HLS | Fila en `vaaet_ops.analysis_jobs` → worker (`202` + recurso de job) |
| Efecto ligado a una escritura (alerta, cierre de ventana, fin de job) | Escritura + `NOTIFY` en la misma transacción; la API reconcilia desde la base |
| Corrida Medallón manual, backfill o por evento | Fila en `ops.run_requests` → `olap-runner` (la API nunca ejecuta el pipeline) |
| Purga de sesiones vencidas | Tarea periódica del worker (`T20`/`T25`) |
| Efecto breve y prescindible después de responder | `BackgroundTasks`, sólo si perderlo no importa (casi nunca en VAAET) |

- Hay **una** réplica de cada servicio, pero toda tarea periódica se protege con `pg_try_advisory_lock` igual: un reinicio puede solaparse con la ejecución anterior y el `olap-runner` ya usa ese patrón.
- Tareas idempotentes, en UTC, con métrica o log de último éxito.
- Celery, ARQ, Dramatiq, TaskIQ, APScheduler y Redis **no** forman parte del stack.

## 9. Pruebas

| Nivel | Cómo | Qué (criterios de `testing.md`) |
|---|---|---|
| Unit | pytest de `service` con `vaaet_persistence` y `vaaet-core` falsos | Reglas: `Accident` sólo humano, muestreo ciego, transiciones, permisos por recurso |
| API | `TestClient(create_app())` dentro de `with` (ejecuta el `lifespan`) + `dependency_overrides` | RFC 9457 y mapeo exhaustivo de excepciones, `401`/`403` para los 6 roles, `422` con `extra="forbid"`, `Origin` ausente o ajeno → `403`, `413` por body grande, `response_model` sin campos internos |
| Integración `postgres` | PostgreSQL 17 desechable (servicio de CI, como `vaaet-persistence`), marcador `postgres` | Transacciones, roles SQL, `SKIP LOCKED` sin doble toma, revocación de sesiones en la misma transacción |
| Worker y SSE | `vaaet-core` falso + PostgreSQL desechable | Concurrencia 1, recuperación por latido, reanudación con `Last-Event-ID` |
| Arranque | `TestClient` con bundle inválido o `latest` | La app no arranca (`RN-06`) |

- `TestClient` es síncrono y suficiente para endpoints `def`; tests `async` con `httpx.AsyncClient` y `asgi-lifespan` sólo si se aprueban.
- Testcontainers no está adoptado: el patrón del repo es el servicio PostgreSQL de CI.
- No debilites un test para que pase (`AGENTS.md`).

## 10. Despliegue y operación

- Comando: `uvicorn vaaet_api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=<IP o red de Caddy> --timeout-graceful-shutdown <s>`. Nunca `--forwarded-allow-ips='*'` si el puerto es alcanzable sin Caddy; en Compose, la API no publica puerto al host.
- Un proceso por contenedor; escalar con `--workers` rompe SSE (§1).
- Migraciones en `db-migrate`, nunca al arrancar la API.
- Presupuesto de conexiones: `api` + `worker` + `olap-runner` + `db-migrate` por rol y clúster ≤ `max_connections` con margen; con el pool por defecto de 2 sobra.
- Health: `/health` en `platform_router` (la ruta `/health` vs `/api/v1/health` está **pendiente** de unificar en `T20`). Separar *liveness* (proceso) de *readiness* (bundle validado y base alcanzable) es propuesta; el healthcheck de Compose debe ser barato.
- Logs: `logging` estándar con formateador JSON a stdout y `request_id`; sin secretos, DSN, tokens ni cookies. Métricas y trazas (OpenTelemetry) no adoptadas.
- **Licencia del serving (`RN-14`, ADR-0022)**: `api` y `worker` instalan `vaaet-core[vision]` (Ultralytics YOLO). Toda imagen o despliegue accesible por terceros sólo se publica por la vía pública `AGPL-3.0-only` con el [checklist AGPL](../../../docs/governance/agpl-demo-release-checklist.md) completo, o con licencia Enterprise verificada fuera de Git; `/api/v1/meta/compliance` expone el enlace al código.
- Imagen: `uv sync --locked --no-dev --package vaaet-api` (nombre del miembro según `T20`), usuario no root, sin pesos YOLO horneados (`docker-production-containers`).

## 11. Lo que no aplica hoy

| Receta genérica | Por qué no | Disparador |
|---|---|---|
| SQLAlchemy async, `AsyncSession`, `lazy="raise"` | ADR-0044 §5 fija síncrono, sin ORM en la API | ADR nuevo |
| OIDC, proveedor externo, `python-jose`, HS256, otro algoritmo que EdDSA | ADR-0048: emisor propio con EdDSA | ADR nuevo |
| Redis (rate limit, idempotencia, caché) | Sin Redis ni broker (ADR-0044 §6); la LRU de ROLAP es en proceso | Más de una réplica de `api` |
| Celery, ARQ, APScheduler | Cola en PostgreSQL con concurrencia 1 | Throughput medido insuficiente |
| `httpx` con retries, circuit breaker | Sólo hay webhooks salientes, best effort | Integración con un proveedor crítico |
| Multi-tenant, BOLA por tenant | Un solo despliegue | — |
| `--workers N`, Gunicorn, PgBouncer | SSE en memoria, una instancia | Mover el fan-out fuera del proceso (ADR) |
| Idempotencia genérica con `Idempotency-Key` | Se prefieren claves naturales (`api-engineering-python-ts` §6) | Cliente externo que reintente mutaciones |

## 12. Antipatrones

Router con SQL, commit o `vaaet-core` · `HTTPException` en `service` · commit después del `yield` · `async def` con llamadas a la base · `LISTEN` con `psycopg2` en el event loop · upload leído entero en memoria · inferencia en la API · `BackgroundTasks` como cola · tarea periódica sin advisory lock · engine con un rol de más privilegio del necesario · `CORSMiddleware` "por las dudas" · relajar `Origin` · `--workers` > 1 · `--forwarded-allow-ips='*'` con puerto expuesto · secretos con default o en logs · migraciones al arrancar · tests sin `lifespan` o sólo del happy path · dependencias fuera de la lista sin aprobación.

## 13. Antes de un endpoint o feature

¿A qué dominio pertenece y qué permiso lo habilita? · ¿Qué contrato expone (entrada con límites, salida, errores)? · ¿Qué engine/rol SQL usa? · ¿Dónde empieza y termina la transacción y confirma antes de responder? · ¿Es `def` o `async def`, y bloquea el loop? · ¿Debe ir al worker? · ¿Puede repetirse? · ¿Qué pasa si la base no responde o el pool está agotado? · ¿Cómo se observa? · ¿Cómo se prueban la autorización y la falla?
