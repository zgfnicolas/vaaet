---
name: analytics-engineering-bi-python-ts
description: Implementar y revisar la analítica de VAAET según docs/analytics-architecture.md, ADR-0038 y ADR-0039 — modelo dimensional con grano declarado (fct_traffic_minute, fct_model_evaluation_minute), dimensiones conformadas y SCD2 (dim_camera_view, dim_model_bundle), compuertas de calidad, catálogo único contracts/metrics.yml (métricas certificadas, ratios desde numerador y denominador, SLOs, OKRs y guardrails), capa semántica en la API Django con allowlist y metadatos de frescura, módulo de minería clásica vaaet_persistence.mining (SPEC-05: EDA progresivo con chequeo de Simpson, STL + z robusto, Isolation Forest, clustering con estabilidad, cadenas de Markov, PSI/KS, ECE y Kappa) y reglas de storytelling para tableros y notebooks. Delega el runner Medallón a pipes-and-filters-data-engineering-python-ts. Usala siempre que se toque postgres-olap, gold/silver/quarantine, contracts/metrics.yml, consultas analíticas, minería estadística, drift o tableros de /analytics, aunque no se diga "BI".
---

# Ingeniería analítica, BI y minería en VAAET

Guía operativa para agentes, derivada de SKL-BI-001 v2.0 y adaptada al repo. La arquitectura ya está decidida y documentada: **no la rediseñes**. Esta skill explica cómo implementarla sin desviarse.

Fuentes canónicas (ante conflicto, mandan ellas): [`docs/analytics-architecture.md`](../../../docs/analytics-architecture.md), ADR-0038, ADR-0039, ADR-0044 §6, [`contracts/metrics.yml`](../../../contracts/metrics.yml), [`contracts/sources.yml`](../../../contracts/sources.yml), `docs/data-model.md`, issues `SPEC-04` (OLAP), `SPEC-05` (minería), `SPEC-08` (capa semántica y API de minería) y `SPEC-10` (tableros).

Delegaciones:

| Tema | Skill |
|---|---|
| Etapas del runner (extracción con watermark, bronze, silver/quarantine, `gold_v<ts>`, compuertas, swap, retención) | `pipes-and-filters-data-engineering-python-ts` y su `references/medallion-runner.md` |
| DDL, índices, roles `vaaet_olap_*`, Alembic | `postgresql-engineering`, `orm-persistence-python` |
| Endpoints, RFC 9457, permisos `analytics`/`ml_ops` | `django-web-architecture-patterns-python`, `api-engineering-python-ts` |
| Señales y SLOs operativos del runner | `observability-reliability-python-ts` |
| Gráficos y tableros | `react-interface-engineering`, `tailwind-shadcn-design-system`, `docs/design.md` |
| Evaluación del modelo, holdouts, champion–challenger | `ml-lifecycle-tabular-mlp-python` |

Prioridades: correctitud de los datos → trazabilidad → actualidad → simplicidad → rendimiento.

## 0. Estado y alcance

- **Todo es planificado**: `postgres-olap`, `vaaet_persistence.olap`, `vaaet_persistence.mining`, el extra `vaaet-persistence[analytics]` (SciPy, statsmodels, scikit-learn) y la capa semántica llegan con `SPEC-04`, `SPEC-05`, `SPEC-08` y `SPEC-10`. Hoy existe `contracts/metrics.yml` y, en el laboratorio, PSI (`vaaet_ml.evaluation.drift`) y ECE/bootstrap agrupado (`vaaet_ml.metrics`).
- **Escala**: ~525.600 filas/año por fuente (ADR-0038); un solo dominio, sin tenants.
- **Qué no aplica**: `docs/stack.md` §4 y ADR-0039 ya descartan Airflow, dbt Cloud, ClickHouse, Cube y DuckDB. Por criterio de esta skill (escala chica, un solo dominio, sin requerimiento que lo pida) tampoco aplican Dagster, BigQuery, lakehouse, Data Vault, Data Mesh, CDC con Debezium, OpenLineage, multi-tenant con RLS, monedas, reglas de asociación ni RFM. Incorporar cualquiera exige métrica que lo justifique y ADR.
- **Prescriptivo**: no hay experimentos ni evidencia causal; ningún tablero recomienda acciones. Las simulaciones se rotulan como escenarios.

## 1. Reglas duras

