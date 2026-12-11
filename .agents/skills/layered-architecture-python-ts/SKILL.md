---
name: layered-architecture-python-ts
description: Diseñar, revisar y refactorizar la arquitectura interna por capas de cada componente de VAAET según ADR-0044 — entrypoints → aplicación → dominio ← infraestructura en vaaet-core, vaaet-persistence, vaaet-ml y los futuros vaaet-app/api (Django + Ninja con capas y no MTV: api.py/services.py/selectors.py/schemas.py por app, config/, platform/, worker/ sin Django) y vaaet-app/web (SPA React: app → features → shared/{ui,api,lib}). Cubre dónde va cada responsabilidad, qué puede importar quién, Protocol sólo con variación real, repositorios como funciones sobre Connection (sin Unit of Work ni interfaces sobre vaaet_persistence), el service que abre la transacción, DTO Pydantic en el borde, errores RFC 9457, dependencias de permiso, contratos import-linter y ESLint no-restricted-imports, ciclos de imports y cómo mover lógica de celdas o routers a la capa correcta. Usala siempre que se cree o mueva un módulo, se agregue un endpoint, servicio, workflow, adaptador o feature de UI, se discuta "dónde va esto", aparezca un ciclo o un contrato lint-imports roto, o se revise un PR que cruza capas, aunque no se diga "arquitectura".
---

# Arquitectura por capas dentro de cada componente

Guía operativa para agentes. No reemplaza a `AGENTS.md`, los `AGENTS.md` de cada componente, ADR-0044 (fuente única de esta arquitectura), ADR-0040, ADR-0046 §3, ADR-0049 ni `docs/sad.md`: ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

**Alcance**: capas *dentro* de un componente. Las fronteras *entre* componentes (quién instala a quién, contratos en `contracts/`, workspace) son de la skill `monorepo-architecture-python-ts`; cuánto construir y cuándo abstraer, de `pragmatic-engineering-complexity-control`; el estilo de código, de `python-engineering` y `typescript-engineering`. El flujo por etapas dentro de una capa de aplicación, de `pipes-and-filters-data-engineering-python-ts`.

Prioridades: correctitud de dependencias → límites verificables → simplicidad → testabilidad → ergonomía.

## 0. Antes de mover o crear algo

1. ¿En qué componente vive? Si la respuesta cruza componentes, pasá a `monorepo-architecture-python-ts`.
2. ¿Qué capa es? Usá la tabla de §2 del componente, no la intuición.
3. ¿Qué contrato de `.importlinter` (o regla ESLint) lo cubre? Si ninguno, ¿hace falta uno nuevo?
4. ¿Es estado vigente u objetivo? ADR-0044 describe el objetivo; algunos módulos todavía no existen (`vaaet_ml.workflows` llega por fases, `vaaet-app/` está bloqueado hasta `T20`/`T30`).

Cambiar los límites entre componentes requiere plan y confirmación (`CLAUDE.md`). Mover módulos dentro de un componente no, pero la API pública documentada (ADR-0044 §2) se mantiene con reexports.

### Formato de entrega

- **Diseño**: árbol de módulos + tabla *módulo / capa / puede importar / no puede importar* + contratos de import-linter o ESLint que lo verifican.
- **Refactor**: qué se mueve, reexports que preservan la API pública, contrato que se agrega o endurece, prueba que demuestra el comportamiento igual.
- **Revisión**: hallazgos por severidad: dependencia invertida o ciclo > lógica en la capa equivocada > abstracción sin variación > nombres.

## 1. El modelo (ADR-0044 §1)

```
entrypoints      notebooks, CLI, routers HTTP, worker, migraciones
     │
aplicación       workflows / casos de uso / pipelines: orquestan y abren transacciones
     │
dominio          reglas puras, dataclasses frozen, sin I/O
     ▲
infraestructura  OpenCV, YOLO, Keras, SQLAlchemy, DVC, filesystem
```

