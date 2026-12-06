---
paths:
  - "vaaet-persistence/**/*.py"
---

# Reglas de `vaaet-persistence`

- Usá únicamente perfiles explícitos (`DatabaseProfile`), construí conexiones con `sqlalchemy.URL.create()` y redactá siempre DSN, contraseñas o credenciales en logs y errores.
- No agregues reintentos ciegos sobre operaciones de escritura ni omitas comprobantes transaccionales (`persistence_receipts`) e idempotencia por lote (`CURRENT`/`LEGACY`).
- Todo el SQL del sistema vive en este paquete (ADR-0044 §3); la cadena OLAP planificada va en `migrations_olap/`, independiente de la OLTP.
- Preservá la fidelidad numérica `float64` / `DOUBLE PRECISION` en métricas, features y telemetría (`RN-13`).
- Respetá a Alembic como única autoridad DDL fuera de notebooks (`RN-12`): no modifiques migraciones ya publicadas (`0001`–`0006`) ni crees nuevas migraciones sin aprobación explícita.
- No versionés secretos, certificados TLS, archivos `.env` con valores reales ni permisos PostgreSQL sin revisión humana; usá `.env.example` como plantilla.

Documentación canónica (leer bajo demanda): `vaaet-persistence/AGENTS.md`, `docs/data-model.md`, `docs/roles.md`, `docs/business-rules.md`, `.env.example`.
