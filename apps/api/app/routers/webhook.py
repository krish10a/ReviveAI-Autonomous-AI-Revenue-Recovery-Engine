"""
Razorpay webhook router for ReviveAI.
Delegates signature verification, deduplication, raw persistence, and state-machine safe processing to IngestionService.
"""

from typing import Optional
from fastapi import APIRouter, Request, Header, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..services.ingestion import get_ingestion_service, verify_razorpay_signature  # noqa: F401

router = APIRouter(prefix="/webhook", tags=["webhook"])


@router.post("/razorpay")
async def handle_razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(None),
    x_razorpay_event_id: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    return get_ingestion_service().handle_razorpay_webhook(
        raw_body=raw_body,
        x_razorpay_signature=x_razorpay_signature,
        x_razorpay_event_id=x_razorpay_event_id,
        db=db,
    )


@router.get("/razorpay/health")
async def webhook_health():
    return {"status": "healthy", "service": "razorpay_webhook"}
