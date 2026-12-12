# ADR-0059 — Campos JSON en `snake_case` para `/api/v1`

- Estado: Aceptada (implementación pendiente desde `T20`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Complementa: ADR-0049 (Django Ninja y SPA React), ADR-0051 (superficie HTTP)

## Contexto

La API `/api/v1` la consume sólo la SPA propia, con un cliente TypeScript generado desde el OpenAPI (ADR-0049). Los schemas de Django Ninja son Pydantic, cuyos campos siguen la convención de Python (`snake_case`), mientras que la convención habitual de TypeScript es `camelCase`. La decisión se tomó el 2026-12-12 y quedó en [`application-architecture.md`](../application-architecture.md) §7 sin ADR, aunque el formato del JSON es parte del contrato.

## Opciones consideradas

1. **`snake_case` en todos los campos JSON, sin alias** *(elegida)*.
2. `camelCase` con alias de Pydantic (`alias_generator`) y `populate_by_name`. Se descartó porque duplica nombres entre el modelo y el JSON, obliga a configurar cada schema y abre la puerta a respuestas mezcladas si un schema olvida el alias.
3. Conversión en el cliente TypeScript. Se descartó porque el cliente generado dejaría de coincidir con el OpenAPI.

## Decisión

- Todos los campos de request y response de `/api/v1` van en `snake_case`, igual que en los schemas de Ninja, sin alias.
- Rige también para los parámetros de query (`confirm_pending_review`, `mode`) y los campos de los errores RFC 9457 que agrega VAAET (`code`, `request_id`).
- El cliente TypeScript generado expone esos mismos nombres; la SPA no los convierte.
- Los nombres de los eventos SSE y de los campos de `FrameOverlay` siguen la misma convención.

## Motivos

- Un solo nombre por campo en Python, OpenAPI, TypeScript y PostgreSQL.
- Sin configuración por schema que se pueda olvidar.
- La API no tiene consumidores externos que esperen `camelCase`.

## Consecuencias

- (+) El contrato OpenAPI y el cliente generado coinciden sin transformaciones.
- (−) El código TypeScript de la SPA usa `snake_case` en los datos de la API, distinto de su convención para variables propias.
