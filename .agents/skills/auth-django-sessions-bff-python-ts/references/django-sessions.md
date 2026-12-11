# Esqueleto de sesiones de Django para `T20`

Forma orientativa para `vaaet_api.accounts`. Los nombres finales, la versión de Django y la API exacta de Ninja para CSRF se fijan en `T20`; verificá cada detalle contra la documentación de la versión instalada y con un test.

## Modelo de sesión propio

```python
# accounts/models.py (extracto)
import uuid
from django.contrib.sessions.base_session import AbstractBaseSession, BaseSessionManager
from django.db import models


class SessionManager(BaseSessionManager):
    use_in_migrations = True


class Session(AbstractBaseSession):
    """Sesión del navegador en `vaaet_web`. Revocar es borrar la fila."""

    user = models.ForeignKey("accounts.User", null=True, on_delete=models.CASCADE, related_name="sessions")
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField()
    ip = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=256, blank=True)

    objects = SessionManager()

    class Meta:
        db_table = "session"
        indexes = [models.Index(fields=["user"], name="ix_session_user"),
                   models.Index(fields=["expire_date"], name="ix_session_expire")]

    @classmethod
    def get_session_store_class(cls):
        from .session_store import SessionStore
        return SessionStore

    @property
    def public_id(self) -> str:
        """Identificador expuesto en /auth/sessions; nunca la session_key."""
        import hashlib
        return hashlib.sha256(self.session_key.encode()).hexdigest()[:32]
```

```python
# accounts/session_store.py
from django.contrib.sessions.backends.db import SessionStore as DBStore


class SessionStore(DBStore):
    @classmethod
    def get_model_class(cls):
        from .models import Session
        return Session

    def create_model_instance(self, data):
        obj = super().create_model_instance(data)
        obj.user_id = data.get("_auth_user_id")
        obj.last_activity = data["_vaaet_last_activity"]      # lo pone el middleware
        obj.ip = data.get("_vaaet_ip")
        obj.user_agent = data.get("_vaaet_ua", "")[:256]
        return obj
```

## Vencimientos (inactividad y absoluto)

```python
# accounts/middleware.py — después de SessionMiddleware y AuthenticationMiddleware
from datetime import timedelta
from django.contrib.auth import logout
from django.utils import timezone

IDLE = timedelta(minutes=60)
ABSOLUTE = timedelta(hours=8)
TOUCH = timedelta(minutes=1)


class SessionLifetimeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = timezone.now()
            started = _parse(request.session.get("_vaaet_login_at"))     # None si falta la marca
            last = _parse(request.session.get("_vaaet_last_activity"))
            if (started is None or last is None                       # sesión sin login propio: falla cerrado
                    or now - last > IDLE or now - started > ABSOLUTE or not request.user.is_active):
                logout(request)                              # borra la fila y vacía la sesión
            elif now - last > TOUCH:
                request.session["_vaaet_last_activity"] = now.isoformat()   # una escritura por minuto como máximo
        return self.get_response(request)
```

- El absoluto se mide desde `_vaaet_login_at`, que se escribe sólo en el login y nunca se renueva.
- Una sesión autenticada sin esas marcas (por ejemplo, creada por un `login()` que no pasó por `log_in`) se cierra: falla cerrado. El `AdminSite` de `/ops/` delega su login en `log_in` para no caer en este caso; un test lo cubre.
- `SESSION_COOKIE_AGE` = 8 h es sólo el tope de la cookie y de `expire_date`; la decisión la toma este middleware.

## Login, logout y revocación

```python
# accounts/services.py (extracto)
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.utils import timezone


def log_in(request, email: str, password: str) -> User:
    user = authenticate(request, username=email.lower(), password=password)   # axes cuenta el fallo
    if user is None:
        raise InvalidCredentials()                       # mensaje genérico, 401
    login(request, user)                                 # rota el id de sesión y el token CSRF
    now = timezone.now().isoformat()
    request.session.update({"_vaaet_login_at": now, "_vaaet_last_activity": now,
                            "_vaaet_ip": client_ip(request), "_vaaet_ua": request.headers.get("user-agent", "")})
    purge_expired_sessions_if_due()                      # como máximo una vez por hora (ver Purga)
    return user


def log_out(request) -> None:
    logout(request)                                      # idempotente


@transaction.atomic
def change_role(actor: User, user_id, role: Role) -> User:
    user = User.objects.select_for_update().get(pk=user_id)
    guard_last_super_admin(user, role)                   # último super_admin activo (ADR-0051 §1)
    user.role = role
    user.is_staff = role == Role.SUPER_ADMIN
    user.save(update_fields=["role", "is_staff"])
    Session.objects.filter(user=user).delete()           # revocación inmediata, misma transacción
    return user
```

