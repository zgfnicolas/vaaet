# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Contrato declarativo del bundle v3: versiones, campos, archivos y revisión.

Este módulo no depende de la creación ni de la validación de bundles; ambas lo
importan, lo que evita el ciclo entre ``vaaet.artifacts`` y
``vaaet.artifact_validation`` (ADR-0044 §2).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import TypedDict

CONTRACT_VERSION = 3
MODEL_REVISION_ALGORITHM = "sha256-inference-contract-v2"
LEGACY_MODEL_REVISION_ALGORITHM = "sha256-inference-contract-v1"
FEATURE_SCHEMA_VERSION = "traffic-features-v3"
LEGACY_CONTRACT_VERSION = 2
LEGACY_FEATURE_SCHEMA_VERSION = "traffic-features-v2"
MODEL_FILE = "traffic_classifier.keras"
SCALER_FILE = "feature_scaler.joblib"
LABEL_MAPPING_FILE = "label_mapping.joblib"
MANIFEST_FILE = "model-manifest.json"
REQUIRED_FILES = (MODEL_FILE, SCALER_FILE, LABEL_MAPPING_FILE)
REQUIRED_FIELDS = {
    "contract_version",
    "feature_schema_version",
    "model_version",
    "model_revision",
    "model_revision_algorithm",
    "generated_at",
    "git_commit",
    "feature_columns",
    "class_mapping",
    "model_output_mapping",
    "decision_policy",
    "files",
    "dependencies",
    "metrics",
    "data_provenance",
    "training_lifecycle",
}
REQUIRED_DEPENDENCIES = ("tensorflow", "scikit-learn", "joblib")
REQUIRED_PROVENANCE_FIELDS = {
    "origin",
    "record_count",
    "synthetic_data_included",
    "human_holdout",
    "production_eligible",
    "promotion_blockers",
}
REQUIRED_POLICY_FIELDS = {
    "architecture",
    "class_thresholds",
    "minimum_probability_margin",
    "worsening_persistence_minutes",
    "recovery_persistence_minutes",
    "automatic_accident_state_allowed",
    "human_confirmation_required_for_accident",
    "temperature",
}
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class TrafficBundleManifest(TypedDict):
    """Estructura validada del manifiesto consumida antes de deserializar."""

    contract_version: int
    feature_schema_version: str
    model_version: str
    model_revision: str
    model_revision_algorithm: str
    generated_at: str
    git_commit: str
    feature_columns: list[str]
    class_mapping: Mapping[str, str]
    model_output_mapping: Mapping[str, str]
    decision_policy: Mapping[str, object]
    files: Mapping[str, Mapping[str, object]]
    dependencies: Mapping[str, str]
    metrics: Mapping[str, object]
    data_provenance: Mapping[str, object]
    training_lifecycle: Mapping[str, object]
    human_holdout: Mapping[str, object] | None
    training_input_lock: Mapping[str, object] | None


def calculate_model_revision(
    *,
    file_hashes: Mapping[str, str],
    decision_policy: Mapping[str, object],
    feature_schema_version: str,
    training_input_lock: Mapping[str, object] | None,
    input_policy: str,
    algorithm: str = MODEL_REVISION_ALGORITHM,
) -> str:
    """Identifica de forma inmutable pesos, transformación y política exactos."""

    payload = {
        "files": {name: file_hashes[name] for name in sorted(file_hashes)},
        "decision_policy": dict(decision_policy),
        "feature_schema_version": feature_schema_version,
        "training_input_lock": dict(training_input_lock or {}),
        "input_policy": input_policy,
        "algorithm": algorithm,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
