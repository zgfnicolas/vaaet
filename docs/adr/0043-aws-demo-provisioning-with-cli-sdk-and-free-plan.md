# ADR-0043 — Aprovisionamiento de la demo AWS con AWS CLI + SDK sobre una cuenta en plan Free

- Estado: aceptada (implementación pendiente en `SPEC-13`, tickets `T49`..`T54`). El componente `infra/aws/` y la dependencia `boto3` quedan condicionados a su aprobación explícita en `T49`.
- Fecha: 2026-12-05
- Decisor: Facundo Nicolás González
- Complementa: ADR-0022, ADR-0037, ADR-0041 y ADR-0042
- Precisa para la demo: los límites y la revisión de facturación previstos en ADR-0022 se sustituyen por la garantía de ausencia de cargos del plan Free (ADR-0022 no se modifica).

## Contexto

La demostración temporal de VAAET en AWS (roadmap, Fase 4) se presenta ante el profesor de la cátedra y, a lo sumo, ante una o dos personas más. `SPEC-11` define el empaquetado con Docker Compose (perfil `demo`, proxy TLS e imágenes endurecidas). Lo que falta definir es cómo se crea, se opera y se destruye la infraestructura en AWS.

El requisito no negociable es **costo cero en dinero real**. Según la documentación oficial de AWS (verificada el 2026-12-05), las cuentas nuevas pueden elegir el **plan Free**:

- no genera cargos y consume créditos promocionales (USD 100 iniciales);
- se cierra sola al agotar los créditos o a los seis meses;
- conserva los datos 90 días antes de eliminarlos;
- restringe algunos servicios, y unirse a AWS Organizations lo convierte automáticamente en plan Paid.

Otras restricciones del contexto:

- El monorepo excluye Terraform y la infraestructura permanente (`SPEC-11`).
- El serving con YOLO sigue la vía pública `AGPL-3.0-only` (`ADR-0022`, `RN-14`).
- El HUD depende de Server-Sent Events (`ADR-0037`).
- El bundle se materializa de forma inmutable y *manifest-first* desde el Registro de modelos (`ADR-0041`, `RN-06`).
- El proyecto no tiene dominio propio.

## Opciones consideradas

1. **Plantilla CloudFormation desplegada con AWS CLI y scripts boto3 para chequeo previo, operación, barrido y evidencia, sobre una cuenta nueva en plan Free con encendido manual** *(elegida)*.
2. Crear y destruir cada recurso con llamadas boto3 imperativas. Obliga a reimplementar el orden de dependencias, los reintentos y, sobre todo, la destrucción completa.
3. Terraform u otra herramienta de IaC de terceros. Está excluida por `SPEC-11` y suma una herramienta y su estado.
4. Cuenta en plan Paid con AWS Budgets y EventBridge Scheduler. Agrega controles que el plan Free vuelve innecesarios y abre la posibilidad de cargos reales.

## Decisión

### 1. Cuenta, credenciales y región
- Se crea una **cuenta nueva en plan Free** al momento de la demo, en `us-east-1`.
- La cuenta nunca se une a AWS Organizations ni habilita IAM Identity Center, porque ambos la convierten en plan Paid. El paso a plan Paid exige una decisión humana explícita.
- La cuenta root sólo crea la cuenta y activa MFA.
- El AWS CLI (≥ 2.32) y boto3 se autentican con **`aws login`** como un usuario IAM con MFA y permisos acotados, sin *access keys* persistidas. `T49` fija las versiones mínimas de boto3 y botocore compatibles con ese proveedor de credenciales.
- No se usa la API de Cost Explorer, porque cada consulta consume créditos. Antes de cada presentación, el saldo se revisa manualmente en la consola de facturación.

### 2. Infraestructura como código
- Un único stack de **CloudFormation** se despliega con `aws cloudformation deploy` y se destruye con `delete-stack`. El stack crea:
  - un *security group* que sobre la VPC por defecto sólo abre 443 y 80 (este último únicamente para el desafío ACME y la redirección a 443), con salida HTTPS para GHCR, el Registro de modelos y la emisión de certificados;
  - una instancia `m7i-flex.large` (x86 Intel, elegible por Free Tier, perfil `demo-cpu` de ADR-0042) con Amazon Linux 2023, IMDSv2 obligatorio y límite de saltos 1, para que los contenedores no hereden el rol de la instancia;
  - un volumen gp3 de 30 GB cifrado;
  - un rol de instancia mínimo (Session Manager y lectura de parámetros bajo un prefijo propio);
  - una **Elastic IP**;
  - tags de proyecto y vencimiento en todos los recursos.
- El *user-data* no contiene secretos. Al arrancar, la instancia instala Docker, lee los parámetros, descarga las imágenes por digest y levanta Docker Compose con el perfil `demo`. PostgreSQL no se publica en el host.
- **boto3** cubre lo que una plantilla no resuelve:
  - el chequeo previo (identidad no root, región, tipo de instancia elegible y disponibilidad de CloudFormation, Systems Manager y Parameter Store en el plan Free);
  - el estado;
  - el barrido de cierre;
  - la evidencia.
- El código vive en el componente **`infra/aws/`**, con `boto3` como única dependencia fijada. Nunca importa paquetes VAAET ni es importado por ellos. `T49` extiende el hook de fronteras para impedir importaciones cruzadas y el versionado de estados de despliegue o identificadores de cuenta.

