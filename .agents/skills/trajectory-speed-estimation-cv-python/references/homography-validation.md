# Homografía, chequeo y validación de velocidad

Recetas para las propuestas de §4 de la skill. **No están aprobadas**: implementarlas exige un issue y confirmación; la homografía, además, un ADR por cambio de contrato y la condición de ADR-0025 (calibración geométrica versionada y comparación contra ground truth).

**Dónde viviría cada parte** (la ubicación final la fija ese ADR):

| Parte | Usa | Capa permitida |
|---|---|---|
| Ajuste de la homografía, error de chequeo (§1) | `cv2` | laboratorio (`vaaet_ml`) o herramienta offline de calibración; el resultado es una matriz versionada con el plan |
| Aplicar la homografía y propagar covarianza en el pipeline (§1 `project_points`, §2) | NumPy | dominio del core (`vision/view_plan` o un módulo hermano): `.importlinter` prohíbe `cv2` ahí |
| `undistortPoints` en tiempo de análisis | `cv2` | infraestructura del core; con cámaras públicas sin intrínsecos se omite (`dist = 0`) |
| Tiempos del contenedor (§4) | `cv2.VideoCapture` | infraestructura (`vision/video`, `vision/analysis`) |
| Reporte de validación (§5) | pandas, SciPy | laboratorio o extra `[analytics]`; nunca en el core |

Al copiar código al repo, respetá Ruff (`N`) y Pyright estricto: nombres en minúscula y `npt.NDArray[np.float64]`.

## 1. Ajuste con puntos de control y error en puntos de chequeo

```python
import cv2
import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
MIN_CONTROL_POINTS = 8


def as_points(values: npt.ArrayLike) -> FloatArray:
    """Normaliza puntos a (N, 2) float64; OpenCV rechaza enteros en perspectiveTransform."""

    return np.asarray(values, dtype=np.float64).reshape(-1, 2)


def undistort_px(points_px: npt.ArrayLike, camera_matrix: FloatArray, dist: FloatArray) -> FloatArray:
    """(N, 2) píxeles distorsionados → (N, 2) píxeles ideales con la misma matriz de cámara."""

    pts = as_points(points_px).reshape(-1, 1, 2)
    return cv2.undistortPoints(pts, camera_matrix, dist, P=camera_matrix).reshape(-1, 2)


def project(homography: FloatArray, points_px: npt.ArrayLike) -> FloatArray:
    pts = as_points(points_px).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, homography).reshape(-1, 2)


def fit_ground_homography(
    control_px: npt.ArrayLike, control_m: npt.ArrayLike, *, ransac_threshold_m: float = 0.05
) -> tuple[FloatArray, FloatArray, npt.NDArray[np.bool_]]:
    """Devuelve la homografía (imagen ideal → plano en metros), residuos en metros e inliers.

    Los residuos incluyen los puntos descartados por RANSAC; filtrá con la máscara.
    El umbral de RANSAC está en metros porque OpenCV lo mide en el espacio destino.
    """

    image_points, ground_points = as_points(control_px), as_points(control_m)
    homography, mask = cv2.findHomography(image_points, ground_points, cv2.RANSAC, ransac_threshold_m)
    if homography is None:
        raise ValueError("Homography estimation failed.")
    inliers = mask.ravel().astype(bool)
    if int(inliers.sum()) < MIN_CONTROL_POINTS:
        raise ValueError("At least 8 inlier control points are required.")
    residuals = np.linalg.norm(project(homography, image_points) - ground_points, axis=1)
    return homography, residuals, inliers


def check_error_m(homography: FloatArray, check_px: npt.ArrayLike, check_m: npt.ArrayLike) -> FloatArray:
    """Error en puntos NO usados en el ajuste: la métrica honesta de la calibración."""

    return np.linalg.norm(project(homography, check_px) - as_points(check_m), axis=1)
```

- Los puntos se miden en el terreno (cinta, estación total o GNSS) y cubren **toda** la zona de medición, no sólo las esquinas.
- Sin intrínsecos calibrados (lo habitual con cámaras públicas), se usa `dist = 0` y se declara: la distorsión residual queda en el error de chequeo.
- Con pendiente o peralte, la calzada no es un plano: se divide en zonas con su propia homografía o se descarta la zona.
- Versionado: homografía, puntos usados, inliers, residuos, error de chequeo, resolución, fecha y revisión, junto al `profile_id` y la `revision` de la calibración. Los datos del sitio quedan fuera de Git (ADR-0025).

Versión NumPy pura para aplicar en el dominio una homografía ya ajustada:

```python
def project_points(homography: FloatArray, points_px: FloatArray) -> FloatArray:
    """(N, 2) píxeles ideales → (N, 2) metros en el plano, sin OpenCV."""

    homogeneous = np.column_stack([points_px, np.ones(len(points_px))]) @ homography.T
    return homogeneous[:, :2] / homogeneous[:, 2:3]
```

## 2. Incertidumbre de posición por distancia

