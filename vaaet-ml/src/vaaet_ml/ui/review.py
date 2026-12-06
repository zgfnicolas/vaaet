# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Presentación en notebook de la revisión humana posterior a la inferencia."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from uuid import UUID

import pandas as pd

from vaaet_ml.data.database import DatabaseSettings
from vaaet_ml.data.review_domain import InferenceReviewSession
from vaaet_ml.data.review_orchestration import prepare_review_session
from vaaet_ml.ui.review_widgets import build_review_widget


def prepare_inference_review(
    *,
    enabled: bool,
    classified: pd.DataFrame | None,
    inference_pipeline_run_id: str | None,
    reviewer_id: str | None,
    settings: DatabaseSettings | Mapping[str, str] | None,
    mode: str,
    is_current: Callable[[], bool] | None = None,
    attempt_id: UUID | None = None,
) -> InferenceReviewSession:
    """Muestra el widget de revisión delegando reglas y persistencia a servicios sin UI."""

    prepared = prepare_review_session(
        enabled=enabled,
        classified=classified,
        inference_pipeline_run_id=inference_pipeline_run_id,
        reviewer_id=reviewer_id,
        settings=settings,
        mode=mode,
        is_current=is_current,
        attempt_id=attempt_id,
    )
    if enabled and reviewer_id is not None and prepared.session.export_frame is not None:
        build_review_widget(
            prepared.queue,
            reviewer_id=reviewer_id,
            on_submit=prepared.submit,
            session=prepared.session,
        )
    return prepared.session


__all__ = ["build_review_widget", "prepare_inference_review"]
