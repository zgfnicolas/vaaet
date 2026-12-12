---
name: observability-reliability-python-ts
description: Diseñar, implementar y revisar la observabilidad, la confiabilidad y el rendimiento operativo de VAAET a su escala real (una API Django de un proceso, un worker con cola en PostgreSQL de concurrencia 1, olap-runner, SPA React estática servida por Caddy, demo AWS de una instancia) — logs JSON con logging estándar y correlación por request_id/job_id, nivel por clase de error sobre el mapeo RFC 9457 de ADR-0044, señales operativas leídas de PostgreSQL (analysis_jobs, pipeline_runs, receipts, ops.publication) en lugar de Prometheus, SLIs propuestos del worker en vivo (un segmento de 60 s procesado en menos de 60 s), SLOs de plataforma de contracts/metrics.yml, health live/ready, timeouts y no reintentos de escrituras, backpressure de la cola y de SSE, Cache-Control no-store propuesto para la API autenticada, LRU ROLAP por data_version, presupuestos de rendimiento medidos y qué queda fuera (OpenTelemetry, Prometheus, Redis, CDN, circuit breakers, burn rate) con su disparador. Usala siempre que se agregue o revise logging, manejo de errores en el borde, health checks, métricas, alertas, caché HTTP o en proceso, timeouts, colas, SSE o rendimiento en vaaet-app, vaaet-persistence o la demo, aunque no se diga "observabilidad".
---

# Observabilidad, confiabilidad y rendimiento en VAAET

Guía operativa para agentes. Fusiona y adapta SKL-ARCH-OBS-001 v3.0 (observabilidad y confiabilidad) y la parte aplicable de SKL-WEBPERF-001 v1.0 (rendimiento, resiliencia y caché). La replicación, el sharding y MongoDB de SKL-DDB-001 quedan fuera: VAAET usa una sola instancia PostgreSQL por clúster (ver `postgresql-engineering` §11).

Delegaciones: mapeo de errores HTTP y contrato RFC 9457 en `django-web-architecture-patterns-python` §10 y `api-engineering-python-ts`; healthcheck del contenedor en `docker-production-containers`; timeouts, pool y transacciones SQL en `postgresql-engineering` §8 y `orm-persistence-python`; recursos AWS y CloudWatch en `aws-demo-cloudformation-boto3`; checklist antes de exponer la demo en `production-readiness-audit`; cuánto construir en `pragmatic-engineering-complexity-control`.

Prioridades: integridad de datos (`RN-xx`) → trazabilidad → detección → diagnóstico → recuperación → costo.

## 0. Escala y decisiones vigentes

| Tema | Decisión | Fuente |
|---|---|---|
| Procesos | `api` (Django en uvicorn, **un proceso**), `worker` (cola `vaaet_ops.analysis_jobs`, concurrencia 1), `olap-runner` (ciclo de 60 s, `pg_advisory_lock`), `caddy` (sirve la SPA estática) | ADR-0044 §6, ADR-0049 §9 |
| Logs | `logging` estándar, formateador JSON a stdout, `request_id` por request; un error se loguea una vez, en el handler | ADR-0044 §5 |
| Errores | RFC 9457 con tabla de mapeo exhaustiva y test que la recorre | ADR-0044 §5 |
| Mensajería | `LISTEN/NOTIFY` con señales < 1 KB y SSE en memoria; sin Redis ni broker | ADR-0044 §6 |
| Caché | LRU ROLAP en proceso, TTL 300 s | ADR-0044 §9, `docs/analytics-architecture.md` |
| SLOs de plataforma | `gold_freshness_minutes`, `partial_publications`, `replay_duplicates`, `unexplained_reconciliation_diffs` (valores sólo en el contrato) | `contracts/metrics.yml` |
| Entorno | `dev` Compose local y `demo` EC2 única, encendido manual, ≤ 7 días, audiencia de 2–3 personas | `docs/stack.md`, ADR-0043 |
| Telemetría externa | **No adoptada**: OpenTelemetry, Prometheus, Grafana, Collector, APM | `django-web-architecture-patterns-python` §0 (requieren aprobación) |

Consecuencia: la mayor parte de la observabilidad de VAAET **vive o vivirá en PostgreSQL** (estados de jobs en `analysis_jobs`, planificada en `SPEC-07`; `pipeline_runs`, comprobantes, `ops.publication`, `ops.pipeline_run`). Antes de agregar una herramienta, preguntá qué consulta SQL responde la misma pregunta.

