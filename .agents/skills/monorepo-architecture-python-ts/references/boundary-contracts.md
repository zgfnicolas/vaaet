# Borrador de contratos de fronteras verificables

> `import-linter` está decidido por ADR-0044 §12 y vigente en `vaaet-core`, `vaaet-persistence` y `vaaet-ml` (archivos `.importlinter`, paso `lint-imports` en CI). `deptry` sigue siendo propuesta y requiere aprobación.

## import-linter

Ubicación vigente: un `.importlinter` por componente (`vaaet-core/`, `vaaet-persistence/`, `vaaet-ml/`), ejecutado con `lint-imports` desde ese directorio. Los contratos de abajo que cruzan componentes son borrador: van en el `.importlinter` del componente que importa, nunca en la raíz.

```ini
[importlinter]
root_packages =
    vaaet
    vaaet_persistence
    vaaet_ml
include_external_packages = True

[importlinter:contract:core-portable]
name = vaaet-core es portable (sin DB, laboratorio, DVC ni nube)
type = forbidden
source_modules = vaaet
forbidden_modules =
    vaaet_persistence
    vaaet_ml
    sqlalchemy
    psycopg
    psycopg2
    alembic
    dvc
    boto3

[importlinter:contract:persistence-sin-laboratorio]
name = vaaet-persistence no depende del laboratorio
type = forbidden
source_modules = vaaet_persistence
forbidden_modules = vaaet_ml
```

Cuando exista la app Django (`vaaet_api`, ADR-0049 §2), sumá los contratos propios de la app (apps independientes, worker sin Django; ver `django-web-architecture-patterns-python` §3) y además:

```ini
[importlinter:contract:api-sin-laboratorio]
name = La API nunca importa el laboratorio ML
type = forbidden
source_modules = vaaet_api
forbidden_modules =
    vaaet_ml
    dvc
```

Capas internas de la API (dominios `auth`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops`): un contrato `independence` entre dominios sólo si aparecen dependencias cruzadas reales; no lo agregues por adelantado.

`infra/aws/` no se modela aquí: su aislamiento (no importa VAAET ni es importado) lo cubre el hook de fronteras extendido en T49 y un test que busca `import vaaet` en `infra/aws/`.

## deptry por componente

```bash
for c in vaaet-core vaaet-persistence vaaet-ml; do
  (cd "$c" && deptry src) || exit 1
done
```

Con instalaciones `pip -e` separadas por job, deptry detecta sobre todo imports usados y no declarados en el `pyproject.toml` del componente. Configurá `known_first_party` y excepciones de extras opcionales (`[vision]`, `[analytics]`) con motivo escrito.

## Prueba mínima de humo sin herramientas nuevas

Si la aprobación de dependencias no llega, una prueba en `test_repository_structure.py` puede recorrer `ast` de `vaaet-core/src` y fallar ante imports de los módulos prohibidos. Es menos completa que import-linter (no sigue imports transitivos) pero no agrega dependencias.
