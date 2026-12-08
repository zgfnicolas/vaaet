# Esqueleto de sesiones para `T12` y `T20`

Forma orientativa, no código aprobado. Los nombres de funciones del repositorio, el schema de `users`/`sessions` y los nombres de settings los fijan `T12` y `T20`; ajustá todo a lo que exista en ese momento. Compatible con Python 3.12–3.13 (`vaaet_api`) y con 3.10 para lo que viva en `vaaet_persistence`.

## Índice

1. Repositorio en `vaaet_persistence` (`T12`)
2. Token, cookie y dependencia en `vaaet_api.core.security` (`T20`)
3. Chequeo de `Origin`
4. Login y logout en `vaaet_api.auth`
5. Revalidación en SSE

## 1. Repositorio (`vaaet_persistence`, recibe `Connection`)

```python
"""Repositorio de sesiones opacas con estado (ADR-0046)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Connection, text

IDLE = timedelta(minutes=60)
TOUCH_EVERY = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class SessionRecord:
    id: UUID
    user_id: int
    last_seen_at: datetime
    idle_expires_at: datetime
    absolute_expires_at: datetime


def find_valid_session(conn: Connection, token_hash: bytes, now: datetime) -> SessionRecord | None:
    """Devuelve la sesión sólo si está vigente y el usuario sigue activo."""
    row = conn.execute(
        text(
            """
            SELECT s.id, s.user_id, s.last_seen_at, s.idle_expires_at, s.absolute_expires_at
            FROM sessions AS s
            JOIN users AS u ON u.id = s.user_id
            WHERE s.token_hash = :token_hash
              AND s.revoked_at IS NULL
              AND s.idle_expires_at > :now
              AND s.absolute_expires_at > :now
              AND u.is_active
            """
        ),
        {"token_hash": token_hash, "now": now},
    ).one_or_none()
    return None if row is None else SessionRecord(*row)


def touch_session(conn: Connection, session: SessionRecord, now: datetime) -> None:
    """Renueva la inactividad como máximo una vez por minuto, sin superar el absoluto."""
    if now - session.last_seen_at < TOUCH_EVERY:
        return
    conn.execute(
        text(
            """
            UPDATE sessions
            SET last_seen_at = :now,
                idle_expires_at = LEAST(:now + make_interval(mins => 60), absolute_expires_at)
            WHERE id = :id AND revoked_at IS NULL
            """
        ),
        {"id": session.id, "now": now},
    )


def revoke_user_sessions(
    conn: Connection, user_id: int, reason: str, except_session_id: UUID | None = None
) -> int:
    result = conn.execute(
        text(
            """
            UPDATE sessions
            SET revoked_at = now(), revoked_reason = :reason
            WHERE user_id = :user_id
              AND revoked_at IS NULL
              AND (CAST(:except_id AS uuid) IS NULL OR id <> :except_id)
            """
        ),
        {"user_id": user_id, "reason": reason, "except_id": except_session_id},
    )
    return result.rowcount
```

`u.is_active` y el tipo de `users.id` son supuestos: usá las columnas reales de `T12`. Índices: `UNIQUE (token_hash)`, `(user_id) WHERE revoked_at IS NULL` y uno para la purga (`absolute_expires_at`).

## 2. Token, cookie y dependencia (`vaaet_api.core.security`)

```python
import hashlib
import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Response

COOKIE_NAME = "vaaet_session"
TOKEN_PATTERN_LENGTH = 43  # token_urlsafe(32)


def new_session_token() -> tuple[str, bytes]:
    """Devuelve el token para la cookie y su hash para la base."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("ascii")).digest()


def set_session_cookie(response: Response, token: str, *, secure: bool) -> None:
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", path="/", secure=secure)


def clear_session_cookie(response: Response, *, secure: bool) -> None:
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="lax", path="/", secure=secure)


def current_session(
    engines: Annotated[Engines, Depends(get_engines)],
    token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None,
) -> SessionRecord:
    if token is None or len(token) != TOKEN_PATTERN_LENGTH:
        raise NotAuthenticated()  # → 401 problem+json en el handler único
    now = datetime.now(UTC)
    # Un error de conexión no se captura acá: el handler único lo traduce a 503 (fail closed).
    with engines.app_runtime.begin() as conn:
        session = find_valid_session(conn, hash_token(token), now)
        if session is None:
            raise NotAuthenticated()
        touch_session(conn, session, now)
    return session
```

`secure` sale de la configuración (`True` en `demo`). Endpoints con base de datos son `def` (ADR-0044): esta dependencia también.

## 3. Chequeo de `Origin`

```python
from starlette.types import ASGIApp, Receive, Scope, Send

MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class OriginGuard:
    """Rechaza con 403 toda request mutante sin Origin o con un Origin distinto del público (ADR-0046)."""

    def __init__(self, app: ASGIApp, public_origin: str) -> None:
        self._app = app
        self._public_origin = public_origin  # de la configuración, nunca del header Host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in MUTATING:
            origin = dict(scope["headers"]).get(b"origin")
            if origin is None or origin.decode("latin-1") != self._public_origin:
                await send_problem(send, status=403, title="Origen no permitido")
                return
        await self._app(scope, receive, send)
```

`send_problem` es el helper RFC 9457 de `core`. Probalo con login incluido.

## 4. Login y logout (`vaaet_api.auth.service`)

```python
def login(engines: Engines, email: str, password: str, current_token: str | None, client: ClientInfo) -> str:
    """Verifica credenciales (ver auth-accounts-passwords-authorization-python-ts) y crea una sesión nueva."""
    with engines.app_runtime.begin() as conn:
        user = verify_credentials(conn, email, password)  # respuesta genérica, hash ficticio, bloqueo
        if current_token is not None:
            revoke_session_by_hash(conn, hash_token(current_token), reason="rotated_on_login")
        token, token_hash = new_session_token()
        create_session(conn, user_id=user.id, token_hash=token_hash, client=client)
    return token  # el router arma la cookie
```

El router devuelve `204` con la cookie; el logout revoca por hash y borra la cookie aunque la sesión ya no fuera válida.

## 5. Revalidación en SSE

```python
async def stream_events(token: str, engines: Engines) -> AsyncIterator[str]:
    while True:
        session = await run_in_threadpool(revalidate, engines, token)  # find_valid + touch con throttling
        if session is None:
            yield "event: session_expired\ndata: {}\n\n"
            return
        yield heartbeat_or_next_event()
        await asyncio.sleep(15)
```

La consulta es síncrona (SQLAlchemy síncrono): en un endpoint `async def` va en el threadpool para no bloquear el event loop.