- Las dependencias apuntan hacia abajo; la infraestructura implementa lo que dominio o aplicación necesitan; **el dominio nunca importa infraestructura**.
- Transversales permitidos en cualquier capa: `exceptions`, `logging` (y su equivalente en cada componente).
- Los `__init__` sólo reexportan. Un paquete fachada (como `vaaet.inference`) puede reexportar su capa de aplicación.
- **`Protocol` sólo con variación real o un fake de test necesario**: `FrameCapture`, `FrameWriter`, `Detector` en visión; los de `inference/protocols`; `VideoSourcePort` (planificado, ADR-0037). Una segunda implementación concreta justifica un puerto; la "posibilidad futura", no.
- **Sin repositorios con interfaces sobre `vaaet_persistence`** ni Unit of Work genérico. Para probar, se usa PostgreSQL real (`-m postgres`) o se prueba el dominio puro. Quién abre la transacción depende de la función:
  - Las escrituras públicas con auditoría que ya existen (`persist_human_validation_record`, `persist_raw_telemetry`, `persist_classified_telemetry`, `reconcile_*`) reciben un `Engine` y son dueñas de su transacción (corrida + datos + comprobante). El service les pasa el engine del rol y **no** las envuelve en `engine.begin()`.
  - Las funciones nuevas sin ciclo de auditoría propio (tablas de la app, consultas) reciben una `Connection`, y el service abre la transacción (`with engine.begin() as conn:`).
- No se agregan capas "por las dudas" (`managers/`, `helpers/`, `utils/` genéricos, DTO por capa). Una función de servicio que sólo pasa argumentos sobra.

## 2. Mapa por componente

### `vaaet-core` (`vaaet`) — vigente, verificado por `vaaet-core/.importlinter`

| Capa | Módulos |
|---|---|
| Dominio | `settings`, `contracts`, `telemetry`, `continuity`, `timestamps`, `calibration`, `eligibility`, `lifecycle`, `features/*`, `inference/{policy,traffic_state,protocols,types}`, `vision/{tracking,speed,telemetry,view_plan}` |
| Infraestructura | `vision/{video,detector,optical_flow,hud}`, `inference/bundle`, `artifacts`, `artifact_validation` |
| Aplicación | `vision/pipeline`, `vision/analysis`, `inference/engine` |

- Nunca importa `vaaet_ml`, `vaaet_persistence`, `sqlalchemy`, DVC, Drive ni notebooks (contrato `core-portable`).
- `vaaet.inference` se importa sin OpenCV (contrato `inference-without-vision` + test). `vaaet.vision` no reexporta nada.
- API pública: `vaaet.vision.analysis.analyze_video`, `vaaet.inference.{load_traffic_bundle, TrafficStateEngine, LoadedTrafficBundle, BundleLoadPurpose}`, `vaaet.inference.types.TrafficStatePrediction`, `vaaet.artifacts.validate_manifest`.

### `vaaet-persistence` (`vaaet_persistence`) — vigente

| Capa | Módulos |
|---|---|
| Dominio | `constants`, `review_domain` |
| Repositorios (funciones sobre `Connection`) | `persistence`, `queries`, `review_persistence`, `pipeline_runs`, `run_preparation`, `receipts`; planificados `app`, `semantic`, `olap`, `mining` |
| Infraestructura | `connection`, `settings` |
| Entrypoints | `audit` (`vaaet-postgres-audit`), migraciones |

Todo el SQL del sistema vive acá (detalle en `postgresql-engineering`). Contratos: `persistence-boundary`, `domain-pure`, `repositories-below-entrypoints`.

### `vaaet-ml` (`vaaet_ml`) — vigente con fases pendientes

```
notebooks/          presentación: ≤ 20 celdas, sin lógica
 └ workflows        aplicación: un módulo por notebook, etapas explícitas
    └ training · evaluation · review (review planificado; hoy vive en data/review*)
       └ data · features · metrics
          └ runtime · dvc_registry · fachadas DB
ui                  widgets; sólo lo importan notebooks
```

