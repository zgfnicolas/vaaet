# Recetas de minería clásica para `vaaet_persistence.mining`

Formas orientativas para `SPEC-05`. Nombres finales, módulos y dataclasses de resultado se fijan al implementar. Dependencias: sólo las del extra `vaaet-persistence[analytics]` (`numpy`, `pandas`, `scipy`, `statsmodels`, `scikit-learn`). Toda entrada es `DataFrame` o `Series` `float64` ya validada; las funciones no leen de la base ni dibujan.

Con ~525.600 filas por año y fuente, todo lo que es cuadrático o se reajusta muchas veces (silhouette, bootstrap de clustering) trabaja sobre una muestra con semilla, y el resultado informa el tamaño de la muestra.

## Índice

1. EDA univariado
2. Asociación bivariada con tamaño de efecto
3. Multicolinealidad (VIF)
4. Chequeo de Simpson
5. Anomalías temporales (STL + z robusto)
6. Anomalías multivariadas (Isolation Forest)
7. Clustering con estabilidad
8. Transiciones de estado y permanencia (Markov)
9. Deriva (PSI + KS)

## 1. EDA univariado

```python
import numpy as np
import pandas as pd
from scipy import stats


def univariate_numeric(values: pd.Series) -> dict[str, float | int]:
    """Resume una variable continua sin asumir normalidad."""

    present = values.dropna().astype("float64")
    q = present.quantile([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    return {
        "n": int(values.size),
        "nulls": int(values.isna().sum()),
        "mean": float(present.mean()),
        "median": float(q[0.5]),
        "iqr": float(q[0.75] - q[0.25]),
        "mad_raw": float((present - q[0.5]).abs().median()),  # sin escalar por 1,4826
        "p01": float(q[0.01]),
        "p05": float(q[0.05]),
        "p95": float(q[0.95]),
        "p99": float(q[0.99]),
        "skew": float(stats.skew(present)),
        "zeros_fraction": float((present == 0).mean()),
    }
```

En VAAET, cero vehículos en un minuto es una medida (no hubo tránsito); una velocidad faltante es ausencia de medición. No se imputan en el EDA.

## 2. Asociación bivariada con tamaño de efecto

```python
def cramers_v(a: pd.Series, b: pd.Series) -> float:
    table = pd.crosstab(a, b)
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    n = table.to_numpy().sum()
    r, k = table.shape
    return float(np.sqrt((chi2 / n) / max(1, min(r - 1, k - 1))))


def compare_groups(values: pd.Series, groups: pd.Series) -> dict[str, float]:
    """Mann–Whitney con Cliff's delta para dos grupos; Kruskal–Wallis con ε² para más."""

    samples = [values[groups == g].dropna().to_numpy() for g in groups.dropna().unique()]
    samples = [s for s in samples if s.size > 0]
    if len(samples) < 2:
        raise ValueError("At least two non-empty groups are required.")
    if len(samples) == 2:
        a, b = samples
        u1, p_value = stats.mannwhitneyu(a, b, alternative="two-sided")
        # Cliff's delta exacto desde U, sin la matriz n×m.
        return {"u": float(u1), "p_value": float(p_value), "cliffs_delta": float(2 * u1 / (a.size * b.size) - 1)}
    h, p_value = stats.kruskal(*samples)
    n, k = sum(s.size for s in samples), len(samples)
    return {"h": float(h), "p_value": float(p_value), "epsilon_squared": float(max(0.0, (h - k + 1) / (n - k)))}
```

Spearman (`stats.spearmanr`) para numérica × numérica. Con varias comparaciones, corregir (Holm con `statsmodels.stats.multitest.multipletests`) y reportar el tamaño de efecto aunque el p-valor sea chico.

## 3. Multicolinealidad (VIF)

```python
from statsmodels.stats.outliers_influence import variance_inflation_factor


def vif(frame: pd.DataFrame) -> pd.Series:
    """Excluí antes las columnas constantes (desvío 0) e informalas como advertencia."""

    standardized = (frame - frame.mean()) / frame.std(ddof=0)
    design = standardized.assign(const=1.0).to_numpy()
    return pd.Series(
        {name: float(variance_inflation_factor(design, i)) for i, name in enumerate(frame.columns)}
    )
```

## 4. Chequeo de Simpson

