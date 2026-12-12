# AGENTS.md

## Proyecto

VAAET convierte videos de tránsito vehicular en telemetría por minuto, estados
conservadores de circulación y evidencia revisable por una persona (laboratorio
batch en Google Colab; Python 3.10–3.13 hasta `T62` y 3.12–3.13 desde `T62` según
[ADR-0050](docs/adr/0050-python-3-12-baseline-for-the-monorepo.md); licencia `AGPL-3.0-only`). Detalle en
[`README.md`](README.md) y [`docs/prd.md`](docs/prd.md).

## Comandos

No existe paquete instalable raíz. Estos comandos `pip` rigen hasta `T55`
(`SPEC-14`), que los reemplaza por el workspace **uv** (`uv sync --locked`,
`uv run …`); el frontend usará **pnpm** y Node 26 LTS
([ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md) §10). En desarrollo y CI se instala primero
`vaaet-core`, luego `vaaet-persistence` y por último `vaaet-ml`:

```bash
python -m pip install -e "./vaaet-core[vision,inference,dev]"
python -m pip install -e "./vaaet-persistence[admin,dev]"
python -m pip install -e "./vaaet-ml[training,evaluation,visualization,database,dev]"
python -m pip check
```

Validación por componente antes de cerrar una tarea:

```bash
# Desde vaaet-core/ (extras [vision,inference,dev]):
ruff check src tests && lint-imports && pyright --project ../pyrightconfig.json && pytest tests -v --tb=short && python -m compileall -q src tests

# Desde vaaet-persistence/ (extras [admin,dev]):
ruff check src tests && lint-imports && pyright src && pytest tests -v --tb=short -m "not postgres" && python -m compileall -q src tests

# Desde vaaet-ml/ (extras [training,evaluation,visualization,database,dev]):
ruff check src tests scripts && lint-imports && pyright --project ../pyrightconfig.json && pytest tests -v --tb=short -m "not postgres" && python -m compileall -q src tests scripts
ruff check notebooks --select F821 && python scripts/audit_notebooks.py notebooks

# Desde la raíz:
git diff --check
```

## Arquitectura del monorepo

Cada componente es un monolito modular por capas (entrypoints → aplicación →
dominio ← infraestructura) con Pipe-and-Filter donde hay flujo por etapas; el
detalle por componente vive en [ADR-0044](docs/adr/0044-internal-layered-modular-architecture.md).

| Componente | Import | Regla de frontera y guía local |
|---|---|---|
| `vaaet-core/` | `vaaet` | Core portable (visión, 19 features, política de estados, bundle v3). Nunca importa `vaaet_ml`, DB, DVC, Drive ni notebooks. Ver [`vaaet-core/AGENTS.md`](vaaet-core/AGENTS.md). |
| `vaaet-persistence/` | `vaaet_persistence` | Única autoridad PostgreSQL, auditoría, comprobantes y Alembic, salvo el esquema `vaaet_web` de Django (ADR-0049). Depende sólo del core base. Ver [`vaaet-persistence/AGENTS.md`](vaaet-persistence/AGENTS.md). |
| `vaaet-ml/` | `vaaet_ml` | Cuatro notebooks Colab (cinco `01_`..`05_` desde `SPEC-02`), workflows por etapas, datasets, entrenamiento, evaluación read-only, HITL y DVC. Ver [`vaaet-ml/AGENTS.md`](vaaet-ml/AGENTS.md). |
| `vaaet-app/` | — | Reservado hasta `T20` (`api`, Django + Django Ninja) y `T30` (`web`, React SPA). Prohibido agregar API, frontend o dependencias antes; estructura objetivo en ADR-0049 §2 y §8. |
| `infra/aws/` *(planificado, `SPEC-13`)* | — | Sólo aprovisionamiento de la demo AWS (CloudFormation + boto3, [ADR-0043](docs/adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md)); nunca importa paquetes VAAET ni es importado por ellos. |

## Dónde está cada cosa

