---
name: critical-path-testing
description: Diseñar, escribir, revisar y auditar pruebas de VAAET con metodología clásica (tests escritos junto al código, en el mismo PR) y dirigida por riesgo — inventario de comportamientos P0/P1 del proyecto (19 FEATURE_COLS, bundle v3 manifest-first, Accident sólo humano, HITL sin auto-ground-truth, evaluación read-only, comprobantes e idempotencia de persistencia, fidelidad float64, roles y permisos, sesiones, Bandeja HITL ciega, AGPL visible), oráculos independientes, prueba de sensibilidad (control negativo), unitarios con fakes en el borde, integración contra PostgreSQL 17 real (pytest -m postgres), contratos (OpenAPI, bundle, métricas), E2E de recorridos críticos con Playwright, determinismo, honestidad del estado y gates de CI. Usala siempre que se escriba, revise o arregle un test en vaaet-core, vaaet-persistence, vaaet-ml o vaaet-app, se defina qué probar de un ticket, falle CI o se audite la suite, aunque no se diga "testing". Para TDD estricto rojo-verde, la skill tdd.
---

# Testing de funcionalidades críticas en VAAET

Guía operativa para agentes, derivada de SKL-TEST-CRIT-001 v2.1 y adaptada al repo. No reemplaza a [`docs/testing.md`](../../../docs/testing.md) (plan de pruebas y matriz de cambio → suites, fuente canónica), [`AGENTS.md`](../../../AGENTS.md) ni a las guías de cada componente: ante conflicto, mandan ellos.

Regla de oro: **probar lo importante, en la capa correcta, con evidencia de que el test falla ante el defecto que debe detectar.**

Metodología: clásica. Los tests se escriben junto al código del ticket o sobre código existente, en el mismo PR. Si el usuario pide rojo-verde-refactor, usá la skill `tdd`. Skills hermanas: `postgresql-engineering` y `orm-persistence-python` (pruebas de persistencia), `django-web-architecture-patterns-python`, `react-interface-engineering`, `semantic-html-seo-a11y` (accesibilidad), `cicd-github-actions` (gates).

## 0. Antes de escribir tests

1. Leé la fila de la [matriz de cambio](../../../docs/testing.md) que toca el ticket: define las suites obligatorias.
2. Identificá en el inventario (§1.3) qué comportamientos P0/P1 toca el cambio y su **oráculo** (regla `RN-xx`, ADR, contrato, `docs/roles.md`).
3. Elegí la capa más barata que dé evidencia real (§3) y qué dependencias deben ser reales.
4. Escribí qué **no** vas a probar y qué lo cubre (Pyright strict, Ruff, `lint-imports`, otra capa).

Entrega: archivos de test, comandos ejecutados **con su salida real**, prueba de sensibilidad de cada P0 tocado, y estado honesto de cada test (§9.3). Lo que requiere Colab, GPU, Drive, DVC remoto o AWS se reporta como pendiente manual (`needs-human`), nunca como ejecutado.

## 1. Qué es crítico

### 1.1 Prioridad

Riesgo = impacto × probabilidad, ajustado por exposición, datos personales y frecuencia de cambio. Una regla de negocio `RN-xx`, una obligación legal (Ley 25.326, AGPL) o de seguridad es **P0 directo**.

| Prioridad | Política |
|---|---|
| P0 | Checklist §1.2 en las capas que aportan evidencia distinta; prueba de sensibilidad obligatoria; corre en cada PR |
| P1 | Comportamiento principal + fallos previsibles; sensibilidad por muestreo |
| P2 | Sólo con historial de bugs o complejidad real |
| P3 | Sin suite dedicada: tipado, lint, revisión |

### 1.2 Checklist para P0 (sólo lo que aplica)

Camino exitoso · entrada inválida · valores límite · no autenticado · autenticado sin permiso · recurso inexistente · conflicto de estado · solicitud repetida (idempotencia) · fallo de dependencia · concurrencia · efecto persistido · recuperación.

### 1.3 Inventario crítico

El inventario vive en [`docs/testing.md`](../../../docs/testing.md) §"Inventario crítico" (IDs `FEAT-01`, `BUN-01`, `STA-01`, `HITL-01`, `SEED-01`, `EVAL-01`, `PER-01`, `PER-02`, `ROLE-01`, `CONT-01`, `VIS-01` y los planificados `AUTH-01`, `ACC-01`, `SES-01`, `SES-02`, `SES-03`, `CSRF-01`, `WEB-01`, `LOAD-01`, `SSE-01`, `MEDIA-01`, `HITL-02`, `HITL-03`, `HITL-04`, `ALERT-01`, `JOB-01`, `JOB-02`, `MED-01`, `AGPL-01`). Al tocar un comportamiento: citá su ID en el PR, auditá su test (§9.1) y actualizá la fila en el mismo PR. Un comportamiento nuevo P0 entra al inventario antes de mergear.