1. Ninguna consulta analítica, minería ni extracción pesada contra `postgres-oltp` fuera del extractor del runner (`BEGIN READ ONLY`, `vaaet_olap_extractor_role`).
2. Grano declarado antes de crear o modificar una tabla de hechos; sin joins entre hechos de distinto grano sin agregar primero a un grano común.
3. Una métrica se define **una vez** en `contracts/metrics.yml`; la API la compila desde ahí y ningún tablero, notebook ni endpoint recalcula su fórmula.
4. Ratios y porcentajes se recalculan desde numerador y denominador agregados; nunca se promedian porcentajes ni se suman medidas semiaditivas en el tiempo.
5. Las compuertas críticas bloquean la publicación; los consumidores ven la última versión válida con su antigüedad.
6. Errores técnicos van a `quarantine.telemetry_rejections` con causa; los extremos genuinos se conservan con `is_extreme` y `outlier_score`. Nada se borra en silencio.
7. `float64` de punta a punta (`DOUBLE PRECISION`, `DataFrame float64`), `TIMESTAMPTZ` en UTC y calendario en `America/Argentina/Buenos_Aires` sólo en `dim_time` (`RN-13` para `float64`; zona horaria según `docs/analytics-architecture.md` §2.2).
8. `Accident` nunca aparece como predicción en `gold`; sólo como `validated_state` confirmado por una persona (`RN-05`).
9. Toda salida analítica separa lo **observado** de lo **estimado** y nunca presenta una correlación como causa.

## 2. Modelado dimensional

### 2.1 Antes de una tabla nueva

Respondé por escrito (en el PR o el ticket): proceso de negocio, grano en una frase ("una fila por …"), tipo de hecho (transaccional, snapshot periódico, acumulativo, factless), medidas con su aditividad, dimensiones conformadas que usa y fila nueva en la *bus matrix* de `docs/analytics-architecture.md` §2.2. Si cambia el modelo, el documento se actualiza en el mismo PR.

| Medida | Aditividad | Regla |
|---|---|---|
| `count_*`, `total_vehicles`, `heavy_vehicle_count` | aditiva | suma en cualquier dimensión |
| `avg_speed` | no aditiva | promedio ponderado por vehículos o mediana; nunca promedio de promedios sin peso |
| `heavy_vehicle_ratio`, `congestion_rate_pct`, F1, ECE | no aditiva | recalcular desde numerador y denominador o desde las filas |
| `confidence`, `probability_margin` | no aditiva | distribución (percentiles), no suma |

### 2.2 SCD2

- `dim_camera_view` (clave natural: `continuity_id` y perfil de calibración) y `dim_model_bundle` (clave natural: `model_revision`) son tipo 2: `valid_from`, `valid_to` (`'infinity'` en la vigente), `is_current`.
- La actualización es idempotente y va en una transacción: cerrar la versión cambiada (`attr_hash` distinto y `source_updated_at > valid_from`) e insertar la nueva con `ON CONFLICT DO NOTHING` sobre la surrogate key.
- Los hechos guardan la surrogate key resuelta al cargarlos, o se unen con `hecho.record_time >= valid_from AND hecho.record_time < valid_to`.
- Compuerta: sin solapes ni huecos por clave natural y exactamente una fila vigente.

### 2.3 Calidad

| Dimensión | Compuerta en VAAET | Severidad |
|---|---|---|
| Validez | `float64` finito, `confidence ∈ [0, 1]`, `traffic_state ∈ {0, 1, 2}` | crítica |
| Unicidad | clave del grano declarado | crítica |
| Integridad | cero huérfanos hecho → dimensión | crítica |
| Conciliación | `rows_read = rows_accepted + rows_quarantined` | crítica |
| SCD2 | sin solapes, una vigente | crítica |
| Completitud | minutos esperados por fuente y período frente a los presentes | advertencia: se publica con `quality_status` |
| Razonabilidad | volumen y distribución dentro de bandas robustas (§4) | advertencia |

Una compuerta nueva o un cambio de severidad se decide por su impacto en las decisiones, se documenta en `docs/analytics-architecture.md` y tiene un test que la hace fallar.

## 3. Catálogo de métricas y capa semántica

### 3.1 `contracts/metrics.yml`

