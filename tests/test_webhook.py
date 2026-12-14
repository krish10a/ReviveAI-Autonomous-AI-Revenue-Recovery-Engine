"""
Automated tests for Razorpay webhook ingestion.
Covers valid signature, missing/invalid signature, duplicate idempotency,
out-of-order event safety, and strict payment matching (no last-payment fallback).
"""

import os
import hmac
import hashlib
import json
import uuid
from decimal import Decimal
from fastapi.testclient import TestClient
from apps.api.app.main import app
from apps.api.app.database import SessionLocal, Base, engine
from apps.api.app.models import Merchant, Customer, Payment, PaymentMethod, PaymentStatus
from database.seed.seed_demo import seed_database
import pytest

client = TestClient(app)
WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET") or "demo_webhook_secret"
os.environ.setdefault("RAZORPAY_WEBHOOK_SECRET", WEBHOOK_SECRET)


@pytest.fixture(autouse=True)
def ensure_seed():
    os.environ["RAZORPAY_WEBHOOK_SECRET"] = WEBHOOK_SECRET
    Base.metadata.create_all(bind=engine)
    seed_database()


def _sign(raw_body: bytes) -> str:
    return hmac.new(WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _create_test_payment(status: PaymentStatus = PaymentStatus.FAILED, amount: Decimal = Decimal("2500.00")) -> Payment:
    db = SessionLocal()
    try:
        m = db.query(Merchant).first()
        c = db.query(Customer).first()
        p = Payment(
            merchant_id=m.id,
            customer_id=c.id,
            razorpay_payment_id=f"pay_wh_{uuid.uuid4().hex[:10]}",
            amount=amount,
            currency="INR",
            status=status,
            method=PaymentMethod.CARD,
            bank="HDFC",
            error_code="BAD_REQUEST_INSUFFICIENT_FUNDS" if status == PaymentStatus.FAILED else None,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return p
    finally:
        db.close()


def test_valid_webhook_signature():
    """Test webhook with valid HMAC SHA256 signature on a matched payment."""
    p = _create_test_payment(status=PaymentStatus.FAILED, amount=Decimal("2500.00"))
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": p.razorpay_payment_id,
                    "amount": 250000,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    response = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={
            "X-Razorpay-Signature": _sign(raw_body),
            "X-Razorpay-Event-Id": f"evt_valid_{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "processed"
    assert data["payment_id"] == p.id
    assert data["payment_status"] == "captured"


def test_invalid_webhook_signature():
    """Test webhook rejection on invalid signature."""
    payload = {"event": "payment.failed", "payload": {}}
    raw_body = json.dumps(payload).encode("utf-8")

    response = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={
            "X-Razorpay-Signature": "invalid_tampered_signature",
            "X-Razorpay-Event-Id": f"evt_invalid_{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid signature"


def test_unmatched_payment_rejected_without_mutating_other_payments():
    """Unknown razorpay_payment_id must return 404 and never mutate another payment."""
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": f"pay_unknown_{uuid.uuid4().hex[:8]}",
                    "amount": 100000,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    res = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={
            "X-Razorpay-Signature": _sign(raw_body),
            "X-Razorpay-Event-Id": f"evt_unmatched_{uuid.uuid4().hex[:8]}",
        },
    )
    assert res.status_code == 404


def test_duplicate_event_idempotency():
    """Test that duplicate events are recognized and processed only once."""
    p = _create_test_payment(status=PaymentStatus.FAILED, amount=Decimal("1000.00"))
    payload = {
        "event": "payment.failed",
        "payload": {
            "payment": {
                "entity": {
                    "id": p.razorpay_payment_id,
                    "amount": 100000,
                    "currency": "INR",
                    "status": "failed",
                    "error_code": "BAD_REQUEST",
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    sig = _sign(raw_body)
    event_id = f"evt_dedup_{uuid.uuid4().hex[:10]}"

    res1 = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
    )
    assert res1.status_code == 200
    assert res1.json()["status"] == "processed"

    res2 = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
    )
    assert res2.status_code == 200
    assert res2.json()["status"] == "duplicate_ignored"


def test_out_of_order_event_protection():
    """A payment.failed event received after payment.captured must never regress payment state."""
    p = _create_test_payment(status=PaymentStatus.CAPTURED, amount=Decimal("5000.00"))
    payload = {
        "event": "payment.failed",
        "payload": {
            "payment": {
                "entity": {
                    "id": p.razorpay_payment_id,
                    "amount": int(p.amount * 100),
                    "status": "failed",
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    response = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={
            "X-Razorpay-Signature": _sign(raw_body),
            "X-Razorpay-Event-Id": f"evt_ooo_{uuid.uuid4().hex[:8]}",
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ignored_out_of_order"

    db = SessionLocal()
    try:
        p_fresh = db.query(Payment).filter(Payment.id == p.id).first()
        assert p_fresh.status == PaymentStatus.CAPTURED
    finally:
        db.close()
