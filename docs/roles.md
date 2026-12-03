# Roles y permisos — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-03

Este documento define quién puede operar cada flujo del laboratorio VAAET y qué
permisos tienen los perfiles técnicos de PostgreSQL.

## 1. Roles humanos del laboratorio

| Rol | Quién es | Entorno de operación |
|---|---|---|
| **Operador / analista de video** | Persona que procesa clips MP4 autorizados y revisa salidas | Notebooks de recolección e inferencia en Google Colab |
| **Investigador ML** | Persona que prepara datasets, entrena modelos, evalúa drift y compara bundles | Notebooks de entrenamiento y evaluación; CLI local DVC |
| **Revisor HITL** | Persona designada para auditar predicciones y confirmar incidentes | Interfaz de revisión en notebook de inferencia o paquetes HITL |
| **Administrador PostgreSQL** | Responsable de infraestructura, schema y provisión de credenciales | CLI local o CI con identidad administrativa fuera de Colab |

## 2. Perfiles PostgreSQL de mínimo privilegio

Definidos en `vaaet-persistence` ([ADR-0015](adr/0015-postgresql-namespaces-security-and-hitl.md), [ADR-0024](adr/0024-provider-neutral-postgresql-and-schema-as-code.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md)):

| Perfil / Role DB | Quién lo usa | Permisos efectivos |
|---|---|---|
| `vaaet_collection_role` | Workflow de recolección | `SELECT`/`INSERT` en `vaaet_raw.traffic_data`; funciones controladas en `vaaet_ops` |
| `vaaet_inference_role` | Workflow de inferencia | `SELECT`/`INSERT` en `vaaet_ml.telemetry_features` y `vaaet_ml.traffic_predictions`; funciones controladas en `vaaet_ops` (sin `UPDATE`/`DELETE`) |
| `vaaet_training_role` | Workflows de entrenamiento y evaluación | `SELECT` en `vaaet_raw`, `vaaet_ml`, `vaaet_feedback.effective_human_labels` y vistas compatibles; lectura de auditoría en `vaaet_ops` |
| `vaaet_reviewer_role` | Revisión HITL | `SELECT` en `vaaet_feedback.review_queue` y conflictos; `INSERT` *append-only* en `vaaet_feedback.human_validations`; funciones de auditoría/recibo |
| Identidad administrativa (`alembic`) | Administrador PostgreSQL | Única autorizada para `alembic upgrade head` y `provision-roles.sql` (nunca en notebooks) |

## 3. Matriz de permisos

| Acción | Operador | Investigador ML | Revisor HITL | Admin DB |
|---|:-:|:-:|:-:|:-:|
| Ejecutar recolección de video (`collect_traffic_telemetry`) | ✓ | ✓ | | |
| Ejecutar inferencia sobre video (`analyze_traffic_video`) | ✓ | ✓ | | |
| Cargar `VideoViewPlan` privado local | ✓ | ✓ | | |
| Entrenar modelos semilla o HITL (`train_traffic_state_classifier`) | | ✓ | | |
| Auditar Champion vs. Challenger (`evaluate_models_and_eda`) | | ✓ | | |
| Promover bundle en registro DVC (`vaaet-registry`) | | ✓ | | |
| Confirmar o corregir estado de tráfico (`human_validations`) | | | ✓ | |
| Confirmar estado público `Accident` (`3`) | | | ✓ | |
| Ejecutar migraciones DDL Alembic y crear usuarios DB | | | | ✓ |

## 4. Reglas especiales

- **Separación DDL / notebooks**: los notebooks nunca ejecutan `CREATE TABLE`, `ALTER TABLE` ni cargan credenciales administrativas (`VAAET_ADMIN_DB_*`).
- **Confirmación de `Accident`**: ningún usuario ni rol automático puede publicar estado `3` sin validación humana explícita en `human_validations` con `notes` no vacía e `incident_context_reviewed = TRUE` (`RN-05`).
- **Separación de evaluación**: el notebook de evaluación es estrictamente *read-only*; no escribe en PostgreSQL, no crea `pipeline_run` y no promueve bundles automáticamente (`RN-08`).
- **Identidad de revisión**: `reviewer_id` registra un pseudónimo operativo no vacío (`VAAET_REVIEWER_ID`), nunca credenciales ni datos personales innecesarios.
- **Futura aplicación (`vaaet-app/`)**: cuando exista una API/Web App aprobada, el navegador nunca accederá directamente a PostgreSQL, DVC, Drive ni módulos Python; el backend deberá autenticarse con una identidad propia en `vaaet-persistence` y validar el contrato HTTP.
