# Runbook: demo temporal de VAAET en AWS

Este runbook aplica únicamente después de aprobar una API HTTP versionada y el
[checklist AGPL de demo](../governance/agpl-demo-release-checklist.md). La
infraestructura se rige por
[ADR-0043](../adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md):
una cuenta en **plan Free** (sin cargos en dinero), un único stack de
CloudFormation y los scripts de `infra/aws/`. No crea infraestructura
permanente.

> Estado: decisión aceptada; los comandos de `infra/aws/` tienen
> implementación pendiente en `SPEC-13`.

## Comandos de `infra/aws/`

| Comando | Qué hace |
| --- | --- |
| `preflight` | Verifica identidad no root, región `us-east-1`, elegibilidad Free Tier de `m7i-flex.large` y disponibilidad de CloudFormation, Session Manager y Parameter Store. No crea recursos. |
| `deploy` | Verifica que exista el tag público y que el verificador AGPL apruebe, y crea o actualiza el stack de CloudFormation con las imágenes del tag referenciadas por digest. |
| `start` / `stop` | Enciende o apaga la instancia antes y después de cada presentación. |
| `status` | Muestra la URL sslip.io, el estado de la instancia y las horas encendida. |
| `shell` | Abre una sesión de Session Manager (sin SSH). |
| `teardown` | Elimina el stack, libera la Elastic IP y borra los parámetros del prefijo de la demo. |
| `verify-teardown` | Barre recursos por tag y por tipo (stacks, instancias, volúmenes, Elastic IP, parámetros y grupos de logs), controla instancias en las demás regiones y genera la plantilla de evidencia. |

## Antes de aprovisionar

1. Registrar el tag público, las fechas de las presentaciones y un responsable
   de apagado y cierre.
2. Crear una **cuenta nueva en plan Free**, que no genera cargos y consume
   créditos promocionales. Fuera del plan Free, AWS puede generar cargos: no
   unir la cuenta a AWS Organizations ni habilitar IAM Identity Center, porque
   ambos la convierten en plan Paid. Activar MFA en root y usarla sólo para
   esa configuración inicial. No usar la cuenta root para el CLI, el
   despliegue ni la operación.
3. Crear un usuario IAM con MFA y permisos acotados al stack de la demo.
   Autenticar el AWS CLI (≥ 2.32) y boto3 con `aws login`, sin *access keys*
   persistidas. No usar credenciales de larga duración en código, imágenes,
   notebooks o Git.
4. Guardar los secretos en SSM Parameter Store (`SecureString`, nivel estándar)
   bajo el prefijo de la demo. Las variables de desarrollo, claves y DSN nunca
   se imprimen, versionan ni se devuelven por la API.
5. Ejecutar `preflight`. Si informa un servicio no disponible en el plan Free,
   detenerse y revisar la decisión antes de crear recursos.
6. Usar la instancia `m7i-flex.large` (x86 Intel, 8 GB, elegible por Free Tier)
   y descartar instancias ARM (Graviton/`t4g`). El worker usa el perfil de
   ejecución `demo-cpu`
   ([ADR-0042](../adr/0042-detector-execution-profiles-and-reference-variant.md))
   con la variante de referencia del detector, imagen con PyTorch CPU-only y,
   si fue aprobado, el modelo exportado a OpenVINO FP32 en un volumen local que
   no se versiona y figura entre los activos aprobados del checklist AGPL
   (implementación pendiente en `SPEC-12`).
7. El día anterior a la primera presentación, hacer un **ensayo único**:
   ejecutar `deploy` y `start`. Caddy emite el certificado para el nombre
   sslip.io derivado de la Elastic IP y lo persiste en su volumen. Si Let's
   Encrypt rechaza la emisión por su límite compartido, Caddy recurre a ZeroSSL
   con un correo de contacto genérico del proyecto. Registrar un dominio propio
   implica un gasto y exige decisión humana.
8. Durante el ensayo, verificar que `model-init` materializó
   `VAAET_MODEL_REVISION` desde el Registro de modelos y que `api` y `worker`
   validaron su manifiesto al arrancar ([ADR-0044](../adr/0044-internal-layered-modular-architecture.md) §6), y
   medir la RAM pico y el tiempo de procesamiento de un clip de duración
   máxima. Registrar la revisión, su huella y ambas mediciones como evidencia no
   sensible. Luego ejecutar `stop`.
9. Mantener privados los objetos de entrada y salida, cifrar el tráfico y el
   almacenamiento, y limitar el acceso al worker de la demo. El *security
   group* sólo abre 443, y 80 para el desafío ACME y la redirección; no existe
   puerto 22 y PostgreSQL no se publica en el host.

## Durante la demo

1. Antes de cada presentación, revisar el saldo de créditos en la consola de
   facturación, ejecutar `start` y confirmar la URL con `status`. Al terminar,
   ejecutar `stop`. Fuera del ensayo, la instancia no queda encendida entre
   presentaciones.
