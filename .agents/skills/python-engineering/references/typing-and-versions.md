# Typing y versiones: 3.10 → 3.15

El piso actual de los tres paquetes es `requires-python = ">=3.10,<3.14"`. Esta tabla dice qué existe en cada versión y qué usar mientras el piso sea 3.10.

| Característica | Desde | Mientras el piso sea 3.10 |
|---|---|---|
| `match` / pattern matching | 3.10 | usar |
| `X \| Y` en anotaciones e `isinstance` | 3.10 | usar |
| `zip(strict=True)` | 3.10 | usar |
| `@dataclass(slots=True, kw_only=True)` | 3.10 | usar |
| `TypeAlias`, `ParamSpec`, `Concatenate`, `TypeGuard` | 3.10 | usar |
| `typing.Self`, `Never`, `assert_never`, `reveal_type` | 3.11 | `TypeVar` ligado a la clase; helper `unreachable(value: NoReturn)` |
| `typing.NotRequired` / `Required` | 3.11 | `TypedDict` base + subclase con `total=False` |
| `enum.StrEnum` | 3.11 | `class X(str, Enum)` (ojo: `str(X.A)` devuelve `"X.A"`; usá `.value`) |
| `datetime.UTC` | 3.11 | `datetime.timezone.utc` |
| `tomllib` | 3.11 | no leer TOML en runtime; o dependencia aprobada |
| `asyncio.TaskGroup`, `asyncio.timeout` | 3.11 | `asyncio.wait_for`, `gather(return_exceptions=True)` + semáforo |
| `ExceptionGroup`, `except*` | 3.11 | no usar |
| `BaseException.add_note` | 3.11 | envolver con `raise NuevoError("contexto") from exc` |
| Genéricos PEP 695 (`class C[T]`, `def f[T]`), sentencia `type` | 3.12 | `T = TypeVar("T")` + `Generic[T]`/`Protocol[T]`; `Alias: TypeAlias = ...` |
| `typing.override` | 3.12 | omitir; Pyright `reportImplicitOverride` no está activo |
| `itertools.batched` | 3.12 | `islice` en un loop o helper local de 5 líneas |
| `typing.TypeIs`, `ReadOnly` | 3.13 | `TypeGuard`; `Mapping`/`frozen` en lugar de `ReadOnly` |
| Anotaciones diferidas nativas (PEP 649/749) | 3.14 | `from __future__ import annotations` (convención del repo) |
| `lazy import` (PEP 810), `frozendict` | 3.15 (aceptadas) | no aplican; `MappingProxyType` para tablas |

## `typing_extensions`

Backportea casi todo lo anterior, pero el repo no lo declara. Usarlo exige agregarlo a `dependencies` del componente: es un cambio de dependencias que requiere plan y aprobación. No lo importes apoyándote en que TensorFlow o SQLAlchemy lo instalan de forma transitiva: la instalación mínima (`vaaet-core` sin extras) podría no tenerlo.

## Plan de modernización cuando suba el piso

1. ADR que fije el nuevo piso por componente (Colab, TensorFlow y Ultralytics deben soportarlo; CI deja de probar la versión retirada).
2. Actualizar `requires-python`, clasificadores, `target-version` de Ruff y `pythonVersion` de Pyright en el mismo PR.
3. `ruff check --select UP --fix` por componente; revisar el diff.
4. Reemplazar helpers (`unreachable` → `assert_never`, `(str, Enum)` → `StrEnum` verificando que nadie dependa de `str()`).
5. Actualizar la tabla de §2 en `SKILL.md`.

`vaaet-app/api` puede nacer con un piso mayor que el core (corre en su propia imagen), pero debe seguir instalando `vaaet-core` y `vaaet-persistence` sin parches; la decisión va en el ticket de SPEC-06.