## 1. Reglas duras

1. Secretos, DSN, tokens, cookies, material SISE y datos HITL nunca en logs, eventos SSE, `NOTIFY`, `error_category` ni respuestas de error (`RNF-04`, ADR-0044 §5; datos HITL: `RN-09`..`RN-11`).
2. Cada excepción inesperada se loguea **una vez**, en el borde (handler de la API, bucle del worker, ciclo del runner), con traceback. Las capas intermedias propagan sin loguear.
3. Los errores esperados (422, 401, 403, 404, 409) no son `ERROR`.
4. Toda llamada de red o a la base tiene timeout: `statement_timeout` y `lock_timeout` del perfil, `connect_timeout`, timeout explícito en webhooks salientes.
5. Sin reintentos automáticos de escrituras a PostgreSQL (`vaaet-persistence/AGENTS.md`). Los únicos reintentos permitidos son del worker: hasta 3 intentos por job tras heartbeat vencido (ADR-0044 §6) y hasta 3 envíos de un webhook con tope de 30 s (ADR-0051 §6).
6. Ninguna caída de un componente secundario (webhook, SSE de un cliente, LRU) bloquea la persistencia ni inventa éxito.
7. Rendimiento se afirma con mediciones del perfil y la máquina declarados, nunca con intuición. Una validación manual (GPU, Colab, ensayo AWS) no se reporta como ejecutada si no se ejecutó.
8. Herramientas nuevas de telemetría, alertas o caché distribuida requieren aprobación y, si cambian la arquitectura, ADR.

## 2. Logs

### 2.1 Forma

Un objeto JSON por línea, a stdout. Campos estables:

| Campo | Cuándo |
|---|---|
| `ts` (ISO 8601 UTC), `level`, `logger`, `event`, `message` | siempre |
| `service` (`api`, `worker`, `olap-runner`), `version` (tag o SHA), `env` (`dev`, `demo`) | siempre |
| `request_id` | API, dentro de un request |
| `job_id`, `source_id`, `attempt` | worker |
| `pipeline_run_id`, `model_revision` | escrituras con comprobante, inferencia |
| `sqlstate`, `operation`, `duration_ms` | errores y operaciones de persistencia |
| `status`, `route` (plantilla, no URL), `method` | acceso HTTP |

`event` usa nombres estables `dominio.entidad.acción` (`jobs.segment.completed`, `hitl.validation.persisted`, `olap.publication.failed`); el mensaje humano va aparte.

```python
# vaaet_api/platform/logging.py — forma orientativa; nombres finales en T20.
import contextvars
import json
import logging

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

# Lista blanca: sólo estos campos de `extra` llegan al log (tabla §2.1).
_ALLOWED_EXTRA = frozenset({
    "event", "job_id", "source_id", "attempt", "pipeline_run_id", "model_revision",
    "sqlstate", "operation", "duration_ms", "status", "route", "method",
})


class JsonFormatter(logging.Formatter):
    """Serializa cada registro como una línea JSON con campos permitidos."""

    def __init__(self, *, service: str, version: str, env: str) -> None:
        super().__init__()
        self._static = {"service": service, "version": version, "env": env}

    def format(self, record: logging.LogRecord) -> str:
        extra = {k: v for k, v in vars(record).items() if k in _ALLOWED_EXTRA}
        payload = {
            **extra,  # primero: un `extra` no puede pisar los campos base
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **self._static,
        }
        if (request_id := request_id_var.get()) is not None:
            payload["request_id"] = request_id
        if record.exc_info:
            # Tipo y traceback; el mensaje de una excepción de driver puede
            # contener DSN o valores, por eso se traduce antes (§2.4).
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)
```

Uso: `logger.info("Segment analyzed", extra={"event": "jobs.segment.completed", "job_id": str(job.id), "duration_ms": ms})`. Un campo nuevo se agrega a la lista blanca y a la tabla en el mismo cambio. Sin `structlog` ni `python-json-logger`: agregarlos es una dependencia nueva.

### 2.2 Niveles

