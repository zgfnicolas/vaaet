# ADR-0058 — Almacenamiento y retención de medios

- Estado: Aceptada (implementación pendiente desde `SPEC-07` y `SPEC-11`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Precisa, sin modificar los archivos:
  - ADR-0044 §6 y §9 y ADR-0051 §5: qué escribe el worker en el volumen de medios, cuánto se conserva, quién borra y las variables de §6.
  - ADR-0052 §1: el sorteo del Muestreo ciego ocurre en el worker al cerrar la ventana (§2); `hitl_sample` sigue registrando la presentación en la Bandeja.
  - ADR-0054: el Ciclo de vigilancia suma la limpieza de medios (§4).
  - ADR-0057 §2: en la demo también hay borrado manual antes del teardown (§5).

## Contexto

El worker escribe en el volumen de medios el video H.264 limpio y el JSONL de `FrameOverlay` que la web dibuja sobre `<canvas>` (ADR-0051 §5). Ningún documento fija si se conserva el clip subido además del procesado ni cuánto tiempo se guarda el volumen. En la demo lo resuelve el teardown, pero en desarrollo local el disco crece sin límite. Una cámara RTSP/HLS a 2–4 Mbps genera del orden de 20 a 40 GB por día.

Cada ventana RTSP/HLS de 60 s es un job de `analysis_jobs` (ADR-0044 §6). La Bandeja HITL muestra cada ventana con contexto (`/media/*`) y `RN-05` exige confirmar un `Accident` con contexto temporal. La API registra en `hitl_sample` la ventana recién cuando la presenta, que puede ser horas después de procesarla. El plan está en [`2026-12-12-media-retention-plan.md`](../plans/2026-12-12-media-retention-plan.md).

## Opciones consideradas

1. **Una copia por clip; buffer móvil para RTSP/HLS; el worker reserva al cerrar cada ventana las candidatas a revisión; retención por días con excepción para candidatas y para `Accident`; la API marca y el worker borra** *(elegida)*.
2. Sin video después de procesar. Se descartó porque impide el HUD, la Bandeja HITL y `RN-05`.
3. Borrado sólo manual o por cuota de disco. Se descartó porque el disco crece si nadie limpia o la vida de un clip se vuelve impredecible.
4. Conservar todos los segmentos RTSP/HLS. Se descartó por volumen.
5. Ventanas RTSP/HLS sin video en la Bandeja. Se descartó porque impediría confirmar accidentes de cámaras.
6. La API borra directamente. Se descartó para que la API siga sin escribir en el volumen de medios.

## Decisión

### 1. Qué se guarda

- **Clip subido**: el worker reempaqueta el upload a un MP4 apto para la web (`faststart`), sin recodificar si ya es H.264 compatible, y borra el upload temporal al terminar el job, haya salido bien o mal. Quedan un video y un JSONL por clip, en `jobs/{job_id}/`. No se guarda un original aparte.
- **RTSP/HLS**: un **Buffer móvil** de los últimos 10 min por fuente. Cuando un segmento termina de procesarse y sale del buffer sin reserva (§2), el worker lo borra en ese momento y marca el job con `media_deleted_reason = 'buffer_evicted'`.
- **Replay**: el video de muestra y sus trazas son activos del despliegue y viven fuera de las carpetas que recorre la limpieza; no caducan.
- Las copias reservadas para revisión van en `hitl/{prediction_id}/`, con el mismo permiso que la Bandeja (`hitl:review`, ADR-0051 §5).

### 2. Reserva para revisión

- Al cerrar cada ventana, el worker decide si la **reserva** para la Bandeja HITL:
  - por **triage**, si cumple los criterios objetivos (`accident_rule_triggered`, abstención o `confidence < VAAET_HITL_TRIAGE_CONFIDENCE`);
  - por **muestreo ciego**, si no es priorizada y sale sorteada con `VAAET_HITL_BLIND_RATE` y una semilla registrada (ADR-0052 §1).
- La reserva se registra en `vaaet_ops.review_holds` (append-only): ventana, modo, semilla y momento.
- Para RTSP/HLS, cuando el worker termina de procesar los segmentos de los 2 min siguientes (o la fuente se detiene), copia los de la ventana con su contexto a `hitl/{prediction_id}/`, antes de que salgan del buffer. No bloquea: la copia queda pendiente mientras sigue procesando. Para un clip no hace falta copiar: se conserva el clip entero.
- La API escribe `hitl_sample` al presentar la ventana, como hasta ahora, y elige sólo entre ventanas reservadas que todavía tienen medios.
- **Contexto**: en un clip es el clip entero (hasta 120 s). En RTSP/HLS es lo que exista dentro de ±2 min con el mismo `continuity_id`. Si falta una parte (arranque, corte o detención de la fuente), la Bandeja lo indica como «contexto parcial».

### 3. Retención

| Qué | Cuánto se conserva |
|---|---|
| Telemetría, estados, validaciones, comprobantes, `review_holds` y `hitl_sample` (PostgreSQL) | Siempre; no dependen del video |
| Video y JSONL de un clip, sin ventanas pendientes | `VAAET_MEDIA_RETENTION_DAYS` (7 por defecto) desde que terminó el job |
| Medios de una **ventana pendiente** (reservada y sin Etiqueta validada) | Hasta que se valida, con tope de `VAAET_MEDIA_HITL_MAX_DAYS` (30 por defecto) desde la reserva |
| Medios de una ventana validada como `Accident` | Mientras exista la validación: sólo se borran a mano o con el teardown (`RN-05`) |
| Medios de una ventana validada con otra etiqueta | `VAAET_MEDIA_RETENTION_DAYS` desde la validación |

- **Evidencia vencida**: si se cumple el tope sin validar, se borran los medios y la ventana deja de aparecer en la Bandeja. Cuenta como **sin respuesta**: la auditoría de errores silenciosos informa la tasa de no respuesta junto al desacuerdo, y la alerta `hitl_backlog` (ADR-0054) no cuenta las ventanas vencidas.
- Pedir `/media/*` de algo borrado responde `404`. La web muestra «Video no disponible» y conserva los resultados.
- En la demo AWS la ventana dura como máximo 7 días: el teardown llega antes que el tope de 30.

### 4. Limpieza

- La retención de §3 la aplica el worker en su Ciclo de vigilancia (ADR-0054), como máximo una vez por hora, sin dejar de actualizar `heartbeat_at` si tiene un job en curso.
- La expulsión del buffer (§1) no espera al ciclo: ocurre al terminar cada segmento.
- Cada borrado registra en el job `media_deleted_at` y `media_deleted_reason` (`retention`, `hitl_expired`, `buffer_evicted`, `manual`).

### 5. Borrado manual

- `admin` y `super_admin` (`sources:manage`), con reautenticación reciente:
  - `DELETE /api/v1/jobs/{id}/media` borra los medios de un clip o de una ventana;
  - `DELETE /api/v1/sources/{id}/media` borra todo el video de una fuente.
- La API sólo marca el pedido (`media_delete_requested_at` y `media_delete_requested_by`) y responde `202`; el worker borra en su próximo momento libre. Mientras tanto, la web muestra «Borrando…».
- Si hay ventanas pendientes, la API responde `409` con `code = "media_pending_review"`, salvo que el pedido lleve `?confirm_pending_review=true`. Si el job está `queued` o `running`, responde `409` con `code = "job_running"`.
- Los medios de un `Accident` validado también se pueden borrar a mano, con la misma confirmación.
- Rige también en la demo AWS (precisa ADR-0057 §2).

### 6. Variables

| Variable | Por defecto | Uso |
|---|---|---|
| `VAAET_MEDIA_RETENTION_DAYS` | `7` | Retención de medios sin ventanas pendientes |
| `VAAET_MEDIA_HITL_MAX_DAYS` | `30` | Tope para ventanas pendientes |

Las dos se suman a `.env.example` cuando se implementen (`T39`).

## Motivos

- El upload ya es H.264: guardar «original» y «procesado» duplicaría el mismo contenido.
- Reservar al cerrar la ventana es la única forma de que exista el video de una ventana RTSP/HLS cuando alguien la revise; los criterios de triage son objetivos y el sorteo ciego con semilla es igual de uniforme en el worker que en la API.
- Separar la telemetría del video permite borrar el video sin perder resultados ni comprobantes (`RN-10`).
- Conservar el video de cada `Accident` validado mantiene auditable la confirmación humana (`RN-05`), con un costo de disco despreciable.
- Que el worker sea el único que escribe el volumen evita dar escritura a la API.

## Consecuencias

- (+) El volumen de medios tiene un tamaño acotado en todos los entornos.
- (+) Toda ventana que la Bandeja muestra tiene su video y su contexto.
- (−) Pasados 7 días no se puede volver a ver un clip con el HUD; los resultados siguen en PostgreSQL.
- (−) Una ventana RTSP/HLS no reservada no se puede revisar con video después de salir del buffer.
- (−) Suma una tabla (`review_holds`), cuatro columnas en `analysis_jobs`, dos endpoints, dos variables y una copia diferida por cada ventana RTSP/HLS reservada.
- (−) El borrado manual no es inmediato: tarda hasta que el worker queda libre.
