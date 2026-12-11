---
name: monorepo-architecture-python-ts
description: Diseñar, revisar y hacer evolucionar la arquitectura del monorepo VAAET (Python hoy; Python + React/TypeScript cuando se habilite vaaet-app) — nivel de orquestación (L0 workspaces vs Turborepo/Nx) con disparadores medibles, mapa de componentes y fronteras (vaaet-core, vaaet-persistence, vaaet-ml, vaaet-app/api, vaaet-app/web, infra/aws, contracts/), grafo de dependencias permitido y cómo se verifica (hook PreToolUse, tests de estructura, import-linter vigente por componente, deptry como propuesta), orden de instalación, contratos entre lenguajes (OpenAPI /api/v1 → cliente TS sin drift, contracts/metrics.yml), CI por rutas con base correcta, imágenes por desplegable, releases (tags SemVer, model/prod-*) y ownership. Usala siempre que se agregue o mueva un componente, paquete, carpeta raíz o dependencia interna, se toque CI/workflows por componente, se scaffoldee vaaet-app/api o vaaet-app/web, se proponga uv/pnpm/Turborepo/Nx, se discuta dónde vive un contrato o un import cruza componentes, aunque no se mencione la palabra "monorepo".
---

# Arquitectura del monorepo VAAET

Principio rector: compartí código, tooling y contratos; no compartas acoplamiento ni despliegues por accidente. Un cambio en un componente no debe obligar a instalar, probar ni desplegar los demás.

Prioridades: Correctitud → Fronteras → Reproducibilidad → Seguridad → Velocidad de CI → DX → Reutilización.

Esta skill es **guía operativa para agentes**, no normativa: describe el estado vigente y recomienda; las decisiones vinculantes viven en `AGENTS.md`, `docs/` y los ADR, y cambiar el nivel de orquestación (§1) exige un ADR nuevo. Los IDs `SPEC-xx` y `Txx` remiten a GitHub Issues del repositorio.

Decide **dónde vive cada cosa y qué puede depender de qué**. El "cuánto construir" lo decide `pragmatic-engineering-complexity-control`; la infraestructura AWS, `aws-demo-cloudformation-boto3`; el gate previo a la demo, `production-readiness-audit`.

## 0. Antes de proponer cambios

1. Leé `AGENTS.md` (raíz) y el `AGENTS.md` del componente afectado. Leé bajo demanda `docs/stack.md`, `docs/application-architecture.md`, `docs/sad.md` y los ADR citados abajo.
2. Si hay un plan activo en `docs/plans/` que cubre el cambio, ejecutá sólo la fase indicada.
3. La arquitectura interna de cada componente y la toolchain están decididas en `docs/adr/0044-internal-layered-modular-architecture.md`: monolito modular por capas, uv (workspace raíz, `uv.lock` único) para Python, pnpm + Node 26 LTS para JS/TS, import-linter para contratos de capas. Su implementación sigue `SPEC-14` y el plan `docs/plans/2026-12-06-internal-architecture-plan.md`.
4. Estos cambios **requieren confirmación explícita y plan** (son límites del proyecto, no preferencias): agregar otras dependencias o herramientas (Turborepo, Nx, deptry), crear componentes o carpetas raíz, mover código entre componentes, cambiar el orden de instalación, crear código en `vaaet-app/` sin el ticket que lo habilita. Proponelos con evidencia y esperá aprobación; no los apliques "de paso".
5. El hook `protect_vaaet_boundaries.py` bloquea escrituras en `vaaet-app/` mientras esté reservado. Si te bloquea, no lo eludas: es la señal de que falta la aprobación del ticket.

## 1. Estado actual y nivel elegido

**Nivel L0 (workspaces mínimos), sin orquestador.** Es deliberado y está justificado:

| Señal | Valor actual | Umbral para subir de nivel |
|---|---|---|
| Personas que contribuyen | 1 (más agentes AI) | ≥ 2 equipos con ownership distinto |
| Proyectos ejecutables | 3 Python (+ api, web, infra/aws planificados) | > ~8 o grafo con > 2 niveles de paquetes TS internos |
| CI p95 por PR | jobs por componente en paralelo | p95 > 15 min sostenido con jobs ya filtrados por ruta |
| Lenguajes | Python; TS llega con `vaaet-app/web` | ≥ 2 paquetes TS internos compartidos entre ≥ 2 apps TS |

Hoy cada componente se instala por separado con `pip install -e` en este orden obligatorio (lo exige el grafo, no es estético):

