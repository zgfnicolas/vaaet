# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Fachada compatible 4.x para la revisión humana sin widgets."""

from __future__ import annotations

from vaaet_ml.data.dataset_artifacts import (
    HITL_CATALOG_FILE,
    HitlCatalogPublisher,
    HitlReviewCatalog,
    finalize_review_session,
    sync_finalized_review_session,
)
from vaaet_ml.data.review_domain import HumanValidation, InferenceReviewSession, select_review_queue
from vaaet_ml.data.review_export import (
    OfflineReviewExportContext,
    export_offline_review_package,
)
from vaaet_ml.data.review_orchestration import recover_pending_review_validation
from vaaet_ml.data.review_persistence import (
    load_human_validation_record,
    load_review_queue,
    persist_human_validation,
    reconcile_human_validation,
)

__all__ = [
    "HumanValidation",
    "HITL_CATALOG_FILE",
    "HitlCatalogPublisher",
    "HitlReviewCatalog",
    "InferenceReviewSession",
    "OfflineReviewExportContext",
    "export_offline_review_package",
    "finalize_review_session",
    "load_review_queue",
    "load_human_validation_record",
    "recover_pending_review_validation",
    "persist_human_validation",
    "reconcile_human_validation",
    "select_review_queue",
    "sync_finalized_review_session",
]
