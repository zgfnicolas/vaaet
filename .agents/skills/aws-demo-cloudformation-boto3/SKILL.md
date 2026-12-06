---
name: aws-demo-cloudformation-boto3
description: Implementar, revisar y operar la infraestructura AWS de la demo VAAET según ADR-0043 y SPEC-13 (tickets T49–T54) — componente aislado infra/aws/, plantilla CloudFormation única endurecida (security group 443/80, m7i-flex.large, IMDSv2 hop 1, gp3 cifrado, rol mínimo SSM, Elastic IP, tags, user-data sin secretos), scripts boto3 (preflight, deploy, start/stop, status, shell, teardown, verify-teardown) con clientes configurados, errores tipados, paginadores y waiters, autenticación con aws login sin access keys, secretos en SSM Parameter Store, cuenta en plan Free sin cargos, pruebas sin red con botocore Stubber y cfn-lint, y evidencia sin identificador de cuenta. Usala siempre que se trabaje en infra/aws/, la plantilla, el runbook AWS, la publicación de imágenes para la demo, credenciales o costos de AWS, o cuando alguien proponga CDK, Terraform, Budgets, Organizations u otra pieza AWS, aunque no se nombre ADR-0043.
---

# Infraestructura AWS de la demo — CloudFormation + boto3

