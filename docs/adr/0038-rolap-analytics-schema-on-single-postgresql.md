# ADR-0038 — Esquema analítico ROLAP (`vaaet_analytics`) sobre instancia única PostgreSQL

- Estado: aceptada
- Fecha: 2026-12-04
- Decisor: Facundo Nicolás González
- Complementa: ADR-0024, ADR-0028 y ADR-0029

## Contexto

El sistema requiere incorporar capacidades de almacenamiento dimensional, procesamiento analítico en línea (OLAP/ROLAP), pipelines de transformación y minería de datos estadística clásica para estudiar patrones viales, calidad cinemática y fiabilidad/deriva de los modelos, además de alimentar el entrenamiento supervisado en el laboratorio de notebooks sin degradar la precisión numérica.

A razón de una **Ventana operativa** por minuto, un año completo de operación continua 24/7 en el puente genera ~525.600 filas (~80 MB en disco), muy por debajo del umbral de 10 millones de filas fijado para evaluar particionamiento. Introducir motores externos de Data Warehouse, servidores de bases de datos adicionales, orquestadores pesados o bases NoSQL separadas añadiría complejidad operativa, costos de infraestructura y riesgo de desincronización sin beneficio técnico medible. Asimismo, serializar filas de entrenamiento en formato JSON hacia el MLP degradaría el tipado contractual (`RN-11`, `RN-13`).

## Opciones consideradas

1. **Instancia única PostgreSQL 14+ (`vaaet-db-v3`) segmentada por esquemas incorporando `vaaet_analytics` (ELT intra-base con vistas materializadas en estrella y ROLAP nativo), `JSONB` acotado a metadatos flexibles y minería estadística clásica en Python sobre `float64`** *(elegida)*.
2. Desplegar servidores separados para OLTP, Data Warehouse columnar externo y motor documental NoSQL sincronizados por ETL externo.
3. Exportar e intercambiar lotes de features hacia el clasificador MLP mediante documentos JSON intermedios.

## Decisión

- Se mantiene **una única instancia PostgreSQL 14+** gobernada exclusivamente por migraciones Alembic en `vaaet-persistence` (`RN-12`), sumando el esquema **`vaaet_analytics`** junto a `vaaet_raw`, `vaaet_ml`, `vaaet_feedback` y `vaaet_ops`.
- Se adopta un flujo **ELT intra-PostgreSQL**: las escrituras transaccionales permanecen en los esquemas OLTP con sus comprobantes (`RN-13`), y la etapa de transformación refresca de forma controlada vistas y vistas materializadas dimensionales en `vaaet_analytics` (`fact_traffic_minute`, `dim_time`, `dim_view_segment`, `dim_model_bundle`).
- Las consultas **ROLAP** se resuelven de forma nativa en PostgreSQL mediante `GROUP BY ROLLUP`, `CUBE` y funciones de ventana consumidas por perfiles de sólo lectura analítica.
- No se incorpora ningún motor NoSQL: las estructuras semi-estructuradas (reglas configurables de alertas con *cooldown* y metadatos de reportes analíticos) emplean columnas `JSONB` validadas dentro de PostgreSQL. Nunca se usa `JSONB` ni JSON para almacenar ni transportar las 19 `FEATURE_COLS` hacia el entrenamiento.
- La minería de datos y auditoría estadística clásica se ejecuta en módulos Python tipados (`scipy`, `statsmodels`, `scikit-learn`) sobre `DataFrame` `float64`, abarcando cuatro bloques canónicos:
  1. descomposición estacional (STL + bandas intercuartílicas IQR);
  2. agrupamiento no supervisado (`K-Means`/`GMM` + proyección PCA 2D);
  3. cadenas de Markov empíricas de transición y tiempos de permanencia;
  4. fiabilidad y **Deriva de covariables** (PSI, test Kolmogorov–Smirnov, ECE, tasa de abstención y Kappa de Cohen frente a **Etiquetas validadas**).
- El traspaso OLTP → entrenamiento preserva de extremo a extremo la cadena sin pérdida: `DOUBLE PRECISION` en PostgreSQL → `DataFrame` tipado (`float64`/enteros) → paquete sellado `typed-csv-v1` o Parquet con `vaaet-training-input-lock-v1` → matriz `numpy.ndarray` `(N, 19)` → `StandardScaler` y Keras.

## Motivos

- Maximiza cohesión y simplicidad operativa (*KISS / YAGNI*) manteniendo garantías ACID, backups unificados y cero duplicación de infraestructura para volúmenes `< 10M` de filas.
- Garantiza paridad numérica `float64` exacta entre producción, analítica y reentrenamiento (`RN-13`).

## Consecuencias

- (+) Cero servidores adicionales de base de datos o NoSQL en `dev` y `demo`.
- (+) Trazabilidad directa entre los cubos ROLAP, los indicadores de deriva y el **Corte de reentrenamiento** consumido por `train_traffic_state_classifier.ipynb` y auditado en `evaluate_models_and_eda.ipynb`.
- (−) La creación efectiva de objetos SQL en `vaaet_analytics` y sus permisos asociados requerirá una futura revisión Alembic explícitamente planificada y aprobada fuera de notebooks.
