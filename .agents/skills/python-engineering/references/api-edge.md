# Borde Django + Ninja (`vaaet-app/api`, planificado)

Aplica sólo cuando SPEC-06/07/08 habiliten el código. Hasta entonces `vaaet-app/` está reservado y el hook bloquea su lectura y escritura. Las decisiones normativas están en ADR-0037, ADR-0040, ADR-0049, `docs/application-architecture.md` y `docs/roles.md`; esto es una guía de implementación. Estructura del proyecto: `django-web-architecture-patterns-python`.

## Configuración

```python
# Sin secretos por defecto; validada una sola vez al arrancar.
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAAET_", extra="ignore", frozen=True)

    env: Literal["dev", "test", "demo"] = "dev"
    model_revision: str  # VAAET_MODEL_REVISION=model/prod-vX.Y.Z; "latest" se rechaza
    # Credenciales: las VAAET_DB_* existentes por rol SQL, como SecretStr; no hay VAAET_DATABASE_URL
```

Es una forma reducida: la clase completa vive en `django-web-architecture-patterns-python` §4. `pydantic-settings` ya está aprobado para la API (ADR-0049); los settings de Django se construyen desde este objeto. Al arrancar (`config/asgi.py`, antes de aceptar tráfico): validar settings, rechazar `latest` y llamar a `validate_manifest()` sobre el bundle que `model-init` ya materializó en el volumen de sólo lectura, antes de aceptar tráfico (`RN-06`, ADR-0044 §6); si falla, el proceso no arranca. La API nunca descarga el bundle.

## Pydantic sólo en el borde

```python
class HitlDecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    prediction_id: int
    validated_state: Annotated[int, Field(ge=0, le=3)]   # 0..2 y 3 = Accident (data-model.md)
    notes: Annotated[str, Field(max_length=2000)] = ""
    incident_context_reviewed: bool = False

    def to_domain(self, *, reviewer_id: str, review_mode: str) -> HumanValidation:
        # reviewer_id es el Pseudónimo de revisión de la cuenta; review_mode sale de la reserva (review_holds) que hitl_sample copia al presentar (ADR-0052, ADR-0060).
        ...  # Accident sin nota o sin contexto revisado se rechaza en el dominio (RN-05)
```

Los valores de `validated_state` deben coincidir con los estados del core; un test lo verifica comparando contra la constante del core en vez de duplicar la lista a mano en el test.

## RFC 9457 en un único lugar

```python
PROBLEM_STATUS: Final = MappingProxyType({
    PersistenceConflictError: 409,
    PersistenceValidationError: 422,
    ArtifactValidationError: 500,
    DatabaseOperationError: 503,
})


@api.exception_handler(VAAETError)          # api = NinjaAPI(...)
def on_domain_error(request: HttpRequest, exc: VAAETError) -> HttpResponse:
    status = next((s for cls, s in PROBLEM_STATUS.items() if isinstance(exc, cls)), 500)
    if status >= 500:
        logger.error("domain_error", exc_info=exc)
    return problem_response(api, request, status=status, type_=type(exc).__name__, detail=public_detail(exc, status))
```

- El orden del mapping importa (subclases antes que bases).
- `public_detail` nunca expone SQL, rutas, DSN ni trazas en 5xx.
- Un test recorre las excepciones públicas de `vaaet.exceptions` y `vaaet_persistence.exceptions` y exige mapeo explícito o 500 documentado.
- RBAC (6 roles) y la Bandeja HITL ciega (sin clase ni probabilidades del MLP antes del `POST`) se verifican con tests de matriz rol × endpoint; ver la skill `production-readiness-audit`.

## Vista síncrona vs `async`

| Endpoint | Forma |
|---|---|
| Usa SQLAlchemy síncrono, `vaaet_persistence` o el ORM de Django | `def` (Django la corre en un hilo bajo ASGI) |
| SSE (la única vista `async`) | `async def` que lee del hub en memoria; la comprobación de la sesión va con `sync_to_async` |
| Analiza un clip con `vaaet-core` | encolar en el Worker de SPEC-07 y devolver `202` con id de job; nunca inferir dentro del request |

El webhook saliente de alertas lo envía sólo el worker (ADR-0053 §3): hasta 3 intentos con espera exponencial, tope total de 30 s y payload redactado. Los destinos los carga `super_admin` desde la web; la URL llega como `SecretStr`, la API la cifra con la clave pública de un sobre sellado (PyNaCl) y sólo el worker la descifra al enviar (ADR-0055). Sólo se aceptan `api.telegram.org`, `discord.com` y `hooks.slack.com` por `https`, sin seguir redirecciones (ADR-0054 §5). La URL completa de una fuente RTSP/HLS sigue el mismo cifrado y se valida por IP con `ipaddress` tras resolver el DNS (lista cerrada de ADR-0056 §4), al guardar y en cada conexión; la garantía en la demo la da el filtro de red.