| Nivel | Uso en VAAET |
|---|---|
| `DEBUG` | diagnóstico local; apagado en `demo` |
| `INFO` | ciclo de vida (`service.started`, bundle validado con su `model_revision`), jobs completados, publicación OLAP, métricas de escritura (`_log_write_metrics`) |
| `WARNING` | recuperable: job reencolado por heartbeat vencido, webhook fallido, cliente SSE descartado, backlog creciente, 409 repetido (un 409 aislado es `INFO`, §3) |
| `ERROR` | 500, job `failed` tras 3 intentos, publicación OLAP fallida, `DatabaseOperationError` |
| `CRITICAL` | el proceso no puede seguir: settings inválidas, `validate_manifest()` falla, migración pendiente al arrancar |

### 2.3 Correlación

- ADR-0044 fija sólo el `request_id` por request en el log. **Propuesta** para `T20`: aceptar `X-Request-ID` entrante sólo si es un UUID (si no, generar uno), devolverlo en la respuesta y como extensión de problem+json.
- El worker y el runner no tienen request: correlacionan por `job_id`, `pipeline_run_id` y `ops.pipeline_run`. **Propuesta** (requiere decisión en `T20`/`SPEC-07`): guardar el `request_id` que creó el job en `analysis_jobs` para unir subida y procesamiento.
- `contextvars` se propaga a las vistas síncronas que Django corre en hilos bajo ASGI (`sync_to_async` copia el contexto). En threads propios (no permitidos en `vaaet-core`) habría que copiar el contexto.

### 2.4 Redacción

- Redactá en el origen: `SecretStr`, DTOs sin campos sensibles, `safe_sqlstate()` en lugar del mensaje del driver. La URL de un **Destino de alertas** nunca va a un log, ni descifrada en el worker ni en claro en la API: logueá el nombre del destino, el proveedor, la clase de error y el código HTTP; nunca `str(exc)` ni `.url` de `urllib`, ni el cuerpo de los requests de `/alerts/destinations` (ADR-0055 §4).
- La lista blanca del formateador es la defensa principal; además, un test verifica que claves como `password`, `token`, `cookie`, `authorization`, `dsn` o `sessionid` pasadas en `extra` no aparecen en la salida.
- Tracebacks: las excepciones del driver se traducen antes de llegar al handler (`safe_sqlstate()`, `raise … from None` sólo donde se oculta un dato sensible, `django-web-architecture-patterns-python` §10), así el traceback no lleva el mensaje del driver. Nunca se loguean variables locales.
- Logs de acceso de uvicorn: sin query string si puede llevar datos; sin cuerpo nunca.

## 3. Errores en el borde

El mapeo a HTTP es el de ADR-0044 §5. Esta skill sólo agrega cómo se observa cada clase:

| Clase | HTTP | Nivel de log | Señal |
|---|---|---|---|
| Validación, `PersistenceValidationError` | 422 | `INFO` | conteo por `route` |
| Sin sesión / sin permiso | 401 / 403 | `INFO`; `WARNING` si se repite por sesión | eventos de autenticación (`auth-django-sessions-bff-python-ts` §6); un `401` por sesión vencida es normal y lleva a login |
| Inexistente | 404 | `INFO` | — |
| `PersistenceConflictError` | 409 | `INFO` | conteo por `operation` |
| `DatabaseOperationError`, `DatabaseNotConfiguredError` | 503 (`Retry-After`: propuesta) | `ERROR` con `sqlstate` | conteo por `sqlstate` |
| Inesperado | 500 sin detalle | `ERROR` con traceback | conteo; todo 500 es un bug a clasificar |

- El cuerpo nunca lleva stack, SQL, hosts ni rutas de archivos; llevar `request_id` para soporte es parte de la propuesta de §2.3.
- `except Exception: pass` y capturas que devuelven `None` están prohibidas; se captura para traducir, compensar o limpiar.
- El test exhaustivo de ADR-0044 cubre el mapeo; agregá aserciones de nivel de log y de ausencia de internos (§9).

## 4. Señales operativas sin Prometheus

Cada pregunta operativa tiene una fuente; preferí consultas de sólo lectura sobre lo que ya se persiste.