```python
def ground_covariance(
    homography: FloatArray, uv: FloatArray, sigma_px: float, *, eps: float = 1e-9
) -> FloatArray:
    """(N, 2) píxeles ideales → (N, 2, 2) covarianza en m² por el jacobiano de la homografía.

    Supone ruido de píxel isotrópico e independiente (Σ_px = σ² I). Los puntos sobre o
    más allá de la línea del horizonte (w ≤ eps) devuelven NaN.
    """

    h = homography
    u, v = uv[:, 0], uv[:, 1]
    w = h[2, 0] * u + h[2, 1] * v + h[2, 2]
    valid = w > eps
    w = np.where(valid, w, np.nan)
    x = (h[0, 0] * u + h[0, 1] * v + h[0, 2]) / w
    y = (h[1, 0] * u + h[1, 1] * v + h[1, 2]) / w
    jacobian = np.empty((len(u), 2, 2))
    jacobian[:, 0, 0] = (h[0, 0] - x * h[2, 0]) / w
    jacobian[:, 0, 1] = (h[0, 1] - x * h[2, 1]) / w
    jacobian[:, 1, 0] = (h[1, 0] - y * h[2, 0]) / w
    jacobian[:, 1, 1] = (h[1, 1] - y * h[2, 1]) / w
    return (sigma_px**2) * jacobian @ np.swapaxes(jacobian, 1, 2)
```

Con una grilla de puntos sobre la calzada se obtiene un mapa de incertidumbre: muestra dónde el presupuesto de la skill (§3) cierra y dónde conviene no medir. El error de escala de la homografía es sistemático: no se reduce promediando pasadas.

## 3. Sesgo por altura del punto

Un punto rígido a altura constante `h` proyectado con la homografía del suelo cae más lejos del nadir de la cámara, por un factor `Hc / (Hc − h)`. La posición, el desplazamiento y la velocidad heredan el mismo factor. Con la cámara a 6 m y un punto a 0,5 m, el sesgo de velocidad es de +9,1 %. Por eso el anclaje es el contacto con la calzada (`road_contact`) y no el centroide. Usar siempre el mismo punto no cancela el sesgo, porque es multiplicativo.

## 4. Tiempos del contenedor

```python
def frame_time_s(capture: cv2.VideoCapture) -> float:
    """Tiempo de presentación del cuadro recién leído, en segundos (el primero suele ser 0)."""

    return capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.0


def container_times_usable(times_s: FloatArray) -> bool:
    """Decide sobre la serie completa: un solo valor no distingue 'PTS 0' de 'sin soporte'."""

    return times_s.size >= 2 and bool(np.all(np.diff(times_s) > 0.0))
```

- El valor depende del backend de OpenCV. Antes de adoptarlo, contrastalo con `ffprobe -show_frames` sobre clips reales.
- Si la serie no es estrictamente creciente, o es toda cero, se usa `n / fps` y se declara en los metadatos de la corrida.
- Un salto mayor que varios períodos nominales corta la trayectoria; un hueco > 90 s abre un `continuity_id` (`RN-02`).

## 5. Reporte de validación contra referencia

```python
import pandas as pd
from scipy import stats


def validation_report(frame: pd.DataFrame, *, bins: list[float]) -> tuple[pd.DataFrame, int]:
    """`frame`: columnas `reference_kmh` y `estimated_kmh`, una fila por pasada emparejada.

    Devuelve el reporte por bin y la cantidad de pasadas fuera de `bins`.
    """

    errors = frame.assign(
        error=frame["estimated_kmh"] - frame["reference_kmh"],
        speed_bin=pd.cut(frame["reference_kmh"], bins=bins),
    )
    excluded = int(errors["speed_bin"].isna().sum())
    errors = errors.assign(abs_error=errors["error"].abs()).dropna(subset=["speed_bin"])
    grouped = errors.groupby("speed_bin", observed=True)
    report = grouped["error"].agg(n="size", bias="mean", sd="std")
    report["mae"] = grouped["abs_error"].mean()
    # Cota conservadora de error total: |sesgo| + t(0,975; n−1) · desvío.
    t_factor = stats.t.ppf(0.975, report["n"] - 1)
    report["error_bound_95"] = (report["bias"].abs() + t_factor * report["sd"]).where(report["n"] >= 10)
    return report, excluded
```

- `error_bound_95` es una cota conservadora, no la incertidumbre expandida de la GUM (`k · sqrt(sesgo² + desvío²)`). Si se adopta la GUM, el criterio se declara antes de medir.
- La referencia (radar o GPS) y el video comparten reloj, o se sincronizan con un evento visible.
- Se reporta por bin de velocidad, distancia o carril y franja horaria, con su `n` y las pasadas excluidas. Los bins con menos de 10 pasadas se publican sin cota.
- El criterio de aceptación se fija antes de medir; el KPI vigente es MAE `< 5 km/h` (`docs/ml/kpis.md`).
- `scipy` no es dependencia del core: este reporte vive en el laboratorio o en el extra `[analytics]`, no en `vaaet-core`.
- Sólo después de esta campaña se puede comparar el método vigente con una homografía, y decidir si cambia la telemetría (regla 1 de la skill).