Fuente normativa: [ADR-0043](../../../docs/adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md), [plan de despliegue](../../../docs/plans/2026-12-05-aws-demo-deployment-plan.md), [runbook](../../../docs/operations/aws-temporary-demo-runbook.md), `SPEC-13` (#109) y tickets `T49`..`T54` (#110..#115). Leelos antes de implementar; esta skill los traduce a prácticas de código, no los reemplaza. La tabla de §0 es un resumen para orientarse: ante cualquier diferencia, manda el ADR.

Prioridades: costo cero real → seguridad → reproducibilidad (todo en la plantilla y los scripts) → destrucción completa verificable → simplicidad.

## 0. Lo que está decidido (no se rediscute sin ADR nuevo)

| Decisión | Consecuencia práctica |
|---|---|
| Cuenta **nueva en plan Free**, `us-east-1` | sin cargos; se cierra sola al agotar créditos o a los 6 meses |
| **Sin** AWS Organizations ni IAM Identity Center | ambos convierten la cuenta en plan Paid |
| **Sin** Budgets, EventBridge Scheduler ni Cost Explorer API | el saldo se revisa a mano en la consola; cada consulta a Cost Explorer consume créditos |
| **CloudFormation** nativo (una plantilla, un stack) + **AWS CLI** para deploy/delete | ADR-0043 eligió CloudFormation y descartó Terraform (excluido por SPEC-11). **CDK no fue evaluado en el ADR**: adoptarlo sería un cambio de decisión que exige ADR nuevo. Recomendación de esta skill: no adoptarlo para la demo (sumaría Node, `cdk bootstrap` y un stack extra que también hay que destruir) |
| **boto3** sólo para lo que la plantilla no expresa | preflight, status, operación, barrido de cierre y evidencia |
| `aws login` (AWS CLI ≥ 2.32) con usuario IAM + MFA | **cero access keys** en disco, código, CI o `.env` |
| Acceso admin sólo por **Session Manager** | sin puerto 22, llaves SSH ni bastión |
| Secretos en **SSM Parameter Store `SecureString`** estándar bajo un prefijo propio | Secrets Manager no hace falta (cuesta y no aporta rotación necesaria en 7 días) |
| HTTPS con **sslip.io + Caddy** (ZeroSSL de respaldo) | certificado emitido en el ensayo y persistido en volumen |
| Imágenes en **GHCR público** por **digest** | sin ECR; sin pesos YOLO dentro |
| Encendido **manual** por presentación | `start`/`stop`; fuera del ensayo la instancia queda apagada |

Si alguien propone CDK, Lambda, ECS/Fargate, ALB, NAT, RDS, multi-AZ o Budgets: respondé citando esta tabla y `pragmatic-engineering-complexity-control`. Las condiciones bajo las cuales se reconsideraría están en §9.

## 1. Frontera del componente `infra/aws/`

- Se crea en `T49`, que **requiere aprobación explícita** del componente y de la dependencia `boto3`. No lo crees antes ni "de paso".
- `requirements.txt` propio con `boto3`/`botocore` fijados (versiones mínimas compatibles con el proveedor de credenciales de `aws login`; verificá la vigente al implementar). Dependencias de test (`pytest`, `cfn-lint`) separadas.
- **Nunca** importa `vaaet`, `vaaet_persistence`, `vaaet_ml` ni es importado por ellos. El hook de fronteras se extiende en T49 para hacerlo cumplir y para bloquear el versionado de estados de despliegue o identificadores de cuenta.
- Nada de `cdk.context.json`, `samconfig`, salidas de `describe-*` con ARNs o IDs de cuenta en Git. Si un script necesita estado, lo consulta en vivo (tags + nombre del stack).

Estructura orientativa (la definitiva sale de T49–T51):

```
infra/aws/
├── requirements.txt          # boto3/botocore fijados
├── template.yaml             # stack único de la demo
├── vaaet_demo_aws/ (o src/)  # paquete de scripts: cli, clients, preflight, ops, teardown, evidence
└── tests/                    # Stubber + estructura de plantilla; sin red ni credenciales
```

## 2. Plantilla CloudFormation (T50)

Invariantes que los tests deben verificar (detalle y ejemplos en `references/cloudformation.md`):

- **Red**: VPC por defecto; un security group con ingreso **sólo 443 y 80** (80 para ACME y redirección), egress acotado a HTTPS (GHCR, Registro de modelos, emisión de certificados; agregá 80 de salida sólo si un paso lo exige y documentalo). Ninguna regla con puerto 22.
- **Instancia**: `m7i-flex.large` (x86 Intel, perfil `demo-cpu` de ADR-0042; nunca Graviton/ARM ni `t2/t3.micro`), Amazon Linux 2023 vía parámetro SSM público de AMI (no IDs fijos), lanzada desde un `AWS::EC2::LaunchTemplate` con `MetadataOptions: HttpTokens: required, HttpPutResponseHopLimit: 1` para que los contenedores no hereden el rol.
- **Disco**: gp3 30 GB, `Encrypted: true`, `DeleteOnTermination: true`.
- **Rol mínimo**: `AmazonSSMManagedInstanceCore` + lectura de parámetros **sólo** bajo el prefijo de la demo (`ssm:GetParameter(s)`, `ssm:GetParametersByPath` sobre `arn:aws:ssm:<región>:<cuenta>:parameter/<prefijo>/*` armado con `!Sub`). Sin `*` en recursos salvo lo que la política administrada requiera.
- **Elastic IP** asociada a la instancia (consume créditos aun apagada: el teardown la libera).
- **Tags** de proyecto y vencimiento en todo recurso etiquetable (propagá tags a volúmenes con `PropagateTagsToVolumeOnCreation` o `TagSpecifications`).
- **user-data sin secretos**: instala Docker, lee parámetros en runtime, descarga imágenes **por digest**, levanta Compose con perfil `demo`, volumen persistente para Caddy, PostgreSQL sin puerto publicado en el host, `VAAET_MODEL_REVISION` fijada. Fallá rápido (`set -euo pipefail`) y logueá sin imprimir valores de parámetros.
- Parámetros de la plantilla para digests, tag público, prefijo SSM y fecha de vencimiento; sin valores sensibles por defecto.
- Sin `DeletionPolicy: Retain` en nada: la demo debe destruirse completa con `delete-stack`.

Validación: `cfn-lint template.yaml` sin errores + tests estructurales en pytest. El deploy real es manual (`needs-human`), nunca desde CI, y **siempre a través del comando `deploy` de `infra/aws/`**, que aplica los gates de tag público y verificador AGPL (§3.2, `RN-14`). No ejecutes `aws cloudformation deploy` a mano: es sólo el paso interno del script. Como la plantilla crea un rol IAM, el deploy necesita `--capabilities CAPABILITY_IAM` (o `CAPABILITY_NAMED_IAM` si se fija `RoleName`, que no hace falta).

## 3. Scripts boto3

### 3.1 Clientes

Un único punto crea la sesión y los clientes, con configuración explícita; los comandos reciben los clientes por parámetro para poder inyectar `Stubber` en tests.

```python
# Ilustrativo: los nombres finales los fija T49.
import boto3
from botocore.config import Config

REGION = "us-east-1"

CFG = Config(
    region_name=REGION,
    retries={"mode": "standard", "max_attempts": 4},  # el default de boto3 es "legacy"
    connect_timeout=5,
    read_timeout=30,  # operaciones de control plane; no hace falta 60 s por defecto
)

def make_clients(profile: str | None = None) -> "Clients":
    session = boto3.session.Session(profile_name=profile, region_name=REGION)
    return Clients(
        sts=session.client("sts", config=CFG),
        ec2=session.client("ec2", config=CFG),
        cfn=session.client("cloudformation", config=CFG),
        ssm=session.client("ssm", config=CFG),
        tagging=session.client("resourcegroupstaggingapi", config=CFG),
        logs=session.client("logs", config=CFG),
    )
```

Python 3.10+ (`str | None`) es válido; mantené compatibilidad con el rango del repo.

### 3.2 Comandos y su contrato

| Comando | Debe | No debe |
|---|---|---|
| `preflight` | verificar identidad **no root** (`sts.get_caller_identity`, ARN no termina en `:root`), región `us-east-1`, `m7i-flex.large` elegible (`ec2.describe_instance_types` con filtro `free-tier-eligible`), disponibilidad de CloudFormation, SSM y Parameter Store | crear recursos; imprimir el ID de cuenta |
| `deploy` | exigir tag público inmutable y aprobación del verificador AGPL de T40; luego `aws cloudformation deploy` con digests | correr sin ambos gates; aceptar `latest` |
| `start` / `stop` | ser idempotentes (`start` sobre `running` no falla); esperar con waiter `instance_running`/`instance_stopped` | dejar la instancia encendida tras un error |
| `status` | URL sslip.io derivada de la EIP, estado, horas encendida | mostrar ARNs o cuenta |
| `shell` | abrir Session Manager (`aws ssm start-session`) | SSH |
| `teardown` | `delete-stack` + waiter `stack_delete_complete`, liberar EIP si quedó, borrar parámetros del prefijo | borrar recursos sin el tag de la demo |
| `verify-teardown` | barrer por tag (Resource Groups Tagging, paginado) **y** por tipo (stacks, instancias, volúmenes, EIP, parámetros, log groups) en `us-east-1`, más instancias en las demás regiones habilitadas; salir con código ≠ 0 si queda algo | confiar sólo en el barrido por tag (no todos los recursos lo soportan) |

### 3.3 Errores

- Capturá `botocore.exceptions.ClientError` y decidí por `e.response["Error"]["Code"]` (p. ej. `ValidationError` con "does not exist" para stack inexistente, `IncorrectInstanceState`, `InvalidAllocationID.NotFound`).
- Credenciales ausentes o vencidas (`NoCredentialsError`, `TokenRetrievalError`, `ExpiredToken`/`ExpiredTokenException` según el proveedor): mensaje claro que indique ejecutar `aws login`, sin traza ni contenido de credenciales. T51 exige tests de este caso.
- Mensajes al usuario en español rioplatense formal; nada de IDs de cuenta, ARNs completos ni valores de parámetros.
- No apiles reintentos propios sobre los del SDK; los waiters son la forma de esperar estados.

### 3.4 Paginación

Toda operación de listado que use el barrido o el teardown va por paginador (`get_paginator("get_resources")`, `describe_instances`, `describe_volumes`, `get_parameters_by_path`, `describe_log_groups`). Leer sólo la primera página puede dejar recursos vivos y la cuenta no se cierra limpia.

### 3.5 Evidencia

`verify-teardown` genera la plantilla de evidencia del runbook: tag, fechas, gates aprobados, revisión del bundle y su huella, lista de **tipos** de recursos eliminados y resultado del barrido. Redactá ARNs y quitá el ID de cuenta antes de escribir. La evidencia se adjunta al ticket del ensayo, no se versiona.

## 4. Pruebas (sin red ni credenciales)

- `botocore.stub.Stubber` por cliente, con respuestas y errores por caso: aprobado/rechazado de cada condición de `preflight`, `deploy` sin tag o sin AGPL, stack inexistente, credenciales vencidas, `verify-teardown` con un remanente y con cierre limpio. Ejemplos en `references/testing.md`.
- Tests estructurales de la plantilla (puerto 22 ausente, IMDSv2 hop 1, volumen cifrado, rol acotado al prefijo, tags, `user-data` sin patrones de secreto).
- `cfn-lint` en CI. Nada de moto ni LocalStack: Stubber alcanza para el alcance de los scripts y no agrega dependencias.
- Variables `AWS_*` en los tests: forzá credenciales falsas y región en un fixture para que un test nunca llegue a AWS real por accidente.
- Toda ejecución real contra AWS es `needs-human` (T54) y **nunca** se reporta como ejecutada en CI.

## 5. Publicación de imágenes (T53)

Workflow de GitHub Actions que construye y publica `api`, `web` (y las que defina T39) en GHCR público **sólo al crear el tag de demo**; en PRs construye sin publicar. Etiquetas OCI `org.opencontainers.image.source` y `org.opencontainers.image.licenses=AGPL-3.0-only`; sin pesos YOLO; digests registrados para la plantilla. Permisos mínimos del job (`packages: write` sólo en el job de publicación). No hace falta OIDC hacia AWS: CI no despliega.

## 6. Costos que consumen créditos (aun en plan Free)

| Pieza | Consumo | Palanca |
|---|---|---|
| `m7i-flex.large` encendida | ~10–15 h de demo ≈ USD 2–3 de créditos (ADR-0043) | encender sólo para ensayo y presentaciones |
| Elastic IP | ~USD 0,12/día mientras la instancia está apagada | liberar en teardown |
| gp3 30 GB | por GB-mes | se borra con el stack |
| CloudWatch Logs | ingesta y retención | si se crea un log group, retención explícita corta y tag |
| Cost Explorer API | cada consulta | no usarla |

## 7. Formato de entrega

Para cada ticket: tabla de recursos/comandos afectados, invariantes verificados por test, comandos `needs-human` con su procedimiento exacto, cambios que requieren aprobación (dependencias, hook, componente), y docs a sincronizar (`docs/operations/aws-temporary-demo-runbook.md`, `docs/testing.md`, `docs/stack.md`, `CHANGELOG.md`). Un ticket = plan = rama = PR a `develop`.

## 8. Antipatrones

Access keys en disco, `.env`, CI o código · usar root para algo más que crear la cuenta y activar MFA · unir la cuenta a Organizations o habilitar Identity Center · CDK/Terraform/SAM para un stack efímero de una instancia · `Resource: "*"` en la política del rol de instancia · IMDSv1 o hop limit > 1 · puerto 22 · PostgreSQL publicado en el host · secretos en `user-data`, parámetros de la plantilla o salidas · imágenes por tag mutable en lugar de digest · `DeletionPolicy: Retain` · teardown sin `verify-teardown` · barrido sólo por tag · leer sólo la primera página · reintentos propios sobre los del SDK · clientes sin timeouts · tests que pueden tocar AWS real · versionar salidas con ID de cuenta · reportar una ejecución real como hecha en CI.

## 9. Evolución: cuándo se reconsideraría

Sólo con ADR nuevo y decisión humana, ante un disparador concreto:

| Disparador | Qué se evaluaría |
|---|---|
| la demo pasa a ser infraestructura permanente (hoy fuera de alcance, `docs/roadmap.md` "Más adelante") | plan Paid con Budgets; IaC tipada (CDK en Python para no sumar otro lenguaje de IaC); `docs/deployment.md` |
| > 1 entorno en AWS o > 1 stack | stages, separación de stacks con y sin estado |
| datos que deben sobrevivir a la demo | RDS o snapshots con `RETAIN`, backups y restore probado |
| CI que despliega | rol OIDC de GitHub acotado por `sub` de entorno, nunca access keys |
| tráfico real sostenido | ALB, autoscaling, observabilidad dedicada (`docs/observability.md`) |

Las prácticas generales de AWS para ese escenario (CDK por stages, VPC con endpoints, grants, ECS/Lambda, SDK de aplicación) están resumidas en `references/future-permanent-infra.md`; no las apliques a la demo actual.
