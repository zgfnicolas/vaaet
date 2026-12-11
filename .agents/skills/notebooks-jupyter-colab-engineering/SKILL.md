---
name: notebooks-jupyter-colab-engineering
description: Crear, revisar y migrar los notebooks del laboratorio vaaet-ml (Google Colab Web y VS Code con la extensión Google.colab) — notebook como orquestador delgado sobre vaaet_ml (vaaet_ml.workflows llega con SPEC-02; hoy no existe), una celda de preparación del entorno y una de configuración, reglas que hace cumplir scripts/audit_notebooks.py (sin sys.path, sin %pip, instalación única, límites de líneas por celda, imports por vaaet.* o vaaet_ml.*), secretos por Colab Secrets o variables de entorno, Drive y DVC sin autenticar desde el notebook, outputs limpios, GPU no garantizada, y la transición de SPEC-02 a cinco notebooks 01_..05_ con celda parameters, RunConfig inmutable, manifest.json y logs JSON atómicos, checkpoints reanudables y ejecución smoke con papermill/nbmake. Usala siempre que se edite o cree un .ipynb, se toque runtime, notebook_io, workflow_state o la guía de Colab, aunque no se diga "notebook".
---

# Notebooks Jupyter y Colab en VAAET

Guía operativa para agentes, derivada de SKL-NB-001 v1.0 y adaptada al repo. Fuentes canónicas (ante conflicto, mandan ellas): [`vaaet-ml/AGENTS.md`](../../../vaaet-ml/AGENTS.md), ADR-0044 §4, ADR-0041, [`docs/operations/colab-guide.md`](../../../docs/operations/colab-guide.md), [`docs/operations/notebook-configuration.md`](../../../docs/operations/notebook-configuration.md), [`vaaet-ml/scripts/audit_notebooks.py`](../../../vaaet-ml/scripts/audit_notebooks.py) y el issue `SPEC-02`.

Delegaciones: qué entrena y cómo se evalúa en `ml-lifecycle-tabular-mlp-python`; etapas de los workflows en `pipes-and-filters-data-engineering-python-ts`; capas y `lint-imports` en `layered-architecture-python-ts`; estilo Python en `python-engineering`; EDA y minería en `analytics-engineering-bi-python-ts`.

Prioridades: reproducibilidad → correctitud → seguridad → claridad pedagógica → eficiencia.

## 0. Estado actual y objetivo

| | Hoy | Objetivo (`SPEC-02`, ADR-0044 §4) |
|---|---|---|
| Notebooks | 4 en subcarpetas: `data-collection` (10 celdas), `evaluation` (12), `inference` (22), `training` (44) | 5 planos y numerados en `vaaet-ml/notebooks/`: `01_collect_traffic_telemetry`, `02_train_seed_bootstrap`, `03_retrain_hitl_classifier`, `04_analyze_traffic_video`, `05_evaluate_models_and_eda` |
| Lógica | parte del entrenamiento sigue en celdas (deuda de `T06`/`T07` y `T63`) | todo en `vaaet_ml.workflows.<nombre>`, etapas `dataclass frozen → dataclass frozen` |
| Tamaño | auditor: aviso a partir de 50 líneas por celda, error a partir de 500 | ≤ 20 celdas por notebook, celdas de pocas líneas con Markdown didáctico antes y después |
| Configuración | una celda `# Configuración del workflow` | celda con tag `parameters` + `RunConfig` inmutable |
| Corrida | manifiestos de etapa (`vaaet_ml.workflow_state`) y evidencia de runtime | además `manifest.json` y `logs.jsonl` atómicos por corrida |
| CI | `ruff check notebooks --select F821` y `audit_notebooks.py` | además smoke en kernel limpio con `papermill`/`nbmake` sobre fixtures chicos en CPU, y `nbstripout` |
| Datos | PostgreSQL directo, Drive para artefactos opcionales | PostgreSQL directo y S3/R2; se retira el flujo HITL portable por Drive (ADR-0041) |

Hasta que `SPEC-02` cree los cinco, rigen los cuatro actuales: no agregues un quinto notebook ni muevas los existentes fuera de ese issue. `papermill`, `nbmake` y `nbstripout` todavía no son dependencias: se agregan en `SPEC-02`, con la aprobación de dependencias que exige `AGENTS.md`.

## 1. Reglas duras

