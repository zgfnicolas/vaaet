## Qué cambia

Descripción breve del cambio y componente afectado (`vaaet-core`, `vaaet-persistence`, `vaaet-ml`, `docs`).

Cierra #

## Tipo de cambio

- [ ] Nueva funcionalidad (`feat`)
- [ ] Corrección de error (`fix`)
- [ ] Refactor (`refactor`)
- [ ] Documentación (`docs`)
- [ ] Mantenimiento / CI (`chore`)

## Checklist

- [ ] Ejecuté Ruff, Pyright, `pytest` y `git diff --check` localmente en los componentes afectados
- [ ] Agregué o actualicé tests para la lógica o contrato modificado
- [ ] Actualicé `CHANGELOG.md` bajo `## [Sin publicar]` si cambia comportamiento observable
- [ ] Actualicé `docs/` (PRD, roles, reglas de negocio, SAD, modelo de datos o ADR) si cambia un contrato, rol o arquitectura
- [ ] Verifiqué que no hay secretos, DSN, videos privados ni binarios ML (`.pt`, `.keras`, `.joblib`, `.h5`) en el diff
- [ ] Mantuve intactos los límites entre `vaaet-core`, `vaaet-persistence`, `vaaet-ml` y `vaaet-app/`

## Cómo probarlo

Comandos ejecutados y validaciones manuales pendientes (Colab GPU, Drive, PostgreSQL real o DVC remoto), si corresponde.