| Pregunta | Fuente | Forma |
|---|---|---|
| ¿El worker está vivo? | `analysis_jobs.heartbeat_at` (planificado, `SPEC-07`) del job `running` | heartbeat cada 15 s; vencido a los 120 s (ADR-0044 §6). Alertar antes, p. ej. a los 30 s, es propuesta |
| ¿La cola se atrasa? | `analysis_jobs` en `queued` | cantidad y antigüedad del más viejo |
| ¿La fuente en vivo llega a tiempo? | duración de jobs de segmento (`started_at`→`completed_at`, nombres finales en `SPEC-07`) | p95 < 60 s (§5) |
| ¿Fallan jobs? | `analysis_jobs` en `failed`, `attempts` | conteo por ventana y categoría |
| ¿Fallan escrituras auditadas? | `pipeline_runs.status = 'failed'`, `error_category` | conteo por `workflow` |
| ¿La capa Oro está fresca? | `ops.publication` (`published_at`) | `now() - published_at ≤ 60 min` (SLO) |
| ¿Hubo publicación parcial o duplicados? | `ops.pipeline_run`, conciliación | SLOs de `contracts/metrics.yml` = 0 |
| ¿Qué modelo sirve? | log `service.started` con `model_revision` (planificado, `T20`); `pipeline_runs.model_revision` | igual a `VAAET_MODEL_REVISION` (planificada; `docs/stack.md`) |
| ¿La base está saturada? | `pg_stat_activity`, `pg_stat_statements` si está habilitado | `postgresql-engineering` §7 y §11.1 |

Estas señales agregadas (sin datos personales) se muestran en el panel de gobernanza de sólo lectura (`/admin/governance`, `governance:view`, sólo `super_admin`; ADR-0051 §3), así no hace falta abrir `psql` en la demo. Mostrarlas también a `admin` exige un permiso nuevo en `roles.md` §5 y un ticket; no uses el prefijo `ops`, que es la Consola `/ops/` de Django.

Métricas de proceso (CPU, RAM del worker durante YOLO): `docker stats` en el ensayo y el log de pico de memoria del job; no se exportan.

## 5. SLIs y SLOs

- **Plataforma (vigentes)**: los cuatro de `contracts/metrics.yml`. Son la fuente única: no los copies a otro documento; citá el `id`.
- **Operativos (propuesta, a decidir en `SPEC-07`/`SPEC-11`)**:
  - Fuente en vivo: proporción de segmentos de 60 s procesados en < 60 s. Si el p95 supera 60 s con concurrencia 1, el backlog crece sin límite: es el SLI que más importa a esta escala. Mide el tiempo de proceso. ADR-0044 §6 fija la latencia del HUD en vivo en la de un segmento (~60 s); cuánto le suma el proceso se mide en `SPEC-07`.
  - Clip subido: tiempo hasta `succeeded` para un clip de duración máxima (≤ 120 s) en el perfil `demo-cpu`, medido en el ensayo.
  - API: proporción de requests no 5xx en la ventana de la presentación.
- Sin burn rate multi-window ni error budget: la demo dura horas, no 30 días. Se revisa si VAAET pasa a operación continua.

## 6. Confiabilidad

### 6.1 Health

- `GET /api/v1/health` en `platform` (decidido en ADR-0051 §5). Sigue como **propuesta** abierta en `django-web-architecture-patterns-python` §12 separar *liveness* (el proceso responde, sin tocar la base) de *readiness* (bundle validado y base alcanzable con timeout corto).
- Respuestas sin hosts, versiones de dependencias ni topología; excluidas del log de acceso.
- El worker y el runner no exponen HTTP: su salud es el heartbeat y el último ciclo exitoso (§4).

### 6.2 Timeouts y reintentos

| Llamada | Timeout | Reintento |
|---|---|---|
| SQL de la API | `statement_timeout`, `lock_timeout` del perfil | no; 503 |
| Consultas ROLAP | `SET LOCAL statement_timeout = '10s'` en `BEGIN READ ONLY` | no |
| Job del worker | heartbeat cada 15 s; vencido a los 120 s | hasta 3 intentos, luego `failed` |
| Webhook saliente | explícito y corto (orientativo: 5 s) | lo envía el worker; hasta 3 intentos con espera exponencial y tope total de 30 s; resultado en `delivery_status` (ADR-0051 §6); sólo a los hosts permitidos y nunca con la URL del destino en logs (ADR-0054 §5) |
| Lectura RTSP/HLS | timeout de conexión y de lectura del conector | reconexión con la IP revalidada (ADR-0056 §4); un hueco > 90 s rota `continuity_id` (`RN-02`). Los logs llevan `source_id` y la URL visible (esquema, host y puerto), nunca la URL completa, su ruta ni el texto de error de OpenCV o FFmpeg |

Un solo nivel de reintento por cadena. Nunca reintentar una escritura que pudo haberse confirmado: la idempotencia está en las claves naturales y los comprobantes (ADR-0030, `RN-13`).

### 6.3 Backpressure y degradación

