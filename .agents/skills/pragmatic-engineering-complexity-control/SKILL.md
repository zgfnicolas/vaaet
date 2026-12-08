---
name: pragmatic-engineering-complexity-control
description: Decidir cuánto construir en VAAET — evitar sobreingeniería y casos borde absurdos sin caer en sub-ingeniería, y justificar con evidencia la complejidad necesaria. Puertas de una vía propias del proyecto (19 FEATURE_COLS, bundle v3, esquema Alembic, continuity_id/model_revision, HITL append-only, float64, contrato /api/v1), matriz de triage de edge cases con veredicto (cubrir, fail fast, tripwire, ignorar), catálogo de lo que siempre se cubre vs lo absurdo a escala de un proyecto académico de un solo desarrollador, validación en fronteras y fail fast, tripwires con disparador y vencimiento, arreglos manuales con runbook, ADR de complejidad con la plantilla del repo y frases para PRs. Usala siempre que alguien proponga una capa, patrón, abstracción, cola, caché, servicio, flag, configuración, tecnología o dependencia nueva; cuando se discuta "¿y si pasa X?"; al refinar specs/tickets o revisar PRs que agregan complejidad; o cuando se sospeche que algo crítico quedó sin cubrir, aunque no se mencionen YAGNI ni sobreingeniería.
---

# Control de complejidad pragmático — VAAET

Objetivo: la solución más simple que cumple los requisitos reales y deja abierto el cambio futuro. La complejidad se paga todos los días (lectura, tests, docs, onboarding de agentes, superficie de ataque); se acepta sólo con evidencia.

Prioridades: correctitud de datos, reglas `RN-xx` y seguridad (no negociables) → valor entregado hoy → facilidad de cambio → simplicidad → rendimiento según evidencia → generalidad.

Esta skill decide **cuánto** construir. Dónde va (fronteras) lo decide `monorepo-architecture-python-ts`; si está listo para mostrarse, `production-readiness-audit`.

## 0. Escala real del proyecto (no la soñada)

Toda discusión de complejidad parte de estos números, que están en `docs/stack.md` y los ADR:

- 1 desarrollador + agentes AI; audiencia de la demo: 2–3 personas; ventana de demo ≤ 7 días.
- ~525k filas/año de telemetría (~80 MB); una instancia PostgreSQL OLTP y una OLAP.
- 2 entornos (`dev` Compose local, `demo` EC2 única). Sin infraestructura permanente.
- Decisiones anti-sobreingeniería ya tomadas en `docs/stack.md` §4 (sin Airflow/dbt/ClickHouse, sin segundo backend, sin NoSQL, sin WebSockets, sin multi-nube). **Citalas** en lugar de rediscutirlas; reabrir una exige ADR nuevo.

## 1. Modo de trabajo

Ante una propuesta, determiná:

```
PROPUESTA=      qué se agrega (capa, patrón, tecnología, validación, edge case, config)
ORIGEN=         requisito escrito (spec/ticket/RN/ADR) · incidente real · métrica · hipótesis
DOMINIO=        crítico (RN-xx, HITL, permisos, secretos, licencia, costo AWS) · normal · descartable
REVERSIBILIDAD= horas · semanas · migración de datos/contrato/bundle
```

Entregá siempre:
1. **Veredicto**: hacer ahora · versión mínima + tripwire · diferir con disparador · no hacer.
2. **Justificación** en 3–5 líneas nombrando el eje decisivo (§3).
3. Si se hace la versión compleja: **ADR de complejidad** (§6) con evidencia, costo, plan de salida y fecha de revisión.
4. Si se difiere: **disparador medible** y dónde se vigila.
5. Si la propuesta agrega una dependencia, un componente, migración o cambia un contrato: recordá que exige **confirmación explícita y plan** (`AGENTS.md`, "Límites"), aunque el veredicto sea "hacer".

## 2. Puertas de una vía en VAAET

Decidir mal acá cuesta migraciones de datos, re-entrenamientos o romper consumidores. Se diseñan ahora, con ADR y revisión humana:

| Una vía (invertir diseño) | Por qué |
|---|---|
| 19 `FEATURE_COLS`: nombre, orden, semántica (`RN-04`) | cambia el dataset, el modelo y todos los bundles |
| Formato del bundle v3 y validación manifest-first (`RN-06`) | contrato entre laboratorio y serving |
| Estados públicos y política de `Accident` (`RN-05`) | regla de negocio y responsabilidad humana |
| Esquema PostgreSQL publicado (Alembic, `RN-12`) | datos persistidos; las migraciones publicadas son inmutables |
| `continuity_id`, `model_revision`, tags `model/*-vX.Y.Z` (`RN-02`, `RN-07`) | identidad y trazabilidad |
| Tipos `float64` y paquetes tipados (`RN-11`, `RN-13`) | pérdida silenciosa de precisión |
| Contrato HTTP `/api/v1` + RFC 9457 una vez congelado | consumidor `web` y evaluadores |
| Roles RBAC y roles SQL de mínimo privilegio | modelo de permisos |
| Cuenta AWS en plan Free (ADR-0043) | pasar a Paid habilita cargos reales |

| Dos vías (decidir simple, revisar después) |
|---|
| estructura interna de módulos y carpetas dentro de un componente |
| nombres de funciones/clases internas |
| caché de endpoints de minería (ya invalidada por `data_version`) |
| layout de pantallas y componentes de UI |
| scripts operativos de `infra/aws/` mientras el stack sea efímero |
| agregar índices, vistas o jobs que se pueden quitar |

Último momento responsable: decidí lo más tarde posible, pero antes de que no decidir cierre opciones (p. ej. el contrato OpenAPI antes de que `web` dependa de él).

## 3. Matriz de triage de edge cases

Para cada "¿y si…?", evaluá:

| Eje | Pregunta | Señal para cubrirlo |
|---|---|---|
| Origen | ¿lo pide un RN/spec, pasó, o es hipótesis? | requisito o incidente |
| Adversario | ¿alguien puede provocarlo a propósito? (la demo es **pública**) | sí → tratarlo como probable |
| Impacto | ¿qué se pierde? datos HITL, permisos, licencia, dinero AWS, o un reintento | crítico |
| Reversibilidad | ¿se deshace? | no |
| Detectabilidad | ¿me entero cuando pasa? | falla silenciosa (p. ej. `float32` colado) |
| Costo de cubrirlo | ¿un `CHECK`, un `UNIQUE`, un `422`? | barato → casi siempre cubrir |

| Veredicto | Cuándo | Cómo en VAAET |
|---|---|---|
| **Cubrir** | adversario con daño, crítico e irreversible/silencioso, o barato y plausible | constraint en Alembic, validación Pydantic en el borde, transacción con comprobante, idempotencia |
| **Fail fast** | dato inválido que se puede rechazar sin daño | `ValueError`/excepción tipada en core; `422`/`409` RFC 9457 en API; el pipeline no arranca |
| **Tripwire** | raro, detectable, reversible, daño acotado | evento estructurado + conteo + dueño + fecha de revisión (§5) |
| **Ignorar y documentar** | absurdo o imposible por construcción, sin adversario ni daño | una línea en el ADR o comentario; cero código |

Orden de evaluación (el primero que aplica gana): adversario con daño serio → cubrir; crítico e irreversible o silencioso → cubrir; barato y plausible → cubrir; rechazable → fail fast; plausible u observado → tripwire; resto → ignorar.

## 4. Catálogo

### 4.1 Se cubren siempre (parecen raros, no lo son)

| Caso | Solución simple en VAAET |
|---|---|
| doble envío de una validación HITL o de un clip | clave de idempotencia + `UNIQUE`; comprobante transaccional |
| dos alertas concurrentes en la misma ventana de *cooldown* | update condicional atómico en PostgreSQL (no *SELECT-then-INSERT*) |
| corrida OLAP concurrente o caída entre escritura y watermark | `pg_advisory_lock` + publicación atómica (ADR-0039) |
| bundle corrupto, ausente o `latest` | fail fast al arrancar (`RN-06`) |
| `Accident` sin nota o sin contexto revisado | `422` en API y bloqueo en UI (`RN-05`) |
| acceso a un endpoint de otro rol | dependencia RBAC con fallo cerrado `403` |
| upload enorme, larguísimo o de tipo inválido | límites de tamaño/duración y validación en el servidor |
| video VFR, rotado o con códec raro | `inspect_video()` advierte y se registra; no se transforma en silencio (T42) |
| minutos incompletos o huecos de continuidad | `RN-01`/`RN-02`: se descartan o se rota `continuity_id`, nunca se rellenan |
| timeout de Webhook o de R2 | timeout explícito + error claro; reintento sólo si es idempotente |
| fechas | instantes en UTC; zona horaria explícita al mostrar |
| credenciales vencidas en `infra/aws` | mensaje claro que indique `aws login`, sin trazas |

