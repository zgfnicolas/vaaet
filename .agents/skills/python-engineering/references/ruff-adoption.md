# Ampliación gradual de Ruff (propuesta)

Hoy: `select = ["E", "F", "I", "UP", "B", "C901", "N", "A"]`, `ignore = ["E501"]`, `max-complexity = 10`, igual en los tres `pyproject.toml`. Ampliar es un cambio de tooling: un PR por familia, aplicado a los tres componentes a la vez, con la deuda corregida (no silenciada con `noqa` masivos) y aprobación previa.

Orden sugerido, de menor a mayor fricción:

| Paso | Familias | Qué atrapa | Fricción esperada |
|---|---|---|---|
| 1 | `C4`, `PIE`, `SIM`, `RET` | comprehensions y returns innecesarios | baja, mayormente `--fix` |
| 2 | `DTZ`, `PTH` | `datetime` naive, `os.path` | media en vaaet-ml |
| 3 | `PERF`, `FURB` | patrones lentos | baja |
| 4 | `TRY`, `BLE`, `EM` | `except Exception`, mensajes de excepción | media; `TRY003` suele ignorarse |
| 5 | `G`, `LOG` | f-strings en logs | baja |
| 6 | `PLR0913`, `PLR0915`, `PLR0912` con umbrales de §7 del SKILL | tamaño de funciones | alta en persistence/ml: puede requerir `per-file-ignores` temporales con fecha |
| 7 | `ASYNC` | bloqueos en `async def` | sólo cuando exista `vaaet-app/api` |
| — | `ANN`, `FBT`, `S`, `ERA` | evaluar caso por caso | `ANN` duplica Pyright; `S` útil en la API |

Cada `per-file-ignores` temporal lleva comentario con el motivo y el issue que lo retira.
