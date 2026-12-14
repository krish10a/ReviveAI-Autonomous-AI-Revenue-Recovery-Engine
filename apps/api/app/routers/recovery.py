"""
Recovery case API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional
from .. import schemas
from ..services.recovery_case import get_recovery_case_service
from ..services.agent_loop_service import get_agent_loop_service
from ..database import get_db

router = APIRouter(prefix="/recovery", tags=["recovery"])


@router.post("/case", response_model=schemas.RecoveryCaseResponse)
def create_recovery_case_from_payment(
    payment_id: int,
    db: Session = Depends(get_db)
):
    """
    Create a recovery case from a failed payment.
    """
    recovery_case_service = get_recovery_case_service()
    try:
        recovery_case = recovery_case_service.create_recovery_case_from_payment(payment_id)
        return recovery_case
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/case/{case_id}", response_model=schemas.RecoveryCaseResponse)
def get_recovery_case(
    case_id: int,
    db: Session = Depends(get_db)
):
    """
    Get a recovery case by ID.
    """
    recovery_case_service = get_recovery_case_service()
    recovery_case = recovery_case_service.get_recovery_case(case_id)
    if not recovery_case:
        raise HTTPException(status_code=404, detail="Recovery case not found")
    return recovery_case


@router.post("/case/{case_id}/run-agent-loop")
def run_agent_loop(
    case_id: int,
    background_tasks: BackgroundTasks,
    execution_mode: str = "simulation",
    db: Session = Depends(get_db)
):
    """
    Run the bounded agent loop for a recovery case.
    """
    # Verify the case exists
    recovery_case_service = get_recovery_case_service()
    recovery_case = recovery_case_service.get_recovery_case(case_id)
    if not recovery_case:
        raise HTTPException(status_code=404, detail="Recovery case not found")

    # Add the agent loop execution to background tasks
    agent_loop_service = get_agent_loop_service()
    background_tasks.add_task(
        agent_loop_service.run_agent_loop,
        case_id=case_id,
        execution_mode=execution_mode
    )

    return {"message": f"Agent loop started for case {case_id}"}


@router.get("/case/{case_id}/timeline")
def get_case_timeline(
    case_id: int,
    db: Session = Depends(get_db)
):
    """
    Get timeline events for a recovery case.
    """
    from ..services.timeline import get_timeline_service
    timeline_service = get_timeline_service()
    events = timeline_service.get_timeline_for_case(case_id)
    return events


@router.get("/cases/search")
def search_recovery_cases_endpoint(
    page: int = 1,
    limit: int = 12,
    search: Optional[str] = None,
    status: Optional[str] = None,
    failure_reason: Optional[str] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    db: Session = Depends(get_db),
):
    """Paginated, filtered, and enriched recovery case listing."""
    from ..services.case_queries import search_recovery_cases
    return search_recovery_cases(
        db=db,
        page=page,
        limit=limit,
        search=search,
        status=status,
        failure_reason=failure_reason,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )


@router.get("/case/{case_id}/detail")
def get_recovery_case_detail_endpoint(case_id: int, db: Session = Depends(get_db)):
    """Complete live case detail: payment, customer, diagnosis, ML predictions, policy, execution, verification & timeline."""
    from ..services.case_queries import get_recovery_case_detail
    detail = get_recovery_case_detail(db=db, case_id=case_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Case #{case_id} not found")
    return detail


@router.post("/case/{case_id}/evaluate")
def evaluate_case_endpoint(case_id: int, db: Session = Depends(get_db)):
    """Synchronously run Diagnosis -> ML Prediction -> Policy Evaluation on a recovery case."""
    from ..services.case_queries import evaluate_case_sync
    try:
        return evaluate_case_sync(db=db, case_id=case_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/case/{case_id}/execute")
def execute_case_endpoint(case_id: int, db: Session = Depends(get_db)):
    """Verify policy approval and execute + independently verify the bounded action."""
    from ..services.case_queries import execute_case_sync
    try:
        return execute_case_sync(db=db, case_id=case_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/case/{case_id}/escalate")
def escalate_case_endpoint(case_id: int, db: Session = Depends(get_db)):
    """Escalate recovery case to human operations with full audit logging."""
    from ..services.case_queries import transition_case_ops
    try:
        return transition_case_ops(db=db, case_id=case_id, target_action="escalate")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/case/{case_id}/stop")
def stop_case_endpoint(case_id: int, db: Session = Depends(get_db)):
    """Terminate recovery case with full audit logging."""
    from ..services.case_queries import transition_case_ops
    try:
        return transition_case_ops(db=db, case_id=case_id, target_action="stop")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/cases", response_model=List[schemas.RecoveryCaseResponse])
def list_recovery_cases(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    List recovery cases with pagination.
    """
    from ..models.recovery_case import RecoveryCase
    cases = db.query(RecoveryCase).offset(skip).limit(limit).all()
    return cases


from pydantic import BaseModel


