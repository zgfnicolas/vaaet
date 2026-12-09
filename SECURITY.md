# Política de seguridad — VAAET

## Reporte privado de vulnerabilidades

No publiques vulnerabilidades ni secretos en Issues. El canal previsto es
[GitHub Private Vulnerability Reporting](https://github.com/zgfnicolas/vaaet/security/advisories).

El responsable debe habilitar esa opción en la configuración del repositorio y
comprobar el formulario antes de anunciar este canal como operativo. Mientras no
esté habilitado, no existe un canal público alternativo para divulgar detalles
sensibles. GitHub documenta la activación para administradores en su
[guía de configuración](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository).

Al reportar, incluí una descripción redactada, el impacto y pasos mínimos de
reproducción. No adjuntes DSN, contraseñas, certificados, videos privados ni
datos HITL.

## Alcance

- Exposición de secretos en código, notebooks, CI u outputs.
- Vulnerabilidades en dependencias declaradas por `vaaet-core`, `vaaet-persistence` o `vaaet-ml`.
- Inyección SQL o acceso no autorizado en `vaaet-persistence` o en la persistencia del laboratorio.
- Validación insuficiente del bundle antes de deserializarlo.

Quedan fuera del alcance los servicios administrados de terceros y el contenido
restringido de videos; el responsable de cada proveedor conserva sus controles
de infraestructura, cifrado en reposo, parches y logs.

## Controles vigentes

- Colab Secrets o variables locales por perfil; nunca secretos en celdas.
- SQLAlchemy parametrizado, TLS `verify-full` recomendado y `disable` sólo en
  localhost.
- Roles de mínimo privilegio; Alembic y cuentas administrativas fuera de Colab.
- `pipeline_runs` redacta categorías, sin DSN ni mensajes sensibles.
- Git no almacena modelos, bundles, videos, datos privados ni archivos `.env`.
- Serving de visión sólo por la vía AGPL pública o Enterprise privada/comercial
  descrita en [ADR-0022](docs/adr/0022-agpl-public-demo-path.md).

Más detalle sobre roles y operación PostgreSQL en
[roles y permisos](docs/roles.md) y la [guía PostgreSQL](docs/operations/postgresql-guide.md).

## Respuesta ante exposición de credenciales

1. Revocar de inmediato la credencial afectada y rotar cada perfil por separado.
2. Auditar conexiones, logs del proveedor y registros en `vaaet_ops.pipeline_runs`.
3. Emitir una nueva identidad operativa y documentar el incidente sin destruir
   evidencia ni reescribir historial compartido sin coordinación administrativa.

Si la credencial expuesta es la clave privada que firma los access JWT de
`vaaet-app`, marcarla como `compromised` y activar una nueva según el
[runbook de la demo AWS](docs/operations/aws-temporary-demo-runbook.md#clave-de-firma-de-la-autenticación)
([ADR-0048](docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md)).

## Versiones soportadas

Las líneas activas del monorepo son `vaaet-core 0.2.2`,
`vaaet-persistence 0.3.3` y `vaaet-ml 4.9.3`. Los cambios de seguridad se
validan contra los `pyproject.toml` y CI vigentes.
