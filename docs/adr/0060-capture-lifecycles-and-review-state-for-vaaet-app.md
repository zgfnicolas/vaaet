# ADR-0060 — Captura continua, ciclos de vida y estado de revisión de `vaaet-app`

- Estado: Aceptada (implementación pendiente desde `SPEC-06`, `SPEC-07` y `SPEC-11`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Precisa, sin modificar los archivos:
  - ADR-0044 §6: captura RTSP/HLS por proceso hijo y estados `cancelled` y `expired` de `analysis_jobs` (§1 y §5).
  - ADR-0051 §5: precisa dónde corre Caddy (ver §8 de este ADR).
  - ADR-0052 §2 y ADR-0058 §2: `hitl_sample` registra la presentación sin semilla (§2).
  - ADR-0053 §6 y ADR-0054 §4: funciones `ops.review_hold_status()` y `ops.review_inbox_candidates()`, purga y lectura de `hitl_backlog` (§2 y §5).
  - ADR-0055 §2 y §3: nombres `VAAET_SECRETS_*` y `destination_id` nulo sólo para `job_failed` (§5 y §6).
  - ADR-0056 §2: estado y baja lógica de `video_sources` (§5).
  - ADR-0057 §1: `VAAET_ENABLE_RTSP_HLS` vale `false` por defecto (§6).
  - ADR-0058 §4 y §5: la limpieza espera al job en curso y el borrado manual se audita (§1 y §3).
  - `RN-02`: precisión por reemplazo de URL; se agregan `RN-16` y `RN-17` (§9).

## Contexto

La tercera auditoría de coherencia (2026-12-12) encontró que ADR-0054 a ADR-0058 dejaron huecos que un implementador no podría resolver sin preguntar:

- con un worker de concurrencia 1, capturar y procesar alternando deja un hueco en cada ventana RTSP/HLS y rota el `continuity_id` todo el tiempo;
- ningún rol puede saber qué ventanas reservadas están validadas ni cuáles conservan su video sin leer `vaaet_feedback`;
- jobs, fuentes y eventos no tienen todos sus estados finales, y las tablas operativas crecen sin purga;
- el borrado manual de video no deja auditoría;
- la documentación de privacidad dice que el video nunca se almacena;
- un interruptor de seguridad de la demo falla en abierto y las variables están dispersas.

Las decisiones están en el plan [`2026-12-12-coherence-audit-3-plan.md`](../plans/2026-12-12-coherence-audit-3-plan.md).

## Decisión

### 1. Captura RTSP/HLS

- FFmpeg corre como **proceso hijo** del worker y graba segmentos de 60 s al **Buffer móvil** sin interrupciones. Por cada segmento se encola un job en la misma cola de `analysis_jobs`; no hay otra cola.
- El worker pasa la URL descifrada a FFmpeg sin ponerla en `argv` (por `stdin` o un archivo temporal `0600` que borra al arrancar el proceso) y redacta el `stderr` de FFmpeg antes de registrarlo (`RN-17`).
- El worker procesa los segmentos en orden, de a uno. `RN-03` rige para el pipeline Python: no hay hilos ni concurrencia interna. La copia diferida de las reservas, la limpieza y el heartbeat se hacen entre segmentos, en el mismo hilo.
- La limpieza del Ciclo de vigilancia espera a que termine el job en curso, como el resto del ciclo (ADR-0054 §3).
- Si el procesamiento va más lento que el tiempo real, un segmento que sale del buffer sin procesarse pasa a `expired` y el `continuity_id` rota (`RN-02`, hueco).
- Límite de capacidad declarado: en CPU, una cámara a la vez.

### 2. Estado de las reservas

- `vaaet_ops.review_holds` suma `job_id` (FK a `analysis_jobs`, `ON DELETE RESTRICT`).
- `T12` crea `ops.review_hold_status()`, función de sólo lectura `SECURITY DEFINER` que devuelve, por reserva: si está validada, si la etiqueta es `Accident`, si tiene medios y si venció. La ejecuta sólo `vaaet_app_runtime_role` (worker y API), que no recibe acceso a `vaaet_feedback`.
- Para no sesgar la revisión ciega, la Bandeja no lee `review_holds` ni `ops.review_hold_status()`. `T12` crea `ops.review_inbox_candidates()`, `SECURITY DEFINER` `STABLE` de sólo lectura con `EXECUTE` sólo para `vaaet_reviewer_role`: devuelve las reservas sin validar, no vencidas y con medios (`prediction_id`, modo y momento), sin semilla ni etiquetas de otras validaciones. `vaaet_reviewer_role` no tiene `SELECT` sobre `review_holds`.
- Las tres funciones de este ADR (`ops.review_hold_status()`, `ops.review_inbox_candidates()` y `ops.purge_operational_rows()`) son `SECURITY DEFINER` con `search_path` fijo, `REVOKE EXECUTE … FROM PUBLIC` y `EXECUTE` sólo para los roles indicados. `ops.review_hold_status()` y `ops.review_inbox_candidates()` son `STABLE`. El propietario de la purga tiene `DELETE` sólo sobre `analysis_jobs` y `alert_events`; ningún rol de aplicación recibe `DELETE` directo.
- `vaaet_ops.hitl_sample` registra sólo la presentación: `prediction_id`, modo (copiado de la reserva) y momento. No guarda semilla: la semilla del sorteo vive en `review_holds`, y la prueba de reproducibilidad (`HITL-04`) se hace sobre esa tabla.
- La alerta `hitl_backlog` cuenta reservas de triage sin validar y no vencidas.
- Las variables `VAAET_HITL_BLIND_RATE` y `VAAET_HITL_TRIAGE_CONFIDENCE` las usa el worker, que reserva (`T25` y `T26`); la Bandeja (`T22`) sólo elige entre reservas.

### 3. Auditoría del borrado de video

- Tabla append-only `vaaet_ops.media_deletions`: quién, cuándo, alcance (`job` o `source` con su id) y si se confirmó con revisiones pendientes. Sin `UPDATE`, `DELETE` ni `TRUNCATE` para ningún rol de aplicación.
- Borrar el video de un `Accident` validado exige `super_admin`, además de la confirmación.

### 4. Privacidad del video retenido

- El video se retiene según ADR-0058 y lo ven quienes tienen `monitor:view` (ADR-0051 §5), porque el monitor es la función central del producto.
- [`data-model.md`](../data-model.md) §6 documenta el volumen de medios (retención, acceso, borrado, Ley 25.326) y el SAD deja de decir que el video nunca se almacena.

### 5. Ciclos de vida y purga

- **Jobs**: `analysis_jobs` suma `cancelled` (la fuente se detuvo, se deshabilitó o se archivó con jobs `queued`) y `expired` (§1).
- **Fuentes**: `video_sources` suma `status` (`active`, `stopped`, `archived`) y `archived_at`. Archivar es la baja: la fuente deja de listarse por defecto, conserva su historia y no se puede volver a arrancar. `secret_changes` registra `archive`.
- **Eventos**: un evento sin webhook (`job_failed`) nace `skipped`. `alert_rules.destination_id` admite `NULL` sólo en reglas de `job_failed`.
- **Purga**: el worker, en el Ciclo de vigilancia, ejecuta `ops.purge_operational_rows()` (`SECURITY DEFINER`) una vez por día. Borra, con más de `VAAET_OPS_RETENTION_DAYS` (90 por defecto), los eventos en estado final (`sent`, `failed`, `skipped`) según `created_at` y, después, los jobs terminados (`succeeded`, `failed`, `cancelled`, `expired`) según `finished_at`. Un job no se borra si tiene reservas (lo filtra con `NOT EXISTS` sobre `review_holds`, sin depender del error del FK) ni si un evento vivo lo referencia. No toca telemetría, validaciones, comprobantes, `review_holds`, `hitl_sample`, `media_deletions` ni `secret_changes`.

### 6. Configuración

- `VAAET_ENABLE_RTSP_HLS` vale `false` por defecto; el entorno de desarrollo lo fija en `true`. La API no arranca si el perfil es `demo` y la variable vale `true`.
- Las variables de ADR-0055 se llaman `VAAET_SECRETS_PUBLIC_KEY_FILE` y `VAAET_SECRETS_PRIVATE_KEYS_DIR`, porque cubren destinos y cámaras.
- El catálogo único de variables `VAAET_*` de `vaaet-app` está en [`docs/stack.md`](../stack.md), con valor por defecto, servicio, ADR y ticket. `.env.example` lo espeja con un bloque comentado de variables planificadas.

### 7. Conector Replay

- Sus ventanas son sintéticas: no se escriben en `traffic_predictions`, no entran a la Bandeja HITL ni a `review_holds`, y sus alertas se muestran con la marca «demostración» sin enviarse a destinos.

### 8. `/media` en todos los entornos

- Caddy está en todos los perfiles de Compose y lo agrega `T39`. El proxy de Vite apunta `/media` a Caddy. `T20` implementa y prueba `media-check` (ADR-0053 §4), `T24` lo consume y `T39` prueba Caddy con `forward_auth` y `Range`.

### 9. Reglas de negocio

- **`RN-02`** (precisión): reemplazar la URL de una fuente RTSP/HLS en marcha también rota el `continuity_id` (ADR-0056 §3). Lo aplica el worker; `vaaet-core` sigue sin conocer URLs.
- **`RN-16`** (nueva), retención de medios: la telemetría, las validaciones y los comprobantes se conservan siempre; el video de una ventana reservada no se borra antes de validarse o de cumplirse su tope, salvo borrado manual auditado; el de un `Accident` validado se conserva.
- **`RN-17`** (nueva), secretos de integraciones: las URLs de destinos de alertas y de cámaras sólo se guardan cifradas con el sobre sellado, y sólo el worker las descifra.

### 10. Orden de tickets

- `T22` no depende de `T25`: se prueba con reservas cargadas como datos de prueba en `review_holds`, como pide ADR-0053.

## Motivos

- Grabar con un proceso externo es la única forma de que una cámara tenga continuidad sin agregar concurrencia al pipeline Python.
- Una función de sólo lectura expone el estado mínimo sin abrir `vaaet_feedback`, igual que las funciones de las alertas.
- Cada acción sensible queda auditada append-only, también el borrado de evidencia.
- Los estados finales y la purga evitan colas que nunca se vacían y tablas que crecen sin límite.
- Un interruptor de seguridad debe fallar cerrado.

## Consecuencias

- (+) Cada pieza de ADR-0054 a ADR-0058 tiene dueño, rol SQL y estado final definidos.
- (+) Las cámaras mantienen continuidad mientras el procesamiento siga el tiempo real.
- (−) Suma una tabla (`media_deletions`), dos funciones `SECURITY DEFINER`, dos estados de job, dos columnas en `video_sources` y una variable.
- (−) Una sola cámara por worker en CPU.
- (−) Las variables de ADR-0055 cambian de nombre antes de implementarse.