```python
def simpson_check(
    frame: pd.DataFrame, *, group: str, outcome: str, stratum: str, min_cell: int = 30
) -> dict[str, object]:
    """Compara dos grupos en el agregado y dentro de cada estrato categórico.

    `reversed` es verdadero si el signo agregado se invierte en todos los
    estratos evaluables; los empates y las celdas chicas no cuentan.
    """

    groups = frame[group].dropna().unique()
    if groups.size != 2:
        raise ValueError("simpson_check compares exactly two groups.")
    first, second = sorted(groups)
    overall = frame.groupby(group)[outcome].mean()
    overall_sign = np.sign(overall[second] - overall[first])

    cells = frame.groupby([stratum, group])[outcome].agg(["mean", "size"]).unstack(group)
    means = cells["mean"].reindex(columns=[first, second])
    sizes = cells["size"].reindex(columns=[first, second]).fillna(0)
    evaluable = (sizes >= min_cell).all(axis=1)
    signs = np.sign(means[second] - means[first])[evaluable]
    signs = signs[signs != 0]
    reversed_ = bool(overall_sign != 0 and signs.size > 0 and (signs == -overall_sign).all())
    return {"overall": overall, "by_stratum": means, "evaluable_strata": int(evaluable.sum()), "reversed": reversed_}
```

Estratos obligatorios en VAAET: franja horaria, proporción de pesados y calidad cinemática. Las dos últimas son continuas: discretizarlas antes con cortes fijos y documentados (por ejemplo, cuantiles de la referencia), no con cortes elegidos después de ver el resultado. Aunque `reversed` sea falso, si algún estrato evaluable invierte el signo, el reporte lo muestra.

## 5. Anomalías temporales (STL + z robusto)

```python
from statsmodels.tsa.seasonal import STL


def robust_z(values: pd.Series) -> pd.Series:
    median = values.median()
    mad = (values - median).abs().median()
    if mad == 0:
        return pd.Series(0.0, index=values.index)
    return 0.6745 * (values - median) / mad


def seasonal_anomalies(
    series: pd.Series, *, filled: pd.Series, period: int, threshold: float = 3.5
) -> pd.DataFrame:
    """`series`: índice regular de un mismo `continuity_id`; `filled` marca los minutos rellenados."""

    fit = STL(series, period=period, robust=True).fit()
    z = robust_z(fit.resid[~filled])
    return pd.DataFrame(
        {
            "value": series,
            "expected": series - fit.resid,
            "z": z,
            "is_anomaly": (z.abs() > threshold).reindex(series.index, fill_value=False),
        }
    )
```

`period` según la granularidad: 60 para estacionalidad horaria en serie por minuto, 1440 para diaria. Con menos de dos períodos completos, no correr STL y advertir. Los minutos rellenados nunca son anomalía. Una serie que cruza un corte de `continuity_id` mezcla vistas distintas: se analiza por tramo. Cada anomalía publicada lleva valor, esperado, desvío, ventana y causas posibles (cambio de vista, corte de continuidad, publicación fallida).

## 6. Anomalías multivariadas (Isolation Forest)

```python
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler


def multivariate_outlier_score(frame: pd.DataFrame, *, seed: int) -> pd.Series:
    """Puntaje mayor = más anómalo; independiente de `contamination`."""

    model = make_pipeline(RobustScaler(), IsolationForest(random_state=seed))
    model.fit(frame)
    return pd.Series(-model.score_samples(frame), index=frame.index, name="outlier_score")
```

`score_samples` no depende del corte de `contamination`; el umbral para marcar `is_extreme` se fija aparte y se documenta. Un puntaje alto es candidato a revisión (calidad de visión, regla de negocio), no un error: se marca, no se descarta.

## 7. Clustering con estabilidad

```python
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler


def cluster_with_stability(
    frame: pd.DataFrame, *, k: int, seed: int, n_boot: int = 20, sample_size: int = 20_000
) -> dict[str, object]:
    rng = np.random.default_rng(seed)
    data = frame.to_numpy(dtype="float64")
    if len(data) > sample_size:
        data = data[rng.choice(len(data), size=sample_size, replace=False)]
    scaler = StandardScaler().fit(data)
    scaled = scaler.transform(data)
    base = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(scaled)
    scores = []
    for _ in range(n_boot):
        idx = rng.choice(len(data), size=len(data), replace=True)
        boot_scaler = StandardScaler().fit(data[idx])
        boot = KMeans(n_clusters=k, n_init=10, random_state=int(rng.integers(2**31 - 1)))
        boot.fit(boot_scaler.transform(data[idx]))
        # Reajuste en la muestra, predicción sobre todo el conjunto: sin duplicados que inflen el ARI.
        scores.append(adjusted_rand_score(base.labels_, boot.predict(boot_scaler.transform(data))))
    return {
        "sample_size": int(len(data)),
        "silhouette": float(silhouette_score(scaled, base.labels_, sample_size=min(5_000, len(data)), random_state=seed)),
        "stability_ari": float(np.mean(scores)),
        "stability_ari_p05": float(np.quantile(scores, 0.05)),
    }
```