```bash
python -m pip install -e "./vaaet-core[vision,inference,dev]"
python -m pip install -e "./vaaet-persistence[admin,dev]"
python -m pip install -e "./vaaet-ml[training,evaluation,visualization,database,dev]"
python -m pip check
```

No existe paquete raíz ni lockfile único. Python soportado: **3.10–3.13** (matriz de CI), que pasa a **3.12–3.13** con `T62` (#147, ADR-0050). No asumas 3.14 ni sintaxis exclusiva de versiones nuevas.

Si alguien propone Turborepo o Nx, la respuesta por defecto es "todavía no", citando la tabla. Si se cruzan los umbrales, ver §8 y `references/evolution-tooling.md`.

## 2. Mapa de componentes

| Componente | Tipo | Import / artefacto | Puede depender de | Nunca depende de |
|---|---|---|---|---|
| `vaaet-core/` | librería portable | `vaaet` | terceros (OpenCV, Ultralytics, TF…) | `vaaet_persistence`, `vaaet_ml`, DB, DVC, Drive, notebooks, red |
| `vaaet-persistence/` | librería (DB) | `vaaet_persistence` (extras vigentes `admin`, `dev`; `[analytics]` planificado en SPEC-04/05) | `vaaet` base | `vaaet_ml`, web |
| `vaaet-ml/` | laboratorio (no desplegable) | `vaaet_ml`, notebooks Colab (4 hoy; 5 planificados por ADR-0040) | `vaaet`, `vaaet_persistence` | `vaaet-app`, `infra/aws` |
| `vaaet-app/api/` *(SPEC-06)* | app desplegable (Django + Django Ninja, ADR-0049) | imagen `api` | `vaaet`, `vaaet_persistence[analytics]` | **`vaaet_ml`**, DVC CLI, Drive |
| `vaaet-app/web/` *(SPEC-09)* | SPA React estática (ADR-0049) | build incluido en la imagen `caddy` | sólo HTTP `/api/v1` + SSE (cliente tipado) | PostgreSQL, R2/DVC, módulos Python |
| `infra/aws/` *(SPEC-13)* | tooling aislado | scripts boto3 + plantilla CFN | `boto3` (único) | cualquier paquete VAAET, en ambas direcciones |
| `contracts/` | contratos fuente de verdad | `metrics.yml`, `sources.yml` (+ OpenAPI a futuro) | — | — |

Equivalencia con el patrón genérico `apps/` + `packages/`: `vaaet-app/*` son las *apps*; `vaaet-core` y `vaaet-persistence` son los *packages*; `vaaet-ml` es un consumidor de laboratorio que nunca se despliega. **No renombres carpetas para calzar en el patrón genérico**: los nombres actuales son contrato (ADR-0020, ADR-0021, ADR-0028) y moverlos rompe CI, hooks, docs y notebooks.

Reglas transversales:
- Ningún import entre apps (`api` ↔ `web` sólo por HTTP).
- Cada librería expone API pública (`__all__` / módulos documentados); un import de `vaaet._interno` desde otro componente es un hallazgo.
- Prohibido `sys.path.append`, `PYTHONPATH=../..` o imports relativos entre componentes para "llegar" a otro.
- `packages/database` genérico no aplica: `vaaet-persistence` es la **única** autoridad DDL (`RN-12`, Alembic) y sus roles son de mínimo privilegio por consumidor.

## 3. Cómo se verifican las fronteras hoy (y qué falta)

| Mecanismo | Estado | Qué cubre |
|---|---|---|
| Hook `PreToolUse` (`.claude/hooks/`, `.agents/hooks/`, `.codex/hooks/`) | vigente | escrituras en zonas reservadas, secretos, migraciones publicadas |
| `vaaet-ml/tests/repository/test_repository_structure.py` | vigente | estructura, config multi-agente, enlaces Markdown |
| CI instalando cada componente aislado (`persistence` sin `vaaet-ml`) | vigente | dependencias no declaradas *hacia arriba* fallan al importar |
| `import-linter` (contratos `layers`/`forbidden`/`independence`) | **decidido** (ADR-0044 §12); vigente en `vaaet-core`, `vaaet-persistence` y `vaaet-ml` (`.importlinter`) | imports prohibidos estáticos, incluido código no ejecutado por tests |
| `deptry` por componente | **propuesta** | imports usados y no declarados en `pyproject.toml` |

Contratos mínimos decididos (ADR-0044 §12; borrador en `references/boundary-contracts.md`):
- `vaaet` no importa `vaaet_persistence`, `vaaet_ml`, `sqlalchemy`, `psycopg*`, `dvc`, `boto3`.
- `vaaet_persistence` no importa `vaaet_ml`.
- la app `api` no importa `vaaet_ml`, `vaaet_persistence.olap` ni `alembic`, y sus dominios no se importan entre sí.

Para el lado TS (cuando exista `web`): ESLint `no-restricted-imports` alcanza mientras haya una sola app TS; `turbo boundaries` o Nx sólo con más paquetes TS (§8).

## 4. Contratos entre componentes y lenguajes

| Contrato | Fuente de verdad | Consumidores | Verificación |
|---|---|---|---|
| 19 `FEATURE_COLS` y bundle v3 | `vaaet-core` + `docs/ml/model-artifact-contract.md` | ml, api | tests contractuales del core; `validate_manifest()` manifest-first (`RN-04`, `RN-06`) |
| KPIs/SLOs y fuentes OLAP | `contracts/metrics.yml`, `contracts/sources.yml` | persistence[analytics], api (allowlist) | tests que cargan el YAML; nada de métricas fuera del catálogo |
| HTTP `/api/v1` + RFC 9457 | OpenAPI **exportado desde Django Ninja** | web (cliente tipado, T31) | regenerar y `git diff --exit-code` en CI; detectar breaking changes |
| Esquema OLTP/OLAP | migraciones Alembic en `vaaet-persistence` | api, ml, runner OLAP | tests de migración en PG 17 |

Con frontera de red real (api ↔ web) la fuente de verdad es el contrato OpenAPI, nunca un paquete de tipos Python compartido ni tipos copiados a mano. Recomendación de ubicación: `contracts/openapi/vaaet-api-v1.json` generado por un comando del `api` y versionado, más el cliente generado dentro de `vaaet-app/web` (p. ej. `openapi-typescript`). Es una decisión a confirmar en el ticket de SPEC-06/SPEC-09 (archivo y generador nuevos); ejemplo de CI en `references/evolution-tooling.md`.

## 5. CI por componente

El patrón vigente en `.github/workflows/ci.yml` es "affected por rutas": filtros `paths` del workflow + un job por componente con `working-directory` y matriz 3.10–3.13. Al tocar CI:

- Agregá un job por componente nuevo (api, web, infra/aws) con su propia instalación mínima. El job de `api` instala `vaaet-core` y `vaaet-persistence[analytics]` (cuando ese extra exista) y **no** `vaaet-ml`: así CI prueba la frontera, no sólo el código.
- Cambios en `.github/**`, `pyrightconfig.json`, `contracts/**` o en la librería base (`vaaet-core`) afectan a todos sus consumidores: no los filtres fuera de los jobs dependientes.
- La base de comparación es `github.event.pull_request.base.sha || github.event.before` con `fetch-depth: 0` (ya usado en `repository-quality`); nunca `HEAD^1` ni checkout superficial cuando se calcula un diff.
- Si los filtros por ruta pasan a ser por job (p. ej. `dorny/paths-filter`), agregá además una corrida completa periódica o en `push` a `develop`, para que un filtro mal escrito no esconda roturas.
- No hay cache remoto de tareas; el cache de uv (`astral-sh/setup-uv`) y de pnpm alcanza. Cache remoto firmado sólo con orquestador (§8).
- Tests con efectos externos (PostgreSQL real, Colab, GPU, AWS) llevan marcador (`-m postgres`) o `needs-human`; nunca se reportan como ejecutados si no corrieron.

## 6. Build y despliegue por app

- Una imagen por desplegable (`api`, que también corre el `worker`, `olap-runner` y `caddy` con el build de la SPA adentro; no hay imagen `web`, ADR-0049 §9; T39) construida con el contexto mínimo: el `api` copia `vaaet-core/`, `vaaet-persistence/` y su propio código, nunca `vaaet-ml/`, notebooks, `docs/` ni artefactos. `.dockerignore` con allowlist.
- Imágenes publicadas en GHCR desde el tag público y referenciadas por **digest** (T53, ADR-0043); sin pesos YOLO ni bundles dentro.
- Migraciones Alembic en un job `db-init` efímero, una sola vez antes de levantar `api`; nunca desde cada réplica ni al importar el módulo.
- El modelo no se hornea en la imagen: `VAAET_MODEL_REVISION=model/prod-vX.Y.Z` se materializa en un volumen read-only y se valida antes de aceptar tráfico (rollback = cambiar una variable).
- Un solo `docker-compose.yml` (planificado, T38/SPEC-11) con perfiles (`dev`, `dev-s3`, `demo`); no hay `.env` global con valores reales, sólo `.env.example`.

## 7. Releases y ownership

| Qué | Cómo en VAAET |
|---|---|
| Componentes Python | versión propia en cada `pyproject.toml` (p. ej. `vaaet-core 0.2.2`), no se publican a PyPI |
| Release del repo | tag SemVer `vX.Y.Z` en `main` dispara `.github/workflows/release.yml` (GitFlow: `develop` → `main`) |
| Apps (`api`, `web`) | identificadas por tag de demo + digest de imagen; sin SemVer ceremonial propio |
| Modelo | tag inmutable `model/{pilot,candidate,prod}-vX.Y.Z` vía `vaaet-registry` (ADR-0041); nunca `latest` |
| Historial | Conventional Commits en español rioplatense formal + `CHANGELOG.md` bajo `## [Sin publicar]` |

Ownership: con un único responsable, `CODEOWNERS` no aporta. Disparador para crearlo: segundo colaborador humano con permisos de merge. En ese momento: entradas para cada componente más `/.github/`, `/contracts/`, `vaaet-persistence/migrations/` e `infra/aws/` con owner de plataforma.

## 8. Evolución prevista y disparadores

| Momento | Cambio esperado | Decisión que requiere |
|---|---|---|
| SPEC-06 (api) | nuevo miembro del workspace uv (`vaaet-app/api`), job CI, contratos import-linter | `T20` (estructura en ADR-0049 §2, que reemplaza ADR-0044 §5) |
| SPEC-09 (web) | primer proyecto TS: `package.json` propio con `pnpm-lock.yaml`, `packageManager`/`engines`, `.nvmrc` = 26 y `pnpm install --frozen-lockfile` dentro de `vaaet-app/web` | `T30` (decidido en ADR-0049 §8 y ADR-0044 §10; sin workspace JS raíz mientras haya una sola app TS) |
| OpenAPI estable | `contracts/openapi/vaaet-api-v1.json` + cliente `openapi-typescript`/`openapi-fetch` + chequeo de drift | decidido (ADR-0049 §8) |
| > 1 paquete TS interno o CI lento | pnpm workspace + Turborepo (L1) | ADR nuevo (pnpm ya es el gestor) |
| Muchos proyectos y equipos, polyglot gobernado | Nx (L2) con import-linter para Python | ADR nuevo |
| Workspace uv con `uv.lock` (Single Version Policy) | migración de `pip -e` a uv en CI, docs y bootstrap de notebooks | decidido (ADR-0044 §10); se implementa en `T55`/`T56` (`SPEC-14`) |

Detalles, configuraciones de referencia y trampas de cada herramienta: `references/evolution-tooling.md`. Leelo sólo cuando el disparador se cumpla o el usuario lo pida.

## 9. Formato de entrega

Cuando diseñes o revises algo de esta área, entregá:
1. **Veredicto** con el nivel (L0/L1/L2) y el motivo apoyado en la tabla de §1.
2. **Grafo** afectado (tabla o Mermaid) marcando dependencias nuevas.
3. **Cómo se verifica** cada frontera nueva (test, hook, import-linter, job de CI); una frontera documentada pero no automatizada es deuda que se declara.
4. **Cambios que requieren aprobación** listados aparte (dependencias, componentes, ADR, plan).
5. Archivos de docs a sincronizar (*un tema, un lugar*): `AGENTS.md`, `docs/stack.md`, `docs/sad.md`, `CONTRIBUTING.md`, `CHANGELOG.md`.

## 10. Antipatrones en este repo

Importar `vaaet_ml` desde `api` o desde `vaaet-core` · `sys.path`/`PYTHONPATH` para cruzar componentes · instalar componentes en otro orden y "arreglarlo" con dependencias duplicadas · un `requirements.txt` raíz que esconde lo que cada componente necesita · copiar tipos de la API a mano en `web` · métricas fuera de `contracts/metrics.yml` · migraciones fuera de Alembic o ejecutadas al arrancar cada réplica · bundles o pesos dentro de imágenes · una imagen para todo el repo · adoptar Turborepo/Nx/uv sin cruzar un disparador · renombrar carpetas para calzar en `apps/`/`packages/` · reportar jobs de CI que no corrieron.
