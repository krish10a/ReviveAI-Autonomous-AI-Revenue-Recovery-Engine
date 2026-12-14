"""
Bounded Executor Service for ReviveAI.
Strictly accepts only typed, policy-approved recovery actions.
Enforces explicit execution_mode (simulation, razorpay_test, manual) without silent fallbacks.
"""

import os
import json
import logging
import uuid
from typing import Dict, Any, Optional
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.payment import Payment
from ..models.customer import Customer
from ..models.merchant import Merchant
from ..models.recovery_action import RecoveryAction, RecoveryActionType, RecoveryActionStatus
from ..models.policy_decision import PolicyDecision, PolicyDecisionResult
from ..models.audit_log import AuditLog
from ..models.communication import Communication, CommunicationChannel
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)

ALLOWED_ACTIONS = {
    RecoveryActionType.WAIT,
    RecoveryActionType.SEND_NOTIFICATION,
    RecoveryActionType.GENERATE_PAYMENT_LINK,
    RecoveryActionType.RETRY,
    RecoveryActionType.ESCALATE,
    RecoveryActionType.STOP,
}

VALID_MODES = {"razorpay_test", "simulation", "manual"}


class BoundedExecutorService:
    def execute_action(
        self,
        case_id: int,
        action: RecoveryAction,
        execution_mode: str = "simulation",
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Execute a policy-approved, typed recovery action.
        Guarantees:
          - Rejects untyped/unknown action types.
          - Verifies policy approval (status == APPROVED + PolicyDecision == ALLOWED) immediately before execution.
          - Stores execution_mode on every action.
          - Never silently falls back from razorpay_test to simulation.
        """
        if execution_mode not in VALID_MODES:
            raise ValueError(f"Invalid execution_mode '{execution_mode}'. Must be one of {VALID_MODES}")

        # 1. Strict Type Enforcement
        if action.action_type not in ALLOWED_ACTIONS:
            try:
                action_enum = RecoveryActionType(str(action.action_type).lower())
            except ValueError:
                raise ValueError(f"CRITICAL: Bounded executor rejected untyped action: {action.action_type}")
        else:
            action_enum = action.action_type

        action_type_str = action_enum.value
        logger.info(f"BoundedExecutor executing {action_type_str} for case #{case_id} [mode={execution_mode}]")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            # Re-bind action to active session if needed
            db_action = db.query(RecoveryAction).filter(RecoveryAction.id == getattr(action, "id", None)).first() if getattr(action, "id", None) else None
            target_action = db_action or action

            # 2. Immediate Pre-Execution Policy Approval Gate
            if target_action.status != RecoveryActionStatus.APPROVED:
                raise PermissionError(
                    f"Policy barrier violation: action #{getattr(target_action, 'id', None)} has status '{target_action.status}', expected APPROVED"
                )

            policy_decision = db.query(PolicyDecision).filter(
                PolicyDecision.action_id == target_action.id,
                PolicyDecision.case_id == case_id,
                PolicyDecision.result == PolicyDecisionResult.ALLOWED,
            ).first()
            if not policy_decision:
                raise PermissionError(
                    f"Policy barrier violation: no ALLOWED PolicyDecision found for action #{target_action.id}"
                )

            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Case #{case_id} not found")

            payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
            customer = db.query(Customer).filter(Customer.id == recovery_case.customer_id).first()
            merchant = db.query(Merchant).filter(Merchant.id == recovery_case.merchant_id).first()

            if not payment or not customer or not merchant:
                raise ValueError("Incomplete entity relations for execution")

            execution_result: Dict[str, Any] = {
                "success": False,
                "action_type": action_type_str,
                "execution_mode": execution_mode,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {},
                "error": None,
            }

            # 3. Bounded Action Execution
            if action_enum == RecoveryActionType.WAIT:
                scheduled_time = datetime.now(timezone.utc) + timedelta(minutes=60)
                target_action.scheduled_at = scheduled_time
                recovery_case.status = RecoveryCaseStatus.DEFERRED
                execution_result["success"] = True
                execution_result["details"] = {
                    "message": "WAIT state enqueued; recovery deferred for re-evaluation",
                    "scheduled_at": scheduled_time.isoformat(),
                    "case_status": RecoveryCaseStatus.DEFERRED.value,
                    "execution_mode": execution_mode,
                    "reason": target_action.reason or "Policy mandated deferral",
                }

            elif action_enum == RecoveryActionType.SEND_NOTIFICATION:
                is_sim = execution_mode == "simulation"
                comm = Communication(
                    case_id=case_id,
                    customer_id=customer.id,
                    channel=CommunicationChannel.EMAIL,
                    message_body=f"Dear {customer.name}, your payment of INR {payment.amount} encountered an issue. Please update your payment method.",
                    sent_at=datetime.now(timezone.utc),
                    delivered=False,
                    delivery_status="simulated_logged" if is_sim else "queued_provider",
                    execution_mode=execution_mode,
                )
                db.add(comm)
                db.flush()
                execution_result["success"] = True
                execution_result["details"] = {
                    "channel": "email",
                    "recipient": customer.email,
                    "template": "payment_recovery_reminder",
                    "communication_id": comm.id,
                    "delivered": False,
                    "delivery_status": comm.delivery_status,
                    "is_simulated": is_sim,
                    "execution_mode": execution_mode,
                }

            elif action_enum == RecoveryActionType.GENERATE_PAYMENT_LINK:
                if execution_mode == "razorpay_test":
                    execution_result = self._generate_payment_link_razorpay(payment, customer, merchant, execution_result)
                else:
                    execution_result = self._generate_payment_link_simulation(payment, execution_result)

            elif action_enum == RecoveryActionType.RETRY:
                if execution_mode == "razorpay_test":
                    execution_result = self._execute_retry_razorpay(execution_result)
                else:
                    execution_result = self._execute_retry_simulation(execution_result)

            elif action_enum == RecoveryActionType.ESCALATE:
                recovery_case.status = RecoveryCaseStatus.ESCALATED
                execution_result["success"] = True
                execution_result["details"] = {
                    "message": "Case escalated to Human Operations Queue",
                    "case_status": RecoveryCaseStatus.ESCALATED.value,
                    "execution_mode": execution_mode,
                    "escalation_reason": target_action.reason or "High value transaction / manual review required",
                }

            elif action_enum == RecoveryActionType.STOP:
                recovery_case.status = RecoveryCaseStatus.STOPPED
                recovery_case.closed_at = datetime.now(timezone.utc)
                execution_result["success"] = True
                execution_result["details"] = {
                    "message": "Recovery lifecycle permanently stopped",
                    "case_status": RecoveryCaseStatus.STOPPED.value,
                    "execution_mode": execution_mode,
                    "reason": target_action.reason or "Terminal policy stop",
                }

            # Increment attempt counter only on successful active recovery dispatches
            if execution_result["success"] and action_enum in [RecoveryActionType.RETRY, RecoveryActionType.GENERATE_PAYMENT_LINK]:
                recovery_case.attempt_count = (recovery_case.attempt_count or 0) + 1
                payment.attempt_count = (payment.attempt_count or 0) + 1

            # Update Action Entity
            target_action.execution_mode = execution_mode
            target_action.status = RecoveryActionStatus.EXECUTED if execution_result["success"] else RecoveryActionStatus.FAILED
            target_action.executed_at = datetime.now(timezone.utc)
            target_action.result = json.dumps(execution_result["details"] if execution_result["success"] else {"error": execution_result.get("error")})
            recovery_case.updated_at = datetime.now(timezone.utc)

            # Sync back if caller passed an unattached reference
            if target_action is not action:
                action.status = target_action.status
                action.execution_mode = target_action.execution_mode
                action.executed_at = target_action.executed_at
                action.scheduled_at = target_action.scheduled_at
                action.result = target_action.result

            timeline_service = get_timeline_service()
            timeline_service.add_event_to_timeline(
                case_id=case_id,
                actor="BoundedExecutor",
                action=f"EXECUTE_{action_type_str.upper()}",
                input_data={
                    "execution_mode": execution_mode,
                    "action_type": action_type_str,
                    "policy_decision_id": policy_decision.id,
                },
                decision_data=execution_result["details"] if execution_result["success"] else {"error": execution_result.get("error")},
                db=db,
            )

            db.add(AuditLog(
                case_id=case_id,
                actor="BoundedExecutor",
                action=f"EXECUTE_{action_type_str.upper()}",
                input_json=json.dumps({"action_id": target_action.id, "mode": execution_mode}),
                decision_json=json.dumps(execution_result),
                policy_result="EXECUTED" if execution_result["success"] else "FAILED",
            ))

            if should_close:
                db.commit()
            else:
                db.flush()

            return execution_result

        except (PermissionError, ValueError):
            if should_close:
                db.rollback()
            raise
        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Executor failed for case #{case_id}: {str(e)}", exc_info=True)
            return {
                "success": False,
                "action_type": action_type_str,
                "execution_mode": execution_mode,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {},
                "error": str(e),
            }
        finally:
            if should_close:
                db.close()

    def _generate_payment_link_razorpay(self, payment: Payment, customer: Customer, merchant: Merchant, res: Dict) -> Dict:
        """Call real Razorpay test-mode Payment Links API. Never silently falls back to simulation."""
        key_id = merchant.razorpay_key_id or os.getenv("RAZORPAY_KEY_ID")
        key_secret = merchant.razorpay_key_secret or os.getenv("RAZORPAY_KEY_SECRET")

        if not key_id or not key_secret or key_id in ("test_key_id", "your_razorpay_key_id_here"):
            res["success"] = False
            res["error"] = "Razorpay test-mode credentials are not configured (missing RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET)."
            return res

        try:
            url = "https://api.razorpay.com/v1/payment_links"
            payload = {
                "amount": int(payment.amount * 100),
                "currency": payment.currency or "INR",
                "description": f"Recovery for Payment #{payment.id}",
                "customer": {
                    "name": customer.name,
                    "email": customer.email,
                    "contact": customer.phone,
                },
                "notify": {"sms": False, "email": True},
                "reminder_enable": True,
            }
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, auth=(key_id, key_secret), json=payload)
            if resp.status_code in [200, 201]:
                data = resp.json()
                res["success"] = True
                res["details"] = {
                    "provider_reference": data.get("id"),
                    "payment_link": data.get("short_url"),
                    "status": data.get("status"),
                    "amount": str(payment.amount),
                    "execution_mode": "razorpay_test",
                    "is_simulated": False,
                }
                return res
            res["success"] = False
            res["error"] = f"Razorpay test API error HTTP {resp.status_code}: {resp.text[:200]}"
            return res
        except Exception as e:
            res["success"] = False
            res["error"] = f"Razorpay test API request failed: {str(e)}"
            return res

    def _generate_payment_link_simulation(self, payment: Payment, res: Dict) -> Dict:
        link_id = f"plink_sim_{uuid.uuid4().hex[:12]}"
        link_url = f"https://sim.reviveai.local/pay/{link_id}"
        res["success"] = True
        res["details"] = {
            "provider_reference": link_id,
            "simulated_payment_link": link_url,
            "amount": str(payment.amount),
            "currency": payment.currency or "INR",
            "execution_mode": "simulation",
            "is_simulated": True,
            "message": "Simulated payment link generated (not a live Razorpay link)",
        }
        return res

    def _execute_retry_razorpay(self, res: Dict) -> Dict:
        res["success"] = False
        res["error"] = (
            "Razorpay test mode does not support arbitrary server-side silent card retries without recurring mandate auth. "
            "Use generate_payment_link in razorpay_test mode or run in simulation mode."
        )
        return res

    def _execute_retry_simulation(self, res: Dict) -> Dict:
        res["success"] = True
        res["details"] = {
            "execution_mode": "simulation",
            "is_simulated": True,
            "message": "Simulated gateway retry dispatched",
            "simulated_gateway_ref": f"pay_retry_sim_{uuid.uuid4().hex[:10]}",
        }
        return res


bounded_executor = BoundedExecutorService()


def get_executor_service() -> BoundedExecutorService:
    return bounded_executor
