# Esqueleto de autenticación híbrida para `T12` y `T20`

Forma orientativa, no código aprobado. Los valores los fija [ADR-0048](../../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md); los nombres de funciones, el schema de las tablas y los settings, `T12` y `T20`. `PyJWT[crypto]` (≥ 2.10) todavía no es dependencia: se agrega en `T20` con confirmación. Compatible con Python 3.12–3.13 (`vaaet_api`) y con 3.10 para lo que viva en `vaaet_persistence`.

**Nombres pendientes de `T20`**, que los bloques usan sin definir: `Settings`, `get_settings`, `Engines`, `get_engines`, `Principal`, `NotAuthenticated`, `RefreshRejected`, `SigningUnavailable`, `send_problem`, `hash_token`, `new_refresh_token`, `revoke_family`, `list_published_keys`, `log_security_event`, `heartbeat_or_next_event` y `router`. Al copiar, agregá los imports y respetá Ruff (`line-length = 100`) y Pyright estricto.

## Índice

1. Repositorio en `vaaet_persistence` (`T12`): rotación y comprobación crítica
2. Llavero y access JWT en `vaaet_api.core.security` (`T20`)
3. Cookies y dependencias `current_principal` / `current_principal_checked`
4. Guarda de `Origin`
5. Servicio de refresh y logout
6. Revalidación en SSE
7. JWKS

## 1. Repositorio (`vaaet_persistence`, recibe `Connection`)

```python
"""Repositorio de familias de refresh (ADR-0048 §3)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

GRACE = timedelta(seconds=10)


class RotationOutcome(Enum):
    ROTATED = "rotated"  # refresh nuevo + access
    GRACE = "grace"  # sólo access: otra request ya rotó hace < 10 s
    REUSE = "reuse"  # familia revocada; el llamador confirma y responde 401
    INVALID = "invalid"  # inexistente, vencida, revocada o versión distinta


@dataclass(frozen=True, slots=True)
class Grant:
    """Datos para emitir el access; sólo existe en ROTATED y GRACE."""

    family_id: UUID
    user_id: UUID
    role: str
    security_version: int
    absolute_expires_at: datetime


@dataclass(frozen=True, slots=True)
class Rotation:
    outcome: RotationOutcome
    grant: Grant | None = None
    family_id: UUID | None = None  # informado también en REUSE, para el evento


_FAMILY_FOR_UPDATE_SQL = text(
    """
    SELECT f.id, f.user_id, f.revoked_at, f.idle_expires_at, f.absolute_expires_at,
           f.security_version, u.security_version AS current_version, u.role, u.is_active
      FROM refresh_token_families AS f
      JOIN users AS u ON u.id = f.user_id
     WHERE f.id = :family_id
       FOR UPDATE OF f
    """
)
_TOKEN_FOR_UPDATE_SQL = text(
    """
    SELECT t.id, t.used_at, child.used_at AS child_used_at
      FROM refresh_tokens AS t
      LEFT JOIN refresh_tokens AS child ON child.id = t.replaced_by
     WHERE t.token_hash = :h
       FOR UPDATE OF t
    """
)


def rotate_refresh(
    conn: Connection, *, presented_hash: bytes, new_hash: bytes, now: datetime, idle_until: datetime
) -> Rotation:
    """Rota dentro de la transacción del llamador; bloquea la familia y después el token.

    ``idle_until`` lo calcula el llamador con el reloj inyectado (``now + 60 min``).
    """
    found = conn.execute(
        text("SELECT family_id FROM refresh_tokens WHERE token_hash = :h"), {"h": presented_hash}
    ).one_or_none()
    if found is None:
        return Rotation(RotationOutcome.INVALID)

    family = conn.execute(_FAMILY_FOR_UPDATE_SQL, {"family_id": found.family_id}).mappings().one()
    token = conn.execute(_TOKEN_FOR_UPDATE_SQL, {"h": presented_hash}).mappings().one()

    if (
        family["revoked_at"] is not None
        or now >= family["idle_expires_at"]
        or now >= family["absolute_expires_at"]
        or not family["is_active"]
        or family["security_version"] != family["current_version"]
    ):
        return Rotation(RotationOutcome.INVALID)

    grant = Grant(
        family_id=family["id"],
        user_id=family["user_id"],
        role=family["role"],
        security_version=family["current_version"],
        absolute_expires_at=family["absolute_expires_at"],
    )
    if token["used_at"] is not None:
        if now - token["used_at"] < GRACE and token["child_used_at"] is None:
            return Rotation(RotationOutcome.GRACE, grant, family["id"])
        conn.execute(
            text(
                """
                UPDATE refresh_token_families
                   SET revoked_at = :now, revoked_reason = 'reuse_detected'
                 WHERE id = :id AND revoked_at IS NULL
                """
            ),
            {"id": family["id"], "now": now},
        )
        return Rotation(RotationOutcome.REUSE, family_id=family["id"])

    child_id = conn.execute(
        text(
            """
            INSERT INTO refresh_tokens (family_id, token_hash, parent_id)
            VALUES (:family_id, :h, :parent_id)
            RETURNING id
            """
        ),
        {"family_id": family["id"], "h": new_hash, "parent_id": token["id"]},
    ).scalar_one()
    conn.execute(
        text("UPDATE refresh_tokens SET used_at = :now, replaced_by = :child WHERE id = :id"),
        {"id": token["id"], "child": child_id, "now": now},
    )
    conn.execute(
        text(
            """
            UPDATE refresh_token_families
               SET last_used_at = :now, idle_expires_at = LEAST(:idle_until, absolute_expires_at)
             WHERE id = :id
            """
        ),
        {"id": family["id"], "now": now, "idle_until": idle_until},
    )
    return Rotation(RotationOutcome.ROTATED, grant, family["id"])


@dataclass(frozen=True, slots=True)
class FamilyCheck:
    user_id: UUID
    role: str
    security_version: int
    last_used_at: datetime


_CURRENT_FAMILY_SQL = text(
    """
    SELECT f.user_id, u.role, u.security_version, f.last_used_at
      FROM refresh_token_families AS f
      JOIN users AS u ON u.id = f.user_id
     WHERE f.id = :id
       AND f.revoked_at IS NULL
       AND f.idle_expires_at > :now
       AND f.absolute_expires_at > :now
       AND f.security_version = u.security_version
       AND u.is_active
    """
)


def current_family(conn: Connection, *, family_id: UUID, now: datetime) -> FamilyCheck | None:
    """Comprobación crítica de ADR-0048 §5: siempre contra la base, sin caché."""
    row = conn.execute(_CURRENT_FAMILY_SQL, {"id": family_id, "now": now}).mappings().one_or_none()
    if row is None:
        return None
    return FamilyCheck(
        user_id=row["user_id"],
        role=row["role"],
        security_version=row["security_version"],
        last_used_at=row["last_used_at"],
    )
```

