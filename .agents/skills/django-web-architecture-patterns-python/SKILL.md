---
name: django-web-architecture-patterns-python
description: Implementar, revisar y operar el backend Django de VAAET (vaaet-app/api, paquete vaaet_api, Django 6.x + Django Ninja, Python >=3.12,<3.14, bloqueado hasta T20) según ADR-0049 y ADR-0044 — nivel L2 (monolito modular) con disparadores para subir, config/ como raíz de composición y apps accounts/streams/hitl/alerts/analytics/ml_ops/platform con api.py → services.py/selectors.py → vaaet_persistence, ORM de Django sólo en el esquema vaaet_web (accounts, sesiones, django-axes, admin) y engines SQLAlchemy síncronos por rol SQL para todo lo demás, settings desde pydantic-settings con prefijo VAAET_, arranque con validate_manifest, transacciones explícitas y efectos post-commit, uvicorn ASGI de un proceso con vistas síncronas y un único SSE async, worker de analysis_jobs sin Django, tareas periódicas con advisory lock, admin en /ops/ sólo para super_admin, migraciones de Django sólo para vaaet_web en db-migrate, errores RFC 9457, pruebas con pytest-django y el TestClient de Ninja contra PostgreSQL 17. Indica qué piezas genéricas de Django no aplican (Celery, Tasks framework, Redis, Channels, DRF, réplicas, multi-tenancy, outbox, sagas, HTMX) y sus disparadores. Usala siempre que se escriba o revise settings, urls, asgi, una app, un router Ninja, un service, un modelo o migración de Django, el admin, el worker o los tests de vaaet_api, o se prepare T20–T25, SPEC-06/07/08, aunque no se diga "Django".
---

# Arquitectura y patrones del backend Django de VAAET

