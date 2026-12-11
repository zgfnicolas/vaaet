# Registro de Modelos DVC sobre almacenamiento S3-compatible — VAAET

Estado: **Normativo y vigente** (estandarización S3/R2 gobernada por [ADR-0041](../adr/0041-direct-postgres-ingestion-and-s3-model-registry.md)) · Última actualización: 2026-12-04

El **Registro de modelos** (`vaaet-registry` sobre DVC) versiona cada bundle v3 completo de forma inmutable sin guardar binarios pesados en Git. El único protocolo admitido es **S3-compatible** —con **Cloudflare R2** como remoto principal y **AWS S3 / MinIO local** para portabilidad y pruebas—; Google Drive queda retirado como destino y no forma parte del registro (el código conserva el soporte `gdrive` hasta `T09`, como indica [`docs/index.md`](../index.md)) ([ADR-0041](../adr/0041-direct-postgres-ingestion-and-s3-model-registry.md)).

---

## 1. Reglas inviolables

- **Unidad atómica**: DVC gobierna únicamente `vaaet-ml/artifacts/traffic-state/` (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`).
- **Identidad inmutable**: Git (commit + tag inmutable) y el `model_revision` SHA-256 del manifiesto v3 identifican cada versión. Prohibido seleccionar modelos mediante `latest` o `current.json`.
- **Seguridad del remoto**: `.dvc/config` es neutral y se versiona; `.dvc/config.local` (ignorado por Git) guarda el remoto lógico `vaaet-registry` y su endpoint S3/R2. Las credenciales viajan sólo por variables estándar (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, perfil local o gestor de secretos) con permisos restringidos al prefijo del bucket privado. Nunca se imprimen ni se versionan en Git o notebooks.
- **Inmutabilidad y retención**: el bucket R2/S3 mantiene **Object Versioning** activado y regla de ciclo de vida únicamente para abortar cargas multiparte incompletas (> 7 días). Los tags `model/prod-*` nunca se eliminan y `dvc gc` automático está prohibido.
- **Deserialización segura**: tanto el laboratorio como `vaaet-app` reciben un directorio local y ejecutan `vaaet.artifacts.validate_manifest()` antes de deserializar cualquier binario (`RN-06`).

---

## 2. Convención de etiquetas Git (SemVer + ciclo de vida)

| Etiqueta Git inmutable | Etapa | Uso permitido |
|---|---|---|
| `model/pilot-vX.Y.Z` | `pilot` | Semilla inicial *weak supervision* (`train_seed_bootstrap.ipynb`). Bloqueado para producción. |
| `model/candidate-vX.Y.Z` | `candidate` | Reentrenamiento HITL con `vaaet-training-input-lock-v1` y `holdout_fingerprint`. Apto para evaluación *read-only* y *shadow mode*. |
| `model/prod-vX.Y.Z` | `production` | Única referencia autorizada para `vaaet-app` (`VAAET_MODEL_REVISION`). Sólo se crea tras aprobar todas las compuertas de [model-card.md](model-card.md) y auditoría en `evaluate_models_and_eda.ipynb`. |

*Instantáneas de entrenamiento*: para modelos certificados (`candidate`/`prod`), la **Instantánea inmutable de entrenamiento** en formato Parquet se archiva en el mismo bucket privado R2/S3 bajo un prefijo dedicado (`s3://<bucket>/vaaet-snapshots/<training_input_lock_sha256>/`), preservando reproducibilidad exacta sin reconvertir backups de PostgreSQL ni usar Google Drive.

---

## 3. Instalación y configuración del remoto (S3-compatible)

Desde la raíz del monorepo, instalá el core y únicamente el plugin S3:

```bash
python -m pip install -e "./vaaet-core"
python -m pip install -e "./vaaet-ml[dvc,dvc-s3]"
```

### Cloudflare R2 (remoto principal recomendado)

```bash
vaaet-registry configure r2 \
  --url "s3://<bucket>/vaaet-registry" \
  --endpoint-url "https://<account-id>.r2.cloudflarestorage.com"

vaaet-registry doctor
vaaet-registry doctor --check-remote   # planificado en Fase 0: valida HEAD de sólo lectura
```

### AWS S3 o MinIO local (portabilidad y pruebas en Docker)

```bash
# AWS S3 (usando perfil local sin pasar access keys por CLI)
vaaet-registry configure s3 \
  --url "s3://<bucket>/vaaet-registry" \
  --profile vaaet \
  --region us-east-1

# MinIO local (mismo protocolo S3 sobre Docker en entorno dev)
vaaet-registry configure r2 \
  --url "s3://vaaet-dev/vaaet-registry" \
  --endpoint-url "http://localhost:9000"
```

---

## 4. Ciclo completo: registrar, verificar, inspeccionar, promover y recuperar

### 4.1 Registrar un bundle piloto o candidato

Después de exportar y validar los 4 archivos del bundle v3:

```bash
vaaet-registry verify --path vaaet-ml/artifacts/traffic-state   # planificado en Fase 0
vaaet-registry stage
git add vaaet-ml/artifacts/traffic-state.dvc .gitignore
git commit -m "feat(models): registrá bundle candidate-v3.1.0"
git tag -a model/candidate-v3.1.0 -m "Candidato HITL validado con input lock"
vaaet-registry push
```

`stage` nunca hace commit y `push` rechaza punteros no consolidados en `HEAD`.

### 4.2 Listar, inspeccionar y comparar versiones

```bash
vaaet-registry list
vaaet-registry list --format json
vaaet-registry list --model-version mlp-v3.0
vaaet-registry inspect --revision model/candidate-v3.1.0         # planificado en Fase 0
```

`list` materializa cada revisión en un directorio temporal acotado y expone versión, etapa, elegibilidad, procedencia, `training_input_lock` y `promotion_blockers`. `inspect` muestra la ficha completa (*Model Card* ejecutable con métricas `direct_*`/`final_*`, IC 95 % y `holdout_fingerprint`).

### 4.3 Promoción gobernada a producción (compuerta dura)

Sólo después de superar el tribunal *read-only* en `evaluate_models_and_eda.ipynb` (`RN-08`):

```bash
# Planificado en Fase 0: falla si promotion_blockers != [] o falta evidencia compatible
vaaet-registry promote \
  --from model/candidate-v3.1.0 \
  --to model/prod-v3.1.0 \
  --reason "Supera baseline en holdout v2 (F1-macro=0.91, ECE=0.03, 0 Accident automáticos)"
```

`promote` nunca reescribe ni borra `model/candidate-v3.1.0`: registra el acta inmutable de promoción y crea la etiqueta `model/prod-v3.1.0`.

### 4.4 Recuperar versiones para evaluación o serving

```bash
# Materialización operacional (valida contrato v3 + SHA-256 antes de mover al destino)
vaaet-registry get --revision model/prod-v3.1.0 --out ./bundles/prod-v3.1.0

# Comparación histórica offline explícita (prohibida para serving o HITL)
vaaet-registry get --revision <commit-o-tag> --out ./bundles/historico --historical-evaluation
```

---

## 5. Consumo inmutable en `vaaet-app` y rollback en 1 paso

- El contenedor `vaaet-app/api` (Django) recibe siempre una referencia inmutable mediante variable de entorno:
  ```bash
  VAAET_MODEL_REVISION=model/prod-v3.1.0
  ```
- Al inicializar el despliegue, el servicio de un solo uso `model-init` materializa con `dvc get` el bundle desde Cloudflare R2/S3 en un volumen local de sólo lectura; `api` y `worker` ejecutan `vaaet.artifacts.validate_manifest()` al arrancar y no aceptan tráfico si falla (`RN-06`, [ADR-0044](../adr/0044-internal-layered-modular-architecture.md) §6).
- **Rollback instantáneo**: para revertir a la versión estable anterior basta actualizar `VAAET_MODEL_REVISION=model/prod-v3.0.0` volver a ejecutar `model-init` y reiniciar `api` y `worker`, sin reconstruir imágenes ni alterar datos.

---

## 6. Migración controlada entre buckets S3-compatible

La migración entre buckets (p. ej. R2 ↔ AWS S3) es manual y exige detener publicaciones:

```bash
dvc remote add --local vaaet-migration-target "s3://<bucket-destino>/vaaet-registry"
dvc remote modify --local vaaet-migration-target endpointurl "https://<account-id>.r2.cloudflarestorage.com"
dvc push --all-commits -r vaaet-migration-target
dvc get . vaaet-ml/artifacts/traffic-state --rev model/prod-v3.1.0 --remote vaaet-migration-target --out ./bundles/verification
```

Validá el manifiesto y los checksums SHA-256 del directorio recuperado antes de ejecutar `vaaet-registry configure ... --replace` y eliminar el remoto temporal de `.dvc/config.local`.

Referencias: [contrato del bundle](model-artifact-contract.md), [ADR-0023](../adr/0023-provider-neutral-dvc-registry.md), [ADR-0027](../adr/0027-complete-bundle-identity-and-hitl-integrity.md) y [ADR-0041](../adr/0041-direct-postgres-ingestion-and-s3-model-registry.md).
