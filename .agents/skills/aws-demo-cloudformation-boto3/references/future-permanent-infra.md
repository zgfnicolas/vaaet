# Infraestructura AWS permanente — notas para una evolución futura

> **No aplica a la demo actual** (ADR-0043). Leé esto sólo si un ADR nuevo aprueba infraestructura continua (roadmap, "Más adelante") y querés un punto de partida. Verificá todo contra la documentación vigente.

## Identidad

- Sin access keys de larga vida: roles en el cómputo, OIDC de GitHub para CI con `sub` restringido a repo y entorno (`repo:<owner>/<repo>:environment:prod`), IAM Identity Center sólo en cuentas de plan Paid.
- EC2 con IMDSv2 obligatorio; en ECS, permisos de negocio en el *task role* y nunca en el *execution role*.

## IaC

- Si una plantilla única deja de alcanzar, CDK v2 **en Python** (mismo lenguaje que el resto del repo) con `Stage` por entorno, cuenta y región explícitas, y stacks separados con estado (datos) y sin estado (cómputo).
- Datos con `RemovalPolicy.RETAIN`, protección contra borrado, PITR/backups y cifrado; no cambiar IDs lógicos de recursos con estado.
- `cdk-nag` (`AwsSolutionsChecks`) en el synth, supresiones con motivo; tests con `aws_cdk.assertions.Template`; `cdk diff` revisado antes de cada deploy a prod.

## Red

- Cómputo en subredes privadas, datos en aisladas, sólo el balanceador público.
- Gateway endpoints de S3 (gratuitos) para no pasar por NAT; interface endpoints sólo si el tráfico o el aislamiento los justifican (cobran por hora y AZ).
- Un NAT por AZ en prod; uno en dev.

## Datos para VAAET

- PostgreSQL OLTP/OLAP gestionado (RDS) en subred aislada, credenciales en Secrets Manager con rotación, roles de mínimo privilegio de `vaaet-persistence`, migraciones como job único antes del rollout (`RN-12`).
- Registro de modelos: hoy Cloudflare R2 (ADR-0041); cambiarlo a S3 es otra decisión.

## SDK en la aplicación (boto3)

- Clientes creados una vez por proceso con `Config(retries={"mode": "standard"}, connect_timeout, read_timeout, max_pool_connections)`.
- Escrituras reintentables idempotentes (condicionales o deduplicación), consumidores de colas idempotentes, paginadores siempre.
- Secretos leídos por ARN con caché y refresco ante rotación.

## Operación

- OpenTelemetry/ADOT y logs JSON correlacionados; alarmas definidas junto al recurso; retención de logs explícita; AWS Budgets y tags de costo por entorno.
