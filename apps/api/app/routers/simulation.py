"""
Simulation API endpoints for batch processing and scenario testing.
Routes synthetic cases through the full AgentLoopService (Diagnosis -> ML -> EV -> Policy -> Executor -> Verification).
"""

import logging
import random
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..services.recovery_case import get_recovery_case_service
from ..services.agent_loop_service import get_agent_loop_service
from ..database import SessionLocal
from ..models.payment import Payment, PaymentStatus, PaymentMethod
from ..models.merchant import Merchant
from ..models.customer import Customer
from ..models.recovery_case import RecoveryCase
from ..models.failure_diagnosis import FailureDiagnosis
from ..models.recovery_prediction import RecoveryPrediction
from ..models.recovery_action import RecoveryAction
from ..models.policy_decision import PolicyDecision
from ..models.audit_log import AuditLog
from ..models.timeline_event import TimelineEvent
from ..models.recovery_ledger import RecoveryLedger
from ..models.communication import Communication
from ..models.payment_event import PaymentEvent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/simulate", tags=["simulation"])


class BatchSimulationRequest(BaseModel):
    total_cases: Optional[int] = None


def clear_synthetic_simulation_cases(db: Session) -> int:
    """
    Remove all synthetic simulation cases (where scenario_key is None)
    and their associated records before running a new batch simulation.
    Canonical benchmark cases (scenario_key IS NOT NULL) are preserved.
    """
    sim_cases = db.query(RecoveryCase.id, RecoveryCase.payment_id).filter(
        RecoveryCase.scenario_key.is_(None)
    ).all()

    if not sim_cases:
        return 0

    sim_case_ids = [c.id for c in sim_cases]
    sim_payment_ids = [c.payment_id for c in sim_cases if c.payment_id is not None]

    db.query(RecoveryLedger).filter(RecoveryLedger.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(TimelineEvent).filter(TimelineEvent.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(PolicyDecision).filter(PolicyDecision.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(RecoveryAction).filter(RecoveryAction.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(RecoveryPrediction).filter(RecoveryPrediction.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(FailureDiagnosis).filter(FailureDiagnosis.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(Communication).filter(Communication.case_id.in_(sim_case_ids)).delete(synchronize_session=False)
    db.query(RecoveryCase).filter(RecoveryCase.id.in_(sim_case_ids)).delete(synchronize_session=False)

    if sim_payment_ids:
        db.query(PaymentEvent).filter(PaymentEvent.payment_id.in_(sim_payment_ids)).delete(synchronize_session=False)
        db.query(Payment).filter(Payment.id.in_(sim_payment_ids)).delete(synchronize_session=False)

    db.commit()
    logger.info(f"Cleared {len(sim_case_ids)} previous synthetic simulation cases")
    return len(sim_case_ids)


def generate_synthetic_payment(
    db: Session,
    merchant_id: int,
    customer_id: int,
    failure_bias: Optional[str] = None,
    min_amount: Optional[float] = None,
) -> Dict[str, Any]:
    """Generate a synthetic failed payment for simulation."""
    failure_scenarios = [
        {"category": "insufficient_funds", "weight": 0.25},
        {"category": "expired_card", "weight": 0.20},
        {"category": "authentication_failed", "weight": 0.15},
        {"category": "technical_error", "weight": 0.15},
        {"category": "bank_declined", "weight": 0.15},
        {"category": "transaction_not_allowed", "weight": 0.10},
    ]

    if failure_bias:
        selected_failure = failure_bias
    else:
        rand_val = random.random()
        cumulative_weight = 0.0
        selected_failure = "insufficient_funds"
        for scenario in failure_scenarios:
            cumulative_weight += scenario["weight"]
            if rand_val <= cumulative_weight:
                selected_failure = scenario["category"]
                break

    if min_amount is not None:
        amount = round(random.uniform(min_amount, min_amount + 20000), 2)
    elif selected_failure == "insufficient_funds":
        amount = round(random.uniform(500, 5000), 2)
    elif selected_failure == "expired_card":
        amount = round(random.uniform(1000, 10000), 2)
    elif selected_failure == "authentication_failed":
        amount = round(random.uniform(500, 15000), 2)
    elif selected_failure == "technical_error":
        amount = round(random.uniform(1000, 8000), 2)
    elif selected_failure == "bank_declined":
        amount = round(random.uniform(2000, 20000), 2)
    else:
        amount = round(random.uniform(1000, 15000), 2)

    method = random.choice([PaymentMethod.CARD, PaymentMethod.UPI, PaymentMethod.NETBANKING, PaymentMethod.WALLET])
    banks = {
        PaymentMethod.CARD: ["HDFC", "ICICI", "SBI", "Axis", "Kotak"],
        PaymentMethod.UPI: ["PhonePe", "Google Pay", "Paytm", "Amazon Pay"],
        PaymentMethod.NETBANKING: ["HDFC NetBanking", "ICICI NetBanking", "SBI NetBanking"],
        PaymentMethod.WALLET: ["Paytm Wallet", "PhonePe Wallet", "Amazon Pay Balance"],
    }
    bank = random.choice(banks.get(method, ["HDFC"]))
    err_code = "CARD_EXPIRED" if selected_failure == "expired_card" else f"FAIL_{selected_failure.upper()}"

    payment = Payment(
        merchant_id=merchant_id,
        customer_id=customer_id,
        amount=amount,
        currency="INR",
        status=PaymentStatus.FAILED,
        method=method,
        bank=bank,
        error_code=err_code,
        error_description=f"Payment failed due to {selected_failure.replace('_', ' ')}",
        attempt_count=1,
    )
    db.add(payment)
    db.flush()

    return {
        "payment": payment,
        "failure_category": selected_failure,
        "amount": amount,
        "method": method.value,
        "bank": bank,
    }


def get_or_create_simulation_merchant(db: Session) -> Merchant:
    """Get or create a test merchant for simulation."""
    merchant = db.query(Merchant).filter(Merchant.merchant_reference == "SIM_MERCH_001").first()
    if not merchant:
        merchant = db.query(Merchant).first()
    if not merchant:
        merchant = Merchant(
            merchant_reference="SIM_MERCH_001",
            name="Simulation Merchant",
            email="merchant@simulation.com",
            phone="+919876543210",
            website="https://simulationmerchant.com",
            webhook_secret="demo_webhook_secret",
            max_retries=3,
            contact_start_hour=8,
            contact_end_hour=21,
            max_automated_amount=10000.00,
            human_escalation_threshold=10000.00,
            message_cooldown_hours=2,
            case_expiry_hours=48,
            timezone="Asia/Kolkata",
            is_active=True,
            is_test_mode=True,
        )
        db.add(merchant)
        db.commit()
        db.refresh(merchant)
    return merchant


def get_or_create_simulation_customers(db: Session, merchant_id: int, count: int = 5) -> List[Customer]:
    """Get or create a pool of synthetic customers for simulation."""
    customers = db.query(Customer).filter(Customer.merchant_id == merchant_id).limit(count).all()
    if len(customers) < count:
        profiles = [
            {"ref": "SIM_CUST_001", "name": "Simulation Customer 1", "email": "cust1@simulation.com", "phone": "+919876543211", "opted_out": False, "risk": 0.30, "tenure": 365},
            {"ref": "SIM_CUST_002", "name": "Opted Out Customer", "email": "cust2@simulation.com", "phone": "+919876543212", "opted_out": True, "risk": 0.50, "tenure": 180},
            {"ref": "SIM_CUST_003", "name": "High Risk Customer", "email": "cust3@simulation.com", "phone": "+919876543213", "opted_out": False, "risk": 0.85, "tenure": 30},
            {"ref": "SIM_CUST_004", "name": "VIP Customer", "email": "cust4@simulation.com", "phone": "+919876543214", "opted_out": False, "risk": 0.10, "tenure": 720},
            {"ref": "SIM_CUST_005", "name": "New Customer", "email": "cust5@simulation.com", "phone": "+919876543215", "opted_out": False, "risk": 0.40, "tenure": 10},
        ]
        existing_refs = {c.customer_reference for c in customers}
        for p in profiles:
            if len(customers) >= count:
                break
            if p["ref"] not in existing_refs:
                cust = Customer(
                    customer_reference=p["ref"],
                    merchant_id=merchant_id,
                    name=p["name"],
                    email=p["email"],
                    phone=p["phone"],
                    opted_out=p["opted_out"],
                    preferred_contact_method="email",
                    language="en",
                    risk_score=p["risk"],
                    tenure_days=p["tenure"],
                    previous_successful_payments=10,
                    previous_failed_payments=2,
                    previous_recoveries=1,
                )
                db.add(cust)
                db.commit()
                db.refresh(cust)
                customers.append(cust)
    return customers


async def _run_batch_impl(
    total_cases: int = 100,
    failure_bias: Optional[str] = None,
    min_amount: Optional[float] = None,
    force_opt_out: bool = False,
) -> Dict[str, Any]:
    logger.info(f"Starting batch simulation for {total_cases} cases")
    db = SessionLocal()
    try:
        clear_synthetic_simulation_cases(db)
        merchant = get_or_create_simulation_merchant(db)
        customers = get_or_create_simulation_customers(db, merchant.id, count=5)
        if force_opt_out:
            opt_customers = [c for c in customers if c.opted_out]
            customer_ids = [c.id for c in (opt_customers or customers)]
        else:
            customer_ids = [c.id for c in customers]

        recovery_case_service = get_recovery_case_service()
        agent_loop_service = get_agent_loop_service()

        results = {
            "total_injected": 0,
            "diagnosed": 0,
            "actions_chosen": 0,
            "executed": 0,
            "verified": 0,
            "amount_recovered": 0.0,
            "recovered_cases": 0,
            "failed_cases": 0,
            "policy_denied_actions": 0,
        }
        logs: List[str] = []

        def add_log(message: str):
            ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
            logs.append(f"[{ts}] {message}")
            if len(logs) > 100:
                logs.pop(0)

        eval_dt = datetime(2026, 9, 7, 10, 30, 0, tzinfo=timezone.utc)
        add_log(f"Starting batch simulation for {total_cases} synthetic failed payments")

        for i in range(total_cases):
            try:
                cust_id = customer_ids[i % len(customer_ids)]
                payment_data = generate_synthetic_payment(
                    db, merchant.id, cust_id, failure_bias=failure_bias, min_amount=min_amount
                )
                payment = payment_data["payment"]
                results["total_injected"] += 1

                recovery_case = recovery_case_service.create_recovery_case_from_payment(payment.id, db=db)
                db.commit()

                loop_res = agent_loop_service.run_agent_loop(
                    case_id=recovery_case.id,
                    execution_mode="simulation",
                    eval_time=eval_dt,
                    db=db,
                )

                if loop_res.get("success"):
                    results["diagnosed"] += 1
                    results["actions_chosen"] += 1
                    actions_taken = loop_res.get("actions_taken", [])
                    if any(a.get("success") for a in actions_taken):
                        results["executed"] += 1
                    if loop_res.get("recovered"):
                        results["verified"] += 1
                        results["recovered_cases"] += 1
                        results["amount_recovered"] += float(payment.amount)
                        add_log(f"Case {recovery_case.id} recovered ₹{payment.amount} ({loop_res.get('final_status')})")
                    else:
                        add_log(f"Case {recovery_case.id} finished with status {loop_res.get('final_status')}")
                else:
                    results["failed_cases"] += 1
                    add_log(f"Case {recovery_case.id} failed: {loop_res.get('error')}")

                db.commit()
            except Exception as e:
                db.rollback()
                results["failed_cases"] += 1
                add_log(f"Error processing case {i}: {str(e)}")
                logger.error(f"Error in batch simulation case {i}: {str(e)}", exc_info=True)

        recovery_rate = (results["recovered_cases"] / results["total_injected"] * 100) if results["total_injected"] > 0 else 0.0
        return {
            "success": True,
            "is_synthetic": True,
            "results": results,
            "logs": logs,
            "summary": {
                "total_cases": results["total_injected"],
                "recovered_cases": results["recovered_cases"],
                "recovery_rate_percent": round(recovery_rate, 2),
                "total_amount_recovered": round(results["amount_recovered"], 2),
                "average_recovery_per_case": round(results["amount_recovered"] / results["recovered_cases"], 2) if results["recovered_cases"] > 0 else 0.0,
            },
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error in batch simulation: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Batch simulation failed: {str(e)}")
    finally:
        db.close()


@router.post("/batch")
async def run_batch_simulation(
    total_cases: int = 100,
    body: Optional[BatchSimulationRequest] = Body(default=None),
) -> Dict[str, Any]:
    """Run a batch simulation of failed payments through the complete recovery pipeline."""
    n = body.total_cases if (isinstance(body, BatchSimulationRequest) and body.total_cases is not None) else total_cases
    return await _run_batch_impl(total_cases=n)


@router.post("/scenario/{scenario_name}")
async def run_scenario_simulation(
    scenario_name: str,
    case_count: int = 10,
) -> Dict[str, Any]:
    """Run a specific scenario simulation (insufficient_funds, bank_outage, opt_out, high_value, multi_step)."""
    scenario_configs = {
        "insufficient_funds": {"failure_bias": "insufficient_funds", "min_amount": None, "force_opt_out": False},
        "bank_outage": {"failure_bias": "technical_error", "min_amount": None, "force_opt_out": False},
        "opt_out": {"failure_bias": "insufficient_funds", "min_amount": None, "force_opt_out": True},
        "high_value": {"failure_bias": None, "min_amount": 15000.0, "force_opt_out": False},
        "multi_step": {"failure_bias": "expired_card", "min_amount": None, "force_opt_out": False},
    }

    if scenario_name not in scenario_configs:
        raise HTTPException(status_code=400, detail=f"Unknown scenario: {scenario_name}")

    cfg = scenario_configs[scenario_name]
    result = await _run_batch_impl(
        total_cases=case_count,
        failure_bias=cfg["failure_bias"],
        min_amount=cfg["min_amount"],
        force_opt_out=cfg["force_opt_out"],
    )
    result["scenario"] = scenario_name
    result["scenario_config"] = cfg
    return result