- `client_ip` sólo confía en `X-Forwarded-For` del hop de Caddy; nunca en un valor arbitrario.
- Desactivar y resetear la contraseña siguen la misma forma: actualizar y borrar todas las sesiones en la misma transacción.

## Origin estricto

```python
# platform/middleware.py
from django.http import HttpRequest

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class StrictOriginMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.origin = get_settings().public_origin

    def __call__(self, request: HttpRequest):
        if request.method in UNSAFE and request.path.startswith(("/api/", "/ops/")):
            if request.headers.get("origin") != self.origin:
                return problem(403, "origin_rejected")    # RFC 9457
        return self.get_response(request)
```

## Purga

Sin hilos, schedulers ni tareas en segundo plano (ADR-0049 §4): el login la ejecuta como máximo una vez por hora. Una sesión vencida ya es inválida por el middleware; la purga sólo acota cuánto se conservan `ip` y `user_agent`.

```python
# accounts/services.py (extracto)
from django.db import connection
from django.db.models import Q
from django.utils import timezone

LOCK_ID = 0x5641_4554_5345_5353   # constante documentada
PURGE_EVERY = timedelta(hours=1)
_last_purge: datetime | None = None   # un solo proceso uvicorn; si hubiera más, el lock evita el trabajo doble


def purge_expired_sessions_if_due() -> int:
    global _last_purge
    now = timezone.now()
    if _last_purge is not None and now - _last_purge < PURGE_EVERY:
        return 0
    _last_purge = now
    with connection.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_ID])
        if not cur.fetchone()[0]:
            return 0
        try:
            deleted, _ = Session.objects.filter(
                Q(expire_date__lt=now) | Q(last_activity__lt=now - IDLE)   # absoluto o inactividad
            ).delete()
            return deleted
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", [LOCK_ID])
```

## Heartbeat SSE

`streams` no importa `accounts`: recibe la comprobación como parámetro y `config/` la conecta (dirección `platform` ← apps ← `config`).

```python
# streams/api.py (extracto de la única vista async)
from collections.abc import Callable
from time import monotonic

from asgiref.sync import sync_to_async

SessionCheck = Callable[[str], bool]          # re-lee la sesión y renueva last_activity (≤ 1/min)


def build_router(session_still_valid: SessionCheck) -> Router:
    router = Router()

    @router.get("/events")                    # GET /api/v1/events?topics=… (ADR-0051 §5)
    async def events(request, topics: str):
        ...  # 403 antes de abrir si falta el permiso de algún topic; reanudación con Last-Event-ID
        next_check = monotonic() + 15
        while True:
            event = await hub.next_or_timeout(max(0.0, next_check - monotonic()))
            if event is not None:
                yield sse(event.type, event.data, id=event.id)
            if monotonic() >= next_check:    # por reloj, lleguen o no eventos (ADR-0051 §4)
                if not await sync_to_async(session_still_valid)(request.session.session_key):
                    yield sse("session_expired", {})
                    return
                yield sse_comment("heartbeat")
                next_check = monotonic() + 15

    return router
```

```python
# config/urls.py (extracto): la raíz de composición conecta las apps
from vaaet_api.accounts.services import session_still_valid
from vaaet_api.streams.api import build_router as build_streams_router

api.add_router("", build_streams_router(session_still_valid))   # → /api/v1/events
```

`session_still_valid` vive en `accounts.services`, re-lee la fila, aplica los mismos vencimientos que el middleware y, como el stream abierto cuenta como actividad, renueva `last_activity` como máximo una vez por minuto; el tope de 8 h sigue rigiendo (ADR-0051 §4).
