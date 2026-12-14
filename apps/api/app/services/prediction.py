"""
Recovery prediction service for ML-based recovery probability estimation and Expected Value scoring.
"""

import logging
from decimal import Decimal
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..config import get_action_cost
from ..models.recovery_case import RecoveryCase
from ..models.payment import Payment
from ..models.customer import Customer
from ..models.merchant import Merchant
from ..models.failure_diagnosis import FailureDiagnosis
from ..models.recovery_prediction import RecoveryPrediction
from ..models.audit_log import AuditLog
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)


class RecoveryPredictionService:
    def __init__(self):
        from ml.models.recovery_predictor import get_recovery_predictor
        self.predictor = get_recovery_predictor()

    def get_model_status(self) -> Dict[str, Any]:
        """Return live model metadata, version, and training status."""
        return self.predictor.get_model_info()

    def predict_recovery(
        self,
        case_id: int,
        prediction_mode: str = "ml_model",
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Predict action-conditioned recovery probability and Expected Value for each candidate action.
        Explicitly distinguishes trained ML predictions from fallback_heuristic.
        """
        logger.info(f"Predicting recovery for case {case_id} in {prediction_mode} mode")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Recovery case {case_id} not found")

            payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
            customer = db.query(Customer).filter(Customer.id == recovery_case.customer_id).first()
            merchant = db.query(Merchant).filter(Merchant.id == recovery_case.merchant_id).first()
            failure_diagnosis = db.query(FailureDiagnosis).filter(FailureDiagnosis.case_id == case_id).first()

            if not payment or not customer or not merchant:
                raise ValueError("Related entities not found")

            prediction_result: Dict[str, Any] = {
                "success": False,
                "predictions": {},
                "prediction_mode": prediction_mode,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {},
                "error": None,
            }

            if prediction_mode == "ml_model":
                prediction_result = self._predict_with_ml_model(
                    db, recovery_case, payment, customer, merchant, failure_diagnosis, prediction_result
                )
            else:
                prediction_result = self._predict_with_heuristics(
                    payment, customer, merchant, failure_diagnosis, prediction_result
                )

            if prediction_result["success"]:
                db.query(RecoveryPrediction).filter(RecoveryPrediction.case_id == case_id).delete()

                for action_type, pred_data in prediction_result["predictions"].items():
                    db.add(RecoveryPrediction(
                        case_id=case_id,
                        action_type=action_type,
                        probability=Decimal(str(round(float(pred_data["probability"]), 2))),
                        confidence=Decimal(str(round(float(pred_data.get("confidence", 0.8)), 2))),
                    ))

                best_action = max(
                    prediction_result["predictions"].items(),
                    key=lambda x: x[1]["expected_value"],
                )
                best_prob = float(best_action[1]["probability"])
                recovery_case.recovery_probability = Decimal(str(round(best_prob, 2)))
                recovery_case.expected_recovery = Decimal(str(round(float(recovery_case.amount) * best_prob, 2)))
                recovery_case.updated_at = datetime.now(timezone.utc)

                timeline_service = get_timeline_service()
                timeline_service.add_event_to_timeline(
                    case_id=case_id,
                    actor="prediction_service",
                    action="predict_recovery",
                    input_data={
                        "prediction_mode": prediction_mode,
                        "model_type": prediction_result["details"].get("model_type"),
                    },
                    decision_data={
                        "predictions": prediction_result["predictions"],
                        "best_action": best_action[0],
                        "best_probability": best_action[1]["probability"],
                        "best_expected_value": best_action[1]["expected_value"],
                    },
                    db=db,
                )

                db.add(AuditLog(
                    case_id=case_id,
                    actor="prediction_service",
                    action="predict_recovery",
                    input_json=str({"payment_id": payment.id, "prediction_mode": prediction_mode}),
                    decision_json=str({"predictions": prediction_result["predictions"]}),
                    policy_result="predicted",
                ))

                if should_close:
                    db.commit()
                else:
                    db.flush()

            return prediction_result

        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Error predicting recovery for case {case_id}: {str(e)}")
            return {
                "success": False,
                "predictions": {},
                "prediction_mode": prediction_mode,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {},
                "error": str(e),
            }
        finally:
            if should_close:
                db.close()

    def _compute_ev(self, probability: float, amount: float, action: str) -> float:
        cost = float(get_action_cost(action))
        return round((probability * amount) - cost, 2)

    def _predict_with_heuristics(
        self,
        payment: Payment,
        customer: Customer,
        merchant: Merchant,
        failure_diagnosis: Optional[FailureDiagnosis],
        prediction_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Predict recovery using explicitly labeled heuristic rules."""
        actions = ["wait", "send_notification", "generate_payment_link", "retry", "escalate", "stop"]
        base_probabilities = {
            "generate_payment_link": 0.75,
            "retry": 0.55,
            "wait": 0.50,
            "send_notification": 0.40,
            "escalate": 0.15,
            "stop": 0.05,
        }

        amount = float(payment.amount)
        predictions = {}

        for action in actions:
            prob = base_probabilities.get(action, 0.25)

            if failure_diagnosis:
                fc = failure_diagnosis.category
                if action == "retry":
                    if fc == "insufficient_funds":
                        prob *= 0.7
                    elif fc in ["expired_card", "FAIL_EXPIRED_CARD"]:
                        prob = 0.0
                    elif fc == "authentication_failed":
                        prob *= 0.5
                    elif fc in ["technical_error", "bank_declined", "bank_outage"]:
                        prob *= 0.3
                elif action == "generate_payment_link":
                    if fc in ["expired_card", "FAIL_EXPIRED_CARD"]:
                        prob = 0.85
                    elif fc in ["insufficient_funds", "authentication_failed"]:
                        prob = 0.75
                    elif fc in ["technical_error", "bank_declined"]:
                        prob = 0.80
                elif action == "wait":
                    if fc in ["bank_declined", "technical_error", "bank_outage"]:
                        prob = 0.70
                    elif fc in ["expired_card", "FAIL_EXPIRED_CARD"]:
                        prob = 0.0

            if action != "escalate":
                if amount > 10000:
                    prob *= 0.85
                elif amount > 5000:
                    prob *= 0.90

            if (customer.previous_recoveries or 0) > 0:
                prob *= 1.1
            elif (customer.previous_failed_payments or 0) > (customer.previous_successful_payments or 0):
                prob *= 0.9

            prob = max(0.0, min(1.0, prob))
            confidence = 0.65
            if failure_diagnosis and failure_diagnosis.confidence:
                confidence = (confidence + float(failure_diagnosis.confidence)) / 2.0

            predictions[action] = {
                "probability": round(prob, 4),
                "expected_value": self._compute_ev(prob, amount, action),
                "action_cost": float(get_action_cost(action)),
                "confidence": round(confidence, 3),
                "source": "fallback_heuristic",
                "model_version": "fallback_heuristic",
                "reasoning": f"Heuristic prediction based on failure category ({failure_diagnosis.category if failure_diagnosis else 'unknown'}), amount, and history",
            }

        prediction_result["success"] = True
        prediction_result["predictions"] = predictions
        prediction_result["details"] = {
            "model_type": "fallback_heuristic",
            "is_trained": False,
            "model_version": "fallback_heuristic",
            "factors_considered": ["failure_category", "amount", "customer_history"],
        }
        return prediction_result

    def _predict_with_ml_model(
        self,
        db: Session,
        recovery_case: RecoveryCase,
        payment: Payment,
        customer: Customer,
        merchant: Merchant,
        failure_diagnosis: Optional[FailureDiagnosis],
        prediction_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Predict recovery using trained action-conditioned ML model (with explicit fallback_heuristic labeling if untrained)."""
        from ..services.policy import get_policy_engine_service

        now_utc = datetime.now(timezone.utc)
        try:
            local_dt = now_utc.astimezone(ZoneInfo(merchant.timezone or "Asia/Kolkata"))
        except Exception:
            local_dt = now_utc

        time_since_min = 15.0
        if payment.created_at:
            created = payment.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            time_since_min = max(1.0, (now_utc - created).total_seconds() / 60.0)

        bank_health = get_policy_engine_service().check_bank_health(db, payment.bank)

        amount = float(payment.amount)
        context = {
            "amount": amount,
            "payment_method": payment.method.value if hasattr(payment.method, "value") else str(payment.method or "card"),
            "bank": payment.bank or "HDFC",
            "failure_category": failure_diagnosis.category if failure_diagnosis else (recovery_case.failure_category or "insufficient_funds"),
            "merchant_category": "ecommerce",
            "hour": local_dt.hour,
            "day_of_week": local_dt.weekday(),
            "retry_count": int(recovery_case.attempt_count or payment.attempt_count or 0),
            "time_since_failure": round(time_since_min, 2),
            "failure_streak": max(1, int(payment.attempt_count or 1)),
            "recent_bank_failure_rate": float(bank_health.get("failure_rate", 0.08)),
            "customer": {
                "tenure_days": customer.tenure_days if customer.tenure_days is not None else 180,
                "previous_successful_payments": customer.previous_successful_payments or 0,
                "previous_failed_payments": customer.previous_failed_payments or 0,
                "previous_recoveries": customer.previous_recoveries or 0,
            },
        }

        ml_probs = self.predictor.predict_recovery_probabilities(context)
        is_trained = bool(self.predictor.is_trained)
        model_info = self.predictor.get_model_info()

        # Map model actions to system RecoveryActionType
        retry_now_p = float(ml_probs.get("retry_now", {}).get("probability", 0.35))
        retry_later_p = float(ml_probs.get("retry_later", {}).get("probability", 0.45))
        mapping = {
            "retry": max(retry_now_p, retry_later_p),
            "generate_payment_link": float(ml_probs.get("payment_link", {}).get("probability", 0.70)),
            "send_notification": float(ml_probs.get("notification", {}).get("probability", 0.45)),
            "wait": float(ml_probs.get("wait", {}).get("probability", 0.40)),
            "escalate": float(ml_probs.get("escalate", {}).get("probability", 0.15)),
            "stop": 0.02,
        }

        source_label = "calibrated_ml_model" if is_trained else "fallback_heuristic"
        version_label = model_info["version"] if is_trained else "fallback_heuristic"

        predictions = {}
        for action, prob in mapping.items():
            prob_clamped = max(0.0, min(1.0, float(prob)))
            confidence = 0.85 if is_trained else 0.50
            if failure_diagnosis and failure_diagnosis.confidence:
                confidence = float((confidence + float(failure_diagnosis.confidence)) / 2.0)

            reasoning = (
                f"P(recovery|context, action={action})={prob_clamped:.3f} via {model_info['algorithm']} (v{version_label})"
                if is_trained
                else f"Fallback heuristic estimate for action={action} (trained ML model unavailable)"
            )

            predictions[action] = {
                "probability": round(prob_clamped, 4),
                "expected_value": self._compute_ev(prob_clamped, amount, action),
                "action_cost": float(get_action_cost(action)),
                "confidence": round(confidence, 3),
                "source": source_label,
                "model_version": version_label,
                "reasoning": reasoning,
            }

        prediction_result["success"] = True
        prediction_result["predictions"] = predictions
        prediction_result["details"] = {
            "model_type": source_label,
            "is_trained": is_trained,
            "model_version": version_label,
            "algorithm": model_info["algorithm"],
            "test_roc_auc": model_info.get("test_roc_auc"),
            "test_brier_score": model_info.get("test_brier_score"),
        }
        return prediction_result


# Singleton instance
prediction_service = RecoveryPredictionService()


def get_prediction_service() -> RecoveryPredictionService:
    return prediction_service