- **Cola**: concurrencia 1 es una decisión, no un límite a esquivar. Si el backlog de una fuente en vivo crece, se registra `WARNING` y se muestra en `/monitor`; la respuesta es medir y, con ADR, cambiar perfil o concurrencia. No descartar segmentos en silencio: un hueco > 90 s rota la continuidad y descarta el minuto mixto (`RN-02`), y ambos hechos quedan registrados.
- **SSE**: un cliente lento no frena al resto; ring buffer de 900 eventos por fuente; si el cliente queda fuera del buffer, se reconecta con `Last-Event-ID`; cómo se le avisa que perdió eventos (p. ej. un evento de resincronización) es **propuesta** para `T20`.
- **Webhooks**: su falla queda en `delivery_status` del evento de alerta; la alerta ya está persistida.
- **Ciclo de vigilancia** del worker (ADR-0054 §3): logueá inicio, fin y último éxito de cada corrida. Un ciclo que no corre hace más de 5 min es en sí una señal; **propuesta**: mostrarlo en la salud de los servicios de `GET /api/v1/meta/governance` (ADR-0053 §5).
- **Limpieza de medios** (ADR-0058 §3): corre en el Ciclo de vigilancia, como máximo una vez por hora. Logueá cuántos archivos y bytes borró por motivo (`retention`, `hitl_expired`) y el tamaño del volumen `media`; un volumen que crece entre corridas sin altas de clips es una señal.
- **Captura y purga** (ADR-0060 §1 y §5): contá por fuente los segmentos `expired` (el procesamiento no sigue el tiempo real) y logueá cada purga diaria con filas borradas por tabla; un aumento sostenido de `expired` es la señal para bajar la carga, no para agregar hilos.
- **Robustez del worker** (ADR-0061 §1, §5 y §8): logueá cada huérfano reencolado al arrancar, cada copia de `hold_media` reanudada o fallida y el `last_run_at` de cada tarea de `watch_state`; una copia `copy_failed` o una reserva sin medios cuentan como sin respuesta, no como error silencioso.
- **API**: si la base no responde, 503 (agregar `Retry-After` es propuesta); nunca respuestas parciales presentadas como completas. Toda respuesta analítica expone `staleness_seconds` y `quality_status`.
- `Accident`, estados de HITL y permisos nunca se sirven desde un fallback.

### 6.4 Concurrencia

- Inferencia y visión (CPU/GPU) sólo en el worker; nunca en la API ni en el event loop.
- Endpoints con base son `def` (threadpool); el riesgo de 40 hilos frente a un pool chico está en `orm-persistence-python` §2.
- SSE es `async def` y no toca la base de forma bloqueante.

## 7. Caché

| Capa | Regla en VAAET |
|---|---|
| Navegador / Caddy | Assets de Vite con hash: `Cache-Control: public, max-age=31536000, immutable`; `index.html` sin caché (`docker-production-containers`, `references/dockerfiles.md`). Respuestas de `/api/` autenticadas: sin caché compartida |
| API autenticada | **Propuesta** para `T20` (ADR-0044 no fija encabezados de caché): `Cache-Control: no-store` por defecto en sesiones, HITL, fuentes, alertas y auditoría; excepción sólo con diseño explícito |
| API pública | Sólo `/api/v1/meta/compliance` y `/api/v1/health`; caché corta si se justifica |
| LRU ROLAP | En proceso, TTL 300 s. **Propuesta**: incluir `data_version` (de `ops.publication`) en la clave, para que una publicación nueva no sirva resultados viejos. Clave con métrica, dimensiones y filtros validados por la allowlist; nunca con identidad del usuario porque el resultado no depende de ella |
| Base | Índices y la capa Oro (ADR-0039) en lugar de cachés nuevas |
| Redis, CDN, surrogate keys | No aplica (sin Redis por ADR-0044; ADR-0043 no incluye CDN) |

Un dato privado nunca va a una caché compartida. `pickle` nunca se usa para cachear.

## 8. Rendimiento

- Presupuestos medidos, en el perfil y la máquina declarados:
  - Detector: equivalencia y costo por perfil de ejecución (`RN-15`, aceptada y pendiente en `SPEC-12`; ADR-0042; `docs/plans/2026-12-05-detector-efficiency-plan.md`).
  - Demo: RAM pico y tiempo de un clip de duración máxima en `m7i-flex.large` (`production-readiness-audit` §5.7).
  - Escrituras: `_log_write_metrics` registra filas, lotes y duración sin prometer latencias.
