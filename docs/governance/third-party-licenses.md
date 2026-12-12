# Registro de licencias de terceros

Este registro describe gates de uso y no reemplaza asesoramiento legal ni
contratos privados. No se registran en Git números de licencia, contratos,
credenciales ni información comercial.

| Componente | Uso VAAET | Licencia upstream | Vías de despliegue |
| --- | --- | --- | --- |
| `ultralytics-opencv-headless` | Extra `vaaet-core[vision]` para YOLO | AGPL-3.0 o Enterprise | Demo pública AGPL-3.0 con checklist completo, o Enterprise para aplicación privada/comercial. |
| `openvino` *(propuesto, pendiente de aprobación)* | Perfil `demo-cpu` del detector (ADR-0042) | Apache-2.0 | Sin restricciones adicionales; los modelos exportados derivan de pesos Ultralytics, siguen el gate de serving Ultralytics y deben figurar entre los activos aprobados de la demo. |
| `boto3` *(propuesto, pendiente de aprobación)* | Scripts de aprovisionamiento de la demo en `infra/aws/` (ADR-0043); no forma parte de los paquetes VAAET | Apache-2.0 | Sin restricciones adicionales. |
| Caddy | Proxy inverso de Docker Compose en todos los perfiles: sirve `/media` y, en la demo, la SPA con TLS (`SPEC-11`, ADR-0043, [ADR-0061](../adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §12) | Apache-2.0 | Sin restricciones adicionales; se ejecuta como imagen oficial sin modificaciones. |
| `import-linter` | Dependencia de desarrollo (extra `dev` de `vaaet-core`, `vaaet-persistence` y `vaaet-ml`) para verificar los contratos de capas de ADR-0044 | BSD-2-Clause | Sin restricciones; no se distribuye en imágenes ni en paquetes de runtime. |
| `pynacl` *(aprobado, se agrega en `T20`)* | Cifrado de sobre sellado de las URLs de los **Destinos de alertas** y de las cámaras RTSP/HLS en `vaaet-app/api` y su worker (ADR-0055, ADR-0056) | Apache-2.0 | Sin restricciones adicionales; incluye libsodium (ISC). |

## Gate de serving Ultralytics

VAAET se distribuye bajo AGPL-3.0-only. Antes de desplegar un worker de API que
ejecute `vaaet.vision`, el responsable elige y registra una de estas vías:

1. **Demo pública AGPL-3.0:** el código fuente correspondiente es público,
   reproducible y atribuye a Ultralytics; los modelos, bundles y datos usados
   tienen procedencia y permiso de redistribución verificados.
2. **Aplicación privada o comercial:** existe una licencia Ultralytics
   Enterprise vigente y aplicable, verificada en el registro privado de compras
   o legal.

El registro público puede declarar la vía elegida y el estado del gate, pero
nunca contratos, números de licencia, credenciales ni evidencia comercial.
Sin una vía completa, `vaaet-app/` permanece reservado y no se habilita serving
web con el extra `vision`. Esta política sigue las opciones de licencia
publicadas por [Ultralytics](https://docs.ultralytics.com/). La vía AGPL se
verifica con el [checklist de demo pública](agpl-demo-release-checklist.md).