Comparar regímenes contra los estados del MLP con una tabla de contingencia y V de Cramér; un cluster no se convierte en etiqueta.

## 8. Transiciones de estado y permanencia (Markov)

```python
def transitions_and_dwell(
    frame: pd.DataFrame, *, n_states: int = 3
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """`frame`: columnas `continuity_id`, `record_time`, `state` (0..2, sin nulos).

    Cuenta transiciones y rachas dentro de cada `continuity_id`, nunca a
    través de un corte. Filas sin salidas quedan como NaN, no como 0.
    """

    if frame["state"].isna().any():
        raise ValueError("States must be complete; drop or report missing minutes first.")
    if not frame["state"].isin(range(n_states)).all():
        raise ValueError("Only model states 0..2 are allowed; analyze validated Accident separately.")
    ordered = frame.sort_values(["continuity_id", "record_time"], kind="stable")
    counts = np.zeros((n_states, n_states), dtype="float64")
    runs: list[tuple[int, int]] = []
    for _, block in ordered.groupby("continuity_id", sort=False):
        values = block["state"].to_numpy(dtype="int64")
        np.add.at(counts, (values[:-1], values[1:]), 1.0)
        change = np.flatnonzero(np.diff(values)) + 1
        starts = np.concatenate(([0], change))
        lengths = np.diff(np.concatenate((starts, [values.size])))
        runs += list(zip(values[starts].tolist(), lengths.tolist()))
    totals = counts.sum(axis=1, keepdims=True)
    probabilities = np.divide(counts, totals, out=np.full_like(counts, np.nan), where=totals > 0)
    dwell = pd.DataFrame(runs, columns=["state", "minutes"]).groupby("state")["minutes"].describe()
    return pd.DataFrame(probabilities), dwell
```

Las rachas cortadas por el final de un `continuity_id` están censuradas: informarlo junto con la permanencia. Estados `0..2` del modelo; un `Accident` validado (código 3) se analiza aparte y aquí se rechaza con `ValueError`.

## 9. Deriva (PSI + KS)

La implementación de referencia del repo es `vaaet_ml.evaluation.drift._population_stability_index`: bins por cuantiles internos de la referencia, degradación a `centro ± ε` si la referencia es constante, `dropna`, suavizado `1e-6` sumado a los conteos y renormalizado. Según [ADR-0047](../../../../docs/adr/0047-shared-psi-in-core-and-bundle-drift-reference.md), `SPEC-05` lo mueve sin cambios a una función pública y pura de `vaaet-core`, que importan tanto `vaaet_ml` como `vaaet_persistence.mining`. No escribas una segunda implementación: antes de moverlo, fijá el resultado actual con una prueba numérica.

```python
def feature_drift(reference: pd.Series, current: pd.Series, *, psi) -> dict[str, float]:
    """`psi`: la función compartida de `vaaet-core` (ADR-0047)."""

    ks = stats.ks_2samp(reference.dropna(), current.dropna())
    return {"psi": float(psi(reference, current, bins=10)), "ks_d": float(ks.statistic), "ks_p_value": float(ks.pvalue)}
```

La referencia es el descriptor opcional `drift_reference` del manifiesto del bundle vigente (ADR-0047): cortes por cuantiles y proporciones por bin de cada feature, calculados sobre train real al exportar. Hoy no existe todavía: `drift.py` compara dos cohortes que arma quien la llama. Si el bundle no trae el descriptor, no se calcula PSI y se informa como faltante; nunca se arma una referencia alternativa. Umbral de alerta `> 0,20` (`SPEC-05`); con N grande, el p-valor de KS es casi siempre chico: se reporta D como tamaño de efecto y la decisión la toma PSI. Las 19 `FEATURE_COLS` se evalúan por separado y en su orden contractual.
