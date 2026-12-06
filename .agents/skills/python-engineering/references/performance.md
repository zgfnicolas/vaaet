# Complejidad y rendimiento

## Costos de la stdlib

| Operación | `list` | `deque` | `set`/`frozenset` | `dict` |
|---|---|---|---|---|
| `x in c` | O(n) | O(n) | O(1) prom. | O(1) por clave |
| agregar/quitar al final | O(1) amort. | O(1) | O(1) | O(1) |
| agregar/quitar al inicio | O(n) | O(1) | — | — |
| `c[i]` | O(1) | O(n) en el medio | — | — |
| `remove`/`index`/`count` | O(n) | O(n) | O(1) (`discard`) | — |
| ordenar | O(n log n) | — | — | — |
| unión/intersección/diferencia | O(n·m) con loops | — | O(n+m) | — |

`heapq` push/pop O(log n), `nlargest(k)` O(n log k); `bisect` O(log n) (pero `insort` es O(n)); `Counter` O(n).

## Patrones cuadráticos y su reemplazo

```python
# ✗ O(n·m): buscar el track de cada detección en una lista
matched = [(d, next((t for t in tracks if t.track_id == d.track_id), None)) for d in detections]
# ✓ O(n+m)
tracks_by_id = {t.track_id: t for t in tracks}
matched = [(d, tracks_by_id.get(d.track_id)) for d in detections]

# ✗ O(n·m): pertenencia en lista
excluded = [w for w in windows if w.window_id in reviewed_ids_list]
# ✓
reviewed = frozenset(reviewed_ids_list)
excluded = [w for w in windows if w.window_id in reviewed]

# ✗ O(n²): ventana deslizante con pop(0)
history.pop(0)
# ✓ O(1)
history = deque(maxlen=window_size)

# ✗ O(n²): concatenar
flat = sum(per_minute_rows, [])
# ✓ O(n)
flat = list(chain.from_iterable(per_minute_rows))
```

## NumPy y pandas en el camino de features

- Construí la matriz una vez: `frame[list(FEATURE_COLS)].to_numpy(dtype=np.float64)`; nunca `df.values` sin seleccionar columnas (el orden de columnas del DataFrame no es el contrato).
- Operaciones elementwise vectorizadas (`np.where`, máscaras booleanas, `groupby().agg`) en lugar de `iterrows`/`apply` por fila.
- `itertuples` sólo cuando la lógica por fila es inevitable y no vectorizable.
- Verificá dtype en los bordes (`assert features.dtype == np.float64` en tests, no en hot loops).
- Evitá copias implícitas en loops (`df = pd.concat([df, row])` dentro de un loop es O(n²)): acumulá en lista y concatená una vez.

## Visión

- Un frame por iteración; no acumules frames decodificados.
- Por frame, el costo dominante es el detector: optimizaciones del detector sólo con control de equivalencia (`RN-15`, ADR-0042, SPEC-12).
- Estructuras por track con `dict[int, ...]` y limpieza de tracks expirados por iteración, no búsquedas lineales.

## Medición

`time.perf_counter()` alrededor de la etapa, `cProfile` para el perfil completo. Reportá el número medido, el entorno (Colab GPU, CPU local, `demo-cpu`) y el tamaño de la entrada; sin eso, la optimización no se acepta.