Sin oráculo claro → declarar la duda y pedir la regla; no inventarla.

## 2. Oráculos y prueba de sensibilidad

- El esperado sale de una regla, contrato, invariante o cálculo hecho a mano; **nunca** de lo que devuelve hoy el código ni del mismo algoritmo reimplementado en el test.
- Si el código difiere del oráculo: no ajustes el test. Clasificá (§9.2); si es un bug, reportalo con el test fallando. Un P0 no pasa a `xfail` ni `skip` sin decisión explícita del usuario (`AGENTS.md`).
- **Prueba de sensibilidad** de cada P0 tocado: introducí localmente el defecto representativo (quitar el chequeo de manifiesto, permitir `Accident` automático, omitir el comprobante, invertir `>=`), corré el test, verificá que falla con un mensaje útil, revertí y anotalo en el PR. Un P0 que sobrevive a su control negativo no cuenta como cobertura.
- Bug en un área crítica → test de regresión que falla antes del fix y pasa después.
- Señales de test débil: sólo `is not None`, sólo "fue llamado", sólo status 200, snapshot sin leer, mock que devuelve exactamente lo esperado.

## 3. Capas

### 3.1 Unitarios (pytest; Vitest en la web)

- Lógica pura del core y del laboratorio con `tmp_path`, `monkeypatch` y **fakes en el borde** (detector, reloj, writer, filesystem, Drive, DVC, widgets). Un mock aísla el borde; no reimplementa la lógica.
- Técnicas: particiones, valores límite, tablas de decisión (estados de tránsito), transiciones prohibidas, invariantes.
- Determinismo: semillas fijas; tiempo con reloj falso inyectado; `TZ` UTC salvo los tests explícitos con `America/Argentina/Buenos_Aires`.
- Python: `pytest.mark.parametrize` para tablas; nombres de test en inglés que describan el comportamiento.

```python
# Forma orientativa: STA-01 (P0) · Oráculo: RN-05
@pytest.mark.parametrize("probabilities", [...])  # incluye el caso límite de mayor confianza
def test_policy_never_emits_accident(probabilities):
    assert classify(probabilities).state != "Accident"
```

### 3.2 Integración con PostgreSQL real

- Siempre PostgreSQL 17 real y migraciones reales (`pytest -m postgres`); nunca SQLite. En CI, el job `postgres-integration` con `VAAET_REQUIRE_POSTGRES_INTEGRATION=1` convierte la ausencia de base en fallo, no en `skip`.
- Por tabla o función crítica: constraints (válido e inválido), permisos por rol, idempotencia (dos veces no duplica), comprobante en la misma transacción, `upgrade`/`downgrade`.
- Concurrencia con **dos conexiones** donde importa (doble validación, doble toma de job).
- Testcontainers es una **propuesta** para levantar la base desde pytest en local (dependencia nueva, requiere aprobación); hoy se usa una instancia desechable y el servicio de CI.
- Detalle de fixtures y patrones: `orm-persistence-python` §9.

### 3.3 API (`vaaet-app/api`, desde `T20`)

- `pytest-django` con el cliente de pruebas (de Ninja, o de Django con `enforce_csrf_checks=True` cuando importan cookies y CSRF) sobre fakes para la lógica del endpoint; integración `postgres` para los efectos.
- Por endpoint protegido: matriz de los 6 roles (`docs/roles.md` §4–§5) generada desde el mapa rol → permisos, sin copiarlo a mano; `401`, `403`, `404`, `409` y errores RFC 9457 con el `type` correcto.
- Verificá el efecto persistido, no sólo el status.

### 3.4 Contratos

- 19 features, bundle v3 y métricas: tests de contrato existentes (`vaaet-core/tests/contracts/`).
- OpenAPI: sin drift entre `contracts/openapi/vaaet-api-v1.json`, la API y el cliente TS (job de CI planificado). schemathesis es propuesta (dependencia nueva).

### 3.5 E2E (Playwright, desde `T30`)

- Sólo recorridos P0, verificando el efecto final: login/logout con revocación, protección por rol, validación HITL ciega (incluido `Accident` con nota y contexto), avisos AGPL antes del primer upload, `noindex` en todas las rutas.
- Locators por rol y label; nunca `waitForTimeout`; `forbidOnly` en CI; `locale: "es-AR"` (la interfaz es sólo en español rioplatense, `SPEC-09`) y `timezoneId: "America/Argentina/Buenos_Aires"` (propuesta de la skill; la zona de visualización es una decisión abierta de `T30`).
- axe sobre las páginas de los recorridos P0 (WCAG 2.2 AA, `docs/design.md` §1, principio 4).
- Endpoints de seed sólo en entornos de test, con un test que verifica que no existen en el perfil `demo`.