class PolicyLabSimulateRequest(BaseModel):
    case_id: Optional[int] = None
    payment_amount: Optional[float] = 2499.00
    amount_ceiling: Optional[float] = 10000.00
    max_retries: Optional[int] = 3
    retry_count: Optional[int] = 1
    customer_opted_out: Optional[bool] = False
    simulate_bank_outage: Optional[bool] = False
    contact_hour_ist: Optional[int] = 14
    last_contact_hours_ago: Optional[float] = 4.0
    already_captured: Optional[bool] = False
    case_age_hours: Optional[float] = 2.0
    proposed_action: Optional[str] = "retry"


@router.post("/policy-lab/simulate")
def policy_lab_simulate(
    req: PolicyLabSimulateRequest,
    db: Session = Depends(get_db)
):
    """
    Interactive Policy Lab simulation endpoint.
    Evaluates all 8 canonical guardrails via PolicyEngineService without financial execution or DB mutation.
    Supports both existing case_id mode and standalone parameter mode.
    """
    from ..models.recovery_case import RecoveryCase
    from ..models.customer import Customer
    from ..services.policy import get_policy_engine_service

    action_type = (req.proposed_action or "retry").lower()
    policy_service = get_policy_engine_service()

    if req.case_id is not None:
        case = db.query(RecoveryCase).filter(RecoveryCase.id == req.case_id).first()
        if not case:
            raise HTTPException(status_code=404, detail=f"Case #{req.case_id} not found")
        customer = db.query(Customer).filter(Customer.id == case.customer_id).first()

        sim_res = policy_service.simulate_policy(
            case_id=case.id,
            proposed_action=action_type,
            amount_ceiling=req.amount_ceiling,
            max_retries=req.max_retries,
            customer_opted_out=req.customer_opted_out,
            simulate_bank_outage=req.simulate_bank_outage,
            db=db,
        )
        amt = float(case.amount)
        cust_name = customer.name if customer else "Unknown"
        case_ref = f"Failed Payment #{case.payment_id or case.id} (₹{amt:,.2f})"
        opted_out_val = req.customer_opted_out if req.customer_opted_out is not None else (customer.opted_out if customer else False)
        case_id_out = case.id
        scenario_key_out = case.scenario_key
    else:
        amt = float(req.payment_amount if req.payment_amount is not None else 2499.00)
        opted_out_val = bool(req.customer_opted_out)
        sim_res = policy_service.simulate_standalone_policy(
            payment_amount=amt,
            amount_ceiling=float(req.amount_ceiling if req.amount_ceiling is not None else 10000.00),
            simulate_bank_outage=bool(req.simulate_bank_outage),
            contact_hour_ist=int(req.contact_hour_ist if req.contact_hour_ist is not None else 14),
            retry_count=int(req.retry_count if req.retry_count is not None else 1),
            max_retries=int(req.max_retries if req.max_retries is not None else 3),
            last_contact_hours_ago=req.last_contact_hours_ago,
            customer_opted_out=opted_out_val,
            already_captured=bool(req.already_captured),
            case_age_hours=float(req.case_age_hours if req.case_age_hours is not None else 2.0),
            proposed_action=action_type,
        )
        cust_name = "Sandbox Synthetic Case"
        case_ref = f"Sandbox Payment (₹{amt:,.2f})"
        case_id_out = None
        scenario_key_out = "sandbox"

    allowed = sim_res["allowed"]
    violations = sim_res["rule_violations"]
    fallback = sim_res["fallback_recommended_action"]
    final_action = action_type if allowed else fallback

    return {
        "case_id": case_id_out,
        "scenario_key": scenario_key_out,
        "amount": amt,
        "customer_name": cust_name,
        "parameters": {
            "payment_amount": amt,
            "amount_ceiling": float(req.amount_ceiling if req.amount_ceiling is not None else 10000.00),
            "max_retries": req.max_retries if req.max_retries is not None else 3,
            "retry_count": req.retry_count if req.retry_count is not None else 1,
            "customer_opted_out": opted_out_val,
            "simulate_bank_outage": bool(req.simulate_bank_outage),
            "contact_hour_ist": req.contact_hour_ist if req.contact_hour_ist is not None else 14,
            "last_contact_hours_ago": req.last_contact_hours_ago,
            "already_captured": bool(req.already_captured),
            "case_age_hours": req.case_age_hours if req.case_age_hours is not None else 2.0,
            "proposed_action": action_type,
        },
        "evaluation": {
            "allowed": allowed,
            "decision": "ALLOWED" if allowed else "DENIED",
            "rule_violations": violations,
            "passed_rules": sim_res["passed_rules"],
            "primary_reason": sim_res["primary_reason"],
            "fallback_action": fallback if not allowed else None,
            "final_action": final_action.upper(),
        },
        "pipeline_trace": [
            {"stage": "INPUT", "detail": case_ref},
            {"stage": "AI PROPOSAL", "detail": f"Recommended Action: {action_type.upper()}"},
            {"stage": "POLICY BARRIER", "detail": "PASSED" if allowed else f"BLOCKED by {', '.join(violations)}"},
            {"stage": "FINAL OUTCOME", "detail": f"{final_action.upper()} ({'Permitted execution' if allowed else 'Safety override'})"},
        ],
    }