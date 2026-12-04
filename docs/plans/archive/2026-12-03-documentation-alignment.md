# Plan: alineación documental VAAET con guía moderna orientada a agentes de IA

Fecha: 2026-12-03 · PR: [PR #38](https://github.com/zgfnicolas/vaaet/pull/38) · Estado: Completado

## Objetivo

Reordenar la documentación, plantillas de gestión y contexto para agentes de VAAET
conforme a la guía estándar (*un tema, un lugar*; documentación viva junto al
código; `AGENTS.md` raíz menor a 150 líneas con archivos puntero por herramienta;
estructura estándar en `docs/`: `prd.md`, `roles.md`, `business-rules.md`,
`sad.md`, `data-model.md`, `testing.md`, `roadmap.md`, `adr/`, `plans/`).

## Contexto que el agente debe leer

- [`AGENTS.md`](../../../AGENTS.md)
- [`docs/index.md`](../../index.md)
- [`docs/adr/README.md`](../../adr/README.md)
- [`vaaet-ml/tests/repository/test_repository_structure.py`](../../../vaaet-ml/tests/repository/test_repository_structure.py)
- [`vaaet-ml/tests/repository/test_license_governance.py`](../../../vaaet-ml/tests/repository/test_license_governance.py)

## Fases

### Fase 1 — Eje Negocio · Estado: Hecha

- [x] Consolidar `docs/prd.md` como PRD único y normativo
- [x] Crear `docs/roles.md` (roles operativos, perfiles DB y matriz de permisos)
- [x] Crear `docs/business-rules.md` (`RN-01`..`RN-14` con origen y aplicación)
- [x] Eliminar los duplicados `software-requirements.md` y `use-cases.md`

Criterio: PRD, roles y reglas de negocio completos, sin contradicciones con ADRs `0021`–`0036`.

### Fase 2 — Eje Técnico · Estado: Hecha

- [x] Reestructurar `docs/sad.md` (arc42 reducida en 7 secciones + C4 L1/L2)
- [x] Completar `docs/data-model.md` (diccionario de datos, políticas referenciales y datos sensibles)
- [x] Estandarizar `docs/adr/` con `0000-template.md` y `README.md` sin renumerar ADRs `0001`–`0036`
- [x] Retirar `docs/operations/deployment.md` (sin despliegue web real en producción)

Criterio: SAD con C4 L1/L2, modelo de datos alineado con migraciones `0001`–`0006` y catálogo completo de ADRs.

### Fase 3 — Raíz y eje Gestión · Estado: Hecha

- [x] Reescribir `README.md` raíz en formato corto y escaneable
- [x] Consolidar `CONTRIBUTING.md` en raíz y eliminar `vaaet-ml/CONTRIBUTING.md`
- [x] Mover `vaaet-ml/CHANGELOG.md` a `CHANGELOG.md` raíz (`[Sin publicar]` y rutas actualizadas)
- [x] Crear `docs/roadmap.md` (Ahora / Próximo / Más adelante)
- [x] Crear `.github/pull_request_template.md` y `.github/ISSUE_TEMPLATE/{bug_report,feature_request}.md`
- [x] Actualizar versiones vigentes en `SECURITY.md`, completar `.env.example` en raíz (eliminando `vaaet-ml/.env.example`)
- [x] Enlazar los PRs históricos (`#1`, `#2`, `#4`, `#21`–`#30`) en `docs/plans/archive/`

Criterio: archivos de raíz y gestión vigentes, sin duplicados ni versiones obsoletas.

### Fase 4 — Eje Agentes de IA · Estado: Hecha

- [x] Compactar `AGENTS.md` raíz a menos de 150 líneas (manteniendo regla AGPL/Enterprise)
- [x] Crear punteros `CLAUDE.md` y `.github/copilot-instructions.md`
- [x] Eliminar `llms.txt` y `vaaet-ml/llms.txt`
- [x] Actualizar `vaaet-core/AGENTS.md`, `vaaet-persistence/AGENTS.md`, `vaaet-ml/AGENTS.md` y `.codex/skills/`

Criterio: `AGENTS.md` < 150 líneas, punteros creados y cero referencias activas a `llms.txt`.

### Fase 5 — Estructura estándar, archivo, CI y tests · Estado: Hecha

- [x] Estandarizar nombres y carpetas en `docs/` (`prd.md`, `roles.md`, `business-rules.md`, `sad.md`, `data-model.md`, `testing.md`, `adr/`, `plans/archive/`, `diagrams/`)
- [x] Mover 7 documentos hipotéticos/heredados a `docs/archive/` y crear `docs/archive/README.md`
- [x] Reescribir `docs/index.md` y actualizar `paths` en `.github/workflows/ci.yml`
- [x] Actualizar `vaaet-ml/tests/repository/test_repository_structure.py` al nuevo contrato documental

Criterio: enlaces internos válidos, cero referencias activas a rutas heredadas y aserciones de repositorio actualizadas.

### Fase 6 — Verificación integral · Estado: Hecha

- [x] Comprobar `wc -l AGENTS.md` (< 150 líneas) y `git diff --check`
- [x] Verificar enlaces Markdown internos y ausencia de rutas heredadas activas
- [x] Ejecutar tests de repositorio y licencias (`test_repository_structure.py`, `test_license_governance.py`)

Criterio: todas las comprobaciones en verde y árbol listo para revisión humana.

## Notas de revisión

- Se adopta `kebab-case` uniforme en `docs/` y los nombres estándar de la guía (`prd.md`, `roles.md`, `business-rules.md`, `sad.md`, `data-model.md`, `testing.md`, `adr/`, `plans/`).
- `docs/operations/` y `docs/ml/` conservan sus guías especializadas para no invalidar los enlaces relativos de los cuatro notebooks Colab.
- Los documentos especulativos o heredados se archivan en `docs/archive/` y los planes históricos cerrados en `docs/plans/archive/`.
- Consolidación final (*un tema, un lugar*): eliminados los stubs `docs/diagrams/{erd,erd-phase2}.md` y `docs/diagrams/colab-postgresql-architecture.md`; fusionados `docs/governance/security-policy.md` en `SECURITY.md` y `docs/operations/user-guide.md` en `docs/operations/colab-guide.md`; compactados `vaaet-ml/README.md` y `docs/ml/kpis.md`.
