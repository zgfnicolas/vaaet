# Documentación de VAAET

VAAET es un monorepo con `vaaet-core` (`vaaet`, 0.2.2),
`vaaet-persistence` (`vaaet_persistence`, 0.3.3), `vaaet-ml` (`vaaet_ml`,
4.9.3) y `vaaet-app` reservado.

## Precedencia documental

- **Normativo**: contratos, ADRs, negocio, arquitectura, modelo de datos, operación y pruebas. Cada afirmación se lee con una de dos etiquetas:
  - **Vigente**: describe lo implementado hoy en el repo.
  - **Objetivo** (*planificado*, con la `SPEC-xx` que lo implementa): describe lo aprobado y pendiente. Un documento que mezcla ambos marca explícitamente lo planificado; lo no marcado se considera vigente.
- Las guías operativas describen el estado vigente aunque un ADR ya haya decidido reemplazarlo (por ejemplo, Google Drive hasta `T09`, `pip` hasta `T55`); el ticket que implementa el cambio actualiza la guía en el mismo PR.
- **Archivo histórico / hipótesis futura**: los documentos en [`archive/`](archive/README.md) no prometen API, Web App, costos, plazos ni servicios disponibles.
- Los ADRs vigentes desde el `0021` (el estado de cada uno, incluidos los reemplazados, lo define el [índice](adr/README.md)) y los contratos prevalecen sobre resúmenes, README y guías.

## Inicio para agentes de código

Leé las [instrucciones en `AGENTS.md`](../AGENTS.md) y los archivos locales del componente afectado ([`vaaet-core`](../vaaet-core/AGENTS.md), [`vaaet-persistence`](../vaaet-persistence/AGENTS.md), [`vaaet-ml`](../vaaet-ml/AGENTS.md)). Para Antigravity CLI (`agy`), revisá [`GEMINI.md`](../GEMINI.md), la [plantilla de configuración personal](antigravity-settings.example.json) y las definiciones en `.agents/` (reglas modulares, 4 subagentes revisores de sólo lectura, [`/pr-review-gate`](../.agents/skills/pr-review-gate/SKILL.md) y [hook `PreToolUse`](../.agents/hooks.json)). Para Claude Code, revisá [`CLAUDE.md`](../CLAUDE.md), los permisos y hook `PreToolUse` en [`.claude/settings.json`](../.claude/settings.json), las reglas en `.claude/rules/`, los subagentes en `.claude/agents/` y [`/pr-review-gate`](../.claude/skills/pr-review-gate/SKILL.md). Para OpenAI Codex, revisá [`.codex/config.toml`](../.codex/config.toml), [`.codex/rules/default.rules`](../.codex/rules/default.rules), los revisores TOML en `.codex/agents/`, [`.codex/hooks.json`](../.codex/hooks.json) y las skills compartidas en `.agents/skills/`. Para una futura demo web con YOLO, leé [ADR-0022](adr/0022-agpl-public-demo-path.md) y el [checklist AGPL](governance/agpl-demo-release-checklist.md).

## Mapa por eje

### Negocio
- [Glosario canónico del dominio (`GLOSSARY.md`)](../GLOSSARY.md)
- [PRD — Requisitos del producto](prd.md)
- [Roles y permisos](roles.md)
- [Reglas de negocio (`RN-01`..`RN-17`)](business-rules.md)

### Técnico y arquitectura
- [Arquitectura de software — SAD (arc42 + C4)](sad.md)
- [Stack tecnológico y entornos](stack.md)
- [Arquitectura de aplicación web y ciclo HITL (`vaaet-app`)](application-architecture.md)
- [Sistema de diseño UX/UI — Estética Vercel (`design.md`)](design.md)
- [Arquitectura analítica Medallón y minería (`postgres-olap`)](analytics-architecture.md)
- [Catálogo de métricas y SLOs (`contracts/metrics.yml`)](../contracts/metrics.yml) · [Contrato de fuentes (`contracts/sources.yml`)](../contracts/sources.yml)
- [Modelo de datos PostgreSQL (`vaaet-db-v3`)](data-model.md)
- [Linaje de datos](data-lineage.md)
- [Índice de ADRs (`0001`–`0061`)](adr/README.md) · [Arquitectura interna y toolchain (ADR-0044)](adr/0044-internal-layered-modular-architecture.md) · [Catálogo de permisos (ADR-0046)](adr/0046-stateful-opaque-sessions-and-permission-catalog.md) · [Django, React SPA y sesiones de Django (ADR-0049)](adr/0049-django-ninja-react-spa-and-django-sessions.md) · [Cuentas, superficie HTTP, sesión y medios (ADR-0051)](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) · [Precisiones de `vaaet-app` y del holdout (ADR-0053)](adr/0053-implementation-precisions-for-vaaet-app-and-holdout.md) · [Catálogo de alertas (ADR-0054)](adr/0054-closed-alert-catalog-watch-cycle-and-audience-destinations.md) · [Destinos de alertas desde la web (ADR-0055)](adr/0055-web-managed-alert-destinations-with-sealed-box-encryption.md) · [Credenciales y red de las cámaras (ADR-0056)](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md) · [Fuentes de video de la demo (ADR-0057)](adr/0057-video-sources-enabled-in-the-aws-demo.md) · [Retención de medios (ADR-0058)](adr/0058-media-storage-and-retention.md) · [JSON en `snake_case` (ADR-0059)](adr/0059-snake-case-json-for-api-v1.md) · [Captura y ciclos de vida (ADR-0060)](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) · [Medios por reserva y robustez (ADR-0061)](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md)
- [Índice de diagramas](diagrams/index.md)

### Machine Learning y MLOps
- [Contrato del bundle v3](ml/model-artifact-contract.md)
- [Model card y gates de promoción](ml/model-card.md)
- [Guía del registro DVC](ml/dvc-guide.md)
- [Observabilidad de entrenamiento y ciclo HITL](ml/training-observability.md)
- [Protocolo de anotación humana](ml/human-annotation-protocol.md)
- [Sesgos y limitaciones](ml/bias-and-limitations.md)
- [KPIs y validación](ml/kpis.md)

### Operación y pruebas
- [Guía de Google Colab](operations/colab-guide.md)
- [Configuración de workflows en notebooks](operations/notebook-configuration.md)
- [Guía de calibración multi-vista](operations/multi-view-calibration-guide.md)
- [Operación PostgreSQL](operations/postgresql-guide.md)
- [Runbook de demo temporal AWS](operations/aws-temporary-demo-runbook.md)
- [Estrategia y plan de pruebas](testing.md)

### Gestión, gobernanza y archivo
- [Roadmap](roadmap.md)
- [Guía de contribución](../CONTRIBUTING.md) · [Historial de cambios](../CHANGELOG.md)
- [Política de seguridad](../SECURITY.md) · [Registro de licencias de terceros](governance/third-party-licenses.md) · [Checklist AGPL](governance/agpl-demo-release-checklist.md)
- [Planes por fase](plans/) · [Planes históricos archivados](plans/archive/)
- [Archivo histórico / hipótesis futuras](archive/README.md)

Los cuatro notebooks activos son recolección, entrenamiento, inferencia y evaluación (*read-only*, sin `pipeline_run` ni persistencia).
