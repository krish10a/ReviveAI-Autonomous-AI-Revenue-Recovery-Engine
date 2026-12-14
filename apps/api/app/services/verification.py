"""
Independent Verification Service for ReviveAI.
Crucial Architectural Principle: Never trust executor self-reported success as proof of settlement.
Verification independently validates a payment.captured PaymentEvent (real webhook or separate simulated event),
verifies payment reference, amount, case association, and event identity, and writes an append-only RecoveryLedger entry.
"""

import logging
import json
import uuid
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..database import SessionLocal
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.payment import Payment, PaymentStatus
from ..models.payment_event import PaymentEvent
from ..models.recovery_action import RecoveryAction, RecoveryActionStatus
from ..models.recovery_ledger import RecoveryLedger
from ..models.audit_log import AuditLog
from ..config import get_action_cost
from ..services.timeline import get_timeline_service
from ..services.payment_event import get_payment_event_service

logger = logging.getLogger(__name__)


class IndependentVerificationService:
    def calculate_accumulated_action_cost(self, db: Session, case_id: int) -> Decimal:
        """Calculate actual accumulated recovery cost from executed/verified actions on this case."""
        actions = db.query(RecoveryAction).filter(
            RecoveryAction.case_id == case_id,
            RecoveryAction.status.in_([RecoveryActionStatus.EXECUTED, RecoveryActionStatus.VERIFIED]),
        ).all()

        total_cost = Decimal("0.00")
        for act in actions:
            total_cost += get_action_cost(act.action_type)
        return total_cost

    def _emit_simulated_capture_event(
        self,
        db: Session,
        payment: Payment,
        recovery_case: RecoveryCase,
        action: RecoveryAction,
    ) -> Optional[PaymentEvent]:
        """Generate and process a separate simulated payment.captured event via PaymentEventService."""
        sim_event_id = f"sim_evt_{uuid.uuid4().hex[:12]}"
        if not payment.razorpay_payment_id:
            payment.razorpay_payment_id = f"pay_sim_{payment.id}_{uuid.uuid4().hex[:6]}"
            db.flush()

        payload = {
            "payment": {
                "entity": {
                    "id": payment.razorpay_payment_id,
                    "amount": int(Decimal(str(payment.amount)) * 100),
                    "currency": payment.currency or "INR",
                    "status": "captured",
                    "simulated": True,
                    "notes": {
                        "internal_payment_id": payment.id,
                        "case_id": recovery_case.id,
                        "action_id": action.id,
                    },
                }
            }
        }
        pe_res = get_payment_event_service().process_webhook_event(
            event_type="payment.captured",
            event_payload=payload,
            razorpay_event_id=sim_event_id,
            raw_payload_str=json.dumps({"event": "payment.captured", "simulated": True, "payload": payload}),
            db=db,
        )
        if not pe_res.get("success"):
            return None
        return db.query(PaymentEvent).filter(PaymentEvent.razorpay_event_id == sim_event_id).first()

    def verify_recovery(
        self,
        case_id: int,
        action_id: Optional[int] = None,
        verification_mode: str = "simulation",
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Independently evaluate whether money was actually recovered into the merchant account.
        Never uses executor self-reported success as proof of settlement.
        """
        logger.info(f"IndependentVerification validating case #{case_id} [mode={verification_mode}]")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Recovery case #{case_id} not found")

            payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
            if not payment:
                raise ValueError(f"Payment for case #{case_id} not found")

            if action_id:
                action = db.query(RecoveryAction).filter(RecoveryAction.id == action_id).first()
            else:
                action = db.query(RecoveryAction).filter(
                    RecoveryAction.case_id == case_id,
                    RecoveryAction.status.in_([
                        RecoveryActionStatus.EXECUTED,
                        RecoveryActionStatus.APPROVED,
                        RecoveryActionStatus.VERIFIED,
                    ]),
                ).order_by(RecoveryAction.executed_at.desc(), RecoveryAction.id.desc()).first()

            if not action:
                raise ValueError(f"No active or executed action to verify for case #{case_id}")

            act_type = action.action_type.value if hasattr(action.action_type, "value") else str(action.action_type)
            act_type_str = str(act_type).lower()

            verification_result: Dict[str, Any] = {
                "success": True,
                "recovered": False,
                "case_id": case_id,
                "action_id": action.id,
                "action_type": act_type_str,
                "verification_mode": verification_mode,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {},
            }

            # Protective actions (STOP, WAIT, ESCALATE) never claim revenue recovery
            if act_type_str in ["escalate", "stop", "wait"]:
                recovered = False
                provider_ref = None
                verification_result["details"] = {
                    "proof_source": "protective_policy_barrier",
                    "action_type": act_type_str,
                    "message": f"Action {act_type_str.upper()} is a protective policy barrier; no recovery attempted or claimed.",
                }
            else:
                # 1. Look for existing independent payment.captured event
                captured_event = db.query(PaymentEvent).filter(
                    PaymentEvent.payment_id == payment.id,
                    PaymentEvent.event_type == "payment.captured",
                    PaymentEvent.processed == True,
                ).first()

                # 2. In simulation mode, if no capture event yet, evaluate simulated settlement & emit PaymentEvent
                if not captured_event and verification_mode == "simulation":
                    if self._verify_simulation_outcome(payment, action):
                        captured_event = self._emit_simulated_capture_event(db, payment, recovery_case, action)

                if captured_event:
                    # Validate event identity, payment association, and amount
                    amount_ok = Decimal(str(payment.amount)) == Decimal(str(recovery_case.amount))
                    if captured_event.payment_id == payment.id and amount_ok:
                        recovered = True
                        provider_ref = captured_event.razorpay_event_id
                        is_sim_evt = provider_ref.startswith("sim_evt_")
                        verification_result["details"] = {
                            "proof_source": "simulated_capture_event" if is_sim_evt else "payment_captured_webhook_event",
                            "provider_reference": provider_ref,
                            "payment_event_id": captured_event.id,
                            "payment_id": payment.id,
                            "case_id": case_id,
                            "is_simulated": is_sim_evt,
                        }
                    else:
                        recovered = False
                        provider_ref = None
                        verification_result["details"] = {
                            "proof_source": "verification_mismatch",
                            "message": "Capture event failed payment/amount reconciliation",
                        }
                else:
                    recovered = False
                    provider_ref = None
                    verification_result["details"] = {
                        "proof_source": "provider_inquiry" if verification_mode != "simulation" else "controlled_outcome_simulation",
                        "message": "No confirmed payment.captured event detected",
                    }

            verification_result["recovered"] = recovered

            if recovered:
                payment.status = PaymentStatus.CAPTURED
                recovery_case.status = RecoveryCaseStatus.RECOVERED
                recovery_case.closed_at = datetime.now(timezone.utc)
                recovery_case.recovered_amount = payment.amount

                action.status = RecoveryActionStatus.VERIFIED
                action.verified_at = datetime.now(timezone.utc)
                action.result = json.dumps(verification_result["details"])

                gross_amount = Decimal(str(payment.amount))
                action_cost = self.calculate_accumulated_action_cost(db, case_id)
                net_recovered = gross_amount - action_cost

                # Append-Only Financial Ledger Entry (with DB-level unique constraint + pre-check)
                existing_ledger = db.query(RecoveryLedger).filter(RecoveryLedger.case_id == case_id).first()
                if not existing_ledger:
                    ledger_entry = RecoveryLedger(
                        case_id=case_id,
                        payment_id=payment.id,
                        gross_amount=gross_amount,
                        action_cost=action_cost,
                        net_recovered=net_recovered,
                        recovery_action=act_type_str,
                        provider_reference=provider_ref or f"ref_{payment.id}",
                        recovered_at=datetime.now(timezone.utc),
                        details=json.dumps(verification_result["details"]),
                    )
                    db.add(ledger_entry)
                    try:
                        db.flush()
                    except IntegrityError:
                        db.rollback()
                        ledger_entry = db.query(RecoveryLedger).filter(RecoveryLedger.case_id == case_id).first()
                else:
                    ledger_entry = existing_ledger

                verification_result["ledger"] = {
                    "gross_amount": float(ledger_entry.gross_amount),
                    "action_cost": float(ledger_entry.action_cost),
                    "net_recovered": float(ledger_entry.net_recovered),
                    "provider_reference": ledger_entry.provider_reference,
                }

                timeline_service = get_timeline_service()
                timeline_service.add_event_to_timeline(
                    case_id=case_id,
                    actor="IndependentVerification",
                    action="VERIFY_RECOVERY_SUCCESS",
                    input_data={"action_id": action.id, "mode": verification_mode},
                    decision_data=verification_result,
                    db=db,
                )

                db.add(AuditLog(
                    case_id=case_id,
                    actor="IndependentVerification",
                    action="VERIFY_RECOVERY_SUCCESS",
                    input_json=json.dumps({"action_id": action.id, "mode": verification_mode}),
                    decision_json=json.dumps(verification_result["ledger"]),
                    policy_result="RECOVERED",
                ))

            else:
                # Preserve EXECUTED status; never falsely mark EXECUTED as DENIED or VERIFIED
                action.result = json.dumps(verification_result["details"])

                if act_type_str == "stop":
                    unresolved_action_name = "VERIFY_CUSTOMER_PROTECTED"
                    msg = "Zero harassment guardrail verified. No further action taken."
                elif act_type_str == "wait":
                    unresolved_action_name = "VERIFY_RECOVERY_DEFERRED"
                    msg = "Recovery attempt deferred (WAIT)."
                elif act_type_str == "escalate":
                    unresolved_action_name = "VERIFY_ESCALATION_STATUS"
                    msg = "Verification Status: Pending Human Resolution. Handed off to human ops; no automated recovery recorded."
                else:
                    unresolved_action_name = "VERIFY_RECOVERY_UNRESOLVED"
                    msg = "Action did not achieve verified fund capture."

                timeline_service = get_timeline_service()
                timeline_service.add_event_to_timeline(
                    case_id=case_id,
                    actor="IndependentVerification",
                    action=unresolved_action_name,
                    input_data={"action_id": action.id, "mode": verification_mode},
                    decision_data={"message": msg},
                    db=db,
                )

            if should_close:
                db.commit()
            else:
                db.flush()
            return verification_result

        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Verification error on case #{case_id}: {str(e)}", exc_info=True)
            return {
                "success": False,
                "recovered": False,
                "error": str(e),
                "case_id": case_id,
            }
        finally:
            if should_close:
                db.close()

    def _verify_simulation_outcome(self, payment: Payment, action: RecoveryAction) -> bool:
        """Deterministic simulation outcome matching failure mode and action effectiveness."""
        act_type = action.action_type.value if hasattr(action.action_type, "value") else str(action.action_type)
        act_type_str = str(act_type).lower()
        err_code = str(payment.error_code or "").upper()

        if act_type_str in ["escalate", "stop", "wait"]:
            return False

        # Expired card: direct retry always fails; payment link succeeds
        if err_code in ["CARD_EXPIRED", "FAIL_EXPIRED_CARD"]:
            return act_type_str in ["generate_payment_link", "payment_link"]

        # Bank outage / technical error: payment link succeeds; immediate retry succeeds only if not outage
        if err_code in ["BANK_GATEWAY_TIMEOUT", "05", "BANK_OUTAGE"]:
            return act_type_str in ["generate_payment_link", "payment_link"]

        if act_type_str in ["retry", "generate_payment_link", "payment_link", "send_notification"]:
            return True

        return False


verification_service = IndependentVerificationService()


def get_verification_service() -> IndependentVerificationService:
    return verification_service
