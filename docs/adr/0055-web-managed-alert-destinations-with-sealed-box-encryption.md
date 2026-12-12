# ADR-0055 — Destinos de alertas gestionados desde la web con cifrado de sobre sellado

- Estado: Aceptada (implementación pendiente desde `SPEC-06`: `T12`, `T20`, `T23`, `T25`, `T33`, `T37`, `T38` y `T39`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Complementa: ADR-0046 §3 (catálogo de permisos), ADR-0049 (SPA y API) y ADR-0053 §3 (envío desde el worker).
- Reemplaza en parte, sin modificar el archivo, ADR-0054 §5 y lo que de él se deriva:
  - los destinos como secreto montado, «nunca en la base» y «configuración de despliegue, no una acción de la UI»;
  - la regla que guarda el nombre del destino: ahora es una FK;
  - en Motivos, «ninguna credencial pasa por la base, los backups o la API»;
  - en Consecuencias, «cambiar un destino exige redesplegar».

  Se mantienen los hosts permitidos, el transporte sin redirecciones y el mapeo de audiencias. Las URLs sí quedan en la base, pero cifradas; los backups contienen sólo texto cifrado.
- Precisa:
  - ADR-0049 §6 y ADR-0051 §2: superficie de `auth`, con `POST /api/v1/auth/reauthenticate` (§1 de este ADR).
  - ADR-0053 §6: `alert_destination_changes` es append-only aun con `vaaet_app_runtime_role` (§3 de este ADR).
  - ADR-0054 §4: `alert_events` suma `destination_id`, `delivery_error_code` y los valores de `delivery_status` (§5 y §6 de este ADR).
  - ADR-0051 §8: dependencias aprobadas, con `pynacl`.

## Contexto

ADR-0054 §5 carga cada **Destino de alertas** como un secreto montado: cambiar un canal exige acceso al servidor. Se decidió gestionarlos desde la web. El problema es que esas URLs son credenciales (la de Telegram incluye el token del bot) y no pueden quedar legibles en la base, en los backups, en respuestas de la API ni en logs. El plan está en [`2026-12-12-alert-destinations-web-plan.md`](../plans/2026-12-12-alert-destinations-web-plan.md).

## Opciones consideradas

1. **Gestión desde la SPA, sólo `super_admin`, con cifrado de sobre sellado** *(elegida)*.
2. Cifrado simétrico (`cryptography.Fernet`) con la misma clave en la API y el worker. Se descartó porque un compromiso de la API expondría todos los tokens.
3. Gestión desde el admin de Django en `/ops/`. Se descartó porque queda fuera del diseño de la SPA, del contrato OpenAPI y de las pruebas E2E.
4. Permitir que `admin` gestione destinos. Se descartó porque cualquier cuenta `admin` podría redirigir las alertas.
5. Destinos que la web propone y que se aprueban con un comando del worker. Se descartó porque vuelve a exigir acceso al servidor para cada cambio.
6. Mantener el secreto montado (ADR-0054 §5). Se descartó por decisión de producto.

## Decisión

### 1. Pantalla, permiso y reautenticación

- La gestión está en la pestaña «Destinos» de `/alerts`, visible sólo con el permiso nuevo `alert_destinations:manage`, que tiene únicamente `super_admin`.
- `admin` sigue gestionando reglas (`alerts:configure`) y elige el destino en un selector, sin ver ni cargar tokens.
- Endpoints:

| Endpoint | Permiso |
|---|---|
| `GET /api/v1/alerts/destinations/options`: sólo id, nombre y estado, para el selector de reglas | `alerts:configure` |
| `GET /api/v1/alerts/destinations`: nombre, proveedor, pista, estado y fecha del último cambio | `alert_destinations:manage` |
| `POST /api/v1/alerts/destinations` | `alert_destinations:manage` + reautenticación |
| `PUT /api/v1/alerts/destinations/{id}`: la `url` es opcional sólo si `name` y `provider` no cambian; si cambia alguno sin `url`, `422`, porque el texto cifrado los liga (§2) | `alert_destinations:manage` + reautenticación |
| `POST /api/v1/alerts/destinations/{id}/deactivate` y `…/{id}/activate` | `alert_destinations:manage` + reautenticación |
| `POST /api/v1/alerts/destinations/{id}/test` (`202`) | `alert_destinations:manage` |

- **Reautenticación reciente**:
  - Las acciones marcadas exigen que `super_admin` haya confirmado su contraseña en los últimos 5 minutos. Si no, la API responde `403` con `code = "reauthentication_required"` y la web la pide.
  - `POST /api/v1/auth/reauthenticate` recibe la contraseña y la verifica con el mismo service y el mismo bloqueo por fallos de `django-axes` que el login.
    - Con éxito responde `204` y guarda `reauthenticated_at` en la **Sesión de acceso**, sin rotarla ni cambiar el rol.
    - Con contraseña incorrecta o cuenta bloqueada responde igual, `403` con `code = "reauthentication_failed"`. No usa `401`, para que la SPA no cierre la sesión, ni revela el bloqueo.
    - Exige CSRF y `Origin`, como el resto de las mutaciones (ADR-0051 §2), y está abierto a toda sesión válida, como `/account`.
  - El login y el cambio de contraseña también fijan `reauthenticated_at`, porque acaban de verificar la contraseña.

### 2. Cifrado de sobre sellado

- El texto cifrado es un JSON canónico `{"name", "provider", "url"}`, cifrado con `SealedBox` de PyNaCl (X25519 + XSalsa20-Poly1305).
- La API tiene sólo la **clave pública**: cifra al guardar y no puede descifrar. Si su configuración recibe una clave privada, la API no arranca.
- El worker tiene la **clave privada** y descifra sólo en memoria, al enviar. Después verifica que `name` y `provider` coincidan con la fila; así un texto cifrado copiado de otra fila no se acepta.
- Las claves son archivos montados: la pública en `api` (`VAAET_ALERT_DESTINATIONS_PUBLIC_KEY_FILE`) y las privadas sólo en `worker`, una por archivo en `VAAET_ALERT_DESTINATIONS_PRIVATE_KEYS_DIR`. Nunca van a la base, a Git ni a respuestas.
- El cifrado y el descifrado viven en `vaaet_api.platform` (sin Django, ADR-0053 §3). No van en `vaaet-persistence`.
- La clave privada se respalda fuera de la base y fuera del servidor, igual que los demás secretos del runbook.

### 3. Datos

- `vaaet_app.alert_destinations`:
  - nombre único y proveedor (`telegram`, `discord` o `slack`);
  - texto cifrado (`BYTEA`) y `key_id`: los primeros 8 bytes, en hexadecimal, del SHA-256 de la clave pública usada;
  - pista pública (§4), `is_active`, autor y fechas.
- `vaaet_app.alert_rules.destination_id`: FK con `ON DELETE RESTRICT`. Un destino en uso no se borra, se desactiva.
- `vaaet_app.alert_destination_changes`:
  - Registra quién, cuándo, la acción, el nombre, el proveedor y la pista. Nunca la URL.
  - Acciones: `create`, `update`, `deactivate`, `activate`, `test` y `rotate`.
  - Es append-only aun para `vaaet_app_runtime_role`:
    - `REVOKE UPDATE, DELETE, TRUNCATE`;
    - un trigger `BEFORE UPDATE OR DELETE` que falla;
    - los privilegios por defecto de `T12` no se los restituyen.
  - Es una auditoría de buena fe: una API comprometida puede insertar filas falsas, pero no borrar ni editar las existentes.

### 4. Lo que la web muestra

- La URL es de sólo escritura: ninguna respuesta la devuelve, ni siquiera a `super_admin`. Para cambiarla se reemplaza entera.
- La **pista** es un dato no secreto, distinto por proveedor:

| Proveedor | Pista |
|---|---|
| Telegram | id numérico del bot y `chat_id` |
| Discord | id del webhook |
| Slack | ids de workspace y canal (`T…/B…`) |

  Nunca muestra caracteres del token.
- La URL no aparece en logs, errores RFC 9457, eventos SSE ni `NOTIFY`:
  - el manejador de `422` descarta `input` y `ctx` de los errores de validación;
  - el envío registra sólo la clase de error y el código HTTP, nunca `str(exc)` ni `.url`;
  - los logs de Caddy y de la API no registran cuerpos de request de estos endpoints.

### 5. Validación y envío

- **Al guardar.** Antes de cifrar, la API valida:
  - hosts `api.telegram.org`, `discord.com` o `hooks.slack.com`;
  - `https` y puerto 443;
  - host tomado de la URL parseada;
  - sin credenciales embebidas;
  - proveedor coincidente con el host.
- **Al enviar.** El worker resuelve el destino, su `is_active` y su texto cifrado en la misma transacción en la que toma el evento `pending` con `FOR UPDATE SKIP LOCKED`. Después descifra, verifica la fila, revalida la URL y envía sin seguir redirecciones (ADR-0054 §5).
- **Riesgo DNS aceptado.** Como ADR-0054 §5 retiró el chequeo DNS, queda aceptado el riesgo de *DNS rebinding* sobre esos tres dominios.
- El destino de un evento es su `destination_id`, copiado de la regla al crear el evento. Cambiar el destino de una regla no redirige eventos ya creados.
- Si un `PUT` o una desactivación ocurren mientras el envío está en curso (hasta 30 s), ese envío sale al destino leído al tomarlo. Se acepta.
- **`delivery_status`** toma los valores `pending`, `sent`, `failed` y `skipped`:
  - `failed` guarda en `delivery_error_code` un código genérico: `destination_undecryptable`, `destination_invalid` o `provider_error`;
  - con destino inactivo, el evento pasa a `skipped` y queda sólo en la web;
  - un error de un destino nunca aborta el ciclo ni el resto de los `pending`.

### 6. Probar un destino

- `alert_events` suma `destination_id`.
- Sólo si `is_test` es verdadero, `rule_id` y `alert_type` pueden ser nulos. Un `CHECK` lo hace cumplir, así que el **Catálogo de alertas** sigue cerrado en 8 tipos.
- Cada prueba tiene su propio `dedup_key`.
- Hay una prueba por minuto por destino como máximo (`429`). Si el destino está inactivo, `409`.
- En el historial y en el topic SSE `alerts`, una prueba sin regla se muestra como «Prueba de destino» con el nombre del destino.
- El resultado visible es `delivery_status`, nunca el cuerpo de la respuesta del proveedor.

### 7. Rotación de claves

- La API no puede re-cifrar. La rotación la hace el worker con `python -m vaaet_api.worker rotate-destination-key --to <key_id>`.
- El worker deriva la clave pública de cada privada montada y, al arrancar, arma el mapa `key_id → clave privada`. `--to` elige la clave de destino entre las montadas.
- Orden obligatorio:
  1. Montar la privada nueva en el worker (acepta ambas).
  2. Cambiar la pública de la API.
  3. Ejecutar la rotación.
  4. Retirar la privada vieja.
- El comando toma el advisory lock del **Ciclo de vigilancia** en modo bloqueante (`pg_advisory_lock`); mientras lo tiene, el ciclo sigue usando `pg_try_advisory_lock` y omite sus vueltas.
- El re-cifrado se hace fila por fila con `SELECT … FOR UPDATE` y `UPDATE … WHERE id = :id AND key_id = :old`. Así un `PUT` concurrente no se pisa.
- El comando es idempotente y reanudable: saltea las filas ya rotadas y registra `rotate` en la auditoría. Termina con código distinto de cero si queda alguna fila con la clave vieja.
- **Si se pierde la clave privada:**
  1. Revocar los tokens en Telegram, Discord y Slack.
  2. Generar un par nuevo.
  3. Recargar cada destino desde la web.
  4. Los eventos pendientes terminan en `failed`.

### 8. Dependencia

`pynacl` (Apache-2.0, incluye libsodium con licencia ISC) queda aprobada para `vaaet-app/api`. La agrega `T20` y la usan la API (`T23`) y el worker (`T25`).

## Motivos

- La web permite cambiar canales sin acceso al servidor, que era el pedido.
- Con el sobre sellado, comprometer la API o un backup no alcanza para leer los tokens: hace falta además la clave privada del worker.
- Limitar la gestión a `super_admin`, exigir reautenticación reciente y auditar cada cambio reduce el riesgo de que una sesión o cuenta comprometida redirija las alertas.
- Ligar el texto cifrado a su fila evita intercambiar destinos entre filas.

## Consecuencias

- (+) Agregar o cambiar un canal es una acción de la web, auditada.
- (+) Un compromiso de la API o de un backup no expone los tokens.
- (−) **Riesgo residual aceptado**: una API comprometida no puede leer los tokens, pero sí escribir un destino nuevo que apunte a un canal propio de Telegram, Discord o Slack y redirigir los avisos. La auditoría y la reautenticación lo hacen visible, no imposible.
- (−) Una dependencia nueva (`pynacl`) y un par de claves que generar, montar, respaldar y rotar.
- (−) Perder la clave privada obliga a revocar los tokens y recargar todos los destinos.
- (−) Más superficie: 7 endpoints de destinos, uno de reautenticación y sus pruebas.
