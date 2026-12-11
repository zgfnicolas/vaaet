---
name: python-engineering
description: Escribir, revisar y refactorizar código Python de VAAET (vaaet-core, vaaet-persistence, vaaet-ml y el futuro vaaet-app/api en Django + Django Ninja) de forma profesional y concisa — compatibilidad real 3.10–3.13 (qué sintaxis y APIs de typing/asyncio no se pueden usar todavía), Pyright strict del repo, elección entre dataclass frozen/TypedDict/Protocol/ABC/Pydantic según el componente, uniones con match y exhaustividad compatible con 3.10, jerarquía de errores VAAETError → LaboratoryError/PersistenceError con causa encadenada y traducción a RFC 9457 sólo en el borde HTTP, fidelidad float64 y orden de las 19 FEATURE_COLS, Big-O y NumPy sobre frames/tracks/ventanas, pipeline síncrono del core y asyncio acotado sólo en la API, límites de tamaño y complejidad (Ruff C901 ≤ 10) y propuestas de tooling que requieren aprobación (reglas Ruff ampliadas, import-linter, uv, mypy). Usala siempre que se escriba, revise o refactorice un .py del monorepo, se diseñe un módulo, tipo, excepción, Protocol o función pública, se discuta rendimiento, async, typing o tamaño de archivos, o se prepare código para SPEC-01..SPEC-08 o SPEC-12, aunque no se mencione "calidad" ni "Python".
---

# Ingeniería Python en VAAET

Guía operativa para agentes. No reemplaza a `AGENTS.md`, los `AGENTS.md` por componente, `docs/business-rules.md`, `docs/stack.md`, `docs/testing.md` ni los ADR: ante conflicto, mandan ellos. Los identificadores `SPEC-xx` y `Txx` son GitHub Issues del repo (`gh issue view <n>`).

Prioridades: correctitud → seguridad → legibilidad → simplicidad → mantenibilidad → rendimiento medido → concisión. Conciso significa menos conceptos y ramas, no one-liners crípticos.

## 0. Antes de escribir código

Determiná estos cinco datos; casi todas las decisiones de abajo dependen de ellos.

| Dato | Cómo saberlo | Por qué importa |
|---|---|---|
| Componente | ruta del archivo | fija dependencias permitidas y estilo (ver §1) |
| Piso de Python | `requires-python` del `pyproject.toml` del componente (hoy `>=3.10,<3.14` en los tres) | decide qué sintaxis y APIs existen (§2) |
| Borde o dominio | ¿el dato viene de video, PostgreSQL, YAML, env, HTTP, notebook? | validar en el borde; el dominio recibe tipos propios |
| Escala | frames (30 FPS × minutos), detecciones por frame, tracks, ventanas por minuto, ~525k filas/año | decide estructuras, vectorización y Big-O (§6) |
| Contrato tocado | 19 `FEATURE_COLS`, bundle v3, estados, `continuity_id`, `model_revision`, esquema Alembic, `/api/v1` | si se toca, es una puerta de una vía: plan + ADR, no refactor "de paso" |

Entrega esperada: código que pasa la validación del componente (`AGENTS.md` raíz, sección Comandos), sin `Any` ni `# pyright: ignore` sin regla y motivo, con una línea de complejidad tiempo/memoria cuando la colección puede crecer, y el motivo explícito si dividís un módulo o creás una abstracción. Si no pudiste correr algo (pytest sin entorno, PostgreSQL, Colab, GPU), decilo; nunca lo reportes como ejecutado.

## 1. Qué Python se escribe en cada componente