1. **Orquestador delgado**: el notebook configura, invoca `vaaet.*`, `vaaet_persistence.*` o `vaaet_ml.*` y muestra resultados. No define funciones ni clases de más de unas pocas líneas; lógica nueva va al paquete con tests (`vaaet-ml/AGENTS.md`).
2. **Una celda de preparación del entorno** (marcador `# Preparación del entorno`), que es la única que instala el proyecto, y **una celda de configuración** (`# Configuración del workflow`). Los nombres de configuración no se reasignan fuera de su celda (lo verifica el auditor).
3. **Prohibido** (el auditor falla): `sys.path`, `%pip` o `!pip`, instalar desde `requirements*.txt`, importar `src.*`, JSON o sintaxis inválidos.
4. **Restart & Run All** produce el mismo resultado sin intervención; el orden manual de ejecución no puede cambiar resultados.
5. **Secretos** sólo por Colab Secrets o variables de entorno (`VAAET_*`, `docs/operations/colab-guide.md`); nunca en celdas, outputs, logs ni f-strings mostrados. Rol de base por workflow, nunca credenciales administrativas.
6. **Sin DDL ni Alembic** desde notebooks (`RN-12`); sin configurar ni autenticar DVC (`.dvc/config.local` vive fuera); sin descargar o versionar pesos YOLO en Git.
7. **Outputs limpios** en Git: hoy los cuatro notebooks tienen cero outputs y así se mantienen.
8. **Evaluación read-only**: el notebook de evaluación no crea `pipeline_run` ni persiste (`RN-08`).
9. **Compatibilidad Colab**: Python 3.10–3.13 (3.12–3.13 desde `T62`, ADR-0050); no reemplazar Python ni paquetes preinstalados con `apt` o `pip`; nada que rompa Colab Free.

## 2. Estructura de un notebook

| Bloque | Contenido |
|---|---|
| Encabezado (Markdown) | propósito, decisión que apoya, entradas, salidas, hardware esperado, tiempo aproximado, rol de base que usa |
| Preparación del entorno | detecta Colab o local, monta Drive si corresponde, instala el proyecto desde el commit o tag declarado (orden: `vaaet-core`, `vaaet-persistence`, `vaaet-ml`), llama a `vaaet_ml.runtime.bootstrap_notebook_runtime` y muestra el diagnóstico (versiones, GPU, commit) |
| Configuración | todos los parámetros en una celda; valores por defecto seguros (por ejemplo, `COPY_BUNDLE_TO_DRIVE=False`); con `SPEC-02`, tag `parameters` y `RunConfig` congelado |
| Etapas | una etapa por celda: Markdown que explica qué hace y cómo leer el resultado, una llamada al workflow, una verificación visible (filas, soporte por clase, un gráfico con título y unidades) |
| Cierre | resumen de la corrida, manifiesto escrito tanto en éxito como en fallo, liberación de objetos grandes |

Markdown en español rioplatense formal y coloquial para explicar; identificadores en inglés.

## 3. Reproducibilidad

- Instalación desde un commit o tag fijo del repo; el diagnóstico registra commit, versiones (TensorFlow, Ultralytics, NumPy), GPU y memoria (`RuntimeDiagnostics`).
- Semillas declaradas en la configuración; generadores explícitos (`np.random.default_rng(seed)`, `random_state`) pasados a las funciones.
- Entrenamiento: input lock antes del cómputo costoso; mismo lock = misma selección de datos (`docs/ml/model-card.md`).
- Escrituras atómicas (`tmp` → `replace`) para manifiestos, checkpoints e informes.
- `%autoreload` sólo en desarrollo local; nunca en una corrida que se reporta.
- `PYTHONHASHSEED` no se fija desde una celda; no depender del orden de `set` o `dict` de strings.
- Logging: `logging.basicConfig(..., force=True)` para no duplicar handlers al reejecutar; JSON a archivo de la corrida (`SPEC-02`); `tqdm.auto` para progreso, no `print` en bucles.

## 4. Colab y VS Code

