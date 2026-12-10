# Patrones reservados para L4 (no se implementan hoy)

Estos patrones vienen de SKL-DJANGO-ARCH-001 §11 y quedan como referencia para cuando VAAET extraiga su primer servicio interno (disparador de L4 y del JWT interno de [ADR-0049](../../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) §10). Activarlos exige un ADR nuevo con las alternativas descartadas, el costo y el plan de salida. Hasta entonces, `NOTIFY` en la misma transacción + reconciliación desde la base cubre los eventos internos, y `analysis_jobs`/`ops.run_requests` cubren el trabajo asíncrono.

## Extraer un servicio

1. El dominio ya está aislado en L2 (sin imports cruzados; comunicación por `services`).
2. Contrato (API y eventos) y **dueño de los datos**: el servicio nuevo tiene su base o su esquema con su propio rol; el monolito deja de escribir esas tablas.
3. Strangler: el monolito llama al servicio detrás de la misma interfaz `services.py`, con timeout, reintentos acotados sólo si la operación es idempotente, y nunca dentro de una transacción.
4. Django autentica la llamada con un JWT interno de 1–2 min emitido a partir de la sesión (`auth-django-sessions-bff-python-ts`, «JWT reservado»).

El servicio extraído no tiene por qué ser Django.

## Outbox (productor) e inbox (consumidor)

Si un evento no puede perderse y cruza un límite de proceso con broker, se guarda en la misma transacción que el cambio de negocio y un relay lo publica después.

- En VAAET la tabla de outbox sería de **Alembic** (`vaaet_ops`), escrita desde `vaaet_persistence` dentro de la transacción del service, no un modelo de Django: el ORM sólo gobierna `vaaet_web`.
- Relay: tarea con `SELECT … FOR UPDATE SKIP LOCKED` sobre los pendientes, publicación y marca `published_at`; entrega *at-least-once*.
- Inbox: el consumidor registra `(consumer, event_id)` con restricción única en la misma transacción que aplica el efecto; un duplicado no hace nada.
- Limpieza periódica de eventos publicados e inbox según la retención.

## Sagas

Una saga es una secuencia de transacciones locales, cada una con una compensación; no hay rollback global.

| Estilo | Cuándo |
|---|---|
| Orquestada (coordinador con estado y control optimista por `version`) | Flujos con orden claro y estado visible |
| Coreografiada (cada servicio reacciona a eventos) | Pocos pasos y servicios muy autónomos |

Reglas si se adopta: cada paso idempotente con clave `"{saga_id}:{step}"`, llamadas externas fuera de toda transacción, errores transitorios con reintento y backoff, errores permanentes que disparan la compensación en orden inverso, y el estado de la saga en una tabla de Alembic. En VAAET no hay hoy ningún flujo que cruce servicios.