- `u.is_active`, `u.role`, el tipo de `users.id` y la falta de schema en las tablas son supuestos: usá lo que fije `T12` (`<schema_app>.` como en `orm-persistence-python` §3).
- El `role` y la versión salen de la misma consulta que bloquea la familia: el servicio no hace otra lectura dentro de la transacción, y `REUSE` no puede perderse por una excepción posterior.
- `REUSE` **no** lanza dentro de la transacción: si lo hiciera, el rollback perdería la revocación. El servicio confirma y recién después responde `401` (§5).
- `parent_id` único hace que una segunda rotación concurrente falle con `unique_violation` aunque el bloqueo fallara; el servicio la trata como `INVALID` (§5).
- La renovación de inactividad desde SSE es `touch_family` de `orm-persistence-python` §3, con tope de una vez por minuto, sin `FOR UPDATE`.

## 2. Llavero y access JWT (`vaaet_api.core.security`)

```python
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

import jwt  # PyJWT[crypto] ≥ 2.10; dependencia pendiente de aprobación en T20
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ACCESS_TTL: Final = timedelta(minutes=10)
ALGORITHMS: Final = ("EdDSA",)
AUDIENCE: Final = "vaaet-api"
KEY_CACHE_SECONDS: Final = 60.0
UNKNOWN_KID_RELOAD_SECONDS: Final = 5.0
VALIDATING_STATES: Final = frozenset({"active", "retiring"})

# (kid, status, public_jwk); public_jwk llega como dict desde una columna JSONB.
KeyRow = tuple[str, str, dict[str, Any]]
LoadPublicKeys = Callable[[], Sequence[KeyRow]]


@dataclass(frozen=True, slots=True)
class AccessClaims:
    sub: uuid.UUID
    sid: uuid.UUID
    ver: int
    role: str
    exp: int


class KeyRing:
    """Claves que validan (≤ 60 s en memoria) y la privada de la clave activa."""

    def __init__(
        self, load_public: LoadPublicKeys, private_by_kid: dict[str, Ed25519PrivateKey]
    ) -> None:
        self._load_public = load_public  # SELECT sobre signing_keys con el rol runtime
        self._private_by_kid = private_by_kid  # cargadas al arrancar para next y active
        self._public: dict[str, jwt.PyJWK] = {}
        self._active_kid: str | None = None
        self._loaded_at = float("-inf")
        self._last_unknown_reload = float("-inf")

    def _reload(self) -> None:
        rows = self._load_public()
        self._public = {kid: jwt.PyJWK(jwk) for kid, status, jwk in rows if status in VALIDATING_STATES}
        self._active_kid = next((kid for kid, status, _ in rows if status == "active"), None)
        self._loaded_at = time.monotonic()

    def _reload_if_stale(self) -> bool:
        if time.monotonic() - self._loaded_at > KEY_CACHE_SECONDS:
            self._reload()
            return True
        return False

    def verification_key(self, kid: str) -> jwt.PyJWK | None:
        reloaded = self._reload_if_stale()
        now = time.monotonic()
        if kid not in self._public and not reloaded:
            # Un kid inventado no puede forzar una consulta por request.
            if now - self._last_unknown_reload >= UNKNOWN_KID_RELOAD_SECONDS:
                self._last_unknown_reload = now
                self._reload()
        return self._public.get(kid)

    def signing_key(self) -> tuple[str, Ed25519PrivateKey]:
        self._reload_if_stale()
        kid = self._active_kid
        if kid is None or kid not in self._private_by_kid:
            raise SigningUnavailable()  # → 503: falla cerrada (ADR-0048 §1)
        return kid, self._private_by_kid[kid]


def issue_access(
    signing: tuple[str, Ed25519PrivateKey], grant: Grant, *, issuer: str, now: datetime
) -> str:
    kid, private_key = signing
    exp = min(now + ACCESS_TTL, grant.absolute_expires_at)
    payload = {
        "iss": issuer,
        "sub": str(grant.user_id),
        "aud": AUDIENCE,
        "iat": now,
        "nbf": now,
        "exp": exp,
        "jti": str(uuid.uuid4()),
        "sid": str(grant.family_id),
        "ver": grant.security_version,
        "role": grant.role,
    }
    return jwt.encode(payload, private_key, algorithm="EdDSA", headers={"kid": kid, "typ": "at+jwt"})


def verify_access(
    keys: KeyRing, token: str, *, issuer: str, verify_exp: bool = True
) -> AccessClaims:
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("typ") != "at+jwt" or header.get("alg") not in ALGORITHMS:
            raise NotAuthenticated()
        if not isinstance(kid, str):
            raise NotAuthenticated()  # sin kid no se consulta la base
        key = keys.verification_key(kid)
        if key is None:
            raise NotAuthenticated()
        payload = jwt.decode(
            token,
            key,
            algorithms=list(ALGORITHMS),
            audience=AUDIENCE,
            issuer=issuer,
            leeway=30,
            options={
                "require": ["exp", "iat", "nbf", "sub", "jti", "sid", "ver", "role"],
                "verify_exp": verify_exp,
            },
        )
        return AccessClaims(
            sub=uuid.UUID(payload["sub"]),
            sid=uuid.UUID(payload["sid"]),
            ver=int(payload["ver"]),
            role=str(payload["role"]),
            exp=int(payload["exp"]),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise NotAuthenticated() from exc  # → 401 problem+json; se loguea el tipo, no el token
```

