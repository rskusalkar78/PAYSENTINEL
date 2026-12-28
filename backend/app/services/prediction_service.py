"""Prediction and optional SHAP explainability service for PaySentinel."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from backend.app.core.config import Settings
from backend.app.core.exceptions import InferenceError
from backend.app.ml.features import (
    TRANSACTION_TYPES,
    build_raw_feature_dataframe,
    logit,
    scale_feature_dataframe,
)
from backend.app.ml.model_loader import FraudModelBundle
from backend.app.schemas.transaction import (
    BatchPredictionResponse,
    FeatureContribution,
    ModelInfoResponse,
    PredictionExplanation,
    PredictionResponse,
    RiskClassification,
    TransactionRequest,
)

logger = logging.getLogger(__name__)


class PredictionService:
    """Orchestrates feature generation, scaling, inference, Platt calibration, and SHAP."""

    def __init__(self, bundle: FraudModelBundle, settings: Settings) -> None:
        self.bundle = bundle
        self.settings = settings

    def get_model_info(self) -> ModelInfoResponse:
        meta = self.bundle.metadata
        return ModelInfoResponse(
            model_version=self.bundle.model_version,
            variant=str(meta.get("variant", "cyclical_time")),
            model_type="XGBClassifier + Platt Scaling (LogisticRegression on raw logit)",
            feature_count=len(self.bundle.feature_order),
            features=list(self.bundle.feature_order),
            scaled_features=list(self.bundle.scaled_features),
            supported_transaction_types=list(TRANSACTION_TYPES),
            calibration_method="platt",
            risk_threshold=self.settings.risk_threshold,
            raw_threshold_reference=meta.get("raw_f1_opt_threshold_val_thresh"),
            model_size_mb=meta.get("model_size_mb"),
            shap_enabled=self.settings.enable_shap_explanations,
            excluded_features_note=(
                "Excludes oldbalanceDest (unavailable for many external payment rails), "
                "monotonic step, account identifiers (nameOrig, nameDest), legacy flag "
                "(isFlaggedFraud), and all post-transaction balance features."
            ),
            research_disclaimer=(
                "Research prototype trained on synthetic PaySim data. "
                "Not validated for production use on live payment rails."
            ),
            metrics_summary={
                "val_thresh_platt": meta.get("calibration_val_thresh", {}).get("platt"),
                "dev_bench_400_743_cal_f1_opt": meta.get("dev_bench_metrics_cal_f1_opt"),
                "single_tx_latency_ms": meta.get("single_tx_latency_ms"),
                "benchmark_caveat": meta.get("benchmark_caveat"),
            },
        )

    def _calibrate_scores(self, raw_scores: np.ndarray) -> np.ndarray:
        log_odds = logit(raw_scores).reshape(-1, 1)
        return np.asarray(self.bundle.calibrator.predict_proba(log_odds)[:, 1], dtype=np.float64)

    def _build_explanation(self, df_raw_row: Any, df_scaled_row: Any) -> PredictionExplanation:
        explainer = self.bundle.get_shap_explainer()
        exp = explainer(df_scaled_row)
        sv = np.asarray(exp.values[0], dtype=np.float64)
        base_val = float(np.asarray(exp.base_values).reshape(-1)[0])

        contributions = [
            FeatureContribution(
                feature=col,
                shap_value=round(float(val), 6),
                feature_value=round(float(df_raw_row[col].iloc[0]), 6),
            )
            for col, val in zip(self.bundle.feature_order, sv)
        ]
        contributions.sort(key=lambda c: abs(c.shap_value), reverse=True)

        shap_sum = float(sv.sum())
        return PredictionExplanation(
            base_value_log_odds=round(base_val, 6),
            shap_sum_log_odds=round(shap_sum, 6),
            final_margin_log_odds=round(base_val + shap_sum, 6),
            contributions=contributions,
        )

    def predict_single(
        self,
        transaction: TransactionRequest,
        include_explanation: bool = False,
    ) -> PredictionResponse:
        try:
            df_raw = build_raw_feature_dataframe([transaction])
            df_scaled = scale_feature_dataframe(df_raw, self.bundle.scaler)

            raw_score_arr = np.asarray(self.bundle.model.predict_proba(df_scaled)[:, 1], dtype=np.float64)
            cal_score_arr = self._calibrate_scores(raw_score_arr)

            raw_score = float(raw_score_arr[0])
            cal_score = float(cal_score_arr[0])
            threshold = self.settings.risk_threshold
            is_flagged = cal_score >= threshold
            risk_cls = RiskClassification.HIGH_RISK if is_flagged else RiskClassification.LOW_RISK

            explanation = None
            if include_explanation and self.settings.enable_shap_explanations:
                explanation = self._build_explanation(df_raw, df_scaled)

            return PredictionResponse(
                raw_score=round(raw_score, 6),
                calibrated_risk_score=round(cal_score, 6),
                risk_classification=risk_cls,
                is_flagged=is_flagged,
                threshold_used=threshold,
                model_version=self.bundle.model_version,
                explanation=explanation,
            )
        except Exception as exc:
            logger.exception("Single transaction prediction failed.")
            raise InferenceError(f"Failed to score transaction: {exc}") from exc

    def predict_batch(self, transactions: list[TransactionRequest]) -> BatchPredictionResponse:
        if len(transactions) > self.settings.max_batch_size:
            raise InferenceError(
                f"Batch size {len(transactions)} exceeds maximum allowed {self.settings.max_batch_size}."
            )
        try:
            df_raw = build_raw_feature_dataframe(transactions)
            df_scaled = scale_feature_dataframe(df_raw, self.bundle.scaler)

            raw_scores = np.asarray(self.bundle.model.predict_proba(df_scaled)[:, 1], dtype=np.float64)
            cal_scores = self._calibrate_scores(raw_scores)

            threshold = self.settings.risk_threshold
            predictions: list[PredictionResponse] = []
            flagged = 0
            for rs, cs in zip(raw_scores, cal_scores):
                is_flag = bool(cs >= threshold)
                if is_flag:
                    flagged += 1
                predictions.append(
                    PredictionResponse(
                        raw_score=round(float(rs), 6),
                        calibrated_risk_score=round(float(cs), 6),
                        risk_classification=(
                            RiskClassification.HIGH_RISK if is_flag else RiskClassification.LOW_RISK
                        ),
                        is_flagged=is_flag,
                        threshold_used=threshold,
                        model_version=self.bundle.model_version,
                    )
                )

            return BatchPredictionResponse(
                count=len(predictions),
                flagged_count=flagged,
                threshold_used=threshold,
                model_version=self.bundle.model_version,
                predictions=predictions,
            )
        except InferenceError:
            raise
        except Exception as exc:
            logger.exception("Batch transaction prediction failed.")
            raise InferenceError(f"Failed to score batch: {exc}") from exc
