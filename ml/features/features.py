"""
Feature transformation pipeline for ReviveAI Recovery Engine.
"""

from typing import Dict, Any
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler, FunctionTransformer
from sklearn.pipeline import Pipeline


BASE_NUMERIC_FEATURES = [
    "amount",
    "hour",
    "day_of_week",
    "customer_tenure",
    "previous_successful_payments",
    "previous_failed_payments",
    "previous_recoveries",
    "retry_count",
    "time_since_failure",
    "failure_streak",
    "amount_relative_to_customer_history",
    "recent_bank_failure_rate",
    "historical_success_rate",
]

INTERACTION_NUMERIC_FEATURES = [
    "is_retry_action",
    "bank_degraded_x_retry",
    "high_amount_x_escalate",
    "retry_count_x_retry",
]

NUMERIC_FEATURES = BASE_NUMERIC_FEATURES + INTERACTION_NUMERIC_FEATURES

BASE_CATEGORICAL_FEATURES = [
    "payment_method",
    "bank",
    "failure_category",
    "merchant_category",
    "action",
]

CATEGORICAL_FEATURES = BASE_CATEGORICAL_FEATURES + ["failure_action_pair"]


def add_interaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute action-conditioned interaction features identically for training and inference."""
    out = df.copy()
    action_series = out["action"].astype(str).str.lower()
    fc_series = out["failure_category"].astype(str).str.lower()
    is_retry = action_series.isin(["retry_now", "retry_later", "retry"]).astype(float)
    is_escalate = (action_series == "escalate").astype(float)

    out["is_retry_action"] = is_retry
    out["bank_degraded_x_retry"] = (out["recent_bank_failure_rate"].astype(float) > 0.25).astype(float) * is_retry
    out["high_amount_x_escalate"] = (out["amount"].astype(float) > 10000.0).astype(float) * is_escalate
    out["retry_count_x_retry"] = out["retry_count"].astype(float) * is_retry
    out["failure_action_pair"] = fc_series + "__" + action_series
    return out


def build_feature_pipeline() -> Pipeline:
    """Build a composable scikit-learn feature preprocessor with deterministic interaction engineering."""
    transformer = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )
    return Pipeline([
        ("interactions", FunctionTransformer(add_interaction_features, validate=False)),
        ("encoder", transformer),
    ])


def extract_features_from_case(case_context: Dict[str, Any], action: str) -> pd.DataFrame:
    """Transform raw recovery case context and candidate action into a single-row DataFrame."""
    amount = float(case_context.get("amount", 2000.0))
    customer_history = case_context.get("customer", {})

    prev_success = float(customer_history.get("previous_successful_payments", 5))
    prev_failed = float(customer_history.get("previous_failed_payments", 1))
    total = prev_success + prev_failed + 1.0

    row = {
        "amount": amount,
        "payment_method": str(case_context.get("payment_method", "card")).lower(),
        "bank": str(case_context.get("bank", "HDFC")),
        "failure_category": str(case_context.get("failure_category", "insufficient_funds")),
        "merchant_category": str(case_context.get("merchant_category", "ecommerce")),
        "hour": int(case_context.get("hour", 14)),
        "day_of_week": int(case_context.get("day_of_week", 2)),
        "customer_tenure": float(customer_history.get("tenure_days", 180)),
        "previous_successful_payments": prev_success,
        "previous_failed_payments": prev_failed,
        "previous_recoveries": float(customer_history.get("previous_recoveries", 0)),
        "retry_count": int(case_context.get("retry_count", 0)),
        "time_since_failure": float(case_context.get("time_since_failure", 15.0)),
        "failure_streak": int(case_context.get("failure_streak", 1)),
        "amount_relative_to_customer_history": float(case_context.get("amount_relative", 1.0)),
        "recent_bank_failure_rate": float(case_context.get("recent_bank_failure_rate", 0.08)),
        "historical_success_rate": (prev_success + 1.0) / (total + 1.0),
        "action": str(action).lower(),
    }
    return pd.DataFrame([row])
