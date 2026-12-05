# Plan — Despliegue de la demo AWS con AWS CLI + SDK

- Fecha: 2026-12-05
- Estado: Activo (ejecutar **un ticket por vez** con revisión humana al cierre de cada uno)
- Referencias normativas: [ADR-0043](../adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md), [ADR-0022](../adr/0022-agpl-public-demo-path.md), [ADR-0042](../adr/0042-detector-execution-profiles-and-reference-variant.md), [runbook AWS](../operations/aws-temporary-demo-runbook.md), [checklist AGPL](../governance/agpl-demo-release-checklist.md), [stack.md](../stack.md)
- Spec de seguimiento: `SPEC-13` (#109) en GitHub Issues, tickets `T49`..`T54` (#110..#115)
- Avance: 0/6 tickets cerrados
- Relación con el [plan maestro](2026-12-04-vaaet-evolution-master-plan.md): implementa la Fase 4 (demo temporal AWS) y se ejecuta al final del roadmap, después de `SPEC-11`.

---

## Regla de ejecución

Cada ticket sigue `1 ticket = plan = rama = implementación = PR y merge en develop`.

- **Costo cero en dinero real**: la cuenta AWS es nueva, en plan Free; no se une a AWS Organizations ni habilita IAM Identity Center.
- **Validación**: los scripts se prueban con clientes boto3 simulados (por ejemplo, `botocore.stub.Stubber`) y la plantilla con `cfn-lint`, sin red ni credenciales en CI. Toda ejecución real contra AWS es manual (`needs-human`) y nunca se reporta como ejecutada en CI.
- **Seguridad**: no se versionan secretos, DSN, credenciales, estados de despliegue con identificadores de cuenta ni evidencia sensible.

---

## Fase 1 — Estructura y chequeo previo (`T49`)

- [ ] `T49` (#110) cerrado y mergeado en `develop`

**Alcance**:
- Componente `infra/aws/` con `requirements.txt` propio (`boto3` fijado), aislado de los paquetes VAAET.
- Comando `preflight` en boto3 que verifica:
  - identidad no root;
  - región `us-east-1`;
  - elegibilidad Free Tier de `m7i-flex.large`;
  - disponibilidad de CloudFormation, Systems Manager y Parameter Store.
- Versiones mínimas de boto3 y botocore compatibles con `aws login`.
- Hook de fronteras extendido: sin importaciones cruzadas entre `infra/aws/` y paquetes VAAET, y sin versionar estados de despliegue ni identificadores de cuenta.
- Tests de estructura del repositorio y `docs/testing.md` actualizados para la carpeta nueva (`cfn-lint`, clientes boto3 simulados).
- Requiere aprobar la dependencia `boto3` y el componente nuevo.

**Criterio de cierre**: pruebas con clientes simulados para cada verificación (casos aprobados y rechazados), sin crear recursos.

## Fase 2 — Plantilla CloudFormation (`T50`)

- [ ] `T50` (#111) cerrado y mergeado en `develop`

**Alcance**: plantilla con:
- VPC por defecto y *security group* sólo con 443, y 80 para ACME y redirección, con salida HTTPS;
- `m7i-flex.large` con Amazon Linux 2023, IMDSv2 obligatorio con límite de saltos 1 y volumen gp3 de 30 GB cifrado;
- rol mínimo (Session Manager y lectura de parámetros con prefijo propio);
- Elastic IP;
- tags de proyecto y vencimiento;
- `user-data` sin secretos que instala Docker, lee parámetros, descarga imágenes por digest y levanta Compose con el perfil `demo`, un volumen persistente para Caddy, PostgreSQL sin publicar en el host y `VAAET_MODEL_REVISION` fijada.

**Criterio de cierre**:
- `cfn-lint` sin errores;
- pruebas que verifican la ausencia del puerto 22, IMDSv2 con límite de saltos 1, volumen cifrado, permisos acotados del rol, ausencia de secretos en `user-data` y tags en todos los recursos etiquetables.

## Fase 3 — Scripts operativos (`T51`)

- [ ] `T51` (#112) cerrado y mergeado en `develop`

**Alcance**: comandos `deploy` (con gate de tag público y verificador AGPL de `T40`), `start`, `stop`, `status` (URL sslip.io, estado y horas encendida), `shell` (Session Manager) y `teardown`, con AWS CLI y boto3 autenticados mediante `aws login`.

**Criterio de cierre**: pruebas con clientes simulados de cada comando, incluidos errores de credenciales vencidas y stack inexistente.

## Fase 4 — Verificación de cierre (`T52`)

- [ ] `T52` (#113) cerrado y mergeado en `develop`

**Alcance**:
- Comando `verify-teardown`, que combina la API de *Resource Groups Tagging* con consultas explícitas por tipo (stack, instancias, volúmenes, Elastic IP, parámetros y grupos de logs) y controla instancias en las demás regiones habilitadas.
- Plantilla de evidencia no sensible del runbook.

**Criterio de cierre**: pruebas con clientes simulados que detectan un recurso remanente y que aprueban un cierre limpio.

## Fase 5 — Publicación de imágenes (`T53`)

- [ ] `T53` (#114) cerrado y mergeado en `develop`

**Alcance**:
- Workflow de GitHub Actions que construye y publica las imágenes en GitHub Container Registry público al crear el tag de demo.
- Etiquetas OCI de fuente y licencia; las imágenes no contienen pesos YOLO.
- Registro de los digests que consume la plantilla.

**Criterio de cierre**: workflow validado sin publicar en ejecuciones de PR. Publicación real sólo al crear el tag.

## Fase 6 — Ensayo real de punta a punta (`T54`)

- [ ] `T54` (#115) cerrado (sin merge: es un ensayo manual)

**Alcance**: con la API HTTP versionada aprobada y el checklist AGPL completo: `preflight` → `deploy` → ensayo (certificado, `VAAET_MODEL_REVISION` validada, RAM y tiempo) → presentaciones → `teardown` → `verify-teardown` → evidencia sin identificador de cuenta → revocación del usuario IAM → cierre manual de la cuenta (`needs-human`).

**Criterio de cierre**: evidencia no sensible del runbook completa y checklist AGPL sin filas pendientes.

---

## Ajustes a tickets existentes

| Ticket | Ajuste |
|---|---|
| `T40` (`SPEC-11`) | Los scripts de encendido, apagado y destrucción del lado AWS se implementan en `SPEC-13`. `T40` conserva el perfil `demo` de Compose, el verificador AGPL y la limpieza a nivel contenedores. |