- La privada se lee al arrancar desde el archivo o el parámetro de `private_ref` de las claves `next` y `active`. Nunca se guarda en `signing_keys` ni se loguea.
- `issue_access` recibe la clave ya obtenida: el servicio la pide **antes** de tocar la base (§5).
- `verify_exp=False` existe sólo para el logout (§5); la firma, `iss`, `aud` y `typ` se validan igual.
- `issuer` es `settings.public_origin`, normalizado y validado al cargar la configuración (esquema, host y puerto, sin `/` final). Es el mismo valor que usa la guarda de `Origin`.

## 3. Cookies y dependencias

```python
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request, Response

REFRESH_PATH: Final = "/api/v1/auth/refresh"


def cookie_names(secure: bool) -> tuple[str, str]:
    return ("__Host-vaaet_at", "__Secure-vaaet_rt") if secure else ("vaaet_at", "vaaet_rt")


def set_auth_cookies(
    response: Response, access: str, refresh: str | None, *, max_age: int, secure: bool
) -> None:
    """``max_age``: segundos que le quedan a la familia. ``refresh`` es None en la gracia."""
    at_name, rt_name = cookie_names(secure)
    response.set_cookie(
        at_name, access, max_age=max_age, httponly=True, secure=secure, samesite="strict", path="/"
    )
    if refresh is not None:
        response.set_cookie(
            rt_name,
            refresh,
            max_age=max_age,
            httponly=True,
            secure=secure,
            samesite="strict",
            path=REFRESH_PATH,
        )


def clear_auth_cookies(response: Response, *, secure: bool) -> None:
    at_name, rt_name = cookie_names(secure)
    response.delete_cookie(at_name, path="/", httponly=True, secure=secure, samesite="strict")
    response.delete_cookie(
        rt_name, path=REFRESH_PATH, httponly=True, secure=secure, samesite="strict"
    )


def bearer_or_cookie(request: Request, settings: Settings) -> str | None:
    """Authorization tiene precedencia: si está, las cookies se ignoran (ADR-0048 §4)."""
    header = request.headers.get("authorization")
    if header is not None:
        scheme, _, value = header.partition(" ")
        return value if scheme.lower() == "bearer" and value else None
    return request.cookies.get(cookie_names(settings.secure_cookies)[0])


def current_principal(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    keys: Annotated[KeyRing, Depends(get_key_ring)],
) -> Principal:
    token = bearer_or_cookie(request, settings)
    if token is None:
        raise NotAuthenticated()
    claims = verify_access(keys, token, issuer=settings.public_origin)
    return Principal.from_claims(claims)  # permisos derivados del rol (ADR-0046 §3)


def current_principal_checked(
    principal: Annotated[Principal, Depends(current_principal)],
    engines: Annotated[Engines, Depends(get_engines)],
) -> Principal:
    """Mutaciones y rutas críticas: comprueba familia, sub, ver y role contra la base."""
    with engines.app_runtime.connect() as conn:
        family = current_family(conn, family_id=principal.sid, now=datetime.now(UTC))
    if (
        family is None
        or family.user_id != principal.user_id
        or family.security_version != principal.ver
        or family.role != principal.role
    ):
        raise NotAuthenticated()
    return principal
```