Reglas: `data` no importa `training`; los widgets viven en `vaaet_ml.ui`; la lógica de una celda se mueve a una etapa de `workflows` (contrato de etapas en `pipes-and-filters-data-engineering-python-ts`). Contratos: `lab-layers`, `ui-only-from-notebooks`, `widgets-only-in-ui`.

### `vaaet-app/api` (`vaaet_api`) — planificado (`T20`), bloqueado por el hook

Django + Django Ninja (ADR-0049 §2). Detalle del proyecto en `django-web-architecture-patterns-python`.

```
vaaet_api/
├── config/            raíz de composición: settings, urls, asgi (validate_manifest, engines por rol)
├── accounts/          User, sesión, auth y admin /ops/; único con models.py (esquema vaaet_web)
├── streams/ hitl/ alerts/ analytics/ ml_ops/
│   ├── api.py         HTTP: router Ninja, schemas, permiso, códigos de estado
│   ├── services.py    caso de uso: abre la transacción y orquesta vaaet_persistence y vaaet
│   ├── selectors.py   lecturas compuestas (sólo si aportan)
│   └── schemas.py     DTO de entrada y salida
├── platform/          errores RFC 9457, engines, Permission/require, settings, logging, health
├── worker/            entrypoint del worker de jobs (sin Django)
└── openapi_export.py
```

| Pieza | Hace | No hace |
|---|---|---|
| `api.py` | parsea/valida con schemas de Ninja, exige el permiso (`require(request, Permission.HITL_REVIEW)`), llama un service, devuelve el schema de salida | SQL, ORM, transacciones, reglas de negocio, `try/except` de dominio (eso es del handler único) |
| `services.py` | abre la transacción (`with engines().app_runtime.begin() as conn:`) o pasa el engine del rol a una escritura auditada (`persist_human_validation_record(decision, engine=engines().reviewer)`, con `decision` construida como `HumanValidation` del dominio, que exige nota y contexto revisado para `Accident`, `RN-05`); llama a `vaaet_persistence.*` y `vaaet.*`; decide; devuelve tipos de dominio o dataclasses | conocer `HttpRequest`, `HttpResponse`, códigos HTTP o schemas de salida |
| `schemas.py` | DTO Pydantic con `extra="forbid"` en entrada | lógica |
| `platform/` | lo compartido entre dominios; su parte sin Django la usa el worker | lógica de un dominio |
| `worker/` | loop de jobs: toma con `SKIP LOCKED`, llama a `vaaet_persistence`, `vaaet` y la parte sin Django de `platform` de forma síncrona; también envía los webhooks (ADR-0051 §6) | servir HTTP, importar Django o los `services.py` de las apps |

- Los dominios no se importan entre sí: lo compartido sube a `platform`. La API no importa `vaaet_ml`, `vaaet_persistence.olap` ni `alembic`; el worker no importa `django`, `ninja` ni las apps (contratos de import-linter en `T20`).
- ORM de Django sólo en `accounts` (esquema `vaaet_web`); el resto usa `vaaet_persistence` con un engine por rol SQL.
- Vistas síncronas con base de datos; un único SSE `async`.
- Autorización por **permiso**, nunca por rol (ADR-0046 §3, `docs/roles.md` §5). La autenticación es la sesión de Django en cookie `HttpOnly`, con CSRF y `Origin` (ADR-0049 §4, que reemplaza a ADR-0048).
- Errores: el service levanta excepciones de `vaaet`/`vaaet_persistence` o propias de `platform`; un único módulo de handlers registrado en `NinjaAPI` las mapea a RFC 9457 (tabla en ADR-0044 §5). Un test exige mapeo para cada excepción pública.

### `vaaet-app/web` — planificado (`T30`), bloqueado por el hook

SPA React con Vite (ADR-0049 §8). Detalle en `react-interface-engineering`.

```
src/
├── app/              entrada, providers y rutas finas: componen features, sin lógica
├── features/<dom>/   monitor, hitl, alerts, sources, analytics, ml, governance, auth
└── shared/
    ├── ui/           primitivos del design system
    ├── api/          cliente generado + adaptador (Problem, Result, CSRF, 401/403)
    └── lib/          utilidades transversales
```

