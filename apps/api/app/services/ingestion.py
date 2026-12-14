"""
Ingestion service for Razorpay webhooks:
- Raw-body HMAC-SHA256 signature validation
- Event deduplication & raw payload persistence
- State-machine safe event processing
- Independent verification & ledger reconciliation on payment.captured
"""

import os
import hmac
import hashlib
import json
import logging
from typing import Optional, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models.payment import Payment
from ..models.recovery_case import RecoveryCase
from .payment_event import get_payment_event_service
from .recovery_case import get_recovery_case_service

logger = logging.getLogger(__name__)


def verify_razorpay_signature(raw_body: bytes, signature: Optional[str], secret: str) -> bool:
    """Validate HMAC SHA-256 signature against raw unparsed HTTP body."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


class IngestionService:
    def handle_razorpay_webhook(
        self,
        raw_body: bytes,
        x_razorpay_signature: Optional[str],
        x_razorpay_event_id: Optional[str],
        db: Session,
    ) -> Dict[str, Any]:
        if not raw_body:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty webhook payload")

        webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
        if not webhook_secret and os.getenv("ENVIRONMENT", "").lower() in ("test", "testing"):
            webhook_secret = "demo_webhook_secret"
        if not webhook_secret:
            logger.error("RAZORPAY_WEBHOOK_SECRET is not set in environment.")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Webhook configuration error")

        if not x_razorpay_signature:
            logger.warning("Rejected webhook due to missing HMAC signature")
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing signature")

        if not verify_razorpay_signature(raw_body, x_razorpay_signature, webhook_secret):
            logger.warning("Rejected webhook due to invalid HMAC signature")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")

        raw_str = raw_body.decode("utf-8")
        try:
            payload = json.loads(raw_str)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed JSON")

        event_type = payload.get("event")
        if not event_type:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing event type")

        event_id = (
            x_razorpay_event_id
            or payload.get("event_id")
            or payload.get("id")
            or f"evt_{hashlib.sha256(raw_body).hexdigest()[:16]}"
        )

        event_payload = payload.get("payload", {})
        pe_service = get_payment_event_service()
        proc_res = pe_service.process_webhook_event(
            event_type=event_type,
            event_payload=event_payload,
            razorpay_event_id=event_id,
            raw_payload_str=raw_str,
            db=db,
        )

        if proc_res.get("status") == "duplicate_ignored":
            db.commit()
            return {
                "status": "duplicate_ignored",
                "message": "Event has already been processed",
                "event_id": event_id,
            }

        if proc_res.get("status") == "payment_not_found":
            db.commit()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")

        if proc_res.get("status") == "amount_mismatch":
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=proc_res.get("error", "Amount mismatch"))

        if proc_res.get("status") == "ignored_out_of_order":
            db.commit()
            return {
                "status": "ignored_out_of_order",
                "message": "Payment is already captured; ignoring stale failed event",
                "payment_id": proc_res.get("payment_id"),
                "event_id": event_id,
            }

        payment_id = proc_res.get("payment_id")

        # On payment.captured, trigger independent verification & ledger reconciliation if a recovery case exists
        if event_type == "payment.captured" and payment_id is not None:
            case = db.query(RecoveryCase).filter(RecoveryCase.payment_id == payment_id).first()
            if case:
                from .verification import get_verification_service
                get_verification_service().verify_recovery(
                    case_id=case.id,
                    verification_mode="razorpay_test",
                    db=db,
                )

        # On payment.failed, ensure recovery case exists
        if event_type == "payment.failed" and payment_id is not None:
            case = db.query(RecoveryCase).filter(RecoveryCase.payment_id == payment_id).first()
            if not case:
                get_recovery_case_service().create_recovery_case_from_payment(payment_id, db=db)

        db.commit()
        return {
            "status": "processed",
            "event_id": event_id,
            "event_type": event_type,
            "payment_id": payment_id,
            "payment_status": proc_res.get("payment_status"),
        }


# Singleton instance
ingestion_service = IngestionService()


def get_ingestion_service() -> IngestionService:
    return ingestion_service
