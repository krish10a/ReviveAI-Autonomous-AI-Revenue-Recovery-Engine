"""
Bounded agent loop service that orchestrates the recovery process:
Diagnose -> Predict -> EV Rank -> Policy Barrier -> Bounded Execute -> Independent Verification.
"""

import logging
from decimal import Decimal
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..config import get_action_cost
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.payment import Payment
from ..models.customer import Customer
from ..models.merchant import Merchant
from ..models.recovery_action import RecoveryAction, RecoveryActionType, RecoveryActionStatus
from ..services.diagnosis import get_failure_diagnosis_service
from ..services.prediction import get_prediction_service
from ..services.policy import get_policy_engine_service
from ..services.executor import get_executor_service
from ..services.verification import get_verification_service
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)

ACTIVE_RECOVERY_ACTION_TYPES = {
    RecoveryActionType.RETRY,
    RecoveryActionType.GENERATE_PAYMENT_LINK,
    RecoveryActionType.SEND_NOTIFICATION,
}


class AgentLoopService:
    def __init__(self, max_iterations: int = 5):
        self.max_iterations = max_iterations
        self.bounded_actions = [
            "wait",
            "send_notification",
            "generate_payment_link",
            "retry",
            "escalate",
            "stop",
        ]

    def run_agent_loop(
        self,
        case_id: int,
        execution_mode: str = "simulation",
        eval_time: Optional[datetime] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """Run the bounded agent loop for a recovery case."""
        logger.info(f"Starting agent loop for case {case_id} [mode={execution_mode}]")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True

        try:
            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Recovery case {case_id} not found")

            loop_result: Dict[str, Any] = {
                "success": False,
                "case_id": case_id,
                "iterations": 0,
                "final_status": None,
                "recovered": False,
                "actions_taken": [],
                "error": None,
            }

            terminal_statuses = {
                RecoveryCaseStatus.RECOVERED,
                RecoveryCaseStatus.STOPPED,
                RecoveryCaseStatus.EXPIRED,
                RecoveryCaseStatus.ESCALATED,
                RecoveryCaseStatus.DEFERRED,
            }

            for iteration in range(self.max_iterations):
                db.refresh(recovery_case)
                if recovery_case.status in terminal_statuses:
                    loop_result["final_status"] = recovery_case.status.value
                    loop_result["recovered"] = recovery_case.status == RecoveryCaseStatus.RECOVERED
                    break

                iteration_result = self._run_single_iteration(
                    case_id=case_id,
                    iteration_num=iteration + 1,
                    execution_mode=execution_mode,
                    eval_time=eval_time,
                    db=db,
                )

                loop_result["iterations"] += 1
                loop_result["actions_taken"].extend(iteration_result.get("actions_taken", []))

                if iteration_result.get("recovered", False):
                    loop_result["recovered"] = True
                    loop_result["final_status"] = RecoveryCaseStatus.RECOVERED.value
                    break

                if iteration_result.get("should_break", False):
                    loop_result["final_status"] = iteration_result.get("terminal_status")
                    break

            db.refresh(recovery_case)
            loop_result["success"] = True
            loop_result["final_status"] = loop_result["final_status"] or (
                recovery_case.status.value if hasattr(recovery_case.status, "value") else str(recovery_case.status)
            )

            timeline_service = get_timeline_service()
            timeline_service.add_event_to_timeline(
                case_id=case_id,
                actor="agent_loop_service",
                action="agent_loop_completed",
                input_data={"max_iterations": self.max_iterations, "execution_mode": execution_mode},
                decision_data={
                    "iterations": loop_result["iterations"],
                    "final_status": loop_result["final_status"],
                    "recovered": loop_result["recovered"],
                    "actions_taken": loop_result["actions_taken"],
                },
                db=db,
            )

            if should_close:
                db.commit()
            else:
                db.flush()
            return loop_result

        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Error in agent loop for case {case_id}: {str(e)}", exc_info=True)
            return {
                "success": False,
                "case_id": case_id,
                "iterations": 0,
                "final_status": None,
                "recovered": False,
                "actions_taken": [],
                "error": str(e),
            }
        finally:
            if should_close:
                db.close()

    def _run_single_iteration(
        self,
        case_id: int,
        iteration_num: int,
        execution_mode: str,
        eval_time: Optional[datetime],
        db: Session,
    ) -> Dict[str, Any]:
        iteration_result: Dict[str, Any] = {
            "actions_taken": [],
            "recovered": False,
            "should_break": False,
            "terminal_status": None,
        }

        diagnosis_service = get_failure_diagnosis_service()
        prediction_service = get_prediction_service()
        policy_service = get_policy_engine_service()
        executor_service = get_executor_service()
        verification_service = get_verification_service()

        recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
        if not recovery_case:
            raise ValueError(f"Recovery case {case_id} not found")

        payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
        customer = db.query(Customer).filter(Customer.id == recovery_case.customer_id).first()
        merchant = db.query(Merchant).filter(Merchant.id == recovery_case.merchant_id).first()
        if not all([payment, customer, merchant]):
            raise ValueError("Related entities not found")

        # 1. DIAGNOSE
        diagnosis_result = diagnosis_service.diagnose_failure(
            case_id=case_id,
            diagnosis_mode="rule_based",
            db=db,
        )
        if not diagnosis_result.get("success"):
            iteration_result["error"] = diagnosis_result.get("error")
            iteration_result["should_break"] = True
            return iteration_result

        # 2. PREDICT (Action-conditioned P(recovery|context, action) + EV)
        prediction_result = prediction_service.predict_recovery(
            case_id=case_id,
            prediction_mode="ml_model",
            db=db,
        )
        if not prediction_result.get("success"):
            iteration_result["error"] = prediction_result.get("error")
            iteration_result["should_break"] = True
            return iteration_result

        predictions = prediction_result["predictions"]
        amount = float(recovery_case.amount)

        # Rank active recovery candidates by Expected Value (EV = P * amount - cost)
        # Skip actions already attempted and failed in earlier iterations of this loop
        already_tried = {
            a.action_type
            for a in db.query(RecoveryAction).filter(
                RecoveryAction.case_id == case_id,
                RecoveryAction.status.in_([RecoveryActionStatus.EXECUTED, RecoveryActionStatus.FAILED]),
            ).all()
            if a.action_type in ACTIVE_RECOVERY_ACTION_TYPES
        }

        active_candidates: List[Dict[str, Any]] = []
        for act_enum in ACTIVE_RECOVERY_ACTION_TYPES:
            if act_enum in already_tried:
                continue
            pred_data = predictions.get(act_enum.value)
            if not pred_data:
                continue
            prob = float(pred_data["probability"])
            ev = float(pred_data.get("expected_value", (prob * amount) - float(get_action_cost(act_enum))))
            active_candidates.append({
                "action_type": act_enum,
                "probability": prob,
                "expected_value": ev,
                "source": pred_data.get("source", "unknown"),
                "reasoning": pred_data.get("reasoning", f"EV=₹{ev:.2f} (P={prob:.2f})"),
            })

        active_candidates.sort(key=lambda c: c["expected_value"], reverse=True)

        # 3. POLICY EVALUATION (evaluate best EV candidate(s); on denial, select policy fallback)
        selected_action: Optional[RecoveryAction] = None
        fallback_rec: Optional[str] = None
        last_denied_reason: Optional[str] = None

        for cand in active_candidates:
            if cand["expected_value"] <= 0:
                continue
            proposed = RecoveryAction(
                case_id=case_id,
                action_type=cand["action_type"],
                reason=cand["reasoning"],
                predicted_success_probability=Decimal(str(round(cand["probability"], 2))),
                expected_value=Decimal(str(round(cand["expected_value"], 2))),
                status=RecoveryActionStatus.PROPOSED,
            )
            db.add(proposed)
            db.flush()

            pol_res = policy_service.evaluate_action(
                case_id=case_id,
                action=proposed,
                merchant=merchant,
                eval_time=eval_time,
                db=db,
            )
            if pol_res["allowed"]:
                selected_action = proposed
                break
            fallback_rec = pol_res.get("fallback_recommended_action")
            last_denied_reason = pol_res.get("denied_reason")

        # If no active recovery action was allowed/viable, route to policy-mandated protective action
        if selected_action is None:
            protective_str = fallback_rec or "stop"
            try:
                protective_enum = RecoveryActionType(protective_str)
            except ValueError:
                protective_enum = RecoveryActionType.STOP

            protective_action = RecoveryAction(
                case_id=case_id,
                action_type=protective_enum,
                reason=last_denied_reason or "No positive-EV recovery action permitted by policy",
                predicted_success_probability=Decimal("0.00"),
                expected_value=Decimal("0.00"),
                status=RecoveryActionStatus.PROPOSED,
            )
            db.add(protective_action)
            db.flush()

            pol_prot = policy_service.evaluate_action(
                case_id=case_id,
                action=protective_action,
                merchant=merchant,
                eval_time=eval_time,
                db=db,
            )
            if not pol_prot["allowed"]:
                # Ultimate hard-stop safety
                stop_action = RecoveryAction(
                    case_id=case_id,
                    action_type=RecoveryActionType.STOP,
                    reason=pol_prot.get("denied_reason") or "Terminal policy stop",
                    predicted_success_probability=Decimal("0.00"),
                    expected_value=Decimal("0.00"),
                    status=RecoveryActionStatus.PROPOSED,
                )
                db.add(stop_action)
                db.flush()
                pol_stop = policy_service.evaluate_action(
                    case_id=case_id,
                    action=stop_action,
                    merchant=merchant,
                    eval_time=eval_time,
                    db=db,
                )
                if pol_stop["allowed"]:
                    selected_action = stop_action
            else:
                selected_action = protective_action

        if selected_action is None:
            iteration_result["should_break"] = True
            iteration_result["terminal_status"] = "stopped"
            return iteration_result

        # 4. BOUNDED EXECUTION
        exec_res = executor_service.execute_action(
            case_id=case_id,
            action=selected_action,
            execution_mode=execution_mode,
            db=db,
        )

        act_entry: Dict[str, Any] = {
            "action_id": selected_action.id,
            "action_type": selected_action.action_type.value,
            "execution_mode": execution_mode,
            "success": exec_res["success"],
            "details": exec_res.get("details", {}),
        }
        if not exec_res["success"]:
            act_entry["error"] = exec_res.get("error")
        iteration_result["actions_taken"].append(act_entry)

        if not exec_res["success"]:
            iteration_result["should_break"] = True
            return iteration_result

        # 5. INDEPENDENT VERIFICATION
        ver_res = verification_service.verify_recovery(
            case_id=case_id,
            action_id=selected_action.id,
            verification_mode=execution_mode,
            db=db,
        )
        act_entry["verified"] = ver_res.get("success", False)
        act_entry["recovered"] = ver_res.get("recovered", False)

        if ver_res.get("recovered"):
            iteration_result["recovered"] = True
            iteration_result["should_break"] = True
            iteration_result["terminal_status"] = RecoveryCaseStatus.RECOVERED.value
        elif selected_action.action_type in {RecoveryActionType.STOP, RecoveryActionType.ESCALATE, RecoveryActionType.WAIT}:
            iteration_result["should_break"] = True
            if selected_action.action_type == RecoveryActionType.STOP:
                iteration_result["terminal_status"] = RecoveryCaseStatus.STOPPED.value
            elif selected_action.action_type == RecoveryActionType.ESCALATE:
                iteration_result["terminal_status"] = RecoveryCaseStatus.ESCALATED.value
            else:
                iteration_result["terminal_status"] = RecoveryCaseStatus.DEFERRED.value

        recovery_case.updated_at = datetime.now(timezone.utc)
        return iteration_result


# Singleton instance
agent_loop_service = AgentLoopService()


def get_agent_loop_service() -> AgentLoopService:
    return agent_loop_service
