# AGENTS.md — VAAET Core

Leé primero el [`AGENTS.md`](../AGENTS.md) raíz, las
[reglas de negocio](../docs/business-rules.md) y [ADR-0021](../docs/adr/0021-portable-core-and-ml-laboratory-boundary.md) y
[ADR-0044](../docs/adr/0044-internal-layered-modular-architecture.md) (capas internas).

## Alcance

`vaaet-core` es la distribución portable `vaaet-core==0.2.2`, con import
`vaaet`. Contiene percepción, telemetría, 19 features, política de estados y
bundle/inferencia manifest-first. No puede importar `vaaet_ml`, PostgreSQL,
DVC, Google Drive ni APIs de notebook; tampoco administra colas, workers,
persistencia ni rutas remotas.

## Contratos

- APIs públicas: `vaaet.vision.analysis.analyze_video()` (`vaaet.vision` no
  reexporta nada para no cargar OpenCV al importarse), `VideoAnalysisResult`,
  `vaaet.inference.types.TrafficStatePrediction` (reexportado desde
  `vaaet.vision.pipeline` y `vaaet.vision.analysis` por compatibilidad),
  `vaaet.inference.{load_traffic_bundle, TrafficStateEngine, LoadedTrafficBundle, BundleLoadPurpose}`
  y `vaaet.artifacts.validate_manifest()`.
- Capas (ADR-0044 §2): dominio puro (`settings`, `contracts`, `artifact_contract`, `features/*`,
  `inference/policy`, `vision/{tracking,speed,telemetry,view_plan}`, …) sin I/O;
  infraestructura (`vision/{video,detector,optical_flow,hud}`,
  `inference/bundle`, `artifacts`); pipelines (`vision/pipeline`,
  `vision/analysis`, `inference/engine`). El dominio no importa infraestructura
  y `vaaet.inference` no importa `vaaet.vision`. El contrato del bundle vive en
  `artifact_contract`, del que dependen `artifacts` y `artifact_validation`.
  Los contratos se verifican con `lint-imports` (`.importlinter`).
- El bundle v3 se valida antes de deserializar; conserva 19 features, tres
  salidas aprendidas y cuatro estados públicos. `Accident` nunca es automático.
- Visión procesa clips finitos con Pipe-and-Filter síncrono, ordenado y una
  única sesión mutable por video. No agregar `Queue`, threads, procesos ni
  Producer--Consumer sin medición comparable en Colab y aprobación explícita.
- `VideoViewPlan` es opt-in para segmentos offline ya calibrados. No leer planes
  desde rutas remotas, inferir perfiles, transferir IDs entre vistas ni emitir
  telemetría de un minuto que cruza una transición.
- `continuity_id` reinicia features, estados e incidentes por cambio de vista o
  hueco superior a 90 segundos. `model_revision` identifica el bundle exacto;
  `model_version` sigue siendo una etiqueta semántica.
- Detector (decisión aceptada, implementación pendiente en `SPEC-12`): la
  variante de referencia y los perfiles de ejecución de `RN-15` todavía no
  existen en el código, que conserva la selección por duración. Al implementar
  `SPEC-12`, un perfil sólo cambia backend, precisión y dispositivo; no cambiar
  variante, umbrales, `imgsz` ni clases por perfil, y no adoptar
  optimizaciones sin control de equivalencia
  ([ADR-0042](../docs/adr/0042-detector-execution-profiles-and-reference-variant.md)).

## Comentarios y docstrings

Usá identificadores y código en inglés, y comentarios y docstrings propios en
español rioplatense formal. Documentá APIs públicas, invariantes del pipeline y
algoritmos no evidentes; evitá explicar helpers triviales o repetir el código.
Los contratos se redactan en forma declarativa y las instrucciones, con voseo
formal.

## Calidad

Desde `vaaet-core/`, instalar los extras estrictamente necesarios y ejecutar
(comandos `pip` vigentes hasta `T55`; luego `uv sync --locked` y `uv run …`,
ADR-0044 §10):

```bash
python -m pip install -e ".[vision,inference,dev]"
ruff check src tests
lint-imports
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short
python -m compileall -q src tests
git diff --check
```

Los cambios de contratos, features, estados, bundle o límites de componentes
requieren aprobación y el ADR aplicable. No incorporar secretos, pesos, videos
ni artefactos binarios al repositorio.
