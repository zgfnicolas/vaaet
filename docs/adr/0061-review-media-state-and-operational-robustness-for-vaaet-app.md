# ADR-0061 — Estado de medios por reserva, concurrencia de revisión y robustez operativa de `vaaet-app`

- Estado: Aceptada (implementación pendiente desde `SPEC-04`, `SPEC-06`, `SPEC-07` y `SPEC-11`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Precisa, sin modificar los archivos:
  - ADR-0044 §6: jobs huérfanos tras un reinicio (este ADR, §8).
  - ADR-0046 §3: permiso `media:delete_accident` (este ADR, §3).
  - ADR-0051 §5: `GET /api/v1/jobs`, cancelación y alcance de `media-check` sobre `hitl/` (este ADR, §4 y §10).
  - ADR-0052 §2: una presentación vigente por ventana en lugar de una sola presentación (este ADR, §4).
  - ADR-0054 §1, §3 y §4: umbral de `hitl_backlog` (reemplaza «> 20 ventanas»), estado del Ciclo de vigilancia, `dedup_key`, cooldown, regla `job_failed` y alertas del Replay (este ADR, §5, §6 y §7).
  - ADR-0056 §3 y ADR-0057 §3: reemplazar la URL siempre rota el `continuity_id` (este ADR, §9).
  - ADR-0058 §2 a §5: estado de medios por reserva, reserva pendiente, retención de un clip con dos ventanas y permiso para borrar el video de un `Accident` (este ADR, §1 a §3).
  - ADR-0060 §2, §3, §7 y §8: Bandeja con presentación temporal, filas de `media_deletions`, Replay sin `alert_events` y Caddy desde `T24` (este ADR, §4, §6, §11 y §12).
  - `RN-02`, `RN-05` y `RN-16`: rotación por reemplazo de URL con la fuente detenida, `Accident` con contexto parcial y retención de un `Accident` corregido (este ADR, §3 y §9).

## Contexto

La cuarta auditoría de coherencia (2026-12-12) revisó ADR-0054 a ADR-0060 con escenarios de borde y encontró decisiones que un implementador tendría que adivinar:

- el estado de los medios vive por job, pero las copias de revisión son por ventana, y la copia diferida no deja rastro si el worker se cae;
- una reserva sin medios nunca vence y cuenta para siempre en `hitl_backlog`;
- el borrado del video de un `Accident` exige un rol, pero los endpoints exigen permisos;
- dos revisores reciben la misma ventana y el segundo falla;
- el Ciclo de vigilancia no guarda cuándo corrió cada tarea ni tiene formato de `dedup_key`;
- las alertas del Replay se envían según un issue y no se envían según otro;
- un stop/start de la demo deja jobs `running` sin regla y dispara alertas falsas;
- Caddy llega en la Fase 4, pero una prueba de la Fase 3 lo necesita.

Las decisiones están en el plan [`2026-12-12-coherence-audit-4-plan.md`](../plans/2026-12-12-coherence-audit-4-plan.md).

## Opciones consideradas

1. Precisar cada hueco en un ADR nuevo, con el mínimo de piezas nuevas *(elegida)*.
2. Dejar los detalles a cada ticket: descartada, porque los mismos huecos cruzan `T12`, `T22`, `T23`, `T24`, `T25`, `T26` y `T39`, y cada uno los resolvería distinto.
3. Columnas mutables de estado en `review_holds`: descartada, porque rompe su carácter append-only.

## Decisión

### 1. Estado de los medios por reserva

- `T12` crea `vaaet_ops.hold_media`, append-only: `prediction_id` (FK a `review_holds`), evento (`copy_done`, `copy_failed`, `deleted`), motivo del borrado (`retention`, `hitl_expired`, `manual`) y momento. La escribe el worker.
- `ops.review_hold_status()` deriva de esa tabla si una reserva tiene medios.
- Al arrancar, el worker reanuda las copias de reservas sin `copy_done` ni `copy_failed`. El Buffer móvil no expulsa un segmento que pertenece a una reserva con copia pendiente.
- La retención opera por ventana (`prediction_id`) para las copias de `hitl/` y por job para `jobs/{id}/`; borrar `jobs/{id}/` por retención no toca las copias de `hitl/`.
- El borrado manual de un job borra también las copias de `hitl/` de sus reservas (salvo las `Accident` sin el permiso de §3) y escribe un evento `deleted` con motivo `manual` por cada `prediction_id`.

### 2. Reserva pendiente y retención de un clip

- Una reserva está **pendiente** si no está validada, no venció y tiene medios. La misma definición rige en `ops.review_inbox_candidates()`, en `hitl_backlog` y en la auditoría de errores silenciosos.
- Una reserva **sin validar** que pierde sus medios (borrado manual o copia fallida) cuenta como **sin respuesta**, igual que la **Evidencia vencida**. Una reserva validada nunca cuenta como sin respuesta: si se valida después de vencer (§4), deja de contar como **Evidencia vencida**.
- La carpeta `jobs/{id}/` de un clip vive lo que viva la más larga de sus retenciones: la general (`VAAET_MEDIA_RETENTION_DAYS`) o la de cualquiera de sus ventanas reservadas. Su motivo es el de la retención que más duró: `hitl_expired` si fue la de una ventana vencida sin validar, y `retention` en otro caso.

### 3. Video de un `Accident`

- Nuevo permiso `media:delete_accident`, sólo para `super_admin`, en el catálogo de `vaaet_api.platform` (`docs/roles.md` §5).
- Una ventana es `Accident` si su etiqueta efectiva (`vaaet_feedback.effective_human_labels`) lo es. La API y el worker lo leen con `ops.review_hold_status()`, que lo calcula sobre la etiqueta efectiva; `vaaet_app_runtime_role` sigue sin acceso a `vaaet_feedback`.
- `DELETE /api/v1/sources/{id}/media` omite esas ventanas salvo que la persona tenga el permiso. `DELETE /api/v1/jobs/{id}/media` sobre un job con un `Accident` responde `403` sin el permiso.
- Si un `Accident` se corrige a otra etiqueta, pierde la retención indefinida y vuelve a la normal, contada desde la corrección (`RN-16`).

### 4. Presentación en la Bandeja y concurrencia

- Cada presentación es una fila de `vaaet_ops.hitl_sample` (ventana, persona, modo y momento); la tabla deja de tener `prediction_id` único.
- `ops.review_inbox_candidates()` (sólo lectura) lista las candidatas y excluye las presentadas hace menos de 15 min y sin validar. Pasado ese plazo, la ventana se puede presentar de nuevo.
- Presentar es atómico: `ops.claim_review_window(mode)`, `SECURITY DEFINER` `VOLATILE`, elige una candidata e inserta la presentación en la misma transacción, con `pg_advisory_xact_lock` por `prediction_id`. `vaaet_reviewer_role` sólo presenta por esa función, sin `INSERT` directo en `hitl_sample`.
- `ops.current_presentation(prediction_id)`, `SECURITY DEFINER` `STABLE`, devuelve a quién se presentó por última vez la ventana, cuándo y si tiene validación efectiva, sin etiqueta ni notas. La usan la validación y `media-check`, con el engine de `vaaet_reviewer_role`.
- `POST /api/v1/hitl/validations` responde `409` con `code = "review_window_taken"` si la ventana ya tiene una validación efectiva o si su última presentación es de otra persona (por ejemplo, porque venció el plazo y se presentó a alguien más). La SPA conserva la nota escrita.
- Una ventana que vence mientras se revisa se puede validar si sus medios siguen.
- `media-check` sobre `/media/hitl/{prediction_id}/` exige, además de `hitl:review`, que la última presentación de esa ventana sea de esa persona; si no, responde `403`. Así ningún revisor recorre ventanas que no se le presentaron.

### 5. Ciclo de vigilancia

- `T12` crea `vaaet_app.watch_state` (`task`, `last_run_at`, `cursor`). Cada tarea periódica (purga diaria, limpieza horaria, `accident_confirmed` desde un instante, tareas diarias de alertas) lee y actualiza su fila.
- `dedup_key` tiene la forma `{alert_type}:{sujeto}:{balde}`: el día UTC para los tipos diarios, el `validation_id` para `accident_confirmed` y el inicio del episodio para `sustained_congestion`.
- La purga corre en una sola transacción. La limpieza borra el archivo y después registra el evento; un archivo ya ausente cuenta como borrado.
- Tras una caída, el ciclo mira como máximo 24 h hacia atrás, salvo `accident_confirmed`, que retoma desde su cursor sin recortarlo: una confirmación humana nunca se pierde.
- El cooldown se cuenta por regla y fuente; en los tipos globales (`hitl_backlog`, `model_drift`, `job_failed`), por regla.
- `hitl_backlog` dispara si hay al menos 20 reservas pendientes y la más antigua tiene más de 24 h. Reemplaza el «> 20 ventanas pendientes hace > 24 h» de ADR-0054 §1.

### 6. Alertas del Replay

- Las alertas del Replay no se escriben en `alert_events`: la API las calcula al servir las trazas precalculadas y las emite por SSE con la marca «demostración», sin destinos ni `dedup_key`.
- No es una tarea periódica de la API: ocurre mientras sirve el stream.

### 7. Regla `job_failed`

- La migración de `T12` siembra la única regla `job_failed` (índice único parcial). No se borra: un trigger `BEFORE DELETE` lo rechaza; se puede desactivar.
- `alert_type = 'job_failed'` si y sólo si `destination_id IS NULL` (`CHECK`).
- Cuenta los clips fallidos tras 3 intentos y los segmentos RTSP/HLS fallidos. Los `expired` no disparan alerta: se ven como métrica por fuente.

### 8. Reinicios y jobs huérfanos

- Un job `running` cuyo heartbeat tiene más de 2 min es huérfano. El worker los reencola al arrancar y en cada ciclo (ADR-0044 §6). No consume intento si el último heartbeat es anterior al arranque actual del worker (la causa fue un reinicio); en otro caso, sí.
- La escritura de telemetría de un job es idempotente con la clave natural y el comprobante de persistencia existentes; un reintento borra antes la carpeta `jobs/{id}/` parcial.
- Durante los 15 min posteriores a un arranque del worker, `stale_data` y `hitl_backlog` no disparan ni avanzan su fila de `watch_state`, para no consumir el balde diario.
- La retención cuenta tiempo de reloj, incluido el tiempo con la instancia detenida.

### 9. Fuentes detenidas, archivadas y reemplazadas

- Al detener o archivar, el job en curso termina, FFmpeg se detiene y el segmento parcial se descarta.
- Reemplazar la URL de una fuente siempre rota el `continuity_id`, esté en marcha o detenida (`RN-02`).
- Las reservas de una fuente archivada siguen en la Bandeja hasta vencer.
- Un `Accident` con «contexto parcial» se puede confirmar sin excepción a `RN-05`: la nota sigue siendo obligatoria y la persona declara qué parte del contexto faltó; la Bandeja lo avisa de forma visible.

### 10. Endpoints de jobs

- `GET /api/v1/jobs` (`sources:manage`): lista paginada; por defecto, los jobs de la persona.
- `POST /api/v1/jobs/{id}/cancel` (`sources:manage`): sólo un job `queued`, que pasa a `cancelled`; otro estado responde `409`.

### 11. Auditoría del borrado y purga

- `media_deletions` (sin FK a `analysis_jobs` ni a `video_sources`, porque la purga borra jobs) registra dos filas append-only: el pedido, que escribe la API al responder `202`, y el resultado (`completed` o `failed`), que escribe el worker.
- `ops.purge_operational_rows()` la ejecuta sólo el worker. La API comparte rol SQL, pero no la invoca; se verifica por prueba y no con un rol aparte.

### 12. Caddy desde `T24`

- `T24` agrega a Compose el servicio `caddy` de desarrollo, que sirve `/media` con `forward_auth` a `media-check`.
- `T39` suma la imagen con la SPA, el TLS de la demo y la prueba de `Range` en frío.

## Motivos

- Un registro append-only por ventana permite reanudar las copias y saber qué evidencia existe sin romper `review_holds`.
- Una sola definición de «pendiente» evita que la Bandeja, la alerta y la auditoría cuenten cosas distintas.
- Los endpoints exigen permisos, nunca roles (ADR-0046 §3).
- Una presentación con plazo resuelve la concurrencia sin colas ni asignaciones.
- El estado persistido del ciclo hace que un reinicio no repita ni salte tareas.
- Las alertas del Replay son una demostración: no deben ocupar la cola real ni llegar a destinos.

## Consecuencias

- (+) Cada escenario de borde de los tickets de la Fase 2 tiene una respuesta definida.
- (+) Un stop/start de la demo no consume intentos ni dispara alertas falsas.
- (−) Suma dos tablas (`hold_media`, `watch_state`), dos funciones (`ops.claim_review_window()`, `ops.current_presentation()`), un permiso y dos endpoints.
- (−) `hitl_sample` deja de impedir por esquema que una ventana se presente dos veces; lo controla `ops.claim_review_window()` con un lock por ventana.
- (−) La exclusividad de la purga en el worker depende del código y de una prueba, no de un privilegio.
