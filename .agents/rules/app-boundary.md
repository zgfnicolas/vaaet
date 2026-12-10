---
trigger: glob
globs: "vaaet-app/**"
description: "Restricción de componente reservado para vaaet-app sin alcance ni contrato HTTP aprobado."
---

# Reglas de `vaaet-app`

- `vaaet-app/` es un componente reservado: está prohibido agregar código de aplicación, scaffolding, APIs HTTP, frontend o nuevas dependencias hasta contar con alcance y contrato HTTP aprobados.
- La estructura interna objetivo está decidida en `docs/adr/0049-django-ninja-react-spa-and-django-sessions.md` (§2 y §8, sobre ADR-0044): API `vaaet_api` en Django + Django Ninja con apps `api` → `services` → `vaaet_persistence`/`vaaet` sin SQL propio (el ORM de Django sólo para el esquema `vaaet_web`), worker de jobs sin Django, y SPA React con capas `app` → `features` → `shared`, pnpm y Node 26 LTS. El hook se habilita para `api` en `T20` y para `web` en `T30`.
- Cualquier futura exposición HTTP o web deberá limitarse a HTTP, validar artefactos vía `validate_manifest()` de `vaaet` y cumplir con el camino de licencia `AGPL-3.0` o Ultralytics `Enterprise` (`ADR-0022`, `RN-14`).
- Ante cualquier tarea que implique crear o modificar archivos funcionales dentro de `vaaet-app/`, detenete y solicitá aprobación antes de editar.

Referencias contractuales:
- @vaaet-app/README.md
- @docs/adr/0022-agpl-public-demo-path.md
- @docs/governance/agpl-demo-release-checklist.md