- Orden para optimizar: medir dónde se va el tiempo → consultas e índices (`postgresql-engineering` §7) → payload y paginación → caché → perfil de ejecución del detector → infraestructura.
- Reportá p50/p95 y máximo, no promedios, con la cantidad de muestras.
- k6, Locust y pruebas de carga sostenida: **propuesta**. Con 2–3 usuarios, un ensayo guionado de la presentación aporta más que una carga sintética.

## 9. Pruebas

- **Logs**: con `caplog`, un 500 produce exactamente un registro `ERROR` con traceback; ningún registro contiene claves prohibidas ni el DSN de prueba.
- **Errores**: además del test exhaustivo de mapeo, el cuerpo de un 500 y de un 503 no contiene `Traceback`, `SELECT`, `postgresql://` ni rutas (y, si se adopta la propuesta de §2.3, incluye `request_id`).
- **Worker** (unit con reloj y fakes): heartbeat vencido reencola; el tercer intento fallido deja `failed`; un error se loguea una vez.
- **Health**: *liveness* responde sin base; *readiness* falla con bundle inválido o base caída.
- **Caché**: la clave cambia con `data_version`; el TTL vence con reloj inyectado.
- **SSE**: un cliente lento no bloquea a otro; reanudación con `Last-Event-ID`.
- Estas pruebas cuentan para el inventario de `docs/testing.md` cuando cubren un P0.

## 10. Lo que no aplica hoy

| Receta | Por qué no | Disparador |
|---|---|---|
| OpenTelemetry (SDK, auto-instrumentación, Collector) | Tres procesos en una máquina; la correlación por `request_id`/`job_id` alcanza | Más de una instancia de `api` o servicios separados (ADR) |
| Prometheus, Grafana, exemplars | Señales en PostgreSQL (§4); demo efímera | Operación continua |
| Alertas con burn rate, on-call, runbooks de paginación | Encendido manual con el operador presente | Operación continua con SLO declarado |
| Redis, CDN, invalidación por outbox | Sin Redis ni broker (ADR-0044) | Más de una réplica de `api` |
| Circuit breaker, bulkhead, hedging | Sin dependencias externas críticas | Integración con un proveedor crítico |
| Load shedding por instancia | Audiencia de 2–3 personas | Acceso público abierto sostenido |
| Réplicas de lectura, sharding, MongoDB | Una instancia por clúster; NoSQL descartado (`docs/stack.md` §4) | `postgresql-engineering` §11 |
| CloudWatch Logs y agente | ADR-0043 sólo barre grupos de logs en el teardown; agente y retención no están decididos | Si se crea un log group: retención corta y tag (`aws-demo-cloudformation-boto3`) |

## 11. Antipatrones

Logs: texto libre · `print` · la misma excepción logueada en cada capa · 404 o 422 como `ERROR` · DSN, tokens o cookies en logs · payloads completos · URL con query string como campo.

Errores: `except: pass` · causa perdida (`raise … from None` sólo donde se oculta información sensible a propósito) · 200 con `success: false` · stack o SQL al cliente · todo fallo de la base como 500.

Confiabilidad: llamadas sin timeout · reintentar escrituras · varios niveles de reintento · descartar segmentos en silencio · fallback que inventa un estado · health que consulta la base en el *liveness*.

Caché y rendimiento: cachear respuestas autenticadas en una capa compartida · clave sin `data_version` tras una publicación · optimizar sin medir · promedios como única medida.

Herramientas: OpenTelemetry, Prometheus o Redis "por las dudas" · dashboards sin pregunta.

## 12. Definition of Done

- Logs JSON con los campos de §2.1, `event` estable, nivel según §2.2, sin claves prohibidas (test).
- Cada excepción nueva tiene mapeo HTTP, nivel de log y señal (§3).
- Toda llamada nueva de red o base tiene timeout; ninguna escritura se reintenta.
- La pregunta operativa que introduce el cambio tiene fuente en §4.
- Caché con clave, TTL, invalidación y comportamiento ante fallo declarados.
- Afirmaciones de rendimiento con medición, perfil y máquina.
- Propuestas (endpoint de estado, SLIs operativos, `data_version` en la LRU, `request_id` en jobs, `X-Request-ID` en la respuesta, `Retry-After` en 503, `no-store` por defecto, aviso de resincronización SSE) marcadas como tales hasta su aprobación.
