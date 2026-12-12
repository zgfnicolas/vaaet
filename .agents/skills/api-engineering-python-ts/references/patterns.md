# Patrones de código para `vaaet_api`

Formas orientativas, no código aprobado. Respetan ADR-0049 y ADR-0044: vistas Ninja síncronas, SQLAlchemy síncrono, SQL sólo en `vaaet_persistence`, `service` abre la transacción. Ajustá nombres a lo que exista en `T20`.

## Índice

1. Handler único RFC 9457
2. DTO de entrada y salida
3. Paginación keyset
4. Concurrencia optimista (propuesta)
5. Deduplicación de `analyze-clip`
6. Prueba de mapeo exhaustivo de excepciones

## 1. Handler único RFC 9457 (`vaaet_api.platform.errors`)

```python
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.errors import ValidationError

from vaaet_persistence.exceptions import (
    DatabaseNotConfiguredError,
    DatabaseOperationError,
    PersistenceConflictError,
    PersistenceValidationError,
)

PROBLEM = "application/problem+json"

# Orden: de lo más específico a lo más general. Un test exige que toda excepción pública tenga fila.
EXCEPTION_MAP: tuple[tuple[type[Exception], int, str, str], ...] = (
    (PersistenceValidationError, 422, "VALIDATION_ERROR", "La solicitud contiene datos inválidos"),
    (PersistenceConflictError, 409, "CONFLICT", "La operación entra en conflicto con el estado actual"),
    (DatabaseOperationError, 503, "DATABASE_UNAVAILABLE", "Servicio no disponible"),
    (DatabaseNotConfiguredError, 503, "DATABASE_UNAVAILABLE", "Servicio no disponible"),
)


def problem(api: NinjaAPI, request: HttpRequest, status: int, code: str, title: str,
            **extensions: object) -> HttpResponse:
    body = {
        "type": "about:blank",  # o URI propia: decidir en T20
        "title": title,
        "status": status,
        "instance": request.path,
        "code": code,
        "request_id": request.META.get("VAAET_REQUEST_ID"),
        **extensions,
    }
    response = api.create_response(request, body, status=status)
    response["Content-Type"] = PROBLEM
    return response


def install_error_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(ValidationError)
    def _validation(request: HttpRequest, exc: ValidationError) -> HttpResponse:
        # Sin el valor recibido: podría ser una contraseña.
        errors = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in exc.errors]
        return problem(api, request, 422, "VALIDATION_ERROR", "La solicitud contiene datos inválidos", errors=errors)

    @api.exception_handler(Exception)
    def _mapped(request: HttpRequest, exc: Exception) -> HttpResponse:
        for exc_type, status, code, title in EXCEPTION_MAP:
            if isinstance(exc, exc_type):
                log_once(request, exc, code)
                return problem(api, request, status, code, title)
        log_once(request, exc, "INTERNAL_ERROR")
        return problem(api, request, 500, "INTERNAL_ERROR", "Error interno")
```

El rechazo de CSRF de Django no pasa por Ninja: una `CSRF_FAILURE_VIEW` propia devuelve el mismo Problem (`403`, `CSRF_FAILED`) bajo `/api/`.

Faltan filas a propósito: el test de §6 obliga a decidirlas. Por ejemplo, `vaaet.exceptions.VideoValidationError` (clip subido inválido → `422`), `ArtifactValidationError` (no debería llegar a un request: el arranque falla antes, `RN-06`), `DatabaseSchemaVersionError` y `PipelineAuditIncompleteError` de persistencia.

`401`, `403` y `404` salen de excepciones propias de `platform` (`NotAuthenticated`, `Forbidden`, `NotFound`) con su fila en el mapa. Verificá los nombres reales en `vaaet_persistence.exceptions` y `vaaet.exceptions` antes de copiar.

## 2. DTO de entrada y salida

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class AlertRuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # campos desconocidos → 422

    name: str = Field(min_length=1, max_length=120)
    alert_type: AlertType                             # uno de los 8 del catálogo (ADR-0054 §1)
    severity: AlertSeverity
    cooldown_seconds: int = Field(ge=60, le=86_400)  # T23: cooldown_seconds >= 60
    threshold: AlertThreshold                         # modelo cerrado por tipo, no dict libre
    destination: str | None = None                    # nombre del Destino de alertas, nunca la URL


class AlertRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    alert_type: AlertType
    severity: AlertSeverity
    cooldown_seconds: int
    # Sólo el nombre del destino: la URL contiene un token y nunca va en una respuesta (ADR-0055 §4).
    destination: str | None


class AlertDestinationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")
    provider: Literal["telegram", "discord", "slack"]
    # Sólo escritura: se valida contra los hosts permitidos y se cifra con la clave pública.
    url: SecretStr


class AlertDestinationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")
    provider: Literal["telegram", "discord", "slack"]
    # Opcional sólo si name y provider no cambian: el cifrado los liga; si cambian sin url, 422 (ADR-0055 §1).
    url: SecretStr | None = None


class AlertDestinationOut(BaseModel):
    id: int
    name: str
    provider: Literal["telegram", "discord", "slack"]
    hint: str  # id público por proveedor (p. ej. id del bot y chat_id); nunca caracteres del token
    is_active: bool
```

`api.py` declara `response=AlertRuleOut` en el router Ninja; el service devuelve tipos de dominio y la vista los mapea.

## 3. Paginación keyset

```python
import base64
import json

from pydantic import BaseModel, ConfigDict


class Cursor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    created_at: datetime
    id: int


def encode_cursor(c: Cursor) -> str:
    return base64.urlsafe_b64encode(c.model_dump_json().encode()).decode().rstrip("=")


def decode_cursor(raw: str) -> Cursor:
    padded = raw + "=" * (-len(raw) % 4)
    try:
        return Cursor.model_validate_json(base64.urlsafe_b64decode(padded))
    except (ValueError, json.JSONDecodeError) as exc:
        raise InvalidCursor() from exc  # → 422


def resolve_limit(requested: int | None, *, default: int = 25, maximum: int = 100) -> int:
    """Acota el tamaño de página pedido por el cliente al máximo del servidor (OWASP API4)."""
    return min(max(requested or default, 1), maximum)
```

En `vaaet_persistence`:

```sql
SELECT id, created_at, ...
FROM vaaet_app.alert_events          -- esquema de ADR-0053 §6; columnas definitivas en T12
WHERE (CAST(:after_created_at AS timestamptz) IS NULL
       OR (created_at, id) < (:after_created_at, :after_id))
ORDER BY created_at DESC, id DESC
LIMIT :limit_plus_one
```

Con índice `(created_at DESC, id DESC)` (o empezando por el filtro, por ejemplo `source_id`). Si el cursor no debe ser manipulable, firmalo con HMAC; casi nunca hace falta para datos que el usuario ya puede ver.

## 4. Concurrencia optimista (*propuesta*, requiere columna `version`)

```python
# alerts/api.py
@router.put("/rules/{rule_id}", response=AlertRuleOut)
def replace_rule(request: HttpRequest, response: HttpResponse, rule_id: int, body: AlertRuleIn) -> AlertRuleOut:
    require(request, Permission.ALERTS_CONFIGURE)  # 403 si falta; la sesión ya la validó el middleware
    if_match = request.headers.get("If-Match")
    if if_match is None:
        raise PreconditionRequired()              # 428
    rule = services.replace_rule(engines(), rule_id, body, expected_version=parse_etag(if_match))
    # El service hace UPDATE … WHERE id = :id AND version = :v; si no hay fila → VersionMismatch (412)
    response.headers["ETag"] = f'"{rule.version}"'
    return AlertRuleOut.model_validate(rule)
```

`412` = alguien la cambió (recargar y reintentar); `409` = la transición viola una regla de negocio.

## 5. Deduplicación de `analyze-clip`

- Calcular SHA-256 mientras se escribe el upload a disco (un solo pase).
- En la transacción que encola: buscar un job no fallido con el mismo `(source_id, content_sha256)`; si existe, devolver `202` con su `Location` en lugar de crear otro. Con `UNIQUE` parcial en esa combinación, la condición de carrera la resuelve la base (`INSERT … ON CONFLICT DO NOTHING RETURNING`).
- Requiere columna e índice nuevos en `analysis_jobs`: va al plan de la migración.

## 6. Prueba de mapeo exhaustivo

```python
import inspect

import vaaet.exceptions as core_exc
import vaaet_persistence.exceptions as persistence_exc

from vaaet_api.platform.errors import EXCEPTION_MAP


def _public_exceptions(module: object) -> set[type[Exception]]:
    return {
        obj for name, obj in vars(module).items()
        if inspect.isclass(obj) and issubclass(obj, Exception) and not name.startswith("_")
    }


def test_toda_excepcion_publica_tiene_mapeo_explicito() -> None:
    mapped = {exc_type for exc_type, *_ in EXCEPTION_MAP}
    public = _public_exceptions(core_exc) | _public_exceptions(persistence_exc)
    assert public <= mapped, sorted(e.__name__ for e in public - mapped)
```

Exigir mapeo explícito (no sólo por herencia) es lo que pide ADR-0044 §5: obliga a decidir el código de cada excepción nueva.
