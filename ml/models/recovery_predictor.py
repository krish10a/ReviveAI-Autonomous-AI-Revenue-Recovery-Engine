"""
ML model for predicting action-conditioned recovery probability P(success | context, action).
Loads serialized artifacts (model.pkl, feature_pipeline.pkl) and scores candidate actions.
"""

import os
import json
import logging
from typing import Dict, Any, Optional
import joblib
import numpy as np

from ..features.features import extract_features_from_case, BASE_NUMERIC_FEATURES, BASE_CATEGORICAL_FEATURES
from ..datasets.synthetic_generator import ACTIONS

logger = logging.getLogger(__name__)

MODELS_DIR = os.path.dirname(os.path.abspath(__file__))


class RecoveryPredictor:
    def __init__(self, models_dir: Optional[str] = None):
        self.models_dir = models_dir or MODELS_DIR
        self.model = None
        self.feature_pipeline = None
        self.metadata: Optional[Dict[str, Any]] = None
        self.is_trained = False
        self.action_types = ACTIONS
        self.load_artifacts()

    def load_artifacts(self) -> bool:
        """Load trained model and pipeline artifacts if available and schema-compatible."""
        model_path = os.path.join(self.models_dir, "model.pkl")
        pipeline_path = os.path.join(self.models_dir, "feature_pipeline.pkl")
        metadata_path = os.path.join(self.models_dir, "metadata.json")

        self.model = None
        self.feature_pipeline = None
        self.metadata = None
        self.is_trained = False

        if os.path.exists(model_path) and os.path.exists(pipeline_path):
            try:
                model = joblib.load(model_path)
                pipeline = joblib.load(pipeline_path)
                metadata = None
                if os.path.exists(metadata_path):
                    with open(metadata_path, "r", encoding="utf-8") as f:
                        metadata = json.load(f)

                # Verify feature schema compatibility against current pipeline expectations
                if metadata:
                    expected_num = metadata.get("input_numeric_features", BASE_NUMERIC_FEATURES)
                    expected_cat = metadata.get("input_categorical_features", BASE_CATEGORICAL_FEATURES)
                    if expected_num != BASE_NUMERIC_FEATURES or expected_cat != BASE_CATEGORICAL_FEATURES:
                        logger.warning(
                            "Loaded model metadata schema differs from current feature extractor; marking untrained until retrained."
                        )
                        return False

                # Smoke-check transform + predict_proba
                sample_df = extract_features_from_case({"amount": 1000.0}, "retry_later")
                X_sample = pipeline.transform(sample_df)
                _ = model.predict_proba(X_sample)

                self.model = model
                self.feature_pipeline = pipeline
                self.metadata = metadata
                self.is_trained = True
                logger.info(f"Successfully loaded ML model artifacts from {self.models_dir}")
                return True
            except Exception as e:
                logger.error(f"Failed to load model artifacts: {e}", exc_info=True)
                self.is_trained = False
                return False
        else:
            logger.warning(f"Model artifacts not found in {self.models_dir}. Inference will use fallback_heuristic.")
            self.is_trained = False
            return False

    def get_model_info(self) -> Dict[str, Any]:
        """Expose accurate model training status, version, and validation metrics."""
        meta = self.metadata or {}
        return {
            "is_trained": self.is_trained,
            "status": "trained" if self.is_trained else "fallback_heuristic",
            "model_name": meta.get("model_name", "ReviveAI_ActionConditionedPredictor"),
            "version": meta.get("version", "2.1.0") if self.is_trained else "fallback_heuristic",
            "algorithm": meta.get("algorithm", "CalibratedClassifierCV(LogisticRegression)") if self.is_trained else "deterministic_heuristic",
            "training_timestamp": meta.get("training_timestamp") if self.is_trained else None,
            "split_strategy": meta.get("split_strategy") if self.is_trained else None,
            "test_roc_auc": meta.get("test_roc_auc") if self.is_trained else None,
            "test_brier_score": meta.get("test_brier_score") if self.is_trained else None,
            "feature_schema": {
                "numeric": BASE_NUMERIC_FEATURES,
                "categorical": BASE_CATEGORICAL_FEATURES,
            },
        }

    def predict_recovery_probabilities(self, case_context: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """
        Produce probabilities in [0, 1] for candidate actions:
        P(success | context, action) for all actions in ACTIONS.
        """
        if self.is_trained and self.model is not None and self.feature_pipeline is not None:
            results = {}
            version = (self.metadata or {}).get("version", "2.1.0")
            for action in self.action_types:
                df_single = extract_features_from_case(case_context, action)
                X_trans = self.feature_pipeline.transform(df_single)
                prob = float(self.model.predict_proba(X_trans)[0, 1])
                prob = float(np.clip(prob, 0.01, 0.99))
                results[action] = {
                    "probability": round(prob, 4),
                    "model_version": version,
                    "source": "calibrated_ml_model",
                }
            return results

        return self._heuristic_fallback(case_context)

    def _heuristic_fallback(self, case_context: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Explicitly labeled deterministic fallback used strictly when trained model artifacts are unavailable."""
        fc = str(case_context.get("failure_category", "insufficient_funds")).lower()
        amount = float(case_context.get("amount", 2000.0))
        bank_fail_rate = float(case_context.get("recent_bank_failure_rate", 0.08))

        base = {
            "retry_now": 0.35,
            "retry_later": 0.60,
            "payment_link": 0.70,
            "notification": 0.45,
            "escalate": 0.25 if amount <= 10000 else 0.75,
            "wait": 0.40,
        }

        if fc == "expired_card":
            base["retry_now"] = 0.03
            base["retry_later"] = 0.03
            base["payment_link"] = 0.85
        elif fc in ("bank_declined", "bank_outage") or bank_fail_rate > 0.25:
            base["retry_now"] = 0.12
            base["retry_later"] = 0.20
            base["wait"] = 0.72

        return {
            act: {
                "probability": round(float(np.clip(prob, 0.0, 1.0)), 4),
                "model_version": "fallback_heuristic",
                "source": "fallback_heuristic",
            }
            for act, prob in base.items()
        }


# Singleton instance
recovery_predictor = RecoveryPredictor()


def get_recovery_predictor() -> RecoveryPredictor:
    return recovery_predictor