### 3.6 Notebooks y repositorio

Auditor de notebooks, AST, Ruff `F821`, paridad y tests de repositorio (`vaaet-ml/tests/repository/`): protegen límites y contexto de agentes. No se reemplazan por E2E.

## 4. Qué no se prueba

Getters, mapeos 1:1 y forwarding (Pyright strict) · métodos privados (se prueban por el contrato público) · internals de SQLAlchemy, pandas, TensorFlow o Ultralytics · descarga de pesos YOLO, GPU, Drive o DVC remoto (manual) · cada combinación de validación en E2E si ya la cubre un unitario · estilos y componentes presentacionales sin lógica.

## 5. No funcionales críticos

| Área | Hoy | Propuesta |
|---|---|---|
| Seguridad | Tests de roles SQL y redacción de secretos en errores | Secret scanning y push protection (ver `github-repository-governance`); tests de sesión, CSRF y headers desde `T20`/`T31` (AUTH-01, SES-01, SES-02, CSRF-01) |
| Accesibilidad | — | axe en E2E de recorridos P0 |
| Rendimiento | HUD < 16 ms por frame (criterio de `SPEC-10`) | Medición manual en la demo; k6 sólo con aprobación y contra la demo propia |
| Equivalencia del detector | Control manual (`RN-15`, `needs-human`) | — |

## 6. Determinismo y aislamiento

- Sin red real en unitarios: lo no simulado falla. Sin credenciales personales ni material SISE ni datos HITL reales (ADR-0037 prohíbe SISE como muestra pública; las fixtures del repo son sintéticas).
- Tests independientes del orden; `pytest-randomly` y Hypothesis son propuestas (dependencias nuevas).
- Estado global restaurado por fixtures; nada persiste entre tests de integración (base desechable o limpieza explícita).

## 7. Configuración

Vigente: `testpaths`, `-v --tb=short` y el marker `postgres` en `vaaet-persistence` y `vaaet-ml`. Propuestas de endurecimiento, cada una con aprobación porque cambian `pyproject.toml`:

```toml
[tool.pytest.ini_options]
addopts = "-ra --strict-markers --strict-config"
xfail_strict = true
markers = [
  "postgres: requires a live PostgreSQL integration database",
  "critical: comportamiento P0 del inventario de docs/testing.md",
]
```

`filterwarnings = ["error"]` sólo después de auditar los warnings actuales de TensorFlow y pandas.

## 8. CI y gates

- Cada PR corre las suites de la matriz de `docs/testing.md`; la selección por rutas nunca saltea la suite crítica del componente tocado.
- Bloquea el merge: un P0 en rojo, un P0 en `skip`/`xfail` sin decisión, un test eliminado o debilitado sin justificación aprobada.
- Mutation testing (mutmut) acotado a módulos P0 es propuesta, nocturna y con aprobación.

## 9. Fallos y honestidad

### 9.1 Auditoría de un test crítico

¿De qué fuente sale el esperado? ¿Qué defecto detecta (comprobado)? ¿Qué implementación incorrecta igual pasaría? ¿Verifica el efecto? ¿Algún mock esconde lo que dice integrar? ¿Corre aislado?

### 9.2 Cuando un test falla, clasificá antes de tocar

Defecto real · expectativa incorrecta (revisar la fuente) · test mal escrito · datos contaminados · entorno · tiempo o concurrencia · cambio intencional (actualizá primero el requisito). No cambies producción para satisfacer un test defectuoso ni el test para ocultar un defecto.

### 9.3 Estados reportables

Diseñado → implementado → ejecutado (con salida) → validado (contrastado con el oráculo) → auditado (sensibilidad hecha). Nunca reportes un estado no alcanzado.

### 9.4 IA escribiendo tests

No inventes APIs, fixtures ni reglas · implementación ≠ especificación · no generes tests en masa, sólo los del inventario · toda reparación de un test muestra original, cambio y causa · simulado ≠ verificado.

## 10. Antipatrones

Cobertura global como meta · esperado copiado de la salida actual · P0 nunca visto fallar · sólo camino feliz · mockear PostgreSQL en tests de persistencia · SQLite · reloj o zona horaria reales · `sleep` · E2E para lo que cubre un unitario · `skip`/`xfail` para obtener verde · reintentos que ocultan flaky · reportar Colab/GPU/Drive/AWS como ejecutados · datos reales de cámaras o HITL en fixtures.

## 11. Definition of Done

- Fila de la matriz de `docs/testing.md` cumplida con salida real de los comandos.
- P0 tocados con oráculo citado, checklist §1.2 aplicado y prueba de sensibilidad anotada en el PR.
- Integración contra PostgreSQL 17 real cuando hay persistencia; E2E sólo para recorridos P0.
- Pendientes manuales listados como `needs-human`.