Endpoints con base de datos son `def` (ADR-0044); estas dependencias también. `require(Permission.X)` se apoya en `current_principal` para lecturas y en `current_principal_checked` para mutaciones y permisos críticos (`auth-accounts-passwords-authorization-python-ts` §5.2). En las pruebas, el reloj se inyecta como dependencia en lugar de `datetime.now(UTC)`.

## 4. Guarda de `Origin`

```python
from starlette.types import ASGIApp, Receive, Scope, Send

MUTATING: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ALWAYS_CHECKED: Final = frozenset({"/api/v1/auth/login", "/api/v1/auth/refresh"})


class OriginGuard:
    """403 si una mutación por cookie, el login o el refresh no traen el Origin público."""

    def __init__(self, app: ASGIApp, public_origin: str) -> None:
        self._app = app
        self._public_origin = public_origin.encode("latin-1")  # ya normalizado; nunca Host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in MUTATING:
            headers = dict(scope["headers"])
            by_cookie = b"authorization" not in headers
            if (by_cookie or scope["path"] in ALWAYS_CHECKED) and headers.get(
                b"origin"
            ) != self._public_origin:
                await send_problem(send, status=403, title="Origen no permitido")
                return
        await self._app(scope, receive, send)
```

- El login y el refresh de la demo trabajan con cookies, así que siempre exigen `Origin`, aunque llegue un `Authorization`. La variante con tokens en el cuerpo para otros clientes se define con el primero que la necesite (ADR-0048 §4).
- Una request con `Authorization` en el resto de las rutas no usa cookies: agregar ese encabezado desde otro origen exige una preflight de CORS que la API no habilita.

## 5. Servicio de refresh y logout (`vaaet_api.auth.service`)

