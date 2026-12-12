# Plan: gestión de los Destinos de alertas desde la web

Estado: **Aprobado (incluida la dependencia `pynacl`); fases 1 a 4 completadas, con dos vueltas de revisión (Q82–Q87) e issues republicados** · Fecha: 2026-12-12

ADR-0054 §5 carga los **Destinos de alertas** como un secreto montado en el despliegue: cambiar un canal exige acceso al servidor. Este plan pasa toda la configuración a la web. Toca esquema, privilegios, permisos, dependencias y la frontera entre API y worker, así que la decisión va en un ADR nuevo (ADR-0055) y se ejecuta una fase por vez con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q72 | Los destinos se gestionan desde la SPA, en una pestaña «Destinos» de `/alerts`. Reemplaza el secreto montado de ADR-0054 §5 |
| Q73 | Permiso nuevo `alert_destinations:manage`, sólo para `super_admin`. `admin` sigue creando reglas (`alerts:configure`) y elige destinos por nombre, sin ver ni cargar tokens |
| Q74 | Cifrado asimétrico con sobre sellado (`SealedBox` de PyNaCl): la API tiene sólo la clave pública y cifra al guardar; el worker tiene la clave privada y descifra sólo al enviar. Ninguna de las dos claves va en la base ni en Git: son secretos montados |
| Q75 | Tabla `vaaet_app.alert_destinations`: nombre único, proveedor (`telegram`, `discord`, `slack`), URL cifrada (`BYTEA`), pista pública por proveedor (Q83), activo/inactivo, autor y fechas. `alert_rules` referencia el destino por FK con `ON DELETE RESTRICT`: un destino en uso no se borra, se desactiva |
| Q76 | El token es un campo de sólo escritura: la API nunca lo devuelve, ni siquiera a `super_admin`; la web muestra proveedor, nombre y pista (Q83). Para cambiarlo se reemplaza entero |
| Q77 | Validación al guardar, antes de cifrar: hosts permitidos (`api.telegram.org`, `discord.com`, `hooks.slack.com`), `https`, puerto 443, URL parseada, sin credenciales embebidas. El worker vuelve a validar al enviar |
| Q78 | Auditoría append-only en `vaaet_app.alert_destination_changes` (quién, cuándo, acción, nombre, proveedor y pista; nunca la URL) *(renombrada `secret_changes` por ADR-0056 §6)* |
| Q79 | Botón «Probar destino»: la API deja un evento `is_test` `pending` para ese destino y el worker lo envía, igual que la prueba de una regla *(superada por Q85)* |
| Q80 | Dependencia nueva `pynacl` (Apache-2.0), en la API y el worker. Requiere aprobación explícita y registro en `docs/governance/third-party-licenses.md` |
| Q81 | Rotación de claves: la tabla guarda el id de la clave pública usada; la rotación la hace un comando del worker (`python -m vaaet_api.worker rotate-destination-key`), porque la API no puede descifrar; lo ejecuta quien despliega. El worker acepta la clave vieja y la nueva durante la rotación *(comando renombrado `rotate-secrets-key` por ADR-0056 §6)* |
| Q82 | Revisión: riesgo de integridad mitigado y aceptado. El texto cifrado liga nombre y proveedor; se declara que una API comprometida puede apuntar un destino a un canal propio de esos proveedores |
| Q83 | La pista es un id público por proveedor (Telegram: id del bot y `chat_id`; Discord: id del webhook; Slack: `T…/B…`), nunca caracteres del token |
| Q84 | Crear, editar, desactivar o activar un destino exige reautenticación en los últimos 5 min (`POST /api/v1/auth/reauthenticate`, `403 reauthentication_required`) |
| Q85 | «Probar destino» es un evento `is_test` con `destination_id` y sin regla ni tipo (`CHECK`); el catálogo sigue en 8 tipos; 1 prueba por minuto por destino |
| Q86 | Revisión, sin decisión de producto: auditoría append-only con `REVOKE` y trigger; `delivery_status` `pending`/`sent`/`failed`/`skipped`; `GET …/destinations/options` para `alerts:configure`; `url` opcional en `PUT`; `activate`; rotación ordenada con lock y `key_id`; `422` sin `input`; cifrado en `vaaet_api.platform` |
| Q87 | Segunda revisión, sin decisión de producto: cambiar `name` o `provider` exige `url`; reautenticación `204`/`403 reauthentication_failed`, con CSRF, abierta a toda sesión y fijada también por login y cambio de contraseña; `destination_id` del evento copiado al crearlo; `delivery_error_code`; rotación con `--to` y lock bloqueante; variables `VAAET_ALERT_DESTINATIONS_PUBLIC_KEY_FILE` y `VAAET_ALERT_DESTINATIONS_PRIVATE_KEYS_DIR`. Supuestos por defecto, confirmados el 2026-12-12 (ADR-0057 §3): 1 prueba por minuto, `key_id` de 8 bytes y nombre `^[a-z0-9_]+$` de hasta 40 caracteres |

## Fase 1 — ADR

- [x] ADR-0055 «Destinos de alertas gestionados desde la web con cifrado de sobre sellado» (Q72–Q81). Reemplaza en parte ADR-0054 §5 (secreto montado) y precisa ADR-0051 §8 (dependencias aprobadas).
- [x] Fila y notas de estado en `docs/adr/README.md` (0054).

## Fase 2 — Documentos

- [x] `docs/roles.md` §5: permiso `alert_destinations:manage` (sólo `super_admin`).
- [x] `docs/application-architecture.md` §4 y §7: pestaña de destinos, cifrado, endpoints `GET/POST /api/v1/alerts/destinations`, `PUT …/{id}`, `POST …/{id}/test`, `POST …/{id}/deactivate`.
- [x] `docs/data-model.md`: `alert_destinations`, `alert_destination_changes` (hoy `secret_changes`, ADR-0056), FK desde `alert_rules`.
- [x] `docs/design.md`: pestaña «Destinos» y `AlertDestinationForm` con token de sólo escritura.
- [x] `docs/prd.md` HU-08 y `docs/testing.md`: pruebas de cifrado (la API no puede descifrar), token nunca devuelto, permiso, auditoría y validación de hosts.
- [x] `docs/governance/third-party-licenses.md`: `pynacl`.
- [x] `docs/stack.md`: PyNaCl en el backend.
- [x] Runbook AWS: los secretos montados pasan a ser las claves del sobre (pública en la API, privada en el worker), no las URLs.
- [x] `GLOSSARY.md` y `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `api-engineering-python-ts`, `auth-accounts-passwords-authorization-python-ts` (permiso nuevo), `django-web-architecture-patterns-python`, `observability-reliability-python-ts`, `react-interface-engineering`, `ux-laws-react`, `web-compliance-readiness`, `python-engineering/references/api-edge.md` y `docker-production-containers` (secretos).

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] `T12` (#69: tablas y FK), `T20` (#77: permiso en el catálogo y aprobación de `pynacl`), `T23` (#80: endpoints, cifrado, auditoría), `T25` (#82: descifrado en el worker), `T33` (#90: pestaña y formulario), `T37` (#94: E2E de `super_admin`), `T38`/`T39` (#95/#96: claves como secretos) y `SPEC-06` (#51).

Al terminar cada fase me detengo para que la revises.
