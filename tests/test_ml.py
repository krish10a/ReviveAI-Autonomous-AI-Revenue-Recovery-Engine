"""
Automated tests for Machine Learning Pipeline.
Tests synthetic dataset generation, payment-grouped split, training into tmp_path,
feature schema consistency, heuristic fallback labeling, and evaluation metrics.
"""

import os
from ml.datasets.synthetic_generator import generate_synthetic_recovery_dataset, ACTIONS
from ml.features.features import BASE_NUMERIC_FEATURES, BASE_CATEGORICAL_FEATURES, extract_features_from_case
from ml.models.recovery_predictor import RecoveryPredictor, get_recovery_predictor
from ml.training.train import train_recovery_model
from ml.evaluation.evaluate import evaluate_model


def test_synthetic_data_generation():
    """Verify synthetic dataset properties including payment_group_id."""
    df = generate_synthetic_recovery_dataset(n_samples=200, seed=42)
    assert len(df) == 200 * len(ACTIONS)
    assert "payment_group_id" in df.columns
    assert df["payment_group_id"].nunique() == 200
    assert "amount" in df.columns
    assert "action" in df.columns
    assert "recovered" in df.columns
    assert df["recovered"].isin([0, 1]).all()


def test_model_training_and_artifacts_isolated(tmp_path):
    """Verify model training produces required artifacts without overwriting repo models."""
    meta = train_recovery_model(n_samples=500, seed=42, artifacts_dir=str(tmp_path))
    assert meta["model_name"] == "ReviveAI_ActionConditionedPredictor"
    assert meta["split_strategy"] == "GroupShuffleSplit(payment_group_id)"
    assert meta["train_payment_groups"] + meta["test_payment_groups"] == 500
    assert os.path.exists(meta["model_path"])
    assert os.path.exists(meta["pipeline_path"])

    predictor = RecoveryPredictor(models_dir=str(tmp_path))
    assert predictor.is_trained is True
    info = predictor.get_model_info()
    assert info["status"] == "trained"
    assert info["feature_schema"]["numeric"] == BASE_NUMERIC_FEATURES
    assert info["feature_schema"]["categorical"] == BASE_CATEGORICAL_FEATURES


def test_heuristic_fallback_explicitly_labeled(tmp_path):
    """When model artifacts are missing, predictor must explicitly label fallback_heuristic."""
    predictor = RecoveryPredictor(models_dir=str(tmp_path))
    assert predictor.is_trained is False
    info = predictor.get_model_info()
    assert info["status"] == "fallback_heuristic"

    probs = predictor.predict_recovery_probabilities({"amount": 2500.0, "failure_category": "expired_card"})
    for act in ACTIONS:
        assert probs[act]["source"] == "fallback_heuristic"
        assert probs[act]["model_version"] == "fallback_heuristic"
        assert 0.0 <= probs[act]["probability"] <= 1.0


def test_feature_schema_consistency():
    """Training and inference must share the exact same base feature schema."""
    df_row = extract_features_from_case({"amount": 1500.0}, "retry_later")
    assert set(BASE_NUMERIC_FEATURES + BASE_CATEGORICAL_FEATURES).issubset(set(df_row.columns))


def test_prediction_probabilities_validity():
    """Sanity test: all action predictions must be valid probabilities in [0, 1]."""
    predictor = get_recovery_predictor()
    context = {
        "amount": 3500.0,
        "payment_method": "card",
        "bank": "HDFC",
        "failure_category": "insufficient_funds",
        "merchant_category": "ecommerce",
        "hour": 14,
        "day_of_week": 2,
        "customer": {"tenure_days": 120, "previous_successful_payments": 10, "previous_failed_payments": 1},
    }
    probs = predictor.predict_recovery_probabilities(context)
    for act in ACTIONS:
        assert act in probs
        p = probs[act]["probability"]
        assert 0.0 <= p <= 1.0
        assert probs[act]["source"] == ("calibrated_ml_model" if predictor.is_trained else "fallback_heuristic")


def test_deterministic_reproducibility():
    """Identical input context must produce identical probability predictions."""
    predictor = get_recovery_predictor()
    context = {
        "amount": 2000.0,
        "payment_method": "upi",
        "bank": "ICICI",
        "failure_category": "insufficient_funds",
        "merchant_category": "saas_subscription",
        "hour": 10,
        "day_of_week": 1,
        "customer": {"tenure_days": 300, "previous_successful_payments": 25, "previous_failed_payments": 0},
    }
    p1 = predictor.predict_recovery_probabilities(context)
    p2 = predictor.predict_recovery_probabilities(context)
    for act in ACTIONS:
        assert p1[act]["probability"] == p2[act]["probability"]


def test_adverse_context_behavior():
    """Expired card must yield higher probability for payment_link than retry_now."""
    predictor = get_recovery_predictor()
    context_expired = {
        "amount": 2500.0,
        "payment_method": "card",
        "bank": "HDFC",
        "failure_category": "expired_card",
        "merchant_category": "ecommerce",
        "hour": 14,
        "day_of_week": 2,
        "customer": {"tenure_days": 50, "previous_successful_payments": 0, "previous_failed_payments": 5},
    }
    probs = predictor.predict_recovery_probabilities(context_expired)
    assert probs["payment_link"]["probability"] > probs["retry_now"]["probability"]


def test_evaluation_metrics_persisted():
    """Verify that evaluate_model persists valid ROC-AUC, PR-AUC, and calibration results."""
    eval_results = evaluate_model()
    metrics = eval_results["metrics"]
    assert "roc_auc" in metrics
    assert "pr_auc" in metrics
    assert "brier_score" in metrics
    assert metrics["roc_auc"] > 0.50
    assert metrics["brier_score"] < 0.35