```python
from dataclasses import dataclass

from psycopg2 import errorcodes
from sqlalchemy.exc import IntegrityError

IDLE: Final = timedelta(minutes=60)


@dataclass(frozen=True, slots=True)
class RefreshResult:
    access: str
    refresh: str | None  # None en la gracia: la cookie del refresh no se toca
    max_age: int


def refresh(
    engines: Engines, keys: KeyRing, settings: Settings, presented: str, *, now: datetime
) -> RefreshResult:
    signing = keys.signing_key()  # antes de tocar la base: sin clave, 503 y nada se rota
    new_token, new_hash = new_refresh_token()  # secrets.token_urlsafe(32) y su SHA-256
    try:
        with engines.app_runtime.begin() as conn:  # REUSE se confirma al salir del bloque
            rotation = rotate_refresh(
                conn,
                presented_hash=hash_token(presented),
                new_hash=new_hash,
                now=now,
                idle_until=now + IDLE,
            )
    except IntegrityError as exc:
        if getattr(exc.orig, "pgcode", None) != errorcodes.UNIQUE_VIOLATION:
            raise
        rotation = Rotation(RotationOutcome.INVALID)  # rotación concurrente: parent_id único

    if rotation.outcome is RotationOutcome.REUSE:
        log_security_event("refresh.reuse_detected", family_id=rotation.family_id)
    if rotation.grant is None:
        raise RefreshRejected()  # el router responde 401 y borra ambas cookies
    if rotation.outcome is RotationOutcome.GRACE:
        log_security_event("refresh.grace", family_id=rotation.family_id)

    grant = rotation.grant
    access = issue_access(signing, grant, issuer=settings.public_origin, now=now)
    max_age = int((grant.absolute_expires_at - now).total_seconds())
    refresh_out = new_token if rotation.outcome is RotationOutcome.ROTATED else None
    return RefreshResult(access=access, refresh=refresh_out, max_age=max_age)


def logout(engines: Engines, keys: KeyRing, settings: Settings, access: str | None) -> None:
    """Idempotente: el router responde 204 y borra las cookies pase lo que pase."""
    if access is None:
        return
    try:
        claims = verify_access(keys, access, issuer=settings.public_origin, verify_exp=False)
    except NotAuthenticated:
        return  # p. ej., firmado con una clave ya retired: sólo se borran las cookies
    with engines.app_runtime.begin() as conn:
        revoke_family(conn, family_id=claims.sid, user_id=claims.sub, reason="logout")
```

- Con `psycopg2` el código SQLSTATE está en `exc.orig.pgcode`; si `T55` migra a psycopg 3, es `exc.orig.sqlstate`.
- Riesgo aceptado del logout: un access firmado con una clave ya `retired` no se puede verificar, así que la familia no se revoca (vence sola por inactividad). Como `retired` llega después del TTL del access, ese access ya estaba vencido hace rato.

El login (credenciales, hash ficticio y bloqueo) está en `auth-accounts-passwords-authorization-python-ts`. Pide la clave de firma antes de abrir la transacción, crea la familia con la `security_version` actual (`created_at = now`, inactividad `now + 60 min`, absoluto `now + 8 h`), inserta el primer refresh y emite ambas cookies.

## 6. Revalidación en SSE

```python
import asyncio
from collections.abc import AsyncIterator

from starlette.concurrency import run_in_threadpool


async def stream_events(principal: Principal, engines: Engines) -> AsyncIterator[str]:
    while True:
        # current_family + touch_family con tope de una vez por minuto, en el threadpool
        ok = await run_in_threadpool(check_and_touch, engines, principal)
        if not ok:
            yield "event: session_expired\ndata: {}\n\n"
            return
        yield heartbeat_or_next_event()
        await asyncio.sleep(15)
```

El stream se abre con un access válido y después lo sostiene la familia: sobrevive al `exp` del access. SQLAlchemy es síncrono, por eso la consulta va al threadpool.

## 7. JWKS

```python
@router.get("/.well-known/jwks.json", include_in_schema=False)
def jwks(
    engines: Annotated[Engines, Depends(get_engines)], response: Response
) -> dict[str, list[dict[str, Any]]]:
    with engines.app_runtime.connect() as conn:
        keys = list_published_keys(conn)  # status IN ('next', 'active', 'retiring')
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"keys": [key.public_jwk for key in keys]}
```

Sólo claves públicas. El router se monta en la raíz, fuera de `/api/v1`; Caddy y los `rewrites` de Next envían esa ruta a la API.
