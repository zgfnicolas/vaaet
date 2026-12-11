# ADR-0052 — Selección HITL persistida y Muestreo ciego como auditoría de errores silenciosos

- Estado: Aceptada (implementación pendiente en `T12` y `T22`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-10
- Decisor: Facundo Nicolás González
- Complementa: ADR-0018 (holdout humano congelado), ADR-0037 (Bandeja HITL web) y ADR-0044 §9 (`VAAET_HITL_BLIND_RATE`)
- Precisa, sin modificar los ADR anteriores: el criterio de selección y el destino del **Muestreo ciego** de ADR-0037 y ADR-0044 §9.

## Contexto

La **Bandeja HITL** combina dos modalidades: **Triage prioritario** (abstención, **Candidato de incidente** o baja confianza) y **Muestreo ciego** (5–10 % de las ventanas). La documentación tenía dos tensiones:

- Un documento describía el Muestreo ciego como «ventanas rutinarias de alta certeza», mientras el glosario lo definía como aleatorio. Filtrar por certeza sesga la muestra justo contra los errores que se quieren detectar.
- Otro documento decía que el Muestreo ciego alimenta el holdout, pero el holdout humano congelado (ADR-0018) se arma con clips completos y se evalúa con bootstrap agrupado; ventanas sueltas romperían esa unidad.

Además, `vaaet_feedback.human_validations` no registra en qué modalidad se revisó cada ventana, ni existe registro de qué ventanas se seleccionaron. Sin eso no se puede medir la tasa de errores silenciosos ni demostrar que la selección no estuvo sesgada.

## Opciones consideradas

1. **Muestreo uniforme persistido, destinado a la auditoría de errores silenciosos** *(elegida)*.
2. Muestreo de alta certeza: descartado por sesgo de selección.
3. Muestreo ciego como fuente del holdout: descartado porque mezcla ventanas sueltas en un holdout de clips completos.

## Decisión

### 1. Selección

- El **Muestreo ciego** elige ventanas con probabilidad uniforme `VAAET_HITL_BLIND_RATE` entre las ventanas **no priorizadas**, sin filtrar por confianza ni por estado.
- Una ventana priorizada nunca entra al Muestreo ciego, y viceversa.
- La selección usa una semilla registrada, así se puede reproducir.

### 2. Persistencia (migración Alembic de `T12`)

- `vaaet_feedback.human_validations.review_mode` (`TEXT NOT NULL`, `CHECK IN ('priority', 'blind', 'lab')`). Las filas existentes quedan como `'lab'`.
- Las validaciones de la Bandeja HITL usan `review_source = 'web'`; el default `'colab'` sigue para el laboratorio.
- Tabla `vaaet_ops.hitl_sample` (append-only): ventana (`prediction_id`), modo (`priority`/`blind`), momento de selección y semilla. Una ventana aparece una sola vez.
- Ambas cosas se escriben por `vaaet-persistence`, append-only y con comprobante en la misma transacción (`RN-09`, `RN-12`, `RN-13`).

### 3. Destino

- Las validaciones `blind` alimentan la **auditoría de errores silenciosos**: la tasa de desacuerdo entre el modelo y la persona en ventanas que el modelo no marcó como dudosas, con su intervalo de confianza.
- El **holdout humano congelado** sigue siendo de clips completos (ADR-0018); el Muestreo ciego no lo alimenta.
- Como toda **Etiqueta validada**, las validaciones `blind` y `priority` pueden entrar a un lote de reentrenamiento a partir de un **Corte de reentrenamiento**, siempre con su comprobante verificado (`RN-09`, `RN-10`). Las ventanas de clips del holdout congelado quedan fuera de ambas selecciones y de todo corte (`RN-07`, ADR-0018).

## Motivos

- La muestra uniforme es la única que estima sin sesgo la tasa de errores fuera del triage.
- Persistir la selección hace la auditoría reproducible y verificable.
- Mantener el holdout por clips conserva la validez del bootstrap agrupado.

## Consecuencias

- (+) La analítica puede separar el desempeño en ventanas priorizadas, ciegas y de laboratorio.
- (+) La selección se puede auditar después del hecho.
- (−) Una columna y una tabla más en `postgres-oltp`, con su migración y sus permisos.
- (−) El holdout humano sigue requiriendo una curaduría de clips aparte del trabajo de la Bandeja.