- Contiene SLOs de plataforma, dimensiones permitidas y métricas certificadas. Leé el archivo antes de agregar nada: la forma vigente manda sobre cualquier ejemplo genérico.
- Una métrica nueva declara: `id` estable, etiqueta, fórmula (numerador y denominador si es ratio), grano mínimo, dimensiones permitidas, unidad, dirección favorable, dueño (rol de `docs/roles.md`), guardrails, `certified` y `version`, con los nombres de campo que ya usa el archivo. Si la fórmula filtra filas o trata nulos de forma especial, se explica en `notes`.
- Cambiar la definición de una métrica publicada = versión nueva con fecha de corte, visible en los tableros. No se renombra un `id`.
- Un objetivo (OKR o meta) tiene línea base medida antes de fijarse; si no la hay, se publica como métrica sin meta.

### 3.2 API analítica (Django Ninja, planificada en `SPEC-08`)

- La API carga el catálogo al arrancar desde `VAAET_CONTRACTS_DIR` y compila el SQL con `vaaet_persistence.semantic`. Identificadores sólo desde la allowlist; valores siempre como parámetros; límites de rango de fechas y de filas.
- Consultas en `BEGIN READ ONLY` con `SET LOCAL statement_timeout = '10s'` sobre `gold.*`.
- Respuesta con metadatos obligatorios: `data_version`, `published_at`, `staleness_seconds`, `quality_status`, `filters` y `metrics` (unidad y dirección). Errores RFC 9457.
- LRU en proceso con TTL 300 s; incluir `data_version` en la clave es propuesta (`observability-reliability-python-ts` §7).
- Sin SQL arbitrario desde la interfaz, ni siquiera para `super_admin`. Exportaciones con los mismos controles y permisos que la consulta.

## 4. Minería clásica (`vaaet_persistence.mining`, `SPEC-05`)

Recetas con código en [`references/mining-recipes.md`](references/mining-recipes.md). Contrato común de cada análisis (`SPEC-05`): entrada `DataFrame float64` validada, salida `dataclass` inmutable y serializable con `analysis_kind`, `sample_size`, marcas de observado/estimado, `warnings` y `metrics`. Sin dependencia de Django ni de notebooks.

| Análisis | Técnica | Cuidado en VAAET |
|---|---|---|
| EDA univariado | n, nulos, media, mediana, IQR, MAD, p01–p99, asimetría, % ceros | ceros reales (sin tránsito) vs faltantes (sin medición) |
| EDA bivariado | Spearman; Mann–Whitney/Kruskal–Wallis con Cliff's delta; V de Cramér | tamaño de efecto siempre; corregir por comparaciones múltiples |
| EDA multivariado | matriz Spearman, VIF, PCA | VIF alto en las 19 features es esperable (deltas y persistencias derivan de velocidad y volumen): se reporta, no se "arregla" tocando `FEATURE_COLS` (`RN-04`) |
| Paradoja de Simpson | repetir toda comparación por franja horaria, proporción de pesados y calidad cinemática | si el signo se invierte, se reporta lo estratificado |
| Anomalías temporales | STL robusto + z robusto (MAD), z robusto mayor que 3,5 en valor absoluto | serie por minuto sin huecos: rellenar explícitamente y marcar; un hueco > 90 s ya rotó `continuity_id` (`RN-02`) |
| Anomalías multivariadas | Isolation Forest con `RobustScaler` | auditan reglas y calidad de visión; no son ground truth |
| Regímenes | K-Means / GMM con silhouette y estabilidad bootstrap (ARI medio) | contrastar con las 3 clases del MLP; un cluster no es un estado |
| Dinámica | matriz de transición empírica y tiempos de permanencia por estado | por `continuity_id`; nunca contar transiciones a través de un corte |
| Deriva | PSI de `vaaet-core` contra el descriptor `drift_reference` del bundle vigente (ADR-0047: módulo del core en `T43`, uso en `SPEC-05`); KS como estadístico D | con N grande el p-valor de KS marca todo: decidir con PSI (alerta `> 0,20`, `SPEC-05`) y reportar D como tamaño de efecto |
| Errores silenciosos | tasa de desacuerdo modelo–persona sólo en validaciones `review_mode = 'blind'` (Muestreo ciego uniforme sobre ventanas no priorizadas, ADR-0052), con intervalo de confianza; nunca mezcladas con `priority` ni con el holdout | con pocas ventanas ciegas, el intervalo es ancho: mostralo |
| Fiabilidad | ECE, abstención, Kappa de Cohen, F1-macro sobre `validated_state` de `gold.fct_model_evaluation_minute` | sólo etiquetas humanas verificadas (`RN-09`..`RN-11`), leídas desde `gold` en `BEGIN READ ONLY`, nunca desde `vaaet_feedback` en el OLTP |