Guía operativa para agentes, derivada de SKL-DJANGO-ARCH-001 v1.1 y adaptada al repo. No reemplaza a [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md), [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §5–§10 (en lo que ADR-0049 no reemplaza), [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3 ni a [`roles.md`](../../../docs/roles.md): si discrepan, mandan ellos.

Prioridades: correctitud de datos (y reglas `RN-xx`) → seguridad → simplicidad (el nivel más bajo que cumple) → mantenibilidad → operabilidad → rendimiento.

Reparto con las skills hermanas (esta skill cubre **cómo se arma el proyecto Django**; no dupliques el resto):

| Tema | Skill |
|---|---|
| Contrato HTTP, códigos, RFC 9457, paginación, SSE, webhooks, OpenAPI y cliente TS | `api-engineering-python-ts` |
| Sesiones, cookies, CSRF, `Origin`, login/logout, JWT reservado, OIDC | `auth-django-sessions-bff-python-ts` |
| Cuentas, contraseñas, `Permission`, `require()`, admin de usuarios | `auth-accounts-passwords-authorization-python-ts` |
| Capas y contratos `import-linter` | `layered-architecture-python-ts` |
| SQL, `SKIP LOCKED`, `LISTEN/NOTIFY`, roles, Alembic | `postgresql-engineering`, `orm-persistence-python` |
| Worker y Medallón como etapas | `pipes-and-filters-data-engineering-python-ts` |
| Imagen, uvicorn, Caddy, Compose | `docker-production-containers` |
| Frontend | `react-interface-engineering` |

## 0. Estado y condiciones de uso

- `vaaet-app/api` **no existe** hasta `T20`; no crees archivos ahí antes (hook `PreToolUse`). Antes, usá esta guía para planificar o revisar.
- `vaaet_api` exige Python `>=3.12,<3.14` y es miembro del workspace uv (`T55`/`T20`).
- Dependencias decididas, **pendientes de aprobación en `T20`**: Django 6.x (6.2 LTS desde abril de 2027), `django-ninja`, `django-axes`, `argon2-cffi`, `django-stubs`, `pytest-django`, más las ya aprobadas para la API (`pydantic-settings`, WhiteNoise para los estáticos del admin (ADR-0051 §8), uvicorn, SQLAlchemy 2 síncrono con el driver de `vaaet-persistence`, `vaaet-core[vision,inference]`, `vaaet-persistence[analytics]`). **Cualquier otra** (DRF, `django-environ`, `django-cors-headers`, Celery, `django-redis`, `django-allauth`, `httpx`, `factory_boy`, `django-debug-toolbar`, OpenTelemetry) requiere aprobación y registro de licencia.
- Comentarios y docstrings en español rioplatense formal (`AGENTS.md`).

## 1. Nivel de arquitectura

VAAET está en **L2, monolito modular**: un proceso Django con apps por dominio, API interna explícita y límites verificados por `import-linter`.

| Nivel | ¿Aplica? | Disparador para moverse |
|---|---|---|
| L0/L1 (app simple o estructurada) | Superado: hay seis dominios, roles SQL y un worker | — |
| **L2 monolito modular** | **Hoy** | — |
| L3 monolito escalado (caché, réplicas, varios procesos web, Channels) | No | Latencia medida de la tabla de sesiones o del ROLAP, o necesidad de más de un proceso web (exige mover el fan-out SSE fuera de la memoria): ADR nuevo |
| L4 distribuido (servicios con datos propios, outbox, sagas) | No | Primer servicio interno consumido por HTTP (activa además el JWT interno de ADR-0049 §10): ADR nuevo |

Subir de nivel se justifica con una medición o un incidente y un ADR; nunca "por si acaso".

## 2. Reglas duras

- **Vistas Ninja delgadas** (`api.py`): parsear el DTO → `require(Permission.X)` → `services`/`selectors` → schema de salida. Sin SQL, sin `transaction`, sin `vaaet-core` directo.
- **Dos accesos a la base, con fronteras claras** (ADR-0049 §2):
  - ORM de Django **sólo** en `accounts` y en el esquema `vaaet_web` (usuarios, sesiones, `django-axes`, log del admin);
  - todo lo demás por los repositorios de `vaaet_persistence` (funciones sobre `Connection`) con el engine SQLAlchemy del **rol SQL** que corresponde.
- **Sin modelos de Django sobre tablas de Alembic**, ni siquiera con `managed = False`: duplicarían el esquema y saltearían `vaaet-persistence`.
- **Sin FK desde tablas de Alembic hacia `vaaet_web`**: las referencias a una persona usan el UUID del usuario o, en HITL, su `reviewer_pseudonym` como `reviewer_id` (ADR-0049 §5).
- El `service` abre **una** transacción por caso de uso y confirma antes de devolver. Efectos externos después del commit (`NOTIFY` que no va en la misma transacción); los webhooks nunca salen del request: los envía el worker (ADR-0053 §3).
- `services`, `selectors` y `vaaet_persistence` no importan `ninja` ni `django.http`; los errores se traducen en un único handler de `platform`.
- **Vistas síncronas** para todo lo que toca la base; **un único SSE `async`** que no consulta la base en el event loop.
- Configuración tipada y validada al arrancar; `DEBUG=False` fuera de `dev`; secretos como `SecretStr` leídos de archivos montados.
- Trabajo durable en `analysis_jobs` (worker sin Django) u `ops.run_requests` (`olap-runner`), nunca en el request.
- uvicorn de **un proceso**: el fan-out SSE vive en memoria (ADR-0044 §6).
- Migraciones de Django **sólo** para `vaaet_web` y **sólo** en `db-migrate`; nunca al arrancar la API.

## 3. Estructura (ADR-0049 §2)

**Capas, no MTV.** `vaaet_api` sigue las capas de ADR-0044 y no el MTV clásico de Django. La tabla de equivalencias y las excepciones están en ADR-0049 §2, «Capas frente a MTV». En la práctica:

- `api.py` es la V: sólo HTTP;
- `services.py` es la capa de aplicación que MTV no tiene;
- no hay templates propios;
- la M existe sólo en `accounts` (active record acotado a `vaaet_web`);
- el admin `/ops/` es el único MTV completo, y sus acciones delegan en `accounts.services`.

Ante la duda de dónde va algo, manda `layered-architecture-python-ts`.

```
vaaet-app/api/
├── pyproject.toml
├── manage.py
└── src/vaaet_api/
    ├── config/              # settings.py, urls.py, asgi.py: raíz de composición
    ├── accounts/            # User, Session, login/logout/me/sessions, admin de /ops/
    │   ├── models.py  admin.py  api.py  services.py  selectors.py  schemas.py
    │   └── migrations/      # sólo esquema vaaet_web
    ├── streams/ hitl/ alerts/ analytics/ ml_ops/
    │   ├── api.py           # router Ninja
    │   ├── services.py      # casos de uso que escriben
    │   ├── selectors.py     # lecturas compuestas (sólo si aportan)
    │   └── schemas.py       # DTO Pydantic de entrada y salida
    ├── platform/            # errores RFC 9457, engines por rol, Permission/require, logging, /api/v1/health, /api/v1/meta/compliance, /api/v1/meta/governance
    ├── worker/              # python -m vaaet_api.worker (sin Django)
    └── openapi_export.py
```

- Los dominios no se importan entre sí; lo compartido va a `platform`. Lo que otra app necesita de `accounts` (por ejemplo, `session_still_valid` para el heartbeat SSE) se inyecta desde `config/`: dirección `platform` ← apps ← `config`. Sólo `accounts` tiene `models.py`.
- `platform` se divide en una parte **sin Django** (engines, `Permission`, settings, errores de dominio) que el worker puede importar, y una parte web (handlers, middleware). El contrato `import-linter` lo verifica:

```ini
# vaaet-app/api/.importlinter — forma orientativa, se fija en T20
[importlinter]
root_package = vaaet_api

[importlinter:contract:domains-independent]
name = Las apps de dominio no se importan entre sí
type = independence
modules =
    vaaet_api.accounts
    vaaet_api.streams
    vaaet_api.hitl
    vaaet_api.alerts
    vaaet_api.analytics
    vaaet_api.ml_ops

[importlinter:contract:worker-without-django]
name = El worker no importa Django ni las apps
type = forbidden
source_modules =
    vaaet_api.worker
forbidden_modules =
    django
    ninja
    vaaet_api.accounts
    vaaet_api.streams
    vaaet_api.hitl
    vaaet_api.alerts
    vaaet_api.analytics
    vaaet_api.ml_ops
    vaaet_api.config
```

- Sin `repository.py`: el repositorio es `vaaet_persistence`. Sin `utils.py` sin dueño. Sin capas vacías: `selectors.py` aparece cuando una lectura compuesta lo justifica.

## 4. Configuración

```python
# platform/settings.py — sin Django; forma orientativa, nombres finales en T20
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAAET_", extra="ignore")

    env: Literal["dev", "test", "demo"] = "dev"
    public_origin: str                        # CSRF_TRUSTED_ORIGINS y ALLOWED_HOSTS
    secret_key_file: Path                     # archivo montado de sólo lectura (ADR-0049 §9)
    secret_key_fallback_files: list[Path] = []
    model_revision: str                       # model/prod-vX.Y.Z; rechaza "latest"
    model_dir: Path
    contracts_dir: Path
    db_pool_size: int = Field(default=2, ge=1, le=20)
    max_upload_bytes: int = 200 * 1000 * 1000      # 200 MB decimales (ADR-0044 §9)
    max_pending_jobs_per_user: int = 2               # excedente → 429 (ADR-0051 §5)
    hitl_blind_rate: float = Field(default=0.10, ge=0.05, le=0.10)
    # DSN por rol SQL como SecretStr, sin default


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

```python
# config/settings.py — construye los settings de Django desde el objeto anterior
from vaaet_api.platform.settings import get_settings

_s = get_settings()
DEBUG = _s.env == "development"
SECRET_KEY = _s.secret_key_file.read_text().strip()
SECRET_KEY_FALLBACKS = [p.read_text().strip() for p in _s.secret_key_fallback_files]
ALLOWED_HOSTS = [...]                         # derivado de public_origin
CSRF_TRUSTED_ORIGINS = [_s.public_origin]
AUTH_USER_MODEL = "accounts.User"
SESSION_ENGINE = "vaaet_api.accounts.session_store"   # modelo de sesión propio
DATABASES = {"default": {...}}                # rol vaaet_web_role, OPTIONS={"options": "-c search_path=vaaet_web"}
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")   # sólo detrás de Caddy
# Cookies, CSRF, PASSWORD_HASHERS y axes: auth-django-sessions-bff-python-ts
```

- Un solo `settings.py` de runtime con ramas mínimas por `env`, más `config/settings_migrate.py`, el único que lee `VAAET_ADMIN_DB_*` y sólo lo usa `db-migrate` (`RN-12`, ADR-0049 §2). Un test verifica que el runtime no carga esas variables.
- Las variables `VAAET_DB_*` existentes (`.env.example`, `vaaet_persistence.settings`) se **reutilizan**; extendelas en `T20` y actualizá `.env.example` en el mismo PR.
- `manage.py check --deploy` en CI con `env=demo`.
- `CONN_MAX_AGE` y el pool del ORM se dimensionan junto con los engines SQLAlchemy: el presupuesto total por rol y clúster debe quedar por debajo de `max_connections`.

## 5. Arranque (ASGI)

```python
# config/asgi.py — forma orientativa
import django
from django.core.asgi import get_asgi_application

django.setup()
from vaaet_api.platform.startup import validate_bundle_or_die, build_engines, start_stream_hub

validate_bundle_or_die()       # validate_manifest() (RN-06): si falla, el proceso no arranca
build_engines()                # un Engine síncrono por rol SQL (ADR-0044 §8), una sola vez
start_stream_hub()             # fan-out SSE en memoria + escucha de LISTEN/NOTIFY (mecanismo a decidir en T24)
application = get_asgi_application()
```

- Recursos pesados una vez por proceso, nunca al importar un módulo de dominio ni por request.
- Apagado ordenado: al recibir SIGTERM, cerrar los SSE abiertos, detener la escucha de LISTEN/NOTIFY y `dispose()` de los engines.
- **Sin CORS**: mismo origen (Caddy en demo, proxy de Vite en dev). Instalar `django-cors-headers` es un cambio de topología con ADR.

## 6. Router Ninja, service y transacción

```python
# config/urls.py
from django.contrib import admin
from django.urls import path
from ninja import NinjaAPI
from vaaet_api.platform.errors import install_error_handlers

api = NinjaAPI(title="VAAET API", version="1", urls_namespace="api-v1")
install_error_handlers(api)
api.add_router("/auth", "vaaet_api.accounts.api.router")
api.add_router("/alerts", "vaaet_api.alerts.api.router")
# ... streams, hitl, analytics, ml_ops, meta

urlpatterns = [path("api/v1/", api.urls), path("ops/", admin.site.urls)]
```

```python
# alerts/api.py
from ninja import Router
from vaaet_api.platform.security import Permission, require
from . import schemas, services

router = Router(tags=["alerts"])


@router.put("/rules/{rule_id}", response=schemas.AlertRuleOut)
def replace_rule(request, rule_id: int, body: schemas.AlertRuleIn):
    actor = require(request, Permission.ALERTS_CONFIGURE)     # 401/403 antes de tocar nada
    return services.replace_rule(actor, rule_id, body.to_command())
```

```python
# alerts/services.py — sin Ninja ni django.http
from vaaet_api.platform.db import engines
from vaaet_api.platform.errors import NotFound
import vaaet_persistence as persistence


def replace_rule(actor: Actor, rule_id: int, cmd: ReplaceRule) -> AlertRule:
    with engines().app_runtime.begin() as conn:          # commit al salir; rollback ante excepción
        rule = persistence.app.alerts.get_rule(conn, rule_id)
        if rule is None:
            raise NotFound("alert_rule")
        return persistence.app.alerts.replace_rule(conn, rule_id, cmd)
    # Sin tabla de auditoría de acciones en la demo (ADR-0051 §7); el ETag/If-Match
    # de api-engineering-python-ts §4 protege contra escrituras concurrentes.
```

- Elegí el engine del **rol** correcto (`vaaet_reviewer_role` para HITL, `vaaet_olap_reader_role` para `gold`): es la segunda barrera de autorización (ADR-0044 §8).
- En `accounts`, que usa el ORM: `transaction.atomic()` explícito en el service. Para el ORM rige `on_commit` para efectos posteriores; en SQLAlchemy, hacelos después del bloque `begin()`.
- **Sin llamadas HTTP dentro de una transacción** (los webhooks de alertas los envía sólo el worker, ADR-0053 §3).
- **Destinos de alertas y credenciales de cámaras** (ADR-0055, ADR-0056): la API carga sólo la clave pública del sobre sellado y el worker sólo la privada, ambas como archivos montados (`VAAET_SECRETS_PUBLIC_KEY_FILE` y `VAAET_SECRETS_PRIVATE_KEYS_DIR`, ADR-0060 §6) y leídas en `pydantic-settings`; el cifrado y la regla de red viven en `vaaet_api.platform` (sin Django); la auditoría de ambos va a `secret_changes`; la rotación es un comando del worker (`rotate-secrets-key`), porque la API no puede descifrar, y toma el advisory lock del **Ciclo de vigilancia**.
- Las dos transacciones (ORM y SQLAlchemy) no son atómicas entre sí. Ningún caso de uso debe necesitar escribir en ambas a la vez; si aparece uno, rediseñalo (por ejemplo, referenciá el UUID del usuario sin tocar `vaaet_web`).

## 7. Concurrencia

| Situación | Forma correcta en VAAET |
|---|---|
| Vista que consulta o escribe PostgreSQL | `def` (Django la corre en un hilo bajo ASGI) |
| SSE | Única vista `async` que lee de colas en memoria del hub; la comprobación de sesión del heartbeat (15 s) va con `sync_to_async`/threadpool |
| `LISTEN/NOTIFY` | Sin decidir: ADR-0044 §6 fija la señal, no el mecanismo de escucha. Se decide en el plan de `T24` (un hilo dedicado con su propia conexión o una conexión async de psycopg 3) con aprobación, porque agrega concurrencia o una dependencia; siempre con reconciliación desde la base al reconectar |
| Upload de clip (≤ 200 MB) | Vista síncrona que copia por bloques a disco calculando SHA-256; `FILE_UPLOAD_MAX_MEMORY_SIZE` bajo y `DATA_UPLOAD_MAX_MEMORY_SIZE` acotado |
| Inferencia (`vaaet-core`, YOLO) | **Nunca** en la API: va al worker (ADR-0044 §6) |

- No mezcles ORM síncrono dentro de la vista `async` sin `sync_to_async`: Django lanza `SynchronousOnlyOperation`.
- El worker no usa asyncio ni Django: bucle síncrono `SELECT … FOR UPDATE SKIP LOCKED`, latido cada 15 s, concurrencia 1.

## 8. Trabajo en background y periódico

| Necesidad | Mecanismo en VAAET |
|---|---|
| Analizar un clip o un segmento RTSP/HLS | Fila en `vaaet_ops.analysis_jobs` → worker (`202` + recurso de job) |
| Efecto ligado a una escritura (alerta, fin de job) | Escritura + `NOTIFY` en la misma transacción; la API reconcilia desde la base |
| Corrida Medallón o rollback | Fila en `ops.run_requests` → `olap-runner` |
| Purga de sesiones vencidas | Desde el login, como máximo una vez por hora, con `pg_try_advisory_lock` (ADR-0049 §4); sin hilos ni schedulers |
| Alertas periódicas (`accident_confirmed`, `stale_data`, `hitl_backlog`, `model_drift`) y envío de eventos `pending` | **Ciclo de vigilancia** del worker: cuando está libre y al terminar cada job si pasaron ≥ 60 s; `pg_try_advisory_lock` (si no lo obtiene, omite la vuelta) e idempotente por `dedup_key` (ADR-0054 §3); nunca en la API |
| Estado del ciclo y reinicios | `vaaet_app.watch_state` guarda `last_run_at` y `cursor` por tarea; tope de 24 h hacia atrás; 15 min sin `stale_data` ni `hitl_backlog` tras arrancar; al arrancar, el worker reencola los huérfanos sin consumir intento y reanuda las copias de `hold_media` (ADR-0061 §1, §5 y §8) |
| Alertas del Replay | La API las calcula al servir las trazas y las emite sólo por SSE como «demostración»; no son tarea periódica ni filas de `alert_events` (ADR-0061 §6) |
| Limpieza de medios y purga de jobs y eventos | **Ciclo de vigilancia** del worker, después del job en curso: retención de ADR-0058 (consulta `ops.review_hold_status()`) y, una vez por día, `ops.purge_operational_rows()` (ADR-0060 §5); nunca en la API |
| Captura RTSP/HLS | FFmpeg como proceso hijo del worker graba segmentos de 60 s; el worker los procesa en orden sin hilos; un segmento que sale del buffer sin procesarse pasa a `expired` y rota el `continuity_id` (ADR-0060 §1) |

- Nada de hilos, `asyncio.create_task` ni schedulers dentro del proceso de la API para trabajo periódico (concurrencia implícita).
- Toda tarea periódica es idempotente, en UTC, con advisory lock y log del último éxito.
- **Tasks framework de Django, Celery, RQ, Dramatiq y Redis no forman parte del stack** (ADR-0049 §1). Disparador: throughput medido insuficiente de la cola en PostgreSQL.

## 9. Admin en `/ops/` (ADR-0049 §7)

- Sólo `super_admin`: `is_staff` se deriva del rol y un `has_permission` propio del `AdminSite` exige `users:manage`. Su `login_view` delega en `accounts.services.log_in`, para que la sesión tenga las mismas marcas que la de la SPA.
- Registra **sólo** `User` y `Session`, sin acción de borrar usuarios (se desactivan) ni campo editable para el pseudónimo. Las acciones (cambiar rol, desactivar, reset con contraseña temporal, revocar sesiones) llaman a `accounts.services`, que aplica la protección del último `super_admin` (ADR-0051 §1); nada de lógica en `ModelAdmin.save_model` más allá de delegar.
- `list_select_related` y `search_fields` sobre columnas indexadas (email).
- No uses `Group` ni permisos por modelo; el admin no es un producto para otros roles.

## 10. Errores

- Excepciones de dominio propias en `platform` (`NotAuthenticated`, `Forbidden`, `NotFound`, …), más las de `vaaet.exceptions` y `vaaet_persistence.exceptions`, se traducen en **un** handler registrado en `NinjaAPI` con mapeo explícito y testeado (`api-engineering-python-ts` §4).
- `ValidationError` de Ninja → `422` sin el valor recibido. CSRF u `Origin` inválidos → `403` en formato RFC 9457, no la página HTML de Django (`CSRF_FAILURE_VIEW` propia para `/api/`).
- `raise … from exc` para conservar la causa; un error se loguea una vez, en el handler.

## 11. Pruebas

| Nivel | Cómo | Qué (criterios de `testing.md`) |
|---|---|---|
| Unit | pytest de `services` con `vaaet_persistence` y `vaaet-core` falsos | `Accident` sólo humano, muestreo ciego, transiciones, permisos por recurso |
| API | `pytest-django` + `ninja.testing.TestClient` o `django.test.Client` (este último cuando importan cookies y CSRF) | RFC 9457, `401`/`403` para los 6 roles, `422` con `extra="forbid"`, CSRF y `Origin` → `403`, `413` |
| Integración `postgres` | PostgreSQL 17 desechable (servicio de CI), marcador `postgres`, sin SQLite | Transacciones, roles SQL, `SKIP LOCKED`, revocación de sesiones |
| Migraciones | `manage.py makemigrations --check` y `migrate` contra un `vaaet_web` vacío | Que no falten ni toquen otros esquemas |
| Contratos | `lint-imports`, export OpenAPI sin drift | Límites entre apps y worker sin Django |
| Arranque | Proceso con bundle inválido o `latest` | No arranca (`RN-06`) |

- `django.test.Client` aplica `enforce_csrf_checks=False` por defecto: los tests de CSRF-01 deben crear el cliente con `enforce_csrf_checks=True`.
- No debilites un test para que pase (`AGENTS.md`).

## 12. Despliegue y operación

- Comando: `uvicorn vaaet_api.config.asgi:application --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=<red de Caddy> --timeout-graceful-shutdown <s>`. Un proceso; sin `--workers`.
- `collectstatic` en build sólo para los estáticos del admin, servidos por **WhiteNoise** dentro de `api` con `STATIC_URL = "/ops/static/"`, así Caddy sigue mandando todo `/ops/*` a Django (ADR-0051 §8).
- Migraciones en `db-migrate`: `provision-roles.sql` (crea `vaaet_web` y `vaaet_web_role`), Alembic (ambas cadenas), `manage.py migrate --settings=vaaet_api.config.settings_migrate` y `manage.py bootstrap_super_admin`, con la identidad administrativa (ADR-0051 §1 y §7).
- Criterio de aceptación de `T20`: prueba de carga con SSE abiertos y requests concurrentes que confirme que las vistas síncronas no se bloquean entre sí ni demoran el heartbeat (ADR-0049, Consecuencias).
- Health: `GET /api/v1/health` (ADR-0051 §5): liveness barato; readiness con bundle validado y base alcanzable.
- Logs JSON con `request_id`; sin secretos, DSN, ids de sesión ni tokens CSRF.
- **Licencia del serving (`RN-14`, ADR-0022)**: `api` y `worker` instalan `vaaet-core[vision]`. Toda imagen accesible por terceros sólo se publica por la vía `AGPL-3.0-only` con el [checklist AGPL](../../../docs/governance/agpl-demo-release-checklist.md) completo, o con licencia Enterprise verificada fuera de Git.

## 13. Lo que no aplica hoy

| Receta genérica | Por qué no | Disparador |
|---|---|---|
| DRF, `djangorestframework-simplejwt` | Ninja ya da DTO Pydantic y OpenAPI; el JWT está reservado | ADR nuevo |
| Server-rendered con templates y HTMX | La UI es una SPA React (ADR-0049 §8); sólo el admin usa templates | — |
| Tasks framework, Celery, RQ | Cola en PostgreSQL con concurrencia 1 | Throughput medido insuficiente |
| Redis (`django-redis`, sesiones o caché) | Sesiones en PostgreSQL; LRU en proceso para ROLAP | Latencia medida o más de un proceso web |
| Channels, WebSockets | SSE unidireccional alcanza | Interacción bidireccional en tiempo real |
| Réplicas de lectura y routers de base | Una instancia por clúster | Carga medida |
| Multi-tenancy, RLS por tenant | Un solo despliegue | — |
| Outbox/inbox, sagas, eventos entre servicios | No hay servicios ni broker; `NOTIFY` + reconciliación resuelve lo interno | Primer servicio extraído (L4): ver [`references/l4-reserved.md`](references/l4-reserved.md) |
| Proxy BFF con JWT internos o tokens de proveedor | Reservado (ADR-0049 §10–§11) | Ver `auth-django-sessions-bff-python-ts` |
| Señales como lógica de negocio | Efectos explícitos desde services | — |

## 14. Antipatrones

DJ-01 microservicios o L3 sin disparador · DJ-03 lógica en vistas Ninja, schemas o admin · DJ-04 capas vacías · DJ-05 imports entre apps de dominio · DJ-06 señales como negocio · DJ-07 efectos externos dentro de transacciones · modelos de Django sobre tablas de Alembic · FK de Alembic a `vaaet_web` · ORM fuera de `accounts` · SQL en `api.py` · engine con un rol de más privilegio · ORM síncrono en la vista `async` · inferencia en la API · tarea periódica sin advisory lock · `django-cors-headers` "por las dudas" · `csrf_exempt` en una mutación · `DEBUG=True` o secretos con default · migraciones al arrancar · `--workers` > 1 · tests contra SQLite · tests de CSRF sin `enforce_csrf_checks=True` · worker que importa Django · dependencias fuera de la lista sin aprobación.

## 15. Antes de un endpoint o feature

¿A qué app pertenece y qué permiso lo habilita? · ¿Qué contrato expone (entrada con límites, salida, errores)? · ¿Usa el ORM (sólo `accounts`) o `vaaet_persistence`, y con qué rol SQL? · ¿Dónde empieza y termina la transacción? · ¿Es síncrono? · ¿Debe ir al worker? · ¿Puede repetirse? · ¿Qué pasa si la base no responde? · ¿Cómo se observa? · ¿Cómo se prueban la autorización, el CSRF y la falla?