### 4.2 Absurdos a esta escala (no programar; a lo sumo documentar)

| Caso | Por qué no |
|---|---|
| "¿y si mañana migramos a ClickHouse/Kafka/Kubernetes?" | decidido en `docs/stack.md` §4; se reabre con métricas y ADR |
| "¿y si hay 10.000 operadores concurrentes?" | audiencia de 2–3 personas; revisar por disparador medido |
| alta disponibilidad multi-AZ para la demo | demo efímera de una instancia, encendido manual |
| interfaz/puerto con una sola implementación sin frontera ni test que la necesite | `VideoSourcePort` sí se justifica (3 conectores reales); un `RepositoryFactory` para un solo repo, no |
| revalidar en cada función interna lo que el tipo Pydantic ya garantizó | la frontera ya lo hizo |
| código de rescate para un estado imposible (enum propio fuera de rango) | excepción: si pasa, es un bug y debe verse |
| hacer configurable por YAML algo que nunca cambió sin deploy | constante; si empieza a cambiar, recién ahí configuración |
| internacionalización, multi-tenant, temas extra | fuera de alcance de las specs |

## 5. Fronteras, fail fast y tripwires

**Validar en el borde, confiar adentro.** Bordes de VAAET: request HTTP (Pydantic en `vaaet-app/api`), archivo de video (`inspect_video`), bundle (`validate_manifest`), filas leídas de PostgreSQL (tipos explícitos `float64`), variables de entorno (settings al arrancar), respuestas de AWS (`infra/aws`). Adentro, tipos e invariantes.

```python
# Ilustrativo (nombres no existentes en el repo). Interno: el borde ya garantizó el tipo.
# Si el invariante falla, es un bug y debe verse.
def window_speed(features: TrafficFeatures) -> float:
    if features.duration_s <= 0:  # no usar assert: se desactiva con python -O
        raise InvariantError("duration_s debe ser > 0; la frontera debió rechazarlo")
    return features.distance_m / features.duration_s
```

Lo opuesto, a evitar: `float(x or 0)`, `try/except: pass`, valores por defecto que convierten datos corruptos en ceros plausibles. En un sistema de telemetría, un cero inventado es peor que una excepción.

**Tripwire = medir antes de programar.** No agregues `prometheus_client` ni otra dependencia para esto: usá el logging estructurado del componente (`logging` de la librería estándar hoy; `logs.jsonl` del adaptador portable del laboratorio y logs JSON de la API cuando existan, T05 y SPEC-06) con un registro explícito.

```python
# Registro explícito: no se crean tripwires sin dueño, fecha y decisión prevista.
TRIPWIRES: dict[str, dict[str, str]] = {
    "clip_vfr_detected": {
        "owner": "maintainer",  # rol, no nombre propio
        "review_by": "2027-03-01",
        "decision_if_seen": "evaluar normalización previa de FPS en el worker",
    },
}

def tripwire(case: str, **context: object) -> None:
    meta = TRIPWIRES[case]  # KeyError intencional: tripwire sin registro = bug
    logger.warning("tripwire", extra={"case": case, "owner": meta["owner"], **context})
```

Reglas: los `review_by` vencidos se listan en un chequeo que corre en la revisión periódica o en `production-readiness-audit` (no como test que rompe CI por el paso del tiempo, sin relación con el PR en curso); en la fecha, si nunca ocurrió → quitarlo y documentar "ignorado a propósito"; si ocurrió → programarlo con los datos observados.

**Arreglo manual** sólo si hay detección automática, script revisado con `--dry-run` por defecto, transacción, auditoría de quién lo corrió y un umbral de toil que dispare automatizar. En VAAET, cualquier corrección de datos HITL pasa por `vaaet-persistence` y sus comprobantes; nunca SQL suelto contra producción.

## 6. ADR de complejidad

Usá `docs/adr/0000-template.md` (es la plantilla del repo) y actualizá `docs/adr/README.md`. No modifiques ADR aceptados: si cambia la decisión, ADR nuevo que la reemplace. Además de las secciones de la plantilla, el contenido debe responder:

- **Problema actual con evidencia**: métrica, incidente o requisito escrito (spec, RN, ADR). Nada proyectado sin datos.
- **Alternativas simples probadas** y por qué no alcanzan, con números.
- **Costo**: construir + mantener + operar + carga cognitiva para agentes (más reglas, más docs).
- **Una o dos vías**: cuánto cuesta revertir y cómo.
- **Criterios de éxito** medibles y **fecha de revisión**.
- **Plan de salida** si no cumple.
- **Estimación con la cuenta visible** cuando la decisión depende de volumen, latencia o disponibilidad: supuestos numerados y aritmética escrita (como las ~525.600 filas/año de ADR-0038), no sólo el resultado. Las disponibilidades en serie se multiplican: tres componentes al 99 % dan ≈ 97 %.
- **Señal de revisión**: la métrica o el evento que reabre la decisión. Ejemplo de ADR-0044: Uvicorn de un solo proceso "es suficiente para la demo y se revisa si se pasa a producción".

Preguntas de revisión: ¿la evidencia es de hoy? ¿se probó la alternativa simple? ¿lo puede operar una sola persona? ¿qué deja de ser posible? ¿hay fecha para comprobar que valió la pena?

## 7. Señales medibles

Sobreingeniería: interfaces con una implementación sin frontera ni test · capas que sólo pasan datos · configuración que nunca cambió · más de 4–5 saltos para seguir un endpoint simple · funciones que superan `C901 <= 10` de Ruff (ya es un gate) · tecnologías nuevas sin requisito · notebooks que crecen por encima de ~15–20 celdas porque la lógica no bajó a `vaaet-ml/src/` (ADR-0040).

Sub-ingeniería: incidentes repetidos del mismo tipo · arreglos manuales frecuentes · datos corruptos detectados tarde · cambios chicos que rompen cosas lejanas · caminos críticos (HITL, bundle, publicación OLAP) sin test · "lo logueamos" sin dueño ni fecha.

## 8. Filtro antes de escribir código

1. ¿Qué problema concreto y actual resuelve? ¿Dónde está la evidencia (spec, RN, ADR, incidente, métrica)?
2. ¿Es una puerta de una vía (§2)? Si sí, ADR y revisión humana; si no, seguir.
3. ¿Cuál es la solución más simple que funciona hoy (función, constraint, query, test)?
4. ¿El edge case pasa la matriz (§3)? ¿Cubrir, fail fast, tripwire o ignorar?
5. ¿Es duplicación de código o de **conocimiento**? Una regla de negocio duplicada se centraliza al primer duplicado; código parecido espera al tercer caso.
6. ¿Una persona nueva (o un agente sin contexto) lo entiende en 10 minutos?
7. ¿Qué disparador medible haría revisar la decisión y dónde se vigila?

## 9. Frases para PRs y refinamiento

Para frenar sobreingeniería:
- "¿Qué problema de hoy resuelve? ¿Qué spec, RN o métrica lo pide?"
- "Esto ya se descartó en `docs/stack.md` §4; para reabrirlo necesitamos un ADR con evidencia."
- "Esta interfaz tiene una sola implementación y no está en una frontera: inlineémosla hasta el segundo caso."
- "Propongo un tripwire con dueño y fecha en lugar de las 200 líneas para este caso."

Para defender lo que sí se cubre:
- "La demo es pública: esto lo puede provocar cualquiera y toca permisos. No es un caso borde, es un vector."
- "Si falla, corrompe datos HITL en silencio: un constraint cuesta una línea."
- "Cambiar esto después implica migrar datos o re-entrenar: es una puerta de una vía."
- "No es código duplicado, es la misma regla de negocio en dos lugares: se va a desincronizar."

## 10. Antipatrones

Sobreingeniería: abstracciones sin razón · tecnología por currículum · "por si acaso" sin disparador · capas pasamanos · configuración de lo que nunca cambia · generalizar al primer caso · rescatar estados imposibles · revalidar lo que el tipo garantiza · gold plating · parálisis ante casos sin adversario ni daño · reabrir decisiones de `docs/stack.md` §4 sin ADR.

Sub-ingeniería: llamar "absurdo" a algo provocable en una demo pública · operaciones reintentables sin idempotencia · confiar en que "la app valida" sin constraint · YAGNI aplicado a puertas de una vía · "lo arreglo a mano" sin script ni auditoría · fail fast a mitad de una operación sin transacción · duplicar una regla de negocio por respetar la regla de tres.

Referencias conceptuales (para citar en ADR, no para leer en cada tarea): Brooks, *No Silver Bullet*; Ousterhout, *A Philosophy of Software Design*; Fowler, "Yagni"; Metz, "The Wrong Abstraction"; McKinley, "Choose Boring Technology"; King, "Parse, don't validate"; Google SRE Book (toil).
