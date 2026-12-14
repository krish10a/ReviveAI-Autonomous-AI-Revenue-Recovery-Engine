"""
Model training script for ReviveAI Action-Conditioned Recovery Predictor.
Trains a calibrated LogisticRegression model to predict P(success | context, action).
Splits strictly by payment_group_id so no underlying payment spans train and test.
"""

import os
import sys
import json
from typing import Dict, Any, Optional
import joblib
from datetime import datetime, timezone
import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import LogisticRegression
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import roc_auc_score, brier_score_loss, log_loss

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from ml.datasets.synthetic_generator import generate_synthetic_recovery_dataset, ACTIONS
from ml.features.features import (
    build_feature_pipeline,
    BASE_NUMERIC_FEATURES,
    BASE_CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
)


ARTIFACTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")
os.makedirs(ARTIFACTS_DIR, exist_ok=True)


def train_recovery_model(
    n_samples: int = 5000,
    seed: int = 42,
    artifacts_dir: Optional[str] = None,
) -> Dict[str, Any]:
    target_dir = artifacts_dir or ARTIFACTS_DIR
    os.makedirs(target_dir, exist_ok=True)

    print(f"Generating synthetic dataset with {n_samples} base payments (seed={seed})...")
    df = generate_synthetic_recovery_dataset(n_samples=n_samples, seed=seed)
    total_records = len(df)
    print(f"Total action-conditioned records: {total_records}")

    input_cols = BASE_NUMERIC_FEATURES + BASE_CATEGORICAL_FEATURES
    X = df[input_cols].copy()
    y = df["recovered"].values
    groups = df["payment_group_id"].values

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    train_idx, test_idx = next(splitter.split(X, y, groups=groups))

    train_groups = set(groups[train_idx])
    test_groups = set(groups[test_idx])
    assert train_groups.isdisjoint(test_groups), "Group leakage detected between train and test splits!"

    X_train, X_test = X.iloc[train_idx].reset_index(drop=True), X.iloc[test_idx].reset_index(drop=True)
    y_train, y_test = y[train_idx], y[test_idx]
    print(f"Train size: {len(X_train)} ({len(train_groups)} payments), Test size: {len(X_test)} ({len(test_groups)} payments)")

    # 1. Fit Feature Transformer (including deterministic interaction engineering)
    feature_pipeline = build_feature_pipeline()
    X_train_trans = feature_pipeline.fit_transform(X_train)
    X_test_trans = feature_pipeline.transform(X_test)

    # 2. Train Base Model & Probability Calibration
    print("Training calibrated classifier...")
    base_model = LogisticRegression(C=1.0, max_iter=1000, random_state=seed)
    calibrated_model = CalibratedClassifierCV(estimator=base_model, cv=5, method="sigmoid")
    calibrated_model.fit(X_train_trans, y_train)

    # 3. Validate on Held-Out Payment Group Test Set
    y_pred_proba = calibrated_model.predict_proba(X_test_trans)[:, 1]
    roc_auc = float(roc_auc_score(y_test, y_pred_proba))
    brier = float(brier_score_loss(y_test, y_pred_proba))
    loss = float(log_loss(y_test, y_pred_proba))

    print("Validation Metrics on Held-out Test Set (Payment-Grouped Split):")
    print(f"  ROC-AUC: {roc_auc:.4f}")
    print(f"  Brier Score: {brier:.4f}")
    print(f"  Log Loss: {loss:.4f}")

    # 4. Serialize Artifacts
    model_path = os.path.join(target_dir, "model.pkl")
    pipeline_path = os.path.join(target_dir, "feature_pipeline.pkl")
    metadata_path = os.path.join(target_dir, "metadata.json")
    test_data_path = os.path.join(target_dir, "test_dataset.pkl")
    train_data_path = os.path.join(target_dir, "train_dataset.pkl")

    joblib.dump(calibrated_model, model_path)
    joblib.dump(feature_pipeline, pipeline_path)
    joblib.dump((X_test, y_test), test_data_path)
    joblib.dump((X_train, y_train), train_data_path)

    metadata = {
        "model_name": "ReviveAI_ActionConditionedPredictor",
        "version": "2.1.0",
        "algorithm": "CalibratedClassifierCV(LogisticRegression)",
        "training_timestamp": datetime.now(timezone.utc).isoformat(),
        "training_seed": seed,
        "base_payments": n_samples,
        "dataset_size": total_records,
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "train_payment_groups": len(train_groups),
        "test_payment_groups": len(test_groups),
        "split_strategy": "GroupShuffleSplit(payment_group_id)",
        "actions": ACTIONS,
        "input_numeric_features": BASE_NUMERIC_FEATURES,
        "input_categorical_features": BASE_CATEGORICAL_FEATURES,
        "engineered_numeric_features": NUMERIC_FEATURES,
        "engineered_categorical_features": CATEGORICAL_FEATURES,
        "test_roc_auc": round(roc_auc, 4),
        "test_brier_score": round(brier, 4),
        "test_log_loss": round(loss, 4),
        "model_file": "model.pkl",
        "pipeline_file": "feature_pipeline.pkl",
        "model_path": model_path,
        "pipeline_path": pipeline_path,
    }

    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print(f"Serialized artifacts to {target_dir}:")
    print(f"  - model.pkl ({os.path.getsize(model_path)} bytes)")
    print(f"  - feature_pipeline.pkl ({os.path.getsize(pipeline_path)} bytes)")
    print("  - metadata.json")

    return metadata


if __name__ == "__main__":
    train_recovery_model()
