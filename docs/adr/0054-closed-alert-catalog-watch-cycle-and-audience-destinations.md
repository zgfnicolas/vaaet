# ADR-0054 — Catálogo cerrado de alertas, ciclo de vigilancia del worker y destinos por audiencia

- Estado: Aceptada (implementación pendiente desde `T12`, `T22`–`T26`, `T29`, `T33`, `T38` y `T39`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Complementa: ADR-0014 (política de incidente), ADR-0044 §6 (worker), ADR-0047 (PSI en el core), ADR-0049 §1 (sin schedulers ni colas externas)
- Precisa, sin modificar los ADR anteriores: ADR-0051 §6 (webhooks) y ADR-0053 §3 (`kind = 'test'`).
- Reemplaza en parte, sin modificar el archivo: ADR-0053 §2 («el worker no tiene credenciales sobre `postgres-olap`»): el worker recibe una credencial que sólo ejecuta una función de lectura (§4). También ADR-0044 §8, que limitaba la lectura de `postgres-olap` a la API.

## Contexto

Las alertas se describían con ejemplos sueltos («por ejemplo, un **Candidato de incidente** o congestión sostenida»). Sin una lista cerrada, `T23` no puede validar las reglas, la UI no sabe qué ofrecer y nadie decide quién recibe qué. Plan en [`2026-12-12-alert-catalog-plan.md`](../plans/2026-12-12-alert-catalog-plan.md).

Al fijar el catálogo aparecieron tres restricciones:

- Cuatro alertas no nacen de un evento puntual (accidente confirmado, datos desactualizados, Bandeja acumulada, deriva). Hay que revisarlas periódicamente, pero la API no corre tareas periódicas (ADR-0049 §1).
- La alerta de datos desactualizados lee el estado del Medallón en `postgres-olap`, y el worker no tiene credenciales ahí (ADR-0053 §2).
- Las URLs de Telegram, Discord y Slack contienen credenciales: la de Telegram incluye el token del bot. Guardarlas en la base las expone en backups y en respuestas de la API.

## Opciones consideradas

1. **Catálogo cerrado, ciclo de vigilancia en el worker y destinos como secreto montado** *(elegida)*.
2. Condiciones libres en JSON: descartada porque no se pueden validar, probar ni explicar a quien recibe el mensaje.
3. Tareas periódicas en la API o un scheduler aparte: descartada porque contradice ADR-0049 §1 y suma un servicio.
4. URLs de destino en `alert_rules`, editables desde la UI: descartada porque guarda credenciales en la base y amplía el riesgo de SSRF.

## Decisión

### 1. Catálogo cerrado

`vaaet_app.alert_rules.alert_type` tiene un `CHECK` sobre estos 8 tipos. El editor sólo ofrece estos tipos y sus umbrales. Sumar un tipo es un cambio de contrato con ADR nuevo.

| # | `alert_type` | Disparo por defecto (umbral configurable) | Audiencia | Severidad | Webhook |
|---|---|---|---|---|---|
| 1 | `incident_candidate` | `accident_rule_triggered` en una **Ventana operativa** | `operator`, `hitl_reviewer` | crítica | sí, siempre |
| 2 | `accident_confirmed` | un `hitl_reviewer` confirma `Accident` (`RN-05`) | `operator`, `admin` | crítica | sí |
| 3 | `sustained_congestion` | `Congested` durante ≥ 10 min en una fuente | `operator` | alta | sí |
| 4 | `source_down` | la fuente no entrega video: Replay ilegible o RTSP/HLS que agota la reconexión | `admin` | alta | sí |
| 5 | `stale_data` | `gold` sin publicar hace > 60 min o corrida Medallón fallida | `data_engineer` | alta | sí |
| 6 | `job_failed` | un análisis falla tras 3 intentos | `admin` | media | no, sólo en la web |
| 7 | `hitl_backlog` | > 20 ventanas de triage pendientes hace > 24 h | `hitl_reviewer` | media | sí, máximo 1 por día |
| 8 | `model_drift` | `PSI > 0,20` en alguna feature, medido una vez por día | `ml_engineer` | media | sí, máximo 1 por día |

Quedan fuera: abstención alta, filas en cuarentena que no bloquean la publicación y caídas de F1, Kappa o ECE (se ven en los tableros). WhatsApp y correo quedan fuera de alcance.

### 2. Mensaje por plantilla

Cada tipo tiene una plantilla fija. `incident_candidate` dice «posible incidente, requiere validación humana» y nunca «accidente»; sólo `accident_confirmed` lo dice (`RN-05`). Todo mensaje lleva fuente, hora, estado y enlace a la web, y nunca imágenes, video, notas HITL ni el pseudónimo de quien revisó. En `incident_candidate` el estado es el publicado (`Congested`) más la marca de candidato: ninguna plantilla publica `Accident` como estado automático (ADR-0014). Las ventanas de un candidato siempre van al Triage prioritario, nunca al Muestreo ciego (ADR-0052), así que el aviso a `hitl_reviewer` no rompe la Bandeja ciega.

### 3. Dónde se evalúa cada alerta

- **API, en el Conector Replay**: 1, 3 y 4.
- **Worker, al procesar clips y segmentos RTSP/HLS**: 1, 3, 4 y 6.
- **Ciclo de vigilancia del worker**: evalúa 2, 5, 7 y 8 y envía los eventos `pending`. Corre cuando el worker está libre y, además, al terminar cada job si pasaron ≥ 60 s desde el último ciclo, para que una cola llena no lo deje sin correr. Si hay un job en curso, espera a que termine (≤ 4 min con clips de ≤ 120 s). La API sigue sin schedulers.
- El ciclo toma `pg_try_advisory_lock`; si no lo obtiene, omite esa vuelta y lo reintenta en la siguiente. El lock es una defensa: la concurrencia del worker sigue siendo 1 (ADR-0044 §6) y no habilita a escalar workers.
- La alerta 8 depende de `T43` (PSI en `vaaet-core`, ADR-0047). El worker calcula el PSI de la telemetría del día de la `model_revision` vigente contra el `drift_reference` de ese bundle, ya validado por `validate_manifest()`. Si el bundle no trae `drift_reference` o la muestra del día no alcanza el mínimo que fija `T43`, no emite alerta y nunca arma una referencia alternativa.

### 4. Datos y privilegios

- `vaaet_app.alert_events` guarda `alert_type`, `is_test` (reemplaza el `kind = 'test'` de ADR-0053 §3), `dedup_key` con `UNIQUE` y `delivery_status`. El ciclo es idempotente: un `dedup_key` repetido no crea otro evento.
- **Alerta 5**: rol nuevo `vaaet_olap_watch_role` en `postgres-olap`, sin `SELECT` sobre ninguna tabla. Sólo ejecuta `ops.read_publication_freshness()`, una función `SECURITY DEFINER` que devuelve la hora de la última publicación de `gold` y el estado de la última corrida, sin mensajes de error ni datos de tránsito. La conexión usa `default_transaction_read_only`. El worker sigue sin escribir en `postgres-olap` ni insertar en `ops.run_requests`.
- **Alertas 2 y 7**: leen `vaaet_feedback` y `vaaet_ops.hitl_sample` mediante funciones `SECURITY DEFINER` de sólo lectura creadas por Alembic en `T12`. La de la alerta 7 devuelve sólo el conteo y la antigüedad, sin `prediction_id` ni modo. La de la alerta 2 devuelve sólo id de la validación, fuente, minuto y momento, sin probabilidades, notas ni pseudónimo.
- Requisitos de todas estas funciones (las tres): `STABLE`, nombres calificados por esquema, `SET search_path = pg_catalog, pg_temp`, propietario sin superusuario ni `CREATEROLE`, en un esquema donde el rol que las ejecuta no puede crear objetos, `REVOKE EXECUTE … FROM PUBLIC` y `GRANT EXECUTE` sólo al rol previsto.
- `vaaet_app_runtime_role` lo comparten la API y el worker, así que la API también puede ejecutar las funciones de las alertas 2 y 7. Se acepta: devuelven sólo los datos mínimos descritos arriba.

### 5. Destinos por audiencia

- Un **Destino de alertas** es un nombre que se asocia a un proveedor (Telegram, Discord o Slack) y una URL. Se carga como secreto montado en el despliegue, nunca en la base, en Git ni en respuestas de la API. La API sólo expone los nombres.
- Destinos sugeridos, uno por audiencia: `operacion`, `revision`, `datos` y `ml`. Cada regla elige el suyo por nombre. Mapeo sugerido: `operator` y `admin` → `operacion`; `hitl_reviewer` → `revision`; `data_engineer` → `datos`; `ml_engineer` → `ml`. Una regla envía a un solo destino: un tipo con dos audiencias (por ejemplo, `incident_candidate` para `operacion` y `revision`) se configura con una regla por destino.
- Sólo se aceptan los hosts `api.telegram.org`, `discord.com` y `hooks.slack.com`, sobre `https` y el puerto 443. El host se valida sobre la URL ya parseada (no por prefijo de texto) y se rechazan las URLs con credenciales embebidas (`usuario@host`). `urllib.request` sigue redirecciones por defecto: el envío usa un manejador que las convierte en error. Esta lista reemplaza el chequeo DNS contra destinos privados que pedían la skill de API y `T23` (ADR-0051 §6 no lo fijaba).
- Cambiar un destino es configuración de despliegue, no una acción de la UI.

## Motivos

- Un catálogo cerrado se puede validar, probar con plantillas y explicar a quien recibe el aviso.
- El worker ya tiene un bucle propio. Sumarle un ciclo corto evita otro servicio y respeta ADR-0049 §1.
- Funciones `SECURITY DEFINER` con datos mínimos, y un rol que sólo puede ejecutarlas, dan al ciclo justo lo que necesita (`RN-12`). Compartir `vaaet_olap_reader_role` le habría dado al worker todo `gold` y la cuarentena.
- Una lista de hosts permitidos es más simple y más segura que validar destinos arbitrarios, y las credenciales quedan fuera de la base.

## Consecuencias

- (+) Cada rol sabe qué avisos recibe y por qué canal; el ruido queda en los tableros.
- (+) Ninguna credencial de destino pasa por la base, los backups o la API.
- (−) Las alertas 2, 5, 7 y 8 pueden demorarse mientras el worker procesa un clip (≤ 4 min para un clip de 2 min). El envío de los `pending` también: un `incident_candidate` del Replay puede tardar hasta lo que dura un job en llegar al chat, aunque en la web se ve al instante.
- (−) Un rol nuevo en `postgres-olap` (`vaaet_olap_watch_role`) y tres funciones `SECURITY DEFINER` que mantener y probar.
- (−) Agregar un destino o un proveedor exige redesplegar, y un tipo de alerta nuevo exige un ADR.
- (−) El worker suma una credencial de lectura sobre `postgres-olap`.
