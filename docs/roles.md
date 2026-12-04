# Roles y permisos — VAAET

Estado: **Normativo y vigente** · Última actualización: 2026-12-04

Este documento define quién opera cada flujo del laboratorio actual (`vaaet-ml`), los perfiles técnicos de PostgreSQL (`vaaet-persistence`) y la matriz RBAC granular de 6 roles aprobada para la futura aplicación web (`vaaet-app`, [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md)).

---

## 1. Roles humanos del laboratorio actual (`vaaet-ml`)

| Rol | Quién es | Entorno de operación |
|---|---|---|
| **Operador / analista de video** | Persona que procesa clips MP4 autorizados y revisa salidas | Notebooks de recolección e inferencia (Colab Web / VS Code) |
| **Investigador ML** | Persona que prepara datasets, entrena modelos, evalúa deriva y compara bundles | Notebooks de entrenamiento y evaluación; CLI local `vaaet-registry` |
| **Revisor HITL** | Persona designada para auditar predicciones y confirmar incidentes | Interfaz de revisión en notebook de inferencia o paquetes HITL |
| **Administrador PostgreSQL** | Responsable de infraestructura, schema y provisión de credenciales | CLI local o CI con identidad administrativa fuera de Colab |

---

## 2. Perfiles RBAC granulares aprobados para `vaaet-app` (6 roles)

Definidos en [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md) y [application-architecture.md](application-architecture.md):

| Rol web | Responsabilidad | Alcance principal |
|---|---|---|
| `super_admin` | Gobierno global de la plataforma | Gestión de cuentas y roles, Gestor de Fuentes de Video (`VideoSourcePort`), políticas de retención/seguridad, rollback OLAP y apagado seguro de demo |
| `admin` | Administración operativa diaria | Reglas globales de alertas, activación de bundles v3 validados *manifest-first* y supervisión operativa |
| `operator` | Monitoreo de tránsito en vivo | Visualización del **Stream de monitoreo**, alternancia de **Superposición visual (HUD)** en `<canvas>` y alertas operativas |
| `hitl_reviewer` | Validación humana sin sesgo | Todo lo de `operator` + **Bandeja HITL** (**Triage prioritario** y **Muestreo ciego**), persistiendo **Etiquetas validadas** y **Accidente confirmado** |
| `data_engineer` | Ingeniería de datos, Medallón y BI | Salud de pipelines (`ops.pipeline_run`, frescura, **Cuarentena de datos**, conciliación, rollback), cubos ROLAP y minería descriptiva/diagnóstica del tránsito |
| `ml_engineer` | Rendimiento, deriva y ciclo ML | Métricas de desempeño y calibración del clasificador (F1, ECE, Kappa), **Deriva de covariables** (PSI/KS), comparación histórica y registro de **Corte de reentrenamiento** |

---

## 3. Perfiles PostgreSQL de mínimo privilegio

Definidos en `vaaet-persistence` ([ADR-0015](adr/0015-postgresql-namespaces-security-and-hitl.md), [ADR-0024](adr/0024-provider-neutral-postgresql-and-schema-as-code.md), [ADR-0028](adr/0028-shared-postgresql-persistence-layer.md), [ADR-0039](adr/0039-isolated-postgres-olap-medallion-atomic-publication.md)):

| Perfil / Role DB | Base / Workflow | Permisos efectivos |
|---|---|---|
| `vaaet_collection_role` | `postgres-oltp` (recolección) | `SELECT`/`INSERT` en `vaaet_raw.traffic_data`; funciones controladas en `vaaet_ops` |
| `vaaet_inference_role` | `postgres-oltp` (inferencia / Worker) | `SELECT`/`INSERT` en `vaaet_ml.telemetry_features` y `vaaet_ml.traffic_predictions`; funciones controladas en `vaaet_ops` (sin `UPDATE`/`DELETE`) |
| `vaaet_training_role` | `postgres-oltp` / `postgres-olap` (entrenamiento y evaluación) | `SELECT` en `vaaet_raw`, `vaaet_ml`, `vaaet_feedback.effective_human_labels`, vistas `gold.*` y lectura de auditoría en `vaaet_ops` |
| `vaaet_reviewer_role` | `postgres-oltp` (revisión HITL web/notebook) | `SELECT` en `vaaet_feedback.review_queue` y conflictos; `INSERT` *append-only* en `vaaet_feedback.human_validations`; funciones de auditoría/recibo |
| `vaaet_olap_reader_role` *(planificado, Fase 1)* | `postgres-olap` (FastAPI capa semántica) | `SELECT` exclusivamente sobre vistas publicadas `gold.*` y lectura de estado en `ops.publication` (`BEGIN READ ONLY`) |
| `vaaet_olap_runner_role` *(planificado, Fase 1)* | `postgres-olap` (runner Medallón) | Extracción `READ ONLY` sobre `postgres-oltp` + escritura controlada sobre `bronze`, `silver`, `quarantine`, esquemas `gold_v*` y `ops.*` |
| Identidad administrativa (`alembic`) | `postgres-oltp` y `postgres-olap` | Única autorizada para `alembic upgrade head` y `provision-roles.sql` (nunca en notebooks ni en FastAPI) |

---

## 4. Matriz de permisos consolidada

| Acción | `operator` | `hitl_reviewer` | `data_engineer` | `ml_engineer` | `admin` | `super_admin` | Admin DB |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Ver monitoreo, alternar HUD y ver alertas | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Operar Bandeja HITL y confirmar `Accident` (`3`) | | ✓ | | | | | |
| Consultar cubos ROLAP, cuarentena y minería vial | | | ✓ | ✓ | | ✓ | |
| Disparar corrida Medallón / rollback `gold` | | | ✓ | | | ✓ | |
| Auditar rendimiento/deriva ML y registrar **Corte de reentrenamiento** | | | | ✓ | | ✓ | |
| Entrenar/evaluar en laboratorio y promover bundle DVC | | | | ✓ | | | |
| Configurar alertas globales y activar bundle validado | | | | | ✓ | ✓ | |
| Gestionar usuarios/roles, fuentes de video y apagado demo | | | | | | ✓ | |
| Ejecutar migraciones DDL Alembic y provisionar roles DB | | | | | | | ✓ |

---

## 5. Reglas inviolables

- **Separación DDL**: ni notebooks ni FastAPI ejecutan `CREATE TABLE`/`ALTER TABLE` de esquema productivo ni cargan credenciales administrativas (`VAAET_ADMIN_DB_*`, `RN-12`).
- **Confirmación de `Accident`**: ningún usuario ni rol automático puede publicar estado `3` sin validación humana explícita en `human_validations` con `notes` no vacía e `incident_context_reviewed = TRUE` (`RN-05`).
- **Separación de evaluación**: el notebook de evaluación es estrictamente *read-only* (`RN-08`).
- **Identidad de revisión**: `reviewer_id` registra un pseudónimo operativo no vacío (`VAAET_REVIEWER_ID`), nunca DNI, email ni nombre legal real.
- **Aislamiento del navegador**: el frontend Next.js nunca accede directamente a `postgres-oltp`, `postgres-olap`, DVC, Cloudflare R2, Drive ni módulos Python.