ESLint `no-restricted-imports`: `app` → `features` → `shared`; una feature importa otra sólo por su `index.ts`; `shared` no importa `features`; sólo `shared/api` importa `generated/`. Detalle de código en `typescript-engineering`.

## 3. Dónde va cada cosa

| Necesidad | Lugar |
|---|---|
| Regla pura (umbral, validación, transición de estado) | dominio del componente dueño |
| Combinar varias llamadas y abrir una transacción | aplicación: `services.py`, workflow, pipeline |
| SQL | repositorio de `vaaet_persistence` |
| Llamar a OpenCV, YOLO, Keras, DVC, filesystem | infraestructura del componente dueño |
| Mostrar un widget | `vaaet_ml.ui` |
| Leer variables de entorno | `settings` (core/persistence) o `platform/settings` (API), una vez al arrancar |
| Formato HTTP, códigos, cookies | `api.py` y handlers de la API |
| Tipos compartidos entre dominios de la API | `vaaet_api.platform` (ADR-0049 §2) |
| Tipo compartido entre componentes | el componente de más abajo (`vaaet`) o un contrato en `contracts/` (ver `monorepo-architecture-python-ts`) |

Señales de capa equivocada: un router con `text(` o `engine.begin`; un módulo de dominio que importa `cv2`, `sqlalchemy`, `keras` o `requests`; una celda con un `for` de negocio; `vaaet_ml.data` importando `training`; una feature web importando otra.

## 4. Ciclos de imports

Resolvelos en este orden: (1) mover el tipo compartido a la capa inferior (precedente: `TrafficStatePrediction` a `vaaet/inference/types.py`); (2) extraer un módulo hoja (precedente: `vaaet_ml.metrics`); (3) invertir con un `Protocol` sólo si hay variación real. Nunca con imports dentro de funciones ni con `TYPE_CHECKING` para tapar un ciclo de ejecución.

## 5. Verificación

```bash
# desde cada componente
lint-imports
pyright --project ../pyrightconfig.json    # o pyright src en persistence
pytest tests -v --tb=short -m "not postgres"
```

- Al crear una capa o mover módulos, agregá o endurecé el contrato en el `.importlinter` del componente en el mismo PR; un contrato que se afloja necesita justificación escrita.
- Tests de arquitectura: imports sin dependencias opcionales (como `vaaet.inference` sin OpenCV) y mapeo exhaustivo de errores.
- El hook `PreToolUse` bloquea `vaaet-app/` hasta `T20`/`T30`: no lo eludas creando archivos por otra ruta.

## 6. Antipatrones del repo

Repositorio con interfaz o UoW sobre `vaaet_persistence` · `Protocol` con una sola implementación y sin fake necesario · SQL en routers, services o `vaaet_ml` · transacción abierta en el router · router que conoce reglas de negocio · service que devuelve `JSONResponse` · dominios de la API importándose entre sí · autorizar por rol en lugar de permiso · dominio con I/O · lógica en celdas de notebook · `vaaet_ml.data` → `training` · widgets fuera de `vaaet_ml.ui` · reexportar OpenCV desde `vaaet.vision` · romper un ciclo con import diferido · aflojar `.importlinter` para pasar CI · carpetas `utils/`/`helpers/` sin dueño · scaffolding en `vaaet-app/` antes de `T20`/`T30`.

## 7. Definition of Done

- Cada módulo nuevo o movido está en la capa de la tabla de §2 y su dirección de dependencias es hacia abajo.
- `lint-imports`, Pyright y pruebas en verde por componente; contrato agregado o endurecido si cambió la estructura.
- API pública de ADR-0044 §2 preservada (reexports si hubo movimiento).
- Sin abstracciones nuevas sin una segunda implementación o fake que las justifique.
- `docs/sad.md` o el `AGENTS.md` del componente actualizados si cambió el mapa; `CHANGELOG.md` actualizado.