2. El navegador sube un video mediante la API; no recibe rutas locales, bundles,
   DVC, Drive, PostgreSQL ni módulos Python.
3. El worker provee al core un directorio local con el bundle aprobado, ejecuta
   `vaaet.artifacts.validate_manifest()` antes de cargarlo y sólo publica
   resultados de transporte autorizados.
4. Limitar tamaño y duración de uploads según el alcance aprobado de la API; no
   aceptar archivos arbitrarios ni usar datos SISE como muestra pública.
5. Registrar sólo eventos operativos redaccionados: identificador de trabajo,
   tiempos, estado y errores sin payloads, URLs firmadas, secretos o contenido
   de video.
6. La interfaz debe conservar visibles el enlace al tag de código fuente, la
   licencia AGPL y la atribución a Ultralytics.
7. El acceso administrativo es exclusivamente con `shell` (Session Manager).

## Clave de firma de la autenticación

La API firma el access JWT con una clave Ed25519. La política (estados,
tiempos, frecuencia y quién puede escribir `signing_keys`) vive sólo en
[ADR-0048](../adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) §1; esta
sección es el procedimiento. La privada vive en un parámetro SSM `SecureString`
bajo el prefijo de la demo. Todos los cambios de `signing_keys` se ejecutan con
la identidad administrativa por `shell`, nunca desde la API. El comando que
automatiza estos pasos es `T58`
([#143](https://github.com/zgfnicolas/vaaet/issues/143)); hasta entonces, el
procedimiento es manual.

**Rotación planificada**:

1. Generar el par nuevo, guardar la privada en un parámetro SSM nuevo y
   registrar la clave en estado `next`. Comprobar que aparece en
   `/.well-known/jwks.json`. Reiniciar la API para que cargue la privada nueva.
2. Pasado el caché del JWKS, promoverla a `active` en una sola transacción,
   que deja la anterior en `retiring`.
3. Pasado el TTL del access, pasar la anterior a `retired`, borrar su parámetro
   SSM y dejar nulo su `private_ref`.

**Compromiso** (la privada pudo filtrarse):

1. Generar el par nuevo y guardar la privada en un parámetro SSM nuevo. Pasar
   la clave comprometida a `compromised` y activar la nueva en la misma transacción,
   sin el paso `next`.
2. Reiniciar la API: carga la privada nueva (sin ella, login y refresh dan
   `503`) y vacía su caché de claves. Desde ese momento rechaza los access
   firmados con la clave comprometida. Las sesiones siguen vivas: el navegador
   obtiene un access nuevo con su refresh.
3. Borrar el parámetro SSM comprometido, dejar nulo su `private_ref` y seguir la
   [respuesta ante exposición de credenciales](../../SECURITY.md#respuesta-ante-exposición-de-credenciales).
   Si además hay sospecha sobre refresh tokens o cuentas, revocar todas las
   familias de cada cuenta afectada con `DELETE /api/v1/users/{id}/sessions`
   (`users:manage`).

## Retención y limpieza

1. PostgreSQL reside en el volumen de la instancia, con clips aprobados o
   sintéticos, sin snapshots ni copias de seguridad. Todo dato de la demo se
   elimina con el stack.
2. Al cerrar, ejecutar `teardown` y luego `verify-teardown`. El barrido debe
   confirmar que no quedan instancias, volúmenes, Elastic IP, parámetros,
   grupos de logs ni el stack. El historial de CloudTrail administrado por AWS
   no se puede borrar, no contiene secretos y desaparece con la cuenta.
3. Revisar el saldo de créditos en la consola de facturación; no se usa la API
   de Cost Explorer, porque cada consulta consume créditos.
4. Conservar sólo evidencia no sensible, sin identificador de cuenta, adjunta
   al ticket del ensayo: tag, fechas, gates aprobados, revisión del bundle,
   lista de recursos eliminados y resultado del barrido.
5. Revocar el usuario IAM de la demo y cerrar manualmente la cuenta AWS,
   registrando la fecha de cierre en la evidencia.

## Evidencia de cierre

- [ ] La web dejó de aceptar tráfico y el stack de CloudFormation fue eliminado.
- [ ] `verify-teardown` no encontró recursos con el tag de la demo, y no quedan
      Elastic IP, volúmenes ni parámetros del prefijo de la demo.
- [ ] No quedan videos, resultados, snapshots ni discos de demo accesibles
      fuera de la retención aprobada.
- [ ] Las credenciales temporales y el usuario IAM de la demo fueron revocados
      y no aparecen en logs o Git.
- [ ] La cuenta AWS fue cerrada manualmente.

Si una comprobación falla, detener la demostración, retirar el acceso público y
corregir el incidente antes de reabrirla.
