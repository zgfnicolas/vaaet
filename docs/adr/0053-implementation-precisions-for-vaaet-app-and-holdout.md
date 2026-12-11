# ADR-0053 — Precisiones de implementación de `vaaet-app` y del holdout

- Estado: Aceptada (implementación pendiente desde `T12`, `T20`–`T25` y `T63`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-11
- Decisor: Facundo Nicolás González
- Complementa: ADR-0018 (holdout humano congelado), ADR-0039 (Medallón), ADR-0044 (arquitectura interna), ADR-0049 (stack de `vaaet-app`)
- Precisa, sin modificar los ADR anteriores: ADR-0039 (disparador `event`) y ADR-0051 §3, §5, §6 y §7.
- Reemplaza en parte, sin modificar el archivo: ADR-0052 §3, en lo que excluía de la Bandeja las ventanas de clips del holdout (§1 de este ADR).

## Contexto

Una segunda auditoría de coherencia (plan [`2026-12-11-coherence-audit-2-plan.md`](../plans/2026-12-11-coherence-audit-2-plan.md)) encontró seis puntos que los ADR aceptados dejaban sin resolver o que los tickets no podían cumplir en el orden previsto:

- ADR-0052 §3 excluye de la Bandeja HITL las ventanas de clips del holdout congelado, pero la API no puede saber qué clips son del holdout: el bundle sólo guarda su fingerprint y el holdout vive en el laboratorio, que la API nunca instala.
- `docs/analytics-architecture.md` decía que el worker dispara la corrida `event` del Medallón, pero el worker no tiene rol sobre `ops.run_requests`.
- `T23` exigía que los webhooks los enviara el worker y que las alertas salieran por SSE, pero el worker (`T25`) y el SSE (`T24`) dependen de `T23`.
- `GET /api/v1/auth/media-check` estaba en `T24`, pero la Bandeja (`T22`, `T34`) lo necesita y no depende de `T24`.
- El panel `/admin/governance` (`governance:view`, ADR-0051 §3) no tenía endpoint en ningún ticket.
- `SPEC-04` dejaba abierto en qué esquema van las fuentes y las alertas («`vaaet_app` o extensión limpia»).

## Opciones consideradas

1. **Precisar los seis puntos en un ADR nuevo** *(elegida)*.
2. Editar ADR-0051 y ADR-0052: descartada porque los ADR aceptados no se modifican.
3. Resolverlos sólo en los issues: descartada porque dos de ellos cambian el esquema y los privilegios (`RN-12`).

## Decisión

### 1. Exclusión del holdout (reemplaza en parte ADR-0052 §3)

La exclusión de las ventanas de clips del holdout congelado se aplica **en el laboratorio**, al armar el lote de un **Corte de reentrenamiento** (`03_retrain_hitl_classifier`, `T63`): el notebook lee los `source_groups` del manifiesto del holdout congelado (versionado en DVC junto al holdout) y descarta toda ventana de esos grupos. Es obligatorio y verificable: una prueba de `T63` falla si una etiqueta web de un clip del holdout entra al lote. Lo que garantiza `RN-07` es esa exclusión del lote, no la Bandeja. La API no conoce el holdout ni lo filtra en la Bandeja: una validación web sobre un clip del holdout no altera el holdout, que es una instantánea congelada (ADR-0018), y nunca entra a un lote de reentrenamiento.

### 2. Disparador `event` del Medallón (precisa ADR-0039 y ADR-0051 §7)

Al cerrar un job o un lote HITL, el worker emite `NOTIFY` (< 1 KB). La API, al recibirlo, inserta el pedido `event` en `ops.run_requests` con `vaaet_olap_operator_role`. El worker no tiene credenciales sobre `postgres-olap`. `NOTIFY` no se encola: si la API no está escuchando, el evento se pierde y la corrida programada cada 30 min lo recupera, con una demora máxima de un ciclo.

### 3. Entrega por partes de las alertas (precisa ADR-0051 §6)

- `T23`: reglas, evaluación, cooldown atómico y la **función de envío** de webhooks (redacción, 3 intentos con espera exponencial, tope de 30 s, `delivery_status`), probada con un servidor stub. Vive en la parte sin Django de `platform` (`vaaet_api.platform.webhooks`), que el worker puede importar (ADR-0049 §2); un contrato de import-linter verifica que no importa `django` ni `ninja`. Usa el cliente HTTP de la biblioteca estándar (`urllib.request`): una dependencia HTTP nueva requiere aprobación.
- Las reglas se evalúan donde nacen los estados por minuto: la API para el Conector Replay y el worker para los clips. Ambos escriben el evento en `vaaet_app.alert_events` con `delivery_status = 'pending'`; `POST /api/v1/alerts/rules/{id}/test` inserta un evento `kind = 'test'`. No hay otra cola.
- `T25`: el worker toma los eventos pendientes con `FOR UPDATE SKIP LOCKED`, ejecuta la función de envío y actualiza `delivery_status`; el request de la API nunca envía webhooks.
- `T24`: la API emite las alertas en el topic `alerts` de `GET /api/v1/events`.

### 4. `media-check` (precisa ADR-0051 §5)

`GET /api/v1/auth/media-check` es autenticación genérica por permiso del recurso y se implementa en `T20` (`accounts` y `platform`). `T22`, `T24` y `T34` lo usan.

### 5. Datos del panel de gobernanza (precisa ADR-0051 §3)

`GET /api/v1/meta/governance` (`governance:view`, sólo `super_admin`), en `platform` (`T21`), devuelve en sólo lectura: estado del checklist AGPL, tag publicado, revisión activa del modelo y salud de los servicios.

### 6. Esquema `vaaet_app` (precisa ADR-0051 §7)

- Esquema nuevo `vaaet_app` en `postgres-oltp` para `video_sources`, `alert_rules` y `alert_events`, creado por Alembic (`T12`).
- `vaaet_app_runtime_role` tiene CRUD sólo en `vaaet_app`; en `vaaet_ops` conserva los privilegios acotados que ya tiene: `SELECT`, `INSERT` y `UPDATE` (sin `DELETE`) en `analysis_jobs` e `INSERT` en `retraining_cuts`. No escribe `hitl_sample` (lo hace `vaaet_reviewer_role`) ni `pipeline_runs`.
- `vaaet_ops` sigue con lo operativo: `analysis_jobs`, `retraining_cuts`, `hitl_sample` y `pipeline_runs`.
- La lista canónica de privilegios por rol es [`docs/roles.md`](../roles.md) §3.

## Motivos

- La exclusión del holdout ya existe en el laboratorio; replicarla en la API exigiría publicar los clips del holdout en la base o en el bundle sin necesidad.
- El orden de los tickets queda ejecutable: cada uno entrega algo probable sin depender de uno posterior.
- Un esquema propio separa el CRUD de la aplicación de las tablas append-only y simplifica los `GRANT`.

## Consecuencias

- (+) Ningún ticket depende de otro que llega después.
- (+) Privilegios más simples de auditar: CRUD sólo sobre `vaaet_app`.
- (−) Una ventana de un clip del holdout puede aparecer en la Bandeja y consumir tiempo de revisión; el costo es bajo porque el holdout son pocos clips curados.
- (−) Un esquema más en `postgres-oltp`, con sus migraciones Alembic (`T12`), sus `GRANT` en `provision-roles.sql` y su backup.