Reglas:

- Semillas fijas y generadores explícitos (`np.random.default_rng(seed)`, `random_state`) en todo lo estocástico; el resultado registra la semilla.
- Un hallazgo es hipótesis con `data_version`, no conclusión: patrón útil = estable en otro período, no trivial y accionable.
- Los extremos genuinos no se recortan; winsorizar sólo dentro de un modelo y documentarlo.
- La minería no escribe en `gold` ni en el OLTP; si un resultado se publica (por ejemplo, regímenes), va a una tabla versionada por el runner con su `model_revision` y `as_of`: eso exige migración Alembic (`RN-12`), compuertas de ADR-0039 y fila en la *bus matrix*.

## 5. Storytelling y tableros

- Cada vista declara unidad, período, filtros, definición (enlace al `id` del catálogo), frescura (`staleness_seconds`) y completitud (`quality_status`).
- Dirección favorable explícita; no depender sólo del color (WCAG 2.2 AA, `docs/design.md`); tabla alternativa a cada gráfico.
- Barras desde cero; percentiles cuando hay colas pesadas; anotaciones de eventos (cambio de bundle, corte de continuidad, publicación fallida).
- Lo estimado (predicciones, simulaciones, regímenes) se distingue visualmente de lo observado.
- Las métricas del modelo se muestran junto con su holdout y su `model_revision`; deltas sólo entre holdouts compatibles (`docs/ml/training-observability.md`).

## 6. Pruebas

| Prueba | Cómo |
|---|---|
| Grano | unicidad por la clave del grano sobre fixtures con duplicados |
| Cardinalidad | suma de medidas del hecho igual antes y después de unir dimensiones |
| SCD2 | cambios, reejecución sin duplicar, una vigente, sin solapes ni huecos |
| Ratios | el ratio agregado por la API es igual al recalculado desde las filas, no al promedio de ratios |
| Catálogo | la API rechaza métricas y dimensiones fuera de la allowlist; cada métrica del catálogo compila |
| Metadatos | toda respuesta trae `data_version`, `staleness_seconds` y `quality_status` |
| Minería | fixtures sintéticos deterministas con resultado conocido (distribución igual → PSI ≈ 0; desplazada → `> 0,20`; Simpson construido que invierte el signo) |
| Compuertas | cada compuerta crítica tiene un fixture que la hace fallar y deja la versión previa publicada |

Runner, idempotencia, publicación y rollback se prueban según `pipes-and-filters-data-engineering-python-ts` §6.

## 7. Antipatrones

Arquitectura: consultas de tablero o minería contra `postgres-oltp` · herramientas de la §0 "por si acaso" · un segundo motor analítico.

Modelado: hecho sin grano · unir `fct_traffic_minute` con `fct_model_evaluation_minute` sin control de cardinalidad · promediar porcentajes · unir a la versión vigente de una dimensión cuando se pide "como estaba entonces".

Métricas: fórmulas en el frontend o en notebooks · `id` renombrado · cambio de definición sin versión · meta sin línea base.

Minería: correlación sin mirar distribuciones · Pearson con colas pesadas · p-valor sin tamaño de efecto · comparación agregada sin Simpson · clusters sin estabilidad · KS con N grande como alarma · extremos borrados · etiquetas no humanas como verdad.

Consumo: SQL arbitrario · tablero sin frescura ni completitud · predicción o simulación presentada como observación.

## 8. Definition of Done

- Grano, aditividad y *bus matrix* documentados; `docs/analytics-architecture.md` actualizado si cambió el modelo.
- Compuertas críticas con test que las hace fallar; SCD2 probado.
- Métricas nuevas en `contracts/metrics.yml` con todos los campos de §3.1; la API las compila y rechaza lo que no está.
- Respuestas con metadatos de versión, frescura y calidad.
- Análisis de minería con contrato de entrada y salida, semilla, tamaño de efecto y, en comparaciones, chequeo de Simpson.
- Ninguna dependencia nueva fuera del extra `[analytics]` aprobado en `SPEC-05`.
