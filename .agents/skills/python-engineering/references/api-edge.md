# Borde FastAPI (`vaaet-app/api`, planificado)

Aplica sólo cuando SPEC-06/07/08 habiliten el código. Hasta entonces `vaaet-app/` está reservado y el hook bloquea su lectura y escritura. Las decisiones normativas están en ADR-0037, ADR-0040, `docs/application-architecture.md` y `docs/roles.md`; esto es una guía de implementación.

## Configuración

```python
# Sin secretos por defecto; validada una sola vez al arrancar.
class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="forbid", frozen=True)

    environment: Literal["dev", "demo"]
    model_revision: str  # VAAET_MODEL_REVISION=model/prod-vX.Y.Z; "latest" se rechaza
    database_url: SecretStr
```

`pydantic-settings` es una dependencia nueva del ticket de SPEC-06. En `lifespan`: validar settings, rechazar `latest` y llamar a `validate_manifest()` sobre el bundle que `model-init` ya materializó en el volumen de sólo lectura, antes de aceptar tráfico (`RN-06`, ADR-0044 §6); si falla, el proceso no arranca. La API nunca descarga el bundle.

## Pydantic sólo en el borde

```python
class HitlDecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    label: Literal["Normal", "Reduced", "Congested", "Accident"]
    note: Annotated[str, Field(max_length=2000)] = ""

    def to_domain(self, *, reviewer_id: str) -> HumanValidation:
        ...  # dataclass de vaaet_persistence; Accident sin nota se rechaza en el dominio (RN-05)
```

Los literales deben coincidir con los estados del core; un test lo verifica comparando contra la constante del core en vez de duplicar la lista a mano en el test.

## RFC 9457 en un único lugar

```python
PROBLEM_STATUS: Final = MappingProxyType({
    PersistenceConflictError: 409,
    PersistenceValidationError: 422,
    ArtifactValidationError: 500,
    DatabaseOperationError: 503,
})


@app.exception_handler(VAAETError)
async def on_domain_error(request: Request, exc: VAAETError) -> JSONResponse:
    status = next((s for cls, s in PROBLEM_STATUS.items() if isinstance(exc, cls)), 500)
    if status >= 500:
        logger.error("domain_error", exc_info=exc)
    return problem_response(status=status, type_=type(exc).__name__, detail=public_detail(exc, status))
```

- El orden del mapping importa (subclases antes que bases).
- `public_detail` nunca expone SQL, rutas, DSN ni trazas en 5xx.
- Un test recorre las excepciones públicas de `vaaet.exceptions` y `vaaet_persistence.exceptions` y exige mapeo explícito o 500 documentado.
- RBAC (6 roles) y la Bandeja HITL ciega (sin clase ni probabilidades del MLP antes del `POST`) se verifican con tests de matriz rol × endpoint; ver la skill `production-readiness-audit`.

## `def` vs `async def`

| Endpoint | Forma |
|---|---|
| Usa SQLAlchemy síncrono / `vaaet_persistence` | `def` (FastAPI lo corre en threadpool) |
| Sólo I/O async (SSE, httpx a un webhook) | `async def` con timeout explícito |
| Analiza un clip con `vaaet-core` | encolar en el Worker de SPEC-07 y devolver `202` con id de job; nunca inferir dentro del request |

El webhook saliente de alertas: timeout corto, sin reintentos infinitos, payload redactado.
