# ADR-0041 — Estandarización de ingesta directa desde PostgreSQL y Registro de Modelos profesional sobre almacenamiento S3-compatible

- Estado: aceptada
- Fecha: 2026-12-04
- Decisor: Facundo Nicolás González
- Actualiza: ADR-0019 y ADR-0023
- Complementa: ADR-0027, ADR-0039 y ADR-0040

## Contexto

Durante la etapa VAAET 4.x (sin aplicación web ni almacén analítico estable), el repositorio acumuló dos fuentes importantes de complejidad accidental:

1. **Circuitos paralelos de datos**: además de PostgreSQL, se mantuvieron scripts y módulos para convertir backups `.backup` a CSV, empaquetar ZIPs portables y subir datasets/reportes a Google Drive (`convert-postgres-backup.py`, `export-training-dataset.py`, `database_backup.py`, `postgres_restore.py`, flujo portable de revisión en Drive). Con `postgres-oltp` y `postgres-olap` estandarizados (`ADR-0039`), mantener múltiples formatos intermedios y conversiones de backups duplica código, aumenta la superficie de fallos y contradice *KISS / YAGNI*.
2. **Soporte de Google Drive y carencias operativas en `vaaet-registry`**: `vaaet-registry` todavía admite `dvc-gdrive` (`--service-account-file` y copias manuales a `MyDrive/`), un proveedor con cuotas opacas, OAuth frágil en CI/VS Code y sin versionado industrial de objetos. Además, la CLI actual (`configure`, `doctor`, `stage`, `push`, `list`, `get`) carece de comandos formales de verificación remota, inspección de ficha técnica y promoción gobernada hacia producción.

## Opciones consideradas

1. **PostgreSQL directo como única fuente operativa de entrenamiento (con `training_input_lock` y snapshot Parquet inmutable en S3/R2 sólo para versiones certificadas) + Registro de Modelos estandarizado exclusivamente sobre protocolo S3-compatible (Cloudflare R2 principal, AWS S3 / MinIO para portabilidad y pruebas), retirando por completo Google Drive y profesionalizando `vaaet-registry`** *(elegida)*.
2. Mantener en paralelo backups convertidos a CSV, Google Drive (`dvc-gdrive`) y almacenamiento S3/R2.
3. Desplegar un servidor externo de MLflow Tracking/Registry adicional dentro de Docker Compose (descartada por costo operativo y redundancia frente a DVC + manifiesto v3 + Git tags).

## Decisión

### 1. Ingesta directa desde PostgreSQL (cero conversión de backups ni CSVs manuales)
- Tanto el entrenamiento semilla de única vez (`train_seed_bootstrap.ipynb`) como el reentrenamiento recurrente (`retrain_hitl_classifier.ipynb`) consumen **exclusivamente conexiones directas a PostgreSQL** (`postgres-oltp` / `postgres-olap` en modo lectura `float64`), alimentados por `collect_traffic_telemetry.ipynb` y por la **Bandeja HITL** web.
- La reproducibilidad exacta se preserva mediante `vaaet-training-input-lock-v1` (rango/corte, conteos y SHA-256 canónico del `DataFrame float64`) y, exclusivamente para versiones promovidas o certificadas, el archivado de una **Instantánea inmutable de entrenamiento** en formato **Parquet** dentro del mismo bucket privado S3/R2.
- Se planifica el retiro progresivo (Fase 0 / VAAET 5.0) de `convert-postgres-backup.py`, `export-training-dataset.py`, `database_backup.py`, `postgres_restore.py`, el flujo `PILOT_HITL` portable en Drive y las variables legacy `DB_*` / `VAAET_DATABASE_ADMIN_URL`.

### 2. Registro de Modelos exclusivamente S3-compatible y profesionalización de `vaaet-registry`
- Se elimina todo soporte de Google Drive en DVC y notebooks (`dvc-gdrive`, `RegistryProvider.GDRIVE`, `--service-account-file` de Drive y copias de bundles/reportes a `MyDrive/`).
- El **Registro de modelos** opera exclusivamente sobre el **protocolo estándar S3** mediante `vaaet-ml[dvc,dvc-s3]`:
  - **Cloudflare R2** como remoto principal (bucket privado, *Object Versioning* activo, sin costos de *egress*);
  - **AWS S3** y **MinIO local** (mismo protocolo S3) para portabilidad y pruebas de integración en Docker.
- **Convención inmutable de etiquetas Git (SemVer + etapa)**:
  - `model/pilot-vX.Y.Z` (semilla *weak supervision*, no habilitada para serving productivo);
  - `model/candidate-vX.Y.Z` (reentrenamiento HITL con `training_input_lock` y `holdout_fingerprint`);
  - `model/prod-vX.Y.Z` (única etiqueta autorizada para producción en `vaaet-app`).
- **Extensión profesional de la CLI `vaaet-registry`**:
  - `doctor --check-remote`: valida configuración local y conectividad real de sólo lectura (`HEAD`) contra el prefijo S3/R2;
  - `verify --path <dir> | --revision <tag>`: audita contrato v3, checksums SHA-256 de los 4 archivos, `input_policy` y `promotion_blockers`;
  - `inspect --revision <tag>`: muestra la ficha técnica (*Model Card* ejecutable: métricas `direct_*`/`final_*`, IC 95 %, `holdout_fingerprint`, `cut_id` y bloqueos);
  - `promote --from <candidate-tag> --to model/prod-vX.Y.Z --reason "..."`: exige `promotion_blockers == []` y evidencia de evaluación compatible en `evaluate_models_and_eda`, genera acta inmutable de promoción y etiqueta `model/prod-vX.Y.Z` sin reescribir nunca el candidato anterior.
- **Serving inmutable y rollback en 1 paso en `vaaet-app`**:
  - FastAPI fija siempre `VAAET_MODEL_REVISION=model/prod-vX.Y.Z` (prohibido usar `latest` o `current.json`), materializa en volumen local de sólo lectura y valida `vaaet.artifacts.validate_manifest()` antes de aceptar tráfico (`RN-06`).
  - El rollback consiste en cambiar `VAAET_MODEL_REVISION` al tag `model/prod-vX.Y.(Z-1)` anterior y reiniciar el contenedor.
- **Retención y seguridad**: los tags `model/prod-*` nunca se purgan (`dvc gc` automático prohibido); el bucket aplica únicamente aborto de cargas multiparte incompletas (> 7 días); las credenciales viajan sólo por variables estándar S3 con alcance mínimo al prefijo, nunca en Git, notebooks ni logs.

## Motivos

- Reduce drásticamente la complejidad accidental del paquete `vaaet-ml/data/` y elimina la fragilidad de Google Drive en VS Code, Colab y CI.
- Adopta prácticas industriales de MLOps (almacenamiento de objetos S3 versionado, SemVer por etapa, compuerta dura de promoción, serving inmutable y rollback determinista) sin sumar servidores pesados como MLflow.

## Consecuencias

- (+) Flujo único y uniforme entre `postgres-oltp`/`postgres-olap`, los 5 notebooks y Cloudflare R2/S3.
- (+) Rollback instantáneo y trazable de modelos en `vaaet-app` mediante una única referencia inmutable.
- (−) Requiere configurar acceso de red seguro (TLS `verify-full`) a PostgreSQL y credenciales S3/R2 acotadas para ejecutar entrenamiento o evaluación desde Colab/VS Code; la eliminación efectiva de `dvc-gdrive` y los scripts legacy se ejecuta de forma ordenada en la Fase 0.
