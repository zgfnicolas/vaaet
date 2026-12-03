---
trigger: glob
globs: "vaaet-app/**"
description: "Restricción de componente reservado para vaaet-app sin alcance ni contrato HTTP aprobado."
---

# Reglas de `vaaet-app`

- `vaaet-app/` es un componente reservado: está prohibido agregar código de aplicación, scaffolding, APIs HTTP, frontend o nuevas dependencias hasta contar con alcance y contrato HTTP aprobados.
- Si se aprueba una futura exposición HTTP o web, deberá limitarse a HTTP, validar artefactos vía `validate_manifest()` de `vaaet` y cumplir con el camino de licencia `AGPL-3.0` o Ultralytics `Enterprise` (`ADR-0022`, `RN-14`).
- Ante cualquier tarea que implique crear archivos funcionales en `vaaet-app/`, detenete y solicitá confirmación o un plan aprobado antes de editar.

Referencias contractuales:
- @vaaet-app/README.md
- @docs/adr/0022-agpl-public-demo-path.md
- @docs/governance/agpl-demo-release-checklist.md