| Riesgo | Práctica en VAAET |
|---|---|
| GPU no garantizada | `bootstrap_notebook_runtime` informa GPU y framework; la configuración declara si se exige GPU y falla con mensaje claro o degrada a CPU explícitamente |
| Runtime efímero | checkpoints y artefactos en almacenamiento persistente configurado (Drive hoy; S3/R2 con `SPEC-02`), con escritura atómica y reanudación |
| Drive lento con muchos archivos | copiar un archivo comprimido al disco local del runtime y trabajar ahí; escribir a Drive sólo resultados |
| Python 3.13 incompatible | seleccionar la versión de runtime alternativa que indica `colab-guide.md`; nunca reemplazar Python dentro del notebook |
| VS Code con `Google.colab` | mismo notebook sin modificar celdas (`SPEC-02`); credenciales por variables de entorno o `.env` fuera de Git |
| Compartir | sin outputs, o con outputs revisados; alcance mínimo de compartición |

Video: entradas MP4 validadas por `vaaet_ml.notebook_io.resolve_video_input`; videos y calibraciones privadas nunca en Git (`AGENTS.md`).

## 5. Datos, memoria y GPU

- Lectura desde PostgreSQL con `DataFrame float64` y columnas explícitas; sin `SELECT *` (lo verifica `test_repository_structure.py`).
- Memoria: medir antes de optimizar (`RuntimeDiagnostics`, `df.memory_usage(deep=True)`); liberar con `del` y `gc.collect()`; no dejar un DataFrame grande como último valor de una celda (queda referenciado en `Out`).
- Keras: `tf.config.list_physical_devices("GPU")` para verificar; no asumir precisión mixta ni un modelo de GPU concreto. YOLO usa PyTorch vía Ultralytics: el perfil del detector lo fija ADR-0042, no el notebook.
- Polars, DuckDB, `pandera` o Parquet como formato intermedio dentro del notebook no están aprobados (los snapshots Parquet de ADR-0041 son otra cosa y viven en R2/S3); usarlos es dependencia nueva.

## 6. Concurrencia

- Nada de `asyncio.run` en el kernel (`SPEC-02`); si hace falta async, `await` directo con concurrencia acotada.
- `RN-03`: el pipeline de visión es síncrono; no paralelizar análisis de video desde el notebook con threads o procesos.
- Comandos de shell sólo con `subprocess.run([...])` en listas, nunca `!comando {variable}` con valores no confiables.

## 7. Validación y errores

- Contratos de entrada y salida antes de entrenar o exportar: 19 `FEATURE_COLS` (`RN-04`), tipos `float64`, dominios de estados.
- Fallo rápido con un error de dominio redactado, sin volcar filas ni credenciales en el traceback.
- `except Exception: pass` prohibido; si una etapa falla, el manifiesto se escribe con estado de fallo.

## 8. Pruebas y CI

```bash
# Desde vaaet-ml/ (vigente)
ruff check notebooks --select F821
python scripts/audit_notebooks.py notebooks
pytest tests -v --tb=short -m "not postgres"
```

- La lógica se prueba en `vaaet-ml/tests` (unitarias, contrato, repositorio); el notebook se prueba ejecutándolo.
- Con `SPEC-02`: smoke en kernel limpio con parámetros mínimos (`epochs=1`, fixture chico, CPU), verificando ausencia de errores, `manifest.json` y `logs.jsonl` creados y cero outputs en Git.
- Si cambian las reglas del notebook, se actualizan juntos el auditor, sus tests y este documento.
- GPU, Drive, PostgreSQL remoto, descarga de YOLO y DVC remoto se validan manualmente en Colab y se reportan como pendientes si no se ejecutaron.

## 9. Antipatrones

Estructura: lógica nueva en celdas · varias celdas de configuración · reasignar un parámetro en otra celda · notebook nuevo fuera de `SPEC-02`.

Reproducibilidad: resultados que dependen del orden manual · instalar desde `main` o sin commit declarado · `%autoreload` en una corrida reportada · outputs commiteados como evidencia.

Colab: entrenamientos largos sin checkpoint · checkpoints escritos sin atomicidad · miles de archivos chicos leídos desde Drive · asumir GPU.

Seguridad: secretos en celdas u outputs · credenciales administrativas en el notebook · DDL desde el notebook · `!comandos` con variables.

## 10. Definition of Done

- `ruff --select F821` y `audit_notebooks.py` sin errores; cero outputs.
- Una celda de entorno, una de configuración; lógica nueva en el paquete con tests.
- Restart & Run All verificado (a mano hasta que exista el smoke de `SPEC-02`, y declarado así).
- Secretos sólo por Colab Secrets o variables de entorno; rol de base mínimo del workflow.
- Documentos de `docs/operations/` actualizados si cambió la configuración o el orden de uso.