### 3. Operación
- **Gates previos**: `deploy` exige que exista el tag público inmutable y que el verificador AGPL de `T40` apruebe el checklist (`ADR-0022`, `RN-14`). El ensayo real exige además una API HTTP versionada y aprobada.
- **Ensayo**: el día anterior a la primera presentación se hace un ensayo único (`start` → emisión del certificado → medición de RAM y tiempo → `stop`).
- **Presentaciones**: fuera del ensayo, la instancia permanece **apagada** y se **enciende y apaga manualmente** antes y después de cada presentación. No hay Scheduler, Budgets ni acciones automáticas.
- **Consumo estimado** con tarifas públicas de `us-east-1`, a confirmar en la consola: 10–15 horas de uso consumen alrededor de USD 2–3 de créditos, y la Elastic IP consume unos USD 0,12 por día mientras la instancia está apagada.
- **Acceso administrativo**: exclusivamente por **Session Manager**, sin puerto 22, llaves SSH ni bastión. La aplicación queda expuesta públicamente en forma intencional, protegida por la autenticación y el RBAC de la API.
- **Secretos**: JWT, PostgreSQL y credenciales de sólo lectura del Registro de modelos, acotadas al prefijo de la revisión, residen en **SSM Parameter Store `SecureString`** de nivel estándar.
- **Bundle**: el worker materializa `VAAET_MODEL_REVISION=model/prod-vX.Y.Z` desde el Registro de modelos y valida el manifiesto antes de aceptar tráfico (`ADR-0041`, `RN-06`). La revisión y su huella quedan como evidencia.
- **Persistencia**: se realiza mediante `vaaet-persistence` con roles de mínimo privilegio y comprobantes transaccionales (`RN-12`, `RN-13`).
- **Imágenes**: se construyen en GitHub Actions a partir del tag público de demo, se publican en **GitHub Container Registry público** con etiquetas OCI de fuente y licencia, y se referencian por digest. No contienen pesos YOLO, que se descargan en tiempo de ejecución.
- **PostgreSQL**: reside en el volumen cifrado de la instancia, cargado sólo con clips aprobados o sintéticos, sin snapshots ni copias de seguridad.

### 4. HTTPS sin dominio
- El nombre público se deriva de la Elastic IP mediante **sslip.io**, y **Caddy** obtiene el certificado automáticamente durante el ensayo y lo persiste en un volumen.
- sslip.io no figura en la Public Suffix List (verificado el 2026-12-05), así que comparte el límite de emisión de Let's Encrypt con todos sus usuarios. Como mitigación, Caddy se configura con ZeroSSL como emisor alternativo, usando un correo de contacto genérico del proyecto.
- El nombre y la IP quedan registrados en los logs públicos de transparencia de certificados, algo aceptable para una demo pública.
- Los Quick Tunnels de Cloudflare se descartan porque no soportan Server-Sent Events. Registrar un dominio propio queda como contingencia que requiere decisión humana, porque implica un gasto.

### 5. Cierre
- Secuencia: `delete-stack`, liberación de la Elastic IP y borrado de los parámetros del prefijo.
- Después, un barrido que combina la API de *Resource Groups Tagging* con consultas explícitas por tipo (stacks, instancias, volúmenes, Elastic IP, parámetros y grupos de logs) en `us-east-1`, más un control de instancias en las demás regiones habilitadas.
- El historial de CloudTrail administrado por AWS no se puede borrar, no contiene secretos y desaparece con la cuenta.
- La evidencia no sensible, sin identificador de cuenta, se adjunta al ticket del ensayo.
- Por último, se revoca el usuario IAM y se **cierra manualmente la cuenta**, registrando la fecha de cierre en la evidencia.

## Motivos

- El plan Free garantiza contractualmente la ausencia de cargos, que es el requisito central.
- CloudFormation es nativo, no tiene costo propio y destruye todo lo que crea, que es lo que exige el runbook. boto3 queda limitado a verificaciones que una plantilla no expresa.
- Session Manager, `aws login` y Parameter Store eliminan las llaves y credenciales de larga duración sin agregar costo.
- El encendido manual se ajusta a una audiencia de dos o tres personas y mantiene el consumo de créditos muy por debajo del saldo inicial.

## Consecuencias

- (+) Despliegue reproducible y destrucción completa con dos comandos, sin riesgo de cargos.
- (+) Imágenes, código y bundle trazables al mismo tag público y a una revisión inmutable.
- (−) La disponibilidad exacta de servicios en el plan Free sólo se confirma al crear la cuenta. Si el chequeo previo detecta un servicio no disponible, el proceso se detiene sin crear recursos y la alternativa se decide con una persona.
- (−) El certificado depende de un límite compartido de Let's Encrypt; la mitigación reduce el riesgo pero no lo elimina.
- (−) Si los créditos se agotaran, la cuenta se cerraría sola. La revisión manual del saldo antes de cada presentación cubre ese riesgo.
- (−) La Elastic IP consume créditos mientras la instancia está apagada.
- (−) `infra/aws/` agrega un componente y la dependencia `boto3` (Apache-2.0), que se aprueban en `T49`.
