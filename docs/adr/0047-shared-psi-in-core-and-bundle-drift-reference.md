# ADR-0047 — PSI compartido en el core y perfil de referencia de deriva en el bundle

- Estado: Aceptada (implementación pendiente en `SPEC-05`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-08
- Decisor: Facundo Nicolás González
- Complementa: ADR-0012, ADR-0017, ADR-0018, ADR-0021, ADR-0027, ADR-0039 y ADR-0044

## Contexto

`SPEC-05` construye en `vaaet_persistence.mining` la auditoría de deriva por PSI y KS para las 19 `FEATURE_COLS`, con alerta `> 0,20`. Hay dos huecos.

1. **Dónde vive el cálculo.** La única implementación de PSI es `vaaet_ml.evaluation.drift._population_stability_index`, que es privada y vive en el laboratorio. `vaaet-persistence` depende sólo del core base y no puede importar `vaaet_ml`. Si cada componente tiene su propia implementación, laboratorio y producción pueden dar números distintos para las mismas entradas.
2. **Contra qué se compara.** `compare_feature_cohorts` compara dos cohortes que arma quien la llama. El contrato del bundle v3 (`docs/ml/model-artifact-contract.md`) no define ninguna distribución de referencia, así que en producción no hay una referencia fija atada a cada `model_revision`.

## Opciones consideradas

**Ubicación del PSI**

1. Módulo de dominio puro en `vaaet-core`, importado por `vaaet_ml` y por `vaaet_persistence` *(elegida)*.
2. Duplicar el algoritmo en `vaaet-persistence` con una prueba de equivalencia. Se descarta porque son dos copias que divergen con el tiempo.
3. Que `vaaet-persistence` importe `vaaet_ml`. Se descarta porque viola la frontera entre componentes de ADR-0021 y ADR-0044.

**Referencia de deriva**

1. Perfil por feature, calculado sobre la partición train real al exportar, guardado como descriptor opcional del manifiesto *(elegida)*.
2. Primeras semanas de producción después de la promoción. Se descarta porque no detecta una deriva que ya existía entre el entrenamiento y el despliegue.
3. Recalcular desde los datos de entrenamiento en cada auditoría. Se descarta porque obliga a producción a leer DVC o los datos de entrenamiento.

## Decisión

### 1. PSI en dos pasos dentro del core

`vaaet-core` agrega un módulo de dominio puro (nombre final en `SPEC-05`; por ejemplo, `vaaet.drift`). Sólo depende de `numpy` y `pandas`, ya presentes en el core base. No importa infraestructura, se ubica en la capa de dominio de ADR-0044 §2 y se agrega a los contratos de import-linter del core. El cálculo se separa en dos funciones públicas:

1. **Construir el perfil** a partir de una serie de referencia:
   - descarte de nulos;
   - `bins = 10` por defecto;
   - cortes internos por cuantiles, deduplicados con `np.unique`: con cuantiles repetidos hay menos bins efectivos;
   - degradación a `centro ± ε` si la referencia es constante;
   - extremos implícitos `−∞` y `+∞`, que no se guardan;
   - proporción de la referencia en cada bin, ya suavizada: `1e-6` sumado a los conteos y luego renormalizado.
2. **Calcular el PSI** de una muestra observada contra un perfil: histograma con los mismos cortes, el mismo suavizado y la misma fórmula. Si la muestra observada queda vacía, devuelve `NaN`; con una referencia vacía, el perfil no se construye.

El resultado es numéricamente idéntico al de `_population_stability_index` para las mismas entradas. Antes del cambio se fija con una prueba de equivalencia. Después, `vaaet_ml.evaluation.drift` y `vaaet_persistence.mining` usan estas funciones y ninguno mantiene otra copia.

### 2. Descriptor `drift_reference` en el manifiesto

La exportación del bundle agrega un descriptor opcional `drift_reference` con:

- versión del contrato del descriptor;
- `feature_schema_version`;
- `bins` solicitados;
- descriptor del training input lock de origen;
- tamaño de la muestra;
- por cada una de las 19 `FEATURE_COLS`, en su orden contractual (`RN-04`), el perfil del paso 1: cortes internos y proporciones suavizadas.

**Origen de los datos**: sólo las features de la partición **train** del lock, con registros reales. Nunca validation, test, el holdout humano congelado (`RN-07`, ADR-0018) ni sintéticos. Un bundle `seed-bootstrap` con supervisión `weak-proxy` también lo trae: el perfil describe las features, no las etiquetas, así que la supervisión débil no lo afecta (ADR-0017).

No incluye filas ni datos crudos: son alrededor de 19 × (9 cortes + 10 proporciones) números.

### 3. Validación e integridad

- `validate_manifest` acepta la ausencia del descriptor.
- Si el descriptor está presente, se rechaza el bundle ante cualquiera de estos casos: versión no soportada, `feature_schema_version` distinta de la del bundle, features distintas de las 19 o en otro orden, cortes no estrictamente crecientes, proporciones que no sean finitas y positivas, proporciones que no sumen 1 dentro de una tolerancia, o cantidad de proporciones distinta de la cantidad de cortes más uno.
- El descriptor no participa de la inferencia ni de `model_revision`. Como el manifiesto no tiene checksum propio, una alteración del descriptor no se detecta en el bundle mismo; su integridad depende del registro DVC con tags inmutables (ADR-0041). Se acepta porque una alteración sólo afecta a la auditoría, no a las predicciones (`RN-06` cubre lo que se deserializa y se infiere).
- Sin descriptor, la auditoría no calcula PSI para ese bundle y lo informa como faltante. Nunca arma una referencia alternativa.

### 4. Sincronización y cierre

El bundle sigue teniendo cuatro archivos. `SPEC-05` no se cierra sin dos cosas:

- `docs/ml/model-artifact-contract.md` documenta el descriptor, como se hizo con `human_holdout` y `training_input_lock`;
- los documentos afectados (`docs/sad.md`, `docs/data-model.md` si cambia algún esquema y `vaaet-core/AGENTS.md`) quedan sincronizados.

La implementación sigue un plan por fases en `docs/plans/`:

1. prueba de equivalencia y módulo del core;
2. migración de `vaaet_ml.evaluation.drift`;
3. descriptor en la exportación y en `validate_manifest`;
4. consumo desde `vaaet_persistence.mining`.

## Motivos

- Laboratorio y producción dan el mismo PSI por construcción, porque comparten el perfil y el cálculo.
- La referencia queda atada para siempre al modelo que se audita, que es contra lo que tiene sentido medir la deriva.
- Sin dependencias nuevas, y sin que la frontera de ADR-0021 se mueva: el core sigue sin importar `vaaet_ml`, la base de datos, DVC ni Drive.
- Unos cientos de números agregados no exponen datos de entrenamiento ni de clips privados.
- El descriptor opcional mantiene válidos los bundles v3 publicados.

## Consecuencias

- (+) Un solo algoritmo de PSI, con una sola prueba de referencia.
- (+) La deriva se puede auditar en producción sin acceso a DVC ni a los datos de entrenamiento.
- (−) La API pública de `vaaet-core` crece, y `vaaet-core` necesita una versión nueva con su entrada en `CHANGELOG.md`.
- (−) Los bundles anteriores al descriptor no tienen auditoría de deriva hasta que se reentrenen o se exporten de nuevo.
- (−) La referencia sale de train y no de la población de producción esperada, de modo que se refleja el sesgo de la muestra de entrenamiento. El informe de deriva lo advierte.
- (−) Una alteración del descriptor se detecta por el registro DVC y no por el bundle mismo.
