"""
Payment event service for idempotent processing of Razorpay and simulated payment events.
Enforces one-way state machine transitions and DB-level event deduplication.
"""

import json
import logging
from decimal import Decimal
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..database import SessionLocal
from ..models.payment_event import PaymentEvent
from ..models.payment import Payment, PaymentStatus
from ..models.recovery_case import RecoveryCase
from ..models.audit_log import AuditLog
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)


class PaymentEventService:
    def _resolve_payment(self, db: Session, event_payload: Dict[str, Any]) -> Optional[Payment]:
        """Locate payment strictly by provider razorpay_payment_id or explicit internal notes.payment_id."""
        payment_entity = event_payload.get("payment", {})
        if isinstance(payment_entity, dict) and "entity" in payment_entity:
            payment_entity = payment_entity["entity"]

        razorpay_payment_id = payment_entity.get("id")
        if razorpay_payment_id:
            payment = db.query(Payment).filter(
                Payment.razorpay_payment_id == razorpay_payment_id
            ).first()
            if payment:
                return payment

        notes = payment_entity.get("notes") or {}
        internal_pid = notes.get("internal_payment_id") or payment_entity.get("internal_payment_id")
        if internal_pid is not None:
            try:
                return db.query(Payment).filter(Payment.id == int(internal_pid)).first()
            except (TypeError, ValueError):
                return None

        return None

    def process_webhook_event(
        self,
        event_type: str,
        event_payload: Dict[str, Any],
        razorpay_event_id: str,
        raw_payload_str: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Idempotently persist and process a payment event.
        Guarantees:
          - Duplicate razorpay_event_id is acknowledged without re-mutating state.
          - A CAPTURED payment NEVER regresses to FAILED or ATTEMPTED.
        """
        logger.info(f"Processing payment event: {event_type} (ID: {razorpay_event_id})")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True

        try:
            existing_event = db.query(PaymentEvent).filter(
                PaymentEvent.razorpay_event_id == razorpay_event_id
            ).first()
            if existing_event:
                logger.info(f"Duplicate event {razorpay_event_id} acknowledged without side effects")
                return {
                    "success": True,
                    "status": "duplicate_ignored",
                    "event_id": razorpay_event_id,
                    "event_type": event_type,
                    "processed": False,
                    "reason": "Already processed",
                    "payment_id": existing_event.payment_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }

            payment = self._resolve_payment(db, event_payload)
            raw_text = raw_payload_str if raw_payload_str is not None else json.dumps(event_payload)

            payment_event = PaymentEvent(
                payment_id=payment.id if payment else None,
                razorpay_event_id=razorpay_event_id,
                event_type=event_type,
                raw_payload=raw_text,
                processed=False,
                received_at=datetime.now(timezone.utc),
            )
            db.add(payment_event)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                return {
                    "success": True,
                    "status": "duplicate_ignored",
                    "event_id": razorpay_event_id,
                    "event_type": event_type,
                    "processed": False,
                    "reason": "Duplicate event id",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }

            result: Dict[str, Any] = {
                "success": False,
                "status": "processed",
                "event_id": razorpay_event_id,
                "event_type": event_type,
                "processed": True,
                "actions_taken": [],
            }

            if not payment:
                payment_event.processed = False
                payment_event.processing_result = json.dumps({"error": "payment_not_found"})
                if should_close:
                    db.commit()
                else:
                    db.flush()
                return {
                    "success": False,
                    "status": "payment_not_found",
                    "event_id": razorpay_event_id,
                    "event_type": event_type,
                    "processed": False,
                    "error": "Matching payment record not found",
                }

            if event_type == "payment.captured":
                result = self._handle_payment_captured(event_payload, payment, db, result)
            elif event_type == "payment.failed":
                result = self._handle_payment_failed(event_payload, payment, db, result)
            elif event_type == "payment.authorized":
                result = self._handle_payment_authorized(payment, result)
            else:
                result["actions_taken"].append({
                    "action": "record_event",
                    "details": f"Recorded unhandled event type: {event_type}",
                })
                result["success"] = True

            payment_event.processed = True
            payment_event.processed_at = datetime.now(timezone.utc)
            payment_event.processing_result = json.dumps(result)

            if "case_id" in result:
                timeline_service = get_timeline_service()
                timeline_service.add_event_to_timeline(
                    case_id=result["case_id"],
                    actor="payment_event_service",
                    action=f"process_event_{event_type}",
                    input_data={"event_type": event_type, "razorpay_event_id": razorpay_event_id},
                    decision_data=result,
                    db=db,
                )
                db.add(AuditLog(
                    case_id=result["case_id"],
                    actor="payment_event_service",
                    action=f"process_event_{event_type}",
                    input_json=json.dumps({"event_type": event_type, "razorpay_event_id": razorpay_event_id}),
                    decision_json=json.dumps(result),
                    policy_result=result.get("status", "processed"),
                ))

            if should_close:
                db.commit()
            else:
                db.flush()

            return result

        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Error processing payment event {razorpay_event_id}: {str(e)}", exc_info=True)
            return {
                "success": False,
                "status": "error",
                "event_id": razorpay_event_id,
                "event_type": event_type,
                "processed": False,
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            if should_close:
                db.close()

    def _extract_entity(self, event_payload: Dict[str, Any]) -> Dict[str, Any]:
        payment_data = event_payload.get("payment", {})
        if isinstance(payment_data, dict) and "entity" in payment_data:
            return payment_data["entity"]
        return payment_data if isinstance(payment_data, dict) else {}

    def _handle_payment_captured(
        self,
        event_payload: Dict[str, Any],
        payment: Payment,
        db: Session,
        result: Dict[str, Any],
    ) -> Dict[str, Any]:
        payment_data = self._extract_entity(event_payload)
        raw_amount = payment_data.get("amount")
        currency = (payment_data.get("currency") or payment.currency or "INR").upper()

        if raw_amount is not None:
            event_amount = Decimal(str(raw_amount)) / Decimal("100") if currency == "INR" else Decimal(str(raw_amount))
            if abs(event_amount - Decimal(str(payment.amount))) > Decimal("0.01"):
                result["success"] = False
                result["status"] = "amount_mismatch"
                result["error"] = f"Captured amount {event_amount} does not match payment amount {payment.amount}"
                return result

        old_status = payment.status
        payment.status = PaymentStatus.CAPTURED
        payment.updated_at = datetime.now(timezone.utc)

        recovery_case = db.query(RecoveryCase).filter(RecoveryCase.payment_id == payment.id).first()
        if recovery_case:
            result["case_id"] = recovery_case.id

        result["actions_taken"].append({
            "action": "update_payment",
            "details": f"Updated payment {payment.id} status from {old_status} to CAPTURED",
        })
        result["success"] = True
        result["payment_id"] = payment.id
        result["payment_status"] = PaymentStatus.CAPTURED.value
        result["amount"] = float(payment.amount)
        result["currency"] = payment.currency
        return result

    def _handle_payment_failed(
        self,
        event_payload: Dict[str, Any],
        payment: Payment,
        db: Session,
        result: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Out-of-order protection: CAPTURED payment must NEVER regress to FAILED
        if payment.status == PaymentStatus.CAPTURED:
            logger.warning(f"Ignored out-of-order payment.failed for already-captured payment #{payment.id}")
            result["success"] = True
            result["status"] = "ignored_out_of_order"
            result["payment_id"] = payment.id
            result["payment_status"] = PaymentStatus.CAPTURED.value
            result["actions_taken"].append({
                "action": "ignored_out_of_order",
                "details": "Payment is already CAPTURED; state regression blocked",
            })
            return result

        payment_data = self._extract_entity(event_payload)
        old_status = payment.status
        payment.status = PaymentStatus.FAILED
        if payment_data.get("error_code"):
            payment.error_code = payment_data.get("error_code")
        if payment_data.get("error_description"):
            payment.error_description = payment_data.get("error_description")
        payment.updated_at = datetime.now(timezone.utc)

        recovery_case = db.query(RecoveryCase).filter(RecoveryCase.payment_id == payment.id).first()
        if recovery_case:
            result["case_id"] = recovery_case.id

        result["actions_taken"].append({
            "action": "update_payment",
            "details": f"Updated payment {payment.id} status from {old_status} to FAILED",
        })
        result["success"] = True
        result["payment_id"] = payment.id
        result["payment_status"] = PaymentStatus.FAILED.value
        return result

    def _handle_payment_authorized(self, payment: Payment, result: Dict[str, Any]) -> Dict[str, Any]:
        if payment.status == PaymentStatus.CAPTURED:
            result["success"] = True
            result["status"] = "ignored_out_of_order"
            result["payment_id"] = payment.id
            result["payment_status"] = PaymentStatus.CAPTURED.value
            return result

        old_status = payment.status
        payment.status = PaymentStatus.ATTEMPTED
        payment.updated_at = datetime.now(timezone.utc)
        result["actions_taken"].append({
            "action": "update_payment",
            "details": f"Updated payment {payment.id} status from {old_status} to ATTEMPTED",
        })
        result["success"] = True
        result["payment_id"] = payment.id
        result["payment_status"] = PaymentStatus.ATTEMPTED.value
        return result


# Singleton instance
payment_event_service = PaymentEventService()


def get_payment_event_service() -> PaymentEventService:
    return payment_event_service