| Componente | Estilo dominante | Puede usar | No puede usar |
|---|---|---|---|
| `vaaet-core` (`vaaet`) | funciones puras + `@dataclass(frozen=True)`; pipeline Pipe-and-Filter síncrono con una sesión mutable por video | NumPy, pandas, OpenCV, Ultralytics, TF/Keras (según extra) | `vaaet_ml`, SQLAlchemy/PostgreSQL, DVC, Drive, Pydantic, `asyncio`, threads, colas, procesos (`RN-03`) |
| `vaaet-persistence` | funciones sobre `Connection` de SQLAlchemy 2, transacciones explícitas, comprobantes | core base, SQLAlchemy, psycopg, Alembic | `vaaet_ml`, extras de visión; DDL fuera de Alembic (`RN-12`) |
| `vaaet-ml` (`vaaet_ml`) | orquestación testeada que los notebooks sólo invocan | core, persistence, DVC, entrenamiento | lógica de negocio en celdas; escribir durante evaluación (`RN-08`) |
| `vaaet-app/api` *(planificado, SPEC-06/07/08)* | Django + Django Ninja por apps (`accounts`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops`, ADR-0049), Pydantic v2 en el borde; Pyright `standard` con `django-stubs` en la app y `strict` en `services` y `platform` | core, `persistence[analytics]` (extra todavía inexistente; lo crea el ticket de SPEC-05/SPEC-08) | `vaaet_ml`; código antes de que el ticket lo habilite (`.claude/rules/app-boundary.md`) |
| `infra/aws` *(planificado, SPEC-13)* | scripts boto3 | `boto3` | cualquier paquete VAAET (ver skill `aws-demo-cloudformation-boto3`) |

Las fronteras entre componentes las cubre la skill `monorepo-architecture-python-ts`; acá importan sólo para no importar lo prohibido.

## 2. Compatibilidad 3.10–3.13: lo que el texto genérico da por hecho y acá no

El repo valida Python 3.10–3.13 con `target-version = "py310"` y `pythonVersion: "3.10"` en Pyright. Usar sintaxis o APIs más nuevas rompe CI en 3.10 o, peor, sólo falla en runtime. Tabla completa con equivalentes en `references/typing-and-versions.md`; lo esencial:

- **Prohibido mientras el piso sea 3.10** (pasa a 3.12 con `T62` (#147, ADR-0050); hasta entonces rige esta lista): genéricos PEP 695 (`class Repo[T]`, `def f[T]`), sentencia `type X = ...`, `typing.Self`/`Never`/`assert_never`/`override`/`TypeIs`/`ReadOnly`, `enum.StrEnum`, `datetime.UTC`, `asyncio.TaskGroup`/`asyncio.timeout`, `ExceptionGroup`/`except*`, `BaseException.add_note`, `itertools.batched`, `tomllib`.
- **Disponible desde 3.10**: `match`, `X | Y` en anotaciones, `zip(strict=True)`, `@dataclass(slots=True, kw_only=True)`, `ParamSpec`, `TypeAlias`, `TypeGuard`.
- **Equivalentes**: `TypeVar` + `Generic`/`Protocol[T]`; `Alias: TypeAlias = ...`; `class Mode(str, Enum)`; `datetime.now(timezone.utc)`; exhaustividad con un helper `NoReturn` (§3.2).
- `typing_extensions` resolvería varios, pero declararlo es agregar una dependencia: requiere aprobación (`AGENTS.md`, Límites). No lo importes aunque esté instalado de forma transitiva.
- `from __future__ import annotations` es la convención del repo (≈97 módulos): mantenela en módulos nuevos. Excepción futura: modelos Pydantic, schemas y firmas de vistas de Ninja necesitan los tipos en runtime; ahí verificá que la resolución funcione o no uses el import diferido en ese módulo.
- **Evolución**: subir el piso (por ejemplo a 3.11 cuando Colab y TF lo permitan, o fijar 3.12+ sólo en la imagen de `vaaet-app/api`) es un cambio de compatibilidad con ADR y plan. Cuando ocurra, esta tabla se actualiza y el código viejo se moderniza con `ruff --select UP`, no a mano.

## 3. Tipos

### 3.1 Qué construcción usar

| Necesidad | En VAAET |
|---|---|
| Valor de dominio o resultado (predicción, ventana, plan, resumen) | `@dataclass(frozen=True)` — patrón dominante (≈90 usos); `slots=True` en objetos numerosos (detecciones, puntos de track); `kw_only=True` con muchos campos |
| Validar y serializar en un borde HTTP | Pydantic v2 **sólo en `vaaet-app/api`**, convertido a dataclass del dominio antes de llamar al core |
| Validar en borde fuera de la API (manifest, YAML, filas SQL, env) | función `parse_*`/`validate_*` que devuelve una dataclass o lanza el error tipado del componente; nada de Pydantic en core/persistence/ml sin ADR |
| Forma de un dict existente (fila, JSON crudo de un manifest) | `TypedDict` (`NotRequired` existe desde 3.11: en 3.10 usá `total=False` en una subclase) |
| Puerto que otros implementan (fuentes de video, repositorios, reloj) | `Protocol` chico declarado por el consumidor, como los que el core ya usa para aislar frameworks y E/S (`FrameCapture`, `FrameWriter`, `Detector` en `vision/pipeline.py`; `TrafficStateModel`, `FeatureScaler` en `inference/protocols.py`). Puertos nuevos de repositorio o fuente (`VideoSourcePort`, ADR-0037/SPEC-07) aparecen con la segunda implementación o el fake de test, no antes |
| Conjunto cerrado de valores | `class X(str, Enum)` o `Literal[...]`; los 4 estados públicos (`STATE_LABELS`), las 3 salidas aprendidas (`MODEL_STATE_LABELS`) y `FEATURE_COLS` se importan de `vaaet.settings`, nunca se redefinen (y editar `settings.py` exige plan) |
| IDs no intercambiables | `NewType` sólo si hay confusión real (p. ej. `continuity_id` vs `video_id` en la misma firma); no tipar cada string |
| Matrices de features | `numpy.typing.NDArray[np.float64]` de forma `(N, 19)` en el orden de `FEATURE_COLS` |

Regla: dataclass dentro, validación en el borde, Protocol sólo cuando hay dos lados. Nunca circula `dict[str, Any]` por el dominio; los `Any` actuales en `vaaet_persistence/audit.py` y `review_persistence.py` son deuda acotada al adaptador SQL, no un modelo a copiar.

### 3.2 Uniones y exhaustividad en 3.10

```python
from typing import NoReturn


def unreachable(value: NoReturn) -> NoReturn:
    """Falla si un caso de una unión cerrada no fue contemplado."""
    raise AssertionError(f"Caso no contemplado: {value!r}")


def describe(state: SourceState) -> str:
    match state:
        case Idle():
            return "Detenida"
        case Running(continuity_id=cid):
            return f"Activa ({cid})"
        case Failed(reason=reason):
            return f"Error: {reason}"
        case _:
            unreachable(state)  # Pyright marca error si falta un caso
```

Cuando el piso llegue a 3.11, reemplazá el helper por `typing.assert_never`.

### 3.3 Firmas e inmutabilidad

- Aceptá abstracto (`Iterable`, `Sequence`, `Mapping` de `collections.abc`), devolvé concreto.
- Después de 2–3 posicionales, `*` y keyword-only. Sin booleanos posicionales: `analyze(path, *, view_plan=None, strict=True)`.
- `cast()` sólo con un comentario de por qué Pyright no puede inferirlo; `object` cuando "cualquier cosa" es el contrato real.
- `frozen=True`, tuplas y `MappingProxyType` para tablas constantes; `dataclasses.replace` para "modificar"; nunca defaults mutables.
- Pyright corre en strict, pero muchas reglas están degradadas a warning en `pyrightconfig.json`. No agregues warnings nuevos en el código que tocás aunque no rompan CI: es la forma de que esas reglas puedan volver a error.

## 4. Errores

### 4.1 Jerarquía existente: extendela, no la reinventes

```
VAAETError (vaaet/exceptions.py)
├── ArtifactNotFoundError(FileNotFoundError, VAAETError)
├── ArtifactValidationError(ValueError, VAAETError)
├── VideoValidationError / VideoOpenError
├── LaboratoryError (vaaet_ml/exceptions.py) → RuntimeConfigurationError, DvcRegistryError, ...
└── PersistenceError (vaaet_persistence/exceptions.py) → DatabaseOperationError, PersistenceConflictError, ...
```

El patrón del repo es herencia múltiple con el builtin semántico (`ValueError`, `RuntimeError`, `FileNotFoundError`) más la raíz del componente. Mantenelo: permite `except ValueError` a código genérico y `except PersistenceError` a quien conoce el dominio. No introduzcas un `AppError` con `ErrorCode` genérico en core/persistence/ml: esos paquetes no saben de HTTP.

- Una clase nueva sólo si algún llamador decide distinto al capturarla. Si nadie la captura por separado, usá la existente con un mensaje preciso.
- Traducí con causa: `raise PersistenceConflictError("...") from exc`. Nunca `except:` pelado ni `except Exception` fuera del borde.
- Errores de programación (`TypeError`, `AttributeError`, invariantes violadas) no se capturan para "recuperarse".
- Ignorar a propósito: `contextlib.suppress(FileNotFoundError)`, con comentario si no es obvio.
- Recursos con `with`; conexiones y transacciones con el context manager de SQLAlchemy; `ExitStack` para un número dinámico. Captura de video: liberá `cv2.VideoCapture` en `finally` o con un context manager propio.

### 4.2 Excepción vs resultado como dato

- Por defecto, excepción: el caso de uso no puede continuar (artefacto inválido, video ilegible, conflicto de persistencia).
- Resultado como dato cuando las fallas se reportan en conjunto: validación de lotes de filas, auditorías, `promotion_blockers`. El repo ya modela esto con listas de bloqueantes y dataclasses de reporte; preferilas a un `Ok | Err` genérico nuevo.

### 4.3 Borde HTTP (SPEC-06, planificado)

Sólo `vaaet-app/api` traduce excepciones a RFC 9457 (`application/problem+json`). Un único módulo de handlers mapea clases (`ArtifactValidationError` → 500 en arranque, `PersistenceConflictError` → 409, validación de entrada → 422, `VAAETError` no mapeado → 500 sin detalles internos) y es el único lugar que loguea el error con `exc_info`. Un test verifica que toda excepción pública del dominio tenga mapeo. Detalle y ejemplo en `references/api-edge.md`.

## 5. OOP o funcional

| Funciones y módulos | Clases |
|---|---|
| Cálculo de features, métricas, transformaciones de tracks, mapeos fila ↔ dataclass | Estado mutable con invariantes de una sesión (la sesión de análisis de un video, un tracker) |
| Estrategias como `dict` de funciones | Recursos con ciclo de vida (captura de video, motor de inferencia cargado) |
| Utilidades sin estado (el módulo es el namespace) | Servicios con dependencias inyectadas en la API (dataclass + Protocols) |

- Composición sobre herencia; herencia para excepciones y cuando una librería la exige.
- Sin clases con sólo `@staticmethod`; sin getters/setters triviales; `@property` sólo para derivados o invariantes.
- Inyección por constructor o parámetro, composición en la raíz (notebook → función de `vaaet_ml`; API → `config/asgi.py` y `platform`). En tests, fakes que cumplen el Protocol antes que `mock.patch`.
- SOLID/DRY/YAGNI con criterio: regla de tres antes de abstraer; ninguna interfaz, Factory o capa sin segunda implementación o test que la sustituya. Cuándo sí agregar complejidad lo decide la skill `pragmatic-engineering-complexity-control`.

## 6. Complejidad algorítmica y datos numéricos

Escala real: un clip de 10 min a 30 FPS son 18.000 frames con decenas de detecciones cada uno; una ventana por minuto; ~525k filas/año en PostgreSQL. Lo cuadrático sobre detecciones × frames o sobre filas de un año se nota; sobre las 19 features, no.

- Indexá antes de cruzar: `by_id = {t.track_id: t for t in tracks}` en vez de buscar en una lista dentro de un loop (O(n·m) → O(n+m)).
- Pertenencia en `set`/`frozenset`; colas con `deque.popleft()`, nunca `list.pop(0)`; `"".join`, `chain.from_iterable`; `heapq.nlargest` para top-k.
- Numérico masivo con NumPy/pandas vectorizado, no loops Python por fila ni por frame cuando la operación es elementwise.
- **Fidelidad `float64`** (`RN-11`, `RN-13`): las features viajan como `float64` desde PostgreSQL (`DOUBLE PRECISION`) hasta `np.ndarray (N, 19)`. No conviertas a `float32` "por memoria", no pases por JSON intermedio y no reordenes columnas: seleccioná siempre por `FEATURE_COLS`.
- Memoización con `functools.cache` sólo en funciones puras de módulo; en métodos, `cached_property`.
- Archivos grandes y videos: iterá por frame o por lotes; nunca cargues el video completo en memoria.
- Medí antes de micro-optimizar (`time.perf_counter`, `cProfile`). En el detector, los cambios de rendimiento pasan por el control de equivalencia de `RN-15` (SPEC-12), no por intuición.

Patrones y costos de la stdlib en `references/performance.md`.

## 7. Cohesión, acoplamiento y tamaño

- Lo que cambia junto vive junto; API pública explícita (`__all__` en `__init__` cuando el paquete reexporta); módulos internos con `_prefijo`; `__init__.py` sin lógica.
- Sin ciclos; un import local dentro de una función para romper un ciclo indica una división incorrecta.
- Sin estado global mutable a nivel de módulo (salvo constantes y configuración inmutable).

Sólo `C901 ≤ 10` es regla del repo (configurada en Ruff). El resto de la tabla es recomendación de esta skill, sin ADR ni gate: usala como criterio de revisión, no como regla de negocio.

| Métrica | Objetivo | Límite | Cómo se verifica hoy |
|---|---|---|---|
| Complejidad ciclomática | ≤ 7 | 10 | Ruff `C901` (activo) |
| Líneas por módulo | ≤ 400 | 1000 | revisión; no hay gate |
| Sentencias por función | ≤ 25 | 40 | revisión |
| Posicionales | ≤ 3, resto keyword-only | 5 | revisión |
| Anidamiento | ≤ 2 | 3 | revisión |

Estado actual: `vaaet_persistence/persistence.py` tiene ~1630 líneas y `vaaet_ml/data/hitl_catalog.py` ~1000. Son deuda conocida: no las partas como efecto lateral de otra tarea (cambia imports públicos y complica la revisión); si tu cambio las hace crecer, proponé la división en un PR propio, por responsabilidad y manteniendo la API pública con reexports.

## 8. Concurrencia

- **Core y laboratorio: síncrono.** `RN-03` y `vaaet-core/AGENTS.md` prohíben colas, threads y procesos en el pipeline sin medición comparable en Colab y aprobación. No "acelerés" con `ThreadPoolExecutor`.
- **API (SPEC-06/07): asyncio acotado.** Nada bloqueante dentro de `async def` (drivers síncronos, `time.sleep`, OpenCV, inferencia): las vistas que usan SQLAlchemy síncrono o el ORM van como `def` (Django las corre en un hilo bajo ASGI) o detrás de `sync_to_async`; la única vista `async` es el SSE. El análisis de clips con YOLO + Keras es CPU-bound: corre en el Worker de SPEC-07 con concurrencia 1 en `demo-cpu`, nunca en el event loop.
- SSE: cada stream con dueño y limpieza en `finally`; no tragues `CancelledError` (re-lanzalo); buffers acotados por cliente.
- Toda I/O de red con timeout explícito. Sin `TaskGroup`/`asyncio.timeout` mientras el piso sea 3.10: usá `asyncio.wait_for` y `asyncio.gather(..., return_exceptions=True)` con semáforo, o fijá ≥3.11 en `vaaet-app/api` con ADR.

## 9. Control de flujo, logging y estilo

- Guard clauses arriba, camino feliz sin anidar; dispatch con `dict` en vez de `if/elif` repetido sobre el mismo discriminante; walrus sólo si evita repetir una llamada.
- Comprehensions de un nivel (dos como máximo); `pathlib` antes que `os.path`; `enumerate`/`zip(strict=True)` antes que índices.
- Fechas con zona: `datetime.now(timezone.utc)`; nunca naive en persistencia ni en ventanas.
- Logging con `vaaet.logging.get_logger(__name__)` (las librerías nunca configuran el logger raíz; sólo un entrypoint o notebook llama a `configure_logging`) y argumentos diferidos (`logger.info("ventana %s cerrada", window_id)`), sin f-strings en logs, sin `print` fuera de notebooks y CLIs. Un error se loguea una vez, en el borde. Nunca DSN, tokens ni rutas privadas en logs (structlog/OpenTelemetry serían dependencias nuevas).
- Idioma: identificadores en inglés; comentarios y docstrings en español rioplatense formal, declarativos en contratos y con voseo formal en instrucciones; documentar contratos, invariantes y decisiones no evidentes, no lo que el código ya dice. Encabezado SPDX `AGPL-3.0-only` como los módulos existentes.

## 10. Tests

- pytest por componente; reglas puras sin mocks; bordes con fakes; PostgreSQL real con `-m postgres` (CI en PG 17).
- Los contratos (19 features, bundle v3, estados, `Accident` nunca automático) tienen tests propios: no los debilites para que un cambio pase (`AGENTS.md`, Límites).
- Un bug corregido llega con el test que lo reproduce. Para TDD, usá la skill `tdd`.

## 11. Tooling: actual vs propuesto

| Herramienta | Estado | Nota |
|---|---|---|
| Ruff `E,F,I,UP,B,C901,N,A`, `line-length 100`, `E501` ignorado | **activo** | |
| Pyright strict (`pyrightconfig.json`, con degradaciones a warning) | **activo** | el repo no usa mypy; no lo agregues |
| pytest, `compileall`, auditoría de notebooks | **activo** | |
| `pip install -e` en orden core → persistence → ml | **activo hasta `T55`** | lo reemplaza el workspace uv (`uv sync --locked`, `uv run …`) decidido en ADR-0044 §10 |
| Reglas Ruff extra (`SIM`, `RET`, `PERF`, `DTZ`, `PTH`, `TRY`, `BLE`, `ASYNC`, `PL`...) | **propuesta** | adopción por familia, un PR por familia, con la deuda corregida en el mismo PR; ver `references/ruff-adoption.md` |
| `import-linter` | **decidido** (ADR-0044 §12) | contratos de capas por componente; vigente en `vaaet-core`, `vaaet-persistence` y `vaaet-ml` (`.importlinter`) |
| `deptry`, `vulture` | **propuesta** (dependencias nuevas) | |

Proponer no es aplicar: cambios de configuración de lint o de dependencias van en su propio PR con aprobación, nunca dentro de una feature.

## 12. Antipatrones específicos del repo

Sintaxis 3.11+ en paquetes con piso 3.10 · importar `typing_extensions` sin declararlo · Pydantic en core/persistence/ml · `asyncio` o threads en el pipeline de visión · `dict[str, Any]` cruzando funciones del dominio · redefinir estados o `FEATURE_COLS` en lugar de importarlos · `float32` o JSON en el camino de features · seleccionar columnas por posición · `except Exception` en código de dominio · excepción nueva que nadie captura por separado · `raise` sin `from` al traducir · loguear el mismo error en cada capa · `Protocol`/ABC con una sola implementación y sin fake · partir módulos grandes como efecto lateral · `# pyright: ignore` sin regla ni motivo · `datetime.now()` sin zona · `print` en código de librería · secretos o DSN en código, tests o logs.

## 13. Definition of Done

Complementa (no reemplaza) las convenciones y los comandos de validación de `AGENTS.md`.

- Pasa la validación completa del componente afectado (Ruff, Pyright, pytest con los marcadores correspondientes, `compileall`; en `vaaet-ml`, también notebooks).
- Sintaxis compatible con el piso declarado; sin warnings nuevos de Pyright en lo tocado.
- Dataclasses en el dominio, validación en el borde, errores de la jerarquía existente con `from`.
- Sin O(n²) evitable sobre frames, detecciones o filas; `float64` y orden de `FEATURE_COLS` preservados.
- Funciones dentro de los límites de §7; ningún módulo crece más allá de 1000 líneas.
- `CHANGELOG.md` bajo `## [Sin publicar]` si el cambio es observable; docs afectadas sincronizadas.

## Referencias del skill

- `references/typing-and-versions.md` — matriz de features por versión 3.10–3.15 con equivalentes y plan de modernización.
- `references/performance.md` — costos de la stdlib, patrones O(n²) frecuentes y NumPy/pandas en el camino de features.
- `references/api-edge.md` — borde Django + Ninja planificado: settings, Pydantic → dataclass, RFC 9457, endpoints sync vs async y Worker.
- `references/ruff-adoption.md` — orden sugerido para ampliar reglas Ruff sin romper CI.
