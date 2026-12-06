# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tipos de dominio de la inferencia, sin dependencias de visión ni de modelos.

Importar este módulo no carga OpenCV, Ultralytics ni TensorFlow. La visión
importa estos tipos desde acá, nunca a la inversa (ADR-0044 §2).
"""

from __future__ import annotations

from dataclasses import dataclass

from vaaet.settings import STATE_LABELS


@dataclass(frozen=True)
class TrafficStatePrediction:
    """Representa la predicción compacta que muestra el video."""

    state: int
    label: str
    confidence: float
    evidence: float | None = None
    incident_candidate: bool = False

    def __post_init__(self) -> None:
        if self.state not in STATE_LABELS:
            raise ValueError(f"Unsupported traffic state: {self.state}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Prediction confidence must be between 0 and 1")