- Producto, roles y reglas: [`docs/prd.md`](docs/prd.md), [`docs/roles.md`](docs/roles.md), [`docs/business-rules.md`](docs/business-rules.md)
- Arquitectura y esquema DB: [`docs/sad.md`](docs/sad.md), [`docs/data-model.md`](docs/data-model.md), [`docs/adr/README.md`](docs/adr/README.md)
- Bundle v3, DVC y operación: [`docs/ml/model-artifact-contract.md`](docs/ml/model-artifact-contract.md), [`docs/ml/dvc-guide.md`](docs/ml/dvc-guide.md), [`docs/operations/colab-guide.md`](docs/operations/colab-guide.md), [`docs/operations/postgresql-guide.md`](docs/operations/postgresql-guide.md)
- Contribución, roadmap y planes: [`CONTRIBUTING.md`](CONTRIBUTING.md), [`docs/roadmap.md`](docs/roadmap.md), [`docs/testing.md`](docs/testing.md), [`docs/plans/`](docs/plans/), [`docs/index.md`](docs/index.md)

## Reglas inviolables

- **19 `FEATURE_COLS` e inferencia**: nombre, orden y semántica contractuales fijos; bundle v3 validado *manifest-first* antes de deserializar (`RN-04`, `RN-06`).
- **Estados**: el MLP sólo aprende `Normal`, `Reduced` y `Congested`; `Accident` nunca es automático y exige validación humana con nota y contexto (`RN-05`).
- **Visión y continuidad**: pipeline *Pipe-and-Filter* síncrono sin colas ni concurrencia implícita dentro de `vaaet-core` (la única cola permitida es la de jobs de `vaaet-app`, ADR-0044; la captura RTSP/HLS suma un proceso hijo FFmpeg fuera del pipeline, ADR-0060); `continuity_id` y `model_revision` inmutables; evaluación estrictamente *read-only*; detector con variante de referencia y perfiles de ejecución sujetos a control de equivalencia (`RN-02`, `RN-03`, `RN-08`, `RN-15`; esta última con implementación pendiente en `SPEC-12`).
- **HITL y PostgreSQL**: sin auto-ground-truth; evidencia verificada obligatoria; Alembic como única autoridad DDL fuera de notebooks, salvo el esquema `vaaet_web` de Django (ADR-0049); fidelidad `float64` (`RN-09`..`RN-13`).
- **Serving con YOLO (`vaaet-core[vision]`)**: sólo **demo pública AGPL-3.0** con activos aprobados y el [checklist](docs/governance/agpl-demo-release-checklist.md) completo, o licencia Ultralytics **Enterprise** verificada fuera de Git (`RN-14`, [ADR-0022](docs/adr/0022-agpl-public-demo-path.md)).

## Convenciones

- Código, identificadores y archivos en inglés; comentarios y docstrings propios en español rioplatense formal (declarativo en contratos, voseo formal en instrucciones; documentar sólo contratos, invariantes y decisiones no evidentes).
- Commits con Conventional Commits en español rioplatense formal y actualización de [`CHANGELOG.md`](CHANGELOG.md) bajo `## [Sin publicar]`.

## Límites (no hacer sin confirmación explícita)

- Modificar las 19 features, estados públicos, umbrales, arquitectura MLP, bundle v3 o límites entre componentes.
- Crear/modificar migraciones Alembic, permisos PostgreSQL o agregar dependencias.
- Agregar código o scaffolding en `vaaet-app/`, configurar remotos DVC o ejecutar commits/tags/pushes.
- Versionar secretos, DSN, certificados, `.env`, videos, calibraciones privadas o binarios `.pt`/`.keras`/`.joblib`/`.h5`.
- Debilitar o borrar pruebas para forzar un resultado verde, o reportar validaciones manuales (Colab/GPU/Drive/TLS) como ejecutadas.

## Si algo no está claro

Si el pedido, un plan o las reglas de negocio/ADRs se contradicen o falta información, detenete y preguntá antes de editar código. No supongas.

## Trabajo con planes

Para cambios de contratos, arquitectura, schema, seguridad, dependencias o remotos, seguí el plan activo en [`docs/plans/`](docs/plans/) ejecutando una fase por vez y deteniéndote al terminarla para revisión humana.
