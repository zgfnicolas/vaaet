# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Architectural boundary checks for the portable VAAET core."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
from pathlib import Path

from pytest import MonkeyPatch

from vaaet.logging import get_logger

CORE_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_IMPORTS = (
    "vaaet_ml",
    "sqlalchemy",
    "psycopg",
    "google.colab",
    "dvc",
    "pydrive",
)


def test_core_has_no_lab_storage_or_notebook_dependencies() -> None:
    source_files = CORE_ROOT.joinpath("src", "vaaet").rglob("*.py")
    violations: list[str] = []
    for path in source_files:
        content = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_IMPORTS:
            if forbidden in content:
                violations.append(f"{path.relative_to(CORE_ROOT)} -> {forbidden}")
    assert violations == []


def test_core_distribution_declares_only_portable_base_dependencies() -> None:
    pyproject = (CORE_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "vaaet-core"' in pyproject
    assert "sqlalchemy" not in pyproject
    assert "psycopg" not in pyproject
    assert "dvc" not in pyproject


def test_core_uses_explicit_imports_and_portable_exceptions() -> None:
    """Evita que un atajo de importación reintroduzca límites de laboratorio."""

    wildcard_imports: list[str] = []
    for path in CORE_ROOT.joinpath("src", "vaaet").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
                wildcard_imports.append(str(path.relative_to(CORE_ROOT)))

    exceptions_source = CORE_ROOT.joinpath("src", "vaaet", "exceptions.py").read_text(
        encoding="utf-8"
    ).lower()
    assert wildcard_imports == []
    assert "database" not in exceptions_source
    assert "colab" not in exceptions_source


def test_get_logger_has_no_root_configuration_side_effect(
    monkeypatch: MonkeyPatch,
) -> None:
    """Una librería no debe alterar handlers globales al pedir un logger."""

    configured: list[bool] = []
    monkeypatch.setattr(logging, "basicConfig", lambda **_kwargs: configured.append(True))
    get_logger("vaaet.tests.no_side_effect")
    assert configured == []


_HEAVY_RUNTIME_MODULES = ("cv2", "ultralytics", "torch", "tensorflow", "keras")

_IMPORT_WITHOUT_VISION = f"""
import importlib.abc
import sys

BLOCKED = {_HEAVY_RUNTIME_MODULES!r}


class _Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(f"blocked: {{name}}")
        return None


sys.meta_path.insert(0, _Blocker())
import vaaet.artifacts
import vaaet.inference
import vaaet.inference.types

loaded = sorted(name for name in sys.modules if name.split(".")[0] in BLOCKED)
assert loaded == [], loaded
"""


def test_inference_imports_without_vision_dependencies() -> None:
    """``vaaet.inference`` no carga OpenCV, Ultralytics, torch ni TensorFlow al importarse.

    Garantiza la frontera de ADR-0044 §2 y que ``inference.bundle`` siga
    difiriendo la carga de Keras hasta deserializar un bundle validado.
    """

    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_WITHOUT_VISION],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_traffic_state_prediction_is_reexported_from_vision() -> None:
    """Los consumidores previos de visión reciben la misma clase de ``inference.types``."""

    from vaaet.inference.types import TrafficStatePrediction
    from vaaet.vision import analysis, pipeline

    assert pipeline.TrafficStatePrediction is TrafficStatePrediction
    assert analysis.TrafficStatePrediction is TrafficStatePrediction
